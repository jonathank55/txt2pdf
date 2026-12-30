# -*- coding: utf-8 -*-
"""Aufbau des vollständigen Typst-Quelltextes für alle Formate anhand von FormatProfil."""

import datetime
import os
import re
from typing import Dict, List, Optional, Tuple

from .konfiguration import (
    RAND_VORGABEN,
    TYPST_BLOCKSATZ_LIMITS,
    FormatProfil,
    format_konfiguration_aufloesen,
    typst_umbruch_parameter,
)
from .markdown_typst import anfuehrungszeichen_typografisch, textkoerper_zu_typst, typst_maskieren
from .schriftarten import AUTOR_AKZENT_SCHRIFT, schriftart_aufloesen
from .textanalyse import (
    ist_autorenname,
    metadatenvorspann_trennen,
    sprache_aus_dateiname,
    sprache_erkennen,
    titel_stimmt_ueberein,
    titel_und_autor_aus_dateiname,
    titel_und_autor_bereinigen,
    unterstriche_in_titel_ersetzen,
)
from .zitate import literaturverzeichnis_typst


def _raender_aufloesen(profil: FormatProfil, raender_arg: Optional[str]) -> Tuple[str, str]:
    """Löst optionale Randkürzel (k, m, g, r) auf oder nutzt die Profil-Vorgabe."""
    if raender_arg:
        schluessel = raender_arg.strip().lower()
        if schluessel in RAND_VORGABEN:
            return RAND_VORGABEN[schluessel]
    return profil.rand_x, profil.rand_y


_SPRACH_BESCHRIFTUNGEN: Dict[str, Tuple[str, str, str, str]] = {
    "de": ("Literaturverzeichnis", "Seite", "von", "VON "),
    "en": ("References", "Page", "of", "BY "),
    "es": ("Referencias", "Página", "de", "POR "),
    "fr": ("Références", "Page", "sur", "PAR "),
    "it": ("Riferimenti", "Pagina", "di", "DI "),
    "pt": ("Referências", "Página", "de", "POR "),
    "nl": ("Literatuurlijst", "Pagina", "van", "DOOR "),
    "ca": ("Referències", "Pàgina", "de", "PER "),
    "gl": ("Referencias", "Páxina", "de", "POR "),
    "eu": ("Erreferentziak", "Orrialdea", "/", "EGILEA "),
    "nb": ("Referanser", "Side", "av", "AV "),
    "nn": ("Referansar", "Side", "av", "AV "),
    "no": ("Referanser", "Side", "av", "AV "),
    "sv": ("Referenser", "Sida", "av", "AV "),
    "fi": ("Lähteet", "Sivu", "/", "TEKIJÄ "),
    "da": ("Referencer", "Side", "af", "AF "),
    "tr": ("Kaynakça", "Sayfa", "/", "YAZAN "),
    "cs": ("Literatura", "Strana", "z", "OD "),
    "sk": ("Literatúra", "Strana", "z", "OD "),
    "dsb": ("Literatura", "Bok", "z", "WÓD "),
    "hsb": ("Literatura", "Strona", "z", "WOT "),
    "pl": ("Bibliografia", "Strona", "z", "AUTOR "),
    "ro": ("Bibliografie", "Pagina", "din", "DE "),
    "hu": ("Irodalomjegyzék", "Oldal", "/", "SZERZŐ "),
    "hr": ("Literatura", "Stranica", "od", "AUTOR "),
    "sr": ("Литература", "Страница", "од", "АУТОР "),
    "bg": ("Литература", "Страница", "от", "ОТ "),
    "ru": ("Литература", "Страница", "из", "АВТОР "),
    "uk": ("Література", "Сторінка", "з", "АВТОР "),
    "be": ("Літаратура", "Старонка", "з", "АЎТАР "),
}

_ENGLISCHE_MONATE = (
    "January", "February", "March", "April", "May", "June",
    "July", "August", "September", "October", "November", "December",
)


def _apa_standard_datum() -> str:
    """Liefert das aktuelle Datum im APA-Format unabhängig von der System-Locale."""
    heute = datetime.date.today()
    return f"{_ENGLISCHE_MONATE[heute.month - 1]} {heute.day}, {heute.year}"


def _sprach_beschriftungen(sprache: str) -> Tuple[str, str, str, str]:
    """Liefert sprachabhängige Standardtexte für Verzeichnis, Seitenzahl und Autorpräfix."""
    return _SPRACH_BESCHRIFTUNGEN.get(sprache, _SPRACH_BESCHRIFTUNGEN["de"])


