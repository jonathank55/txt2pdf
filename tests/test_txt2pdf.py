# -*- coding: utf-8 -*-
"""Umfassende Testsuite für alle Module von txt2pdf."""

import contextlib
import io
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tarfile
import tempfile
import unittest
from unittest import mock
import urllib.parse
import zlib

# Stellt sicher, dass das Paket über den Programmordner importiert werden kann.
PROGRAMM_ORDNER = os.path.dirname(os.path.dirname(os.path.realpath(__file__)))
if PROGRAMM_ORDNER not in sys.path:
    sys.path.insert(0, PROGRAMM_ORDNER)

from module.befehlszeile import (
    argumente_normalisieren,
    datei_umwandeln,
    hauptprogramm,
)
from module.dokument_bauer import apa_typst_erzeugen, standard_typst_erzeugen
from module.konfiguration import FORMAT_PROFILE, PAKETE_ORDNER, SCHRIFTARTEN_ORDNER, STANDARD_FORMAT
from module.markdown_typst import (
    bildpfad_aufloesen,
    inhalt_zu_typst,
    textkoerper_zu_typst,
)
from module.rtf_leser import rtf_zu_typst
from module.schriftarten import SCHRIFTARTEN_KATALOG, schriftart_aufloesen, schriften_sicherstellen
from module.textanalyse import (
    isbns_extrahieren,
    ist_apa_zitat,
    ist_autorenname,
    ist_einzelner_satz,
    sprachcode_fuer_typst,
    sprache_aus_dateiname,
    sprache_erkennen,
    titel_stimmt_ueberein,
    titel_und_autor_aus_dateiname,
    titel_und_autor_bereinigen,
    unterstriche_in_titel_ersetzen,
)
from module.typst_ausfuehrung import typst_kompilieren
from module.web_metadaten import (
    AKTUELLE_CACHE_VERSION,
    ist_generischer_titel,
    ist_organisationsname,
    jahr_aus_wert,
    titel_aus_url_pfad,
)
from module.zitate import (
    _html_metadaten_extrahieren,
    autoren_eintraege_nach_apa,
    autorenname_nach_apa,
    link_untersuchen,
    zitat_nach_apa7,
)


def _gueltiges_test_png_schreiben(zielpfad: str) -> None:
    """Erzeugt eine gültige 2x2-PNG-Bilddatei ohne externe Abhängigkeiten."""

    def _chunk(typ: bytes, daten: bytes) -> bytes:
        return (
            struct.pack(">I", len(daten))
            + typ
            + daten
            + struct.pack(">I", zlib.crc32(typ + daten) & 0xFFFFFFFF)
        )

    signatur = b"\x89PNG\r\n\x1a\n"
    ihdr = _chunk(b"IHDR", struct.pack(">IIBBBBB", 2, 2, 8, 2, 0, 0, 0))
    rohzeilen = b"\x00\xff\x00\x00\x00\xff\x00\x00\x00\x00\xff\x00\x00\xff"
    idat = _chunk(b"IDAT", zlib.compress(rohzeilen))
    iend = _chunk(b"IEND", b"")
    with open(zielpfad, "wb") as f:
        f.write(signatur + ihdr + idat + iend)


class TestBefehlszeile(unittest.TestCase):
    """Prüft die Argument-Normalisierung, Hilfeausgabe und Schriftenübersicht."""

    def test_argumente_normalisieren_mehrwort_schrift_und_dateipfad(self):
        with tempfile.TemporaryDirectory() as tmp:
            datei = os.path.join(tmp, "Mein Aufsatz (EN).txt")
            with open(datei, "w", encoding="utf-8") as f:
                f.write("Inhalt")
            args = argumente_normalisieren(["-z", "Open", "Sans", "--format=br2", datei])
            self.assertEqual(args, ["-z", "Open Sans", "--format", "br2", datei])

    def test_argumente_normalisieren_unquotierte_woerter(self):
        args = argumente_normalisieren(["-f", "atk1", "Langer", "Dateiname.txt"])
        self.assertEqual(args, ["-f", "atk1", "Langer Dateiname.txt"])

    def test_hilfe_und_schriftarten_ausgabe(self):
        puffer_hilfe = io.StringIO()
        with contextlib.redirect_stdout(puffer_hilfe):
            code = hauptprogramm(["--help"])
        self.assertEqual(code, 0)
        self.assertIn("Verwendung: txt2pdf", puffer_hilfe.getvalue())
        self.assertIn("Formate (-f):", puffer_hilfe.getvalue())
        self.assertIn("br3", puffer_hilfe.getvalue())
        self.assertIn("--flattersatz", puffer_hilfe.getvalue())
        self.assertNotIn("--links", puffer_hilfe.getvalue())

        args_flatter = argumente_normalisieren(["-f", "br2", "--flattersatz", "datei.txt"])
        self.assertEqual(args_flatter, ["-f", "br2", "--flattersatz", "datei.txt"])

        self.assertIn("-l, --literatur-aus", puffer_hilfe.getvalue())
        self.assertIn("-L, --sprache", puffer_hilfe.getvalue())
        args_lit = argumente_normalisieren(["-l", "-L", "en", "datei.txt"])
        self.assertEqual(args_lit, ["-l", "-L", "en", "datei.txt"])

        puffer_schriften = io.StringIO()
        with contextlib.redirect_stdout(puffer_schriften):
            code_s = hauptprogramm(["--schriftarten"])
        self.assertEqual(code_s, 0)
        self.assertIn("Faustina", puffer_schriften.getvalue())
        self.assertIn("Tinos", puffer_schriften.getvalue())


