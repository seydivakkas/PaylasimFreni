"""Build a portable single-file Windows executable (PaylasimFreni.exe) using PyInstaller."""
from __future__ import annotations

import hashlib
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parent


def main() -> int:
    icon = ROOT / "assets" / "icon.ico"
    sep = ";" if sys.platform == "win32" else ":"
    cmd = [
        sys.executable,
        "-m",
        "PyInstaller",
        "--noconfirm",
        "--clean",
        "--onefile",
        "--windowed",
        "--name",
        "PaylasimFreni",
        "--add-data",
        f"{icon}{sep}assets",
        "--hidden-import",
        "PIL._tkinter_finder",
        "--collect-submodules",
        "PIL",
    ]
    if icon.is_file():
        cmd.extend(["--icon", str(icon)])
    cmd.append(str(ROOT / "main.py"))

    print("Running:", " ".join(cmd))
    res = subprocess.run(cmd, cwd=ROOT, check=False)
    if res.returncode != 0:
        return res.returncode

    exe_name = "PaylasimFreni.exe" if sys.platform == "win32" else "PaylasimFreni"
    exe_path = ROOT / "dist" / exe_name
    if not exe_path.is_file():
        print(f"Error: expected output not found at {exe_path}", file=sys.stderr)
        return 1

    sha = hashlib.sha256(exe_path.read_bytes()).hexdigest()
    sha_file = exe_path.with_suffix(exe_path.suffix + ".sha256")
    sha_file.write_text(f"{sha}  {exe_name}\n", encoding="utf-8")
    print(f"Built: {exe_path} ({exe_path.stat().st_size / (1024 * 1024):.2f} MiB)")
    print(f"SHA-256: {sha}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
