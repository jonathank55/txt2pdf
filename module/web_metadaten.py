# -*- coding: utf-8 -*-
"""Plattform-, HTML-, JSON-LD-, oEmbed- und PDF-Metadatenextraktion für Webseiten."""

import datetime
from html import unescape
from html.parser import HTMLParser
import json
import os
import re
import shutil
import subprocess
import tempfile
from typing import Any, Dict, List, Optional, Tuple
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET


AKTUELLE_CACHE_VERSION = 4

_GENERISCHE_TITEL = {
    "", "tableau", "experience", "power bi", "arcgis", "dashboard", "about data",
    "index", "index.html", "index.php", "home", "homepage", "startseite",
    "welcome", "willkommen", "login", "log in", "sign in", "sign up", "register",
    "access denied", "forbidden", "403 forbidden", "404", "404 not found",
    "page not found", "not found", "just a moment", "attention required",
    "checking your browser", "verify you are human", "loading", "redirecting",
    "untitled", "ohne titel", "error", "blank page", "new tab", "doi.org", "dx.doi.org",
}

_UNGUELTIGE_AUTOREN = {
    "", "doi.org", "dx.doi.org", "doi", "crossref", "datacite",
    "o. a.", "o.a.", "ohne autor", "n. a.", "n.a.", "untitled", "unknown",
    "redaktion", "admin", "administrator", "editorial", "editorial team",
    "editorial board", "staff", "newsroom", "guest", "anonymous", "none",
    "contributors", "wikipedia contributors", "contributors to wikimedia projects",
    "autoren der wikimedia-projekte", "unnamed", "noreply", "system",
}

_ORGANISATIONS_WOERTER = {
    "office", "department", "dept", "ministry", "minister", "ministerium",
    "bundesamt", "landesamt", "institut", "institute", "university", "universität",
    "hochschule", "college", "school", "academy", "akademie", "foundation",
    "stiftung", "association", "verband", "verein", "gesellschaft",
    "organization", "organisation", "agency", "agentur", "bureau", "behörde",
    "commission", "kommission", "council", "board", "committee", "ausschuss",
    "center", "centre", "zentrum", "bank", "gmbh", "inc", "llc", "ltd", "corp",
    "press", "verlag", "zeitung", "opendata",
    "finance", "treasury", "government", "regierung", "senat", "parlament",
    "bundestag", "wikipedia", "wikimedia", "tableau", "arcgis", "esri",
    "github", "youtube", "rki", "who", "ipcc", "unesco", "unicef", "oecd",
    "eurostat", "destatis", "arxiv", "crossref", "datacite", "nasa", "noaa",
    "usgs", "epa", "cdc", "nih", "nhs", "bbc", "cnn", "reuters", "bloomberg",
    "wirtschaft", "datenbanken", "forum", "portal", "stiftung", "bundesregierung",
}

_ORGANISATIONS_PHRASEN = (
    "city of ", "state of ", "county of ", "town of ", "republic of ",
    "open data", "office of ", "department of ", "ministry of ",
    "los angeles ", "united nations", "world health", "european union",
    "wirtschaft im ", "robert koch",
)

_PFAD_STOPPSEGEMENTE = {
    "about_data", "about", "index", "index.html", "index.htm", "index.php",
    "home", "page", "view", "views", "overview", "detail", "details",
    "abs", "pdf", "download", "downloads", "report", "reports",
    "authoring", "viz", "vizhome", "sheet1", "blatt1", "experience",
    "overall-results",
}

_STANDARD_AGENT = "Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) txt2pdf/2.0"


def _aktuelles_jahr() -> int:
    return datetime.date.today().year