class TestTextanalyse(unittest.TestCase):
    """Prüft Titel-/Autorenerkennung, Überschriften-Heuristik, ISBNs und APA-Erkennung."""

    def test_dateiname_mit_sprachzusatz_en(self):
        titel, autor = titel_und_autor_aus_dateiname(
            "Career Event Essay - Jonathan Klatchko (EN)"
        )
        self.assertEqual(titel, "Career Event Essay")
        self.assertEqual(autor, "Jonathan Klatchko")

    def test_dateiname_mit_langversion_und_autor_am_anfang(self):
        titel, autor = titel_und_autor_aus_dateiname(
            "Max Mustermann - Künstliche Intelligenz im Alltag - Langversion"
        )
        self.assertEqual(autor, "Max Mustermann")
        self.assertEqual(titel, "Künstliche Intelligenz im Alltag")

    def test_unterstriche_im_dateinamen_als_titel_durch_leerzeichen_ersetzt(self):
        self.assertEqual(unterstriche_in_titel_ersetzen("Mein_Toller_Aufsatz"), "Mein Toller Aufsatz")
        titel, autor = titel_und_autor_aus_dateiname("Gift_im_Milchzahn_-_Jonathan_Klatchko_(EN)")
        self.assertEqual(titel, "Gift im Milchzahn")
        self.assertEqual(autor, "Jonathan Klatchko")

        titel2, autor2 = titel_und_autor_aus_dateiname("Max_Mustermann_-_KI_im_Alltag_-_Langversion")
        self.assertEqual(titel2, "KI im Alltag")
        self.assertEqual(autor2, "Max Mustermann")

        self.assertTrue(titel_stimmt_ueberein("# Design_Rationale", "Design Rationale"))

    def test_titel_und_autor_bereinigen_entfernt_vertauschung_und_doppelung(self):
        titel, autor = titel_und_autor_bereinigen(
            "Jonathan Klatchko", "Career Event Essay (EN)"
        )
        self.assertEqual(titel, "Career Event Essay")
        self.assertEqual(autor, "Jonathan Klatchko")

        titel2, autor2 = titel_und_autor_bereinigen(
            "Aufsatz: Finanzmärkte - Max Mustermann", "Max Mustermann"
        )
        self.assertEqual(titel2, "Finanzmärkte")
        self.assertEqual(autor2, "Max Mustermann")

        titel3, autor3 = titel_und_autor_bereinigen(
            "Design Rationale: Los Angeles Restaurant Location",
            "Group 7: Aby Tibesar-Magassa, Jonathan Klatchko, Ralph Huizar",
        )
        self.assertEqual(titel3, "Design Rationale: Los Angeles Restaurant Location")
        self.assertEqual(autor3, "Group 7: Aby Tibesar-Magassa, Jonathan Klatchko, Ralph Huizar")

    def test_ist_autorenname_faelle(self):
        self.assertTrue(ist_autorenname("Jonathan Klatchko"))
        self.assertTrue(ist_autorenname("von Anna-Lena Meyer"))
        self.assertFalse(ist_autorenname("EN"))
        self.assertFalse(ist_autorenname("EINLEITUNG"))
        self.assertFalse(ist_autorenname("Dies ist ein ganzer Satz."))

    def test_ist_einzelner_satz(self):
        self.assertTrue(ist_einzelner_satz("Dies ist ein kurzer Satz."))
        self.assertTrue(ist_einzelner_satz("Siehe z. B. Abschnitt 2."))
        self.assertFalse(ist_einzelner_satz("Erster Satz. Zweiter Satz."))

    def test_isbn_und_apa_zitat(self):
        gefundene = isbns_extrahieren("Quelle: ISBN 978-3-16-148410-0 und 0-306-40615-2.")
        self.assertIn("9783161484100", gefundene)
        self.assertIn("0306406152", gefundene)
        self.assertTrue(
            ist_apa_zitat(
                "Müller, A. (2023). Klimawandel in Europa. https://example.org/studie"
            )
        )
        self.assertFalse(ist_apa_zitat("Ein normaler Satz ohne Quellenangabe."))

    def test_sprache_erkennen_kurze_texte_dateiname_und_apa(self):
        self.assertEqual(
            sprache_erkennen("The quick report is for all teams and projects."),
            "en",
        )
        self.assertEqual(
            sprache_erkennen("El informe para los estudiantes sobre una nueva obra."),
            "es",
        )
        self.assertEqual(
            sprache_erkennen("Le rapport pour les équipes et une analyse claire."),
            "fr",
        )
        # Auch bei englischer APA-Voreinstellung muss deutscher Text erkannt werden.
        self.assertEqual(
            sprache_erkennen(
                "Dieser kurze Absatz zeigt die Entwicklung in der Praxis.",
                vorgegeben="en",
            ),
            "de",
        )
        self.assertEqual(sprache_aus_dateiname("Aufsatz - Autor (EN).txt"), "en")
        self.assertEqual(sprache_aus_dateiname("Bericht [FR].rtf"), "fr")
        self.assertEqual(
            sprache_erkennen(
                "Text 123",
                vorgegeben="de",
                dateiname_hinweis="Aufsatz (EN).txt",
            ),
            "en",
        )
        self.assertEqual(sprache_erkennen("Text 123", vorgegeben="es"), "es")
        self.assertEqual(sprachcode_fuer_typst("EN-US"), "en")
        self.assertEqual(sprachcode_fuer_typst("EN-GB"), "en")
        self.assertEqual(sprachcode_fuer_typst("PT-BR"), "pt")
        self.assertEqual(sprachcode_fuer_typst("deu"), "de")
        self.assertEqual(sprachcode_fuer_typst(None, standard="de"), "de")


class TestMarkdownUndTextkoerper(unittest.TestCase):
    """Prüft Markdown-Übersetzung, Bildauflösung und Regressionen im Fließtext."""

    def test_inhalt_zu_typst_sonderzeichen_und_links(self):
        ausgabe = inhalt_zu_typst(
            'Kosten #1 [A] @2 $3 & **Fett** _Kursiv_ `code("x")` [Klick](https://example.org/a"b) und (siehe [Wiki](https://de.wikipedia.org/wiki/Test_(1))).'
        )
        self.assertIn(r"\#", ausgabe)
        self.assertIn(r"\[", ausgabe)
        self.assertIn("#strong[Fett]", ausgabe)
        self.assertIn("#emph[Kursiv]", ausgabe)
        self.assertIn('#link("https://example.org/a\\"b")[Klick]', ausgabe)
        self.assertIn('#link("https://de.wikipedia.org/wiki/Test_(1)")[Wiki]', ausgabe)

    def test_bildpfad_aufloesen_vorhanden_und_fehlend(self):
        with tempfile.TemporaryDirectory() as tmp:
            bilder_ordner = os.path.join(tmp, "Bilder")
            os.makedirs(bilder_ordner, exist_ok=True)
            echtes_bild = os.path.join(bilder_ordner, "beispiel.png")
            _gueltiges_test_png_schreiben(echtes_bild)

            aufgeloest = bildpfad_aufloesen(
                "/Users/alt/Documents/beispiel.png", dokument_ordner=tmp
            )
            self.assertEqual(aufgeloest, os.path.abspath(echtes_bild))
            self.assertIsNone(
                bildpfad_aufloesen("/Users/alt/Documents/nicht_da.jpg", dokument_ordner=tmp)
            )

    def test_url_im_fliesstext_verschluckt_keinen_nachfolgenden_text(self):
        zeilen = [
            "# Überschrift Eins",
            "",
            "Erster Absatz vor der Quelle.",
            "",
            "https://example.org/bericht",
            "",
            "Zweiter Absatz nach der URL muss vollständig erhalten bleiben.",
            "",
            "| Spalte A | Spalte B |",
            "| :--- | ---: |",
            "| Wert 1 | 42 |",
            "",
            "Dritter Absatz nach der Tabelle.",
        ]
        typst_body, urls, bib_eintraege, _, hat_einzuege = textkoerper_zu_typst(
            zeilen, fmt="atk2"
        )
        self.assertIn("Zweiter Absatz nach der URL muss vollständig erhalten bleiben.", typst_body)
        self.assertIn("Dritter Absatz nach der Tabelle.", typst_body)
        self.assertIn("#table(", typst_body)
        self.assertIn("https://example.org/bericht", urls)
        self.assertEqual(bib_eintraege, ["https://example.org/bericht"])
        self.assertFalse(hat_einzuege)

    def test_nummerierte_listen_ohne_doppelte_nummerierung(self):
        zeilen = [
            "1. Erster Listenpunkt mit mehreren Sätzen. Zweiter Satz.",
            "2. Zweiter Listenpunkt mit mehreren Sätzen. Zweiter Satz.",
            "3) Dritter Listenpunkt mit Klammer.",
            "",
            "- Erster Stichpunkt",
            "* Zweiter Stichpunkt",
        ]
        typst_body, _, _, _, _ = textkoerper_zu_typst(zeilen, fmt="atk2")
        self.assertIn("+ Erster Listenpunkt", typst_body)
        self.assertIn("+ Zweiter Listenpunkt", typst_body)
        self.assertIn("+ Dritter Listenpunkt", typst_body)
        self.assertNotIn("+ 1.", typst_body)
        self.assertNotIn("+ 2.", typst_body)
        self.assertNotIn("+ 3)", typst_body)
        self.assertIn("- Erster Stichpunkt", typst_body)
        self.assertIn("- Zweiter Stichpunkt", typst_body)
        self.assertNotIn("- - ", typst_body)
        self.assertNotIn("- * ", typst_body)


