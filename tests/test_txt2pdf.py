# -*- coding: utf-8 -*-
"""Umfassende Testsuite für alle Module von txt2pdf."""

import contextlib
import importlib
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
    HILFE_TEXT,
    BefehlszeilenFehler,
    argumente_parsen,
    datei_umwandeln,
    hauptprogramm,
)
from module.dokument_bauer import dokument_typst_erzeugen
from module.konfiguration import (
    FORMAT_PROFILE,
    PAKETE_ORDNER,
    SCHRIFTARTEN_ORDNER,
    STANDARD_FORMAT,
    standard_format_laden,
)
from module.markdown_typst import (
    absatz_zu_typst,
    anfuehrungszeichen_typografisch,
    bildpfad_aufloesen,
    bildunterschrift_formatieren,
    inhalt_zu_typst,
    textkoerper_zu_typst,
    urls_aus_text_extrahieren,
)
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
    """Prüft das neue Hilfemenü, die CLI-Schalter, --format-speichern und Ablehnung alter Optionen."""

    def test_neues_hilfemenue_exakt_und_ohne_altlasten(self):
        puffer_hilfe = io.StringIO()
        with contextlib.redirect_stdout(puffer_hilfe):
            code = hauptprogramm(["--help"])
        self.assertEqual(code, 0)
        ausgabe = puffer_hilfe.getvalue()
        self.assertEqual(ausgabe.strip(), HILFE_TEXT.strip())

        erwartete_zeilen = [
            "Verwendung: txt2pdf <OPTIONEN> <DATEI>",
            "Formate:",
            "  -BR    Zweispaltiger Bericht",
            "  -ATK   Dreispaltiger Artikel",
            "  -APA   APA-Bericht",
            "Schriftart und Textgröße:",
            "  -s <SCHRIFTART>",
            "  -g {6-12}",
            "Dokumentdaten & Extras:",
            "  -t <TITEL>",
            "  -a <AUTOR>",
            "  -d <DATUM>",
            "  -o <AUSGABEPFAD>",
            "  --schriftarten-anzeigen",
            "  --schriften-laden",
            "  --format-speichern <-NAME>",
            "  --standardformat-setzen <-NAME>",
            "Sonstige Anpassungen:",
            "  -F    Flattersatz erzwingen",
            "  -B    Blocksatz erzwingen",
            "  -S    Silbentrennung erzwingen",
            "  -L    Literaturverzeichnis ausschalten",
            "  -rK   Kleine Ränder",
            "  -rM   Mittlere Ränder",
            "  -rG   Große Ränder",
            "  -rR   Riesige Ränder",
            "Voraussetzungen des Eingabeformats:",
        ]
        for z in erwartete_zeilen:
            self.assertIn(z, ausgabe)

        verbotene_reste = [
            "br1", "br2", "br3", "atk1", "atk2", "atk3",
            "rtf", "RTF", "DeepL", "--vorschau", "--schriftarten\n",
            "-f ", "--format ", "-z ", "--groesse", "--sprache",
            "--keine-silbentrennung", "--flattersatz", "--blocksatz",
            "-i ", "--bild", "-l,", "--literatur-aus",
        ]
        for v in verbotene_reste:
            self.assertNotIn(v, ausgabe, f"Entfernter Rest '{v}' darf nicht im Hilfemenü stehen")
        self.assertNotIn("#", ausgabe)

        # Absatz unter 'Voraussetzungen des Eingabeformats:' darf nicht breiter sein als der Rest
        menue_zeilen = ausgabe.splitlines()
        vor_idx = next(i for i, z in enumerate(menue_zeilen) if z.startswith("Voraussetzungen"))
        max_rest_breite = max(len(z) for z in menue_zeilen[:vor_idx])
        for z in menue_zeilen[vor_idx:]:
            self.assertLessEqual(
                len(z),
                max_rest_breite,
                f"Zeile zu breit ({len(z)} > {max_rest_breite}): {z!r}",
            )

        self.assertIn(
            "  --format-speichern <-NAME>\n  --standardformat-setzen <-NAME>",
            ausgabe,
        )
        # Auch -h und Aufruf ohne Argumente liefern exakt dieses Menü
        puffer_h = io.StringIO()
        with contextlib.redirect_stdout(puffer_h):
            self.assertEqual(hauptprogramm(["-h"]), 0)
        self.assertEqual(puffer_h.getvalue(), ausgabe)

        puffer_leer = io.StringIO()
        with contextlib.redirect_stdout(puffer_leer):
            self.assertEqual(hauptprogramm([]), 1)
        self.assertEqual(puffer_leer.getvalue(), ausgabe)

    def test_argumente_parsen_mehrwort_werte_und_dateiname(self):
        with tempfile.TemporaryDirectory() as tmp:
            datei = os.path.join(tmp, "Mein Aufsatz (EN).txt")
            with open(datei, "w", encoding="utf-8") as f:
                f.write("Inhalt")

            opt = argumente_parsen(["-s", "Open", "Sans", "-BR", "-g", "10.5", "-rG", "-F", "-S", "-L", datei])
            self.assertEqual(opt.schrift, "Open Sans")
            self.assertEqual(opt.format_name, "br")
            self.assertEqual(opt.groesse, 10.5)
            self.assertEqual(opt.raender, "g")
            self.assertIs(opt.linksbuendig, True)
            self.assertIs(opt.silbentrennung, True)
            self.assertIs(opt.literatur_aus, True)
            self.assertEqual(opt.eingabedatei, datei)

            datei2 = os.path.join(tmp, "Langer Dateiname.md")
            with open(datei2, "w", encoding="utf-8") as f:
                f.write("Inhalt")
            pfad_teile = datei2.split(" ")
            opt2 = argumente_parsen(["-atk", "-t", "Mein", "Titel", "-a", "Max", "Mustermann"] + pfad_teile)
            self.assertEqual(opt2.format_name, "atk")
            self.assertEqual(opt2.titel, "Mein Titel")
            self.assertEqual(opt2.autor, "Max Mustermann")
            self.assertEqual(opt2.eingabedatei, datei2)

            opt3 = argumente_parsen(["-atk", "Langer", "Dateiname.md"])
            self.assertEqual(opt3.format_name, "atk")
            self.assertEqual(opt3.eingabedatei, "Langer Dateiname.md")

        opt_apa = argumente_parsen(["-APA", "-B", "-rK", "bericht.txt"])
        self.assertEqual(opt_apa.format_name, "apa")
        self.assertIs(opt_apa.linksbuendig, False)
        self.assertEqual(opt_apa.raender, "k")

    def test_wildcards_werden_natuerlich_aufgeloest_und_sortiert_umgewandelt(self):
        with tempfile.TemporaryDirectory() as tmp:
            for name, inhalt in (
                ("zwei.txt", "Zweiter Bericht\n\nKurzer Absatz zwei.\n"),
                ("eins.txt", "Erster Bericht\n\nKurzer Absatz eins.\n"),
            ):
                with open(os.path.join(tmp, name), "w", encoding="utf-8") as f:
                    f.write(inhalt)
            with open(os.path.join(tmp, "notiz.csv"), "w", encoding="utf-8") as f:
                f.write("a;b\n")

            puffer_out = io.StringIO()
            puffer_err = io.StringIO()
            with contextlib.redirect_stdout(puffer_out), contextlib.redirect_stderr(puffer_err):
                code = hauptprogramm(["-BR", os.path.join(tmp, "*.txt")])
            self.assertEqual(code, 0, puffer_err.getvalue())
            self.assertTrue(os.path.isfile(os.path.join(tmp, "eins.pdf")))
            self.assertTrue(os.path.isfile(os.path.join(tmp, "zwei.pdf")))
            self.assertFalse(os.path.exists(os.path.join(tmp, "notiz.pdf")))
            ausgabe = puffer_out.getvalue()
            self.assertLess(ausgabe.find("eins.pdf"), ausgabe.find("zwei.pdf"))

            # Ohne Treffer muss ein Fehlerstatus zurückgegeben werden.
            puffer_err = io.StringIO()
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(puffer_err):
                code_leer = hauptprogramm([os.path.join(tmp, "*.md")])
            self.assertNotEqual(code_leer, 0)
            self.assertIn("Keine passenden", puffer_err.getvalue())

            # -o ist bei mehreren Treffern unzulässig.
            gesamt_pdf = os.path.join(tmp, "gesamt.pdf")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code_mehrfach = hauptprogramm([os.path.join(tmp, "*.txt"), "-o", gesamt_pdf])
            self.assertEqual(code_mehrfach, 2)
            self.assertFalse(os.path.exists(gesamt_pdf))

            # Von der Shell unquotiert expandierte Einzeldateien werden ebenfalls verarbeitet.
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code_einzeln = hauptprogramm(
                    [os.path.join(tmp, "eins.txt"), os.path.join(tmp, "zwei.txt")]
                )
            self.assertEqual(code_einzeln, 0)

            # Eckige Klammern im Dateinamen dürfen die exakte Datei nicht verdecken.
            eckig_txt = os.path.join(tmp, "[entwurf].txt")
            with open(eckig_txt, "w", encoding="utf-8") as f:
                f.write("Entwurf\n\nKurzer Absatz.\n")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code_eckig = hauptprogramm([eckig_txt])
            self.assertEqual(code_eckig, 0)
            self.assertTrue(os.path.isfile(os.path.join(tmp, "[entwurf].pdf")))

    def test_entfernte_und_ungueltige_optionen_werden_abgelehnt(self):
        ungueltige_aufrufe = [
            ["-f", "br2", "datei.txt"],
            ["--format", "atk", "datei.txt"],
            ["-z", "Faustina", "datei.txt"],
            ["--schrift", "Faustina", "datei.txt"],
            ["--groesse", "10", "datei.txt"],
            ["-r", "m", "datei.txt"],
            ["--raender", "18mm", "datei.txt"],
            ["-i", "bild.png", "datei.txt"],
            ["--bild", "bild.png", "datei.txt"],
            ["--flattersatz", "datei.txt"],
            ["--blocksatz", "datei.txt"],
            ["--silbentrennung", "datei.txt"],
            ["--keine-silbentrennung", "datei.txt"],
            ["--vorschau", "datei.txt"],
            ["--schriftarten"],
            ["--fonts"],
            ["--install-fonts"],
            ["-l", "datei.txt"],
            ["--literatur-aus", "datei.txt"],
            ["--sprache", "en", "datei.txt"],
            ["-br1", "datei.txt"],
            ["-br2", "datei.txt"],
            ["-br3", "datei.txt"],
            ["-atk1", "datei.txt"],
            ["-atk2", "datei.txt"],
            ["-atk3", "datei.txt"],
            ["-BR", "-ATK", "datei.txt"],
            ["-F", "-B", "datei.txt"],
            ["-rK", "-rR", "datei.txt"],
            ["-g", "5", "datei.txt"],
            ["-g", "13", "datei.txt"],
            ["-g", "abc", "datei.txt"],
            ["--format-speichern", "-br2"],
            ["--format-speichern", "-br1"],
            ["--format-speichern", "-BR"],
            ["--format-speichern", "-ATK"],
            ["--format-speichern", "-APA"],
            ["--format-speichern", "-F"],
            ["--format-speichern", "--help"],
            ["--standardformat-setzen", "-br2"],
            ["--standardformat-setzen", "-unbekannt"],
        ]
        with tempfile.TemporaryDirectory() as tmp:
            einst_datei = os.path.join(tmp, "einstellungen.json")
            with mock.patch("module.konfiguration.EINSTELLUNGEN_DATEI", einst_datei):
                for aufruf in ungueltige_aufrufe:
                    with self.subTest(aufruf=aufruf):
                        err = io.StringIO()
                        with contextlib.redirect_stderr(err):
                            code = hauptprogramm(aufruf)
                        self.assertEqual(code, 2, f"Aufruf {aufruf} hätte abgelehnt werden müssen")

    def test_schriftarten_anzeigen(self):
        puffer_schriften = io.StringIO()
        with contextlib.redirect_stdout(puffer_schriften):
            code_s = hauptprogramm(["--schriftarten-anzeigen"])
        self.assertEqual(code_s, 0)
        aus = puffer_schriften.getvalue()
        self.assertIn("-s <SCHRIFTART>", aus)
        self.assertIn("Faustina", aus)
        self.assertIn("Tinos", aus)

    def test_benutzerformat_speichern_und_standardformat_setzen(self):
        with tempfile.TemporaryDirectory() as tmp:
            einst_datei = os.path.join(tmp, "einstellungen.json")
            txt_pfad = os.path.join(tmp, "test.txt")
            pdf_pfad = os.path.join(tmp, "test.pdf")
            with open(txt_pfad, "w", encoding="utf-8") as f:
                f.write(
                    "Erster Absatz mit genug Text für ein typografisches Initial und drei Spalten. "
                    "Zweiter Satz folgt direkt im selben Absatz.\n\n"
                    "Quellen\n\n"
                    "https://example.org/quelle\n"
                )

            with mock.patch("module.konfiguration.EINSTELLUNGEN_DATEI", einst_datei):
                self.assertEqual(standard_format_laden(), "br")

                # 1. Benutzerdefiniertes Format speichern (ohne das Standardformat zu ändern)
                out_save = io.StringIO()
                with contextlib.redirect_stdout(out_save):
                    code = hauptprogramm([
                        "-ATK", "-s", "EB Garamond", "-g", "10.5", "-rG", "-F", "-S", "-L",
                        "--format-speichern", "-meinart",
                    ])
                self.assertEqual(code, 0)
                self.assertIn("-meinart", out_save.getvalue())
                self.assertEqual(standard_format_laden(), "br")

                # Prüfe erzeugten Typst-Quelltext über gespeichertes Profil -meinart
                typst_meinart = dokument_typst_erzeugen(txt_pfad, "meinart")
                self.assertIn('"EB Garamond"', typst_meinart)
                self.assertIn("size: 10.5pt,", typst_meinart)
                self.assertIn("columns: 3", typst_meinart)
                self.assertIn("margin: (x: 22mm, top: 24mm, bottom: 24mm)", typst_meinart)
                self.assertIn("justify: false", typst_meinart)
                self.assertIn("hyphenate: true", typst_meinart)
                self.assertNotIn("Literaturverzeichnis", typst_meinart)
                self.assertNotIn("#dropcap(\n  height: 3,\n  gap: 2pt,\n  justify: auto,\n  transform: it => text(font: (\"Libre Baskerville\", \"PT Serif\"), weight: \"regular\", it)\n)[#link", typst_meinart)

                # Aufruf über CLI-Flag -meinart + temporäre Überschreibung (-g 11)
                out_use = io.StringIO()
                with contextlib.redirect_stdout(out_use), contextlib.redirect_stderr(io.StringIO()):
                    code_use = hauptprogramm(["-meinart", "-o", pdf_pfad, txt_pfad])
                self.assertEqual(code_use, 0)
                self.assertIn("Format:   -meinart (ATK)", out_use.getvalue())
                self.assertTrue(os.path.isfile(pdf_pfad))

                typst_ueberschrieben = dokument_typst_erzeugen(txt_pfad, "meinart", schriftgroesse=11.0)
                self.assertIn("size: 11pt,", typst_ueberschrieben)

                # 2. Standardformat auf eingebautes Format (-ATK) setzen
                out_std = io.StringIO()
                with contextlib.redirect_stdout(out_std):
                    code_std = hauptprogramm(["--standardformat-setzen", "-ATK"])
                self.assertEqual(code_std, 0)
                self.assertIn("-ATK", out_std.getvalue())
                self.assertEqual(standard_format_laden(), "atk")

                out_conv = io.StringIO()
                with contextlib.redirect_stdout(out_conv), contextlib.redirect_stderr(io.StringIO()):
                    code_conv = hauptprogramm(["-o", pdf_pfad, txt_pfad])
                self.assertEqual(code_conv, 0)
                self.assertIn("Format:   ATK", out_conv.getvalue())

                # 3. Standardformat auf gespeichertes Benutzerformat (-meinart) setzen
                out_std2 = io.StringIO()
                with contextlib.redirect_stdout(out_std2):
                    code_std2 = hauptprogramm(["--standardformat-setzen=-meinart"])
                self.assertEqual(code_std2, 0)
                self.assertEqual(standard_format_laden(), "meinart")

                out_conv2 = io.StringIO()
                with contextlib.redirect_stdout(out_conv2), contextlib.redirect_stderr(io.StringIO()):
                    code_conv2 = hauptprogramm(["-o", pdf_pfad, txt_pfad])
                self.assertEqual(code_conv2, 0)
                self.assertIn("Format:   -meinart (ATK)", out_conv2.getvalue())

                # 4. Speichern und direkt als Standardformat setzen in einem Aufruf
                out_kombi = io.StringIO()
                with contextlib.redirect_stdout(out_kombi), contextlib.redirect_stderr(io.StringIO()):
                    code_kombi = hauptprogramm([
                        "-APA", "-S",
                        "--format-speichern=-apa_silben",
                        "--standardformat-setzen=-apa_silben",
                        "-o", pdf_pfad, txt_pfad,
                    ])
                self.assertEqual(code_kombi, 0)
                self.assertEqual(standard_format_laden(), "apa_silben")
                self.assertIn("Format:   -apa_silben (APA)", out_kombi.getvalue())

                # 5. Isolierte URL unter -ATK -L darf kein Dropcap auslösen (kein droplet-Absturz)
                url_nur_pfad = os.path.join(tmp, "nur_url.txt")
                with open(url_nur_pfad, "w", encoding="utf-8") as f:
                    f.write("Nur ein Link\n\nhttps://example.org/allein\n")
                pdf_url = os.path.join(tmp, "nur_url.pdf")
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    code_url = hauptprogramm(["-ATK", "-L", "-o", pdf_url, url_nur_pfad])
                self.assertEqual(code_url, 0)
                self.assertTrue(os.path.isfile(pdf_url))

    def test_rtf_rtfd_und_entfernte_module_vollstaendig_abgelehnt(self):
        for mod_name in ("module.rtf_leser", "module.uebersetzung"):
            with self.assertRaises(ModuleNotFoundError):
                importlib.import_module(mod_name)

        with tempfile.TemporaryDirectory() as tmp:
            rtf_pfad = os.path.join(tmp, "alt.rtf")
            rtfd_ordner = os.path.join(tmp, "alt.rtfd")
            with open(rtf_pfad, "w", encoding="utf-8") as f:
                f.write(r"{\rtf1\ansi Hallo}")
            os.makedirs(rtfd_ordner, exist_ok=True)

            for pfad in (rtf_pfad, rtfd_ordner):
                err = io.StringIO()
                with contextlib.redirect_stderr(err):
                    ok = datei_umwandeln(pfad)
                self.assertFalse(ok)
                self.assertIn(".txt", err.getvalue())

    def test_ausfuehrbares_skript_ende_zu_ende(self):
        skript = os.path.join(PROGRAMM_ORDNER, "txt2pdf")
        hilfe_erg = subprocess.run([skript, "--help"], capture_output=True, text=True, check=True)
        self.assertEqual(hilfe_erg.stdout.strip(), HILFE_TEXT.strip())

        fehler_erg = subprocess.run([skript, "-f", "br2", "x.txt"], capture_output=True, text=True)
        self.assertEqual(fehler_erg.returncode, 2)
        self.assertIn("Unbekannte Option", fehler_erg.stderr)

        with tempfile.TemporaryDirectory() as tmp:
            md_pfad = os.path.join(tmp, "bericht.md")
            pdf_pfad = os.path.join(tmp, "ausgabe.pdf")
            with open(md_pfad, "w", encoding="utf-8") as f:
                f.write("Überschrift\n\nEin kurzer Absatz mit **Fett** und _Kursiv_.")

            erg = subprocess.run(
                [skript, "-BR", "-s", "EB Garamond", "-g", "11", "-t", "Eigener Titel", "-a", "Max Test", "-d", "06.12.2026", "-rM", "-F", "-S", "-L", "-o", pdf_pfad, md_pfad],
                capture_output=True,
                text=True,
            )
            self.assertEqual(erg.returncode, 0, erg.stderr)
            self.assertTrue(os.path.isfile(pdf_pfad))
            self.assertGreater(os.path.getsize(pdf_pfad), 1000)
            self.assertIn("Format:   BR", erg.stdout)


