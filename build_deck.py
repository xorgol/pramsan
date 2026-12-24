#!/usr/bin/env python3
"""Build parmigiano.apkg and the web app data (docs/data.json) from the local copy of the Malaspina dictionary.

    uv run --with genanki --with wordfreq build_deck.py

Words are ordered by how common their Italian equivalent is today (wordfreq).
Slang (Furbesco), trade jargon, cross-reference stubs and OCR noise are left out.
"""
import collections, csv, difflib, html, json, re, sqlite3, unicodedata
from pathlib import Path
import genanki
from wordfreq import zipf_frequency

ROOT = Path(__file__).resolve().parent
db = sqlite3.connect(f"file:{ROOT/'data/dictionary.sqlite'}?mode=ro", uri=True)
db.row_factory = sqlite3.Row
MIN_ZIPF = 3.0
MAX_PHRASES = 1500

def fold(s):
    return "".join(c for c in unicodedata.normalize("NFD", s.lower()) if c.isalpha())
def toks(s):
    return [t for t in (fold(x) for x in re.split(r"[\s,;.()!?-]+", s)) if t]
def norm(s):
    s = "".join(c for c in unicodedata.normalize("NFD", s.lower()) if not unicodedata.combining(c))
    return re.sub(r"\s+", " ", s).replace("j", "i").strip(" .,;:")
def zipf(w):
    return zipf_frequency(w, "it")
def nice(lemma):
    return lemma.lower().replace("’", "'").strip(" .,;")
def sim(a, b):
    return difflib.SequenceMatcher(None, fold(a), fold(b)).ratio()

ABBR = {"s", "m", "f", "v", "n", "ss", "sm", "sf", "fr", "zo", "nm", "en", "an", "all", "ass", "alt", "att", "poss", "possess", "poet", "pl", "at", "t", "rive",
        "prop", "fig", "dim", "imp", "ecc", "per estens", "per simil", "com", "art", "es", "sin", "ri", "di", "add", "agg", "avv", "sost"}
WORD_IT = re.compile(r"[a-zàèéìíòóùú']+(?: [a-zàèéìíòóùú']+){0,3}")
WORD_PR = re.compile(r"[A-ZÀÈÉÌÍÒÓÙÚÂÊÎÔÛÄËÏÖÜ'’]{2,}")

def clean_eq(v):
    """An Italian equivalent, or None if it is an abbreviation / OCR debris."""
    v = re.sub(r"\s+", " ", v).strip(" .,;:").lower()
    if not WORD_IT.fullmatch(v) or set(v.split()) & ABBR or re.match(r"(e|per|ma|nome) ", v):
        return None
    if any(zipf(w) < 1.0 and zipf(w.replace("j", "i")) < 1.0 for w in re.split(r"[ ']", v) if w):
        return None
    return v

def clean_def(d, limit=220):
    d = re.sub(r"\s+", " ", d or "").strip()
    d = re.sub(r"(^|(?<=[.;] ))V\. (anche )?[A-ZÀ-Ý][\w'’]*( [\w'’]+)?\.?", "", d).strip(" •=")
    if re.search(r"[^\x20-\x7eÀ-ÿ’‘“”–—]", d): return ""
    # cut before a run-in sub-entry (several capitals in a row) picked up by OCR
    d = re.split(r"[A-ZÀ-Ý']{4,}", d)[0].strip()
    if len(d) > limit:
        cut = max(d.rfind(". ", 0, limit), d.rfind("; ", 0, limit))
        d = d[:cut + 1] if cut > 40 else d[:limit].rsplit(" ", 1)[0] + "…"
    else:                                        # fragments of the next entry left at the end by the OCR
        d = re.sub(r"(?:(?<=[.)!?,;:])|(?<=^))[ .,]*(?:[A-ZÀ-Ý]['’]?|\b[A-ZÀ-Ý]{2,3}|'NA|[A-Z]?[a-z]|Mo|Ha|Bi|Sos|\d+|\*)(?:[ ,]+[A-ZÀ-Ý']{1,3})*[ ,]*$", "", d).strip()
        d = re.sub(r"(?<=\w)[,;:]$|(?<=[.)])[,:;']$|(?<=\w)\.['*]$", ".", d)
        d = re.sub(r"(?<!\.)\.\.(?!\.)", ".", d)
    d = re.sub(r";$", "…", d)
    return d if len(d) > 5 else ""

