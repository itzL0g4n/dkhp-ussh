"""Build minified static assets from web/src into web/static without sourcemaps."""
from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "web" / "src"
OUT = ROOT / "web" / "static"


def minify_html(text: str) -> str:
    text = re.sub(r"<!--.*?-->", "", text, flags=re.S)
    text = re.sub(r">\s+<", "><", text)
    text = re.sub(r"\s{2,}", " ", text)
    return text.strip()


def minify_css(text: str) -> str:
    text = re.sub(r"/\*.*?\*/", "", text, flags=re.S)
    text = re.sub(r"\s+", " ", text)
    text = re.sub(r"\s*([{}:;,>])\s*", r"\1", text)
    text = text.replace(";}", "}")
    return text.strip()


def strip_js_comments(code: str) -> str:
    """Safely strip // and /* */ comments while preserving strings & template literals."""
    out: list[str] = []
    i = 0
    n = len(code)
    while i < n:
        ch = code[i]
        nxt = code[i + 1] if i + 1 < n else ""
        if ch in ("'", '"', "`"):
            quote = ch
            out.append(ch)
            i += 1
            while i < n:
                c = code[i]
                out.append(c)
                if c == "\\" and i + 1 < n:
                    i += 1
                    out.append(code[i])
                elif c == quote:
                    i += 1
                    break
                i += 1
            continue
        if ch == "/" and nxt == "/":
            i += 2
            while i < n and code[i] != "\n":
                i += 1
            continue
        if ch == "/" and nxt == "*":
            i += 2
            while i + 1 < n and not (code[i] == "*" and code[i + 1] == "/"):
                i += 1
            i += 2
            continue
        out.append(ch)
        i += 1
    return "".join(out)


def minify_js(text: str) -> str:
    cleaned = strip_js_comments(text)
    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    return "\n".join(lines) + "\n"


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for map_file in OUT.rglob("*.map"):
        map_file.unlink()

    (OUT / "index.html").write_text(minify_html((SRC / "index.html").read_text("utf-8")), encoding="utf-8")
    (OUT / "styles.css").write_text(minify_css((SRC / "styles.css").read_text("utf-8")), encoding="utf-8")
    (OUT / "app.js").write_text(minify_js((SRC / "app.js").read_text("utf-8")), encoding="utf-8")

    for name in ("index.html", "styles.css", "app.js"):
        s_len = len((SRC / name).read_bytes())
        o_len = len((OUT / name).read_bytes())
        print(f"Built {name}: {s_len} -> {o_len} bytes")


if __name__ == "__main__":
    main()
