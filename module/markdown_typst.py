# -*- coding: utf-8 -*-
"""Konvertierung von Text-, Markdown-, Tabellen-, Bild- und Listenblöcken in Typst-Quelltext."""

from dataclasses import dataclass
import ntpath
import os
import re
from typing import List, Optional, Tuple
import urllib.parse

from .ausgabe import drucke_warnung
from .konfiguration import (
    BIBLIOGRAFIE_WOERTER_MUSTER,
    BILD_ENDUNGEN,
    STANDARD_FORMAT,
    FormatProfil,
    format_profil_holen,
)
from .schriftarten import INLINE_CODE_SCHRIFT, schriftart_fuer_schluessel
from .textanalyse import (
    isbns_extrahieren,
    ist_apa_zitat,
    ist_autorenname,
    ist_einzelner_satz,
)


@dataclass
class AbsatzBlock:
    """Repräsentiert einen zusammengefassten Text- oder Strukturbereich aus der Quelldatei."""

    text: str
    raw_lines: List[str]
    has_indent: bool
    blank_lines_before: int
    is_separator: bool = False


def typst_maskieren(zeile: str) -> str:
    """Maskiert Typst-Steuerzeichen außerhalb beabsichtigter Typst-Aufrufe."""
    ergebnis = zeile
    for zeichen in ("#", "$", "@", "[", "]", "*", "<", ">"):
        ergebnis = ergebnis.replace(zeichen, f"\\{zeichen}")
    return ergebnis.replace("//", r"\/\/").replace("/*", r"\/\*").replace("*/", r"\*\/")


def typst_zeichenkette_maskieren(wert: str) -> str:
    """Maskiert Backslashes und Anführungszeichen für Typst-Zeichenkettenliterale."""
    return wert.replace("\\", "\\\\").replace('"', '\\"')


def url_bereinigen(url_roh: str) -> str:
    """Entfernt nachgestellte Satzzeichen und unbalancierte Schlussklammern aus URLs."""
    u = url_roh.strip().rstrip('.,;:>"\'')
    while u.endswith(")") and u.count(")") > u.count("("):
        u = u[:-1]
    return u


def urls_aus_text_extrahieren(text: str) -> List[str]:
    """Extrahiert alle eindeutigen HTTP/HTTPS-URLs aus einem Dokument."""
    md_urls = re.findall(r"\[(?:[^\]]+)\]\((https?://[^\s\)]+)\)", text)
    nackte_urls = re.findall(r'https?://[^\s<>\"\'\[\]]+', text)

    alle: List[str] = []
    gesehen = set()
    for url_roh in md_urls + nackte_urls:
        sauber = url_bereinigen(url_roh)
        if sauber and sauber not in gesehen:
            gesehen.add(sauber)
            alle.append(sauber)
    return alle


def inhalt_zu_typst(text: str) -> str:
    """Wandelt Markdown-Auszeichnungen (Links, Code, Fett, Kursiv, Durchgestrichen) sicher in Typst um."""
    links: List[str] = []

    def _speichere_md_link(m: re.Match) -> str:
        beschriftung = m.group(1)
        url = url_bereinigen(m.group(2))
        idx = len(links)
        links.append(f'#link("{typst_zeichenkette_maskieren(url)}")[{typst_maskieren(beschriftung)}]')
        return f"TYPSTLINKPLH{idx}ENDE"

    def _speichere_nackte_url(m: re.Match) -> str:
        roh = m.group(0)
        url = url_bereinigen(roh)
        rest = roh[len(url) :]
        idx = len(links)
        links.append(f'#link("{typst_zeichenkette_maskieren(url)}")[{typst_maskieren(url)}]')
        return f"TYPSTLINKPLH{idx}ENDE{rest}"

    def _speichere_doi(m: re.Match) -> str:
        praefix = m.group(1)
        doi_wert = url_bereinigen(m.group(2))
        rest = m.group(2)[len(doi_wert) :]
        url = f"https://doi.org/{doi_wert}"
        idx = len(links)
        links.append(f'{typst_maskieren(praefix)}#link("{typst_zeichenkette_maskieren(url)}")[{typst_maskieren(url)}]')
        return f"TYPSTLINKPLH{idx}ENDE{rest}"

    text = re.sub(r"\[([^\]]+)\]\((https?://(?:[^\s()]+|\([^\s()]*\))+)\)", _speichere_md_link, text)
    text = re.sub(r'https?://[^\s<>"\'\[\]]+', _speichere_nackte_url, text)
    text = re.sub(r'\b(doi:\s*)(10\.\d{4,9}/[^\s<>"\'\[\]]+)', _speichere_doi, text, flags=re.I)

    codes: List[str] = []

    def _speichere_code(m: re.Match) -> str:
        innen_esc = typst_zeichenkette_maskieren(m.group(1))
        idx = len(codes)
        codes.append(
            f'#box(fill: rgb("#f4f4f4"), inset: (x: 2.5pt, y: 0pt), baseline: 0%, radius: 1.5pt)'
            f'[#text(font: {INLINE_CODE_SCHRIFT}, size: 0.88em)["{innen_esc}"]]'
        )
        return f"TYPSTCODEPLH{idx}ENDE"

    text = re.sub(r"`([^`\n]+)`", _speichere_code, text)

    fett_kursive: List[str] = []

    def _speichere_fett_kursiv(m: re.Match) -> str:
        idx = len(fett_kursive)
        fett_kursive.append(f"#strong[#emph[{typst_maskieren(m.group(1))}]]")
        return f"TYPSTFKPLH{idx}ENDE"

    text = re.sub(r"\*\*\*(.+?)\*\*\*", _speichere_fett_kursiv, text)
    text = re.sub(r"___(.+?)___", _speichere_fett_kursiv, text)

    fette: List[str] = []

    def _speichere_fett(m: re.Match) -> str:
        idx = len(fette)
        fette.append(f"#strong[{typst_maskieren(m.group(1))}]")
        return f"TYPSTFETTPLH{idx}ENDE"

    text = re.sub(r"\*\*(.+?)\*\*", _speichere_fett, text)
    text = re.sub(r"__(.+?)__", _speichere_fett, text)

    kursive: List[str] = []

    def _speichere_kursiv(m: re.Match) -> str:
        idx = len(kursive)
        kursive.append(f"#emph[{typst_maskieren(m.group(1))}]")
        return f"TYPSTKURSPLH{idx}ENDE"

    text = re.sub(r"(?<!\*)\*(?!\s|\*)(.+?)(?<!\s|\*)\*(?!\*)", _speichere_kursiv, text)
    text = re.sub(r"(?<![a-zA-Z0-9_])_(?!\s|_)(.+?)(?<!\s|_)_(?![a-zA-Z0-9_])", _speichere_kursiv, text)

    durchgestrichene: List[str] = []

    def _speichere_durchgestrichen(m: re.Match) -> str:
        idx = len(durchgestrichene)
        durchgestrichene.append(f"#strike[{typst_maskieren(m.group(1))}]")
        return f"TYPSTSTRIKEPLH{idx}ENDE"

    text = re.sub(r"~~(.+?)~~", _speichere_durchgestrichen, text)

    text = text.replace("—", " – ").replace("---", "--")
    text = re.sub(r"\s*–\s*", " – ", text)

    for zeichen in ("#", "$", "@", "[", "]", "<", ">", "*", "_"):
        text = text.replace(zeichen, f"\\{zeichen}")
    text = text.replace("//", r"\/\/").replace("/*", r"\/\*").replace("*/", r"\*\/")

    platzhalter = (
        ("TYPSTSTRIKEPLH", durchgestrichene),
        ("TYPSTKURSPLH", kursive),
        ("TYPSTFETTPLH", fette),
        ("TYPSTFKPLH", fett_kursive),
        ("TYPSTCODEPLH", codes),
        ("TYPSTLINKPLH", links),
    )
    for praefix, werte in platzhalter:
        for idx, wert in enumerate(werte):
            text = text.replace(f"{praefix}{idx}ENDE", wert)

    return text