FIXES, fixes_used = {}, set()                    # hand-made corrections, see note.txt
for line in (ROOT / "note.txt").read_text().splitlines():
    if line.startswith("#") or " =" not in line: continue
    k, v = line.split(" =", 1)
    note, *exs = v.split("|")
    FIXES[k.split()[0]] = (note[1:] if note.startswith(" ") else note, [dict(zip(("pr", "it"), x.strip().split(" – "))) for x in exs])
def note_of(e):
    """The entry's note and the examples added by hand."""
    if e["uid"] not in FIXES: return clean_def(e["definition"]), []
    fixes_used.add(e["uid"]); note, exs = FIXES[e["uid"]]
    if note.startswith("-"):
        d = re.sub(r"\s+", " ", clean_def(e["definition"], 10**6))
        head, cut, _ = d.partition(note[1:].rstrip()); assert cut, (e["uid"], note, d)
        note = clean_def(head.rstrip(" ,;"))
        if note[-1:].isalnum(): note += "."
    return note.strip(), exs

SKIP = {"malvasia"}                              # OCR errors found while reviewing
entries = [dict(r) for r in db.execute("select * from dictionary_entries where lemma is not null")]
eqs = collections.defaultdict(list)
for r in db.execute("select * from entry_equivalents where is_proposed=0 order by entry_uid, ordinal"):
    eqs[r["entry_uid"]].append(r["value"])
CAT = {"sost. m.": "s. m.", "sost. f.": "s. f.", "sost. m. pl.": "s. m. pl.", "sost. f. pl.": "s. f. pl.",
       "verbo att.": "verbo", "verbo neutro": "verbo", "verbo neutro pass.": "verbo", "v. a": "verbo",
       "agg. m.": "agg.", "agg. f.": "agg.", "agg.": "agg.", "add.": "agg.", "avverbio": "avv.",
       "pron.": "pron.", "preposizione": "prep.", "interiezione": "inter.", "part.": "part."}
def cat(e): return CAT.get((e["category"] or "").strip(), "")
def src(e): return f"Malaspina, vol. {e['volume']}" + (f", scansione p. {e['pdf_page']}" if e["pdf_page"] else "")

general = [e for e in entries if not e["ambito"]]
lemmas = [e for e in general if e["type"] == "lemma" and WORD_PR.fullmatch(e["lemma"])]
by_uid = {e["uid"]: e for e in entries}
by_lemma = collections.defaultdict(list)
for e in general:
    if e["type"] in ("lemma", "da_rivedere"): by_lemma[fold(e["lemma"])].append(e)
kids = collections.Counter(fold(e["parent_lemma"]) for e in entries if e["parent_lemma"])
tokfreq = collections.Counter(t for e in entries for t in toks(e["lemma"]))
containing = collections.defaultdict(list)
for e in general:
    for t in set(toks(e["lemma"])): containing[t].append(e)

# ---------- phrases ----------
END_BAD = {"di","a","da","in","con","su","per","il","lo","la","i","gli","le","un","una","o","e","che","del","della","al","alla","non","si","ad","ed","od","fig","estens","simil","sim","ecc","detto","cioè","anche"}
phrases = []
for e in general:
    if e["type"] != "locuzione" or not re.fullmatch(r"[A-ZÀ-Ý'’ ]+", e["lemma"]): continue
    t = e["lemma"].split()
    if not 2 <= len(t) <= 7 or any(tokfreq[x] < 3 for x in toks(e["lemma"])): continue
    vals = [re.sub(r"\s+", " ", v).strip(" .,;:") for v in eqs[e["uid"]]]
    d = (e["definition"] or "").strip()
    if not vals or (d and d[0].islower()): continue          # equivalent cut mid-sentence
    if vals[0].count(" ") == 0 and len(vals) > 1 and vals[1][:1].islower(): continue  # wrongly split on "o"
    good = []
    for v in vals:
        v = re.sub(r"^(e|ed|o|od|cioè|per)( anche)? ", "", v, flags=re.I)
        v = re.split(r",? (?:e|ed) (?:fig|per estens|per simil|anche|sim)\b", v)[0]
        w = [x for x in re.split(r"[ ']", v.lower()) if x]
        if not w or not re.fullmatch(r"[A-Za-zÀ-ÿ' ]+", v) or w[-1] in END_BAD or v.lower() in ABBR: break
        if any(zipf(x) < 1.5 and zipf(x.replace("j", "i")) < 1.5 for x in w): break
        good.append(v)
    if not good or len(good[0]) < 3: continue
    pr = nice(e["lemma"])
    if re.search(r"(^| )(da|d'|e|a|in|con|per|o|el|la|il|ch'|n'|dal|dla|del|dil)$", pr) or re.search(r"[A-Z]{2}", "".join(good)):
        continue                                            # cut-off phrase
    if not re.search(r"(ar|er|ir|or)s?$", fold(t[0])) and re.search(r" (d'|da |dal|del|dla|dl'|dil|di )", pr) and sim(pr, good[0]) < .45:
        continue                                            # names of parts of tools, plants etc.
    phrases.append(dict(e=e, pr=nice(e["lemma"]), it="; ".join(good[:3]), d=note_of(e)[0],
                        parent=fold(e["parent_lemma"] or "")))
