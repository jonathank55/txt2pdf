# -*- coding: utf-8 -*-
"""Zentrale Pfade, Formatprofile, Randvorgaben und Benutzereinstellungen."""

from dataclasses import dataclass
import json
import os
import re
import sys
import tempfile
from typing import Any, Dict, Optional, Tuple

# Ermittelt den echten Programmordner unabhängig von Symlinks und Arbeitsverzeichnis.
PROGRAMM_ORDNER = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
SCHRIFTARTEN_ORDNER = os.path.join(PROGRAMM_ORDNER, "Schriftarten")
PAKETE_ORDNER = os.path.join(PROGRAMM_ORDNER, "pakete")


def cache_ordner_ermitteln() -> str:
    """Gibt das plattformgerechte Cache-Verzeichnis für txt2pdf zurück."""
    if sys.platform == "win32":
        basis = os.environ.get("LOCALAPPDATA") or os.path.expanduser("~")
        return os.path.join(basis, "txt2pdf", "Cache")
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Caches/txt2pdf")
    xdg_cache = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return os.path.join(xdg_cache, "txt2pdf")


def konfig_ordner_ermitteln() -> str:
    """Gibt das plattformgerechte Konfigurationsverzeichnis für txt2pdf zurück."""
    if sys.platform == "win32":
        basis = os.environ.get("APPDATA") or os.path.expanduser("~")
        return os.path.join(basis, "txt2pdf")
    xdg_konfig = os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(xdg_konfig, "txt2pdf")


CACHE_ORDNER = cache_ordner_ermitteln()
ZITATE_CACHE_DATEI = os.path.join(CACHE_ORDNER, "zitate_zwischenspeicher.json")
KONFIG_ORDNER = konfig_ordner_ermitteln()
EINSTELLUNGEN_DATEI = os.path.join(KONFIG_ORDNER, "einstellungen.json")

BILD_ENDUNGEN: Tuple[str, ...] = (
    ".png", ".jpg", ".jpeg", ".webp", ".pdf", ".gif", ".svg", ".tiff", ".tif"
)
TEXT_ENDUNGEN: Tuple[str, ...] = (".txt", ".md")

STANDARD_FORMAT = "br"
TYPST_BLOCKSATZ_LIMITS = (
    "justification-limits: (spacing: (min: 85%, max: 130%), tracking: (min: -0.01em, max: 0.02em))"
)
TYPST_SILBEN_KOSTEN_BLOCKSATZ = "200%"
TYPST_SILBEN_KOSTEN_FLATTERSATZ = "600%"


def typst_umbruch_parameter(blocksatz: bool, silbentrennung: bool) -> Tuple[str, str]:
    """Liefert (costs_direktive, linebreaks_modus) passend für Blocksatz oder Flattersatz."""
    if silbentrennung:
        silben_kosten = TYPST_SILBEN_KOSTEN_BLOCKSATZ if blocksatz else TYPST_SILBEN_KOSTEN_FLATTERSATZ
        kosten = f"(hyphenation: {silben_kosten}, orphan: 150%, widow: 150%)"
    else:
        kosten = "(orphan: 150%, widow: 150%)"
    umbruch = "optimized" if (blocksatz or silbentrennung) else "simple"
    return kosten, umbruch

RAND_VORGABEN: Dict[str, Tuple[str, str]] = {
    "k": ("10mm", "12mm"),
    "m": ("16mm", "18mm"),
    "g": ("22mm", "24mm"),
    "r": ("34mm", "36mm"),
}


@dataclass(frozen=True)
class FormatProfil:
    """Zentrale, deklarative Beschreibung aller Eigenschaften eines Layoutformats.

    Änderungen oder neue Formate erfordern nur eine Anpassung dieser Datensätze.
    """

    schluessel: str
    flag: str
    anzeigename: str
    beschreibung: str
    # Seitenlayout
    papier: str
    spalten: int
    spaltensteg: str
    rand_x: str
    rand_y: str
    # Typografie
    standardschrift: str
    schriftgroesse_pt: float
    zeilenabstand: str
    blocksatz: bool
    silbentrennung: bool
    erstzeilen_einzug: str
    einzug_bei_eingeruecktem_absatz: bool
    linkfarbe: str
    standardsprache: str
    # Kopfbereich & Titel
    kopf_typ: str
    titelgroesse_offset_pt: float
    bildunterschrift_abzug_pt: float
    # Großinitial (Drop Cap)
    initial_aktiv: bool
    initial_hoehe: int
    initial_gewicht: str
    initial_schrift: Optional[str]
    # Überschriften & Absätze
    ueberschrift_zentriert: bool
    ueberschrift_mit_koerperschrift: bool
    ueberschrift_abstand_oben: str
    ueberschrift_abstand_oben_direkt: str
    ueberschrift_abstand_oben_anfang: str
    ueberschrift_abstand_unten: str
    ueberschrift_abstand_unten_direkt: str
    gruppierte_zeilen_kursiv: bool
    leerzeilen_abstand_aktiv: bool
    # Literaturverzeichnis
    bib_titelgroesse_offset_pt: float
    bib_haengender_einzug: str
    bib_eigene_seite: bool
    bib_zentriert: bool
    bib_abstand_oben: str
    bib_abstand_unten: str
    bib_vorabstand: str


