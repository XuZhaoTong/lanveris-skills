"""Pair two workspaces over a host-approved, authenticated duplex pipe.

The host chooses both endpoints before opening the pipe. Never route by information
from a file share or from any message. The stream carries only pairing envelopes.
"""
import argparse
import importlib.util
import os
from pathlib import Path
import select
import signal
import stat
import sys
import time


def library():
    path = Path(__file__).resolve().with_name("autopair.py")
    spec = importlib.util.spec_from_file_location("autopair", path)
    module = importlib.util.module_from_spec(spec)
    exec(compile(path.read_bytes(), str(path), "exec"), module.__dict__)
    return module


api = library()
require = api.require


class Duplex:
    def __init__(self, sender, reader=0, writer=1):
        require(not os.isatty(reader) and not os.isatty(writer))
        self.reader, self.writer = reader, writer
        self.outbound = iter(("offer", "ready") if sender else ("receipt", "finish"))
        self.inbound = iter(("receipt", "finish") if sender else ("offer", "ready"))
        os.set_blocking(reader, False)
        os.set_blocking(writer, False)

    def send(self, kind, data):
        require(next(self.outbound) == kind and 0 < len(data) <= api.LIMIT)
        payload = kind.encode("ascii") + b"\n" + data
        left = memoryview(len(payload).to_bytes(4, "big") + payload)
        deadline = time.monotonic() + 10
        while left:
            remaining = deadline - time.monotonic()
            require(remaining > 0 and select.select([], [self.writer], [], remaining)[1])
            n = os.write(self.writer, left)
            require(n > 0)
            left = left[n:]

    def receive(self, kind, timeout):
        require(next(self.inbound) == kind)
        deadline = time.monotonic() + min(600, timeout)

        def read(count):
            data = bytearray()
            while len(data) < count:
                remaining = deadline - time.monotonic()
                if remaining <= 0 or not select.select([self.reader], [], [], remaining)[0]:
                    raise TimeoutError()
                block = os.read(self.reader, count - len(data))
                require(block)
                data.extend(block)
            return bytes(data)

        length = int.from_bytes(read(4), "big")
        require(2 < length <= api.LIMIT + 8)
        tag, sep, data = read(length).partition(b"\n")
        require(tag == kind.encode("ascii") and sep and 0 < len(data) <= api.LIMIT)
        return data


def request(path):
    api.directory(path.parent)
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    with os.fdopen(fd, "rb") as src:
        info = os.fstat(fd)
        require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                and stat.S_IMODE(info.st_mode) == 0o600 and info.st_nlink == 1)
        api.verify_acl(path)
        return api.decode(src.read(api.LIMIT + 1))


def report(event):
    # stdout is reserved for pairing. Never include the question or answer.
    allowed = ("status", "until", "answered", "paused", "retries", "revocation")
    data = {key: event[key] for key in allowed if key in event}
    print(api.encode(data).decode(), file=sys.stderr, flush=True)


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(allow_abbrev=False)
    commands = parser.add_subparsers(dest="role", required=True)
    for role in ("sender", "receive"):
        cmd = commands.add_parser(role, allow_abbrev=False)
        cmd.add_argument("--input", type=Path, required=True)
        for opt in (("root", "state", "skill") if role == "sender" else ("result",)):
            cmd.add_argument("--" + opt, type=Path, required=True)
    args = parser.parse_args()
    try:
        signal.signal(signal.SIGTERM, api.interrupted)
        signal.signal(signal.SIGINT, api.interrupted)
        cfg = request(args.input)
        channel = Duplex(args.role == "sender")
        if args.role == "sender":
            return api.sender(channel, cfg, args.skill, args.root, args.state, report)
        api.directory(args.result.parent)
        require(not os.path.lexists(args.result))
        result = api.receive(channel, cfg)
        api.write_once(args.result, api.encode(result))
        report(dict(status=result["status"]))
        return int(result["status"] != "answered")
    except api.RequestUnconfirmed:
        report(dict(status="request_unconfirmed"))
        return 1
    except (Exception, KeyboardInterrupt):
        report(dict(status="pairing_failed"))
        return 1


if __name__ == "__main__":
    sys.exit(main())
