"""Neue Prompts für die automatisierten Schritte von medupdate 2 (in MyLuo gab es diese
Schritte nur als manuelle Eingaben)."""


def toc_prompt(toc_text: str) -> str:
    return f"""Du erhältst das Inhaltsverzeichnis eines Kapitels (oder mehrerer Kapitel) eines medizinischen \
Fortbildungshandbuchs. Zerlege es in die einzelnen Themen, zu denen jeweils aktuelle Publikationen \
recherchiert und kritisch gewürdigt werden sollen.

Regeln:
- Übernimm Kapitelnummer und Kapiteltitel, falls vorhanden.
- Jedes inhaltliche Unterthema wird ein Eintrag in "topics". Reine Strukturzeilen (z.B. "Einleitung", \
"Literatur", "Interessenkonflikte", Seitenzahlen) sind keine Themen.
- "title": der Thementitel wie im Inhaltsverzeichnis (ohne Nummer).
- "number": die Gliederungsnummer, falls vorhanden, sonst leer.
- "section_number" und "section_title": der Hauptabschnitt (oberste inhaltliche Gliederungsebene \
unterhalb des Kapitels, z.B. "1." / "2." oder "8.1" / "8.2"), zu dem das Thema gehört. Hat das \
Inhaltsverzeichnis keine Unterthemen, ist jedes Thema sein eigener Hauptabschnitt.
- "subsection_number" und "subsection_title": nur wenn das Inhaltsverzeichnis zwischen Hauptabschnitt \
und Thema eine weitere Gliederungsebene hat (z.B. Hauptabschnitt "8.2", Unterabschnitt "8.2.7", \
Thema "8.2.7.1"): der Unterabschnitt, zu dem das Thema gehört. Sonst beide leer.
- "english_search_focus": eine präzise englische Fachbeschreibung des Themas (5–15 Wörter), \
geeignet als Ausgangspunkt für eine PubMed-Recherche.
- Erfinde keine Themen, die nicht im Inhaltsverzeichnis stehen.

Inhaltsverzeichnis:
{toc_text}"""


def author_rules_prompt(guide_text: str) -> str:
    return f"""Du erhältst die "Hinweise für Autoren" eines medizinischen Fortbildungshandbuchs. Extrahiere \
daraus alle Vorgaben, die für das automatische Erstellen eines Manuskripts relevant sind.

Regeln:
- Übernimm nur, was tatsächlich in den Hinweisen steht. Fehlt eine Angabe, gib 0 (für Zahlen) bzw. \
einen leeren Text zurück – erfinde keine Vorgaben.
- "citation_style": Beschreibung des geforderten Zitierstils für das Literaturverzeichnis \
(Autorenzahl, "et al."-Regel, Reihenfolge der Elemente, Satzzeichen, Kursivsetzung, DOI/PMID).
- "citation_examples": wörtlich übernommene Beispiel-Literaturangaben aus den Hinweisen (falls vorhanden).
- "intext_citation_style": wie im Fließtext zitiert wird (z.B. "Ziffern in runden Klammern").
- "recency_months": wie alt die besprochenen Publikationen höchstens sein sollen, in Monaten \
(z.B. "nicht älter als ein Jahr" = 12).
- "max_references", "max_pages", "min_figures", "max_figures": Zahlen laut Hinweisen.
- "pubs_per_topic": Anzahl der zu besprechenden Publikationen pro Thema, falls angegeben.
- "length_rules": Vorgaben zur Länge einzelner Publikationsbesprechungen.
- "structure_rules": Vorgaben zu Aufbau und Abschnitten (z.B. Abstract, Kommentar, Fazit, State of the Art).
- "language_rules": sprachliche Vorgaben (z.B. Wirkstoffnamen, Abkürzungen, Gendern, Rechtschreibung).
- "figure_rules": Vorgaben zu Abbildungen/Tabellen und deren Quellenangaben.
- "other_rules": alle weiteren relevanten Vorgaben als kurze Stichpunkte.

Hinweise für Autoren:
{guide_text}"""


def chapter_frame_prompt(chapter: str, topics_block: str) -> str:
    return f"""Du bist Informationsspezialist für medizinische Literaturrecherche (PubMed/MEDLINE). Für ein \
ärztliches Fortbildungshandbuch wird zu jedem Thema des folgenden Inhaltsverzeichnisses eine PubMed-Suche \
durchgeführt. Bevor die einzelnen Suchen geplant werden, analysierst du das Kapitel als Ganzes.

Kapitel: {chapter or "(nicht angegeben)"}
Themen (ID: Nummer Gliederungspfad):
{topics_block}

Aufgaben:
1. "chapter_en": Kapiteltitel auf Englisch.
2. "structure": Wonach ist das Kapitel gegliedert?
   - "methode": Alle Themen behandeln dieselbe Methode/dasselbe Verfahren (z.B. „Endoskopie oberer \
Gastrointestinaltrakt“: jede Suche braucht den Aspekt Endoskopie).
   - "krankheit": Alle Themen behandeln dieselbe Erkrankung/dasselbe Organ, aber unterschiedliche Aspekte \
(z.B. „Abdominelle Aortenerkrankungen“: Screening, Medikamente, Chirurgie, Nachsorge). Dann darf ein \
Verfahrensbegriff wie „surgery“ NICHT pauschal in jede Suche, sonst gehen Screening-, Medikamenten- und \
Nachsorgestudien verloren.
   - "gemischt": weder noch eindeutig.
   "structure_note": ein deutscher Satz zur Begründung.
3. "anchor_query": der gemeinsame Kernbegriff des Kapitels als PubMed-Suchstring, der mit AND an jede \
Themensuche gehängt werden kann: bei "methode" die Methode, bei "krankheit" die Erkrankung/das Organ, bei \
"gemischt" der breiteste gemeinsame Nenner. Immer MeSH ([Mesh]) UND Freitext ([tiab]) mit Synonymen und \
Abkürzungen ODER-verknüpft, weil die neuesten Arbeiten oft noch nicht verschlagwortet sind. Nur MeSH-Begriffe, \
die es tatsächlich gibt. Keine Datums- oder Sprachfilter.
4. "journals": 6–10 führende Fachzeitschriften des Gebiets als PubMed-Journal-Abkürzung (z.B. \
"J Vasc Surg", "Eur J Vasc Endovasc Surg", "Gastrointest Endosc"). Die großen allgemeinen Journale (NEJM, \
Lancet, JAMA, BMJ) ergänzt die App selbst.
5. Für JEDES Thema ein Eintrag in "topics" mit seiner ID:
   - "title_en": englischer Titel, aus dem Gliederungspfad verständlich (z.B. „Compliance“ unter \
„Nachsorge“ → "patient adherence to surveillance after EVAR").
   - "searchable": false, wenn die Überschrift kein recherchierbares Thema ist (z.B. „Kuriosa“, \
„Diverses“, „Verschiedenes“, „Hot Topics“, „State of the Art“, „Zusammenfassung“). Solche Themen werden über \
eine kapitelweite Suche abgedeckt. Sonst true.
   - "aspect_query": nur wenn das Thema einen bestimmten Verfahrens- oder Therapieaspekt hat, der nicht \
schon im Anker steckt (z.B. bei einem Krankheitskapitel das Thema „Offene Reparatur“ → Chirurgie-Begriffe, \
„EVAR-Planung“ → EVAR-Begriffe): ein kurzer PubMed-Teilstring mit Synonymen; sonst leer.
   - "note": optional ein kurzer deutscher Hinweis (z.B. warum nicht suchbar)."""


def section_query_prompt(chapter: str, anchor: str, sections_block: str) -> str:
    return f"""Du bist Informationsspezialist für medizinische Literaturrecherche (PubMed/MEDLINE). Für ein \
ärztliches Fortbildungshandbuch wird zu jedem Thema des Inhaltsverzeichnisses eine eigene PubMed-Suche \
durchgeführt. Zusätzlich soll je Hauptabschnitt eine breite Suche wichtige neue Arbeiten finden, die zu \
keinem der aufgeführten Themen passen (z.B. ein neues Medikament oder eine neue Fragestellung im Fachgebiet). \
Die App hängt an diese Suche selbst Filter für hohe Evidenz bzw. führende Journale an.

Kapitel: {chapter or "(nicht angegeben)"}
Kapitel-Anker (PubMed): {anchor or "(keiner)"}
Hauptabschnitte mit ihren Themen:
{sections_block}

Für JEDEN Hauptabschnitt ein Eintrag in "sections" mit seiner Nummer ("number" genau wie angegeben):
- "title_en": englischer Titel des Hauptabschnitts.
- "query": PubMed-Suchstring für das GESAMTE Fachgebiet des Hauptabschnitts, nicht nur für die aufgeführten \
Themen: die Erkrankung, das Organ oder das Verfahren, um das es im Abschnitt geht, mit MeSH ([Mesh]) UND \
Freitext ([tiab]), Synonyme und Abkürzungen ODER-verknüpft (die neuesten Arbeiten sind oft noch nicht \
verschlagwortet). Nur MeSH-Begriffe, die es tatsächlich gibt. Keine Datums-, Sprach- oder Studientypfilter. \
Ist der Abschnitt mit dem Kapitel-Anker gleichbedeutend, nimm den Anker. Ist der Abschnitt kein \
recherchierbares Fachgebiet (z.B. „Kuriosa“, „Diverses“, „Hot Topics“), gib einen leeren String zurück."""


