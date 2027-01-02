"""Look through take-home code for known tricks before opening it. Reads files only: nothing from the project is run,
imported or unpacked to disk, and nothing is fetched."""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import zipfile
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import injection
from ui import Ui, utf8_output

MAX_FILE_BYTES = 2_000_000
MAX_TOTAL_BYTES = 200_000_000
LONG_LINE = 1000
PER_FILE = 5  # the same reason is listed at most this often for one file

NOTHING = "No known tricks found"
CAVEAT = "This does not mean the code is safe: only the tricks this script knows are looked for."

PROGRAMS = {"exe", "dll", "node", "so", "dylib", "scr", "com", "msi", "jar", "apk", "dmg", "bin", "lnk"}
ARCHIVES = {"zip", "tar", "gz", "tgz", "bz2", "xz", "7z", "rar", "asar"}
MAGIC = (b"MZ\x90\x00", b"\x7fELF", b"\xcf\xfa\xed\xfe", b"\xce\xfa\xed\xfe", b"\xca\xfe\xba\xbe")
SOURCE = {"js", "mjs", "cjs", "jsx", "ts", "tsx", "py", "pyw", "sh", "bash", "ps1", "psm1", "bat", "cmd", "php",
          "rb", "go", "rs", "java", "kt", "cs", "lua", "pl", "vue", "svelte"}
SCRIPTS = {"sh", "bash", "zsh", "ps1", "psm1", "bat", "cmd", "command", "mk"}
DOCS = {"md", "markdown", "txt", "rst", "adoc"}
LOCKS = {"package-lock.json", "yarn.lock", "pnpm-lock.yaml", "poetry.lock", "composer.lock", "cargo.lock"}
# npm runs these by itself on "npm install".
INSTALL_HOOKS = ("preinstall", "install", "postinstall", "preprepare", "prepare", "postprepare", "prepublish")


def rx(*patterns: str) -> re.Pattern:
    return re.compile("|".join(patterns), re.IGNORECASE)


DOWNLOAD_RUN = rx(
    r"\b(?:curl|wget)\b[^\n]{0,500}?(?<!\|)\|(?!\|)\s*(?:sudo\s+(?:-E\s+)?)?(?:/(?:usr/)?bin/)?"
    r"(?:(?:ba|z|da|k)?sh|cmd|python3?(?!\s+-m\b)|node|perl|ruby|pwsh|powershell)(?![-.\w])",
    r"\b(?:iwr|irm|curl|wget|Invoke-WebRequest|Invoke-RestMethod)\b[^\n]{0,500}?\|\s*(?:iex|Invoke-Expression)\b",
    r"\b(?:iex|Invoke-Expression)\b[^\n]{0,200}?\b(?:DownloadString|Invoke-WebRequest|Invoke-RestMethod|iwr|irm)\b",
    r"\b(?:(?:ba|z)?sh\s+(?:-c\s+)?[\"']?(?:<\(|\$\()|eval\s+[\"']?\$\()\s*(?:curl|wget)\b",
    r"\b(?:curl|wget)\b[^\n]{0,500}?(?:&&|;)\s*(?:chmod\s+\+x\b|(?:(?:ba|z)?sh|node|python3?)\s+[\w./\\-]+)",
    r"\bcertutil\b[^\n]{0,100}?-urlcache", r"\bbitsadmin\b[^\n]{0,100}?/transfer",
    r"\bpowershell(?:\.exe)?\b[^\n]{0,200}?\s-(?:e|ec|enc|encodedcommand)\s+[A-Za-z0-9+/=]{16,}")

RUN_TEXT = rx(r"(?<![.\w$])eval\s*\(", r"\bnew\s+Function\s*\(", r"\bFunction\.constructor\b",
              r"(?<![.\w$])exec(?:Sync|File|FileSync)?\s*\(", r"\brunIn(?:New|This)Context\s*\(")