ph_by_parent = collections.defaultdict(list)
for p in phrases: ph_by_parent[p["parent"]].append(p)

# ---------- words ----------
notes, dropped, unglossed = [], [], []          # dicts: it, pr, tier
used = {}                        # folded lemma -> note
def add(it, pr, e, tier, z, attested="", theme=""):
    k = fold(pr)
    if k in used and tier != 1: return None
    n = dict(it=it, pr=pr, e=e, tier=tier, z=z, attested=attested, theme=theme, var=[], syn=[])
    used[k] = n; notes.append(n); return n

def curated(name, tier):
    theme = ""
    for line in (ROOT / name).read_text().splitlines():
        if line.startswith("## "): theme = line[3:].strip()
        if not line.strip() or line.startswith("#"): continue
        it, pr = (x.strip() for x in line.split(" = "))
        pr, _, uid = (x.strip() for x in pr.partition("@"))
        mains = [norm(x.strip(" ?")) for x in it.split(",")]
        main = it.split(",")[0].strip(" ?").lower()
        if uid:
            e = by_uid[uid]; assert fold(e["lemma"]) == fold(pr), (pr, e["lemma"])
            add(it, pr, e, tier, zipf(main), theme=theme); continue
        cand = by_lemma.get(fold(pr), []) if " " not in pr else [e for e in general if fold(e["lemma"]) == fold(pr)]
        def fit(e):
            txt = [norm(v) for v in eqs[e["uid"]]]
            return any(m in txt for m in mains) * 3 + any(re.search(rf"\b{re.escape(m)}\b", x) for m in mains for x in txt + [norm(e["definition"] or "")[:80]]) * 2 + (e["type"] == "lemma") * .5
        cand = sorted(cand, key=fit, reverse=True)
        if cand and fit(cand[0]) >= 2: add(it, pr, cand[0], tier, zipf(main), theme=theme)
        elif containing.get(fold(pr)) or cand:
            c = sorted(cand or containing[fold(pr)], key=lambda e: (-(fit(e) >= 2), len(e["lemma"])))[0]
            add(it, pr, c, tier, zipf(main), attested=nice(c["lemma"]), theme=theme)
            if fit(c) < 2: unglossed.append((pr, it, nice(c["lemma"])))
        else: dropped.append((name, it, pr))
curated("essenziali.txt", 1)
curated("altre_parole.txt", 2)

pairs = collections.defaultdict(list)
for e in lemmas:
    for i, v in enumerate(eqs[e["uid"]]):
        v = clean_eq(v)
        if v and " " not in v and "'" not in v and zipf(v) >= MIN_ZIPF and len(v) > 2:
            pairs[fold(e["lemma"])].append((v, i, e, sim(e["lemma"], v)))
best = []
for k, ps in pairs.items():
    v, i, e, s = max(ps, key=lambda p: p[3] * 2 - p[1] * .5 + zipf(p[0]) * .12)
    if s >= .6 and i <= 2: best.append((zipf(v) + min(kids[k], 20) / 40 - i * .2, v, e, s))
best.sort(key=lambda b: -b[0])
have = collections.defaultdict(list)
for n in notes:
    for part in n["it"].split(","): have[fold(part)].append(n)
