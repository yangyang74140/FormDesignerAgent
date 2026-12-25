"""
@file: agent_development_package_cli.py
@description: 二开 Agent 通用能力包的本地 ZIP 摘要与安全上传 CLI。

主要功能:
    - 从当前二开包目录生成与服务端校验兼容的确定性 ZIP
    - 仅输出摘要/大小，并通过管理 Token 上传已批准 operation
    - 不接受路径参数，避免编码宿主将任意本地路径交给 CLI

公司：天枢星辰
创建人：张斌权
创建日期：2026-12-18
"""

from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import stat
import sys
import urllib.error
import urllib.request
import zipfile
from pathlib import Path
from urllib.parse import urlsplit

NOISE_FILES = {".ds_store"}
SAFE_EXECUTABLE_EXTENSIONS = {".py", ".pyi", ".json", ".yaml", ".yml", ".md", ".txt", ".toml", ".ini"}
SECRET_MARKERS = (
    ".env",
    ".pem",
    ".key",
    ".pfx",
    ".jks",
    "id_rsa",
    "id_dsa",
    "id_ed25519",
    "authorized_keys",
    "service_account.json",
    "credentials.json",
    "secrets.json",
)
DEFAULT_MAX_PACKAGE_BYTES = 52_428_800
DEFAULT_MAX_FILE_COUNT = 2_000


class PackageError(Exception):
    """用户可理解的本地包或远端服务错误。"""


def _package_root(cwd: Path) -> Path:
    """确认当前目录恰好是包含唯一 manifest.yaml 的包根。"""
    if cwd.is_symlink() or not cwd.is_dir():
        raise PackageError("当前目录不可用。")
    manifests = []
    for root, dirs, files in os.walk(cwd, followlinks=False):
        base = Path(root)
        dirs[:] = sorted(
            name for name in dirs
            if not (base == cwd and name == "__MACOSX")
        )
        manifests.extend(base / name for name in files if name == "manifest.yaml")
    if len(manifests) != 1:
        raise PackageError("请在恰好包含一个 manifest.yaml 的 Agent 包根目录运行。")
    if manifests[0].parent != cwd:
        raise PackageError("请切换到直接包含 manifest.yaml 的 Agent 包目录后重试。")
    return cwd


def _is_secret(relative: str) -> bool:
    lowered = relative.lower()
    parts = lowered.split("/")
    return any(marker in lowered for marker in SECRET_MARKERS) or any(
        part.startswith(".") and part not in {".gitkeep", ".gitignore"} for part in parts
    )


def _package_limits() -> tuple[int, int]:
    """读取随 CLI 发布的扫描策略上限，缺失时停止打包。"""
    manifest = _package_manifest()
    try:
        max_bytes = int(manifest["max_package_bytes"])
        max_files = int(manifest["max_file_count"])
    except (KeyError, TypeError, ValueError) as exc:
        raise PackageError("能力包配置不完整，请重新下载最新能力包。") from exc
    if max_bytes < 1 or max_files < 1:
        raise PackageError("能力包扫描上限无效，请重新下载最新能力包。")
    return max_bytes, max_files


