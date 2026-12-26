import csv
import io
import sys
from pathlib import Path

import pytest

import csv_delta

DATA = Path(__file__).parent / "data"
EXAMPLES = Path(__file__).parent.parent / "examples"


@pytest.fixture
def run(capsys):
    """Run the script on files from tests/data; return exit code, stdout, stderr."""
    def _run(old, new, *options):
        code = csv_delta.main([str(DATA / old), str(DATA / new), *map(str, options)])
        captured = capsys.readouterr()
        return code, captured.out, captured.err
    return _run


# encoding and delimiter 

GERMAN = "Name;Ort\nMüller;Österreich\nGroß;Köln\n"
RUSSIAN = "Имя;Город\nИван;Вена\nАнна;Москва\n"


@pytest.mark.parametrize("text, encoding", [
    ("id;v\n1;x\n", "utf-8"),
    (GERMAN, "utf-8"), (GERMAN, "utf-8-sig"), (GERMAN, "utf-16"), (GERMAN, "utf-16-le"),
    (GERMAN, "cp1252"), (GERMAN, "cp850"),
    ("MÜLLER;STRAßE;ÄRZTE\n", "cp1252"), ("MÜLLER;STRAßE;ÄRZTE\n", "cp850"),
    ("a;b\n100 €;§ 5\n", "cp1252"), ("a;b\n„Käse“;Wien–Graz\n", "cp1252"),
    (RUSSIAN, "utf-8"), (RUSSIAN, "cp1251"), (RUSSIAN, "cp866"), (RUSSIAN, "koi8-r"),
    (RUSSIAN.upper(), "cp1251"), (RUSSIAN.upper(), "koi8-r"),
])
def test_detect_encoding(text, encoding):
    assert csv_delta.detect_encoding(io.BytesIO(text.encode(encoding))) == encoding


def test_encoding_is_found_when_special_characters_come_late():
    raw = b"id;name\n" + b"1;plain\n" * 200_000 + "2;Müller\n".encode("cp1252")
    assert csv_delta.detect_encoding(io.BytesIO(raw)) == "cp1252"


@pytest.mark.parametrize("text, delimiter", [
    ("a;b\n1,5;2,5\n", ";"),
    ("a,b\n1,2\n", ","),
    ("a\tb\n1,5\t2\n", "\t"),
    ("a|b\n1|2\n", "|"),
    ('a,b\n"x;y;z",2\n', ","),
    ("single\nvalue\n", ","),
])
def test_detect_delimiter(text, delimiter):
    assert csv_delta.detect_delimiter(text) == delimiter


# comparison 

def test_added_removed_changed(run):
    code, out, _ = run("german_old_cp850.csv", "german_new_cp1252.csv")
    assert code == 1
    assert "Key: Nr (picked automatically)" in out
    assert "Added: 1   Removed: 1   Changed: 1   Unchanged: 1" in out
    assert "+ line 4: Name='Öhler' | Nr='4' | Betrag='7,0' | Ort='Linz'" in out
    assert "- line 4: Nr='3' | Name='Jäger' | Betrag='3,0' | Ort='Graz'" in out
    assert "~ Nr='2' (line 3 -> 2)" in out
    assert "    Betrag: '20,0' -> '25,0'" in out


def test_same_data_in_another_encoding_and_delimiter(run):
    code, out, _ = run("russian_cp1251.csv", "russian_utf16_tab.csv")
    assert code == 0
    assert "Unchanged: 2" in out


def test_repeated_keys_are_named_in_the_warning(run):
    code, out, _ = run("duplicates_old.csv", "duplicates_new.csv", "--key", "k")
    assert code == 1
    assert "Repeated keys: k='1' (total: 1)" in out
    assert "Added: 0   Removed: 1   Changed: 1   Unchanged: 2" in out


@pytest.mark.parametrize("options", [[], ["--whole-row"]])
def test_whole_rows_are_compared_without_a_key(run, options):
    _, out, _ = run("no_key_old.csv", "no_key_new.csv", *options)
    assert "whole rows are compared" in out
    assert "Added: 1   Removed: 1   Changed: 0   Unchanged: 2" in out


def test_ignore(run):
    code, out, _ = run("german_old_cp850.csv", "german_new_cp1252.csv", "--ignore", "Betrag,Ort")
    assert code == 1
    assert "Changed: 0   Unchanged: 2" in out


