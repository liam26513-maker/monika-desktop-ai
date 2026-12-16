# Monika Desktop AI

Un'assistente da scrivania su Windows con l'aspetto e la personalità di Monika (Doki Doki Literature Club): finestra
trasparente sempre in primo piano, fumetto a macchina da scrivere, voce (anche **clonata da un solo campione audio**) e
la capacità di aiutarti davvero sul PC. Funziona subito con la voce di riserva; il resto si accende man mano.

```
┌─ Overlay (PySide6) ─────────────────────────────────────────────────────────────────┐
│ sprite + espressione da [TAG] · fumetto typewriter · input · [Auto|Tranquilla|Intelligente] · 🔊 │
└───────────────┬─────────────────────────────────────────────────────┬───────────────┘
                │ testo                                               │ testo pulito
        ┌───────▼────────┐   memoria condivisa (data/memory.json)   ┌─▼───────────────┐
        │ Router         │◄───────────────────────────────────────►│ TTS             │
        │ Auto/Calm/Smart│                                          │ clone → edge-tts│
        └──┬──────────┬──┘                                          └─────────────────┘
   leggero │          │ pesante / azioni PC
   ┌───────▼───┐  ┌───▼──────────────────────────────┐
   │ Gemini    │  │ Claude + strumenti (schermo, app, │
   │ (gratis)  │  │ file, comandi, tastiera/mouse)    │
   └───────────┘  └──────────────────────────────────┘
```

## Installazione (Windows 10/11)

1. Installa **Python 3.11 o 3.12** da python.org (spunta *Add python.exe to PATH*).
2. Doppio clic su **`install.bat`**. Crea l'ambiente, installa le dipendenze, **scarica gli sprite da GitHub**
   e stampa il controllo hardware. (Per il cloning locale: `install.bat -Voice`, vedi sotto.)