FORMAT_PROFILE: Dict[str, FormatProfil] = {
    "br": FormatProfil(
        schluessel="br",
        flag="-BR",
        anzeigename="BR",
        beschreibung="Zweispaltiger Bericht",
        papier="a4",
        spalten=2,
        spaltensteg="6.0mm",
        rand_x="22mm",
        rand_y="24mm",
        standardschrift="pt serif",
        schriftgroesse_pt=12.0,
        zeilenabstand="0.55em",
        blocksatz=True,
        silbentrennung=True,
        erstzeilen_einzug="0pt",
        einzug_bei_eingeruecktem_absatz=True,
        linkfarbe="#0b57d0",
        standardsprache="de",
        kopf_typ="bericht_links",
        titelgroesse_offset_pt=6.0,
        bildunterschrift_abzug_pt=1.5,
        initial_aktiv=False,
        initial_hoehe=4,
        initial_gewicht="bold",
        initial_schrift=None,
        ueberschrift_zentriert=False,
        ueberschrift_mit_koerperschrift=False,
        ueberschrift_abstand_oben="2.0em",
        ueberschrift_abstand_oben_direkt="1.6em",
        ueberschrift_abstand_oben_anfang="0.55em",
        ueberschrift_abstand_unten="1.0em",
        ueberschrift_abstand_unten_direkt="0.55em",
        gruppierte_zeilen_kursiv=True,
        leerzeilen_abstand_aktiv=True,
        bib_titelgroesse_offset_pt=4.0,
        bib_haengender_einzug="6mm",
        bib_eigene_seite=False,
        bib_zentriert=False,
        bib_abstand_oben="2.0em",
        bib_abstand_unten="1.0em",
        bib_vorabstand="#v(1.0em)\n",
    ),
    "atk": FormatProfil(
        schluessel="atk",
        flag="-ATK",
        anzeigename="ATK",
        beschreibung="Dreispaltiger Artikel",
        papier="a4",
        spalten=3,
        spaltensteg="5.5mm",
        rand_x="16mm",
        rand_y="18mm",
        standardschrift="faustina",
        schriftgroesse_pt=9.0,
        zeilenabstand="0.55em",
        blocksatz=True,
        silbentrennung=True,
        erstzeilen_einzug="0pt",
        einzug_bei_eingeruecktem_absatz=True,
        linkfarbe="#0b57d0",
        standardsprache="de",
        kopf_typ="artikel_zentriert",
        titelgroesse_offset_pt=18.0,
        bildunterschrift_abzug_pt=1.5,
        initial_aktiv=True,
        initial_hoehe=3,
        initial_gewicht="regular",
        initial_schrift="libre baskerville",
        ueberschrift_zentriert=True,
        ueberschrift_mit_koerperschrift=True,
        ueberschrift_abstand_oben="2.8em",
        ueberschrift_abstand_oben_direkt="2.8em",
        ueberschrift_abstand_oben_anfang="0.55em",
        ueberschrift_abstand_unten="2.8em",
        ueberschrift_abstand_unten_direkt="0.55em",
        gruppierte_zeilen_kursiv=True,
        leerzeilen_abstand_aktiv=True,
        bib_titelgroesse_offset_pt=4.0,
        bib_haengender_einzug="6mm",
        bib_eigene_seite=False,
        bib_zentriert=True,
        bib_abstand_oben="2.8em",
        bib_abstand_unten="2.8em",
        bib_vorabstand="",
    ),
    "apa": FormatProfil(
        schluessel="apa",
        flag="-APA",
        anzeigename="APA",
        beschreibung="APA-Bericht",
        papier="us-letter",
        spalten=1,
        spaltensteg="0mm",
        rand_x="25.4mm",
        rand_y="25.4mm",
        standardschrift="tinos",
        schriftgroesse_pt=12.0,
        zeilenabstand="1.15em",
        blocksatz=False,
        silbentrennung=False,
        erstzeilen_einzug="12.7mm",
        einzug_bei_eingeruecktem_absatz=False,
        linkfarbe="#000000",
        standardsprache="en",
        kopf_typ="apa_titelseite",
        titelgroesse_offset_pt=0.0,
        bildunterschrift_abzug_pt=2.0,
        initial_aktiv=False,
        initial_hoehe=4,
        initial_gewicht="bold",
        initial_schrift=None,
        ueberschrift_zentriert=False,
        ueberschrift_mit_koerperschrift=True,
        ueberschrift_abstand_oben="1.2em",
        ueberschrift_abstand_oben_direkt="1.2em",
        ueberschrift_abstand_oben_anfang="1.15em",
        ueberschrift_abstand_unten="1.15em",
        ueberschrift_abstand_unten_direkt="1.15em",
        gruppierte_zeilen_kursiv=False,
        leerzeilen_abstand_aktiv=False,
        bib_titelgroesse_offset_pt=0.0,
        bib_haengender_einzug="12.7mm",
        bib_eigene_seite=True,
        bib_zentriert=True,
        bib_abstand_oben="1.2em",
        bib_abstand_unten="1.2em",
        bib_vorabstand="#v(1.0em)\n",
    ),
}