def test_strip(tmp_path, run):
    old, new = tmp_path / "old.csv", tmp_path / "new.csv"
    old.write_text("id,v\n1,a\n")
    new.write_text("id,v\n1,a  \n")
    assert run(old, new)[0] == 1
    assert run(old, new, "--strip")[0] == 0


# unusual files 

def test_rows_of_wrong_length_and_extra_columns(run):
    _, out, _ = run("ragged.csv", "extra_column.csv", "--key", "k")
    assert "rows: 2 (file lines 3, 4)" in out
    assert "only in the old file are not compared: (extra column 3)" in out
    assert "only in the new file are not compared: w" in out
    assert "Changed: 0   Unchanged: 3" in out


def test_excel_sep_line_and_line_breaks_in_values():
    table = csv_delta.Table(DATA / "excel_sep.csv")
    assert table.columns == ["id", "v"]
    assert table.rows == [(4, ("1", "line one\nline two")), (5, ("2", "b"))]


def test_repeated_column_names(tmp_path):
    path = tmp_path / "f.csv"
    path.write_text("a,a,\n1,2,3\n")
    assert csv_delta.Table(path).columns == ["a", "a (2)", "(column 3)"]


# errors 

@pytest.mark.parametrize("old, options, message", [
    ("empty.csv", [], "file is empty"),
    ("missing.csv", [], "missing.csv"),
    ("ragged.csv", [], "no columns in common"),
    ("german_old_cp850.csv", ["--key", "zz"], "column zz is not in both files"),
    ("german_old_cp850.csv", ["--ignore", "zz"], "no such column: zz"),
    ("german_old_cp850.csv", ["--old-encoding", "utf-8"], "cannot be read as utf-8"),
    ("german_old_cp850.csv", ["--old-encoding", "nope"], "cannot be read as nope"),
])
def test_errors(run, old, options, message):
    code, out, err = run(old, "german_new_cp1252.csv", *options)
    assert (code, out) == (2, "")
    assert message in err


def test_report_never_overwrites_an_export(run):
    source = DATA / "german_old_cp850.csv"
    before = source.read_bytes()
    assert run(source, "german_new_cp1252.csv", "-o", source)[0] == 2
    assert source.read_bytes() == before


# output 

def test_csv_report(tmp_path, run):
    report = tmp_path / "delta.csv"
    run("german_old_cp850.csv", "german_new_cp1252.csv", "-o", report)
    with open(report, encoding="utf-8-sig", newline="") as f:
        rows = list(csv.DictReader(f))
    assert [r["status"] for r in rows] == ["added", "removed", "changed", "changed"]
    assert (rows[2]["Nr"], rows[2]["field"], rows[2]["old_value"], rows[2]["new_value"]) == (
        "2", "Betrag", "20,0", "25,0")


def test_text_report_is_not_cut_by_limit(tmp_path, run):
    report = tmp_path / "delta.txt"
    _, out, _ = run("no_key_old.csv", "no_key_new.csv", "-o", report)
    assert report.read_text(encoding="utf-8").strip() in out

    old, new = tmp_path / "old.csv", tmp_path / "new.csv"
    old.write_text("id,v\n0,x\n")
    new.write_text("id,v\n" + "".join(f"{i},x\n" for i in range(6)))
    _, out, _ = run(old, new, "--limit", 2, "-o", report)
    assert "... 3 more" in out
    assert "id='5'" not in out
    assert "id='5'" in report.read_text(encoding="utf-8")


def test_output_stream_without_reconfigure(monkeypatch):
    monkeypatch.setattr(sys, "stdout", io.StringIO())
    monkeypatch.setattr(sys, "stderr", io.StringIO())
    path = str(DATA / "no_key_old.csv")
    assert csv_delta.main([path, path]) == 0
    assert "Unchanged: 3" in sys.stdout.getvalue()


def test_german_output(run):
    _, out, _ = run("german_old_cp850.csv", "german_new_cp1252.csv", "--lang", "de")
    assert "Neu: 1   Entfernt: 1   Geändert: 1   Unverändert: 1" in out


def test_translations_match():
    en, de = csv_delta.MESSAGES["en"], csv_delta.MESSAGES["de"]
    assert en.keys() == de.keys()
    for name in en:
        assert str(en[name]).count("{}") == str(de[name]).count("{}"), name


def test_examples(run):
    code, out, _ = run(EXAMPLES / "old.csv", EXAMPLES / "new.csv")
    assert code == 1
    assert "Added: 1   Removed: 1   Changed: 2   Unchanged: 1" in out