def jahr_aus_wert(
    wert: Any,
    min_jahr: int = 1991,
    max_jahr: Optional[int] = None,
) -> str:
    """Extrahiert und validiert ein plausibles Publikationsjahr aus Text, ISO-Datum oder Zeitstempel."""
    if wert is None or isinstance(wert, bool):
        return ""
    obergrenze = max_jahr if max_jahr is not None else _aktuelles_jahr()

    # Reine Jahreszahlen (auch als Ganzzahl) direkt übernehmen
    if isinstance(wert, (int, float)):
        if float(wert).is_integer() and min_jahr <= int(wert) <= obergrenze:
            return str(int(wert))

    # Numerischer Unix-Zeitstempel (Sekunden oder Millisekunden)
    if isinstance(wert, (int, float)) or (isinstance(wert, str) and re.fullmatch(r"\d{9,14}", wert.strip())):
        try:
            zahl = float(wert)
            if zahl <= 86400:
                return ""
            if zahl > 10_000_000_000:
                zahl /= 1000.0
            jahr_int = datetime.datetime.fromtimestamp(zahl, tz=datetime.timezone.utc).year
            if min_jahr <= jahr_int <= obergrenze:
                return str(jahr_int)
        except Exception:
            return ""
        return ""

    text = str(wert).strip()
    if not text:
        return ""

    # Epoch-Null-Strings konsequent ablehnen
    if text.startswith("1970-01-01"):
        return ""

    kandidaten: List[str] = []
    # ISO / Slash-Datum: YYYY-MM-DD oder YYYY/MM/DD
    kandidaten.extend(re.findall(r"\b((?:19|20)\d{2})[-/](?:0?[1-9]|1[0-2])[-/](?:0?[1-9]|[12]\d|3[01])\b", text))
    # Punkt-Datum: DD.MM.YYYY
    kandidaten.extend(re.findall(r"\b(?:0?[1-9]|[12]\d|3[01])\.(?:0?[1-9]|1[0-2])\.((?:19|20)\d{2})\b", text))
    # Monat + Jahr (DE/EN)
    kandidaten.extend(re.findall(
        r"\b(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember|"
        r"January|February|March|April|May|June|July|August|September|October|November|December|"
        r"Jan|Feb|Mär|Apr|Jun|Jul|Aug|Sep|Okt|Oct|Nov|Dez|Dec)\.?\s+(?:\d{1,2},?\s+)?((?:19|20)\d{2})\b",
        text,
        re.I,
    ))
    kandidaten.extend(re.findall(
        r"\b(?:\d{1,2}\.?\s+)?(?:Januar|Februar|März|April|Mai|Juni|Juli|August|September|Oktober|November|Dezember|"
        r"January|February|March|April|May|June|July|August|September|October|November|December|"
        r"Jan|Feb|Mär|Apr|Jun|Jul|Aug|Sep|Okt|Oct|Nov|Dez|Dec)\.?\s+((?:19|20)\d{2})\b",
        text,
        re.I,
    ))
    # Reines 4-stelliges Jahr am Anfang (z. B. Meta-Tag oder ctime von pdfinfo)
    m_start = re.match(r"^\s*((?:19|20)\d{2})\b", text)
    if m_start:
        kandidaten.append(m_start.group(1))
    m_ende = re.search(r"\b((?:19|20)\d{2})\b", text)
    if not kandidaten and m_ende:
        kandidaten.append(m_ende.group(1))

    for k in kandidaten:
        try:
            ji = int(k)
            if min_jahr <= ji <= obergrenze:
                return str(ji)
        except ValueError:
            continue
    return ""


def ist_organisationsname(name: str) -> bool:
    """Erkennt Körperschaften, Behörden, Verlage und Plattformen (keine Personennamen-Kürzung)."""
    if not name:
        return False
    s = unescape(name).strip()
    klein = s.lower()

    if any(ph in klein for ph in _ORGANISATIONS_PHRASEN):
        return True
    if re.fullmatch(r"[A-Za-z0-9.-]+\.[a-z]{2,6}", klein):
        return True

    woerter = re.findall(r"[A-Za-zÄÖÜäöüß0-9-]+", klein)
    if not woerter:
        return False
    if any(w in _ORGANISATIONS_WOERTER for w in woerter):
        return True
    if "&" in s and "," not in s:
        return True
    # Mehr als 4 Wörter ohne Komma sind fast immer Institutionsnamen oder Titel
    if len(woerter) >= 5 and "," not in s:
        return True
    if len(woerter) >= 3 and any(w in ("für", "fuer", "im", "am", "for", "of", "the", "and") for w in woerter):
        return True
    return False


def ist_gueltiger_autor_name(name: Optional[str], max_laenge: int = 120) -> bool:
    """Prüft, ob ein Autorenstring zulässig ist (weist URLs, Zahlen und Platzhalter ab)."""
    if not name:
        return False
    s = unescape(str(name)).strip()
    klein = s.lower().rstrip(".")
    if len(s) < 2 or len(s) > max_laenge:
        return False
    if klein in _UNGUELTIGE_AUTOREN:
        return False
    if re.match(r"^(?:https?://|ftp://|mailto:|www\.)", klein):
        return False
    if "/" in s and " " not in s:
        return False
    if re.match(r"^10\.\d{4,9}/", klein) or s.isdigit():
        return False
    return True


def ist_generischer_titel(titel: Optional[str]) -> bool:
    """Erkennt leere, generische SPA-Platzhaltertitel oder reine Kennungen."""
    if not titel:
        return True
    s = unescape(str(titel)).strip()
    klein = s.rstrip(".").lower()
    if len(klein) < 2 or klein in _GENERISCHE_TITEL:
        return True
    if re.fullmatch(r"(?:s\d{4,5}|\d{4,6}\.\d+|10\.\d{4,9}.*|[0-9a-f]{24,}|[a-z0-9]{4}-[a-z0-9]{4}|\d+)", klein):
        return True
    if re.match(r"^(?:40[0-9]|4[1-9]\d|50\d)\b", klein):
        return True
    return False


