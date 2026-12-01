"""Describe the experimental pstack Antigravity plugin inputs without installing them."""
from __future__ import annotations

import argparse
import hashlib
import json

try:
    from . import integration_common as common
except ImportError:
    import integration_common as common


def main(argv=None, *, hub_root=common.ROOT):
    parser = argparse.ArgumentParser(prog="azhou-ai-hub integrations pstack-antigravity")
    parser.add_argument("command", choices=["plan"])
    parser.parse_args(argv)
    source = common.package_root("pstack", hub_root=hub_root)
    lock = common.load_lock("pstack", hub_root=hub_root)
    adapter = source / "hub-adapters" / "antigravity.md"
    setup = source / "hub-adapters" / "antigravity-setup.md"
    builder = source / "tools" / "build-antigravity.mjs"
    try:
        inputs = {str(path.relative_to(source)): hashlib.sha256(path.read_bytes()).hexdigest()
                  for path in (adapter, setup, builder)}
    except OSError as exc:
        raise common.IntegrationError("Antigravity builder or adapter unavailable") from exc
    result = {"harness": "antigravity-desktop", "status": "experimental",
              "source": str(source), "source_lock_sha256": common.plan_digest(lock),
              "adapter_inputs_sha256": inputs, "builder": str(builder),
              "instructions": str(source / "README.md"),
              "limitations": ["native installation and invocation unverified",
                              "persistent model-sheet setup and hooks are not included"]}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0