def bildpfad_aufloesen(roh_pfad: str, dokument_ordner: str = "") -> Optional[str]:
    """Löst lokale, relative oder aus fremden Systemen stammende Bildpfade zuverlässig auf."""
    if not roh_pfad:
        return None

    bereinigt = roh_pfad.strip().strip("\"'")
    if bereinigt.startswith("file://"):
        bereinigt = urllib.parse.unquote(bereinigt[7:])
    if bereinigt.startswith("~"):
        bereinigt = os.path.expanduser(bereinigt)

    unescaped = bereinigt.replace(r"\ ", " ").replace(r"\:", ":")
    basis_name = ntpath.basename(unescaped) or os.path.basename(unescaped)

    kandidaten: List[str] = [unescaped, bereinigt]
    if dokument_ordner:
        kandidaten.extend([
            os.path.join(dokument_ordner, unescaped),
            os.path.join(dokument_ordner, bereinigt),
        ])
        if basis_name:
            for unterordner in ("", "Bilder", "bilder", "images", "assets"):
                pfad = os.path.join(dokument_ordner, unterordner, basis_name) if unterordner else os.path.join(dokument_ordner, basis_name)
                kandidaten.append(pfad)

    arbeitsordner = os.getcwd()
    kandidaten.append(os.path.join(arbeitsordner, unescaped))
    if basis_name:
        kandidaten.append(os.path.join(arbeitsordner, basis_name))

    for kandidat in kandidaten:
        if kandidat and os.path.isfile(kandidat):
            return os.path.abspath(kandidat)

    return None


_BILDUNTERSCHRIFT_PRAEFIX_RE = re.compile(
    r"^(?P<praefix>(?:Figure|Fig\.|Abbildung|Abb\.|Grafik|Schaubild|Diagramm|"
    r"Bild|Foto|Illustration|Chart|Graph|Image|Photo|Table|Tab\.|Tabelle|"
    r"Figura|Imagen|Gráfico|Cuadro|Tabla|Schéma)"
    r"(?:\s+(?:\d+(?:[.\-]\d+)*[a-zA-Z]?|[IVXLCDM]+|[A-Z]\b))?"
    r"\s*(?:[:.]|[–—\-](?=\s)))"
    r"(?P<rest>.*)$",
    re.IGNORECASE,
)

_BILD_QUELLE_PRAEFIX_RE = re.compile(r"^(?:Quelle|Source)\s*:\s*(?P<rest>.+)$", re.IGNORECASE)


def bildunterschrift_formatieren(text: str) -> str:
    """Formatiert eine Abbildungsbeschriftung typografisch mit fettem Präfix und kursiver Beschreibung."""
    sauber = " ".join(text.strip().splitlines()).strip()
    if not sauber:
        return ""

    if any(z in sauber for z in ("*", "_", "`")):
        return inhalt_zu_typst(sauber)

    m_pref = _BILDUNTERSCHRIFT_PRAEFIX_RE.match(sauber)
    if m_pref:
        praefix = m_pref.group("praefix").strip()
        rest = m_pref.group("rest").strip()
        if not rest:
            return f"#strong[{typst_maskieren(praefix)}]"

        m_satz = re.match(r"^(?P<erster>.+?[.!?](?:[\"'\)\]]+)?)\s+(?P<weitere>.+)$", rest)
        if m_satz:
            erster = inhalt_zu_typst(m_satz.group("erster").strip())
            weitere = inhalt_zu_typst(m_satz.group("weitere").strip())
            return f"#strong[{typst_maskieren(praefix)}] #emph[{erster}] {weitere}"
        return f"#strong[{typst_maskieren(praefix)}] #emph[{inhalt_zu_typst(rest)}]"

    return f"#emph[{inhalt_zu_typst(sauber)}]"


