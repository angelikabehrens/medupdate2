"""Kostenlose Nachbearbeitung der deutschen Würdigungstexte vor dem Zusammenbau des Manuskripts.

Anlass: Evaluationsbogen und Endfassung von Prof. Espinola-Klein (pAVK konservativ, Angio Update 2027,
ausgewertet 2026-12-31). Die Regeln greifen auch für schon übersetzte Würdigungen, ohne neue KI-Kosten:

- normalize_terms: feste deutsche Fachbegriffe statt Übersetzungsvarianten (Majoramputation statt
  „schwere/große Amputation“, pAVK statt „PAD“, Claudicatio intermittens, supervidiertes Training,
  Propensity-Score-Matching, Lipoproteinapherese, Kompositendpunkt).
- drop_meta_sentences: Metasätze („konnte nicht überprüft werden“) und erkennbar unbelegte Vermutungen
  entfernen.
- dedupe_stats_sentences: höchstens EIN Satz zur statistischen Qualität je Würdigung (Regel 2026-10-12).
- kurz_too_long: Kurznachricht länger als 3 Sätze bzw. etwa 90 Wörter.
- shorten_repeated_definitions (Dokumentebene, siehe formal.py): jede Abkürzung nur beim ersten Auftreten
  im Kapitel ausschreiben.
"""

from __future__ import annotations

import re

from .citations import count_sentences, split_sentences

KURZ_MAX_SENTENCES = 3
KURZ_MAX_WORDS = 90  # Vorgabe ≈75 Wörter, etwas Spielraum für Studiennamen und Zahlen

# ---------------------------------------------------------------------------
# Fachglossar
# ---------------------------------------------------------------------------

# Für die Übersetzer (DeepL-Hinweis und Claude-Prompt); dieselben Begriffe setzt normalize_terms durch.
GLOSSARY_EN_DE = [
    ("major amputation", "Majoramputation"),
    ("minor amputation", "Minoramputation"),
    ("peripheral artery disease (PAD)", "periphere arterielle Verschlusskrankheit (pAVK)"),
    ("PAD", "pAVK"),
    ("intermittent claudication", "Claudicatio intermittens"),
    ("supervised exercise therapy", "supervidierte Bewegungstherapie"),
    ("composite endpoint", "kombinierter Endpunkt"),
    ("propensity score matched", "per Propensity-Score-Matching abgeglichen"),
    ("lipoprotein apheresis", "Lipoproteinapherese"),
    ("chronic limb-threatening ischemia (CLTI)", "chronische extremitätenbedrohende Ischämie (CLTI)"),
]


def glossary_lines() -> str:
    return "\n".join(f'- "{en}" -> "{de}"' for en, de in GLOSSARY_EN_DE)


_ENDINGS = r"(?:e|en|er|es|em)"


def _pad_sub(text: str) -> str:
    """Englisches „PAD“ als Abkürzung durch „pAVK“ ersetzen, Studiennamen (VOYAGER PAD, ELECTRO-PAD) bleiben."""
    def repl(m: re.Match) -> str:
        before = text[: m.start()].rstrip()
        prev = re.search(r"([\w-]+)$", before)
        if prev and len(prev.group(1)) >= 3 and prev.group(1).isupper() and before.endswith(prev.group(1)) \
                and m.start() - len(before) <= 1:
            return m.group(0)  # Teil eines Studiennamens wie „VOYAGER PAD“
        return "pAVK"
    return re.sub(r"(?<![\w-])PAD(?![\w]|-[A-ZÄÖÜ0-9]{2})", repl, text)


