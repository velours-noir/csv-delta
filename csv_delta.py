#!/usr/bin/env python3
"""Compare two CSV exports: added, removed and changed rows.

Examples:
  python csv_delta.py old.csv new.csv
  python csv_delta.py old.csv new.csv --lang de
  python csv_delta.py old.csv new.csv --key id
  python csv_delta.py old.csv new.csv --key "Customer,Date" --ignore "Updated" -o delta.csv

Exit code: 0 - no differences, 1 - differences found, 2 - error.
"""
import argparse
import codecs
import csv
import io
import re
import sys
from collections import Counter, defaultdict
from itertools import chain
from pathlib import Path

DELIMITERS = [";", "\t", ",", "|"]
BOMS = [
    (codecs.BOM_UTF8, "utf-8-sig"),
    (codecs.BOM_UTF32_LE, "utf-32"),  # before UTF-16: their BOMs start with the same bytes
    (codecs.BOM_UTF32_BE, "utf-32"),
    (codecs.BOM_UTF16_LE, "utf-16"),
    (codecs.BOM_UTF16_BE, "utf-16"),
]


class DeltaError(Exception):
    pass


# messages

MESSAGES = {
    "en": {
        "description": "Compare two CSV exports",
        "h_old": "old export", "h_new": "new export",
        "h_lang": "language of messages and report (default: en)",
        "h_key": "key columns, comma-separated (default: one is picked automatically)",
        "h_whole": "do not look for a key, compare whole rows",
        "h_ignore": "columns to leave out of the comparison, comma-separated",
        "h_strip": "ignore spaces around values",
        "h_output": "save the full report: .csv gives a table, anything else gives text",
        "h_limit": "rows per section in the console, 0 = all (default: 20)",
        "h_encoding": "set the encoding manually", "h_delimiter": "set the delimiter manually",
        "e_delimiter": "expected a single character or tab",
        "e_key_whole": "--key and --whole-row cannot be used together",
        "e_limit": "--limit cannot be negative",
        "error": "Error: {}",
        "e_decode": "{}: cannot be read as {}: {}",
        "e_empty": "{}: file is empty",
        "e_same": "the report file is the same as one of the exports",
        "e_common": "no columns in common.\n  old: {}\n  new: {}",
        "e_ignore": "--ignore: no such column: {}",
        "e_key": "--key: column {} is not in both files. Common columns: {}",
        "e_nothing": "no columns left to compare after --ignore",
        "extra_column": "(extra column {})", "unnamed_column": "(column {})",
        "w_ragged": "{}: number of fields differs from the header, rows: {} (file lines {})",
        "w_only_new": "columns only in the new file are not compared: {}",
        "w_only_old": "columns only in the old file are not compared: {}",
        "w_duplicates": "key is not unique, rows with the same key are matched in order. "
                        "Repeated keys: {} (total: {})",
        "warning": "Warning: {}",
        "old": "Old:", "new": "New:", "key": "Key:",
        "file_info": "{}  [{}, delimiter {}, rows: {}]", "tab": "tab",
        "guessed": " (picked automatically)",
        "no_key": "none, whole rows are compared (a changed row = removed + added)",
        "summary": "Added: {}   Removed: {}   Changed: {}   Unchanged: {}",
        "added": "Added", "removed": "Removed", "changed": "Changed",
        "more": "... {} more (show all: --limit 0 or -o file)",
        "line": "line",
        "saved": "Report saved: {}",
        "csv_header": ["status", "old_line", "new_line", "field", "old_value", "new_value"],
        "csv_added": "added", "csv_removed": "removed", "csv_changed": "changed",
    },
    "de": {
        "description": "Zwei CSV-Exporte vergleichen",
        "h_old": "alter Export", "h_new": "neuer Export",
        "h_lang": "Sprache der Meldungen und des Berichts (Standard: en)",
        "h_key": "Schlüsselspalten, durch Komma getrennt (Standard: eine wird automatisch gewählt)",
        "h_whole": "keinen Schlüssel suchen, ganze Zeilen vergleichen",
        "h_ignore": "Spalten, die nicht verglichen werden, durch Komma getrennt",
        "h_strip": "Leerzeichen am Rand der Werte ignorieren",
        "h_output": "vollständigen Bericht speichern: .csv ergibt eine Tabelle, alles andere Text",
        "h_limit": "Zeilen pro Abschnitt in der Konsole, 0 = alle (Standard: 20)",
        "h_encoding": "Zeichenkodierung manuell festlegen", "h_delimiter": "Trennzeichen manuell festlegen",
        "e_delimiter": "ein einzelnes Zeichen oder tab erwartet",
        "e_key_whole": "--key und --whole-row können nicht zusammen verwendet werden",
        "e_limit": "--limit darf nicht negativ sein",
        "error": "Fehler: {}",
        "e_decode": "{}: nicht als {} lesbar: {}",
        "e_empty": "{}: Datei ist leer",
        "e_same": "die Berichtsdatei ist identisch mit einem der Exporte",
        "e_common": "keine gemeinsamen Spalten.\n  alt: {}\n  neu: {}",
        "e_ignore": "--ignore: Spalte nicht vorhanden: {}",
        "e_key": "--key: Spalte {} ist nicht in beiden Dateien. Gemeinsame Spalten: {}",
        "e_nothing": "nach --ignore bleiben keine Spalten zum Vergleichen übrig",
        "extra_column": "(zusätzliche Spalte {})", "unnamed_column": "(Spalte {})",
        "w_ragged": "{}: Feldanzahl weicht von der Kopfzeile ab, Zeilen: {} (Dateizeilen {})",
        "w_only_new": "Spalten nur in der neuen Datei werden nicht verglichen: {}",
        "w_only_old": "Spalten nur in der alten Datei werden nicht verglichen: {}",
        "w_duplicates": "Schlüssel ist nicht eindeutig, Zeilen mit gleichem Schlüssel werden der Reihe "
                        "nach zugeordnet. Mehrfache Schlüssel: {} (insgesamt: {})",
        "warning": "Achtung: {}",
        "old": "Alt:", "new": "Neu:", "key": "Schlüssel:",
        "file_info": "{}  [{}, Trennzeichen {}, Zeilen: {}]", "tab": "Tabulator",
        "guessed": " (automatisch gewählt)",
        "no_key": "keiner, ganze Zeilen werden verglichen (geänderte Zeile = entfernt + neu)",
        "summary": "Neu: {}   Entfernt: {}   Geändert: {}   Unverändert: {}",
        "added": "Neu", "removed": "Entfernt", "changed": "Geändert",
        "more": "... {} weitere (alle anzeigen: --limit 0 oder -o Datei)",
        "line": "Zeile",
        "saved": "Bericht gespeichert: {}",
        "csv_header": ["Status", "Zeile_alt", "Zeile_neu", "Feld", "Wert_alt", "Wert_neu"],
        "csv_added": "neu", "csv_removed": "entfernt", "csv_changed": "geändert",
    },
}
LANG = "en"


