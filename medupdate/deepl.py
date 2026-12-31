"""Endübersetzung der gekürzten Würdigungen ins Deutsche mit DeepL (Wunsch der Autorin, 2026-12-19:
die Statistik übersetzt DeepL treffender). Claude springt automatisch ein, wenn DeepL nicht eingerichtet
ist oder nicht antwortet (siehe pipeline.run_manuscript, Schritt 5).

Schlüssel: DEEPL_API_KEY in den Streamlit-Secrets bzw. /opt/myluo/secrets.toml. Ein Schlüssel, der auf
":fx" endet, gehört zum kostenlosen API-Konto (api-free.deepl.com), sonst api.deepl.com.

Damit Labels, Literaturziffern und Absätze sicher erhalten bleiben, schickt die App jeden Absatz einzeln
(ein Text je Absatz in EINER Anfrage), nimmt die Labels am Absatzanfang vorher ab und setzt die deutschen
wieder ein; Klammerverweise wie "(1)" oder "(2,3)" stehen in <x>-Tags, die DeepL nicht übersetzt.
"""

import re
import threading
import time
from html import escape, unescape

import requests

from .config import secret

TIMEOUT = 60
MAX_TRIES = 3

# Labels am Absatzanfang (Englisch -> Deutsch), wie im Claude-Übersetzungsauftrag
LABELS = [
    ("Authors' Conclusion:", "Schlussfolgerungen:"),
    ("Conclusion for Practice:", "Fazit für die Praxis:"),
    ("Joint Conclusion:", "Gemeinsames Fazit:"),
    ("Study:", "Studie:"),
    ("Results:", "Ergebnisse:"),
    ("Comment:", "Kommentar:"),
]
# Zeilen, die nur aus einer Zwischenüberschrift bestehen
HEADINGS = {
    "Overview of the Publications": "Übersicht der Publikationen",
    "Assessment of the Linkage": "Einordnung der Verknüpfung",
    "Joint Appraisal": "Gemeinsame Würdigung",
    "Critical Appraisal": "Kritische Würdigung",
    "Joint Conclusion": "Gemeinsames Fazit",
}
_PUB_LABEL = re.compile(r"^Publication (\d+):\s*", re.I)
# Markdown-Sternchen um ein Label ("**Comment:**", "**Comment**:")
_MD_LABEL = re.compile(r"^\*{1,2}\s*([^*:\n]{2,60}?)\s*(?:\*{1,2}\s*:|:\s*\*{1,2})\s*")

# Deutsche Labels, die DeepL statt der festen Begriffe der Autorin wählt (Rückmeldung 2026-12-20:
# „Anmerkungen“, „Schlussfolgerung für die klinische Praxis“) -> feste Begriffe, damit Fettdruck und
# grauer Kasten greifen. Auch für schon übersetzte Fassungen (fix_labels).
_DE_FIX = [
    (re.compile(r"^(?:Anmerkung(?:en)?|Kommentare?|Bemerkung(?:en)?|Diskussion)\s*:", re.I), "Kommentar:"),
    (re.compile(r"^(?:Schlussfolgerung(?:en)?|Fazit|Konsequenz(?:en)?|Folgerung(?:en)?)\s+für\s+die\s+"
                r"(?:klinische\s+)?Praxis\s*:", re.I), "Fazit für die Praxis:"),
    (re.compile(r"^(?:Schlussfolgerung(?:en)?|Fazit|Folgerung(?:en)?)\s+der\s+(?:Autoren|Autorinnen|Verfasser)"
                r"\s*:", re.I), "Schlussfolgerungen:"),
    # Wunsch der Autorin 2026-12-20: „Schlussfolgerungen“ statt „Fazit/Schlussfolgerung der Autoren“
    (re.compile(r"^Schlussfolgerung\s*:", re.I), "Schlussfolgerungen:"),
    (re.compile(r"^(?:Gemeinsame\s+Schlussfolgerung(?:en)?|Gemeinsames\s+Fazit)\s*:?", re.I), "Gemeinsames Fazit:"),
    (re.compile(r"^Ergebnis\s*:", re.I), "Ergebnisse:"),
]