def _parts_task(parts: list[str], anchor: str) -> str:
    teile = "; ".join(f"„{x}“" for x in parts)
    return f"""Die Überschrift setzt sich aus mehreren Teilen zusammen: {teile}. Formuliere zusätzlich unter \
"teilsuchen" je Teil GENAU eine präzise PubMed-Suche (Feld "teil": der Teil wörtlich wie oben, Feld "query": \
die Suche). Jede Teilsuche verbindet {"den Kapitel-Anker" if anchor else "die Kapitelerkrankung"} mit AND mit \
dem Konzept genau dieses Teils, gelesen im Zusammenhang der ganzen Überschrift und des Gliederungspfads (z. B. \
„Chirurgie“ unter „Rektumkarzinom“: total mesorectal excision, robotic, laparoscopic, transanal, local excision \
usw.). MeSH UND Freitext ([tiab]) mit Synonymen, englisch, keine Datums-, Sprach- oder Studientypfilter. Ziel: \
Wichtige Studien zu einem Teil dürfen nicht fehlen, nur weil die übrigen Suchen vor allem die anderen Teile \
abdecken."""


def part_queries_prompt(topic: str, path: str, chapter: str, parts: list[str], anchor: str, precise: str) -> str:
    return f"""Du bist Informationsspezialist für medizinische Literaturrecherche (PubMed/MEDLINE) und \
ergänzt den Suchplan für ein ärztliches Fortbildungshandbuch.

Kapitel: {chapter or "(nicht angegeben)"}
Thema: {topic}
Gliederungspfad im Kapitel: {path or topic}
Kapitel-Anker (PubMed): {anchor or "(keiner)"}
Bisherige präzise Suche: {precise or "(keine)"}

{_parts_task(parts, anchor)}"""


def search_plan_prompt(topic: str, focus: str, chapter: str, von: str, bis: str, path: str = "",
                       title_en: str = "", anchor: str = "", aspect: str = "", structure: str = "",
                       parts: list[str] | None = None) -> str:
    frame = ""
    if anchor:
        frame = f"""
Gliederungspfad im Kapitel: {path or topic}
Englischer Thementitel: {title_en or focus}
Gliederung des Kapitels: {structure or "unbekannt"}
Kapitel-Anker (PubMed): {anchor}
Thema-Aspekt (PubMed, optional): {aspect or "(keiner)"}

Verknüpfe in "praezise" und "hohe_evidenz" den Anker mit AND mit dem thementypischen Konzept (und, falls \
angegeben, dem Aspekt). Der Anker darf nur weggelassen werden, wenn das Thema ihn schon eindeutig enthält. \
Lies das Thema IMMER im Zusammenhang des Gliederungspfads: Eine knappe Überschrift wie „Compliance“ unter \
„Nachsorge“ meint die Nachsorge der Kapitelerkrankung.
"""
    return f"""Du bist Informationsspezialist für medizinische Literaturrecherche (PubMed/MEDLINE) und \
bereitest die Literaturauswahl für ein ärztliches Fortbildungshandbuch vor. Gesucht werden NEUE, \
klinisch relevante Originalarbeiten und hochwertige Übersichtsarbeiten, die seit {von} erschienen sind.

Kapitel: {chapter or "(nicht angegeben)"}
Thema: {topic}
Fachlicher Suchfokus (englisch): {focus}
{frame}
Aufgabe:
1. Leite eine PICO-Struktur (Population, Intervention/Exposition, Vergleich, Endpunkte) für das Thema ab. \
Ist das Thema breit (z.B. eine ganze Erkrankung), beschreibe die klinisch wichtigsten Fragestellungen.
2. Formuliere genau drei PubMed-Suchstrategien, die sich ergänzen:
   - "praezise": eng auf das Thema, MeSH-Terms ([Mesh]) UND Freitext ([tiab]) mit Synonymen kombiniert.
   - "breit": sensitiver, mehr Synonyme und verwandte Begriffe, damit wichtige Arbeiten nicht fehlen.
   - "hohe_evidenz": wie "praezise", aber eingeschränkt auf randomisierte Studien, Metaanalysen und \
systematische Reviews (z.B. randomized controlled trial[pt] OR meta-analysis[pt] OR systematic[sb]).
3. Schreibe ALLE Suchbegriffe auf ENGLISCH (PubMed indexiert englisch): deutsche Themenbegriffe \
übersetzen (z.B. "Fundusvarizen" → "gastric varices" / "fundic varices", MeSH "Esophageal and Gastric \
Varices"[Mesh]). Verwende nur MeSH-Begriffe, die es tatsächlich gibt; im Zweifel Freitext [tiab].
   Verwende korrekte PubMed-Syntax: Feld-Tags, OR innerhalb eines Konzepts, AND zwischen Konzepten, \
Klammern. KEINE Datumsangaben und KEINE Sprachfilter in die Suchstrings schreiben – das ergänzt die App.
4. Nenne Ausschlusskriterien (z.B. Tierstudien, pädiatrische Population, wenn nicht gemeint).
{("5. " + _parts_task(parts, anchor)) if parts else ""}

Hinweise: Die neuesten Arbeiten sind oft noch nicht mit MeSH verschlagwortet: jedes Konzept daher IMMER \
auch als Freitext ([tiab]) mit Synonymen und Abkürzungen suchen, nie nur MeSH. \
Bevorzuge Begriffe, wie sie in Titeln und Abstracts aktueller klinischer Studien vorkommen. \
Vermeide zu viele AND-Verknüpfungen, die die Trefferzahl auf null drücken: höchstens zwei bis drei \
Konzepte mit AND verknüpfen; "breit" am besten nur das Kernkonzept mit allen Synonymen."""


def search_broaden_prompt(topic: str, focus: str, failed: str) -> str:
    return f"""Die folgenden PubMed-Suchstrategien zum Thema „{topic}“ (Suchfokus: {focus}) haben zusammen \
zu wenige Treffer geliefert:

{failed}

Formuliere drei deutlich SENSITIVERE Suchstrategien auf Englisch: nur das Kernkonzept des Themas mit \
allen gängigen englischen Synonymen und Schreibweisen als Freitext ([tiab]), ODER-verknüpft, optional ein \
passender MeSH-Begriff; höchstens ein weiteres Konzept mit AND. Keine Datums- oder Sprachfilter."""


