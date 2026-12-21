"""Install the job-outreach skill for one or more coding agents.

Every supported agent reads the same SKILL.md folder; they differ only in where
they look. This copies skills/job-outreach/ to the right place for each one.

    python scripts/install.py --agent codex --agent claude     # user-wide
    python scripts/install.py --agent auto                     # agents found on this machine
    python scripts/install.py --agent all --project .          # into a repository
    python scripts/install.py --agent cursor --uninstall

Standard library only. A folder is replaced only if this installer created it;
use --force to replace another copy (it is backed up first).
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path

SKILL_NAME = "job-outreach"
SOURCE = Path(__file__).resolve().parent.parent / "skills" / SKILL_NAME
MARKER = ".installed-by-job-outreach"


@dataclass(frozen=True)
class Agent:
    key: str
    label: str
    user_dir: str      # relative to the home folder
    project_dir: str   # relative to the project root
    commands: tuple[str, ...] = ()  # executables that indicate it is installed
    markers: tuple[str, ...] = ()   # home-relative folders that indicate it is installed


AGENTS = {a.key: a for a in [
    Agent("claude", "Claude Code", ".claude/skills", ".claude/skills", ("claude",), (".claude",)),
    Agent("codex", "OpenAI Codex", ".agents/skills", ".agents/skills", ("codex",), (".codex",)),
    Agent("gemini", "Gemini CLI", ".gemini/skills", ".gemini/skills", ("gemini",), (".gemini",)),
    Agent("copilot", "GitHub Copilot", ".copilot/skills", ".github/skills", ("copilot",), (".copilot",)),
    Agent("cursor", "Cursor", ".cursor/skills", ".cursor/skills", ("cursor", "cursor-agent"), (".cursor",)),
    Agent("opencode", "OpenCode", ".config/opencode/skills", ".opencode/skills", ("opencode",),
          (".config/opencode",)),
    Agent("agents", "Shared .agents folder (Codex, Gemini CLI, Cursor, OpenCode)", ".agents/skills", ".agents/skills"),
]}
SPECIAL = ("all", "auto")


def detect(home: Path) -> list[str]:
    found = []
    for agent in AGENTS.values():
        if any(shutil.which(c) for c in agent.commands) or any((home / m).is_dir() for m in agent.markers):
            found.append(agent.key)
    return found


def resolve_agents(requested: list[str], home: Path) -> list[Agent]:
    keys: list[str] = []
    for item in requested:
        for key in (k.strip().lower() for k in item.split(",")):
            if not key:
                continue
            if key == "all":
                keys += [k for k in AGENTS if k != "agents"]
            elif key == "auto":
                keys += detect(home)
            elif key in AGENTS:
                keys.append(key)
            else:
                raise ValueError(f"unknown agent {key!r}; choose from {', '.join([*AGENTS, *SPECIAL])}")
    return [AGENTS[k] for k in dict.fromkeys(keys)]


def skill_name(folder: Path) -> str | None:
    """Name from the folder's SKILL.md frontmatter, or None if there is no SKILL.md."""
    skill_md = folder / "SKILL.md"
    if not skill_md.is_file():
        return None
    match = re.search(r"^name:\s*(\S+)", skill_md.read_text(encoding="utf-8", errors="replace"), re.MULTILINE)
    return match.group(1) if match else ""


def target_dirs(agents: list[Agent], home: Path, project: Path | None) -> dict[Path, list[Agent]]:
    """Map each destination folder to the agents it serves (shared folders are written once)."""
    targets: dict[Path, list[Agent]] = {}
    for agent in agents:
        base = project / agent.project_dir if project else home / agent.user_dir
        targets.setdefault(base / SKILL_NAME, []).append(agent)
    return targets


def version() -> str:
    manifest = SOURCE.parent.parent / ".claude-plugin" / "plugin.json"
    try:
        return json.loads(manifest.read_text(encoding="utf-8")).get("version", "")
    except (OSError, ValueError):
        return ""