def normalize_terms(text: str) -> str:
    if not text:
        return text
    t = text
    # Definitionen mit englischer Abkürzung
    t = re.sub(r"\(\s*pAVK\s*,\s*engl\.?\s*PAD\s*=\s*[^)]*\)", "(pAVK)", t)
    t = re.sub(r"\(\s*PAD\s*=\s*Peripheral\s+Arter(?:y|ial)\s+Disease\s*\)", "(pAVK)", t, flags=re.I)
    t = re.sub(r"\(\s*PAD\s*\)", "(pAVK)", t)
    t = _pad_sub(t)
    t = re.sub(r"\(\s*pAVK\s*\)\s*\(\s*pAVK\s*\)", "(pAVK)", t)
    # Major-/Minoramputation
    t = re.sub(r"\b([Gg])ro(?:ß|ss)amputation(en)?\b", lambda m: "Majoramputation" + (m.group(2) or ""), t)
    t = re.sub(r"\bMajor[- ]?[Aa]mputation(en)?\b", lambda m: "Majoramputation" + (m.group(1) or ""), t)
    t = re.sub(rf"\b(?:[Ss]chwer|[Gg]roß|[Gg]rößer){_ENDINGS}?\s+Amputation(en)?\b",
               lambda m: "Majoramputation" + (m.group(1) or ""), t)
    t = re.sub(r"\bMinor[- ]?[Aa]mputation(en)?\b", lambda m: "Minoramputation" + (m.group(1) or ""), t)
    t = re.sub(rf"\b(?:[Kk]lein|[Kk]leiner){_ENDINGS}?\s+Amputation(en)?\b",
               lambda m: "Minoramputation" + (m.group(1) or ""), t)
    # Studienmethodik
    t = t.replace("Kompositendurchmesser", "Kompositendpunkt")
    t = re.sub(r"\b(?:nach|per)\s+Neigungs(?:grad|wert|score)\s+abgeglichen(\w*)",
               lambda m: "per Propensity-Score-Matching abgeglichen" + m.group(1), t)
    t = re.sub(r"\bNeigungs(?:score|wert)(\w*)", lambda m: "Propensity-Score" + m.group(1), t)
    # Bewegungstherapie und Claudicatio
    t = re.sub(rf"\b([Bb])etreut({_ENDINGS})\s+(Bewegungstherapie|Gehtraining|Training|Trainingsprogramm\w*|"
               r"Laufbandtraining|Übungstherapie)",
               lambda m: ("S" if m.group(1) == "B" else "s") + "upervidiert" + m.group(2) + " " + m.group(3), t)
    t = re.sub(rf"\bintermittierend{_ENDINGS}?\s+Claudicatio\b", "Claudicatio intermittens", t)
    # Lipoproteinapherese (nicht Lymphapherese) im Lp(a)-Zusammenhang
    if re.search(r"Lp\(a\)|Lipoprotein", t):
        t = re.sub(r"\bLymphapherese(n)?\b", lambda m: "Lipoproteinapherese" + (m.group(1) or ""), t)
    return t


# ---------------------------------------------------------------------------
# Metasätze und unbelegte Vermutungen
# ---------------------------------------------------------------------------

_META_SENTENCE = [
    re.compile(r"\bkonnte(?:n)?\s+(?:nicht|nirgends)\s+(?:überprüft|verifiziert|bestätigt|geprüft|ermittelt)\s+werden",
               re.I),
    re.compile(r"\bließ(?:en)?\s+sich\s+nicht\s+(?:überprüfen|verifizieren|bestätigen)", re.I),
    re.compile(r"\b(?:im|laut)\s+(?:Abstract|Volltext)\s+(?:nicht|kein\w*)\b", re.I),
    re.compile(r"\b(?:wahrscheinlich|vermutlich)\b[^.]*\baußerhalb\s+der\s+zugelassenen\s+Indikation", re.I),
]
_META_CLAUSE = [
    # „…, wie sie in der deutschen Hausarztpraxis häufig anzutreffen sind, …“
    re.compile(r",\s*wie\s+sie\s+in\s+(?:der\s+)?deutsch\w*\s+[\w-]+\s+(?:häufig|oft|meist)\s+(?:anzutreffen|zu\s+finden)\s+sind"),
    # „… und wurde wahrscheinlich erst später zum primären Endpunkt hinzugefügt“
    re.compile(r"\s+und\s+wurde\s+(?:wahrscheinlich|vermutlich)\s+erst\s+später\s+[^.]*?hinzugefügt"),
]
_LABEL_RE = re.compile(r"^((?:Studie|Ergebnisse|Schlussfolgerungen?|Schlussfolgerung der Autoren|Kommentar|"
                       r"Fazit für die Praxis|Gemeinsames Fazit|Publikation \d+)\s*:\s*)")


def _split_label(line: str) -> tuple[str, str]:
    m = _LABEL_RE.match(line)
    return (m.group(1), line[m.end():]) if m else ("", line)


def drop_meta_sentences(text: str) -> tuple[str, int]:
    if not text:
        return text, 0
    n = 0
    out = []
    for line in text.split("\n"):
        label, body = _split_label(line)
        new = body
        for rx in _META_CLAUSE:
            new, k = rx.subn("", new)
            n += k
        sents = split_sentences(new) if new.strip() else []
        keep = [s for s in sents if not any(rx.search(s) for rx in _META_SENTENCE)]
        n += len(sents) - len(keep)
        if sents and not keep:
            if label:
                continue  # Label ohne Inhalt entfällt
            continue
        if sents and len(keep) != len(sents):
            new = " ".join(keep)
        out.append(label + new if label or new != body else line)
    return "\n".join(out), n


