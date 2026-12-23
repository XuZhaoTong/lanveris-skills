"""Verify and stage a pinned Lanveris sender. Never launch it or change host policy."""

import argparse
import ctypes
import hashlib
import http.client
import io
import json
import os
from pathlib import Path
import platform
import re
import shutil
import ssl
import stat
import subprocess
import sys
import tempfile
import time
import urllib.parse
import uuid
import zipfile

VERSION = "0.1.0"
TARGETS = ("darwin-arm64", "darwin-amd64", "windows-amd64", "linux-amd64", "linux-arm64")
CANDIDATE_TARGETS = ("darwin-arm64", "linux-amd64")
PRODUCTION = "https://lanveris.net"
STATIC = "https://static.lanveris.net"
DOWNLOAD = "/downloads/lanveris-answer/" + VERSION
MAX_MANIFEST = 16384
MAX_ZIP = 24 << 20
MAX_BINARY = 32 << 20
PIN = re.compile("[a-f0-9]{64}")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


def canonical(doc):
    return (json.dumps(doc, sort_keys=True, separators=(",", ":")) + "\n").encode("ascii")


def settings(test_origin=None, base_url=None):
    """Only trusted caller inputs can select the destination. Nothing comes from a share."""
    if test_origin is None:
        require(base_url in (None, STATIC + DOWNLOAD), "unexpected distribution path")
        return dict(origin=PRODUCTION, baseUrl=STATIC + DOWNLOAD, channel="candidate")
    match = re.fullmatch(r"https://([a-z0-9.-]{1,253})(?::([1-9][0-9]{0,4}))?(/qa-test-[a-z0-9]{1,128})?", test_origin)
    require(match and test_origin not in (PRODUCTION, PRODUCTION + ":443") and int(match[2] or 443) <= 65535
            and all(re.fullmatch(r"[a-z0-9](?:[a-z0-9-]{0,61}[a-z0-9])?", label)
                    for label in match[1].split(".")), "invalid test origin")
    if base_url is None:
        base_url = test_origin + DOWNLOAD
    require(base_url.startswith(test_origin + "/") and len(base_url) <= 768 and
            all(re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9._-]{0,127}", x)
                for x in base_url[len(test_origin)+1:].split("/")), "invalid test distribution path")
    return dict(origin=test_origin, baseUrl=base_url, channel="rehearsal")


def binary_name(target):
    return "lanveris-answer.exe" if target.startswith("windows-") else "lanveris-answer"


def archive_name(target):
    return "lanveris-answer-" + VERSION + "-" + target + ".zip"


def packages_in_manifest(raw, pin, source):
    require(len(raw) <= MAX_MANIFEST and digest(raw) == pin, "manifest integrity")
    obj = json.loads(raw)
    require(type(obj) is dict and raw == canonical(obj) and
            set(obj) == {"schemaVersion", "version", "targets", *source} and
            type(obj["schemaVersion"]) is int and obj["schemaVersion"] == 1 and
            obj["version"] == VERSION and all(obj[k] == v for k, v in source.items()), "manifest scope")
    packages = obj["targets"]
    require(type(packages) is dict and packages and set(packages) <= set(TARGETS), "platform")
    for key, entry in packages.items():
        require(type(entry) is dict and set(entry) == {"archive", "size", "sha256", "binary",
                "binarySize", "binarySha256"} and entry["archive"] == archive_name(key) and
                entry["binary"] == binary_name(key) and type(entry["size"]) is int and
                0 < entry["size"] <= MAX_ZIP and type(entry["binarySize"]) is int and
                0 < entry["binarySize"] <= MAX_BINARY and
                all(type(entry[k]) is str and PIN.fullmatch(entry[k]) for k in ("sha256", "binarySha256")),
                "manifest entry")
    return packages


def manifest(raw, pin, source, target, *, installing=False):
    packages = packages_in_manifest(raw, pin, source)
    require(target in packages, "platform")
    if installing and source["channel"] == "candidate":
        require(set(packages) == set(CANDIDATE_TARGETS), "candidate platforms")
    return packages[target]


def unpack(data, entry):
    require(len(data) == entry["size"] and digest(data) == entry["sha256"], "archive integrity")
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        files = archive.infolist()
        require(len(files) == 1 and not archive.comment, "unexpected member count")
        member = files[0]
        require(member.filename == member.orig_filename == entry["binary"] and
                member.create_system == 3 and member.external_attr == (stat.S_IFREG | 0o755) << 16 and
                member.file_size == entry["binarySize"] and member.header_offset == 0 and
                not (member.extra or member.flag_bits or member.comment) and
                member.compress_type == zipfile.ZIP_DEFLATED, "unexpected member")
        # Never extract paths declared by the ZIP.
        data = archive.read(member)
    require(len(data) == entry["binarySize"] and digest(data) == entry["binarySha256"], "binary integrity")
    return data


