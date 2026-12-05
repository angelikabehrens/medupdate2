"""Kostennachweis je Kapitel und Leistung (2026-12-05).

Anthropic-Rechnungen nennen keine Leistungen. Der Kostennachweis ordnet die von der App mitgezählten KI-Kosten
eines oder mehrerer Projekte (= Kapitel, je ein Zwischenstand) den Leistungen Literatursuche, Kritische Würdigung
und Manuskripterstellung zu, mit Datum, USD und EUR, als Word-Datei zum Beilegen zur Rechnung.

Quelle: proj["cost_runs"] (jeder Lauf mit Zeitpunkt und Kosten je Arbeitsschritt) und proj["cost_log"]
(Summe je Arbeitsschritt seit 2026-11-14). Kosten ohne Laufeintrag (ältere Projekte, Läufe vor dem
Kostenprotokoll) erscheinen als eigene Zeile „ohne Datum“, solange kein Zeitraum gewählt ist.
"""

from __future__ import annotations

import io
import re
import xml.etree.ElementTree as ET
from datetime import date, datetime, timezone

from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

from .docx_tools import style_document
from .llm import STEP_APPRAISAL, STEP_APPRAISAL_LEAN, STEP_GUIDELINES, STEP_RANK

try:
    from zoneinfo import ZoneInfo
    _TZ = ZoneInfo("Europe/Berlin")
except Exception:  # noqa: BLE001 – ohne Zeitzonendaten gilt UTC
    _TZ = timezone.utc

SEARCH = "Literatursuche"
APPRAISAL = "Kritische Würdigung"
MANUSCRIPT = "Manuskripterstellung"
SERVICES = (SEARCH, APPRAISAL, MANUSCRIPT)

# Arbeitsschritt (wie in llm.STEP_NAMES) -> Leistung. Alles Übrige (Überleitungen, Überschriften,
# Literaturverzeichnis, Rechtschreibung, formale Prüfung, Zuordnung der Uploads usw.) zählt zur
# Manuskripterstellung.
_SEARCH_STEPS = {
    "Inhaltsverzeichnis einlesen", "Hinweise für Autoren einlesen", "Inhaltsverzeichnisse zusammenführen",
    "Suchplan", STEP_RANK, "Zuordnung neuer Themen", "Zuordnung zu passenderen Themen",
    "Folgepublikationen großer Studien", "Einstufung interventioneller Studien", STEP_GUIDELINES,
    "Benötigte Leitlinien bestimmen",
}
_APPRAISAL_STEPS = {
    STEP_APPRAISAL, STEP_APPRAISAL_LEAN, "Literaturziffern der Würdigung angleichen", "Gemeinsame Würdigung",
    "Gemeinsame Fragestellungen finden", "Kürzung", "Kurznachricht", "Übersetzung", "Stilanpassung",
}

DEFAULT_EUR_PER_USD = 0.86
ECB_URL = "https://www.ecb.europa.eu/stats/eurofxref/eurofxref-daily.xml"


def service_of(step: str) -> str:
    if step in _SEARCH_STEPS:
        return SEARCH
    if step in _APPRAISAL_STEPS:
        return APPRAISAL
    return MANUSCRIPT


def ecb_eur_per_usd(timeout: float = 5.0) -> tuple[float, str] | None:
    """Referenzkurs der EZB (1 EUR = x USD) als EUR je USD, mit Datum; None, wenn nicht erreichbar."""
    try:
        import requests
        r = requests.get(ECB_URL, timeout=timeout)
        r.raise_for_status()
        root = ET.fromstring(r.content)
        day = ""
        for el in root.iter():
            if el.get("time"):
                day = el.get("time")
            if el.get("currency") == "USD":
                usd_per_eur = float(el.get("rate"))
                return round(1.0 / usd_per_eur, 4), day
    except Exception:  # noqa: BLE001 – ohne Netz trägt die Nutzerin den Kurs selbst ein
        return None
    return None