def t(name, *args):
    message = MESSAGES[LANG][name]
    return message.format(*args) if args else message


# encoding and delimiter detection

def score_western(text):
    """How much the non-ASCII characters look like normal German, French, etc. text."""
    score = 0
    for match in re.finditer(r"[^\x00-\x7f]", text):
        i, ch = match.start(), match.group()
        prev, following = text[i - 1:i], text[i + 1:i + 2]
        if not ch.isalpha():
            if "\u2500" <= ch <= "\u259f":  # box drawing
                score -= 2
            elif prev.isalpha() and following.isalpha() and ch not in "’–—\u00ad":
                score -= 3  # symbol inside a word: "K„se"
            continue
        if not prev.isalpha() and not following.isalpha():
            continue  # a lone letter is often a dash or "€" in another encoding
        score += 2 if ch in "äöüßÄÖÜ" else 1 if ch in "éèêëàâáîïíôóûúùçñåæøœÉÈÀÇÅØ" else 0
        if prev.isalpha() and not prev.isascii():
            score -= 3  # accented letters in a row: "Ïðèâåò"
        if ch.islower() and ch != "ß" and following.isupper():
            score -= 3
    return score


def score_cyrillic(text):
    """How much the non-ASCII characters look like normal Russian text."""
    score = 0
    for match in re.finditer(r"[^\x00-\x7f]", text):
        i, ch = match.start(), match.group()
        prev, following = text[i - 1:i], text[i + 1:i + 2]
        if not ch.isalpha():
            score -= 2 if "\u2500" <= ch <= "\u259f" else 0  # box drawing
            continue
        low = ch.lower()
        if not ("а" <= low <= "я" or low == "ё"):
            score -= 1
            continue
        if not prev.isalpha() and not following.isalpha():
            continue  # a lone letter is often "€" or "§" in another encoding
        score += 2 if low in "оеаинтсрвл" else -0.5 if low in "фщъэцхюшжй" else 1
        if any(c.isascii() and c.isalpha() for c in (prev, following) if c):
            score -= 3  # Cyrillic right next to Latin
        if ch.isupper() and prev.islower():
            score -= 2
    return score