class _HtmlMetadatenParser(HTMLParser):
    """Struktureller HTML-Parser unter Ausblendung von Skript-/Stil-/Noscript-Inhalten."""

    def __init__(self) -> None:
        super().__init__(convert_charrefs=False)
        self.meta: Dict[str, List[str]] = {}
        self.json_ld_bloecke: List[str] = []
        self.oembed_url: str = ""
        self.canonical_url: str = ""
        self.title: str = ""
        self.h1_kandidaten: List[str] = []
        self.times: List[Tuple[str, str]] = []
        self.sichtbarer_text_teile: List[str] = []

        self._offene_ignorierungen: List[str] = []
        self._offene_versteckte: List[str] = []
        self._in_title = False
        self._title_puffer: List[str] = []
        self._in_json_ld = False
        self._json_ld_puffer: List[str] = []
        self._in_h1 = False
        self._h1_puffer: List[str] = []
        self._in_time = False
        self._time_dt = ""
        self._time_puffer: List[str] = []
        self._text_zeichen = 0

    @staticmethod
    def _vom_stapel_entfernen(stapel: List[str], tag: str) -> None:
        for idx in range(len(stapel) - 1, -1, -1):
            if stapel[idx] == tag:
                del stapel[idx]
                return

    def handle_starttag(self, tag: str, attrs: List[Tuple[str, Optional[str]]]) -> None:
        t = tag.lower()
        attr_map = {k.lower(): (v or "") for k, v in attrs if k}

        if self._offene_ignorierungen:
            if t in ("script", "style", "noscript", "template", "svg"):
                self._offene_ignorierungen.append(t)
            return

        if t == "meta":
            inhalt = unescape(attr_map.get("content", "")).strip()
            if inhalt:
                for schluessel_attr in ("property", "name", "itemprop"):
                    schl = attr_map.get(schluessel_attr, "").strip().lower()
                    if schl:
                        self.meta.setdefault(schl, []).append(inhalt)
            return

        if t == "link":
            rel = attr_map.get("rel", "").lower()
            typ = attr_map.get("type", "").lower()
            href = attr_map.get("href", "").strip()
            if href and "canonical" in rel.split() and not self.canonical_url:
                self.canonical_url = href
            if href and "application/json+oembed" in typ and not self.oembed_url:
                self.oembed_url = unescape(href)
            return

        if t == "script":
            if "application/ld+json" in attr_map.get("type", "").lower():
                self._in_json_ld = True
                self._json_ld_puffer = []
            else:
                self._offene_ignorierungen.append("script")
            return

        if t in ("style", "noscript", "template", "svg"):
            self._offene_ignorierungen.append(t)
            return

        if t in ("nav", "footer", "aside"):
            self._offene_versteckte.append(t)
            return

        if t == "title" and not self.title:
            self._in_title = True
            self._title_puffer = []
        elif t == "h1" and not self._offene_versteckte and len(self.h1_kandidaten) < 4:
            self._in_h1 = True
            self._h1_puffer = []
        elif t == "time" and not self._offene_versteckte:
            self._in_time = True
            self._time_dt = attr_map.get("datetime", "").strip()
            self._time_puffer = []

    def handle_endtag(self, tag: str) -> None:
        t = tag.lower()
        if t == "script":
            if self._in_json_ld:
                self.json_ld_bloecke.append("".join(self._json_ld_puffer))
                self._in_json_ld = False
                self._json_ld_puffer = []
            else:
                self._vom_stapel_entfernen(self._offene_ignorierungen, "script")
            return

        if t in ("style", "noscript", "template", "svg"):
            self._vom_stapel_entfernen(self._offene_ignorierungen, t)
            return

        if t in ("nav", "footer", "aside"):
            self._vom_stapel_entfernen(self._offene_versteckte, t)
            return

        if t == "title" and self._in_title:
            self.title = unescape("".join(self._title_puffer)).strip()
            self._in_title = False
            self._title_puffer = []
        elif t == "h1" and self._in_h1:
            h1_txt = re.sub(r"\s+", " ", unescape("".join(self._h1_puffer))).strip()
            if h1_txt:
                self.h1_kandidaten.append(h1_txt)
            self._in_h1 = False
            self._h1_puffer = []
        elif t == "time" and self._in_time:
            t_txt = re.sub(r"\s+", " ", unescape("".join(self._time_puffer))).strip()
            if self._time_dt or t_txt:
                self.times.append((self._time_dt, t_txt))
            self._in_time = False
            self._time_dt = ""
            self._time_puffer = []

    def handle_data(self, data: str) -> None:
        if self._in_json_ld:
            self._json_ld_puffer.append(data)
            return
        if self._offene_ignorierungen:
            return
        if self._in_title:
            self._title_puffer.append(data)
        if self._in_h1:
            self._h1_puffer.append(data)
        if self._in_time:
            self._time_puffer.append(data)
        if not self._offene_versteckte and self._text_zeichen < 25000:
            bereinigt = re.sub(r"\s+", " ", unescape(data)).strip()
            if bereinigt:
                self.sichtbarer_text_teile.append(bereinigt)
                self._text_zeichen += len(bereinigt) + 1

    def handle_entityref(self, name: str) -> None:
        self.handle_data(f"&{name};")

    def handle_charref(self, name: str) -> None:
        self.handle_data(f"&#{name};")


def _json_ld_objekte_sammeln(knoten: Any, ziel: List[dict]) -> None:
    """Flacht JSON-LD inklusive @graph-Knoten rekursiv zu einer Objektliste ab."""
    if isinstance(knoten, list):
        for teil in knoten:
            _json_ld_objekte_sammeln(teil, ziel)
        return
    if not isinstance(knoten, dict):
        return
    if "@graph" in knoten:
        _json_ld_objekte_sammeln(knoten["@graph"], ziel)
    if "@type" in knoten or "headline" in knoten or "datePublished" in knoten or "author" in knoten:
        ziel.append(knoten)
    for unter_feld in ("mainEntity", "mainEntityOfPage"):
        if unter_feld in knoten and isinstance(knoten[unter_feld], (dict, list)):
            _json_ld_objekte_sammeln(knoten[unter_feld], ziel)


