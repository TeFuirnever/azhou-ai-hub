"""Describe the experimental pstack Antigravity plugin inputs without installing them."""
from __future__ import annotations

import argparse
import hashlib
import json
import stat

try:
    from . import integration_common as common
except ImportError:
    import integration_common as common


def main(argv=None, *, hub_root=common.ROOT):
    parser = argparse.ArgumentParser(prog="azhou-ai-hub integrations pstack-antigravity")
    parser.add_argument("command", choices=["plan"])
    parser.parse_args(argv)
    print(json.dumps(plan(hub_root), ensure_ascii=False, indent=2))
    return 0


def plan(hub_root=common.ROOT):
    source = common.package_root("pstack", hub_root=hub_root)
    lock = common.load_lock("pstack", hub_root=hub_root)
    adapter = source / "hub-runtime" / "antigravity" / "adapter.md"
    setup = source / "hub-runtime" / "antigravity" / "setup.md"
    hook = source / "hub-runtime" / "antigravity" / "session-start.mjs"
    builder = source / "tools" / "build-antigravity.mjs"
    try:
        inputs = {}
        for path in (adapter, setup, hook, builder):
            if any(part.is_symlink() for part in (path, *path.parents) if part != source and part.is_relative_to(source)):
                raise common.IntegrationError("Antigravity builder inputs cannot be symlinks")
            info = path.stat()
            if not stat.S_ISREG(info.st_mode) or not path.resolve().is_relative_to(source):
                raise common.IntegrationError("Antigravity builder input is not a contained regular file")
            inputs[path.relative_to(source).as_posix()] = {"sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                                                    "mode": stat.S_IMODE(info.st_mode)}
    except OSError as exc:
        raise common.IntegrationError("Antigravity builder or adapter unavailable") from exc
    return {"harness": "antigravity-desktop", "status": "experimental",
              "source": str(source), "source_lock_sha256": common.plan_digest(lock),
              "adapter_inputs": inputs, "builder": str(builder),
              "instructions": str(source / "README.md"),
              "limitations": ["Desktop installation and full workflows unverified",
                              "persistent model-sheet setup is not included",
                              "the optional SessionStart hook is disabled; Desktop delivery unverified"]}
