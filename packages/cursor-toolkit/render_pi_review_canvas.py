"""Render complete saved PR review pages as one offline HTML file."""

import argparse
from html import escape
import json
from pathlib import Path
import re
import sys


MAX_SNAPSHOT_BYTES = 8 * 1024 * 1024


def pages(value, count, key, label):
    if type(count) is not int or count < 0 or not isinstance(value, list):
        raise ValueError(f"invalid {label} snapshot")
    rows = []
    seen = set()
    for page in value:
        if not isinstance(page, list):
            raise ValueError(f"invalid {label} snapshot page")
        for item in page:
            if not isinstance(item, dict):
                raise ValueError(f"invalid {label} snapshot item")
            identity = item.get(key)
            valid = (isinstance(identity, str) and identity and identity.isprintable()
                     if key == "filename" else type(identity) is int and identity > 0)
            if not valid or identity in seen:
                raise ValueError(f"missing or repeated identity in {label} snapshot")
            seen.add(identity)
            rows.append(item)
    if len(rows) != count:
        raise ValueError(f"incomplete {label} snapshot: expected {count}, found {len(rows)}")
    return rows


def render(snapshot, assets):
    if not isinstance(snapshot, dict) or not isinstance(snapshot.get("title"), str):
        raise ValueError("invalid PR snapshot metadata")
    files = pages(snapshot.get("files"), snapshot.get("changed_files"), "filename", "file")
    comments = pages(snapshot.get("comments"), snapshot.get("review_comments"), "id", "comment")
    patches = {}
    cards = []
    for item in files:
        filename = item["filename"]
        display = escape(filename)
        patch = item.get("patch")
        if patch is None:
            inner = "<p>Patch not supplied in the snapshot.</p>"
        elif isinstance(patch, str):
            patches[filename] = patch
            inner = f'<div data-diff="{display}"></div>'
        else:
            raise ValueError("invalid file snapshot patch")
        cards.append(f"<details open><summary>{display}</summary>{inner}</details>")
    notes = []
    for comment in comments:
        if not isinstance(comment.get("body"), str):
            raise ValueError("invalid comment snapshot body")
        notes.append(f"<li><pre>{escape(comment['body'])}</pre></li>")
    body = (f'<main class="content"><h1>{escape(snapshot["title"])}</h1>'
            '<p>Offline snapshot. Missing patches are not evidence of unchanged files.</p>'
            f'{"".join(cards)}<h2>Review comments</h2><ol>{"".join(notes)}</ol></main>')
    payload = json.dumps(patches).replace("<", r"\u003c").replace(">", r"\u003e").replace("&", r"\u0026")
    template = (assets / "template.html").read_text(encoding="utf-8")
    template, removed = re.subn(r'^<link href="https://fonts\.googleapis\.com/[^"]+" rel="stylesheet">\n',
                                 "", template, flags=re.M)
    if removed != 1:
        raise ValueError("Canvas template asset changed; review offline projection")
    csp = ("<meta http-equiv=\"Content-Security-Policy\" content=\"default-src 'none'; "
           "style-src 'unsafe-inline'; script-src 'unsafe-inline'; base-uri 'none'; form-action 'none'\">")
    values = {"<head>": "<head>\n" + csp,
              "/* INJECT_CSS */": (assets / "styles.css").read_text(encoding="utf-8"),
              "/* INJECT_JS */": (assets / "renderer.js").read_text(encoding="utf-8"),
              "<!-- INJECT_BODY -->": body, '{"__PR_DIFFS_PLACEHOLDER__":true}': payload}
    if any(template.count(token) != 1 for token in values):
        raise ValueError("Canvas template placeholders changed; review offline projection")
    return re.sub("|".join(map(re.escape, values)), lambda match: values[match.group()], template)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    try:
        raw = sys.stdin.buffer.read(MAX_SNAPSHOT_BYTES + 1)
        if len(raw) > MAX_SNAPSHOT_BYTES:
            raise ValueError("snapshot exceeds 8 MiB")
        output = render(json.loads(raw), Path(__file__).resolve().parent)
        with args.output.open("xb") as handle:
            handle.write(output.encode("utf-8"))
    except (ValueError, OSError) as error:
        parser.exit(2, f"{error}\n")


if __name__ == "__main__":
    main()
