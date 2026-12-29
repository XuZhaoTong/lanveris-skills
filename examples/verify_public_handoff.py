"""Verify the public Lanveris handoff from an independent machine (Python 3.9+).

Run python3 verify_public_handoff.py in a new directory. No installation, tokens,
private URLs or uploads. Only the public demo on lanveris.net is contacted.
The three verified files go into a fresh directory. Nothing is opened or run.
"""

import hashlib
import http.client
import json
from pathlib import Path
import re
import sys
import tempfile

HOST = "lanveris.net"
# Fixed test vectors. Do not trust the network response to choose local paths,
# file sizes or expected digests. A changed demo should fail this check.
EXPECTED = {
    "活动海报.png": (392413, "544885f050f70f21f1ece04a4cc1fee8a6a22cf797980bd5d392ec2133029746"),
    "活动报名页.html": (3143, "a4bb9c014949d60ce2282fb6d0bd8b03c56451401e3e410708d42fc24c046d54"),
    "工作说明.md": (1172, "d8f2093e5e82931b458b3de1375a2c5265044193bb46d6d09e95b71fcf55c58e"),
}


def get(path, limit):
    conn = http.client.HTTPSConnection(HOST, timeout=15)
    try:
        conn.request("GET", path, headers={"User-Agent": "Lanveris-Public-Example/1.0"})
        response = conn.getresponse()
        if path == "/handoff/example" and response.status == 307:
            link = response.getheader("Location", "")
            match = re.fullmatch(r"https://lanveris\.net/h/([A-Za-z0-9_-]{16,256})", link)
            if match:
                return "/api/v2/shares/" + match[1]
        if response.status != 200 or path == "/handoff/example":
            raise ValueError(f"Unexpected response (HTTP {response.status})")
        data = response.read(limit + 1)
        if len(data) > limit:
            raise ValueError("Response too large")
        return data
    finally:
        conn.close()


def fetch():
    base = get("/handoff/example", 0)
    files = json.loads(get(base, 64 * 1024))["files"]
    verified = {}
    for name, (size, digest) in EXPECTED.items():
        rows = [f for f in files if f["name"] == name]
        if len(rows) != 1 or (rows[0]["size"], rows[0]["sha256"]) != (size, digest):
            raise ValueError(f"Missing, ambiguous or changed item: {name}")
        path = rows[0]["downloadUrl"]
        if not re.fullmatch(re.escape(base) + r"/files/[A-Za-z0-9_-]+", path):
            raise ValueError("Unexpected download path")
        data = get(path, size)
        if len(data) != size or hashlib.sha256(data).hexdigest() != digest:
            raise ValueError(f"Content mismatch: {name}")
        verified[name] = data
    return verified


def save(verified):
    folder = Path(tempfile.mkdtemp(prefix="handoff-", dir="."))
    for name in EXPECTED:
        with (folder / name).open("xb") as f:
            f.write(verified[name])
    return folder


if __name__ == "__main__":
    if len(sys.argv) != 1:
        sys.exit("This example accepts no arguments or private links.")
    try:
        output = save(fetch())
    except (OSError, http.client.HTTPException, ValueError, KeyError, TypeError) as error:
        sys.exit(f"Verification failed: {error}")
    print(f"Verified three public files in {output.name}/")
    for filename, (size, digest) in EXPECTED.items():
        print(digest, size, filename)
