"""Auswertung Espinola-Klein (2026-12-31), offline: Fachbegriffe, Metasätze, Statistiksatz, Abkürzungen,
Literaturdubletten/Sekundärquellen, Kurznachrichten-Länge, Auswahl der Autoren, Stilprofil je Autor."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from docx import Document  # noqa: E402

from medupdate import abbreviations, formal, manuscript, pipeline, textfix  # noqa: E402
from medupdate import prompts_new as P  # noqa: E402
from medupdate.citations import dedupe_global_references, is_secondary_source, title_key  # noqa: E402


def test_terms():
    s = ("Studie: Patienten mit PAD in der VOYAGER PAD-Studie hatten weniger schwere Amputationen. Eine große "
         "Amputation war selten. Die intermittierende Claudicatio besserte sich unter betreuter Bewegungstherapie. "
         "Der Kompositendurchmesser war nach Neigungsgrad abgeglichen. Pelacarsen bei Lp(a) und Lymphapherese.")
    out = textfix.normalize_terms(s)
    assert "mit pAVK" in out and "VOYAGER PAD-Studie" in out
    assert "weniger Majoramputationen" in out and "Eine Majoramputation" in out
    assert "Claudicatio intermittens" in out and "supervidierter Bewegungstherapie" in out
    assert "Kompositendpunkt" in out and "Propensity-Score-Matching" in out
    assert "Lipoproteinapherese" in out
    assert textfix.normalize_terms("Lymphapherese bei Lymphödem") == "Lymphapherese bei Lymphödem"


def test_meta_and_stats():
    t = ("Kommentar: Die Studie ist klein. Die EU-Zulassung konnte nicht überprüft werden. Aus statistischer Sicht "
         "ist die Studie belastbar, weil sie randomisiert ist.\nFazit für die Praxis: Statistisch gesehen ist das "
         "Ergebnis robust. Gute Studie.")
    out, info = textfix.clean_de(t)
    assert "konnte nicht" not in out
    assert out.count("statistisch") + out.count("Statistisch") == 1
    assert info["meta"] == 1 and info["stats"] == 1
    assert out.startswith("Kommentar: Die Studie ist klein.")
    assert "Fazit für die Praxis: Gute Studie." in out


def test_definition_tracker():
    d = textfix.DefinitionTracker()
    a = d.apply("Bei peripherer arterieller Verschlusskrankheit (pAVK) senkt low-density lipoprotein (LDL) ...")
    b = d.apply("Patienten mit peripherer arterieller Verschlusskrankheit (pAVK) und LDL-Cholesterin (LDL).")
    assert "(pAVK)" in a and "(LDL)" in a
    assert b == "Patienten mit pAVK und LDL-Cholesterin."
    assert d.removed == 3
    d = textfix.DefinitionTracker()
    assert d.apply("Die periphere arterielle Verschlusskrankheit ist häufig.").endswith("Verschlusskrankheit (pAVK) ist häufig.")


def test_abbreviation_list_clean():
    body = "Die VESALIUS-CV OUTCOME-Studie (EU) mit SGLT-2 und SGLT2 in JAMA; ESC-Empfehlung IIa."
    e = {"VESALIUS-CV OUTCOME": "Studie", "OUTCOME": "Studie", "EU": "Europäische Union", "JAMA": "Zeitschrift",
         "SGLT-2": "Natrium-Glukose-Cotransporter 2", "SGLT2": "dasselbe", "IIa": "Empfehlungsgrad", "ESC": "Gesellschaft"}
    out = abbreviations.clean_entries(e, body)
    assert set(out) == {"VESALIUS-CV OUTCOME", "SGLT-2", "ESC"}


def _doc(entries, body):
    doc = Document()
    for b in body:
        doc.add_paragraph(b)
    doc.add_heading("Literatur", level=1)
    for i, e in enumerate(entries, start=1):
        doc.add_paragraph(f"{i}. {e}")
    return doc


def test_reference_dedupe_by_title_and_secondary():
    refs = [
        "Zoungas S, et al.; STAREE Investigators. Atorvastatin, Cardiovascular Events, and Disability-free Survival in Older Adults. N Engl J Med. 2026.",
        "TML. HORIZON Trial Finds Pelacarsen Lowers Lp(a) Without Lowering Events. 2026.",
        "Zoungas S, Wolfe R, Moran C, et al. Atorvastatin, Cardiovascular Events, and Disability-free Survival in Older Adults. N Engl J Med. 2026;395:1259-1272.",
        "European Society of Cardiology (ESC), European Atherosclerosis Society (EAS). 2025 Focused Update of the 2019 ESC/EAS Guidelines for the management of dyslipidaemias. 2025.",
        "Mach F, Koskinas KC, Roeters van Lennep JE, et al. 2025 Focused Update of the 2019 ESC/EAS Guidelines for the management of dyslipidaemias. Eur Heart J. 2025;46:4359-4378.",
    ]
    doc = _doc(refs, ["Statine im Alter (1). Pelacarsen ohne Effekt (2). Erneut STAREE (3).", "Leitlinie (4,5)."])
    info = {}
    removed = dedupe_global_references(doc, drop_secondary=True, info=info)
    assert removed == 2 and len(info["dropped"]) == 1
    texts = [p.text for p in doc.paragraphs]
    assert texts[0] == "Statine im Alter (1). Pelacarsen ohne Effekt. Erneut STAREE (1)."
    assert texts[1] == "Leitlinie (2)."
    lit = [t for t in texts if t[:2] in ("1.", "2.", "3.")]
    assert len(lit) == 2 and "1259-1272" in lit[0] and "Eur Heart J" in lit[1]
    assert info["map"] == {1: 1, 3: 1, 4: 2, 5: 2}
    assert is_secondary_source("Peripheral arterial and aortic diseases: ESC 2024 guideline summary. Medscape Reference.")
    assert title_key("Editor's Choice - Systematic Review of Mortality after Major Amputation. Eur J Vasc Endovasc Surg.") \
        == title_key("Leatherby RJ, et al. Systematic Review of Mortality after Major Amputation. EJVES. 2026;71:781.")


def test_uncited_guideline():
    doc = _doc(["X"], ["Laut ESC-Leitlinie 2024 wird Rivaroxaban empfohlen.", "Die ESC-Leitlinie empfiehlt dies (1)."])
    gaps = formal.uncited_guidelines(doc)
    assert len(gaps) == 1 and gaps[0].startswith("Laut ESC-Leitlinie 2024")


def _proj():
    return {"pubs": {"1": {"short_de": "Kurz: Eins. Zwei. Drei.", "short_en": "x",
                           "styled_de": "Eins. Zwei. Drei. Vier. Fünf. Aus statistischer Sicht gut."},
                     "2": {"short_en": "y"}, "3": {"short_en": "z", "deselected": True}},
            "tiers": {"1": "Kurznachricht"}, "records": {"1": {"title": "A"}, "2": {"title": "B"}, "3": {"title": "C"}},
            "author_checked": {"pmids": ["1", "2", "3"], "files": []}, "limit_dropped": [{"id": "2", "reason": "Höchstzahl"}]}


def test_kurz_fallback_and_author_findings():
    proj = _proj()
    text, info = pipeline.german_text(proj, "1")
    assert text == "Kurz: Eins. Zwei. Drei." and info.get("kurz_fallback") == 1 and not info.get("kurz_long")
    f = pipeline.author_selection_findings(proj, [("1", "T")])
    assert f[0]["status"] == "⚠️" and "B – wegen der Vorgaben entfernt" in f[0]["begruendung"]
    assert "C – abgewählt" in f[0]["begruendung"]


def test_style_profile():
    proj = _proj()
    assert pipeline.set_style_off(proj, ["connectors", "labels", "unbekannt"])
    assert proj["style_off"] == ["connectors", "labels"] and "styled_de" not in proj["pubs"]["1"]
    assert not pipeline.set_style_off(proj, ["labels", "connectors"])
    opts = pipeline.apply_style_off({"style_off": ["transitions", "own_refs", "kurz_block"]}, {"transitions": True})
    assert opts["transitions"] is False and opts["own_refs"] is False and opts["topic_comment"] is False
    assert pipeline.strip_abstract_label("Studie: In dieser Studie …") == "In dieser Studie …"
    assert pipeline.strip_abstract_label("Kommentar: gut") == "Kommentar: gut"
    full = P.style_apply_prompt("T", "Profil", "Auszug")
    assert "Hierfür" in full and "genau ein Satz zur Qualität" in full and "KURZNACHRICHT" not in full
    kurz = P.style_apply_prompt("T", "Profil", "Auszug", kurz=True, off={"connectors"})
    assert "KURZNACHRICHT" in kurz and "Hierfür" not in kurz and "Keinen eigenen Satz" in kurz
    assert "Verschachtelte Sätze in zwei Sätze teilen" not in kurz
    assert manuscript.joint_heading("Gemeinsame Würdigung", drop_prefix=True) == ""
    assert manuscript.joint_heading("Einordnung der Verknüpfung") == "Gemeinsame Würdigung"


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("OK", name)
