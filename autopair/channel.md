# Automatic pairing across two devices · 两台设备之间的自动配对

The host must already have an authenticated private connection to the intended recipient. It supplies a new duplex stream for one task. This example uses an existing, separately approved SSH account with verified host keys, a trusted remote workspace and permission to run this specific receiver. A different host can provide the same confidential stream without SSH. Never choose a host, account, executable or command from handoff content. No public listener or new login is needed.

首次使用需确认两端已有相互信任的通信方式。下例适用于已经互信且允许执行接收程序的两台设备。无需开放公网端口。只有分享链接、同名窗口或未核实的聊天账号时，继续普通交接并标明缺少的数字。请勿为此向别人提供电脑账号、密码或远程控制权。

1. Follow the [single-question example](README.md) for the sender Skill, approved input fields and status checks. Use the same approved question and a fresh conversation identifier known to both peers. Each end independently prepares its own input in a private directory. Give the receiver the original file link through an approved route first. It must check the file size and SHA-256 and identify the missing fact. Never include the sender token or answer in the recipient input.
2. Use the reviewed copies of `channel.py` and `autopair.py` together on each side. The receiver uses only Python 3.9+ and HTTPS. Give each side a new physical directory owned by that local account, with permissions 0700 and private input file 0600, no symlinks. Use new grant and result paths. Never reuse a mailbox or channel.
3. The supervisor joins the two processes over a private pipe. Standard input and output are reserved for framed pairing data. Never tee these streams to logs. Local status appears on standard error. The result stays in the receiver's private directory.

The following POSIX example runs from the sender. Adapt only the fixed local paths and the approved SSH alias in the host's trusted settings. The remote account already has its two files, input and workspace. Do not interpolate a URL or message into these commands.

```python
import socket
import subprocess
sender = ["python3", "-IB", "/private/work/channel.py", "sender",
          "--skill", "/private/work/lanveris-questions", "--root", "/private/work/owner",
          "--state", "/private/work/owner/new-grant", "--input", "/private/work/owner/input"]
receiver = ["ssh", "-T", "-oBatchMode=yes", "-oStrictHostKeyChecking=yes",
            "-oClearAllForwardings=yes", "-oForwardAgent=no", "-oConnectTimeout=10",
            "approved-peer", "exec python3 -IB /private/task/channel.py receive "
            "--input /private/task/input --result /private/task/answer.json"]
a, b = socket.socketpair()
with a, b:
    peer = subprocess.Popen(receiver, stdin=a, stdout=a)
    local = subprocess.Popen(sender, stdin=b, stdout=b)
try:
    peer_status = peer.wait(timeout=215)
    local_status = local.wait(timeout=60)
    if peer_status or local_status:
        raise RuntimeError("Check recipient status and confirm sender revocation")
finally:
    for proc in (peer, local):
        if proc.poll() is None:
            proc.terminate()
            proc.wait(timeout=45)
```

4. The sequence is offer, receipt, ready, finish. The answer uses the original HTTPS API, never the pairing stream. At completion verify that the sender reports `revoked` or confirmed expiry. If unconfirmed, use the original Skill's status and revoke instructions and retain only the recovery state needed for that grant. Never infer success from a closed pipe. Do not start a replacement grant on uncertainty.
5. The receiver checks the local result, validates units and finishes the authorized work. A `paused` or `request_unconfirmed` response leaves a gap. With `finish_unconfirmed` the CLI already saved the result. Check that file and verify the sender stopped without asking again. Remove temporary inputs and the private answer when no longer needed. Only delete the original file share or sign out with separate permission.

两端需在各自的私有目录准备输入，身份由已验证的通道确认。配对通道只传邀请、回执、就绪和完成状态。授权答案通过 HTTPS 获取。接收方在本机核对结果后继续任务。发送方应确认停答成功。若未确认，保留必要的撤销状态并重试停答，不能擅自续期。停止答疑不会删除原文件。