def _build_block(literatur_typst: str, eigene_seite: bool) -> str:
    """Fügt das Literaturverzeichnis mit oder ohne Seitenumbruch an den Textkörper an."""
    if not literatur_typst:
        return ""
    if eigene_seite:
        return f"\n#pagebreak()\n{literatur_typst}"
    return f"\n{literatur_typst}"


def _abschnitt_ueberschrift_makro(
    basis_groesse: str,
    zeilenabstand: str,
    zusatz_par: str = "",
) -> str:
    """Erzeugt das gemeinsame Typst-Makro für Abschnittsüberschriften."""
    return f"""#let render_section_heading(
  h_content,
  align_center: true,
  font_attr: none,
  font_size: none,
  above_gap: 2.8em,
  below_gap: 2.8em
) = {{
  let h_align = if align_center {{ center }} else {{ left }}
  let h_size = if font_size != none {{ font_size }} else {{ {basis_groesse} }}
  block(width: 100%, breakable: false, sticky: true, above: above_gap, below: below_gap)[
    #show "_": "_" + sym.zws
    #show "/": "/" + sym.zws
    #align(h_align)[
      #set par(justify: false, leading: {zeilenabstand}{zusatz_par})
      #if font_attr != none [
        #set text(font: font_attr, size: h_size, weight: "bold", hyphenate: false, fill: rgb("#000000"))
        #h_content
      ] else [
        #set text(size: h_size, weight: "bold", hyphenate: false, fill: rgb("#000000"))
        #h_content
      ]
    ]
  ]
}}"""


def _kopfbereich_typst_erstellen(
    profil: FormatProfil,
    dok_titel: str,
    dok_autor: Optional[str],
    dok_datum: Optional[str],
    titel_schrift: str,
    titelgroesse: str,
    autor_praefix: str,
    effektive_sprache: str = "de",
) -> str:
    """Erstellt die formatabhängige Vollbreite-Titelbox für Bericht- und Artikelformate."""
    titel_esc = typst_maskieren(dok_titel, sprache=effektive_sprache)

    if profil.kopf_typ == "artikel_zentriert":
        autor_block = ""
        if dok_autor:
            sauber_a = dok_autor.strip()
            bekannte_praefixe = {w[3].strip().upper() for w in _SPRACH_BESCHRIFTUNGEN.values() if w[3].strip()}
            if not any(sauber_a.upper().startswith(p + " ") for p in bekannte_praefixe):
                sauber_a = f"{autor_praefix}{sauber_a}"
            sauber_a = anfuehrungszeichen_typografisch(sauber_a, sprache=effektive_sprache).upper()
            autor_block = (
                f"\n        #v(2.5mm)\n"
                f'        #block[#text(font: {AUTOR_AKZENT_SCHRIFT}, size: 8.5pt, weight: "regular", tracking: 0.08em, fill: rgb("#000000"))[{typst_maskieren(sauber_a)}]]'
            )
        datum_block = (
            f'\n        #v(1.0mm)\n        #block[#text(size: 8pt, fill: rgb("#000000"))[{typst_maskieren(dok_datum, sprache=effektive_sprache)}]]'
            if dok_datum
            else ""
        )
        return f"""// Vollbreite-Titelbox ohne Trennlinie ({profil.schluessel})
#place(top, scope: "parent", float: true)[
  #block(width: 100%, inset: (bottom: 6.8mm))[
    #show "_": "_" + sym.zws
    #show "/": "/" + sym.zws
    #align(center)[
      #block(width: 100%)[
        #set text(font: {titel_schrift}, size: {titelgroesse}, weight: "bold", hyphenate: false, fill: rgb("#000000"))
        #set par(justify: false, leading: {profil.zeilenabstand})
        #strong[{titel_esc}]
      ]{autor_block}{datum_block}
    ]
  ]
]
"""

    autor_block = ""
    if dok_autor:
        sauber_a = dok_autor.strip()
        m_von = re.match(r"^(?:von|by|por)\s+(.+)$", sauber_a, re.IGNORECASE)
        if m_von and ist_autorenname(m_von.group(1).strip()):
            sauber_a = m_von.group(1).strip()
        autor_block = (
            f'\n        #v(1.4mm)\n'
            f'        #block[#text(style: "italic", weight: "regular", fill: rgb("#000000"))[{typst_maskieren(sauber_a, sprache=effektive_sprache)}]]'
        )

    if dok_datum:
        kopf_inhalt = f"""#grid(
      columns: (1fr, auto),
      gutter: 6mm,
      align: (left + horizon, right + horizon),
      [
        #block(width: 100%)[
          #set text(font: {titel_schrift}, size: {titelgroesse}, weight: "bold", hyphenate: false, fill: rgb("#000000"))
          #set par(justify: false, leading: {profil.zeilenabstand})
          #strong[{titel_esc}]
        ]{autor_block}
      ],
      [
        #text(fill: rgb("#000000"))[{typst_maskieren(dok_datum, sprache=effektive_sprache)}]
      ]
    )"""
    else:
        kopf_inhalt = f"""#align(left)[
      #block(width: 100%)[
        #set text(font: {titel_schrift}, size: {titelgroesse}, weight: "bold", hyphenate: false, fill: rgb("#000000"))
        #set par(justify: false, leading: {profil.zeilenabstand})
        #strong[{titel_esc}]
      ]{autor_block}
    ]"""

    return f"""// Vollbreite-Titelbox ({profil.schluessel})
#place(top, scope: "parent", float: true)[
  #block(width: 100%, inset: (bottom: 2.5mm))[
    #show "_": "_" + sym.zws
    #show "/": "/" + sym.zws
    {kopf_inhalt}
  ]
]
"""


