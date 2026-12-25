import argparse
from pathlib import Path
from typing import NamedTuple

ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT / "shared"
PLUGINS = ROOT / "plugins"
ART_FILES = ("azhou.webp", "wallpaper.webp")


class Projection(NamedTuple):
    loader: str
    panel: str | None = None
    include_mcp: bool = False
    history: str | None = None
    embedded_art: bool = True
    art_source: str | None = None
    input_copy: tuple[str, str] = ("输入 Token（宿主记录）", "Input tokens (host reported)")


PROJECTIONS = {
    "azhou-agent-inspector": Projection("workbench_performance.py", "panel.html", include_mcp=True),
    "antigravity": Projection(
        "workbench_performance.py", "panel.html", include_mcp=True, art_source="azhou-agent-inspector",
        input_copy=("未缓存输入 Token", "Uncached input tokens"),
    ),
    "pi": Projection("workbench-performance.mjs"),
    "zcode": Projection(
        "workbench-performance.mjs", "dashboard/performance.html",
        history="dashboard/session-history.html", embedded_art=False,
    ),
}


def artifacts():
    for plugin, projection in PROJECTIONS.items():
        for name in ("performance.sql", projection.loader):
            yield PLUGINS / plugin / name, (SHARED / name).read_bytes()
        if projection.loader.endswith(".mjs"):
            yield PLUGINS / plugin / "workbench-locale.mjs", (SHARED / "workbench-locale.mjs").read_bytes()

    template = (SHARED / "panel.html").read_text(encoding="utf-8")
    locale = (SHARED / "workbench-locale.mjs").read_text(encoding="utf-8").replace("export function", "function", 1)
    template = template.replace("__WORKBENCH_LOCALE__", locale.rstrip())
    mcp = (SHARED / "panel-mcp.js").read_text(encoding="utf-8").rstrip() + "\n\n"
    for plugin, projection in PROJECTIONS.items():
        if projection.panel is None:
            continue
        root = PLUGINS / plugin
        bridge = (root / "panel-bridge.js").read_text(encoding="utf-8")
        history = (root / projection.history).read_text(encoding="utf-8") if projection.history else ""
        html = template.replace("__WORKBENCH_MCP__\n", mcp if projection.include_mcp else "")
        html = html.replace("__WORKBENCH_BRIDGE__", bridge.rstrip())
        html = html.replace("__WORKBENCH_HISTORY__", history)
        html = html.replace("__WORKBENCH_INPUT_COPY_ZH__", projection.input_copy[0])
        html = html.replace("__WORKBENCH_INPUT_COPY_EN__", projection.input_copy[1])
        if not projection.embedded_art:
            html = html.replace('src="data:image/webp;base64,__ART__"', "")
            html = html.replace('url("data:image/webp;base64,__WALLPAPER__")', "none")
        yield root / projection.panel, html.encode()

    for plugin, projection in PROJECTIONS.items():
        if projection.art_source:
            for name in ART_FILES:
                yield PLUGINS / plugin / name, (PLUGINS / projection.art_source / name).read_bytes()


def cast_locale_artifact():
    return ROOT.parent / "super-agent-cast" / "plugins" / "pi" / "ui-locale.mjs", (SHARED / "workbench-locale.mjs").read_bytes()


def main():
    parser = argparse.ArgumentParser(description="Generate shared Workbench files and the Pi Cast locale projection.")
    parser.add_argument("--check", action="store_true", help="Report stale installed-package inputs")
    args = parser.parse_args()
    for path, expected in (*artifacts(), cast_locale_artifact()):
        if args.check:
            if not path.is_file() or path.read_bytes() != expected:
                parser.exit(1, f"Stale generated file: {path.relative_to(ROOT.parent)}\n")
        else:
            path.write_bytes(expected)


if __name__ == "__main__":
    main()
