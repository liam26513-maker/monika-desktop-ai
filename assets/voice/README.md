# Il campione vocale di Monika: `monika_ref.wav`

Metti qui **un solo file** chiamato esattamente `monika_ref.wav`. Finché non c'è, Monika parla con `edge-tts`
(Isabella). Appena c'è, il file è valido e il tuo PC ha una GPU NVIDIA adeguata, passa alla voce clonata.

## Il formato giusto

| Caratteristica | Valore ideale |
|---|---|
| Durata | **6–10 secondi** di parlato continuo (minimo assoluto 3 s; oltre ~12 s non migliora, spesso peggiora) |
| Formato | WAV, **mono**, PCM 16 bit, **24 kHz** (va bene anche 22,05/44,1/48 kHz: lo converte lo script) |
| Voce | **Una sola persona**, nessuna musica, nessun'altra voce, nessun effetto |
| Pulizia | Nessun rumore di fondo (ventola, stanza, strada), niente riverbero/eco, niente compressione da telefono |
| Volume | Picco intorno a **-3 dBFS**, **mai saturato** (niente "crack") |
| Pause | Niente silenzi lunghi: al massimo ~0,3 s a inizio e fine |
| Contenuto | Frasi complete e naturali, tono caldo e leggermente espressivo. **Il tono del campione è il tono della voce clonata**: se leggi piatto, parlerà piatto |
| Lingua | Meglio italiano per parlare in italiano. Con Chatterbox Multilingual puoi anche usare un campione in un'altra lingua |

Consiglio: leggi ad alta voce un paragrafo di un libro come lo leggerebbe Monika, vicino a un microfono decente, in una
stanza con tende/mobili (smorzano l'eco).

## Preparazione automatica (consigliata)

Hai una registrazione qualsiasi (mp3, wav, flac, ogg, anche più lunga di 10 s)? Lascia fare allo script: la converte in
mono 24 kHz, toglie i silenzi, sceglie i 10 s migliori, porta il picco a -3 dBFS e ti avvisa se la qualità è scarsa.

```bash
python scripts/prepare_voice.py la_mia_registrazione.mp3
python scripts/prepare_voice.py registrazione.wav --start 12.5 --end 21     # scegli tu il tratto
```

Scrive direttamente `assets/voice/monika_ref.wav`. Poi riavvia Monika e controlla con clic destro sulla finestra, la prima
riga del menù ("Voce: …") dice quale motore sta parlando.

## Prima di clonare una voce

Usa **la tua voce** o quella di una persona che ha acconsentito, oppure una voce con licenza che lo permetta. Clonare la voce
di qualcun altro senza permesso (anche un'attrice o un doppiatore) può violare diritti e leggi sulla voce e sull'immagine.
Il file `.wav` resta solo sul tuo PC e non viene mai caricato: la sintesi è locale.
