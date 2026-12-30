# -*- coding: utf-8 -*-
"""Befehlszeilen-Schnittstelle, Hilfemenü und Steuerungsablauf."""

from dataclasses import dataclass, field
import glob
import os
import sys
from typing import Any, Dict, List, Optional

from .ausgabe import drucke_erfolg, drucke_fehler, drucke_hinweis
from .dokument_bauer import dokument_typst_erzeugen
from .konfiguration import (
    FORMAT_PROFILE,
    TEXT_ENDUNGEN,
    benutzer_format_namen_pruefen,
    benutzer_format_speichern,
    format_konfiguration_aufloesen,
    format_namen_normalisieren,
    standard_format_laden,
    standard_format_speichern,
)
from .schriftarten import (
    ist_bekannte_mehrwort_schrift,
    schriftarten_uebersicht,
    schriften_herunterladen,
    schriften_sicherstellen,
)
from .typst_ausfuehrung import typst_kompilieren


HILFE_TEXT = """Verwendung: txt2pdf <OPTIONEN> <DATEI>

Wandelt Text- und Markdown-Dateien
über Typst in schöne PDFs um.

Formate:
  -BR    Zweispaltiger Bericht
  -ATK   Dreispaltiger Artikel
  -APA   APA-Bericht

Schriftart und Textgröße:
  -s <SCHRIFTART>
  -g {6-12}

Dokumentdaten & Extras:
  -t <TITEL>
  -a <AUTOR>
  -d <DATUM>
  -o <AUSGABEPFAD>
  --schriftarten-anzeigen
  --schriften-laden
  --format-speichern <-NAME>
  --standardformat-setzen <-NAME>

Sonstige Anpassungen:
  -F    Flattersatz erzwingen
  -B    Blocksatz erzwingen
  -S    Silbentrennung erzwingen
  -L    Literaturverzeichnis ausschalten
  -rK   Kleine Ränder
  -rM   Mittlere Ränder
  -rG   Große Ränder
  -rR   Riesige Ränder

Voraussetzungen des Eingabeformats:
  Nur .txt oder .md (UTF-8). Kopfdaten
  optional am Anfang oder im Dateinamen.
  Überschriften als einzelner kurzer
  Satz. Bilder als Pfad in eigener Zeile
  (Text danach als Bildunterschrift).
  URLs, DOIs, ISBNs und Quellenangaben
  werden zu APA-7-Nachweisen aufgelöst.
  Wildcards wie *.txt werden erkannt.
  Mehrere Treffer werden nacheinander
  umgewandelt."""


FORMAT_SCHALTER: Dict[str, str] = {
    "-br": "br",
    "-atk": "atk",
    "-apa": "apa",
}

RAND_SCHALTER: Dict[str, str] = {
    "-rK": "k",
    "-rM": "m",
    "-rG": "g",
    "-rR": "r",
}

EINZEL_SCHALTER = {
    "-h",
    "--help",
    "-F",
    "-B",
    "-S",
    "-L",
    "--schriftarten-anzeigen",
    "--schriften-laden",
}

WERT_OPTIONEN = {
    "-s",
    "-g",
    "-t",
    "-a",
    "-d",
    "-o",
    "--format-speichern",
    "--standardformat-setzen",
}

EINZELWERT_OPTIONEN = {"-g", "-o", "--format-speichern", "--standardformat-setzen"}


class BefehlszeilenFehler(Exception):
    """Wird bei ungültigen Optionen oder widersprüchlichen Argumenten ausgelöst."""


@dataclass
class Optionen:
    """Strukturierte Darstellung aller ausgewerteten Befehlszeilen-Optionen."""

    hilfe: bool = False
    format_name: Optional[str] = None
    schrift: Optional[str] = None
    groesse: Optional[float] = None
    titel: Optional[str] = None
    autor: Optional[str] = None
    datum: Optional[str] = None
    ausgabe: Optional[str] = None
    schriftarten_anzeigen: bool = False
    schriften_laden: bool = False
    format_speichern: Optional[str] = None
    standardformat_setzen: Optional[str] = None
    linksbuendig: Optional[bool] = None
    silbentrennung: Optional[bool] = None
    literatur_aus: Optional[bool] = None
    raender: Optional[str] = None
    eingabedatei: Optional[str] = None
    eingabedateien: List[str] = field(default_factory=list)


def _ist_bekanntes_schalter_token(token: str) -> bool:
    if (
        token.lower() in FORMAT_SCHALTER
        or token in RAND_SCHALTER
        or token in EINZEL_SCHALTER
        or token in WERT_OPTIONEN
        or token.startswith(("--format-speichern=", "--standardformat-setzen="))
    ):
        return True
    if token.startswith("-") and not token.startswith("--"):
        return format_namen_normalisieren(token) is not None
    return False