def download(base, name, limit):
    url = urllib.parse.urlsplit(base)
    conn = http.client.HTTPSConnection(url.hostname, url.port, timeout=30, context=ssl.create_default_context())
    try:
        conn.request("GET", url.path + "/" + name, headers={"Accept-Encoding": "identity"})
        response = conn.getresponse()
        require(response.status == 200 and not response.getheader("Location") and
                response.getheader("Content-Encoding", "identity") == "identity", "HTTPS response")
        length = response.getheader("Content-Length")
        require(length is None or (length.isdecimal() and int(length) <= limit), "download size")
        data = response.read(limit + 1)
        require(len(data) <= limit and (length is None or len(data) == int(length)), "partial or large file")
        return data
    finally:
        conn.close()


def regular(path, directory=False):
    info = path.lstat()
    require(not (getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT) and
            (stat.S_ISDIR(info.st_mode) if directory else
             stat.S_ISREG(info.st_mode) and info.st_nlink == 1), "unexpected file type or link")
    return info


def local(path, limit):
    require(regular(path).st_size <= limit, "local size")
    with path.open("rb") as fp:
        data = fp.read(limit + 1)
    require(len(data) <= limit, "local size")
    return data


def windows_location(path):
    # No resolve/stat before rejecting UNC paths, device namespaces, ADS and
    # mapped/substituted drives. In particular, a UNC lookup can authenticate.
    require(path.is_absolute() and re.fullmatch(r"[A-Za-z]:", path.drive) and
            all(not re.search(r'[<>:"|?*\x00-\x1f]', part) and not part.endswith((".", " "))
                and not re.match(r"^(?:CON|PRN|AUX|NUL|CONIN\$|CONOUT\$|(?:COM|LPT)[0-9¹²³]) *(?:\.|$)",
                                 part, re.I) for part in path.parts[1:]), "local drive path required")
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    device = ctypes.create_unicode_buffer(32768)
    require(kernel.QueryDosDeviceW(ctypes.c_wchar_p(path.drive), device, len(device))
            and re.fullmatch(r"\\Device\\HarddiskVolume[0-9]+", device.value, re.I)
            and kernel.GetDriveTypeW(ctypes.c_wchar_p(path.anchor)) == 3, "fixed local volume required")


def validate_path(path):
    require(path.is_absolute() and ".." not in path.parts, "use a physical absolute path")
    if os.name == "nt":
        windows_location(path)
    # Inspect the drive and every parent *before* looking up the child. An
    # untrusted junction higher in the path must never be traversed.
    for part in (*reversed(path.parents), path):
        info = regular(part, True)
        if os.name == "nt":
            windows_access(part, "source" if part == path else "ancestor")
        else:
            require(info.st_uid in (0, os.getuid()) and (not info.st_mode & 0o022 or
                    info.st_mode & stat.S_ISVTX), "unsafe parent")
    require(path == path.resolve(strict=True), "use a physical absolute path")


def private(path, directory=True):
    info = regular(path, directory)
    if os.name == "nt":
        windows_access(path, "private")
    else:
        require(info.st_uid == os.getuid() and not info.st_mode & 0o077 and
                (directory or not info.st_mode & 0o7000), "private owner-only location required")


# Match contact_listener_windows.go: DELETE_CHILD is independent of leaf
# ownership. Shared ancestors can grant sibling creation, but not replacement.
WIN_REPLACE = 0x0040 | 0x10000 | 0x40000 | 0x80000 | 0x10000000
WIN_WRITE = WIN_REPLACE | 0x0002 | 0x0004 | 0x0010 | 0x0100 | 0x40000000


def windows_policy(scope, owner, entries):
    bad = "unsafe Windows permissions"
    trusted = {"user", "system", "admins", "installer"}
    if scope == "private":
        require(owner == "user", bad)
    else:
        require(scope in ("ancestor", "source") and owner in trusted, bad)
    found = False
    for kind, flags, mask, trustee in entries:
        inherit_only = flags & 0x08
        if kind == 1 or (inherit_only and scope != "private"):
            continue
        require(kind == 0, bad)  # Refuse unrecognized effective ACEs.
        if scope == "private":
            require(trustee in ("user", "system", "admins"), bad)
            found |= trustee == "user" and not inherit_only
        elif mask & (WIN_REPLACE if scope == "ancestor" else WIN_WRITE):
            require(trustee in trusted, bad)
    require(scope != "private" or found, bad)


