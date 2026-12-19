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