def is_utf8(source):
    decoder = codecs.getincrementaldecoder("utf-8")()
    try:
        while chunk := source.read(1 << 20):
            decoder.decode(chunk)
        decoder.decode(b"", final=True)
        return True
    except UnicodeDecodeError:
        return False


def detect_encoding(source):
    """Detect the encoding of a seekable binary stream without loading all of it."""
    source.seek(0)
    head = source.read(4000)
    for bom, name in BOMS:
        if head.startswith(bom):
            return name
    if head.count(0) > len(head) * 0.2:  # UTF-16 without a BOM
        return "utf-16-le" if head[1::2].count(0) >= head[::2].count(0) else "utf-16-be"
    source.seek(0)
    if is_utf8(source):
        return "utf-8"

    # Single-byte encoding: judge by the lines that contain non-ASCII characters.
    source.seek(0)
    sample = bytearray()
    for line in source:
        if not line.isascii():
            sample += line
            if len(sample) > 500_000:
                break
    best, best_score = "latin-1", float("-inf")
    for name in ("cp1252", "cp850", "cp1251", "cp866", "koi8-r"):
        try:
            text = sample.decode(name)
        except UnicodeDecodeError:
            continue
        score = (score_western if name in ("cp1252", "cp850") else score_cyrillic)(text)
        if score > best_score:
            best, best_score = name, score
    return best


def detect_delimiter(text):
    """Pick the delimiter that gives the most consistent number of columns."""
    best, best_rank = ",", (0, 0)
    for delimiter in DELIMITERS:
        widths = []
        for row in csv.reader(io.StringIO(text, newline=""), delimiter=delimiter):
            if row:
                widths.append(len(row))
            if len(widths) >= 200:
                break
        if not widths or widths[0] < 2:
            continue
        rank = (widths.count(widths[0]) / len(widths), widths[0])
        if rank > best_rank:
            best, best_rank = delimiter, rank
    return best


# reading

class Table:
    """A CSV file in memory. Rows are (line number, tuple of values): far smaller than dicts."""

    def __init__(self, path, encoding=None, delimiter=None, strip=False):
        self.path = path
        self.warnings = []
        self.columns = []
        self.rows = []
        with open(path, "rb") as source:
            if not source.seekable():  # a pipe
                source = io.BytesIO(source.read())
            self.encoding = encoding or detect_encoding(source)
            source.seek(0)
            try:
                with io.TextIOWrapper(source, encoding=self.encoding, newline="") as text:
                    self._read(text, delimiter, strip)
            except (UnicodeError, LookupError) as exc:
                raise DeltaError(t("e_decode", path, self.encoding, exc)) from exc

    def _read(self, text, delimiter, strip):
        sample = text.read(1_000_000)
        text.seek(0)
        if sample.startswith("\ufeff"):
            sample = sample[1:]
            text.read(1)
        skipped = 0
        sep_line = re.match(r"sep=(.)\r?\n", sample, re.I)  # Excel hint line
        if sep_line:
            sample = sample[sep_line.end():]
            text.readline()
            skipped = 1
        self.delimiter = delimiter or (sep_line and sep_line[1]) or detect_delimiter(sample)

        reader = csv.reader(text, delimiter=self.delimiter)
        header = next((row for row in reader if row), None)
        if header is None:
            raise DeltaError(t("e_empty", self.path))
        for i, name in enumerate(header, 1):
            self.columns.append(self._free_name(name.strip() or t("unnamed_column", i)))

        ragged = []
        for values in reader:
            if not values:
                continue
            line = reader.line_num + skipped
            if len(values) != len(self.columns):
                ragged.append(line)
                while len(values) > len(self.columns):
                    self.columns.append(self._free_name(t("extra_column", len(self.columns) + 1)))
            if strip:
                values = [v.strip() for v in values]
            self.rows.append((line, tuple(values)))
        if ragged:
            width = len(self.columns)
            self.rows = [(line, row + ("",) * (width - len(row))) for line, row in self.rows]
            shown = ", ".join(map(str, ragged[:5])) + (" ..." if len(ragged) > 5 else "")
            self.warnings.append(t("w_ragged", self.path, len(ragged), shown))

    def picker(self, columns):
        """Function that takes the given columns out of a row."""
        indexes = [self.columns.index(c) for c in columns]
        if indexes == list(range(len(self.columns))):
            return lambda row: row
        return lambda row: tuple([row[i] for i in indexes])

    def as_dict(self, row):
        return dict(zip(self.columns, row))

    def _free_name(self, name):
        candidate, n = name, 2
        while candidate in self.columns:
            candidate, n = f"{name} ({n})", n + 1
        return candidate


# comparison

