"""Validate and package the uploadable specialized Agent with Python 3."""

from pathlib import Path
import argparse
import ast
import hashlib
import json
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import zipfile


REQUIRED_FILES = ("manifest.yaml", "bootstrap.py", "agent_definition.py", "README.md", "release_config.json")
MAX_UPLOAD_REQUEST_SIZE_BYTES = 1024 * 1024
UPLOAD_ENVELOPE_RESERVE_BYTES = 32 * 1024
MAX_ARCHIVE_SIZE_BYTES = MAX_UPLOAD_REQUEST_SIZE_BYTES - UPLOAD_ENVELOPE_RESERVE_BYTES
ARCHIVE_COMPRESSION_LEVEL = 9


def _check_archive_size(path, hint=""):
    size = Path(path).stat().st_size
    if size >= MAX_ARCHIVE_SIZE_BYTES:
        raise ValueError(f"ZIP is {size} bytes; upload archives must be smaller than {MAX_ARCHIVE_SIZE_BYTES} bytes "
                         f"to reserve {UPLOAD_ENVELOPE_RESERVE_BYTES} bytes for multipart upload framing "
                         f"under the {MAX_UPLOAD_REQUEST_SIZE_BYTES}-byte request budget{hint}")


def write_archive(path, contents):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=ARCHIVE_COMPRESSION_LEVEL) as archive:
        for name, content in contents.items():
            archive.writestr(name, content)
    if Path(path).stat().st_size < MAX_ARCHIVE_SIZE_BYTES:
        return
    compressor = shutil.which("7zz")
    if not compressor:
        _check_archive_size(path, "; install 7-Zip and put 7zz on PATH to try stronger DEFLATE")
        return
    with tempfile.TemporaryDirectory(dir=Path(path).parent, prefix=".deflate-") as directory:
        compact = Path(directory) / "agent.zip"
        # Stream the bytes: filesystem-level reads can pick up encrypted source instead of plaintext.
        for name, content in contents.items():
            subprocess.run(
                [compressor, "a", "-tzip", "-mm=Deflate", "-mx=9", "-mpass=15", "-mfb=258",
                 "-mta=off", "-mtc=off", "-mtp=2", "-bso0", "-bsp0", f"-si{name}", str(compact)],
                input=content, check=True,
            )
        _check_archive_size(compact)
        with zipfile.ZipFile(compact) as archive:
            names = archive.namelist()
            if len(names) != len(contents) or set(names) != contents.keys() or any(
                member.compress_type not in (zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED)
                or archive.read(member) != contents[member.filename] for member in archive.infolist()
            ):
                raise ValueError("7zz output does not match the upload source files")
        compact.chmod(stat.S_IMODE(Path(path).stat().st_mode))
        compact.replace(path)


def validate_archive(path):
    with zipfile.ZipFile(path) as archive:
        names = set(archive.namelist())
        for name in (*REQUIRED_FILES, "form_generation/__init__.py"):
            if name not in names:
                raise ValueError(f"ZIP root is missing {name}")
        # Reading every member verifies its CRC, including non-source members.
        # Keep each syntax tree once instead of repeatedly parsing imported packages.
        trees = {}
        for member in archive.infolist():
            name = member.filename
            content = archive.read(member)
            if not name.endswith((".py", ".yaml", ".md", ".json")):
                continue
            try:
                text = content.decode("utf-8")
            except UnicodeDecodeError as error:
                raise ValueError(f"{name}: ZIP member must contain UTF-8 source text") from error
            if "\x00" in text or text.startswith("%TSD-Header-###%"):
                raise ValueError(f"{name}: ZIP member contains binary content instead of source text")
            if not name.endswith(".py"):
                continue
            try:
                trees[name] = ast.parse(text, filename=name)
            except (SyntaxError, ValueError) as error:
                raise ValueError(f"{name}: invalid Python source in ZIP: {error}") from error
        for name, tree in trees.items():
            for node in ast.walk(tree):
                if not isinstance(node, ast.ImportFrom) or not node.level:
                    continue
                parts = list(Path(name).parent.parts)
                if node.level > len(parts) + 1:
                    raise ValueError(f"{name}: relative import escapes the plugin package")
                if node.level > 1:
                    parts = parts[:-(node.level - 1)]
                modules = [node.module] if node.module else [alias.name for alias in node.names]
                if node.module:
                    package_name = "/".join(parts + node.module.split(".")) + "/__init__.py"
                    if package_name in trees and not trees[package_name].body:
                        # Empty package initializers expose imported names only through submodules.
                        modules.extend(f"{node.module}.{alias.name}" for alias in node.names if alias.name != "*")
                for module in modules:
                    target = "/".join(parts + module.split("."))
                    if f"{target}.py" not in names and f"{target}/__init__.py" not in names:
                        raise ValueError(f"{name}: missing relative import {target}.py")
    _check_archive_size(path)


