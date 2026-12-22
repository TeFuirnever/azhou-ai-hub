"""Describe the native installation inputs for the session monitor."""
import argparse
import json

try:
    from . import integration_common as common
except ImportError:
    import integration_common as common


COMPONENT = "azhou-agent-inspector"


def _marketplace(source):
    return {"marketplace_root": str(source), "plugin": COMPONENT + "@azhou-agent-tools"}


def _antigravity(source):
    return {
        "plugin": "azhou-agent-workbench",
        "plugin_root": str(source / "plugins" / "antigravity"),
        "status": "experimental",
        "limitations": [
            "Controlled Desktop installation and invocation were observed for the recorded revision. "
            "Current installations and broader host coverage require separate verification.",
            "Token metrics require enabling the Token usage hook and a readable, "
            "complete session transcript of at most 8 MiB",
            "model invocation average includes thinking tokens and model wait",
        ],
    }


def _pi(source):
    package = source / "plugins" / "pi"
    return {
        "package": "azhou-super-workbench",
        "package_root": str(package),
        "scope": "project",
        "commands": {
            "install": ["pi", "install", str(package), "--local"],
            "doctor": ["pi", "list"],
            "remove": ["pi", "remove", str(package), "--local"],
        },
    }


ADAPTERS = {
    "codex": _marketplace,
    "zcode": _marketplace,
    "antigravity-desktop": _antigravity,
    "pi": _pi,
}


def main(argv=None, *, hub_root=common.ROOT):
    parser = argparse.ArgumentParser(prog="azhou-ai-hub integrations azhou-agent-inspector")
    parser.add_argument("command", choices=["plan"])
    parser.add_argument("--harness", required=True, choices=tuple(ADAPTERS))
    args = parser.parse_args(argv)
    source = common.package_root(COMPONENT, hub_root=hub_root)
    lock = common.load_lock(COMPONENT, hub_root=hub_root)
    plan = {
        "harness": args.harness,
        **ADAPTERS[args.harness](source),
        "source_lock_sha256": common.plan_digest(lock),
        "instructions": str(source / "README.md"),
    }
    print(json.dumps(plan, indent=2))
    return 0
