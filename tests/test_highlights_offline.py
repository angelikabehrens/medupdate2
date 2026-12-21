"""Highlights-Seite vor dem Inhaltsverzeichnis (Angelika 2026-12-21): Seite 1 Kapitelthema mit Nummer,
zweizeilige Überschrift „Highlights <Jahr> –“ / „Was sich in Diagnostik und Therapie ändert“, 3–5 Sätze mit
Quelle und „weiterlesen auf Seite“ (PAGEREF auf Textmarke an der Studienüberschrift); Inhaltsverzeichnis auf
Seite 2 mit Überschrift und Leerzeile; nur Studien mit Fazit für die Praxis; Englisch übernimmt die Auswahl."""

import io
import sys
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from docx import Document  # noqa: E402
from docx.oxml.ns import qn  # noqa: E402

from medupdate import formal, highlights, manuscript  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from test_pipeline_offline import _template  # noqa: E402


class FakeLLM:
    def __init__(self):
        self.calls = 0
        self.prompt = ""

    def json(self, prompt, schema, **kw):
        self.calls += 1
        self.prompt = prompt
        # Studie 2 (beste) zuerst, dann 1; Nummer 9 gibt es nicht und entfällt
        return {"highlights": [
            {"nrs": [2], "de": "Apixaban ist zu Therapiebeginn die bevorzugte Wahl.", "en": "Apixaban is preferred."},
            {"nrs": [1, 9], "de": "Katheterlyse ist eine individuelle Option.", "en": "Catheter lysis is an option."},
        ]}

    def text(self, prompt, **kw):
        return ""


def _pub(title, author, fazit, kurz=False):
    lines = [f"Studie: In dieser Studie zu {title} wurden Patienten randomisiert.",
             "Ergebnisse: Weniger Ereignisse."]
    if fazit:
        lines.append(f"Fazit für die Praxis: {fazit}")
    return {"title": title, "rec": {"authors": [author], "journal": "N Engl J Med", "year": "2026"},
            "lines": lines, "literature": [f"{author}. {title}. NEJM. 2026;1:1."], "kurz": kurz, "figure": None}


def _raw(lang="Deutsch"):
    blocks = [
        {"topic": "Akuttherapie", "number": "14.1", "level": 1, "section": None, "sota": None, "comment": None,
         "pubs": [_pub("HI-PEITHO trial", "Rosenfield K", "Große Studie. Individuelle Option in Zentren.")]},
        {"topic": "Antikoagulation", "number": "14.2", "level": 1, "section": None, "sota": None, "comment": None,
         "pubs": [_pub("COBRRA trial", "Castellucci LA", "Gut gemachte Studie. Änderung der Praxis."),
                  _pub("Registry", "Parra J", None)]},
    ]
    return manuscript.build_docx("Venöse Thromboembolien", blocks, lang)


def _check(final, lang="Deutsch"):
    doc = Document(io.BytesIO(final))
    paras = doc.paragraphs
    texts = [p.text for p in paras]
    hi = next(i for i, t in enumerate(texts) if t.startswith("Highlights 2027 –"))
    second = "Was sich in Diagnostik und Therapie ändert" if lang == "Deutsch" else "What changes in diagnosis and therapy"
    assert second in texts[hi] and any(br.get(qn("w:type")) is None for br in paras[hi]._p.iter(qn("w:br")))
    title = next(t for t in texts[:hi] if t.strip())
    assert title.split()[0].strip() == "14", f"Kapitelthema mit Nummer: {title!r}"
    first = "Apixaban" if lang == "Deutsch" else "Apixaban is preferred"
    assert texts[hi + 1].startswith("1\t" + first), texts[hi + 1]
    read_on = "weiterlesen auf Seite" if lang == "Deutsch" else "read more on page"
    assert texts[hi + 2].startswith("Castellucci et al., N Engl J Med 2026") and read_on in texts[hi + 2], texts[hi + 2]
    assert texts[hi + 4].startswith("Rosenfield et al.") and "; " not in texts[hi + 4], "Nummer 9 entfällt"
    instr = [it.text for it in paras[hi + 2]._p.iter(qn("w:instrText"))]
    assert instr == [" PAGEREF _Highlight1 \\h "], instr
    # Textmarke an der Studienüberschrift COBRRA
    bm = next(p for p in paras if any(b.get(qn("w:name")) == "_Highlight1" for b in p._p.iter(qn("w:bookmarkStart"))))
    assert bm.text.startswith("COBRRA")
    # Seitenumbruch, dann Überschrift Inhaltsverzeichnis, dann Leerzeile, dann das Verzeichnis
    brk = hi + 5
    assert any(b.get(qn("w:type")) == "page" for b in paras[brk]._p.iter(qn("w:br")))
    assert texts[brk + 1] == ("Inhaltsverzeichnis" if lang == "Deutsch" else "Contents")
    assert texts[brk + 2] == ""
    assert any(t.startswith("14.1\t") for t in texts[brk + 2: brk + 8])
    assert doc.settings.element.find(qn("w:updateFields")) is None, "keine Feldaktualisierung beim Öffnen"


