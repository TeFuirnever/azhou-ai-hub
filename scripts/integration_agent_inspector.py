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
                     "evidence_report_date": "2026-12-01",
                     "observations": ["isolated CLI installation verified in a disposable home",
                                      "one CLI MCP invocation observed in a synthetic project with the timing hook enabled",
                                      "one Desktop App 2.36.0 panel case observed with the timing hook enabled in a synthetic project",
                                      "one user-scope installation registered with the native CLI on 2026-12-02",
                                      "one installed Desktop panel displayed Token counts and average rate in a synthetic conversation",
                                      "0.12.14 installed in an existing macOS user profile and exercised in Desktop 2.36.0 on 2026-12-02"],
                     "evidence": str(hub_root / "evidence" / "antigravity-recon-2026-12-01.md"),
                     "installation_evidence": str(hub_root / "evidence" / "workbench-antigravity-install-2026-12-02.md"),
                     "usage_evidence": str(hub_root / "evidence" / "workbench-antigravity-usage-2026-12-02.md"),
                     "user_profile_evidence": str(hub_root / "evidence" / "azhou-agent-workbench-native-0.12.14-2026-12-02.md"),
                     "limitations": ["Token metrics require a readable complete session transcript of at most 8 MiB",
                                     "average output rate includes thinking tokens and model wait",
                                     "other Desktop versions and broader workflows unverified"]})
    print(json.dumps(plan, indent=2))
    return 0