def windows_access(path, scope):
    from ctypes import wintypes as w
    adv = ctypes.WinDLL("advapi32", use_last_error=True)
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    ptr, ref = ctypes.c_void_p, ctypes.byref
    bad = "Windows ACL could not be verified"
    token, owner, dacl, sd = w.HANDLE(), ptr(), ptr(), ptr()
    size = w.DWORD()
    require(adv.OpenProcessToken(w.HANDLE(-1), 8, ref(token)), bad)  # TOKEN_QUERY
    try:
        adv.GetTokenInformation(token, 1, None, 0, ref(size))  # TokenUser
        require(0 < size.value <= 16384, bad)
        user = ctypes.create_string_buffer(size.value)
        require(adv.GetTokenInformation(token, 1, ref(user), size.value, ref(size)), bad)
        sid = ptr.from_buffer(user)
        service = ctypes.create_string_buffer(68)  # SECURITY_MAX_SID_SIZE
        domain = ctypes.create_unicode_buffer(256)
        sid_size, domain_size, use = w.DWORD(len(service)), w.DWORD(len(domain)), w.DWORD()
        known_service = scope != "private" and adv.LookupAccountNameW(
            None, w.LPCWSTR(r"NT SERVICE\TrustedInstaller"), ref(service), ref(sid_size),
            domain, ref(domain_size), ref(use))

        def identity(value):
            require(adv.IsValidSid(value), bad)
            if adv.EqualSid(value, sid):
                return "user"
            if adv.IsWellKnownSid(value, 22):
                return "system"
            if adv.IsWellKnownSid(value, 26):
                return "admins"
            if known_service and adv.EqualSid(value, ref(service)):
                return "installer"
            return "other"

        # SE_FILE_OBJECT, OWNER_SECURITY_INFORMATION | DACL_SECURITY_INFORMATION
        require(not adv.GetNamedSecurityInfoW(w.LPWSTR(str(path)), 1, 5, ref(owner), None,
                ref(dacl), None, ref(sd)) and dacl.value and owner.value and adv.IsValidAcl(dacl), bad)
        count = w.WORD.from_address(dacl.value + 4).value
        entries = []
        for idx in range(count):
            ace = ptr()
            require(adv.GetAce(dacl, idx, ref(ace)), bad)
            kind, flags = w.BYTE.from_address(ace.value).value, w.BYTE.from_address(ace.value + 1).value
            if kind != 0:
                entries.append((kind, flags, 0, None))
                continue
            require(w.WORD.from_address(ace.value + 2).value >= 16, bad)
            mask = w.DWORD.from_address(ace.value + 4).value
            entries.append((kind, flags, mask, identity(ptr(ace.value + 8))))
        windows_policy(scope, identity(owner), entries)
    finally:
        if sd.value:
            kernel.LocalFree(sd)
        kernel.CloseHandle(token)


def quarantine(path):
    """Read Apple's quarantine metadata without parsing or mutating the flags."""
    attr = "com.apple.quarantine"
    if attr.encode() not in subprocess.check_output(["/usr/bin/xattr", "-s", path]).splitlines():
        return None
    raw = subprocess.check_output(["/usr/bin/xattr", "-spx", attr, path])
    data = bytes.fromhex(raw.decode("ascii"))
    require(0 < len(data) <= 2048, "invalid quarantine record")
    return data


def zone(path):
    with open(str(path) + ":Zone.Identifier", "rb") as fp:
        data = fp.read(8193)
    require(len(data) <= 8192 and b"\x00" not in data and
            data.splitlines()[:1] == [b"[ZoneTransfer]"] and
            [x.strip() for x in data.splitlines() if x.lower().strip().startswith(b"zoneid")] in
            ([b"ZoneId=3"], [b"ZoneId=4"]), "missing or invalid internet zone")
    return data


def mark(path, archive, expected_zone=None):
    if sys.platform == "darwin":
        # Propagate an existing mark. Local builds and HTTPS downloads without one
        # also get marked; never clear quarantine to make an unsigned build start.
        data = quarantine(archive) if archive else None
        if not data:
            data = ("0081;%x;Lanveris;%s" % (int(time.time()), uuid.uuid4())).encode()
        subprocess.run(["/usr/bin/xattr", "-swx", "com.apple.quarantine", data.hex(), path], check=True)
        require(quarantine(path) == data, "quarantine not preserved")
    elif os.name == "nt":
        # Only an actual browser/Attachment Manager download is eligible on Windows.
        data = zone(archive)
        require(data == expected_zone, "archive zone changed")
        with open(str(path) + ":Zone.Identifier", "xb") as fp:
            fp.write(data)
        require(zone(path) == data, "internet zone not preserved")