def ist_bildunterschrift_kandidat(
    text: str,
    leer_davor: int,
    dokument_ordner: str = "",
) -> bool:
    """Prüft, ob der unmittelbar auf ein Bild folgende Absatz als Abbildungsbeschriftung zählt."""
    flach = " ".join(z.strip() for z in text.splitlines()).strip()
    if not flach or leer_davor > 1:
        return False
    if flach.startswith(("#", ">", "-", "*", "•", "|")) or re.match(r"^\d+[\.\)]\s+", flach):
        return False
    if re.match(r"^[=\-_*~]{3,}\s*$", flach):
        return False
    if bildzeile_extrahieren(flach, dokument_ordner=dokument_ordner) is not None:
        return False
    if re.match(rf"^(?:{BIBLIOGRAFIE_WOERTER_MUSTER})\b:?\s*$", flach, re.IGNORECASE):
        return False

    if _BILDUNTERSCHRIFT_PRAEFIX_RE.match(flach) or _BILD_QUELLE_PRAEFIX_RE.match(flach):
        return True

    return leer_davor == 0 and len(flach) <= 450 and not re.match(r"^https?://", flach, re.IGNORECASE)


def abbildung_typst(
    bildpfad: str,
    beschriftung: str = "",
    quelle: str = "",
    bildunterschrift_groesse: str = "8.5pt",
) -> str:
    """Erzeugt einen unzerbrechlichen Typst-Abbildungsblock mit optionaler linksbündiger Bildunterschrift."""
    abs_pfad = typst_zeichenkette_maskieren(os.path.abspath(bildpfad))
    beschriftung_fmt = bildunterschrift_formatieren(beschriftung) if beschriftung else ""
    quelle_esc = typst_maskieren(quelle) if quelle else ""
    quellen_zusatz = f" #emph[Quelle: {quelle_esc}.]" if quelle_esc else ""

    unterschrift_block = ""
    if beschriftung_fmt or quellen_zusatz:
        unterschrift_block = (
            f"\n  #v(1.6mm)\n"
            f"  #align(left)[\n"
            f"    #set par(justify: false, leading: 0.48em, first-line-indent: 0pt)\n"
            f'    #text(size: {bildunterschrift_groesse}, fill: rgb("#000000"))[\n'
            f"      {beschriftung_fmt}{quellen_zusatz}\n"
            f"    ]\n"
            f"  ]"
        )

    return (
        f"\n#block(width: 100%, breakable: false, above: 1.0em, below: 1.2em)[\n"
        f'  #block(width: 100%, stroke: 0.35pt + rgb("#000000"), radius: 2pt, clip: true)[\n'
        f'    #image("{abs_pfad}", width: 100%, fit: "contain")\n'
        f"  ]{unterschrift_block}\n"
        f"]\n"
    )


def absatz_zu_typst(zeilen_im_absatz: List[str]) -> str:
    """Wandelt die Zeilen eines Absatzes unter Wahrung manueller Zeilenumbrüche in Typst um."""
    if not zeilen_im_absatz:
        return ""
    if len(zeilen_im_absatz) == 1:
        return inhalt_zu_typst(zeilen_im_absatz[0].strip())

    saubere_zeilen = [z.strip() for z in zeilen_im_absatz if z.strip()]
    if not saubere_zeilen:
        return ""

    hat_explizite_umbrueche = any(
        orig.endswith("  ") or orig.rstrip().endswith("\\") for orig in zeilen_im_absatz
    )
    alle_kurz = all(len(z) < 65 for z in saubere_zeilen)

    if hat_explizite_umbrueche or alle_kurz:
        formatiert: List[str] = []
        for orig in zeilen_im_absatz:
            s_z = orig.strip()
            if not s_z:
                continue
            if s_z.endswith("\\"):
                s_z = s_z[:-1].strip()
            formatiert.append(inhalt_zu_typst(s_z))
        return " #linebreak()\n".join(formatiert)

    teile: List[str] = []
    for orig in zeilen_im_absatz:
        s_z = orig.strip()
        if not s_z:
            continue
        umbruch = orig.endswith("  ") or orig.rstrip().endswith("\\")
        if s_z.endswith("\\"):
            s_z = s_z[:-1].strip()
        esc = inhalt_zu_typst(s_z)
        if umbruch:
            esc += " #linebreak()"
        teile.append(esc)
    return " ".join(teile)


def initial_anwendbar(rohzeilen: List[str]) -> bool:
    """Prüft, ob ein Absatz für ein großes Anfangsinitial (Drop Cap) geeignet ist."""
    rohtext = "\n".join(rohzeilen).strip()
    if not rohtext or not re.search(r"[A-Za-zÄÖÜäöüß]", rohtext):
        return False
    if not re.match(r'^[\s„"«»\'`*_\[]*[A-Za-zÄÖÜäöüß]', rohtext):
        return False
    if re.match(r"^#{1,6}\s+", rohtext) or rohtext.startswith(">"):
        return False
    if re.match(r"^[=\-_*~]{3,}\s*$", rohtext):
        return False
    if rohtext.startswith("|") or (rohtext.endswith("|") and "|" in rohtext[1:-1]):
        return False
    if rohtext.startswith(("- ", "* ", "• ")) or re.match(r"^\d+[\.\)]\s+", rohtext):
        return False
    if ist_autorenname(rohtext):
        return False
    if re.match(rf"^(?:{BIBLIOGRAFIE_WOERTER_MUSTER})\b:?\s*$", rohtext, re.IGNORECASE):
        return False
    return not ist_apa_zitat(rohtext)