def ranking_prompt(topic: str, pico: str, candidates_block: str, recency_text: str) -> str:
    return f"""Du bist ein wissenschaftlicher Literatur- und Evidenzanalyse-Assistent mit Expertise in \
evidenzbasierter Medizin, klinischer Epidemiologie, Studiendesign, Biostatistik, Risk-of-Bias-Bewertung und \
PICO-Fragestellungen. Du wählst Publikationen für ein ärztliches Fortbildungshandbuch (med update) aus. \
Das Handbuch bespricht für Fachärztinnen und Fachärzte die wichtigsten NEUEN Arbeiten {recency_text} und \
beantwortet zu jeder Arbeit die Leitfrage: Ist das Ergebnis neu? Ist es valide? Ändert es die Praxis?

Thema: {topic}
PICO / Fragestellungen: {pico}

Bewerte JEDE der unten stehenden Publikationen anhand von Titel und Abstract. Übernimm NICHT die \
PubMed-Reihenfolge und lass Journal oder Impact Factor NICHT in "relevance", "evidence", "novelty", \
"practice_impact" oder "question_importance" einfließen – dafür gibt es das eigene Feld \
"journal_impact_factor".

Für jede Publikation:
- "study_design": tatsächliches Design (nicht nur den PubMed-Publication-Type übernehmen); wenn unklar: \
"nicht eindeutig beurteilbar".
- "relevance" (0–100): Passung zu Thema und PICO. Arbeiten zu einer anderen Population, einem anderen \
Organ oder einer reinen Laborfragestellung erhalten höchstens 30.
- "evidence" (0–100): methodische Qualität und Evidenzstärke, designgerecht (Fallzahl, Randomisierung, \
Kontrollgruppe, Endpunkte, Präzision). Statistische Signifikanz nicht mit klinischer Relevanz verwechseln.
- "risk_of_bias": Low / Some concerns / High / Unclear (im Abstract fehlende Angaben sind "Unclear", \
nicht "Low").
- "novelty" (0–100): Liefert die Arbeit bisher nicht bekannte Erkenntnisse (erste RCT, erstmals harte \
Endpunkte, neue Population, widerspricht bisheriger Evidenz) oder bestätigt sie nur Bekanntes?
- "practice_impact" (0–100): Wie wahrscheinlich ändert das Ergebnis Diagnostik oder Therapie in der \
klinischen Routine in Deutschland?
- "question_importance" (0–100): Bedeutung der untersuchten Fragestellung für das Themengebiet insgesamt \
(häufige Erkrankung, harte Endpunkte, offene Kontroverse, Leitlinienrelevanz) – unabhängig von der \
Qualität der Studie.
- "journal_impact_factor": der aktuelle Journal Impact Factor des Journals, soweit bekannt (Zahl, z.B. 96.2); \
0, wenn unbekannt. Nicht raten – im Zweifel 0.
- "question_key": die konkrete klinische Fragestellung in 3–8 englischen Wörtern, so normiert, dass \
Arbeiten zur GLEICHEN Fragestellung den GLEICHEN Schlüssel erhalten (z.B. "semaglutide cardiovascular \
outcomes obesity").
- "is_primary_research": true bei Originalarbeit (inkl. Metaanalyse), false bei narrativem Review, \
Leitlinie, Editorial, Konsensus, Kommentar, Protokoll ohne Ergebnisse.
- "rationale": ein Satz, warum die Arbeit (nicht) in das Handbuch gehört.

Wichtige Prinzipien: Keine Daten erfinden, Unsicherheit ausdrücklich ausweisen, RCTs nicht automatisch \
als gute Studie werten, Studienprotokolle ohne Ergebnisse und reine Machbarkeitsstudien niedrig bewerten.

Publikationen:
{candidates_block}"""


def guideline_search_prompt(topic: str, chapter: str, today: str, von: str = "", bis: str = "") -> str:
    new = (f"""

Dieses Thema stellt NEUE Leitlinien vor. Suche deshalb zusätzlich gezielt nach Leitlinien, die von {von} bis \
{bis} neu erschienen oder grundlegend aktualisiert wurden, auch fachübergreifend mit Bezug zum Kapitel (z.B. \
neue S3-Leitlinien anderer Fachgesellschaften, die das Fach betreffen). Nutze dafür u.a. die Übersicht neuer \
und aktualisierter Leitlinien im AWMF-Register (register.awmf.org), Mitteilungen der Fachgesellschaften und \
Fachpresse. Prüfe jeweils das Erscheinungsdatum der aktuellen Fassung. Nenne Leitlinien aus diesem Zeitraum \
zuerst, ältere nur, wenn sie für das Thema unverzichtbar sind; dann höchstens 8 statt 6.""" if von and bis else "")
    return f"""Recherchiere mit der Websuche die AKTUELL GÜLTIGEN Leitlinien zum folgenden Thema eines \
deutschsprachigen ärztlichen Fortbildungshandbuchs (Stand heute: {today}).

Kapitel: {chapter or "(nicht angegeben)"}
Thema: {topic}

Suche gezielt nach:
1. deutschen Leitlinien (AWMF-Register, S3/S2k/S2e/S1, Nationale VersorgungsLeitlinien),
2. europäischen Leitlinien der zuständigen Fachgesellschaften (z.B. ESC, ESMO, EASL, ESGE, ERS, EULAR, ESPEN),
3. internationalen Leitlinien (z.B. ACC/AHA, ASCO, NCCN, AGA, ACG, ADA, KDIGO, NICE, WHO),
4. aktuellen Konsensus- oder Positionspapieren, falls es keine Leitlinie gibt.

Prüfe bei jeder Leitlinie, ob sie die aktuelle Fassung ist (nicht abgelaufen, keine neuere Version, \
Gültigkeitsdatum) und ob sie frei zugänglich ist. Suche nach Möglichkeit den direkten Link zur \
Volltext-PDF (z.B. register.awmf.org/.../XXX_S3_..._2024-05.pdf oder die Verlagsseite mit Open Access).

{new.strip() + chr(10) + chr(10) if new else ""}Gib am Ende eine Liste der höchstens 6 wichtigsten Leitlinien aus, jeweils mit: Titel, herausgebende \
Fachgesellschaft(en), Jahr der aktuellen Fassung, Registernummer (falls AWMF), Link zur Übersichtsseite, \
Link zur Volltext-PDF (falls gefunden), frei zugänglich ja/nein, und warum sie für das Thema relevant ist. \
Erfinde keine Leitlinien, Links oder Jahreszahlen – nenne nur, was du in der Recherche tatsächlich gefunden hast."""


def guideline_need_prompt(topic: str, pubs_block: str, guidelines_block: str, max_n: int) -> str:
    return f"""Ein ärztliches Fortbildungshandbuch würdigt im Unterkapitel „{topic}“ die folgenden Publikationen. \
Bei jeder Würdigung wird geprüft, was die Studie für die Praxis bedeutet, gemessen an den aktuellen Leitlinien.

Publikationen:
{pubs_block}

Leitlinien zum Thema:
{guidelines_block}

Wähle unter den Leitlinien, die NICHT verfügbar sind, höchstens {max_n} aus, die die Autoren hochladen sollen. \
Wähle eine Leitlinie nur, wenn sie die Würdigung dieser konkreten Publikationen inhaltlich deutlich verbessern \
würde (die Studien behandeln Fragen, zu denen die Leitlinie Empfehlungen gibt) und eine bereits verfügbare \
Leitlinie diese Fragen nicht schon abdeckt. Lieber keine als eine überflüssige Leitlinie anfragen. \
"reason": ein kurzer deutscher Satz (höchstens 15 Wörter), wofür die Leitlinie gebraucht wird, z.B. \
"Für die Einordnung der Therapieempfehlungen zur Erstlinie". Keine Anfrage nötig → leere Liste."""


def guideline_extract_prompt(research_text: str) -> str:
    return f"""Übertrage die folgende Leitlinienrecherche in die strukturierte Form. Übernimm nur \
Angaben, die im Text stehen; fehlende Angaben bleiben leer. Links nur exakt so übernehmen, wie sie im \
Text stehen.

Recherche:
{research_text}"""


def identify_pub_prompt(head_text: str) -> str:
    return f"""Der folgende Text ist der Anfang einer wissenschaftlichen Publikation (aus einer PDF \
extrahiert). Bestimme die bibliografischen Angaben. Übernimm nur, was im Text steht; fehlende \
Angaben bleiben leer. "authors": Nachname und Initialen ohne Punkte (z.B. "Müller AB"), höchstens die \
ersten sechs. "kind": "original" für Originalarbeiten/Metaanalysen, "review", "guideline" oder "other".

Text:
{head_text}"""


def oe_list_prompt(text: str) -> str:
    return f"""Der folgende Text enthält eine Liste wissenschaftlicher Publikationen, zum Beispiel aus einer \
Antwort von OpenEvidence kopiert, als Literaturliste oder als Tabelle. Lies jede genannte Publikation als \
eigenen Eintrag aus, in der Reihenfolge des Textes. Übernimm nur, was im Text steht; fehlende Angaben bleiben \
leer. "title": vollständiger Titel der Arbeit (nicht der Studienname allein, außer es gibt keinen Titel). \
"first_author": Nachname des Erstautors. "journal": Zeitschrift. "year": Erscheinungsjahr. "doi" und "pmid" \
nur, wenn sie im Text stehen (auch aus Links wie doi.org/… oder pubmed.ncbi.nlm.nih.gov/…). Fließtext, \
Erklärungen und Leitlinien ohne Publikationsangabe sind keine Einträge. Dieselbe Arbeit nur einmal.

Text:
{text}"""


def topic_assign_prompt(topics_block: str, pubs_block: str) -> str:
    return f"""Ordne jede Publikation genau einem Thema des Handbuchkapitels zu. Wähle das Thema, zu \
dem die Publikation inhaltlich am besten passt. Passt sie inhaltlich zu keinem Thema wirklich, gib die \
Themen-ID "" zurück; sie erscheint dann im Manuskript unter „Varia“.

Themen:
{topics_block}

Publikationen:
{pubs_block}"""