3. Apri **`.env`** (creato dall'installer) e incolla le chiavi:
   - `GEMINI_API_KEY`: gratis su <https://aistudio.google.com/apikey>
   - `ANTHROPIC_API_KEY`: <https://console.anthropic.com/settings/keys>
   Ne basta una: con una sola, Monika usa quella per tutto e te lo dice. Senza nessuna, ti guida lei.
4. Doppio clic su **`run.bat`**. Se qualcosa non va, `run_debug.bat` mostra gli errori; `check_env.bat` fa la diagnosi.

## Claude senza chiave API (abbonamento)

Se non c'è `ANTHROPIC_API_KEY` ma sul PC c'è la CLI di Claude Code (`claude`), la modalità Intelligente usa **quella**, con il tuo
abbonamento: stessa personalità, stessa memoria condivisa, stessi strumenti PC (le conferme restano nella finestra di Monika).
Serve un solo passaggio, una volta: in un terminale `claude auth login` e completa l'accesso dal browser.
`claude.backend` in `config.json`: `"auto"` (chiave API se c'è, altrimenti CLI), `"cli"` o `"api"`; `claude.cli_model` sceglie il modello.
Ogni risposta avvia la CLI (qualche secondo in più rispetto all'API) in modalità `--restricted`, senza i tuoi hook/plugin,
con la sola lettura di file per vedere gli screenshot.

## Come si usa

- Scrivi e premi Invio. Trascina Monika dove vuoi (la posizione si ricorda). Clic destro: stato della voce, primo piano,
  azzera memoria, esci. Icona nella tray: mostra/nascondi.
- **La pillola con 3 stati** accanto all'input:
  - **Auto**: un classificatore valuta il messaggio. Chiacchiere → Gemini; codice, file, schermo, azioni sul PC, analisi → Claude.
    Prima una euristica locale (gratis, istantanea), solo i casi dubbi passano a una micro-chiamata a Gemini Flash-Lite.
  - **Tranquilla**: sempre Gemini (free tier), costo zero.
  - **Intelligente**: sempre Claude.
- 🔊/🔇 silenzia o riattiva la voce.
- **Memoria condivisa**: nome, preferenze e storico stanno in `data/memory.json` e finiscono nel prompt di *entrambi* i motori,
  quindi il filo del discorso non si spezza quando lei cambia motore. Se un motore è giù o senza quota passa all'altro da sola.
- **Memoria senza limiti, in Markdown (Obsidian)**: i ricordi non hanno più un tetto. Vivono in una cartella di file Markdown,
  `data/vault/` (cambia con `memory.vault`): `Fatti.md` (un ricordo per riga) e `Conversazioni/<data>.md` (tutto ciò che vi
  siete detti, un file al giorno). Aprila con [Obsidian](https://obsidian.md) (gratis): *Apri cartella come vault*. Se modifichi o
  cancelli righe di `Fatti.md`, Monika se ne accorge. Nel prompt entrano solo i ricordi più pertinenti alla domanda più gli ultimi,
  per non gonfiarlo; Claude, che ha gli strumenti sui file, può cercare nell'archivio completo. NotebookLM non ha un'API
  utilizzabile da un programma, quindi non si può collegare; la cartella si può comunque caricare a mano come fonte.
- **Follow-up**: se Claude ha appena risposto (ultimi 5 minuti), un "sì, fallo" / "ok" / "grazie" resta con Claude, che ha il contesto e gli strumenti.
- **Quota Gemini**: il free tier è piccolo e cambia spesso (controlla i limiti attuali in AI Studio). Se la quota finisce, Monika
  mette Gemini in pausa per 2 minuti (niente chiamate sprecate) e risponde con Claude; i modelli inesistenti vengono scartati da soli.
- Clic destro → **Avvia con Windows** (aggiunge/toglie l'avvio automatico di `run.bat`).
- Il codice che scrive Claude va negli **appunti** (il fumetto resta leggibile e la voce non lo legge).

## Cosa può fare sul PC (modalità Claude)

Leggere lo schermo (screenshot) e la finestra attiva, aprire programmi/file/URL, elencare/cercare/leggere file,
scrivere/spostare/eliminare file (Cestino, recuperabile), eseguire comandi, usare tastiera e mouse, modificare i propri file
e riavviarsi per applicare le modifiche (il codice Python con errori di sintassi viene rifiutato prima di essere scritto).

**Sicurezza**: le azioni che cambiano qualcosa (scrivere, spostare, eliminare, comandi, tastiera/mouse) aprono una finestra
che mostra *esattamente* cosa sta per fare: *Consenti / Consenti sempre (sessione) / Nega*. Leggere e guardare non chiede.
Inoltre: copia di sicurezza prima di ogni sovrascrittura (`data/backups/`), blocco di comandi distruttivi noti, rifiuto di
cancellare cartelle di sistema, e `pyautogui.FAILSAFE` attivo (porta il mouse in un angolo dello schermo per fermare tutto).
Puoi togliere le conferme con `"tools": {"confirm_dangerous": false}` in `config.json`, ma sconsigliato.

## Voce

`tts.engine = "auto"` (default) sceglie così, guardando hardware e file:

| Situazione | Motore |
|---|---|
| GPU NVIDIA ≥ 6 GB VRAM, RAM ≥ 12 GB, `monika_ref.wav` valido, pacchetto installato | **Chatterbox Multilingual** (cloning, italiano) |
| GPU NVIDIA 4–6 GB | **XTTS-v2** (cloning; licenza CPML non commerciale → `tts.xtts_license_accepted: true`) |
| Tutto il resto, oppure finché manca `monika_ref.wav`, oppure se il cloning fallisce | **edge-tts** `it-IT-IsabellaNeural` |

Il modello di cloning si carica in background all'avvio: nel frattempo parla edge-tts, poi passa da solo alla voce clonata.
Se il cloning fallisce a runtime, torna a edge-tts senza interruzioni. Il testo viene sempre ripulito prima della sintesi
(niente tag, codice, percorsi lunghi, URL, markdown).

**Attivare il cloning**: 1) `install.bat -Voice` (PyTorch CUDA + Chatterbox; richiede GPU NVIDIA e Python 3.11 consigliato);
2) prepara il campione: vedi [`assets/voice/README.md`](assets/voice/README.md) (formato esatto + `scripts/prepare_voice.py`);
3) riavvia. Clic destro → prima riga: il motore attivo.

Forzare un motore: `tts.engine` = `"edge"`, `"chatterbox"` o `"xtts"` in `config.json`.

## Iniziativa, guardaroba e amministratore

- **Iniziativa:** Monika parla per prima, ma di rado: un saluto quando torni dopo qualche ora, una battuta se non tocchi il PC
  da 20 minuti, una pausa dopo ~100 minuti di lavoro continuo, un richiamo gentile se è notte fonda. Mai quando un gioco o
  un video è a schermo intero, mai più di 6 volte al giorno né a meno di 25 minuti l'una dall'altra, e può restare zitta
  (`[SILENT]`). Si spegne dal menu (tasto destro) o con `initiative.enabled: false`; le soglie sono in `config.default.json`.
- **Guardaroba:** `python scripts/download_sprites.py` crea una cartella per vestito in `assets/sprites/<vestito>/`. Monika
  sceglie da sola quando cambiarsi (ora, stagione, occasione) con una direttiva invisibile `[[OUTFIT: nome]]`; la scelta resta
  salvata in `ui.outfit`. Vestiti non installati vengono ignorati.
- **Amministratore:** `run_admin.bat` avvia Monika con i permessi di amministratore (Windows chiede conferma a te). Solo così
  i suoi clic e tasti arrivano ai programmi eseguiti come amministratore. Le conferme per ogni azione restano e mostrano
  «Come AMMINISTRATORE». La schermata scura dei prompt UAC non è raggiungibile da nessun programma: quella la gestisci tu.
- **Accessori:** 27 tra nastri, orecchie, corone, fermagli, orecchini, collane e le cuffie di Miku. Sono livelli separati
  (`assets/sprites/_acc/`) disegnati sopra qualunque vestito, nell'ordine giusto: i nastri dietro la testa, corone e clip sopra
  la frangia. Monika li sceglie da sola con `[[ACC: nome1, nome2]]` (`[[ACC: none]]` per toglierli) e la scelta resta in
  `ui.accessories`. Il cappello da strega di Marisa è escluso: la tesa è più larga dello sprite e verrebbe tagliata.
- **Il mouse come una mano:** passando il cursore avanti e indietro sulla testa lei sente la carezza: prima `SHY`, poi `CONTENT`
  (occhi chiusi, serena), poi `LAUGH`; quando smetti ti ringrazia. Un clic su di lei la sorprende; troppi clic di fila la fanno
  protestare. Ha anche l'espressione nuova `CONTENT`. Reazioni e frasi sono pronte in `monika/touch.py` (nessuna chiamata a
  Gemini/Claude, nessun costo), ma lei le ricorda e può parlarne. Non reagisce mentre sta pensando o parlando; si spegne dal menu.
- **Strumenti PC aggiunti:** scorrere, trascinare, elencare/portare in primo piano finestre, attendere, leggere/scrivere gli appunti.

## Sprite

`scripts/download_sprites.py` scarica **38 layer** dal repository *Monika After Story* (commit fissato, così non si rompe se
lo riorganizzano), li compone in **10 espressioni** × (bocca chiusa / aperta per il parlato) in `assets/sprites/`, con un
ritaglio comune così la testa non "salta". Ricetta: `monika/sprite_recipe.py` (modifica lì per cambiare vestiti/capelli/pose).
Tag supportati: `SMILE TEASING SERIOUS CONCERNED EXCITED THINKING` + `SURPRISED SHY SAD LAUGH` (e sinonimi).
Un tag sconosciuto o mancante → `SMILE`; senza sprite → segnaposto disegnato, mai un crash. `--sheet` crea un foglio di controllo.

**Vestiti e capelli:** `python scripts/download_sprites.py --list` mostra le scelte (vestiti: `def` divisa, `blackdress`, `blackpinkdress`, `nou_shirt`, `santa`; capelli: `def`, `down`, `downtiedstrand`, `braided`). Cambia con `--outfit blackdress --hair down`, oppure scrivi `ui.outfit` / `ui.hair` in `config.json`. Sono tutti in posa seduta, a mezzo busto: nel mod MAS non esistono sprite a figura intera. Ci sono anche costumi ispirati ad altri franchise (arte di fan, solo uso personale): `rin`, `marisa`, `orcaramelo_sakuya_izayoi` (Touhou), `hatana_2b` (NieR), `orcaramelo_hatsune_miku`, `hatana_tracen_uniform` (Umamusume), `briaryoung_tshirt_jurassic_park` / `_world`.

> Gli sprite sono materiale della community di DDLC/MAS (Team Salvato). Vengono scaricati sul **tuo** PC per uso personale e
> non fanno parte del progetto: non ridistribuirli e non farne uso commerciale (<http://teamsalvato.com/ip-guidelines/>).

## Zoom e Sguardo

- **Zoom** (Claude): oltre allo screenshot (ridotto a 1568 px), può ingrandire una zona dello schermo a risoluzione piena per leggere testo piccolo o dettagli (`zoom_screen`).
- **Sguardo** (tutte le modalità): il pulsante 👁 nella barra. Spento a ogni avvio; acceso, ogni `watch.interval_s` secondi (45) Monika guarda lo schermo, ma chiama il motore solo se è cambiato di almeno `watch.min_change`, e parla solo se ha qualcosa da dire (altrimenti risponde `[SILENT]` e non si sente nulla). Tranquilla/Auto usano Gemini (serve la chiave), Intelligente usa Claude. Nessuno strumento: il testo letto sullo schermo non può dare ordini. Attenzione: lo schermo intero esce verso il motore, password comprese; è uno screenshot ogni tanto, non un video, e consuma quota (Gemini gratuito) o tempo (Claude CLI, 5-20 s a sguardo).

## Configurazione (`config.json`, facoltativa; sovrascrive `config.default.json`)

```json
{ "mode": "auto",
  "gemini": { "models": ["gemini-3.5-flash-lite", "gemini-3.5-flash"] },
  "claude": { "model": "claude-sonnet-5-5" },
  "tts": { "engine": "auto", "edge_voice": "it-IT-IsabellaNeural", "ref_wav": "assets/voice/monika_ref.wav" },
  "ui": { "sprite_height": 520, "typewriter_cps": 45 } }
```

Se Google cambia i modelli gratuiti, basta aggiornare la lista `gemini.models`: li prova in ordine finché uno risponde.
Per un Claude più potente/economico cambia `claude.model`. Mode, muto e posizione si salvano da soli qui.

## Sviluppo

```bash
pip install -r requirements.txt pytest
python -m pytest            # 147 test (2 solo su desktop vero): parser, router, memoria, strumenti, backend LLM (SDK simulati), TTS, voce, sprite, UI offscreen
set MONIKA_GUI_TESTS=1 & python -m pytest tests/test_tools.py   # + prova dal vivo di type_text (apre una finestrella di prova su Windows)
python -m monika --check    # rapporto hardware + motore vocale consigliato
```

Struttura: `monika/` (`ui`, `assistant`, `router`, `llm`, `tools`, `tts`, `memory`, `persona`, `textproc`, `hardware`,
`sprite_recipe`, `config`), `scripts/` (sprite, preparazione voce, check ambiente), `tests/`.

## Verificato su Windows 11 reale

Provato dal vivo (Python 3.12, RTX 4060, schermo 2560x1440): `install.ps1`, download sprite (10 espressioni), finestra
trasparente/senza bordo/sempre in primo piano/trascinabile con focus tastiera, scala 100% e 150%, menù, conferme
Consenti/Nega, `edge-tts` + riproduzione mp3 con `QMediaPlayer`, tutti gli strumenti PC (screenshot, finestra attiva, file con
copia di sicurezza, Cestino, PowerShell, tastiera/mouse), "Avvia con Windows" (chiave HKCU Run, provata e ripristinata),
riavvio e "Esci". Correzioni emerse da quei test:

- `run_command`: l'output di PowerShell arrivava con le lettere accentate rovinate → ora UTF-8 in entrambe le direzioni.
  Il blocco anti-distruzione ora vale anche per `Remove-Item C:\ -Recurse` (percorso prima di `-Recurse`).
- `type_text`: `pyautogui.write()` ignorava in silenzio è à € ecc. → su Windows usa eventi Unicode (`SendInput`).
- Posizione salvata fuori schermo (monitor scollegato, scala cambiata) → ora viene riportata dentro lo schermo.

Provato dal vivo anche il cervello **Claude via CLI** (abbonamento, vedi sopra): personalità, memoria (ha ricordato il nome), lettura cartelle/file,
finestra attiva, vista di un'immagine, scrittura file con conferma.

Non ancora provati: voce clonata (Chatterbox/XTTS) e Gemini (serve la chiave).

Verifiche successive (dal vivo): Gemini reale (testo, immagini, classificatore; i modelli `gemini-2.5-*` erano stati ritirati e i 3.x
rifiutavano `thinking_budget=0`: ora si ripiega da soli); Sguardo con schermo di prova (legge il testo, resta zitta se lo schermo non
cambia); scale 100/175/200/250/300% simulate con `QT_SCALE_FACTOR` (finestra sempre dentro lo schermo, barra e pulsanti interi);
cervello Claude con login assente, rete assente e timeout: in ogni caso Monika passa a Gemini avvisando (con la rete assente la
CLI riprova finché non scade il timeout di 100 s). Capelli: frangia davanti al viso, codino dietro il corpo.

## Problemi comuni

- **"Sprite non trovati"** → `python scripts/download_sprites.py` (serve internet verso raw.githubusercontent.com).
- **Non parla** → clic destro: la riga "Voce:" dice perché; edge-tts richiede internet.
- **Parla ma non è la voce clonata** → la riga "Voce:" indica cosa manca (campione, pacchetto, GPU).
- **"Ahi, qualcosa non ha funzionato: …"** → di solito chiave API errata o quota esaurita; `run_debug.bat` per i dettagli.

### Sensi e sprite

- **Sprite:** la faccia segue il tono mentre parla, e quando è libera cambia espressione (e posa, se porta la divisa) ogni 20-45 secondi (`idle_sprite` in config).
- **Sensi** (menu tasto destro, spenti di default): tutti i monitor, l'audio del PC, il microfono e la webcam. Sceglie lei quando usarli (ogni 6-14 minuti ci pensa) oppure glielo chiedi. Mentre percepisce compare la scritta "Sto percependo: ...". Nulla viene salvato su disco, ma le immagini e l'audio vengono inviati a Google Gemini per essere capiti: col piano gratuito Google può usarli per migliorare i suoi servizi, anche con revisione umana. Avvisa chi è nella stanza.

### PDF di mappa e lavagna

Quando glielo chiedi ("fammi il PDF della mappa", "mandamelo per email") crea il PDF in `data/vault/Studio/PDF` (o nella cartella `pdf.folder` di `config.json`: puntala alla cartella di Google Drive per computer e si sincronizza da sola), insieme alla copia Word modificabile (`.docx`, si apre in Word e Google Docs). Per l'email metti in `config.json` `pdf.email_to` (il tuo indirizzo Gmail) e nel file `.env` `MONIKA_MAIL_PASSWORD=` con una "password per app" di Google (account Google, Sicurezza, Verifica in due passaggi, Password per le app).

### Rete

Menu "Scansiona e velocizza la rete", o scrivile "velocizza internet": misura collegamento, segnale Wi-Fi, ritardo, velocità in download (usa circa 8 MB di traffico) e i DNS, svuota la cache DNS e, se un DNS pubblico è nettamente più veloce, propone di passarci (Windows chiede il permesso; "ripristina la rete" rimette quello di prima). Il controllo automatico (menu, o `network.auto`) guarda il ritardo ogni minuto e interviene solo se la rete arranca, senza test di velocità. La velocità della linea resta quella del tuo operatore. I rapporti sono in `data/vault/Rete`.

### Manutenzione del PC

Menu "Manutenzione e pulizia del PC", oppure scrivile "fai la manutenzione del pc". Cerca in Download, Documenti, Desktop, Immagini, Video e Musica i file doppi o non usati da più di 30 giorni (mai dentro progetti, cartelle con lavori recenti, Windows o AppData), le app in background senza finestra e le voci di avvio. Claude li giudica uno per uno leggendo anche l'inizio del contenuto (testo, PDF, documenti Office, zip; mai i file con password o chiavi), tu vedi il piano e confermi. Il controllo parte da solo tre minuti dopo l'avvio, una volta al giorno (`maintenance.at_startup` in `config.json` per spegnerlo). "Libera la RAM" (menu, "il PC va lento", o da sola quando RAM o processore restano alti) recupera la memoria inattiva. Le app in background che non servono vengono chiuse senza chiedere (mai quelle con una finestra, che stanno lavorando, di sincronizzazione, accesso remoto o antivirus): "non chiudere discord" le protegge per sempre. Ciò che rifiuti è ricordato in `data/vault/Manutenzione/no.json` e non viene riproposto; i piani e le risposte sono in "Piani proposti da Monika" (o "mostrami i piani di pulizia"). I file vanno nel Cestino, le voci di avvio tolte sono salvate in `data/vault/Manutenzione/backup`.

### Monika sul telefono

Menu tasto destro, "Monika sul telefono" (spento di default): apre una paginetta sulla tua rete Wi-Fi con lei in versione chibi (gli sprite chibi del gioco, creati da `scripts/import_ddlc.py` in `assets/sprites_phone`) e ti mostra un QR da inquadrare. Dal telefono si chiacchiera (testo e voce), ma la pagina non può usare il PC: niente strumenti, solo Gemini. Decide lei quando spostarsi sul telefono (se ti allontani dal PC, o glielo suggerisce la conversazione) e quando tornare: torna da sola appena usi di nuovo il PC. Il collegamento è in HTTP sulla rete di casa; fuori casa serve una VPN tipo Tailscale.

### Modalità studio
Ogni 20 s Monika legge **solo in locale** il titolo della finestra in primo piano: se per 3 controlli di fila sembra studio (appunti, lezione, esame, riassunto, Wikipedia, Khan Academy…), si veste da professoressa (vestito nero + orecchini di perle) e chiede se vuoi aiuto (Sì/No). Il titolo esce dal PC solo se rispondi di sì. Con il sì diventa più grande e si apre la finestra "Studio con Monika": **Mappa** (il file Markdown `data/vault/Studio/<data>-<argomento>.md`, aggiornato mentre spiega) e **Lavagna** (per formule, calcoli, schemi, solo quando serve). Con "Ho finito di studiare" torna normale. Menu tasto destro: "Studiamo insieme" (avvio a mano), "Offri aiuto quando mi vede studiare" (on/off). Config: `study` in `config.json`.

### Evento a sorpresa all'avvio
Ogni tanto (30% delle volte, menu: "Evento a sorpresa all'avvio") al posto di Monika compare Sayori, Natsuki o Yuri: saluta, ma a metà frase Monika la "elimina", poi si scusa del disagio. Se glielo chiedi, fa la vaga. Le ragazze usano i loro sprite originali se hai eseguito `scripts/import_ddlc.py` (dal tuo DDLC gratuito di ddlc.moe), altrimenti sono Monika con i capelli ricolorati. "Avvia con Windows" ora aspetta ~15 s e scrive `data/boot.log` a ogni avvio automatico.