def _inhalt_vorbereiten(
    abs_eingabe: str,
    profil: FormatProfil,
    basisname: str,
    titel: Optional[str],
    autor: Optional[str],
    datum: Optional[str],
    bildunterschrift_groesse: str,
    titel_schrift: str,
    ueberschrift_schrift: Optional[str],
    literatur_aus: bool,
    blocksatz: bool,
) -> Tuple[str, str, Optional[str], Optional[str], List[str], List[str], Optional[str], bool, str, str]:
    """Liest die Text-/Markdown-Datei, trennt Metadaten und konvertiert den Körper nach Typst."""
    datei_titel, datei_autor = titel_und_autor_aus_dateiname(basisname)
    vorgabe_titel = titel or datei_titel or unterstriche_in_titel_ersetzen(basisname)

    with open(abs_eingabe, "r", encoding="utf-8", errors="replace") as f:
        rohtext = f.read()

    standard_datum = _apa_standard_datum() if profil.kopf_typ == "apa_titelseite" else None
    gefundener_titel, gefundener_autor, gefundenes_datum, koerper_zeilen = metadatenvorspann_trennen(
        rohtext,
        vorgabe_autor=autor,
        vorgabe_datum=datum,
        bekannter_titel=vorgabe_titel,
    )

    # metadatenvorspann_trennen liefert bereits den endgültigen Autor und das endgültige Datum
    ziel_autor = gefundener_autor or datei_autor
    dok_datum = gefundenes_datum
    if standard_datum is not None and not dok_datum:
        dok_datum = standard_datum
    dok_titel, dok_autor = titel_und_autor_bereinigen(vorgabe_titel, ziel_autor, ersatz_autor=datei_autor)

    roh_zeilen_orig = rohtext.splitlines()

    def _leerzeile_danach(kandidat: str) -> bool:
        k_norm = kandidat.strip().lower()
        for idx_r, z in enumerate(roh_zeilen_orig[:12]):
            z_s = z.strip().lower()
            if z_s == k_norm:
                return idx_r + 1 < len(roh_zeilen_orig) and not roh_zeilen_orig[idx_r + 1].strip()
        return True

    if gefundener_autor and (not dok_autor or gefundener_autor.lower().strip() != dok_autor.lower().strip()):
        trenner_a = [""] if _leerzeile_danach(gefundener_autor) else []
        koerper_zeilen = [gefundener_autor] + trenner_a + list(koerper_zeilen)
    if gefundener_titel and not titel_stimmt_ueberein(gefundener_titel, dok_titel):
        trenner_t = [""] if _leerzeile_danach(gefundener_titel) else []
        koerper_zeilen = [gefundener_titel] + trenner_t + list(koerper_zeilen)

    hinweis = sprache_aus_dateiname(basisname)
    effektive_sprache = sprache_erkennen(rohtext, profil.standardsprache, dateiname_hinweis=hinweis)

    dok_ordner = os.path.dirname(abs_eingabe)
    koerper_text, urls, explizite_bib, bib_ueberschrift, hat_einzuege = textkoerper_zu_typst(
        koerper_zeilen,
        bildunterschrift_groesse=bildunterschrift_groesse,
        initial_verwenden=profil.initial_aktiv,
        dokument_ordner=dok_ordner,
        titel_schrift=titel_schrift,
        ueberschrift_schrift=ueberschrift_schrift,
        fmt=profil.schluessel,
        literatur_aus=literatur_aus,
        blocksatz=blocksatz,
        sprache=effektive_sprache,
    )

    return (
        koerper_text,
        dok_titel,
        dok_autor,
        dok_datum,
        urls,
        explizite_bib,
        bib_ueberschrift,
        hat_einzuege,
        rohtext,
        effektive_sprache,
    )