identical = 0
for z, v, e, s in best:
    pr = nice(e["lemma"])
    if fold(pr) in used or pr in SKIP: continue
    if fold(pr) == fold(v): identical += 1; continue        # same as Italian, nothing to learn
    twin = next((n for n in have[fold(v)]), None)
    if twin:                                   # same Italian word: spelling variant or synonym, no extra card
        (twin["var"] if sim(pr, twin["pr"]) >= .75 else twin["syn"]).append(pr); continue
    n = add(v, pr, e, 2, z); have[fold(v)].append(n)

t1 = [n for n in notes if n["tier"] == 1]
rest = sorted((n for n in notes if n["tier"] == 2), key=lambda n: -n["z"])
for i, n in enumerate(rest): n["tier"] = 2 if i < 1000 else 3
fresh, taken = len(notes), set(used)            # words added later: always after the others, so nothing already published moves
curated("nuove_parole.txt", 3)
fresh = notes[fresh:]
assert not {fold(n["pr"]) for n in fresh} & taken and len({fold(n["pr"]) for n in fresh}) == sum(" @" in x for x in (ROOT / "nuove_parole.txt").read_text().splitlines()[1:])
words = t1 + rest + fresh
order = {fold(n["pr"]): i for i, n in enumerate(words)}

# ---------- themes and corrections for the less common words, see altre_lezioni.txt ----------
more, left_out, gloss, theme = collections.OrderedDict(), set(), {}, ""
for line in (ROOT / "altre_lezioni.txt").read_text().splitlines():
    if line.startswith("## "): theme = line[3:].strip()
    elif not line.strip() or line.startswith("#"): continue
    elif theme == "Traduzioni corrette": k, v = line.split(" = "); gloss[fold(k)] = v.strip()
    else:
        ids = [fold(x) for x in line.split(",")]
        if theme == "Fuori dalle lezioni": left_out |= set(ids)
        else: more[theme] = ids
listed = [x for v in more.values() for x in v] + sorted(left_out)
for n in fresh: more.setdefault(n["theme"], []).append(fold(n["pr"])); listed.append(fold(n["pr"]))
assert len(listed) == len(set(listed)) and set(listed) | set(gloss) <= {fold(n["pr"]) for n in words if n["tier"] == 3}
for n in words:
    n["key"] = n["it"]                          # the card's identity in Anki: corrections must not change it
    n["it"] = gloss.get(fold(n["pr"]), n["it"])