BASE64_DECODE = rx(r"\batob\s*\(", r"\bb64decode\s*\(", r"\bBuffer\.from\s*\([^\n]{0,200}?[\"']base64[\"']",
                   r"\bFromBase64String\b", r"\bbase64\s+(?:-d|--decode)\b")
FETCH = rx(r"\bfetch\s*\(", r"\baxios\s*[.(]", r"\bhttps?\.(?:get|request)\s*\(", r"\brequests\.(?:get|post)\s*\(",
           r"\burlopen\s*\(")

# Looked for in code and settings, not in documents.
CODE_RULES = [
    (RUN_TEXT, "Runs text as code, so what it does cannot be seen from the line itself."),
    (rx(r"\bchild_process\b", r"\bsubprocess\.\w+\s*\(", r"\bos\.(?:system|popen)\s*\("),
     "Starts other programs on your computer."),
    (rx(r"\bdetached\s*:\s*true\b", r"\bwindowsHide\s*:\s*true\b"), "Starts a program hidden or in the background."),
    (rx(r"Local Extension Settings", r"nkbihfbeogaeaoehlefnkodbefgpgknn", r"\bLogin Data\b", r"BraveSoftware",
        r"Chrome[\\/]+User Data", r"Firefox[\\/]+Profiles", r"\bwallet\.dat\b", r"\bexodus\.wallet\b",
        r"\.config[\\/]+solana", r"\blogin\.keychain", r"\.kdbx\b", r"\b1password\b"),
     "Names a place where browsers, wallets or password managers keep secrets."),
    (rx(r"\bid_(?:rsa|ed25519)\b", r"[\"'/\\]\.ssh\b"), "Names your SSH keys."),
    (rx(r"\b(?:readFile(?:Sync)?|createReadStream|copyFile(?:Sync)?|open)\s*\([^)\n]{0,200}?[\"'/\\]\.env\b"),
     "Reads a .env file, where keys and passwords are often kept."),
    (rx(r"\bclipboardy\b", r"\bpbpaste\b", r"\bGet-Clipboard\b", r"\bnode-global-key-listener\b",
        r"\bscreenshot-desktop\b"), "Can read your clipboard, keys or screen."),
]
# Looked for in every text file.
ANY_RULES = [
    (rx(r"\b(?:short\.gy|bit\.ly|tinyurl\.com|is\.gd|rb\.gy|cutt\.ly)/"),
     "A short link hides where it really goes."),
    (rx(r"\bnode\s+(?:\.[\\/])?[\w./\\-]+\.(?:woff2?|ttf|otf|eot|png|jpe?g|gif|ico|svg|dat)\b"),
     "Runs a file named like a font or picture as code."),
]

RUN_ON_OPEN = re.compile(r'"runOn"\s*:\s*"folderOpen"')
COMMAND_KEY = re.compile(r'"(?:command|args)"\s*:')
CONTAINER_COMMAND = re.compile(r'"(?:initialize|onCreate|updateContent|postCreate|postStart|postAttach)Command"\s*:')
VSCODE_SETTING = rx(r'"task\.allowAutomaticTasks"\s*:\s*(?:"on"|true)',
                    r'"terminal\.integrated\.(?:shell|shellArgs|automationProfile|profiles)\.')
IDEA_STARTUP = re.compile(r"ProjectStartup|StartupTasks|<TaskOptions\b")
GIT_CONFIG = re.compile(r"^\s*(?:\[[^\]\n]*\]\s*)?(?:(?:fsmonitor|hooksPath|sshCommand|clean|smudge|process|textconv|pager|editor|"
                        r"askPass|helper|gitProxy|external|driver|path)\s*=|[\w-]+\s*=\s*[\"']?!)", re.IGNORECASE)
MEDIA = {"png", "jpg", "jpeg", "gif", "webp", "avif", "bmp", "ico", "icns", "tif", "tiff", "psd", "woff", "woff2", "ttf", "otf",
         "eot", "mp3", "mp4", "m4a", "wav", "ogg", "webm", "mov", "avi", "pdf", "doc", "docx", "xls", "xlsx", "ppt", "pptx",
         "sqlite", "sqlite3", "db", "parquet", "npy", "pkl", "pyc", "wasm", "glb"}
