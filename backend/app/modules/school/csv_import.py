"""
Student CSV parsing + validation (ADR-015). Pure functions — no DB, no I/O.

Accepted columns (header row required, case/space-insensitive, aliases ok):
    name          | student_name | full_name
    std           | class | std_class | standard
    roll_number   | roll | roll_no | rollno
    batch         | section | division          (optional; default "Std <n>")
    parent_phone  | phone | mobile              (optional)
"""
from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field

MAX_ROWS = 500
MAX_BYTES = 512 * 1024

_ALIASES = {
    "name": {"name", "student_name", "full_name", "student"},
    "std": {"std", "class", "std_class", "standard"},
    "roll_number": {"roll_number", "roll", "roll_no", "rollno", "roll_num"},
    "batch": {"batch", "section", "division", "batch_name"},
    "parent_phone": {"parent_phone", "phone", "mobile", "parent_mobile"},
}
_REQUIRED = ("name", "std", "roll_number")
_ROLL_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9/\-]{0,29}$")
_STD_RE = re.compile(r"^(5|8)(st|nd|rd|th)?$", re.IGNORECASE)
_ROMAN = {"v": 5, "viii": 8}


@dataclass
class ParsedRow:
    row: int
    name: str
    std_class: int
    roll_number: str
    batch: str
    parent_phone: str | None = None


@dataclass
class ParseResult:
    rows: list[ParsedRow] = field(default_factory=list)
    errors: list[dict] = field(default_factory=list)

    @property
    def valid(self) -> bool:
        return not self.errors and bool(self.rows)


def _norm_header(h: str) -> str:
    return re.sub(r"[\s\-\.]+", "_", (h or "").strip().lower())


def normalize_phone(raw: str) -> str | None:
    """Indian mobile → 10 digits. Returns None if not a valid mobile number."""
    digits = re.sub(r"\D", "", raw or "")
    if len(digits) == 12 and digits.startswith("91"):
        digits = digits[2:]
    elif len(digits) == 11 and digits.startswith("0"):
        digits = digits[1:]
    if len(digits) == 10 and digits[0] in "6789":
        return digits
    return None


def parse_std(raw: str) -> int | None:
    v = (raw or "").strip().lower().replace("std", "").replace(".", "").strip()
    if v in _ROMAN:
        return _ROMAN[v]
    m = _STD_RE.match(v)
    return int(m.group(1)) if m else None


def parse_students_csv(content: bytes) -> ParseResult:
    result = ParseResult()

    def err(row: int, message: str, fld: str | None = None) -> None:
        result.errors.append({"row": row, "field": fld, "message": message})

    if len(content) > MAX_BYTES:
        err(0, f"File is too large (max {MAX_BYTES // 1024} KB)")
        return result
    try:
        text = content.decode("utf-8-sig")
    except UnicodeDecodeError:
        err(0, "File must be UTF-8 encoded CSV (in Excel: Save As → CSV UTF-8)")
        return result

    reader = csv.reader(io.StringIO(text))
    try:
        header = next(reader)
    except StopIteration:
        err(0, "File is empty")
        return result

    col: dict[str, int] = {}
    for idx, h in enumerate(header):
        key = _norm_header(h)
        for canonical, aliases in _ALIASES.items():
            if key in aliases and canonical not in col:
                col[canonical] = idx
    missing = [c for c in _REQUIRED if c not in col]
    if missing:
        err(0, "Missing required column(s): " + ", ".join(missing))
        return result

    seen_rolls: dict[str, int] = {}
    data_row = 0
    for raw in reader:
        if not any((c or "").strip() for c in raw):
            continue  # skip blank lines
        data_row += 1
        if data_row > MAX_ROWS:
            err(data_row, f"Too many rows (max {MAX_ROWS} per upload). Split the file.")
            break

        def cell(name: str) -> str:
            i = col.get(name)
            return (raw[i] if i is not None and i < len(raw) else "").strip()

        name = re.sub(r"\s+", " ", cell("name"))
        std_raw = cell("std")
        roll = cell("roll_number")
        batch = re.sub(r"\s+", " ", cell("batch"))
        phone_raw = cell("parent_phone")
        row_ok = True

        if not name:
            err(data_row, "Name is required", "name"); row_ok = False
        elif len(name) > 100:
            err(data_row, "Name is too long (max 100 characters)", "name"); row_ok = False

        std = parse_std(std_raw)
        if std is None:
            err(data_row, f"Std must be 5 or 8 (got '{std_raw}')", "std"); row_ok = False

        if not roll:
            err(data_row, "Roll number is required", "roll_number"); row_ok = False
        elif not _ROLL_RE.match(roll):
            err(data_row, "Roll number may only use letters, digits, / and - (max 30)", "roll_number"); row_ok = False
        else:
            key = roll.upper()
            if key in seen_rolls:
                err(data_row, f"Duplicate roll number (also on row {seen_rolls[key]})", "roll_number"); row_ok = False
            else:
                seen_rolls[key] = data_row

        if len(batch) > 60:
            err(data_row, "Batch name is too long (max 60 characters)", "batch"); row_ok = False

        phone = None
        if phone_raw:
            phone = normalize_phone(phone_raw)
            if phone is None:
                err(data_row, f"Parent phone must be a 10-digit mobile number (got '{phone_raw}')", "parent_phone")
                row_ok = False

        if row_ok:
            result.rows.append(ParsedRow(
                row=data_row, name=name, std_class=std, roll_number=roll.upper(),
                batch=batch or f"Std {std}", parent_phone=phone,
            ))

    if data_row == 0 and not result.errors:
        err(0, "No student rows found under the header")
    return result
