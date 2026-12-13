"""Abkürzungsverzeichnis am Manuskriptende (Angelika 2026-12-13): neue Seite nach der Literatur, zweispaltig
ohne Tabellenstriche, alphabetisch; Akronyme und Studiennamen eingeschlossen, nur Einträge aus dem Text."""

import io
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from docx import Document  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402

from medupdate import abbreviations, formal, manuscript  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_pipeline_offline import _template  # noqa: E402


class FakeLLM:
    def __init__(self):
        self.calls = 0
        self.prompt = ""

    def json(self, prompt, schema, **kw):
        self.calls += 1
        self.prompt = prompt
        return {"eintraege": [
            {"abk": "pAVK", "erklaerung": "periphere arterielle Verschlusskrankheit."},
            {"abk": "VOYAGER PAD", "erklaerung": "Studie zu Rivaroxaban nach Revaskularisation bei pAVK"},
            {"abk": "HR", "erklaerung": "Hazard Ratio"},
            {"abk": "ÄZQ", "erklaerung": "Ärztliches Zentrum für Qualität in der Medizin"},
            {"abk": "XYZ", "erklaerung": "erfunden"},  # steht nicht im Text -> entfällt
        ]}

    def text(self, prompt, **kw):
        return ""


def _raw():
    pubs = [{"title": "Rivaroxaban bei pAVK", "rec": {"authors": ["Bonaca M"], "journal": "N Engl J Med", "year": "2026"},
             "lines": ["In VOYAGER PAD senkte Rivaroxaban bei pAVK das Risiko (HR 0,85). Laut ÄZQ z. B. relevant."],
             "literature": ["Bonaca M. Rivaroxaban in PAD. NEJM. 2026;1:1."], "kurz": False, "figure": None}]
    blocks = [{"topic": "T", "number": "8.1", "section": None, "sota": None, "pubs": pubs, "comment": None}]
    return manuscript.build_docx("Kapitel", blocks, "Deutsch")


def test_candidates():
    c = abbreviations.candidates("pAVK-Patienten, GLP-1-Agonisten, RCTs, LDL-C, NT-proBNP, Phase III, z. B. eGFR, LVI, CI")
    assert c == ["pAVK", "GLP-1", "RCT", "LDL-C", "NT-proBNP", "eGFR", "LVI", "CI"], c


def _check(final):
    doc = Document(io.BytesIO(final))
    body = doc.element.body
    heads = [p for p in doc.paragraphs if p.text == "Abkürzungsverzeichnis"]
    assert len(heads) == 1 and heads[0].paragraph_format.page_break_before
    lit = [p for p in doc.paragraphs if p.text.strip() == "Literatur"]
    items = list(body)
    assert lit and items.index(lit[-1]._element) < items.index(heads[0]._element) < items.index(doc.tables[-1]._tbl)
    table = doc.tables[-1]
    rows = [(r.cells[0].text, r.cells[1].text) for r in table.rows]
    assert rows == [("ÄZQ", "Ärztliches Zentrum für Qualität in der Medizin"), ("HR", "Hazard Ratio"),
                    ("pAVK", "periphere arterielle Verschlusskrankheit"),
                    ("VOYAGER PAD", "Studie zu Rivaroxaban nach Revaskularisation bei pAVK")], rows
    borders = table._tbl.tblPr.find(qn("w:tblBorders"))
    assert all(b.get(qn("w:val")) == "nil" for b in borders), "ohne Tabellenstriche"


def test_list_without_and_with_template():
    cache = {}
    llm = FakeLLM()
    befunde, final = formal.run_formal_check(_raw(), None, None, cache=cache, abbr_llm=llm)
    _check(final)
    assert "NEJM" not in llm.prompt.split("Kandidaten:")[1], "Literaturliste bleibt außen vor"
    assert any(b["punkt"].startswith("Abkürzungsverzeichnis") and b["status"] == "✅" for b in befunde)
    formal.run_formal_check(_raw(), None, None, cache=cache, abbr_llm=llm)
    assert llm.calls == 1, "unverändertes Manuskript: kein neuer KI-Aufruf"
    _, final = formal.run_formal_check(_raw(), None, _template(), {}, None, abbr_llm=FakeLLM())
    _check(final)


def test_without_llm_no_list():
    _, final = formal.run_formal_check(_raw(), None, None)
    assert not any(p.text == "Abkürzungsverzeichnis" for p in Document(io.BytesIO(final)).paragraphs)