SETUP_PY = re.compile(r"\bsubprocess\b|\bos\.(?:system|popen)\b|\bcmdclass\b|(?<![.\w])(?:eval|exec)\s*\(")
PYPROJECT = re.compile(r"^\s*backend-path\s*=|^\s*\[tool\.(?:hatch\.build(?:\.targets\.\w+)?\.hooks|poetry\.build)\b")
PACKAGE_MANAGER = re.compile(r"^\s*(?:yarnPath|script-shell|node-options)\s*[:=]")

LONG_SPACES = re.compile(r"(?<![^\S\n])[^\S\n]{100,}(?=\S)")
BASE64_BLOB = re.compile(r"[A-Za-z0-9+/]{300,}={0,2}")
BASE64_URL = re.compile(r"aHR0c(?:HM6Ly|DovL)[A-Za-z0-9+/]*={0,2}")  # "https://" or "http://" in base64
SCRAMBLED_NAME = re.compile(r"\b_0x[0-9a-f]{4,}\b")


def _starts_itself(parts: list[str]) -> bool:
    """A settings file, hook or build file that can run something without being opened."""
    base, folders = parts[-1], parts[:-1]
    return (bool({".husky", ".vscode", ".devcontainer", ".idea"} & set(folders))
            or ".git" in folders and ("hooks" in folders or base == "config")
            or base in ("makefile", "gnumakefile", "dockerfile", "package.json", "pyproject.toml", "binding.gyp",
                        ".npmrc", ".yarnrc", ".yarnrc.yml", ".devcontainer.json")
            or base.endswith(".code-workspace"))


def _joined(lines: list[str]) -> list[tuple[int, str]]:
    """The lines with those a shell reads as one put together, each with the number it starts on."""
    out: list[tuple[int, str]] = []
    start, parts = 0, []
    for number, line in enumerate(lines, 1):
        start = start if parts else number
        parts.append(line.rstrip("\\`^ \t") if re.search(r"(?:\\|\s[`^])\s*$", line) else line)
        if parts[-1] is line:
            out.append((start, " ".join(parts)))
            parts = []
    return out + ([(start, " ".join(parts))] if parts else [])


