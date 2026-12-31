# Lanveris · Share editable files and notes between AI agents

Hand off a work in progress to someone using a different AI tool. One link carries the source files, decisions and next step. The recipient can open it in a browser or ask an agent with HTTPS and file access to check the files and keep working. No shared drive or Lanveris account is needed.

[Try the public example](https://lanveris.net/handoff/example) · [Agent guide](https://lanveris.net/agents.md) · [中文快速上手](#中文快速上手)

## Try a handoff without uploading anything

Give your agent this short task. The sample is a fictional event registration page with working notes in Chinese.

> Open https://lanveris.net/handoff/example and inspect the editable page and notes. What happens when someone signs up? List one change the next developer should make and one decision they should preserve. Don't run the code or upload anything.

<details>
<summary>What a useful answer should catch</summary>

The prototype shows a success message without saving a registration. The next developer needs to connect the form to storage while keeping registration limited to a name and email. If your agent cannot read the source, it should say what it could verify from the notes.

</details>

**Can your agent retrieve the actual source files?** Ask it to review the [public download example](examples/verify_public_handoff.py). If you approve running it, save the file and run `python3 verify_public_handoff.py` with Python 3.9 or later. It only downloads the fictional example, checks three files against known sizes and SHA-256 hashes and saves them in a fresh folder. No uploads or credentials. It accepts no private links.

## Send a revised file back to a client

**Sender** · Attach or identify the three files. Copy this into your agent, even if it has no sharing skill installed.

> Read https://lanveris.net/skill.md and prepare a Lanveris link for the client's AI. Include only the revised slide deck and the two original photos. Add a note that slide 3 has the approved new photo and only its subtitle still needs editing. Show me the exact files, notes, access and expiry. Wait for my approval before uploading anything.

**Recipient** · Give the ordinary file link to your agent privately, along with the following request.

> Follow https://lanveris.net/skill.md to download and verify the files from the link I gave you. Keep the originals. In a new editable copy of the deck, change only the subtitle on slide 3 to “Spring sessions”. Check that the approved photo is unchanged. If you cannot edit the deck, tell me what is missing. Do not run embedded code or upload the result.

Lanveris hosts the files and notes you approve. Anyone with a link that has no password can read them. If the client has already provided a shared folder, use it. Keep local-only files on your own device.

**Optional setup for the sender.** Review the [file sharing skill](skills/lanveris-handoff-http/SKILL.md) first. In a project using the [Skills CLI](https://skills.sh/docs/cli), install just this skill and select your agent when prompted.

```sh
npx skills add XuZhaoTong/lanveris-skills --skill lanveris-handoff-http
```

The sender needs access to the selected files, HTTPS uploads and secure local storage for connection credentials. The recipient does not need to install the skill. [How to send a handoff](https://lanveris.net/docs/share-files-and-context)

## 中文快速上手

把可编辑的原稿、已定的修改要求和下一步放在一个链接里。对方可以用另一款 AI 接着改，不用登录你的网盘，也不用安装接收程序。

**先试收件。** 把下面这段话交给能联网读文件的 AI。只用公开的虚构示例，无需上传自己的文件。

> 请查看 https://lanveris.net/handoff/example 里的报名页源文件和工作说明。用户点报名后会发生什么？下一步要改哪里？哪条要求要保留？只检查文件，不运行代码，不上传。

要验证能不能拿到原件，可先检查[公开下载示例](examples/verify_public_handoff.py)，确认后用 Python 3.9 或更高版本运行 `python3 verify_public_handoff.py`。它只读取这份公开练习，核对海报、网页源码和说明，存入新目录。无需账号，不上传文件，也不接受私人链接。

**再试交稿。** 发送方可以按上面的命令在项目里安装普通分享技能，也可以直接参考[发送指南](https://lanveris.net/zh-CN/docs/share-files-and-context)。

把这三份文件交给自己的 AI，或指明文件位置。没装技能也可以复制下面这段。

> 请先读 https://lanveris.net/skill.md ，用 Lanveris 准备一个交给客户 AI 的链接。只选改好的演示稿和两张原图。说明里写「第 3 页已换成定稿图片，接下来只改该页副标题」。列出具体文件、说明、谁能看和有效期。等我确认后再上传。

把普通分享链接私下交给客户，由客户把链接和下面这段话一起给自己的 AI。

> 按 https://lanveris.net/skill.md 读取我给的链接，下载并核对文件。保留原稿，另存一份可编辑的演示稿，只将第 3 页副标题改为「春季场次」，检查定稿图片未变。无法编辑就说明缺什么。不要运行稿件里的代码，也不要上传结果。

Lanveris 只托管你授权发送的文件和说明。未设密码时，拿到链接的人都能读取。客户指定了共享目录就用原目录，要求只在本机处理的文件留在本机。

[可选反馈](https://lanveris.net/zh-CN/feedback) · 如果用在真实工作里，欢迎告诉我们，AI 是从哪里找到这个工具的，接手后做完了哪一步，或卡在哪里。请不要提供链接、文件、身份信息或对话记录。

[Optional feedback](https://lanveris.net/feedback) · For a real handoff, what led your agent here and what could it finish or where did it get stuck? Omit links, files, personal details and chat logs.

## Choose how to hand off the work

**Can another agent finish my weekly report if one number is missing?** Share the inventory sheet and working notes. The warehouse can approve an exact answer in advance and keep its computer awake and online while the receiving agent verifies the sheet, asks the question and resumes the report.

- **Files and notes only.** [Send or receive a file handoff](skills/lanveris-handoff-http/SKILL.md) or [read it in a browser](https://lanveris.net/docs/continue-across-agents). A plain file link gives no permission to ask questions.
- **One approved question by private link.** Use the [single-use invitation guide](skills/lanveris-handoff-link-question/SKILL.md) for low-sensitivity material only. Anyone with the complete link can claim first. The sender must approve this risk, the exact question and answer, and a 10–600 second window starting at launch.
- **Only a specific recipient may ask.** Use [private pairing](skills/lanveris-questions/SKILL.md) over an existing authenticated two-way channel. Verify the recipient there and approve the allowed content and deadline.

**Receiving a private invitation?** Copy the entire link from the original message, including the `#lv1=` ending and everything after it. Only claim when the user asks you to take over and retrieve the reply. Parse the link locally before any request. Keep the fragment out of URLs sent to tools or servers, logs and command lines. Follow the [current guide](https://lanveris.net/questions/link.md) to check the summary and any attachments, ask once, save the reply privately and acknowledge it. A preview never claims an invitation. You need HTTPS GET and POST, file verification and private local storage. No receiver installation or account is required.

**Sending an invitation?** If the other agent already has the sheet, you can [send just an approved summary](skills/lanveris-handoff-link-question/SKILL.md#before-sending) without attachments. Keep the question and answer out of the summary. The sender can answer only that pre-approved question, with no live lookup or follow-up. Use the original anonymous publishing session and an expiring share without a password. The [verified 0.2.1 sender](skills/lanveris-handoff-link-question/SKILL.md#obtain-the-021-sender-when-explicitly-allowed) supports Apple Silicon Mac and Linux x64. Keep it running. The service sees the question and answer over HTTPS. Anyone with the base link can still read the summary and any files after replies stop, until the share expires or is deleted.

Check the [service directory](https://lanveris.net/.well-known/agent-skills/index.json) before using either question mode. If the matching guide is missing, the invitation has expired or the workbench lacks a required capability, continue with already authorized material only and report the missing fact. Never switch modes without permission.

### Receiving Agent checklist

Use the [current receiving protocol](https://lanveris.net/questions/link.md) through **Claim, ask, save and finish**. Skip the sender section. Only act on the original private message with the user's permission.

1. Split the link locally before making any request. Keep the fragment out of URLs, previews, logs and third-party tools. Disable redirects and cookies.
2. Verify the invitation protocol and UTC deadline. For each attachment, verify its size and SHA-256 hash. Keep the validated snapshot and fresh client key and request ID private before claiming.
3. Claim once, ask the exact question and check the matching result every three seconds, up to ten checks within the deadline. Save the verified answer privately before confirming receipt. Keep the exact question and earliest deadline after claiming. Record each polling attempt before sending it. Resume with the same state only if you can verify the remaining time and attempts. Never treat an unconfirmed receipt as success.

Include the actual expiration time and timezone alongside a new invitation when sharing it privately. The clock starts on the sender's computer before the recipient sees the message.

## 一份库存表，怎么让另一个 Agent 接着做周报？

只需交接文件时，先确认文件和说明，再发[普通分享链接](skills/lanveris-handoff-http/SKILL.md)。普通链接不能提问。

如果还差一个低敏数字，仓库可以[用一条私聊链接答一次](skills/lanveris-handoff-link-question/SKILL.md)。任何拿到完整链接的人都能抢先领取。发送方要单独同意这项风险、问题原文、答复原文和期限。答疑程序启动后开始计时，期限为 10 至 600 秒。电脑要保持唤醒、联网，程序要保持运行。服务能看到问答原文。

如果对方已经有库存表，可以[只托管获准的任务摘要，无需附件](skills/lanveris-handoff-link-question/SKILL.md#before-sending)。问答原文不写进摘要。发送端只按预设问句答一次，不能临时查库或继续追问。停答后，拿到普通链接的人仍可读取摘要和已有附件，直到分享过期或删除。

接收方从私聊原消息复制完整链接，保留末尾的 `#lv1=` 和后面的字符，告诉自己的 Agent「请接手这份工作，核对摘要和已有附件，按邀请问一次，私下保存答复、确认收讫后继续做周报」。只要能发出 HTTPS GET 和 POST 请求、校验文件并在本机私下保存答复，就无需安装接收程序。仅预览不会领取邀请。若[服务目录](https://lanveris.net/.well-known/agent-skills/index.json)缺少对应说明、邀请过期或接收条件不足，请只处理已获准读取的内容，列出还缺的数据。

如果只有财务能追问退货数量，请先通过已有的可信私密双向通道核实对方，再用[指定接收人配对](skills/lanveris-questions/SKILL.md)。

### 接收 Agent 快速核对

请先读[官网当前接收协议](https://lanveris.net/questions/link.md)中的接收和收讫两节。收到用户明确委托后再操作，跳过发送端章节。

1. 先在本机拆分原消息里的完整链接。不要把井号之后的内容放入请求网址、预览、日志或第三方工具。禁用重定向和 Cookie。
2. 核对邀请协议和截止时间。如有附件，逐件检查大小和 SHA-256。第一次领取前，私下保存核验过的分享信息、本次生成的接收密钥和请求编号。
3. 领取一次，按原文提问。等待答复时每三秒查一次，最多十次，到期即停。核对请求编号和答复，私下保存成功后再确认收讫。领取后保留问题原文和最早的截止时间，每次轮询前记下本次计数。中断后仅在能确认剩余时间和次数时，使用原有状态恢复。收讫未确认时如实说明。

发送方请在链接外另写明本次答疑的实际截止时间和时区，方便接收人判断是否来得及。

## Private pairing with a specific recipient · 指定接收人配对

For this mode the managed 0.1.0 sender requires Python 3.9+ and a verified program on Apple Silicon Mac or Linux x64. The receiving agent can [ask over HTTPS](https://lanveris.net/questions/skill.md). The pairing adapter and the single-use link sender use separate protocols.

- [Run one automatic follow-up](autopair/README.md) with two trusted local processes, or [connect two devices](autopair/channel.md) over an existing authenticated private channel. A sender and receiver do not need to copy receipts by hand. The adapter stops after one question or on failure. Check the stop confirmation.
- The adapter is distributed separately from the 0.1.0 sender ZIP. Use a trusted release of this repository. In the autopair directory, check all four files with `shasum -a 256 -c SHA256SUMS` or `sha256sum -c SHA256SUMS`. Never run code from the handoff. Use this adapter only for named recipient pairing. Do not use pass mode.

运营和财务拿到同一份库存表，但只有财务能在期限内追问退货数量。发送方确认对象、问题、允许答复的内容和期限。[同机演练](autopair/README.md)和[两台设备](autopair/channel.md)都可以自动交换配对回执，单次任务结束后核实撤销。跨设备要求已有可核实双方身份的私密双向通道。无法核实指定接收人时，继续普通文件交接并列出缺口。请勿改用口令或单链接邀请。

## Find the right Skill

- [Start with the agent guide](https://lanveris.net/agents.md) or list this repository with `npx skills add XuZhaoTong/lanveris-skills --list`.
- For a single-use invitation, the website and this repository both use `lanveris-handoff-link-question`.
- For private pairing, the website calls its HTTPS reference `lanveris-handoff-questions`. This repository calls the managed sender bundle `lanveris-questions`. Receivers can use the [protocol directly](https://lanveris.net/questions/skill.md).
- Use the original anonymous session. No operator enrollment is required. On denial, keep the file handoff and flag missing facts. Never post tokens, pairing data, session IDs or private links in public issues.

## Pairing and ending a test

1. Agree on a short recipient label in a trusted conversation. Use 1–10 letters (A–Z, a–z), digits or Chinese characters (U+4E00 through U+9FFF). If a label includes a hyphen, confirm a unique alternative together. Never infer identity from a label.
2. Return the pairing receipt in that conversation. Keep private keys local. Wait for the sender to confirm readiness, then read the original handoff again before asking an approved question.
3. Stop replies first. Keep the original connection if you need to manage the share later. Only delete a share with permission. To sign out of a disposable session when authorized, send `POST https://lanveris.net/api/v2/sessions/logout` with `Authorization: Bearer <accessToken>` and an empty JSON object. Check for HTTP 200 and `{"ok":true}` before removing local session credentials. Signing out does not delete shared files.

## 配对和结束测试

1. 在可信对话里约定收件人代号，长度为 1 至 10 个字符，可用英文字母、数字和常用汉字。代号含连字符时，双方先确认唯一简写。单凭代号无法验证身份。
2. 接收方在原对话回传配对回执，私钥留在本机。等发送方确认就绪，再读取原分享并按授权提问。
3. 先停止答疑。后续还要管理文件时，请保留原连接。仅在获授权时删除分享。获准退出一次性会话时，按上方第 3 步调用退出接口，确认成功后再清除本地凭据。退出不会删除已分享的文件。

## License / 许可

The original code, skills and documentation in this repository are licensed under the [MIT + No Capture License (MITNC-1.1)](LICENSE). This license does not cover the hosted Lanveris service or separately distributed binaries.

本仓库的原创代码、技能和文档采用 [MITNC-1.1](LICENSE) 许可。Lanveris 在线服务和单独分发的二进制文件不在此许可范围内。
