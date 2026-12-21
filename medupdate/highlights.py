"""Highlights-Seite vor dem Inhaltsverzeichnis (Angelika 2026-12-21, Häkchen in Schritt 2).

Seite 1: Kapitelthema mit Nummer, darunter die Überschrift „Highlights <Jahr> –“ / „Was sich in Diagnostik
und Therapie ändert“ (zweizeilig) und 3–5 nummerierte Kernaussagen in je einem Satz. Unter jeder Aussage
die Quelle (Kurzzitat wie in der Zitierzeile) und „weiterlesen auf Seite X“. Das Inhaltsverzeichnis beginnt
auf Seite 2 unter der Überschrift „Inhaltsverzeichnis“ (Interessenkonflikte und KI-Hinweis bleiben darunter).

Inhalt: nur Studien, deren „Fazit für die Praxis“ eine Änderung in Diagnostik oder Therapie nennt; die beste
Studie zuerst, dann absteigend nach Qualität. Eine KI-Anfrage (MODEL_MAIN, ≈0,05–0,10 USD) im deutschen
Durchgang schreibt die Sätze deutsch und englisch; das englische Manuskript übernimmt dieselbe Auswahl.
Ein unverändertes Manuskript wird aus dem Zwischenspeicher bedient (kostenlos).

Seitenzahl: Word-Querverweis (Textmarke an der Studienüberschrift + Feld PAGEREF). Angezeigt wird die mit
LibreOffice ermittelte Seite (falls auf dem Server installiert), sonst eine Schätzung; Word aktualisiert das Feld
beim Drucken oder mit „Alles markieren“ + F9. Keine Feldaktualisierung beim Öffnen: Word setzte dabei alle
Verweise auf Seite 1 (Rückmeldung 2026-12-21)."""

from __future__ import annotations

import hashlib
import io
import re
from datetime import date

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_BREAK
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

from .config import MODEL_MAIN

HL_VERSION = 3  # 2: Stopp-Regel Qualität/Design, 3: negatives erstes Highlight tauscht mit dem zweiten
MIN_ITEMS, MAX_ITEMS = 3, 5
HEADING = {"Deutsch": ("Highlights {year} –", "Was sich in Diagnostik und Therapie ändert"),
           "Englisch": ("Highlights {year} –", "What changes in diagnosis and therapy")}
TOC_TITLE = {"Deutsch": "Inhaltsverzeichnis", "Englisch": "Contents"}
READ_ON = {"Deutsch": "weiterlesen auf Seite", "Englisch": "read more on page"}
_FAZIT = ("fazit für die praxis", "gemeinsames fazit", "conclusion for practice", "joint conclusion")
_LIT_TITLES = ("literatur", "references")
_TITLE_STYLES = ("StandardTitle2", "Heading 2")
CHARS_PER_PAGE = 3250  # Schätzung der Seitenzahl, wenn LibreOffice auf dem Server fehlt
FRONT_LINES_PER_PAGE = 40
BOOKMARK_PREFIX = "_Highlight"


def default_year(template_bytes: bytes | None = None, today: date | None = None) -> int:
    """Jahr der Highlights: aus Kopf-/Fußzeile der Manuskriptvorlage („angio-update 2027 – Handbuch“), sonst
    das kommende Jahr ab September (Handbücher erscheinen im Folgejahr), sonst das laufende."""
    today = today or date.today()
    if template_bytes:
        try:
            doc = Document(io.BytesIO(template_bytes))
            texts = []
            for s in doc.sections:
                for part in (s.header, s.footer, s.first_page_header, s.first_page_footer):
                    texts.extend(p.text for p in part.paragraphs)
            years = [int(y) for y in re.findall(r"(20\d\d)", " ".join(texts).replace(" ", ""))]
            if years:
                return max(years)
        except Exception:  # noqa: BLE001
            pass
    return today.year + 1 if today.month >= 9 else today.year


def norm_title(t: str) -> str:
    return re.sub(r"[^a-z0-9äöüß]+", " ", (t or "").lower()).strip()[:120]


def _is_lit_heading(p) -> bool:
    name = p.style.name if p.style is not None else ""
    return p.text.strip().lower() in _LIT_TITLES and (name.startswith("Heading") or "biblio" in name.lower())


