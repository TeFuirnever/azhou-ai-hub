import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile

lock = Path(".github/requirements/comment-lint.txt")
hash_line = lock.read_text(encoding="utf-8").strip()
wheels = list(Path("wheelhouse").glob("*.whl"))
if len(wheels) != 1 or not wheels[0].name.endswith("-py3-none-any.whl"):
    raise SystemExit("exactly one platform-independent wheel is required")
wheel = wheels[0]
data = wheel.read_bytes()
digest = hashlib.sha256(data).hexdigest()
if not hash_line.endswith("--hash=sha256:" + digest):
    raise SystemExit("wheel does not match the repository lock")
print("verified", wheel.name, len(data), digest, flush=True)
with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    links = root / "links"
    links.mkdir()
    def install():
        return subprocess.run(
            [sys.executable, "-m", "pip", "install", "--disable-pip-version-check",
             "--no-index", "--no-deps", "--ignore-installed", "--no-cache-dir",
             "--find-links", str(links), "--only-binary=:all:", "--require-hashes",
             "-r", str(lock), "--target", str(root / "installed")],
            capture_output=True, text=True, encoding="utf-8", timeout=45,
        )
    missing = install()
    if missing.returncode == 0 or "no matching distribution" not in missing.stderr.lower():
        raise SystemExit("missing-wheel negative control did not fail for the expected reason")
    sample = links / wheel.name
    sample.write_bytes(data[:-1] + bytes([data[-1] ^ 1]))
    tampered = install()
    if tampered.returncode == 0 or "do not match the hashes" not in tampered.stderr.lower():
        raise SystemExit("tampered-wheel negative control did not fail for the expected reason")
    sample.write_bytes(data)
    valid = install()
    if valid.returncode or not (root / "installed" / "pygments").is_dir():
        raise SystemExit("locked wheel did not install from the local wheelhouse")
print("offline controls passed: blocked missing wheel, blocked tampered wheel, installed exact wheel")
