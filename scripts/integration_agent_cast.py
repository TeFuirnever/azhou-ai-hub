"""Plan the opt-in native Pi projection of Super Agent Cast."""
import argparse
import json

try:
    from . import integration_common as common
except ImportError:
    import integration_common as common


COMPONENT = "super-agent-cast"


def main(argv=None, *, hub_root=common.ROOT):
    parser = argparse.ArgumentParser(prog="azhou-ai-hub integrations super-agent-cast")
    parser.add_argument("command", choices=["plan"])
    parser.add_argument("--harness", required=True, choices=["pi"])
    args = parser.parse_args(argv)
    source = common.package_root(COMPONENT, hub_root=hub_root)
    lock = common.load_lock(COMPONENT, hub_root=hub_root)
    package = source / "plugins" / "pi"
    print(json.dumps({
        "component": COMPONENT,
        "harness": args.harness,
        "package": "azhou-super-agent-cast",
        "package_root": str(package),
        "source_lock_sha256": common.plan_digest(lock),
        "instructions": str(source / "README.md"),
        "install_argv": ["pi", "install", str(package), "--local"],
        "remove_argv": ["pi", "remove", str(package), "--local"],
        "enabled_by_default": False,
    }, indent=2))
    return 0