def chapter_name(proj: dict) -> str:
    return ((proj.get("toc") or {}).get("chapter_title") or "").strip() or "Kapitel ohne Titel"


def _local_day(iso: str) -> date | None:
    try:
        dt = datetime.fromisoformat(iso)
    except (TypeError, ValueError):
        return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(_TZ).date()


def statement_rows(projects: list[dict], start: date | None = None, end: date | None = None) -> dict:
    """Zeilen des Nachweises: {"rows": [{"day", "chapter", "service", "run", "usd"}], "undated": [{"chapter",
    "usd"}], "by_service": {(chapter, service): usd}, "total"}. Ein Lauf mit Kosten in mehreren Leistungen
    ergibt je Leistung eine Zeile. Mit Zeitraum zählen nur Läufe darin; Kosten ohne Datum entfallen dann."""
    rows, undated, by_service = [], [], {}
    for proj in projects:
        chap = chapter_name(proj)
        dated = 0.0
        for run in proj.get("cost_runs") or []:
            day = _local_day(run.get("when", ""))
            per: dict[str, float] = {}
            for step, r in (run.get("steps") or {}).items():
                per[service_of(step)] = per.get(service_of(step), 0.0) + float(r.get("usd") or 0.0)
            dated += sum(per.values())
            if day is None or (start and day < start) or (end and day > end):
                continue
            for svc in SERVICES:
                if per.get(svc, 0.0) >= 0.005:
                    rows.append({"day": day, "chapter": chap, "service": svc, "run": run.get("label", ""),
                                 "usd": per[svc]})
                    by_service[(chap, svc)] = by_service.get((chap, svc), 0.0) + per[svc]
        rest = float(proj.get("cost_usd") or 0.0) - dated
        if start is None and end is None and rest >= 0.01:
            undated.append({"chapter": chap, "usd": rest})
    rows.sort(key=lambda r: (r["day"], r["chapter"], SERVICES.index(r["service"])))
    total = sum(r["usd"] for r in rows) + sum(u["usd"] for u in undated)
    return {"rows": rows, "undated": undated, "by_service": by_service, "total": total}


def _num(v: float) -> str:
    """1234.5 -> '1.234,50'"""
    return f"{v:,.2f}".replace(",", "X").replace(".", ",").replace("X", ".")


def _table(doc, header: list[str], body: list[list[str]], bold_last: bool = False, widths=None):
    t = doc.add_table(rows=1, cols=len(header))
    t.style = "Table Grid"
    t.alignment = WD_TABLE_ALIGNMENT.CENTER
    for i, h in enumerate(header):
        c = t.rows[0].cells[i]
        c.text = ""
        run = c.paragraphs[0].add_run(h)
        run.bold = True
    for n, line in enumerate(body):
        cells = t.add_row().cells
        for i, v in enumerate(line):
            cells[i].text = ""
            run = cells[i].paragraphs[0].add_run(v)
            run.bold = bold_last and n == len(body) - 1
    t.autofit = False
    if widths:
        for i, w in enumerate(widths):
            t.columns[i].width = Cm(w)
    for row in t.rows:
        for i, c in enumerate(row.cells):
            if widths:
                c.width = Cm(widths[i])
            p = c.paragraphs[0]
            p.paragraph_format.line_spacing = 1.0
            p.paragraph_format.space_after = Pt(2)
            p.alignment = WD_ALIGN_PARAGRAPH.RIGHT if i >= len(header) - 2 else WD_ALIGN_PARAGRAPH.LEFT
            for r in p.runs:
                r.font.size = Pt(10)
    return t


