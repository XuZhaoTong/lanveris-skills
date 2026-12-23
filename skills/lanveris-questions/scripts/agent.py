"""Run only the sender pinned by this independently reviewed skill release."""

import argparse
import http.client
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import zipfile


HERE = Path(__file__).resolve().parent


def prepare(root, bundle, action):
    # No executable, URL, hash, or command is ever inferred from a share.
    kit = runpy.run_path(str(HERE / "install.py"))
    release = json.loads((HERE / "release.json").read_bytes())
    if set(release) != {"origin", "baseUrl", "manifestSha256", "channel"}:
        raise ValueError("release")
    origin = release["origin"]
    source = kit["settings"](origin if release["channel"] == "rehearsal" else None,
                             release["baseUrl"])
    pin = release["manifestSha256"]
    if dict(source, manifestSha256=pin) != release or not kit["PIN"].fullmatch(pin):
        raise ValueError("release")
    if action == "revoke":
        # Stopping an existing worker must never install a different program.
        kit["validate_path"](root)
        kit["private"](root)
        target = kit["native_target"]()
        exe = kit["check_installed"](root / ("lanveris-answer-" + target + "-" + pin),
                                     pin, source, target)
    else:
        exe = kit["install"](pin, source, root, bundle)["executable"]
    if sys.platform == "darwin":
        subprocess.run(["/usr/bin/codesign", "--verify", "--strict", "-R=anchor apple generic and "
                        "certificate leaf[field.1.2.840.113635.100.6.1.13] exists", exe],
                       check=True, stdin=subprocess.DEVNULL, capture_output=True, timeout=20)
    result = subprocess.run([exe, "capabilities"], check=True, stdin=subprocess.DEVNULL,
                            timeout=20, capture_output=True)
    info = json.loads(result.stdout)
    if (info.get("version") != kit["VERSION"] or info.get("origin") != origin
            or info.get("platform") != kit["native_target"]()
            or info.get("rehearsal") is not (source["channel"] == "rehearsal")
            or (action == "serve" and os.name == "posix" and info.get("managedParent") is not True)
            or info.get("freeformReply") is not False
            or info.get("approvedFacts") is not True or info.get("preboundRecipient") is not True
            or info.get("autoReplyPolicy") != "approved_exact_pairs_v1"
            or info.get("receiverRequiresInstall") is not False):
        raise ValueError("incompatible sender")
    return str(exe)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("serve", "revoke"))
    parser.add_argument("--root", type=Path, required=True)
    parser.add_argument("--bundle", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        exe = prepare(args.root, args.bundle, args.action)
        # The launcher never reads the privileged input stream. Only the
        # selected program gets it after verification and host approval.
        if os.name == "nt":
            return subprocess.run([exe, args.action], shell=False).returncode
        os.execv(exe, [exe, args.action])
    except (ValueError, KeyError, TypeError, OSError, http.client.HTTPException,
            zipfile.BadZipFile, subprocess.SubprocessError) as e:
        print(json.dumps({"status": "sender_unavailable", "reason": type(e).__name__}),
              file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
