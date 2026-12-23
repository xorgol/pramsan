# Pramsan – impara il dialetto parmigiano

**[Apri la web app](https://xorgol.github.io/pramsan/)** · **[Scarica il mazzo Anki](https://github.com/xorgol/pramsan/raw/main/parmigiano.apkg)**

Due modi per imparare il parmigiano a partire dal *Vocabolario parmigiano-italiano* di Carlo Malaspina (Parma, 1856–59):

- **Web app** a lezioni brevi, in stile Duolingo: 194 lezioni con scelta multipla, abbinamenti, scrittura e modi di dire da comporre, più un ripasso programmato e un vocabolario di circa 5.000 voci. I progressi restano nel browser: niente account, niente tracciamento.
- **Mazzo Anki** con 5.015 note e 8.530 carte, dalle parole essenziali alle espressioni. Lo stesso contenuto è in [parmigiano.csv](parmigiano.csv).

## Il progetto originale: Mo Co' Dit

Questo progetto esiste grazie a **Mo Co' Dit** di **FuoriFuoco APS**, che ha digitalizzato i quattro volumi del Malaspina e ne ha sviluppato il database, con il sostegno del Comune di Parma e della Regione Emilia-Romagna.

- App originale, con il vocabolario completo (quasi 55.000 voci): <https://mocodit.fuorifuocoaps.org/>
- Codice: <https://github.com/FuoriFuoco-APS/Mo-Co-Dit>
- Opera: Carlo Malaspina, *Vocabolario parmigiano-italiano accresciuto di più che cinquanta mila voci*, Parma, Tipografia Carmignani, 1856–59

Pramsan è un progetto indipendente, non affiliato a FuoriFuoco APS né approvato dall'associazione. Qui c'è solo una selezione pensata per lo studio: il database completo non è incluso e si scarica dalla fonte. Il progetto originale non indica una licenza per il database: per riutilizzare i dati, rivolgersi a FuoriFuoco APS.

## Cosa tenere presente

- È il parmigiano dell'Ottocento: grafia, lessico e definizioni riflettono la loro epoca.
- Il testo viene da una scansione e può contenere errori. Ogni voce indica volume e pagina della scansione.
- La selezione è in buona parte automatica: esclude gergo furbesco, termini di mestiere e parole identiche all'italiano, e ordina le parole comuni secondo la frequenza dell'equivalente italiano.
- Parole essenziali e modi di dire delle lezioni sono scelti a mano. Per i modi di dire la traduzione in italiano corrente è nostra; per 14 parole il vocabolario non riporta esplicitamente il significato, e la voce lo segnala.

## Ricostruire i dati

```bash
python3 fetch_data.py
uv run --with genanki --with wordfreq build_deck.py
python3 -m http.server -d docs
```

| File | Contenuto |
|---|---|
| `essenziali.txt`, `altre_parole.txt`, `espressioni.txt` | Scelte fatte a mano: si modificano qui |
| `build_deck.py` | Genera `parmigiano.apkg`, `parmigiano.csv` e `docs/data.json` |
| `docs/` | La web app: HTML, CSS e JavaScript senza dipendenze |

Reimportando un mazzo ricostruito, Anki conserva i progressi. Il carattere [Bodoni Moda](https://github.com/indestructible-type/Bodoni) è distribuito con licenza SIL Open Font License 1.1.

## In English

Pramsan is a Duolingo-style web app and an Anki deck for learning the Parmesan dialect of Parma, Italy. Both are built from Carlo Malaspina's 1856–59 dictionary, as digitised by [Mo Co' Dit](https://mocodit.fuorifuocoaps.org/) ([source](https://github.com/FuoriFuoco-APS/Mo-Co-Dit)), a project by FuoriFuoco APS. This is an independent project, not affiliated with them. The full database is not included here; the original project states no licence for it, so contact FuoriFuoco APS about reusing the data.
