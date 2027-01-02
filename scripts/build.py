"""Build the uploadable skill zip at dist/job-outreach-<version>.zip."""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "job-outreach"
DIST = ROOT / "dist"


def skill_files() -> list[Path]:
    """The skill's files that are in git, so a private file left in the folder never gets into the zip.

    A copy downloaded without git has only the published files, so there all of them are taken.
    """
    found = [p for p in sorted(SKILL_DIR.rglob("*"))
             if p.is_file() and "__pycache__" not in p.parts and p.suffix != ".pyc"]
    if not (ROOT / ".git").exists():
        return found
    listed = subprocess.run(["git", "ls-files", "-z", "--", str(SKILL_DIR)], cwd=ROOT, capture_output=True, check=True)
    tracked = {ROOT / name for name in listed.stdout.decode("utf-8").split("\0") if name}
    for path in found:
        if path not in tracked:
            print(f"left out, not in git: {path.relative_to(ROOT).as_posix()}", file=sys.stderr)
    return [p for p in found if p in tracked]


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build the uploadable job-outreach skill zip.")
    ap.add_argument("--out", type=Path, default=DIST, help="output folder (default dist/)")
    args = ap.parse_args(argv)

    version = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    args.out.mkdir(parents=True, exist_ok=True)
    out = args.out / f"job-outreach-{version}.zip"

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in skill_files():
            zf.write(path, Path(SKILL_DIR.name) / path.relative_to(SKILL_DIR))

    try:
        print(out.relative_to(ROOT).as_posix())
    except ValueError:
        print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