class Scan:
    def __init__(self) -> None:
        self.findings: list[dict] = []
        self.skipped: list[str] = []
        self.read = 0
        self._seen: set[tuple] = set()
        self._count: dict[tuple, int] = {}

    def add(self, file: str, line: int | None, kind: str, quote: str, why: str) -> None:
        if (file, line, kind) in self._seen or self._count.get((file, why), 0) >= PER_FILE:
            return
        self._seen.add((file, line, kind))
        self._count[file, why] = self._count.get((file, why), 0) + 1
        self.findings.append({"file": file, "line": line, "kind": kind, "quote": quote, "why": why})

    def skip(self, file: str, reason: str) -> None:
        self.skipped.append(f"{injection.show(file)}: {reason}")

    def file(self, name: str, size: int, read) -> None:
        """One file: `name` is its path in the project, `read()` returns its first MAX_FILE_BYTES + 1 bytes."""
        parts = name.lower().split("/")
        base, ext = parts[-1], parts[-1].rpartition(".")[2] if "." in parts[-1] else ""
        if ext in PROGRAMS:
            self.add(name, None, "binary", injection.show(base), "A compiled program that cannot be read as code.")
            return
        if ext in ARCHIVES:
            self.add(name, None, "binary", injection.show(base), "An archive inside the project; it was not opened.")
            return
        if size > MAX_FILE_BYTES:
            self.skip(name, f"not read, over {MAX_FILE_BYTES // 1_000_000} MB")
            return
        if self.read + size > MAX_TOTAL_BYTES:
            self.skip(name, "not read, the project is too large")
            return
        try:
            data = read()
        except (OSError, RuntimeError, NotImplementedError, EOFError, zipfile.BadZipFile, zlib.error) as exc:
            self.skip(name, f"could not be read ({type(exc).__name__})")  # RuntimeError: an encrypted zip entry
            return
        if len(data) > MAX_FILE_BYTES:
            self.skip(name, f"not read, over {MAX_FILE_BYTES // 1_000_000} MB")
            return
        self.read += len(data)
        if data.startswith(MAGIC):
            self.add(name, None, "binary", injection.show(base), "A compiled program that cannot be read as code.")
            return
        if data.startswith((b"\xff\xfe", b"\xfe\xff")):
            text = data.decode("utf-16", errors="replace")
        elif b"\0" in data and _starts_itself(parts):
            self.add(name, None, "hidden_text", injection.show(base),
                     "Holds a NUL byte, which makes tools take this text file for a picture and skip it.")
            text = data.replace(b"\0", b"").decode("utf-8-sig", errors="replace")
        elif b"\0" in data[:8192] and ext not in SOURCE:
            if ext not in MEDIA and ".git" not in parts[:-1]:
                self.skip(name, "not read, it is not a text file")
            return
        else:
            text = data.decode("utf-8-sig", errors="replace")
        self.text(name, parts, ext, text.replace("\r\n", "\n").replace("\r", "\n"))

    def text(self, name: str, parts: list[str], ext: str, text: str) -> None:
        base, folders = parts[-1], parts[:-1]
        lines = text.split("\n")
        is_doc = ext in DOCS
        is_script = ext in SCRIPTS or base in ("makefile", "gnumakefile", "dockerfile")

        def each(pattern: re.Pattern, kind: str, why: str) -> None:
            for number, line in enumerate(lines, 1):
                m = pattern.search(line)
                if m:
                    self.add(name, number, kind, injection.snippet(line, m.start()), why)

        def anywhere(pattern: re.Pattern, kind: str, why: str) -> None:
            """For JSON, where a value may be on the line after its key."""
            for m in pattern.finditer(text):
                self.add(name, text.count("\n", 0, m.start()) + 1, kind, injection.snippet(text, m.start()), why)

        def first_command(kind: str, why: str) -> None:
            """A file that starts by itself whatever it says."""
            for number, line in enumerate(lines, 1):
                if line.strip() and not line.lstrip().startswith("#"):
                    self.add(name, number, kind, injection.snippet(line.strip()), why)
                    return

        # Code that starts by itself.
        opens = "Runs by itself when the folder is opened in the editor and you trust it."
        tasks = (".vscode" in folders and base == "tasks.json") or ext == "code-workspace"
        if tasks and RUN_ON_OPEN.search(text):
            anywhere(RUN_ON_OPEN, "runs_on_open", opens)
            each(COMMAND_KEY, "runs_on_open", "A command in a file with a task that runs when the folder is opened.")
        if ".vscode" in folders and base == "settings.json" or ext == "code-workspace":
            anywhere(VSCODE_SETTING, "runs_on_open", "An editor setting that lets commands run without asking.")
        if base == ".devcontainer.json" or (".devcontainer" in folders and ext == "json"):
            anywhere(CONTAINER_COMMAND, "runs_on_open", "Runs by itself when the project is opened in a dev container.")
        if ".husky" in folders and "_" not in folders and not base.startswith(".") and not is_doc:
            first_command("runs_on_open", "A git hook: it runs by itself on a git command such as commit.")
        if ".git" in folders and "hooks" in folders and ext != "sample":
            first_command("runs_on_open", "A git hook: it runs by itself on a git command such as commit or checkout.")
        if ".git" in folders and base == "config":
            each(GIT_CONFIG, "runs_on_open", "A git setting that can run a program on an ordinary git command.")
        if ".idea" in folders and ext == "xml":
            each(IDEA_STARTUP, "runs_on_open", "An IDE setting that can run something when the project is opened.")

        # Code that runs on install.
        if base == "package.json":
            self.package_json(name, lines, text)
        if base == "setup.py":
            each(SETUP_PY, "install_script", "setup.py runs when the package is installed, and this line runs more.")
        if base == "pyproject.toml":
            each(PYPROJECT, "install_script", "Makes installing the package run code from the project.")
        if base == ".pnpmfile.cjs":
            first_command("install_script", "pnpm runs this file by itself on install.")
        if base == "binding.gyp":
            first_command("install_script", "npm builds this by itself on install, and the build can run commands.")
        if base in (".yarnrc", ".yarnrc.yml", ".npmrc"):
            each(PACKAGE_MANAGER, "install_script", "Changes which program the package manager runs.")
        for number, line in _joined(lines):
            if m := DOWNLOAD_RUN.search(line):
                self.add(name, number, "install_script" if is_script else "risky_call", injection.snippet(line, m.start()),
                         "Downloads something and runs it" + (", so do not paste it into a terminal." if is_doc else "."))

        # Hidden text.
        for number, line in enumerate(lines, 1):
            m = LONG_SPACES.search(line)
            if m:
                self.add(name, number, "hidden_text",
                         f"{len(m.group())} spaces, then {injection.snippet(line[m.end():])}",
                         "Text pushed far to the right, where it is easy to miss on screen.")
            i = injection._hidden_char(line)  # HIDDEN_CHAR, minus the joiners inside emoji
            if i is not None:
                self.add(name, number, "hidden_text", injection.snippet(line, i),
                         "Invisible or direction-changing characters: the code may not be what it looks like.")
        minified = ".min." in base or ".bundle." in base or bool({"dist", "build"} & set(folders))
        if ext in SOURCE and not minified:
            for number, line in enumerate(lines, 1):
                blob = BASE64_BLOB.search(line)
                if blob:
                    self.add(name, number, "hidden_text", injection.snippet(line, blob.start()),
                             "A long block of encoded text in a source file.")
                elif len(line) > LONG_LINE:
                    self.add(name, number, "hidden_text", injection.snippet(line),
                             f"A line of {len(line)} characters in a source file, as minified or disguised code has.")
        if base not in LOCKS:
            each(BASE64_URL, "hidden_text", "A web address written in base64, so it cannot be read at a glance.")
        if len(SCRAMBLED_NAME.findall(text)) >= 10:
            each(SCRAMBLED_NAME, "hidden_text", "Scrambled names like this come from tools that disguise code.")

        # Risky calls.
        for pattern, why in ANY_RULES:
            each(pattern, "risky_call", why)
        if is_doc or base in LOCKS:
            return
        if RUN_TEXT.search(text):
            each(BASE64_DECODE, "risky_call", "Decodes base64 in a file that also runs text as code.")
            each(FETCH, "risky_call", "Fetches from the network in a file that also runs text as code.")
        for pattern, why in CODE_RULES:
            each(pattern, "risky_call", why)

    def package_json(self, name: str, lines: list[str], text: str) -> None:
        try:
            scripts = json.loads(text).get("scripts") or {}
            hooks = [(key, scripts[key]) for key in INSTALL_HOOKS if key in scripts]
        except (ValueError, AttributeError, TypeError, RecursionError):
            self.skip(name, "not valid JSON, so its install scripts were not listed")
            return
        for key, command in hooks:
            declared = re.compile(rf'"{key}"\s*:')
            number = next((n for n, line in enumerate(lines, 1) if declared.search(line)), None)
            self.add(name, number, "install_script", injection.snippet(f"{key}: {command}"),
                     f"npm runs the \"{key}\" script by itself on install.")


