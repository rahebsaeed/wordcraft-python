#!/usr/bin/env python3
"""Build a platform-tagged wheel of wordcraft-docx with the WordCraft engine bundled.

The source tree stays free of binaries: this script stages a copy of the
project, copies (and strips) the given ``wordcraft-cli`` into
``src/wordcraft/_bin/``, builds a normal wheel with pip/setuptools, and retags
the wheel as platform-specific (``py3-none-<platform>``). The engine binary is
the only platform-dependent part; all Python code is pure and shared.

Examples::

    WORDCRAFT_CLI=../wordcraft/target/release/wordcraft-cli \\
        python tools/bundle_binary.py

    python tools/bundle_binary.py --cli /path/to/wordcraft-cli \\
        --out dist --platform manylinux_2_35_x86_64
"""

from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import os
import platform
import re
import shutil
import stat
import subprocess
import sys
import sysconfig
import zipfile
from pathlib import Path
from typing import NoReturn

PROJECT_ROOT = Path(__file__).resolve().parent.parent
EXE_NAME = "wordcraft-cli.exe" if os.name == "nt" else "wordcraft-cli"


def fail(message: str) -> NoReturn:
    print(f"bundle_binary: error: {message}", file=sys.stderr)
    raise SystemExit(1)


def find_cli(explicit: str | None) -> Path:
    value = explicit or os.environ.get("WORDCRAFT_CLI")
    if not value:
        fail(
            "give --cli PATH or set WORDCRAFT_CLI to a wordcraft-cli built from a WordCraft "
            "checkout (cargo build --release -p wordcraft-cli)"
        )
    path = Path(value).expanduser()
    if not path.is_file():
        fail(f"{path} is not a file")
    return path.resolve()


def strip_binary(source: Path, destination: Path) -> bool:
    """Copy *source* to *destination* and strip symbols when a strip tool exists."""
    destination.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(source, destination)
    destination.chmod(0o755)
    strip = shutil.which("strip") or shutil.which("llvm-strip")
    if strip is None:
        if os.name == "nt":
            print("bundle_binary: strip not found; bundling the unstripped Windows binary", file=sys.stderr)
            return False
        fail("no strip tool found on PATH; install binutils or pass --no-strip")
    completed = subprocess.run([strip, str(destination)], capture_output=True, text=True)
    if completed.returncode != 0:
        fail(f"strip failed for {destination}: {completed.stderr.strip() or completed.stdout.strip()}")
    return True


def stage_project(stage: Path, cli: Path, *, do_strip: bool) -> Path:
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)
    for name in (
        "pyproject.toml",
        "README.md",
        "LICENSE-MIT",
        "LICENSE-APACHE",
        "NOTICE",
        "ATTRIBUTION.md",
    ):
        source = PROJECT_ROOT / name
        if not source.is_file():
            fail(f"missing project file {source}")
        shutil.copy2(source, stage / name)
    licenses_dir = PROJECT_ROOT / "licenses"
    if not licenses_dir.is_dir():
        fail(f"missing licences folder {licenses_dir}")
    shutil.copytree(licenses_dir, stage / "licenses")
    source_package = PROJECT_ROOT / "src" / "wordcraft"
    if not source_package.is_dir():
        fail(f"missing package folder {source_package}")
    shutil.copytree(
        source_package,
        stage / "src" / "wordcraft",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc", "_bin"),
    )
    bin_dir = stage / "src" / "wordcraft" / "_bin"
    bin_dir.mkdir(parents=True)
    target = bin_dir / EXE_NAME
    if do_strip:
        strip_binary(cli, target)
    else:
        shutil.copy2(cli, target)
        target.chmod(0o755)
    return stage


def build_plain_wheel(stage: Path, raw_dir: Path) -> Path:
    if raw_dir.exists():
        shutil.rmtree(raw_dir)
    raw_dir.mkdir(parents=True)
    command = [
        sys.executable,
        "-m",
        "pip",
        "wheel",
        str(stage),
        "--no-deps",
        "--no-build-isolation",
        "--no-index",
        "--wheel-dir",
        str(raw_dir),
    ]
    completed = subprocess.run(command, capture_output=True, text=True)
    if completed.returncode != 0:
        fail(f"pip wheel failed:\n{completed.stdout}\n{completed.stderr}")
    wheels = sorted(raw_dir.glob("wordcraft_docx-*.whl"))
    if len(wheels) != 1:
        fail(f"expected one built wheel in {raw_dir}, found {[w.name for w in wheels]}")
    return wheels[0]


def max_glibc_version(binary: Path) -> tuple[int, int] | None:
    readelf = shutil.which("readelf")
    if readelf is None:
        return None
    completed = subprocess.run([readelf, "--version-info", str(binary)], capture_output=True, text=True)
    if completed.returncode != 0:
        return None
    versions = [(int(major), int(minor)) for major, minor in re.findall(r"GLIBC_(\d+)\.(\d+)", completed.stdout)]
    return max(versions) if versions else None


def host_glibc_version() -> tuple[int, int] | None:
    try:
        info = os.confstr("CS_GNU_LIBC_VERSION")
    except (AttributeError, OSError, ValueError):
        info = None
    if info:
        match = re.search(r"glibc\s+(\d+)\.(\d+)", info)
        if match:
            return int(match.group(1)), int(match.group(2))
    _, version = platform.libc_ver()
    match = re.match(r"(\d+)\.(\d+)", version)
    if match:
        return int(match.group(1)), int(match.group(2))
    return None


