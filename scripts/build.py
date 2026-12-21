"""Build the uploadable skill zip at dist/job-outreach-<version>.zip.

The zip holds one folder, job-outreach/, with SKILL.md inside it. That is the
layout the Claude app expects when you upload a skill.
"""

import json
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "job-outreach"
DIST = ROOT / "dist"


def main() -> int:
    version = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    DIST.mkdir(exist_ok=True)
    out = DIST / f"job-outreach-{version}.zip"

    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(SKILL_DIR.rglob("*")):
            if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
                zf.write(path, Path(SKILL_DIR.name) / path.relative_to(SKILL_DIR))

    print(out.relative_to(ROOT).as_posix())
    return 0


if __name__ == "__main__":
    sys.exit(main())