def _apa_typst_bauen(
    profil: FormatProfil,
    koerper_text: str,
    dok_titel: str,
    dok_autor: Optional[str],
    dok_datum: Optional[str],
    schrift_angabe: str,
    schriftgroesse_str: str,
    margin_x: str,
    margin_y: str,
    effektive_sprache: str,
    end_blocksatz: bool,
    end_silbentrennung: bool,
    literatur_typst: str,
) -> str:
    """Baut das APA-7-Dokument auf Basis des übergebenen Profils und eventueller Anpassungen."""
    apa_quellen = _build_block(literatur_typst, profil.bib_eigene_seite)
    spalten_direktive = f"#set columns(gutter: {profil.spaltensteg})\n" if profil.spalten > 1 else ""
    makro_block = _abschnitt_ueberschrift_makro(schriftgroesse_str, profil.zeilenabstand, ", first-line-indent: 0pt")

    kosten_direktive, zeilenumbruch_direktive = typst_umbruch_parameter(end_blocksatz, end_silbentrennung)
    silben_zeilen = (
        f",\n  hyphenate: true,\n  costs: {kosten_direktive}"
        if end_silbentrennung
        else ""
    )
    blocksatz_direktive = "true" if end_blocksatz else "false"
    wortabstand_zeile = f"\n  {TYPST_BLOCKSATZ_LIMITS}," if end_blocksatz else ""
    linebreaks_zeile = (
        f'\n  linebreaks: "{zeilenumbruch_direktive}",'
        if (end_blocksatz or end_silbentrennung)
        else ""
    )

    return f"""#show link: set text(fill: rgb("{profil.linkfarbe}"))
#set page(
  paper: "{profil.papier}",
  margin: (x: {margin_x}, top: {margin_y}, bottom: {margin_y}),
  columns: {profil.spalten},
  header: context [
    #align(right)[#text(font: {schrift_angabe}, size: {schriftgroesse_str})[#counter(page).display()]]
  ]
)
{spalten_direktive}#set text(
  font: {schrift_angabe},
  size: {schriftgroesse_str},
  weight: "regular",
  lang: "{effektive_sprache}"{silben_zeilen}
)
#set smartquote(enabled: false)
#set par(
  justify: {blocksatz_direktive},{wortabstand_zeile}{linebreaks_zeile}
  leading: {profil.zeilenabstand},
  spacing: {profil.zeilenabstand},
  first-line-indent: {profil.erstzeilen_einzug}
)

#show heading: it => {{
  set par(leading: {profil.zeilenabstand}, first-line-indent: 0pt)
  it
}}

{makro_block}

// APA 7 Titelseite
#v(72pt)
#align(center)[
  #show "_": "_" + sym.zws
  #show "/": "/" + sym.zws
  #set par(justify: false, leading: {profil.zeilenabstand}, first-line-indent: 0pt)
  #text(weight: "bold", hyphenate: false)[{typst_maskieren(dok_titel, sprache=effektive_sprache)}]
  #v(24pt)
  #text()[{typst_maskieren(dok_autor or "", sprache=effektive_sprache)}]
  #linebreak()
  #text()[{typst_maskieren(dok_datum or "", sprache=effektive_sprache)}]
]

#pagebreak()

#align(center)[
  #show "_": "_" + sym.zws
  #show "/": "/" + sym.zws
  #set par(justify: false, leading: {profil.zeilenabstand}, first-line-indent: 0pt)
  #text(weight: "bold", hyphenate: false)[{typst_maskieren(dok_titel, sprache=effektive_sprache)}]
]
#v(1.2em)

{koerper_text}
{apa_quellen}
"""