def initial_anwenden(
    inhalt: str,
    schrift_angabe: Optional[str] = None,
    hoehe: int = 4,
    gewicht: str = "bold",
    abstand: str = "2pt",
) -> str:
    """Umschließt den ersten Fließtextabsatz mit einem droplet-Initial."""
    s = inhalt.strip()
    if not s or s.startswith(("#dropcap", "#table", "- ", "#grid", "#align")):
        return s
    schrift = schrift_angabe if schrift_angabe else '("Libre Baskerville", "PT Serif")'
    gewicht_zusatz = f', weight: "{gewicht}"' if gewicht else ""
    return (
        f"#dropcap(\n"
        f"  height: {hoehe},\n"
        f"  gap: {abstand},\n"
        f"  justify: auto,\n"
        f"  transform: it => text(font: {schrift}{gewicht_zusatz}, it)\n"
        f")[{s}]"
    )


def tabelle_zu_typst(tabellen_zeilen: List[str]) -> str:
    """Konvertiert eine Markdown-Tabelle in eine Typst-Tabelle."""
    if len(tabellen_zeilen) < 2:
        return ""

    kopf = [c.strip() for c in tabellen_zeilen[0].strip().strip("|").split("|")]
    if not kopf:
        return ""
    spalten = len(kopf)

    ausrichtungen: List[str] = []
    daten_start = 1

    if len(tabellen_zeilen) > 1 and re.match(r"^[\s:\-\|]+$", tabellen_zeilen[1]):
        daten_start = 2
        trenner = [c.strip() for c in tabellen_zeilen[1].strip().strip("|").split("|")]
        for t in trenner:
            t_sauber = t.strip()
            if t_sauber.startswith(":") and t_sauber.endswith(":"):
                ausrichtungen.append("center")
            elif t_sauber.endswith(":"):
                ausrichtungen.append("right")
            else:
                ausrichtungen.append("left")

    while len(ausrichtungen) < spalten:
        ausrichtungen.append("left")
    ausrichtung_feld = ", ".join(ausrichtungen[:spalten])

    zellen: List[str] = [f"[#strong[{inhalt_zu_typst(h)}]]" for h in kopf]
    for zeile in tabellen_zeilen[daten_start:]:
        s_zeile = zeile.strip()
        if not s_zeile or "|" not in s_zeile:
            continue
        werte = [c.strip() for c in s_zeile.strip("|").split("|")]
        while len(werte) < spalten:
            werte.append("")
        for wert in werte[:spalten]:
            zellen.append(f"[{inhalt_zu_typst(wert)}]")

    zellen_block = ",\n      ".join(zellen)
    return (
        f"#align(left)[\n"
        f"  #block(width: 100%, inset: (y: 0.8em))[\n"
        f"    #set text(size: 8.5pt)\n"
        f"    #set par(justify: false)\n"
        f"    #table(\n"
        f"      columns: {spalten},\n"
        f"      align: (col, row) => ({ausrichtung_feld}).at(calc.min(col, {spalten - 1})),\n"
        f'      stroke: (x, y) => if y == 0 {{ (bottom: 0.8pt + rgb("#000000")) }} else {{ (bottom: 0.3pt + rgb("#bbbbbb")) }},\n'
        f'      fill: (col, row) => if row == 0 {{ rgb("#f4f4f4") }} else {{ none }},\n'
        f"      {zellen_block}\n"
        f"    )\n"
        f"  ]\n"
        f"]\n"
    )


def ueberschrift_typst_erzeugen(
    ueberschrift_text: str,
    fmt: str,
    ueberschrift_schrift: Optional[str],
    leerzeilen_davor: int,
    leerzeilen_danach: int,
    ist_markdown: bool = False,
    hat_inhalt_davor: bool = True,
) -> str:
    """Erzeugt einen Typst-Überschriftenblock anhand der Formatprofil-Vorgaben."""
    profil = format_profil_holen(fmt)
    h_text = (
        inhalt_zu_typst(ueberschrift_text)
        if ist_markdown or any(z in ueberschrift_text for z in ("*", "_", "`", "—", "["))
        else typst_maskieren(ueberschrift_text)
    )
    h_schrift_arg = ueberschrift_schrift if ueberschrift_schrift else "none"

    hat_abstand_davor = leerzeilen_davor > 0
    hat_abstand_danach = leerzeilen_danach > 0
    extra_danach = max(0, leerzeilen_danach - 1)

    if hat_abstand_davor:
        extra_davor = max(0, leerzeilen_davor - 1)
        if extra_davor > 0:
            basis_oben = float(profil.ueberschrift_abstand_oben.rstrip("em"))
            oben = f"{basis_oben + extra_davor * 1.0:g}em"
        else:
            oben = profil.ueberschrift_abstand_oben
    elif hat_inhalt_davor:
        oben = profil.ueberschrift_abstand_oben_direkt
    else:
        oben = profil.ueberschrift_abstand_oben_anfang

    if profil.leerzeilen_abstand_aktiv and hat_abstand_danach:
        if extra_danach > 0:
            basis_unten = float(profil.ueberschrift_abstand_unten.rstrip("em"))
            unten = f"{basis_unten + extra_danach * 1.0:g}em"
        else:
            unten = profil.ueberschrift_abstand_unten
    else:
        unten = profil.ueberschrift_abstand_unten_direkt

    zentriert = "true" if profil.ueberschrift_zentriert else "false"
    return (
        f"#render_section_heading([{h_text}], align_center: {zentriert}, "
        f"font_attr: {h_schrift_arg}, above_gap: {oben}, below_gap: {unten})\n"
    )


def _ist_reine_quellzeile(zeile_str: str) -> bool:
    s = zeile_str.strip()
    if not s:
        return False
    if s.startswith(("http://", "https://", "doi:", "10.")) or re.match(r"^https?://", s) or re.match(r"^10\.\d{4,9}/", s):
        return True
    if isbns_extrahieren(s):
        return True
    return ist_apa_zitat(s)


