#!/usr/bin/env bash
set -euo pipefail

BLAU='\033[0;34m'
GRUEN='\033[0;32m'
ROT='\033[0;31m'
OHNE='\033[0m'

REPO_URL="https://github.com/jonathank55/txt2pdf.git"
DATEN_BASIS="${XDG_DATA_HOME:-$HOME/.local/share}"
ZIEL_ORDNER="$DATEN_BASIS/txt2pdf"
BIN_ORDNER="$HOME/.local/bin"
ALT_BACKUP=""

echo -e "${BLAU}==>${OHNE} Installation von txt2pdf wird gestartet..."

# 1. Python 3 prüfen
if ! command -v python3 &>/dev/null; then
    echo -e "${ROT}Fehler:${OHNE} Python 3 wurde nicht gefunden. Bitte Python 3 zuerst installieren."
    exit 1
fi

# 2. Typst prüfen und bei Bedarf über Homebrew vorschlagen/installieren
if ! command -v typst &>/dev/null; then
    echo -e "${BLAU}==>${OHNE} Typst wurde nicht gefunden."
    if command -v brew &>/dev/null; then
        echo -e "${BLAU}==>${OHNE} Installiere Typst über Homebrew..."
        brew install typst
    else
        echo -e "${ROT}Hinweis:${OHNE} Bitte Typst manuell installieren: https://github.com/typst/typst"
    fi
fi

# 3. Programmordner einrichten (direkt aus lokalem Klon oder über GitHub)
SCRIPT_QUELLE=""
if [ -n "${BASH_SOURCE[0]:-}" ] && [ -f "${BASH_SOURCE[0]}" ]; then
    SCRIPT_QUELLE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
fi

mkdir -p "$DATEN_BASIS" "$BIN_ORDNER"

# Prüft, ob ein vorhandener Zielordner durch eine txt2pdf-Installation belegt ist, und
# verschiebt ihn als Sicherung, statt ihn unwiderruflich zu löschen.
ziel_ordner_beiseitelegen() {
    local ziel="$1"
    local name

    name="$(basename "$ziel")"
    if [ -z "$name" ] || [ "$name" = "." ] || [ "$name" = ".." ] || [ "$ziel" = "/" ]; then
        echo -e "${ROT}Fehler:${OHNE} Unzulässiger Zielordner: $ziel"
        return 1
    fi
    if [ -L "$ziel" ]; then
        echo -e "${ROT}Fehler:${OHNE} $ziel ist ein symbolischer Link. Bitte den Link vor der Installation entfernen."
        return 1
    fi
    if [ ! -e "$ziel" ]; then
        return 0
    fi
    if [ ! -d "$ziel" ]; then
        echo -e "${ROT}Fehler:${OHNE} $ziel existiert bereits und ist kein Verzeichnis."
        return 1
    fi
    if [ -z "$(ls -A "$ziel" 2>/dev/null)" ]; then
        rmdir -- "$ziel"
        return 0
    fi
    if [ ! -f "$ziel/txt2pdf" ] || [ ! -d "$ziel/module" ]; then
        echo -e "${ROT}Fehler:${OHNE} $ziel ist nicht leer und keine erkennbare txt2pdf-Installation. Bitte den Ordner manuell prüfen."
        return 1
    fi

    ALT_BACKUP="${ziel}.alt.$(date +%Y%m%d%H%M%S)"
    while [ -e "$ALT_BACKUP" ]; do
        ALT_BACKUP="${ALT_BACKUP}_1"
    done
    mv -- "$ziel" "$ALT_BACKUP"
    echo -e "${BLAU}Hinweis:${OHNE} Vorheriger Stand wurde nach $ALT_BACKUP verschoben."
}

if [ -n "$SCRIPT_QUELLE" ] && [ -f "$SCRIPT_QUELLE/txt2pdf" ] && [ -d "$SCRIPT_QUELLE/module" ]; then
    ZIEL_IST_QUELLE=0
    if [ -d "$ZIEL_ORDNER" ]; then
        ZIEL_REAL="$(cd "$ZIEL_ORDNER" 2>/dev/null && pwd -P || true)"
        if [ "$ZIEL_REAL" = "$SCRIPT_QUELLE" ]; then
            ZIEL_IST_QUELLE=1
        fi
    fi

    if [ "$ZIEL_IST_QUELLE" -eq 0 ]; then
        echo -e "${BLAU}==>${OHNE} Kopiere Programmdateien nach $ZIEL_ORDNER..."
        ziel_ordner_beiseitelegen "$ZIEL_ORDNER"
        mkdir -p "$ZIEL_ORDNER"
        cp -a "$SCRIPT_QUELLE"/. "$ZIEL_ORDNER"/
    fi
else
    if ! command -v git &>/dev/null; then
        echo -e "${ROT}Fehler:${OHNE} git wird für die Installation aus dem Netz benötigt."
        exit 1
    fi
    if [ -d "$ZIEL_ORDNER/.git" ]; then
        REMOTE_URL="$(git -C "$ZIEL_ORDNER" remote get-url origin 2>/dev/null || true)"
        case "$REMOTE_URL" in
            https://github.com/jonathank55/txt2pdf.git|https://github.com/jonathank55/txt2pdf|git@github.com:jonathank55/txt2pdf.git)
                echo -e "${BLAU}==>${OHNE} Aktualisiere bestehenden Stand in $ZIEL_ORDNER..."
                git -C "$ZIEL_ORDNER" pull --ff-only
                ;;
            *)
                echo -e "${ROT}Fehler:${OHNE} $ZIEL_ORDNER enthält ein Git-Repository mit unbekanntem Ursprung ($REMOTE_URL)."
                exit 1
                ;;
        esac
    else
        ziel_ordner_beiseitelegen "$ZIEL_ORDNER"
        echo -e "${BLAU}==>${OHNE} Klone Repository nach $ZIEL_ORDNER..."
        git clone "$REPO_URL" "$ZIEL_ORDNER"
    fi
fi

chmod +x "$ZIEL_ORDNER/txt2pdf"

# 4. Verknüpfung im Suchpfad anlegen (Symlink auf Hauptskript, damit module/ & Schriftarten/ gefunden werden)
ZIEL_BIN="$BIN_ORDNER/txt2pdf"
ln -sf "$ZIEL_ORDNER/txt2pdf" "$ZIEL_BIN"

# 5. Sämtliche benötigten Schriftarten prüfen und bei Bedarf automatisch nachladen
echo -e "${BLAU}==>${OHNE} Prüfe benötigte Schriftarten in $ZIEL_ORDNER/Schriftarten..."
python3 "$ZIEL_ORDNER/txt2pdf" --schriften-laden

# 6. PATH-Hinweis falls ~/.local/bin fehlt
if [[ ":$PATH:" != *":$BIN_ORDNER:"* ]]; then
    echo -e "${BLAU}Hinweis:${OHNE} $BIN_ORDNER ist aktuell nicht im PATH. Bitte z. B. in ~/.bashrc oder ~/.zshrc ergänzen:"
    echo "  export PATH=\"$BIN_ORDNER:\$PATH\""
fi

if [ -n "$ALT_BACKUP" ]; then
    echo -e "${BLAU}Hinweis:${OHNE} Der vorherige Stand liegt gesichert unter $ALT_BACKUP und kann bei Bedarf entfernt werden."
fi

echo -e "${GRUEN}==>${OHNE} txt2pdf wurde erfolgreich eingerichtet ($ZIEL_BIN -> $ZIEL_ORDNER/txt2pdf)."
echo -e "${GRUEN}==>${OHNE} Hilfe anzeigen: txt2pdf -h"
