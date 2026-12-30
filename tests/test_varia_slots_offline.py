"""Varia-Felder der Auswahlliste (Angelika 2026-12-12): ein Feld je Abschnitt/Unterabschnitt und am Kapitelende,
Überschrift je Publikation, unbenutzte Felder entfallen, Nachsuche für ein neues Thema."""

import io
import json
import re
import sys
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from medupdate import pipeline, recommend  # noqa: E402
from medupdate import selection_sheet as S  # noqa: E402


def _proj():
    rk = lambda q: {"quality": q, "length_score": q, "score": q, "priority": "A"}
    proj = pipeline.new_project()
    proj["toc"] = {"chapter_number": "8", "chapter_title": "pAVK"}
    proj["records"] = {str(i): {"title": f"Study {i}", "authors": ["Meier A"]} for i in range(1, 7)}
    sec1 = {"section_number": "8.1", "section_title": "Diagnostik"}
    sec2 = {"section_number": "8.2", "section_title": "Therapie"}
    sub = {"subsection_number": "8.2.1", "subsection_title": "Medikamente"}
    proj["topics"] = {
        "T1": {"id": "T1", "title": "Ultraschall", "number": "8.1.1", **sec1, "recommended": ["1"], "ranking": {"1": rk(90)}},
        "T2": {"id": "T2", "title": "CT", "number": "8.1.2", **sec1, "recommended": ["2"], "ranking": {"2": rk(80)}},
        "T3": {"id": "T3", "title": "Statine", "number": "8.2.1.1", **sec2, **sub, "recommended": ["3"],
               "ranking": {"3": rk(80)}},
        "T4": {"id": "T4", "title": "Antikoagulation", "number": "8.2.1.2", **sec2, **sub, "recommended": ["4"],
               "ranking": {"4": rk(70)}},
        "T5": {"id": "T5", "title": "Gehtraining", "number": "8.2.2", **sec2, "recommended": ["5"],
               "ranking": {"5": rk(60)}},
    }
    return proj


def _sheet(proj):
    html = S.build_sheet(proj).decode("utf-8")
    return json.loads(re.search(r'<script type="application/json" id="data">(.*?)</script>', html, re.S).group(1)
                      .replace("<\\/", "</"))


def _pkg(meta):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("auswahl.json", json.dumps({"format": S.FORMAT, "version": 1, **meta}))
    return buf.getvalue()


def test_slots_in_sheet():
    proj = _proj()
    data = _sheet(proj)
    ids = [(t["id"], t["number"], t["varia"]) for t in data["topics"]]
    assert ids == [("T1", "8.1.1", False), ("T2", "8.1.2", False), ("VARIA@8.1@", "8.1.3", True),
                   ("T3", "8.2.1.1", False), ("T4", "8.2.1.2", False), ("VARIA@8.2@8.2.1", "8.2.1.3", True),
                   ("T5", "8.2.2", False), ("VARIA@8.2@", "8.2.3", True), ("VARIA", "8.3", True)], ids
    assert all(not t["items"] for t in data["topics"] if t["varia"])
    assert not any(t.get("varia") for t in proj["topics"].values()), "Liste legt keine Themen an"