def bildzeile_extrahieren(zeile: str, dokument_ordner: str = "") -> Optional[Tuple[str, str]]:
    """Erkennt eigenständige Bilddateipfade und Markdown-Bilder als (pfad, alt_text)."""
    s = zeile.strip()
    if not s or s.startswith(("#", ">", "-", "*", "•", "|")):
        return None

    m_md_bild = re.match(r"^!\[([^\]]*)\]\(([^)\n]+)\)\s*$", s)
    if m_md_bild:
        alt_text = m_md_bild.group(1).strip()
        ziel = m_md_bild.group(2).strip().strip("\"'")
        if ziel and not re.match(r"^https?://", ziel, re.IGNORECASE):
            if ziel.lower().endswith(BILD_ENDUNGEN) or bildpfad_aufloesen(ziel, dokument_ordner=dokument_ordner):
                return ziel, alt_text
        return None

    ziel = s.strip("\"'").strip()
    if not ziel or re.match(r"^https?://", ziel, re.IGNORECASE):
        return None
    if not ziel.lower().endswith(BILD_ENDUNGEN):
        return None

    hat_expliziten_pfad = ziel.startswith(("file://", "/", "~/", "./", "../")) or bool(re.match(r"^[A-Za-z]:[\\/]", ziel))
    if hat_expliziten_pfad:
        if len(ziel) > 260 or any(trenner in ziel for trenner in ("? ", "! ", "; ", ". ")):
            return None
        return ziel, ""

    if bildpfad_aufloesen(ziel, dokument_ordner=dokument_ordner) is not None:
        return ziel, ""

    if len(ziel) <= 200 and not any(trenner in ziel for trenner in ("? ", "! ", "; ", ", ", ". ")):
        if ("/" in ziel or "\\" in ziel) or (" " not in ziel):
            return ziel, ""
    return None


def _absaetze_aus_zeilen(
    rohzeilen: List[str],
    dokument_ordner: str,
    literatur_aus: bool,
) -> List[AbsatzBlock]:
    """Fasst rohe Textzeilen in logische Absatz- und Strukturblöcke zusammen."""
    bib_exakt_re = re.compile(rf"^(?:{BIBLIOGRAFIE_WOERTER_MUSTER})\b:?\s*$", re.IGNORECASE)
    bib_praefix_re = re.compile(rf"^({BIBLIOGRAFIE_WOERTER_MUSTER})\b:?\s+(.+)$", re.IGNORECASE)

    absaetze: List[AbsatzBlock] = []
    aktuelle_zeilen: List[str] = []
    aktueller_einzug = False
    aktueller_abstand = 0
    leerzeilen_zaehler = 0

    def _abschliessen() -> None:
        nonlocal aktuelle_zeilen, aktueller_einzug, aktueller_abstand
        if aktuelle_zeilen:
            absaetze.append(
                AbsatzBlock(
                    text="\n".join(aktuelle_zeilen),
                    raw_lines=list(aktuelle_zeilen),
                    has_indent=aktueller_einzug,
                    blank_lines_before=aktueller_abstand,
                )
            )
            aktuelle_zeilen = []
            aktueller_einzug = False
            aktueller_abstand = 0

    for zeile in rohzeilen:
        s = zeile.strip()
        if not s:
            _abschliessen()
            leerzeilen_zaehler += 1
            continue

        ist_eingerueckt = zeile.startswith(("\t", "  ")) or (len(zeile) > len(zeile.lstrip()) and bool(s))

        if not literatur_aus and bib_exakt_re.match(s):
            _abschliessen()
            absaetze.append(AbsatzBlock(text=s, raw_lines=[zeile], has_indent=False, blank_lines_before=leerzeilen_zaehler))
            leerzeilen_zaehler = 0
            continue

        m_pref = None if literatur_aus else bib_praefix_re.match(s)
        if m_pref:
            _abschliessen()
            absaetze.append(
                AbsatzBlock(
                    text=m_pref.group(1).strip(),
                    raw_lines=[m_pref.group(1).strip()],
                    has_indent=False,
                    blank_lines_before=leerzeilen_zaehler,
                )
            )
            leerzeilen_zaehler = 0
            rest_zeile = m_pref.group(2).strip()
            if rest_zeile:
                absaetze.append(
                    AbsatzBlock(
                        text=rest_zeile,
                        raw_lines=[rest_zeile],
                        has_indent=ist_eingerueckt,
                        blank_lines_before=0,
                    )
                )
            continue

        ist_listenpunkt = bool(re.match(r"^[-*•]\s+|^\d+[\.\)]\s+", s))
        if ist_listenpunkt:
            if aktuelle_zeilen and not any(re.match(r"^[-*•]\s+|^\d+[\.\)]\s+", cl.strip()) for cl in aktuelle_zeilen):
                _abschliessen()
            if not aktuelle_zeilen:
                aktueller_abstand = leerzeilen_zaehler
                leerzeilen_zaehler = 0
            aktuelle_zeilen.append(zeile)
            continue

        if aktuelle_zeilen and any(re.match(r"^[-*•]\s+|^\d+[\.\)]\s+", cl.strip()) for cl in aktuelle_zeilen):
            _abschliessen()

        ist_md_ueberschrift = bool(re.match(r"^#{1,6}\s+", s))
        ist_tabelle = s.startswith("|") or (s.endswith("|") and "|" in s[1:-1])
        if ist_tabelle and aktuelle_zeilen and not any("|" in cl for cl in aktuelle_zeilen):
            _abschliessen()

        ist_bild = bildzeile_extrahieren(s, dokument_ordner=dokument_ordner) is not None
        ist_datum_oder_meta = bool(re.match(r"^\d{1,2}\.\d{1,2}\.\d{2,4}$|^\d{4}-\d{2}-\d{2}$", s))
        ist_isolierter_kandidat = not ist_eingerueckt and (ist_einzelner_satz(s) or ist_datum_oder_meta) and len(s) <= 250

        if not ist_tabelle and (ist_bild or s.startswith(">") or ist_md_ueberschrift or ist_isolierter_kandidat):
            _abschliessen()
            absaetze.append(AbsatzBlock(text=s, raw_lines=[zeile], has_indent=False, blank_lines_before=leerzeilen_zaehler))
            leerzeilen_zaehler = 0
            continue

        if re.match(r"^[=\-_*~]{3,}\s*$", s):
            _abschliessen()
            absaetze.append(
                AbsatzBlock(
                    text=s,
                    raw_lines=[zeile],
                    has_indent=False,
                    blank_lines_before=leerzeilen_zaehler,
                    is_separator=True,
                )
            )
            leerzeilen_zaehler = 0
            continue

        vorige_lang_mit_satzende = bool(
            aktuelle_zeilen
            and len(aktuelle_zeilen[-1].strip()) >= 120
            and re.search(r'[.!?]["\'»”\)]*$', aktuelle_zeilen[-1].strip())
        )
        if (ist_eingerueckt or vorige_lang_mit_satzende) and aktuelle_zeilen:
            _abschliessen()
            aktueller_einzug = ist_eingerueckt

        if not aktuelle_zeilen:
            aktueller_einzug = ist_eingerueckt
            aktueller_abstand = leerzeilen_zaehler
            leerzeilen_zaehler = 0
        aktuelle_zeilen.append(zeile)

    _abschliessen()
    return absaetze


