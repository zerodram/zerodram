# ZeroDRAM

**Chat with AI models that are larger than your memory.** On your own Mac, PC or Linux computer, without a graphics card, and without the internet after the download. *([Italiano](README.it.md))*

![Qwen4 35B writes an answer in the app, while the panel shows that everything together takes 4 GB of memory](docs/demo.webp)

*Qwen4 35B has 35 billion weights. Here it runs on a MacBook Air with a limit of 4 GB for the whole program. The recording has the real speed.*

| | |
| --- | --- |
| **Mac** | **[Download the app](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-mac.zip)** for macOS 12 or newer, with an Apple chip or an Intel processor |
| **Windows** | **[Download the program](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-windows.zip)** for Windows 10 or 11. New in version 4 |
| **Linux** | Download the program for **[x86-64](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-linux-x86_64.tar.gz)** or **[arm64](https://github.com/zerodram/zerodram/releases/latest/download/ZeroDRAM-linux-aarch64.tar.gz)** |

* **Large models, little memory.** On a MacBook Air, which has no fan, Qwen4 35B writes 56 tokens per second if it may take 11 GB, 42 with a limit of 8 GB, 17 with 4 GB and 5.5 with 2 GB.
* **You set the limit, and the answers stay the same**, bit for bit. With less memory they only take longer.
* **Your GGUF files open as they are**, if they are of gpt-oss or Qwen3, and the limit holds for them, too. Nothing is converted.
* **A whole chat, not only an engine.** It reads PDFs, photos and folders with hundreds of files, writes Word, Excel and PowerPoint files, and calculates with small programs, in JavaScript or Python, instead of guessing. A chat can have a million tokens. Other programs use it like the API of OpenAI.
* **Small and private.** A few megabytes of C++ without dependencies, no account, and nothing leaves your computer unless you ask for it.

## Compared with other programs

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="docs/compare-dark.svg">
  <img src="docs/compare-light.svg" width="760" alt="Bars: on a MacBook Air with 16 GB ZeroDRAM writes 54 tokens per second with gpt-oss 20B and takes 9.5 GB, llama.cpp 34 with 12.1 GB, MLX 33 with 12.4 GB, Ollama 34 with 12.1 GB. Qwen4 35B: ZeroDRAM 56 with 10.9 GB, llama.cpp 22 with 12.7 GB">
</picture>

The same questions on the same computer, one program after the other, each from a cool start. *Memory taken* is by how much the free memory of the computer fell. llama.cpp, MLX and Ollama calculate on the graphics unit here, ZeroDRAM on the processor.

* **Our own files** write 54 tokens per second with gpt-oss 20B and 56 with Qwen4 35B. llama.cpp comes to 34 and 22, and needs 2 to 3 GB more.
* **The same GGUF file, larger than the memory:** Qwen3 30B with 18.6 GB on this computer with 16. ZeroDRAM writes 26 tokens per second. llama.cpp comes to 13 with the best of five settings, and with its usual ones macOS had to swap so much that we stopped it.
* **The same GGUF file** of gpt-oss, which fits, is equally fast in both programs, in short answers. ZeroDRAM takes 2 GB less, and its first answer begins 6 seconds after the start instead of 20.
* **A long text** of 6,200 tokens is read in 8 to 9 seconds from our own files. llama.cpp needs 21 seconds with gpt-oss and 37 with Qwen4.
* **With a small limit** of 4 GB Qwen4 35B still writes 17 tokens per second. Since December 28 llama.cpp can leave experts on the SSD, too: 12 tokens per second with 7.6 GB.
* **Where the others are better:** they know many more models. And in an answer of 1,500 tokens from the GGUF file llama.cpp writes 33 tokens per second on this computer and ZeroDRAM 16, because it keeps the chip below 60 °C. With our own files it is 32 against 33 with gpt-oss, and 35 against 24 with Qwen4.

[All numbers, versions and commands](docs/results.md#compared-with-other-programs), and [the same on Windows, on Linux and on a computer with 8 GB](docs/results.md#windows-and-linux). `bench/rivals.py` repeats it on yours.

## Start

**Mac.** Unzip the app, move it to the applications and open it. The first time macOS refuses, because the app has [no paid certificate](#questions): go to System Settings → Privacy & Security and click *Open Anyway*.

**Windows.** Unzip the folder and open `ZeroDRAM.exe`. The chat has a window of its own, and closing it ends the program. The first time Windows warns you, because [it does not know the program yet](#questions): click *More info* → *Run anyway*.

**Linux.** `tar xzf ZeroDRAM-linux-*.tar.gz && ZeroDRAM/zerodram serve --open`

**With one line in the terminal**, on a Mac or on Linux:

```bash
curl -fsSL https://raw.githubusercontent.com/zerodram/zerodram/main/install.sh | sh
```

On Windows, in PowerShell:

```powershell
irm https://raw.githubusercontent.com/zerodram/zerodram/main/install.ps1 | iex
```

This loads the newest version, checks it and puts it into its place (what it does: [install.sh](install.sh), [install.ps1](install.ps1)). Your computer does not warn you then, as only browsers mark their files as downloaded.

**A newer version** shows itself beside the chats: one click loads it, checks it and starts ZeroDRAM again, and your chats stay where they are. In the terminal `zerodram update` does it. Versions before 4.0.3 do not have this yet: load the files once more, or use the line above.

Choose a model, wait for the download, write. You can begin before a large file is complete. If your computer has 8 GB of memory, Qwen3 30B is a good first model, with 16 GB Qwen4 35B or gpt-oss 20B fast.

**You have a GGUF file already?** *Open a GGUF file* on the page with the models, or `zerodram chat MODEL.gguf`. [Which files work, and how to use those of Ollama](docs/gguf.md#which-files).

**In the terminal** (on a Mac first `alias zerodram=/Applications/ZeroDRAM.app/Contents/Helpers/zerodram`):

```bash
zerodram get qwen4-35b                     # downloads a model. Without a name: the list
zerodram chat qwen4-35b --memory 4000      # a chat with a limit of 4 GB
zerodram serve qwen4-35b                   # the page, and an API like that of OpenAI, at http://localhost:8080
```

[All options, and how to use it from Python](docs/terminal.md).

**From the source,** with a C++20 compiler (on a Mac: `xcode-select --install`, on Windows [MSYS2](docs/terminal.md#from-the-source)):

```bash
git clone https://github.com/zerodram/zerodram && cd zerodram && ./build.sh && python/zerodram/zerodram serve --open
```

## What you can do with it

![The app: Qwen4 35B has made a chart and an Excel file from 300 invoices. On the right, a map shows which of its experts are in memory](docs/app.jpg)

* **Ask about your files.** Drop PDFs, scans, photos, ZIP files or whole folders on the page. The model reads while you write the question. A PDF with 2,000 pages is ready after 5 seconds, and what the model has understood of a file stays on the disk, so it reads it only once.
* **Get exact numbers.** "What is the total of these 300 invoices?" The model writes a small program that goes through all of them, runs it in a closed frame, and answers with what it prints. In our test the total was right to the cent.
* **Solve hard problems.** Puzzles, chance, chemistry, sums with many steps. The model writes a program that tries every possibility, and then shows that each condition holds. A program that prints nothing or an answer that goes round in circles is noticed and put right ([40 problems](docs/results.md#hard-problems)).
* **Get documents.** A Word file, an Excel table, a presentation, a PDF, a chart. "Could you make me an invoice?" is enough for a sheet that you can save as a PDF or for Word, with the tax of your country. Every other answer can be saved, too. What only you know, such as a date or a price, stays a gap that you fill in right there. For a book or twenty pages the model first makes a plan, and then several chapters grow at the same time.
* **Have it write in your language.** Letters, e-mails, essays, speeches, stories. The answer begins right after Enter, because the model reads while you type. When a text in Italian is ready, the dictionary of your system finds words that do not exist, and the model says what was meant.
* **Play what you ask for.** "Create Tetris", "a game in which a hen crosses the road", "a timer for the kitchen", "a quiz in Python". It runs right in the chat, and the app tries it before you have it: what does not work goes back to the model.
* **Program in ZeroDRAM Code.** A place only for code, below *New chat*. The engine keeps the experts in memory that code uses, and the answers stay the same. The model tries its programs before it hands them over.
* **Show it pictures.** Qwen4 sees photos, charts, drawings, handwriting and the figures in a PDF.
* **Let it look something up.** Only if you switch on the globe below the text, and the answer names its sources.
* **Write without an end.** A long chat is compressed by itself, and what a question needs of the old part comes back word for word.
* **Keep the computer cool.** On a Mac the app holds the chip at 55 to 60 °C, without pauses.

[Everything about the app and the page](docs/server.md).

## The models

| model | weights | file | needs | good for |
| --- | --- | --- | --- | --- |
| [**Qwen4 35B**](https://huggingface.co/zerodram/Qwen4-35B-A3B-ZeroDRAM) | 35 billion | 17.8 GB | 1 GB, better 6 to 8 | sees pictures, thinks first or answers at once, and long texts hardly slow it down |
| [**Swift Qwen4 35B**](https://huggingface.co/zerodram/Swift-Qwen4-35B-A3B-ZeroDRAM) by UkisAI | 35 billion | 51 MB more, beside Qwen4 | as Qwen4 35B | the same model, trained further to need fewer words for its thoughts |
| [**gpt-oss 20B fast**](https://huggingface.co/zerodram/gpt-oss-20b-ZeroDRAM) by OpenAI | 20.9 billion | 10.5 GB | 1 GB, better 8 or more | reasoning, mathematics and code, about a fifth quicker than the exact file below |
| [**gpt-oss 20B**](https://huggingface.co/zerodram/gpt-oss-20b-ZeroDRAM) by OpenAI | 20.9 billion | 11.5 GB | 1 GB, better 8 | the same, hardly different from the original |
| [**Qwen3 30B**](https://huggingface.co/zerodram/Qwen3-30B-A3B-Instruct-2507-ZeroDRAM) | 30.5 billion | 10.7 GB | 1 GB, better 4 to 8 | almost everything, in many languages, and quick with little memory |
| [**MiniCPM5 15B**](https://huggingface.co/zerodram/MiniCPM5-15B-A2.5B-ZeroDRAM) by OpenBMB | 15 billion | 7.2 GB | 1 GB, better 4 to 8 | a small file for a computer with 8 GB, good at code, best in English and Chinese |
| [**Muse Glimmer 1.5 30B**](https://huggingface.co/zerodram/Muse-Glimmer-1.5-30B-ZeroDRAM) by Meta | 27.9 billion | 8.7 GB | 11 GB that other programs leave free | the newest one. Every word needs all of its weights, so it wants a computer with 24 GB, or one with 16 and little else open. With less it writes less than a word per second |
| [**DeepSeek V4 Flash**](https://huggingface.co/zerodram/DeepSeek-V4-Flash-0731-ZeroDRAM) | 284 billion | 114 GB, or 104 | 4 GB, better 64 or more | the hardest questions, with patience or a lot of memory |
| [**DeepSeek R1 8B**](https://huggingface.co/zerodram/DeepSeek-R1-0528-Qwen3-8B-ZeroDRAM) | 8.2 billion | 3.6 GB | 4 GB | thinks before it answers: mathematics, logic |
| [**Nemotron Cascade 8B**](https://huggingface.co/zerodram/Nemotron-Cascade-8B-ZeroDRAM) by NVIDIA | 8.2 billion | 4.3 GB | 5 GB | the same, and can also answer at once |

They are the original models, compressed for this program ([how close they are](docs/results.md#how-close-to-the-originals)). *Needs* is the memory for the program with the model, not for the whole computer.

## How much memory, how fast

Tokens per second on a MacBook Air (M4, 16 GB, no fan), in the middle of six to eight answers. *Free* is what the program takes by itself while nobody else needs it, 9 to 11 GB:

| limit for the whole program | free | 8 GB | 6 GB | 4 GB | 2 GB | 1 GB |
| --- | --- | --- | --- | --- | --- | --- |
| **Qwen4 35B** | 56 | 42 | 32 | 17 | 5.5 | 1.5 |
| **gpt-oss 20B fast** | 54 | 45 | 20 | 7 | | |
| **gpt-oss 20B** | 48 | 35 | 14 | 6 | | |
| **Qwen3 30B** | | 30 to 40 | | 18 | 7 | 3 |
| **MiniCPM5 15B** | 66 | | | 24 | 8 | 3.5 |
| **Muse Glimmer 1.5 30B** | 7, with 11 GB free | | | | | |
| **DeepSeek V4 Flash** | | 1.3 | | | | |

The first word comes after 0.2 to 2 seconds. Long answers are slower on this computer, because the app keeps the chip below 60 °C: over 1,500 tokens Qwen4 writes 35 tokens per second and gpt-oss 20B fast 32. A document of 50 pages is read in less than a minute, by the neural engine of the Mac.
Processors without a matrix unit, as in most PCs and in Macs before the M4, are slower. [All measurements, and how to repeat them](docs/results.md).

## How does it work?

Models like these have experts, small networks of which every word asks only a few: 3 of the 35 billion weights of Qwen4. A program that treats the file as one block has to keep it in memory as a whole. ZeroDRAM knows the experts.

* **The memory goes to the experts that you use.** The others wait on the SSD, are read when a word needs them, and most of them are foreseen, so they are there in time.
* **Weights are multiplied while they are packed.** Those of our files take one to four bits. They are decoded in the registers of the processor, and there is never an unpacked copy in memory.
* **It guesses its next words** and checks several of them in one pass. A wrong guess costs a little time, and never changes the answer.
* **Conversations are small.** Their numbers take 2 to 8 bits, and what has no room in the limit goes into an encrypted temporary file.

More: [the engine](docs/architecture.md), [large models](docs/large.md), [the compressor](docs/compression.md), and [how to compress a model of your own](large/README.md).

## Questions

**Does this wear out the SSD?** No. An SSD wears out by writing, and weights are only read. With a limit of 4 GB Qwen4 35B gave ten answers, two of them about a document of 5,600 words: the program read 310 GB for that and wrote 0.26 GB. Nearly all of it was
what it had understood of the document, so that nobody waits for the same document twice. In the app that takes 12 GB at most, and a button empties it. macOS writes much more when it runs out of memory and moves other programs to the disk. The limit is there to avoid just that.

**Are the answers worse than those of the original?** A little, as with every compressed model. In an exam with questions of MMLU Qwen4 35B had 76.9% right in our file and 77.7% in the original with 114 GB, Qwen3 30B 77.9% and 78.8%. gpt-oss 20B keeps its experts bit by bit.
[Compared with other files of the same size](docs/results.md#how-close-to-the-originals).

**Why does my computer warn me about the program?** macOS does it because we do not pay Apple for a certificate. Windows does it with every new program without a signature, until [many people have downloaded it](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation). If *Smart App Control* is on, Windows 11 does not open such a program at all. You can check where a file comes from in another way: GitHub's computers make the files for download from the public source, and certify that.
`gh attestation verify ZeroDRAM-mac.zip --repo zerodram/zerodram` shows it. Every package for Windows has been checked with Microsoft Defender before it is published. Or build the program yourself, which takes a minute.

**What does it send?** Nothing of yours, except what you ask for: the download of a model, and, if you switch on the globe below the text, the search on the internet. The search engine and the pages that it opens then see what every browser shows them. Once a day the page asks GitHub for the number of the newest version of ZeroDRAM. A click on the version number at the bottom of the list of chats leads to the switch that ends this. Chats stay on your computer.

**How do I remove it?** Delete the program and its folders. [Here is where they are](docs/server.md#where-everything-is). Models take most of the room; the page shows how much each of them has, and deletes them, too.

**My computer has only 8 GB.** Then the program takes about 4 GB by itself, and you can give it more or less. On a virtual Mac with 7.5 GB and three cores of an M1 Qwen4 35B writes 5.9 tokens per second, and with llama.cpp 1.0. On Linux with 8 GB it is 13, and 4.8 ([measured by GitHub](docs/results.md#windows-and-linux)).

**Why not simply use the graphics unit of the Mac?** It needs all of the weights in memory. If a model fits there and leaves enough room for you, MLX and llama.cpp are good choices. This program is for models that do not fit, or that should leave room for your other programs.

## Limits

* **Not every model.** It opens its own files and [GGUF files of gpt-oss and Qwen3](docs/gguf.md). Models with other kinds of layers need work.
* **With little memory the SSD decides the speed**, and it stays busy: with 2 GB Qwen4 35B reads about 400 MB for every token. An external or old disk is much slower.
* **Long files take time** the first time: 100 pages take about two minutes on the MacBook Air, and three to four times as long without a neural engine, as on Windows, Linux or a Mac with an Intel processor. The page begins with it while you write.
* **"Bit for bit" is about the processor.** The neural engine of a Mac, which reads long texts, rounds at other places. So an answer about a long file can have other words with another limit. `--no-neural` leaves it out.
* **Windows is new.** Windows recognises the text of a PDF like that of a scan, so in small print a letter can be wrong now and then. On GitHub's virtual computers, with four threads and 16 GB, gpt-oss 20B fast writes 23 tokens per second and Qwen4 35B 9.9.
* **Graphics cards** help only if they are from NVIDIA, on Linux, and [with some of the models](docs/large.md#on-a-gpu).

## Tests, licence

The tests make small random models, compare all kernels, thread counts, limits and kinds of storage bit for bit, compare the results with a slow version of the same arithmetic, damage files, interrupt downloads, fill the disk, and use the program, the server and the app like a user.
They run on macOS, Linux and Windows for every change. `./build.sh && cd tests && PYTHONPATH=../python python3 -m unittest`

The program is under the Apache licence 2.0, see [LICENSE](LICENSE) and [NOTICE](NOTICE). The models keep their own: Apache 2.0 for Qwen, gpt-oss, Muse Glimmer, MiniCPM5 and SmolLM2, MIT for DeepSeek, the NVIDIA Open Model License for Nemotron. Meta asks everybody to keep to the [usage policy](https://huggingface.co/meta-models/Muse-Glimmer-1.5-30B/blob/main/USAGE_POLICY.md) of Muse Glimmer.
[What is new in every version](CHANGELOG.md).