def test_import_headings_and_manuscript_outline():
    proj = _proj()
    meta = {"project_id": proj["id"], "topics": [
        {"id": "T1", "items": [{"kind": "pub", "id": "1", "checked": True}]},
        {"id": "T2", "items": [{"kind": "pub", "id": "2", "checked": True}]},
        {"id": "VARIA@8.1@", "items": []},  # unbenutzt: entfällt
        {"id": "T3", "items": [{"kind": "pub", "id": "3", "checked": True}]},
        {"id": "T4", "items": [{"kind": "pub", "id": "4", "checked": True}]},
        {"id": "VARIA@8.2@8.2.1", "items": [{"kind": "pub", "id": "6", "checked": True}]},  # ohne Überschrift
        {"id": "T5", "items": [{"kind": "pub", "id": "5", "checked": True, "heading": "ignoriert"}]},
        {"id": "VARIA@8.2@", "items": [
            {"kind": "pub", "id": "2b", "checked": True, "heading": "Kompression"}]},
        {"id": "VARIA", "items": [{"kind": "pub", "id": "1b", "checked": True, "heading": "Telemedizin"}]},
    ]}
    proj["records"]["2b"] = {"title": "Compression study", "authors": ["Lee P"]}
    proj["records"]["1b"] = {"title": "Telemedicine trial", "authors": ["Kim S"]}
    res = pipeline.apply_selection_package(proj, _pkg(meta))
    assert res["report"]["selected"] == 8, res["report"]
    order = pipeline.topic_order(proj)
    assert "VARIA@8.1@" not in proj["topics"], "unbenutztes Feld wird kein Thema"
    cur = pipeline.current_topics(proj)
    kt = cur["2b"]
    assert proj["topics"][kt]["title"] == "Kompression" and proj["topics"][kt]["varia_of"] == "VARIA@8.2@"
    tt = cur["1b"]
    assert proj["topics"][tt]["section_title"] == "Telemedizin"
    assert cur["6"] == "VARIA@8.2@8.2.1" and proj["topics"]["VARIA@8.2@8.2.1"]["title"] == "Varia"
    used = [t for t in order if t in set(cur.values())]
    assert used == ["T1", "T2", "T3", "T4", "VARIA@8.2@8.2.1", "T5", kt, tt], used
    out = pipeline.outline(proj, used)
    assert out["VARIA@8.2@8.2.1"]["number"] == "8.2.1.3" and out["VARIA@8.2@8.2.1"]["level"] == 3
    assert out[kt]["number"] == "8.2.3" and out[tt]["section"] == ("8.3", "Telemedizin"), (out[kt], out[tt])
    # Liste neu erzeugen: Arbeiten mit Überschrift stehen wieder im Varia-Feld, mit ihrer Überschrift
    data = _sheet(proj)
    slot = next(t for t in data["topics"] if t["id"] == "VARIA@8.2@")
    assert [(i["id"], i["heading"]) for i in slot["items"]] == [("2b", "Kompression")]
    assert kt not in [t["id"] for t in data["topics"]]
    # erneuter Import ohne die Arbeit: das Überschriften-Thema wird leer und entfällt
    meta["topics"][7]["items"] = []
    pipeline.apply_selection_package(proj, _pkg(meta))
    assert "2b" not in pipeline.current_topics(proj)


def test_new_topic_search_and_merge():
    proj = _proj()
    assert ("8.2@8.2.1", "   › 8.2.1 Medikamente") in pipeline.new_topic_parents(proj)
    tid = pipeline.add_new_topic(proj, "Kompression", "8.2", "compression stockings")
    assert list(proj["topics"]).index(tid) == list(proj["topics"]).index("T5") + 1
    t = proj["topics"][tid]
    assert t["number"] == "8.2.3" and t["section_number"] == "8.2" and not t["subsection_number"]
    proj["search_frame"] = {"topics": {}}
    calls = []
    orig = (recommend.plan_search, recommend.recommend_for_topic, pipeline.run_guideline_search,
            pipeline.run_guideline_needs, pipeline.unpaywall)
    recommend.plan_search = lambda *a, **k: calls.append("plan") or {"queries": [{"name": "a", "query": "x"}]}
    recommend.recommend_for_topic = lambda llm, topic, *a, **k: calls.append(("rank", topic["title"])) or {
        "recommended": ["9", "1"], "reserve": [], "ranking": {"9": {"score": 80}}, "records": {"9": {"title": "New"}},
        "window": ["a", "b"], "n_candidates": 5, "plan": {}}
    pipeline.run_guideline_search = pipeline.run_guideline_needs = lambda *a, **k: None
    pipeline.unpaywall = lambda *a: {}
    try:
        pipeline.run_new_topic(None, proj, tid, lambda m: None)
    finally:
        (recommend.plan_search, recommend.recommend_for_topic, pipeline.run_guideline_search,
         pipeline.run_guideline_needs, pipeline.unpaywall) = orig
    assert calls == ["plan", ("rank", "Kompression")]
    assert t["recommended"] == ["9"], "schon in T1 empfohlene Arbeit bleibt dort"
    assert t["manual_query"] == "compression stockings"
    data = _sheet(proj)
    assert [x["id"] for x in data["topics"]][6:9] == ["T5", tid, "VARIA@8.2@"]
    # altes Paket des Autors (vor der Nachsuche gespeichert) mit gleichnamiger Überschrift im Varia-Feld
    proj["records"]["2b"] = {"title": "Compression study", "authors": ["Lee P"]}
    meta = {"project_id": proj["id"], "topics": [
        {"id": "T5", "items": [{"kind": "pub", "id": "5", "checked": True}]},
        {"id": "VARIA@8.2@", "items": [{"kind": "pub", "id": "2b", "checked": True, "heading": "kompression"}]}]}
    res = pipeline.apply_selection_package(proj, _pkg(meta))
    assert pipeline.current_topics(proj)["2b"] == tid and res["report"]["varia_to_topic"] == 1