def schriftgroesse_pruefen(wert: str) -> float:
    """Prüft, ob die Textgröße im erlaubten Bereich von 6 bis 12 pt liegt."""
    sauber = wert.strip().lower().replace(",", ".")
    if sauber.endswith("pt"):
        sauber = sauber[:-2].strip()
    try:
        groesse = float(sauber)
    except ValueError as err:
        raise BefehlszeilenFehler(
            f"Ungültige Textgröße '{wert}'. Erlaubt sind Werte zwischen 6 und 12."
        ) from err
    if not (6.0 <= groesse <= 12.0):
        raise BefehlszeilenFehler(
            f"Textgröße '{wert}' liegt außerhalb des erlaubten Bereichs (6 bis 12)."
        )
    return groesse


def _wert_tokens_lesen(
    option: str,
    roh_args: List[str],
    start_idx: int,
) -> tuple[str, int]:
    """Liest den Wert einer Option (einzelnes Token oder unquotierte Wortfolge)."""
    if start_idx >= len(roh_args):
        raise BefehlszeilenFehler(f"Für Option '{option}' fehlt ein Wert.")

    if option in EINZELWERT_OPTIONEN:
        wert = roh_args[start_idx]
        if option == "-o" and wert.startswith("-"):
            raise BefehlszeilenFehler("Für Option '-o' fehlt ein Ausgabepfad.")
        return wert, start_idx + 1

    teile: List[str] = []
    idx = start_idx
    while idx < len(roh_args):
        token = roh_args[idx]
        if _ist_bekanntes_schalter_token(token):
            break
        if token.startswith("--") or (token.startswith("-") and len(token) >= 2 and token[1].isalpha()):
            break
        if teile and (os.path.exists(token) or token.lower().endswith(TEXT_ENDUNGEN)):
            break
        if teile:
            rest = " ".join(roh_args[idx:])
            if os.path.exists(rest) and rest.lower().endswith(TEXT_ENDUNGEN):
                break
        teile.append(token)
        idx += 1
        if option == "-s":
            zusammen = " ".join(teile)
            if ist_bekannte_mehrwort_schrift(zusammen):
                if idx < len(roh_args) and ist_bekannte_mehrwort_schrift(f"{zusammen} {roh_args[idx]}"):
                    continue
                break

    if not teile:
        raise BefehlszeilenFehler(f"Für Option '{option}' fehlt ein Wert.")
    return " ".join(teile), idx


def _benutzerformat_speichern_namen_pruefen(wert: str) -> str:
    try:
        return benutzer_format_namen_pruefen(wert)
    except ValueError as err:
        raise BefehlszeilenFehler(str(err)) from err


def _format_auswahl_setzen(opt: Optionen, schluessel: str, roh_flag: str) -> None:
    if opt.format_name and opt.format_name != schluessel:
        raise BefehlszeilenFehler(
            f"Es darf nur ein Format angegeben werden ('-{opt.format_name.upper()}' und '{roh_flag}')."
        )
    opt.format_name = schluessel