def collect_studies(doc: Document) -> list[dict]:
    """Gewürdigte Publikationen in Manuskriptreihenfolge: Titelabsatz, Zitierzeile, Fazit und ein Auszug
    aus Studie/Ergebnissen. Kurznachrichten haben keine eigene Titelzeile mehr und kein Fazit."""
    paras = list(doc.paragraphs)
    out: list[dict] = []
    cur = None
    for i, p in enumerate(paras):
        if _is_lit_heading(p):
            break
        name = p.style.name if p.style is not None else ""
        if name in _TITLE_STYLES and p.text.strip():
            cur = {"para": p, "title": p.text.strip(), "citation": "", "fazit": "", "excerpt": ""}
            nxt = paras[i + 1] if i + 1 < len(paras) else None
            if nxt is not None and re.search(r"et al\.|\(\d", nxt.text):
                cur["citation"] = nxt.text.strip()
            out.append(cur)
            continue
        if cur is None:
            continue
        low = p.text.strip().lower()
        if low.startswith(_FAZIT) and not cur["fazit"]:
            cur["fazit"] = p.text.strip()
        elif low.startswith(("studie:", "ergebnisse:", "study:", "results:", "übersicht der publikationen",
                             "overview of the publications")) and len(cur["excerpt"]) < 900:
            cur["excerpt"] = (cur["excerpt"] + " " + p.text.strip()).strip()[:900]
    return [s for s in out if s["fazit"]]


def _content_key(studies: list[dict], year: int) -> str:
    raw = "|".join(f"{s['title']}#{s['citation']}#{s['fazit']}#{s.get('quality', '')}" for s in studies)
    return hashlib.sha256(f"{HL_VERSION}|{year}|{raw}".encode()).hexdigest()[:20]


# Stopp-Regel (Angelika 2026-12-21): Highlight nur bei Praxisänderung im Fazit UND Qualitätswert der App
# (Evidenz minus Verzerrungsrisiko, 0–100) von mindestens MIN_QUALITY UND passendem Design: prospektive
# kontrollierte Studie, prospektive Diagnostikstudie oder Metaanalyse; keine Register, retrospektiven
# Analysen, Fallserien, Querschnittsstudien, Leitlinien oder narrativen Übersichten. Höchstens MAX_ITEMS,
# weniger erlaubt; ohne geeignete Studie entfällt die Seite.
MIN_QUALITY = 60
_BAD_DESIGN = ("retrospe", "regist", "fallserie", "case series", "case report", "fallbericht", "querschnitt",
               "cross-sectional", "cross sectional", "leitlinie", "guideline", "konsens", "consensus", "narrativ",
               "post hoc", "post-hoc", "sekundäranalyse", "secondary analysis", "ökonom", "cost-effect", "kosten",
               "nicht eindeutig")
_GOOD_DESIGN = ("meta", "systemat", "random", "rct", "kontrolliert", "controlled", "prospe", "diagnost",
                "phase iii", "phase 3", "trial", "studie mit kontrollgruppe")


def design_ok(design: str) -> bool:
    d = (design or "").lower()
    if not d:
        return True  # unbekannt: die KI prüft das Design anhand von Auszug und Fazit
    if any(b in d for b in _BAD_DESIGN) and not ("meta" in d and "regist" not in d):
        return False
    return any(g in d for g in _GOOD_DESIGN)


def eligible(s: dict) -> bool:
    """Erfüllt die Studie die Stopp-Regel nach Qualitätswert und Design (soweit aus Schritt 1 bekannt)?"""
    info = s.get("quality")
    if not isinstance(info, dict):
        return True
    q = info.get("q")
    if q is not None and q < MIN_QUALITY:
        return False
    return design_ok(info.get("design", ""))


