"""Build the two public HTML pages from the app's policy and brand assets."""

import hashlib
import re
import shutil
from html import escape
from pathlib import Path
from urllib.parse import urljoin, urlsplit


REPOSITORY = "https://github.com/TinkerNorth/trivia-android"
CUSTOM_DOMAIN = "trivia.tinkernorth.com"
INLINE = re.compile(r"\[([^\]]+)\]\(([^)]+)\)|`([^`]+)`|\*\*([^*]+)\*\*|\*([^*]+)\*")


def inline(source: str) -> str:
    result = []
    cursor = 0
    for match in INLINE.finditer(source):
        result.append(escape(source[cursor:match.start()]))
        label, link, code, strong, emphasis = match.groups()
        if link is not None:
            parsed = urlsplit(link)
            if parsed.scheme not in ("https", "http", "mailto", "") or (not parsed.scheme and parsed.netloc):
                raise ValueError(f"Unsupported policy link: {link}")
            if not parsed.scheme and not link.startswith("#"):
                link = urljoin(f"{REPOSITORY}/blob/main/", link)
            result.append(f'<a href="{escape(link, quote=True)}">{inline(label)}</a>')
        elif code is not None:
            result.append(f"<code>{escape(code)}</code>")
        elif strong is not None:
            result.append(f"<strong>{inline(strong)}</strong>")
        else:
            result.append(f"<em>{inline(emphasis)}</em>")
        cursor = match.end()
    result.append(escape(source[cursor:]))
    return "".join(result)


def policy_table(lines: list[str], heading: str) -> str:
    cells = [line.strip().strip("|").split("|") for line in lines]
    if len(cells) < 3 or not all(re.fullmatch(r"\s*:?-{3,}:?\s*", cell) for cell in cells[1]):
        raise ValueError("Expected a policy table with a header and separator")
    if any(len(row) != len(cells[0]) for row in cells):
        raise ValueError("Inconsistent policy table width")
    headers = "".join(f'<th scope="col">{inline(c.strip())}</th>' for c in cells[0])
    rows = ["<tr>" + "".join(f"<td>{inline(c.strip())}</td>" for c in row) + "</tr>" for row in cells[2:]]
    return (f'<div class="table-scroll" role="region" aria-label="{escape(heading, quote=True)}" tabindex="0">'
            f"<table><thead><tr>{headers}</tr></thead><tbody>{''.join(rows)}</tbody></table></div>")


def policy_html(markdown: str) -> str:
    """Render the paragraphs, emphasis, links, tables and lists used by the policy."""
    output = []
    heading = ""
    for block in re.split(r"\n\s*\n", markdown.strip()):
        lines = block.splitlines()
        title = re.fullmatch(r"(#{1,6}) (.+)", block)
        if title:
            level = len(title[1])
            heading = title[2]
            output.append(f"<h{level}>{inline(heading)}</h{level}>")
        elif block == "---":
            output.append("<hr>")
        elif block.startswith("|"):
            output.append(policy_table(lines, heading))
        elif block.startswith("- "):
            items = []
            for line in lines:
                if line.startswith("- "):
                    items.append(line[2:].strip())
                elif line.startswith("  "):
                    items[-1] += " " + line.strip()
                else:
                    raise ValueError(f"Unexpected list continuation: {line}")
            output.append("<ul>" + "".join(f"<li>{inline(item)}</li>" for item in items) + "</ul>")
        else:
            if any(re.match(r"^(?:#{1,6} |`{3}|>{1,3} |\d+\. |[-|] )", line) for line in lines):
                raise ValueError("Unsupported policy paragraph structure")
            output.append("<p>" + inline(" ".join(line.strip() for line in lines)) + "</p>")
    return "\n".join(output)