def _ist_gruppierte_zeile(
    block: AbsatzBlock,
    dokument_ordner: str,
    bib_exakt_re: re.Pattern,
    bib_praefix_re: re.Pattern,
    literatur_aus: bool,
) -> bool:
    """Prüft, ob ein Block als kurze Einzelzeile zu einer kursiven Metadaten-Gruppe gehört."""
    if block.has_indent or block.is_separator:
        return False
    e_zeilen = block.text.splitlines()
    if len(e_zeilen) != 1:
        return False
    flach = e_zeilen[0].strip()
    if not flach or len(flach) > 250 or re.match(r"^#{1,6}\s+", flach):
        return False
    if flach.startswith((">", "-", "*", "•", "|")) or re.match(r"^\d+[\.\)]\s+", flach):
        return False
    if bildzeile_extrahieren(flach, dokument_ordner=dokument_ordner) is not None:
        return False
    if not literatur_aus and (bib_exakt_re.match(flach) or bib_praefix_re.match(flach)):
        return False
    if _ist_reine_quellzeile(flach) or ist_apa_zitat(flach):
        return False
    return ist_einzelner_satz(flach) or bool(re.match(r"^\d{1,2}\.\d{1,2}\.\d{2,4}$|^\d{4}-\d{2}-\d{2}$", flach))


def _listenblock_zu_typst(zeilen_im_absatz: List[str], abstand_oben: str) -> str:
    """Wandelt nummerierte und unnummerierte Listen in Typst-Syntax um."""
    listen_zeilen: List[str] = []
    for z in zeilen_im_absatz:
        s_z = z.strip()
        if not s_z:
            continue
        m_num = re.match(r"^(\d+)[\.\)]\s+(.*)$", s_z)
        if m_num:
            nr = int(m_num.group(1))
            listen_praefix = f"{nr}." if (not listen_zeilen and nr > 1) else "+"
            listen_zeilen.append(f"{listen_praefix} {inhalt_zu_typst(m_num.group(2))}\n")
        elif s_z.startswith(("- ", "* ", "• ")):
            listen_zeilen.append(f"- {inhalt_zu_typst(re.sub(r'^[-*•]\s+', '', s_z))}\n")
        else:
            listen_zeilen.append(f"  {inhalt_zu_typst(s_z)}\n")
    return f"{abstand_oben}{''.join(listen_zeilen)}"