modern = lambda v: fold(v.replace("j", "i"))      # telajo is just the old spelling of telaio
NOT_IT = {"prevèder: ve dere avanti", "biastumar: attaccarla a dio", "comprometter: porre a rischio", "costeggiar: navigar terra terra", "aderir: aderire seguitare una parte", "carezzar: tener in vezzi", "esternar: esternare voce dell'uso", "infilar: infilare per infilzare", "riferir: riferire ed anche denunziare", "sbandares: scorrere la cavallina", "sparpatlar: ed anche spiattellare", "zitar: citare per addurre", "astratt: astratto per distratto", "dsafitta: casa o sim", "porzión: porzione d' oste", "cagg: quaglio od abomaso", "merluzz: nasello o merluzzo", "carcagn: calcagno e calcagna", "boja: strozzino", "riflession: riflessione per considerazione", "indecision: incertezza ma non indecisione", "uditori: uditorio o auditorio", "sterlen: o lira sterlina", "indirettament: indirettamente per modo indiretto", "rassegnares: compor l'animo", "fortificares: mettersi a fortezza", "armètters: rizzarsi a panca", "splar: pelare torre il pelo", "sbalanzar: fare all' altalena", "smostazzar: ed anche rinfacciare", "strigares: provocarsi", "traveder: divedere", "diroccar: disfare", "pascla: pascolato", "tangher: sterpone", "inesigibil: fogno", "sfiada: sfiatato", "deplorabil: deplorando", "bavulén: bauletto diminut", "ftén'na: fet tuccia", "dissentaria: dissent ria", "balosson: ribaldo ne", "paisanazz: martignone", "sbajaffon: bajone", "bnon: accr", "preparativ: appresto", "ciricici: pissi", "balavustra: balaustrate", "rospett: botticella", "litighén: pizzica quistioni", "calzolar: calzolaro", "sgussa: femmina", "increspares: divenir grinzoso", "destopp: schiuso", "spolvrén'na: granatino", "impozza: avvallato", "vojar: allor cere", "imbestiar: arrovellarsi dar nelle furie", "giubilar: giojre", "stomgar: intr", "trasparir: intr", "ansios: ed anche bramoso", "arvist: da ravvedere", "despgna: cioè libe ro", "casament: od anche più case", "avintor: bottegajo", "bambinon: bambo lone", "fattarèll: altrim", "pistolès: squartato jo", "farisèll: truffatore e sim", "tuttavia: cioè nondimeno", "disnarén: pastello", "vogar: marinare", "degnares: avere a degno", "adular: assentare",
          "pass", "om", "rif", "voce cont", "e", "prep", "terminato ec", "da ammazzare", "cioè scimunito", "cioè pratico", "farsi farsi franco",
          "ed anche rialto", "allura", "squar cione", "informato", "voce", "da lung da lunge", "impatto", "votate", "pro pro", "da crescere", "cautela", "facendone",
          "immediatamente", "ciociara", "croce", "dit", "ap", "propr", "ra", "ferro", "arpal tatore", "metallo elettro", "al datto", "succedere per avvenire", "dar figura o descrivere", "confuso da confondere", "bolte", "ed anche grattato", "ed anche sbrigare", "ghirlanda", "dvoltares: opinione", "bacio", "fischiato", "leggermente bruciare", "ne troppo ne poco", "roccioso", "publicar: gridare", "scarpar: calzo", "scarpar: mettere a scarpe", "zlar: intr", "stentar: intr", "scampazzar: intr", "strantender: intr", "suponer: intr", "vsigant: figur", "occén: diminut", "chile: fem", "gata: gutta", "cartapègra: carla pecorina", "pita: tacca", "stipendia: provvisionato che ha stipendio", "sbozzar: imporre", "lansament: bussa", "scoffia: bonetto cresta", "fabisogn: il neccessario", "pasquetta: epifanio", "bergnocla: bozzolo", "scrocòn: arciere", "sbrajament: busso", "verdaster: verdicchio", "lesta: vispa", "scurirs: annotare", "blètt: concio", "S. In", "s. in"}   # OCR debris
for n in words:
    e = n["e"]
    mine = [] if n["attested"] else [v for v in map(clean_eq, eqs[e["uid"]]) if v]
    have_it = {fold(x) for x in n["it"].split(",")}
    n["other"] = [v for v in dict.fromkeys(mine) if fold(v) not in have_it and not (n in fresh and ({v, f"{n['pr']}: {v}"} & NOT_IT or modern(v) in have_it))][:4]
    n["d"], added = ("", []) if n["attested"] else note_of(e)
    exs = sorted(ph_by_parent[fold(n["pr"])], key=lambda p: (len(p["pr"].split()), len(p["it"])))
    n["ex"] = (added + [p for p in exs if sim(p["pr"], n["pr"]) < .95 and fold(p["pr"]) not in {fold(x["pr"]) for x in added}
                       and not (n in fresh and re.search(r"\b(cul|merda)\b", p["pr"]))])[:3]
assert fixes_used == set(FIXES), ("not used:", set(FIXES) - fixes_used)

