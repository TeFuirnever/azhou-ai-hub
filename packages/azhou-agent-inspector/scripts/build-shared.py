import argparse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT / "shared"
PLUGINS = ROOT / "plugins"
PYTHON_HOSTS = ("azhou-agent-inspector", "antigravity")


def artifacts():
    for host in (*PYTHON_HOSTS, "zcode"):
        loader = "workbench-performance.mjs" if host == "zcode" else "workbench_performance.py"
        for name in ("performance.sql", loader):
            yield PLUGINS / host / name, (SHARED / name).read_bytes()
    panel = (SHARED / "panel.html").read_text(encoding="utf-8")
    mcp = (SHARED / "panel-mcp.js").read_text(encoding="utf-8").rstrip() + "\n\n"
    for host in (*PYTHON_HOSTS, "zcode"):
        root = PLUGINS / host
        bridge = (root / "panel-bridge.js").read_text(encoding="utf-8")
        html = panel.replace("__WORKBENCH_MCP__\n", mcp if host in PYTHON_HOSTS else "")
        html = html.replace("__WORKBENCH_BRIDGE__", bridge.rstrip())
        history = (root / "dashboard" / "session-history.html").read_text(encoding="utf-8") if host == "zcode" else ""
        html = html.replace("__WORKBENCH_HISTORY__", history)
        if host == "zcode":
            html = html.replace('src="data:image/webp;base64,__ART__"', "")
            html = html.replace('url("data:image/webp;base64,__WALLPAPER__")', "none")
            yield root / "dashboard" / "performance.html", html.encode()
        else:
            yield root / "panel.html", html.encode()
    for name in ("azhou.webp", "wallpaper.webp"):
        yield PLUGINS / "antigravity" / name, (PLUGINS / "azhou-agent-inspector" / name).read_bytes()


def main():
    parser = argparse.ArgumentParser(description="Generate the shared Workbench files in each native plugin.")
    parser.add_argument("--check", action="store_true", help="Report stale installed-package inputs")
    args = parser.parse_args()
    for path, expected in artifacts():
        if args.check:
            if not path.is_file() or path.read_bytes() != expected:
                parser.exit(1, f"Stale Workbench file: {path.relative_to(ROOT)}\n")
        else:
            path.write_bytes(expected)


if __name__ == "__main__":
    main()