CSS = """
:root { color-scheme: light dark; --paper: #eceff4; --ink: #2e3440; --link: #35566b; --rule: #a4adba; --panel: #e5e9f0; }
@media (prefers-color-scheme: dark) {
  :root { --paper: #2e3440; --ink: #eceff4; --link: #88c0d0; --rule: #667387; --panel: #3b4252; }
}
* { box-sizing: border-box; }
body { margin: 0; background: var(--paper); color: var(--ink); font: 1.0625rem/1.65 Inter, system-ui, sans-serif; }
header, main { max-width: 55rem; margin: auto; padding-inline: clamp(1rem, 5vw, 3rem); }
header { padding-block: 1.1rem; border-bottom: 1px solid var(--rule); }
main { padding-block: 2rem 4rem; }
h1, h2, h3 { line-height: 1.22; text-wrap: balance; }
h1 { font-size: clamp(2rem, 6vw, 3.25rem); margin: 0 0 1.5rem; letter-spacing: -.035em; }
h2 { font-size: 1.55rem; margin-top: 2.5rem; }
h3 { font-size: 1.2rem; margin-top: 2rem; }
p, ul { margin: 0 0 1.25rem; }
ul { padding-inline-start: 1.5rem; }
li + li { margin-top: .6rem; }
a { color: var(--link); text-underline-offset: .18em; }
a:focus-visible, .table-scroll:focus-visible { outline: 3px solid var(--link); outline-offset: 3px; }
p, li, td, th { overflow-wrap: anywhere; }
code { font: .91em ui-monospace, monospace; }
hr { border: 0; border-top: 1px solid var(--rule); margin: 2rem 0; }
.table-scroll { overflow-x: auto; margin: 1.25rem 0; }
table { width: 100%; border-collapse: collapse; font-size: .925rem; }
th, td { border: 1px solid var(--rule); padding: .65rem; text-align: start; vertical-align: top; }
th { background: var(--panel); }
th:first-child { width: 29%; }
@media (max-width: 36rem) { table { min-width: 35rem; } }
nav ul { margin: 0; list-style: none; padding: 0; }
nav li + li { margin-top: .65rem; }
"""


def page(title: str, body: str, font_urls: list[tuple[int, str]], prefix: str) -> str:
    faces = "\n".join(
        f"@font-face {{ font-family: Inter; font-style: normal; font-weight: {weight}; "
        f"font-display: swap; src: url('{prefix}{path}') format('truetype'); }}"
        for weight, path in font_urls
    )
    return f"""<!doctype html>
<html lang="en"><head>
<meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(title)}</title>
<style>{faces}
{CSS}</style></head><body>
<header><a href="{prefix or './'}">TinkerNorth</a></header>
<main>{body}</main></body></html>
"""


def write_pages(android_root: Path, dist: Path) -> None:
    media = dist / "v1" / "media"
    licenses = dist / "licenses"
    privacy = dist / "privacy"
    for folder in (media, licenses, privacy):
        folder.mkdir(parents=True, exist_ok=True)
    fonts = android_root / "app/src/main/res/font"
    font_urls = []
    for weight, name in ((400, "regular"), (700, "bold")):
        font = (fonts / f"inter_{name}.ttf").read_bytes()
        digest = hashlib.sha256(font).hexdigest()[:16]
        dest = media / f"inter-{name}-{digest}.ttf"
        dest.write_bytes(font)
        font_urls.append((weight, dest.relative_to(dist).as_posix()))
    notices = android_root / "app/src/main/assets/licenses"
    shutil.copyfile(notices / "fonts/Inter-OFL.txt", licenses / "Inter-OFL.txt")
    shutil.copyfile(notices / "nord/Nord-MIT.txt", licenses / "Nord-MIT.txt")
    content_fonts = Path(__file__).resolve().parents[1] / "assets/fonts"
    for notice in sorted(content_fonts.glob("*-OFL.txt")):
        shutil.copyfile(notice, licenses / notice.name)
    content_licenses = Path(__file__).resolve().parents[1] / "assets/licenses"
    if content_licenses.is_dir():
        for notice in sorted(content_licenses.glob("*.txt")):
            shutil.copyfile(notice, licenses / notice.name)
    body = policy_html((android_root / "PRIVACY.md").read_text(encoding="utf-8"))
    (privacy / "index.html").write_text(page("Trivia Android privacy policy", body, font_urls, "../"), encoding="utf-8")
    home = f"""<h1>Movie night trivia</h1>
<p>Trivia packs for the TinkerNorth Android TV app. Choose a pack on your Android TV or Google TV to play.</p>
<nav aria-label="Trivia resources"><ul>
<li><a href="v1/catalog.json">Pack catalog (JSON)</a></li>
<li><a href="privacy/">Privacy policy</a></li>
<li><a href="CREDITS.md">Content credits</a></li>
<li><a href="{REPOSITORY}">Android app on GitHub</a></li>
</ul></nav>"""
    (dist / "index.html").write_text(page("Movie night trivia · TinkerNorth", home, font_urls, ""), encoding="utf-8")
    (dist / ".nojekyll").write_text("", encoding="utf-8")
    (dist / "CNAME").write_text(f"{CUSTOM_DOMAIN}\n", encoding="utf-8")