def select(studies: list[dict], llm, allowed: set[int] | None = None) -> list[dict]:
    """KI-Auswahl: [{"nrs": [Studiennummer(n), 1-basiert], "de": Satz, "en": Satz}] in Qualitätsreihenfolge.
    allowed: Nummern der Studien, die die Stopp-Regel erfüllen (nur diese gehen an die KI)."""
    allowed = set(range(1, len(studies) + 1)) if allowed is None else allowed
    blocks = []
    for n, s in enumerate(studies, start=1):
        if n not in allowed:
            continue
        q = s.get("quality")
        label = q.get("label") if isinstance(q, dict) else q
        blocks.append(f"[{n}] {s['title']}\nQuelle: {s['citation']}\n"
                      + (f"Bewertung aus der Literaturauswahl: {label}\n" if label else "")
                      + f"Auszug: {s['excerpt']}\n{s['fazit']}")
    prompt = f"""Du stellst für ein medizinisches Fortbildungskapitel (Handbuch, Jahresupdate) die Seite \
„Highlights – Was sich in Diagnostik und Therapie ändert“ zusammen. Unten stehen alle ausführlich gewürdigten \
Studien des Kapitels mit ihrem „Fazit für die Praxis“.

Aufgabe:
1. Nimm nur Studien, deren Fazit für die Praxis eine Änderung in Diagnostik oder Therapie nennt (auch eine \
Änderung für eine klar umrissene Patientengruppe). Studien mit „keine Änderung der Praxis“ oder nur \
„weitere Studien nötig“ kommen nicht in Frage.
   Zudem nur methodisch solide Arbeiten (geringes oder mäßiges Verzerrungsrisiko; Qualitätswert ab \
{MIN_QUALITY}/100, falls angegeben) mit passendem Design: prospektive kontrollierte Studie, prospektive \
Diagnostikstudie oder Metaanalyse. Register, retrospektive Analysen, Fallserien, Querschnittsstudien, \
Leitlinien und narrative Übersichten kommen nicht in Frage, auch wenn ihr Fazit eine Änderung nennt.
2. Wähle höchstens {MAX_ITEMS} Highlights, je nachdem, was das Kapitel an Neuigkeiten hergibt. Es müssen \
NICHT {MAX_ITEMS} sein: Erfüllen nur 1 oder 2 Studien die Bedingungen, nimm nur diese; keine, wenn keine \
Studie sie erfüllt. \
Betreffen zwei Studien dieselbe Änderung (z. B. zwei randomisierte Studien zum selben Verfahren), fasse sie \
zu EINEM Highlight mit beiden Nummern zusammen (höchstens 2 Nummern).
3. Reihenfolge: die beste Studie zuerst, dann absteigend nach Studienqualität (Design, Größe, Robustheit \
laut Fazit und Bewertung), nicht nach Kapitelreihenfolge.
4. Je Highlight genau EIN Satz, kurz und prägnant (höchstens etwa 30 Wörter): die Key-Aussage, was sich für \
wen in Diagnostik oder Therapie ändert, mit der Einschränkung aus dem Fazit, falls wesentlich. Studienname \
nennen, wenn vorhanden. Keine Literaturziffern, keine Autorennamen, höchstens eine Zahl, keine Statistik, \
kein Gendern, keine Ausrufezeichen. Nichts behaupten, was nicht im Fazit oder Auszug steht.
5. Schreibe jeden Satz auf Deutsch (de, deutsche Fachsprache) und auf Englisch (en, gleiche Aussage).
6. "negativ": true, wenn die Kernbotschaft negativ ist (kein Nutzen, nicht mehr einsetzen, nicht überlegen, \
Verzicht auf ein Verfahren); false, wenn sie etwas Neues empfiehlt oder einen Nutzen zeigt.

Studien:
{chr(10).join(blocks)}"""
    schema = {"type": "object", "additionalProperties": False, "required": ["highlights"], "properties": {
        "highlights": {"type": "array", "items": {"type": "object", "additionalProperties": False,
                       "required": ["nrs", "de", "en", "negativ"], "properties": {
                           "nrs": {"type": "array", "items": {"type": "integer"}},
                           "negativ": {"type": "boolean"},
                           "de": {"type": "string"}, "en": {"type": "string"}}}}}}
    res = llm.json(prompt, schema, model=MODEL_MAIN, max_tokens=4000, effort="medium")
    out = []
    used: set[int] = set()
    for h in res.get("highlights", []):
        nrs = [n for n in dict.fromkeys(h.get("nrs") or []) if n in allowed and n not in used][:2]
        if not nrs or not (h.get("de") or "").strip():
            continue
        used.update(nrs)
        out.append({"nrs": nrs, "de": h["de"].strip(), "en": (h.get("en") or h["de"]).strip(),
                    "negativ": bool(h.get("negativ"))})
        if len(out) >= MAX_ITEMS:
            break
    return lead_positive(out)