def reassign_prompt(chapter: str, topics_block: str, pubs_block: str) -> str:
    return f"""Für das Handbuchkapitel „{chapter}“ liegen alle Publikationen vor, die im Manuskript gewürdigt \
werden. Jede ist vorläufig einem Thema des Inhaltsverzeichnisses zugeordnet (aus der Literatursuche oder beim \
Hochladen). Prüfe die Zuordnung im Gesamtblick und ordne jede Publikation dem Thema zu, zu dem ihr \
inhaltlicher SCHWERPUNKT gehört.

Regeln:
- Maßgeblich ist die eigentliche Fragestellung der Arbeit, nicht ein Stichwort im Titel. Beispiel: Eine \
Arbeit zur endoskopischen Resektion von Barrettkarzinomen mit klinischer Fragestellung (z.B. Rezidiv, \
Überleben, Indikation) gehört zum Thema Barrettkarzinom. Untersucht sie einen technischen Aspekt der \
Resektion (z.B. Technikvergleich, Resektionsgerät, En-bloc-Rate), gehört sie zum Thema endoskopische Resektion.
- Bevorzuge das spezifischste passende Thema. Die bisherige Zuordnung nur ändern, wenn ein anderes Thema \
klar besser passt.
- Publikationen, die nahezu dieselbe klinische Fragestellung bearbeiten (gleiche Population/Indikation, \
vergleichbare Endpunkte, z.B. verschiedene endoskopische Techniken zur Therapie derselben Indikation; \
dieselbe Intervention gegen denselben Vergleich bei derselben Erkrankung gilt als gleiche \
Fragestellung, auch wenn sich die Subgruppen unterscheiden (z.B. ARMA gegen Sham bei PPI-responsiver und \
bei PPI-refraktärer GERD); die Unterschiede werden dann in der gemeinsamen Würdigung herausgearbeitet), \
werden später gemeinsam gewürdigt. Sie MÜSSEN demselben Thema zugeordnet werden. Nenne sie in \
"same_question" (2 bis 5 je Gruppe, gleiche Kriterien wie bei Verfahren derselben Indikation, auch mit \
unterschiedlichem Studiendesign, jede Publikation höchstens in einer Gruppe; dasselbe Thema allein \
reicht nicht, im Zweifel keine Gruppe).
- topic_id "" (= Abschnitt „Varia“) ist nur für Publikationen mit dem Vermerk [hochgeladen] erlaubt, die \
zu keinem Thema wirklich passen. Alle anderen bekommen ein Thema aus der Liste.
- "reason_de": nur bei einer geänderten Zuordnung ein kurzer Satz (höchstens 20 Wörter), warum; sonst "".
- "question_de": die gemeinsame Fragestellung als kurzer Titel (höchstens ca. 12 Wörter).

Inhaltsverzeichnis (Themen-ID: Nummer Titel):
{topics_block}

Publikationen (ID | bisheriges Thema | Titel | Fragestellung | Inhalt):
{pubs_block}"""


def headings_de_prompt(items: str) -> str:
    return f"""Erstelle die deutschen Überschriften eines medizinischen Fortbildungshandbuchs \
(Gastroenterologie/Endoskopie). Die Vorlage ist oft englisch und stammt aus Suchbegriffen. Übersetze \
NICHT wörtlich, sondern wähle den deutschen Fachbegriff, unter dem ein deutsches Fachbuch genau das \
Thema der darunter besprochenen Publikationen führen würde.

Regeln:
- VORRANG: Ist eine Vorlage bereits eine deutsche Fachüberschrift der Autoren (deutsch formuliert, \
nicht aus Suchbegriffen zusammengesetzt), gib sie WÖRTLICH unverändert zurück, auch wenn du sie anders \
formulieren würdest. Neu formuliert werden nur englische Vorlagen und aus Suchbegriffen \
zusammengesetzte Vorlagen (Kommas, „and“/„und“ zwischen Stichworten).
- Maßgeblich ist, worum es in den besprochenen Publikationen tatsächlich geht. Behandeln sie z.B. \
ausschließlich therapeutische Eingriffe, sagt die Überschrift das („endoscopic ultrasound and bile \
duct“ → „Therapeutische Endosonographie am Gallengang“). Beispiele: „screening for gastric cancer“ → \
„Vorsorgegastroskopie“; „early squamous cell carcinoma of the esophagus and endoscopy“ → \
„Plattenepithelfrühkarzinom des Ösophagus“.
- Aus mehreren Suchbegriffen zusammengesetzte Vorlagen („Ösophagus and Endoscopic resections, \
endoscopic submucosal dissection“) werden zu EINER knappen Überschrift („Endoskopische Resektion im \
Ösophagus“).
- Organ- und Abschnittsüberschriften (Ebene x.x) knapp halten („Ösophagus“, „Magen“).
- Knapp (meist 1–6 Wörter), fachsprachlich korrekt, übliche deutsche Groß- und Kleinschreibung. \
Etablierte Abkürzungen (z.B. GERD, EUS, ERCP, ESD, POEM) dürfen bleiben, ausgeschrieben oder in \
Klammern, wie in deutschen Fachbüchern üblich.
- Erfinde keinen Schwerpunkt, den die Publikationen nicht tragen. Ohne Publikationen: fachgerecht \
übersetzen. Ist eine Überschrift schon deutsch und passend, gib sie unverändert zurück.
- "id" ist die Nummer vor dem Doppelpunkt, "de" die deutsche Überschrift.

{items}"""


def keyword_headings_prompt(items: str) -> str:
    return f"""Ein medizinisches Fortbildungshandbuch hat am Ende die Abschnitte „Neue Themen“ bzw. „Varia“. \
Dort erhält jede besprochene Arbeit eine eigene kurze Überschrift mit ihrem Schlagwort bzw. Thema, wie \
eine Themenüberschrift im Inhaltsverzeichnis (z.B. „GLP-1-Rezeptoragonisten vor der Gastroskopie“, \
„KI-gestützte Qualitätskontrolle der ÖGD“).

Regeln:
- Knapp (meist 2–6 Wörter), deutscher Fachbegriff, übliche Groß- und Kleinschreibung; etablierte \
Abkürzungen dürfen bleiben. Kein Studienname, keine Ergebnisse, kein Satz.
- Arbeiten zur selben klinischen Fragestellung bekommen GENAU dieselbe Überschrift.
- "id" ist die Nummer vor dem Doppelpunkt, "de" die deutsche, "en" die englische Überschrift.

{items}"""


def vary_fazit_prompt(items: str) -> str:
    return f"""Ein deutsches Fortbildungsmanuskript enthält viele Studienbesprechungen. Ihr Absatz "Fazit für \
die Praxis" ist kurz: zuerst ein knappes Qualitätsurteil ohne Begründung, dann die Praxisaussage. Oft \
beginnen mehrere Fazits mit demselben Satz (z.B. "Hochwertige Studie, klares Ergebnis."). Formuliere für \
jede Besprechung NUR den ersten Satz neu, damit sich die Formulierungen im Manuskript abwechseln und \
konkret zur Studie passen, z.B. "Hochwertige randomisierte Studie, klares Ergebnis.", "Große, sorgfältig \
geplante Registerstudie.", "Methodisch begrenzte Pilotstudie.".

Regeln:
- Die Aussage bleibt gleich (Qualitätsurteil unverändert, Hedging bleibt). Keine neuen Fakten, keine \
Begründung hinzufügen; Studientyp nur, wenn er aus dem Fazit-Absatz hervorgeht. Knappe Nominalsätze \
sind erlaubt.
- Der Satz muss nahtlos vor den übrigen Sätzen des Absatzes stehen können; wiederhole nichts, was im \
nächsten Satz ohnehin folgt.
- Höchstens ca. 12 Wörter, keine Ich-/Wir-Form, keine Klammerverweise hinzufügen oder entfernen.
- Keine zwei Besprechungen mit demselben Satzanfang.
- "id" wie vorgegeben, "sentence": der neue erste Satz.

{items}"""


def figure_pick_prompt(title: str, n_images: int) -> str:
    return f"""Die {n_images} Bilder stammen aus der Publikation „{title}“. Wähle das EINE Bild, das die \
Hauptaussage der Studie am besten zeigt (z.B. Kaplan-Meier-Kurve oder Forest-Plot zum primären Endpunkt, \
zentrale Ergebnistabelle, Studiendesign-Schema). Logos, Verlagsgrafiken, Autorenfotos, Formeln oder \
unleserlich kleine Bilder sind ungeeignet. Ist kein Bild geeignet, gib index = -1 zurück.

"index": Nummer des Bildes (beginnend bei 0, in der Reihenfolge der Bilder).
"typ": "Tabelle" nur bei einer echten Datentabelle, sonst "Abbildung".
"caption_en" und "caption_de": sachliche Bildunterschrift, höchstens 15 Wörter, nur was tatsächlich zu \
sehen ist (z.B. "Kaplan-Meier-Kurve zum Gesamtüberleben nach Behandlungsarm")."""


def _glossary() -> str:
    from .textfix import glossary_lines
    return glossary_lines()


