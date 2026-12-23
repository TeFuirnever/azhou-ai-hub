#!/usr/bin/env python3
from __future__ import annotations

import argparse
import json
import plistlib
import re
import subprocess
import tomllib
from collections.abc import Callable
from pathlib import Path
from typing import Any


try:
    from . import integration_engineering_kit as kit
except ImportError:
    import integration_engineering_kit as kit


ROOT = Path(__file__).resolve().parents[1]
VERSION = r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)"
WORKBENCH = "packages/azhou-agent-inspector"
WORKBENCH_HOSTS = {
    "codex": "plugins/azhou-agent-inspector/.codex-plugin/plugin.json",
    "zcode": "plugins/zcode/.zcode-plugin/plugin.json",
    "antigravity": "plugins/antigravity/plugin.json",
    "pi": "plugins/pi/package.json",
}
WORKBENCH_MARKETPLACE = f"{WORKBENCH}/marketplace.json"
SITE_LOCK = "site/package-lock.json"
SOURCE_LIBRARY = "packages/source-library"
CURSOR_BUNDLE = "packages/azhou-cursor-pendant/Info.plist"
JSON_FILES = (
    f"{WORKBENCH}/hub-package.json",
    *(f"{WORKBENCH}/{path}" for path in WORKBENCH_HOSTS.values()),
    WORKBENCH_MARKETPLACE,
    "site/package.json",
    SITE_LOCK,
)
FIRST_PARTY_FILES = (
    *JSON_FILES,
    f"{SOURCE_LIBRARY}/pyproject.toml",
    f"{SOURCE_LIBRARY}/uv.lock",
    CURSOR_BUNDLE,
)


def package_version(value: object, source: str) -> str:
    if not isinstance(value, str) or re.fullmatch(VERSION, value) is None:
        raise ValueError(f"{source} must declare a stable SemVer version")
    return value


def json_version_objects(path: str, document: dict[str, Any]) -> list[dict[str, Any]]:
    if path == WORKBENCH_MARKETPLACE:
        entries = [entry for entry in document["plugins"] if entry["name"] == "azhou-agent-inspector"]
        if len(entries) != 1:
            raise ValueError("ZCode marketplace must list exactly one Workbench entry")
        return entries
    if path == SITE_LOCK:
        return [document, document["packages"][""]]
    return [document]


def synchronized_files(read_file: Callable[[str], bytes], version: str) -> dict[str, bytes]:
    updates = {}
    for path in JSON_FILES:
        document = json.loads(read_file(path))
        entries = json_version_objects(path, document)
        if any(entry["version"] != version for entry in entries):
            for entry in entries:
                entry["version"] = version
            updates[path] = (json.dumps(document, ensure_ascii=False, indent=2) + "\n").encode()

    for path in (f"{SOURCE_LIBRARY}/pyproject.toml", f"{SOURCE_LIBRARY}/uv.lock", CURSOR_BUNDLE):
        original = read_file(path).decode()
        pattern = (
            r"(<key>CFBundleShortVersionString</key>\s*<string>)[^<]+(</string>)"
            if path == CURSOR_BUNDLE else
            r'(?m)^(name = "azhou-source-library"\nversion = ")[^"\n]+(")$'
        )
        updated, count = re.subn(pattern, lambda match: f"{match[1]}{version}{match[2]}", original)
        if count != 1:
            raise ValueError(f"{path} must declare exactly one product version")
        if updated != original:
            updates[path] = updated.encode()
    return updates


def kit_release_record(plans: list[dict[str, Any]]) -> dict[str, Any]:
    if len(plans) != len(kit.HOST_MANIFESTS) or {plan["host"] for plan in plans} != set(kit.HOST_MANIFESTS):
        raise ValueError("Expected exactly one Engineering Kit plan per build host")

    def identity(plan: dict[str, Any]) -> tuple[str, dict[str, dict[str, str]]]:
        sources = {
            name: {"version": package_version(source["version"], name),
                   "source_commit": source["source_commit"]}
            for name, source in plan["components"].items()
        }
        return package_version(plan["version"], kit.COMPONENT), sources

    version, sources = identity(plans[0])
    builds = {}
    for plan in plans:
        if plan["component"] != kit.COMPONENT or identity(plan) != (version, sources):
            raise ValueError("Engineering Kit host plans disagree on component identity")
        digest = plan["fingerprint"]
        if re.fullmatch(r"[0-9a-f]{64}", digest) is None:
            raise ValueError("Engineering Kit plan requires a full input fingerprint")
        builds[plan["host"]] = {"input_sha256": digest}
    return {"version": version, "status": "build-candidate", "sources": sources, "builds": builds}