def _json_ld_typ_prioritaet(eintrag: dict) -> int:
    typ_wert = eintrag.get("@type")
    typen = [str(t).lower() for t in (typ_wert if isinstance(typ_wert, list) else [typ_wert]) if t]
    if any("breadcrumblist" in t or "listitem" in t for t in typen):
        return 0
    if any(k in t for t in typen for k in ("scholarlyarticle", "newsarticle", "article", "report", "dataset", "blogposting", "videoobject")):
        return 3
    if any(k in t for t in typen for k in ("webpage", "creativework")):
        return 2
    return 1


def _json_ld_autoren_aus_feld(wert: Any) -> List[Tuple[str, bool]]:
    """Extrahiert (name, ist_organisation)-Tupel aus JSON-LD author/creator."""
    treffer: List[Tuple[str, bool]] = []
    eintraege = wert if isinstance(wert, list) else [wert]
    for a in eintraege:
        if isinstance(a, dict):
            name = unescape(str(a.get("name") or "")).strip()
            typ_roh = a.get("@type")
            typen = [str(t).lower() for t in (typ_roh if isinstance(typ_roh, list) else [typ_roh]) if t]
            ist_org = any("organization" in t for t in typen) or ist_organisationsname(name)
            if ist_gueltiger_autor_name(name):
                treffer.append((name, ist_org))
        elif isinstance(a, str):
            name = unescape(a).strip()
            if ist_gueltiger_autor_name(name):
                treffer.append((name, ist_organisationsname(name)))
    return treffer


def _json_ld_auswerten(bloecke: List[str], wiki_modus: bool = False) -> Dict[str, Any]:
    """Extrahiert priorisiert Titel, Autoren, Jahr und Quelle aus JSON-LD."""
    objekte: List[dict] = []
    for block in bloecke:
        if not block or not block.strip():
            continue
        try:
            daten = json.loads(block.strip())
            _json_ld_objekte_sammeln(daten, objekte)
        except Exception:
            continue

    if not objekte:
        return {}

    objekte.sort(key=_json_ld_typ_prioritaet, reverse=True)
    bestes: Dict[str, Any] = {"autoren": [], "titel": "", "jahr": "", "quelle": ""}

    for obj in objekte:
        if _json_ld_typ_prioritaet(obj) == 0:
            continue
        if not bestes["titel"]:
            for feld in ("headline", "name"):
                t_val = obj.get(feld)
                if isinstance(t_val, str) and not ist_generischer_titel(t_val):
                    bestes["titel"] = unescape(t_val).strip()
                    break
        if not bestes["autoren"]:
            for feld in ("author", "creator"):
                if feld in obj:
                    gef = _json_ld_autoren_aus_feld(obj[feld])
                    if gef:
                        bestes["autoren"] = gef
                        break
        if not bestes["jahr"]:
            datums_reihenfolge = (
                ("dateModified", "datePublished", "dateCreated", "uploadDate")
                if wiki_modus
                else ("datePublished", "dateCreated", "uploadDate", "dateModified")
            )
            for feld in datums_reihenfolge:
                if obj.get(feld):
                    j = jahr_aus_wert(obj[feld])
                    if j:
                        bestes["jahr"] = j
                        break
        if not bestes["quelle"]:
            for q_feld in ("publisher", "isPartOf"):
                q_obj = obj.get(q_feld)
                if isinstance(q_obj, dict) and q_obj.get("name"):
                    bestes["quelle"] = unescape(str(q_obj["name"])).strip()
                    break
                if isinstance(q_obj, str) and q_obj.strip():
                    bestes["quelle"] = unescape(q_obj).strip()
                    break

    return bestes


def _http_json_abrufen(url: str, timeout: float = 4.0) -> Optional[Any]:
    anfrage = urllib.request.Request(
        url,
        headers={"User-Agent": _STANDARD_AGENT, "Accept": "application/json, text/plain;q=0.9"},
    )
    try:
        with urllib.request.urlopen(anfrage, timeout=timeout) as antwort:
            roh = antwort.read(512_000).decode("utf-8", errors="replace")
            return json.loads(roh)
    except urllib.error.HTTPError as err:
        err.close()
        raise


def _socrata_metadaten(geparst: urllib.parse.ParseResult, domain: str, timeout: float) -> Optional[Dict[str, Any]]:
    """Ruft Socrata-Datensatzmetadaten über /api/views/{view_id}.json ab."""
    view_id = None
    for seg in reversed([s for s in geparst.path.split("/") if s]):
        if re.fullmatch(r"[a-z0-9]{4}-[a-z0-9]{4}", seg, re.I) and any(c.isdigit() for c in seg):
            view_id = seg
            break
    if not view_id:
        return None

    api_url = f"{geparst.scheme}://{geparst.netloc}/api/views/{view_id}.json"
    try:
        daten = _http_json_abrufen(api_url, timeout=timeout)
    except Exception:
        return None
    if not isinstance(daten, dict) or not daten.get("name"):
        return None

    titel = unescape(str(daten.get("name", ""))).strip()
    if ist_generischer_titel(titel):
        return None

    attribution = unescape(str(daten.get("attribution") or "")).strip()
    owner = daten.get("owner") if isinstance(daten.get("owner"), dict) else {}
    owner_name = unescape(str(owner.get("displayName") or "")).strip()
    autor = attribution or owner_name

    jahr = ""
    for feld in ("publicationDate", "rowsUpdatedAt", "viewLastModified", "createdAt"):
        jahr = jahr_aus_wert(daten.get(feld))
        if jahr:
            break

    portal = domain.capitalize()
    return {
        "titel": titel,
        "autoren": [(autor, True)] if ist_gueltiger_autor_name(autor) else [],
        "jahr": jahr,
        "quelle": portal,
    }