BIBLIOGRAFIE_WOERTER_MUSTER = (
    r"Literaturverzeichnis|Quellenverzeichnis|Works Cited|Bibliography|"
    r"Literatur|Quellen|References|Sources|Library|Verzeichnis|Referencias|"
    r"Bibliografía|Fuentes"
)


RESERVIERTE_FORMAT_NAMEN = {
    "br", "atk", "apa",
    "br1", "br2", "br3", "atk1", "atk2", "atk3",
    "bericht1", "bericht2", "bericht3", "artikel1", "artikel2", "artikel3",
    "s", "g", "t", "a", "d", "o", "f", "b", "l", "h",
    "rk", "rm", "rg", "rr",
    "help", "schriftarten-anzeigen", "schriften-laden",
    "format-speichern", "standardformat-setzen",
}


def _einstellungen_lesen() -> Dict[str, Any]:
    """Liest die JSON-Einstellungsdatei sicher ein."""
    if os.path.isfile(EINSTELLUNGEN_DATEI):
        try:
            with open(EINSTELLUNGEN_DATEI, "r", encoding="utf-8") as f:
                daten = json.load(f)
            if isinstance(daten, dict):
                return daten
        except Exception:
            pass
    return {}


def atomar_text_schreiben(zielpfad: str, inhalt: str) -> None:
    """Schreibt Text über eine eindeutige temporäre Datei atomar an den Zielpfad."""
    verzeichnis = os.path.dirname(zielpfad) or "."
    os.makedirs(verzeichnis, exist_ok=True)
    dateiname = os.path.basename(zielpfad)
    fd, temp_datei = tempfile.mkstemp(prefix=f".{dateiname}.", suffix=".tmp", dir=verzeichnis)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(inhalt)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_datei, zielpfad)
    except Exception:
        try:
            os.remove(temp_datei)
        except OSError:
            pass
        raise


def atomar_bytes_schreiben(zielpfad: str, daten: bytes) -> None:
    """Schreibt Binärdaten über eine eindeutige temporäre Datei atomar an den Zielpfad."""
    verzeichnis = os.path.dirname(zielpfad) or "."
    os.makedirs(verzeichnis, exist_ok=True)
    dateiname = os.path.basename(zielpfad)
    fd, temp_datei = tempfile.mkstemp(prefix=f".{dateiname}.", suffix=".tmp", dir=verzeichnis)
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(daten)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_datei, zielpfad)
    except Exception:
        try:
            os.remove(temp_datei)
        except OSError:
            pass
        raise


def _einstellungen_schreiben(daten: Dict[str, Any]) -> None:
    """Schreibt die JSON-Einstellungsdatei atomar."""
    atomar_text_schreiben(EINSTELLUNGEN_DATEI, json.dumps(daten, ensure_ascii=False, indent=2))


def benutzer_format_namen_pruefen(roh: str) -> str:
    """Prüft und normiert den Namen eines benutzerdefinierten Formats."""
    treffer = re.fullmatch(r"-?([A-Za-z0-9][A-Za-z0-9_-]{0,31})", (roh or "").strip())
    if not treffer:
        raise ValueError(
            f"Ungültiger Formatname '{roh}'. Erlaubt sind Buchstaben, Ziffern, '-' und '_' (z. B. -meinprofil)."
        )
    schluessel = treffer.group(1).lower()
    if schluessel in RESERVIERTE_FORMAT_NAMEN:
        raise ValueError(
            f"Der Formatname '-{schluessel}' ist reserviert. Bitte einen eigenen Namen wählen."
        )
    return schluessel


