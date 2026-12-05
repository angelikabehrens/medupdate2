"""Kostennachweis je Kapitel und Leistung (offline)."""
import io
from datetime import date

from docx import Document

from medupdate import cost_statement as C


def _proj(title, runs, extra=0.0):
    total = sum(sum(s["usd"] for s in r["steps"].values()) for r in runs) + extra
    return {"id": title[:4], "toc": {"chapter_title": title}, "cost_usd": total, "cost_runs": runs}


RUNS = [
    {"when": "2026-11-30T23:30+00:00", "label": "Schritt 1 läuft",
     "steps": {"Suchplan": {"usd": 2.0}, "Bewertung der Suchtreffer": {"usd": 10.0}, "Leitliniensuche": {"usd": 1.5}}},
    {"when": "2026-12-03T10:00+00:00", "label": "Manuskript wird erstellt",
     "steps": {"Kritische Würdigung": {"usd": 40.0}, "Kürzung": {"usd": 5.0}, "Überleitungen": {"usd": 1.0},
               "Rechtschreibprüfung": {"usd": 0.5}, "Sonstiges": {"usd": 0.25}}},
]


def test_mapping():
    assert C.service_of("Bewertung der Suchtreffer") == C.SEARCH
    assert C.service_of("Kurznachricht") == C.APPRAISAL
    assert C.service_of("Formale Prüfung") == C.MANUSCRIPT
    assert C.service_of("irgendwas.neu") == C.MANUSCRIPT


def test_rows_and_undated():
    p = _proj("8 pAVK – Konservativ", RUNS, extra=7.0)
    d = C.statement_rows([p])
    assert d["rows"][0]["day"] == date(2026, 12, 1)  # 23:30 UTC = 1.12. in Berlin
    assert abs(d["by_service"][("8 pAVK – Konservativ", C.SEARCH)] - 13.5) < 1e-9
    assert abs(d["by_service"][("8 pAVK – Konservativ", C.APPRAISAL)] - 45.0) < 1e-9
    assert abs(d["by_service"][("8 pAVK – Konservativ", C.MANUSCRIPT)] - 1.75) < 1e-9
    assert abs(d["undated"][0]["usd"] - 7.0) < 1e-9 and abs(d["total"] - p["cost_usd"]) < 1e-9
    d2 = C.statement_rows([p], date(2026, 12, 2), date(2026, 12, 31))
    assert not d2["undated"] and {r["service"] for r in d2["rows"]} == {C.APPRAISAL, C.MANUSCRIPT}
    assert abs(d2["total"] - 46.75) < 1e-9


def test_docx_two_chapters():
    a = _proj("8 pAVK – Konservativ", RUNS)
    b = _proj("14 VTE – Konservativ", RUNS[:1])
    data = C.cost_statement_docx([a, b], 0.86, reference="Rechnung 123", rate_note="EZB")
    doc = Document(io.BytesIO(data))
    text = "\n".join(p.text for p in doc.paragraphs)
    cells = [c.text for t in doc.tables for r in t.rows for c in r.cells]
    assert "Rechnung 123" in text and "0,8600" in text
    assert "14 VTE – Konservativ – Literatursuche" in cells and "8 pAVK – Konservativ – Kritische Würdigung" in cells
    assert "73,75" in cells  # Summe USD: 60,25 + 13,50
    assert C.file_name([a]).startswith("Kostennachweis_8_pAVK")