def test_collect_only_with_fazit():
    _, final = formal.run_formal_check(_raw(), None, None)
    st = highlights.collect_studies(Document(io.BytesIO(final)))
    assert [s["title"] for s in st] == ["HI-PEITHO trial", "COBRRA trial"]
    assert st[1]["fazit"].startswith("Fazit für die Praxis") and st[1]["citation"].startswith("Castellucci")


def test_page_without_template_and_cache_and_english():
    cache, shared, llm = {}, {}, FakeLLM()
    _, final = formal.run_formal_check(_raw(), None, None)
    out, n = highlights.build(final, llm, "Deutsch", 2027, {highlights.norm_title("COBRRA trial"): {"q": 90.0, "design": "RCT", "label": "Qualität 90/100"}},
                              cache, shared, font="Arial")
    assert n == 2 and llm.calls == 1 and "Qualität 90/100" in llm.prompt and "Registry" not in llm.prompt
    _check(out)
    highlights.build(final, llm, "Deutsch", 2027, {highlights.norm_title("COBRRA trial"): {"q": 90.0, "design": "RCT", "label": "Qualität 90/100"}},
                     cache, {})
    assert llm.calls == 1, "unverändertes Manuskript: kein neuer KI-Aufruf"
    _, final_en = formal.run_formal_check(_raw("Englisch"), None, None, lang="Englisch")
    out_en, n_en = highlights.build(final_en, llm, "Englisch", 2027, {}, cache, shared)
    assert n_en == 2 and llm.calls == 1, "Englisch übernimmt die deutsche Auswahl"
    _check(out_en, "Englisch")


def test_page_with_template():
    _, final = formal.run_formal_check(_raw(), None, _template(), {}, None)
    out, n = highlights.build(final, FakeLLM(), "Deutsch", 2027, {}, {}, {})
    assert n == 2
    doc = Document(io.BytesIO(out))
    assert doc.paragraphs[0].style.name == "MainTitle1"
    hi = next(p for p in doc.paragraphs if p.text.startswith("Highlights 2027"))
    texts = [p.text for p in doc.paragraphs]
    assert texts.index(hi.text) < texts.index("Inhaltsverzeichnis") < texts.index("Interessenkonflikte")


def test_no_practice_change_no_page():
    class NoneLLM(FakeLLM):
        def json(self, prompt, schema, **kw):
            return {"highlights": []}
    _, final = formal.run_formal_check(_raw(), None, None)
    out, n = highlights.build(final, NoneLLM(), "Deutsch", 2027, {}, {}, {})
    assert n == 0 and out == final


def test_stop_rule_quality_and_design():
    """Stopp-Regel (2026-12-21): Qualität ab 60 und prospektives kontrolliertes Design, Diagnostikstudie oder
    Metaanalyse; weniger als 5 erlaubt; ohne geeignete Studie keine Seite und kein KI-Aufruf."""
    assert highlights.design_ok("Randomisierte kontrollierte Studie") and highlights.design_ok("Metaanalyse")
    assert highlights.design_ok("prospektive diagnostische Genauigkeitsstudie")
    assert not highlights.design_ok("retrospektive Registeranalyse") and not highlights.design_ok("Leitlinie")
    _, final = formal.run_formal_check(_raw(), None, None)
    q = {highlights.norm_title("COBRRA trial"): {"q": 90.0, "design": "RCT", "label": "Qualität 90/100"},
         highlights.norm_title("HI-PEITHO trial"): {"q": 55.0, "design": "RCT", "label": "Qualität 55/100"}}

    class OneLLM(FakeLLM):
        def json(self, prompt, schema, **kw):
            self.calls += 1
            self.prompt = prompt
            return {"highlights": [{"nrs": [1], "de": "HI-PEITHO.", "en": "x"},
                                   {"nrs": [2], "de": "COBRRA.", "en": "y"}]}
    llm = OneLLM()
    out, n = highlights.build(final, llm, "Deutsch", 2027, q, {}, {})
    assert n == 1 and "HI-PEITHO" not in llm.prompt.split("Studien:\n", 1)[1], "Qualität 55 fällt weg"
    texts = [p.text for p in Document(io.BytesIO(out)).paragraphs]
    assert "1\tCOBRRA." in texts and not any(t.startswith("2\t") for t in texts[:12])
    q[highlights.norm_title("COBRRA trial")]["design"] = "retrospektive Registeranalyse"
    llm2 = OneLLM()
    out2, n2 = highlights.build(final, llm2, "Deutsch", 2027, q, {}, {})
    assert n2 == 0 and llm2.calls == 0 and out2 == final


def test_negative_first_swaps_with_second():
    a, b, c = {"negativ": True}, {"negativ": False}, {"negativ": False}
    assert highlights.lead_positive([a, b, c]) == [b, a, c]
    assert highlights.lead_positive([b, a]) == [b, a]
    assert highlights.lead_positive([a, {"negativ": True}]) == [a, {"negativ": True}], "beide negativ: bleibt"
    assert highlights.lead_positive([a]) == [a]


def test_default_year():
    assert highlights.default_year(None, date(2026, 12, 21)) == 2027
    assert highlights.default_year(None, date(2027, 3, 1)) == 2027
    d = Document()
    d.sections[0].footer.paragraphs[0].text = "angio - u pdate 20 2 8 – Handbuch"
    b = io.BytesIO()
    d.save(b)
    assert highlights.default_year(b.getvalue(), date(2026, 12, 21)) == 2028


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