def cost_statement_docx(projects: list[dict], eur_per_usd: float, start: date | None = None,
                        end: date | None = None, reference: str = "", rate_note: str = "") -> bytes:
    data = statement_rows(projects, start, end)
    doc = Document()
    style_document(doc)
    doc.add_heading("Kostennachweis KI-Leistungen", level=1)

    def line(label: str, value: str) -> None:
        p = doc.add_paragraph()
        p.paragraph_format.space_after = Pt(0)
        p.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.add_run(f"{label}: ").bold = True
        p.add_run(value)

    chapters = list(dict.fromkeys(chapter_name(p) for p in projects))
    line("Kapitel", "; ".join(chapters))
    if start or end:
        line("Zeitraum", f"{start.strftime('%d.%m.%Y') if start else 'Beginn'} bis "
                         f"{end.strftime('%d.%m.%Y') if end else 'heute'}")
    else:
        line("Zeitraum", "gesamtes Projekt")
    if reference.strip():
        line("Bezug", reference.strip())
    line("Wechselkurs", f"1 USD = {eur_per_usd:.4f} EUR".replace(".", ",") + (f" ({rate_note})" if rate_note else ""))
    line("Erstellt am", date.today().strftime("%d.%m.%Y"))
    doc.add_paragraph()

    doc.add_heading("Übersicht nach Leistung", level=2)
    body = []
    for chap in chapters:
        for svc in SERVICES:
            v = data["by_service"].get((chap, svc), 0.0)
            if v >= 0.005:
                body.append([f"{chap} – {svc}", _num(v), _num(v * eur_per_usd)])
    for u in data["undated"]:
        body.append([f"{u['chapter']} – Leistungen vor Einführung des Kostenprotokolls (ohne Datum)",
                     _num(u["usd"]), _num(u["usd"] * eur_per_usd)])
    body.append(["Summe", _num(data["total"]), _num(data["total"] * eur_per_usd)])
    _table(doc, ["Leistung", "USD", "EUR"], body, bold_last=True, widths=[11.5, 2.5, 2.5])
    doc.add_paragraph()

    if data["rows"]:
        doc.add_heading("Einzelnachweis je Arbeitslauf", level=2)
        body = [[r["day"].strftime("%d.%m.%Y"), f"{r['chapter']} – {r['service']}", r["run"],
                 _num(r["usd"]), _num(r["usd"] * eur_per_usd)] for r in data["rows"]]
        _table(doc, ["Datum", "Leistung", "Arbeitslauf in der App", "USD", "EUR"], body,
               widths=[2.4, 7.0, 3.6, 1.8, 1.8])
        doc.add_paragraph()

    note = doc.add_paragraph()
    note.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
    r = note.add_run(
        "Erläuterung: Die Beträge sind die Kosten der KI-Aufrufe (Anthropic-API, einschließlich Websuche) nach den "
        "Listenpreisen von Anthropic, von der Anwendung MyLuo Pro bei jedem Aufruf mitgezählt und dem jeweiligen "
        "Arbeitsschritt zugeordnet; Sammelaufträge (Sparmodus) sind zum halben Preis berücksichtigt. Beträge netto, "
        "ohne Umsatzsteuer. Maßgeblich für den Rechnungsbetrag ist die Abrechnung von Anthropic; geringe "
        "Abweichungen durch Rundung, Wechselkurs und Abrechnungszeitpunkt sind möglich. Literatursuche umfasst "
        "Einlesen des Inhaltsverzeichnisses, Suchplan, Bewertung der Suchtreffer und Leitliniensuche; Kritische "
        "Würdigung umfasst Würdigung, Kürzung, Kurznachrichten, Übersetzung und Stilanpassung; "
        "Manuskripterstellung umfasst Zuordnung, Überleitungen, Kommentare, Literaturverzeichnis, "
        "Rechtschreib- und formale Prüfung.")
    r.font.size = Pt(9)

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def file_name(projects: list[dict], start: date | None = None, end: date | None = None) -> str:
    base = chapter_name(projects[0]) if len(projects) == 1 else f"{len(projects)} Kapitel"
    base = re.sub(r"[^\w\-äöüÄÖÜß]+", "_", base).strip("_")[:60] or "Projekt"
    span = ""
    if start or end:
        span = f"_{(start or date.min).isoformat() if start else 'Beginn'}_bis_{(end or date.today()).isoformat()}"
    return f"Kostennachweis_{base}{span}.docx"