def _tableau_metadaten(geparst: urllib.parse.ParseResult, timeout: float) -> Optional[Dict[str, Any]]:
    """Ruft Arbeitsmappen-Metadaten von Tableau Public ab."""
    if "public.tableau.com" not in geparst.netloc.lower():
        return None

    wb_slug = ""
    muster_liste = (
        r"/(?:authoring|views)/([^/?#]+)",
        r"/profile/[^/]+/vizhome/([^/?#]+)",
        r"/app/profile/[^/]+/viz/([^/?#]+)",
    )
    for m_pat in muster_liste:
        m = re.search(m_pat, geparst.path, re.I)
        if m:
            wb_slug = urllib.parse.unquote(m.group(1)).strip()
            break
    if not wb_slug:
        return None

    api_url = f"https://public.tableau.com/profile/api/single_workbook/{urllib.parse.quote(wb_slug)}"
    try:
        daten = _http_json_abrufen(api_url, timeout=timeout)
    except Exception:
        return None
    if not isinstance(daten, dict) or not (daten.get("title") or daten.get("defaultViewName")):
        return None

    basis_titel = unescape(str(daten.get("title") or daten.get("workbookRepoUrl") or wb_slug)).strip()
    standard_ansicht = unescape(str(daten.get("defaultViewName") or "")).strip()
    if standard_ansicht and standard_ansicht.lower() not in basis_titel.lower():
        titel = f"{basis_titel}: {standard_ansicht}"
    else:
        titel = basis_titel

    autor = unescape(str(daten.get("authorDisplayName") or daten.get("authorProfileName") or "")).strip()
    jahr = ""
    for feld in ("lastPublishDate", "lastUpdateDate", "firstPublishDate", "createdAt"):
        jahr = jahr_aus_wert(daten.get(feld))
        if jahr:
            break

    autoren_liste: List[Tuple[str, bool]] = []
    if ist_gueltiger_autor_name(autor):
        autoren_liste.append((autor, ist_organisationsname(autor)))

    return {
        "titel": titel,
        "autoren": autoren_liste,
        "jahr": jahr,
        "quelle": "Tableau Public",
    }


def _arcgis_metadaten(geparst: urllib.parse.ParseResult, saubere_url: str, timeout: float) -> Optional[Dict[str, Any]]:
    """Ruft Item-Metadaten von ArcGIS Online / Experience Builder ab."""
    if "arcgis.com" not in geparst.netloc.lower():
        return None

    m_id = re.search(r"(?:experience|stories|dashboards)/([0-9a-f]{32})|(?:appid|id)=([0-9a-f]{32})", saubere_url, re.I)
    if not m_id:
        return None
    item_id = m_id.group(1) or m_id.group(2)

    try:
        daten = _http_json_abrufen(f"https://www.arcgis.com/sharing/rest/content/items/{item_id}?f=json", timeout=timeout)
    except Exception:
        return None
    if not isinstance(daten, dict) or not daten.get("title"):
        return None

    titel = unescape(str(daten.get("title", ""))).strip()
    jahr = jahr_aus_wert(daten.get("modified")) or jahr_aus_wert(daten.get("created"))
    owner = str(daten.get("owner") or "").strip()
    autoren_liste: List[Tuple[str, bool]] = []
    m_person = re.fullmatch(r"([A-Za-zÄÖÜäöüß]{2,})\.([A-Za-zÄÖÜäöüß]{2,})(?:_[A-Za-z0-9]+)?", owner)
    if m_person:
        autoren_liste.append((f"{m_person.group(1)} {m_person.group(2)}", False))

    return {
        "titel": titel,
        "autoren": autoren_liste,
        "jahr": jahr,
        "quelle": "ArcGIS Online",
    }


def _arxiv_metadaten(geparst: urllib.parse.ParseResult, timeout: float) -> Optional[Dict[str, Any]]:
    """Ruft wissenschaftliche Preprint-Metadaten über die offizielle arXiv-API ab."""
    if "arxiv.org" not in geparst.netloc.lower():
        return None
    m = re.search(r"/(?:abs|pdf)/([^/?#]+)", geparst.path, re.I)
    if not m:
        return None
    arxiv_id = re.sub(r"\.pdf$", "", m.group(1), flags=re.I)

    try:
        req = urllib.request.Request(
            f"https://export.arxiv.org/api/query?id_list={urllib.parse.quote(arxiv_id)}",
            headers={"User-Agent": _STANDARD_AGENT},
        )
        with urllib.request.urlopen(req, timeout=timeout) as ant:
            xml_text = ant.read(250_000).decode("utf-8", errors="replace")
        wurzel = ET.fromstring(xml_text)
        ns = {"atom": "http://www.w3.org/2005/Atom"}
        eintrag = wurzel.find("atom:entry", ns)
        if eintrag is None:
            return None
        titel_el = eintrag.find("atom:title", ns)
        titel = re.sub(r"\s+", " ", (titel_el.text or "")).strip() if titel_el is not None else ""
        if ist_generischer_titel(titel):
            return None
        autoren: List[Tuple[str, bool]] = []
        for a_el in eintrag.findall("atom:author", ns):
            n_el = a_el.find("atom:name", ns)
            if n_el is not None and n_el.text and ist_gueltiger_autor_name(n_el.text):
                autoren.append((n_el.text.strip(), False))
        pub_el = eintrag.find("atom:published", ns)
        jahr = jahr_aus_wert(pub_el.text if pub_el is not None else "", min_jahr=1991)
        return {"titel": titel, "autoren": autoren, "jahr": jahr, "quelle": "arXiv"}
    except Exception:
        return None