def lead_positive(items: list[dict]) -> list[dict]:
    """Reihenfolge nach Qualität; ist das erste Highlight eine negative Botschaft, tauschen 1 und 2 („wir wollen
    die Leser locken“, Angelika 2026-12-21) – nur wenn das zweite positiv ist."""
    if len(items) >= 2 and items[0].get("negativ") and not items[1].get("negativ"):
        items = [items[1], items[0], *items[2:]]
    return items


def _bookmark(p, name: str, bid: int) -> None:
    bs = OxmlElement("w:bookmarkStart")
    bs.set(qn("w:id"), str(bid))
    bs.set(qn("w:name"), name)
    be = OxmlElement("w:bookmarkEnd")
    be.set(qn("w:id"), str(bid))
    ppr = p._p.pPr
    if ppr is not None:
        ppr.addnext(bs)
    else:
        p._p.insert(0, bs)
    p._p.append(be)


def _field(p, instr: str, cached: str, italic: bool = True) -> None:
    def run():
        r = OxmlElement("w:r")
        if italic:
            rpr = OxmlElement("w:rPr")
            rpr.append(OxmlElement("w:i"))
            r.append(rpr)
        p._p.append(r)
        return r
    for kind, payload in (("begin", None), (None, instr), ("separate", None), (None, cached), ("end", None)):
        r = run()
        if kind:
            fc = OxmlElement("w:fldChar")
            fc.set(qn("w:fldCharType"), kind)
            r.append(fc)
        elif payload == instr:
            it = OxmlElement("w:instrText")
            it.set(qn("xml:space"), "preserve")
            it.text = f" {instr} "
            r.append(it)
        else:
            t = OxmlElement("w:t")
            t.text = payload
            r.append(t)


