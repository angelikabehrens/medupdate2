"""Formale Prüfung des fertigen Manuskripts (aus MyLuo übernommen, Grenzwerte jetzt aus den
Hinweisen für Autoren statt fest eingetragen)."""

from __future__ import annotations

import hashlib
import io
import re
from datetime import date

from docx import Document

from .citations import _CITE_RE, consolidate_literature_globally, dedupe_global_references, merge_repeated_citations
from . import abbreviations
from .config import MODEL_FAST
from .docx_tools import AI_NOTICE, KURZ_MARK, add_ai_notice, copy_document_content_into_template


def collapse_kurznachrichten(doc: Document) -> int:
    """Kurznachrichten stehen als Block ohne eigene Titel- und Zitierzeile (Vorbild Decker, 2026-10-15).
    Nach der Literatur-Zusammenführung (die die Titelzeile als Hauptquelle braucht) entfallen beide Zeilen;
    die globale Nummer der Publikation steht im Text (das "(1)" der Kurznachricht wurde umnummeriert) –
    fehlt sie, wird sie an das Ende des ersten Satzes gesetzt. Gibt die Zahl der Kurznachrichten zurück."""
    paragraphs = list(doc.paragraphs)
    n = 0
    for i, p in enumerate(paragraphs):
        if p.style.name != "Heading 2" or not p.text.startswith(KURZ_MARK):
            continue
        n += 1
        remove = [p]
        num = None
        if i + 1 < len(paragraphs):
            cit = paragraphs[i + 1]
            m = re.search(r"\((\d+)(?:,\s*\d+)*\)\s*$", cit.text.strip())
            num = m.group(1) if m else None
            remove.append(cit)
        body = next((q for q in paragraphs[i + 2:i + 6] if q.text.strip()), None)
        if body is not None and num and not re.search(rf"[(\[](?:\d+\s*,\s*)*{num}(?:\s*,\s*\d+)*[)\]]", body.text):
            text = body.text
            m = re.search(r"[.!?](?=\s+[A-ZÄÖÜ„])", text[20:])
            text = (text[: 20 + m.start()] + f" ({num})" + text[20 + m.start():]) if m else \
                re.sub(r"\s*([.!?]?)\s*$", rf" ({num})\1", text, count=1)
            for r in body.runs[1:]:
                r.text = ""
            if body.runs:
                body.runs[0].text = text
            else:
                body.add_run(text)
        for q in remove:
            q._element.getparent().remove(q._element)
    return n


def bold_key_references(doc: Document, bold_refs: list[str]) -> list[int]:
    """Schlüsselstudien (ausführlich gewürdigte Publikationen) im Literaturverzeichnis fett (Vorbild Decker,
    2026-10-15). Vergleich über den Eintragstext VOR der Formatierung nach dem Zitierstil; gibt die Nummern
    zurück, damit die Einträge nach der Formatierung fett gesetzt werden können."""
    wanted = {" ".join(r.split()) for r in bold_refs if r and r.strip()}
    if not wanted:
        return []
    paras = list(doc.paragraphs)
    lit = next((i for i, p in enumerate(paras) if p.style.name == "Heading 1"
                and p.text.strip().lower() in ("literatur", "references")), None)
    if lit is None:
        return []
    from .citations import title_key
    wanted_titles = {k for k in (title_key(w) for w in wanted) if k}
    nums = []
    for p in paras[lit + 1:]:
        m = re.match(r"^(\d+)\.\s+(.*)$", p.text.strip())
        if m and (" ".join(m.group(2).split()) in wanted or (title_key(m.group(2)) or "-") in wanted_titles):
            nums.append(int(m.group(1)))
    return nums


def _apply_bold_refs(doc: Document, nums: list[int]) -> None:
    if not nums:
        return
    paras = list(doc.paragraphs)
    lit = next((i for i, p in enumerate(paras) if p.style.name == "Heading 1"
                and p.text.strip().lower() in ("literatur", "references")), None)
    if lit is None:
        return
    english = paras[lit].text.strip().lower() == "references"
    for p in paras[lit + 1:]:
        m = re.match(r"^(\d+)\.\s+", p.text.strip())
        if m and int(m.group(1)) in nums:
            for r in p.runs:
                r.bold = True
    note = doc.add_paragraph()
    note.add_run("In bold: key studies of this chapter." if english
                 else "Fett gedruckt: Schlüsselstudien dieses Kapitels.").italic = True
    paras[lit]._element.addnext(note._element)


_FORMAL_VERSION = "f1"  # höher setzen, wenn sich die Prüfvorgabe unten ändert