def build_manifest(
    tag: str, commit: str, read_file: Callable[[str], bytes], kit_plans: list[dict[str, Any]],
) -> dict[str, Any]:
    version = package_version(read_file("VERSION").decode().strip(), "VERSION")
    if tag != f"v{version}":
        raise ValueError(f"Release tag {tag!r} must match VERSION (v{version})")
    if re.fullmatch(r"[0-9a-f]{40}", commit) is None:
        raise ValueError("Release manifest requires a full Git commit SHA")
    updates = synchronized_files(read_file, version)
    if updates:
        raise ValueError("Component version mismatch in " + ", ".join(updates))

    pstack_source = "packages/pstack-agent-harness/hub-package.json"
    pstack = json.loads(read_file(pstack_source))
    cursor = plistlib.loads(read_file(CURSOR_BUNDLE))
    cursor_build = cursor["CFBundleVersion"]
    if not isinstance(cursor_build, str) or not cursor_build:
        raise ValueError(f"{CURSOR_BUNDLE} must declare a bundle build")
    if tomllib.loads(read_file(f"{SOURCE_LIBRARY}/pyproject.toml").decode())["project"]["version"] != version:
        raise ValueError("Source Library project version differs from VERSION")
    return {
        "schema_version": "azhou-ai-hub.release.v1",
        "hub_version": tag,
        "commit": commit,
        "components": {
            "workbench": {"version": version, "hosts": list(WORKBENCH_HOSTS)},
            "pstack": {
                "version": package_version(pstack["version"], pstack_source),
                "upstream_commit": pstack["commit"],
            },
            "cursor_pendant": {"version": version, "build": cursor_build},
            "super_engineering_kit": kit_release_record(kit_plans),
            "site": {"version": version},
            "source_library": {"version": version},
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Synchronize or verify Hub release versions")
    commands = parser.add_subparsers(dest="operation", required=True)
    commands.add_parser("sync", help="Apply VERSION to first-party package metadata")
    build = commands.add_parser("build", help="Generate a release manifest from an exact commit")
    build.add_argument("tag")
    build.add_argument("--commit", default="HEAD")
    args = parser.parse_args()

    try:
        if args.operation == "sync":
            version = package_version((ROOT / "VERSION").read_text().strip(), "VERSION")
            updates = synchronized_files(lambda path: (ROOT / path).read_bytes(), version)
            for path, content in updates.items():
                (ROOT / path).write_bytes(content)
            return
        commit = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "--verify", "--end-of-options", f"{args.commit}^{{commit}}"],
            text=True, encoding="utf-8",
        ).strip()
        checkout = subprocess.check_output(
            ["git", "-C", str(ROOT), "rev-parse", "HEAD"], text=True, encoding="utf-8",
        ).strip()
        if checkout != commit or subprocess.check_output(
            ["git", "-C", str(ROOT), "status", "--porcelain", "--untracked-files=all", "--ignored=matching", "--",
             "packages/pstack-agent-harness", "packages/cursor-toolkit", "packages/agent-compatibility",
             "docs/super-engineering-kit.md", "LICENSE", "scripts/integration_engineering_kit.py",
             "scripts/engineering_kit_catalog.py", "scripts/engineering_kit_workflow_projection.py", "scripts/integration_common.py", "scripts/integration_cursor_toolkit.py",
             "scripts/integration_pstack_antigravity.py",
             "scripts/integration_agent_compatibility.py", "scripts/azhou_runtime_state.py"],
        ):
            raise ValueError("Release manifest requires clean Kit inputs at the exact commit")
        manifest = build_manifest(
            args.tag, commit,
            lambda path: subprocess.check_output(["git", "-C", str(ROOT), "show", f"{commit}:{path}"]),
            [kit.plan(host, ROOT) for host in kit.HOST_MANIFESTS],
        )
    except (OSError, subprocess.CalledProcessError, KeyError, TypeError, ValueError,
            kit.common.IntegrationError) as error:
        parser.error(str(error))
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