def _estimated_pages(doc: Document, targets: list) -> dict:
    """Seitenzahl je Titelabsatz ohne Word: Seite 1 Highlights, dann die Titelseite mit Inhaltsverzeichnis und
    Interessenkonflikten (bei langem Verzeichnis eine Seite mehr), danach etwa CHARS_PER_PAGE Zeichen je Seite
    (abgeglichen an zwei Handbuchmanuskripten, Abweichung höchstens etwa eine Seite). Harte Seitenumbrüche
    zählen."""
    want = {id(p._p): None for p in targets}
    page, chars, breaks, front_lines = 1, 0, 0, 0
    for p in doc.paragraphs:
        if any(br.get(qn("w:type")) == "page" for br in p._p.iter(qn("w:br"))) or p.paragraph_format.page_break_before:
            breaks += 1
            if breaks == 2 and front_lines > FRONT_LINES_PER_PAGE:
                page += 1  # Inhaltsverzeichnis und Interessenkonflikte passen nicht auf eine Seite
            page, chars = page + 1, 0
            continue
        if breaks == 1:
            front_lines += max(1, -(-len(p.text) // 70))
        if id(p._p) in want and want[id(p._p)] is None:
            want[id(p._p)] = page + int(chars / CHARS_PER_PAGE + 0.25)
        chars += len(p.text)
    return want


def exact_pages(docx_bytes: bytes, names: list[str]) -> dict:
    """Genaue Seitenzahlen der Textmarken über LibreOffice (falls auf dem Server installiert): PDF erzeugen und
    die Seite der jeweiligen Studienüberschrift suchen. Ohne LibreOffice: leeres Ergebnis."""
    import shutil
    import subprocess
    import tempfile
    from pathlib import Path
    exe = shutil.which("soffice") or shutil.which("libreoffice")
    if not exe or not names:
        return {}
    try:
        import fitz  # pymupdf
        doc = Document(io.BytesIO(docx_bytes))
        heads = {}
        for p in doc.paragraphs:
            for b in p._p.iter(qn("w:bookmarkStart")):
                if b.get(qn("w:name")) in names:
                    heads[b.get(qn("w:name"))] = " ".join(p.text.split())[:50]
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "m.docx"
            src.write_bytes(docx_bytes)
            subprocess.run([exe, "--headless", "--convert-to", "pdf", "--outdir", tmp, str(src)],
                           capture_output=True, timeout=180, check=False)
            pdf = fitz.open(str(Path(tmp) / "m.pdf"))
            texts = [" ".join(pg.get_text().split()) for pg in pdf]
        out = {}
        for name, head in heads.items():
            hits = [i + 1 for i, t in enumerate(texts) if head and head in t]
            if len(hits) >= 1:
                out[name] = hits[0] if hits[0] > 1 else (hits[1] if len(hits) > 1 else hits[0])
        return out
    except Exception:  # noqa: BLE001 – dann bleibt die Schätzung
        return {}


def _set_field_results(doc: Document, values: dict) -> None:
    """Angezeigten Wert der PAGEREF-Felder setzen ({Textmarke: Seite})."""
    for p in doc.paragraphs[:80]:
        name, state = None, None
        for r in p._p.iter(qn("w:r")):
            it = r.find(qn("w:instrText"))
            if it is not None and "PAGEREF" in (it.text or ""):
                name = it.text.split()[1]
            fc = r.find(qn("w:fldChar"))
            if fc is not None:
                state = fc.get(qn("w:fldCharType"))
                continue
            t = r.find(qn("w:t"))
            if state == "separate" and name in values and t is not None:
                t.text = str(values[name])


def _chapter_title_para(doc: Document):
    paras = list(doc.paragraphs)
    main = next((p for p in paras[:20] if p.style is not None and p.style.name == "MainTitle1"), None)
    if main is not None:
        return main
    return next((p for p in paras[:10] if p.text.strip()), None)


def _chapter_number(doc: Document) -> str:
    for p in list(doc.paragraphs)[:80]:
        m = re.match(r"^(\d+)\.\d+(?:\.\d+)*\t", p.text.strip())
        if m:
            return m.group(1)
    return ""


def _new_par_after(ref, doc: Document, style: str | None = None):
    from docx.text.paragraph import Paragraph
    p = Paragraph(OxmlElement("w:p"), ref._parent)
    ref._p.addnext(p._p)
    if style:
        p.style = doc.styles[style]
    return p


def add_highlights_page(docx_bytes: bytes, items: list[dict], studies_key: list[str], lang: str = "Deutsch",
                        year: int | None = None, font: str | None = None) -> bytes:
    """Setzt die Highlights-Seite vor das Inhaltsverzeichnis. items: Ergebnis von select (Nummern beziehen sich
    auf collect_studies desselben Dokuments, studies_key = deren Titel zur Kontrolle)."""
    if not items:
        return docx_bytes
    doc = Document(io.BytesIO(docx_bytes))
    studies = collect_studies(doc)
    if len(studies) != len(studies_key):
        return docx_bytes  # Manuskript passt nicht zur Auswahl
    title_p = _chapter_title_para(doc)
    if title_p is None:
        return docx_bytes
    styles = {s.name for s in doc.styles}
    year = year or default_year()
    de = lang != "Englisch"

    # Kapitelthema mit Nummer (ohne Vorlage steht die Nummer nur im Inhaltsverzeichnis)
    num = _chapter_number(doc)
    if num and not re.match(r"^\d", title_p.text.strip()):
        first = title_p.runs[0] if title_p.runs else title_p.add_run("")
        first.text = f"{num}\t" + first.text if title_p.style.name == "MainTitle1" else f"{num} " + first.text

    # Textmarken an den Studienüberschriften
    bm_names = []
    for k, it in enumerate(items, start=1):
        target = studies[it["nrs"][0] - 1]["para"]
        name = f"{BOOKMARK_PREFIX}{k}"
        _bookmark(target, name, 9000 + k)
        bm_names.append((name, target))

    cur = title_p
    nxt = title_p._p.getnext()
    if nxt is not None and nxt.tag == qn("w:p") and not "".join(nxt.itertext()).strip():
        from docx.text.paragraph import Paragraph
        cur = Paragraph(nxt, title_p._parent)  # Leerzeile unter dem Kapiteltitel bleibt
    h = _new_par_after(cur, doc, "StandardTitle1" if "StandardTitle1" in styles else None)
    h.paragraph_format.left_indent = Pt(0)
    h.paragraph_format.first_line_indent = Pt(0)
    h.paragraph_format.space_before = Pt(26)
    h.paragraph_format.space_after = Pt(14)
    l1, l2 = HEADING["Deutsch" if de else "Englisch"]
    r = h.add_run(l1.format(year=year))
    r.add_break()
    h.add_run(l2)
    if "StandardTitle1" not in styles:
        for run in h.runs:
            run.bold = True
            run.font.size = Pt(13)
            if font:
                run.font.name = font
    cur = h
    entries = []
    for k, it in enumerate(items, start=1):
        p = _new_par_after(cur, doc)
        pf = p.paragraph_format
        pf.space_before, pf.space_after = Pt(10), Pt(2)
        pf.left_indent, pf.first_line_indent = Pt(18), Pt(-18)
        pf.alignment = WD_ALIGN_PARAGRAPH.LEFT
        p.add_run(f"{k}\t").bold = True
        p.add_run(it["de"] if de else it["en"])
        q = _new_par_after(p, doc)
        q.paragraph_format.left_indent = Pt(18)
        q.paragraph_format.space_after = Pt(4)
        q.paragraph_format.alignment = WD_ALIGN_PARAGRAPH.LEFT
        cites = "; ".join(studies[n - 1]["citation"] or studies[n - 1]["title"] for n in it["nrs"])
        q.add_run(f"{cites} – {READ_ON['Deutsch' if de else 'Englisch']} ").italic = True
        entries.append(q)
        cur = q
    br = _new_par_after(cur, doc)
    br.add_run().add_break(WD_BREAK.PAGE)
    th = _new_par_after(br, doc, "StandardTitle1" if "StandardTitle1" in styles else None)
    tr = th.add_run(TOC_TITLE["Deutsch" if de else "Englisch"])
    _new_par_after(th, doc)  # eine Leerzeile unter der Überschrift (Wunsch der Autorin, 2026-12-21)
    if "StandardTitle1" not in styles:
        tr.bold = True
        tr.font.size = Pt(13)
    est = _estimated_pages(doc, [t for _, t in bm_names])
    for q, (name, target) in zip(entries, bm_names):
        _field(q, f"PAGEREF {name} \\h", str(est.get(id(target._p)) or "?"))
    if font:
        for p in [h, th, *entries]:
            for run in p.runs:
                run.font.name = font
    buf = io.BytesIO()
    doc.save(buf)
    exact = exact_pages(buf.getvalue(), [n for n, _ in bm_names])
    if exact:
        _set_field_results(doc, exact)
        buf = io.BytesIO()
        doc.save(buf)
    return buf.getvalue()


def build(docx_bytes: bytes, llm, lang: str, year: int, quality: dict | None = None, cache: dict | None = None,
          shared: dict | None = None, font: str | None = None) -> tuple[bytes, int]:
    """Wählt die Highlights (deutscher Durchgang; der englische übernimmt sie über shared) und setzt die Seite.
    quality: {norm_title(Titel): {"q": 85.0, "design": "RCT", "label": "Qualität 85/100 · RCT"}} aus der
    Literaturauswahl. Rückgabe: (Datei, Anzahl)."""
    doc = Document(io.BytesIO(docx_bytes))
    studies = collect_studies(doc)
    if not studies:
        return docx_bytes, 0
    for s in studies:
        s["quality"] = (quality or {}).get(norm_title(s["title"]), "")
    items = None
    if lang == "Englisch" and shared is not None and shared.get("n") == len(studies):
        items = shared.get("items")
    if items is None:
        if llm is None:
            return docx_bytes, 0
        key = _content_key(studies, year)
        if cache is not None and key in cache:
            items = cache[key]
        else:
            allowed = {n for n, s in enumerate(studies, start=1) if eligible(s)}
            items = select(studies, llm, allowed) if allowed else []
            if cache is not None:
                cache[key] = items
        if shared is not None:
            shared.update(n=len(studies), items=items)
    return add_highlights_page(docx_bytes, items, [s["title"] for s in studies], lang, year, font), len(items)