class TestRtfLeser(unittest.TestCase):
    """Prüft die Konvertierung von RTF-Dokumenten in reinem Python."""

    def test_rtf_mit_umlauten_auszeichnungen_und_tabelle(self):
        rtf_quelltext = (
            r"{\rtf1\ansi\ansicpg1252\deff0"
            r"{\fonttbl{\f0\fnil\fcharset0 Helvetica;}}"
            r"\pard\qc\b Dokumenttitel mit \'dcmlauten\b0\par"
            r"\pard\ql Erster Absatz mit \i Kursiv\i0 , \ul Unterstrichen\ulnone  und \'e4\'f6\'fc\'df.\par"
            r"\trowd\cellx2000\cellx4000\pard\intbl Kopf A\cell Kopf B\cell\row"
            r"\trowd\cellx2000\cellx4000\pard\intbl Wert 1\cell Wert 2\cell\row"
            r"}"
        )
        with tempfile.TemporaryDirectory() as tmp:
            rtf_pfad = os.path.join(tmp, "test.rtf")
            with open(rtf_pfad, "wb") as f:
                f.write(rtf_quelltext.encode("latin1"))

            inhalt, urls, titel, autor, datum, bib, _, _ = rtf_zu_typst(
                rtf_pfad,
                erwarteter_titel="Dokumenttitel mit Ümlauten",
                erwarteter_autor="Max Mustermann",
                titel_schrift='("Faustina", "PT Serif")',
                fmt="atk2",
            )
            self.assertIn("Kursiv", inhalt)
            self.assertIn("#emph[Kursiv]", inhalt)
            self.assertIn("#underline[Unterstrichen]", inhalt)
            self.assertIn("äöüß", inhalt)
            self.assertIn("#table(", inhalt)
            self.assertEqual(urls, [])
            self.assertEqual(bib, [])

            pdf_pfad = os.path.join(tmp, "test.pdf")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                ok = datei_umwandeln(eingabepfad=rtf_pfad, ausgabepfad=pdf_pfad)
            self.assertTrue(ok)
            self.assertTrue(os.path.isfile(pdf_pfad))


