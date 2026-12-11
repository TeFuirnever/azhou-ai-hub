"""Convert Mermaid text to a native .excalidraw scene file — fully offline.

Runs the official @excalidraw/mermaid-to-excalidraw converter inside the same
headless-Chromium setup as the render loop (the converter needs a DOM).

Usage (playwright lives in the references venv):
    cd "$SKILL_DIR/references"
    uv run python ../scripts/mermaid-to-excalidraw.py input.mmd out.excalidraw
"""
from __future__ import annotations

import functools
import http.server
import json
import sys
import threading
from pathlib import Path

REFS = Path(__file__).resolve().parent.parent / "references"


def normalize_linear_origins(elements: list[dict]) -> list[dict]:
    for element in elements:
        if element["type"] not in {"line", "arrow"} or not element["points"]:
            continue
        dx, dy = element["points"][0]
        if dx == dy == 0 or element["angle"] != 0:
            continue
        element["x"] += dx
        element["y"] += dy
        element["points"] = [[x - dx, y - dy] for x, y in element["points"]]
        if point := element.get("lastCommittedPoint"):
            element["lastCommittedPoint"] = [point[0] - dx, point[1] - dy]
    return elements


def main() -> None:
    if any(flag in sys.argv[1:] for flag in ("-h", "--help")):
        print((__doc__ or "").strip())
        return
    if len(sys.argv) != 3:
        print("usage: uv run python ../scripts/mermaid-to-excalidraw.py <input.mmd> <out.excalidraw>", file=sys.stderr)
        sys.exit(1)
    in_path, out_path = Path(sys.argv[1]), Path(sys.argv[2])
    mermaid_text = in_path.read_text(encoding="utf-8")

    from playwright.sync_api import sync_playwright

    class _QuietHandler(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    httpd = http.server.ThreadingHTTPServer(
        ("127.0.0.1", 0), functools.partial(_QuietHandler, directory=str(REFS))
    )
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    url = f"http://127.0.0.1:{httpd.server_address[1]}/vendor/mermaid-template.html"

    with sync_playwright() as p:
        browser = p.chromium.launch(headless=True)
        page = browser.new_page(service_workers="block")
        vendor_url = url.rsplit("/", 1)[0] + "/"
        allowed_urls = {url, vendor_url + "excalidraw-all.esm.js", vendor_url + "mermaid.esm.js"}
        page.route("**/*", lambda route: route.continue_() if route.request.url in allowed_urls else route.abort())
        page.goto(url)
        page.wait_for_function("window.__ready === true", timeout=30000)
        result = page.evaluate("window.convertMermaid(%s)" % json.dumps(mermaid_text))
        browser.close()
    httpd.shutdown()

    if not result or not result.get("ok"):
        print(f"ERROR: mermaid conversion failed: {(result or {}).get('error', 'unknown')}", file=sys.stderr)
        sys.exit(1)

    scene = {
        "type": "excalidraw",
        "version": 2,
        "source": "https://excalidraw.com",
        "elements": normalize_linear_origins(result["elements"]),
        "appState": {"viewBackgroundColor": "#ffffff", "gridSize": None},
        "files": result.get("files", {}),
    }
    out_path.write_text(json.dumps(scene, indent=1), encoding="utf-8")
    print(f"wrote {out_path} ({len(result['elements'])} elements)")


if __name__ == "__main__":
    main()