def publish(stage, dest):
    """Move the completed directory into place, never replacing even an empty directory."""
    if os.name == "nt":
        os.rename(stage, dest)
        return
    libc = ctypes.CDLL(None, use_errno=True)
    if sys.platform == "darwin":
        rc = libc.renamex_np(os.fsencode(stage), os.fsencode(dest), 4)  # RENAME_EXCL
    else:
        require(hasattr(libc, "renameat2"), "exclusive rename unsupported")
        rc = libc.renameat2(-100, os.fsencode(stage), -100, os.fsencode(dest), 1)  # RENAME_NOREPLACE
    if rc:
        raise OSError(ctypes.get_errno(), "exclusive rename failed")


def native_target():
    machine = platform.machine().lower()
    arch = {"aarch64": "arm64", "arm64": "arm64", "amd64": "amd64", "x86_64": "amd64"}.get(machine, "")
    target = ("windows" if os.name == "nt" else sys.platform) + "-" + arch
    require(target in TARGETS, "unsupported platform")
    return target


def check_installed(dest, pin, source, target):
    private(dest)
    require(set(os.listdir(dest)) == {"manifest.json", binary_name(target)}, "unexpected cached files")
    path = dest / "manifest.json"
    private(path, False)
    entry = manifest(local(path, MAX_MANIFEST), pin, source, target, installing=True)
    exe = dest / entry["binary"]
    private(exe, False)
    require(digest(local(exe, entry["binarySize"])) == entry["binarySha256"], "installed integrity")
    if os.name == "nt":
        zone(exe)
    else:
        require(stat.S_IMODE(exe.lstat().st_mode) == 0o500, "unsafe executable mode")
        if sys.platform == "darwin":
            require(quarantine(exe), "missing quarantine")
    return exe


def install(pin, source, root=None, bundle=None, verify_only=False, target=None):
    require(PIN.fullmatch(pin), "expected approved SHA-256")
    require(target is None or verify_only, "only verification supports cross-platform checks")
    target = target or native_target()
    summary = dict(version=VERSION, platform=target, manifestSha256=pin, channel=source["channel"])
    if not verify_only:
        if source["channel"] == "candidate":
            require(target in CANDIDATE_TARGETS, "unsupported candidate platform")
        require(root is not None, "choose a private root")
        validate_path(root)
        private(root)
        dest = root / ("lanveris-answer-" + target + "-" + pin)
        if os.path.lexists(dest):
            exe = check_installed(dest, pin, source, target)
            return dict(summary, executable=str(exe), reused=True)
        require(os.name != "nt" or bundle is not None, "Windows requires host-saved archive with internet zone")
    if bundle is not None:
        validate_path(bundle)

    def load(name, limit):
        if bundle is not None:
            path = bundle / name
            if os.name == "nt":
                regular(path)  # reject reparse points before requesting the ACL
                windows_access(path, "source")
            return local(path, limit)
        return download(source["baseUrl"], name, limit)

    raw = load("manifest.json", MAX_MANIFEST)
    entry = manifest(raw, pin, source, target, installing=not verify_only)
    binary = unpack(load(entry["archive"], entry["size"]), entry)
    if verify_only:
        return dict(summary, verified=True, binarySha256=entry["binarySha256"])
    archive = bundle / entry["archive"] if bundle else None
    expected_zone = zone(archive) if os.name == "nt" else None
    stage = Path(tempfile.mkdtemp(dir=root, prefix=".pending-"))
    try:
        private(stage)
        exe = stage / entry["binary"]
        for path, payload in ((stage / "manifest.json", raw), (exe, binary)):
            with path.open("xb") as fp:
                if os.name != "nt":
                    os.fchmod(fp.fileno(), 0o600)
                private(path, False)
                fp.write(payload)
        mark(exe, archive, expected_zone)
        if os.name != "nt":
            exe.chmod(0o500)
        check_installed(stage, pin, source, target)
        publish(stage, dest)
    except BaseException:
        if stage.exists():
            shutil.rmtree(stage)
        raise
    return dict(summary, executable=str(dest / entry["binary"]), reused=False)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--manifest-sha256", required=True)
    parser.add_argument("--test-origin")
    parser.add_argument("--base-url")
    parser.add_argument("--bundle", type=Path)
    parser.add_argument("--verify-only", action="store_true")
    parser.add_argument("--target", choices=TARGETS)
    args = parser.parse_args()
    os.umask(0o077)
    try:
        result = install(args.manifest_sha256, settings(args.test_origin, args.base_url),
                         args.root, args.bundle, args.verify_only, args.target)
    except (ValueError, OSError, http.client.HTTPException, subprocess.CalledProcessError, zipfile.BadZipFile) as e:
        parser.exit(1, "Verification or staging failed: " + str(e) + "\n")
    print(json.dumps(result))


if __name__ == "__main__":
    main()
