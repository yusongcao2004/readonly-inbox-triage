# Readonly inbox triage

[English](README.md) · [简体中文](README.zh-CN.md) · Deutsch

Mit diesem Befehl prüfe ich, was ein lokales JSON-Postfach über einen Vorgang zeigt. Im Beispiel taucht eine weitergeleitete Annahmebestätigung im Ordner für gesendete Nachrichten auf. Die Annahme kann ich anhand der Originalbestätigung belegen. Um das Senden zu belegen, suche ich nach einem ursprünglichen Sendedatensatz. Alle Beispiele sind synthetisch.

## Die Prüfung ausführen

Ich habe die Befehle mit Python 3.9.6 und 3.14.6 auf macOS getestet, mit der Standardbibliothek und lokalen Zeitzonendaten für `Europe/Berlin`. Die Beispiele führe ich im Wurzelverzeichnis des Repositorys aus.

```sh
python3 triage.py mock-mailbox.json
python3 triage.py mock-mailbox.json --coverage
```

Der erste Befehl folgt den Seiten-Cursorn jedes Ordners. Er listet die ursprünglichen Ereignisse in zeitlicher Reihenfolge auf, danach die weitergeleiteten Kopien und eine Zusammenfassung für jeden Vorgang. Jede Weiterleitung verweist auf die ID des Originaldatensatzes, daher kann eine Kopie mehrere Seiten vor ihrer Quelle erscheinen. Eine Kopie, deren Original fehlt oder außerhalb des Zeitfensters liegt, liefert keinen Beleg.

Der zweite Befehl erzeugt `coverage.csv` erneut. Das Standardfenster enthält beide Vorkommen von 02:20, wenn die Uhren zurückgestellt werden. Nur die zweite Stunde kann ich auswählen, indem ich an jeder Grenze den UTC-Offset angebe. Der Anfang ist eingeschlossen, das Ende ausgeschlossen. Ich verwende Datum und Uhrzeit wie unten gezeigt, mit `Z` für UTC oder einem Offset mit Vorzeichen. Sekundenbruchteile können ein bis sechs Stellen haben.

```sh
python3 triage.py mock-mailbox.json --start 2026-10-25T02:00:00+01:00 --end 2026-10-25T03:00:00+01:00
```

## Eine falsche Schlussfolgerung prüfen

```sh
python3 triage.py mock-mailbox.json --check examples/wrong-claim.json
```

Dieser Befehl endet absichtlich mit Status 1 und gibt die folgende Diagnose aus.

```text
UNSUPPORTED parcel: no original sent record in the reviewed window
```

Für parcel liegt eine Annahmebestätigung im Posteingang. Die Kopie im Ordner für gesendete Nachrichten verweist auf diese Bestätigung zurück. Der Vorgang lamp zeigt, wie eine belegte Aussage über das Senden aussieht. Die Belege für jeden Vorgang habe ich in [expected-actions.md](expected-actions.md) festgehalten und die Fragen, mit denen ich sie prüfe, in [prompts.md](prompts.md).

Ich erhalte Status 0 für eine belegte Aussage und Status 2 für einen Eingabefehler. Ich verwende UTF-8-JSON mit eindeutigen Schlüsseln und druckbaren Labels, damit jeder Datensatz in eine Zeile des Berichts passt.

## Die Tests ausführen

```sh
./tests/run.sh
```

Ich führe die Tests mit einer POSIX-Shell aus. Das Testskript verwendet standardmäßig `python3`. Ich kann `PYTHON` auf den Pfad eines Interpreters setzen. Anwendung und Tests laufen offline.

## Grenzen

In der Fixture habe ich Datensatz-IDs, Weiterleitungsverweise und Ereignislabels explizit angegeben. Der Befehl kann sie nicht aus dem Nachrichtentext ableiten. Er liest lokale Dateien und schreibt seinen Bericht auf die Standardausgabe. Die Prüffragen schränken keine Zugriffsrechte ein.

Ich habe nur synthetische Snapshots geprüft. Gegen einen Maildienst oder ein sich änderndes Postfach habe ich es nicht überprüft. Im Beispiel fehlt das Archiv, daher ist ein fehlendes Ereignis eine Lücke in den geprüften Belegen. Ein ursprünglicher Sendedatensatz kann weder Zustellung noch Lesen belegen.