def run_formal_check_ai(full_text: str, llm) -> list[dict]:
    """Lässt Claude die sprach-/regelbasierten Punkte der formalen Prüfung beurteilen
    (Abkürzungen, Arzneimittel-Wirkstoffnamen, 'KI'-Mehrdeutigkeit, Rechtschreibung/
    Grammatik, Bildquellenangaben) – rein bewertend, keine inhaltliche Veränderung."""
    prompt = f"""Du prüfst ein wissenschaftliches Manuskript AUSSCHLIESSLICH formal. Verändere oder \
ergänze KEINE Inhalte – gib ausschließlich einen Prüfbericht ab.

Prüfe folgende vier Punkte und antworte für jeden mit Status ("✅" erfüllt, "⚠️" teilweise erfüllt \
oder unklar, "❌" nicht erfüllt) und einer kurzen, konkreten Begründung mit mindestens einer \
Beispielstelle aus dem Text (oder dem Hinweis, dass keine Auffälligkeit gefunden wurde):

1. Abkürzungen: Sind alle nicht international geläufigen Abkürzungen bei ihrer ersten Nennung \
ausgeschrieben/erklärt?
2. Arzneimittel: Werden Arzneimittel mit dem generischen Wirkstoffnamen (nicht dem Handelsnamen) \
genannt?
3. "KI"-Mehrdeutigkeit: Falls "KI" im Text vorkommt – wird bei der ersten Nennung "künstliche \
Intelligenz (KI)" ausgeschrieben?
4. Bildquellenangaben: Hat jede Abbildungs-/Tabellenunterschrift eine erkennbare Quellenangabe oder \
den Vermerk "Eigene Daten"?

Antworte AUSSCHLIESSLICH mit einem JSON-Objekt in diesem Format, ohne Markdown-Codeblock, ohne \
weiteren Text:
{{"befunde": [{{"punkt": "...", "status": "✅"|"⚠️"|"❌", "begruendung": "..."}}]}}

Manuskript:
{full_text}"""
    schema = {"type": "object", "additionalProperties": False, "required": ["befunde"], "properties": {
        "befunde": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                    "required": ["punkt", "status", "begruendung"], "properties": {
                        "punkt": {"type": "string"}, "status": {"type": "string", "enum": ["✅", "⚠️", "❌"]},
                        "begruendung": {"type": "string"}}}}}}
    return llm.json(prompt, schema, model=MODEL_FAST, max_tokens=6000, effort="medium").get("befunde", [])


def fix_formatting(doc: Document) -> int:
    """Vereinheitlicht die Schriftart aller Textabsätze auf Arial (behebt
    Formatierungsfehler direkt, rein formal, keine inhaltliche Veränderung). Gibt
    die Anzahl der tatsächlich geänderten Textstellen zurück."""
    fixed = 0
    for p in doc.paragraphs:
        for run in p.runs:
            if run.font.name != "Arial":
                run.font.name = "Arial"
                fixed += 1
    return fixed


_TERMINAL_CHARS = ".!?)]“\"»:"


def _numbers_in(text: str) -> list[str]:
    return sorted(re.findall(r"\d+(?:[.,]\d+)?", text))


def _plausible_correction(orig: str, corr: str) -> bool:
    """Schutz vor Textverlust: Eine reine Rechtschreib-/Grammatikkorrektur darf den Text nicht
    nennenswert kürzen oder verlängern, kein Satzende verlieren und keine Zahlen verändern.
    Alles andere gilt als fehlerhafte oder abgebrochene KI-Antwort und wird verworfen."""
    if not corr.strip():
        return False
    if len(corr) < 0.85 * len(orig) or len(corr) > 1.15 * len(orig) + 20:
        return False
    if orig.rstrip()[-1:] in _TERMINAL_CHARS and corr.rstrip()[-1:] not in _TERMINAL_CHARS:
        return False
    if _numbers_in(orig) != _numbers_in(corr):
        return False
    return True


