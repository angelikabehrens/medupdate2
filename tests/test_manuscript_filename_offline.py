"""Dateiname des finalen Manuskripts (Manuskript_<Sprache>_<Kapitelthema>_<Datum>.docx)."""
from medupdate import pipeline


def test_topic_and_creation_date():
    proj = {"toc": {"chapter_title": "pAVK – Konservativ"}}
    assert pipeline.manuscript_filename(proj, "DE", "2026-12-19T21:05:00") == "Manuskript_DE_pAVK_Konservativ_2026-12-19.docx"
    assert pipeline.manuscript_filename(proj, "EN", "2026-12-19T21:05:00") == "Manuskript_EN_pAVK_Konservativ_2026-12-19.docx"


def test_special_characters_removed():
    proj = {"toc": {"chapter_title": "Hot Topic: Lipödem/Lymphödem"}}
    assert pipeline.manuscript_filename(proj, "DE", "2026-01-02") == "Manuskript_DE_Hot_Topic_Lipödem_Lymphödem_2026-01-02.docx"


def test_without_title():
    assert pipeline.manuscript_filename({}, "DE", "2026-01-02") == "Manuskript_DE_2026-01-02.docx"