def _pubmed_metadaten(geparst: urllib.parse.ParseResult, timeout: float) -> Optional[Dict[str, Any]]:
    """Ruft bibliografische Metadaten über die offizielle NCBI E-Utilities API (PubMed/PMC) ab."""
    host = geparst.netloc.lower()
    db = ""
    eintrag_id = ""
    if "pubmed.ncbi.nlm.nih.gov" in host:
        m = re.search(r"/(\d+)(?:/|$)", geparst.path)
        if m:
            db, eintrag_id = "pubmed", m.group(1)
    elif "pmc.ncbi.nlm.nih.gov" in host or "ncbi.nlm.nih.gov" in host:
        m_pmc = re.search(r"/articles/PMC(\d+)", geparst.path, re.I)
        if m_pmc:
            db, eintrag_id = "pmc", m_pmc.group(1)
    if not db or not eintrag_id:
        return None

    api_url = f"https://eutils.ncbi.nlm.nih.gov/entrez/eutils/esummary.fcgi?db={db}&id={eintrag_id}&retmode=json"
    try:
        daten = _http_json_abrufen(api_url, timeout=timeout)
    except Exception:
        return None
    ergebnis_map = daten.get("result", {}) if isinstance(daten, dict) else {}
    eintrag = ergebnis_map.get(eintrag_id) if isinstance(ergebnis_map, dict) else None
    if not isinstance(eintrag, dict) or not eintrag.get("title"):
        return None

    titel = unescape(str(eintrag.get("title") or "")).strip().rstrip(".")
    jahr = jahr_aus_wert(eintrag.get("pubdate"), min_jahr=1950) or jahr_aus_wert(eintrag.get("epubdate"), min_jahr=1950)
    journal = unescape(str(eintrag.get("fulljournalname") or eintrag.get("source") or "PubMed")).strip()

    autoren: List[Tuple[str, bool]] = []
    for a_obj in eintrag.get("authors", []):
        if not isinstance(a_obj, dict):
            continue
        roh_a = str(a_obj.get("name") or "").strip()
        if not roh_a:
            continue
        # PubMed nutzt "Nachname INITIALEN" (z. B. "Mustermann AJ") -> in "Nachname, I." für APA wandeln
        m_pm = re.fullmatch(r"(.+?)\s+([A-Z]{1,3})", roh_a)
        if m_pm:
            nachname = m_pm.group(1).strip()
            init = " ".join(f"{ch}." for ch in m_pm.group(2))
            autoren.append((f"{nachname}, {init}", False))
        elif ist_gueltiger_autor_name(roh_a):
            autoren.append((roh_a, ist_organisationsname(roh_a)))

    return {"titel": titel, "autoren": autoren, "jahr": jahr, "quelle": journal}


def _zenodo_metadaten(geparst: urllib.parse.ParseResult, timeout: float) -> Optional[Dict[str, Any]]:
    """Ruft Datensatz- und Software-Metadaten von Zenodo über die REST-API ab."""
    if "zenodo.org" not in geparst.netloc.lower():
        return None
    m = re.search(r"/records?/(\d+)", geparst.path, re.I)
    if not m:
        return None
    try:
        daten = _http_json_abrufen(f"https://zenodo.org/api/records/{m.group(1)}", timeout=timeout)
    except Exception:
        return None
    meta = daten.get("metadata", {}) if isinstance(daten, dict) else {}
    if not isinstance(meta, dict) or not meta.get("title"):
        return None

    titel = unescape(str(meta.get("title") or "")).strip()
    jahr = jahr_aus_wert(meta.get("publication_date"), min_jahr=1991) or jahr_aus_wert(daten.get("created"), min_jahr=1991)
    autoren: List[Tuple[str, bool]] = []
    for c in meta.get("creators", []):
        if isinstance(c, dict) and c.get("name"):
            name = unescape(str(c["name"])).strip()
            if ist_gueltiger_autor_name(name):
                autoren.append((name, ist_organisationsname(name)))
    return {"titel": titel, "autoren": autoren, "jahr": jahr, "quelle": "Zenodo"}


