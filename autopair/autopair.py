"""Bounded, named-recipient pairing for two already authenticated workspaces.

The trusted host owns the channel, caller approvals and original share. No relay,
chat API, shell, remote script or arbitrary endpoint is created or discovered.
"""
import argparse
import hashlib
import http.client
import importlib.util
import json
import os
from pathlib import Path
import re
import secrets
import signal
import socket
import ssl
import stat
import subprocess
import sys
import threading
import time
from datetime import datetime
from types import SimpleNamespace

ORIGIN = "https://lanveris.net"
LIMIT = 32768
SNAPSHOT_LIMIT = 32 << 20  # Same bound as handoffclient, including escaped context.
STEP_SECONDS = 90
# Python 3.9 raises socket.timeout separately from TimeoutError.
TRANSIENT_READ = (ssl.SSLEOFError, ConnectionError, TimeoutError, socket.timeout, http.client.IncompleteRead)
PRIVATE_TEXT = re.compile(r"(?:v2(?:a_|read_|ticket_|f_2\.)|/(?:h|r|api/v2/shares)/)[A-Za-z0-9_-]{43}")
# Script hashes from the reviewed 0.1.0 sender ZIP, not from a handoff.
PINS = {
    "agent.py": "7d3d1b1b8d3c3aecc5c0a55d3196b937d307e3064e063a67ac41c1ac93a94250",
    "pairing.py": "a8891bb62bf36bc0ade669e15171407e510537c121fa7c3e6b3bbff020a2e959",
    "install.py": "9c0d0fc63dc0af40734dde22d6a541fea727195c4dc3d2d0f19ec56e08d9453b",
    "release.json": "d4f8e44b0059af7249fbc85179b61532c8243b0eb0d94a15a12ba031a9f1296f",
}