class TestTextanalyse(unittest.TestCase):
    """Prüft Titel-/Autorenerkennung, Überschriften-Heuristik, ISBNs und APA-Erkennung."""

    def test_dateiname_mit_sprachzusatz_en(self):
        titel, autor = titel_und_autor_aus_dateiname(
            "Career Event Essay - Max Mustermann (EN)"
        )
        self.assertEqual(titel, "Career Event Essay")
        self.assertEqual(autor, "Max Mustermann")

    def test_dateiname_mit_langversion_und_autor_am_anfang(self):
        titel, autor = titel_und_autor_aus_dateiname(
            "Max Mustermann - Künstliche Intelligenz im Alltag - Langversion"
        )
        self.assertEqual(autor, "Max Mustermann")
        self.assertEqual(titel, "Künstliche Intelligenz im Alltag")

    def test_unterstriche_im_dateinamen_als_titel_durch_leerzeichen_ersetzt(self):
        self.assertEqual(unterstriche_in_titel_ersetzen("Mein_Toller_Aufsatz"), "Mein Toller Aufsatz")
        titel, autor = titel_und_autor_aus_dateiname("Gift_im_Milchzahn_-_Erika_Musterfrau_(EN)")
        self.assertEqual(titel, "Gift im Milchzahn")
        self.assertEqual(autor, "Erika Musterfrau")

        titel2, autor2 = titel_und_autor_aus_dateiname("Max_Mustermann_-_KI_im_Alltag_-_Langversion")
        self.assertEqual(titel2, "KI im Alltag")
        self.assertEqual(autor2, "Max Mustermann")

        self.assertTrue(titel_stimmt_ueberein("Design_Rationale", "Design Rationale"))
        self.assertFalse(titel_stimmt_ueberein("# Design_Rationale", "Design Rationale"))

    def test_titel_und_autor_bereinigen_entfernt_vertauschung_und_doppelung(self):
        titel, autor = titel_und_autor_bereinigen(
            "Max Mustermann", "Career Event Essay (EN)"
        )
        self.assertEqual(titel, "Career Event Essay")
        self.assertEqual(autor, "Max Mustermann")

        titel2, autor2 = titel_und_autor_bereinigen(
            "Aufsatz: Finanzmärkte - Max Mustermann", "Max Mustermann"
        )
        self.assertEqual(titel2, "Finanzmärkte")
        self.assertEqual(autor2, "Max Mustermann")

        titel3, autor3 = titel_und_autor_bereinigen(
            "Design Rationale: Los Angeles Restaurant Location",
            "Team 7: Anna Schmidt, Max Mustermann, Lisa Weber",
        )
        self.assertEqual(titel3, "Design Rationale: Los Angeles Restaurant Location")
        self.assertEqual(autor3, "Team 7: Anna Schmidt, Max Mustermann, Lisa Weber")

    def test_ist_autorenname_faelle(self):
        self.assertTrue(ist_autorenname("Max Mustermann"))
        self.assertTrue(ist_autorenname("Erika Musterfrau"))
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
        self.assertEqual(
            sprache_erkennen(
                "Dieser kurze Absatz zeigt die Entwicklung in der Praxis.",
                vorgegeben="en",
            ),
            "de",
        )
        self.assertEqual(sprache_aus_dateiname("Aufsatz - Autor (EN).txt"), "en")
        self.assertEqual(sprache_aus_dateiname("Bericht [FR].md"), "fr")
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
        self.assertIn('"code(\\"x\\")"', ausgabe)
        self.assertNotIn('["code(\\"x\\")"]', ausgabe)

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
            "Überschrift Eins",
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
            zeilen, fmt="atk"
        )
        self.assertIn("Zweiter Absatz nach der URL muss vollständig erhalten bleiben.", typst_body)
        self.assertIn("Dritter Absatz nach der Tabelle.", typst_body)
        self.assertIn("#table(", typst_body)
        self.assertIn("https://example.org/bericht", urls)
        self.assertEqual(bib_eintraege, ["https://example.org/bericht"])
        self.assertFalse(hat_einzuege)

    def test_dois_im_fliesstext_werden_erfasst_und_dedupliziert(self):
        text = (
            "Erster Verweis auf doi:10.1234/beispiel.alpha im Text.\n"
            "Zweiter Verweis auf https://doi.org/10.1234/beispiel.alpha.\n"
            "Dritter Verweis auf 10.5678/studie-42.\n"
        )
        urls = urls_aus_text_extrahieren(text)
        self.assertEqual(
            urls,
            [
                "https://doi.org/10.1234/beispiel.alpha",
                "https://doi.org/10.5678/studie-42",
            ],
        )

        koerper, erfasste_urls, _, _, _ = textkoerper_zu_typst(
            [
                "Ein Absatz erwähnt doi:10.1234/beispiel.alpha im Fließtext. "
                "Ein zweiter Satz steht daneben."
            ],
            fmt="br",
        )
        self.assertIn("doi:", koerper)
        self.assertIn("https://doi.org/10.1234/beispiel.alpha", koerper)
        self.assertEqual(erfasste_urls, ["https://doi.org/10.1234/beispiel.alpha"])

    def test_nummerierte_listen_ohne_doppelte_nummerierung(self):
        zeilen = [
            "1. Erster Listenpunkt mit mehreren Sätzen. Zweiter Satz.",
            "2. Zweiter Listenpunkt mit mehreren Sätzen. Zweiter Satz.",
            "3) Dritter Listenpunkt mit Klammer.",
            "",
            "- Erster Stichpunkt",
            "* Zweiter Stichpunkt",
        ]
        typst_body, _, _, _, _ = textkoerper_zu_typst(zeilen, fmt="atk")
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

    def test_raute_ueberschriftensyntax_entfernt(self):
        zeilen = [
            "# Kein Sondertitel",
            "",
            "## Untertitel mit Raute",
            "",
            "Dies ist ein normaler Absatz mit zwei Sätzen. Er prüft das Verhalten ohne Rauten-Syntax.",
        ]
        typst_body, _, _, _, _ = textkoerper_zu_typst(zeilen, fmt="br")
        self.assertNotIn("render_section_heading([Kein Sondertitel]", typst_body)
        self.assertNotIn("render_section_heading([Untertitel mit Raute]", typst_body)
        self.assertIn(r"\# Kein Sondertitel", typst_body)
        self.assertIn(r"\#\# Untertitel mit Raute", typst_body)