def unique_values(table, column):
    """Set of the column's values, or None if there are blanks or repeats."""
    index, seen = table.columns.index(column), set()
    for _, row in table.rows:
        value = row[index]
        if value in seen or not value.strip():
            return None
        seen.add(value)
    return seen


def guess_key(old, new, columns):
    """Column without blanks or repeats whose values overlap best between the files."""
    best, best_overlap = None, 0
    for column in columns:
        old_values = unique_values(old, column)
        new_values = unique_values(new, column) if old_values else None
        if not new_values:
            continue
        overlap = len(old_values & new_values)
        if overlap > best_overlap and overlap * 2 >= min(len(old_values), len(new_values)):
            best, best_overlap = column, overlap
    return best


def compare(old, new, key, columns):
    """Return added, removed, changed, unchanged and the list of repeated keys."""
    old_values, new_values = old.picker(columns), new.picker(columns)

    def group(table):
        groups, pick = defaultdict(list), table.picker(key or columns)
        for item in table.rows:
            groups[pick(item[1])].append(item)
        return groups

    old_groups, new_groups = group(old), group(new)
    added, removed, changed, repeated = [], [], [], []
    unchanged = 0
    for k in chain(old_groups, (k for k in new_groups if k not in old_groups)):
        olds, news = old_groups.get(k, []), new_groups.get(k, [])
        if key and (len(olds) > 1 or len(news) > 1):
            repeated.append(k)
        # Take out identical rows first, then match the rest in order.
        if len(olds) == len(news) == 1:
            if old_values(olds[0][1]) == new_values(news[0][1]):
                unchanged += 1
                continue
        elif olds and news:
            common = (Counter(old_values(row) for _, row in olds)
                      & Counter(new_values(row) for _, row in news))
            unchanged += sum(common.values())
            olds = without(olds, common.copy(), old_values)
            news = without(news, common, new_values)
        for before, after in zip(olds, news):
            pairs = zip(columns, old_values(before[1]), new_values(after[1]))
            changed.append((k, before, after, [(c, a, b) for c, a, b in pairs if a != b]))
        removed += olds[len(news):]
        added += news[len(olds):]
    added.sort(key=lambda item: item[0])
    removed.sort(key=lambda item: item[0])
    return added, removed, changed, unchanged, repeated


def without(items, counts, values):
    """Items left after dropping as many copies of each row as `counts` says."""
    rest = []
    for item in items:
        row = values(item[1])
        if counts[row]:
            counts[row] -= 1
        else:
            rest.append(item)
    return rest


def format_key(key, values):
    return ", ".join(f"{c}={v!r}" for c, v in zip(key, values))


# report

def text_report(old, new, key, key_guessed, result, warnings, limit):
    added, removed, changed, unchanged, _ = result
    labels = [t("old"), t("new"), t("key")]
    width = max(map(len, labels)) + 1
    out = []
    for label, table in zip(labels, (old, new)):
        delimiter = t("tab") if table.delimiter == "\t" else f'"{table.delimiter}"'
        out.append(label.ljust(width) + t("file_info", table.path, table.encoding, delimiter, len(table.rows)))
    out.append(labels[2].ljust(width) + (", ".join(key) + (t("guessed") if key_guessed else "")
                                         if key else t("no_key")))
    out += [t("warning", w) for w in warnings]
    out += ["", t("summary", len(added), len(removed), len(changed), unchanged)]

    def section(title, items, render):
        if not items:
            return
        out.extend(["", f"=== {title} ({len(items)}) ==="])
        shown = items if limit == 0 else items[:limit]
        for item in shown:
            out.extend(render(item))
        if len(shown) < len(items):
            out.append(t("more", len(items) - len(shown)))

    def whole_row(sign, table):
        return lambda item: [f"{sign} {t('line')} {item[0]}: "
                             + " | ".join(f"{c}={v!r}" for c, v in zip(table.columns, item[1]) if v)]

    def changed_row(item):
        k, before, after, diff = item
        return [f"~ {format_key(key, k)} ({t('line')} {before[0]} -> {after[0]})"] + [
            f"    {c}: {a!r} -> {b!r}" for c, a, b in diff]

    section(t("added"), added, whole_row("+", new))
    section(t("removed"), removed, whole_row("-", old))
    section(t("changed"), changed, changed_row)
    return "\n".join(out) + "\n"