def require(ok):
    if not ok:
        raise ValueError("pairing denied")


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def encode(doc):
    return json.dumps(doc, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode()


def decode(data, limit=LIMIT):
    def unique(items):
        result = dict(items)
        require(len(items) == len(result))
        return result
    require(type(data) is bytes and len(data) <= limit)
    value = json.loads(data.decode(), object_pairs_hook=unique)
    require(type(value) is dict)
    return value


def epoch(value):
    require(re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}(?:[.][0-9]{1,9})?Z", value))
    # RFC3339Nano from the worker, microseconds from the server. Truncate.
    whole, _, fraction = value[:-1].partition(".")
    return datetime.fromisoformat(whole + "." + fraction.ljust(6, "0")[:6] + "+00:00").timestamp()


def verify_acl(path):
    if sys.platform == "darwin":
        acl = subprocess.check_output(["/bin/ls", "-lde", path], env={"LC_ALL": "C"},
                                      stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
        require(all(b" deny " in line and b" allow " not in line for line in acl.splitlines()[1:]))


def directory(path, private=True):
    require(path.is_absolute() and ".." not in path.parts)
    for parent in (*reversed(path.parents), path):
        info = parent.lstat()
        require(stat.S_ISDIR(info.st_mode) and info.st_uid in (0, os.getuid()))
        require(not info.st_mode & 0o022 or info.st_mode & stat.S_ISVTX)
    if private:
        require(info.st_uid == os.getuid() and stat.S_IMODE(info.st_mode) == 0o700)
        verify_acl(path)


def write_once(path, raw):
    # Publish only complete data and never replace an existing entry.
    directory(path.parent)
    temp = path.with_name("." + secrets.token_hex(16))
    with temp.open("xb") as out:
        try:
            os.fchmod(out.fileno(), 0o600)
            verify_acl(temp)
            out.write(raw)
            out.flush()
            os.fsync(out.fileno())
            os.link(temp, path)
        finally:
            temp.unlink()


class Mailbox:
    """Local adapter only. One new, private directory per approved exchange."""

    def __init__(self, folder, sender):
        directory(folder)
        self.folder = folder
        self.outgoing = {"offer", "ready"} if sender else {"receipt", "finish"}
        if sender:
            require(not any(folder.iterdir()))

    def send(self, kind, data):
        require(kind in self.outgoing and len(data) <= LIMIT)
        write_once(self.folder / kind, data)

    def receive(self, kind, timeout):
        require(kind in {"offer", "ready", "receipt", "finish"} - self.outgoing)
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            directory(self.folder)
            try:
                fd = os.open(self.folder / kind, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
            except FileNotFoundError:
                time.sleep(0.2)
                continue
            with os.fdopen(fd, "rb") as src:
                info = os.fstat(fd)
                require(stat.S_ISREG(info.st_mode) and info.st_uid == os.getuid()
                        and stat.S_IMODE(info.st_mode) == 0o600 and info.st_size <= LIMIT)
                verify_acl(self.folder / kind)
                return src.read(LIMIT + 1)
        raise TimeoutError()


class Exchange:
    """One externally authenticated, peer-bound channel. The tag only detects mixups."""

    def __init__(self, channel, cfg):
        require(re.fullmatch(r"[A-Za-z0-9_@.:-]{1,256}", cfg["conversation"]))
        require(re.fullmatch(r"[A-Za-z0-9\u4e00-\u9fff]{1,10}", cfg["recipient"]))
        require(type(cfg["seconds"]) is int and 10 <= cfg["seconds"] <= 3600)
        self.tag = sha("lanveris-pair-v1\n" + cfg["conversation"])
        self.channel = channel

    def send(self, kind, body):
        try:
            self.channel.send(kind, encode(dict(route=self.tag, body=body)))
        except Exception:
            # A failed ready notification must close the running sender.
            raise ValueError("delivery failed") from None

    def receive(self, kind, timeout):
        require(timeout > 0)
        message = decode(self.channel.receive(kind, min(STEP_SECONDS, timeout)))
        require(set(message) == {"route", "body"} and message["route"] == self.tag)
        require(type(message["body"]) is dict)
        return message["body"]


def trusted_modules(skill):
    scripts = skill / "scripts"
    directory(scripts, private=False)
    for name, expected in PINS.items():
        file = scripts / name
        info = file.lstat()
        require(stat.S_ISREG(info.st_mode) and not info.st_mode & 0o022
                and info.st_uid in (0, os.getuid()) and info.st_size < 1 << 20)
        require(hashlib.sha256(file.read_bytes()).hexdigest() == expected)

    def load(name):
        # Load source only. Never import bytecode from a supplied Skill tree.
        spec = importlib.util.spec_from_file_location(name, scripts / (name + ".py"))
        module = importlib.util.module_from_spec(spec)
        source = Path(spec.origin).read_bytes()
        require(hashlib.sha256(source).hexdigest() == PINS[name + ".py"])
        exec(compile(source, spec.origin, "exec"), module.__dict__)
        return module

    return load("pairing"), load("agent").prepare


def check_content(text, *secrets):
    require(not PRIVATE_TEXT.search(text) and not any(s and s in text for s in secrets))


def wait_finish(exchange, receipt, owner, until):
    # The worker runs independently. Keep its supervisor responsive to an
    # owner stop even when a disconnected channel does not notice EOF.
    seconds = min(STEP_SECONDS, until - time.time())
    require(seconds > 0)
    deadline = time.monotonic() + seconds
    done, replies = threading.Event(), []

    def read():
        try:
            replies.append(exchange.receive("finish", seconds))
        except Exception:
            pass
        finally:
            done.set()

    threading.Thread(target=read, daemon=True).start()
    while not done.wait(0.5):
        if owner.exists("stop"):
            return False
        require(time.monotonic() < deadline)
    return replies == [dict(receipt, status="complete")]


def prepare_sender(prepare, owner, ready_by, notify):
    """Retry one interrupted cold download, never worker startup or a grant."""
    def bounded(root, bundle, action):
        if action != "serve" or bundle is not None:
            return prepare(root, bundle, action)
        for attempt in range(2):
            require(time.time() < ready_by and not owner.exists("stop"))
            try:
                exe = prepare(root, bundle, action)
            except TRANSIENT_READ:
                if attempt or time.time() + 33 >= ready_by or owner.exists("stop"):
                    notify(dict(status="download_unavailable"))
                    raise
                notify(dict(status="download_retrying"))
                time.sleep(3)
                continue
            # Never start a worker after losing the readiness window.
            require(time.time() < ready_by and not owner.exists("stop"))
            return exe
    return bounded


def sender(channel, cfg, skill, root, state, notify):
    """Manage one exchange, including the worker's confirmed stop or recovery."""
    exchange = Exchange(channel, cfg)
    cfg = dict(cfg)
    token = cfg.pop("accessToken")
    pairing, prepare = trusted_modules(skill)
    pairing.summary(cfg, ORIGIN, "invite")
    require(pairing.TOKEN.fullmatch(token) and token != cfg["handoffId"])
    # The native sender also checks the table, but only after the offer.
    check_content(encode(cfg.get("pairs", cfg.get("facts"))).decode(), token)
    owner = pairing.State(root, state, True)
    offers = []
    pairing.emit = offers.append
    pairing.invite(owner, cfg, ORIGIN)
    offer, = offers
    try:
        expires = epoch(offer["expiresAt"])
        exchange.send("offer", offer)
        reply = exchange.receive("receipt", expires - time.time())
        ready_by = min(expires, time.time() + STEP_SECONDS)
        require(reply["invitationId"] == offer["invitationId"])
        # The original invite/accept code checks the full owner approval,
        # time, nonce, replay markers and digest under the exclusive lease.
        with owner.lease() as lease:
            require(lease is not None and not owner.exists("stop") and not owner.exists("cancelled"))
            approved = pairing.accept(owner, dict(cfg, accessToken=token, reply=reply), ORIGIN)
            del token
            complete = False

            def report(doc):
                try:
                    notify(doc)
                except Exception:
                    raise ValueError("notification failed") from None

            def event(doc):
                nonlocal complete
                if doc["status"] == "ready":
                    until = epoch(doc["until"])
                    require(time.time() < ready_by and time.time() < until <= time.time() + cfg["seconds"] + 1)
                    exchange.send("ready", dict(reply, until=doc["until"]))
                    report(doc)
                    complete = wait_finish(exchange, reply, owner, until)
                    # The original supervisor watches this flag, terminates
                    # locally and verifies revocation with the same worker key.
                    owner.mark("stop")
                    if not complete:
                        report(dict(status="delivery_unconfirmed"))
                else:
                    report(doc)

            pairing.emit = event
            bounded = prepare_sender(prepare, owner, ready_by, report)
            code = pairing.serve(bounded, SimpleNamespace(root=root, bundle=None), approved, owner, lease)
            return code or int(not complete or not owner.confirmed())
    finally:
        # An incomplete invitation cannot subsequently be used to start a grant.
        if not owner.exists("claimed"):
            pairing.emit = lambda doc: None
            pairing.stop(prepare, root, owner, ORIGIN)


def https(path, token, suffix="", payload=None, until=None):
    """The receiver never follows redirects or uses routes supplied by remote data."""
    require(re.fullmatch(r"/api/v2/shares/[A-Za-z0-9_-]{43}", path))
    require(suffix in ("", "/qa/ask", "/qa/result") and bool(suffix) == (payload is not None))
    timeout = 12 if until is None else min(12, until - time.time())
    require(timeout > 0)
    headers = {"Accept": "application/json"}
    if token is not None:
        require(re.fullmatch(r"v2read_[A-Za-z0-9_-]{43}", token))
        headers["Authorization"] = "Bearer " + token
    if payload is not None:
        headers["Content-Type"] = "application/json"
    conn = http.client.HTTPSConnection("lanveris.net", timeout=timeout)
    try:
        conn.connect()
        if until is not None:
            require(time.time() < until)
        conn.request("POST" if suffix else "GET", path + suffix, encode(payload) if suffix else None, headers)
        response = conn.getresponse()
        require(response.status == 200 and response.headers.get_content_type() == "application/json")
        limit = LIMIT if suffix else SNAPSHOT_LIMIT
        length = response.headers.get("Content-Length")
        if length is not None:
            require(re.fullmatch(r"[0-9]{1,10}", length) and int(length) <= limit)
        body = response.read(limit + 1)
        if length is not None and len(body) < int(length):
            # A bounded HTTPResponse.read(n) can return early on EOF without
            # raising IncompleteRead. Never parse or log a partial answer.
            raise http.client.IncompleteRead(b"", int(length) - len(body))
        return decode(body, limit)
    finally:
        conn.close()


def read_snapshot(path, token, until):
    """Only retry transport interruptions. Never bypass TLS verification."""
    for attempt in range(3):
        try:
            return https(path, token, until=until)
        except TRANSIENT_READ:
            if attempt == 2 or time.time() + 3 >= until:
                raise
            time.sleep(3)


def wait_online(path, token, handoff, until):
    for turn in range(4):
        if turn:
            require(time.time() + 3 < until)
            time.sleep(3)
        current = read_snapshot(path, token, until)
        require(current["handoffId"] == handoff)
        if "httpQuestions" in current:
            qa = current["httpQuestions"]
            require(qa["protocol"] == "lanveris-http-qa-v1" and qa["needsSeparatePass"] is False
                    and qa["method"] == "POST" and qa["contentType"] == "application/json"
                    and qa["askSuffix"] == "/qa/ask" and qa["resultSuffix"] == "/qa/result"
                    and qa["askFields"] == ["clientKey", "requestId", "question"]
                    and qa["resultFields"] == ["clientKey", "requestId"])
            return min(until, epoch(qa["until"]))
    raise TimeoutError()


class RequestUnconfirmed(Exception):
    """No definitive result after bounded retries. Never start a new grant."""


def ask(path, token, key, question, until):
    # Keep the exact private query alive across lost responses. Never retry a
    # rejected or malformed response or exceed ten result attempts.
    query = dict(clientKey=key, requestId=secrets.token_urlsafe(32))
    pending = False
    polls = retries = 0
    until = min(until, time.time() + STEP_SECONDS - 10)
    while polls < 10:
        if pending or retries:
            if time.time() + 3 >= until:
                break
            time.sleep(3)
        if time.time() >= until:
            break
        try:
            if pending:
                polls += 1
                reply = https(path, token, "/qa/result", query, until)
            else:
                reply = https(path, token, "/qa/ask", dict(query, question=question), until)
        except (OSError, http.client.IncompleteRead) as exc:
            if isinstance(exc, (ssl.SSLError, InterruptedError)) and not isinstance(exc, ssl.SSLEOFError):
                raise
            retries += 1
            if retries > 2:
                break
            continue
        require(time.time() < until and reply["requestId"] == query["requestId"])
        status = reply["status"]
        if status == "answered":
            require(type(reply["answer"]) is str and reply["answer"].strip())
            return dict(status=status, answer=reply["answer"])
        if status == "paused":
            return dict(status=status)
        require(status == "pending")
        pending = True
    raise RequestUnconfirmed()


def receive(channel, cfg, *, save=None):
    """Ask exactly the one locally approved question. Keep the key in memory."""
    exchange = Exchange(channel, cfg)
    require(set(cfg) - {"readToken"} == {"url", "recipient", "conversation", "seconds", "question"})
    question = cfg["question"]
    require(question.strip() and question.isprintable() and len(question.encode()) <= 2048)
    match = re.fullmatch(re.escape(ORIGIN) + r"/h/([A-Za-z0-9_-]{43})", cfg["url"])
    require(match)
    path = "/api/v2/shares/" + match[1]
    token = cfg.get("readToken")
    check_content(question, token, match[1])
    handoff = read_snapshot(path, token, time.time() + 45)["handoffId"]
    require(re.fullmatch(r"[A-Za-z0-9_-]{12,128}", handoff))
    offer = exchange.receive("offer", STEP_SECONDS)
    require(set(offer) - {"topic", "questions"} == {
        "recipient", "invitationId", "shareDigest", "mode", "entries", "seconds", "expiresAt"})
    require(offer["recipient"] == cfg["recipient"] and offer["shareDigest"] == sha(ORIGIN + "\n" + handoff))
    require(offer["mode"] in ("pairs", "facts") and type(offer["entries"]) is int and 1 <= offer["entries"] <= 20)
    require(type(offer["seconds"]) is int and offer["seconds"] == cfg["seconds"])
    require(re.fullmatch("[a-f0-9]{32}", offer["invitationId"]))
    if "questions" in offer:
        qs = offer["questions"]
        require(type(qs) is list and len(qs) == offer["entries"] and question in qs)
    start = time.time()
    expires = epoch(offer["expiresAt"])
    require(start < expires <= start + 600)
    key = secrets.token_urlsafe(32)
    receipt = dict(invitationId=offer["invitationId"], clientDigest=sha(key))
    exchange.send("receipt", receipt)
    status = "failed"
    try:
        ready = exchange.receive("ready", expires - time.time())
        require(time.time() < expires and ready == dict(receipt, until=ready["until"]))
        until = epoch(ready["until"])
        require(time.time() < until <= time.time() + cfg["seconds"] + 1)
        until = wait_online(path, token, handoff, min(until, time.time() + STEP_SECONDS - 10))
        result = ask(path, token, key, question, until)
        if save is not None:
            save(result)
        status = "complete"
    finally:
        # Losing a notification must never discard an accepted answer or
        # replace the original error (especially RequestUnconfirmed).
        try:
            exchange.send("finish", dict(receipt, status=status))
        except ValueError:
            if status == "complete":
                result = dict(result, finish="unconfirmed")
    return result


def receive_file(channel, cfg, path, notify):
    result = receive(channel, cfg, save=lambda doc: write_once(path, encode(doc)))
    if result.get("finish") == "unconfirmed":
        notify(dict(status="finish_unconfirmed"))
    notify(dict(status=result["status"]))
    return int(result["status"] != "answered")


def show(event):
    print(json.dumps(event), flush=True)


def interrupted(*_):
    raise InterruptedError()


def main():
    os.umask(0o077)
    parser = argparse.ArgumentParser(allow_abbrev=False)
    commands = parser.add_subparsers(dest="role", required=True)
    for role in ("sender", "receive"):
        cmd = commands.add_parser(role, allow_abbrev=False)
        for option in ("mailbox", *(("root", "state", "skill") if role == "sender" else ("result",))):
            cmd.add_argument("--" + option, type=Path, required=True)
    args = parser.parse_args()
    try:
        require(not sys.stdin.isatty() and os.name == "posix")
        require(args.mailbox.is_absolute())
        signal.signal(signal.SIGTERM, interrupted)
        signal.signal(signal.SIGINT, interrupted)
        data = decode(sys.stdin.buffer.read(LIMIT + 1))
        channel = Mailbox(args.mailbox, args.role == "sender")
        if args.role == "sender":
            require(not args.root.is_relative_to(args.mailbox) and not args.mailbox.is_relative_to(args.root))
            return sender(channel, data, args.skill, args.root, args.state, show)
        directory(args.result.parent)
        require(not args.result.is_relative_to(args.mailbox) and not os.path.lexists(args.result))
        return receive_file(channel, data, args.result, show)
    except RequestUnconfirmed:
        show(dict(status="request_unconfirmed"))
        return 1
    except (Exception, KeyboardInterrupt):
        show(dict(status="pairing_failed"))
        return 1


if __name__ == "__main__":
    sys.exit(main())
