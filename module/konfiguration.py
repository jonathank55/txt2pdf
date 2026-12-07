# -*- coding: utf-8 -*-
"""Zentrale Pfade, Formatprofile, Randvorgaben und Benutzereinstellungen."""

from dataclasses import dataclass
import json
import os
import sys
from typing import Dict, Optional, Tuple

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
    "justification-limits: (spacing: (min: 90%, max: 110%), tracking: (min: -0.025em, max: 0.07em))"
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
    standard_autor: Optional[str]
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
        standard_autor=None,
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
        standard_autor=None,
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
        standard_autor="Jonathan Klatchko",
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


def format_namen_normalisieren(roh: Optional[str]) -> Optional[str]:
    """Normalisiert einen Formatnamen oder ein Format-Flag (-BR, -ATK, -APA) auf den Schlüssel."""
    if not roh:
        return None
    sauber = roh.strip().lstrip("-").lower()
    return sauber if sauber in FORMAT_PROFILE else None


def format_profil_holen(format_name: Optional[str] = None) -> FormatProfil:
    """Gibt das FormatProfil für einen Formatnamen oder das gespeicherte Standardformat zurück."""
    schluessel = format_namen_normalisieren(format_name) if format_name else standard_format_laden()
    if not schluessel or schluessel not in FORMAT_PROFILE:
        raise ValueError(f"Unbekanntes Format: {format_name}")
    return FORMAT_PROFILE[schluessel]


def standard_format_laden() -> str:
    """Lädt das gespeicherte Standardformat aus dem Konfigurationsordner."""
    if os.path.isfile(EINSTELLUNGEN_DATEI):
        try:
            with open(EINSTELLUNGEN_DATEI, "r", encoding="utf-8") as f:
                daten = json.load(f)
            if isinstance(daten, dict):
                gespeichert = format_namen_normalisieren(str(daten.get("standard_format") or ""))
                if gespeichert:
                    return gespeichert
        except Exception:
            pass
    return STANDARD_FORMAT


def standard_format_speichern(format_name: str) -> str:
    """Speichert das Standardformat dauerhaft im Konfigurationsordner."""
    schluessel = format_namen_normalisieren(format_name)
    if not schluessel:
        erlaubt = ", ".join(p.flag for p in FORMAT_PROFILE.values())
        raise ValueError(f"Ungültiges Format '{format_name}'. Erlaubt: {erlaubt}.")

    daten: Dict[str, object] = {}
    if os.path.isfile(EINSTELLUNGEN_DATEI):
        try:
            with open(EINSTELLUNGEN_DATEI, "r", encoding="utf-8") as f:
                alt = json.load(f)
                if isinstance(alt, dict):
                    daten = alt
        except Exception:
            pass

    daten["standard_format"] = schluessel
    os.makedirs(os.path.dirname(EINSTELLUNGEN_DATEI), exist_ok=True)
    temp_datei = f"{EINSTELLUNGEN_DATEI}.tmp"
    with open(temp_datei, "w", encoding="utf-8") as f:
        json.dump(daten, f, ensure_ascii=False, indent=2)
    os.replace(temp_datei, EINSTELLUNGEN_DATEI)
    return schluessel