def _fix_spelling_batch(batch_texts: list[str], llm) -> tuple[dict[int, str], set[int]]:
    """Ein einzelner Korrektur-Durchlauf für einen Batch von Textabschnitten. Gibt zurück:
    ({Index im Batch: korrigierter Text}, {Indizes, die NICHT verlässlich zurückkamen}).
    Wurde die Antwort abgeschnitten, gilt die zuletzt gelieferte Zeile als unzuverlässig (sie
    kann mitten im Wort enden) und wird verworfen; die nicht gelieferten Abschnitte werden
    vom Aufrufer erneut verarbeitet."""
    numbered = "\n".join(f"{i + 1}|||{t}" for i, t in enumerate(batch_texts))
    prompt = f"""Korrigiere AUSSCHLIESSLICH Rechtschreib- und Grammatikfehler in den folgenden \
Textabschnitten. Verändere NICHTS anderes: keine Wortwahl, keinen Satzbau (außer zur Fehlerbehebung \
zwingend nötig), keine Zahlen, keine Zitate/Klammerverweise wie "(1)" oder "(2,3)", keine \
Fachbegriffe, keine Abkürzungen. Kürze oder erweitere keinen Abschnitt. Wenn ein Abschnitt bereits \
fehlerfrei ist, gib ihn unverändert und VOLLSTÄNDIG zurück.

Jeder Abschnitt beginnt mit seiner Nummer, gefolgt von "|||". Gib die GLEICHE Anzahl Abschnitte in \
GLEICHER Reihenfolge zurück, im selben Format "Nummer|||Text", jeweils eine Zeile pro Abschnitt. Ein \
Abschnitt darf keine Zeilenumbrüche enthalten. Gib NUR diese Zeilen zurück, keine Erläuterung davor \
oder danach.

{numbered}"""
    try:
        # Bei Abbruch wird der bis dahin gelieferte Teil genutzt (ohne die letzte, evtl. gekappte Zeile)
        result_text, truncated = llm.text_ex(prompt, model=MODEL_FAST, max_tokens=16000, effort="low")
    except Exception:
        return {}, set(range(len(batch_texts)))

    parsed: list[tuple[int, str]] = []
    for line in result_text.split("\n"):
        if "|||" not in line:
            continue
        idx_str, corrected = line.split("|||", 1)
        try:
            parsed.append((int(idx_str.strip()) - 1, corrected))
        except ValueError:
            continue
    if truncated and parsed:
        parsed = parsed[:-1]  # letzte Zeile kann mitten im Wort enden

    corrected_map: dict[int, str] = {}
    for idx, corrected in parsed:
        if 0 <= idx < len(batch_texts) and _plausible_correction(batch_texts[idx], corrected):
            corrected_map[idx] = corrected
    returned = {idx for idx, _ in parsed if 0 <= idx < len(batch_texts)}
    unreturned = set(range(len(batch_texts))) - returned
    return corrected_map, unreturned


# ---------- Merkfunktion für das erneute Erstellen (Sparmaßnahme 2026-11-13) ----------
# Beim erneuten Erstellen des Manuskripts sind die meisten Textstellen unverändert. Ihr Prüfergebnis steht im
# Projekt (proj["build_cache"]) und wird übernommen; an die KI gehen nur neue oder geänderte Textstellen.
SPELL_CACHE_MAX = 6000
_SPELL_VERSION = "s1"  # höher setzen, wenn sich die Korrekturvorgabe ändert
_NUM_PREFIX_RE = re.compile(r"^(\s*)(\d+)(\.\s)")


def _spell_norm(text: str) -> tuple[str, list[str]]:
    """Textstelle ohne ihre laufenden Nummern: Literaturziffern wie „(12)“ und die Nummer am Anfang eines
    Literatureintrags ändern sich, sobald im Manuskript eine Publikation hinzukommt oder wegfällt. Rückgabe:
    (Text mit Platzhaltern, die ersetzten Stellen in ihrer Reihenfolge)."""
    marks: list[str] = []

    def keep(m: re.Match) -> str:
        marks.append(m.group(0))
        return f"\u27e6{len(marks)}\u27e7"

    def keep_prefix(m: re.Match) -> str:
        marks.append(m.group(2))
        return f"{m.group(1)}\u27e6{len(marks)}\u27e7{m.group(3)}"

    norm = _NUM_PREFIX_RE.sub(keep_prefix, text, count=1)
    norm = _CITE_RE.sub(keep, norm)
    return norm, marks


def _spell_restore(norm: str, marks: list[str]) -> str | None:
    """Setzt die aktuellen Nummern wieder ein; None, wenn die Platzhalter nicht genau passen."""
    found = re.findall(r"\u27e6(\d+)\u27e7", norm)
    if found != [str(i) for i in range(1, len(marks) + 1)]:
        return None
    return re.sub(r"\u27e6(\d+)\u27e7", lambda m: marks[int(m.group(1)) - 1], norm)


def _spell_key(norm: str) -> str:
    return hashlib.sha1(f"{_SPELL_VERSION}|{norm}".encode("utf-8")).hexdigest()[:16]