def _standard_typst_bauen(
    profil: FormatProfil,
    koerper_text: str,
    dok_titel: str,
    dok_autor: Optional[str],
    dok_datum: Optional[str],
    koerper_schrift: str,
    titel_schrift: str,
    schriftgroesse_str: str,
    titelgroesse: str,
    margin_x: str,
    margin_y: str,
    effektive_sprache: str,
    seite_wort: str,
    von_wort: str,
    autor_praefix: str,
    end_blocksatz: bool,
    end_silbentrennung: bool,
    literatur_typst: str,
) -> str:
    """Baut mehrspaltige Typst-Dokumente (BR, ATK) anhand des Formatprofils auf."""
    spalten_direktive = f"#set columns(gutter: {profil.spaltensteg})\n" if profil.spalten > 1 else ""
    kopfbox = _kopfbereich_typst_erstellen(
        profil=profil,
        dok_titel=dok_titel,
        dok_autor=dok_autor,
        dok_datum=dok_datum,
        titel_schrift=titel_schrift,
        titelgroesse=titelgroesse,
        autor_praefix=autor_praefix,
        effektive_sprache=effektive_sprache,
    )
    blocksatz_direktive = "true" if end_blocksatz else "false"
    trennung_direktive = "true" if end_silbentrennung else "false"
    kosten_direktive, zeilenumbruch_direktive = typst_umbruch_parameter(end_blocksatz, end_silbentrennung)
    wortabstand_grenzen = f"\n  {TYPST_BLOCKSATZ_LIMITS}," if end_blocksatz else ""
    makro_block = _abschnitt_ueberschrift_makro(schriftgroesse_str, profil.zeilenabstand)
    literatur_block = _build_block(literatur_typst, profil.bib_eigene_seite)

    return f"""#import "@preview/droplet:0.3.1": dropcap

#show link: set text(fill: rgb("{profil.linkfarbe}"))
#show link: it => {{
  show ".": "." + sym.zws
  it
}}
#show "_": "_" + sym.zws
#show "/": "/" + sym.zws

#set page(
  paper: "{profil.papier}",
  margin: (x: {margin_x}, top: {margin_y}, bottom: {margin_y}),
  columns: {profil.spalten},
  header: none,
  footer: context {{
    let page_num = counter(page).get().first()
    let total_pages = counter(page).final().first()
    if total_pages > 1 [
      #align(center)[
        #text(size: 8.5pt, fill: rgb("#000000"))[{seite_wort} #page_num {von_wort} #total_pages]
      ]
    ]
  }}
)

{spalten_direktive}#set text(
  font: {koerper_schrift},
  size: {schriftgroesse_str},
  weight: "regular",
  lang: "{effektive_sprache}",
  hyphenate: {trennung_direktive},
  costs: {kosten_direktive}
)
#set smartquote(enabled: false)

#set par(
  justify: {blocksatz_direktive},{wortabstand_grenzen}
  leading: {profil.zeilenabstand},
  spacing: {profil.zeilenabstand},
  first-line-indent: {profil.erstzeilen_einzug},
  linebreaks: "{zeilenumbruch_direktive}"
)

#show heading: it => {{
  set par(leading: {profil.zeilenabstand})
  it
}}

{makro_block}

{kopfbox}
{koerper_text}
{literatur_block}
"""


