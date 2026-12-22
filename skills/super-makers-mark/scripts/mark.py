"""Render or transform a reviewed Markdown snapshot on stdout only."""
import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

HOSTS = {
    "chatgpt-desktop": "ChatGPT Desktop",
    "codex-cli": "Codex CLI",
    "zcode": "ZCode",
    "antigravity-desktop": "Antigravity Desktop",
    "pi": "Pi",
}
OPEN = b"<!-- azhou-makers-mark:v1 -->"
CLOSE = b"<!-- /azhou-makers-mark:v1 -->"


def footer(hub=False, origin=None):
    parts = ["Azhou AI Hub"] if hub else []
    if origin is not None:
        parts.append("AI assistance: " + HOSTS[origin])
    return " · ".join(parts).encode()


SVG_NS = "http://www.w3.org/2000/svg"
PALETTE = {"light": ("#1f2328", "#475467"), "dark": ("#e6edf3", "#a4b1bf")}


def svg_badge(line, theme="light"):
    """Return a self-contained, static SVG from the same verified label."""
    if not line:
        return b""
    ET.register_namespace("", SVG_NS)
    def tag(name):
        return f"{{{SVG_NS}}}{name}"
    label = line.decode()
    width = 28 + 8 * len(label)
    root = ET.Element(tag("svg"), {"width": str(width), "height": "22",
                      "viewBox": f"0 0 {width} 22", "role": "img", "aria-labelledby": "label"})
    ET.SubElement(root, tag("title"), {"id": "label"}).text = label
    source = Path(__file__).resolve().parents[1] / "assets" / "makers-mark.svg"
    fox = ET.fromstring(source.read_bytes())
    fox.attrib.update({"x": "0", "y": "3", "width": "16", "height": "16", "aria-hidden": "true"})
    root.append(fox)
    ink, muted = PALETTE[theme]
    text = ET.SubElement(root, tag("text"), {
        "x": "23", "y": "15", "fill": ink, "font-family": "system-ui, sans-serif",
        "font-size": "12",
    })
    if label.startswith("Azhou AI Hub"):
        ET.SubElement(text, tag("tspan"), {"font-weight": "600"}).text = "Azhou AI Hub"
        tail = label.removeprefix("Azhou AI Hub")
        if tail:
            ET.SubElement(text, tag("tspan"), {"fill": muted, "xml:space": "preserve"}).text = tail
    else:
        text.text = label
    return ET.tostring(root, encoding="utf-8") + b"\n"


def block(line, newline):
    return newline * 2 + newline.join((OPEN, line, CLOSE, b""))


# Previously emitted marks can still be recognised and removed; this is not
# an active origin choice and cannot be used to issue a new credit.
VALID = {footer(hub, origin) for hub in (False, True) for origin in (None, *HOSTS)} | {
    b"AI assistance: Claude Code",
    b"Azhou AI Hub " + "·".encode() + b" AI assistance: Claude Code",
}
VALID.discard(b"")
BLOCKS = tuple(block(line, nl) for line in VALID for nl in (b"\n", b"\r\n"))


def transform(document, action, line=b""):
    if OPEN in document or CLOSE in document:
        for suffix in BLOCKS:
            if document.endswith(suffix) and document.count(OPEN) == document.count(CLOSE) == 1:
                original = document[:-len(suffix)]
                if action == "remove":
                    return original
                if line and suffix == block(line, b"\r\n" if b"\r\n" in suffix else b"\n"):
                    return document
                raise ValueError("An existing mark has different attribution. Remove it explicitly before adding another.")
        raise ValueError("Conflicting or modified mark; no changes proposed.")
    if action == "remove" or not line:
        return document
    nl = b"\r\n" if b"\r\n" in document and b"\n" not in document.replace(b"\r\n", b"") else b"\n"
    return document + block(line, nl)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("preview", "add", "remove"))
    parser.add_argument("--hub-participated", action="store_true", help="Assert actual Hub participation in this artifact.")
    parser.add_argument("--declared-origin", choices=tuple(HOSTS), help="Assert a verified contributor to this artifact, not the active host.")
    parser.add_argument("--reviewed-markdown", action="store_true", help="Required to transform a reviewed editable Markdown snapshot on stdin.")
    parser.add_argument("--format", choices=("text", "svg"), default="text", help="SVG is opt-in and preview-only.")
    parser.add_argument("--theme", choices=tuple(PALETTE), default="light", help="Choose colors for the destination's background.")
    args = parser.parse_args()
    if args.format == "svg" and args.action != "preview":
        parser.error("SVG is supported for preview only; document transformations use text.")
    line = footer(args.hub_participated, args.declared_origin)
    if args.action == "preview":
        if line:
            sys.stdout.buffer.write(svg_badge(line, args.theme) if args.format == "svg" else line + b"\n")
        return
    if not args.reviewed_markdown:
        parser.error("add/remove requires a reviewed editable Markdown snapshot")
    try:
        sys.stdout.buffer.write(transform(sys.stdin.buffer.read(), args.action, line))
    except ValueError as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
