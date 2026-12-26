# csv_delta

[![tests](https://github.com/velours-noir/csv-delta/actions/workflows/tests.yml/badge.svg)](https://github.com/velours-noir/csv-delta/actions/workflows/tests.yml)

[English](#english) | [Deutsch](#deutsch)

## English

Compares two CSV exports and reports added, removed and changed rows. Encoding and delimiter are detected separately for each file.

Requires Python 3.9 or newer. No other packages are needed.

### Usage

```
python csv_delta.py old.csv new.csv
python csv_delta.py old.csv new.csv --key id -o delta.csv
python csv_delta.py old.csv new.csv --key "Customer,Date" --ignore "Updated"
```

Example output:

```
Key: Id (picked automatically)

Added: 1   Removed: 1   Changed: 2   Unchanged: 1

=== Changed (2) ===
~ Id='1001' (line 2 -> 3)
    Status: 'open' -> 'paid'
~ Id='1004' (line 5 -> 2)
    Amount: '55,00' -> '65,00'
```

Try it on the sample files:

```
python csv_delta.py examples/old.csv examples/new.csv
```

`old.csv` is a cp1252 file with semicolons, `new.csv` is UTF-8 with commas.

### Options

| Option | Meaning |
|---|---|
| `--lang en\|de` | Language of messages and report (default: `en`) |
| `-k`, `--key` | Key columns, comma-separated |
| `--whole-row` | Do not look for a key, compare whole rows |
| `--ignore` | Columns to leave out of the comparison, comma-separated |
| `--strip` | Ignore spaces around values |
| `-o`, `--output` | Save the full report: `.csv` gives a table, anything else gives text |
| `--limit` | Rows per section in the console, `0` = all (default: 20) |
| `--old-encoding`, `--new-encoding` | Set the encoding manually, e.g. `cp1252` |
| `--old-delimiter`, `--new-delimiter` | Set the delimiter manually, e.g. `";"` or `tab` |

### How rows are matched

- Rows are matched by key, so row and column order do not matter.
- Without `--key`, the script picks a column with unique values that overlap best between the files. The report shows which one. Set the key yourself if you know it.
- If no key is found, whole rows are compared. A changed row then appears as one removed and one added row.
- If the key is not unique, rows with the same key are matched in order and the report shows a warning.

### Limitations

- Values are compared as text: `10,5` and `10.50` count as different.
- Columns that exist in only one file are listed in a warning but not compared.
- Detected encodings: UTF-8, UTF-16, UTF-32 (with BOM), cp1252, cp850, cp1251, cp866, koi8-r. Single-byte encodings are guessed from letter patterns, which can fail on short files. In that case, set the encoding manually.
- Both files are held in memory. Comparing two 73 MB files (1 million rows, 7 columns each) took about 1.6 GB of RAM and 10 seconds. Much larger files would need a streaming approach, for example sorting both files by key and walking through them in parallel.

### Exit codes

| Code | Meaning |
|---|---|
| 0 | No differences |
| 1 | Rows or the set of columns differ |
| 2 | Error |

### Tests

```
pip install pytest
python -m pytest
```

### License

MIT, see [LICENSE](LICENSE).

## Deutsch

Vergleicht zwei CSV-Exporte und meldet neue, entfernte und geänderte Zeilen. Zeichenkodierung und Trennzeichen werden für jede Datei einzeln erkannt.

Benötigt Python 3.9 oder neuer, keine weiteren Pakete.

### Verwendung

```
python csv_delta.py alt.csv neu.csv --lang de
python csv_delta.py alt.csv neu.csv --lang de --key Nr -o delta.csv
python csv_delta.py alt.csv neu.csv --lang de --key "Kunde,Datum" --ignore "Aktualisiert"
```

Beispielausgabe:

```
Schlüssel: Id (automatisch gewählt)

Neu: 1   Entfernt: 1   Geändert: 2   Unverändert: 1

=== Geändert (2) ===
~ Id='1001' (Zeile 2 -> 3)
    Status: 'open' -> 'paid'
~ Id='1004' (Zeile 5 -> 2)
    Amount: '55,00' -> '65,00'
```

Mit den Beispieldateien ausprobieren:

```
python csv_delta.py examples/old.csv examples/new.csv --lang de
```

`old.csv` ist cp1252 mit Semikolons, `new.csv` ist UTF-8 mit Kommas.

### Optionen

| Option | Bedeutung |
|---|---|
| `--lang en\|de` | Sprache der Meldungen und des Berichts (Standard: `en`) |
| `-k`, `--key` | Schlüsselspalten, durch Komma getrennt |
| `--whole-row` | Keinen Schlüssel suchen, ganze Zeilen vergleichen |
| `--ignore` | Spalten, die nicht verglichen werden, durch Komma getrennt |
| `--strip` | Leerzeichen am Rand der Werte ignorieren |
| `-o`, `--output` | Vollständigen Bericht speichern: `.csv` ergibt eine Tabelle, alles andere Text |
| `--limit` | Zeilen pro Abschnitt in der Konsole, `0` = alle (Standard: 20) |
| `--old-encoding`, `--new-encoding` | Zeichenkodierung manuell festlegen, z. B. `cp1252` |
| `--old-delimiter`, `--new-delimiter` | Trennzeichen manuell festlegen, z. B. `";"` oder `tab` |

### Wie Zeilen zugeordnet werden

- Zeilen werden über den Schlüssel zugeordnet. Die Reihenfolge von Zeilen und Spalten spielt keine Rolle.
- Ohne `--key` wählt das Skript eine Spalte mit eindeutigen Werten, die in beiden Dateien am besten übereinstimmen. Der Bericht nennt sie. Ist der Schlüssel bekannt, sollte er angegeben werden.
- Wird kein Schlüssel gefunden, werden ganze Zeilen verglichen. Eine geänderte Zeile erscheint dann als entfernte und als neue Zeile.
- Ist der Schlüssel nicht eindeutig, werden Zeilen mit gleichem Schlüssel der Reihe nach zugeordnet, und der Bericht enthält eine Warnung.

### Einschränkungen

- Werte werden als Text verglichen: `10,5` und `10.50` gelten als verschieden.
- Spalten, die nur in einer Datei vorkommen, werden in einer Warnung genannt, aber nicht verglichen.
- Erkannte Kodierungen: UTF-8, UTF-16, UTF-32 (mit BOM), cp1252, cp850, cp1251, cp866, koi8-r. Ein-Byte-Kodierungen werden anhand von Buchstabenmustern geschätzt, was bei kurzen Dateien fehlschlagen kann. In diesem Fall die Kodierung manuell festlegen.
- Beide Dateien werden im Arbeitsspeicher gehalten. Der Vergleich zweier Dateien mit je 73 MB (1 Million Zeilen, 7 Spalten) brauchte etwa 1,6 GB RAM und 10 Sekunden. Für deutlich größere Dateien wäre ein Streaming-Ansatz nötig, etwa beide Dateien nach Schlüssel sortieren und parallel durchlaufen.

### Rückgabewerte

| Wert | Bedeutung |
|---|---|
| 0 | Keine Unterschiede |
| 1 | Zeilen oder Spaltenbestand unterscheiden sich |
| 2 | Fehler |

### Tests

```
pip install pytest
python -m pytest
```

### Lizenz

MIT, siehe [LICENSE](LICENSE).