def fix_labels(text: str) -> str:
    """Setzt am Absatzanfang die festen deutschen Labels ein (Markdown-Sternchen werden entfernt)."""
    out = []
    for line in (text or "").split("\n"):
        s = line.strip()
        m = _MD_LABEL.match(s)
        if m:
            s = m.group(1).strip() + ": " + s[m.end():]
        for rx, label in _DE_FIX:
            m = rx.match(s)
            if m:
                s = (label + " " + s[m.end():].lstrip(" :")).rstrip()
                break
        # fehlendes Leerzeichen nach einem festen Label ergänzen
        for label in ("Studie:", "Ergebnisse:", "Schlussfolgerungen:", "Schlussfolgerung der Autoren:",
                      "Kommentar:", "Fazit für die Praxis:", "Gemeinsames Fazit:"):
            if s.startswith(label) and len(s) > len(label) and not s[len(label)].isspace():
                s = label + " " + s[len(label):]
                break
        out.append(s if s != line.strip() else line)
    return "\n".join(out)

# Hinweise an DeepL (je höchstens 300 Zeichen, höchstens 10): die Sprachregeln der Autorin, soweit eine
# Übersetzung sie umsetzen kann
CUSTOM_INSTRUCTIONS = [
    "Use the precise German terminology of medical statistics as used in German medical journals "
    "(e.g. Konfidenzintervall, Hazard Ratio, Odds Ratio, relatives Risiko, Nichtunterlegenheit, primärer "
    "Endpunkt, Number needed to treat).",
    "Write '95% CI' inside brackets with numbers as '95%-KI'; in running text write 'Konfidenzintervall'.",
    "Keep all numbers, effect sizes and p-values unchanged except that the decimal point becomes a "
    "decimal comma.",
    "Do not use gender-inclusive forms; use the generic masculine (Patienten, Untersucher).",
    "Keep drug names as active ingredient names and keep established abbreviations and study acronyms.",
    "Do not weaken or strengthen hedging; do not turn associations into causal statements.",
    "Use a factual, academic style as in a German continuing medical education handbook; no first person "
    "except where the source uses 'we'.",
    # 2026-12-31 (Auswertung Espinola-Klein): feste deutsche Fachbegriffe
    "Translate 'peripheral artery disease (PAD)' as 'periphere arterielle Verschlusskrankheit (pAVK)' and "
    "'PAD' as 'pAVK', except inside study names (VOYAGER PAD); 'major amputation' as 'Majoramputation'.",
    "Translate 'intermittent claudication' as 'Claudicatio intermittens', 'supervised exercise' as "
    "'supervidiertes Training', 'composite endpoint' as 'kombinierter Endpunkt', 'propensity score' as "
    "'Propensity-Score', 'lipoprotein apheresis' as 'Lipoproteinapherese'.",
]


class DeepLError(RuntimeError):
    """DeepL nicht nutzbar (kein Schlüssel, Kontingent erschöpft, Schlüssel ungültig, nicht erreichbar)."""

    def __init__(self, msg: str, permanent: bool = False):
        super().__init__(msg)
        self.permanent = permanent  # True: für den Rest des Laufs nicht erneut versuchen


_lock = threading.Lock()
_chars = {"n": 0}


def api_key() -> str:
    return secret("DEEPL_API_KEY", "").strip()


def available() -> bool:
    return bool(api_key())


def base_url(key: str) -> str:
    return "https://api-free.deepl.com" if key.endswith(":fx") else "https://api.deepl.com"


def chars_used() -> int:
    return _chars["n"]


def _post(path: str, key: str, payload: dict) -> dict:
    headers = {"Authorization": f"DeepL-Auth-Key {key}", "Content-Type": "application/json"}
    last = None
    for attempt in range(1, MAX_TRIES + 1):
        try:
            r = requests.post(base_url(key) + path, json=payload, headers=headers, timeout=TIMEOUT)
        except requests.exceptions.RequestException as e:
            last = DeepLError(f"DeepL nicht erreichbar ({type(e).__name__})")
            time.sleep(2 * attempt)
            continue
        if r.status_code == 200:
            return r.json()
        trace = r.headers.get("X-Trace-ID", "")
        detail = (r.text or "")[:200]
        if r.status_code == 456:
            raise DeepLError("DeepL-Kontingent für diesen Monat aufgebraucht", permanent=True)
        if r.status_code in (401, 403):
            raise DeepLError("DeepL-Schlüssel ungültig oder ohne API-Zugang", permanent=True)
        if r.status_code in (429, 500, 502, 503, 504, 529):
            last = DeepLError(f"DeepL antwortet nicht (HTTP {r.status_code})")
            time.sleep(3 * attempt)
            continue
        raise DeepLError(f"DeepL-Fehler HTTP {r.status_code}: {detail} {trace}".strip())
    raise last or DeepLError("DeepL nicht erreichbar")


