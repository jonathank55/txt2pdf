# -*- coding: utf-8 -*-
"""Suche nach Typst und sichere PDF-Kompilierung."""

import os
import re
import shutil
import subprocess
import sys
import time
from typing import List, Optional, Tuple

from .ausgabe import drucke_warnung
from .konfiguration import PAKETE_ORDNER, SCHRIFTARTEN_ORDNER
from .schriftarten import schriften_sicherstellen

TYPST_MINDESTVERSION: Tuple[int, int, int] = (0, 11, 0)


def typst_programm_finden() -> Optional[str]:
    """Findet die ausführbare Typst-Datei plattformübergreifend."""
    gefunden = shutil.which("typst")
    if gefunden:
        return gefunden

    kandidaten = [
        "/opt/homebrew/bin/typst",
        "/home/linuxbrew/.linuxbrew/bin/typst",
        "/usr/local/bin/typst",
        "/usr/bin/typst",
        os.path.expanduser("~/.cargo/bin/typst"),
        os.path.expanduser("~/.local/bin/typst"),
    ]
    if sys.platform == "win32":
        lokal = os.environ.get("LOCALAPPDATA", "")
        programm = os.environ.get("ProgramFiles", r"C:\Program Files")
        if lokal:
            kandidaten.extend([
                os.path.join(lokal, "Programs", "Typst", "bin", "typst.exe"),
                os.path.join(lokal, "Microsoft", "WinGet", "Links", "typst.exe"),
            ])
        kandidaten.extend([
            os.path.join(programm, "Typst", "typst.exe"),
            os.path.expanduser(r"~\.cargo\bin\typst.exe"),
        ])
    for pfad in kandidaten:
        if pfad and os.path.isfile(pfad) and os.access(pfad, os.X_OK):
            return pfad
    return None


def typst_version_ermitteln(typst_prog: str) -> Optional[Tuple[int, int, int]]:
    """Liest die Versionsnummer einer Typst-Installation aus."""
    try:
        ergebnis = subprocess.run(
            [typst_prog, "--version"],
            capture_output=True,
            text=True,
            timeout=5,
        )
    except Exception:
        return None
    if ergebnis.returncode != 0:
        return None
    m = re.search(r"(\d+)\.(\d+)(?:\.(\d+))?", ergebnis.stdout or "")
    if not m:
        return None
    return int(m.group(1)), int(m.group(2)), int(m.group(3) or 0)


def _ausgabe_entfernen(pfad: str) -> None:
    """Entfernt eine veraltete Ausgabedatei, sofern vorhanden."""
    if os.path.exists(pfad):
        try:
            os.remove(pfad)
        except OSError:
            pass


def typst_kompilieren(typst_quelltext: str, ausgabe_pdf: str) -> Optional[str]:
    """Kompiliert Typst-Quelltext zu einer PDF-Datei. Gibt bei Erfolg None zurück, sonst die Fehlermeldung."""
    typst_prog = typst_programm_finden()
    if not typst_prog:
        return (
            "Typst wurde nicht gefunden. Bitte Typst installieren und sicherstellen, "
            "dass 'typst' im PATH liegt."
        )

    version = typst_version_ermitteln(typst_prog)
    if version is not None and version < TYPST_MINDESTVERSION:
        return (
            f"Typst {version[0]}.{version[1]}.{version[2]} ist zu alt. "
            f"Benötigt wird mindestens Version "
            f"{TYPST_MINDESTVERSION[0]}.{TYPST_MINDESTVERSION[1]}.{TYPST_MINDESTVERSION[2]}."
        )

    schriften_sicherstellen(still=True)

    abs_ausgabe = os.path.abspath(ausgabe_pdf)
    os.makedirs(os.path.dirname(abs_ausgabe), exist_ok=True)
    temp_typ = f"{abs_ausgabe}.tmp_{os.getpid()}_{int(time.time() * 1000)}.typ"

    befehl: List[str] = [typst_prog, "compile"]
    if sys.platform == "win32":
        laufwerk, _ = os.path.splitdrive(abs_ausgabe)
        if laufwerk:
            befehl.extend(["--root", f"{laufwerk}\\"])
    else:
        befehl.extend(["--root", "/"])

    if os.path.isdir(SCHRIFTARTEN_ORDNER):
        befehl.extend(["--font-path", SCHRIFTARTEN_ORDNER])
    if os.path.isdir(PAKETE_ORDNER):
        befehl.extend(["--package-path", PAKETE_ORDNER])

    befehl.extend([temp_typ, abs_ausgabe])

    try:
        with open(temp_typ, "w", encoding="utf-8") as f:
            f.write(typst_quelltext)

        ergebnis = subprocess.run(
            befehl,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            timeout=90,
        )
    except subprocess.TimeoutExpired:
        _ausgabe_entfernen(abs_ausgabe)
        return "Zeitüberschreitung beim Kompilieren durch Typst."
    except OSError as fehler:
        _ausgabe_entfernen(abs_ausgabe)
        return f"Start von Typst fehlgeschlagen: {fehler}"
    finally:
        if os.path.exists(temp_typ):
            try:
                os.remove(temp_typ)
            except OSError:
                pass

    if ergebnis.returncode == 0 and os.path.exists(abs_ausgabe) and os.path.getsize(abs_ausgabe) > 0:
        if ergebnis.stderr.strip():
            for zeile in ergebnis.stderr.strip().splitlines():
                if zeile.strip().startswith("warning:"):
                    drucke_warnung(zeile.strip())
        return None

    _ausgabe_entfernen(abs_ausgabe)
    return ergebnis.stderr.strip() or f"Typst beendet mit Rückgabecode {ergebnis.returncode}."
