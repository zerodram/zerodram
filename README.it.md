# ZeroDRAM

**Parla con modelli di intelligenza artificiale più grandi della tua memoria.** Sul tuo Mac, PC o computer Linux, senza scheda grafica e, dopo il download, senza internet. *([English](README.md))*

![Qwen4 35B scrive una risposta nell'app, e il pannello mostra che in tutto occupa 4 GB di memoria](docs/demo.webp)

*Qwen4 35B ha 35 miliardi di pesi. Qui gira su un MacBook Air con un limite di 4 GB per l'intero programma. La registrazione è a velocità reale.*

| | |
| --- | --- |
| **Mac** | **[Scarica l'app](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-mac.zip)** per macOS 12 o successivi, con chip Apple o processore Intel |
| **Windows** | **[Scarica il programma](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-windows.zip)** per Windows 10 o 11. Novità della versione 4 |
| **Linux** | Scarica il programma per **[x86-64](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-linux-x86_64.tar.gz)** o **[arm64](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-linux-aarch64.tar.gz)** |

* **Modelli grandi, poca memoria.** Su un MacBook Air, che non ha ventola, Qwen4 35B scrive 56 token al secondo se può usare 11 GB, 42 con un limite di 8 GB, 17 con 4 GB e 5,5 con 2 GB.
* **Il limite lo decidi tu, e le risposte restano le stesse**, bit per bit. Con meno memoria ci vuole solo più tempo.
* **I tuoi file GGUF si aprono così come sono**, se sono di gpt-oss o Qwen3, e il limite vale anche per loro. Non si converte niente.
* **Una chat completa, non solo un motore.** Legge PDF, foto e cartelle con centinaia di file, crea documenti Word, Excel e PowerPoint, e fa i conti con piccoli programmi, in JavaScript o in Python, invece di tirare a indovinare. Una chat può avere un milione di token. Gli altri programmi lo usano come l'API di OpenAI.
* **Piccolo e privato.** Pochi megabyte di C++ senza dipendenze, nessun account, e niente lascia il computer se non lo chiedi tu.

## Confronto con altri programmi

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/compare-dark.svg">
  <img src="docs/compare-light.svg" width="760" alt="Barre: su un MacBook Air con 16 GB ZeroDRAM scrive 54 token al secondo con gpt-oss 20B e occupa 9,5 GB, llama.cpp 34 con 12,1 GB, MLX 33 con 12,4 GB, Ollama 34 con 12,1 GB. Qwen4 35B: ZeroDRAM 56 con 10,9 GB, llama.cpp 22 con 12,7 GB">
</picture>

Le stesse domande sullo stesso computer, un programma dopo l'altro, sempre partendo da freddo. *Memory taken* è di quanto è scesa la memoria libera del computer. Qui llama.cpp, MLX e Ollama calcolano sulla scheda grafica, ZeroDRAM sul processore.

* **I nostri file** scrivono 54 token al secondo con gpt-oss 20B e 56 con Qwen4 35B. llama.cpp arriva a 34 e 22, e ha bisogno di 2–3 GB in più.
* **Lo stesso file GGUF, più grande della memoria:** Qwen3 30B, 18,6 GB su questo computer che ne ha 16. ZeroDRAM scrive 26 token al secondo. llama.cpp arriva a 13 con la migliore di cinque impostazioni, e con quelle normali macOS doveva spostare sul disco così tanta memoria che l'abbiamo fermato.
* **Lo stesso file GGUF** di gpt-oss è ugualmente veloce nei due programmi, nelle risposte brevi. ZeroDRAM occupa 2 GB in meno, e la sua prima risposta comincia 6 secondi dopo l'avvio invece di 20.
* **Un testo lungo** di 6.200 token viene letto in 8–9 secondi dai nostri file. llama.cpp ha bisogno di 21 secondi con gpt-oss e 37 con Qwen4.
* **Con un limite piccolo** di 4 GB Qwen4 35B scrive ancora 17 token al secondo. Dal 28 dicembre anche llama.cpp può lasciare gli esperti sull'SSD: 12 token al secondo con 7,6 GB.
* **Dove gli altri sono migliori:** conoscono molti più modelli. E in una risposta di 1.500 token dal file GGUF llama.cpp scrive 33 token al secondo su questo computer e ZeroDRAM 16, perché tiene il chip sotto i 60 °C. Con i nostri file sono 32 contro 33 con gpt-oss, e 35 contro 24 con Qwen4.

[Tutti i numeri, le versioni e i comandi](docs/results.md#compared-with-other-programs), e [le stesse prove su Windows, su Linux e su un computer con 8 GB](docs/results.md#windows-and-linux) (in inglese). `bench/rivals.py` le ripete sul tuo.

## Per iniziare

**Mac.** Apri lo zip, sposta l'app nelle Applicazioni e aprila. La prima volta macOS la blocca, perché l'app [non ha un certificato a pagamento](#domande): vai in Impostazioni di Sistema → Privacy e sicurezza e fai clic su *Apri comunque*.

**Windows.** Estrai la cartella e apri `ZeroDRAM.exe`. La chat ha una finestra tutta sua, e chiudendola il programma termina. La prima volta Windows ti avvisa, perché [non conosce ancora il programma](#domande): fai clic su *Ulteriori informazioni* → *Esegui comunque*.

**Linux.** `tar xzf ZeroDRAM-linux-*.tar.gz && ZeroDRAM/zerodram serve --open`

**Con una riga nel terminale**, su un Mac o su Linux:

```bash
curl -fsSL https://raw.githubusercontent.com/zerodram/zerodram/main/install.sh | sh
```

Su Windows, in PowerShell:

```powershell
irm https://raw.githubusercontent.com/zerodram/zerodram/main/install.ps1 | iex
```

Scarica l'ultima versione, la controlla e la mette al suo posto (che cosa fa: [install.sh](install.sh), [install.ps1](install.ps1)). Così il computer non ti avvisa, perché solo i browser segnano i loro file come scaricati.

**Una versione nuova** si presenta accanto alle chat: con un clic si scarica, viene controllata e ZeroDRAM si riavvia, con le tue chat al loro posto. Nel terminale lo fa `zerodram update`. Le versioni prima della 4.0.3 non lo sanno ancora fare: scarica i file un'altra volta, o usa la riga qui sopra.

Scegli un modello, aspetta il download, scrivi. Con un file grande puoi cominciare prima che sia completo. Se il computer ha 8 GB di memoria, Qwen3 30B è un buon primo modello, con 16 GB Qwen4 35B o gpt-oss 20B veloce.

**Hai già un file GGUF?** *Apri un file GGUF* nella pagina dei modelli, oppure `zerodram chat MODELLO.gguf`. [Quali file funzionano, e come usare quelli di Ollama](docs/gguf.md#which-files) (in inglese).

**Nel terminale** (su un Mac prima `alias zerodram=/Applications/ZeroDRAM.app/Contents/Helpers/zerodram`):

```bash
zerodram get qwen4-35b                     # scarica un modello. Senza nome: l'elenco
zerodram chat qwen4-35b --memory 4000      # una chat con un limite di 4 GB
zerodram serve qwen4-35b                   # la pagina, e un'API come quella di OpenAI, su http://localhost:8080
```

[Tutte le opzioni, e come usarlo da Python](docs/terminal.md).

**Dal codice sorgente,** con un compilatore C++20 (su Mac: `xcode-select --install`, su Windows [MSYS2](docs/terminal.md#from-the-source)):

```bash
git clone https://github.com/zerodram/zerodram && cd zerodram && ./build.sh && python/zerodram/zerodram serve --open
```

## Che cosa ci puoi fare

![L'app: da 300 fatture Qwen4 35B ha fatto un grafico e un file Excel. A destra una mappa mostra quali dei suoi esperti sono in memoria](docs/app.jpg)

* **Fare domande sui tuoi file.** Trascina sulla pagina PDF, scansioni, foto, file ZIP o intere cartelle. Il modello legge mentre scrivi la domanda. Un PDF di 2.000 pagine è pronto dopo 5 secondi, e ciò che il modello ha capito di un file resta sul disco, così lo legge una volta sola.
* **Avere numeri esatti.** «Qual è il totale di queste 300 fatture?» Il modello scrive un piccolo programma che le esamina tutte, lo esegue in un riquadro chiuso e risponde con quello che stampa. Nella nostra prova il totale era giusto al centesimo.
* **Risolvere problemi difficili.** Rompicapi, probabilità, chimica, conti in tanti passaggi. Il modello scrive un programma che prova tutte le possibilità, poi mostra che ogni condizione è rispettata. Se un programma non stampa nulla o una risposta gira a vuoto, l'app se ne accorge e lo fa correggere ([40 problemi](docs/results.md#hard-problems)).
* **Avere documenti.** Un file Word, una tabella Excel, una presentazione, un PDF, un grafico. Basta «mi fai una fattura?» per avere un foglio da salvare in PDF o in Word, con l'IVA del tuo paese. Anche ogni altra risposta si può salvare. Quello che sai solo tu, per esempio una data o un prezzo, resta uno spazio da riempire lì stesso. Per un libro o venti pagine il modello fa prima una scaletta, poi più capitoli crescono insieme.
* **Farlo scrivere in italiano.** Lettere, e-mail, temi, discorsi, racconti. La risposta comincia appena premi Invio, perché il modello legge mentre scrivi. Quando un testo è pronto, il dizionario del tuo sistema trova le parole che non esistono, e il modello dice che cosa voleva scrivere.
* **Giocare con quello che chiedi.** «Crea tetris», «un gioco dove una gallina attraversa la strada», «un timer per la cucina», «un quiz in Python». Funziona subito nella chat, e l'app lo prova prima di dartelo: ciò che non va torna al modello.
* **Programmare in ZeroDRAM Code.** Uno spazio solo per il codice, sotto *Nuova chat*. Il motore tiene in memoria gli esperti che il codice usa, e le risposte restano le stesse. Il modello prova i suoi programmi prima di consegnarli.
* **Mostrargli immagini.** Qwen4 vede foto, grafici, disegni, scritte a mano e le figure di un PDF.
* **Fargli cercare qualcosa.** Solo se accendi il mappamondo sotto il testo, e la risposta nomina le fonti.
* **Scrivere senza fine.** Una chat lunga si comprime da sola, e ciò che serve della parte vecchia torna parola per parola.
* **Tenere fresco il computer.** Su Mac l'app tiene il chip tra 55 e 60 °C, senza pause.

[Tutto sull'app e sulla pagina](docs/server.md) (in inglese).

## I modelli

| modello | pesi | file | memoria | adatto a |
| --- | --- | --- | --- | --- |
| [**Qwen4 35B**](https://huggingface.co/zerodram/Qwen4-35B-A3B-ZeroDRAM) | 35 miliardi | 17,8 GB | 1 GB, meglio 6–8 | vede le immagini, prima ragiona o risponde subito, e i testi lunghi quasi non lo rallentano |
| [**Swift Qwen4 35B**](https://huggingface.co/zerodram/Swift-Qwen4-35B-A3B-ZeroDRAM) di UkisAI | 35 miliardi | 51 MB in più, accanto a Qwen4 | come Qwen4 35B | lo stesso modello, addestrato ancora per usare meno parole nei ragionamenti |
| [**gpt-oss 20B veloce**](https://huggingface.co/zerodram/gpt-oss-20b-ZeroDRAM) di OpenAI | 20,9 miliardi | 10,5 GB | 1 GB, meglio 8 o più | ragionamento, matematica e codice, circa un quinto più rapido del file esatto qui sotto |
| [**gpt-oss 20B**](https://huggingface.co/zerodram/gpt-oss-20b-ZeroDRAM) di OpenAI | 20,9 miliardi | 11,5 GB | 1 GB, meglio 8 | lo stesso, quasi identico all'originale |
| [**Qwen3 30B**](https://huggingface.co/zerodram/Qwen3-30B-A3B-Instruct-2507-ZeroDRAM) | 30,5 miliardi | 10,7 GB | 1 GB, meglio 4–8 | quasi tutto, in molte lingue, e rapido con poca memoria |
| [**MiniCPM5 15B**](https://huggingface.co/zerodram/MiniCPM5-15B-A2.5B-ZeroDRAM) di OpenBMB | 15 miliardi | 7,2 GB | 1 GB, meglio 4–8 | un file piccolo per un computer con 8 GB, bravo con il codice, meglio in inglese e cinese che in italiano |
| [**Muse Glimmer 1.5 30B**](https://huggingface.co/zerodram/Muse-Glimmer-1.5-30B-ZeroDRAM) di Meta | 27,9 miliardi | 8,7 GB | 11 GB che gli altri programmi lasciano liberi | il più nuovo. Ogni parola usa tutti i suoi pesi, quindi vuole un computer con 24 GB, o con 16 e poco altro aperto. Con meno scrive meno di una parola al secondo |
| [**DeepSeek V4 Flash**](https://huggingface.co/zerodram/DeepSeek-V4-Flash-0731-ZeroDRAM) | 284 miliardi | 114 GB, oppure 104 | 4 GB, meglio 64 o più | le domande più difficili, con pazienza o con molta memoria |
| [**DeepSeek R1 8B**](https://huggingface.co/zerodram/DeepSeek-R1-0528-Qwen3-8B-ZeroDRAM) | 8,2 miliardi | 3,6 GB | 4 GB | pensa prima di rispondere: matematica, logica |
| [**Nemotron Cascade 8B**](https://huggingface.co/zerodram/Nemotron-Cascade-8B-ZeroDRAM) di NVIDIA | 8,2 miliardi | 4,3 GB | 5 GB | lo stesso, e può anche rispondere subito |

Sono i modelli originali, compressi per questo programma ([quanto sono vicini all'originale](docs/results.md#how-close-to-the-originals)). *Memoria* è quella del programma con il modello, non dell'intero computer.

## Quanta memoria, quanta velocità

Token al secondo su un MacBook Air (M4, 16 GB, senza ventola), a metà classifica di sei–otto risposte. *Libero* è quello che il programma prende da solo finché non serve ad altri, da 9 a 11 GB:

| limite per l'intero programma | libero | 8 GB | 6 GB | 4 GB | 2 GB | 1 GB |
| --- | --- | --- | --- | --- | --- | --- |
| **Qwen4 35B** | 56 | 42 | 32 | 17 | 5,5 | 1,5 |
| **gpt-oss 20B veloce** | 54 | 45 | 20 | 7 | | |
| **gpt-oss 20B** | 48 | 35 | 14 | 6 | | |
| **Qwen3 30B** | | 30–40 | | 18 | 7 | 3 |
| **MiniCPM5 15B** | 66 | | | 24 | 8 | 3,5 |
| **Muse Glimmer 1.5 30B** | 7, con 11 GB liberi | | | | | |
| **DeepSeek V4 Flash** | | 1,3 | | | | |

La prima parola arriva dopo 0,2–2 secondi. Su questo computer le risposte lunghe sono più lente, perché l'app tiene il chip sotto i 60 °C: su 1.500 token Qwen4 scrive 35 token al secondo e gpt-oss 20B veloce 32. Un documento di 50 pagine viene letto in meno di un minuto, dal motore neurale del Mac.
I processori senza unità per matrici, come quelli di quasi tutti i PC e dei Mac prima dell'M4, sono più lenti. [Tutte le misure, e come ripeterle](docs/results.md).

## Come funziona?

Questi modelli hanno esperti, piccole reti di cui ogni parola ne interroga solo poche: 3 dei 35 miliardi di pesi di Qwen4. Un programma che tratta il file come un blocco unico deve tenerlo tutto in memoria. ZeroDRAM conosce gli esperti.

* **La memoria va agli esperti che usi.** Gli altri aspettano sull'SSD, vengono letti quando una parola ne ha bisogno, e quasi sempre sono previsti, quindi arrivano in tempo.
* **I pesi si moltiplicano da compressi.** Quelli dei nostri file occupano da uno a quattro bit. Vengono decodificati nei registri del processore, e in memoria non c'è mai una copia non compressa.
* **Indovina le prossime parole** e ne controlla diverse in un solo passaggio. Un'ipotesi sbagliata costa un po' di tempo, e non cambia mai la risposta.
* **Le conversazioni sono piccole.** I loro numeri occupano da 2 a 8 bit, e ciò che non entra nel limite va in un file temporaneo cifrato.

Di più, in inglese: [il motore](docs/architecture.md), [i modelli grandi](docs/large.md), [il compressore](docs/compression.md), e [come comprimere un modello tuo](large/README.md).

## Domande

**Consuma l'SSD?** No. Un SSD si consuma scrivendo, e i pesi vengono solo letti. Con un limite di 4 GB Qwen4 35B ha dato dieci risposte, due su un documento di 5.600 parole: il programma ha letto 310 GB e ne ha scritti 0,26. Quasi tutto era
ciò che aveva capito del documento, così nessuno aspetta due volte per lo stesso. Nell'app occupa al massimo 12 GB, e un pulsante lo svuota. macOS scrive molto di più quando finisce la memoria e sposta sul disco gli altri programmi. Il limite serve proprio a evitarlo.

**Le risposte sono peggiori di quelle dell'originale?** Un po', come con ogni modello compresso. In un esame con domande di MMLU Qwen4 35B ne ha azzeccate il 76,9% nel nostro file e il 77,7% nell'originale di 114 GB, Qwen3 30B il 77,9% e il 78,8%. gpt-oss 20B conserva i suoi esperti bit per bit.
[Confronto con altri file della stessa grandezza](docs/results.md#how-close-to-the-originals).

**Perché il computer mi avvisa di stare attento?** macOS lo fa perché non paghiamo ad Apple un certificato. Windows lo fa con ogni programma nuovo senza firma, finché [non l'hanno scaricato in tanti](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation). Se è attivo il *Controllo intelligente delle app*, Windows 11 non apre affatto un programma così. Da dove viene un file lo puoi controllare in un altro modo: i file da scaricare li creano i computer di GitHub dal codice pubblico, e lo certificano.
`gh attestation verify ZeroDRAM-mac.zip --repo zerodram/zerodram` lo mostra. Ogni pacchetto per Windows viene controllato con Microsoft Defender prima di essere pubblicato. Oppure costruisci il programma da te: ci vuole un minuto.

**Che cosa invia?** Niente di tuo, tranne ciò che chiedi tu: il download di un modello e, se accendi il mappamondo sotto il testo, la ricerca su internet. Il motore di ricerca e le pagine che apre vedono allora quello che mostra loro ogni browser. Una volta al giorno la pagina chiede a GitHub il numero dell'ultima versione di ZeroDRAM. Un clic sul numero della versione, in fondo all'elenco delle chat, porta all'interruttore che lo spegne. Le chat restano sul computer.

**Come lo tolgo?** Cancella il programma e le sue cartelle: [ecco dove sono](docs/server.md#where-everything-is) (in inglese). Lo spazio lo occupano soprattutto i modelli; la pagina mostra quanto è grande ognuno e può anche cancellarli.

**Il mio computer ha solo 8 GB.** Allora il programma ne prende da solo circa 4, e tu puoi dargliene di più o di meno. Su un Mac virtuale con 7,5 GB e tre core di un M1 Qwen4 35B scrive 5,9 token al secondo, e con llama.cpp 1,0. Su Linux con 8 GB sono 13, e 4,8 ([misurato da GitHub](docs/results.md#windows-and-linux)).

**Perché non usare semplicemente la scheda grafica del Mac?** Ha bisogno di tutti i pesi in memoria. Se un modello ci sta e ti lascia abbastanza spazio, MLX e llama.cpp sono buone scelte. Questo programma è per i modelli che non ci stanno, o che devono lasciare posto agli altri tuoi programmi.

## Limiti

* **Non tutti i modelli.** Apre i suoi file e [i file GGUF di gpt-oss e Qwen3](docs/gguf.md). I modelli con altri tipi di strati richiedono lavoro.
* **Con poca memoria la velocità la decide l'SSD**, e resta impegnato: con 2 GB Qwen4 35B legge circa 400 MB per ogni token. Un disco esterno o vecchio è molto più lento.
* **I file lunghi richiedono tempo** la prima volta: 100 pagine circa due minuti sul MacBook Air, e da tre a quattro volte tanto senza motore neurale, come su Windows, su Linux o su un Mac con processore Intel. La pagina comincia mentre scrivi.
* **«Bit per bit» riguarda il processore.** Il motore neurale di un Mac, che legge i testi lunghi, arrotonda in altri punti. Quindi una risposta su un file lungo può avere altre parole con un altro limite. `--no-neural` lo esclude.
* **Windows è nuovo.** Windows riconosce il testo di un PDF come quello di una scansione, quindi nei caratteri piccoli ogni tanto una lettera può essere sbagliata. Sui computer virtuali di GitHub, con quattro thread e 16 GB, gpt-oss 20B veloce scrive 23 token al secondo e Qwen4 35B 9,9.
* **Le schede grafiche** aiutano solo se sono di NVIDIA, su Linux, e [con alcuni dei modelli](docs/large.md#on-a-gpu).

## Prove, licenza

Le prove creano piccoli modelli casuali, confrontano bit per bit tutti i nuclei di calcolo, i numeri di thread, i limiti e i modi di conservare i pesi, confrontano i risultati con una versione lenta della stessa aritmetica, danneggiano file, interrompono download, riempiono il disco, e usano il programma, il server e l'app come farebbe una persona.
Girano su macOS, Linux e Windows a ogni modifica. `./build.sh && cd tests && PYTHONPATH=../python python3 -m unittest`

Il programma ha la licenza Apache 2.0, vedi [LICENSE](LICENSE) e [NOTICE](NOTICE). I modelli mantengono la loro: Apache 2.0 per Qwen, gpt-oss, Muse Glimmer, MiniCPM5 e SmolLM2, MIT per DeepSeek, NVIDIA Open Model License per Nemotron. Meta chiede a tutti di rispettare le [regole d'uso](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B/blob/main/USAGE_POLICY.md) di Muse Glimmer.
[Le novità di ogni versione](CHANGELOG.md) (in inglese).