def translate_texts(texts: list[str], key: str | None = None) -> list[str]:
    """Übersetzt mehrere Textstücke (Englisch -> Deutsch) in einer Anfrage; Reihenfolge bleibt gleich.
    Inhalt in <x>…</x> bleibt unübersetzt."""
    key = key if key is not None else api_key()
    if not key:
        raise DeepLError("Kein DeepL-Schlüssel hinterlegt", permanent=True)
    if not texts:
        return []
    payload = {
        "text": texts, "source_lang": "EN", "target_lang": "DE", "formality": "prefer_more",
        "tag_handling": "xml", "ignore_tags": ["x"], "split_sentences": "nonewlines",
        "preserve_formatting": True, "model_type": "prefer_quality_optimized",
        "custom_instructions": CUSTOM_INSTRUCTIONS,
    }
    try:
        data = _post("/v2/translate", key, payload)
    except DeepLError as e:
        # Manche Konten/Modelle kennen die Zusatzhinweise nicht: einmal ohne sie versuchen
        if e.permanent or "HTTP 400" not in str(e):
            raise
        payload.pop("custom_instructions")
        data = _post("/v2/translate", key, payload)
    out = [t.get("text", "") for t in data.get("translations", [])]
    if len(out) != len(texts) or any(src.strip() and not dst.strip() for src, dst in zip(texts, out)):
        raise DeepLError("DeepL hat eine unvollständige Übersetzung geliefert")
    with _lock:
        _chars["n"] += sum(len(t) for t in texts)
    return out


_CITE = re.compile(r"\((?:\d+(?:\s*[-–,]\s*\d+)*)\)")


def _protect(s: str) -> str:
    s = escape(s, quote=False)
    return _CITE.sub(lambda m: f"<x>{m.group(0)}</x>", s)


def _unprotect(s: str) -> str:
    return unescape(re.sub(r"</?x>", "", s))


def _decimal_comma(s: str) -> str:
    """Dezimalpunkt in Zahlen wird zum Komma (DeepL macht das meist, aber nicht immer). "1.234" mit genau
    drei Nachkommastellen bleibt stehen: Im Deutschen ist das der Tausenderpunkt. DOIs bleiben unberührt."""
    def repl(m):
        whole, frac = m.group(1), m.group(2)
        if len(frac) == 3 and whole != "0":
            return m.group(0)
        return f"{whole},{frac}"
    return re.sub(r"(?<![\d.,/])(\d+)\.(\d+)(?![\d/]|\.\d)", repl, s)


def _fix_stats(s: str) -> str:
    s = _decimal_comma(s)
    s = re.sub(r"95\s*%\s*-?\s*(?:CI|KI)\b", "95%-KI", s)
    return s


def translate_structured(text: str, key: str | None = None) -> str:
    """Gegenstück zu appraisal.translate_structured (Claude): gleiche Labels, gleiche Absatzstruktur,
    Literaturziffern an derselben Stelle."""
    lines = (text or "").split("\n")
    heads, bodies, idx = [], [], []
    for i, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        if stripped in HEADINGS or stripped.rstrip(":") in HEADINGS:
            continue
        head, rest = "", stripped
        m = _MD_LABEL.match(rest)
        if m:  # "**Comment:** …" -> "Comment: …"
            rest = m.group(1).strip() + ": " + rest[m.end():]
        for en, de in LABELS:
            if rest.lower().startswith(en.lower()):
                head, rest = de + " ", rest[len(en):].lstrip()
                break
        else:
            m = _PUB_LABEL.match(rest)
            if m:
                head, rest = f"Publikation {m.group(1)}: ", rest[m.end():]
        if not rest:
            lines[i] = head.strip()
            continue
        heads.append(head)
        bodies.append(_protect(rest))
        idx.append(i)
    translated = translate_texts(bodies, key) if bodies else []
    for i, head, de in zip(idx, heads, translated):
        lines[i] = head + _fix_stats(_unprotect(de)).strip()
    for i, line in enumerate(lines):
        s = line.strip()
        if s in HEADINGS or s.rstrip(":") in HEADINGS:
            lines[i] = HEADINGS[s.rstrip(":")] + (":" if s.endswith(":") else "")
    return fix_labels("\n".join(lines).strip())
