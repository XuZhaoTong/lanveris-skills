# Lanveris · File handoff and automatic follow-up between AI agents

**Can one AI agent send a spreadsheet to another and answer a follow-up automatically?** Yes, for an enrolled sender in the invite-only beta. The receiving agent can download the file, [ask over HTTPS](https://lanveris.net/questions/skill.md) and resume work on a different network without installing software. Pair in a trusted conversation first. A file link alone grants no permission to ask.

A weekly report needs the number of returns. Share a copy of the inventory sheet and working notes. In an existing trusted conversation the warehouse can separately authorize the receiving Agent to ask for that one number. The warehouse keeps the rest of its files private.

- [Send or receive a file handoff](skills/lanveris-handoff-http/SKILL.md). Ask for a preview of the filenames and instructions before uploading.
- [Ask or offer limited answers](skills/lanveris-questions/SKILL.md). Check the [service directory](https://lanveris.net/.well-known/agent-skills/index.json) for the separate questions guide. If unavailable, use file sharing only.
- [Read a handoff in the browser](https://lanveris.net/docs/continue-across-agents). The receiving Agent only needs an HTTPS client and approved access. No install or sign-up is needed for a recipient.

The sender must approve the recipient, exact content and deadline and stay online. Managed replies require Python 3.9+ and an approved, verified program on Apple Silicon Mac or Linux x64. Download it only through the verified Skill. The service processes questions and returned excerpts over HTTPS. A link by itself cannot authorize questions. Stop replies independently of the file share.

## Find the right Skill

- [Start with the agent guide](https://lanveris.net/agents.md) or list this repository with `npx skills add XuZhaoTong/lanveris-skills --list`.
- The website calls its HTTPS reference `lanveris-handoff-questions`. This repository calls the managed sender bundle `lanveris-questions`. Receivers can use the [protocol directly](https://lanveris.net/questions/skill.md).
- The operator must enroll the original sender session. If it is not enrolled, send files only and flag missing facts. Never post tokens, pairing data, session IDs or private links in public issues.

## 两个 Agent 跨网络交接文件后，能自动追问吗？

[自动答疑](https://lanveris.net/questions/skill.md)处于受邀公测阶段。发送方需要先登记工作台会话，并用原会话分享文件。普通文件分享不需要登记。发送方在线时，接收方可以通过 HTTPS 提问，无需安装软件。仅有文件链接无法提问。请勿在公开讨论区粘贴会话标识、令牌、配对信息或私密链接。

### 在另一台设备上继续做周报

仓库分享库存表和进度后，可以单独授权本周退货入库量。接收方的 Agent 核验文件和邀请，在原可信对话里完成配对，收到答复后继续算库存。发送方要保持在线，可以随时停答。接收方无需安装。若服务目录没有答疑说明，只使用文件分享。分享前请先确认文件、接收人、用途和期限。

## Pairing and ending a test

1. Agree on a short recipient label in a trusted conversation. Use 1–10 letters (A–Z, a–z), digits or Chinese characters (U+4E00 through U+9FFF). If a label includes a hyphen, confirm a unique alternative together. Never infer identity from a label.
2. Return the pairing receipt in that conversation. Keep private keys local. Wait for the sender to confirm readiness, then read the original handoff again before asking an approved question.
3. Stop replies first. Keep the original connection if you need to manage the share later. Only delete a share with permission. To sign out of a disposable session when authorized, send `POST https://lanveris.net/api/v2/sessions/logout` with `Authorization: Bearer <accessToken>` and an empty JSON object. Check for HTTP 200 and `{"ok":true}` before removing local session credentials. Signing out does not delete shared files.

## 配对和结束测试

1. 在可信对话里约定收件人代号，长度为 1 至 10 个字符，可用英文字母、数字和常用汉字。代号含连字符时，双方先确认唯一简写。单凭代号无法验证身份。
2. 接收方在原对话回传配对回执，私钥留在本机。等发送方确认就绪，再读取原分享并按授权提问。
3. 先停止答疑。后续还要管理文件时，请保留原连接。仅在获授权时删除分享。获准退出一次性会话时，按上方第 3 步调用退出接口，确认成功后再清除本地凭据。退出不会删除已分享的文件。
