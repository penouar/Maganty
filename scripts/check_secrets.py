"""Fail if a tracked file looks like it contains a secret (API keys, private keys, a real .env)."""
import re
import subprocess
import sys

PATTERNS = [r"sk-ant-[A-Za-z0-9_-]{20,}", r"-----BEGIN (RSA |EC |OPENSSH )?PRIVATE KEY-----", r"AKIA[0-9A-Z]{16}",
            r"ghp_[A-Za-z0-9]{30,}", r"xox[baprs]-[A-Za-z0-9-]{20,}"]
files = subprocess.run(["git", "ls-files"], capture_output=True, text=True, check=True).stdout.split()
bad = [f for f in files if f == ".env" or f.endswith((".pem", ".key"))]
for f in files:
    try:
        text = open(f, encoding="utf-8", errors="ignore").read()
    except OSError:
        continue
    if any(re.search(p, text) for p in PATTERNS):
        bad.append(f)
print("\n".join(f"possible secret: {b}" for b in bad) or "no secrets found")
sys.exit(1 if bad else 0)