def argumente_parsen(roh_args: List[str]) -> Optionen:
    """Parst und validiert alle erlaubten Befehlszeilen-Optionen deterministisch."""
    opt = Optionen()
    positions_tokens: List[str] = []
    standard_gesetzt_roh: Optional[str] = None
    i = 0

    while i < len(roh_args):
        arg = roh_args[i]

        if arg in ("-h", "--help"):
            opt.hilfe = True
            i += 1
            continue

        if arg.lower() in FORMAT_SCHALTER:
            _format_auswahl_setzen(opt, FORMAT_SCHALTER[arg.lower()], arg)
            i += 1
            continue

        if arg in RAND_SCHALTER:
            rand_schluessel = RAND_SCHALTER[arg]
            if opt.raender and opt.raender != rand_schluessel:
                raise BefehlszeilenFehler(
                    f"Es darf nur eine Randvorgabe angegeben werden ('-r{opt.raender.upper()}' und '{arg}')."
                )
            opt.raender = rand_schluessel
            i += 1
            continue

        if arg == "-F":
            if opt.linksbuendig is False:
                raise BefehlszeilenFehler("Flattersatz (-F) und Blocksatz (-B) schließen sich aus.")
            opt.linksbuendig = True
            i += 1
            continue

        if arg == "-B":
            if opt.linksbuendig is True:
                raise BefehlszeilenFehler("Flattersatz (-F) und Blocksatz (-B) schließen sich aus.")
            opt.linksbuendig = False
            i += 1
            continue

        if arg == "-S":
            opt.silbentrennung = True
            i += 1
            continue

        if arg == "-L":
            opt.literatur_aus = True
            i += 1
            continue

        if arg == "--schriftarten-anzeigen":
            opt.schriftarten_anzeigen = True
            i += 1
            continue

        if arg == "--schriften-laden":
            opt.schriften_laden = True
            i += 1
            continue

        if arg.startswith("--format-speichern="):
            wert = arg.split("=", 1)[1].strip()
            if not wert:
                raise BefehlszeilenFehler("Für '--format-speichern' fehlt der Formatname.")
            opt.format_speichern = _benutzerformat_speichern_namen_pruefen(wert)
            i += 1
            continue

        if arg.startswith("--standardformat-setzen="):
            wert = arg.split("=", 1)[1].strip()
            if not wert:
                raise BefehlszeilenFehler("Für '--standardformat-setzen' fehlt der Formatname.")
            standard_gesetzt_roh = wert
            i += 1
            continue

        if arg in WERT_OPTIONEN:
            wert, naechster_idx = _wert_tokens_lesen(arg, roh_args, i + 1)
            if arg == "-s":
                opt.schrift = wert
            elif arg == "-g":
                opt.groesse = schriftgroesse_pruefen(wert)
            elif arg == "-t":
                opt.titel = wert
            elif arg == "-a":
                opt.autor = wert
            elif arg == "-d":
                opt.datum = wert
            elif arg == "-o":
                opt.ausgabe = wert
            elif arg == "--format-speichern":
                opt.format_speichern = _benutzerformat_speichern_namen_pruefen(wert)
            elif arg == "--standardformat-setzen":
                standard_gesetzt_roh = wert
            i = naechster_idx
            continue

        if arg.startswith("-") and not arg.startswith("--"):
            benutzer_fmt = format_namen_normalisieren(arg)
            if benutzer_fmt:
                _format_auswahl_setzen(opt, benutzer_fmt, arg)
                i += 1
                continue

        if arg.startswith("-"):
            raise BefehlszeilenFehler(f"Unbekannte Option: {arg}")

        positions_tokens.append(arg)
        i += 1

    if standard_gesetzt_roh is not None:
        norm_std = format_namen_normalisieren(standard_gesetzt_roh)
        if not norm_std and opt.format_speichern:
            bereinigt_std = standard_gesetzt_roh.strip().lstrip("-").lower()
            if bereinigt_std == opt.format_speichern:
                norm_std = opt.format_speichern
        if not norm_std:
            erlaubt = ", ".join(p.flag for p in FORMAT_PROFILE.values())
            raise BefehlszeilenFehler(
                f"Unbekanntes Format '{standard_gesetzt_roh}'. Erlaubt: {erlaubt} oder ein gespeichertes Benutzerformat."
            )
        opt.standardformat_setzen = norm_std

    if len(positions_tokens) == 1:
        opt.eingabedatei = positions_tokens[0]
        opt.eingabedateien = [positions_tokens[0]]
    elif len(positions_tokens) > 1:
        kandidat = " ".join(positions_tokens)

        def _wirkt_wie_datei(token: str) -> bool:
            return (
                os.path.exists(token)
                or token.lower().endswith(TEXT_ENDUNGEN)
                or any(z in token for z in "*?[")
            )

        if os.path.exists(kandidat):
            opt.eingabedatei = kandidat
            opt.eingabedateien = [kandidat]
        elif (
            all(_wirkt_wie_datei(t) for t in positions_tokens)
            and any(t.lower().endswith(TEXT_ENDUNGEN) or any(z in t for z in "*?[") for t in positions_tokens)
        ):
            opt.eingabedateien = list(positions_tokens)
        elif not any(t.lower().endswith(TEXT_ENDUNGEN) for t in positions_tokens[:-1]):
            opt.eingabedatei = kandidat
            opt.eingabedateien = [kandidat]
        else:
            raise BefehlszeilenFehler("Es wurde keine gültige Eingabedatei angegeben.")

    return opt


