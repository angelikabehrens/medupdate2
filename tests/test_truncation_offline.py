"""Offline-Test: strukturierte KI-Antwort am Längenlimit wird mit größerem Limit wiederholt statt Abbruch
(Angelika 2026-12-05, „Abbruch: Schritt 1 läuft: TruncatedResponseError“). Kein Netz, keine Kosten.
Aufruf: python -m pytest tests/  (oder python tests/test_truncation_offline.py)"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from medupdate import llm as L


def _fake(stops):
    """LLM ohne Netz: _run liefert nacheinander die angegebenen Stoppgründe und merkt sich max_tokens."""
    m = L.LLM.__new__(L.LLM)
    m.on_wait = lambda msg: m.notes_seen.append(msg)
    m.notes_seen, m.limits = [], []
    seq = list(stops)

    def run(**kw):
        m.limits.append(kw["max_tokens"])
        stop = seq.pop(0)
        return ('{"ok": 1}' if stop != "max_tokens" else '{"ok"', stop)
    m._run = run
    return m


def test_retry_with_larger_limit():
    m = _fake(["max_tokens", "end_turn"])
    assert m.json("x", {}, max_tokens=8000, step="Inhaltsverzeichnis einlesen") == {"ok": 1}
    assert m.limits == [8000, 16000]
    assert "Inhaltsverzeichnis einlesen" in m.notes_seen[0]


def test_grows_up_to_cap_then_clear_error():
    m = _fake(["max_tokens"] * 10)
    try:
        m.json("x", {}, max_tokens=12000, step="Suchplan")
    except L.TruncatedResponseError as ex:
        assert "Suchplan" in str(ex)
    else:
        raise AssertionError("Fehler erwartet")
    assert m.limits == [12000, 24000, 48000, L.JSON_MAX_TOKENS_CAP]


def test_no_retry_when_complete():
    m = _fake(["end_turn"])
    assert m.json("x", {}, max_tokens=4000, step="s") == {"ok": 1}
    assert m.limits == [4000] and not m.notes_seen


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("ok")