def fix_spelling_and_grammar(doc: Document, llm, cache: dict | None = None) -> int:
    """Korrigiert Rechtschreib- und Grammatikfehler DIREKT im Dokument. Arbeitet auf
    Ebene einzelner Text-Runs (nicht ganzer Absätze), damit bestehende Formatierung
    (z.B. fette Labels) und die Absatzstruktur unangetastet bleiben. Verändert
    NICHTS an Wortwahl, Zahlen, Zitaten/Klammerverweisen oder Fachbegriffen – nur
    tatsächliche Rechtschreib-/Grammatikfehler.

    Schutz vor Textverlust: Es wird in kleinen Portionen gearbeitet; abgebrochene KI-Antworten
    werden erkannt (Token-Limit) und nie übernommen; jede Korrektur wird auf Plausibilität geprüft
    (keine nennenswerte Kürzung, kein verlorenes Satzende, keine geänderten Zahlen); nicht
    gelieferte Abschnitte werden erneut verarbeitet und bleiben im Zweifel UNVERÄNDERT.
    Gibt die Anzahl der tatsächlich geänderten Textstellen zurück.

    cache (optional, {Schlüssel: korrigierte Fassung oder "" für „geprüft, fehlerfrei“}): bereits geprüfte
    Textstellen werden übernommen statt erneut an die KI geschickt (siehe _spell_norm)."""
    if llm is None:
        return 0

    run_refs = []
    texts = []
    for p in doc.paragraphs:
        for run in p.runs:
            if run.text and len(run.text.strip()) > 3:
                run_refs.append(run)
                texts.append(run.text)

    if not texts:
        return 0

    changed = 0
    known: set[int] = set()
    norms = [_spell_norm(t) for t in texts] if cache is not None else []
    if cache is not None:
        for i, (norm, marks) in enumerate(norms):
            key = _spell_key(norm)
            if key not in cache:
                continue
            fixed = cache.pop(key)
            cache[key] = fixed  # zuletzt benutzt: ans Ende (die ältesten fallen bei SPELL_CACHE_MAX zuerst weg)
            if fixed:
                restored = _spell_restore(fixed, marks)
                if restored is None or not _plausible_correction(texts[i], restored):
                    continue  # passt nicht mehr: neu prüfen lassen
                if restored != texts[i]:
                    run_refs[i].text = restored
                    changed += 1
            known.add(i)

    def remember(i: int, corrected: str) -> None:
        """Ergebnis für die nächste Erstellung merken – nur, wenn die Nummern unverändert geblieben sind."""
        if cache is None:
            return
        norm, marks = norms[i]
        if corrected == texts[i]:
            cache[_spell_key(norm)] = ""
        else:
            c_norm, c_marks = _spell_norm(corrected)
            if c_marks != marks:
                return
            cache[_spell_key(norm)] = c_norm
        while len(cache) > SPELL_CACHE_MAX:
            cache.pop(next(iter(cache)))

    max_chars_per_batch = 2500

    def make_batches(indices: list[int]) -> list[list[int]]:
        out: list[list[int]] = []
        cur: list[int] = []
        chars = 0
        for i in indices:
            if cur and chars + len(texts[i]) > max_chars_per_batch:
                out.append(cur)
                cur, chars = [], 0
            cur.append(i)
            chars += len(texts[i])
        if cur:
            out.append(cur)
        return out

    pending = [i for i in range(len(texts)) if i not in known]
    for _round in range(3):  # erste Runde + bis zu zwei Nachbearbeitungen nicht gelieferter Abschnitte
        next_pending: list[int] = []
        for batch_indices in make_batches(pending):
            corrected_map, unreturned = _fix_spelling_batch([texts[i] for i in batch_indices], llm)
            for local_idx, orig_idx in enumerate(batch_indices):
                if local_idx in corrected_map:
                    remember(orig_idx, corrected_map[local_idx])
                if local_idx in corrected_map and corrected_map[local_idx] != texts[orig_idx]:
                    run_refs[orig_idx].text = corrected_map[local_idx]
                    changed += 1
                elif local_idx in unreturned:
                    next_pending.append(orig_idx)
        if not next_pending or len(next_pending) == len(pending):
            break
        pending = next_pending
    return changed


_GUIDELINE_RE = re.compile(r"\b(?:[A-Z]{2,}[\w/-]*[- ])?Leitlinien?\b|\bguidelines?\b", re.I)


