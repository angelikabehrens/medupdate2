"""Abkürzungsverzeichnis am Manuskriptende (Angelika 2026-12-13).

Nach der Literaturliste auf einer neuen Seite: alle im Manuskript verwendeten fachbezogenen
Abkürzungen und Akronyme (auch Studiennamen) mit Erklärung, zweispaltig ohne Tabellenstriche,
alphabetisch sortiert. Allgemeinsprachliche Abkürzungen (z. B., u. a., ca.) und Maßeinheiten
werden nicht aufgeführt.

Kosten: Die Kandidaten werden ohne KI aus dem Text gesucht (Wörter mit mindestens zwei
Großbuchstaben bzw. Großbuchstabe + Ziffer, z. B. pAVK, HbA1c, GLP-1, VOYAGER). Eine einzige
günstige KI-Anfrage (MODEL_FAST) je Manuskript entscheidet, was fachbezogen ist, und erklärt es
(≈0,03–0,06 USD). Ein unverändertes Manuskript wird beim erneuten Erstellen aus dem Zwischenspeicher
bedient (kostenlos)."""

from __future__ import annotations

import hashlib
import io
import re

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm

from .config import MODEL_FAST

TITLE = {"Deutsch": "Abkürzungsverzeichnis", "Englisch": "Abbreviations"}
ABBR_VERSION = 1
MAX_CANDIDATES = 300

_WORD_RE = re.compile(r"[A-Za-zÄÖÜäöüß0-9][A-Za-zÄÖÜäöüß0-9\-/]*")
_ROMAN_RE = re.compile(r"^(?:II|III|IV|VI|VII|VIII|IX|XI|XII)$")  # Phase II/III, Grad IV (nicht LVI, CI)
_LIT_TITLES = ("literatur", "references")


def _upper_count(s: str) -> int:
    return sum(1 for c in s if c.isupper())


def _is_abbr(part: str) -> bool:
    """Abkürzung/Akronym: mindestens zwei Großbuchstaben (pAVK, HbA1c, RCT, VOYAGER) oder ein
    Großbuchstabe mit Ziffer (P2Y12 wird ohnehin erfasst; z. B. „T2D“)."""
    if len(part) < 2 or len(part) > 15 or _ROMAN_RE.match(part):
        return False
    up = _upper_count(part)
    if up >= 2:
        # Ganz großgeschriebene Wörter sind nur dann Akronyme, wenn sie kurz sind oder überwiegend aus
        # Großbuchstaben bestehen; normale Wörter mit zwei Großbuchstaben (z. B. „DiGeorge“) fallen
        # später bei der KI-Prüfung heraus.
        return True
    return up == 1 and part[0].isupper() and any(c.isdigit() for c in part)


def _singular(part: str) -> str:
    """Plural-s von Akronymen entfernen (RCTs → RCT, DOAKs → DOAK)."""
    if len(part) >= 3 and part.endswith("s") and part[-2].isupper() and _upper_count(part) >= 2:
        return part[:-1]
    return part


def candidates(text: str) -> list[str]:
    """Abkürzungs-Kandidaten in Reihenfolge des ersten Auftretens (ohne KI)."""
    seen: dict[str, None] = {}
    for m in _WORD_RE.finditer(text):
        tok = m.group(0).strip("-/")
        parts = [_singular(p) for p in re.split(r"[-/]", tok) if p]
        if not parts:
            continue
        joinable = [_is_abbr(p) or p.isdigit() or re.fullmatch(r"[A-Z]", p) is not None for p in parts]
        if len(parts) > 1 and "-" in tok and all(joinable) and any(_is_abbr(p) for p in parts):
            # NT-proBNP, LDL-C, GLP-1, IL-6, COVID-19 als Ganzes
            seen.setdefault("-".join(parts), None)
            continue
        for k, part in enumerate(parts):
            if not _is_abbr(part):
                continue
            nxt = parts[k + 1] if k + 1 < len(parts) else ""
            if "-" in tok and (nxt.isdigit() or re.fullmatch(r"[A-Z]", nxt or "-")):
                part = f"{part}-{nxt}"
            seen.setdefault(part, None)
    return list(seen)


def _snippets(text: str, abbr: str, n: int = 2, width: int = 70) -> list[str]:
    out = []
    for m in re.finditer(rf"(?<![\wÄÖÜäöüß]){re.escape(abbr)}(?![\wÄÖÜäöüß])", text):
        a, b = max(0, m.start() - width), min(len(text), m.end() + width)
        out.append(" ".join(text[a:b].split()))
        if len(out) >= n:
            break
    return out


