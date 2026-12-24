#!/usr/bin/env python3
"""Build parmigiano.apkg and the web app data (docs/data.json) from the local copy of the Malaspina dictionary.

    uv run --with genanki --with wordfreq build_deck.py

Words are ordered by how common their Italian equivalent is today (wordfreq).
Slang (Furbesco) and trade jargon only go in the app's dictionary; cross-reference stubs and OCR noise are left out.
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

# ---------- repairs to words damaged by the scan ----------
ODD = str.maketrans({"İ": "Ì", "Ị": "Ì", "Ī": "Ì", "Ū": "Ù", "Ů": "Ù", "Ŭ": "Ù", "Ě": "È", "Ẻ": "È", "Ẽ": "È", "Ē": "È", "Ĕ": "È", "Ă": "À", "Ą": "À", "Ā": "À", "Ŏ": "Ò", "Ō": "Ò", "’": "'"})
JOIN = re.compile(r"\b([Dd]el|[AaDdNn]?al|[Nn]el|[Cc]ol|[Ss]ul) (l[aoe]\b(?! [a-z]+(?:are|ere|ire)\b)|l')")      # "del la" is a line break left by the scan
seen_in = collections.Counter()                  # in how many entries each Italian word occurs
for e in entries:
    seen_in.update({norm(t) for t in re.findall(r"[^\W\d_]{2,}", " ".join(eqs[e["uid"]]) + " " + (e["definition"] or ""))})
tri = collections.Counter(x[i:i + 3] for w in seen_in if seen_in[w] >= 3 and zipf(w) >= 1.5 for x in ["^" + w + "$"] for i in range(len(x) - 2))
def italian(t):
    """A rare word (sgozzino, rimbattere) made only of letter groups usual in Italian, unlike most scan errors."""
    x = "^" + norm(t) + "$"
    return len(t) >= 5 and x[-2] in "aeio" and all(tri[x[i:i + 3]] >= 8 for i in range(len(x) - 2))
def known(t): return zipf(t) > 0 or zipf(t.replace("j", "i")) > 0 or seen_in[norm(t)] >= 3
SHORT = set("a ad ai al c che chi ci co col con d da dai dal de dei del di do dì due e ed è fa far fra fu gli ha ho i il in io l la le lo m ma mi mio n ne nè nei nel no non o od oh per più più po pel pe pei poi pro qua que qui re sa se sè si sì so sta su sui sul sua suo suoi t te ti tra tre tu un una uno v va vi via zia zio ora oro olo api ape aja aia arco uva uve olio osso bue".split())
KEEP = set("cozzoni scuza savore deputare mobiliate ipocrito lurco cicla morfea camamilla palmita circea bibbio surto ranno riquadra stoffo vanilia perlo".split())   # not scan errors, or not these ones
def unswap(t):
    """Undo a letter mix-up of the scan (u/n, c/e, l/t...) when that gives an ordinary word."""
    w = t.lower()
    if w == "sotterranec": return "sotterranee"
    if len(w) < 5 or w in KEEP or known(w) or italian(w): return t
    opts = {w[:m.start()] + y + w[m.end():] for a, b in ("un", "ce", "lt", "li", "fs", "hb", "co", "ao", "ec", "vy", "rt", "it", ("rn", "m"), ("ni", "m"), ("in", "m"), ("ii", "n")) for x, y in ((a, b), (b, a)) for m in re.finditer(x, w)}
    best = max((x for x in opts if x[-1] in "aeioàèéìòù"), key=zipf, default=w)
    if zipf(best) < 2.6: return t
    return best if t.islower() else best.capitalize()
def split(a, b, dot):
    """Are a and b the two halves of one word? Only if the whole is ordinary and at least one half is not."""
    z = zipf(a + b)
    if b in ("la", "lo", "le", "li") and re.search("[aei]r$", a) and len(a) > 3: return False      # "applicar la cosa"
    if z < 2.5 or b in KEEP or a in KEEP or b == "o" or not (a + b).isalpha() or dot and len(b) < 3 and b in ("es", "sim", "s"): return False
    if not known(a) or not known(b): return True
    weak = min((zipf(x) for x in (a, b) if x not in SHORT), default=9)
    return weak < z - 1.5 and (len(a) > 2 or a not in SHORT or zipf(b) < 2.5) and (len(b) > 2 or b not in SHORT or zipf(a) < 3)
def mend(s):
    """Rejoin the words that the scan split at the end of a line."""
    s = re.sub(r"[^\W\d_]+", lambda m: unswap(m[0]), s)
    s = JOIN.sub(lambda m: m[1] + m[2], re.sub(r"\s+", " ", s))
    out = []
    for t in s.split(" "):
        if out:
            a, b = re.fullmatch(r"\W*(\w+)", out[-1]), re.match(r"(\w+)(?!['.]\w)", t)
            if a and b and b[1].islower() and split(a[1].lower(), b[1], re.fullmatch(r"\w+\.", t)):
                out[-1] += t; continue
        out.append(t)
    return " ".join(out)
# corrections by hand: trade terms, slang and phrases
hand, heads, in_lessons = {}, {}, set()
if (ROOT / "mestieri.txt").exists():
    for line in (ROOT / "mestieri.txt").read_text().splitlines():
        if line.strip() and not line.startswith("#"): k, v = line.split(" =", 1); k, _, w = k.partition(" > "); in_lessons |= {k.split()[0]} if k.endswith(" lesson") else set(); hand[k.split()[0]] = v.strip(); heads[k.split()[0]] = w.strip()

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

for p in phrases:
    if p["e"]["uid"] in in_lessons: p["it"] = "; ".join(x.strip() for x in hand[p["e"]["uid"]].split(";"))
    p["it"], p["d"] = mend(p["it"]), mend(p["d"])
for n in words: n["d"] = mend(n["d"])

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

# ---------- trade terms, slang and set phrases: only in the app's dictionary (docs/mestieri.json) ----------
# Fixes and exclusions by hand are in mestieri.txt.
def modern_it(v): return re.sub(r"ii\b", "i", re.sub(r"j", "i", re.sub(r"J", "I", v)))
PROPER = set("Dio Madonna Maria Giove Venere Marte Cristo Pasqua Natale Spagna Francia Germania Olanda Inghilterra Venezia Genova Napoli Firenze Milano Parma Roma Bologna Turchia India Giovanni Giuseppe Antonio Pietro Paolo Giuda Giudea Salomone Adamo Ercole Levante Lombardia Fiandra Prussia Persia Siena Lucca Po America Egitto".split())
def gloss_of(v):
    """An Italian equivalent fit to be shown, or None."""
    v = re.sub(r"\(.*?\)|^(E|O|Ed|Od|Per|Cioè) (?!lo più)", "", v).replace("’", "'").strip(" .,;:-")
    v = mend(v[:1].upper() + v[1:]) if v[:2] != v[:2].lower() or " " in v else v
    if not re.fullmatch(r"[A-ZÀ-Ý]['a-zà-ÿ][A-Za-zà-ÿ']*(,? [A-Za-zà-ÿ']+){0,7}", v): return None
    ws = [w for w in re.split(r"[ ',]+", v.lower()) if w]
    if len(v) < 3 or set(ws) & (ABBR - {"en", "all", "di", "at", "com", "es", "ri", "sin"}) or ws[-1] in END_BAD or not all(known(w) or italian(w) for w in ws) or ws[0] in ("voce", "vedi", "ed", "vale", "dicesi", "lo", "che", "di", "de", "dei", "ecc", "sim") or ws[-1] in ("impropr", "libr", "propr", "volg", "tosc", "fior"): return None
    if any(len(w) < 4 and w not in SHORT and zipf(w) < 3.3 or len(w) < 3 and w not in SHORT for w in ws): return None
    if any(zipf(w) < 1.3 and seen_in[norm(w)] < 3 and not italian(w) for w in ws): return None
    return re.sub(r"\w+", lambda m: m[0] if m[0] in PROPER else m[0].lower(), modern_it(v))
LABEL = re.compile(r"^(?:(?:s\. ?[mf]\.|add\.|att\.|[a-z]{1,3}\.?) )?\W{0,3}(T\. ?(?:d['’]|de['’]|di|degli|dei|della)? ?[A-Z][a-z]+\.?)\s*")
raw_label = {}
for e in entries:
    if e["ambito"] and e["ambito_raw"]: raw_label.setdefault(re.sub(r"[^a-z]", "", e["ambito_raw"].lower()), e["ambito"])
AMBITI = {"Furbesco": "gergo", "Giuoco": "gioco", "del Giuoco del Bigliardo": "biliardo", "Bigliardo": "biliardo", "Giuoco fanciullesco": "gioco", "Orivolaj": "orologiai", "Oriuolaj": "orologiai",
          "Ittiologia": "pesci", "Ornitologia": "uccelli", "Entomologia": "insetti", "Micologia": "funghi", "Conchiologia": "conchiglie", "Erpetologia": "rettili", "Botanica": "piante", "Zoologia": "animali", "Storia naturale": "animali",
          "Legnajuoli": "falegnami", "Cavallerizzl": "equitazione", "Sartori": "sarti", "Tapezzieri": "tappezzieri", "Fornej": "fornaciai", "Beccaj": "macellai", "Scarpellini": "scalpellini", "Tipografi": "stampatori", "Bachicultori": "bachicoltori", "Bigattieri": "bachicoltori",
          "Navicellaj": "navigazione", "Navichieri": "navigazione", "Barcajuoli": "navigazione", "Squerajuoli": "costruttori di barche", "Militare": "militari", "Legali": "legge", "Ecclesiastico": "chiesa", "Fabbri Ferraj": "fabbri", "Ferriera": "ferriere", "Cartiera": "cartai", "Forense": "legge",
          "Contadinesco": "contadini", "Calzettaje": "calzettai", "Crestaje": "modiste", "Cuochi": "cucina", "Ballerini": "ballo", "Danzatori": "ballo", "Grammatici": "grammatica", "Orticultori": "orticoltori", "Ostetricia": "medicina", "Ostetrici": "medicina", "Anatomia": "medicina", "Chirurgia": "medicina",
          "Maniscalchi": "veterinaria", "Uffizio": "uffici", "Belle Arti": "belle arti", "Arti e Mestieri": "mestieri", "Fornaj": "panettieri", "Panattieri": "panettieri", "Falegnami": "falegnami", "Cancelleria": "uffici", "Gettatori (di caratteri)": "fonditori di caratteri", "Giuoco del Bigliardo": "biliardo", "Formaj": "caciai"}
def trade(a): return AMBITI.get(a) or modern_it(a).lower()
shown = {n["e"]["uid"] for n in words} | {p["e"]["uid"] for p in phrases_out} | {w["id"] for w in items}
known_pairs = {(fold(w["p"]), fold(x)) for w in items for x in [*w["i"].split(","), *w.get("a", [])]}
FRASE = re.compile(r"\b(us(at|as)\w*|voce|V\.|nome)\b.{0,60}\b(fras[ei]|mod[io]|dettat[oi])\b", re.I)
by_parent = collections.defaultdict(list)
for i, e in enumerate(entries): e["n"] = i
for e in entries:
    if e["parent_lemma"]: by_parent[(e["volume"], fold(e["parent_lemma"]))].append(e)
pick, only = [], collections.Counter()           # (entry, label, definition)
for e in entries:
    d = e["definition"] or ""
    if e["ambito"]: pick.append((e, trade(e["ambito"]), d)); continue
    m = LABEL.match(d)
    a = m and raw_label.get(re.sub(r"[^a-z]", "", m[1].lower()))
    if a: pick.append((e, trade(a), "=" + d[m.end():])); continue
    if e["type"] in ("lemma", "da_rivedere") and FRASE.search(" ".join(eqs[e["uid"]]) + " " + d):
        pick += [(k, "frase", k["definition"] or "") for k in by_parent[(e["volume"], fold(e["lemma"]))] if not k["ambito"] and abs(int(k["uid"].split("-")[1]) - int(e["uid"].split("-")[1])) < 40]
extra, lost, twice = [], [], set()
for e, label, d in pick:
    uid = e["uid"]
    if uid in shown or uid in twice or hand.get(uid) == "-": continue
    pr = heads.get(uid, "").upper() or re.sub(r"\s+", " ", re.sub(r"[.:;]", " ", e["lemma"].translate(ODD))).strip(" ,-")
    if not re.fullmatch(r"[A-ZÀ-Ý' ,()-]{2,60}", pr) or len(fold(pr)) < 2 or re.search(r"(^| )(D'|DA|DEL|DLA|DI|E|EL|LA|IL|IN|O|CON|PER)$", pr): lost.append((uid, label, e["lemma"], "voce")); continue
    pr = pr.lower()
    g = [x for x in map(gloss_of, eqs[uid]) if x]
    if d.startswith("="):                        # the label was still in the text: what follows it is the translation
        d = d[1:]; head = re.match(r"[A-ZÀ-Ý][^.;:]{2,60}(?=[.;:]|$)", d)
        g = [x for x in map(gloss_of, re.split(r", (?=[A-ZÀ-Ý])", head[0]) if head else []) if x] or g
        if head and g: d = d[head.end():].strip(" .;:")
    if hand.get(uid): g = [x.strip() for x in hand[uid].split(";")]
    d = clean_def(mend(d))
    if d and sum(not known(t.lower()) for t in re.findall(r"[^\W\d_]{3,}", d)) > .12 * len(d.split()): d = ""
    g = list(dict.fromkeys(x for x in g if x))[:4]
    if not g and d and d[0].isupper():           # no single-word translation: the beginning of the definition
        m = re.match(r"[^.;:]{12,90}(?=[.;:]|$)", d)
        if m: m = re.match(r"(.*?\w)(?:,? (?:e|o|od|ed))?(?:,? (?:dett|chiamat|nominat)[aoei])?(?:,? (?:da|di|de'|dai|dal))?(?: (?:L|Linn|Lin|Lamk|sim|simili))?$", m[0])
        if m: m = re.match(r".*", m[1])
        if m and len(m[0]) > 11 and m[0].count("(") == m[0].count(")") and all(len(t) > 2 or t.lower() in SHORT for t in re.findall(r"[^\W\d_]+", m[0])) and all(known(t.lower()) or italian(t.lower()) for t in re.findall(r"[^\W\d_]+", m[0])) and not re.match(r"(V|Vedi|Voce|Dicesi|Diconsi)\b", d):
            g = [modern_it(m[0][0].lower() + m[0][1:]).replace("…", "").strip()]
            d = d if len(d) > len(m[0]) + 2 else ""
    if not g: lost.append((uid, label, e["lemma"], eqs[uid], d)); continue
    if d and fold(d) in {fold(x) for x in g}: d = ""
    key = (fold(pr), fold(g[0]))
    if (key in known_pairs and label != "gergo") or key + (label,) in twice: continue
    twice |= {uid, key + (label,)}
    extra.append([uid, pr, ", ".join(g), label, f"{e['volume']}/{e['pdf_page'] or 0}", d])
unknown = set(hand) - {e["uid"] for e, _, _ in pick} - {p["e"]["uid"] for p in phrases}; assert not unknown, unknown
(ROOT / "docs/mestieri.json").write_text(json.dumps(extra, ensure_ascii=False, separators=(",", ":")))
print("dictionary only:", len(extra), "entries,", len(lost), "unreadable;", collections.Counter(x[3] for x in extra).most_common(12))