def dokument_typst_erzeugen(
    eingabepfad: str,
    fmt: Optional[str] = None,
    titel: Optional[str] = None,
    autor: Optional[str] = None,
    datum: Optional[str] = None,
    schriftgroesse: Optional[float] = None,
    schrift_arg: Optional[str] = None,
    raender: Optional[str] = None,
    linksbuendig: Optional[bool] = None,
    silbentrennung: Optional[bool] = None,
    literatur_aus: Optional[bool] = None,
) -> str:
    """Erzeugt den vollständigen Typst-Quelltext für jedes Format (-BR, -ATK, -APA oder Benutzerformat)."""
    profil, vorgaben, _ = format_konfiguration_aufloesen(fmt)
    eff_groesse = schriftgroesse if schriftgroesse is not None else vorgaben.get("schriftgroesse")
    eff_schrift = schrift_arg if schrift_arg is not None else vorgaben.get("schrift")
    eff_raender = raender if raender is not None else vorgaben.get("raender")
    eff_linksbuendig = linksbuendig if linksbuendig is not None else vorgaben.get("linksbuendig")
    eff_silbentrennung = silbentrennung if silbentrennung is not None else vorgaben.get("silbentrennung")
    eff_literatur_aus = bool(literatur_aus) if literatur_aus is not None else bool(vorgaben.get("literatur_aus", False))

    abs_eingabe = os.path.abspath(eingabepfad)
    basisname = os.path.splitext(os.path.basename(abs_eingabe))[0]

    basis_pt = max(6.0, min(float(eff_groesse), 12.0)) if eff_groesse is not None else profil.schriftgroesse_pt
    schriftgroesse_str = f"{basis_pt:g}pt"
    titelgroesse = f"{basis_pt + profil.titelgroesse_offset_pt:g}pt"
    bib_titelgroesse = f"{basis_pt + profil.bib_titelgroesse_offset_pt:g}pt"
    bildunterschrift_groesse = f"{max(basis_pt - profil.bildunterschrift_abzug_pt, 6.0):g}pt"

    koerper_schrift, _ = schriftart_aufloesen(eff_schrift, profil.schluessel)
    titel_schrift = koerper_schrift
    ueberschrift_schrift = koerper_schrift if profil.ueberschrift_mit_koerperschrift else None
    end_blocksatz = profil.blocksatz if eff_linksbuendig is None else (not eff_linksbuendig)

    (
        koerper_text,
        dok_titel,
        dok_autor,
        dok_datum,
        urls,
        explizite_bib,
        bib_ueberschrift,
        hat_einzuege,
        rohtext,
        effektive_sprache,
    ) = _inhalt_vorbereiten(
        abs_eingabe=abs_eingabe,
        profil=profil,
        basisname=basisname,
        titel=titel,
        autor=autor,
        datum=datum,
        bildunterschrift_groesse=bildunterschrift_groesse,
        titel_schrift=titel_schrift,
        ueberschrift_schrift=ueberschrift_schrift,
        literatur_aus=eff_literatur_aus,
        blocksatz=end_blocksatz,
    )

    margin_x, margin_y = _raender_aufloesen(profil, eff_raender)
    standard_bib_titel, seite_wort, von_wort, autor_praefix = _sprach_beschriftungen(effektive_sprache)
    end_bib_titel = bib_ueberschrift or standard_bib_titel

    if eff_silbentrennung is not None:
        end_silbentrennung = bool(eff_silbentrennung)
    elif eff_linksbuendig is True:
        # Im Flattersatz (-F) bleibt Silbentrennung deaktiviert, sofern nicht -S erzwungen wird.
        end_silbentrennung = False
    else:
        end_silbentrennung = profil.silbentrennung

    literatur_typst = (
        ""
        if eff_literatur_aus
        else literaturverzeichnis_typst(
            urls=urls,
            explizite_eintraege=explizite_bib,
            bib_titel=end_bib_titel,
            schrift_angabe=koerper_schrift,
            schriftgroesse=schriftgroesse_str,
            titelgroesse=bib_titelgroesse,
            kontext_text=rohtext,
            haengender_einzug=profil.bib_haengender_einzug,
            zeilenabstand=profil.zeilenabstand,
            koerper_einzug_nutzen=(hat_einzuege if profil.kopf_typ != "apa_titelseite" else False),
            titel_schrift=titel_schrift,
            fmt=profil.schluessel,
            blocksatz=end_blocksatz,
            silbentrennung=end_silbentrennung,
            sprache=effektive_sprache,
        )
    )

    if profil.kopf_typ == "apa_titelseite":
        return _apa_typst_bauen(
            profil=profil,
            koerper_text=koerper_text,
            dok_titel=dok_titel,
            dok_autor=dok_autor,
            dok_datum=dok_datum,
            schrift_angabe=koerper_schrift,
            schriftgroesse_str=schriftgroesse_str,
            margin_x=margin_x,
            margin_y=margin_y,
            effektive_sprache=effektive_sprache,
            end_blocksatz=end_blocksatz,
            end_silbentrennung=end_silbentrennung,
            literatur_typst=literatur_typst,
        )

    return _standard_typst_bauen(
        profil=profil,
        koerper_text=koerper_text,
        dok_titel=dok_titel,
        dok_autor=dok_autor,
        dok_datum=dok_datum,
        koerper_schrift=koerper_schrift,
        titel_schrift=titel_schrift,
        schriftgroesse_str=schriftgroesse_str,
        titelgroesse=titelgroesse,
        margin_x=margin_x,
        margin_y=margin_y,
        effektive_sprache=effektive_sprache,
        seite_wort=seite_wort,
        von_wort=von_wort,
        autor_praefix=autor_praefix,
        end_blocksatz=end_blocksatz,
        end_silbentrennung=end_silbentrennung,
        literatur_typst=literatur_typst,
    )