def _github_metadaten(geparst: urllib.parse.ParseResult, timeout: float) -> Optional[Dict[str, Any]]:
    """Ruft Repository-Metadaten von GitHub ab (nur für Projekt-Startseiten)."""
    if geparst.netloc.lower().replace("www.", "") != "github.com":
        return None
    teile = [t for t in geparst.path.split("/") if t]
    if len(teile) != 2:
        return None
    owner, repo = teile[0], teile[1]
    if owner.lower() in ("topics", "explore", "trending", "orgs", "settings", "login"):
        return None

    try:
        daten = _http_json_abrufen(f"https://api.github.com/repos/{urllib.parse.quote(owner)}/{urllib.parse.quote(repo)}", timeout=timeout)
    except Exception:
        return None
    if not isinstance(daten, dict) or not daten.get("name"):
        return None

    name = str(daten.get("name") or repo).strip()
    beschr = str(daten.get("description") or "").strip()
    titel = f"{name}: {beschr}" if beschr and len(beschr) <= 90 else name
    jahr = jahr_aus_wert(daten.get("pushed_at")) or jahr_aus_wert(daten.get("created_at"))
    owner_obj = daten.get("owner") if isinstance(daten.get("owner"), dict) else {}
    autor = str(owner_obj.get("login") or owner).strip()
    return {
        "titel": titel,
        "autoren": [(autor, True)] if ist_gueltiger_autor_name(autor) else [],
        "jahr": jahr,
        "quelle": "GitHub",
    }


def _oembed_abrufen(oembed_url: str, timeout: float) -> Optional[Dict[str, Any]]:
    """Liest standardisierte JSON-oEmbed-Endpunkte (YouTube, WordPress, Datawrapper u. a.)."""
    try:
        daten = _http_json_abrufen(oembed_url, timeout=timeout)
    except Exception:
        return None
    if not isinstance(daten, dict):
        return None
    titel = unescape(str(daten.get("title") or "")).strip()
    autor = unescape(str(daten.get("author_name") or "")).strip()
    provider = unescape(str(daten.get("provider_name") or "")).strip()
    return {
        "titel": "" if ist_generischer_titel(titel) else titel,
        "autor": autor if ist_gueltiger_autor_name(autor) else "",
        "quelle": provider,
    }


def plattform_metadaten_abrufen(saubere_url: str, domain: str, timeout: float = 4.0) -> Optional[Dict[str, Any]]:
    """Fragt spezialisierte offizielle APIs für Plattformen/SPAs ab."""
    geparst = urllib.parse.urlparse(saubere_url)
    for pruefer in (
        lambda: _tableau_metadaten(geparst, timeout),
        lambda: _socrata_metadaten(geparst, domain, timeout),
        lambda: _arcgis_metadaten(geparst, saubere_url, timeout),
        lambda: _pubmed_metadaten(geparst, timeout),
        lambda: _arxiv_metadaten(geparst, timeout),
        lambda: _zenodo_metadaten(geparst, timeout),
        lambda: _github_metadaten(geparst, timeout),
    ):
        erg = pruefer()
        if erg and erg.get("titel"):
            return erg
    return None


def web_pdf_metadaten_extrahieren(pdf_bytes: bytes) -> Dict[str, Any]:
    """Liest Titel, Autoren und Publikationsjahr aus heruntergeladenen Web-PDFs aus."""
    ergebnis: Dict[str, Any] = {"titel": "", "autoren": [], "jahr": ""}
    if not pdf_bytes or not pdf_bytes.lstrip().startswith(b"%PDF"):
        return ergebnis

    pdfinfo_bin = shutil.which("pdfinfo")
    pdftotext_bin = shutil.which("pdftotext")
    if not pdfinfo_bin and not pdftotext_bin:
        return ergebnis

    temp_pfad = ""
    try:
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as tf:
            tf.write(pdf_bytes)
            temp_pfad = tf.name

        if pdfinfo_bin:
            info_res = subprocess.run([pdfinfo_bin, temp_pfad], capture_output=True, text=True, timeout=4.0)
            info_dict: Dict[str, str] = {}
            for z in info_res.stdout.splitlines():
                if ":" in z:
                    k, v = z.split(":", 1)
                    info_dict[k.strip().lower()] = v.strip()

            t_kand = re.sub(r"^(?:Microsoft\s+(?:Word|PowerPoint|Excel)\s*[-–—]\s*)", "", info_dict.get("title", ""), flags=re.I).strip()
            t_kand = re.sub(r"\.pdf$", "", t_kand, flags=re.I).strip()
            if not ist_generischer_titel(t_kand) and not re.search(r"\.(?:docx?|pptx?|xlsx?)$", t_kand, re.I):
                ergebnis["titel"] = t_kand

            a_kand = info_dict.get("author", "").strip()
            if ist_gueltiger_autor_name(a_kand):
                ergebnis["autoren"] = [(sp.strip(), ist_organisationsname(sp.strip())) for sp in re.split(r"[;|]", a_kand) if ist_gueltiger_autor_name(sp.strip())]

            ergebnis["jahr"] = (
                jahr_aus_wert(info_dict.get("creationdate", ""), min_jahr=1990)
                or jahr_aus_wert(info_dict.get("moddate", ""), min_jahr=1990)
            )

            # XMP-Metadaten prüfen, falls /Info leer oder unvollständig war
            if not ergebnis["titel"] or not ergebnis["autoren"]:
                xmp_res = subprocess.run([pdfinfo_bin, "-meta", temp_pfad], capture_output=True, text=True, timeout=4.0)
                if xmp_res.returncode == 0 and xmp_res.stdout.strip():
                    xmp = xmp_res.stdout
                    if not ergebnis["titel"]:
                        m_xt = re.search(r"<dc:title[^>]*>.*?<rdf:li[^>]*>(.*?)</rdf:li>", xmp, re.S | re.I)
                        if m_xt:
                            xt = unescape(m_xt.group(1)).strip()
                            if not ist_generischer_titel(xt):
                                ergebnis["titel"] = xt
                    if not ergebnis["autoren"]:
                        m_xa = re.findall(r"<dc:creator[^>]*>(.*?)</dc:creator>", xmp, re.S | re.I)
                        for block in m_xa:
                            for li in re.findall(r"<rdf:li[^>]*>(.*?)</rdf:li>", block, re.S | re.I):
                                la = unescape(li).strip()
                                if ist_gueltiger_autor_name(la):
                                    ergebnis["autoren"].append((la, ist_organisationsname(la)))

        if (not ergebnis["titel"] or not ergebnis["jahr"]) and pdftotext_bin:
            txt_res = subprocess.run([pdftotext_bin, "-f", "1", "-l", "2", temp_pfad, "-"], capture_output=True, text=True, timeout=4.0)
            zeilen = [re.sub(r"\s+", " ", z).strip() for z in txt_res.stdout.splitlines() if z.strip()]
            if not ergebnis["titel"]:
                kandidat_zeilen: List[str] = []
                for z in zeilen[:12]:
                    if 8 <= len(z) <= 160 and not re.match(r"^(?:page|seite|\d+|http|doi:|©)", z, re.I):
                        kandidat_zeilen.append(z)
                        if len(" ".join(kandidat_zeilen)) >= 25 or z.endswith((".", "?", "!")):
                            break
                zusammen = " ".join(kandidat_zeilen).strip()
                if not ist_generischer_titel(zusammen):
                    ergebnis["titel"] = zusammen
            if not ergebnis["jahr"]:
                ergebnis["jahr"] = jahr_aus_wert(" ".join(zeilen[:40]), min_jahr=1990)
    except Exception:
        pass
    finally:
        if temp_pfad and os.path.exists(temp_pfad):
            try:
                os.unlink(temp_pfad)
            except Exception:
                pass

    return ergebnis