def occurs(text: str, abbr: str) -> bool:
    return re.search(rf"(?<![\wÄÖÜäöüß]){re.escape(abbr)}(?![\wÄÖÜäöüß])", text) is not None


def sort_key(abbr: str) -> tuple:
    s = abbr.casefold()
    for a, b in (("ä", "a"), ("ö", "o"), ("ü", "u"), ("ß", "ss")):
        s = s.replace(a, b)
    return (s, abbr)


def explain(body_text: str, llm, lang: str = "Deutsch", cache: dict | None = None) -> list[tuple[str, str]]:
    """Fachbezogene Abkürzungen des Textes mit Erklärung, alphabetisch sortiert."""
    cands = candidates(body_text)[:MAX_CANDIDATES]
    if not cands or llm is None:
        return []
    key = hashlib.sha256(f"{ABBR_VERSION}|{lang}|{'|'.join(sorted(cands))}".encode()).hexdigest()[:20]
    if cache is not None and key in cache:
        entries = cache[key]
    else:
        lines = []
        for c in cands:
            sn = _snippets(body_text, c)
            lines.append(f"- {c}: " + " … ".join(f"„{s}“" for s in sn))
        de = lang == "Deutsch"
        prompt = f"""Erstelle für ein medizinisches Fortbildungsmanuskript ({'deutsch' if de else 'englisch'}) das \
Abkürzungsverzeichnis. Unten stehen Kandidaten, die automatisch im Text gefunden wurden, jeweils mit Textstellen.

Aufnehmen:
- alle fachbezogenen Abkürzungen und Akronyme (Krankheiten, Untersuchungen, Laborwerte, Wirkstoffklassen, \
Verfahren, Statistik wie HR, OR, KI, RCT, Fachgesellschaften und Behörden wie ESC, FDA, EMA, Scores),
- Studien- und Registernamen (z. B. VOYAGER PAD): Gib die offizielle Langform nur an, wenn du sie sicher kennst; \
sonst beschreibe die Studie knapp aus den Textstellen (z. B. „Studie zu Rivaroxaban nach Revaskularisation bei pAVK“). \
Erfinde keine Langform. Mehrteilige Studiennamen (z. B. „VOYAGER PAD“) als EIN Eintrag, genau wie im Text geschrieben.

Nicht aufnehmen:
- allgemeinsprachliche Abkürzungen (z. B., u. a., ca., bzw., ggf., d. h., Abb., Tab., et al.),
- Maßeinheiten und Einheitenzeichen (mg, ml, mmHg, kg/m2, mmol/l, Jahre),
- Eigennamen, die keine Abkürzung sind (Personen, Orte, normale Wörter), Handelsnamen, Zeitschriftentitel,
- Gen- oder Proteinnamen nur dann, wenn sie keine Abkürzung sind.

Erklärung: {'auf Deutsch, in der üblichen deutschen Fachsprache (z. B. „pAVK“ → „periphere arterielle Verschlusskrankheit“, „HR“ → „Hazard Ratio“, „RCT“ → „randomisierte kontrollierte Studie“). Englische Langform nur, wenn im Deutschen üblich.' if de else 'in English, standard medical terminology.'} \
Ohne Punkt am Ende, keine Erläuterungssätze. Hat eine Abkürzung im Text mehrere Bedeutungen (z. B. KI = \
Konfidenzintervall und künstliche Intelligenz), nenne beide, getrennt durch Semikolon. Schreibe die Abkürzung \
genau wie im Text (Groß-/Kleinschreibung).

Kandidaten:
{chr(10).join(lines)}"""
        schema = {"type": "object", "additionalProperties": False, "required": ["eintraege"], "properties": {
            "eintraege": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                          "required": ["abk", "erklaerung"], "properties": {
                              "abk": {"type": "string"}, "erklaerung": {"type": "string"}}}}}}
        res = llm.json(prompt, schema, model=MODEL_FAST, max_tokens=8000, effort="low")
        entries = [[e.get("abk", "").strip(), e.get("erklaerung", "").strip().rstrip(".")]
                   for e in res.get("eintraege", [])]
        if cache is not None:
            cache[key] = entries
    out: dict[str, str] = {}
    for abbr, expl in entries:
        # Schutz vor erfundenen Einträgen: nur, was tatsächlich im Manuskript steht
        if abbr and expl and abbr not in out and occurs(body_text, abbr):
            out[abbr] = expl
    return sorted(clean_entries(out, body_text).items(), key=lambda kv: sort_key(kv[0]))


