"""Validate the skill package. Exit code 1 on any error."""

import csv
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SKILL_DIR = ROOT / "skills" / "job-outreach"
errors: list[str] = []


def error(msg: str) -> None:
    errors.append(msg)


def parse_frontmatter(text: str, label: str) -> dict[str, str]:
    match = re.match(r"^---\n(.*?)\n---\n", text, re.DOTALL)
    if not match:
        error(f"{label}: missing YAML frontmatter")
        return {}
    fields = {}
    for line in match.group(1).splitlines():
        if ":" in line:
            key, value = line.split(":", 1)
            fields[key.strip()] = value.strip()
    return fields


def check_skill() -> None:
    text = (SKILL_DIR / "SKILL.md").read_text(encoding="utf-8")
    fm = parse_frontmatter(text, "SKILL.md")

    name = fm.get("name", "")
    if not re.fullmatch(r"[a-z0-9]+(-[a-z0-9]+)*", name) or len(name) > 64:
        error(f"SKILL.md: invalid name {name!r}")
    if name != SKILL_DIR.name:
        error(f"SKILL.md: name {name!r} does not match folder {SKILL_DIR.name!r}")

    desc = fm.get("description", "")
    if not desc:
        error("SKILL.md: missing description")
    elif len(desc) > 200:  # the spec allows 1024, but the Claude app rejects uploads over 200
        error(f"SKILL.md: description is {len(desc)} chars (max 200 for Claude app uploads)")
    if ": " in desc and not desc.startswith(('"', "'")):
        error("SKILL.md: unquoted description contains ': ', which is invalid YAML")

    for ref in re.findall(r"`((?:templates|examples|scripts|workflows|agents)/[^`\s]+)`", text):
        if not (SKILL_DIR / ref).exists():
            error(f"SKILL.md: references missing file {ref}")

    for wf in sorted((SKILL_DIR / "workflows").glob("*.md")):
        if f"`workflows/{wf.name}`" not in text:
            error(f"SKILL.md: workflow {wf.name} is not listed in the Workflows table")

    # The skill must work in any agent: keep harness-specific details out of it.
    for path in sorted(SKILL_DIR.rglob("*.md")):
        if re.search(r"CLAUDE_PLUGIN_ROOT|/job-outreach:", path.read_text(encoding="utf-8")):
            error(f"{path.relative_to(ROOT).as_posix()}: Claude Code specific reference in the portable skill")


def check_commands() -> None:
    commands = sorted((ROOT / "commands").glob("*.md"))
    if not commands:
        error("commands/: no command files found")
    for path in commands:
        label = f"commands/{path.name}"
        text = path.read_text(encoding="utf-8")
        fm = parse_frontmatter(text, label)
        if not fm.get("description"):
            error(f"{label}: missing description")
        if ("$ARGUMENTS" in text) != ("argument-hint" in fm):
            error(f"{label}: uses $ARGUMENTS without argument-hint, or the reverse")
        if "job-outreach skill" not in text:
            error(f"{label}: does not point to the job-outreach skill")
        if f"`workflows/{path.name}`" not in text or not (SKILL_DIR / "workflows" / path.name).is_file():
            error(f"{label}: must wrap the matching skill workflow workflows/{path.name}")

    missing = {p.name for p in (SKILL_DIR / "workflows").glob("*.md")} - {p.name for p in commands}
    for name in sorted(missing):
        error(f"workflows/{name}: no matching Claude Code command in commands/")


def check_agents() -> None:
    """Every agent file is registered in the plugin and can only read."""
    plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    registered = {Path(p).name for p in plugin.get("agents", [])}
    for path in sorted((SKILL_DIR / "agents").glob("*.md")):
        label = f"agents/{path.name}"
        fm = parse_frontmatter(path.read_text(encoding="utf-8"), label)
        if path.name not in registered:
            error(f"{label}: not listed under agents in plugin.json")
        if fm.get("name") != path.stem or not fm.get("description"):
            error(f"{label}: needs a description and the name {path.stem!r}")
        if fm.get("tools") != "Read":
            error(f"{label}: tools must be exactly 'Read'")


def table_columns(markdown: str, heading: str) -> list[str]:
    section = markdown.split(f"## {heading}", 1)[-1].split("\n## ", 1)[0]
    rows = [l for l in section.splitlines() if l.startswith("| ")]
    return [r.split("|")[1].strip() for r in rows[1:]]  # skip header row


def check_templates() -> None:
    tracker = (SKILL_DIR / "templates" / "TRACKER.md").read_text(encoding="utf-8")
    for heading, csv_name in (("Targets", "targets.csv"), ("Log", "log.csv"), ("Actions", "actions.csv"), ("Hiring facts", "hiring_facts.csv"), ("Companies (optional)", "companies.csv")):
        with open(SKILL_DIR / "templates" / csv_name, newline="", encoding="utf-8") as f:
            header = next(csv.reader(f))
        documented = table_columns(tracker, heading)
        if header != documented:
            error(f"{csv_name} header {header} != TRACKER.md {heading} columns {documented}")


def check_versions() -> None:
    plugin = json.loads((ROOT / ".claude-plugin" / "plugin.json").read_text(encoding="utf-8"))
    market = json.loads((ROOT / ".claude-plugin" / "marketplace.json").read_text(encoding="utf-8"))
    changelog = (ROOT / "CHANGELOG.md").read_text(encoding="utf-8")

    version = plugin.get("version")
    entry = next((p for p in market.get("plugins", []) if p.get("name") == plugin.get("name")), None)
    if entry is None:
        error("marketplace.json: plugin entry missing")
    elif entry.get("version") != version:
        error(f"marketplace.json version {entry.get('version')} != plugin.json {version}")

    latest = re.search(r"^## \[(\d+\.\d+\.\d+)\]", changelog, re.MULTILINE)
    if not latest or latest.group(1) != version:
        error(f"CHANGELOG.md latest release does not match plugin.json {version}")

    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    if f"badge/version-{version}-" not in readme:
        error(f"README.md version badge does not match plugin.json {version}")


def main() -> int:
    check_skill()
    check_commands()
    check_agents()
    check_templates()
    check_versions()
    for e in errors:
        print(f"error: {e}")
    if errors:
        return 1
    print("ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