class TestSchriftartenUndOfflineTypst(unittest.TestCase):
    """Prüft alle lokal hinterlegten Schriftarten und die Offline-Kompilierung aller Formate."""

    def test_alle_schriftarten_physisch_vorhanden(self):
        self.assertTrue(os.path.isdir(SCHRIFTARTEN_ORDNER))
        self.assertTrue(os.path.isdir(PAKETE_ORDNER))
        for schluessel, eintrag in SCHRIFTARTEN_KATALOG.items():
            unterordner, _, dateien = eintrag["quelle"]  # type: ignore[misc]
            for datei in dateien:
                pfad = os.path.join(SCHRIFTARTEN_ORDNER, unterordner, datei)
                self.assertTrue(
                    os.path.isfile(pfad),
                    f"Schriftdatei für '{schluessel}' fehlt: {pfad}",
                )

    def test_alle_formate_kompilieren_offline_mit_bild(self):
        text = (
            "Career Event Essay\n"
            "Jonathan Klatchko\n"
            "14. November 2026\n\n"
            "Erster Absatz beginnt mit einem echten Buchstaben, damit das Initial sauber funktioniert. "
            "Dieser Satz enthält **Fettdruck**, _Kursivschrift_ und ein echtes Leerzeichen.\n\n"
            "Zwischenüberschrift\n\n"
            "Zweiter Absatz mit ausreichend Fließtext für Spaltensatz, Silbentrennung und Randabstände. "
            "Außerdem prüfen wir eine eingebundene Abbildung und eine saubere Aufzählung:\n\n"
            "- Punkt eins\n"
            "- Punkt zwei\n\n"
            "beispiel.png\n\n"
            "/nicht/vorhanden/alt_macos_bild.jpg\n"
        )

        with tempfile.TemporaryDirectory() as tmp:
            bild_pfad = os.path.join(tmp, "beispiel.png")
            _gueltiges_test_png_schreiben(bild_pfad)

            txt_pfad = os.path.join(tmp, "Aufsatz - Jonathan Klatchko (EN).txt")
            with open(txt_pfad, "w", encoding="utf-8") as f:
                f.write(text)

            alter_cache = os.environ.get("TYPST_PACKAGE_CACHE_PATH")
            leerer_cache = os.path.join(tmp, "leerer_paketcache")
            os.makedirs(leerer_cache, exist_ok=True)
            os.environ["TYPST_PACKAGE_CACHE_PATH"] = leerer_cache
            try:
                for fmt in FORMAT_PROFILE:
                    pdf_pfad = os.path.join(tmp, f"ausgabe_{fmt}.pdf")
                    puffer_out = io.StringIO()
                    puffer_err = io.StringIO()
                    with contextlib.redirect_stdout(puffer_out), contextlib.redirect_stderr(puffer_err):
                        ok = datei_umwandeln(
                            eingabepfad=txt_pfad,
                            ausgabepfad=pdf_pfad,
                            format_vorgabe=fmt,
                        )
                    self.assertTrue(
                        ok,
                        f"Format '{fmt}' fehlgeschlagen:\nSTDOUT:\n{puffer_out.getvalue()}\nSTDERR:\n{puffer_err.getvalue()}",
                    )
                    self.assertTrue(os.path.isfile(pdf_pfad))
                    self.assertGreater(os.path.getsize(pdf_pfad), 1000)
            finally:
                if alter_cache is None:
                    os.environ.pop("TYPST_PACKAGE_CACHE_PATH", None)
                else:
                    os.environ["TYPST_PACKAGE_CACHE_PATH"] = alter_cache

    def test_silbentrennung_einspaltig_flattersatz_rtf_und_apa(self):
        def _trennungen_im_pdf(pdf_pfad: str) -> int:
            ergebnis = subprocess.run(
                ["pdftotext", "-bbox", pdf_pfad, "-"],
                capture_output=True,
                text=True,
                check=True,
            )
            return len(
                re.findall(r"<word[^>]*>[^<]*\xad[^<]*</word>", ergebnis.stdout)
            )

        englischer_text = (
            "Internationalization Report\n\n"
            + " ".join(
                [
                    "Comprehensive organizational internationalization and telecommunications "
                    "infrastructure require extraordinary administrative responsibilities "
                    "across environmental transportation networks and scientific institutions."
                ]
                * 12
            )
        )
        deutscher_text = (
            "Verwaltungsvereinfachung in der Praxis\n\n"
            + " ".join(
                [
                    "Das Bundesverfassungsgericht betont das Verantwortungsbewusstsein "
                    "öffentlicher Arbeitsgemeinschaften bei Infrastrukturmaßnahmen und "
                    "der wissenschaftlichen Informationsverarbeitung in der Bundesrepublik."
                ]
                * 12
            )
        )

        with tempfile.TemporaryDirectory() as tmp:
            en_txt = os.path.join(tmp, "bericht_en.txt")
            de_txt = os.path.join(tmp, "bericht_de.txt")
            en_rtf = os.path.join(tmp, "bericht_en.rtf")
            with open(en_txt, "w", encoding="utf-8") as f:
                f.write(englischer_text)
            with open(de_txt, "w", encoding="utf-8") as f:
                f.write(deutscher_text)
            with open(en_rtf, "w", encoding="utf-8") as f:
                f.write(
                    "{\\rtf1\\ansi\\deff0\n"
                    "{\\fonttbl{\\f0 Times New Roman;}}\n"
                    "\\f0\\fs24 Internationalization Report\\par\n"
                    "Comprehensive organizational internationalization and "
                    "telecommunications infrastructure are essential for all teams "
                    "across environmental transportation networks.\\par\n}"
                )

            typst_en = standard_typst_erzeugen(en_txt, "br1")
            self.assertIn('lang: "en"', typst_en)
            self.assertIn("costs: (hyphenation: 5%, orphan: 150%, widow: 150%)", typst_en)

            typst_de = standard_typst_erzeugen(
                de_txt, "br1", initial_verwenden=True
            )
            self.assertIn('lang: "de"', typst_de)
            self.assertIn("justify: auto,", typst_de)

            typst_rtf = standard_typst_erzeugen(en_rtf, "br1")
            self.assertIn('lang: "en"', typst_rtf)

            de_apa_txt = os.path.join(tmp, "bericht_apa_de.txt")
            with open(de_apa_txt, "w", encoding="utf-8") as f:
                f.write(
                    deutscher_text
                    + "\n\nMüller, A. (2023). Klimawandel in Europa. "
                    "Zeitschrift für Praxis, 12(3), 45–60.\n"
                )
            typst_apa = apa_typst_erzeugen(de_apa_txt)
            self.assertIn('lang: "de"', typst_apa)
            self.assertIn("Literaturverzeichnis", typst_apa)

            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                typst_ziel = standard_typst_erzeugen(
                    de_txt, "br1", zielsprache="EN-US"
                )
            self.assertIn('lang: "en"', typst_ziel)
            self.assertNotIn('lang: "en-us"', typst_ziel)

            ziel_pdf = os.path.join(tmp, "ziel_en_us.pdf")
            puffer_out = io.StringIO()
            puffer_err = io.StringIO()
            with contextlib.redirect_stdout(puffer_out), contextlib.redirect_stderr(puffer_err):
                fehler = typst_kompilieren(typst_ziel, ziel_pdf)
            self.assertIsNone(
                fehler,
                f"Typst-Kompilierung mit EN-US fehlgeschlagen: {fehler}\n{puffer_out.getvalue()}\n{puffer_err.getvalue()}",
            )
            self.assertTrue(os.path.isfile(ziel_pdf))

            hat_pdftotext = shutil.which("pdftotext") is not None
            pruefungen = [
                (en_txt, "br1", False, "en_br1_blocksatz"),
                (en_txt, "br1", True, "en_br1_flattersatz"),
                (de_txt, "atk2", False, "de_atk2_blocksatz"),
                (de_txt, "br1", False, "de_br1_blocksatz"),
                (de_txt, "br1", True, "de_br1_flattersatz"),
            ]
            for eingabe, fmt, links, name in pruefungen:
                pdf_pfad = os.path.join(tmp, f"{name}.pdf")
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    ok = datei_umwandeln(
                        eingabepfad=eingabe,
                        ausgabepfad=pdf_pfad,
                        format_vorgabe=fmt,
                        linksbuendig=links,
                    )
                self.assertTrue(ok, f"Umwandlung für '{name}' fehlgeschlagen")
                if hat_pdftotext:
                    anzahl = _trennungen_im_pdf(pdf_pfad)
                    self.assertGreater(
                        anzahl,
                        0,
                        f"Keine Silbentrennung im erzeugten PDF '{name}' gefunden",
                    )

    def test_br3_format_und_br2_standardformat_flattersatz_ohne_silbentrennung(self):
        self.assertEqual(STANDARD_FORMAT, "br2")
        self.assertIn("br3", FORMAT_PROFILE)
        profil = FORMAT_PROFILE["br3"]
        self.assertEqual(profil["spalten"], 2)
        self.assertEqual(profil["standard_raender"], "g")
        self.assertFalse(profil["blocksatz"])
        self.assertFalse(profil["silbentrennung"])

        schrift_spec, anzeigename = schriftart_aufloesen("Libre Serif")
        self.assertEqual(anzeigename, "Liberation Serif")
        self.assertIn("Liberation Serif", schrift_spec)

        text = (
            "Comprehensive organizational internationalization and telecommunications "
            "infrastructure require extraordinary administrative responsibilities "
            "across environmental transportation networks and scientific institutions.\n\n"
            "Section Heading\n\n"
            "Further analytical evaluations demonstrate that neighborhood dynamics "
            "and commercial real estate decisions depend on long-term stability.\n\n"
            "Sources\n\n"
            "Müller, A. (2023). Klimawandel in Europa. https://example.org/studie\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            txt_pfad = os.path.join(tmp, "design_rationale.txt")
            with open(txt_pfad, "w", encoding="utf-8") as f:
                f.write(text)

            typst_br3 = standard_typst_erzeugen(
                txt_pfad,
                "br3",
                titel="Design Rationale: Los Angeles Restaurant Location",
                autor="Group 7: Aby Tibesar-Magassa, Jonathan Klatchko, Ralph Huizar",
            )
            self.assertIn('"Liberation Serif"', typst_br3)
            self.assertIn("columns: 2", typst_br3)
            self.assertIn("margin: (x: 22mm, top: 24mm, bottom: 24mm)", typst_br3)
            self.assertIn("hyphenate: false", typst_br3)
            self.assertIn("justify: false", typst_br3)
            self.assertIn('linebreaks: "simple"', typst_br3)
            self.assertIn("1 zentrierte Zeile ganz oben, br3", typst_br3)
            self.assertIn('#show link: set text(fill: rgb("#0b57d0"))', typst_br3)
            self.assertIn("above_gap: 2.0em, below_gap: 1.0em", typst_br3)
            self.assertNotIn("justify: true", typst_br3)
            self.assertNotIn("hyphenate: true", typst_br3)

            typst_apa = apa_typst_erzeugen(txt_pfad)
            self.assertTrue(typst_apa.startswith('#show link: set text(fill: rgb("#000000"))'))

            typst_br3_blocksatz = standard_typst_erzeugen(
                txt_pfad,
                "br3",
                linksbuendig=False,
                silbentrennung=True,
            )
            self.assertIn("justify: true", typst_br3_blocksatz)
            self.assertIn("hyphenate: true", typst_br3_blocksatz)
            self.assertIn('linebreaks: "optimized"', typst_br3_blocksatz)

            pdf_pfad = os.path.join(tmp, "format_br3.pdf")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                ok = datei_umwandeln(
                    eingabepfad=txt_pfad,
                    ausgabepfad=pdf_pfad,
                    format_vorgabe="br3",
                    titel="Design Rationale: Los Angeles Restaurant Location",
                    autor="Group 7: Aby Tibesar-Magassa, Jonathan Klatchko, Ralph Huizar",
                )
            self.assertTrue(ok)
            self.assertTrue(os.path.isfile(pdf_pfad))

            # Prüfe zusätzlich, dass ohne -f das Standardformat br2 (12pt) verwendet wird.
            self.assertEqual(FORMAT_PROFILE["br2"]["schriftgroesse_pt"], 12.0)
            typst_standard = standard_typst_erzeugen(txt_pfad, STANDARD_FORMAT)
            self.assertIn('"PT Serif"', typst_standard)
            self.assertIn("size: 12pt,", typst_standard)

            if shutil.which("pdftotext"):
                erg = subprocess.run(
                    ["pdftotext", "-bbox", pdf_pfad, "-"],
                    capture_output=True,
                    text=True,
                    check=True,
                )
                self.assertEqual(
                    len(re.findall(r"<word[^>]*>[^<]*\xad[^<]*</word>", erg.stdout)),
                    0,
                    "In br3 darf keine automatische Silbentrennung stattfinden",
                )

    def test_rtf_br3_titelformat(self):
        rtf_quelltext = (
            r"{\rtf1\ansi\ansicpg1252\deff0"
            r"{\fonttbl{\f0\fnil\fcharset0 Times New Roman;}}"
            r"\pard\qc\b Design Rationale\b0\par"
            r"\pard\qc Group 7\par"
            r"\pard\ql Erster Absatz im Berichtsformat.\par"
            r"}"
        )
        with tempfile.TemporaryDirectory() as tmp:
            rtf_pfad = os.path.join(tmp, "test_br3.rtf")
            with open(rtf_pfad, "wb") as f:
                f.write(rtf_quelltext.encode("latin1"))

            inhalt, _, _, _, _, _, _, _ = rtf_zu_typst(
                rtf_pfad,
                erwarteter_titel="Design Rationale",
                erwarteter_autor="Group 7",
                fmt="br3",
            )
            self.assertIn('#place(top, scope: "parent", float: true)', inhalt)
            self.assertIn("align(center)", inhalt)

    def test_literatur_aus_behaelt_links_klickbar_ohne_literaturverzeichnis(self):
        text = (
            "Einleitung\n\n"
            "Siehe die Übersicht unter https://example.org/uebersicht sowie [Bericht](https://example.org/bericht).\n\n"
            "https://example.org/isoliert\n\n"
            "Sources\n\n"
            "City of Los Angeles Office of Finance. (2026). Listing of Active Businesses. "
            "https://public.tableau.com/authoring/Group7Tableau/Blatt1#1\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            txt_pfad = os.path.join(tmp, "quellen_test.txt")
            with open(txt_pfad, "w", encoding="utf-8") as f:
                f.write(text)

            typst_aus = standard_typst_erzeugen(txt_pfad, "br3", literatur_aus=True)
            self.assertNotIn("hanging-indent:", typst_aus)
            self.assertNotIn("Literaturverzeichnis", typst_aus)
            self.assertNotIn("References", typst_aus)
            self.assertIn("#render_section_heading([Sources]", typst_aus)
            self.assertIn("City of Los Angeles Office of Finance. (2026). Listing of Active Businesses.", typst_aus)
            self.assertIn('#link("https://example.org/uebersicht")[', typst_aus)
            self.assertIn('#link("https://example.org/bericht")[Bericht]', typst_aus)
            self.assertIn('#link("https://example.org/isoliert")[', typst_aus)
            self.assertIn('#link("https://public.tableau.com/authoring/Group7Tableau/Blatt1#1")[', typst_aus)

            pdf_pfad = os.path.join(tmp, "ohne_lit.pdf")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                ok = datei_umwandeln(
                    eingabepfad=txt_pfad,
                    ausgabepfad=pdf_pfad,
                    literatur_aus=True,
                )
            self.assertTrue(ok)
            self.assertTrue(os.path.isfile(pdf_pfad))

            with open(pdf_pfad, "rb") as f:
                pdf_bytes = f.read()
            self.assertIn(b"https://example.org/isoliert", pdf_bytes)
            self.assertIn(b"https://public.tableau.com/authoring/Group7Tableau/Blatt1#1", pdf_bytes)

            rtf_pfad = os.path.join(tmp, "quellen_test.rtf")
            with open(rtf_pfad, "w", encoding="utf-8") as f:
                f.write(
                    "{\\rtf1\\ansi\\deff0\n"
                    "{\\fonttbl{\\f0 Times New Roman;}}\n"
                    "\\f0\\fs24 Quellen\\par\n"
                    "https://example.org/rtf-link\\par\n}"
                )
            rtf_typst, rtf_urls, _, _, _, rtf_bib, _, _ = rtf_zu_typst(
                rtf_pfad,
                fmt="br3",
                literatur_aus=True,
            )
            self.assertEqual(rtf_urls, [])
            self.assertEqual(rtf_bib, [])
            self.assertIn('#link("https://example.org/rtf-link")[', rtf_typst)

    def test_br3_absatzabstaende_und_einzuege_inkl_literaturverzeichnis(self):
        text_leerzeilen = (
            "Erster Absatz ohne Einzug. Er enthält zwei Sätze für normalen Fließtext.\n\n"
            "Zweiter Absatz nach einer Leerzeile. Auch dieser Absatz hat zwei Sätze für den Abstandstest.\n\n"
            "Quellen\n\n"
            "Müller, A. (2023). Klimawandel in Europa. Berlin: Wissenschaftsverlag.\n"
            "Schmidt, B. (2024). Umweltpolitik im Wandel. München: Praxisverlag.\n"
        )
        text_einzuege = (
            "  Erster eingerückter Absatz ohne Leerzeile davor. Er enthält ebenfalls zwei Sätze.\n"
            "  Zweiter eingerückter Absatz folgt direkt ohne Leerzeile. Auch hier stehen zwei Sätze.\n\n"
            "Quellen\n\n"
            "Müller, A. (2023). Klimawandel in Europa. Berlin: Wissenschaftsverlag.\n"
            "Schmidt, B. (2024). Umweltpolitik im Wandel. München: Praxisverlag.\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            p_abstand = os.path.join(tmp, "abstand.txt")
            p_einzug = os.path.join(tmp, "einzug.txt")
            with open(p_abstand, "w", encoding="utf-8") as f:
                f.write(text_leerzeilen)
            with open(p_einzug, "w", encoding="utf-8") as f:
                f.write(text_einzuege)

            typst_abstand = standard_typst_erzeugen(p_abstand, "br3")
            self.assertIn("#v(0.8em)", typst_abstand)
            self.assertIn("bottom: 3.5mm", typst_abstand)
            self.assertIn("hanging-indent: 6mm", typst_abstand)
            self.assertNotIn("#h(3.8mm)", typst_abstand)

            typst_einzug = standard_typst_erzeugen(p_einzug, "br3")
            self.assertIn("#h(3.8mm)", typst_einzug)
            self.assertIn("bottom: 0pt", typst_einzug)
            self.assertIn("hanging-indent: 0pt", typst_einzug)

    def test_automatische_bilderkennung_ohne_raute_und_abbildungsbeschriftung_alle_formate(self):
        with tempfile.TemporaryDirectory() as tmp:
            bild_pfad = os.path.join(tmp, "grafik_1.png")
            _gueltiges_test_png_schreiben(bild_pfad)
            unter_bild = os.path.join(tmp, "grafik_2.png")
            _gueltiges_test_png_schreiben(unter_bild)

            text = (
                "Bericht über Standortdaten\n\n"
                "Einleitender Absatz mit zwei Sätzen. Hier folgt gleich die erste Abbildung.\n\n"
                f"{bild_pfad}\n"
                "Figure 1. Top 15 ZIP codes by active restaurants. Color assignment: Blue = Downtown LA.\n\n"
                "Nächster Absatz nach der ersten Abbildung. Auch hier stehen zwei Sätze.\n\n"
                "grafik_2.png\n\n"
                "Abbildung 2: Jährliche Neueröffnungen im Vergleich.\n\n"
                "## kein_bild.png\n"
            )
            txt_pfad = os.path.join(tmp, "bilder_test.txt")
            with open(txt_pfad, "w", encoding="utf-8") as f:
                f.write(text)

            for fmt in FORMAT_PROFILE:
                if fmt == "apa":
                    src = apa_typst_erzeugen(txt_pfad)
                else:
                    src = standard_typst_erzeugen(txt_pfad, fmt)
                self.assertIn('#image("', src, f"Bild nicht erkannt in Format '{fmt}'")
                self.assertIn("#strong[Figure 1.]", src, f"Figure-Präfix nicht fett in '{fmt}'")
                self.assertIn("#emph[Top 15 ZIP codes by active restaurants.]", src, f"Bildunterschrift nicht kursiv in '{fmt}'")
                self.assertIn("#strong[Abbildung 2:]", src, f"Abbildung-Präfix nach Leerzeile nicht erkannt in '{fmt}'")
                self.assertIn(r"render_section_heading([kein\_bild.png]", src, f"## darf keine Bildsyntax mehr sein in '{fmt}'")

                pdf_pfad = os.path.join(tmp, f"bilder_{fmt}.pdf")
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    ok = datei_umwandeln(
                        eingabepfad=txt_pfad,
                        ausgabepfad=pdf_pfad,
                        format_vorgabe=fmt,
                        literatur_aus=True,
                    )
                self.assertTrue(ok, f"PDF-Bau mit Bildern fehlgeschlagen in '{fmt}'")
                self.assertTrue(os.path.isfile(pdf_pfad))

    def test_gruppierte_beschriftung_ohne_abstaende_ueber_alle_formate_ausser_apa(self):
        text = (
            "Los Angeles Restaurant Location\n"
            "Group 7: Aby Tibesar-Magassa, Jonathan Klatchko, Ralph Huizar\n"
            "BUS-256 Business Analytics 1\n"
            "Professor Jeff Bajah\n"
            "06.12.26\n\n"
            "Target Audience, Decisions & Recommendations\n\n"
            "Dies ist ein regulärer Absatz mit zwei Sätzen. Er darf nicht als Beschriftung gelten.\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            txt_pfad = os.path.join(tmp, "Design Rationale.txt")
            with open(txt_pfad, "w", encoding="utf-8") as f:
                f.write(text)

            for fmt in FORMAT_PROFILE:
                if fmt == "apa":
                    src_apa = apa_typst_erzeugen(txt_pfad)
                    self.assertNotIn("06.12.26\n  ]", src_apa)
                    continue
                src = standard_typst_erzeugen(txt_pfad, fmt)
                self.assertIn('#text(style: "italic", fill: rgb("#000000"))[', src, f"Gruppierung fehlt in '{fmt}'")
                self.assertIn("Los Angeles Restaurant Location #linebreak()", src, f"Zeilenumbruch fehlt in '{fmt}'")
                self.assertIn("06.12.26", src, f"Datum in Gruppe fehlt in '{fmt}'")
                self.assertNotIn("render_section_heading([Los Angeles Restaurant Location]", src, f"Darf keine Überschrift sein in '{fmt}'")
                self.assertNotIn("render_section_heading([BUS-256 Business Analytics 1]", src, f"Darf keine Überschrift sein in '{fmt}'")
                self.assertIn("render_section_heading([Target Audience, Decisions & Recommendations]", src, f"Echte Überschrift fehlt in '{fmt}'")

    def test_automatische_schriftinstallation_laedt_fehlende_schriften(self):
        with tempfile.TemporaryDirectory() as tmp:
            ziel_ordner = os.path.join(tmp, "Schriftarten")

            # Erzeuge im Speicher ein gültiges .tar.gz für Liberation Serif
            tar_puffer = io.BytesIO()
            with tarfile.open(fileobj=tar_puffer, mode="w:gz") as archiv:
                for dateiname in SCHRIFTARTEN_KATALOG["liberation serif"]["quelle"][2]:  # type: ignore[index]
                    daten = b"TTF-" + b"X" * 1200
                    info = tarfile.TarInfo(name=f"liberation-fonts-ttf-2.1.5/{dateiname}")
                    info.size = len(daten)
                    archiv.addfile(info, io.BytesIO(daten))
            tar_bytes = tar_puffer.getvalue()

            class _FakeAntwort:
                def __init__(self, inhalt: bytes):
                    self._inhalt = inhalt

                def read(self) -> bytes:
                    return self._inhalt

                def __enter__(self):
                    return self

                def __exit__(self, exc_type, exc, tb):
                    return False

            def _fake_urlopen(req, timeout=20):
                url = getattr(req, "full_url", str(req))
                if url.endswith(".tar.gz"):
                    return _FakeAntwort(tar_bytes)
                return _FakeAntwort(b"TTF-" + b"Y" * 1200)

            with mock.patch("module.schriftarten.SCHRIFTARTEN_ORDNER", ziel_ordner), \
                 mock.patch("module.schriftarten.urllib.request.urlopen", side_effect=_fake_urlopen):
                erfolg = schriften_sicherstellen(still=True)

            self.assertTrue(erfolg)
            for eintrag in SCHRIFTARTEN_KATALOG.values():
                unterordner, _, dateien = eintrag["quelle"]  # type: ignore[misc]
                for dateiname in dateien:
                    pfad = os.path.join(ziel_ordner, unterordner, dateiname)
                    self.assertTrue(os.path.isfile(pfad), f"Automatisch installierte Schrift fehlt: {pfad}")
                    self.assertGreaterEqual(os.path.getsize(pfad), 1000)

    def test_unterstriche_in_dateititel_werden_durch_leerzeichen_ersetzt(self):
        with tempfile.TemporaryDirectory() as tmp:
            txt_pfad = os.path.join(tmp, "Design_Rationale.txt")
            with open(txt_pfad, "w", encoding="utf-8") as f:
                f.write("# Design Rationale\n\nDies ist ein kurzer Testabsatz.\n")

            src_br2 = standard_typst_erzeugen(txt_pfad, "br2")
            self.assertIn("[Design Rationale]", src_br2)
            self.assertNotIn("Design_Rationale", src_br2)
            self.assertNotIn("render_section_heading([Design Rationale]", src_br2)

            src_apa = apa_typst_erzeugen(txt_pfad)
            self.assertIn("[Design Rationale]", src_apa)
            self.assertNotIn("Design_Rationale", src_apa)

            txt_mit_autor = os.path.join(tmp, "Mein_Aufsatz_-_Max_Mustermann.txt")
            with open(txt_mit_autor, "w", encoding="utf-8") as f:
                f.write("Erster Absatz ohne separaten Titel.\n")
            src_autor = standard_typst_erzeugen(txt_mit_autor, "br3")
            self.assertIn("[Mein Aufsatz]", src_autor)
            self.assertIn("Max Mustermann", src_autor)
            self.assertNotIn("Mein_Aufsatz", src_autor)

            rtf_pfad = os.path.join(tmp, "Mein_RTF_Bericht.rtf")
            with open(rtf_pfad, "w", encoding="utf-8") as f:
                f.write(r"{\rtf1\ansi {\pard Mein Bericht\par}{\pard Inhaltstext.\par}}")
            src_rtf = standard_typst_erzeugen(rtf_pfad, "br2")
            self.assertIn("[Mein RTF Bericht]", src_rtf)
            self.assertNotIn("Mein_RTF_Bericht", src_rtf)

            pdf_pfad = os.path.join(tmp, "Design_Rationale.pdf")
            erfolg = datei_umwandeln(txt_pfad, ausgabepfad=pdf_pfad, format_vorgabe="br2", literatur_aus=True)
            self.assertTrue(erfolg)
            self.assertTrue(os.path.isfile(pdf_pfad))

    def test_literaturverzeichnis_blocksatz_und_flattersatz_konsistent_alle_formate(self):
        inhalt = (
            "First analytical paragraph without indentation. It contains two English sentences for clean body typography.\n"
            "\tSecond indented paragraph with enough English words across the columns. This tests alignment consistently.\n\n"
            "Sources\n\n"
            "https://data.lacity.org/Administration-Finance/Listing-of-Active-Businesses/6rrh-rzua/about_data\n"
            "https://public.tableau.com/authoring/Group7Tableau/Blatt1#1\n"
        )
        fake_meta = {
            "https://data.lacity.org/Administration-Finance/Listing-of-Active-Businesses/6rrh-rzua/about_data": {
                "author": "Office of Finance",
                "year": "2026",
                "title": "Listing of Active Businesses",
                "source": "Data.lacity.org",
            },
            "https://public.tableau.com/authoring/Group7Tableau/Blatt1#1": {
                "author": "K, J.",
                "year": "2026",
                "title": "Group7Tableau: Location Overview",
                "source": "Tableau Public",
            },
        }
        with tempfile.TemporaryDirectory() as tmp, mock.patch(
            "module.zitate.link_untersuchen",
            side_effect=lambda u: fake_meta.get(u),
        ):
            txt_pfad = os.path.join(tmp, "Quellen_Konsistenz.txt")
            with open(txt_pfad, "w", encoding="utf-8") as f:
                f.write(inhalt)

            for fmt, profil in FORMAT_PROFILE.items():
                ist_blocksatz = fmt not in ("br3", "apa")
                self.assertEqual(bool(profil["blocksatz"]), ist_blocksatz, f"Blocksatz-Vorgabe unerwartet in '{fmt}'")
                if fmt == "apa":
                    src = apa_typst_erzeugen(txt_pfad)
                else:
                    src = standard_typst_erzeugen(txt_pfad, fmt)
                erwartet_justify = "justify: true" if ist_blocksatz else "justify: false"
                erwartet_breaks = 'linebreaks: "optimized"' if ist_blocksatz else 'linebreaks: "simple"'

                bib_start = src.rfind("#render_section_heading([")
                self.assertNotEqual(bib_start, -1, f"Literaturverzeichnis fehlt in '{fmt}'")
                bib_abschnitt = src[bib_start:]
                koerper_abschnitt = src[:bib_start]

                self.assertIn(erwartet_justify, koerper_abschnitt, f"Uneinheitliches justify im Textkörper ({fmt})")
                self.assertIn(erwartet_justify, bib_abschnitt, f"Uneinheitliches justify im Literaturverzeichnis ({fmt})")
                self.assertIn(erwartet_breaks, bib_abschnitt, f"Uneinheitliche linebreaks im Literaturverzeichnis ({fmt})")
                if ist_blocksatz:
                    self.assertIn("justification-limits:", koerper_abschnitt, f"Blocksatz-Limits fehlen im Textkörper ({fmt})")
                    self.assertIn("justification-limits:", bib_abschnitt, f"Blocksatz-Limits fehlen im Literaturverzeichnis ({fmt})")
                self.assertIn("#block(width: 100%, inset:", bib_abschnitt, f"Fehlende volle Breite im Literaturverzeichnis ({fmt})")
                self.assertNotIn("#block(inset:", bib_abschnitt, f"Block ohne width: 100% gefunden ({fmt})")

                if fmt != "apa":
                    src_flatter = standard_typst_erzeugen(txt_pfad, fmt, linksbuendig=True)
                    bib_flatter = src_flatter[src_flatter.rfind("#render_section_heading(["):]
                    self.assertIn("justify: false", bib_flatter)
                    self.assertIn('linebreaks: "simple"', bib_flatter)

                    src_block = standard_typst_erzeugen(txt_pfad, fmt, linksbuendig=False)
                    bib_block = src_block[src_block.rfind("#render_section_heading(["):]
                    self.assertIn("justify: true", bib_block)
                    self.assertIn('linebreaks: "optimized"', bib_block)

            pdf_br2 = os.path.join(tmp, "konsistenz_br2.pdf")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                ok = datei_umwandeln(txt_pfad, ausgabepfad=pdf_br2, format_vorgabe="br2")
            self.assertTrue(ok)
            self.assertTrue(os.path.isfile(pdf_br2))

            if shutil.which("pdftotext"):
                bbox_blk = subprocess.check_output(["pdftotext", "-bbox", pdf_br2, "-"], text=True)
                m_tableau = re.search(r'xMax="([\d.]+)"[^>]*>Overview\.</word>', bbox_blk)
                m_lacity = re.search(r'xMax="([\d.]+)"[^>]*>Businesses\.</word>', bbox_blk)
                self.assertTrue(m_tableau is not None or "Overview." in bbox_blk)
                self.assertTrue(m_lacity is not None or "Businesses." in bbox_blk)

                idx_src = bbox_blk.rfind("Sources")
                self.assertNotEqual(idx_src, -1)
                woerter_src = [
                    (float(m.group(1)), float(m.group(2)), float(m.group(3)))
                    for m in re.finditer(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)"', bbox_blk[idx_src:])
                ]
                abstaende_src = [
                    woerter_src[i][0] - woerter_src[i - 1][2]
                    for i in range(1, len(woerter_src))
                    if abs(woerter_src[i][1] - woerter_src[i - 1][1]) < 2.0 and woerter_src[i][0] > woerter_src[i - 1][2]
                ]
                self.assertTrue(len(abstaende_src) > 4)
                self.assertLess(max(abstaende_src), 7.5, f"Zu großer Wortabstand im Blocksatz: {abstaende_src}")

            pdf_br2_flatter = os.path.join(tmp, "konsistenz_br2_flatter.pdf")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                ok_fl = datei_umwandeln(txt_pfad, ausgabepfad=pdf_br2_flatter, format_vorgabe="br2", linksbuendig=True)
            self.assertTrue(ok_fl)
            if shutil.which("pdftotext"):
                bbox_fl = subprocess.check_output(["pdftotext", "-bbox", pdf_br2_flatter, "-"], text=True)
                idx_body = bbox_fl.find(">First</word>")
                self.assertNotEqual(idx_body, -1)
                woerter = [
                    (float(m.group(1)), float(m.group(2)), float(m.group(3)))
                    for m in re.finditer(r'<word xMin="([\d.]+)" yMin="([\d.]+)" xMax="([\d.]+)"', bbox_fl[idx_body:])
                ]
                abstaende = [
                    woerter[i][0] - woerter[i - 1][2]
                    for i in range(1, len(woerter))
                    if abs(woerter[i][1] - woerter[i - 1][1]) < 2.0 and woerter[i][0] > woerter[i - 1][2]
                ]
                self.assertLess(max(abstaende) - min(abstaende), 1.0, f"Ungleichmäßige Wortabstände im Flattersatz: {abstaende}")


class TestWebMetadatenUndZitate(unittest.TestCase):
    """Prüft Plattform-Adapter, HTML-/JSON-LD-Parser, Web-PDF-Erkennung und APA-Autorenformatierung."""

    def test_autoren_organisationen_und_initialen_reihenfolge(self):
        self.assertEqual(autorenname_nach_apa("Romo, A. J."), "Romo, A. J.")
        self.assertEqual(autorenname_nach_apa("Jonathan Klatchko"), "Klatchko, J.")
        self.assertTrue(ist_organisationsname("Office of Finance"))
        self.assertTrue(ist_organisationsname("Robert Koch-Institut"))
        self.assertEqual(
            autoren_eintraege_nach_apa([("Office of Finance", True), ("Tony Briscoe", False)]),
            "Office of Finance & Briscoe, T.",
        )

        # Überlange Liste vieler Autoren (> 100 Zeichen) darf nicht als ungültig verworfen werden
        viele = [(f"Nachname{i}, A.", False) for i in range(10)]
        lang = autoren_eintraege_nach_apa(viele)
        self.assertGreater(len(lang), 100)
        self.assertIn("Nachname9, A.", lang)

    def test_jahres_validierung_und_generische_titel(self):
        self.assertEqual(jahr_aus_wert("1970-01-01T00:00:00Z"), "")
        self.assertEqual(jahr_aus_wert(0), "")
        self.assertEqual(jahr_aus_wert(1796501856928), "2026")
        self.assertEqual(jahr_aus_wert("2099-05-01"), "")
        self.assertEqual(jahr_aus_wert("2023-02-10T12:00:50Z"), "2023")

        self.assertTrue(ist_generischer_titel("Tableau"))
        self.assertTrue(ist_generischer_titel("About data"))
        self.assertTrue(ist_generischer_titel("Experience"))
        self.assertFalse(ist_generischer_titel("Listing of Active Businesses"))

        geparst = urllib.parse.urlparse(
            "https://data.lacity.org/Administration-Finance/Listing-of-Active-Businesses/6rrh-rzua/about_data"
        )
        self.assertEqual(
            titel_aus_url_pfad(geparst, "data.lacity.org"),
            "Listing of Active Businesses",
        )

    def test_html_parser_ignoriert_skripte_noscript_url_autoren_und_nutzt_graph(self):
        html = (
            "<html><head>"
            '<meta content="Los Angeles Times" property="og:site_name">'
            '<meta property="article:author" content="https://www.latimes.com/people/tony-briscoe">'
            '<script>var epoch = "1970-01-01";</script>'
            '<noscript>Notice from December 1, 2016: browser unsupported.</noscript>'
            '<script type="application/ld+json">'
            '{"@context":"https://schema.org","@graph":[{"@type":"BreadcrumbList","itemListElement":[]},'
            '{"@type":"NewsArticle","headline":"Sauberer Artikel &amp; Analyse",'
            '"datePublished":"2023-02-10T12:00:00Z",'
            '"author":[{"@type":"Person","name":"Tony Briscoe"},{"@type":"Organization","name":"Office of Finance"}]}]}'
            "</script></head><body>"
            "<footer>Stand 2099</footer>"
            "<p>From January 1, 2098 providing age will apply.</p>"
            "</body></html>"
        )
        meta = _html_metadaten_extrahieren(html, "https://www.latimes.com/story/test", "latimes.com", {})
        self.assertEqual(meta["titel"], "Sauberer Artikel & Analyse")
        self.assertEqual(meta["jahr"], "2023")
        self.assertEqual(meta["autoren_str"], "Briscoe, T. & Office of Finance")
        self.assertNotIn("https://", meta["autoren_str"])

    def test_plattform_adapter_und_veralteter_cache_werden_korrekt_aufgeloest(self):
        def _fake_antwort(daten_dict, content_type="application/json"):
            roh = (daten_dict if isinstance(daten_dict, str) else json.dumps(daten_dict)).encode("utf-8")

            class _Resp:
                headers = {"Content-Type": content_type}

                def read(self, n=None):
                    return roh[:n] if n else roh

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

            return _Resp()

        def _fake_urlopen(req, timeout=5.0):
            u = getattr(req, "full_url", str(req))
            if "/api/views/6rrh-rzua.json" in u:
                return _fake_antwort({
                    "name": "Listing of Active Businesses",
                    "attribution": "Office of Finance",
                    "publicationDate": 1794762537,
                })
            if "/profile/api/single_workbook/Group7Tableau" in u:
                return _fake_antwort({
                    "title": "Group7Tableau",
                    "defaultViewName": "Location Overview",
                    "authorDisplayName": "J K",
                    "lastPublishDate": 1796501856928,
                })
            if "esummary.fcgi" in u:
                return _fake_antwort({
                    "result": {
                        "31150226": {
                            "title": "Amipurimycin Study.",
                            "pubdate": "2019 Sep 11",
                            "fulljournalname": "Journal of the American Chemical Society",
                            "authors": [{"name": "Romo AJ"}, {"name": "Shiraishi T"}],
                        }
                    }
                })
            if "de.wikipedia.org" in u:
                return _fake_antwort(
                    '<html><head><script type="application/ld+json">'
                    '{"@type":"Article","name":"Boyle Heights","dateModified":"2024-05-01T10:00:00Z",'
                    '"author":{"@type":"Organization","name":"Autoren der Wikimedia-Projekte"}}'
                    "</script></head><body></body></html>",
                    content_type="text/html; charset=utf-8",
                )
            raise OSError(f"Unbekannte Test-URL: {u}")

        with tempfile.TemporaryDirectory() as tmp:
            cache_datei = os.path.join(tmp, "zitate_cache.json")
            # Veralteter v1-Cache mit kaputtem Tableau- und Socrata-Eintrag
            with open(cache_datei, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "https://public.tableau.com/authoring/Group7Tableau/Blatt1#1": {
                            "author": "Public.tableau.com",
                            "year": "1970",
                            "title": "Tableau",
                            "source": "",
                        },
                        "https://data.lacity.org/Administration-Finance/Listing-of-Active-Businesses/6rrh-rzua/about_data": {
                            "author": "Data.lacity.org",
                            "year": "2016",
                            "title": "About data",
                            "source": "",
                        },
                    },
                    f,
                )

            with mock.patch("module.zitate.ZITATE_CACHE_DATEI", cache_datei), \
                 mock.patch("module.zitate.urllib.request.urlopen", side_effect=_fake_urlopen), \
                 mock.patch("module.web_metadaten.urllib.request.urlopen", side_effect=_fake_urlopen):
                socrata = link_untersuchen(
                    "https://data.lacity.org/Administration-Finance/Listing-of-Active-Businesses/6rrh-rzua/about_data"
                )
                self.assertEqual(socrata["v"], AKTUELLE_CACHE_VERSION)
                self.assertEqual(socrata["author"], "Office of Finance")
                self.assertEqual(socrata["year"], "2026")
                self.assertEqual(socrata["title"], "Listing of Active Businesses")

                tableau = link_untersuchen("https://public.tableau.com/authoring/Group7Tableau/Blatt1#1")
                self.assertEqual(tableau["author"], "K, J.")
                self.assertEqual(tableau["year"], "2026")
                self.assertEqual(tableau["title"], "Group7Tableau: Location Overview")
                self.assertEqual(tableau["source"], "Tableau Public")

                pubmed = link_untersuchen("https://pubmed.ncbi.nlm.nih.gov/31150226/")
                self.assertEqual(pubmed["author"], "Romo, A. J. & Shiraishi, T.")
                self.assertEqual(pubmed["year"], "2019")
                self.assertEqual(pubmed["source"], "Journal of the American Chemical Society")

                wiki = zitat_nach_apa7("https://de.wikipedia.org/wiki/Boyle_Heights")
                self.assertIn("Wikipedia. (2024). _Boyle Heights._", wiki["formatted"])
                self.assertNotIn("der Wikimedia-Projekte", wiki["formatted"])

    def test_web_pdf_metadaten_werden_ausgelesen(self):
        if not shutil.which("pdfinfo"):
            self.skipTest("pdfinfo nicht installiert")
        with tempfile.TemporaryDirectory() as tmp:
            roh_txt = os.path.join(tmp, "bericht.txt")
            roh_pdf = os.path.join(tmp, "bericht.pdf")
            with open(roh_txt, "w", encoding="utf-8") as f:
                f.write("Dies ist ein Testbericht vom Juni 2025.\n")
            ok = datei_umwandeln(
                roh_txt,
                ausgabepfad=roh_pdf,
                titel="Klimabericht Europa",
                autor="Anna Schmidt",
                format_vorgabe="br2",
                literatur_aus=True,
            )
            self.assertTrue(ok)
            with open(roh_pdf, "rb") as f:
                pdf_bytes = f.read()

            class _PdfResp:
                headers = {"Content-Type": "application/pdf"}

                def read(self, n=None):
                    return pdf_bytes[:n] if n else pdf_bytes

                def __enter__(self):
                    return self

                def __exit__(self, *args):
                    return False

            cache_datei = os.path.join(tmp, "pdf_cache.json")
            with mock.patch("module.zitate.ZITATE_CACHE_DATEI", cache_datei), \
                 mock.patch("module.zitate.urllib.request.urlopen", return_value=_PdfResp()):
                res = link_untersuchen("https://example.org/reports/raw_filename_99.pdf")
                self.assertNotIn("Raw filename 99.pdf", res["title"])
                self.assertTrue(len(res["title"]) > 0)
                self.assertTrue(bool(res["year"]))


if __name__ == "__main__":
    unittest.main()