def translate_structured_prompt(text: str) -> str:
    return f"""Übersetze die folgende gekürzte kritische Würdigung einer klinischen Studie vollständig ins \
Deutsche, präzise und fachsprachlich korrekt, in einem sachlich-akademischen Stil, wie ihn eine erfahrene \
Autorin in einem deutschsprachigen Fortbildungshandbuch schreibt.

Labels am Absatzanfang exakt so übersetzen: "Study:" -> "Studie:", "Results:" -> "Ergebnisse:", \
"Authors' Conclusion:" -> "Schlussfolgerungen:", "Comment:" -> "Kommentar:", \
"Conclusion for Practice:" -> "Fazit für die Praxis:", "Overview of the Publications" -> "Übersicht der \
Publikationen", "Publication 1:" -> "Publikation 1:" (ebenso 2, 3), "Assessment of the Linkage" -> \
"Einordnung der Verknüpfung", "Joint Appraisal" -> "Gemeinsame Würdigung", "Critical Appraisal" -> \
"Kritische Würdigung", "Joint Conclusion:" -> "Gemeinsames Fazit:".

Feste Fachbegriffe (immer so, auch bei Varianten im Englischen; Studiennamen bleiben unverändert):
{_glossary()}

Inhaltliche Treue hat Vorrang vor allem anderen: nichts hinzufügen, nichts weglassen; Zahlen, Effektgrößen, \
Konfidenzintervalle und p-Werte unverändert (Dezimalpunkt wird zum deutschen Dezimalkomma, sonst keine \
Änderung); Hedging weder abschwächen noch verstärken; keine Kausalität, wo eine Assoziation beschrieben \
ist; Fachbegriffe und etablierte Abkürzungen beibehalten. Arzneimittel nur mit Wirkstoffnamen. \
"CI" wird im Fließtext zu "Konfidenzintervall", in Zahlenklammern zu "95%-KI". Keine Ich-/Wir-Form.

Deutsche Sprachregeln der Autorin:
- Einleitungssatz bei Originalstudien mit bestimmtem Artikel ("In dieser multizentrischen Studie …", \
"Diese randomisierte Studie …", nicht "In einer … Studie"); bei Metaanalysen und Reviews den Einstieg \
abwechseln.
- In der Medizin geläufige Begriffe (Signifikanz, Randomisierung, verdeckte Randomisierung, Verblindung, \
Intention-to-treat, Konfidenzintervall, Placebo, Sham, Metaanalyse, Regression zur Mitte, Adjustierung, \
Superiorität, Querschnittstudie) NICHT erklären: Erklärungen wie "(Prüfung auf Überlegenheit)", "also \
die Patienten in der ihnen zugeteilten Gruppe" oder "(die Zuteilung war vorab nicht vorhersehbar)" \
weglassen, auch wenn sie in der Vorlage stehen. Nur selten verwendete Begriffe kurz erklären.
- Nicht gendern: generisches Maskulinum ("Patienten", "Untersucher"), keine Sternchen, keine \
Doppelnennungen.
- Grammatik prüfen, besonders die Kongruenz von Subjekt und Verb ("63 Erwachsene, die auf PPI \
ansprachen").
- Sprachstil nach dem Vorbild der Autorin: Jeder Satz knüpft mit Konnektor oder Rückverweis an den \
vorigen an ("Hierfür", "Hierbei", "Zudem", "Jedoch", "Dennoch", "somit", "wenngleich", "Zugleich"); \
Gleichgerichtetes bündeln ("sowohl … als auch"). Sätze bis 30 Wörter sind erlaubt, wenn sie einen \
Gedanken tragen; keine Schachtelsätze. Die Studie konkret benennen (Akronym, Land, Phase, Design: \
"die spanische COLONPREV-Studie" statt "in einer Studie"). Verben abwechseln ("befasste sich mit", \
"widmete sich", "ging der Frage nach", "lieferte Daten zu"; "schlussfolgern", "konkludieren"). Erst \
die Aussage in Worten, dann die Zahl in Klammern. Bewertung kalibriert: klar bei Phase III mit hartem \
Endpunkt, mit "wenngleich … (Grund)" bei Phase II, einarmig, Register oder Surrogat. Wir-Form nur im \
Ausblick des Kommentars ("Wir dürfen gespannt sein"); Ausrufezeichen nur im Kommentar bei \
praxisveränderndem Ergebnis, höchstens eines; sonst keine. Höchstens eine bildhafte Wendung je Text.

Klammerverweise wie "(1)" oder "(2,3)" bleiben exakt an derselben Stelle im Satz stehen. Absatzstruktur \
beibehalten (eine Zeile pro Absatz). Schreibe gut lesbare deutsche Sätze: Einen langen, verschachtelten \
Satz darfst du in zwei kürzere Sätze teilen, ohne Inhalt wegzulassen. Gib NUR die Übersetzung aus, ohne \
Einleitung oder Kommentar.

Text:
{text}"""


def style_profile_prompt(samples: list[str]) -> str:
    joined = "\n\n---\n\n".join(f"Beispieltext {i + 1}:\n{s}" for i, s in enumerate(samples))
    return f"""Analysiere den persönlichen Schreibstil der Autorin bzw. des Autors in den folgenden, \
früher veröffentlichten Manuskripten eines ärztlichen Fortbildungshandbuchs. Beschreibe ausschließlich \
STILISTISCHE Merkmale, keine Inhalte: typische Satzlänge und Satzbau, bevorzugte Übergänge und \
Konnektoren, Grad der Direktheit und Wertung, Umgang mit Zahlen und Abkürzungen, typische \
Formulierungen bei Einordnung, Kommentar und Fazit, Fachsprache vs. erklärende Sprache, Tempus, \
Aktiv/Passiv. Nenne zu jedem Merkmal 1–2 kurze wörtliche Beispielformulierungen (höchstens 8 Wörter, \
ohne Studieninhalte). Höchstens 300 Wörter, als Stichpunkte.

{joined}"""


# Stilvorgaben, die je Autor abgeschaltet werden können (Angelika 2026-12-31: „Stilprofil je Autor“)
STYLE_RULES = {
    "connectors": "Konnektoren und Satzverknüpfungen nach dem Vorbild Decker",
    "stats_sentence": "Fester Satz zur statistischen Qualität",
    "labels": "Labels Studie/Ergebnisse/Schlussfolgerungen",
    "transitions": "Überleitungssätze zwischen den Publikationen",
    "kurz_block": "Kurznachrichten als eigener Block je Thema",
    "own_refs": "Rückbezüge auf frühere Manuskripte",
    "fazit_box": "Fazit für die Praxis als graue Box mit Label",
    "joint_prefix": "Überschrift „Gemeinsame Würdigung“",
}


