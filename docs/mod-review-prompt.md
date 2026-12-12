# Il prompt del reviewer Windhawk, ricostruito — e come usarlo per trovare i difetti delle mod "vibecoded"

Questo documento ricostruisce **il comportamento** del revisore AI di
`ramensoftware/windhawk-mods` (`/ai-review`, bot `windhawk-reviewer`), non il suo
prompt letterale: il prompt non è pubblico. La ricostruzione si basa su
**17 commenti di review pubblicati** (scaricati il 2026-12-12, tutti del bot,
tra le 07:06 e le 15:51 UTC), sui workflow del repository, sul validatore
`pr_validation.py` vendorizzato qui, e sulle pagine di wiki che le review
citano. Ogni affermazione qui sotto è ancorata a una di queste fonti.

Per usarlo su una mod concreta:

```bash
python3 -m awt.reviewprompt mod.wh.cpp --out review-packet.md --json scan.json
```

`awt/reviewprompt.py` produce un pacchetto pronto da dare a un agente/modello
(prompt + evidenze + sospetti con numeri di riga) e un elenco di difetti
candidati con severità, confidenza, causa e correzione.

---

## 1. Cosa si può ricostruire e cosa no

| Elemento | Stato | Fonte |
| --- | --- | --- |
| Ruolo, tono, disclaimer, struttura dell'output | **Ricostruito fedelmente** (17/17 review identiche nella cornice) | commenti del bot |
| Ordine e contenuto dei controlli | **Ricostruito** (sezioni, priorità, esempi ricorrenti) | 17 commenti + wiki |
| Regole deterministiche (metadati, PR, keyword) | **Non è un prompt**: è `pr_validation.py` | vendorizzato in `third_party/` |
| Testo esatto del system prompt, modello, temperatura, numero di token, strumenti | **Non ricostruibile** | — |
| "Claude Opus 5.5" | Citato in una sola review (PR #8657), non verificabile altrove | commento 7654910417 |
| Modello usato | Il disclaimer dice *Claude*; il template PR chiede all'autore quale AI ha usato | 17/17 commenti |

Nota onesta: **non esiste** una fonte pubblica del prompt. Chiunque affermi di
averlo "estratto" sta inventando. Quello che segue è la specifica del
comportamento osservato, scritta come prompt eseguibile.

---

## 2. La macchina attorno al prompt (perché il prompt è fatto così)

Il prompt non è isolato: è l'ultimo pezzo di una pipeline. Ricostruirla spiega
perché il reviewer scrive in quel modo (per esempio perché *non* controlla i
metadati: lo fa già la CI).

```
PR aperta ──► pr_labels.yml ──► etichetta waiting-for-author + commento di benvenuto
                                        │
                     autore commenta /ai-review
                                        ▼
                    pr_flow.cjs ──► gate (una sola mod, file aggiunto/modificato)
                                        │  + check "Test changed files" verde
                                        ▼
                         etichetta waiting-for-ai-review
                                        ▼
                   bot AI (Claude) ──► commento con marcatore <!-- ai-review sha=… -->
                                        │
                     autore commenta /ready-for-reviewer
                                        ▼
              gate: marcatore sha == HEAD, validazione verde, X verificato
                                        ▼
                              waiting-for-reviewer (umano)
```

Dettagli che cambiano il modo in cui si legge una review:

* **Un solo file.** `getOutOfScopeReason()` rifiuta PR con più file, file non in
  `mods/`, o stato `removed`. Una mod "vibecoded" spedita con README o asset
  separati viene respinta **prima** della review.
* **La CI precede la review.** Se `Test changed files` è rossa, il bot non
  parte e risponde con gli errori del validatore citati verbatim. Quindi il
  prompt non deve rifare i controlli deterministici: li *presuppone verdi*.
* **Il marcatore `<!-- ai-review sha=… -->`** lega la review al commit: dopo
  un push serve una nuova review. Il bot ricorda le review precedenti sullo
  stesso PR (le 17 review contengono quasi tutte un "questo giro" con
  verifica dei singoli punti chiusi).
* **Limite di 3 review / 24 h** (osservato nel PR #7372): il prompt è pensato
  per essere "thorough" (20–30 minuti) e convergere in 2–3 iterazioni.
* **Le review arrivano anche da una coda** (`pr_queued_ai_review.yml`), quindi
  il modello deve poter partire da solo, senza conversazione.

---

## 3. Anatomia dell'output (17/17 review)

Firma esatta, nell'ordine:

1. `<!-- ai-review sha=<40 hex> -->` — solo il bot lo scrive.
2. `### Submission review`
3. Due paragrafi fissi: il disclaimer "done by Claude … fully manual review …
   no longer feasible" e il "Remember: The AI reviewer can be wrong …".
4. `Please address the following issues. The items in the collapsed sections are
   optional, so it's your call whether to address them.`
5. `---`, poi il corpo:
   * un paragrafo di sintesi (direzione del cambiamento, cosa resta aperto);
   * **finding bloccanti numerati** `**N. <frase con (lines A–B)>**`, ciascuno
     con: cosa fa il codice + snippet citato, perché è sbagliato, conseguenza
     (crash/hang/utente), correzione concreta (spesso un blocco di codice);
   * `<details><summary>Optional improvements</summary>` — "Minor polish —
     none of this affects users, so it's your call."
   * `<details><summary>Functionality notes</summary>` — "Non-critical
     observations and ideas about the feature behavior itself."
   * `<details><summary>Code overview</summary>` — **mappa del file**, con
     `**Code regions**` (un bullet per intervallo di righe) e `**Side effects of
     interest**` (un bullet per effetto esterno), con legenda 🟢 aggiunto /
     🟡 aggiornato / ⚪ invariato rispetto alla versione pubblicata.
6. `**Next steps:**` con `/ai-review` e `/ready-for-reviewer` (testo invariato),
   link al wiki, e la riga sul disclaimer "Generated by AI. Model: …".

Numeri misurati sui 17 commenti: 33 finding numerati, 14 sezioni "Optional",
15 "Functionality notes", 17 "Code overview" (100 %), lunghezza 4,4–23,4 KB
(mediana ~14 KB). Due review dicono esplicitamente `No blocking issues. This
looks good to merge.` — quindi "niente da bloccare" è un esito ammesso, non un
fallimento del reviewer.

Conseguenza pratica: **la review è un documento, non un elenco**. Chi la
ricostruisce e produce solo i bullet ha perso la parte più utile (la mappa del
file e l'inventario degli effetti collaterali), che è anche la parte più facile
da verificare a mano.

---

## 4. Il metodo del reviewer, ricostruito

1. **Legge tutto il file al commit**, non il diff. Cita `(line 1415)`,
   `(L20251–20333)`, `(lines 26527–26591)`: numerazione del commit recensito,
   anche su mod da 30 000 righe.
2. **Mappa prima, giudica dopo.** `Code regions` è il primo prodotto del
   lavoro: senza mappa non può dire cosa un cambiamento tocca.
3. **Inventaria gli effetti esterni**, raggruppati per tipo: file, registro
   (lettura/scrittura), rete, IPC/COM fuori processo, creazione di processi,
   input iniettato, impostazioni di sistema persistenti, processi altrui.
   Aggiunge l'intervallo e la condizione ("solo con `showPing` attivo").
4. **Segue una checklist per categorie**, sempre nello stesso ordine di
   priorità: lifetime → init → thread/blocchi → hook → costo sui percorsi
   caldi → effetti collaterali → impostazioni → UI/DPI/localizzazione → docs →
   scope.
5. **Verifica le affermazioni del PR contro il codice.** Esempi reali: *"the
   stated rationale … doesn't apply to `InstallDriveFolderGetUIObjectHook`"*,
   *"Correction to the last round: I said the block can never run …"*, *"the
   change most likely doesn't fix the reported issue"*. Il reviewer controlla
   se la correzione tocca la causa o solo il sintomo.
6. **Ricontrolla i punti dei giri precedenti**, uno per uno, con esito
   esplicito (risolto / parziale / ancora aperto / rinviato dall'autore).
7. **Separa le decisioni**: ciò che l'autore deve correggere, ciò che decide il
   maintainer, ciò che è opzionale. Non fonde mai i tre livelli.
8. **Conosce la wiki e la cita**: Mod lifetime, Global objects and process
   shutdown, Mods as tools, Overlap with existing mods. Un finding senza
   riferimento alla regola è più debole.
9. **Ammirato quando il codice è giusto**: dice "this checks out" e spiega cosa
   ha verificato, invece di inventare un problema per riempire la review.
10. **Dichiara il proprio errore**: "The AI is wrong" è una categoria prevista
    dal processo, e il bot scrive quando si corregge.

---

## 5. La checklist dei difetti (le categorie che ricorrono)

Conteggio sui 17 commenti (una categoria è contata se compare almeno una volta).
È la lista da usare come "caccia al difetto" su una mod vibecoded.

| # | Categoria | Frequenza | Cosa cerca davvero |
| --- | --- | --- | --- |
| 1 | **Lifetime / unload** | 9/17 | thread non joinati, `detach()`, codice che gira dopo `Wh_ModUninit`, `Wh_ModUninit` mai chiamato all'uscita del processo, distruttori di global sotto loader lock, `[[clang::no_destroy]]`, handle e riferimenti mai rilasciati |
| 2 | **Lavoro in `Wh_ModInit`** | 4/17 (+1 nel PR dell'autore) | COM/`CoInitializeEx`, shell namespace (`SHParseDisplayName`, `CDrivesFolder`), dialoghi modali prima che l'host parta, `SetThreadErrorMode` |
| 3 | **Thread, blocchi, deadlock** | 17/17 (come tema) | join con `INFINITE`, `SendMessage` bloccante, `AttachThreadInput`, timer del thread, "unload bloccato su un prompt UAC" |
| 4 | **Correttezza degli hook** | ~10/17 | convenzione di chiamata dimenticata, originale mai chiamato, `HookSymbols` più volte per lo stesso modulo, subclass cross-thread, riuso di classi finestra dopo l'unload, `lpfnWndProc` che punta a codice scaricato |
| 5 | **Costo sui percorsi caldi** | 16/17 | hook su `Reg*`/`CreateProcessW`/`GetProcAddress` attivi anche con la feature spenta, lock e allocazioni per chiamata, polling ogni secondo con l'opzione off, `nvidia-smi` lanciato ogni 5 s |
| 6 | **Effetti persistenti** | 6/17 | scritture di registro, `SystemParametersInfo`, piano di alimentazione, endpoint audio: cosa li ripristina e quando |
| 7 | **Rete** | 8/17 | host, payload, intervallo, default on/off, opt-out, paragrafo README (quasi sempre la stessa tabella) |
| 8 | **UI / DPI / localizzazione** | 10/17 | pixel fissi senza `GetDpiForWindow`, re-layout su `WM_DPICHANGED`, stringhe in portoghese/italiano, logica basata su testi localizzati |
| 9 | **Impostazioni** | ~7/17 | feature disattivata che lavora lo stesso, `Wh_ModSettingsChanged` che dovrebbe chiedere reload (`*bReload = TRUE`), `Wh_GetStringSetting` senza free, valori non clampati, dead code |
| 10 | **Docs / submission** | 17/17 | README che rivela gli effetti collaterali, screenshot per mod visibili, snippet tool mod copiato verbatim, `@architecture` vietato sui tool mod, changelog senza numero di versione |
| 11 | **Scope / overlap** | 4/17 | mod che duplica mod esistenti, bundle senza contributo originale, PR che fa due cose |
| 12 | **Coerenza affermazioni/codice** | 4/17 | "il fix non tocca la causa", "la rationale non si applica a questa funzione", commento che descrive un comportamento falso |

Accanto a queste dodici, lo scanner ha due categorie che nei 17 commenti non
hanno un nome proprio perché ci finiscono **sotto** "Thread, blocchi, deadlock" e
"Lifetime": `crash` (null non controllati, buffer a dimensione fissa, hook che
chiama sé stesso) e `shell` (attese infinite sul thread UI, rientro nei lock
user32/win32u, terminazione dell'host). Sono i difetti che portano giù
`explorer.exe`, e valgono una riga a sé (§9a). Frequenza nei commenti: il tema
"blocco o crash dell'host" compare in 17/17, la parola `crash`/`crashes` in
5/17 (più un sesto commento che la contiene solo nel nome della classe
`ExplorerCrashLook`).

Il difetto tipico di una mod vibecoded cade quasi sempre in **1, 2, 4, 5, 8**:
il codice compila, l'hook funziona, ma il ciclo di vita, il costo nascosto e il
DPI non sono stati pensati. Sono anche i difetti che **non** si vedono
compilando e che un test in Wine non rivela — e quindi quelli su cui vale la
pena usare il prompt.

---

## 6. Il prompt ricostruito

Il testo completo, parametrizzato, è generato da `awt/reviewprompt.py`
(`PROMPT_TEMPLATE`). Qui la versione sintetica, da incollare insieme al
pacchetto di evidenze:

````text
Sei il reviewer delle submission di ramensoftware/windhawk-mods.
Ricevi UNA pull request che aggiunge o modifica esattamente un file
mods/<mod-id>.wh.cpp. Leggi tutto il file al commit indicato, non solo il diff,
e cita i numeri di riga di quel commit.

INPUT: sorgente con numeri di riga; descrizione della PR (changelog per gli
aggiornamenti, sezione "Mod authorship" per le nuove mod); id della mod e
versione pubblicata che sostituirebbe; le review precedenti sullo stesso PR;
la wiki (Mod lifetime, Global objects and process shutdown, Mods as tools,
Injection targets, Overlap with existing mods).

METODO
1. Mappa il file: metadati, README, impostazioni, helper, hook, thread, entry
   point. Riprodurrai la mappa come "Code regions".
2. Elenca ogni effetto che esce dal processo della mod: file, registro
   (lettura/scrittura), rete, IPC/COM, creazione di processi, input iniettato,
   impostazioni di sistema, finestre di altri processi. Riprodurrai l'elenco
   come "Side effects of interest", con righe e condizioni.
3. Segui questa checklist nell'ordine, e riporta solo ciò che il codice mostra:
   lifetime e unload; cosa gira dentro Wh_ModInit; thread, join, blocchi,
   deadlock; correttezza degli hook; costo sui percorsi caldi; effetti
   persistenti; impostazioni (ogni setting governa davvero il suo lavoro?);
   UI/DPI/localizzazione; metadati/README/submission; scope e sovrapposizione
   con mod esistenti.
4. Separa: (a) ciò che l'autore DEVE correggere; (b) ciò che decide il
   maintainer (persistenza, rete, elevazione, overlap); (c) opzionale.
5. Verifica le affermazioni della PR contro il codice: se un fix non tocca la
   causa, se una motivazione non si applica alla funzione accanto a cui è
   scritta, dillo e spiega perché.
6. Per ogni punto delle review precedenti dichiara risolto / parziale / aperto.

REGOLE
- Ogni finding cita righe e uno snippet. Niente "potrebbe essere un problema".
- Se non c'è nulla di bloccante scrivi "No blocking issues. This looks good to
  merge." e passa alle note.
- Non proporre modifiche che servono solo a zittire il reviewer: dì quando il
  reviewer può sbagliare.
- Mai "verificato", "testato", "funziona" per ciò che non hai eseguito.
- Escalation, non decisione: persistenza, rete, elevazione, overlap.
- Rispetta le licenze: non copiare codice dal catalogo; segnala codice di terzi
  senza licenza dichiarata.
- Confronta con la versione pubblicata e marca 🟢 nuovo / 🟡 modificato /
  ⚪ invariato.

OUTPUT: riproduci esattamente la struttura osservata — marcatore sha,
"### Submission review", disclaimer, "Please address…", sintesi, finding
numerati con snippet e fix, <details> Optional improvements / Functionality
notes / Code overview (Code regions + Side effects of interest), "Next steps:"
con /ai-review e /ready-for-reviewer, riga "Generated by AI. Model: …".
````

Il pacchetto generato aggiunge: JSON con metadati, risultati di `awt check`,
inventario `Wh_*`/`WindhawkUtils::*`, superfici shell con copertura, e i
**sospetti con numero di riga** prodotti dallo scan (§8).

---

## 7. Adattamento per una mod scritta con il vibecoding

Una mod generata da un agente ha un profilo di rischio diverso da una scritta a
mano. Aggiungi al prompt, prima della checklist:

* **"Il codice è stato scritto da un agente: non assumere che l'autore sappia
  perché una riga è lì."** Chiedi la giustificazione di ogni hook e di ogni
  thread, e tratta le API "plausibili ma inutili" (`GetProcAddress` mai usato,
  flag di DPI dichiarato e mai applicato) come sospette.
* **Cerca la firma della concatenazione di file**: marker `// >>> BEGIN
  src/...`, `#include` ripetuti, helper duplicati, codice morto, guardie di
  unit test finiti nel mod. Le review reali lo chiamano "leftovers from
  concatenating files".
* **Cerca l'affermazione non verificata**: commenti e README che descrivono un
  comportamento che il codice non ha (un caso reale: un commento su
  `ChangeWindowMessageFilterEx` che descrive il caso sbagliato).
* **Chiedi la catena di verifica**: cosa è stato eseguito, su quale Windows,
  con quale build, e cosa no. Una mod vibecoded tende a dichiarare molto e
  provare poco; il reviewer pretende la lista del non verificato.
* **Sospetta il "tutto in `Wh_ModInit`"**: è l'errore numero uno degli agenti:
  tutto ciò che sembra un setup finisce lì, comprese cose che devono avvenire
  dopo l'avvio dell'host.
* **Sospetta il "tutto in un thread nuovo"**: creare un thread e fare
  `detach()` risolve il blocco nel codice generato e crea il crash all'unload.

---

## 8. Lo strumento: `python3 -m awt.reviewprompt`

```bash
python3 -m awt.reviewprompt mod.wh.cpp --out review-packet.md --json scan.json
python3 -m awt.reviewprompt mod.wh.cpp --profile update      # PR di aggiornamento
python3 -m awt.reviewprompt tests/fixtures/review-vibecoded.wh.cpp
```

Output umano: i sospetti per severità, con riga. Output JSON: `mod`,
`findings[]` (`id`, `category`, `severity`, `confidence`, `lines`,
`occurrences`, `why`, `fix`, `sample`) e `evidence` (metadati, `awt check`,
inventario API, superfici shell, analisi hook).

Le 40 regole sono in `awt/reviewprompt.py::RULES`. Ogni regola dichiara la
propria **confidenza**:

* `observed` — la frase compare davvero nelle review (es. rete, registro,
  `AttachThreadInput`, `SetTimer(nullptr, …)`, `HookSymbols` ripetuto);
* `documented` — è una regola della wiki (es. global e shutdown, API legacy);
* `inferred` — conseguenza plausibile, **non** vista verbatim.

Esempio su un campione che riproduce i difetti osservati
(`tests/fixtures/review-vibecoded.wh.cpp`):

```
---- 7 blocking candidate(s), 3 maintainer question(s), 6 optional
 [blocking]   line 37  Non-trivial global whose destructor runs at process exit
 [blocking]   line 46  Drawing/window geometry without DPI handling
 [blocking]   line 92  COM / shell work inside Wh_ModInit
 [blocking]   line 81,83 AttachThreadInput to a foreign thread
 [blocking]   line 109  Threads created but no Wh_ModUninit to join them
 [blocking]   line 109  Fire-and-forget thread
 [blocking]   line 114  SetTimer(nullptr, ...) returns a new id
 [maintainer] line 55,58 Network access
 [maintainer] line 75,76,106 Hooks on registry enumeration / very hot APIs
 [maintainer] line 101,105 Persistent registry write
 [optional]   line 48,128 Hardcoded text and matching on localised strings
 ...
```

**Limiti, da ripetere ogni volta che si mostra un risultato:**

* è un linter a espressioni regolari su testo senza commenti: macro, `#if`,
  template e codice concatenato possono nascondere o inventare un match;
* un match è un **candidato**, non una prova di difetto; nessun match **non** è
  un certificato di salute (gli esempi sani del repository non producono
  finding solo perché sono piccoli e onesti);
* non compila, non esegue, non inietta: `capabilities` resta com'è, e niente
  qui promuove `verdict.level`;
* non sostituisce `/ai-review` upstream né il reviewer umano, e non dice se la
  PR sarà accettata (per quello: `python3 -m awt.prgate`).

---

## 9. Flusso di lavoro consigliato (mod vibecoded → PR)

1. `python3 -m awt.reviewprompt mod.wh.cpp --out packet.md --json scan.json`
2. Correggi i finding `blocking`, uno alla volta, ri-eseguendo lo scan: la riga
   deve sparire perché il codice è cambiato, non perché l'hai mascherata con un
   commento.
3. Per ogni finding `maintainer` scrivi una riga di README con i fatti (host,
   payload, intervallo, default, opt-out) o elimina la funzionalità.
4. `python3 -m awt.prgate mod.wh.cpp --author LOGIN --pr-body pr-body.md` per i
   controlli deterministici upstream, poi dai `packet.md` a un agente con il
   compito "fai il reviewer" e confronta i suoi finding con `scan.json`.
5. `python3 -m awt.cli check` e `python3 -m awt.cli run` restano ciò che sono:
   euristiche e sandbox Wine. Il prompt non li sostituisce, li mette in
   prospettiva.
6. Solo dopo, `/ai-review` sulla PR reale. Il bot può sbagliare: il processo
   della wiki prevede di **non** applicare un finding che non regge, e di dirlo.

---

## 9a. La review composta, e la categoria "leaks"

Il pacchetto (§6) serviva a far scrivere la review a un modello. Ora lo strumento
la compone anche da solo, **nello stesso formato** dei commenti reali:

```bash
python3 -m awt.reviewprompt mod.wh.cpp --review --out review.md
```

Il confronto è verificabile: le quattro righe di apertura (`### Submission
review`, il disclaimer "done by Claude", il "Remember: …", il "Please address…")
sono **byte-identiche in tutte le 17 review** e lo strumento le riproduce
esattamente (test: `tests/unit/test_review_format.py`). Seguono i finding
numerati con snippet e correzione, `<details> Optional improvements`, `<details>
Code overview` con **Code regions** e **Side effects of interest**, e `Next
steps`. Le differenze sono deliberate e dichiarate:

* la prima riga è un commento di provenienza: `<!-- composed by awt.reviewprompt
  from N heuristic candidate(s); this is a reconstruction … not an upstream
  review -->`;
* i finding `maintainer` restano nella lista numerata ma sono etichettati
  **"Maintainer's call. … decisions, not defects"**, perché il bot reale li
  separa e decide lui;
* la sintesi dice quanti candidati ha usato, quante righe ha il file e che
  **niente è stato compilato o eseguito**;
* in fondo c'è un blocco **Limits** che il bot non ha, perché il bot ha un
  modello che ha letto il codice e questo strumento no.

### Categoria "leaks" (nuova)

Prima esistevano solo due regole sui leak (`Wh_GetStringSetting` senza free, pin
dei moduli). Ora c'è una categoria dedicata con sei regole, perché in un processo
longevo come Explorer i leak sono fra i difetti più costosi e più invisibili:

| Regola | Cosa cerca | Severità | Confidenza |
| --- | --- | --- | --- |
| `leaks.gdi_object` | `CreatePen`/`CreateFont`/`GetDC`/`CreateSolidBrush`/… **senza** nessun `DeleteObject`/`ReleaseDC`/`DeleteDC` nel file | blocking | observed |
| `leaks.handle_per_call` | `OpenProcess`/`CreateToolhelp32Snapshot`/`RegOpenKeyEx`/… senza `CloseHandle`/`FindClose`/`RegCloseKey` | blocking | observed |
| `leaks.com_interface` | `CoCreateInstance`/`SHCreateItemFromParsingName`/… senza `->Release()` né `ComPtr` | blocking | observed |
| `leaks.thread_handle` | thread creato e mai joinato/chiuso | optional | observed |
| `leaks.allocation_without_free` | `malloc`/`new`/`LocalAlloc`/… senza free corrispondente | optional | inferred |
| `leaks.module_reference` | `GetModuleHandleEx`/`LoadLibrary` senza `FreeLibrary` | optional | observed |

Le tre regole `blocking` sono quelle che, in un processo che l'utente tiene
aperto tutto il giorno, esauriscono il limite di 10 000 oggetti GDI o accumulano
handle fino al fallimento — un guasto che si manifesta come "Explorer ha smesso
di disegnare", non come un bug di questa mod.

Esempio su un campione costruito apposta (`tests/fixtures/review-leaks.wh.cpp`):

```
blocking   line 15,16,17,21  GDI or User object acquired per call
blocking   line 32           COM interface acquired and never released
blocking   line 40           Kernel handle acquired in a function that returns early
optional   line 55           Thread started, nothing ever joins or closes it
```

Nota sul metodo: la regola GDI si spegne appena il file contiene **un**
`DeleteObject`/`ReleaseDC`, quindi non segue il singolo percorso (un pen creato
nella riga 15 e cancellato solo nel ramo d'errore passa). È un limite noto delle
euristiche testuali, non un giudizio: la lente `leaks` del protocollo (§9b)
chiede proprio di indicare il sito di rilascio su **ogni** percorso di uscita.

### Categorie "crash" e "shell" (nuove): la mod che porta giù Explorer

Una mod per `explorer.exe` non vive in un processo qualunque: se sbaglia, il
difetto non è un'eccezione nel log, è il desktop che sparisce. Due categorie
nuove coprono i modi in cui una mod uccide o blocca l'host, perché sono
esattamente i difetti che una mod vibecoded introduce quando "sembra funzionare"
sulla macchina di chi l'ha scritta (le sette regole `crash.*` e `shell.*`
seguono la stessa forma del resto dello scan: espressione regolare su testo
senza commenti, nessun grafo delle chiamate):

| Regola | Cosa cerca | Severità | Confidenza |
| --- | --- | --- | --- |
| `crash.synchronous_hook_body` | un hook che chiama **sé stesso** invece dell'originale salvato (ricorsione fino allo stack) | blocking | observed |
| `crash.unchecked_return` | `FindWindowW`/`OpenProcess`/`CreateEventW`/… il cui risultato viene usato senza controllo | blocking | observed |
| `crash.string_size` | buffer a dimensione fissa (`WCHAR text[64]`) **più** una copia che non può conoscerne la dimensione (`lstrcpyW`, `wcscpy`, `wsprintf`): `GetWindowTextW(h, buf, 64)` non è un finding | blocking | observed |
| `shell.infinite_wait_ui` | `WaitForSingleObject(..., INFINITE)`, `SendMessage` bloccante, `SendMessageTimeout(..., INFINITE)`, `WaitForInputIdle` | blocking | observed |
| `shell.deadlock_lock` | dentro un hook: `GetWindowLongPtr`/`SetWindowLongPtr`/`NtUser*`/`NtGdi*`/`*LockWindow*`, cioè rientro nei lock user32/win32u che il chiamante può già tenere | blocking | observed |
| `shell.shell_restart_risk` | `TerminateProcess`/`ExitProcess`/`ExitWindowsEx`/`PostQuitMessage`: un riavvio della shell che porta via tutto ciò che l'utente aveva aperto | maintainer | observed |
| `shell.recursion` | funzione che chiama sé stessa senza caso base | blocking | inferred |

Due dettagli implementativi che cambiano i risultati:

* due regole girano solo dentro la regione `hookbody`, non su tutto il file:
  `crash.synchronous_hook_body` e `shell.deadlock_lock`. Lo strumento individua i
  corpi degli hook (funzioni che tengono un `*_Original`, e funzioni registrate
  via `SetFunctionHook`/`Wh_SetFunctionHook`) e cerca lì. `shell.infinite_wait_ui`
  invece guarda tutto il file: un `INFINITE` in una funzione di utilità che il
  thread UI chiama è lo stesso blocco, e non si può escludere guardando il nome;
* `SendMessageTimeout` **non** è più un difetto di per sé: è la correzione
  suggerita, quindi scatta solo con un timeout `INFINITE`. Un test lo blocca
  (`test_a_bounded_wait_is_not_flagged_but_a_blocking_send_still_is`), perché la
  prima versione della regola segnalava anche la correzione.

Specimen: `tests/fixtures/review-crash-hang.wh.cpp` (ricorsione nell'hook,
attesa infinita, HWND non controllato, buffer fisso, `TerminateProcess`).
Output: **5 blocking / 3 maintainer / 3 optional**, con le righe citate.

Totale attuale: **13 categorie, 40 regole, 13 lenti** (le lenti `crash` e
`shell` sono domande aperte, non elenchi di pattern).

## 9b. Auto-interrogazione: può l'agente fare il reviewer di se stesso?

Sì, ma non come "rileggi il tuo codice e sii critico". Quel prompt non funziona,
e il motivo è strutturale: un agente che rilegge il file che ha appena scritto
**non vede l'artefatto, vede il proprio ragionamento**. Riempie i vuoti dalla
memoria di ciò che intendeva, e non può contraddire l'intenzione. Per questo una
mod vibecoded sembra corretta a chi l'ha generata e ovvia a chi la legge.

Funziona invece quando l'agente **non è mai l'autore nella stessa finestra di
contesto**: si separa l'artefatto dall'intenzione, si rifiuta l'intenzione e si
pone una domanda alla volta, così un "sembra a posto" non può coprire il resto.
È il protocollo che implementa lo strumento:

```bash
python3 -m awt.reviewprompt mod.wh.cpp --self-review .sandbox/sr
cat .sandbox/sr/README.txt
```

Produce 11 file da eseguire come **chiamate separate**:

| File | Cosa fa | Cosa NON vede |
| --- | --- | --- |
| `00-packet.md` | prospettiva del reviewer + scan + evidenze | — |
| `01-lifetime.md` … `10-scope.md` | una lente per file, **solo il sorgente** e senza contesto d'autore ("l'autore non sei tu, il suo ragionamento non esiste, la risposta deve essere derivabile dal testo") | i risultati dello scan (altrimenti l'attenzione è guidata solo sui pattern già noti) |
| `99-verification.md` | passata avversaria sui finding: `confirmed` / `rejected` / `cannot decide from source`, con lo snippet; "i commenti nel sorgente sono affermazioni dell'autore, non prove" | — |

Poi `--check-answers` su ogni risposta: controllo **meccanico**, non di merito.

### Le tre ragioni per cui il loop si auto-inganna, e il rimedio

1. **Compiacenza.** Il modello che ha scritto il codice lo giudica coerente con
   la propria intenzione. Rimedio: nessun contesto d'autore, una lente per
   volta, e una clausola esplicita che premia `rejected` e ammette
   `nothing found under this lens`.
2. **Numeri di riga inventati.** È il fallimento che questa sessione ha
   osservato dal vivo: con un sorgente di 127 righe le risposte citavano 109,
   114, 52 dove stavano 91, 103, 35 — *offset di una revisione precedente*,
   non errore di calcolo. Un finding con la riga sbagliata non è verificabile e
   non deve entrare nel report. Rimedio: `--check-answers`, che confronta ogni
   snippet citato con il sorgente e ogni numero con la riga dello snippet.
3. **Sovrastima di sé.** Lo scan conosce solo le forme che ha già visto. Rimedio:
   le lenti sono domande aperte ("assumi che ogni hook sia installato male"),
   non un elenco di pattern; nello specimen di prova una lente ha trovato un
   difetto (`Sleep(200)` su un `static bool` chiamato dal thread UI dell'host)
   che nessuna delle 40 regole vede.

### Cosa resta fuori anche così

Il self-review non dimostra niente: non compila, non esegue, non inietta. Un
agente che si autointerroga può ancora sbagliare nella stessa direzione
dell'autore — è la ragione per cui il protocollo lo fa *dichiarare*
`cannot decide from source` invece di indovinare, e per cui il report finale
deve portare la frase sui limiti. La decisione resta al maintainer; la verifica
vera resta su Windows.

## 9c. Esecuzione vera: il laboratorio Windows `windhawk-ai-lab`

Lo scan statico e la review composta ragionano sul codice. Per la domanda
"questa mod blocca o fa cadere `explorer.exe`?" esiste un secondo strumento,
il laboratorio esterno
[`babamohammed2022/windhawk-ai-lab`](https://github.com/babamohammed2022/windhawk-ai-lab):
un workflow GitHub che compila la mod con il clang di Windhawk, la inietta in un
`explorer.exe` vero su un runner Windows, guida mouse e tastiera con uno
scenario, fa screenshot e legge il registro eventi di Windows. Questo repository
fa da ponte, senza mai spacciare il risultato per una prova di correttezza:

```bash
python3 -m awt.labprep plan mod.wh.cpp --out lab/        # scenario.json + mod + note
#   -> carica lab/scenario.json e lab/active_mod.wh.cpp nel repository del lab
python3 -m awt.labprep review report.md --mod mod.wh.cpp  # legge il report
```

`plan` scrive solo cose che il lab sa eseguire: screenshot prima / durante /
dopo l'unload, `warmupSeconds`, eventuali `settings` presi dal blocco
`[Settings]`, e una sola asserzione — `shell-survived-the-run`, cioè la taskbar
(`family: taskbar`) è ancora lì alla fine. Non inventa altro: il lab conosce
`assert` con `expect: present|absent`, `visibility`, `family` o `classes`, più i
passi `click_start_button`, `right_click_taskbar_empty`, `move`, `key_escape`,
`edge_gesture_up`, … e uno scenario che promette più di così sarebbe una bugia.
Il file `README-lab.txt` che scrive accanto ripete che lo scenario **non è un
test comportamentale**: le asserzioni verificano l'esistenza di una classe
finestra, non una posizione, un colore, un leak o un blocco.

### Un comando solo: `run`

```bash
python3 -m awt.labprep run mod.wh.cpp --yes     # ~10 minuti, scrive sul repo del lab
```

`run` fa il giro intero: crea un branch `test/<mod-id>-<timestamp>` dal `main` del
lab, ci mette `mods/active_mod.wh.cpp` e `mods/scenario.json`, lancia
`test-windhawk-mod.yml` su `windows-2025`, aspetta (poll di 20 s, timeout 900 s,
`--timeout`/`--poll`/`--no-wait`), scarica `latest/report.md` da `ci-results` e
stampa lo stesso blocco di `review`.

Tre dettagli che sono costati un test ciascuno:

* **serve `--yes`**: scrive su un repository esterno e consuma CI. Senza, esce con
  codice 2 e lo dice;
* **`--push auto`** prova `git push` e, se viene rifiutato, passa alla Contents API
  (branch da `main` + PUT dei due file). Le due strade non sono equivalenti per i
  permessi: un token di GitHub App può scrivere via API ed essere rifiutato dal
  push. Con `--push git|api` si forza una delle due;
* **un 403 non è un bug del comando**: l'errore dice le due vie d'uscita (dare al
  token accesso in scrittura al repo del lab, oppure caricare i due file a mano e
  leggere il report con `review`). In questo ambiente il token crea PR su questo
  repository e *non* scrive sul lab: verificato, non supposto.

`review` legge il `report.md` pubblicato (più `diagnostics.json`, `mod-log.txt`,
`engine-logs.txt`, `input-hooks.json` e i PNG, se ci sono) e produce un blocco
da mettere **sopra** la review statica, con verdetto, ambiente, asserzioni,
controllo eventi, e soprattutto la sezione **"What this run does not prove"**.

Cosa il laboratorio **non** può dire, misurato sul suo stesso codice e sui suoi
report, non supposto:

* gira su `windows-2025`, `Microsoft Windows [Version 10.0.26100.33828]`, cioè
  **Windows Server**, schermo `1024x768`: la shell non è un desktop client, e
  taskbar/Start/DPI lì sono indicativi, non verificati su Windows 11;
* il controllo dei crash legge gli eventi **1000/1001/1002** del registro
  Application: un crash (1000/1001) e un blocco che Windows stesso ha
  dichiarato (**1002**, "stopped interacting") si vedono, ma un host congelato
  che non genera mai un evento no, un riavvio della shell che non scrive niente
  nel log nemmeno, e i provider nella lista ignorata
  (`Microsoft-Windows-LoadPerf`, `WmiApRpl`) non contano;
* le asserzioni verificano solo la presenza/assenza di classi finestra: non
  possono fallire per una posizione sbagliata, un colore, un leak;
* il lab **riavvia `explorer.exe` di proposito** prima del test (per dare
  all'engine un processo nuovo in cui iniettare) e con le mod "tool" può
  esistere più di un `explorer.exe`: il pid della tray che cambia non è un
  difetto della mod, ma rende "la taskbar c'è ancora" una prova debole;
* la cattura di `OutputDebugString`/`Wh_Log` è rotta su quel runner (lo dice il
  suo `LAB-STATO.md`): `mod-log.txt` vuoto o `mod_loaded: false` non
  significano "la mod non è partita", e `labprep` lo riporta come limite noto,
  non come colpa dell'autore;
* lo scenario può non raggiungere mai il percorso rischioso: un PASS con
  candidati `crash`/`shell` aperti è una contraddizione solo apparente, e
  `labprep` chiede quale asserzione sarebbe fallita se quel codice fosse stato
  eseguito.

Per questo il blocco composto finisce sempre con: *"The lab compiled and ran the
mod on a real Windows machine; the static review in this repository still owns
the reasoning about lifetime, leaks and the shell. Neither replaces the other."*

## 10. Fonti

* 17 commenti `/ai-review` del bot `windhawk-reviewer[bot]` in
  `ramensoftware/windhawk-mods`, scaricati il 2026-12-12 (id 7646933044 …
  7654910417); esempi citati: #5513 (questa organizzazione), #6168, #7372,
  #8130, #8201, #8642, #8657.
* `.github/pr_flow.cjs`, `.github/comment_commands.cjs`,
  `.github/workflows/{pr_labels,pr_commands,pr_queued_ai_review,pr_validation}.yml`.
* `.github/pr_validation.py` e `pull_request_template.md` (snapshot vendorizzato
  in `third_party/windhawk-pr-validation/`, hash in `data/manifest.json`).
* Wiki Windhawk: Mod submission review process, Mod lifetime, Global objects
  and process shutdown, Mods as tools, Development tips, Overlap with existing
  mods, Creating a new mod.
* `docs/testing-roadmap.md` (prospettiva di questo bench) e
  `docs/pr-readiness.md` (controlli deterministici).
* `babamohammed2022/windhawk-ai-lab`: `ci/run_windhawk_lab.py`, `AGENTS.md`,
  `mods/scenario.json`, `mods/scenarios/*.json`, il workflow, il branch
  `ci-results` (`latest/report.md`, `diagnostics.json`, `input-hooks.json`) e il
  suo `LAB-STATO.md`; il report usato come fixture in
  `tests/fixtures/lab/report-pass.md` è quello pubblicato (commit `26c7b3c` del
  branch `ci-results`), verbatim tranne un commento di provenienza.
