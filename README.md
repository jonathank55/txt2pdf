# txt2pdf

Kommandozeilenwerkzeug zur typografischen Umwandlung von Text- und Markdown-Dateien (`.txt`, `.md`) über [Typst](https://github.com/typst/typst) in druckfertige PDFs.

## Überblick

- **Drei klare Formate:** Zweispaltiger Bericht (`-BR`, Standard), dreispaltiger Artikel (`-ATK`) und APA-7-Bericht (`-APA`).
- **35 mitgelieferte Schriftfamilien:** Alle Schriftarten liegen direkt unter `Schriftarten/` bei und werden über `--font-path` ohne Systeminstallation eingebunden. Klassische Schriftnamen wie *Times New Roman*, *Garamond*, *Futura*, *Baskerville*, *Didot*, *Bodoni*, *Optima* oder *Helvetica Neue* werden automatisch auf das jeweilige quelloffene Gegenstück abgebildet. Fehlende Schriftdateien lassen sich über `--schriften-laden` nachladen.
- **Offline-fähig:** Das Typst-Paket `@preview/droplet:0.3.1` für Großinitiale liegt lokal unter `pakete/` vor, die Schriftfamilien liegen unter `Schriftarten/`. Nur das Nachladen fehlender Schriftdateien und die Metadatenabfrage externer Quellen benötigen eine Internetverbindung.
- **Automatische Quellenauflösung:** URLs, DOIs, ISBNs und Literaturangaben werden im APA-7-Format aufgelöst, alphabetisch sortiert und lokal zwischengespeichert.
- **Fehlertolerante Bildverarbeitung:** Nicht gefundene Bildpfade werden mit einem Hinweis übersprungen, ohne die PDF-Erzeugung abzubrechen.

## Voraussetzungen

- Python 3 (Linux, macOS oder Windows)
- `typst` im Suchpfad (`PATH`) oder in den üblichen Installationspfaden (z. B. Homebrew `/opt/homebrew/bin/typst`, `/home/linuxbrew/.linuxbrew/bin/typst`)

## Installation

### Direkt über GitHub

```bash
curl -fsSL https://raw.githubusercontent.com/jonathank55/txt2pdf/main/install.sh | bash
```

### Manuell aus lokalem Klon

```bash
git clone https://github.com/jonathank55/txt2pdf.git ~/.local/share/txt2pdf
cd ~/.local/share/txt2pdf
./install.sh
```

Das Installationsskript prüft Python 3 und Typst, legt eine Verknüpfung unter `~/.local/bin/txt2pdf` an und prüft bzw. lädt alle Schriftdateien in `Schriftarten/`.

## Verwendung

```bash
txt2pdf <OPTIONEN> <DATEI>
```

Ohne explizite Formatangabe nutzt `txt2pdf` das gespeicherte Standardformat (werkseitig `-BR`). Als Eingabe sind einzelne Dateien, mehrere Dateien oder Wildcard-Muster wie `*.txt` möglich. Wildcards werden programmintern aufgelöst, die Treffer alphabetisch sortiert und nacheinander umgewandelt. Ein Muster ohne Treffer führt zu einem Fehlerstatus. Die Option `-o` ist nur bei einer einzelnen Datei zulässig.

### Formate

| Schalter | Beschreibung | Seiten & Spalten | Standardschrift & Größe | Standardränder | Satz & Trennung |
| :--- | :--- | :--- | :--- | :--- | :--- |
| `-BR` (oder `-br`) | Zweispaltiger Bericht | A4, 2 Spalten | PT Serif, 12 pt | Groß (`22 mm` / `24 mm`) | Blocksatz, Silbentrennung |
| `-ATK` (oder `-atk`) | Dreispaltiger Artikel | A4, 3 Spalten | Faustina, 9 pt, Großinitial | Mittel (`16 mm` / `18 mm`) | Blocksatz, Silbentrennung |
| `-APA` (oder `-apa`) | APA-Bericht | US-Letter, 1 Spalte | Tinos, 12 pt, Titelseite | APA (`25,4 mm`) | Flattersatz, ohne Trennung |

### Befehlszeilen-Optionen

**Formate:**
- `-BR`: Zweispaltiger Bericht
- `-ATK`: Dreispaltiger Artikel
- `-APA`: APA-Bericht

**Schriftart und Textgröße:**
- `-s <SCHRIFTART>`: Schriftart für den Fließtext wählen (unterstützt auch mehrwortige Namen wie `-s Open Sans`).
- `-g {6-12}`: Textgröße in Punkt zwischen `6` und `12` (z. B. `-g 10` oder `-g 10.5`).

**Dokumentdaten und Extras:**
- `-t <TITEL>`: Dokumenttitel überschreiben
- `-a <AUTOR>`: Autor überschreiben
- `-d <DATUM>`: Datum setzen
- `-o <AUSGABEPFAD>`: Ausgabedatei (`.pdf`) festlegen; Standard ist `<DATEINAME>.pdf` im Quellordner
- `--schriftarten-anzeigen`: Liste aller 35 verfügbaren Schriftfamilien inklusive Aliasnamen ausgeben
- `--schriften-laden`: Fehlende Schriftdateien in `Schriftarten/` herunterladen
- `--format-speichern <-NAME>`: Aktuell gewählte Layout-Optionen (Format, Schrift, Größe, Ränder, Satz, Trennung, Literatur) als wiederverwendbares Benutzerformat `<-NAME>` in `~/.config/txt2pdf/einstellungen.json` speichern (später aufrufbar über `txt2pdf -NAME <DATEI>`)
- `--standardformat-setzen <-NAME>`: Standardformat dauerhaft auf ein eingebautes Format (`-BR`, `-ATK`, `-APA`) oder ein gespeichertes Benutzerformat festlegen

**Sonstige Anpassungen:**
- `-F`: Linksbündigen Flattersatz erzwingen
- `-B`: Blocksatz erzwingen
- `-S`: Silbentrennung erzwingen
- `-L`: Automatisches Literaturverzeichnis ausschalten (Links bleiben im Text klickbar)
- `-rK`: Kleine Ränder (`10 mm` / `12 mm`)
- `-rM`: Mittlere Ränder (`16 mm` / `18 mm`)
- `-rG`: Große Ränder (`22 mm` / `24 mm`)
- `-rR`: Riesige Ränder (`34 mm` / `36 mm`)

### Beispiele

```bash
# Bericht im Standardformat (-BR) erstellen
txt2pdf bericht.txt

# Dreispaltigen Artikel mit eigener Schrift und größeren Rändern erzeugen
txt2pdf -ATK -s "EB Garamond" -g 10 -rG aufsatz.md

# APA-Bericht mit expliziter Silbentrennung und Ausgabepfad
txt2pdf -APA -S -o ~/Dokumente/hausarbeit.pdf entwurf.txt

# Eigenes Format aus kombinierten Optionen speichern und verwenden
txt2pdf -ATK -s "EB Garamond" -g 10 -rG --format-speichern -meinartikel
txt2pdf -meinartikel aufsatz.md

# Standardformat dauerhaft auf -ATK oder ein eigenes Format umstellen
txt2pdf --standardformat-setzen -ATK
txt2pdf --standardformat-setzen -meinartikel
```

## Voraussetzungen des Eingabeformats

- **Dateityp und Kodierung:** Ausschließlich `.txt` oder `.md` in UTF-8. Andere Formate und Verzeichnisse werden abgewiesen. Wildcard-Muster berücksichtigen nur passende `.txt`- und `.md`-Dateien.
- **Titel, Autor und Datum:** Titel und Autor werden automatisch aus dem Dateinamen (z. B. `Titel - Autor (DE).txt`, Unterstriche werden zu Leerzeichen) oder aus den ersten Zeilen des Dokuments (`Titel:`, `Autor:`) erkannt. Das Datum wird aus einer Datumszeile im Dokument übernommen; im APA-Format wird andernfalls das aktuelle Datum gesetzt. Alle Angaben lassen sich über `-t`, `-a`, `-d` überschreiben.
- **Überschriften:** Werden über einen kurzen, alleinstehenden Satz ohne Einzug erkannt. Mehrere direkte einzeilige Kurzzeilen ohne Leerzeile dazwischen werden in `-BR` und `-ATK` kursiv als Metadatenblock gruppiert.
- **Absätze:** Leerzeilen trennen Absätze mit vertikalem Abstand; Zeilen mit führendem Tabulator oder Leerzeichen erzeugen einen Erstzeileneinzug.
- **Auszeichnungen und Struktur:** `**fett**`, `*kursiv*` / `_kursiv_`, `` `Code` ``, `~~durchgestrichen~~`, `[Text](URL)`, `> Blockzitat`, `-` / `1.` Listen, `---` Trennlinien sowie Markdown-Tabellen.
- **Bilder:** Lokaler oder relativer Dateipfad in einer eigenen Zeile oder `![Beschreibung](pfad.png)`. Folgt direkt darunter eine kurze Erläuterung (oder eine Zeile mit `Abbildung`/`Figure`/`Quelle`), wird sie als Bildunterschrift gesetzt.
- **Quellen und Literaturverzeichnis:** HTTP/HTTPS-URLs sowie DOIs (mit `doi:`-Präfix oder als reine DOI wie `10.1234/beispiel`) werden auch im Fließtext erkannt. Eigenständige Quellzeilen mit URLs, DOIs oder ISBN-10/ISBN-13 sowie Abschnitte unter `Quellen`, `Literatur`, `Literaturverzeichnis`, `References`, `Sources` oder `Bibliography` werden automatisch ins APA-7-Literaturverzeichnis aufgenommen (mit `-L` abschaltbar).

## Aufbau für Entwickler

Die gesamte Layoutdefinition jedes Formats liegt gebündelt in der Datenklasse `FormatProfil` in `module/konfiguration.py`. Anpassungen an Spalten, Rändern, Schriften, Abständen, Initialen oder Überschriften erfordern ausschließlich Änderungen am jeweiligen `FormatProfil`-Eintrag.

- `txt2pdf`: Startskript
- `module/konfiguration.py`: Pfade, `FormatProfil`-Definitionen (`br`, `atk`, `apa`), Randvorgaben und Speichern des Standardformats
- `module/befehlszeile.py`: Hilfetext, Argumentparser und Umwandlungssteuerung
- `module/dokument_bauer.py`: Erzeugung des vollständigen Typst-Quelltextes aus `FormatProfil`
- `module/markdown_typst.py`: Umwandlung von Text-, Markdown-, Tabellen-, Listen- und Bildblöcken nach Typst
- `module/textanalyse.py`: Erkennung von Metadaten, Überschriften, ISBNs, APA-Zitaten und Dokumentsprache
- `module/schriftarten.py`: Katalog und automatischer Download der 35 lokal hinterlegten Schriftfamilien
- `module/web_metadaten.py`: Metadatenextraktion aus HTML, JSON-LD, oEmbed, Plattform-APIs und Web-PDFs
- `module/zitate.py`: APA-7-Formatierung, Zwischenspeicher und Bau des Literaturverzeichnisses
- `module/typst_ausfuehrung.py`: Aufruf von `typst compile` mit lokalem Schrift- und Paketpfad
- `module/ausgabe.py`: Einheitliche Terminalausgaben auf `stdout` und `stderr`

## Tests ausführen

```bash
python3 -m unittest discover -s ~/.local/share/txt2pdf/tests -v
```