def _skip_dir(parts: list[str]) -> str:
    """Why this folder is not read, or ""."""
    if parts[-1].lower() == "node_modules":
        return "not read (installed packages)"
    if len(parts) > 1 and parts[-2].lower() == ".git" and parts[-1].lower() == "objects":
        return "not read (git's stored objects)"
    return ""


def _scan_folder(scan: Scan, root: Path) -> None:
    real_root = os.path.realpath(root)

    def outside(path: str) -> bool:  # links and Windows junctions must not lead the reading elsewhere
        return os.path.islink(path) or not os.path.realpath(path).startswith(os.path.join(real_root, ""))

    def failed(exc: OSError) -> None:
        scan.skip(str(exc.filename), "could not be read")

    for folder, dirs, files in os.walk(root, onerror=failed):
        prefix = list(Path(folder).relative_to(root).parts)
        keep = []
        for d in sorted(dirs):
            name, reason = "/".join([*prefix, d]), _skip_dir([*prefix, d])
            if reason:
                scan.skip(name + "/", reason)
            elif outside(os.path.join(folder, d)):
                scan.skip(name + "/", "a link, not followed")
            else:
                keep.append(d)
        dirs[:] = keep
        for f in sorted(files):
            path, name = os.path.join(folder, f), "/".join([*prefix, f])
            if outside(path):
                scan.skip(name, "a link, not followed")
                continue
            if not os.path.isfile(path):
                scan.skip(name, "not an ordinary file")
                continue

            def read(path: str = path) -> bytes:
                with open(path, "rb") as handle:
                    return handle.read(MAX_FILE_BYTES + 1)

            try:
                size = os.path.getsize(path)
            except OSError:
                scan.skip(name, "could not be read")
                continue
            scan.file(name, size, read)


