"""Make `import aibridge` work without installing (offline fallback).

Writes a .pth file into the target environment's site-packages that points at
`<repo>/src`. This is the same idea as an editable install, but it needs no
build backend, so it also works with the old setuptools shipped by Python 3.9.

Usage:
    python scripts/link_src.py [--python <venv python>] [--root <repo>]
"""
from __future__ import annotations

import argparse
import subprocess
import sys
import sysconfig
from pathlib import Path


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--root", default=str(Path(__file__).resolve().parent.parent))
    args = ap.parse_args()
    root = Path(args.root).resolve()
    src = root / "src"
    if not (src / "aibridge" / "__init__.py").is_file():
        raise SystemExit(f"not a repo root: {root}")

    purelib = Path(sysconfig.get_paths()["purelib"])
    target = purelib / "aibridge-src.pth"
    # no encoding= on purpose: .pth files are read with the platform default
    target.write_text(str(src))
    print(f"wrote {target} -> {src}")

    check = subprocess.run([sys.executable, "-c", "import aibridge;print(aibridge.__file__)"],
                           capture_output=True, text=True, encoding="utf-8", errors="replace")
    if check.returncode != 0:
        print(check.stderr, file=sys.stderr)
        return 1
    print("import ok:", check.stdout.strip())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
