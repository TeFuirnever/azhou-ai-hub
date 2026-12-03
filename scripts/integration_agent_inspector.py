"""Describe the native installation inputs for the session monitor."""
import argparse
import json

try:
    from . import integration_common as common
except ImportError:
    import integration_common as common


def main(argv=None, *, hub_root=common.ROOT):
    parser = argparse.ArgumentParser(prog="azhou-ai-hub integrations azhou-agent-inspector")
    parser.add_argument("command", choices=["plan"])
    parser.add_argument("--harness", required=True, choices=["codex", "zcode", "antigravity-desktop"])
    args = parser.parse_args(argv)
    component = "azhou-agent-inspector"
    source = common.package_root(component, hub_root=hub_root)
    lock = common.load_lock(component, hub_root=hub_root)
    plan = {"harness": args.harness, "marketplace_root": str(source),
            "plugin": component + "@azhou-agent-tools",
            "source_lock_sha256": common.plan_digest(lock),
            "instructions": str(source / "README.md")}
    if args.harness == "antigravity-desktop":
        plan.pop("marketplace_root")
        plan.update({"plugin_root": str(source / "plugins" / "antigravity"),
                     "plugin": "azhou-agent-workbench", "status": "experimental",
                     "limitations": ["Controlled Desktop installation and invocation were observed for the "
                                     "recorded revision. Current installations and broader host coverage "
                                     "require separate verification.",
                                     "Token metrics require enabling the Token usage hook and a readable, "
                                     "complete session transcript of at most 8 MiB",
                                     "model invocation average includes thinking tokens and model wait"]})
    print(json.dumps(plan, indent=2))
    return 0
