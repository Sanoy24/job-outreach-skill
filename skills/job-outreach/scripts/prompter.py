"""One offline page that scrolls a spoken script at speaking speed, to read from while recording.

python prompter.py intro.md [more.md ...] [-o prompter.html] [--wpm 140] [--open]

The words are what follows "## Script", up to the next "## " heading; a file without that heading is
read whole, minus its "# " title. Several files go on one page in the order given, each with the time
limit from its "- Limit:" line, if it has one. Nothing is sent.
"""

from __future__ import annotations

import argparse
import html
import re
import sys
import webbrowser
from collections.abc import Sequence
from pathlib import Path

from intro_script import read_limit
from ui import utf8_output

SLOWEST, FASTEST = 60, 260  # words a minute

PAGE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; \
script-src 'unsafe-inline'">
<title>Prompter: $title</title>
<style>
body { margin: 0; background: #111; color: #f2f2f2; font-family: system-ui, sans-serif; }
header { position: fixed; top: 0; left: 0; right: 0; z-index: 2; background: #1c1c1c; padding: 8px 12px;
  display: flex; flex-wrap: wrap; gap: 8px 16px; align-items: center; font-size: 15px; }
button { font: inherit; background: #333; color: inherit; border: 1px solid #666; border-radius: 6px;
  padding: 4px 12px; cursor: pointer; }
.note { color: #aaa; font-size: 13px; }
main { max-width: 22em; margin: 0 auto; padding: 35vh 24px 65vh; font-size: 40px; line-height: 1.5; }
main.mirror { transform: scaleX(-1); }
h2 { font-size: .6em; font-weight: normal; color: #8ab4f8; margin: 0; }
.limit { font-size: .45em; color: #aaa; margin: 0 0 .5em; }
section + section { margin-top: 3em; }
p { margin: 0 0 .8em; overflow-wrap: break-word; }
.line { position: fixed; left: 0; right: 0; top: 35vh; border-top: 2px solid #e8a33d; opacity: .6;
  pointer-events: none; }
</style>
</head>
<body data-words="$words" data-wpm="$wpm">
<header>
<button id="play">Start</button>
<span><button id="slower" aria-label="Slower">&minus;</button> <output id="speed">$wpm</output> words a minute
<button id="faster" aria-label="Faster">+</button></span>
<span>Text <button id="smaller" aria-label="Smaller text">A&minus;</button>
<button id="bigger" aria-label="Bigger text">A+</button></span>
<button id="top">To the top</button>
<button id="mirror" aria-pressed="false">Mirror</button>
<span>About <output id="time">$time</output> in all</span>
<span class="note">Space: start or pause. Arrows: speed. + and &minus;: text size. Home: top.
Nothing is uploaded or recorded.</span>
</header>
<div class="line"></div>
<main id="text">
$sections
</main>
<script>
const $$ = id => document.getElementById(id);
const main = $$("text"), words = Number(document.body.dataset.words);
let wpm = Number(document.body.dataset.wpm), size = 40, playing = false, at = 0, shown = 0, last = 0;

/* From the first line on the reading line to the last line leaving it. */
const distance = () => {
  const style = getComputedStyle(main);
  return main.offsetHeight - parseFloat(style.paddingTop) - parseFloat(style.paddingBottom);
};
const go = y => { at = y; window.scrollTo(0, y); shown = window.scrollY; };

function play(on) {
  playing = on;
  $$("play").textContent = on ? "Pause" : "Start";
  if (!on) return;
  if (window.scrollY >= distance() - 1) go(0); else at = shown = window.scrollY;
  last = performance.now();
  requestAnimationFrame(step);
}
function step(now) {
  if (!playing) return;
  if (Math.abs(window.scrollY - shown) > 2) at = window.scrollY; /* scrolled by hand */
  const seconds = words * 60 / wpm, end = distance();
  go(Math.min(end, at + end * Math.max(0, now - last) / 1000 / seconds));
  last = now;
  if (at >= end) play(false); else requestAnimationFrame(step);
}
function speed(by) {
  wpm = Math.min($fastest, Math.max($slowest, wpm + by));
  const seconds = Math.round(words * 60 / wpm);
  $$("speed").textContent = wpm;
  $$("time").textContent = Math.floor(seconds / 60) + ":" + String(seconds % 60).padStart(2, "0");
}
function resize(by) {
  const place = window.scrollY / distance();
  size = Math.min(96, Math.max(20, size + by));
  main.style.fontSize = size + "px";
  go(place * distance());
}

const actions = {
  play: () => play(!playing), slower: () => speed(-5), faster: () => speed(5),
  smaller: () => resize(-4), bigger: () => resize(4), top: () => { play(false); go(0); },
  mirror: () => $$("mirror").setAttribute("aria-pressed", main.classList.toggle("mirror"))
};
for (const [id, act] of Object.entries(actions))
  $$(id).addEventListener("click", event => { act(); if (event.detail) event.currentTarget.blur(); });

const keys = {
  " ": "play", ArrowUp: "faster", ArrowRight: "faster", ArrowDown: "slower", ArrowLeft: "slower",
  "+": "bigger", "=": "bigger", "-": "smaller", Home: "top"
};
document.addEventListener("keydown", event => {
  if (event.ctrlKey || event.metaKey || event.altKey || !(event.key in keys)) return;
  if (event.key === " " && event.target.tagName === "BUTTON") return;
  event.preventDefault();
  actions[keys[event.key]]();
});
</script>
</body>
</html>
"""


def read_script(path: str) -> tuple[str, list[str]]:
    """The file's title and the paragraphs to say aloud."""
    file = Path(path)
    text = file.read_text(encoding="utf-8-sig")
    heading = re.match(r"\s*#[ \t]+(.+)", text)
    title = re.sub(r"^Intro:\s*", "", heading.group(1).strip()) if heading else file.stem
    found = re.search(r"^##[ \t]+Script[ \t]*$", text, re.MULTILINE)
    if found:
        body = re.split(r"^## ", text[found.end():], maxsplit=1, flags=re.MULTILINE)[0]
    else:
        body = text[heading.end():] if heading else text
    paragraphs = [" ".join(block.split()) for block in re.split(r"\n\s*\n", body) if block.strip()]
    if not paragraphs:
        raise ValueError(f"{path}: no words to read")
    return title, paragraphs


def clock(seconds: int) -> str:
    return f"{seconds // 60}:{seconds % 60:02d}"


def build(scripts: list[tuple[str, list[str]]], wpm: int = 140, limits: Sequence[int | None] = ()) -> str:
    """The whole page for the (title, paragraphs) pairs. `limits` are their seconds, None where not given."""
    words = sum(len(p.split()) for _, paragraphs in scripts for p in paragraphs)
    limits = limits or [None] * len(scripts)
    sections = "\n".join(
        "<section>\n<h2>" + html.escape(title) + "</h2>\n"
        + (f'<div class="limit">Limit: {limit} s</div>\n' if limit is not None else "")
        + "\n".join(f"<p>{html.escape(p)}</p>" for p in paragraphs) + "\n</section>"
        for (title, paragraphs), limit in zip(scripts, limits, strict=True))
    values = {"title": html.escape("; ".join(title for title, _ in scripts)), "sections": sections,
              "words": str(words), "wpm": str(wpm), "time": clock(round(words * 60 / wpm)),
              "slowest": str(SLOWEST), "fastest": str(FASTEST)}
    # one pass, so a "$words" typed in a script stays as written; "$$" is the page's own "$"
    return re.sub(r"\$(\$|[a-z]+)", lambda m: values.get(m.group(1), "$"), PAGE)


def speaking_speed(value: str) -> int:
    wpm = int(value)
    if not SLOWEST <= wpm <= FASTEST:
        raise argparse.ArgumentTypeError(f"words a minute must be {SLOWEST} to {FASTEST}")
    return wpm


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(description="Make an offline page that scrolls a script while you record.")
    p.add_argument("scripts", nargs="+", metavar="intro.md", help="script files, shown in this order")
    p.add_argument("-o", "--output", help="the page to write (default: prompter.html next to the first file)")
    p.add_argument("--wpm", type=speaking_speed, default=140, help="words a minute (default: %(default)s)")
    p.add_argument("--open", action="store_true", help="open the page in your browser")
    return p


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    utf8_output()
    output = Path(args.output) if args.output else Path(args.scripts[0]).with_name("prompter.html")
    try:
        if output.resolve() in {Path(path).resolve() for path in args.scripts}:
            raise ValueError(f"{output} is one of the scripts; choose another -o")
        scripts = [read_script(path) for path in args.scripts]
        limits = [read_limit(Path(path).read_text(encoding="utf-8-sig"), None) for path in args.scripts]
        page = build(scripts, args.wpm, limits)
        output.write_text(page, encoding="utf-8")
    except (OSError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2
    print(f"Written: {output}")
    if args.open:
        webbrowser.open(output.resolve().as_uri())
    return 0


if __name__ == "__main__":
    sys.exit(main())
