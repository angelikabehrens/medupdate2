"""Auswahllisten-Link: eigene Listen-Adresse (ADRESSE_LISTEN.txt) hat Vorrang vor sslip.io."""
import importlib
import os


def _load(tmp_path, with_list):
    (tmp_path / "listen").mkdir()
    (tmp_path / "ADRESSE.txt").write_text("https://1-2-3-4.sslip.io\n")
    if with_list:
        (tmp_path / "ADRESSE_LISTEN.txt").write_text("https://liste.myluo.io\n")
    os.environ["MYLUO_LIST_DIR"] = str(tmp_path / "listen")
    os.environ["MYLUO_ADDRESS_FILE"] = str(tmp_path / "ADRESSE.txt")
    os.environ["MYLUO_LIST_ADDRESS_FILE"] = str(tmp_path / "ADRESSE_LISTEN.txt")
    from medupdate import selection_sheet
    return importlib.reload(selection_sheet)


def test_list_address(tmp_path, monkeypatch):
    s = _load(tmp_path, with_list=True)
    monkeypatch.setattr(s, "build_sheet", lambda proj: b"<html></html>")
    proj = {"sheet_link": {"token": "abcDEF123"}}
    url = s.publish_sheet(proj)
    assert url == "https://liste.myluo.io/liste/abcDEF123.html"
    assert (tmp_path / "listen" / "abcDEF123.html").exists()


def test_fallback_sslip(tmp_path, monkeypatch):
    s = _load(tmp_path, with_list=False)
    monkeypatch.setattr(s, "build_sheet", lambda proj: b"<html></html>")
    url = s.publish_sheet({})
    assert url.startswith("https://1-2-3-4.sslip.io/liste/") and url.endswith(".html")