def source_files(source):
    files = [source / name for name in REQUIRED_FILES]
    for directory, suffix in (("form_generation", ".py"), ("specs", ".md")):
        files.extend(sorted(
            path for path in (source / directory).rglob(f"*{suffix}")
            if not any(part.startswith(".") or part == "__pycache__" for part in path.relative_to(source).parts)
        ))
    return files


def _visible_files(directory):
    return sorted(path for path in directory.rglob("*") if path.is_file() and not any(
        part.startswith(".") or part == "__pycache__" for part in path.relative_to(directory).parts
    ))


def validation_fingerprint(root, source):
    """Bind passing tests to their inputs, not file timestamps or the ZIP version."""
    files = set(_visible_files(source))
    files.update(path for path in root.iterdir() if path.is_file() and not path.name.startswith(".")
                 and path.suffix in {".py", ".sh", ".md", ".json"})
    files.update(_visible_files(root / "doc"))
    executable = Path(sys.executable).resolve()
    runtime = {
        "cacheVersion": 1, "python": sys.version, "executable": str(executable),
        "executableStat": [executable.stat().st_size, executable.stat().st_mtime_ns],
        "prefix": sys.prefix, "basePrefix": sys.base_prefix, "flags": repr(sys.flags), "platform": platform.platform(),
        "environment": {key: value for key, value in os.environ.items()
                        if key.startswith(("PYTHON", "LC_")) or key in {"VIRTUAL_ENV", "LANG", "TZ"}},
    }
    digest = hashlib.sha256(json.dumps(runtime, sort_keys=True).encode("utf-8"))
    for path in sorted(files):
        name = path.relative_to(root).as_posix().encode("utf-8")
        content_digest = hashlib.sha256(path.read_bytes()).digest()
        digest.update(len(name).to_bytes(8, "big"))
        digest.update(name)
        digest.update(content_digest)
    return digest.hexdigest()


def read_test_cache(path, fingerprint):
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
        return isinstance(record, dict) and record.get("version") == 1 and record.get("fingerprint") == fingerprint
    except (OSError, ValueError):
        return False


def write_test_cache(path, fingerprint):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(mode="w", encoding="utf-8", dir=path.parent,
                                     prefix=".tests-", suffix=".tmp", delete=False) as stream:
        temporary = Path(stream.name)
        try:
            json.dump({"version": 1, "fingerprint": fingerprint}, stream)
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--retest", action="store_true", help="ignore the successful test cache and run all tests")
    parser.add_argument("--output", type=Path, help="write to this ZIP path instead of the versioned default")
    args = parser.parse_args(argv)
    started = time.perf_counter()
    root = Path(__file__).resolve().parent
    source = root / "specialized-agent-package"
    manifest = (source / "manifest.yaml").read_text(encoding="utf-8")
    match = re.search(r'^version: "([0-9]+\.[0-9]+\.[0-9]+)"$', manifest, re.MULTILINE)
    if not match:
        raise SystemExit("manifest.yaml must declare a semantic version")
    fingerprint = validation_fingerprint(root, source)
    files = source_files(source)
    contents = {path.relative_to(source).as_posix(): path.read_text(encoding="utf-8") for path in files}
    cache = root / ".cache" / "form-agent-package" / "tests.json"
    tests_started = time.perf_counter()
    cached = not args.retest and read_test_cache(cache, fingerprint)
    if cached:
        print("Tests: reused passing result (source, tests and Python environment unchanged).", flush=True)
    else:
        # A failed forced rerun must not leave an older success reusable.
        cache.unlink(missing_ok=True)
        print("Tests: running full regression suite...", flush=True)
        subprocess.run(
            [sys.executable, "-B", "-m", "unittest", "discover", "-s", str(source / "tests"), "-q"],
            cwd=root, check=True,
        )
    tests_finished = time.perf_counter()
    if validation_fingerprint(root, source) != fingerprint:
        raise RuntimeError("Sources changed during validation; rerun packaging with the latest files.")
    output = args.output.resolve() if args.output else root / f"specialized-agent-package-{match.group(1)}.zip"
    with tempfile.NamedTemporaryFile(dir=output.parent, prefix=f".{output.name}.", suffix=".tmp", delete=False) as stream:
        temporary = Path(stream.name)
    try:
        write_archive(temporary, {name: text.encode("utf-8") for name, text in contents.items()})
        validate_archive(temporary)
        if validation_fingerprint(root, source) != fingerprint:
            raise RuntimeError("Sources changed during packaging; the existing ZIP was kept.")
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    if not cached:
        try:
            write_test_cache(cache, fingerprint)
        except OSError as error:
            print(f"Test cache could not be saved: {error}", file=sys.stderr)
    print(f"Packaged {len(files)} files: {output} ({output.stat().st_size} bytes)")
    print(f"Timing: tests={tests_finished - tests_started:.2f}s, "
          f"archive+validation={time.perf_counter() - tests_finished:.2f}s, total={time.perf_counter() - started:.2f}s")


if __name__ == "__main__":
    main()