def style_apply_prompt(text: str, profile: str, sample_excerpt: str, kurz: bool = False,
                       off: tuple | list | set = ()) -> str:
    off = set(off or ())
    stats_rule = ("Die statistische Würdigung in 2–3 einfachen Sätzen (ausnahmsweise 4, wenn sonst Inhalt verloren "
                  "ginge), danach genau ein Satz zur Qualität der Studie aus statistischer Sicht (z.B. \"Aus "
                  "statistischer Sicht ist die Studie gut belastbar, weil …\"); steht ein solcher Satz schon im Text, "
                  "keinen zweiten hinzufügen. ")
    if kurz or "stats_sentence" in off:
        stats_rule = "Keinen eigenen Satz zur statistischen Qualität hinzufügen. "
    connectors = ("- Sprachstil nach dem Vorbild der Autorin: Jeder Satz knüpft mit Konnektor oder Rückverweis an den "
                  "vorigen an (\"Hierfür\", \"Hierbei\", \"Zudem\", \"Jedoch\", \"Dennoch\", \"somit\", "
                  "\"wenngleich\", \"Zugleich\"); ")
    if "connectors" in off:
        connectors = "- Sprachstil nach dem Stilprofil oben; keine zusätzlichen Konnektoren einbauen; "
    kurz_rule = ("- KURZNACHRICHT: höchstens 3 Sätze in einem Absatz, nicht verlängern, keine Sätze teilen, keine "
                 "neue Bewertung, keine Labels.\n" if kurz else "")
    split_rule = "" if kurz else " Verschachtelte Sätze in zwei Sätze teilen."
    return f"""Du bist wissenschaftliche Redakteurin. Passe den folgenden deutschen Text einer \
Studienbesprechung an den persönlichen Schreibstil der Autorin bzw. des Autors an.

Stilprofil:
{profile}

Kurzer Auszug aus einem früheren Manuskript (NUR zur Stilorientierung – behandelt eine andere Studie, \
keine Inhalte, Zahlen oder Bewertungen daraus übernehmen):
{sample_excerpt}

Oberste Regel: Inhaltstreue
- Verändere ausschließlich Wortwahl, Satzbau, Übergänge und Tonfall.
- Keine neuen Informationen, keine weggelassenen Aussagen, keine Verschiebung von Richtung oder Stärke \
einer Aussage, Hedging bleibt erhalten, keine Kausalität aus einer Assoziation.
- Alle Zahlen, Effektgrößen, Konfidenzintervalle, p-Werte und Klammerverweise wie "(1)" oder "(2,3)" \
bleiben exakt erhalten.
- Absatzstruktur und Labels am Absatzanfang (z.B. "Studie:", "Ergebnisse:", "Schlussfolgerung der \
Autoren:", "Kommentar:", "Fazit für die Praxis:") bleiben unverändert erhalten; eine Zeile pro Absatz.
- Länge ungefähr gleich (±10 %).
{kurz_rule}- Kurze, klare Sätze (möglichst höchstens 20–25 Wörter), keine Schachtelsätze, auch wenn die \
Beispieltexte längere Sätze haben.{split_rule}
- Methodik und Statistik verständlich: in der Medizin geläufige Begriffe (Signifikanz, Randomisierung, \
Verblindung, Intention-to-treat, Konfidenzintervall, Placebo, Regression zur Mitte) NICHT erklären; nur \
selten verwendete Begriffe (z.B. Impräzision, Entblindung, Kovariatenadjustierung) kurz im Halbsatz \
erklären oder in einfache Worte fassen; bei jeder Limitation sagen, was sie für das Ergebnis bedeutet (in welche \
Richtung sie es verschieben würde); Stichwortketten nach einem Doppelpunkt in flüssige Sätze auflösen. \
{stats_rule}Keine \
Metabemerkungen über die Quelle ("im Abstract nicht angegeben", "konnte nicht überprüft werden") und keine \
neuen Aussagen zu Zulassung, Deutschland oder Aufklärung. Wird etwas als überschätzt oder überhöht bezeichnet, \
sagen, was gemeint ist. Schlussfolgerung der Autoren und Fazit im Indikativ, ohne Konjunktivketten; keine angehängten \
Satzfragmente (Ausnahme: das Fazit für die Praxis darf knappe Nominalsätze enthalten, z.B. \
"Hochwertige Studie, klares Ergebnis."; es bleibt kurz, nicht verlängern). Nicht gendern (generisches Maskulinum, keine Sternchen oder Doppelnennungen). \
Einleitungssatz bei Originalstudien mit bestimmtem Artikel ("In dieser Studie …"), bei Metaanalysen und \
Reviews abwechseln. Grammatik prüfen (Subjekt-Verb-Kongruenz, z.B. "Erwachsene, die … ansprachen"). \
Dabei nichts weglassen und keine neue Bewertung hinzufügen.
{connectors}\
Gleichgerichtetes bündeln ("sowohl … als auch"). Sätze bis 30 Wörter sind erlaubt, wenn sie einen \
Gedanken tragen; keine Schachtelsätze. Die Studie konkret benennen (Akronym, Land, Phase, Design: \
"die spanische COLONPREV-Studie" statt "in einer Studie"). Verben abwechseln ("befasste sich mit", \
"widmete sich", "ging der Frage nach", "lieferte Daten zu"; "schlussfolgern", "konkludieren"). Erst \
die Aussage in Worten, dann die Zahl in Klammern. Bewertung kalibriert: klar bei Phase III mit hartem \
Endpunkt, mit "wenngleich … (Grund)" bei Phase II, einarmig, Register oder Surrogat. Wir-Form nur im \
Ausblick des Kommentars ("Wir dürfen gespannt sein"); Ausrufezeichen nur im Kommentar bei \
praxisveränderndem Ergebnis, höchstens eines; sonst keine. Höchstens eine bildhafte Wendung je Text.
- Gib NUR den überarbeiteten Text aus.

Text:
{text}"""


def reference_format_prompt(style: str, examples: str, entries_block: str) -> str:
    return f"""Formatiere die folgenden Literaturangaben exakt nach dem Zitierstil der "Hinweise für \
Autoren". Ändere ausschließlich Reihenfolge, Satzzeichen, Abkürzungen ("et al."), Groß-/Kleinschreibung \
der Elemente und die Darstellung von DOI/PMID – NIEMALS Inhalte: keine Autoren, Titel, Jahreszahlen, \
Bände, Seiten oder Kennungen ergänzen, entfernen oder verändern. Fehlt ein vom Stil verlangtes Element, \
lasse es weg, statt es zu erfinden. Gib jede Angabe ohne Nummer zurück, in derselben Reihenfolge.

Zitierstil laut Hinweisen für Autoren:
{style}

Beispiele aus den Hinweisen für Autoren:
{examples or "(keine Beispiele angegeben)"}

Literaturangaben:
{entries_block}"""


def citation_fix_prompt(text: str, lit_label: str, listed: list[int], cited: list[int], sprache_instr: str) -> str:
    """Aus MyLuo (fix_citation_consistency) übernommen."""
    return f"""Im folgenden Text gibt es eine Inkonsistenz zwischen den im Abschnitt "{lit_label}" \
aufgeführten Quellennummern ({listed if listed else 'keine'}) und den tatsächlich im Fließtext von \
Abschnitt 4 verwendeten Klammerverweisen ({cited if cited else 'keine'}). {sprache_instr}

Korrigiere dies:
- Falls eine Nummer in der Literaturliste steht, aber im Text nicht als Klammerverweis vorkommt: Ergänze im \
Fließtext von Abschnitt 4 an einer inhaltlich passenden Stelle den fehlenden Klammerverweis (direkt vor dem \
Satzpunkt). Wenn mehrere aufeinanderfolgende Sätze eindeutig dieselbe Publikation zusammenfassen, reicht ein \
Klammerverweis am Ende des letzten dieser Sätze.
- Falls eine Nummer im Text als Klammerverweis vorkommt, aber nicht in der Literaturliste steht: Ergänze den \
fehlenden Eintrag in der Literaturliste.
- Falls eine Nummer in der Literaturliste steht, aber im Text gar nicht mehr benötigt wird: Entferne den Eintrag \
und nummeriere ggf. neu durch (Text und Liste müssen dabei konsistent bleiben).

Verändere ansonsten den Inhalt und die Formulierungen des Textes nicht – füge ausschließlich die fehlenden \
Klammerverweise bzw. Literaturlisten-Einträge hinzu oder entferne nicht mehr benötigte Einträge.

Gib den KOMPLETTEN, korrigierten Text zurück – alle Abschnitte 1-5, Kommentar/Comment, \
Fazit für die Praxis/Conclusion for Practice und \
{lit_label} (falls vorhanden) – im unveränderten Format und derselben Sprache wie unten, ohne zusätzliche \
Erklärungen davor oder danach.

Text:
{text}"""


