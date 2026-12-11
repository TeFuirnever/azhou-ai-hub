"""Run the locked upstream scanner in a disposable npm installation."""

from __future__ import annotations

import argparse
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repository", type=Path)
    args = parser.parse_args()
    repository = args.repository.resolve()
    if not repository.is_dir():
        parser.error("repository must be an existing directory")

    scanner = Path(__file__).resolve().parent
    npm = shutil.which("npm")
    node = shutil.which("node")
    if not npm or not node:
        parser.error("Node.js and npm must be available on PATH")

    try:
        with tempfile.TemporaryDirectory(prefix="hub-compat-scanner-") as staging:
            for name in ("package.json", "package-lock.json"):
                shutil.copyfile(scanner / name, Path(staging) / name)
            setup = subprocess.run(
                [npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"],
                cwd=staging,
                stdout=sys.stderr,
                timeout=120,
                check=False,
            )
            if setup.returncode:
                return setup.returncode
            entry = Path(staging) / "node_modules" / "agent-compatibility" / "dist" / "src" / "bin.js"
            return subprocess.run(
                [node, str(entry), "--json", str(repository)], timeout=120, check=False,
            ).returncode
    except (OSError, subprocess.TimeoutExpired) as exc:
        print(f"Agent Compatibility scanner could not run: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