def titel_aus_url_pfad(geparst: urllib.parse.ParseResult, domain: str) -> str:
    """Gewinnt einen sinnvollen Titel aus den aussagekräftigsten Pfadsegmenten (überspringt generische Endungen)."""
    segmente = [urllib.parse.unquote(s).strip() for s in geparst.path.split("/") if s.strip()]
    gewaehlt = ""
    for seg in reversed(segmente):
        roh_ohne_endung = re.sub(r"\.(?:html?|php|aspx?|jsp|pdf)$", "", seg, flags=re.I).strip()
        if seg.lower() in _PFAD_STOPPSEGEMENTE or roh_ohne_endung.lower() in _PFAD_STOPPSEGEMENTE or ist_generischer_titel(roh_ohne_endung):
            continue
        bereinigt = roh_ohne_endung.replace("-", " ").replace("_", " ").strip()
        if bereinigt.lower() in _PFAD_STOPPSEGEMENTE or ist_generischer_titel(bereinigt) or len(bereinigt) < 3:
            continue
        gewaehlt = bereinigt
        break

    if not gewaehlt:
        gewaehlt = segmente[-1] if segmente else domain
        gewaehlt = re.sub(r"\.(?:html?|php|pdf)$", "", gewaehlt, flags=re.I).replace("-", " ").replace("_", " ").strip()

    m_slug = re.match(r"^(\d{4})[-_\s](\d{2})[-_\s](\d{2})[-_\s]+(.*)$", gewaehlt)
    if m_slug:
        gewaehlt = m_slug.group(4).strip()

    return (gewaehlt[:1].upper() + gewaehlt[1:]) if gewaehlt else domain.capitalize()


def titel_von_plattform_zusatz_bereinigen(titel: str, seitenname: str, domain: str) -> str:
    """Entfernt angehängte Seiten- und Plattformnamen am Ende eines Seitentitels."""
    ergebnis = unescape(titel).strip()
    if not ergebnis:
        return ""
    if seitenname and ergebnis.lower() != seitenname.lower():
        ergebnis = re.sub(r"\s*[-–—|·•]\s*" + re.escape(seitenname) + r".*$", "", ergebnis, flags=re.I).strip()
    if domain.endswith("wikipedia.org"):
        ergebnis = re.sub(r"\s*[\-–—|]\s*Wikipedia.*$", "", ergebnis, flags=re.I).strip()
    # Kürzeren Markennamen am Ende nach ' | ' oder ' - ' prüfen (z. B. '| openHPI')
    basis_dom = domain.split(".")[0] if domain else ""
    if len(basis_dom) >= 3:
        m_ende = re.search(r"\s+[-–—|·•]\s+([^|\-–—]{2,40})$", ergebnis)
        if m_ende and basis_dom.lower() in m_ende.group(1).lower():
            vorne = ergebnis[: m_ende.start()].strip()
            if len(vorne) >= 5:
                ergebnis = vorne
    return ergebnis
