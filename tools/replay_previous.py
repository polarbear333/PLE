"""Run all 38 first-iteration records again without updating the reference rows."""
import argparse
from hashlib import sha256
import json
import re
import subprocess
import sys

from offline import OUT, ROOT

# Canonical row digests from 9dec5cd's existing private raw reports.
GOLDEN = {
    "v04-recovery": (23, "8a7543af12f8cd21c606bfe5ce139db7a0cf16bbbb83009daf54691cf1145968"),
    "v05-reserved": (6, "1577b80b8dc05884b1ee19a9ee156c641a1c6bc6ac716b87a74d9cc4455cd86d"),
    "p01-dev": (5, "57e3d35194ec25d6dc3c92a007d4dfa825382f1b1a859dd2f194926a761a9f8d"),
    "p02-reserved": (4, "bb30a5d1de28fd07057238b32943f543cc3ddfb7b89404ae310246909171aaeb"),
}


def verify(label, expected):
    report = json.loads((OUT / label / "report.json").read_text(encoding="utf8"))
    rows = report["rows"]
    digest = sha256(json.dumps(rows, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    if (len(rows), digest) != GOLDEN[expected] or not report["synthetic_only"]:
        raise ValueError(f"Regression mismatch for {label} against {expected}")
    return len(rows)


def replay(prefix):
    if not re.fullmatch(r"[a-z0-9][a-z0-9_-]{0,38}", prefix):
        raise ValueError("Expected a short unique label prefix")
    runs = [
        ("v04-recovery", "offline.py", ["binding"]),
        ("v05-reserved", "offline.py", ["reserved"]),
        ("p01-dev", "probes.py", []),
        ("p02-reserved", "probes.py", ["--frozen", prefix + "-p01-dev"]),
    ]
    for label in GOLDEN:
        verify(label, label)
        if (OUT / (prefix + "-" + label)).exists():
            raise FileExistsError("Use a fresh prefix")
    total = 0
    for label, script, args in runs:
        new = prefix + "-" + label
        subprocess.run([sys.executable, str(ROOT / "tools" / script), new, *args],
                       check=True, cwd=ROOT, stdout=subprocess.DEVNULL)
        count = verify(new, label)
        print(f"{new}: {count} identical rows")
        total += count
    print(f"{total} protected synthetic rows reproduced")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("prefix")
    replay(parser.parse_args().prefix)
