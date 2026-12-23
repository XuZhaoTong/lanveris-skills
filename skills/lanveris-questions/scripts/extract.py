"""Extract only sender-approved cells from a pinned UTF-8 CSV snapshot on stdin.

The trusted sender supplies both the digest and the exact field list. The
digest binds row coordinates to bytes, it does not prove sender approval.
No path, URL, formula evaluation or answer override is supported.
"""

import csv
import hashlib
import json
import re
import sys
import unicodedata


INPUT_LIMIT = 256 << 10
CSV_LIMIT = 64 << 10
MAX_ROWS = 1000
MAX_COLUMNS = 64
# csv.reader(strict=True) alone accepts quotes inside unquoted fields.
# Restrict each record to one physical line with unambiguous quote escaping.
CELL = r'(?:"(?:[^"]|"")*"|[^",]*)'
RECORD = re.compile(rf'{CELL}(?:,{CELL}){{0,{MAX_COLUMNS - 1}}}')


def require(ok):
    if not ok:
        raise ValueError()


def unique(items):
    obj = dict(items)
    require(len(obj) == len(items))
    return obj


def row_number(value):
    # JSON numbers may appear only as positive, bounded row indices.
    require(re.fullmatch(r"[1-9][0-9]{0,3}", value))
    return int(value)


def reject(value):
    raise ValueError()


def literal(value, limit):
    require(type(value) is str and value and value.strip() == value)
    size = len(value.encode("utf-8"))
    require(size <= limit and all(c != "\ufffd" and unicodedata.category(c) not in
                                  {"Cc", "Cf", "Zl", "Zp"} for c in value))
    return size


def table(snapshot, digest):
    require(type(snapshot) is str and type(digest) is str and re.fullmatch("[0-9a-f]{64}", digest))
    raw = snapshot.encode("utf-8")
    require(len(raw) <= CSV_LIMIT and b"\x00" not in raw and hashlib.sha256(raw).hexdigest() == digest)
    # Never strip a BOM or silently skip blank records or mixed line endings.
    newline = "\r\n" if "\r" in snapshot else "\n"
    lines = snapshot.removesuffix(newline).split(newline)
    require(2 <= len(lines) <= MAX_ROWS + 1)
    rows = []
    for line in lines:
        require(line and "\n" not in line and "\r" not in line and RECORD.fullmatch(line))
        row = next(csv.reader([line], strict=True))
        require(any(row) and (not rows or len(row) == len(rows[0])))
        for value in row:
            if value:
                literal(value, 4096 if rows else 128)
                # Do not attempt to distinguish signed values from formulas.
                normalized = unicodedata.normalize("NFKC", value).lstrip("' ").lstrip()
                require(not normalized.startswith(("=", "+", "-", "@", "−")))
        rows.append(row)
    header = rows[0]
    require(all(header) and len({unicodedata.normalize("NFKC", h).casefold() for h in header}) == len(header))
    return rows


def extract(data):
    require(len(data) <= INPUT_LIMIT)
    doc = json.loads(data.decode("utf-8"), object_pairs_hook=unique, parse_int=row_number,
                     parse_constant=reject, parse_float=reject)
    require(type(doc) is dict and set(doc) == {"csv", "sha256", "fields"})
    fields = doc["fields"]
    require(type(fields) is list and 1 <= len(fields) <= 20)
    rows = table(doc["csv"], doc["sha256"])
    facts = []
    cells = set()
    questions = set()
    total = 0
    required = {"row", "column", "question"}
    for field in fields:
        require(type(field) is dict and set(field) in (required, required | {"aliases"}))
        row, column = field["row"], field["column"]
        require(type(row) is int and 1 <= row < len(rows))
        require(type(column) is str and column in rows[0] and (row, column) not in cells)
        cells.add((row, column))
        value = rows[row][rows[0].index(column)]
        total += literal(value, 4096)
        aliases = field.get("aliases", [])
        require(type(aliases) is list)
        for question in [field["question"], *aliases]:
            total += literal(question, 2048)
            require(total <= 4096 and question not in questions)
            questions.add(question)
        fact = {"question": field["question"], "answer": value}
        if aliases:
            fact["aliases"] = aliases
        facts.append(fact)
    return {"facts": facts}


def main():
    try:
        require(len(sys.argv) == 1 and not sys.stdin.isatty())
        result = extract(sys.stdin.buffer.read(INPUT_LIMIT + 1))
        # Emit nothing until every row and every requested field has passed.
        sys.stdout.buffer.write(json.dumps(result, ensure_ascii=False, separators=(",", ":")).encode("utf-8") + b"\n")
    except Exception:
        sys.stderr.write("invalid approval snapshot\n")
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