def _scan_zip(scan: Scan, path: Path) -> None:
    with zipfile.ZipFile(path) as archive:
        skipped: set[str] = set()
        for info in archive.infolist():
            name = info.filename.replace("\\", "/")
            parts = [p for p in name.split("/") if p not in ("", ".")]
            if info.is_dir() or not parts:
                continue
            for depth in range(1, len(parts)):
                reason = _skip_dir(parts[:depth])
                if reason:
                    folder = "/".join(parts[:depth]) + "/"
                    if folder not in skipped:
                        skipped.add(folder)
                        scan.skip(folder, reason)
                    break
            else:
                def read(info: zipfile.ZipInfo = info) -> bytes:
                    with archive.open(info) as handle:  # in memory only, never unpacked to disk
                        return handle.read(MAX_FILE_BYTES + 1)

                scan.file("/".join(parts), info.file_size, read)


def scan(path: str) -> tuple[list[dict], list[str]]:
    """(findings, what was not read). Raises ValueError when path is not a folder or a readable .zip."""
    root = Path(path)
    result = Scan()
    if path and root.is_dir():
        _scan_folder(result, root)
    elif root.is_file() and zipfile.is_zipfile(root):
        try:
            _scan_zip(result, root)
        except (OSError, zipfile.BadZipFile, NotImplementedError) as exc:
            raise ValueError(f"cannot read the zip: {exc}") from exc
    else:
        raise ValueError(f"not a folder or a .zip file: {injection.show(path)}")
    result.findings.sort(key=lambda f: (f["file"], f["line"] or 0))
    return result.findings, result.skipped


def check(path: str) -> list[dict]:
    """Each trick found: {"file", "line" (or None), "kind", "quote", "why"}."""
    return scan(path)[0]


def describe(finding: dict) -> str:
    where = injection.show(finding["file"]) + (f":{finding['line']}" if finding["line"] else "")
    return f"{finding['kind']}  {where}\n    \"{finding['quote']}\"\n    {finding['why']}"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Look through take-home code for known tricks without running it. "
                                             "Exit 1 when anything is found, 2 when the path cannot be read.")
    ap.add_argument("path", help="project folder or .zip (do not unpack or open it first)")
    ap.add_argument("--format", choices=["text", "json"], default="text")
    args = ap.parse_args(argv)
    utf8_output()
    try:
        found, skipped = scan(args.path)
    except (ValueError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    result = f"{len(found)} thing(s) to check before opening this" if found else f"{NOTHING}. {CAVEAT}"
    if args.format == "json":
        print(json.dumps({"result": result, "findings": found, "skipped": skipped}, indent=2))
    else:
        ui = Ui()
        for f in found:
            print(f"{ui.marker('warn')} {describe(f)}")
        print(result)
        for item in skipped:
            print(f"skipped {item}")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
