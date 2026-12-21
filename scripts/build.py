"""Build the uploadable zips into dist/.

Default: dist/job-outreach-<version>.zip, one folder job-outreach/ with
SKILL.md inside. That is the layout the Claude app expects for a skill upload.

Personal build (--profile): dist/job-outreach-personal-<version>.zip, a plugin
(.claude-plugin/, skills/, commands/) with your profile.md inside the skill and
the Setup section pointing at it and at your tracker. Use it for the Claude app,
which has no local working folder. It contains personal data: upload it to your
own account only, never commit or share it.

    python scripts/build.py
    python scripts/build.py --profile ~/job-search/profile.md \\
        --tracker "Google Sheet https://docs.google.com/... (tabs Targets and Log), via the Google Drive connector"
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "job-outreach"
COMMANDS_DIR = ROOT / "commands"
DIST = ROOT / "dist"
SETUP_HEADING = "## Setup (first session only)"


def files(folder: Path):
    for path in sorted(folder.rglob("*")):
        if path.is_file() and "__pycache__" not in path.parts and path.suffix != ".pyc":
            yield path, path.relative_to(folder)


def personal_skill_md(text: str, tracker: str) -> str:
    """Replace the Setup section with one that points at the bundled profile and the tracker."""
    start = text.index(SETUP_HEADING)
    end = text.index("\n## ", start + len(SETUP_HEADING))
    setup = f"""## Setup (personal build)

This copy was built for one person and has their profile inside it.

- Profile: `profile.md` in this skill's folder. It holds the only facts allowed in messages. Pass it to the linter with `--profile`. Skip the profile and tracker creation parts of `workflows/init.md`. If a fact is missing or out of date, ask the user, and remind them to rebuild and re-upload with an updated profile.
- Tracker: {tracker}
"""
    return text[:start] + setup + text[end:]


def build_default(version: str, out_dir: Path) -> Path:
    out = out_dir / f"job-outreach-{version}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        for path, rel in files(SKILL_DIR):
            zf.write(path, Path(SKILL_DIR.name) / rel)
    return out


def build_personal(version: str, out_dir: Path, profile: Path, tracker: str) -> Path:
    manifest = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    plugin = {"name": manifest["name"], "version": version, "description": manifest["description"]}
    skill_root = Path("skills") / SKILL_DIR.name
    out = out_dir / f"job-outreach-personal-{version}.zip"
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.writestr(".claude-plugin/plugin.json", json.dumps(plugin, indent=2) + "\n")
        for path, rel in files(SKILL_DIR):
            if rel.as_posix() == "SKILL.md":
                text = personal_skill_md(path.read_text(encoding="utf-8"), tracker)
                zf.writestr((skill_root / rel).as_posix(), text)
            else:
                zf.write(path, skill_root / rel)
        zf.write(profile, skill_root / "profile.md")
        for path, rel in files(COMMANDS_DIR):
            zf.write(path, Path("commands") / rel)
    return out


def tracker_from_profile(profile_text: str) -> str | None:
    match = re.search(r"^## Tracker\s*\n(.*?)(?=^## |\Z)", profile_text, re.MULTILINE | re.DOTALL)
    if not match:
        return None
    lines = [l.strip() for l in match.group(1).splitlines() if l.strip()]
    value = " ".join(lines)
    return value.split(":", 1)[1].strip() if value.lower().startswith("where your tracker lives") else value or None


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Build the uploadable job-outreach zips.")
    ap.add_argument("--profile", type=Path, help="build a personal plugin zip with this profile.md inside")
    ap.add_argument("--tracker", help="where the tracker lives and how to reach it (default: the profile's Tracker section)")
    ap.add_argument("--out", type=Path, default=DIST, help="output folder (default dist/)")
    args = ap.parse_args(argv)

    version = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))["version"]
    args.out.mkdir(parents=True, exist_ok=True)

    if args.profile is None:
        out = build_default(version, args.out)
    else:
        try:
            profile_text = args.profile.read_text(encoding="utf-8")
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 2
        tracker = args.tracker or tracker_from_profile(profile_text)
        if not tracker:
            print("error: say where the tracker lives with --tracker, or fill in the profile's Tracker section",
                  file=sys.stderr)
            return 2
        out = build_personal(version, args.out, args.profile, tracker)
        print("note: this zip contains your profile. Upload it to your own account only.", file=sys.stderr)

    try:
        print(out.relative_to(ROOT).as_posix())
    except ValueError:
        print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
