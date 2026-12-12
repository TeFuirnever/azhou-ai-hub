"""Check Agent Cast package wiring and the declared approval boundary."""
import argparse
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
PKG = HERE.parents[1] / "skills" / "super-agent-cast"


def check():
    manifest = json.loads((HERE / "manifest.json").read_text(encoding="utf-8"))
    guide = (PKG / "references" / "scenes.md").read_text(encoding="utf-8") if (PKG / "references" / "scenes.md").is_file() else ""
    entry = (PKG / "SKILL.md").read_text(encoding="utf-8") if (PKG / "SKILL.md").is_file() else ""
    license_text = (PKG / "LICENSE").read_text(encoding="utf-8") if (PKG / "LICENSE").is_file() else ""
    runtime = {p.relative_to(PKG).as_posix() for p in PKG.rglob("*") if p.is_file()}
    checks = {
        "five scene headings": re.findall(r"^## (.+)$", guide, re.M) == manifest["scenes"],
        "explicit opt-in": "Only run on an explicit user request" in entry,
        "no silent substitution": "Never substitute" in entry,
        "no shell bridge": runtime == set(manifest["package_files"]),
        "distinct handoff": "handoff, not completed delegation" in entry,
        "license": "Copyright (c) 2026 数字生命卡兹克" in license_text,
    }
    print(json.dumps({"skill": manifest["skill"], "checks": checks, "valid": all(checks.values())}))
    return int(not all(checks.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_subparsers(dest="command", required=True).add_parser("check")
    parser.parse_args()
    raise SystemExit(check())
