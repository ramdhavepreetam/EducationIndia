"""CSV parsing + validation for school student import (ADR-015)."""
from app.modules.school.csv_import import (
    MAX_BYTES,
    MAX_ROWS,
    normalize_phone,
    parse_std,
    parse_students_csv,
)


def _csv(*lines: str, bom: bool = False) -> bytes:
    data = "\n".join(lines).encode("utf-8")
    return (b"\xef\xbb\xbf" + data) if bom else data


def test_valid_file_with_all_columns():
    r = parse_students_csv(_csv(
        "name,std,roll_number,batch,parent_phone",
        "Aarav Patil,5,101,5-A,9876543210",
        "Sai Jadhav,8th,8b-12,,+91 98765 43211",
    ))
    assert r.valid and not r.errors
    assert [(x.name, x.std_class, x.roll_number, x.batch, x.parent_phone) for x in r.rows] == [
        ("Aarav Patil", 5, "101", "5-A", "9876543210"),
        ("Sai Jadhav", 8, "8B-12", "Std 8", "9876543211"),
    ]


def test_header_aliases_bom_and_case():
    r = parse_students_csv(_csv("Student Name, Class ,Roll No", "Riya,5,7", bom=True))
    assert r.valid
    assert r.rows[0].name == "Riya" and r.rows[0].roll_number == "7"


def test_marathi_names_supported():
    r = parse_students_csv(_csv("name,std,roll_number", "आरव पाटील,5,1"))
    assert r.valid and r.rows[0].name == "आरव पाटील"


def test_missing_required_column():
    r = parse_students_csv(_csv("name,roll_number", "A,1"))
    assert not r.valid
    assert r.errors[0]["row"] == 0 and "std" in r.errors[0]["message"]


def test_row_level_errors_are_reported_with_row_numbers():
    r = parse_students_csv(_csv(
        "name,std,roll_number,parent_phone",
        ",5,1,",            # row 1: no name
        "B,6,2,",           # row 2: bad std
        "C,5,,",            # row 3: no roll
        "D,5,4,12345",      # row 4: bad phone
        "E,5,a b,",         # row 5: bad roll chars
        "F,5,6,",           # row 6: ok
    ))
    assert not r.valid
    by_row = {e["row"]: e["field"] for e in r.errors}
    assert by_row == {1: "name", 2: "std", 3: "roll_number", 4: "parent_phone", 5: "roll_number"}
    assert [x.roll_number for x in r.rows] == ["6"]


def test_duplicate_roll_numbers_case_insensitive():
    r = parse_students_csv(_csv("name,std,roll_number", "A,5,a1", "B,5,A1"))
    assert not r.valid
    assert r.errors[0]["row"] == 2 and "row 1" in r.errors[0]["message"]


def test_blank_lines_are_skipped_and_dont_shift_numbering():
    r = parse_students_csv(_csv("name,std,roll_number", "A,5,1", "", ",,", "B,5,2"))
    assert r.valid and [x.row for x in r.rows] == [1, 2]


def test_empty_and_header_only_files():
    assert parse_students_csv(b"").errors[0]["message"] == "File is empty"
    assert "No student rows" in parse_students_csv(_csv("name,std,roll_number")).errors[0]["message"]


def test_non_utf8_is_rejected():
    r = parse_students_csv("name,std,roll_number\nÄ,5,1".encode("latin-1"))
    assert "UTF-8" in r.errors[0]["message"]


def test_size_and_row_limits():
    assert "too large" in parse_students_csv(b"x" * (MAX_BYTES + 1)).errors[0]["message"]
    lines = ["name,std,roll_number"] + [f"S{i},5,{i}" for i in range(MAX_ROWS + 1)]
    r = parse_students_csv(_csv(*lines))
    assert any("Too many rows" in e["message"] for e in r.errors)


def test_parse_std_variants():
    assert [parse_std(v) for v in ("5", "8", "5th", "8TH", "V", "viii", "Std 5", "6", "", "five")] == \
        [5, 8, 5, 8, 5, 8, 5, None, None, None]


def test_normalize_phone_variants():
    assert normalize_phone("98765 43210") == "9876543210"
    assert normalize_phone("+91-9876543210") == "9876543210"
    assert normalize_phone("09876543210") == "9876543210"
    assert normalize_phone("1234567890") is None     # not a mobile prefix
    assert normalize_phone("98765") is None
