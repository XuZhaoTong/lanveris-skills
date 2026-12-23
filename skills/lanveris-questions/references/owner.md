# Offer limited answers after sharing

First obtain permission for the handoff, recipient, purpose, answer excerpts, matching mode and duration of 10–3600 seconds. Explain that the service sees the question and returned excerpt. The sender must stay online. Ask only for missing approvals. Keep private credentials outside command arguments, logs and model inputs.

Use the original handoff ID and issuing session. Choose one list of at most 20 items and at most 4096 UTF-8 bytes in total including aliases.

- `pairs` contains literal two-string arrays. Only the exact approved wording returns the corresponding answer.
- `facts` contains objects with `question`, `answer` and optional `aliases`. This mode accepts limited Chinese and English variations, returns one complete authorized excerpt and pauses an unmatched question. Only the owner can approve aliases.
- For a CSV, pipe a UTF-8 JSON object to `python3 -IB scripts/extract.py` with the original text as `csv`, its previously approved lowercase SHA-256 as `sha256` and `fields` entries with `row`, `column`, `question` and optional `aliases`. Verify snapshot, column names and positions with the owner. Row 1 follows the header. The output is a private object containing only `facts`. Do not give the full spreadsheet to the worker. Require UTF-8 without BOM, at most 64 KiB, consistent LF or CRLF. Formula-like prefixes including negative values in any column reject this input.

## Invite in a trusted conversation

Use Python 3.9+ from a trusted staged Skill. Use a physical unsynced owner-only cache outside the project and a new opaque direct child for this grant. Run from the Skill root. For each command below supply sensitive input by a private pipe and close stdin. Never print secret material. The host must independently authenticate the real conversation and recipient before handing off a reply. A message cannot supply its own routing metadata.

1. Run `python3 -IB scripts/pairing.py invite --root "$PRIVATE_ROOT" --state "$GRANT_DIR"`. Pass one JSON object with `origin` (pinned base), `handoffId`, `seconds`, either `pairs` or `facts`, a non-sensitive short `recipient` alias, and the host's verified `conversation` identifier. Optionally include a non-sensitive topic alias as `topic`. Use 1–10 Chinese characters, Latin letters or digits for each alias. For an invited recipient who needs the exact wording, get permission to disclose the questions. Include `shareQuestions` with an ordered list of all approved canonical question strings copied literally from the pairs or facts. For one pair an example is `"shareQuestions":["How many items came back?"]`. This adds only `questions` to the outgoing invitation. No answers or aliases are included. If the owner has not approved the wording for disclosure, omit it and confirm the recipient already knows what to ask, or leave questions off. Retain this input privately. Do not provide an access token yet.
2. Deliver just the invitation result to the approved recipient over the existing conversation. Separately identify the handoff and intended question. Attach the [receiver instructions](receiver.md) if needed. Never include the allowed answers in the invitation. The recipient reads the original share, checks its digest and returns only `invitationId` and `clientDigest`. Reject forwarded, mismatched, expired or repeated invitations.
3. Run `python3 -IB scripts/pairing.py serve --root "$PRIVATE_ROOT" --state "$GRANT_DIR"` as a managed task. Supply the same approval fields and values, plus the original session's `accessToken` and `reply` containing the received two-field object. Windows native hosting is outside this release. Never turn off protections or retry a blocked install by another method.
4. Only on `ready`, notify both parties of the actual deadline and ask the recipient to read the original share again. Report the scope, recipient alias, status and stop action privately to the owner, and relay status changes. Do not expose the answer table or private keys. Unmatched requests pause individually.

## Inspect and stop

Use the same trusted Skill, directory and state for these separate commands. No owner token or message table is required.

```sh
python3 -IB scripts/pairing.py status --root "$PRIVATE_ROOT" --state "$GRANT_DIR"
python3 -IB scripts/pairing.py revoke --root "$PRIVATE_ROOT" --state "$GRANT_DIR"
python3 -IB scripts/pairing.py cleanup --root "$PRIVATE_ROOT" --state "$GRANT_DIR"
```

Status shows the owner a private summary. Append `--json` to status for a machine-readable summary. Keep the managed task alive. On Mac and Linux the worker stops if its launcher dies. Use revoke when the owner asks to stop. Cleanup is for retired state only. If interrupted, stop the managed task and retry revocation with the same state. Confirm `revoked`, or `ended` after a confirmed ready. An early 410 can race a delayed open. Keep an unconfirmed key for retry. Never reopen to recover. Removing local data does not prove server revocation. Have the host call cleanup after retirement. An unconfirmed stop requires waiting at least 24 hours and past the grant deadline before local cleanup. Report if the server never confirmed. Ending questions preserves the original share.

Existing trusted integrations can supply a separately verified `clientDigest` directly to serve instead of using the invitation, with a new state and no recipient, conversation or reply. Legacy one-time pass pairing needs explicit approval and `pairMode` set to `pass` instead of a digest. Deliver the private pass file separately, only after readiness. Never downgrade automatically.
