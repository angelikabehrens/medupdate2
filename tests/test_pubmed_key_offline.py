"""Offline-Test: optionaler NCBI-API-Schlüssel (kein Netz, Anfragen werden abgefangen).
Aufruf: python -m pytest tests/  (oder python tests/test_pubmed_key_offline.py)"""

import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import importlib

from medupdate import pubmed

_XML = "<eSearchResult><Count>2</Count><IdList><Id>1</Id><Id>2</Id></IdList></eSearchResult>"


class _Resp:
    status_code = 200
    text = _XML


def _capture(env_key):
    global pubmed
    pubmed = importlib.reload(pubmed)  # andere Tests ersetzen pubmed.search durch Attrappen
    calls = []
    old_req, old_env = pubmed.request_with_retry, os.environ.get("NCBI_API_KEY")
    pubmed.request_with_retry = lambda method, url, **kw: calls.append((method, url, kw)) or _Resp()
    pubmed._key_cache.clear()
    if env_key is None:
        os.environ.pop("NCBI_API_KEY", None)
    else:
        os.environ["NCBI_API_KEY"] = env_key
    try:
        ids, n = pubmed.search("aspirin", 5, "a@b.de")
        assert ids == ["1", "2"] and n == 2
        return calls
    finally:
        pubmed.request_with_retry = old_req
        pubmed._key_cache.clear()
        if old_env is None:
            os.environ.pop("NCBI_API_KEY", None)
        else:
            os.environ["NCBI_API_KEY"] = old_env


def test_without_key():
    (method, url, kw), = _capture(None)
    assert "api_key" not in kw["data"] and "api_key" not in url
    assert method == "POST" and kw["data"]["term"] == "aspirin"


def test_with_key():
    (method, url, kw), = _capture("geheim123")
    assert kw["data"]["api_key"] == "geheim123"
    assert "geheim123" not in url, "der Schlüssel darf nie in der Adresse (und damit in Fehlermeldungen) stehen"


def test_rate():
    pubmed._key_cache[:] = [""]
    assert pubmed._INTERVAL_WITHOUT_KEY >= 1 / 3 - 0.01
    pubmed._key_cache[:] = ["x"]
    assert 0.1 <= pubmed._INTERVAL_WITH_KEY < 0.2
    pubmed._key_cache.clear()


if __name__ == "__main__":
    test_without_key()
    test_with_key()
    test_rate()
    print("OK")
