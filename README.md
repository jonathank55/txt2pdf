# txt2pdf

Plattformunabhängiges Kommandozeilenwerkzeug zur typografischen Umwandlung von Text- und Markdown-Dateien (`.txt`, `.md`) in druckfertige PDFs über Typst.

## Besonderheiten

- **Keine Systemschriften nötig**: 35 quelloffene Schriftfamilien liegen direkt im Verzeichnis `Schriftarten/` im Programmordner und werden automatisch über `--font-path` eingebunden (inklusive quellenoffener Alternativen für klassische Verlagsschriften wie *Times New Roman*, *Garamond*, *Bodoni*, *Didot*, *Futura*, *Gill Sans*, *Optima*, *Baskerville* oder *Helvetica Neue*). Fehlende Schriftdateien werden beim Programmstart sowie bei der Installation automatisch nachgeladen.
- **Offline-fähig**: Das Typst-Paket `@preview/droplet:0.3.1` für Großinitiale liegt direkt unter `pakete/` bei.
- **Klarer Modulaufbau**: Deklarative Formatprofile in `module/konfiguration.py` sowie strikte Trennung in `module/` (Befehlszeile, Schriftarten, Textanalyse, Markdown/Typst, Web-Metadaten, Zitate, Dokumentbau und Typst-Ausführung) samt eigener Testsuite unter `tests/`.
- **Robustes Bild- und Zitatverhalten**: Fehlende Bildpfade werden mit einem Hinweis übersprungen statt den Lauf abzubrechen; DOIs, ISBNs und URLs werden bei Bedarf parallel im APA-7-Format aufgelöst und zwischengespeichert.

## Installation

### Direkt über GitHub

```bash
curl -fsSL https://raw.githubusercontent.com/jonathank55/txt2pdf/main/install.sh | bash
```

### Manuell

```bash
git clone https://github.com/jonathank55/txt2pdf.git ~/.local/share/txt2pdf
cd ~/.local/share/txt2pdf
./install.sh
```

## Voraussetzungen

- Linux oder macOS (oder Windows) mit Python 3
- Typst (`typst` im Suchpfad, z. B. über Paketverwaltung oder Homebrew)

## Verwendung

```bash
txt2pdf <OPTIONEN> <DATEI>
```

### Formate

| Schalter | Beschreibung |
| :--- | :--- |
| `-BR` (`-br`) | Zweispaltiger Bericht (2 Spalten, PT Serif, 12pt, Standard) |
| `-ATK` (`-atk`) | Dreispaltiger Artikel (3 Spalten, Faustina, 9pt, Großinitial) |
| `-APA` (`-apa`) | APA-Bericht (US-Letter, Tinos, 12pt, APA-7-Aufsatzformat) |

### Optionen

- `-s <SCHRIFTART>`: Schriftart wählen (Übersicht über `--schriftarten-anzeigen`)
- `-g {6-12}`: Textgröße von `6` bis `12` pt
- `-t <TITEL>`, `-a <AUTOR>`, `-d <DATUM>`: Dokumentdaten überschreiben
- `-o <AUSGABEPFAD>`: Zielpfad der erzeugten PDF-Datei
- `--schriftarten-anzeigen`: Übersicht aller verfügbaren Schriftarten anzeigen
- `--schriften-laden`: Fehlende Schriftarten in `Schriftarten/` nachladen
- `--format-speichern <-NAME>`: Standardformat dauerhaft speichern (z. B. `--format-speichern -ATK`)
- `-F`: Flattersatz erzwingen
- `-B`: Blocksatz erzwingen
- `-S`: Silbentrennung erzwingen
- `-L`: Literaturverzeichnis ausschalten (Links bleiben klickbar im Text)
- `-rK`, `-rM`, `-rG`, `-rR`: Kleine, mittlere, große oder riesige Ränder

## Tests ausführen

```bash
python3 -m unittest discover -s ~/.local/share/txt2pdf/tests -v
```
