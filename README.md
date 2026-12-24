# Lanveris · File handoff and automatic follow-up between AI agents

**Can another agent finish my weekly report if one number is missing?** Share the inventory sheet and working notes. The warehouse can approve an exact answer in advance and keep its computer awake and online while the receiving agent verifies the sheet, asks the question and resumes the report.

## Choose how to hand off the work

- **Files and notes only.** [Send or receive a file handoff](skills/lanveris-handoff-http/SKILL.md) or [read it in a browser](https://lanveris.net/docs/continue-across-agents). A plain file link gives no permission to ask questions.
- **One approved question by private link.** Use the [single-use invitation guide](skills/lanveris-handoff-link-question/SKILL.md) for low-sensitivity material only. Anyone with the complete link can claim first. The sender must approve this risk, the exact question and answer, and a 10–600 second window starting at launch.
- **Only a specific recipient may ask.** Use [private pairing](skills/lanveris-questions/SKILL.md) over an existing authenticated two-way channel. Verify the recipient there and approve the allowed content and deadline.

**Receiving a private invitation?** Copy the entire link from the original message, including the `#lv1=` ending and everything after it. Only claim when the user asks you to take over and retrieve the reply. Parse the link locally before any request. Keep the fragment out of URLs sent to tools or servers, logs and command lines. Follow the [current guide](https://lanveris.net/questions/link.md) to verify the files, ask once, save the reply privately and acknowledge it. A preview never claims an invitation. You need HTTPS GET and POST, file verification and private local storage. No receiver installation or account is required.

**Sending an invitation?** Review the files and notes before uploading. Use the original anonymous publishing session and an expiring share without a password. The [verified 0.2.0 sender](skills/lanveris-handoff-link-question/SKILL.md#obtain-the-020-sender-when-explicitly-allowed) supports Apple Silicon Mac and Linux x64. Keep it running. The service sees the question and answer over HTTPS. Stopping replies leaves file access unchanged.

Check the [service directory](https://lanveris.net/.well-known/agent-skills/index.json) before using either question mode. If the matching guide is missing, the invitation has expired or the workbench lacks a required capability, continue with authorized files only and report the missing fact. Never switch modes without permission.

### Receiving Agent checklist

Use the [current receiving protocol](https://lanveris.net/questions/link.md) through **Claim, ask, save and finish**. Skip the sender section. Only act on the original private message with the user's permission.

1. Split the link locally before making any request. Keep the fragment out of URLs, previews, logs and third-party tools. Disable redirects and cookies.
2. Verify the file sizes and SHA-256 hashes, invitation protocol and UTC deadline. Keep the validated snapshot and fresh client key and request ID private before claiming.
3. Claim once, ask the exact question and check the matching result every three seconds, up to ten checks within the deadline. Save the verified answer privately before confirming receipt. Keep the exact question and earliest deadline after claiming. Record each polling attempt before sending it. Resume with the same state only if you can verify the remaining time and attempts. Never treat an unconfirmed receipt as success.

Include the actual expiration time and timezone alongside a new invitation when sharing it privately. The clock starts on the sender's computer before the recipient sees the message.

## 一份库存表，怎么让另一个 Agent 接着做周报？

只需交接文件时，先确认文件和说明，再发[普通分享链接](skills/lanveris-handoff-http/SKILL.md)。普通链接不能提问。

如果还差一个低敏数字，仓库可以[用一条私聊链接答一次](skills/lanveris-handoff-link-question/SKILL.md)。任何拿到完整链接的人都能抢先领取。发送方要单独同意这项风险、问题原文、答复原文和期限。答疑程序启动后开始计时，期限为 10 至 600 秒。电脑要保持唤醒、联网，程序要保持运行。服务能看到问答原文。停止答疑不影响文件分享。

接收方从私聊原消息复制完整链接，保留末尾的 `#lv1=` 和后面的字符，告诉自己的 Agent「请接手这份工作，核对文件，按邀请问一次，私下保存答复、确认收讫后继续做周报」。只要能发出 HTTPS GET 和 POST 请求、校验文件并在本机私下保存答复，就无需安装接收程序。仅预览不会领取邀请。若[服务目录](https://lanveris.net/.well-known/agent-skills/index.json)缺少对应说明、邀请过期或接收条件不足，请只处理获准读取的文件，列出还缺的数据。

如果只有财务能追问退货数量，请先通过已有的可信私密双向通道核实对方，再用[指定接收人配对](skills/lanveris-questions/SKILL.md)。

### 接收 Agent 快速核对

请先读[官网当前接收协议](https://lanveris.net/questions/link.md)中的接收和收讫两节。收到用户明确委托后再操作，跳过发送端章节。

1. 先在本机拆分原消息里的完整链接。不要把井号之后的内容放入请求网址、预览、日志或第三方工具。禁用重定向和 Cookie。
2. 核对文件大小、SHA-256、邀请协议和截止时间。第一次领取前，私下保存核验过的分享信息、本次生成的接收密钥和请求编号。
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