def textkoerper_zu_typst(
    rohzeilen: List[str],
    bildunterschrift_groesse: str = "6pt",
    initial_verwenden: Optional[bool] = None,
    dokument_ordner: str = "",
    titel_schrift: Optional[str] = None,
    ueberschrift_schrift: Optional[str] = None,
    fmt: str = STANDARD_FORMAT,
    literatur_aus: bool = False,
) -> Tuple[str, List[str], List[str], Optional[str], bool]:
    """Parst reine Text- und Markdownzeilen in Typst-Elemente samt Quellen- und Bilderfassung."""
    profil: FormatProfil = format_profil_holen(fmt)
    mit_initial = profil.initial_aktiv if initial_verwenden is None else initial_verwenden

    gesamter_rohtext = "\n".join(rohzeilen)
    alle_urls = [] if literatur_aus else urls_aus_text_extrahieren(gesamter_rohtext)

    bib_exakt_re = re.compile(rf"^(?:{BIBLIOGRAFIE_WOERTER_MUSTER})\b:?\s*$", re.IGNORECASE)
    bib_praefix_re = re.compile(rf"^({BIBLIOGRAFIE_WOERTER_MUSTER})\b:?\s+(.+)$", re.IGNORECASE)
    absaetze = _absaetze_aus_zeilen(rohzeilen, dokument_ordner, literatur_aus)

    typst_elemente: List[str] = []
    explizite_bib_eintraege: List[str] = []
    bib_ueberschrift: Optional[str] = None
    erster_fliesstext_fertig = False
    im_literaturverzeichnis = False
    letztes_war_fliesstext = False
    letztes_war_ueberschrift = False
    zu_ueberspringen = set()

    for i, block in enumerate(absaetze):
        if i in zu_ueberspringen:
            continue

        zeilen_im_absatz = block.text.splitlines()
        erste_zeile = zeilen_im_absatz[0].strip()
        flachtext = " ".join(z.strip() for z in zeilen_im_absatz).strip()
        einzeilig = len(zeilen_im_absatz) == 1

        if letztes_war_ueberschrift or not profil.leerzeilen_abstand_aktiv:
            abstand_oben = ""
            letztes_war_ueberschrift = False
        elif block.blank_lines_before > 0 and typst_elemente:
            abstand_oben = f"#v({0.8 + (block.blank_lines_before - 1) * 1.0:g}em)\n"
        else:
            abstand_oben = ""

        # 1. Trennlinie
        if block.is_separator or (einzeilig and re.match(r"^[=\-_*~]{3,}\s*$", flachtext)):
            oben = "#v(0.8em)\n" if typst_elemente else ""
            typst_elemente.append(f'{oben}#line(length: 100%, stroke: 0.5pt + rgb("#000000"))\n#v(0.8em)\n')
            letztes_war_fliesstext = False
            continue

        # 2. Markdown-Tabelle
        ist_tabelle = (
            len(zeilen_im_absatz) >= 2
            and all("|" in z.strip() for z in zeilen_im_absatz if z.strip())
            and any(re.match(r"^[\s:\-\|]+$", z.strip()) for z in zeilen_im_absatz[1:3])
        )
        if ist_tabelle:
            tbl_code = tabelle_zu_typst(zeilen_im_absatz)
            if tbl_code:
                typst_elemente.append(f"{abstand_oben}{tbl_code}")
                letztes_war_fliesstext = False
                continue

        # 3. Inline-Abbildung samt optionaler Bildunterschrift
        bild_treffer = bildzeile_extrahieren(erste_zeile, dokument_ordner=dokument_ordner) if einzeilig else None
        if bild_treffer is not None:
            ziel_roh, alt_text = bild_treffer
            aufgeloest = bildpfad_aufloesen(ziel_roh, dokument_ordner=dokument_ordner)
            unterschrift_text = alt_text
            if i + 1 < len(absaetze):
                naechster_p = absaetze[i + 1]
                if ist_bildunterschrift_kandidat(naechster_p.text, naechster_p.blank_lines_before, dokument_ordner=dokument_ordner):
                    unterschrift_text = " ".join(z.strip() for z in naechster_p.text.splitlines()).strip()
                    zu_ueberspringen.add(i + 1)

            if aufgeloest:
                fig_code = abbildung_typst(
                    aufgeloest,
                    beschriftung=unterschrift_text,
                    bildunterschrift_groesse=bildunterschrift_groesse,
                )
                typst_elemente.append(f"{abstand_oben}{fig_code}")
            else:
                drucke_warnung(f"Bilddatei nicht gefunden und übersprungen: {ziel_roh}")
            letztes_war_fliesstext = False
            continue

        # 4. Blockzitat
        if erste_zeile.startswith(">"):
            zitat_text = " ".join(re.sub(r"^>\s*", "", z).strip() for z in zeilen_im_absatz)
            typst_elemente.append(
                f'{abstand_oben}#block(width: 100%, inset: (left: 4.5mm, y: 2.2mm), stroke: (left: 2pt + rgb("#000000")), above: 1.2em, below: 1.6em)'
                f'[#par(leading: 0.52em)[#text(style: "italic", fill: rgb("#000000"))[{inhalt_zu_typst(zitat_text)}]]]\n'
            )
            letztes_war_fliesstext = False
            continue

        # 5. Literaturverzeichnis-Überschrift
        m_bib_kopf = None if literatur_aus else bib_praefix_re.match(flachtext)
        if not literatur_aus and (bib_exakt_re.match(flachtext) or m_bib_kopf):
            im_literaturverzeichnis = True
            erstes_wort = flachtext.split()[0].rstrip(":").strip()
            bib_ueberschrift = erstes_wort.capitalize() if (erstes_wort.isupper() and len(erstes_wort) > 3) else erstes_wort

            if m_bib_kopf:
                rest_bib = m_bib_kopf.group(2).strip()
                kandidat_urls = re.findall(
                    r'https?://[^\s<>"\'\[\]]+|\bdoi:\s*10\.\d{4,9}/[^\s<>"\'\[\]]+|\b10\.\d{4,9}/[^\s<>"\'\[\]]+',
                    rest_bib,
                )
                if kandidat_urls:
                    explizite_bib_eintraege.extend(ku.strip() for ku in kandidat_urls)
                elif len(rest_bib) >= 15 and not bib_exakt_re.match(rest_bib):
                    explizite_bib_eintraege.append(rest_bib)
            letztes_war_fliesstext = False
            continue

        # 5b. Gruppierte Beschriftung (mehrere einzeilige Sätze direkt untereinander)
        if (
            profil.gruppierte_zeilen_kursiv
            and not im_literaturverzeichnis
            and _ist_gruppierte_zeile(block, dokument_ordner, bib_exakt_re, bib_praefix_re, literatur_aus)
        ):
            ende_idx = i + 1
            while ende_idx < len(absaetze):
                naechster_e = absaetze[ende_idx]
                if naechster_e.blank_lines_before != 0 or not _ist_gruppierte_zeile(
                    naechster_e, dokument_ordner, bib_exakt_re, bib_praefix_re, literatur_aus
                ):
                    break
                ende_idx += 1

            if ende_idx - i >= 2:
                gruppen_zeilen = [inhalt_zu_typst(absaetze[k].text.strip()) for k in range(i, ende_idx)]
                for k in range(i + 1, ende_idx):
                    zu_ueberspringen.add(k)
                gruppen_inhalt = " #linebreak()\n    ".join(gruppen_zeilen)
                typst_elemente.append(
                    f"{abstand_oben}#block(width: 100%, breakable: false)[\n"
                    f"  #set par(justify: false)\n"
                    f'  #text(style: "italic", fill: rgb("#000000"))[\n'
                    f"    {gruppen_inhalt}\n"
                    f"  ]\n"
                    f"]\n"
                )
                letztes_war_fliesstext = False
                continue

        # 6. Überschriften (Markdown # oder isolierter Satz)
        m_md_kopf = re.match(r"^(#{1,6})\s+(.+)$", erste_zeile)
        if m_md_kopf and im_literaturverzeichnis:
            im_literaturverzeichnis = False

        ist_num_listenpunkt = False
        if re.match(r"^\d+[\.\)]\s+", erste_zeile):
            ziffern_zeilen = sum(bool(re.match(r"^\d+[\.\)]\s+", z.strip())) for z in zeilen_im_absatz)
            if ziffern_zeilen > 1:
                ist_num_listenpunkt = True
            else:
                dezimal = bool(re.match(r"^\d+\.\d+", erste_zeile))
                versalien = flachtext.isupper() and len(flachtext.split()) > 1
                kapitel_praefix = bool(re.match(r"^(?:Kapitel|Abschnitt|Teil|Section|Chapter|§)\s+", erste_zeile, re.IGNORECASE))
                naechster = absaetze[i + 1] if i + 1 < len(absaetze) else None
                vorheriger = absaetze[i - 1] if i > 0 else None
                naechster_num = bool(naechster and re.match(r"^\d+[\.\)]\s+", naechster.text.splitlines()[0].strip()))
                vorheriger_num = bool(vorheriger and re.match(r"^\d+[\.\)]\s+", vorheriger.text.splitlines()[0].strip()))
                if (naechster_num or vorheriger_num) and not (dezimal or versalien or kapitel_praefix):
                    ist_num_listenpunkt = True

        ist_isolierter_satz = (
            not block.has_indent
            and not erste_zeile.startswith(("\t", "  "))
            and not block.is_separator
            and not erste_zeile.startswith((">", "-", "*", "•"))
            and not ist_num_listenpunkt
            and not ist_apa_zitat(flachtext)
            and not im_literaturverzeichnis
            and len(zeilen_im_absatz) <= 2
            and len(flachtext) <= 300
            and ist_einzelner_satz(flachtext)
        )

        if m_md_kopf or ist_isolierter_satz:
            saubere_ueberschrift = m_md_kopf.group(2).strip() if m_md_kopf else re.sub(r"^#{1,6}\s*", "", flachtext).strip()
            naechster_p = absaetze[i + 1] if i + 1 < len(absaetze) else None
            leer_danach = naechster_p.blank_lines_before if naechster_p else 0
            typst_elemente.append(
                ueberschrift_typst_erzeugen(
                    saubere_ueberschrift,
                    fmt=profil.schluessel,
                    ueberschrift_schrift=ueberschrift_schrift,
                    leerzeilen_davor=block.blank_lines_before,
                    leerzeilen_danach=leer_danach,
                    ist_markdown=bool(m_md_kopf),
                    hat_inhalt_davor=bool(typst_elemente),
                )
            )
            letztes_war_ueberschrift = True
            letztes_war_fliesstext = False
            continue

        # 7. Zitate und isolierte Quellzeilen
        alle_sind_quellen = bool(zeilen_im_absatz and all(_ist_reine_quellzeile(z) for z in zeilen_im_absatz))
        if not literatur_aus and (im_literaturverzeichnis or ist_apa_zitat(flachtext) or alle_sind_quellen):
            for z in (z.strip() for z in zeilen_im_absatz if z.strip()):
                if bib_exakt_re.match(z):
                    continue
                urls_in_zeile = re.findall(
                    r'https?://[^\s<>"\'\[\]]+|\bdoi:\s*10\.\d{4,9}/[^\s<>"\'\[\]]+|\b10\.\d{4,9}/[^\s<>"\'\[\]]+',
                    z,
                )
                if urls_in_zeile and (len(urls_in_zeile) > 1 or alle_sind_quellen):
                    explizite_bib_eintraege.extend(u.strip() for u in urls_in_zeile)
                else:
                    explizite_bib_eintraege.append(z)
            letztes_war_fliesstext = False
            continue

        # 8. Aufzählungslisten & nummerierte Listen
        if erste_zeile.startswith(("- ", "* ", "• ")) or bool(re.match(r"^\d+[\.\)]\s+", erste_zeile)):
            typst_elemente.append(_listenblock_zu_typst(zeilen_im_absatz, abstand_oben))
            letztes_war_fliesstext = False
            continue

        # 9. Regulärer Fließtextabsatz (optional mit Initial)
        absatz_typst = absatz_zu_typst(block.raw_lines)
        if mit_initial and not erster_fliesstext_fertig and initial_anwendbar(block.raw_lines):
            init_schrift = (
                schriftart_fuer_schluessel(profil.initial_schrift)
                if profil.initial_schrift
                else (titel_schrift or "")
            )
            absatz_typst = initial_anwenden(
                absatz_typst,
                schrift_angabe=init_schrift,
                hoehe=profil.initial_hoehe,
                gewicht=profil.initial_gewicht,
                abstand="2pt",
            )
            erster_fliesstext_fertig = True
            if abstand_oben:
                absatz_typst = f"{abstand_oben}{absatz_typst}"
            typst_elemente.append(absatz_typst + "\n")
        else:
            if block.has_indent and profil.einzug_bei_eingeruecktem_absatz:
                absatz_typst = f"#h(3.8mm){absatz_typst}"

            nahtlos_verbinden = (
                block.blank_lines_before == 0
                and letztes_war_fliesstext
                and typst_elemente
                and not typst_elemente[-1].lstrip().startswith("#dropcap")
            )
            if nahtlos_verbinden:
                vorheriger_block = typst_elemente.pop().rstrip("\n")
                typst_elemente.append(f"{vorheriger_block} #linebreak()\n{absatz_typst}\n")
            else:
                if abstand_oben:
                    absatz_typst = f"{abstand_oben}{absatz_typst}"
                typst_elemente.append(absatz_typst + "\n")
            erster_fliesstext_fertig = True
        letztes_war_fliesstext = True

    hat_einzuege = any(b.has_indent for b in absaetze)
    return "\n".join(typst_elemente), alle_urls, explizite_bib_eintraege, bib_ueberschrift, hat_einzuege
