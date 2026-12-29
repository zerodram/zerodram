# ZeroDRAM

Grandi modelli linguistici su computer con poca memoria. *([English](README.md))*

**Qwen4 35B, un modello di chat con 35 miliardi di pesi, in 4 GB di memoria, oppure in 2. DeepSeek V4 Flash, che ne ha 284 miliardi, in 4
GB.** Sul tuo computer, senza scheda grafica e, dopo il download, senza internet. Su un MacBook Air Qwen4 scrive 42 token al secondo
in 8 GB, 18 in 4 GB e 5,5 in 2 GB, oppure circa 28 nelle risposte lunghe con il chip tenuto intorno ai 60 °C, e legge un documento di 50 pagine in meno di un minuto.
Vede anche foto, grafici, disegni e le figure dentro un PDF, e una chat può avere un milione di token.
DeepSeek V4 in così poca memoria è lento: 1,3 token al secondo in 8 GB.

**[App per Mac](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-mac.zip)** ·
**[Programma per Linux](https://github.com/zerodram/zerodram/releases/latest)** ·
**[Modelli su Hugging Face](https://huggingface.co/zerodram)**

![L'app: una risposta di Qwen4 35B, e una mappa che mostra quali esperti sono in memoria](docs/app.jpg)

Il limite di memoria cambia la velocità e mai la risposta, nemmeno di un bit, tranne dopo [testi lunghi su un Mac](#quanta-memoria-quanto-veloce).
Il programma è C++ senza dipendenze, meno di 5 MB.

## I modelli

| modello | pesi | file | gira con | adatto a |
| --- | --- | --- | --- | --- |
| [**Qwen4 35B**](https://huggingface.co/zerodram/Qwen4-35B-A3B-ZeroDRAM) | 35 miliardi | 17,8 GB | 1 GB, meglio 6 o 8 | nuovo: vede le immagini, ragiona prima o risponde subito, e i testi lunghi quasi non lo rallentano |
| [**Swift Qwen4 35B**](https://huggingface.co/zerodram/Swift-Qwen4-35B-A3B-ZeroDRAM) di UkisAI | 35 miliardi | 51 MB in più, accanto a Qwen4 | come Qwen4 35B | lo stesso modello, addestrato ancora per usare meno parole nei ragionamenti |
| [**DeepSeek V4 Flash**](https://huggingface.co/zerodram/DeepSeek-V4-Flash-0731-ZeroDRAM) | 284 miliardi | 114 GB, o 104 | 4 GB, meglio 64 o più | le domande più difficili, con pazienza o molta memoria |
| [**gpt-oss 20B fast**](https://huggingface.co/zerodram/gpt-oss-20b-ZeroDRAM) di OpenAI | 20,9 miliardi | 10,5 GB | 1 GB, meglio 8 o più | nuovo: ragionamento, matematica e codice, circa un quinto più veloce del file esatto qui sotto |
| [**gpt-oss 20B**](https://huggingface.co/zerodram/gpt-oss-20b-ZeroDRAM) di OpenAI | 20,9 miliardi | 11,5 GB | 1 GB, meglio 8 | lo stesso, quasi identico all'originale |
| [**Qwen3 30B**](https://huggingface.co/zerodram/Qwen3-30B-A3B-Instruct-2507-ZeroDRAM) | 30,5 miliardi | 10,7 GB | 1 GB, meglio da 4 a 8 | quasi tutto, in molte lingue. Veloce anche con poca memoria, e un download più piccolo: buono per cominciare |
| [**DeepSeek R1 8B**](https://huggingface.co/zerodram/DeepSeek-R1-0528-Qwen3-8B-ZeroDRAM) | 8,2 miliardi | 3,6 GB | 4 GB | ragiona prima di rispondere: matematica, logica |
| [**Nemotron Cascade 8B**](https://huggingface.co/zerodram/Nemotron-Cascade-8B-ZeroDRAM) di NVIDIA | 8,2 miliardi | 4,3 GB | 5 GB | come sopra, e sa anche rispondere subito |

Sono i modelli originali, compressi per questo programma. [Quanto sono vicini agli originali](#quanto-sono-vicini-alloriginale).

## Per cominciare

**Su un Mac:** scarica l'[app](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-mac.zip), decomprimila, spostala
nelle applicazioni e aprila. Scegli un modello, aspetta che finisca il download, scrivi.

L'app non ha un certificato a pagamento di Apple, quindi la prima volta macOS si rifiuta di aprirla. In quel caso vai in Impostazioni di
Sistema → Privacy e sicurezza e premi *Apri comunque*. Basta farlo una volta. Serve macOS 12 o successivo, su un chip Apple o un processore Intel
con AVX2.

**Nel terminale, su Mac o Linux:** con un compilatore C++20 (su un Mac: `xcode-select --install`)

```bash
git clone https://github.com/zerodram/zerodram && cd zerodram && ./build.sh
python/zerodram/zerodram get qwen4-35b
python/zerodram/zerodram serve --open
```

`get` da solo elenca i modelli. Un download interrotto riprende da dove si era fermato, e ogni file viene controllato. Per Linux c'è anche un
programma già pronto, nelle [versioni pubblicate](https://github.com/zerodram/zerodram/releases/latest).

**Hai già un file GGUF?** Il programma apre i file per llama.cpp così come sono: gpt-oss, Qwen3 con esperti e Qwen3 senza. Scegli *Apri un file GGUF…* nell'app, oppure scrivi
`zerodram chat MODELLO.gguf`. Niente viene convertito o copiato, e il limite di memoria vale anche per loro. [Quali file, quanto veloci e come funziona](docs/gguf.md).

**File.** Trascina sulla pagina PDF, scansioni, foto, ZIP e altri archivi, cartelle intere o file di Word, Excel, PowerPoint, LibreOffice, Pages e Keynote,
anche tanti insieme, e fai la domanda. Nessuno aspetta l'ultima pagina: il modello legge mentre scrivi, e di ciò che non ha ancora letto riceve i passi che
c'entrano con la domanda. La pagina mostra quali. Con un clic lo legge tutto. Lo legge una volta sola: ciò che ne ha capito resta sul disco, quindi una chat
su un documento lungo riprende in meno di un secondo, anche il giorno dopo.

**Immagini.** Qwen4 le vede: foto, grafici, disegni, schermate, scrittura a mano. Chiedi di una figura di un PDF, o di "pagina 5", e guarda la pagina stessa, non solo il suo testo. Per
un'immagine gli bastano da 0,7 a 3 secondi, mentre scrivi la domanda, e il limite di memoria resta quello di prima. Serve un altro piccolo file, 287 MB, che arriva insieme al modello. Gli altri
modelli leggono solo testo: per loro il computer riconosce le parole nell'immagine, con il riconoscimento del testo di macOS, o con Tesseract su Linux. [Altro sulle immagini](docs/server.md#pictures).

**Internet, se vuoi.** All'inizio niente lascia il tuo computer. Con il globo sotto il testo il modello può cercare: scrive che cosa cercare, la
pagina chiede a DuckDuckGo o a Wikipedia, apre i risultati migliori e dà al modello i passi che contano. La risposta indica le fonti. Il motore di
ricerca e quei siti vedono la ricerca e il tuo indirizzo, e nient'altro della chat.

**Un Mac fresco.** Su un portatile l'app tiene il chip tra 55 e 60 °C. Solo i primi dieci secondi di una risposta possono essere più caldi, fino a 75 °C. Legge i sensori e usa tanti processori veloci e lenti quanti ne permette quella
temperatura, senza pause. Un MacBook Air, che non ha ventole, scrive così con Qwen4 35B 39 token al secondo all'inizio e circa 28 nelle risposte
lunghe. A piena potenza erano 37 con Qwen4 e la versione 3.6.1, a 77 °C ([misure](docs/results.md#power-and-heat)). Nel pannello puoi scegliere anche *massima* o *fresco*, nel terminale con `--power`. Le risposte sono le stesse.

**Poco spazio sul disco.** Con `--disk MB`, o con la dimensione che scegli nella pagina, restano sul disco solo gli esperti di un modello grande che
usi di più. Gli altri arrivano dalla rete quando servono a una risposta, che quindi è la stessa. E DeepSeek V4 può occupare 104 GB
invece di 114: gli stessi pesi, impacchettati meglio dal tuo computer.

**Chat lunghe.** Una chat non si riempie mai. Con Qwen4 può avere 1.048.576 token, circa 1.900 pagine, nella stessa memoria: la parte
vecchia sta in un file sul disco, e per ogni parola il modello legge i pochi punti che gli servono. Quando una chat ha usato il 70% del suo spazio, il
modello scrive da solo un riassunto dei messaggi vecchi, mentre nessuno aspetta. Poi continua con il riassunto e gli ultimi messaggi, e ciò che
serve di quelli vecchi per una domanda torna parola per parola. Tu vedi ancora tutto, puoi leggere il riassunto e puoi annullare. L'anello sotto il
testo mostra quanto è piena la chat. Dietro c'è che cosa occupa lo spazio, e un pulsante per comprimere subito. [Quanto ricorda il
modello](docs/server.md#long-chats) (in inglese).

## Quanta memoria, quanto veloce

Qwen4 35B su un MacBook Air (M4, 16 GB, senza ventola), con la potenza automatica come nell'app:

| limite | memoria occupata | token al secondo | primo token dopo | letti dall’SSD per ogni token |
| --- | --- | --- | --- | --- |
| 8 GB | 8,0 GB | da 40 a 46, di solito 42 | da 0,5 a 1,0 s | 31 MB |
| 6 GB | 5,9 GB | 32 | 1,3 s | 59 MB |
| 4 GB | 4,0 GB | 18 | 1,6 s | 126 MB |
| 3 GB | 3,0 GB | 12 | 1,7 s | 192 MB |
| 2 GB | 2,1 GB | 5,5 | 1,7 s | 401 MB |
| 1 GB | 1,2 GB | 1,5 | 2,3 s | 1405 MB |

Un server che resta aperto risponde a otto domande, nella versione 3.8.1, e nella 3.0 a piena potenza con i due limiti più piccoli. La memoria è quella che il computer riottiene quando il programma finisce, con tutto
dentro: pesi, conversazioni, tokenizer, programma. Monitoraggio Attività mostra meno, perché macOS non conta per il programma gli esperti
in memoria: sono pagine del file. Se altri programmi hanno bisogno di memoria, ZeroDRAM restituisce una parte della sua e rallenta. Tra una risposta e l'altra lo fa al primo segnale, e quando lo chiudi o apri un altro modello la sua memoria
è subito libera ([misure](docs/results.md#other-programs)).
Mentre un altro programma leggeva file grandi a 2 GB al secondo, come può fare un backup, con 8 GB Qwen4 ha scritto 7 token al secondo, e Qwen3 30B
da 16 a 31.

**Indovina le sue prossime parole.** Accanto a Qwen4 c'è un piccolo file, 240 MB, con uno strato della rete originale che indovina il prossimo token da ciò che il modello
ha appena pensato, riaddestrato con le risposte del modello rimpicciolito: tre tentativi su quattro sono giusti. Il modello controlla ogni tentativo, due o più token in un solo passaggio, quindi le risposte restano le stesse. Nella versione 3.6.1 erano 36 token al secondo
invece di 29 con 8 GB, e 29 invece di 25 con 6 ([misure](docs/results.md#qwen4-35b)). Con 4 GB o meno decide l'SSD, e aiuta poco.

**I testi lunghi li legge il motore neurale** dei Mac con chip Apple, da macOS 15 in poi. Moltiplica cinque volte più in fretta del processore, e
un testo lungo richiede poco più di un terzo dell'energia. Tutto il testo attraversa uno strato dopo l'altro, quindi ogni peso arriva dal disco una
volta sola. Se il limite non basta, il testo passa in più parti. In secondi, con un limite di 8 GB e il chip a 50 °C o meno alla partenza:

| token | Qwen4 35B, automatico | piena potenza | solo processore | gpt-oss 20B, automatico | piena potenza | solo processore |
| --- | --- | --- | --- | --- | --- | --- |
| 4.096 | 6,5 | 6,5 | 25 | 4,7 | 4,6 | 13 |
| 16.384 | 23–33 | 20 | 113 | 34 | 25 | 99 |
| 26.600 | 45 | 32 | 159 | 67 | 53 | 194 |
| 65.536 | 144 | 83 | – | 422 | – | – |

I risultati non sono uguali bit per bit a quelli del processore. Entrambi arrotondano, in punti diversi, e il motore neurale è vicino ai numeri
esatti almeno quanto il processore ([misure](docs/results.md#long-texts)). `--no-neural` lo spegne.

**Una chat con Qwen4 può avere un milione di token**, circa 1.900 pagine, nella stessa memoria. Lì resta solo un indice della conversazione. Il resto sta in un
file cifrato, e per ogni parola il programma ne legge i pochi punti che gli servono. Sullo stesso MacBook Air 524.288 token sono stati letti in 19
minuti e un milione in 43, una volta sola. Dopo, una risposta comincia entro due secondi e arriva a 13-21 token al secondo
([misure](docs/results.md#long-texts), [come funziona](docs/architecture.md#9-a-million-tokens-the-old-part-in-a-file-page-by-page)).

**Più veloce con poca memoria:** con `--prefer 1`, o con il cursore nell'app, un token prende gli esperti che sono già in memoria, a meno che
un altro sia chiaramente migliore. Con 3 GB Qwen4 35B scrive così 19 token al secondo invece di 11, e con 4 GB 21 invece di 15. Le
risposte cambiano un po', quindi all'inizio è spento. [Quanto cambiano](docs/large.md#the-group-in-memory) (in inglese).

Qwen3 30B sullo stesso computer:

| limite | memoria occupata | token al secondo | primo token dopo | letti dall’SSD per ogni token |
| --- | --- | --- | --- | --- |
| 8 GB | da 7,3 a 8,0 GB | da 30 a 40 | da 0,2 a 0,4 s | da 10 a 19 MB |
| 4 GB | 4,0 GB | da 18 a 19 | 1,4 s | 104 MB |
| 2 GB | 2,0 GB | 6,9 | 1,8 s | 304 MB |
| 1 GB | 1,0 GB | 2,9 | 1,9 s | 694 MB |

gpt-oss 20B sullo stesso computer, con la versione 3.8.1 per 8 GB e la 3.3 per meno. I suoi esperti sono grandi, quindi è veloce con 8 GB e lento con meno:

| limite | memoria occupata | token al secondo | primo token dopo | letti dall’SSD per ogni token |
| --- | --- | --- | --- | --- |
| 8 GB | 7,9 GB | da 19 a 44, di solito 34 | da 0,5 a 1,6 s | 48 MB |
| 6 GB | 5,9 GB | da 8 a 23 | da 1,1 a 1,8 s | 134 MB |
| 4 GB | 4,0 GB | da 4 a 9 | da 1,5 a 2,1 s | 458 MB |

gpt-oss 20B fast ha meno bit per gli esperti che servono di rado. Con 8 GB scrive da 26 a 52 token al secondo, di solito 45, con 6 GB da 10 a 38, e con 4 GB da 5 a 13. Senza un limite, come nell'app, ne scrive 49, e il file esatto 40.
Mentre un browser con dodici schede usa la stessa memoria sono 26, e con Qwen4 33 ([misure](docs/results.md#beside-a-busy-program)).

DeepSeek V4 Flash ha sempre bisogno di 3,3 GB, e legge 10 MB per ogni esperto che non è in memoria. Su una macchina virtuale con un Intel
Xeon un token ha richiesto 0,75 secondi con un limite di 24 GB, e 0,23 con tutto il file in memoria. Su un'altra con un disco lento, 250 MB
al secondo, 3,6 secondi con un limite di 8 GB e 4,2 con 4 GB. Sul MacBook Air richiede da 0,7 a 0,8 secondi con 8 GB.

I modelli da 8 miliardi non hanno esperti: ogni token ha bisogno di tutti i pesi. Quindi sono veloci solo con un limite grande quanto il loro
file, altrimenti circa quanto il disco impiega a leggere il resto.

**Modelli piccoli.** [SmolLM2-135M](https://huggingface.co/zerodram/SmolLM2-ZeroDRAM) chatta con un picco di 6,6 MB per l'intero processo, a 54 token al secondo, oppure a 770 senza limite.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/memory-dark.svg">
  <img src="docs/memory-light.svg" width="760" alt="Picco di memoria con un testo di 1.024 token: ZeroDRAM da 9 a 42 MB, llama.cpp da 135 a 284 MB">
</picture>

Tutte le misure, anche su schede grafiche e processori x86-64, e come ripeterle: [docs/results.md](docs/results.md) (in inglese).

## Quanto sono vicini all'originale

La *divergenza* dice quanto le probabilità previste sono lontane da quelle dell'originale, su vari tipi di testo che nessun compressore ha
visto (0: uguali). *Esame* è la quota di risposte giuste a domande di MMLU.

| | file | divergenza | esame | esame dell'originale |
| --- | --- | --- | --- | --- |
| **Qwen4 35B** | 17,8 GB invece di 114 | 0,213 | 76,9% | 77,7% |
| **DeepSeek V4 Flash** | 114 GB invece di 167 | 0,064 | 83,1% | 84,9% |
| **Qwen3 30B** | 10,7 GB invece di 61 | 0,054 | 77,9% | 78,8% |
| **DeepSeek R1 8B** | 3,6 GB invece di 16 | 0,096 | 69,2% | 68,9% |
| **Nemotron Cascade 8B** | 4,3 GB invece di 16 | 0,169 | 69,7% | 70,8% |

**gpt-oss 20B** (11,5 GB invece di 13,8) conserva i suoi esperti come sono, bit per bit. Nelle risposte di 16 conversazioni la divergenza è 0,007, e la parola
più probabile è la stessa 97 volte su 100. È una prova diversa da quella qui sopra, e senza esame ([risultati](docs/results.md#gpt-oss-20b)).

**gpt-oss 20B fast** (10,5 GB) conserva 681 dei 768 esperti; gli 87 che servono di rado hanno 1,6 bit per peso. Abbiamo fatto scrivere ai due file 120 piccoli programmi in Python, JavaScript e SQL e li abbiamo eseguiti tutti: 118 di quello veloce erano giusti,
e 120 dell'altro. Di 40 calcoli ne hanno fatti giusti 38 e 36 ([risultati](docs/results.md#a-lighter-file)).

Il confronto con i file più usati di Qwen3 30B per llama.cpp, sugli stessi testi:

| file | dimensione | divergenza | esame |
| --- | --- | --- | --- |
| Q4_K_M | 18,6 GB | 0,014 | 78,5% |
| UD-Q3_K_XL | 13,8 GB | 0,035 | 78,5% |
| **ZeroDRAM** | **10,7 GB** | **0,054** | **77,9%** |
| UD-IQ2_M | 10,8 GB | 0,072 | 76,3% |
| UD-Q2_K_XL | 11,8 GB | 0,073 | 76,7% |

ZeroDRAM apre anche i primi due ([file GGUF](docs/gguf.md)).

## Perché ha bisogno di così poco

* **I pesi compressi vengono moltiplicati così come sono.** Un blocco di pesi viene decodificato nei registri e usato subito. Non esiste mai
  una copia decompressa, nemmeno di un solo strato.
* **I pesi possono restare sul disco.** Per ogni token un modello grande interroga pochi dei suoi molti esperti. Vengono letti quando
  servono, i prossimi vengono previsti, e la memoria va a quelli più usati.
* **Pesi che occupano da uno a quattro bit**, scelti blocco per blocco in base a quanto un errore in quel punto cambia le risposte, da un
  compressore fatto apposta per questo motore.
* **Le conversazioni sono piccole e possono anche uscire dalla memoria**: da 2 a 8 bit per numero, oppure senza nessuna perdita. Ciò che non
  entra nel limite va in un file temporaneo senza nome, cifrato con una chiave che esiste solo in memoria.
* **Un passaggio, più token.** Il programma indovina i prossimi token, dal testo stesso, da una tabella nel file dei pesi o con un modello più
  piccolo, e li controlla tutti in un passaggio. Un tentativo sbagliato costa un po' di tempo e non cambia mai una risposta.

[docs/architecture.md](docs/architecture.md) spiega il motore, [docs/large.md](docs/large.md) che cosa cambia per i modelli grandi e
[docs/compression.md](docs/compression.md) il compressore. Per comprimere un tuo modello: [large/README.md](large/README.md). Sono in inglese.

## Il programma

```
zerodram chat  MODEL [options]          talk in the terminal
zerodram run   MODEL [options] [TEXT]   answer once: TEXT, or what comes from standard input
zerodram serve [MODEL] [options]        chat in the browser, and an OpenAI-style server, for this computer only.
                                        The page can download models and open those of the folder. MODEL: may be a
                                        folder. Without it: the one for downloads
zerodram get   [NAME [FOLDER]]          downloads a model, or goes on with it. Without NAME: the list of models.
                                        A large one can be used before all of it is there
zerodram light MODEL COPY --size MB [--for KINDS]
                                        a lighter copy of a model with experts: those that some kinds of texts hardly
                                        need get coarser weights
zerodram bench MODEL [options]          speed and memory
zerodram info  MODEL                    what the file holds
zerodram version

MODEL             a weight file, or the name of a model that was downloaded with get. GGUF files can be opened as they
                  are, without a copy: gpt-oss, Qwen3 and Qwen3 with experts. Of several files the first one

--memory MB       limit for the whole program, with the same results: weights that do not fit are read from
                  the file again and again, conversations stay in a temporary file, encrypted with a key
                  that exists only in memory. Models with experts use it only when the limit has no more room.
                  Without a limit the system keeps the weight file in its cache, or half of the memory of the
                  computer is used if the file is larger than that. On a Mac a bit more then, while it is free
--ram-only        with --memory: conversations stay in memory, on top of the limit
--gpu             large models: an NVIDIA GPU computes, with the same results. --gpu=1: the second one. With Qwen4 and
                  DeepSeek V4 it has the experts that are used most, and the processor computes the others
--gpu-memory MB   limit for what is on the GPU
--skip X          models with experts: those whose share in a result is less than X, up to 0.12, are left out.
                  Fewer weights are read, so answers are faster with little memory, but not as good. The file
                  names a share as well, and the larger one counts
--prefer X        models with experts and --memory: a token takes the group of experts that is in memory, and others
                  only if they are better by X, from 0 to 3. With 1 answers are 1.4 to 1.7 times as fast if there
                  is little memory, and change a bit, not always in the same way. All other options except --skip
                  and --local leave them as they are
--local           models of which only a part was downloaded, see --disk: nothing comes from the network. The experts that
                  are missing are not asked, the best ones of the others take their place. The answers are not those
                  of the whole model
--draft MODEL     a smaller model with the same tokens writes ahead, and MODEL checks many tokens in one pass:
                  the same answers with fewer reads of its weights. For chat, run and serve
--disk MB         get, for models with experts: at most so much of the file stays on the disk. The experts that are
                  used least are missing, and come from the network when they are needed. This happens without
                  this option, too, if the disk has not enough room for all of a file but for three quarters of it
--light MB        get, for models with experts: this computer makes a lighter copy with about so many MB while the file
                  comes from the network, and keeps nothing else. It is a whole model that needs no network. Its answers
                  are not the same as those of the file: how close they are depends on the size and on --for
--for KINDS       with --light and for light: what the copy is for, for example it,en,code. The other kinds of texts lose
                  more. it Italian, en English, eu other languages of western Europe, ru Slavic ones, zh Chinese,
                  Japanese and Korean, ar other ones, code, math
--power X         on a Mac with an Apple chip: full (as without this option), auto (full in the first seconds of an answer,
                  then as much as keeps the chip at 58 degrees Celsius) or cool (52 degrees all the time). There are
                  no pauses, and the answers are the same
--no-scout        a file MODEL.scout beside MODEL.zdram guesses the next tokens, and MODEL checks them: the same answers in
                  less time. This leaves it out
--no-sieve        a file MODEL.sieve beside MODEL.zdram finds the likely words quickly. This leaves it out
--no-eyes         a file MODEL.eyes beside MODEL.zdram lets it see pictures. This leaves it out
--image FILE      run and chat: a picture that the question is about, for models with this file. It can come more than once. On a Mac all
                  usual formats, on other computers those that ImageMagick knows, and PPM
--no-neural       on a Mac with an Apple chip: the processor alone reads long texts. That takes several times as long, but the
                  answers have the same bits as on every other computer
--threads N       threads that work on a pass (4 to 10, by the cores and the memory)
--context N       longest conversation in tokens (what the model allows)
--system TEXT     instruction for the model
--think           models that leave the choice: the answer begins with thoughts
--brief           with shorter thoughts, for all models that think
--thoughts N      after so many tokens of thoughts the answer begins (0: no limit)
--no-emoji        only the emojis that you write yourself
--temperature X   0: always the best token (0.2)      --top-p X (0.9)   --top-k N (40)
--seed N          same seed, same answer              --max-tokens N    --stop TEXT
--raw             run: continue the text instead of answering
--port N (8080)   --host ADDRESS (127.0.0.1)          --sessions N (8)  --cache MB (1024)
                  serve: conversations at once, memory for all of them. ZERODRAM_KEY: key that clients must send
--readings MB     serve: long texts that have been read stay on the disk, up to so many MB in all, so nobody waits for the same
                  one again (0, with --tied 12000)
--open            serve: opens the page in the browser
--tied            serve: ends when its standard input ends, for programs that start it
--json            run, bench, info: for programs
```

**La pagina.** `zerodram serve` la mostra su `http://localhost:8080`. È la stessa dell'app: chat che si ramificano, fino a quattro risposte
insieme, messaggi in coda, ragionamenti, codice, tabelle, formule, file, l'anteprima delle pagine e delle immagini scritte da un modello, e un
pannello che mostra il motore al lavoro. Il limite di memoria e il modello si possono cambiare mentre lavora. Funziona senza rete, e le conversazioni restano nel tuo browser. I dettagli sono in
[docs/server.md](docs/server.md) (in inglese).

**Per i programmi** risponde a `/v1/chat/completions`, `/v1/completions` e `/v1/models` come l'API di OpenAI, anche in streaming. Ascolta solo
su questo computer, a meno che tu non indichi `--host` e una chiave in `ZERODRAM_KEY`.

```bash
curl http://localhost:8080/v1/chat/completions -H 'Content-Type: application/json' \
  -d '{"messages": [{"role": "user", "content": "Perché il cielo è blu?"}]}'
```

**Per Python:** dopo `./build.sh` basta `PYTHONPATH=python`, oppure `pip install .`

```python
import zerodram as zd

with zd.Model('compact-135m-fast.zdram', memory=20e6, flags=zd.DISK) as model, model.session(1024) as chat:
    state = chat.append(model.chat([dict(role='user', content='Name three rivers.')]))
    for _ in range(60):
        token = model.select(state)[0][0, 0]
        text = model.decode([token])
        if not text:  # un token speciale chiude la risposta
            break
        print(text, end='', flush=True)
        state = chat.append([token])
```

L'interfaccia C è [include/zerodram.h](include/zerodram.h).

## Consuma l'SSD?

No. Un SSD si consuma scrivendo, e i pesi vengono soltanto letti. Con un limite di 4 GB Qwen4 35B ha dato dieci risposte, due delle quali su un documento di 5.600 parole: il programma ha letto 310 GB e ne ha scritti 0,26, quasi tutti per
ciò che aveva capito del documento. Ecco che cosa scrive il programma:

* ciò che ha capito di un documento lungo, così nessuno aspetta due volte lo stesso documento: al massimo 12 GB nell'app. Un pulsante nel pannello lo svuota, e le chat temporanee non lasciano niente;
* con un limite di memoria, la parte di una chat lunga che non ci sta, in un file cifrato che sparisce quando il programma finisce;
* pochi file piccoli su un modello, per esempio quali esperti vengono usati spesso.

Anche macOS scrive, quando la memoria finisce e deve spostare altri programmi sul disco. Il limite serve proprio a evitarlo.

## Limiti

* **Non tutti i modelli.** Apre i propri file e [alcuni file GGUF](docs/gguf.md). I modelli con altri tipi di strati richiedono lavoro.
* **Un modello compresso non è l'originale**, e nessun modello ha sempre ragione.
* **Con poca memoria è l'SSD a decidere la velocità**, e lavora di continuo: con un limite di 2 GB Qwen4 35B legge circa 400 MB
  per ogni token. Un disco esterno o vecchio è molto più lento.
* **I file lunghi richiedono tempo** la prima volta. Sul MacBook Air Qwen4 35B legge 100 pagine in circa due minuti, e il solo processore, come su
  Linux o su un Mac con processore Intel, impiega da tre a quattro volte tanto. La pagina comincia mentre scrivi. Una conversazione può avere
  1.048.576 token con Qwen4, 131.072 con gpt-oss e 32.768 con Qwen3. Con un limite di 3 GB sono 483.296 con Qwen4, con 2 GB 28.640. La pagina comprime la chat prima.
* **Misurato** su un MacBook Air e su macchine virtuali con Linux. Il Mac ha 16 GB. Lì il limite tiene il programma entro 4 GB o meno, ma
  un computer che ha solo 8 GB non era disponibile. La parte per GPU funziona solo sulle GPU NVIDIA, non su quella di un Mac. Non c'è una
  versione per Windows. In WSL 2 il programma per Linux dovrebbe funzionare, ma non è stato provato.

## Test

```bash
./build.sh && cd tests && PYTHONPATH=../python python3 -m unittest
```

Non hanno bisogno di nessun modello: ne creano di piccoli e casuali, confrontano bit per bit tutti i kernel, i numeri di thread, i limiti e le forme
dei file, confrontano i risultati con una versione in NumPy della stessa aritmetica, danneggiano file, interrompono chiamate e download, riempiono
il disco, e usano il programma, il server e l'app come farebbe una persona. I test pubblici girano su macOS e su Linux, su arm64 e x86-64.
[docs/results.md](docs/results.md) elenca le altre verifiche con i modelli veri.

## Licenza

Apache-2.0, vedi [LICENSE](LICENSE) e [NOTICE](NOTICE). I modelli mantengono la loro licenza: Apache-2.0 per Qwen3, Qwen4 e
SmolLM2, MIT per DeepSeek, la NVIDIA Open Model License per Nemotron.