def test_old_package_still_imports():
    proj = _proj()
    meta = {"project_id": proj["id"], "edited_by": "x",
            "topics": [{"id": "T1", "items": [{"kind": "pub", "id": "2", "checked": True}]}]}
    pipeline.apply_selection_package(proj, _pkg(meta))
    assert pipeline.current_topics(proj)["2"] == "T1"
    assert not any(t.get("varia") for t in proj["topics"].values())


if __name__ == "__main__":
    test_slots_in_sheet()
    test_import_headings_and_manuscript_outline()
    test_new_topic_search_and_merge()
    test_old_package_still_imports()
    print("OK")


def test_package_from_other_project_is_blocked():
    """Angelika 2026-12-13: Paket und geladener Zwischenstand müssen zusammengehören."""
    import copy
    proj = _proj()
    meta = {"project_id": "fremd0000000", "chapter": "12 Onkologie unterer GI",
            "topics": [{"id": "T1", "items": [{"kind": "pub", "id": "1", "checked": True},
                                               {"kind": "pub", "id": "999", "checked": True}]}]}
    before = copy.deepcopy(proj)
    try:
        pipeline.apply_selection_package(proj, _pkg(meta))
        raise AssertionError("fremdes Paket wurde übernommen")
    except pipeline.PackageMismatch as ex:
        m = ex.match
        assert (m["ok"], m["known"], m["total"], m["same_chapter"]) == (False, 1, 2, False), m
        assert m["chapter_proj"] == "8 pAVK" and m["chapter_pkg"] == "12 Onkologie unterer GI"
    assert proj == before, "nichts darf verändert werden"
    res = pipeline.apply_selection_package(proj, _pkg(meta), allow_other=True)
    assert res["report"]["other_project"] and res["report"]["selected"] == 1


def test_package_match_same_project_and_without_id():
    proj = _proj()
    ok = S.package_match(proj, {"project_id": proj["id"], "topics": []})
    assert ok["ok"]
    items = [{"kind": "pub", "id": str(i), "checked": True} for i in range(1, 6)]
    assert S.package_match(proj, {"chapter": "8 pAVK", "topics": [{"id": "T1", "items": items}]})["ok"]
    assert not S.package_match(proj, {"chapter": "9 Varikose", "topics": [{"id": "T1", "items": items}]})["ok"]
    other = [{"kind": "pub", "id": f"x{i}"} for i in range(5)]
    assert not S.package_match(proj, {"chapter": "8 pAVK", "topics": [{"id": "T1", "items": other}]})["ok"]


def test_package_read_lazily_from_file():
    """Großes Paket (180 MB, 2026-12-30): direkt aus der Datei lesen, PDFs erst bei Bedarf; Mac-Zusatzordner
    __MACOSX und ein umschließender Ordner stören nicht."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as z:
        z.writestr("__MACOSX/paket/._auswahl.json", b"junk")
        z.writestr("paket/auswahl.json", json.dumps({"format": S.FORMAT, "version": 1, "topics": []}))
        z.writestr("paket/dateien/001_a.pdf", b"%PDF-1")
    buf.seek(0)
    meta, files = S.read_package(buf)
    assert meta["format"] == S.FORMAT and list(files.keys()) == ["dateien/001_a.pdf"]
    assert files.get("dateien/001_a.pdf") == b"%PDF-1" and files.get("fehlt") is None and "dateien/001_a.pdf" in files
