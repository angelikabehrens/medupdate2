"""DeepL-Endübersetzung offline (simulierte DeepL-Schnittstelle): Labels, Literaturziffern, Absätze,
Statistik-Nachbearbeitung und der automatische Wechsel zu Claude."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from medupdate import deepl as D  # noqa: E402
from medupdate import pipeline  # noqa: E402

EN = ("Study: This randomized trial enrolled 1.234 patients (1).\n"
      "Results: Mortality fell from 12.5% to 9.1% (HR 0.78; 95% CI 0.65-0.93; p<0.001) (1,2).\n"
      "Comment: The data <strongly> support & extend earlier work (3).\n"
      "Conclusion for Practice: The result is new.")


class FakeResp:
    def __init__(self, status, data=None):
        self.status_code, self._data, self.text, self.headers = status, data or {}, "", {}

    def json(self):
        return self._data


def fake_ok(calls):
    def post(url, json=None, headers=None, timeout=None):
        calls.append((url, json, headers))
        # "Übersetzung": Marker davor, Tags und Text unverändert, Dezimalpunkt teils stehen lassen
        return FakeResp(200, {"translations": [{"text": "DE " + t} for t in json["text"]]})
    return post


def test_structure_labels_citations(monkeypatch):
    calls = []
    monkeypatch.setattr(D.requests, "post", fake_ok(calls))
    out = D.translate_structured(EN, key="abc:fx")
    lines = out.split("\n")
    assert lines[0].startswith("Studie: DE This") and lines[0].endswith("(1).")
    assert "1.234 patients" in lines[0]  # Tausenderpunkt bleibt
    assert lines[1].startswith("Ergebnisse: ") and "12,5%" in lines[1] and "HR 0,78; 95%-KI 0,65-0,93; p<0,001" \
        in lines[1] and lines[1].endswith("(1,2).")
    assert lines[2].startswith("Kommentar: ") and "<strongly> support & extend" in lines[2]
    assert lines[3].startswith("Fazit für die Praxis: ")
    url, payload, headers = calls[0]
    assert url.startswith("https://api-free.deepl.com/v2/translate")
    assert headers["Authorization"] == "DeepL-Auth-Key abc:fx"
    assert payload["target_lang"] == "DE" and payload["ignore_tags"] == ["x"] and len(payload["text"]) == 4
    assert "<x>(1)</x>" in payload["text"][0] and "&lt;strongly&gt;" in payload["text"][2]
    assert all(len(c) <= 300 for c in payload["custom_instructions"]) and len(payload["custom_instructions"]) <= 10


def test_pro_url_and_retry_without_instructions(monkeypatch):
    calls = []

    def post(url, json=None, headers=None, timeout=None):
        calls.append(dict(json))
        if "custom_instructions" in json:
            r = FakeResp(400)
            r.text = "custom_instructions not supported"
            return r
        return FakeResp(200, {"translations": [{"text": t} for t in json["text"]]})
    monkeypatch.setattr(D.requests, "post", post)
    D.translate_texts(["Hello"], key="pro-key")
    assert len(calls) == 2 and "custom_instructions" not in calls[1]


def test_quota_is_permanent(monkeypatch):
    monkeypatch.setattr(D.requests, "post", lambda *a, **k: FakeResp(456))
    try:
        D.translate_structured(EN, key="k")
    except D.DeepLError as e:
        assert e.permanent
    else:
        raise AssertionError("456 muss als DeepLError gemeldet werden")


def test_pipeline_deepl_then_fallback(monkeypatch):
    """Ganzer Ablauf (wie test_full_pipeline): neue Würdigungen übersetzt DeepL; ist das Kontingent
    erschöpft, übersetzt Claude die übrigen, und der Grund steht in den Hinweisen."""
    import test_pipeline_offline as T
    seen = {}
    real = pipeline.run_manuscript

    def capture(llm, proj, log, options):
        seen["proj"], seen["llm"], seen["log"] = proj, llm, log
        return real(llm, proj, log, options)
    monkeypatch.setattr(pipeline, "run_manuscript", capture)
    monkeypatch.setattr(D, "api_key", lambda: "")
    T.test_full_pipeline()  # ohne DeepL-Schlüssel: alles wie bisher (Claude)
    proj = seen["proj"]
    done = [d for d in proj["pubs"].values() if d.get("short_de")]
    assert done and all(d["short_de_by"] == "claude" for d in done)

    # Schlüssel hinterlegt + Häkchen „neu übersetzen“: DeepL erneuert die Claude-Fassungen
    calls = []
    monkeypatch.setattr(D, "api_key", lambda: "k:fx")
    monkeypatch.setattr(D.requests, "post", fake_ok(calls))
    proj["errors"].clear()
    real(seen["llm"], proj, seen["log"], {"style": True, "deepl_redo": True})
    assert not proj["errors"], proj["errors"]
    assert all(d["short_de_by"] == "deepl" for d in done)
    assert calls and proj["deepl_chars"] > 0
    assert any(d["short_de"].startswith("Studie: DE ") for d in done)
    assert proj["outputs"]["manuskript_DE"]

    # Kontingent erschöpft: Claude springt ein, einmal versucht, dann für den Lauf abgeschaltet
    n = []
    monkeypatch.setattr(D.requests, "post", lambda *a, **k: n.append(1) or FakeResp(456))
    for d in done:
        d["short_de_by"] = "claude"  # so tun, als hätte Claude übersetzt
    real(seen["llm"], proj, seen["log"], {"style": True, "deepl_redo": True})
    assert all(d["short_de_by"] == "claude" for d in done) and len(n) <= 2
    assert any(e["where"] == "Endübersetzung" and "Kontingent" in e["error"] for e in proj["errors"])


def test_no_key_means_claude(monkeypatch):
    monkeypatch.setattr(D, "api_key", lambda: "")
    assert not D.available()


def test_bold_markdown_labels_and_wrong_german_labels(monkeypatch):
    """2026-12-20: „**Comment:**“ wurde nicht als Label erkannt, DeepL schrieb „Anmerkungen“ bzw.
    „Schlussfolgerung für die klinische Praxis“; Fettdruck und grauer Kasten fehlten."""
    sent = []

    def post(url, json=None, headers=None, timeout=None):
        sent.extend(json["text"])
        rep = {"**Comment:**": "**Anmerkungen:**", "**Conclusion for Practice:**":
               "**Schlussfolgerung für die klinische Praxis:**"}
        out = []
        for t in json["text"]:
            for a, b in rep.items():
                t = t.replace(a, b)
            out.append({"text": t})
        return FakeResp(200, {"translations": out})
    monkeypatch.setattr(D.requests, "post", post)
    en = ("**Study:** The trial (1).\n**Comment:** Strong data (2).\n"
          "**Conclusion for Practice:** Practice changing.\nconclusion for practice: lower case.")
    lines = D.translate_structured(en, key="k").split("\n")
    assert lines[0].startswith("Studie: ") and lines[1].startswith("Kommentar: ")
    assert lines[2].startswith("Fazit für die Praxis: ") and lines[3].startswith("Fazit für die Praxis: ")
    assert not any("Comment" in t or "Conclusion" in t for t in sent), "Labels gehen nicht an DeepL"
    # Reparatur schon übersetzter Fassungen
    fixed = D.fix_labels("Anmerkungen: A.\n**Schlussfolgerung für die klinische Praxis:** B.\nStudie: C.")
    assert fixed == "Kommentar: A.\nFazit für die Praxis: B.\nStudie: C."
    from medupdate import docx_tools
    from docx import Document
    doc = Document()
    docx_tools.render_line_with_bold_label(doc, fixed.split("\n")[1])
    p = doc.paragraphs[-1]
    assert p.runs[0].bold and p.runs[0].text == "Fazit für die Praxis:"


def test_schlussfolgerungen_label_underlined():
    """2026-12-20: „Authors' Conclusion“ heißt im deutschen Manuskript „Schlussfolgerungen:“, unterstrichen."""
    from docx import Document
    from medupdate import docx_tools
    for src in ("Fazit der Autoren: A.", "**Schlussfolgerung der Autoren:** A.", "Schlussfolgerungen der Autoren: A.",
                "Schlussfolgerung: A."):
        assert D.fix_labels(src) == "Schlussfolgerungen: A.", src
    assert D.fix_labels("Schlussfolgerungen für die Praxis: B.") == "Fazit für die Praxis: B."
    doc = Document()
    docx_tools.render_line_with_bold_label(doc, "Schlussfolgerungen: A.")
    run = doc.paragraphs[-1].runs[0]
    assert run.text == "Schlussfolgerungen:" and run.underline and not run.bold


def test_space_after_label():
    """2026-12-20: Selten fehlte das Leerzeichen nach „Fazit für die Praxis:“."""
    from docx import Document
    from medupdate import docx_tools
    assert D.fix_labels("Fazit für die Praxis:Das Ergebnis ist neu.") == "Fazit für die Praxis: Das Ergebnis ist neu."
    doc = Document()
    docx_tools.render_line_with_bold_label(doc, "**Fazit für die Praxis:**Das Ergebnis ist neu.")
    assert doc.paragraphs[-1].text == "Fazit für die Praxis: Das Ergebnis ist neu."
    docx_tools.render_line_with_bold_label(doc, "Kommentar: Gut.")
    assert doc.paragraphs[-1].text == "Kommentar: Gut."