def check_replaceable(dest: Path, force: bool) -> Path | None:
    """Raise unless dest may be replaced. Returns a backup path when --force replaces a foreign copy."""
    if (dest / MARKER).is_file():
        return None
    name = skill_name(dest)
    if name != SKILL_NAME:
        raise RuntimeError(f"{dest} exists and is not the {SKILL_NAME} skill; not touching it")
    if not force:
        raise RuntimeError(f"{dest} holds a {SKILL_NAME} skill this installer did not create "
                           "(perhaps your own customized copy); use --force to back it up and replace it")
    return dest.with_name(f"{dest.name}.backup-{time.strftime('%Y%m%d-%H%M%S')}")


def install(dest: Path, dry_run: bool, force: bool = False) -> str:
    backup = check_replaceable(dest, force) if dest.exists() else None
    if not dest.exists():
        action = "installed"
    elif backup:
        action = f"replaced (backup: {backup})"
    else:
        action = "updated"
    if not dry_run:
        if backup:
            dest.rename(backup)
        elif dest.exists():
            shutil.rmtree(dest)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(SOURCE, dest, ignore=shutil.ignore_patterns("__pycache__", "*.pyc"))
        (dest / MARKER).write_text(json.dumps({"version": version()}) + "\n", encoding="utf-8")
    return action


def uninstall(dest: Path, dry_run: bool, force: bool = False) -> str:
    if not dest.exists():
        return "not installed"
    backup = check_replaceable(dest, force)
    if not dry_run:
        if backup:
            dest.rename(backup)
        else:
            shutil.rmtree(dest)
    return f"removed (backup: {backup})" if backup else "removed"


def main(argv: list[str] | None = None, home: Path | None = None) -> int:
    home = home or Path.home()
    ap = argparse.ArgumentParser(description=f"Install the {SKILL_NAME} skill for coding agents.")
    ap.add_argument("--agent", action="append", default=[],
                    help=f"one of {', '.join([*AGENTS, *SPECIAL])}; repeatable or comma-separated")
    ap.add_argument("--project", metavar="DIR", help="install into this repository instead of user-wide")
    ap.add_argument("--uninstall", action="store_true", help="remove the skill instead")
    ap.add_argument("--dry-run", action="store_true", help="show what would happen")
    ap.add_argument("--force", action="store_true",
                    help="replace or remove a copy this installer did not create (backed up first)")
    ap.add_argument("--list", action="store_true", help="list supported agents and which were detected")
    args = ap.parse_args(argv)

    if args.list or not args.agent:
        found = set(detect(home))
        print("Supported agents (user folder | project folder):")
        for a in AGENTS.values():
            mark = "detected" if a.key in found else ""
            print(f"  {a.key:<9} {a.label:<58} ~/{a.user_dir:<26} {a.project_dir:<18} {mark}")
        if not args.agent:
            print("\nChoose with --agent, for example: --agent auto   or   --agent codex --agent claude")
        return 0 if args.list else 2

    try:
        agents = resolve_agents(args.agent, home)
    except ValueError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    if not agents:
        print("error: no supported agents detected; name them with --agent", file=sys.stderr)
        return 2

    project = Path(args.project).resolve() if args.project else None
    failures = 0
    for dest, served in target_dirs(agents, home, project).items():
        try:
            if args.uninstall:
                action = uninstall(dest, args.dry_run, args.force)
            else:
                action = install(dest, args.dry_run, args.force)
        except (RuntimeError, OSError) as exc:
            failures += 1
            print(f"error: {exc}", file=sys.stderr)
            continue
        prefix = "[dry run] " if args.dry_run else ""
        names = ", ".join(a.label for a in served)
        print(f"{prefix}{action}: {dest}  ({names})")

    if not args.uninstall and not failures and not args.dry_run:
        print("\nRestart the agent (or start a new session), then ask it to \"set up my job search\".")
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
