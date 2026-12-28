"""Re-checks every SHA256SUMS.txt in a release folder against the files (read-only). Exit code 1 on any mismatch or missing file.

  py -3.11 packaging/release/verify_release.py release/Abhify.AI-9.2.0-dev.6
"""
import hashlib
import os
import sys

R = sys.argv[1]
bad, n = [], 0
for base, _, files in os.walk(R):
    if "SHA256SUMS.txt" not in files:
        continue
    for line in open(os.path.join(base, "SHA256SUMS.txt"), encoding="utf-8"):
        if not line.strip() or line.startswith("#"):
            continue
        want, rel = line.rstrip("\n").split("  ", 1)
        p = os.path.join(base, rel)
        if not os.path.isfile(p):
            bad.append(f"missing {p}"); continue
        h = hashlib.sha256()
        with open(p, "rb") as f:
            for b in iter(lambda: f.read(1 << 20), b""):
                h.update(b)
        n += 1
        if h.hexdigest() != want:
            bad.append(f"MISMATCH {p}")
print(f"{n} files checked, {len(bad)} problems")
print("\n".join(bad))
sys.exit(1 if bad else 0)
