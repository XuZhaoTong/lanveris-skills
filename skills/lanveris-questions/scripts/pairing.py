"""Invite one recipient, report local grant activity, and stop independent of the original session."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import signal
import subprocess
import sys
import threading
import time


HERE = Path(__file__).resolve().parent
LIMIT = 32 << 10
TOKEN = re.compile(r"[a-zA-Z0-9_-]{12,128}")
CONFIRMED = {"revoked", "ended"}
HEX = re.compile(r"[0-9a-f]{64}")
ALIAS = re.compile(r"[A-Za-z0-9\u4e00-\u9fff]{1,10}")
INVITE_SECONDS = 600
RETAIN_SECONDS = 24 * 3600


def require(condition):
    if not condition:
        raise ValueError()


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8")


def decode(data, limit):
    def unique(items):
        obj = dict(items)
        require(len(obj) == len(items))
        return obj

    require(len(data) <= limit)
    obj = json.loads(data.decode("utf-8"), object_pairs_hook=unique)
    require(type(obj) is dict)
    return obj


def scope(cfg, origin):
    content = "facts" if "facts" in cfg else "pairs"
    require(cfg["origin"] == origin and TOKEN.fullmatch(cfg["handoffId"]))
    require(type(cfg["seconds"]) is int and 10 <= cfg["seconds"] <= 3600)
    require(type(cfg[content]) is list and 1 <= len(cfg[content]) <= 20)
    return content


def approval(data, origin):
    cfg = decode(data, LIMIT)
    content = scope(cfg, origin)
    pairing = "clientDigest" if "clientDigest" in cfg else "pairMode"
    require(set(cfg) == {"origin", "handoffId", "accessToken", "seconds", content, pairing})
    require(TOKEN.fullmatch(cfg["accessToken"]) and cfg["accessToken"] != cfg["handoffId"])
    # The verified worker validates every literal, alias and total byte limit.
    # Never infer pass mode from an omitted, malformed or untrusted digest.
    if pairing == "clientDigest":
        require(HEX.fullmatch(cfg["clientDigest"]) and cfg["clientDigest"] != "0" * 64)
    else:
        require(cfg.pop("pairMode") == "pass")
        cfg["pass"] = secrets.token_urlsafe(32)
    cfg["workerKey"] = secrets.token_urlsafe(32)
    require(len(encode(cfg)) <= LIMIT)
    return cfg


def utc(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def timestamp(value):
    require(re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\d(?:\.\d{1,9})?Z", value, re.ASCII))
    return datetime.strptime(value[:19], "%Y-%m-%dT%H:%M:%S").replace(tzinfo=timezone.utc).timestamp()


def sha(text):
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def approved_questions(cfg, content):
    """Repeat only the explicitly approved, ordered question strings over the trusted channel."""
    if "shareQuestions" not in cfg:
        return None
    questions = cfg["shareQuestions"]
    require(type(questions) is list and len(questions) == len(cfg[content]))
    for item, question in zip(cfg[content], questions):
        if content == "pairs":
            require(type(item) is list and len(item) == 2)
            canonical = item[0]
        else:
            require(type(item) is dict)
            canonical = item["question"]
        require(isinstance(question, str) and question == canonical and question.strip()
                and question.isprintable() and len(question.encode()) <= 2048)
    require(sum(len(q.encode()) for q in questions) <= 4096)
    return questions


def summary(cfg, origin, pairing, expires=None):
    content = scope(cfg, origin)
    recipient, extra = None, {}
    if pairing == "invite":
        if "topic" in cfg:
            require(ALIAS.fullmatch(cfg["topic"]))
            extra["topic"] = cfg["topic"]
        keys = {"origin", "handoffId", "recipient", "conversation", "seconds", content, *extra}
        if approved_questions(cfg, content):
            keys.add("shareQuestions")
        require(set(cfg) == keys)
        recipient = cfg["recipient"]
        require(ALIAS.fullmatch(recipient) and
                re.fullmatch(r"[A-Za-z0-9_@.:-]{1,256}", cfg["conversation"]))
    return dict(shareDigest=sha(origin + "\n" + cfg["handoffId"]), recipient=recipient,
                seconds=cfg["seconds"], mode=content, entries=len(cfg[content]),
                pairing=pairing, expiresAt=expires, **extra)


def binding(nonce, expires, cfg):
    # Bind the full approval, including the host's own conversation ID, but
    # never store the ID, invitation nonce, questions or answers on disk.
    return sha(json.dumps([nonce, expires, cfg], sort_keys=True, allow_nan=False)).encode("ascii")


def invite(state, cfg, origin):
    expires = utc(time.time() + INVITE_SECONDS)
    info = summary(cfg, origin, "invite", expires)
    nonce = secrets.token_hex(16)
    state.save("binding", binding(nonce, expires, cfg))
    state.save("grant.json", encode(info))
    # The public wording is delivered once, never written to the grant or the owner status.
    if "shareQuestions" in cfg:
        info["questions"] = cfg["shareQuestions"]
    del info["pairing"]
    emit(dict(info, invitationId=nonce))
    return 0


def accept(state, cfg, origin):
    reply, token = cfg.pop("reply"), cfg.pop("accessToken")
    require(type(reply) is dict and set(reply) == {"invitationId", "clientDigest"})
    nonce = reply["invitationId"]
    require(re.fullmatch("[0-9a-f]{32}", nonce))
    info = state.info()
    expires = info["expiresAt"]
    end = timestamp(expires)
    require(info == summary(cfg, origin, "invite", expires) and
            end - INVITE_SECONDS <= time.time() < end)
    require(secrets.compare_digest(state.read("binding", 64), binding(nonce, expires, cfg)))
    del cfg["recipient"], cfg["conversation"]
    cfg.pop("topic", None)
    cfg.pop("shareQuestions", None)
    approved = approval(encode(dict(cfg, accessToken=token, clientDigest=reply["clientDigest"])), origin)
    # Never accept an old client key across invitations in this private root.
    # Exclusive creation also resolves simultaneous replies to one invitation.
    require(not state.exists("claimed"))
    state.save(".paired-" + sha(approved["clientDigest"]), in_root=True)
    state.save("claimed")
    state.remove("binding")
    return approved


class State:
    """Allocate a new directory per grant. Never reuse a previous stop key."""

    def __init__(self, root, path, create):
        self.path = path
        kit = runpy.run_path(str(HERE / "install.py"))
        self.private = kit["private"]
        self.local = kit["local"]
        require(path.parent == root and re.fullmatch(r"[a-zA-Z0-9_-][a-zA-Z0-9._-]{0,79}", path.name))
        if os.name == "nt":
            kit["windows_location"](path)
        kit["validate_path"](root)
        self.check(root, True)
        if create:
            path.mkdir(mode=0o700)
        kit["validate_path"](path)
        self.check(path, True)
        if create:
            self.save("lease")

    def check(self, path, directory=False):
        self.private(path, directory)
        if sys.platform == "darwin":
            # Owner-only mode bits can coexist with an inherited allow ACL.
            info = subprocess.check_output(["/bin/ls", "-lde", path], env={"LC_ALL": "C"},
                                           stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=5)
            require(all(b" deny " in row and b" allow " not in row for row in info.splitlines()[1:]))

    def save(self, name, data=b"", *, in_root=False):
        path = (self.path.parent if in_root else self.path) / name
        with path.open("xb") as fp:
            self.check(path)
            fp.write(data)
            fp.flush()
            os.fsync(fp.fileno())

    def mark(self, name):
        try:
            self.save(name)
        except FileExistsError:
            self.check(self.path / name)

    def read(self, name, limit):
        path = self.path / name
        self.check(path)
        return self.local(path, limit)

    def exists(self, name):
        try:
            self.check(self.path / name)
            return True
        except FileNotFoundError:
            return False

    def remove(self, name):
        # Unlink the fixed directory entry itself. Never follow links.
        (self.path / name).unlink(missing_ok=True)

    def confirmed(self):
        return self.exists("confirmed")

    def info(self):
        # Only allow listed public metadata through to the host. Never copy
        # unrecognized local data to terminal output or the trusted channel.
        doc = decode(self.read("grant.json", 1024), 1024)
        require(set(doc) - {"topic"} == {"pairing", "recipient", "shareDigest", "mode",
                                        "seconds", "entries", "expiresAt"})
        if "topic" in doc:
            require(doc["pairing"] == "invite" and ALIAS.fullmatch(doc["topic"]))
        require(doc["pairing"] in {"invite", "digest", "pass"} and HEX.fullmatch(doc["shareDigest"]))
        require(doc["mode"] in {"pairs", "facts"} and type(doc["seconds"]) is int and
                10 <= doc["seconds"] <= 3600 and type(doc["entries"]) is int and 1 <= doc["entries"] <= 20)
        if doc["pairing"] == "invite":
            require(ALIAS.fullmatch(doc["recipient"]))
            timestamp(doc["expiresAt"])
        else:
            require(doc["recipient"] is None and doc["expiresAt"] is None)
        return doc

    def until(self):
        if self.exists("ready"):
            value = self.read("ready", 40).decode("ascii")
            timestamp(value)
            return value
        return None

    @contextmanager
    def lease(self):
        # The lease is held through preparation and child exit. Revoke must
        # never wait on it. On POSIX a child inherits the lock even if the
        # supervisor crashes. Closing the last descriptor releases it.
        self.check(self.path / "lease")
        with (self.path / "lease").open("r+b") as fp:
            if os.name == "nt":
                import msvcrt
                try:
                    msvcrt.locking(fp.fileno(), msvcrt.LK_NBLCK, 1)
                except PermissionError:
                    fp = None
            else:
                import fcntl
                try:
                    fcntl.flock(fp, fcntl.LOCK_EX | fcntl.LOCK_NB)
                except BlockingIOError:
                    fp = None
            yield fp

    def count(self, progress, status):
        progress[status] += 1
        require(progress["answered"] + progress["paused"] <= 20)
        self.save("progress.tmp", encode(progress))
        os.replace(self.path / "progress.tmp", self.path / "progress.json")

    def hold(self):
        # Start the retention window only once the managed worker has
        # stopped. Concurrent retries must not move the deadline forward.
        self.remove("pass")
        self.mark("stop")
        try:
            self.save("retained", utc(time.time()).encode("ascii"))
        except FileExistsError:
            self.check(self.path / "retained")

    def cleanup_after(self):
        if not self.exists("retained"):
            return None
        # A restored file's modification time alone is not a stop record.
        saved = timestamp(self.read("retained", 20).decode("ascii"))
        modified = (self.path / "retained").stat().st_mtime
        cutoff = int(max(saved, modified)) + RETAIN_SECONDS + 1
        until = self.until()
        if until:
            cutoff = max(cutoff, int(timestamp(until)) + 1)
        return cutoff

    def recovery(self, origin):
        cfg = decode(self.read("worker.json", 1024), 1024)
        require(set(cfg) == {"origin", "handoffId", "workerKey"} and cfg["origin"] == origin)
        require(TOKEN.fullmatch(cfg["handoffId"]) and re.fullmatch(r"[a-zA-Z0-9_-]{43}", cfg["workerKey"]))
        return cfg

    def forget(self):
        # Keep the directory to prevent accidental reuse.
        for name in ("pass", "worker.json"):
            self.remove(name)


def emit(event):
    print(json.dumps(event), flush=True)


def revoke(exe, cfg):
    try:
        reply = subprocess.run([exe, "revoke"], input=encode(cfg), capture_output=True, timeout=8)
        doc = decode(reply.stdout, 256)
        if reply.returncode == 0 and set(doc) == {"status"} and doc["status"] in CONFIRMED:
            return doc["status"]
    except (OSError, subprocess.SubprocessError, ValueError, TypeError):
        pass
    return "revoke_unconfirmed"


def receipt(state, status, activated):
    # A 410 before ready cannot exclude a delayed open. Publish a positive
    # stop receipt before removing credentials so concurrent cleanup can tell
    # a confirmed stop from a missing key, even if its own request failed.
    if status == "revoked" or (status == "ended" and activated):
        state.mark("confirmed")
    elif state.confirmed():
        status = "ended"
    else:
        return "revoke_unconfirmed"
    state.forget()
    return status


def stop(prepare, root, state, origin):
    # A managed grant can be stopped locally even if its recovery credential
    # is truncated or unreadable. Legacy directories have no lease or grant
    # metadata and still require a verified credential before any writes.
    managed = state.exists("lease") and state.exists("grant.json")
    if managed:
        state.mark("stop")
    try:
        cfg = state.recovery(origin)
    except FileNotFoundError:
        if state.confirmed():
            state.forget()
            emit({"status": "ended"})
            return 0
        if state.exists("cancelled"):
            state.forget()
            emit({"status": "cancelled"})
            return 0
        # An unused invitation is cancellable without preparing any worker.
        info = state.info()
        if not managed:
            state.mark("stop")
        require(info["pairing"] == "invite")
        with state.lease() as lease:
            require(lease is not None and not state.exists("claimed"))
            state.mark("cancelled")
            state.remove("binding")
        emit({"status": "cancelled"})
        return 0
    if not managed:
        state.mark("stop")
    try:
        try:
            activated = state.until() is not None
        except (OSError, ValueError, subprocess.SubprocessError):
            activated = False  # A damaged receipt cannot prevent a positive revoke.
        status = receipt(state, revoke(prepare(root, None, "revoke"), cfg), activated)
    finally:
        state.remove("pass")
        # Even when preparation is unavailable a stopped orphan needs a
        # finite recovery window. The live supervisor records its own exit.
        if state.exists("worker.json") and state.exists("lease"):
            with state.lease() as lease:
                if lease is not None:
                    state.hold()
    emit({"status": status})
    return int(status not in CONFIRMED)


def cleanup(state, origin):
    # Only ever clean one explicitly selected private directory, offline.
    # Never delete a recovery credential merely because open returned 410.
    if state.exists("grant.json"):
        state.info()
    else:
        # An older launcher had no lease or metadata. Require an explicit
        # stop and a valid credential, then start a new full hold period.
        require(state.exists("stop"))
        state.recovery(origin)
        state.mark("lease")
    with state.lease() as lease:
        if lease is None:
            emit({"status": "busy"})
            return 1
        if state.confirmed() or state.exists("cancelled"):
            state.forget()
            state.remove("binding")
            emit({"status": "ended" if state.confirmed() else "cancelled"})
            return 0
        if state.exists("cleared"):
            state.forget()
            emit({"status": "cleared_unconfirmed"})
            return 0
        if not state.exists("worker.json"):
            info = state.info()
            require(info["pairing"] == "invite" and not state.exists("claimed") and
                    time.time() >= timestamp(info["expiresAt"]))
            state.mark("cancelled")
            state.remove("binding")
            emit({"status": "cancelled"})
            return 0
        state.recovery(origin)
        require(state.exists("stop"))
        state.hold()
        after = state.cleanup_after()
        if time.time() < after:
            emit({"status": "revoke_unconfirmed", "cleanupAfter": utc(after)})
            return 1
        state.mark("cleared")
        state.forget()
        emit({"status": "cleared_unconfirmed"})
        return 0


PHASES = {
    "invited": "等待对方确认邀请", "invitation_expired": "邀请已过期",
    "opening": "正在准备答疑", "ready": "已就绪", "exhausted": "已达到题数上限",
    "stopping": "本机正在停答，等待服务确认", "ended": "服务已确认结束",
    "cancelled": "未开通，已取消", "revoke_unconfirmed": "服务尚未确认停答，请重试撤销",
    "cleared_unconfirmed": "本机凭据已清除，服务未确认停答",
}


def report(state, as_json):
    info = state.info()
    progress = dict(answered=0, paused=0, retrying=0, exhausted=0)
    if state.exists("progress.json"):
        counts = decode(state.read("progress.json", 256), 256)
        require(set(counts) == set(progress) and all(type(v) is int and v >= 0 for v in counts.values()))
        require(counts["answered"] + counts["paused"] <= 20 and counts["exhausted"] <= 1)
        progress = counts
    until = state.until()
    with state.lease() as lease:
        running = lease is None
    if state.confirmed():
        phase = "ended"
    elif state.exists("cleared"):
        phase = "cleared_unconfirmed"
    elif state.exists("cancelled"):
        phase = "cancelled"
    elif state.exists("stop"):
        phase = "stopping" if running else "revoke_unconfirmed"
    elif info["pairing"] == "invite" and not state.exists("claimed"):
        phase = "invited" if timestamp(info["expiresAt"]) > time.time() else "invitation_expired"
    elif not running or (until and timestamp(until) <= time.time()):
        phase = "revoke_unconfirmed"
    elif not until:
        phase = "opening"
    else:
        phase = "exhausted" if progress["exhausted"] else "ready"
    try:
        origin = json.loads((HERE / "release.json").read_bytes())["origin"]
        state.recovery(origin)
        secret = True
    except (OSError, KeyError, ValueError, TypeError, subprocess.SubprocessError):
        secret = False
    after = state.cleanup_after() if phase == "revoke_unconfirmed" and secret else None
    action = "revoke" if phase not in {"ended", "cancelled", "cleared_unconfirmed"} else None
    if phase == "invitation_expired" or (not action and secret) or (after and time.time() >= after):
        action = "cleanup"
    info["shareDigest"] = info["shareDigest"][:12]
    result = dict(info, status=phase, until=until, answered=progress["answered"], paused=progress["paused"],
                  retries=progress["retrying"], limit=20, running=running, action=action,
                  recoveryAvailable=secret, cleanupAfter=utc(after) if after else None)
    if as_json:
        emit(result)
        return 0
    who = info["recipient"] or ("指定密钥持有人" if info["pairing"] == "digest" else "首位使用独立口令者")
    mode = "逐字匹配" if info["mode"] == "pairs" else "核准摘录，允许有限换问法"
    topic = info["topic"] + "，" if "topic" in info else ""
    lines = [f"分享 {info['shareDigest']}　对象 {who}",
             f"范围 {topic}{info['entries']} 条，{mode}。只答核准内容，其余暂停。",
             f"时限 {info['seconds']} 秒" + (f"，截至 {until}" if until else "，尚无就绪回执"),
             f"用量 已答 {result['answered']}，暂停 {result['paused']}，上限 20 题，重试提示 {result['retries']} 次",
             f"状态 {PHASES[phase]}"]
    if phase == "invited":
        lines.append(f"请在 {info['expiresAt']} 前核对原对话、分享和对象。")
    if not secret and phase in {"ready", "exhausted", "stopping", "revoke_unconfirmed"}:
        lines.append("撤销凭据不可用。请停止托管任务，恢复原凭据后重试撤销。" if running else
                     "撤销凭据不可用。请恢复原凭据后重试撤销。")
    if after:
        lines.append(f"如一直未获确认，可在 {utc(after)} 后用 cleanup 清理本机凭据。")
    if action:
        lines.append(("停答" if action == "revoke" else "清理") +
                     f'　python3 -IB scripts/pairing.py {action} --root "$PRIVATE_ROOT" --state "$GRANT_DIR"')
    sys.stdout.buffer.write(("\n".join(lines) + "\n").encode("utf-8"))
    return 0


def watch_stop(child, path, done):
    # An idle or offline worker can be silent until expiry. Cancel it even
    # when the independent revoker cannot reach the service. The main thread
    # keeps reading the worker's own bounded cleanup receipt on POSIX.
    while not done.wait(0.05):
        try:
            if not path.exists():
                continue
        except OSError:
            pass
        if child.poll() is None:
            child.terminate()
            if not done.wait(6) and child.poll() is None:
                child.kill()
        return


def terminate(child):
    if child.poll() is None:
        child.terminate()
        try:
            child.wait(timeout=6)
        except subprocess.TimeoutExpired:
            child.kill()
            child.wait()
    child.stdin.close()
    with child.stdout:
        # The worker may have revoked the grant while its supervisor was
        # interrupted. A second attempt may only see 410, even before ready.
        if child.returncode == 0:
            try:
                return decode(child.stdout.read(257), 256) == {"status": "revoked"}
            except (OSError, ValueError, TypeError):
                pass
    return False


def launch_worker(exe, lease):
    pipes = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    if os.name == "nt":
        return subprocess.Popen([exe, "serve"], **pipes), None
    # A supervisor killed with SIGKILL cannot run its watcher or finally.
    # Only the supervisor holds the writer. EOF cancels the managed worker,
    # while its copy of the lease keeps cleanup out until the worker exits.
    reader, writer = os.pipe()
    try:
        child = subprocess.Popen([exe, "serve-managed", str(reader)],
                                 pass_fds=(lease.fileno(), reader), **pipes)
        return child, writer
    except BaseException:
        os.close(writer)
        raise
    finally:
        os.close(reader)


def serve(prepare, args, cfg, state, lease):
    recovery = {key: cfg[key] for key in ("origin", "handoffId", "workerKey")}
    state.save("worker.json", encode(recovery))
    # A stop can arrive during a long download. Save recovery first so
    # revoke can validate the target before writing a cancellation flag.
    try:
        exe = prepare(args.root, args.bundle, "serve")
        if (state.path / "stop").exists():
            state.mark("cancelled")
            state.forget()
            emit({"status": "cancelled"})
            return 1
        child, guard = launch_worker(exe, lease)
    except (Exception, KeyboardInterrupt):
        state.mark("cancelled")
        state.forget()  # No input reached the executable.
        raise
    progress = dict(answered=0, paused=0, retrying=0, exhausted=0)
    ready = False
    final = None
    done = threading.Event()
    watcher = threading.Thread(target=watch_stop, args=(child, state.path / "stop", done), daemon=True)
    try:
        watcher.start()
        with child.stdin:
            child.stdin.write(encode(cfg))
        password = cfg.get("pass")
        cfg.clear()
        while True:
            raw = child.stdout.readline(1025)
            if not raw:
                break
            doc = decode(raw, 1024)
            status = doc["status"]
            if status == "ready":
                require(not ready and set(doc) == {"status", "until"})
                timestamp(doc["until"])
                if password and not (state.path / "stop").exists():
                    state.save("pass", password.encode("ascii"))
                    password = None
                state.save("ready", doc["until"].encode("ascii"))
                ready = True
                if (state.path / "stop").exists():
                    continue
            elif status in {"retrying", "answered", "paused", "exhausted"}:
                require(set(doc) == {"status"} and (ready or status == "retrying"))
                state.count(progress, status)
            else:
                require(status in CONFIRMED | {"expired", "error", "invalid_input", "revoke_unconfirmed"})
                require(set(doc) <= {"status", "revocation"} and
                        doc.get("revocation") in CONFIRMED | {"revoke_unconfirmed", None})
                final = doc
                break
            emit(doc)
        code = child.wait(timeout=6)
        if final is None and (state.path / "stop").exists():
            # Windows termination and some hosts provide no child receipt.
            final, code = {"status": "revoke_unconfirmed"}, 1
        require(final is not None)
        if final["status"] in CONFIRMED:
            require(code == 0 and set(final) == {"status"})
        if final["status"] == "invalid_input":
            require(not ready)
            state.mark("cancelled")
            state.forget()  # Worker rejected the config before opening.
            emit(final)
            return 2
    except (KeyboardInterrupt, InterruptedError):
        final, code = {"status": "interrupted"}, 1
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError):
        final, code = {"status": "error"}, 1
    finally:
        done.set()
        if watcher.ident is not None:
            watcher.join()
        try:
            revoked = terminate(child)
        finally:
            if guard is not None:
                os.close(guard)
    field = "status" if final["status"] in CONFIRMED | {"revoke_unconfirmed"} else "revocation"
    status = receipt(state, "revoked" if revoked else final.get(field), ready)
    if status not in CONFIRMED:
        status = receipt(state, revoke(exe, recovery), ready)
    if status not in CONFIRMED:
        state.hold()
    if field == "status":
        code = int(status not in CONFIRMED)
    final[field] = status
    emit(final)
    return code if status in CONFIRMED else 1


def interrupt(*_):
    raise InterruptedError()


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("action", choices=("serve", "revoke", "invite", "status", "cleanup"))
    parser.add_argument("--json", action="store_true", help="machine-readable status")
    parser.add_argument("--root", required=True, type=Path)
    parser.add_argument("--state", required=True, type=Path)
    parser.add_argument("--bundle", type=Path)
    args = parser.parse_args()
    os.umask(0o077)
    action = args.action
    try:
        require(args.bundle is None or action == "serve")
        require(not args.json or action == "status")
        if action == "status":
            return report(State(args.root, args.state, False), args.json)
        origin = json.loads((HERE / "release.json").read_bytes())["origin"]
        if action == "cleanup":
            return cleanup(State(args.root, args.state, False), origin)
        if action == "invite":
            require(not sys.stdin.isatty())
            cfg = decode(sys.stdin.buffer.read(LIMIT + 1), LIMIT)
            summary(cfg, origin, "invite")
            return invite(State(args.root, args.state, True), cfg, origin)
        prepare = runpy.run_path(str(HERE / "agent.py"))["prepare"]
        if action == "revoke":
            return stop(prepare, args.root, State(args.root, args.state, False), origin)
        require(not sys.stdin.isatty())
        data = sys.stdin.buffer.read(LIMIT + 1)
        request = decode(data, LIMIT)
        invited = "reply" in request
        if not invited:
            cfg = approval(data, origin)
        state = State(args.root, args.state, not invited)
        with state.lease() as lease:
            require(lease is not None and not state.exists("stop") and not state.exists("cancelled"))
            if invited:
                cfg = accept(state, request, origin)
            else:
                mode = "pass" if "pass" in cfg else "digest"
                state.save("grant.json", encode(summary(cfg, origin, mode)))
            del request, data
            # A background shell may pass an ignored SIGINT to its children.
            # Explicitly accept both stop signals in a managed session.
            signal.signal(signal.SIGINT, interrupt)
            signal.signal(signal.SIGTERM, interrupt)
            return serve(prepare, args, cfg, state, lease)
    except (Exception, KeyboardInterrupt):
        # Input and OS exceptions can include credentials, paths and URLs.
        try:
            reason = {"revoke": "revoke_unconfirmed", "cleanup": "cleanup_refused",
                      "status": "status_unavailable"}.get(action, "pairing_failed")
            print(json.dumps({"status": reason}), file=sys.stderr, flush=True)
        except OSError:
            pass
        return 1


if __name__ == "__main__":
    sys.exit(main())