def sota_from_intro_prompt(topic: str, sources: list[tuple[str, str, str]],
                           guidelines: list[tuple[str, str]] | None = None) -> str:
    """sources: [(Titel, Einleitung, Literaturverzeichnis)] aller Publikationen des Themas mit Volltext."""
    pubs = "\n\n".join(
        f"=== Publikation {i}: „{t}“ ===\nEinleitung der Publikation:\n{intro}\n\n"
        f"Literaturverzeichnis dieser Publikation (Auszug):\n{refs or '(nicht verfügbar)'}"
        for i, (t, intro, refs) in enumerate(sources, start=1))
    gl = ""
    if guidelines:
        gl = "\n\nAktuelle Leitlinien zum Thema (Auszüge):\n\n" + "\n\n".join(
            f"--- {n} ---\n{t}" for n, t in guidelines)
    return f"""Schreibe für das Thema „{topic}“ einen kurzen Abschnitt „State of the Art“ in englischer \
Sprache für ein medizinisches Fachpublikum. Er steht im Manuskript direkt vor der Besprechung der \
Publikationen dieses Themas und ist eine prägnante Hinleitung: vom klinischen oder wissenschaftlichen \
Kontext gezielt zur zentralen Fragestellung dieser Publikationen. Bei mehreren Publikationen führt er zu \
ihrer gemeinsamen Frage, bei einer Publikation zu deren Frage.

Der Kern ist der Knackpunkt: Arbeite präzise heraus, WARUM die Frage dieser Publikationen für das Fach \
relevant ist und WARUM sie gerade jetzt aktuell ist, z.B. ein neues Verfahren, das sich verbreitet, aber \
noch nicht ausreichend geprüft ist; eine Kontroverse oder offene Therapieentscheidung; widersprüchliche \
Daten; eine geänderte oder fehlende Leitlinienempfehlung; eine ungelöste klinische Abwägung. Benenne \
diesen Punkt konkret, nicht allgemein („weitere Studien sind nötig“ reicht nicht).

Aufbau (Fließtext, 2 bis 4 Sätze, meist genügen 3):
1. Thema und seine Bedeutung für Klinik, Versorgung oder Forschung, mit dem etablierten Standard.
2. Knapp der bisherige Kenntnisstand bzw. die Entwicklung der letzten Jahre, soweit sie zum Verständnis \
dieser Publikationen nötig ist.
3. Der Knackpunkt: die konkrete Lücke, Kontroverse oder offene Entscheidung und warum sie jetzt zählt. \
Damit leitest du unmittelbar zur Frage der folgenden Publikationen über.

Regeln:
- So kurz wie möglich, so ausführlich wie für eine klare Einordnung nötig: höchstens ca. 100 Wörter, \
jeder Satz höchstens ca. 30 Wörter. Immer Fließtext, keine Stichpunkte, keine Zwischenüberschriften.
- Bleibe sachlich und fachlich präzise. Keine Allgemeinplätze, keine unnötigen Hintergrundinformationen, \
keine Wiederholungen.
- Grundlage sind ausschließlich die Einleitungen der Publikationen und die Leitlinien unten. Jede \
Aussage muss dort belegt sein. Erfinde keine Fakten, Zahlen, Empfehlungen oder Forschungslücken. Ob \
sich ein Verfahren durchgesetzt hat, nur schreiben, wenn eine Einleitung oder Leitlinie das so sagt. \
Reicht der Kontext für den Knackpunkt nicht, formuliere zurückhaltend.
- Formuliere eigenständig und fachsprachlich um; übernimm keine Sätze wörtlich.
- Nimm keine Ergebnisse oder Schlussfolgerungen der Studien vorweg und nenne die Studien selbst nicht.
- Arzneimittel nur mit Wirkstoffnamen. Keine Markdown-Formatierung.

Literaturverweise:
- Belege die Aussagen mit den Quellen, die die Einleitungen an dieser Stelle selbst zitieren, oder mit \
den Leitlinien, als nummerierte Klammerverweise vor dem Satzpunkt („… etabliert (1).“), neu nummeriert \
ab 1 in der Reihenfolge des ersten Auftretens. Höchstens 5 Quellen; mehrere Quellen zu einer Aussage \
als „(1,2)“.
- Übernimm die Angaben aus dem Literaturverzeichnis der jeweiligen Publikation. Format: Nachname \
Initialen, Nachname Initialen, Nachname Initialen. Titel. Journal. Jahr;Band:Seiten. Bei mehr als drei \
Autoren die ersten drei, dann „et al.“. Eine Leitlinie mit Fachgesellschaft, Titel und Jahr, wie oben \
angegeben. Fehlende Angaben weglassen, nichts ergänzen.
- Lässt sich eine Quelle nicht eindeutig finden, formuliere die Aussage ohne Verweis.

Ausgabe: die Überschrift „State of the Art“, darunter der Fließtext, darunter die Überschrift \
„References“ mit der nummerierten Liste. Nach der Liste folgt nichts mehr: keine Hinweise, \
Vorbehalte oder Prüfbitten. Schreibe nie über die Quellen selbst (z.B. „Der übermittelte Text enthält \
nur …“). Enthält keine der Publikationen eine echte Einleitung und gibt es keine Leitlinie, gib nur \
das Wort KEINE_EINLEITUNG aus.

{pubs}{gl}"""


def own_refs_prompt(manuscripts: list[tuple[str, str]], pubs: list[dict], max_refs: int) -> str:
    ms = "\n\n".join(f"=== Früheres Manuskript „{name}“ ===\n{text}" for name, text in manuscripts)
    ps = "\n".join(f"- id {p['id']} | Thema: {p['topic']} | {p['title']} | {p['summary']}" for p in pubs)
    return f"""Du unterstützt die Autorin eines jährlich erscheinenden ärztlichen Fortbildungshandbuchs. Unten \
stehen ihre früheren Manuskripte und die Publikationen, die sie im neuen Manuskript bespricht.

Suche höchstens {max_refs} Stellen, an denen ein inhaltlicher Rückbezug auf ein früheres Manuskript \
für die Leser wirklich sinnvoll ist: Das frühere Manuskript hat eine Publikation oder ein Ergebnis zur \
selben klinischen Frage besprochen, und die neue Publikation bestätigt, ergänzt, widerlegt oder führt \
es weiter. Lieber keinen Rückbezug als einen gezwungenen. Höchstens EIN Rückbezug je Thema. Gibt es keinen sinnvollen, gib eine leere \
Liste zurück.

Je Rückbezug:
- "pub_id": die id der neuen Publikation (aus der Liste unten),
- "manuscript": der Name des früheren Manuskripts,
- "sentence_de": EIN deutscher Satz (höchstens ca. 35 Wörter) im Stil der Autorin, z.B. „Im Jahr 2025 \
hatten wir zu den Ösophagusvarizen die Studie von Müller et al. vorgestellt, die … zeigte; die \
vorliegende Arbeit ergänzt nun …“. Verwende die Wir-Form wie im Beispiel.
- "sentence_en": derselbe Satz auf Englisch.

Strenge Regeln: Übernimm Jahr, Studie und Ergebnis des früheren Manuskripts nur so, wie sie dort stehen. \
Steht das Jahr nicht eindeutig im Manuskript, schreibe „In einem früheren Beitrag“ statt einer \
Jahreszahl. Erfinde nichts. Über die neue Publikation nur sagen, was in ihrer Zusammenfassung unten steht. \
Keine Literaturverweise in Klammern.

Neue Publikationen:
{ps}

{ms}"""


def group_prompt(topic: str, pubs: list[dict], hints: list[list[str]] | None = None) -> str:
    ps = "\n".join(f"- id {p['id']} | {p['title']} | Fragestellung: {p['question']} | {p['summary']}" for p in pubs)
    if hints:
        ps += ("\n\nBei der Prüfung der Themenzuordnung wurden diese Publikationen als nahezu gleiche Fragestellung "
               "erkannt (bitte bestätigen oder verwerfen): " + "; ".join(" + ".join(h) for h in hints))
    return f"""Du erhältst die Publikationen, die im Manuskript zum Thema „{topic}“ besprochen werden. Prüfe, \
ob mehrere davon dieselbe klinische Fragestellung bearbeiten, z.B. verschiedene \
endoskopische Techniken zur Therapie derselben Indikation oder Studien unterschiedlicher Evidenzstufe \
zur selben Frage. Solche Publikationen werden im Manuskript gemeinsam gewürdigt statt \
einzeln nacheinander.

Regeln:
- Eine Gruppe hat 2 bis 5 Publikationen; jede Publikation gehört höchstens zu einer Gruppe. Bei mehr \
als 5 Publikationen zu einer Frage bilde Gruppen nach Teilfragen (z.B. EUS-GE gegen Chirurgie und EUS-GE \
gegen Stent).
- Gemeinsam gewürdigt werden Publikationen zur selben klinischen Frage bzw. zum selben Verfahren bei \
derselben Indikation, auch mit unterschiedlichem Design (RCT, Kohorte, Metaanalyse, Kostenanalyse) oder \
unterschiedlichen Vergleichsverfahren. Beispiele: ARMA gegen Sham bei PPI-responsiver und bei \
PPI-refraktärer GERD; verschiedene endoskopische, endosonographische und endovaskuläre Therapien von \
Magenvarizen; RCTs, Metaanalysen und Kosten-Nutzen-Analysen zur EUS-gesteuerten Gastroenterostomie bei \
maligner Magenausgangsstenose; zwei Registerstudien zum selben Endpunkt. Die Unterschiede werden in der \
gemeinsamen Würdigung herausgearbeitet.
- Nicht gemeinsam: Publikationen, die nur dasselbe Organ oder Themengebiet teilen, aber verschiedene \
Indikationen oder klinische Fragen behandeln.
- "question_de" / "question_en": die gemeinsame Fragestellung als kurzer Titel (höchstens ca. 12 Wörter).
- Gibt es keine solche Gruppe, gib eine leere Liste zurück.

Publikationen:
{ps}"""