def machine_arch() -> str:
    machine = platform.machine().lower()
    mapping = {
        "amd64": "x86_64",
        "x86_64": "x86_64",
        "aarch64": "aarch64",
        "arm64": "aarch64",
        "i386": "i686",
        "i686": "i686",
        "ppc64le": "ppc64le",
        "s390x": "s390x",
        "riscv64": "riscv64",
    }
    return mapping.get(machine, machine or "unknown")


def platform_tag(binary: Path) -> str:
    if sys.platform.startswith("win"):
        raw = sysconfig.get_platform().replace("-", "_").replace(".", "_")
        return raw if raw.startswith("win") else f"win_{machine_arch()}"
    if sys.platform == "darwin":
        raw = sysconfig.get_platform().replace("-", "_").replace(".", "_")
        if raw.startswith("macosx_"):
            return raw
        version = platform.mac_ver()[0] or "11.0"
        major, minor = (version.split(".") + ["0"])[:2]
        return f"macosx_{major}_{minor}_{machine_arch()}"
    if sys.platform.startswith("linux"):
        needed = max_glibc_version(binary) or host_glibc_version()
        if needed is None:
            return f"linux_{machine_arch()}"
        major, minor = needed
        return f"manylinux_{major}_{minor}_{machine_arch()}"
    fail(f"unsupported platform {sys.platform!r}; pass --platform explicitly")


def retag_wheel(raw_wheel: Path, platform_tag_value: str, out_dir: Path) -> Path:
    name_parts = raw_wheel.name[: -len(".whl")].split("-")
    if len(name_parts) < 5:
        fail(f"unexpected wheel filename {raw_wheel.name}")
    distribution, version = name_parts[0], name_parts[1]
    new_wheel = out_dir / f"{distribution}-{version}-py3-none-{platform_tag_value}.whl"

    with zipfile.ZipFile(raw_wheel) as source:
        entries = [(info, source.read(info.filename)) for info in source.infolist()]

    wheel_info_name = next((info.filename for info, _ in entries if info.filename.endswith(".dist-info/WHEEL")), None)
    record_name = next((info.filename for info, _ in entries if info.filename.endswith(".dist-info/RECORD")), None)
    if wheel_info_name is None or record_name is None:
        fail(f"{raw_wheel.name} has no WHEEL or RECORD metadata")

    updated: list[tuple[zipfile.ZipInfo, bytes]] = []
    for info, data in entries:
        if info.filename == wheel_info_name:
            lines = data.decode("utf-8").splitlines()
            output: list[str] = []
            for line in lines:
                if line.startswith("Tag:"):
                    continue
                if line.startswith("Root-Is-Purelib:"):
                    output.append("Root-Is-Purelib: false")
                else:
                    output.append(line)
            output.append(f"Tag: py3-none-{platform_tag_value}")
            data = ("\n".join(output) + "\n").encode("utf-8")
        elif info.filename == record_name:
            continue
        if f"/_bin/{EXE_NAME}" in info.filename:
            info.create_system = 3
            info.external_attr = (stat.S_IFREG | 0o755) << 16
        updated.append((info, data))

    record_buffer = io.StringIO(newline="")
    writer = csv.writer(record_buffer, lineterminator="\n")
    for info, data in updated:
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
        writer.writerow([info.filename, f"sha256={digest}", str(len(data))])
    writer.writerow([record_name, "", ""])
    record_data = record_buffer.getvalue().encode("utf-8")

    record_info = next(info for info, _ in entries if info.filename == record_name)
    updated.append((record_info, record_data))

    out_dir.mkdir(parents=True, exist_ok=True)
    if new_wheel.exists():
        new_wheel.unlink()
    with zipfile.ZipFile(new_wheel, "w", compression=zipfile.ZIP_DEFLATED) as target:
        for info, data in updated:
            target.writestr(info, data)

    with zipfile.ZipFile(new_wheel) as check:
        bad = check.testzip()
        if bad is not None:
            fail(f"built wheel is corrupt at {bad}")
    return new_wheel


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cli", help="path to a built wordcraft-cli (default: $WORDCRAFT_CLI)")
    parser.add_argument("--out", default="dist", help="output folder for the wheel (default: dist)")
    parser.add_argument("--platform", help="wheel platform tag (default: detected for this OS and binary)")
    parser.add_argument("--no-strip", action="store_true", help="do not strip the copied engine binary")
    parser.add_argument("--keep-stage", action="store_true", help="keep build/wheel-stage for inspection")
    args = parser.parse_args(argv)

    cli = find_cli(args.cli)
    build_root = PROJECT_ROOT / "build"
    stage = build_root / "wheel-stage"
    raw_dir = build_root / "wheel-raw"
    out_dir = Path(args.out)
    if not out_dir.is_absolute():
        out_dir = PROJECT_ROOT / out_dir

    stage_project(stage, cli, do_strip=not args.no_strip)
    raw_wheel = build_plain_wheel(stage, raw_dir)
    tag = args.platform or platform_tag(stage / "src" / "wordcraft" / "_bin" / EXE_NAME)
    wheel = retag_wheel(raw_wheel, tag, out_dir)
    if not args.keep_stage:
        shutil.rmtree(stage, ignore_errors=True)
    shutil.rmtree(raw_dir, ignore_errors=True)
    print(f"Built {wheel} ({wheel.stat().st_size / (1024 * 1024):.1f} MiB, platform tag {tag})")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