def write_csv_report(path, old, new, key, result):
    """One row per added/removed record and one per changed field."""
    added, removed, changed, *_ = result
    data = list(dict.fromkeys(new.columns + old.columns))
    with open(path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f, delimiter=new.delimiter)
        writer.writerow([*t("csv_header"), *data])
        for line, values in added:
            row = new.as_dict(values)
            writer.writerow([t("csv_added"), "", line, "", "", "", *(row.get(c, "") for c in data)])
        for line, values in removed:
            row = old.as_dict(values)
            writer.writerow([t("csv_removed"), line, "", "", "", "", *(row.get(c, "") for c in data)])
        for _, before, after, diff in changed:
            row = {**old.as_dict(before[1]), **new.as_dict(after[1])}
            for column, a, b in diff:
                writer.writerow([t("csv_changed"), before[0], after[0], column, a, b, *(row[c] for c in data)])


# command line

def split_names(value):
    return [name.strip() for name in value.split(",") if name.strip()]


def delimiter_arg(value):
    value = {"tab": "\t", "\\t": "\t"}.get(value, value)
    if len(value) != 1:
        raise argparse.ArgumentTypeError(t("e_delimiter"))
    return value


def parse_args(argv=None):
    global LANG
    # Read --lang first so that --help and argument errors use it too.
    pre = argparse.ArgumentParser(add_help=False, allow_abbrev=False)
    pre.add_argument("--lang", choices=sorted(MESSAGES), default="en")
    LANG = pre.parse_known_args(argv)[0].lang

    p = argparse.ArgumentParser(description=t("description"), allow_abbrev=False)
    p.add_argument("old", help=t("h_old"))
    p.add_argument("new", help=t("h_new"))
    p.add_argument("--lang", choices=sorted(MESSAGES), default="en", help=t("h_lang"))
    p.add_argument("-k", "--key", type=split_names, help=t("h_key"))
    p.add_argument("--whole-row", action="store_true", help=t("h_whole"))
    p.add_argument("--ignore", type=split_names, default=[], help=t("h_ignore"))
    p.add_argument("--strip", action="store_true", help=t("h_strip"))
    p.add_argument("-o", "--output", help=t("h_output"))
    p.add_argument("--limit", type=int, default=20, help=t("h_limit"))
    for side in ("old", "new"):
        p.add_argument(f"--{side}-encoding", help=t("h_encoding"))
        p.add_argument(f"--{side}-delimiter", type=delimiter_arg, help=t("h_delimiter"))
    args = p.parse_args(argv)
    if args.key and args.whole_row:
        p.error(t("e_key_whole"))
    if args.limit < 0:
        p.error(t("e_limit"))
    return args


def run(args):
    if args.output and Path(args.output).resolve() in (Path(args.old).resolve(), Path(args.new).resolve()):
        raise DeltaError(t("e_same"))
    old = Table(args.old, args.old_encoding, args.old_delimiter, args.strip)
    new = Table(args.new, args.new_encoding, args.new_delimiter, args.strip)
    warnings = old.warnings + new.warnings

    common = [c for c in old.columns if c in new.columns]
    if not common:
        raise DeltaError(t("e_common", old.columns, new.columns))
    for name in args.ignore:
        if name not in old.columns and name not in new.columns:
            raise DeltaError(t("e_ignore", name))
    for name in args.key or []:
        if name not in common:
            raise DeltaError(t("e_key", name, ", ".join(common)))

    columns = [c for c in common if c not in args.ignore]
    if not columns:
        raise DeltaError(t("e_nothing"))
    for title, names in (("w_only_new", [c for c in new.columns if c not in common]),
                         ("w_only_old", [c for c in old.columns if c not in common])):
        if names:
            warnings.append(t(title, ", ".join(names)))

    key, guessed = args.key, False
    if not key and not args.whole_row:
        found = guess_key(old, new, columns)
        key, guessed = ([found], True) if found else (None, False)

    result = compare(old, new, key, columns)
    if result[4]:
        shown = "; ".join(format_key(key, k) for k in result[4][:5]) + ("; ..." if len(result[4]) > 5 else "")
        warnings.append(t("w_duplicates", shown, len(result[4])))

    print(text_report(old, new, key, guessed, result, warnings, args.limit), end="")
    if args.output:
        if args.output.lower().endswith(".csv"):
            write_csv_report(args.output, old, new, key, result)
        else:
            Path(args.output).write_text(
                text_report(old, new, key, guessed, result, warnings, 0), encoding="utf-8")
        print("\n" + t("saved", args.output))
    schema_changed = set(old.columns) != set(new.columns)
    return 1 if any(result[:3]) or schema_changed else 0


def main(argv=None):
    csv.field_size_limit(2**31 - 1)
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):  # missing when output is redirected by an IDE or a test
            stream.reconfigure(errors="replace")
    args = parse_args(argv)
    try:
        return run(args)
    except (DeltaError, OSError, csv.Error) as exc:
        print(t("error", exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