def _package_manifest() -> dict:
    """读取并校验随包发布的 manifest。"""
    try:
        manifest = json.loads(Path(__file__).with_name("package_manifest.json").read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as exc:
        raise PackageError("能力包配置不完整，请重新下载最新能力包。") from exc
    if not isinstance(manifest, dict) or manifest.get("package_scan_policy_version") != "owned-package-v1":
        raise PackageError("能力包扫描策略版本不受支持，请重新下载最新能力包。")
    file_summaries = manifest.get("file_summaries")
    if not isinstance(file_summaries, list) or not file_summaries:
        raise PackageError("能力包文件摘要缺失，请重新下载最新能力包。")
    for item in file_summaries:
        if not isinstance(item, dict):
            raise PackageError("能力包文件摘要无效，请重新下载最新能力包。")
        relative = str(item.get("path") or "")
        if not relative or Path(relative).name != relative or relative == "package_manifest.json":
            raise PackageError("能力包文件清单包含无效路径，请重新下载最新能力包。")
        try:
            content = Path(__file__).with_name(relative).read_bytes()
        except OSError as exc:
            raise PackageError("能力包文件不完整，请重新下载最新能力包。") from exc
        if (
            len(content) != item.get("size_bytes")
            or hashlib.sha256(content).hexdigest() != item.get("sha256")
        ):
            raise PackageError("能力包文件摘要不匹配，请重新下载最新能力包。")
    return manifest


def _build_archive(root: Path) -> bytes:
    """用稳定时间戳和文件顺序生成有界、无链接 ZIP。"""
    output = io.BytesIO()
    total = 0
    count = 0
    max_bytes, max_files = _package_limits()
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as archive:
        for directory, dirs, files in os.walk(root, followlinks=False):
            base = Path(directory)
            for name in dirs + files:
                if (base / name).is_symlink():
                    raise PackageError("包内存在软链接，请移除后重试。")
            dirs[:] = sorted(
                name for name in dirs
                if not (base == root and name == "__MACOSX")
            )
            for name in sorted(files):
                path = base / name
                relative = path.relative_to(root).as_posix()
                if name.lower() in NOISE_FILES or relative.startswith("__MACOSX/"):
                    continue
                if _is_secret(relative):
                    raise PackageError("包内包含隐藏文件或疑似凭据文件，请清理后重试。")
                info = path.stat(follow_symlinks=False)
                if not stat.S_ISREG(info.st_mode):
                    raise PackageError("包内存在非普通文件，请移除后重试。")
                if path.suffix.lower() in {".exe", ".dll", ".so", ".dylib", ".bin", ".o", ".out"} or (
                    info.st_mode & 0o111 and path.suffix.lower() not in SAFE_EXECUTABLE_EXTENSIONS
                ):
                    raise PackageError("包内不能包含可执行二进制文件，请移除后重试。")
                count += 1
                if count > max_files:
                    raise PackageError("包内文件过多，请删除无关文件后重试。")
                data = path.read_bytes()
                total += len(data)
                if total > max_bytes:
                    raise PackageError("包内容超过平台上传大小限制。")
                entry = zipfile.ZipInfo(relative, date_time=(1980, 1, 1, 0, 0, 0))
                entry.compress_type = zipfile.ZIP_DEFLATED
                entry.external_attr = (stat.S_IFREG | (info.st_mode & 0o644)) << 16
                archive.writestr(entry, data)
    result = output.getvalue()
    if not count or len(result) > max_bytes:
        raise PackageError("包为空或压缩后超过平台上传大小限制。")
    return result


def _request(url: str, *, method: str, headers: dict[str, str], body: bytes | None = None) -> bytes:
    """发送一次 HTTPS/HTTP 请求并隐藏响应正文中的内部诊断。"""
    request = urllib.request.Request(url, data=body, headers=headers, method=method)
    try:
        with urllib.request.urlopen(request, timeout=60) as response:
            return response.read()
    except urllib.error.HTTPError as exc:
        raise PackageError(f"平台拒绝请求（HTTP {exc.code}），请查询 operation 状态。") from exc
    except (urllib.error.URLError, TimeoutError) as exc:
        raise PackageError("平台暂时不可达，先查询原 operation 状态再重试。") from exc


def _envelope_data(raw: bytes) -> dict:
    """读取平台统一信封中的 data 对象。"""
    try:
        payload = json.loads(raw)
    except (UnicodeError, json.JSONDecodeError) as exc:
        raise PackageError("平台返回格式无法识别，请查询 operation 状态。") from exc
    data = payload.get("data")
    if not isinstance(data, dict) or payload.get("code") != "OK":
        raise PackageError("平台未确认操作结果，请查询原 operation 状态。")
    return data


def _base_url() -> str:
    """读取用户为当前平台配置的 HTTPS 根地址。"""
    value = os.environ.get("DRIVER_AI_PLATFORM_BASE_URL", "").strip().rstrip("/")
    if not value.startswith("https://") and not value.startswith("http://localhost"):
        raise PackageError("请先配置 DRIVER_AI_PLATFORM_BASE_URL 为平台 HTTPS 根地址。")
    return value


def _lifecycle_url(base_url: str) -> tuple[str, str]:
    """从包 manifest 读取生命周期 endpoint，并返回平台根地址和 endpoint。"""
    endpoint = str(_package_manifest().get("lifecycle_endpoint") or "")
    parsed = urlsplit(endpoint)
    if parsed.scheme or parsed.netloc or not endpoint.startswith("/mcp/v1/agent-development/lifecycle/"):
        raise PackageError("能力包生命周期地址无效，请重新下载最新能力包。")
    return f"{base_url}{endpoint}", endpoint


def package_summary() -> int:
    """输出当前包的 SHA-256 和 ZIP 字节数。"""
    root = _package_root(Path.cwd())
    archive = _build_archive(root)
    print(json.dumps({"sha256": hashlib.sha256(archive).hexdigest(), "size_bytes": len(archive)}))
    return 0


def package_upload(operation_id: str) -> int:
    """复核摘要、申请单用途票据并上传到批准的 operation。"""
    token = os.environ.get("DRIVER_AI_MANAGEMENT_TOKEN", "").strip()
    if not token:
        raise PackageError("请先在 DRIVER_AI_MANAGEMENT_TOKEN 环境变量中配置平台管理 Token。")
    root = _package_root(Path.cwd())
    archive = _build_archive(root)
    base_url = _base_url()
    lifecycle_url, lifecycle_endpoint = _lifecycle_url(base_url)
    platform_base = lifecycle_url[: -len(lifecycle_endpoint)]
    authorization = {"Authorization": f"Bearer {token}"}
    ticket = _envelope_data(
        _request(
            f"{platform_base}/api/v1/agent-development/operations/{operation_id}/upload-ticket",
            method="POST",
            headers=authorization,
            body=b"{}",
        )
    )
    expected_hash = str(ticket.get("expected_sha256") or "")
    actual_hash = hashlib.sha256(archive).hexdigest()
    if expected_hash != actual_hash or ticket.get("max_size_bytes", 0) < len(archive):
        raise PackageError("当前目录内容与已批准摘要不同，请重新执行 package-summary 并发起新的审批。")
    response = _envelope_data(
        _request(
            f"{platform_base}/api/v1/agent-development/operations/{operation_id}/package",
            method="PUT",
            headers={
                "X-Upload-Ticket": str(ticket["upload_ticket"]),
                "Content-Type": "application/zip",
            },
            body=archive,
        )
    )
    print(json.dumps({"operation_id": response.get("operation_id"), "status": response.get("status")}))
    return 0


def main(argv: list[str] | None = None) -> int:
    """解析两个无路径参数的 CLI 命令并给出安全错误。"""
    parser = argparse.ArgumentParser(prog="agent-development-cli")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("package-summary", help="计算当前 Agent 包的摘要和大小")
    upload = commands.add_parser("package-upload", help="上传已批准 operation 的 Agent 包")
    upload.add_argument("--operation-id", required=True)
    args = parser.parse_args(argv)
    try:
        return package_summary() if args.command == "package-summary" else package_upload(args.operation_id)
    except PackageError as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