# Ohne KI-Kosten aussortiert (Auswertung Espinola-Klein 2026-12-31): Länder, Zeitschriften, Empfehlungsgrade
_NEVER = {"EU", "US", "USA", "UK", "JAMA", "NEJM", "BMJ", "JACC", "Lancet", "IIa", "IIb", "I", "II", "III",
          "Ia", "Ib", "IV"}


def _norm_variant(a: str) -> str:
    return a.replace("-", "").replace(" ", "").casefold()


def clean_entries(entries: dict[str, str], body_text: str = "") -> dict[str, str]:
    """Bereinigt das Verzeichnis: keine Länder/Zeitschriften/Empfehlungsgrade, Schreibvarianten nur einmal
    (SGLT-2/SGLT2), und keine Bruchstücke, die nur innerhalb eines längeren Eintrags vorkommen (OUTCOME in
    „VESALIUS-CV OUTCOME“)."""
    out: dict[str, str] = {}
    seen: dict[str, str] = {}
    for abbr, expl in entries.items():
        if abbr in _NEVER:
            continue
        k = _norm_variant(abbr)
        if k in seen:
            continue
        seen[k] = abbr
        out[abbr] = expl
    if body_text:
        for abbr in list(out):
            longer = [o for o in out if o != abbr and len(o) > len(abbr)
                      and re.search(rf"(?<![\w]){re.escape(abbr)}(?![\w])", o)]
            if not longer:
                continue
            rest = body_text
            for o in sorted(longer, key=len, reverse=True):
                rest = rest.replace(o, " ")
            if not occurs(rest, abbr):
                del out[abbr]
    return out


def _no_borders(table) -> None:
    tbl_pr = table._tbl.tblPr
    for old in tbl_pr.findall(qn("w:tblBorders")):
        tbl_pr.remove(old)
    borders = OxmlElement("w:tblBorders")
    for edge in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{edge}")
        el.set(qn("w:val"), "nil")
        borders.append(el)
    tbl_pr.append(borders)
    for old in tbl_pr.findall(qn("w:tblStyle")):
        tbl_pr.remove(old)


def body_text_of(doc: Document) -> str:
    """Text vor der Literaturliste (Literaturliste und Zeitschriftenkürzel bleiben außen vor)."""
    out = []
    for p in doc.paragraphs:
        if p.text.strip().lower() in _LIT_TITLES and (
                p.style.name.startswith("Heading") or "biblio" in p.style.name.lower()):
            break
        out.append(p.text)
    return "\n".join(out)


def append_abbreviation_list(docx_bytes: bytes, entries: list[tuple[str, str]], lang: str = "Deutsch",
                             font: str | None = None) -> bytes:
    """Hängt das Verzeichnis auf einer neuen Seite ans Dokumentende (hinter die Literaturliste).
    Überschrift in derselben Formatvorlage wie „Literatur“; zweispaltig, ohne Rahmenlinien."""
    if not entries:
        return docx_bytes
    doc = Document(io.BytesIO(docx_bytes))
    lit = next((p for p in reversed(doc.paragraphs) if p.text.strip().lower() in _LIT_TITLES), None)
    style = lit.style if lit is not None else "Heading 1"
    head = doc.add_paragraph(TITLE.get(lang, TITLE["Deutsch"]), style=style)
    head.paragraph_format.page_break_before = True
    table = doc.add_table(rows=0, cols=2)
    _no_borders(table)
    table.autofit = False
    widths = (Cm(3.5), Cm(12.5))
    layout = OxmlElement("w:tblLayout")
    layout.set(qn("w:type"), "fixed")
    table._tbl.tblPr.append(layout)
    mar = OxmlElement("w:tblCellMar")  # bündig mit der Überschrift
    for side, val in (("left", "0"), ("right", "113")):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:w"), val)
        el.set(qn("w:type"), "dxa")
        mar.append(el)
    table._tbl.tblPr.append(mar)
    for col, w in zip(table.columns, widths):
        col.width = w
    for abbr, expl in entries:
        row = table.add_row()
        for cell, txt, w in zip(row.cells, (abbr, expl), widths):
            cell.width = w
            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT  # kein Blocksatz in der schmalen Spalte
            p.paragraph_format.space_after = Cm(0.05)
            run = p.add_run(txt)
            if font:
                run.font.name = font
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
