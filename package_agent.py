"""Create a versioned ZIP containing the specialized Agent's plaintext files."""

from pathlib import Path
import argparse
import re
import tempfile
import time
import zipfile


REQUIRED_FILES = ("manifest.yaml", "bootstrap.py", "agent_definition.py", "README.md", "release_config.json")


def write_archive(path, contents):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED,
                         compresslevel=6) as archive:
        for name, content in contents.items():
            archive.writestr(name, content)


def validate_archive(path, contents=None):
    with zipfile.ZipFile(path) as archive:
        if contents is not None:
            names = archive.namelist()
            if len(names) != len(contents) or set(names) != contents.keys():
                raise ValueError("ZIP entries do not match the source files")
        for member in archive.infolist():
            name = member.filename
            if member.flag_bits & 1:
                raise ValueError(f"{name}: ZIP member is encrypted")
            content = archive.read(member)
            if contents is not None and content != contents[name]:
                raise ValueError(f"{name}: ZIP content does not match the source text")
            if not name.endswith((".py", ".yaml", ".md", ".json")):
                continue
            try:
                text = content.decode("utf-8")
            except UnicodeDecodeError as error:
                raise ValueError(f"{name}: ZIP member must contain UTF-8 source text") from error
            if "\x00" in text or text.startswith("%TSD-Header-###%"):
                raise ValueError(f"{name}: ZIP member contains binary content instead of source text")


def source_files(source):
    files = [source / name for name in REQUIRED_FILES]
    for directory, suffix in (("form_generation", ".py"), ("specs", ".md")):
        files.extend(sorted(
            path for path in (source / directory).rglob(f"*{suffix}")
            if not any(part.startswith(".") or part == "__pycache__" for part in path.relative_to(source).parts)
        ))
    return files


def read_source(path):
    try:
        with path.open(encoding="utf-8", newline="") as stream:
            return stream.read().encode("utf-8")
    except UnicodeDecodeError as error:
        raise ValueError(f"{path}: expected plaintext UTF-8 source, not encrypted or binary content") from error


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output", type=Path, help="write to this ZIP path instead of the versioned default")
    args = parser.parse_args(argv)
    started = time.perf_counter()
    root = Path(__file__).resolve().parent
    source = root / "specialized-agent-package"
    files = source_files(source)
    contents = {path.relative_to(source).as_posix(): read_source(path) for path in files}
    manifest = contents["manifest.yaml"].decode("utf-8")
    match = re.search(r'^version: "([0-9]+\.[0-9]+\.[0-9]+)"\r?$', manifest, re.MULTILINE)
    if not match:
        raise SystemExit("manifest.yaml must declare a semantic version")
    output = args.output.resolve() if args.output else root / f"specialized-agent-package-{match.group(1)}.zip"
    with tempfile.NamedTemporaryFile(dir=output.parent, prefix=f".{output.name}.", suffix=".tmp", delete=False) as stream:
        temporary = Path(stream.name)
    try:
        write_archive(temporary, contents)
        validate_archive(temporary, contents)
        temporary.replace(output)
    finally:
        temporary.unlink(missing_ok=True)
    print(f"Packaged {len(files)} files: {output} ({output.stat().st_size} bytes)")
    print(f"Timing: total={time.perf_counter() - started:.2f}s")


if __name__ == "__main__":
    main()