def _format_speicherung_vorbereiten(opt: Optionen) -> tuple[str, str]:
    """Stellt die effektiven Layout-Optionen zusammen und speichert das Benutzerformat."""
    ziel_basis_name = opt.format_name or standard_format_laden()
    basis_profil, basis_vorgaben, _ = format_konfiguration_aufloesen(ziel_basis_name)

    zu_speichern: Dict[str, Any] = {
        "basis_format": basis_profil.schluessel,
        "schrift": opt.schrift if opt.schrift is not None else basis_vorgaben.get("schrift"),
        "schriftgroesse": opt.groesse if opt.groesse is not None else basis_vorgaben.get("schriftgroesse"),
        "raender": opt.raender if opt.raender is not None else basis_vorgaben.get("raender"),
        "linksbuendig": opt.linksbuendig if opt.linksbuendig is not None else basis_vorgaben.get("linksbuendig"),
        "silbentrennung": opt.silbentrennung if opt.silbentrennung is not None else basis_vorgaben.get("silbentrennung"),
        "literatur_aus": bool(opt.literatur_aus) if opt.literatur_aus is not None else bool(basis_vorgaben.get("literatur_aus", False)),
    }
    gespeichert, eintrag = benutzer_format_speichern(opt.format_speichern or "", zu_speichern)

    details: List[str] = [f"Basis: {basis_profil.flag}"]
    if eintrag.get("schrift"):
        details.append(f"Schrift: {eintrag['schrift']}")
    if eintrag.get("schriftgroesse") is not None:
        details.append(f"Größe: {float(eintrag['schriftgroesse']):g}pt")
    if eintrag.get("raender"):
        details.append(f"Ränder: -r{str(eintrag['raender']).upper()}")
    if eintrag.get("linksbuendig") is True:
        details.append("Flattersatz")
    elif eintrag.get("linksbuendig") is False:
        details.append("Blocksatz")
    if eintrag.get("silbentrennung") is True:
        details.append("Silbentrennung")
    if eintrag.get("literatur_aus"):
        details.append("ohne Literaturverzeichnis")

    return gespeichert, ", ".join(details)


def datei_umwandeln(
    eingabepfad: str,
    ausgabepfad: Optional[str] = None,
    titel: Optional[str] = None,
    autor: Optional[str] = None,
    datum: Optional[str] = None,
    schriftgroesse: Optional[float] = None,
    schrift: Optional[str] = None,
    format_vorgabe: Optional[str] = None,
    raender: Optional[str] = None,
    linksbuendig: Optional[bool] = None,
    silbentrennung: Optional[bool] = None,
    literatur_aus: Optional[bool] = None,
) -> bool:
    """Führt die vollständige Umwandlung einer Text- oder Markdown-Datei in ein PDF durch."""
    if not os.path.exists(eingabepfad):
        drucke_fehler(eingabepfad, "Die Quelldatei wurde nicht gefunden.")
        return False

    abs_eingabe = os.path.abspath(eingabepfad)
    if os.path.isdir(abs_eingabe):
        drucke_fehler(
            abs_eingabe,
            "Verzeichnisse werden nicht unterstützt. Erlaubt sind nur .txt- und .md-Dateien.",
        )
        return False

    if not abs_eingabe.lower().endswith(TEXT_ENDUNGEN):
        drucke_fehler(
            abs_eingabe,
            "Nicht unterstütztes Dateiformat. Erlaubt sind ausschließlich .txt- und .md-Dateien.",
        )
        return False

    schriften_sicherstellen(still=False)

    basisname = os.path.splitext(os.path.basename(abs_eingabe))[0]
    abs_ausgabe = (
        os.path.join(os.path.dirname(abs_eingabe), f"{basisname}.pdf")
        if ausgabepfad is None
        else os.path.abspath(ausgabepfad)
    )

    effektives_format = format_vorgabe or standard_format_laden()
    norm_fmt = format_namen_normalisieren(effektives_format)
    if not norm_fmt:
        erlaubt = ", ".join(p.flag for p in FORMAT_PROFILE.values())
        drucke_fehler(abs_eingabe, f"Unbekanntes Format '{effektives_format}'. Erlaubt: {erlaubt}.")
        return False
    profil, _, aufgeloester_name = format_konfiguration_aufloesen(norm_fmt)
    anzeige_format = (
        profil.anzeigename
        if aufgeloester_name in FORMAT_PROFILE
        else f"-{aufgeloester_name} ({profil.anzeigename})"
    )

    try:
        typst_quelltext = dokument_typst_erzeugen(
            eingabepfad=abs_eingabe,
            fmt=aufgeloester_name,
            titel=titel,
            autor=autor,
            datum=datum,
            schriftgroesse=schriftgroesse,
            schrift_arg=schrift,
            raender=raender,
            linksbuendig=linksbuendig,
            silbentrennung=silbentrennung,
            literatur_aus=literatur_aus,
        )
    except Exception as fehler:
        drucke_fehler(abs_eingabe, "Fehler beim Verarbeiten der Quelldatei.", str(fehler))
        return False

    fehler_typst = typst_kompilieren(typst_quelltext, abs_ausgabe)
    if fehler_typst is not None:
        drucke_fehler(abs_eingabe, "Typst konnte das PDF nicht erzeugen.", fehler_typst)
        return False

    drucke_erfolg(
        quelldatei=abs_eingabe,
        ausgabedatei=abs_ausgabe,
        formatname=anzeige_format,
    )
    return True