def uncited_guidelines(doc: Document) -> list[str]:
    """Sätze, die eine konkrete Leitlinie nennen (ESC-Leitlinie, S3-Leitlinie, Leitlinie 2024), aber im ganzen
    Absatz keinen Literaturverweis haben (Auswertung Espinola-Klein 2026-12-31)."""
    from .citations import split_sentences
    out = []
    for p in doc.paragraphs:
        name = p.style.name if p.style is not None else ""
        txt = p.text.strip()
        if txt.lower() in ("literatur", "references"):
            break
        if name.startswith("Heading"):
            continue
        if not txt or _CITE_RE.search(txt):
            continue
        for sent in split_sentences(txt):
            m = _GUIDELINE_RE.search(sent)
            if m and re.search(r"\b(?:ESC|EAS|AHA|ACC|AWMF|S[123]|ESVS|DGA|NICE|ADA|KDIGO|(?:19|20)\d{2})\b", sent):
                out.append(sent[:110])
                break
    return out


def shorten_repeated_definitions(doc: Document) -> int:
    """Jede Abkürzung nur beim ersten Auftreten im Kapitel ausschreiben (Auswertung Espinola-Klein 2026-12-31):
    Die Würdigungen entstehen einzeln und definieren pAVK, LDL usw. jedes Mal neu. Überschriften, Inhalts-
    verzeichnis und Literaturliste bleiben unverändert. Arbeitet je Textlauf, damit Labels und Formatierungen
    erhalten bleiben."""
    from .textfix import DefinitionTracker
    tr = DefinitionTracker()
    started = False
    for p in doc.paragraphs:
        name = p.style.name if p.style is not None else ""
        txt = p.text.strip()
        if txt.lower() in ("literatur", "references", "abkürzungsverzeichnis", "abbreviations"):
            break
        if name.startswith("Heading"):
            started = True
            continue
        if txt.startswith(("Interessenskonflikte", "Interessenkonflikte", "Conflicts of interest")):
            started = True
            continue
        if not started or name.lower().startswith("toc") or txt.startswith(("Abschnitt:", "Section:")):
            continue
        if len(txt.split()) <= 15 and not re.search(r"[.!?:)]$", txt):
            continue  # überschriftenartige Zeile
        for r in p.runs:
            if r.text:
                new = tr.apply(r.text)
                if new != r.text:
                    r.text = new
    return tr.removed