ph_sel = sorted((p for p in phrases if p["parent"] in order),
                key=lambda p: (order[p["parent"]] // 100, len(p["pr"].split())))
seen, per, out = set(), collections.Counter(), []
for p in ph_sel:
    if fold(p["pr"]) in seen or fold(p["pr"]) in order or per[p["parent"]] >= 15: continue
    if sim(p["pr"], p["it"]) > .92: continue    # transparent, nothing to learn
    seen.add(fold(p["pr"])); per[p["parent"]] += 1; out.append(p)
phrases_out = out[:MAX_PHRASES]

# ---------- Capacchi's modern spellings ----------
def cap_forms(s):
    """'†a, *b' -> ['a (antiquato)', 'b (raro)']"""
    marks = {"†": " (antiquato)", "*": " (raro)"}
    return [x.lstrip("†*") + marks.get(x[0], "") for x in (y.strip() for y in s.split(",")) if x]
capacchi = {}
for line in (ROOT / "capacchi.txt").read_text().splitlines():
    if line.startswith("#") or " = " not in line: continue
    pr, rest = line.split(" = ")
    forms, pages = rest.split("@")
    same, _, other = forms.partition("~")
    refs = [f"vol. {v}, scansione p. {p}" for v, p in (x.strip().split("/") for x in pages.split(","))]
    capacchi[pr.strip()] = (cap_forms(same), cap_forms(other), "Capacchi, " + "; ".join(refs))
assert {n["pr"] for n in t1} <= set(capacchi) <= {n["pr"] for n in words}, set(capacchi) - {n["pr"] for n in words}
for n in words:
    same, other, ref = capacchi.get(n["pr"], ([], [], ""))
    n["cap"], n["capd"], n["capsrc"] = [x for x in same if x != n["pr"]], other, ref

# ---------- Anki ----------
CSS = """.card{font-family:Georgia,serif;font-size:20px;text-align:center;line-height:1.45;max-width:36rem;margin:0 auto;padding:1rem}
.w{font-size:34px;font-weight:bold}.c{font-size:15px;opacity:.65;font-style:italic}.d{margin-top:.8rem;font-size:17px}
.x{margin-top:1rem;font-size:16px;text-align:left;border-left:3px solid #c9a227;padding-left:.8rem}
.v{font-size:16px;margin-top:.5rem}.s{margin-top:1.2rem;font-size:12px;opacity:.55}"""
BACK = """{{#Altri}}<div class=v>anche: {{Altri}}</div>{{/Altri}}{{#Varianti}}<div class=v>varianti: {{Varianti}}</div>{{/Varianti}}
{{#Sinonimi}}<div class=v>si dice anche: {{Sinonimi}}</div>{{/Sinonimi}}{{#Definizione}}<div class=d>{{Definizione}}</div>{{/Definizione}}
{{#Esempi}}<div class=x>{{Esempi}}</div>{{/Esempi}}<div class=s>{{Fonte}}</div>"""
W = genanki.Model(1784201856, "Parmigiano – parola",
    fields=[{"name": f} for f in ("Parmigiano","Italiano","Categoria","Altri","Varianti","Sinonimi","Definizione","Esempi","Fonte","ID")],
    templates=[
      {"name": "Parmigiano → Italiano", "qfmt": "<div class=w>{{Parmigiano}}</div>",
       "afmt": "{{FrontSide}}<hr id=answer><div class=w>{{Italiano}}</div><div class=c>{{Categoria}}</div>" + BACK},
      {"name": "Italiano → Parmigiano", "qfmt": "<div class=c>in parmigiano?</div><div class=w>{{Italiano}}</div><div class=c>{{Categoria}}</div>",
       "afmt": "{{FrontSide}}<hr id=answer><div class=w>{{Parmigiano}}</div>" + BACK}], css=CSS, sort_field_index=0)
P = genanki.Model(1784201857, "Parmigiano – espressione",
    fields=[{"name": f} for f in ("Parmigiano","Italiano","Definizione","Parola","Fonte","ID")],
    templates=[{"name": "Parmigiano → Italiano", "qfmt": "<div class=w>{{Parmigiano}}</div>",
      "afmt": "{{FrontSide}}<hr id=answer><div class=w style='font-size:26px'>{{Italiano}}</div>{{#Definizione}}<div class=d>{{Definizione}}</div>{{/Definizione}}<div class=s>{{Parola}} · {{Fonte}}</div>"}], css=CSS)
ABOUT = """Vocabolario di base del dialetto parmigiano, dal <i>Vocabolario parmigiano-italiano</i> di Carlo Malaspina (1856–59), database digitale di FuoriFuoco APS (mocodit.fuorifuocoaps.org).
Le forme segnate <b>(Capacchi)</b> vengono, con il permesso, dal <i>Dizionario italiano-parmigiano</i> di Guglielmo Capacchi (Artegrafica Silva, 1992).
Grafia ottocentesca: <b>oeu</b> = eu francese; <b>é</b> chiusa, <b>è</b> aperta; <b>n'n</b>, <b>s'c</b>: le due lettere si pronunciano staccate."""
NAMES = {1: "Parmigiano::1 Essenziali", 2: "Parmigiano::2 Parole comuni", 3: "Parmigiano::3 Altre parole", 4: "Parmigiano::4 Espressioni"}
decks = {0: genanki.Deck(1784201800, "Parmigiano", ABOUT)}
decks.update({i: genanki.Deck(1784201800 + i, n, ABOUT) for i, n in NAMES.items()})
h = html.escape
rows = []
for i, n in enumerate(words):
    e = n["e"]
    ex = "<br>".join(f"<b>{h(p['pr'])}</b> – {h(p['it'])}" for p in n["ex"])
    source = src(e) + (f" (in «{n['attested']}»)" if n["attested"] and fold(n["attested"]) != fold(n["pr"]) else "")
    if n["pr"] in {u[0] for u in unglossed}: source += " – traduzione aggiunta a mano, non data dal vocabolario"
    if n["capsrc"]: source += " · " + n["capsrc"]
    c = "" if n["attested"] else cat(e)
    f = [n["pr"], n["it"], c, ", ".join(n["other"]), ", ".join(dict.fromkeys(n["var"])), ", ".join(list(dict.fromkeys(n["syn"]))[:3]), n["d"]]
    # no new Anki field for Capacchi: changing the note type would stop existing decks from updating
    label = lambda xs: [x[:-1] + ", Capacchi)" if x.endswith(")") else x + " (Capacchi)" for x in xs]
    g = f[:4] + [", ".join(filter(None, [f[4], *label(n["cap"])])), ", ".join(filter(None, [f[5], *label(n["capd"])])), f[6]]
    decks[n["tier"]].add_note(genanki.Note(W, [h(x) for x in g] + [ex, h(source), e["uid"]],
        guid=genanki.guid_for("parmigiano-w", fold(n["pr"]), n["key"]), due=i))
    rows.append([NAMES[n["tier"]].split("::")[1]] + f + [source, ", ".join(n["cap"]), ", ".join(n["capd"])])
for i, p in enumerate(phrases_out):
    decks[4].add_note(genanki.Note(P, [h(p["pr"]), h(p["it"]), h(p["d"]), h(nice(p["e"]["parent_lemma"])), src(p["e"]), p["e"]["uid"]],
        guid=genanki.guid_for("parmigiano-p", p["e"]["uid"]), due=i))
    rows.append(["4 Espressioni", p["pr"], p["it"], "", "", "", "", p["d"], src(p["e"]), "", ""])
genanki.Package(list(decks.values())).write_to_file(ROOT / "parmigiano.apkg")
with open(ROOT / "parmigiano.csv", "w", newline="") as fh:
    w = csv.writer(fh); w.writerow("mazzo parmigiano italiano categoria altri_significati varianti sinonimi definizione fonte grafia_capacchi altra_parola_capacchi".split()); w.writerows(rows)

# ---------- web app (docs/) ----------
RUDE = re.compile(r"cag|merd|cul|pis|stupr|puttan|bordell|cazz|fott|ebre|giude|coion|coglion|ruffian")
def web(key, pr, it, tier, src, **kw):
    d = dict(id=key, p=pr, i=it, t=tier, s=src); d.update({k: v for k, v in kw.items() if v}); return d
items = []
for n, row in zip(words, rows):
    _, pr, it, c, _, _, _, d, source, _, _ = row
    items.append(web(fold(pr), pr, it, n["tier"], source, c=c, a=n["other"], v=list(dict.fromkeys(n["var"])),
        y=list(dict.fromkeys(n["syn"]))[:3], k=n["cap"], kd=n["capd"], d=d, x=[[p["pr"], p["it"]] for p in n["ex"]],
        o=int(max(sim(pr, x) for x in it.split(",")) < .6)))
for p in phrases_out:
    items.append(web(p["e"]["uid"], p["pr"], p["it"], 4, src(p["e"]), d=p["d"]))
def chunks(ids, size):
    k = max(1, round(len(ids) / size)); return [ids[i * len(ids) // k:(i + 1) * len(ids) // k] for i in range(k)]
themes = collections.OrderedDict()
for n in t1: themes.setdefault(n["theme"], []).append(fold(n["pr"]))
common = [w["id"] for w in items if w["t"] == 2 and not RUDE.search(w["p"] + " " + w["i"])]
idioms, theme = collections.OrderedDict(), ""          # hand-picked, with modern Italian glosses
by_id = {w["id"]: w for w in items}
for line in (ROOT / "espressioni.txt").read_text().splitlines():
    if line.startswith("## "): theme = line[3:].strip()
    elif " = " in line and not line.startswith("#"):
        uid, gloss = line.split(" = ", 1)
        w = by_id.get(uid)
        if not w:
            p = next(p for p in phrases if p["e"]["uid"] == uid)
            w = web(uid, p["pr"], p["it"], 4, src(p["e"]), d=p["d"]); items.append(w)
        w["m"], w["i"] = w["i"], gloss           # m = Malaspina's own rendering
        idioms.setdefault(theme, []).append(uid)
sentences, theme = collections.OrderedDict(), ""       # completion exercises: t=5, g=[before, answer, after], l=id of the missing word
lesson_words = {fold(n["pr"]) for n in t1} | set(common)
for line in (ROOT / "frasi.txt").read_text().splitlines():
    if line.startswith("## "): theme = line[3:].strip()
    elif " = " in line and not line.startswith("#"):
        uid, text, it = line.split(" = ")
        before, ans, after = re.fullmatch(r"(.*)\[(.+)\](.*)", text).groups()
        lemma = None if ans.endswith(">") else fold(ans)
        assert lemma is None or lemma in lesson_words, ("not a lesson word", line)
        ans = ans.rstrip(">"); s = before + ans + after
        close = sim(s, by_uid[uid]["lemma"]); assert close > .88, ("too far from the source", s, by_uid[uid]["lemma"], close)
        old = by_id.get(uid); assert not any(uid in x for x in idioms.values()) and uid not in {x for y in sentences.values() for x in y}, uid
        w = web(uid, s, it, 5, src(by_uid[uid]), g=[before, ans, after], l=lemma)
        if old: items[items.index(old)] = {**w, **{k: old[k] for k in ("d",) if k in old}, "m": old["i"]}
        else: items.append(w)
        sentences.setdefault(theme, []).append(uid)
by_id = {w["id"]: w for w in items}
rest = [w for w in items if w["t"] == 3 and w["id"] not in set(listed)]
def kind(w):
    if w.get("c", "verbo") == "verbo" and re.search(r"([aeiou]r|[aei]rs|res)$", fold(w["p"])) and re.search(r"(are|ere|ire|rre|rsi)$", w["i"]): return "Verbi"
    return "Aggettivi" if w.get("c") in ("agg.", "part.") else "Parole varie"
others = [dict(name=f"{k} {i + 1}", lessons=chunks(u, 8)) for k in ("Verbi", "Aggettivi", "Parole varie")
          for i, u in enumerate(chunks([w["id"] for w in rest if kind(w) == k], 80))]
themed = [dict(name=t, lessons=chunks(ids, 8)) for t, ids in more.items()] + others
base = [re.sub(r" \d+$", "", u["name"]) for u in themed]      # "In casa 2" goes right after "In casa"
rank = {b: (b in ("Verbi", "Aggettivi", "Parole varie"), base.index(b)) for b in base}
themed.sort(key=lambda u: (rank[re.sub(r" \d+$", "", u["name"])], int((re.search(r"\d+$", u["name"]) or [1])[0])))
path = [dict(name="Essenziali", units=[dict(name=t, lessons=chunks(ids, 6)) for t, ids in themes.items()]),
        dict(name="Parole comuni", units=[dict(name=f"Parole comuni {i + 1}", lessons=chunks(u, 8)) for i, u in enumerate(chunks(common, 40))]),
        dict(name="Espressioni", units=[dict(name=t, lessons=chunks(ids, 5)) for t, ids in idioms.items()]),
        dict(name="Frasi", units=[dict(name=t, lessons=chunks(ids, 6)) for t, ids in sentences.items()]),
        dict(name="Altre parole", free=1, units=themed)]
(ROOT / "docs").mkdir(exist_ok=True)
(ROOT / "docs/data.json").write_text(json.dumps(dict(items=items, path=path), ensure_ascii=False, separators=(",", ":")))
print("web app:", len(items), "entries,", [(s["name"], len(s["units"]), sum(len(u["lessons"]) for u in s["units"])) for s in path])
print("words per deck:", dict(collections.Counter(n["tier"] for n in words)), "phrases:", len(phrases_out), "of", len(out), "eligible")
print("present in the dictionary, but this meaning is not spelled out there:", unglossed)
print("identical to Italian, skipped:", identical)
print("dropped, not in dictionary:", dropped)