class TestSchriftartenFormateUndOfflineTypst(unittest.TestCase):
    """Prüft alle Schriftarten, die drei unveränderten Formate (BR, ATK, APA) und die CLI-Anpassungen."""

    def test_nur_drei_formate_konfiguriert(self):
        self.assertEqual(set(FORMAT_PROFILE.keys()), {"br", "atk", "apa"})
        self.assertEqual(STANDARD_FORMAT, "br")

        # Ehemalige Eigenschaften von br2 -> br
        br = FORMAT_PROFILE["br"]
        self.assertEqual(br.spalten, 2)
        self.assertEqual(br.spaltensteg, "6.0mm")
        self.assertEqual(br.standardschrift, "pt serif")
        self.assertEqual(br.schriftgroesse_pt, 12.0)
        self.assertEqual((br.rand_x, br.rand_y), ("22mm", "24mm"))
        self.assertTrue(br.blocksatz)
        self.assertTrue(br.silbentrennung)
        self.assertFalse(br.initial_aktiv)

        # Ehemalige Eigenschaften von atk2 -> atk
        atk = FORMAT_PROFILE["atk"]
        self.assertEqual(atk.spalten, 3)
        self.assertEqual(atk.spaltensteg, "5.5mm")
        self.assertEqual(atk.standardschrift, "faustina")
        self.assertEqual(atk.schriftgroesse_pt, 9.0)
        self.assertEqual((atk.rand_x, atk.rand_y), ("16mm", "18mm"))
        self.assertTrue(atk.blocksatz)
        self.assertTrue(atk.silbentrennung)
        self.assertTrue(atk.initial_aktiv)
        self.assertEqual(atk.initial_hoehe, 3)
        self.assertEqual(atk.initial_gewicht, "regular")

        # Ehemalige Eigenschaften von apa -> apa
        apa = FORMAT_PROFILE["apa"]
        self.assertEqual(apa.papier, "us-letter")
        self.assertEqual(apa.spalten, 1)
        self.assertEqual(apa.standardschrift, "tinos")
        self.assertEqual(apa.schriftgroesse_pt, 12.0)
        self.assertEqual((apa.rand_x, apa.rand_y), ("25.4mm", "25.4mm"))
        self.assertFalse(apa.blocksatz)
        self.assertFalse(apa.silbentrennung)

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

    def test_alle_formate_kompilieren_offline_mit_bild_und_markdown(self):
        text = (
            "Career Event Essay\n"
            "Max Mustermann\n"
            "14. November 2026\n\n"
            "Erster Absatz beginnt mit einem echten Buchstaben, damit das Initial sauber funktioniert. "
            "Dieser Satz enthält **Fettdruck**, _Kursivschrift_ und `Code`.\n\n"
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

            for dateiname in ("Aufsatz - Max Mustermann (EN).txt", "Aufsatz - Max Mustermann (EN).md"):
                pfad = os.path.join(tmp, dateiname)
                with open(pfad, "w", encoding="utf-8") as f:
                    f.write(text)

            alter_cache = os.environ.get("TYPST_PACKAGE_CACHE_PATH")
            leerer_cache = os.path.join(tmp, "leerer_paketcache")
            os.makedirs(leerer_cache, exist_ok=True)
            os.environ["TYPST_PACKAGE_CACHE_PATH"] = leerer_cache
            try:
                for fmt_flag in ("-BR", "-br", "-ATK", "-atk", "-APA", "-apa"):
                    for endung in ("txt", "md"):
                        quellpfad = os.path.join(tmp, f"Aufsatz - Max Mustermann (EN).{endung}")
                        pdf_pfad = os.path.join(tmp, f"ausgabe_{fmt_flag.lstrip('-')}_{endung}.pdf")
                        puffer_out = io.StringIO()
                        puffer_err = io.StringIO()
                        with contextlib.redirect_stdout(puffer_out), contextlib.redirect_stderr(puffer_err):
                            code = hauptprogramm([fmt_flag, "-o", pdf_pfad, quellpfad])
                        self.assertEqual(
                            code,
                            0,
                            f"Format '{fmt_flag}' (.{endung}) fehlgeschlagen:\n{puffer_out.getvalue()}\n{puffer_err.getvalue()}",
                        )
                        self.assertTrue(os.path.isfile(pdf_pfad))
                        self.assertGreater(os.path.getsize(pdf_pfad), 1000)
            finally:
                if alter_cache is None:
                    os.environ.pop("TYPST_PACKAGE_CACHE_PATH", None)
                else:
                    os.environ["TYPST_PACKAGE_CACHE_PATH"] = alter_cache

    def test_silbentrennung_flattersatz_blocksatz_raender_und_groessen(self):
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
            with open(en_txt, "w", encoding="utf-8") as f:
                f.write(englischer_text)
            with open(de_txt, "w", encoding="utf-8") as f:
                f.write(deutscher_text)

            # Standard BR: 12pt PT Serif, Blocksatz, Silbentrennung mit 200% Trennkosten und feinem Tracking
            typst_br = dokument_typst_erzeugen(de_txt, "br")
            self.assertIn('lang: "de"', typst_br)
            self.assertIn('"PT Serif"', typst_br)
            self.assertIn("size: 12pt,", typst_br)
            self.assertIn("hyphenate: true", typst_br)
            self.assertIn("costs: (hyphenation: 200%, orphan: 150%, widow: 150%)", typst_br)
            self.assertIn("tracking: (min: -0.01em, max: 0.02em)", typst_br)
            self.assertNotIn("0.07em", typst_br)
            self.assertIn("justify: true", typst_br)
            self.assertIn('linebreaks: "optimized"', typst_br)
            self.assertIn("margin: (x: 22mm, top: 24mm, bottom: 24mm)", typst_br)

            # Flattersatz (-F) ohne -S deaktiviert Silbentrennung; mit -S nutzt er optimized + 600%
            typst_br_f = dokument_typst_erzeugen(de_txt, "br", linksbuendig=True)
            self.assertIn("hyphenate: false", typst_br_f)
            self.assertIn('linebreaks: "simple"', typst_br_f)
            typst_br_fs = dokument_typst_erzeugen(de_txt, "br", linksbuendig=True, silbentrennung=True)
            self.assertIn("hyphenate: true", typst_br_fs)
            self.assertIn("costs: (hyphenation: 600%, orphan: 150%, widow: 150%)", typst_br_fs)
            self.assertIn('linebreaks: "optimized"', typst_br_fs)

            # ATK: 9pt Faustina, Dropcap, 3 Spalten
            typst_atk = dokument_typst_erzeugen(de_txt, "atk")
            self.assertIn('"Faustina"', typst_atk)
            self.assertIn("size: 9pt,", typst_atk)
            self.assertIn("columns: 3", typst_atk)
            self.assertIn("justify: auto,", typst_atk)

            # APA Standard + APA mit -S, -B, -rK, -g 10
            de_apa_txt = os.path.join(tmp, "bericht_apa_de.txt")
            with open(de_apa_txt, "w", encoding="utf-8") as f:
                f.write(
                    deutscher_text
                    + "\n\nMüller, A. (2023). Klimawandel in Europa. "
                    "Zeitschrift für Praxis, 12(3), 45–60.\n"
                )
            typst_apa = dokument_typst_erzeugen(de_apa_txt, "apa")
            self.assertTrue(typst_apa.startswith('#show link: set text(fill: rgb("#000000"))'))
            self.assertIn('lang: "de"', typst_apa)
            self.assertIn("Literaturverzeichnis", typst_apa)
            self.assertIn("margin: (x: 25.4mm, top: 25.4mm, bottom: 25.4mm)", typst_apa)
            self.assertIn("justify: false", typst_apa)

            typst_apa_s = dokument_typst_erzeugen(
                de_apa_txt, "apa", schriftgroesse=10.0, raender="k", linksbuendig=False, silbentrennung=True
            )
            self.assertIn("margin: (x: 10mm, top: 12mm, bottom: 12mm)", typst_apa_s)
            self.assertIn("size: 10pt,", typst_apa_s)
            self.assertIn("justify: true", typst_apa_s)
            self.assertIn("hyphenate: true", typst_apa_s)
            self.assertIn("costs: (hyphenation: 200%, orphan: 150%, widow: 150%)", typst_apa_s)

            # Alle 4 Randoptionen -rK, -rM, -rG, -rR prüfen
            erwartete_raender = {
                "k": "margin: (x: 10mm, top: 12mm, bottom: 12mm)",
                "m": "margin: (x: 16mm, top: 18mm, bottom: 18mm)",
                "g": "margin: (x: 22mm, top: 24mm, bottom: 24mm)",
                "r": "margin: (x: 34mm, top: 36mm, bottom: 36mm)",
            }
            for schluessel, erwartung in erwartete_raender.items():
                self.assertIn(erwartung, dokument_typst_erzeugen(de_txt, "br", raender=schluessel))

            # Schriftgrößen 6-12 und Schriftart-Auswahl prüfen
            typst_klein = dokument_typst_erzeugen(de_txt, "br", schriftgroesse=6.0, schrift_arg="Liberation Serif")
            self.assertIn('"Liberation Serif"', typst_klein)
            self.assertIn("size: 6pt,", typst_klein)

            # End-to-End CLI mit -F, -B, -S und Silbentrennung-Prüfung
            hat_pdftotext = shutil.which("pdftotext") is not None
            pruefungen = [
                (["-BR", "-B"], en_txt, "en_br_blocksatz", True),
                (["-BR", "-F"], en_txt, "en_br_flattersatz_ohne_s", False),
                (["-BR", "-F", "-S"], en_txt, "en_br_flattersatz_mit_s", True),
                (["-ATK", "-B"], de_txt, "de_atk_blocksatz", True),
                (["-APA", "-S"], de_txt, "de_apa_silbentrennung", True),
            ]
            for flags, eingabe, name, erwartet_trennung in pruefungen:
                pdf_pfad = os.path.join(tmp, f"{name}.pdf")
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    code = hauptprogramm(flags + ["-o", pdf_pfad, eingabe])
                self.assertEqual(code, 0, f"Umwandlung für '{name}' fehlgeschlagen")
                self.assertTrue(os.path.isfile(pdf_pfad))
                if hat_pdftotext:
                    anzahl = _trennungen_im_pdf(pdf_pfad)
                    if erwartet_trennung:
                        self.assertGreater(anzahl, 0, f"Keine Silbentrennung in '{name}'")
                    else:
                        self.assertEqual(anzahl, 0, f"Unerwartete Silbentrennung in '{name}'")

            # Realistischer Fließtext: Silbentrennung bleibt zurückhaltend (< 25 % der Zeilen)
            normal_text = (
                "Die wirtschaftliche Entwicklung europäischer Innenstädte steht gegenwärtig vor einem "
                "tiefgreifenden Wandel. Während klassische Einzelhandelsflächen unter dem Druck veränderter "
                "Konsumgewohnheiten leiden, gewinnen gemischt genutzte Quartiere mit Gastronomie, Handwerk "
                "und kulturellen Angeboten deutlich an Bedeutung.\n\n"
                "Ein wesentlicher Erfolgsfaktor liegt in der systematischen Verknüpfung von Verkehrsplanung "
                "und lokaler Aufenthaltsqualität. Wenn Straßenräume beruhigt, Fußwege verbreitert und "
                "schattige Aufenthaltsbereiche geschaffen werden, steigt nachweislich die Verweildauer.\n\n"
                "Auch digitale Werkzeuge leisten heute einen wichtigen Beitrag zur Standortbewertung. "
                "Anhand anonymisierter Bewegungsdaten und demografischer Prognosen lassen sich Potenziale "
                "einzelner Straßenzüge wesentlich genauer einschätzen als noch vor wenigen Jahren.\n"
            )
            normal_pfad = os.path.join(tmp, "normal_de.txt")
            with open(normal_pfad, "w", encoding="utf-8") as f:
                f.write(normal_text)
            for fmt_flag in ("-BR", "-ATK"):
                pdf_norm = os.path.join(tmp, f"normal_{fmt_flag.lstrip('-')}.pdf")
                with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                    code = hauptprogramm([fmt_flag, "-o", pdf_norm, normal_pfad])
                self.assertEqual(code, 0)
                if hat_pdftotext:
                    trennungen = _trennungen_im_pdf(pdf_norm)
                    bbox_norm = subprocess.check_output(["pdftotext", "-bbox", pdf_norm, "-"], text=True)
                    spalten_breite = 295 if fmt_flag == "-BR" else 195
                    zeilen_koord = {
                        (int(float(m.group(1)) // spalten_breite), round(float(m.group(2)), 1))
                        for m in re.finditer(r'<word xMin="([\d.]+)" yMin="([\d.]+)"', bbox_norm)
                    }
                    self.assertGreater(len(zeilen_koord), 20)
                    self.assertLess(
                        trennungen / len(zeilen_koord),
                        0.35,
                        f"Zu aggressive Silbentrennung in {fmt_flag}: {trennungen}/{len(zeilen_koord)}",
                    )

    def test_literatur_aus_behaelt_links_klickbar_ohne_literaturverzeichnis(self):
        text = (
            "Einleitung\n\n"
            "Siehe die Übersicht unter https://example.org/uebersicht sowie [Bericht](https://example.org/bericht).\n\n"
            "https://example.org/isoliert\n\n"
            "Sources\n\n"
            "Office of Finance. (2026). Business Listings. "
            "https://public.tableau.com/authoring/MusterTabelle/Blatt1#1\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            txt_pfad = os.path.join(tmp, "quellen_test.txt")
            with open(txt_pfad, "w", encoding="utf-8") as f:
                f.write(text)

            typst_aus = dokument_typst_erzeugen(txt_pfad, "br", literatur_aus=True)
            self.assertNotIn("hanging-indent:", typst_aus)
            self.assertNotIn("Literaturverzeichnis", typst_aus)
            self.assertNotIn("References", typst_aus)
            self.assertIn("#render_section_heading([Sources]", typst_aus)
            self.assertIn("Office of Finance. (2026). Business Listings.", typst_aus)
            self.assertIn('#link("https://example.org/uebersicht")[', typst_aus)
            self.assertIn('#link("https://example.org/bericht")[Bericht]', typst_aus)
            self.assertIn('#link("https://example.org/isoliert")[', typst_aus)
            self.assertIn('#link("https://public.tableau.com/authoring/MusterTabelle/Blatt1#1")[', typst_aus)

            pdf_pfad = os.path.join(tmp, "ohne_lit.pdf")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                code = hauptprogramm(["-BR", "-L", "-o", pdf_pfad, txt_pfad])
            self.assertEqual(code, 0)
            self.assertTrue(os.path.isfile(pdf_pfad))

            with open(pdf_pfad, "rb") as f:
                pdf_bytes = f.read()
            self.assertIn(b"https://example.org/isoliert", pdf_bytes)
            self.assertIn(b"https://public.tableau.com/authoring/MusterTabelle/Blatt1#1", pdf_bytes)

    def test_absatzabstaende_und_einzuege_inkl_literaturverzeichnis(self):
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

            typst_abstand = dokument_typst_erzeugen(p_abstand, "br")
            self.assertIn("#v(0.8em)", typst_abstand)
            self.assertIn("bottom: 3.5mm", typst_abstand)
            self.assertIn("hanging-indent: 6mm", typst_abstand)
            self.assertNotIn("#h(3.8mm)", typst_abstand)

            typst_einzug = dokument_typst_erzeugen(p_einzug, "br")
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
                src = dokument_typst_erzeugen(txt_pfad, fmt)
                self.assertIn('#image("', src, f"Bild nicht erkannt in Format '{fmt}'")
                self.assertIn("#strong[Figure 1.]", src, f"Figure-Präfix nicht fett in '{fmt}'")
                self.assertIn("#emph[Top 15 ZIP codes by active restaurants.]", src, f"Bildunterschrift nicht kursiv in '{fmt}'")
                self.assertIn("#strong[Abbildung 2:]", src, f"Abbildung-Präfix nach Leerzeile nicht erkannt in '{fmt}'")
                self.assertIn(r"\#\# kein\_bild.png", src, f"## darf keine Bild- oder Überschriftssyntax sein in '{fmt}'")
                self.assertNotIn(r"render_section_heading([kein\_bild.png]", src, f"## darf nicht entfernt werden in '{fmt}'")
                erwartet_bu_just = "justify: false" if fmt == "apa" else "justify: true"
                self.assertIn(
                    f"#set par({erwartet_bu_just}, leading: 0.48em, first-line-indent: 0pt)",
                    src,
                    f"Bildunterschrift übernimmt Blocksatz nicht korrekt in '{fmt}'",
                )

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

            # Umschalten über -F / -B beeinflusst auch die Bildunterschriften
            src_br_flatter = dokument_typst_erzeugen(txt_pfad, "br", linksbuendig=True)
            self.assertIn("#set par(justify: false, leading: 0.48em, first-line-indent: 0pt)", src_br_flatter)
            src_apa_block = dokument_typst_erzeugen(txt_pfad, "apa", linksbuendig=False)
            self.assertIn("#set par(justify: true, leading: 0.48em, first-line-indent: 0pt)", src_apa_block)

    def test_gruppierte_beschriftung_ohne_abstaende_ueber_alle_formate_ausser_apa(self):
        text = (
            "Projektbericht Restaurantstandorte\n"
            "Team 7: Anna Schmidt, Max Mustermann, Lisa Weber\n"
            "Kurs 101 Datenanalyse 1\n"
            "Professor Martin Wagner\n"
            "06.12.26\n\n"
            "Zielpublikum, Entscheidungen & Empfehlungen\n\n"
            "Dies ist ein regulärer Absatz mit zwei Sätzen. Er darf nicht als Beschriftung gelten.\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            txt_pfad = os.path.join(tmp, "Design Rationale.txt")
            with open(txt_pfad, "w", encoding="utf-8") as f:
                f.write(text)

            for fmt in FORMAT_PROFILE:
                src = dokument_typst_erzeugen(txt_pfad, fmt)
                if fmt == "apa":
                    self.assertNotIn("06.12.26\n  ]", src)
                    continue
                self.assertIn('#text(style: "italic", fill: rgb("#000000"))[', src, f"Gruppierung fehlt in '{fmt}'")
                self.assertIn("Projektbericht Restaurantstandorte #linebreak()", src, f"Zeilenumbruch fehlt in '{fmt}'")
                self.assertIn("06.12.26", src, f"Datum in Gruppe fehlt in '{fmt}'")
                self.assertNotIn("render_section_heading([Projektbericht Restaurantstandorte]", src, f"Darf keine Überschrift sein in '{fmt}'")
                self.assertNotIn("render_section_heading([Kurs 101 Datenanalyse 1]", src, f"Darf keine Überschrift sein in '{fmt}'")
                self.assertIn("render_section_heading([Zielpublikum, Entscheidungen & Empfehlungen]", src, f"Echte Überschrift fehlt in '{fmt}'")

    def test_automatische_schriftinstallation_laedt_fehlende_schriften(self):
        with tempfile.TemporaryDirectory() as tmp:
            ziel_ordner = os.path.join(tmp, "Schriftarten")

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
                f.write("Design Rationale\n\nDies ist ein kurzer Testabsatz.\n")

            src_br = dokument_typst_erzeugen(txt_pfad, "br")
            self.assertIn("[Design Rationale]", src_br)
            self.assertNotIn("Design_Rationale", src_br)
            self.assertNotIn("render_section_heading([Design Rationale]", src_br)

            src_apa = dokument_typst_erzeugen(txt_pfad, "apa")
            self.assertIn("[Design Rationale]", src_apa)
            self.assertNotIn("Design_Rationale", src_apa)

            txt_mit_autor = os.path.join(tmp, "Mein_Aufsatz_-_Max_Mustermann.txt")
            with open(txt_mit_autor, "w", encoding="utf-8") as f:
                f.write("Erster Absatz ohne separaten Titel.\n")
            src_autor = dokument_typst_erzeugen(txt_mit_autor, "br")
            self.assertIn("[Mein Aufsatz]", src_autor)
            self.assertIn("Max Mustermann", src_autor)
            self.assertNotIn("Mein_Aufsatz", src_autor)

            pdf_pfad = os.path.join(tmp, "Design_Rationale.pdf")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                erfolg = datei_umwandeln(txt_pfad, ausgabepfad=pdf_pfad, format_vorgabe="br", literatur_aus=True)
            self.assertTrue(erfolg)
            self.assertTrue(os.path.isfile(pdf_pfad))

    def test_literaturverzeichnis_blocksatz_und_flattersatz_konsistent_alle_formate(self):
        inhalt = (
            "First analytical paragraph without indentation. It contains two English sentences for clean body typography.\n"
            "\tSecond indented paragraph with enough English words across the columns. This tests alignment consistently.\n\n"
            "Sources\n\n"
            "https://data.example.org/statistics/Business-Listings/6rrh-rzua/about_data\n"
            "https://public.tableau.com/authoring/MusterTabelle/Blatt1#1\n"
        )
        fake_meta = {
            "https://data.example.org/statistics/Business-Listings/6rrh-rzua/about_data": {
                "author": "Office of Finance",
                "year": "2026",
                "title": "Business Listings Overview",
                "source": "Data.example.org",
            },
            "https://public.tableau.com/authoring/MusterTabelle/Blatt1#1": {
                "author": "M, E.",
                "year": "2026",
                "title": "MusterTabelle: Standortansicht",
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
                ist_blocksatz = fmt != "apa"
                self.assertEqual(bool(profil.blocksatz), ist_blocksatz, f"Blocksatz-Vorgabe unerwartet in '{fmt}'")
                src = dokument_typst_erzeugen(txt_pfad, fmt)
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

                src_flatter = dokument_typst_erzeugen(txt_pfad, fmt, linksbuendig=True)
                bib_flatter = src_flatter[src_flatter.rfind("#render_section_heading(["):]
                self.assertIn("justify: false", bib_flatter)
                self.assertIn('linebreaks: "simple"', bib_flatter)

                src_block = dokument_typst_erzeugen(txt_pfad, fmt, linksbuendig=False)
                bib_block = src_block[src_block.rfind("#render_section_heading(["):]
                self.assertIn("justify: true", bib_block)
                self.assertIn('linebreaks: "optimized"', bib_block)

            pdf_br = os.path.join(tmp, "konsistenz_br.pdf")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                ok = datei_umwandeln(txt_pfad, ausgabepfad=pdf_br, format_vorgabe="br")
            self.assertTrue(ok)
            self.assertTrue(os.path.isfile(pdf_br))

            if shutil.which("pdftotext"):
                bbox_blk = subprocess.check_output(["pdftotext", "-bbox", pdf_br, "-"], text=True)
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
                self.assertLess(max(abstaende_src), 10.5, f"Zu großer Wortabstand im Blocksatz: {abstaende_src}")

            pdf_br_flatter = os.path.join(tmp, "konsistenz_br_flatter.pdf")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                ok_fl = datei_umwandeln(txt_pfad, ausgabepfad=pdf_br_flatter, format_vorgabe="br", linksbuendig=True)
            self.assertTrue(ok_fl)
            if shutil.which("pdftotext"):
                bbox_fl = subprocess.check_output(["pdftotext", "-bbox", pdf_br_flatter, "-"], text=True)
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
        self.assertEqual(autorenname_nach_apa("Muster, A. J."), "Muster, A. J.")
        self.assertEqual(autorenname_nach_apa("Max Mustermann"), "Mustermann, M.")
        self.assertTrue(ist_organisationsname("Office of Finance"))
        self.assertTrue(ist_organisationsname("Robert Koch-Institut"))
        self.assertEqual(
            autoren_eintraege_nach_apa([("Office of Finance", True), ("Alex Berger", False)]),
            "Office of Finance & Berger, A.",
        )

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
        self.assertFalse(ist_generischer_titel("Business Listings"))

        geparst = urllib.parse.urlparse(
            "https://data.example.org/statistics/Business-Listings/6rrh-rzua/about_data"
        )
        self.assertEqual(
            titel_aus_url_pfad(geparst, "data.example.org"),
            "Business Listings",
        )

    def test_markdown_syntax_in_quellenangaben_wird_bereinigt(self):
        with mock.patch("module.zitate.link_untersuchen", return_value=None):
            link_quelle = zitat_nach_apa7(
                "[Analyse der Wirkstoffprüfung](https://example.org/bericht)"
            )
        self.assertIn("_Analyse der Wirkstoffprüfung._", link_quelle["formatted"])
        self.assertIn("https://example.org/bericht", link_quelle["formatted"])
        self.assertNotIn("[Analyse", link_quelle["formatted"])
        self.assertNotIn("](https", link_quelle["formatted"])

        betont = zitat_nach_apa7("**Muster, A. (2023).** _Werk der Beispiele._")
        self.assertEqual(betont["formatted"], "Muster, A. (2023). _Werk der Beispiele._")

    def test_fragezeichen_am_titelende_erhaelt_keinen_zusatzpunkt(self):
        with mock.patch("module.zitate.link_untersuchen", return_value={
            "author": "Wirtschaft im Südwesten",
            "year": "2026",
            "title": "Einfach nur ein Bombengeschäft?",
            "source": "Wirtschaft im Südwesten",
        }):
            quelle = zitat_nach_apa7("https://www.wirtschaft-im-suedwesten.example/dossiers/bombengeschaeft")
        self.assertIn("_Einfach nur ein Bombengeschäft?_", quelle["formatted"])
        self.assertNotIn("?.", quelle["formatted"])

    def test_html_parser_ignoriert_skripte_noscript_url_autoren_und_nutzt_graph(self):
        html = (
            "<html><head>"
            '<meta content="Beispiel Zeitung" property="og:site_name">'
            '<meta property="article:author" content="https://www.beispiel-zeitung.example/people/alex-berger">'
            '<script>var epoch = "1970-01-01";</script>'
            '<noscript>Notice from December 1, 2016: browser unsupported.</noscript>'
            '<script type="application/ld+json">'
            '{"@context":"https://schema.org","@graph":[{"@type":"BreadcrumbList","itemListElement":[]},'
            '{"@type":"NewsArticle","headline":"Sauberer Artikel &amp; Analyse",'
            '"datePublished":"2023-02-10T12:00:00Z",'
            '"author":[{"@type":"Person","name":"Alex Berger"},{"@type":"Organization","name":"Office of Finance"}]}]}'
            "</script></head><body>"
            "<footer>Stand 2099</footer>"
            "<p>From January 1, 2098 providing age will apply.</p>"
            "</body></html>"
        )
        meta = _html_metadaten_extrahieren(html, "https://www.beispiel-zeitung.example/story/test", "beispiel-zeitung.example", {})
        self.assertEqual(meta["titel"], "Sauberer Artikel & Analyse")
        self.assertEqual(meta["jahr"], "2023")
        self.assertEqual(meta["autoren_str"], "Berger, A. & Office of Finance")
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
                    "name": "Business Listings",
                    "attribution": "Office of Finance",
                    "publicationDate": 1794762537,
                })
            if "/profile/api/single_workbook/MusterTabelle" in u:
                return _fake_antwort({
                    "title": "MusterTabelle",
                    "defaultViewName": "Standortansicht",
                    "authorDisplayName": "E M",
                    "lastPublishDate": 1796501856928,
                })
            if "esummary.fcgi" in u:
                return _fake_antwort({
                    "result": {
                        "12345678": {
                            "title": "Beispielstudie zur Wirkstoffprüfung.",
                            "pubdate": "2019 Sep 11",
                            "fulljournalname": "Zeitschrift für Beispielmedizin",
                            "authors": [{"name": "Mustermann AJ"}, {"name": "Beispiel T"}],
                        }
                    }
                })
            if "de.wikipedia.org" in u:
                return _fake_antwort(
                    '<html><head><script type="application/ld+json">'
                    '{"@type":"Article","name":"Beispielort","dateModified":"2024-05-01T10:00:00Z",'
                    '"author":{"@type":"Organization","name":"Autoren der Wikimedia-Projekte"}}'
                    "</script></head><body></body></html>",
                    content_type="text/html; charset=utf-8",
                )
            raise OSError(f"Unbekannte Test-URL: {u}")

        with tempfile.TemporaryDirectory() as tmp:
            cache_datei = os.path.join(tmp, "zitate_cache.json")
            with open(cache_datei, "w", encoding="utf-8") as f:
                json.dump(
                    {
                        "https://public.tableau.com/authoring/MusterTabelle/Blatt1#1": {
                            "author": "Public.tableau.com",
                            "year": "1970",
                            "title": "Tableau",
                            "source": "",
                        },
                        "https://data.example.org/statistics/Business-Listings/6rrh-rzua/about_data": {
                            "author": "Data.example.org",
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
                    "https://data.example.org/statistics/Business-Listings/6rrh-rzua/about_data"
                )
                self.assertEqual(socrata["v"], AKTUELLE_CACHE_VERSION)
                self.assertEqual(socrata["author"], "Office of Finance")
                self.assertEqual(socrata["year"], "2026")
                self.assertEqual(socrata["title"], "Business Listings")

                tableau = link_untersuchen("https://public.tableau.com/authoring/MusterTabelle/Blatt1#1")
                self.assertEqual(tableau["author"], "M, E.")
                self.assertEqual(tableau["year"], "2026")
                self.assertEqual(tableau["title"], "MusterTabelle: Standortansicht")
                self.assertEqual(tableau["source"], "Tableau Public")

                pubmed = link_untersuchen("https://pubmed.ncbi.nlm.nih.gov/12345678/")
                self.assertEqual(pubmed["author"], "Mustermann, A. J. & Beispiel, T.")
                self.assertEqual(pubmed["year"], "2019")
                self.assertEqual(pubmed["source"], "Zeitschrift für Beispielmedizin")

                wiki = zitat_nach_apa7("https://de.wikipedia.org/wiki/Beispielort")
                self.assertIn("Wikipedia. (2024). _Beispielort._", wiki["formatted"])
                self.assertNotIn("der Wikimedia-Projekte", wiki["formatted"])

    def test_web_pdf_metadaten_werden_ausgelesen(self):
        if not shutil.which("pdfinfo"):
            self.skipTest("pdfinfo nicht installiert")
        with tempfile.TemporaryDirectory() as tmp:
            roh_txt = os.path.join(tmp, "bericht.txt")
            roh_pdf = os.path.join(tmp, "bericht.pdf")
            with open(roh_txt, "w", encoding="utf-8") as f:
                f.write("Dies ist ein Testbericht vom Juni 2025.\n")
            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                ok = datei_umwandeln(
                    roh_txt,
                    ausgabepfad=roh_pdf,
                    titel="Klimabericht Europa",
                    autor="Anna Schmidt",
                    format_vorgabe="br",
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


class TestTypografischeAnfuehrungszeichen(unittest.TestCase):
    """Prüft sprachabhängige echte Anführungszeichen und den Schutz bestehender Guillemets."""

    def test_anfuehrungszeichen_je_sprache(self):
        probe = '''"Hallo" 'Welt' "'Innen'" ('Klammer')'''
        self.assertEqual(
            anfuehrungszeichen_typografisch(probe, "de"),
            "„Hallo“ ‚Welt‘ „‚Innen‘“ (‚Klammer‘)",
        )
        for en_art in ("en", "pt", "nl"):
            self.assertEqual(
                anfuehrungszeichen_typografisch(probe, en_art),
                "“Hallo” ‘Welt’ “‘Innen’” (‘Klammer’)",
            )
        for romanisch in ("es", "it"):
            self.assertEqual(
                anfuehrungszeichen_typografisch(probe, romanisch),
                "«Hallo» “Welt” «“Innen”» (“Klammer”)",
            )
        self.assertEqual(
            anfuehrungszeichen_typografisch(probe, "fr"),
            "«\u00a0Hallo\u00a0» “Welt” «\u00a0“Innen”\u00a0» (“Klammer”)",
        )

    def test_guillemets_und_bereits_echte_bleiben_unberuehrt(self):
        mit_guillemets = "Er sagte: »Dies bleibt exakt so« und ›klein‹."
        for spr in ("de", "en", "es", "fr", "it"):
            self.assertEqual(anfuehrungszeichen_typografisch(mit_guillemets, spr), mit_guillemets)

        gemischt = '''»Außen bleibt "innen wird deutsch" und 'geht's'«'''
        self.assertEqual(
            anfuehrungszeichen_typografisch(gemischt, "de"),
            "»Außen bleibt „innen wird deutsch“ und ‚geht’s‘«",
        )
        self.assertEqual(
            anfuehrungszeichen_typografisch(gemischt, "en"),
            "»Außen bleibt “innen wird deutsch” und ‘geht’s’«",
        )

    def test_apostrophe_elisionen_und_mehrzeilige_absaetze(self):
        de_text = "Max 'M.' Mustermann liest Max' Buch in den '60er Jahren. 's geht's, D'accord, Rock 'n' Roll!"
        self.assertEqual(
            anfuehrungszeichen_typografisch(de_text, "de"),
            "Max ‚M.‘ Mustermann liest Max’ Buch in den ’60er Jahren. ’s geht’s, D’accord, Rock ’n’ Roll!",
        )
        self.assertEqual(
            anfuehrungszeichen_typografisch("'Das ist Max' Buch'", "de"),
            "‚Das ist Max’ Buch‘",
        )
        absatz = absatz_zu_typst(
            [
                "Er schrieb: \"Dies ist ein 'langes Zitat",
                "über zwei Zeilen' mit Ende.\"",
            ],
            sprache="de",
        )
        self.assertIn("„Dies ist ein ‚langes Zitat", absatz)
        self.assertIn("über zwei Zeilen‘ mit Ende.“", absatz)

    def test_markdown_code_und_links_behalten_rohe_anfuehrungszeichen(self):
        ausgabe = inhalt_zu_typst(
            '''Der [Artikel "Test"](https://example.org/a"b) und `code("x", 'y')` sowie **"fett"**.''',
            sprache="de",
        )
        self.assertIn('#link("https://example.org/a\\"b")[Artikel „Test“]', ausgabe)
        self.assertIn(', "code(\\"x\\", \'y\')")', ausgabe)
        self.assertIn("#strong[„fett“]", ausgabe)

    def test_bildunterschrift_zitat_und_pdf_end_to_end(self):
        unterschrift = bildunterschrift_formatieren(
            '''Abbildung 1. "Erster Satz. Zweiter Satz." Weitere 'Info'.''',
            sprache="de",
        )
        self.assertIn("#strong[Abbildung 1.] #emph[„Erster Satz.] Zweiter Satz.“ Weitere ‚Info‘.", unterschrift)

        cit = zitat_nach_apa7(
            '''Mustermann, M. (2024). "Artikel" mit 'Zusatz'. Test Verlag.''',
            sprache="de",
        )
        self.assertIn("_„Artikel“ mit ‚Zusatz‘._", cit["formatted"])

        if not shutil.which("typst") or not shutil.which("pdftotext"):
            return

        with tempfile.TemporaryDirectory() as tmp:
            txt_pfad = os.path.join(tmp, "probe_de.txt")
            pdf_pfad = os.path.join(tmp, "probe_de.pdf")
            with open(txt_pfad, "w", encoding="utf-8") as f:
                f.write(
                    'Mein "Titel" mit »Guillemet«\n'
                    "Autor: Max 'M.' Mustermann\n\n"
                    '"Hallo Welt", sagte er, "das ist ein \'Test\' in `code("x")` und »unberührt«." '
                    "Dies bestätigt sich in deutschen Berichten auch heute immer wieder.\n"
                )
            typst_src = dokument_typst_erzeugen(txt_pfad, fmt="atk")
            self.assertIn("#set smartquote(enabled: false)", typst_src)
            self.assertIn("‚M.‘", typst_src)

            with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
                ok = datei_umwandeln(txt_pfad, ausgabepfad=pdf_pfad, format_vorgabe="atk")
            self.assertTrue(ok)
            pdf_text = subprocess.run(
                ["pdftotext", pdf_pfad, "-"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout
            self.assertIn("Mein „Titel“ mit »Guillemet«", pdf_text)
            self.assertIn("VON MAX ‚M.‘ MUSTERMANN", pdf_text)
            self.assertIn('code("x")', pdf_text)
            self.assertNotIn('„code("x")“', pdf_text)
            self.assertIn("»unberührt«", pdf_text)
            self.assertNotIn("allo Welt„", pdf_text)


if __name__ == "__main__":
    unittest.main()