def run_formal_check(docx_bytes: bytes, llm, template_bytes: bytes | None = None, rules: dict | None = None,
                     format_references=None, bold_refs: list[str] | None = None,
                     cache: dict | None = None, lang: str = "Deutsch",
                     abbr_llm=None) -> tuple[list[dict], bytes]:
    """Führt die formale Prüfung des hochgeladenen (vom Nutzer überarbeiteten)
    Gesamtmanuskripts durch. Führt dabei zunächst alle publikationslokalen
    Literaturlisten zu einer gemeinsamen, fortlaufend nummerierten Liste am
    Dokumentende zusammen (siehe consolidate_literature_globally) und prüft dann
    die konsolidierte Fassung: mechanische Prüfungen (Zählungen, Konsistenz,
    Formatierung) kombiniert mit einer KI-gestützten Sprach-/Regelprüfung. Rechtschreib-,
    Grammatik- und Formatierungsfehler werden dabei DIREKT im Dokument behoben (keine
    inhaltliche Veränderung: Zahlen, Zitate, Fachbegriffe und Kernaussagen bleiben
    unangetastet). Ist eine eigene Manuskriptvorlage (template_bytes) angegeben, wird
    der korrigierte Inhalt anschließend in diese eingefügt – die Vorlage bestimmt dann
    Seitenformat, Ränder und Formatvorlagen; die hauseigene Arial-Vereinheitlichung
    entfällt in diesem Fall, damit die Schriftart der Vorlage nicht überschrieben wird.
    Gibt die Befunde UND die korrigierte Datei als Bytes zurück.

    cache (optional): proj["build_cache"] – merkt sich geprüfte Textstellen ("spell") und das Ergebnis der
    KI-gestützten Prüfung eines unveränderten Manuskripts ("formal") für das erneute Erstellen."""
    rules = rules or {}
    doc = Document(io.BytesIO(docx_bytes))
    consolidate_literature_globally(doc)
    ref_info: dict = {}
    dedupe_global_references(doc, drop_secondary=True, info=ref_info)
    dropped_secondary = list(ref_info.get("dropped", []))
    merge_repeated_citations(doc)
    collapse_kurznachrichten(doc)
    bold_nums = bold_key_references(doc, bold_refs or [])
    info2: dict = {}
    if format_references:
        # Neu in medupdate 2: Literaturverzeichnis nach dem Zitierstil der Hinweise für Autoren
        _paras = list(doc.paragraphs)
        _lit = next((i for i, p in enumerate(_paras) if p.style.name == "Heading 1"
                     and p.text.strip().lower() in ("literatur", "references")), None)
        if _lit is not None:
            _items = []
            for p in _paras[_lit + 1:]:
                m = re.match(r"^(\d+)\.\s+(.*)$", p.text.strip())
                if m:
                    _items.append((p, m.group(1), m.group(2)))
            _new = format_references([t for _, _, t in _items])
            for (p, num, _), new_text in zip(_items, _new):
                for r in p.runs[1:]:
                    r.text = ""
                if p.runs:
                    p.runs[0].text = f"{num}. {new_text}"
                else:
                    p.add_run(f"{num}. {new_text}")
        # Zweiter Durchgang: Dubletten, die erst nach der Formatierung gleich aussehen (Leatherby 8/11)
        if dedupe_global_references(doc, info=info2):
            m2 = info2.get("map", {})
            bold_nums = sorted({m2[n] for n in bold_nums if n in m2})
    n_dupes_late = len(info2.get("map", {})) - len(set(info2.get("map", {}).values()))
    guideline_gaps = uncited_guidelines(doc)
    _apply_bold_refs(doc, bold_nums)
    n_defs_removed = shorten_repeated_definitions(doc) if lang == "Deutsch" else 0
    n_format_fixed = 0 if template_bytes else fix_formatting(doc)
    n_spelling_fixed = fix_spelling_and_grammar(doc, llm, cache.setdefault("spell", {}) if cache is not None else None)

    if template_bytes:
        search_terms = []
        doc_paragraphs_for_terms = list(doc.paragraphs)
        for idx, p in enumerate(doc_paragraphs_for_terms):
            if p.text.strip().lower() == "suchbegriffe":
                for term_p in doc_paragraphs_for_terms[idx + 1:]:
                    term_text = term_p.text.strip()
                    if term_text.startswith("- "):
                        search_terms.append(term_text[2:].strip())
                    elif term_text:
                        break
                break
        corrected_bytes = copy_document_content_into_template(doc, template_bytes, search_terms, ai_lang=lang)
    else:
        # KI-Hinweis unter den Interessenkonflikten – erst nach der Rechtschreibprüfung, damit der
        # vorgegebene Wortlaut unverändert bleibt
        add_ai_notice(doc, lang)
        # Die Überschrift über dem Inhaltsverzeichnis (nur Marke für die Weiterverarbeitung) entfällt
        for p in list(doc.paragraphs)[:60]:
            if p.text.strip() in ("Inhaltsverzeichnis", "Contents", "Inhalt"):
                p._element.getparent().remove(p._element)
                break
        corrected_buffer = io.BytesIO()
        doc.save(corrected_buffer)
        corrected_bytes = corrected_buffer.getvalue()

    # Abkürzungsverzeichnis auf neuer Seite hinter der Literaturliste (Angelika 2026-12-13); erst nach der
    # Rechtschreibprüfung und der Übertragung in die Vorlage, damit es unverändert am Ende steht
    abbr_entries: list = []
    abbr_error = ""
    try:
        abbr_entries = abbreviations.explain(abbreviations.body_text_of(doc), abbr_llm or llm, lang,
                                             cache.setdefault("abbr", {}) if cache is not None else None)
        corrected_bytes = abbreviations.append_abbreviation_list(
            corrected_bytes, abbr_entries, lang, font=None if template_bytes else "Arial")
    except Exception as ex:  # noqa: BLE001 – das Manuskript entsteht auch ohne Verzeichnis
        abbr_error = f"{type(ex).__name__}: {ex}"

    paragraphs = list(doc.paragraphs)
    full_text = "\n".join(p.text for p in paragraphs)

    befunde: list[dict] = []
    if abbr_llm or llm:
        befunde.append({
            "punkt": "Abkürzungsverzeichnis (neue Seite nach der Literatur)",
            "status": "⚠️" if abbr_error or not abbr_entries else "✅",
            "begruendung": (f"Nicht erstellt: {abbr_error}" if abbr_error else
                            f"{len(abbr_entries)} fachbezogene Abkürzungen aufgeführt." if abbr_entries else
                            "Keine fachbezogenen Abkürzungen gefunden."),
        })

    heading2_positions = [i for i, p in enumerate(paragraphs) if p.style.name == "Heading 2"]
    heading_issues: list[str] = []
    for pos in heading2_positions:
        heading_text = paragraphs[pos].text
        citation_line = paragraphs[pos + 1].text if pos + 1 < len(paragraphs) else ""
        if not re.search(r"\(\d+(?:,\s*\d+)*\)\s*$", citation_line.strip()):
            heading_issues.append(heading_text[:60])

    # Konsolidierte, globale Literaturliste am Dokumentende auswerten
    lit_heading_idx = None
    for i, p in enumerate(paragraphs):
        if p.style.name == "Heading 1" and p.text.strip().lower() in ("literatur", "references"):
            lit_heading_idx = i
            break

    global_entries: dict[int, str] = {}
    citation_years: list[int] = []
    if lit_heading_idx is not None:
        for i in range(lit_heading_idx + 1, len(paragraphs)):
            m = re.match(r"^(\d+)\.\s+(.*)$", paragraphs[i].text.strip())
            if m:
                global_entries[int(m.group(1))] = m.group(2)
                year_m = re.search(r"(19|20)\d{2}", paragraphs[i].text)
                if year_m:
                    citation_years.append(int(year_m.group(0)))

    total_lit_entries = len(global_entries)

    # Globale Konsistenz: jede im Text zitierte Nummer hat einen Listeneintrag und
    # umgekehrt (nur im Textteil vor der Literaturliste suchen, damit die Liste
    # selbst nicht versehentlich mitgezählt wird).
    body_text = "\n".join(p.text for p in paragraphs[:lit_heading_idx]) if lit_heading_idx is not None else full_text
    cited_global: set[int] = set()
    for m in _CITE_RE.finditer(body_text):
        for n in m.group(1).split(","):
            cited_global.add(int(n.strip()))

    missing_in_list = sorted(cited_global - set(global_entries.keys()))
    missing_in_text = sorted(set(global_entries.keys()) - cited_global)
    lit_consistency_ok = not missing_in_list and not missing_in_text

    total_images = sum(1 for p in paragraphs if re.match(r"^(Abb\.|Tab\.)\s*\d+:", p.text.strip()))

    max_refs = rules.get("max_references") or 50
    min_fig = rules.get("min_figures") or 0
    max_fig = rules.get("max_figures") or 0
    max_pages = rules.get("max_pages") or 35
    befunde.append({
        "punkt": f"Literaturanzahl (max. {max_refs})",
        "status": "✅" if total_lit_entries <= max_refs else "⚠️",
        "begruendung": f"{total_lit_entries} Literaturstellen in der zusammengeführten Liste.",
    })

    befunde.append({
        "punkt": (f"Abbildungs-/Tabellenanzahl ({min_fig}–{max_fig} laut Hinweisen für Autoren)" if max_fig
                  else "Abbildungs-/Tabellenanzahl"),
        "status": "✅" if (not max_fig or min_fig <= total_images <= max_fig) else "⚠️",
        "begruendung": f"{total_images} Abbildungen/Tabellen insgesamt gezählt.",
    })

    word_count = len(re.sub(r"\s+", " ", full_text).split())
    geschaetzte_seiten = word_count / 410
    befunde.append({
        "punkt": f"Gesamtumfang (max. {max_pages} Seiten inkl. Titelseite; grobe Schätzung, kein tatsächliches Rendern)",
        "status": "✅" if geschaetzte_seiten <= max_pages else "⚠️",
        "begruendung": (
            f"≈{word_count} Wörter, geschätzt ≈{geschaetzte_seiten:.1f} Seiten. Näherungswert – bitte "
            f"im fertigen Dokument gegenprüfen."
        ),
    })

    if citation_years:
        current_year = date.today().year
        alte = [y for y in citation_years if current_year - y > 2]
        befunde.append({
            "punkt": "Aktualität der Literatur (i. d. R. ≤1 Jahr, wichtige Arbeiten ≤2 Jahre)",
            "status": "⚠️" if alte else "✅",
            "begruendung": (
                f"{len(alte)} von {len(citation_years)} erkannten Jahreszahlen liegen mehr als 2 Jahre "
                f"zurück ({sorted(set(alte))})." if alte else
                "Alle erkannten Jahreszahlen der Literaturangaben liegen innerhalb von 2 Jahren."
            ),
        })

    befunde.append({
        "punkt": "Zitierzeilen mit Literaturziffer",
        "status": "✅" if not heading_issues else "⚠️",
        "begruendung": (
            "Alle Publikationen haben eine Zitierzeile mit Klammer-Literaturziffer." if not heading_issues
            else f"Ohne erkennbare Ziffer am Ende der Zitierzeile: {', '.join(heading_issues)}"
        ),
    })

    konsistenz_begruendung = "Jede zitierte Nummer hat einen Listeneintrag und umgekehrt."
    if missing_in_list:
        konsistenz_begruendung = f"Im Text zitiert, aber nicht in der Liste: {missing_in_list}. "
    if missing_in_text:
        konsistenz_begruendung += f"In der Liste, aber nirgends zitiert: {missing_in_text}."
    befunde.append({
        "punkt": "Literaturlisten-Konsistenz (zitiert ↔ gelistet, nach Zusammenführung)",
        "status": "✅" if lit_consistency_ok else "⚠️",
        "begruendung": konsistenz_begruendung,
    })

    ik_idx = None
    for i, p in enumerate(paragraphs):
        if p.text.strip() == "Interessenskonflikte":
            ik_idx = i
            break
    ik_filled = False
    if ik_idx is not None:
        for i in range(ik_idx + 1, min(ik_idx + 6, len(paragraphs))):
            if paragraphs[i].text.strip() and paragraphs[i].text.strip() not in AI_NOTICE.values():
                ik_filled = True
                break
    befunde.append({
        "punkt": "Interessenkonflikte-Feld ausgefüllt",
        "status": "✅" if ik_filled else "⚠️",
        "begruendung": (
            "Text unter „Interessenskonflikte“ gefunden." if ik_filled
            else "Feld scheint noch leer (Platzhalter) zu sein – bitte manuell ausfüllen."
        ),
    })

    fonts_used = {run.font.name for p in paragraphs for run in p.runs if run.font.name}
    if template_bytes:
        schrift_begruendung = "Eigene Manuskriptvorlage verwendet – deren Schriftart bestimmt das Aussehen, keine Arial-Vereinheitlichung angewendet."
        schrift_status = "✅"
    elif n_format_fixed:
        schrift_begruendung = f"Auf Arial vereinheitlicht ({n_format_fixed} Textstelle(n) korrigiert)."
        schrift_status = "✅"
    else:
        schrift_begruendung = "Schriftart war bereits einheitlich (Arial)."
        schrift_status = "✅" if len(fonts_used) <= 1 else "⚠️"
    befunde.append({
        "punkt": "Einheitliche Schriftart",
        "status": schrift_status,
        "begruendung": schrift_begruendung,
    })

    if dropped_secondary or n_dupes_late:
        parts = []
        if dropped_secondary:
            parts.append(f"{len(dropped_secondary)} Sekundärquelle(n) (Nachrichtenportale, Pressemeldungen) samt "
                         "Verweisen entfernt: " + "; ".join(e[:80] for e in dropped_secondary[:8]))
        if n_dupes_late:
            parts.append(f"{n_dupes_late} Dublette(n) nach der Formatierung zusammengelegt")
        befunde.append({"punkt": "Literaturverzeichnis bereinigt", "status": "✅", "begruendung": ". ".join(parts) + "."})
    befunde.append({"punkt": "Leitlinien mit Literaturangabe", "status": "⚠️" if guideline_gaps else "✅",
                    "begruendung": ("Leitlinie genannt, aber ohne Zitat – bitte Quelle ergänzen: "
                                    + " | ".join(guideline_gaps[:8])) if guideline_gaps else
                    "Jede genannte Leitlinie ist zitiert."})
    if n_defs_removed:
        befunde.append({"punkt": "Abkürzungen nur einmal ausgeschrieben", "status": "✅",
                        "begruendung": f"{n_defs_removed} wiederholte Ausschreibung(en) im Kapitel durch die "
                                       "Abkürzung ersetzt (erste Nennung bleibt ausgeschrieben)."})
    befunde.append({
        "punkt": "Rechtschreibung und Grammatik",
        "status": "✅",
        "begruendung": (
            f"{n_spelling_fixed} Textstelle(n) direkt korrigiert." if n_spelling_fixed
            else "Keine Korrekturen notwendig bzw. Korrektur nicht möglich (siehe KI-gestützte Prüfung "
                 "unten für Details)."
        ),
    })

    if llm is not None and full_text.strip():
        try:
            formal_cache = cache.setdefault("formal", {}) if cache is not None else None
            key = hashlib.sha1(f"{_FORMAL_VERSION}|{full_text}".encode("utf-8")).hexdigest()[:16]
            if formal_cache is not None and key in formal_cache:
                ai = formal_cache[key]  # unverändertes Manuskript: Ergebnis der letzten Prüfung
            else:
                ai = run_formal_check_ai(full_text, llm)
                if formal_cache is not None:
                    formal_cache[key] = ai
                    while len(formal_cache) > 4:
                        formal_cache.pop(next(iter(formal_cache)))
            befunde.extend(dict(b) for b in ai)
        except Exception as ex:
            befunde.append({
                "punkt": "KI-gestützte Sprach-/Regelprüfung",
                "status": "⚠️",
                "begruendung": f"Konnte nicht durchgeführt werden: {ex}",
            })

    return befunde, corrected_bytes