def benutzer_formate_laden() -> Dict[str, Dict[str, Any]]:
    """Lädt alle gespeicherten benutzerdefinierten Formate aus den Einstellungen."""
    daten = _einstellungen_lesen()
    roh_formate = daten.get("benutzer_formate")
    if not isinstance(roh_formate, dict):
        return {}
    gueltig: Dict[str, Dict[str, Any]] = {}
    for name, eintrag in roh_formate.items():
        if not isinstance(name, str) or not isinstance(eintrag, dict):
            continue
        schluessel = name.strip().lstrip("-").lower()
        basis = str(eintrag.get("basis_format") or "").strip().lower()
        if schluessel and schluessel not in RESERVIERTE_FORMAT_NAMEN and basis in FORMAT_PROFILE:
            gueltig[schluessel] = dict(eintrag)
    return gueltig


def benutzer_format_speichern(name: str, einstellungen: Dict[str, Any]) -> Tuple[str, Dict[str, Any]]:
    """Speichert ein benutzerdefiniertes Format dauerhaft in den Einstellungen."""
    schluessel = benutzer_format_namen_pruefen(name)
    basis = str(einstellungen.get("basis_format") or STANDARD_FORMAT).strip().lower()
    if basis not in FORMAT_PROFILE:
        raise ValueError(f"Ungültiges Basisformat '{basis}'.")

    eintrag: Dict[str, Any] = {
        "basis_format": basis,
        "schrift": einstellungen.get("schrift"),
        "schriftgroesse": einstellungen.get("schriftgroesse"),
        "raender": einstellungen.get("raender"),
        "linksbuendig": einstellungen.get("linksbuendig"),
        "silbentrennung": einstellungen.get("silbentrennung"),
        "literatur_aus": bool(einstellungen.get("literatur_aus", False)),
    }

    daten = _einstellungen_lesen()
    benutzer_map = daten.get("benutzer_formate")
    if not isinstance(benutzer_map, dict):
        benutzer_map = {}
    benutzer_map[schluessel] = eintrag
    daten["benutzer_formate"] = benutzer_map
    _einstellungen_schreiben(daten)
    return schluessel, eintrag


def format_namen_normalisieren(roh: Optional[str]) -> Optional[str]:
    """Normalisiert einen Formatnamen oder ein Format-Flag (-BR, -ATK, -APA oder Benutzerformat)."""
    if not roh:
        return None
    sauber_roh = roh.strip()
    if not re.fullmatch(r"-?[A-Za-z0-9][A-Za-z0-9_-]{0,31}", sauber_roh):
        return None
    sauber = sauber_roh.lstrip("-").lower()
    if sauber in FORMAT_PROFILE:
        return sauber
    if sauber in benutzer_formate_laden():
        return sauber
    return None


def format_konfiguration_aufloesen(format_name: Optional[str] = None) -> Tuple[FormatProfil, Dict[str, Any], str]:
    """Löst ein Format (eingebaut, benutzerdefiniert oder Standard) in (Basisprofil, Zusatzoptionen, Name) auf."""
    schluessel = format_namen_normalisieren(format_name) if format_name else standard_format_laden()
    if not schluessel:
        raise ValueError(f"Unbekanntes Format: {format_name}")
    if schluessel in FORMAT_PROFILE:
        return FORMAT_PROFILE[schluessel], {}, schluessel
    benutzer = benutzer_formate_laden()
    if schluessel in benutzer:
        eintrag = benutzer[schluessel]
        basis = str(eintrag["basis_format"])
        return FORMAT_PROFILE[basis], eintrag, schluessel
    raise ValueError(f"Unbekanntes Format: {format_name}")


def format_profil_holen(format_name: Optional[str] = None) -> FormatProfil:
    """Gibt das Basis-FormatProfil für einen Formatnamen oder das gespeicherte Standardformat zurück."""
    profil, _, _ = format_konfiguration_aufloesen(format_name)
    return profil


def standard_format_laden() -> str:
    """Lädt das gespeicherte Standardformat aus dem Konfigurationsordner."""
    daten = _einstellungen_lesen()
    roh = str(daten.get("standard_format") or "").strip().lstrip("-").lower()
    if roh in FORMAT_PROFILE or roh in benutzer_formate_laden():
        return roh
    return STANDARD_FORMAT


def standard_format_speichern(format_name: str) -> str:
    """Speichert das Standardformat (eingebaut oder benutzerdefiniert) dauerhaft."""
    schluessel = format_namen_normalisieren(format_name)
    if not schluessel:
        erlaubt = ", ".join(p.flag for p in FORMAT_PROFILE.values())
        raise ValueError(
            f"Unbekanntes Format '{format_name}'. Erlaubt: {erlaubt} oder ein gespeichertes Benutzerformat."
        )
    daten = _einstellungen_lesen()
    daten["standard_format"] = schluessel
    _einstellungen_schreiben(daten)
    return schluessel