_STATS_RE = re.compile(r"^(?:Aus\s+statistischer\s+Sicht|Statistisch\s+(?:gesehen|betrachtet))\b")


def dedupe_stats_sentences(text: str, per_paragraph: bool = False) -> tuple[str, int]:
    """Nur der erste Satz zur statistischen Qualität bleibt (je Würdigung bzw. bei gemeinsamen Würdigungen
    je Absatz)."""
    if not text:
        return text, 0
    seen = False
    n = 0
    out = []
    for line in text.split("\n"):
        if per_paragraph:
            seen = False
        label, body = _split_label(line)
        sents = split_sentences(body) if body.strip() else []
        keep = []
        for s in sents:
            if _STATS_RE.match(s):
                if seen:
                    n += 1
                    continue
                seen = True
            keep.append(s)
        if sents and len(keep) != len(sents):
            line = label + " ".join(keep)
        out.append(line)
    return "\n".join(out), n


def kurz_too_long(text: str) -> bool:
    body = " ".join(_split_label(l)[1] for l in (text or "").split("\n") if l.strip())
    return count_sentences(body) > KURZ_MAX_SENTENCES or len(body.split()) > KURZ_MAX_WORDS


def clean_de(text: str, group: bool = False) -> tuple[str, dict]:
    """Alle Textregeln für eine deutsche Würdigung; gibt Text und Zähler für das Prüfprotokoll zurück."""
    t = normalize_terms(text)
    t, n_meta = drop_meta_sentences(t)
    t, n_stats = dedupe_stats_sentences(t, per_paragraph=group)
    return t, {"terms": int(normalize_terms(text) != text), "meta": n_meta, "stats": n_stats}


# ---------------------------------------------------------------------------
# Abkürzungen kapitelweit nur einmal ausschreiben (auf Ebene der Absätze, siehe formal.py)
# ---------------------------------------------------------------------------

_PAVK_LONG = re.compile(r"\b[Pp]eriphere[nr]?\s+arterielle[nr]?\s+Verschlusskrankheit(?:\s*\(\s*pAVK\s*\))?")
_DEF_PAREN = re.compile(
    r"\s*\((?P<ab>[A-Za-z][A-Za-z0-9]*(?:-[A-Za-z0-9]+)?)(?:\s*=\s*(?P<long>[A-Za-zÄÖÜäöüß][A-Za-zÄÖÜäöüß' \-/,]{2,90}))?\)")


def _is_abbr(s: str) -> bool:
    return len(s) >= 2 and sum(c.isupper() for c in s) >= 2 and not s.isdigit()


class DefinitionTracker:
    """Merkt sich über die Absätze eines Kapitels hinweg, welche Abkürzungen schon definiert sind."""

    def __init__(self) -> None:
        self.defined: set[str] = set()
        self.pavk_seen = False
        self.removed = 0

    def apply(self, text: str) -> str:
        if not text:
            return text

        t = text

        def paren(m: re.Match) -> str:
            ab = m.group("ab")
            if not _is_abbr(ab):
                return m.group(0)
            if ab in self.defined:
                # nur Definitionen entfernen, die hinter einer Langform stehen (Buchstabe davor)
                before = t[: m.start()]
                if before and (before[-1].isalpha() or before[-1] in "-"):
                    self.removed += 1
                    return ""
                return m.group(0)
            self.defined.add(ab)
            return m.group(0)

        t = _DEF_PAREN.sub(paren, t)

        def pavk(m: re.Match) -> str:
            if not self.pavk_seen:
                self.pavk_seen = True
                self.defined.add("pAVK")
                s = m.group(0)
                return s if s.rstrip().endswith(")") else s + " (pAVK)"
            self.removed += 1
            return "pAVK"

        if not self.pavk_seen and "pAVK" in self.defined and not _PAVK_LONG.search(t):
            self.pavk_seen = True
        t = _PAVK_LONG.sub(pavk, t)
        if not self.pavk_seen and re.search(r"(?<![\w-])pAVK(?![\w])", t):
            self.pavk_seen = True  # Abkürzung ohne Langform benutzt: Langform später nicht erzwingen
        return t