def _eingabedateien_aufloesen(eintraege: List[str]) -> tuple[List[str], bool]:
    """Löst Wildcard-Muster in Eingabepfaden auf und entfernt doppelte Einträge."""
    ergebnis: List[str] = []
    fehler_aufgetreten = False
    for eintrag in eintraege:
        if os.path.isfile(eintrag):
            aufgeloest = [eintrag]
        elif any(z in eintrag for z in "*?["):
            treffer = sorted(
                pfad
                for pfad in glob.glob(eintrag)
                if os.path.isfile(pfad) and pfad.lower().endswith(TEXT_ENDUNGEN)
            )
            if not treffer:
                drucke_fehler(eintrag, "Keine passenden .txt- oder .md-Dateien gefunden.")
                fehler_aufgetreten = True
                continue
            aufgeloest = treffer
        else:
            aufgeloest = [eintrag]
        for pfad in aufgeloest:
            if pfad not in ergebnis:
                ergebnis.append(pfad)
    return ergebnis, fehler_aufgetreten


def hauptprogramm(argv: Optional[List[str]] = None) -> int:
    """Einstiegspunkt der Befehlszeile."""
    roh_args = sys.argv[1:] if argv is None else argv

    if not roh_args:
        print(HILFE_TEXT)
        return 1

    try:
        opt = argumente_parsen(roh_args)
    except BefehlszeilenFehler as fehler:
        print(f"Fehler: {fehler}\n", file=sys.stderr)
        print(HILFE_TEXT, file=sys.stderr)
        return 2

    if opt.hilfe:
        print(HILFE_TEXT)
        return 0

    if opt.schriftarten_anzeigen:
        print(schriftarten_uebersicht())
        return 0

    if opt.schriften_laden:
        return 0 if schriften_herunterladen() else 1

    if opt.format_speichern:
        try:
            gespeichert, beschreibung = _format_speicherung_vorbereiten(opt)
        except (OSError, ValueError) as fehler:
            print(f"Fehler: {fehler}\n", file=sys.stderr)
            return 1
        drucke_hinweis(f"Format gespeichert: -{gespeichert} ({beschreibung})")
        opt.format_name = gespeichert

    if opt.standardformat_setzen:
        try:
            gespeichert_std = standard_format_speichern(opt.standardformat_setzen)
            profil, _, _ = format_konfiguration_aufloesen(gespeichert_std)
        except (OSError, ValueError) as fehler:
            print(f"Fehler: {fehler}\n", file=sys.stderr)
            return 1
        std_anzeige = (
            f"{profil.flag} ({profil.beschreibung})"
            if gespeichert_std in FORMAT_PROFILE
            else f"-{gespeichert_std} (Basis: {profil.flag})"
        )
        drucke_hinweis(f"Standardformat gesetzt: {std_anzeige}")

    if (opt.format_speichern or opt.standardformat_setzen) and not opt.eingabedateien:
        return 0

    if not opt.eingabedateien:
        print(HILFE_TEXT)
        return 1

    dateien, aufloesungsfehler = _eingabedateien_aufloesen(opt.eingabedateien)
    if opt.ausgabe and len(dateien) > 1:
        print(
            "Fehler: Bei mehreren Eingabedateien darf keine einzelne Ausgabedatei (-o) angegeben werden.\n",
            file=sys.stderr,
        )
        return 2

    alle_erfolgreich = not aufloesungsfehler
    for eingabepfad in dateien:
        erfolg = datei_umwandeln(
            eingabepfad=eingabepfad,
            ausgabepfad=opt.ausgabe,
            titel=opt.titel,
            autor=opt.autor,
            datum=opt.datum,
            schriftgroesse=opt.groesse,
            schrift=opt.schrift,
            format_vorgabe=opt.format_name,
            raender=opt.raender,
            linksbuendig=opt.linksbuendig,
            silbentrennung=opt.silbentrennung,
            literatur_aus=opt.literatur_aus,
        )
        if not erfolg:
            alle_erfolgreich = False
    return 0 if alle_erfolgreich else 1
