# Pramsan – learn the Parmesan dialect

**[Open the web app](https://xorgol.github.io/pramsan/)** · **[Download the Anki deck](https://github.com/xorgol/pramsan/raw/main/parmigiano.apkg)**

Two ways to learn *parmigiano*, the dialect of Parma, Italy, based on Carlo Malaspina's *Vocabolario parmigiano-italiano* (Parma, 1856–59):

- **Web app** with short, Duolingo-style lessons: 982 lessons with multiple choice, matching, typing, idioms to assemble and sentences to complete, plus spaced review and a searchable dictionary of about 19,500 entries, each linked to the original page scan. Progress stays in your browser: no account, no tracking. It can be installed as an app (PWA) and then works offline.
- **Anki deck** with 8,891 notes and 16,282 cards, from essential words to idioms. The same content is in [parmigiano.csv](parmigiano.csv).

Both teach the dialect through Italian, so you need some Italian to use them.

## The original project: Mo Co' Dit

This project exists thanks to **Mo Co' Dit** by **FuoriFuoco APS**, who digitised Malaspina's four volumes and built the database, with the support of the Comune di Parma and the Regione Emilia-Romagna.

- Original app, with the complete dictionary (almost 55,000 entries): <https://mocodit.fuorifuocoaps.org/>
- Code: <https://github.com/FuoriFuoco-APS/Mo-Co-Dit>
- Source work: Carlo Malaspina, *Vocabolario parmigiano-italiano accresciuto di più che cinquanta mila voci*, Parma, Tipografia Carmignani, 1856–59

## Capacchi's spellings

Malaspina's spelling is from the 1850s. For 6,498 of the 7,391 words, including all the essential ones, the app and the deck also give the form found in Guglielmo Capacchi's *Dizionario italiano-parmigiano* (2 vols, Artegrafica Silva, Parma, 1992), for example *andar* → *andär* and *foèugh* → *fógh*. Where Capacchi gives a different word for the same meaning, it is listed separately, not as a spelling. The app accepts either one in typed answers.

The forms were read by eye from the [page scans published by the Parma city libraries](https://dialetto.comune.parma.it/), so some accents may be wrong: corrections are welcome in [capacchi.txt](capacchi.txt), which gives the volume and scan page of each word. Words without a Capacchi form are mostly participles, plurals, augmentatives (such as *fioròn*, a big flower) and names that have no entry of their own.

Capacchi's dictionary is under copyright. Its forms are included with permission, on condition that the dictionary is credited and because this is a non-commercial project. Only the word forms are here, with no definitions, examples or scans. The permission covers Pramsan, not other uses: ask the rights holders before reusing `capacchi.txt`, or the Capacchi forms in the app data, the CSV and the deck.

## Independence and reuse

Pramsan is an independent project, not affiliated with or endorsed by FuoriFuoco APS or Capacchi's publisher. It contains only a selection made for studying: the full database is not included and is downloaded from the source. The original project states no licence for the database, so contact FuoriFuoco APS about reusing the data.

## Good to know

- This is 19th-century Parmesan: spelling, vocabulary and definitions reflect their time.
- The text comes from a scan and may contain errors. Every entry cites its volume, and the scan page where available.
- The selection is largely automatic: it leaves out thieves' cant (*furbesco*), trade jargon and words identical to Italian, and mostly orders common words by how frequent their Italian equivalent is.
- The lessons cover over 7,300 words, 3,876 of them picked by hand from the rest of the dictionary, with our modern translations. The less common ones were checked by hand; 48 that are garbled, misleading or crude are only in the dictionary.
- Trade terms, plants, animals, thieves' slang (*furbesco*) and set phrases, about 10,500 entries, are only in the app's dictionary, not in the lessons or the deck. They were selected automatically using the dictionary's own labels, with obvious scan errors repaired and unreadable entries left out, so expect a few mistakes: the scan link shows the original.
- The essential words and the idioms in the lessons were picked by hand. The modern Italian translations of those idioms are ours. So are those of the 130 sentences to complete, also picked by hand from Malaspina. For 14 words the dictionary does not spell out the meaning, and their entries say so.

## Rebuilding the data

```bash
python3 fetch_data.py
uv run --with genanki --with wordfreq build_deck.py
python3 -m http.server -d docs
```

| File | Contents |
|---|---|
| `essenziali.txt`, `altre_parole.txt`, `espressioni.txt` | Hand-made selections: edit these |
| `nuove_parole.txt` | Words added by hand from the rest of the dictionary, by lesson theme |
| `altre_lezioni.txt` | Themes, exclusions and corrected translations for the less common words |
| `frasi.txt` | Sentences for the completion exercises, from Malaspina, with our translations |
| `note.txt` | Corrections to dictionary notes that were cut off, with their examples |
| `mestieri.txt` | Corrections to the trade terms, slang and set phrases that appear only in the app's dictionary |
| `capacchi.txt` | Capacchi's forms, used with permission |
| `build_deck.py` | Generates `parmigiano.apkg`, `parmigiano.csv`, `docs/data.json` (lessons and dictionary) and `docs/mestieri.json` (dictionary only) |
| `docs/` | The web app: plain HTML, CSS and JavaScript, no dependencies. `sw.js` keeps an offline copy: add any new file to its list |

Re-importing a rebuilt deck keeps your Anki progress, except for words whose spelling or main translation changed.