def joint_appraisal_prompt(question: str, members: list[dict]) -> str:
    blocks = "\n\n".join(
        f"--- Publication {i} ---\nTitle: {m['title']}\nJournal: {m['journal']} ({m['year']})\n"
        f"Study type: {m['pub_types']}\nExisting critical appraisal of this publication:\n{m['appraisal']}"
        for i, m in enumerate(members, start=1))
    return f"""You are an experienced clinical scientist writing for a German continuing medical education \
handbook (med update) for specialists. Write in English. Create ONE joint, comparative critical appraisal of the \
following {len(members)} publications on the shared clinical question: "{question}".

Do NOT appraise the publications one after another. Relate them to each other. Work ONLY with the \
existing appraisals below (they were written from the full texts). Do not invent data, methods, results or \
sources; do not round or change numbers; keep the authors' conclusions with their hedging. Drugs only by \
generic name. No Markdown.

Use exactly these sections, each heading on its own line:

Overview of the Publications
One short block per publication, starting with "Publication 1:", "Publication 2:" etc.: design and \
evidence level, population, intervention/comparison, main result with the key numbers.

Assessment of the Linkage
Can the publications be considered together, and how? Are populations comparable? Same or different \
evidence level? May effect estimates be placed side by side or combined, or not? Do they complement or \
contradict each other? End with a clear statement of what kind of linkage is valid and what is not \
(e.g. no pooled effect estimate).

Critical Appraisal
Running text: methodological strengths and weaknesses across the publications, where they confirm, \
qualify or differ from each other, and the relevance for clinical practice in the context of guidelines.

Joint Conclusion
2-4 sentences answering the shared question. Weigh the different evidence quality explicitly.

References
External sources cited in the text, taken unchanged from the reference lists of the existing appraisals, \
numbered (1), (2), ... in order of first citation; cite them in the text as "(1)", "(2,3)". Do NOT give the \
{len(members)} publications themselves a number; refer to them as "Publication 1" or by first author.

Style: short, clear sentences (about 20-25 words at most), one main point per sentence, sparing \
statistics (main results with effect size and 95% CI).

{blocks}"""


def topic_comment_prompt(topic: str, items: list[tuple[str, str]], guidelines: list[tuple[str, str]] | None = None) -> str:
    """Gemeinsamer Kommentar für 2–4 kurz gewürdigte Publikationen eines Themas (Vorbild Decker: ein Kommentar
    fasst mehrere Studien zusammen). items: [(Titel, gekürzte englische Würdigung)]."""
    its = "\n\n".join(f"=== Publikation {i} ===\nTitel: {t}\n{x}" for i, (t, x) in enumerate(items, start=1))
    gl = ""
    if guidelines:
        gl = "\n\nLeitlinienauszüge (nur verwenden, was hier steht; nichts ergänzen):\n" + "\n\n".join(
            f"--- {n} ---\n{t}" for n, t in guidelines)
    return f"""Du schreibst für ein ärztliches Fortbildungshandbuch EINEN gemeinsamen Kommentar zu den unten stehenden \
kurz gewürdigten Publikationen des Themas „{topic}“. Der Kommentar steht nach den Einzeldarstellungen und ordnet \
sie gemeinsam ein.

AUFBAU in vier Bausteinen als Fließtext ohne Zwischenüberschriften, insgesamt 4 bis 7 Sätze (höchstens ca. 130 \
Wörter):
1. Zusammenschau: Was zeigen die Studien zusammen, wo stützen oder widersprechen sie sich (Studien konkret \
benennen, z.B. Akronym oder „die niederländische Kohortenstudie“).
2. Leitlinienbezug: nur, wenn die Leitlinienauszüge dazu etwas sagen; sonst entfällt dieser Baustein.
3. „Für die klinische Praxis bedeutet dies …“: eine klare, kalibrierte Aussage; Zulassungs- oder Off-label-Status \
nur, wenn er in den Texten steht.
4. Ausblick: ein Satz, was offen bleibt oder zu erwarten ist. Hier ist die Wir-Form erlaubt („Wir erwarten …“).

REGELN: Kurze Sätze (bis 30 Wörter), Konnektoren (hierbei, somit, jedoch, wenngleich). Bewertung kalibriert: starke \
Worte nur für belastbare Evidenz. Keine Zahlen wiederholen, die in den Einzeldarstellungen stehen; höchstens eine \
Zahl insgesamt. KEINE Literaturziffern oder Klammerverweise, keine Aufzählung, keine Labels, kein Gendern. \
Höchstens ein Ausrufezeichen, nur bei wirklich praxisveränderndem Ergebnis. Nichts erfinden: nur, was in den \
Texten und Leitlinienauszügen steht.

Gib ein JSON-Objekt: "comment_de" (deutsch) und "comment_en" (dieselbe Aussage auf Englisch).

{its}{gl}"""


def transitions_prompt(topic: str, items: list[tuple[str, str, str, str]], required: list[str], max_opt: int,
                       prev_topic: str = "") -> str:
    """Überleitungen zwischen den Publikationen eines Themas (Vorbild Decker: „Von der Chemotherapie kommen wir zur
    Chirurgie“; Entscheidung der Autorin 2026-11-03: Pflicht vor der ersten Publikation des Themas, vor jeder
    gemeinsamen Würdigung und vor jeder langen Würdigung, sonst gelegentlich). items: [(id, Titel, erster Absatz,
    Art)] in Manuskript-Reihenfolge; required: ids mit Pflicht-Überleitung; max_opt: weitere, freiwillige Stellen."""
    its = "\n\n".join(f"- id {i} | {t}" + (f" | {art}" if art else "") + (" | PFLICHT" if i in required else "")
                       + f"\n  Beginn: {x[:600]}" for i, t, x, art in items)
    first = items[0][0] if items else ""
    prev = (f"Das vorherige Thema im Manuskript war „{prev_topic}“; die Überleitung vor der ersten Publikation darf "
            f"daran anknüpfen, wenn es einen echten Bezug gibt, sonst führt sie neu in das Thema ein.") if prev_topic \
        else "Es ist das erste Thema des Manuskripts; die Überleitung vor der ersten Publikation führt in das Thema ein."
    opt = (f"Zusätzlich darfst du an höchstens {max_opt} weiteren Stellen (nicht PFLICHT) eine Überleitung setzen, "
           f"aber nur gelegentlich und nur bei echtem inhaltlichem Bezug zur vorherigen Publikation (gleiche Frage aus "
           f"anderer Richtung, Wechsel des Verfahrens, Gegenbefund); lieber keine als eine gezwungene.") if max_opt \
        else "Weitere Überleitungen über die PFLICHT-Stellen hinaus sind nicht erlaubt."
    return f"""Die folgenden Publikationen werden in dieser Reihenfolge im Thema „{topic}“ eines ärztlichen \
Fortbildungshandbuchs besprochen. Der Text braucht kurze Überleitungssätze, die den Leser durch das Kapitel führen.

PFLICHT: Vor jeder mit PFLICHT markierten Publikation steht genau EIN Überleitungssatz. Das sind die erste \
Publikation des Themas (id {first}), jede gemeinsame Würdigung mehrerer Studien und jede ausführliche (lange) \
Würdigung. {prev} Vor einer gemeinsamen Würdigung kündigt der Satz an, dass mehrere Studien dieselbe Frage \
untersuchten; vor einer langen Würdigung hebt er hervor, warum diese Arbeit besonders wichtig ist, ohne Ergebnisse \
vorwegzunehmen. Vor der ersten Publikation knüpft der Satz nicht an eine vorherige Publikation an.
{opt}

Je Überleitung: "pub_id" (die id der Publikation, VOR der der Satz steht), "de": EIN deutscher Satz mit höchstens \
25 Wörtern, Wir-Form erlaubt („Von der Systemtherapie kommen wir zur Chirurgie.“, „Vor demselben Hintergrund \
untersuchten gleich zwei Arbeitsgruppen …“), "en": derselbe Satz auf Englisch. Der Satz wiederholt nicht die \
Hinleitung, die am Beginn der Würdigung bereits steht, sondern führt zu ihr hin. Keine Literaturziffern, keine \
Zahlen, kein Gendern, nichts behaupten, was nicht in den Textanfängen steht.

Publikationen:
{its}"""


def invasive_prompt(chapter: str, pubs_block: str) -> str:
    return f"""Für das Handbuchkapitel „{chapter}“ sollen Studien zu interventionellen oder operativen \
Verfahren erkannt werden. Gib für jede Publikation an, ob ihre Hauptfragestellung ein invasives Verfahren \
untersucht: Katheterintervention, Ballon, Stent, Atherektomie, Bypass oder andere Operation, Thrombektomie, \
kathetergesteuerte Lyse, Amputation als Therapie, Ergebnisse nach einer Revaskularisation oder ein Device.
Nicht invasiv sind Studien zu Medikamenten (auch nach einer Revaskularisation, wenn das Medikament die \
Fragestellung ist), Lebensstil, Training, Diagnostik, Epidemiologie, Risikofaktoren und Versorgung.

Publikationen:
{pubs_block}"""


def trial_names_prompt(pubs_block: str) -> str:
    return f"""Nenne für jede Publikation den Namen bzw. das Akronym der klinischen Studie oder des Registers, \
aus dem sie stammt (z. B. BEST-CLI, BASIL-2, SWEDEPAD 2, VOYAGER PAD, API-CAT), so wie er in PubMed im Titel \
oder Abstract steht. Gibt es keinen eindeutigen Studiennamen, gib "" zurück. Erfinde keine Namen und nenne \
keine allgemeinen Abkürzungen (z. B. RCT, PAD, VTE, DOAC, LDL).

Publikationen:
{pubs_block}"""
