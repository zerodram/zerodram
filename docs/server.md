# The app, the chat page and the server

They are one thing: `zerodram serve` starts a server for this computer only, its page is the chat, and ZeroDRAM.app for the Mac is a
window with that page and the program inside. `ZeroDRAM.exe` for Windows is the same: the page has a window of its own, and whoever closes it ends the program.
Microsoft Edge draws that window, or Chrome, with a folder only for it, `%LOCALAPPDATA%\ZeroDRAM\window`. So the chats stay when somebody cleans the browser, and
extensions do not see them. Links to other sites open in the browser that you have chosen. Without Edge and Chrome the page opens there, too, and a small window ends the program.

```bash
zerodram serve --open                                    # the folder of the downloads
zerodram serve models --open                             # another folder
zerodram serve qwen4-35b.zdram --memory 4000 --open      # one model at once
```

The page is one file inside of the program. It loads nothing from anywhere, needs no account, and works without a network. Its language is
English, or Italian if the browser prefers that.

## Models

The page *Models* lists those that can be downloaded, with the memory they need, compared with that of this computer, and their licence.
They come from Hugging Face, each as one file. A download can be stopped and goes on later from where it was, also after a restart. At the end
the checksum (SHA-256) of the whole file has to be the one in the program. If it is not, the damaged experts come once more; if this does not
help, the file is deleted. `zerodram get` does the same in a terminal, and both use the same folder:

* on a Mac `~/Library/Application Support/ZeroDRAM/models`,
* on Windows `%LOCALAPPDATA%\ZeroDRAM\models`,
* on Linux `~/.local/share/zerodram/models`, or below `$XDG_DATA_HOME`,
* another one with `ZERODRAM_FOLDER`.

Weight files that you put there yourself appear as well. Deleting a model on the page deletes its file.

**A GGUF file that you already have** can stay where it is: *Open a GGUF file…* on the page, or the menu and the window of the app, puts a link to it into the folder (`POST /library` with `{"add": "/path/to/MODEL.gguf"}`).
Deleting it on the page deletes only the link. [Which files work](gguf.md#which-files).

Qwen4 comes with a second, small file, `qwen4-35b.scout` with 240 MB, which guesses the next words and makes answers faster
([how](scout.md)). It is loaded together with the model and deleted with it. For a model that is there without it, the page
offers it, and so does `zerodram get qwen4-35b`. Any other model works in the same way if a file with its name and the ending `.scout` lies beside it.

A third file, `qwen4-35b.sieve` with 98 MB or `gpt-oss-20b.sieve` and `gpt-oss-20b-fast.sieve` with 80, finds the likely next words without a look at all of them
([how](selection.md#likely-words-without-the-whole-table)), and a fourth one, `qwen4-35b.eyes` with 287 MB, lets Qwen4 [see pictures](#pictures). They come and go in the same way.

**Swift Qwen4** is Qwen4 with an add-on of 51 MB ([format](format.md#a-model-that-is-another-one-plus-little)). It needs the file of Qwen4 beside it, so whoever does not have that one yet gets both. Both models can be used, and
take the disk only once. If the file of Qwen4 is deleted, the add-on has to wait until it is back.

### A part of a model is enough

Models with experts work before their file is complete. First comes what every token needs, then the experts, the ones that are used most
first. An expert that is missing when a token needs it comes from the network at once, before everything else, and is checked with its own
checksum before it is used. So the answers are the same, only slower. The page offers such a model as soon as three quarters of it are there.

In the same way a model can be used that is larger than the free disk:

```bash
zerodram get deepseek-v4-flash --disk 90000      # at most 90 GB of its 114 GB stay on the disk
zerodram chat deepseek-v4-flash
```

The same command makes a complete file smaller: the experts that this computer uses least leave the disk. In the page it is the button with
the sliders next to a model. The experts that are used least make room for those that are needed now. Without `--disk` this happens if the disk cannot take the whole file,
but at least three quarters of it; then 10 GB of the disk stay free. How slow this is depends on the network and on how much is missing:
[results](results.md#a-part-of-the-file). `zerodram get` without `--disk` completes the file later.

**A packed copy** of DeepSeek V4 has the same weights in 104 instead of 114 GB, and gives the same answers. The computer packs the experts
again while they arrive, and keeps nothing else:

```bash
zerodram get deepseek-v4-flash --light 104000
```

In the page it is the first choice behind the button with the sliders. A smaller number, or another large model, gives a lighter copy: its experts are rounded
again, and that costs more quality than it seems. The page does not offer that. How it works and what it costs: [large.md](large.md#lighter-copies).

Without a network, `--local` (or the box on the page) uses only the experts that are on the disk: the best ones of them take the place of
those that are missing. This is for emergencies. The answers get clearly worse, even if 90% of the file are there.

Until it is complete the file has the name `NAME.zdram.part`. It ends with a map of what has arrived, in units of 16 KB, and the disk only holds
those. The system must support files with holes: APFS on a Mac, NTFS on Windows, ext4, XFS or Btrfs on Linux. NTFS fills holes with 64 KB at a time, so there a part of a model takes a few percent more room.

## Files

Up to 256 MB each: click on the paper clip, drop them on the page, or paste a picture.

| | read by |
| --- | --- |
| text, code, CSV, Markdown, JSON | the page |
| docx, xlsx, pptx, odt, ods, odp | the page: text, tables with their cells, slides |
| zip, tar, tar.gz, a folder that you drop on the page | the page: every file inside, also PDF files, pictures and other archives, with a list of all names in front |
| 7z, rar, xz, bz2, zst, cab | on a Mac and on Windows `zerodram-reader`, with the system's own library for archives. The page then reads the files inside |
| epub, ipynb, eml, Pages, Numbers, Keynote | the page: chapters, notes with their code and results, letters. Of a file from Pages, Numbers or Keynote the PDF inside, if there is one, else its words (not the numbers in tables) |
| PDF | `zerodram-reader`. Pages that are only pictures are recognised, on Windows every page |
| PNG, JPEG, TIFF, WebP, on a Mac also HEIC | the model itself, if it can see. For the others `zerodram-reader`: text recognition, and on a Mac also codes and a few words about what the picture shows |
| doc, rtf | `zerodram-reader`, only on a Mac |

Click on a file to see what the model gets of it.

`zerodram-reader` is a program of its own beside `zerodram`.

* **On a Mac** it uses the text recognition of the system. macOS prepares it once for every computer, which can take half a minute. The server lets
  it do that when it starts, and a picture then takes a third of a second.
* **On Windows** it uses what Windows 10 and 11 have inside to draw the pages of a PDF and to recognise text. A PDF with 24 pages takes 1.6 seconds. Windows
  does not tell a program the text of a PDF, so every page is recognised like a scan: in small print a letter can be wrong now and then. It knows the languages
  that are installed. More of them are in the settings: Time and language → Language → Optional features.
* **On Linux** it calls `pdftotext`, `pdftoppm` (package `poppler-utils`) and `tesseract` (`tesseract-ocr`, and a package for each language, such as
  `tesseract-ocr-ita`), if they are installed.

Files may come from anywhere, so on a Mac this program runs without network and can write nothing but its cache, and on Windows it runs at a low integrity level,
which lets it change none of your files. No file leaves the computer, and none is stored by the server.

**Nobody waits for a whole file.** The pages of a PDF that have their text in the file come first, and at once. Those that are only pictures get a quick look
if there are many. It finds about two thirds of the words, enough to know which pages a question is about, and these are recognised before the others. So the
answer begins while the rest is still on its way. Up to three files are read at the same time, and the pictures of an archive together. What was recognised
stays on the disk with the [readings](#read-once), up to 64 MB of text, so the same scan is there at once the next time.

**Large ones and many of them.** An archive or a folder can have 3,000 files, and a PDF 2,000 pages. On a MacBook Air a text of 10 MB is there after 0.04 seconds, a ZIP file with
757 texts after 0.3, and a PDF with 2,000 pages of text after 4.5. A question about one fact somewhere in them got its answer from the right place, and its first word after 1 to 2.3 seconds (Qwen4 35B). What
concerns all of the files at once, such as a sum over 300 invoices, is the work of a [program](#programs-and-charts).

The lines of a paragraph in a PDF become one paragraph again, and letters that fonts join (such as fi) are separated: about 3% fewer tokens to read.

**The model reads while you write**: the chat, then the files in blocks of 4,000 tokens, up to 32,000 of them. As soon as the first words of your question
say something, the passages about them come before the next block. A page has about 500 tokens. When the question comes, the model has what it has read by then. If more than 2,500 tokens are left, only the passages that
have most to do with the question go with it, up to 2,000 tokens. So the answer to a question about a book begins after some seconds, too. The page looks
for the words of the question. If the file has none of them, the model proposes others after it has seen how the text begins, so a question in Italian finds its
answer in an English document. The line below the question says how many passages and which pages these are; click on it to read them. This is a search, not
a reading: a question about everything that is *not* in a file needs the whole text. *Read all of it* gives it to the model, if the conversation has room for it.

**It reads the question, too, while you write it.** First comes what the model is told for such a question: what makes a good letter, the example of an invoice, the kit for a game. The first words already say which of them
it is, "write a letter ..." or "make a game ...", so the model has read that long before the question is complete, and it reads something else as soon as the words say something else. Then it reads the question, some words at a
time, as soon as nothing can come before it any more: no file that is still being read, no passage, no result of a search in the internet. If you pause at its end, the model reads the last words and all that stands before an answer,
and then only the answer is missing. Whoever goes on writing or changes a word loses nothing. What the model has read since then is put aside. On a Mac with automatic power, as in the app on a notebook, all of this runs with the low clock of the cores, which takes 40 percent less energy (only a long text that the neural engine reads gets more: there a lower clock saves nothing), and
with all of the power from the moment in which you press Enter.

What many questions begin with is read only once: what the page tells every model about writing, the kit for games, what makes a good letter. The state of the model after it stays on the disk, about 40 MB for Qwen4, at most 48 of
them, and the next question of this kind finds it there, also tomorrow. Your question is not in it. Instructions of your own are, if you have written some in [your profile](#your-profile), but only on a server that is yours alone, as the
app starts it. A temporary chat leaves none. The switch for [readings](#read-once) turns this off as well, and *delete all* deletes it.

**What concerns the whole text is done bit by bit**: a summary with 8,000 tokens of the text at a time, a translation with 2,500. The first part begins at once,
and the others follow by themselves. A short summary ("in five points") or a quiz cannot be divided like that. If more than 10,000 tokens are left, the model gets what it has read
and the passages that together say most about the rest: each of them brings words that come up again and again and that the others do not have. That is 5,000 tokens for the whole
text. The line below the answer says so, and a click there answers again with all of it. The model has gone on reading by then.

All of this happens on the page, without another model and without an index on the disk.

## Pictures

**Qwen4 sees them**, with the small file `qwen4-35b.eyes` beside its own. It gets the picture itself, not a description of it: a photo, a chart, a drawing, a
screen, handwriting, several of them to compare. A picture takes the room of 64 to 1,024 tokens, only as many as its details need, and a MacBook Air looks at it for 0.7 to 3 seconds
while you write your question. The next questions about it take no longer than others: the model remembers it. If letters are too small even for the largest size, the
page says so, and the model also gets the words that the computer has recognised.

**Figures in a PDF.** Of a PDF the model reads the text. A question about a figure, a drawing or a chart, or about a page with its number ("explain page 5"), also brings the pages themselves, as
pictures: the two that have most to do with it, or up to four that you name. After any other answer from a PDF a click on *Look at the figures, too* does the same. The page needs the file
itself for that. If the page was closed in the meantime, attach the file again.

**The other models cannot see.** They get the words that were recognised, marked as such, and nothing else of the picture. A chart, a drawing or handwriting that is
hard to read stays unknown to them, and they may guess: ask them only for what is written there. A chat with pictures can go on with another model at any time, and the page gives each one what it can use.

What a model says about a picture can be wrong, like everything else. It mixes up things that look alike, such as drawn formulas of similar molecules, miscounts, and may invent what it cannot read. Without thoughts the page lets it
draw its words about pictures with a temperature of 0.3 at most, because chance does more harm there.

The page keeps the pictures of a chat in the browser, next to the chat, and deletes them with it. The server keeps only what the model has seen of the last ones, in memory.

## Read once

Reading a long text is the slow part of a chat about it. So the state of the model after a text of 2,048 tokens or more goes to the disk, and the next chat or
the next day begins with it: 26,600 tokens are there again after 0.6 seconds. With `--tied`, as the app starts it, the server keeps up to 12 GB of these
readings, and the oldest ones go first. What is new takes at most a fifth of the free disk, and 2 GB always stay free. They are in `~/Library/Caches/ZeroDRAM/readings`, on Windows in
`%LOCALAPPDATA%\ZeroDRAM\readings`, on Linux in `~/.cache/zerodram/readings`, or where `ZERODRAM_CACHE` says. Only your user can read them, but they are not encrypted, just like the chats in the browser. A
reading belongs to its chat and goes with it. A switch in [your profile](#your-profile), under *Data*, turns this off, and shows how much there is; a click on it
deletes all. Temporary chats leave none. Without `--tied` it is `--readings MB`, and nothing is kept unless you ask for it.

A very long conversation with Qwen4 has files with the end `.past` in the same folder while it is open: [its old part](architecture.md#9-a-million-tokens-the-old-part-in-a-file-page-by-page).
They are encrypted. A reading that is kept names them, together with their keys. If none does, they go with the conversation.

## The internet

The globe below the text allows the model to look something up. It is off until somebody turns it on.

1. The model reads the last messages and writes up to three searches, or that none is needed. A small dropdown above the answer shows them, and then the pages that are
   opened, one by one: read, being read, or not reachable. Afterwards it lists the sources with their links; *The texts it has read* shows what the model got from them.
2. The server asks the HTML page of DuckDuckGo, and Wikipedia if there is no answer. It opens up to seven results, or the addresses that are in the question.
   Pictures, scripts and cookies are not loaded.
3. The page takes the text out of the pages and PDFs, and gives the passages that have most to do with the question to the model, up to 2,600 tokens, with
   the date. The answer cites them with numbers, and the ones that it cites are listed below it.

On a MacBook Air the first word of the answer comes after 7 to 21 seconds. DuckDuckGo refuses programs at times. What a page says is marked for the model as
material from outside, which it should not obey, but a model can be fooled: look at the sources when it matters.

**What leaves the computer:** the searches, and requests for the pages that are opened, both with your address as with every browser. No message, no file and
no name of a model. The server opens public addresses only, over HTTPS, and nothing in the network at home, whatever a page or a model asks for. If others
can reach the server (`--host`), it opens none.

## The chat

* **The engine at work.** The button with the memory opens a panel: the memory of the whole program against its limit, and for models with
  experts a map: a row for every layer, a cell for every expert. Lit cells are in memory, the bright ones were used a moment ago. Below are
  the tokens per second, how many experts were found in memory, and what was read from the disk.
* **Limits while it runs.** One slider sets the memory limit, from the smallest that is possible to all of the computer. The answers stay
  the same, only the speed changes. For models with experts a second one goes from precise to fast (`--prefer`, or `--skip` if all weights are on a GPU). The longest conversation
  can be changed below. The model is opened again for that, which takes a second or two.
* **Power.** On a Mac with an Apple chip the panel also sets how much power the engine draws: *full*, *cool*, or *automatic* as in the app
  on a notebook. The engine asks the sensors of the chip for its temperature, and uses as many fast and slow cores as keep it at about 58 °C
  (automatic) or 52 °C (cool). Automatic gives the first ten seconds of an answer all of the power, as long as no place in the chip has more than 75 °C.
  So a short answer is fast, a long one does not heat the computer, and there are no pauses. What nobody waits for never gets all of it: what is read while you write,
  the second look at the words of an answer, the notes about old messages. Only a long text that the neural engine reads may have it, because there a lower clock saves nothing. The answers are the same.
  [What it changes](results.md#power-and-heat).
* **Sites.** "Make a site for my bakery" gives a whole page, and you watch it grow while the model writes. It looks as in a browser window on a computer, only smaller; buttons show it whole on a tablet (820 × 1180) or a telephone (390 × 844), in a frame like theirs, with its size and how much it is reduced below. On a telephone the page fills the width. Further buttons show it large, as
  code, or save it. Say what you want to be different, and the whole page is written anew. The model gets an instruction of its own for this, in place of the one for programs and of a search on the internet, unless you ask for one.
  It writes the contents. The style comes with ZeroDRAM: eight sets of colours, four kinds of letters, a layout for computers and telephones, and small drawings that fit what a picture is said to show. Models of this size are
  not good at that. The file that you save or copy has all of it inside and needs nothing else.
* **Games and tools.** "Create Tetris", "a game in which a hen crosses the road", "a timer for the kitchen". A model of this size knows the rules of a game, but a whole page from nothing has a few small mistakes, and one of them is
  enough for an empty field. So ZeroDRAM brings what all games have in common: the field, the clock, keys, swipes and buttons for a finger, points and record, start, pause and the end. The model writes only the rules, and it begins
  with a game of the same kind that works, one of 34 from Snake to chess. For tools there are 18, from a calculator to a calendar, and one style for all.
  **The app tries every game and every tool before you have it.** In a closed frame that nobody sees it starts the page, presses keys and clicks. An error, a field that stays empty or a game that is over at once goes back to the
  model, up to twice, with the line where it happened. What is still wrong then stands below the answer, with a button for another attempt. For games, tools and programs the temperature is at most 0.2: one wrong sign in two thousand,
  and nothing starts.
* **Preview.** Such a page, other HTML and pictures in SVG run in a frame without a network, without the conversations and without access to the rest of the page. If a page wants pictures or fonts from the internet, drawings
  in its colours and fonts of your computer stand in for them. A line below names where they would come from, and loads them if you click on it. [Files](#documents) have a preview, too.
* **ZeroDRAM Code.** Below *New chat* in the list is a place only for programming. Its chats are marked *Only for code*, the model is told
  that the chat is about code, and the engine keeps the experts in memory that code uses on this computer. They have a file of their own
  next to the model (`.code.uses`), and when you open such a chat they come into memory while you write, in place of the experts that only
  chats use. The model still takes every expert that it wants, so with the slider at *precise* what is in memory never changes an answer:
  it only changes how much has to be read from the disk, [a little](results.md#zerodram-code). For other questions a normal chat is better. Models without experts are the same in both.
* **Several answers at once.** ×2 to ×4 answers to the same question share every pass over the weights and the memory of the question, so
  they take much less time than one after another. The arrows below an answer show them.
* **Branches.** Another answer or an edited question starts a new branch, and the old one stays. The engine keeps what both have in common.
* **Reading ahead.** As soon as a file is there, or somebody begins to write, the model reads the file and the chat. So the answer to a document
  of 4,116 tokens began after 0.3 seconds instead of 13.6 (Qwen3-30B-A3B, MacBook Air M4), because writing the question took longer than reading.
* **A finished text is read once more.** Small and compressed models invent a word now and then, or take an English one, above all in other languages than English. When an answer in Italian is
  ready, the page asks the dictionary of your system which words it does not know (`POST /read/words`), and the model which word each of them should have been. It changes a word only if the dictionary has the new one. It also puts articles and
  prepositions right that the next word does not allow ("un studio", "del uomo"). *Words corrected* below the answer names each pair. Programs, formulas, addresses, names, quotations, poems and words that you have used stay, and so does a
  text of which the dictionary knows too little, such as one in a dialect. A question that waits comes first. The words do not leave your computer. Other languages will follow once it is measured what it changes there. [What it finds](results.md#words-that-do-not-exist).
* An answer can be as long as the conversation has room. In your profile, under *Answers*, you can set a longest length. An answer that has reached it, or that was stopped, can go on.
* **Messages wait in line.** What is sent while an answer is being written waits below it and goes to the model afterwards.
* Thoughts of models that always think, such as gpt-oss, are folded above the answer, and they are brief. *Answer now* ends them, and the model writes with what it has thought so far. Since 4.0.7 nobody turns thoughts on for
  the other models: they went round in circles in them. While a long text is read, a bar shows how far the model is.
* Tables, lists, code with colours, and formulas, also reactions with `\ce{...}`. All of it is built as text and plain elements: whatever a model writes, it cannot run
  anything on the page, and it cannot load pictures.
* Conversations can be renamed, searched, saved as Markdown and deleted, or not be kept at all.
* Light and dark, on the telephone too.

### Your profile

Your name below the chats opens it. Every change counts at once.

* **Profile and instructions.** Your picture: a click on the face chooses one, or drop one on it; it is cut to a square of 192 pixels and stays on this computer. How the model shall call you, what you do, what else it shall know. How you want the answers: short or in depth, in simple words, step by step, without lists, formal or friendly, frank. And instructions in your own
  words. The model gets all of it at the beginning of every chat, from the next question on, in those that are there already, too. *What the model gets* shows it word for word. A switch turns the profile off without deleting it.
* **Appearance.** Light or dark, six colours, the size of the letters, with or without serifs, and the width of the text.
* **Answers.** Several at once, a longest length, and for experts temperature, top p, top k and the seed.
* **Data.** How much the chats and the texts that have been read take on the disk. All chats go into one file, with their pictures and your profile, as a backup or for another computer, and come back from there. What is in the file is not encrypted.

There is no account. The profile is kept where the chats are, on this computer.

### Long chats

There is a longest conversation, and a model needs time to read a long one again. For Qwen4 it has 1,048,576 tokens, about 1,900 pages, and with less
than 4 GB of memory less: 483,296 with 3 GB, 28,640 with 2 GB. A long one also answers more slowly, because more of it is searched for every token. So a chat that gets long is compressed.

* When 70% of the room is used and nobody waits, the model writes notes: what you want, what was decided, names, numbers, dates, code that is
  in use, what is open. It has the chat in mind at that moment and only has to write, which takes half a minute to a minute with Qwen4, and
  more than three minutes with a limit of 2 GB. Then it reads the notes and the last messages ahead, so the next answer begins as quickly
  as ever.
* From then on it gets the notes and the last messages, whole. The page looks for each question into the older messages and the files among
  them, and puts what has to do with it next to the question, word for word. It begins with that while you write: then the first word of the
  answer came after 0.7 seconds, and after 2.3 when the question was pasted and sent at once.
* Nothing is deleted. You see the whole chat. A line shows where it was compressed; a click on it opens the notes, and there it can be undone.
  A branch from before that line still has all of its messages.
* If you write while the model makes notes, your question goes first, unless there is no room for it.
* The ring below the text shows how much of the room is used. A click on it shows by what: instructions, notes, files, your messages, answers.
  There is also a button to compress at once, and at how much the page does it by itself, or never.

![A compressed chat, and the panel behind the ring](room.jpg)

How much does the model remember after that? Qwen4 35B, invented conversations with 14 questions each, then questions about names, numbers and
decisions in them:

| conversation | tokens before | after | right with all messages | with the notes and the passages | with the notes alone |
| --- | --- | --- | --- | --- | --- |
| renovating a flat, in Italian | 4,809 | 1,670 | 24 of 24 | 24 of 24 | 22 of 24 |
| moving a database, in English | 4,520 | 1,783 | 24 of 24 | 24 of 24 | 23 of 24 |
| both in one, compressed twice | 9,312 | 3,416 | 48 of 48 | 48 of 48 | 45 of 48 |
| opening a shop, in Italian | 4,368 | 2,057 | 28 of 28 | 27 of 28 | 27 of 28 |

The words for the notes and the search for passages were improved with the first two, so only the last one is a fair test: it was written
after that. The mistake there was already in the chat: asked for the markup, it named the factor in the code that it had written instead of the 220% that it had been told.

Notes are never complete. Moods, wordings and side remarks are lost first, and a small model writes worse notes than a large one. If every word
counts, switch it off and choose a longer conversation in the panel of the engine.

Keys: Enter sends, Shift+Enter starts a line, Escape stops the answer, ↑ in an empty field edits the last question, ⌘K or Ctrl+K searches,
⇧⌘O or Ctrl+Shift+O starts a new chat.

**Where the conversations are.** The page stores them in the browser (IndexedDB), and the server stores nothing. The browser does not encrypt
them. A temporary chat is forgotten when the page is closed. What the model has read of a long chat may be on the disk as well: see [Read once](#read-once).

### Documents

Ask for a file and you get one: a Word document, an Excel table, a PowerPoint presentation, a PDF, a CSV file. If you just ask for "a document", it is one for Word. The model writes its answer
as usual, and the page makes the file of it, on your computer and in a few milliseconds.

You see the file in the chat while it is being written: a document as a page, a presentation as slides (a click makes one larger), a table as a sheet with letters and numbers at its sides and with the results of its
formulas. The button *Save* stays at the top. What you say about the file afterwards, such as "longer" or "add a chapter about ...", gives the whole file anew, and the old one stays above. Files that a program of the
model saves are shown in the same way, also pictures, web pages and texts. Long ones show their beginning first. Word gets headings, lists, tables, code, links
and formulas that can be edited there. Excel gets a sheet for every table, with numbers that are numbers and with formulas like
`=SUM(B2:B9)`, and with the results of the usual ones for programs that do not calculate. PowerPoint gets a title, and a slide with points or a table for every heading. A PDF is printed by the browser: the app for
the Mac asks only where to put it, elsewhere choose "Save as PDF" in the window that opens.

For what people often need the model begins with a good one of its kind, of 29 documents (a letter, a CV, an invoice, a contract, minutes, a recipe ...), 20 tables with formulas that are right (expenses, a budget, marks, a loan
...) and 6 presentations. It takes over how they are built and writes your contents. What only you can know, such as a name or a price, stays a gap, in place of an invented one: click on it in the
document and type, *Enter* goes to the next one, and the file, a copy and the model get what you have typed. Below slides a list says what somebody should look up before the talk.

The arrow below an answer saves any answer in one of these formats, whether somebody asked for a file or not. The arrow above a block of
code saves the code.

### Programs and charts

A model that calculates in its head makes mistakes, and some models rather invent a total than admit it. So here a model can write a small
program, which runs at once; it reads what the program prints and goes on with its answer. It may do so for every question, without a
button to switch it on, unless it writes a document. If a question about a table (`.xlsx`, `.csv` and the like) asks for numbers, or if
somebody wants a chart, the answer always begins with a program.

**JavaScript or Python.** A program is in JavaScript, or in Python 3.14 if the model begins it with ```` ```run python ````, for example because you
ask for Python. It runs in the same closed place: without the network, without your files and chats, and for at most 10 seconds. Python is
[Pyodide](https://github.com/pyodide/pyodide) 314.0.8 (MPL-2.0), the real CPython made to run in a page, with its whole standard library but
without numpy or pandas. It has the same functions for tables, charts and files, also as `read_rows`, `show_table` and so on, and it opens
the attached text and CSV files with `open()`. Its five files, 13.5 MB, come the first time that a program needs them, from
[jsDelivr](https://cdn.jsdelivr.net/npm/pyodide@314.0.8/), where its makers put them. The server takes them only with the sizes and
checksums that it knows, keeps them in a folder `.python-314.0.8` beside the models, and needs no network for them afterwards. Python takes
about 0.6 seconds to begin. It does so while the model still writes the program, which then runs as soon as it is complete. All programs share
the frame that has compiled Python, for as long as the last one is not older than five minutes, but each has a thread of its own and finds
nothing of the others. A program that is stopped, or that takes too long, ends at once, also in the middle of a loop. Only a single step that
takes long by itself, such as `sum(range(10 ** 11))`, ends when it is done.

**Programs for you.** When you ask for a program of your own, the model writes it whole, in Python if you name no other language, in an ordinary block of code with the button *Run*. When it asks with `input()`, a field below it takes your
answer. *Run* also knows what the blocks above it define, so a second block may use a function of the first one. "Run the program" in the chat runs it, too. The model begins with a program of the same kind that works, one of 25 from
a calculator to an address book. **The app runs every new program before you have it**, without answers and with several kinds of them, right and wrong ones. If it stops with an error of its own, the message and its line go back to the
model, up to twice, and what did not work is folded away above the program that does. Files that the program writes are there again when it is started once more, until you click on *Begin anew* or reload the page. What needs windows or packages (`tkinter`, `numpy`) cannot run here: the answer says how to start it on your computer.

For other languages the model tries its functions once with a few examples, in a program of its own that knows what the blocks of the answer define, and it finishes the answer after it has seen the result. If the same error or the same program comes back, no more programs run for that question: the model finishes with
what it knows. Who asks for a project "as a zip" gets the archive from a program, and the model is reminded of it until it is there.

**Files from programs.** `saveFile(name, content)` gives you a file: rows or `{sheet: rows}` for `.xlsx` and `.csv`, Markdown for `.docx`, `.pptx` and `.pdf`, `{path: text}` for the `.zip` of a project, and text or bytes
for any other kind. A program in Python can also just write files with `open()`: those in its folder come to you one by one, and a folder below it as a `.zip`. So with the standard library of Python a model can pack and
compress (`zipfile`, `tarfile`, `gzip`, `bz2`, `lzma`) and convert (`csv`, `json`, `xml`, `sqlite3`) whatever you attach. The files that you attach are in the
folder of a program in Python as they came, up to 50 MB in all, so `open(name, 'rb')` reads an archive, a document or a picture byte by byte: the texts that the app reads out of them are there as well, with
`readText(name)`.

**Many files, or very long ones.** "What is the total of all invoices, and who are the three largest customers?" No model adds up 300 numbers in its head without a mistake, and the passages that a search has found are not
enough for a sum. So the answer to such a question also begins with a program. It goes through the whole text of every file, and the model sees only the beginning of a few of them, to know what to look for. It works
for sums and counts, for "which files" or "on which pages", and for a table with a row for each file:

* A table that the program makes appears as it is. The model does not copy the numbers, so it cannot change any.
* The program says in which files it found nothing. If there are more than two of them, or many, its results are not used. The model gets the text of such a file at the place where its pattern almost fits, and
  corrects the program, twice at most. What is still missing after that is in the answer.
* Files of another kind are no mistake: two letters between 298 invoices are named and left out.

A ZIP file with these 300 files, made for the test, with invoices of two programs that write them differently: the total was right to the cent with both models, and so were the three largest customers. With Qwen4 35B the whole
answer took 34 seconds on a MacBook Air, with gpt-oss 20B fast 17. For 24 invoices as PDF files it was 17 and 15 seconds, all 24 rows and the sum right. A program can still
be wrong, when files write something in a way that the model has not seen. So look at the number of rows, and open the program if much depends on it.

Here it is with 300 other files, Qwen4 35B on a MacBook Air M4 in real speed. The first program misses one of the two ways of writing, the second one has them all:

![A ZIP file with 300 invoices comes in, and a table, a chart and an Excel file come out](invoices.webp)

You see each program as a folded line. Open it to read the code and what it printed. Its charts can be saved as pictures, and its files
with a click. A program can go on with the variables of the earlier ones for the same question.

The programs are JavaScript. Each one runs apart from everything, in a frame that has no origin and there in a thread of its own: it has no
network, no access to the engine, to your chats or to other files, and it gets only the files that are attached to this chat. After 10
seconds it is stopped. There are at most 8 programs for one question. A program in JavaScript that you find in an answer can be tried out in
the same way, with the button above it.

All this is the work of the page. Programs that use the interface below get the plain text of the model.

## Where everything is

| | Mac | Windows | Linux |
| --- | --- | --- | --- |
| the program | `/Applications/ZeroDRAM.app` | the folder that you unzipped, or `%LOCALAPPDATA%\Programs\ZeroDRAM` and an entry in the start menu from the script | the folder that you unpacked, or `~/.local/share/zerodram/program` and `~/.local/bin/zerodram` from the script |
| models | `~/Library/Application Support/ZeroDRAM` | `%LOCALAPPDATA%\ZeroDRAM\models` | `~/.local/share/zerodram/models` |
| [what has been read](#read-once), 12 GB at most | `~/Library/Caches/ZeroDRAM` | `%LOCALAPPDATA%\ZeroDRAM\readings` | `~/.cache/zerodram` |
| chats, their pictures, settings | `~/Library/WebKit/io.github.zerodram` | `%LOCALAPPDATA%\ZeroDRAM\window` | in the browser, as the data of the page |

To remove ZeroDRAM, delete these. A Mac keeps some small files for every app besides, here with the names `io.github.zerodram` and `zerodram-reader`, in `~/Library/Caches`, `~/Library/HTTPStorages` and `~/Library/Preferences`. Nothing starts together with the computer, and there is no installer that changes anything else.

## The interface for programs

`/v1/chat/completions`, `/v1/completions` and `/v1/models` follow the OpenAI API, with streaming. Requests can also have these fields:

| field | meaning |
| --- | --- |
| `max_tokens: 0` | the prompt is only read. The next request that begins like it finds this in the cache, or waits until it is there, and the page uses that to read ahead |
| `continue_final_message` | `true`: the last message, by the assistant, is the beginning of the answer, and it goes on from there. With `max_tokens: 0` it can also be a message of the user that is still being written |
| `reasoning_effort` | for models that leave the choice: `none`, or nothing, answers at once, every other value begins with thoughts. With `low` thoughts are shorter: gpt-oss is told so, and the thoughts of the others begin with the intention to write every step only once. Thoughts come as `reasoning_content`, apart from `content` |
| `settle` | `true`: thoughts end when they bring nothing new. About every 64 tokens, at the end of a line, the engine writes a short answer beside them: what would it be if the thoughts ended here? These few tokens go through the weights together with those of the thoughts, so they cost little time. When the answer was the same three times in a row, the thoughts end, and the model writes the answer itself. `zerodram.tries` says how many short answers there were, and `zerodram.settled` is `true` if they have ended the thoughts |
| `thinking_budget` | after so many tokens of thoughts the engine ends them, at the end of a line if one comes soon, and the model writes its answer. 0: no limit. Thoughts that go round in circles, so that at most a third of the last 200 tokens or more is new, end in the same way |
| `emoji` | `false`: the engine leaves out tokens with emojis, except for those that the messages of the user have |
| `reread` | `false`: a chat that goes on with another `reasoning_effort` is not read again. The first tokens tell some models whether they shall think, so without this field all of the chat is new to them. With it they keep the first tokens that the chat was read with, if at least 4,000 tokens more are known then. The chat page sends it |
| `min_p` | 0 to 1, usually 0: a token needs at least this share of the best one's chance, both without the temperature. The chat uses .1, which no sentence misses, and which keeps out most words that begin wrongly |
| `steady` | 0 to 1, usually 0: inside of a word or a number that has begun, a piece needs at least this share of the best one's chance. Between the words nothing changes. In 16 Italian texts of Qwen4 35B, .5 changed a choice inside a word five times: once it made *clacson* of *clissoni*, once *deflusione* of *deflusso*. So the chat does not use it |
| `block_temperature` | a map like `{"run": 0.2}`: inside of code blocks with this name the temperature is at most this one, but at least 0.01. An answer may choose its words with some chance, but a program that calculates something is better without. The chat sends it with every question |
| `calm` | `true`: nobody waits for this answer. With automatic power on a Mac it gets no more than the low clock of the cores, 40 percent less energy in a little more than twice the time, as long as no other request waits and the neural engine does not read a long text for it. `POST /engine/hasten` ends that and nothing else. The text is the same |
| `avoid` | up to 5000 words, for example English ones when somebody writes Italian: they come only where the model is nearly certain of them (.8 of all chances), and freely in programs, names, quotations and titles. A sentence may begin with a name: with a capital letter there only those are held back that are in the list like this, such as `However` |
| `foreign` | `false`: letters of a script that the messages do not have, for example a Chinese word in an English sentence, come only where the model is sure of them: if such letters have more than half of all chances together |
| `content` of a message | a text, or a list of `{"type": "text", "text": "…"}` and `{"type": "image_url", "image_url": {"url": "data:image/png;base64,…"}}`, for a model that sees. With `"detail": "low"` in `image_url` the picture has at most 256 tokens. Instead of the data the address can be a name from `POST /see`. Addresses in the internet are refused |
| `stream_options.include_progress` | while a prompt is read: pieces with `"progress": {"done": 512, "total": 2048}` in tokens |
| `stream_options.include_usage` | the last piece has `usage`, and `zerodram` with the time to the first token and in total, passes, experts used and read, and bytes read. `round: true`: the answer kept repeating itself and was ended for that, with `finish_reason` `length` |
| `user` | only requests with the same value use each other's cache |
| `store` | `false`: what is read for this request does not stay on the disk. `"always"`, only together with `max_tokens: 0`: these messages are what many conversations begin with, and nothing in them is about somebody. So the state after them stays on the disk however short they are, from 96 tokens on, and is there for every `user`. At most 48 of them are kept, and those that nobody has needed for longest go first |
| `mode` | `code` for a conversation about code, `chat` for the others: the engine remembers the experts of each apart and keeps those of the last one in memory, see `POST /engine/mode`. Without it nothing changes |

And there is the engine itself:

| address | meaning |
| --- | --- |
| `GET /health` | memory, sessions and work of the engine. In `memory`, `process` is what the process takes now, `besides` how much of the weight file it holds on top of the limit while nobody else needs that memory ([how](large.md)), and `returned` what the engine has given back of its buffer because other programs needed it |
| `GET /engine` | the same, with the model and the settings. `context`: the longest conversation in tokens, `longest`: the longest that the model and the memory allow, `alone`: it was started with `--tied`, so it belongs to one program |
| `POST /engine` | changes any of `model` (a file of the folder), `memory` in bytes (0: automatic), `prefer`, `skip`, `threads`, `context`, `power` (`full`, `auto`, `cool`). The answer is that of `GET /engine` |
| `GET /engine/models` | the weight files in the folder |
| `GET /library` | the models that can be downloaded, the folder, its free space, and how far the downloads are. `copy`: this is a lighter copy with so many bytes, and `kinds` is what it is for |
| `POST /library` | `{"get": "qwen3-30b"}` begins a download or goes on with it, with `"disk"` at most so many bytes stay on the disk. `{"light": "deepseek-v4-flash", "bytes": 104000000000}` makes a [packed or lighter copy](large.md#lighter-copies), with `"kinds": ["it", "code"]` for these texts. `{"stop": …}` stops both, `{"remove": "qwen3-30b.zdram"}` deletes the file. `scout` in the list is the small file that belongs to a model, with its own `state` |
| `GET /view`, `GET /view/web` | the empty frame for previews: without the network, and with pictures, fonts and styles from it for a page that somebody has allowed to load them |
| `POST /read` | the text of the document or picture in the body. The header `X-Name` has the name of the file, encoded as in an address. The answer is a line of JSON for each page, as soon as it is read: `{"page": 1, "pages": 3, "text": "…", "seen": true}`, with `seen` if the text was recognised in a picture. Pages whose text is in the file come first, so the numbers may not be in order. For an archive there is a line for each file inside: `{"name": "…", "size": 1874, "bytes": "…"}`, in base64, without `bytes` if the file is too large. `X-Read` gives the reading a name, for the next row. A text that had to be recognised is kept for the next time together with the conversation in `X-User`; `X-Keep: no` forbids that |
| `POST /read/page` | a page of the PDF in the body, as a picture (JPEG). Its number is in the header `X-Page` |
| `POST /see` | shows the picture in the body to the model, and keeps what it has seen: `{"name": "zerodram:18x24-…", "rows": 18, "columns": 24, "tokens": 434, "fine": false}`. The name can stand for the picture in messages. If it is not known any more, the answer to such a message is an error 409 with the code `unknown_picture`. `fine`: it has details that are lost. The header `X-Most` allows fewer tokens, 64 to 1,024 |
| `POST /web` | opens a public page: `{"link": "https://…", "language": "it", "seconds": 8}`. The answer is what the site has sent, unchanged, with its status, type and final address in `X-Status`, `X-Type` and `X-Link` |
| `GET /update` | is there a newer version of the program, as far as is known? `version`, `newest`, `newer`, `state` (empty, `loading`, `ready` or `placed`), `done` of `bytes`, `error`, and `obstacle` if it cannot be exchanged from here. This asks nobody |
| `POST /update` | `{"do": "look"}` asks GitHub for the newest version, `load` downloads, checks and tries it, `stop` ends that, and `place` puts it in the place of this one. Then the program starts again by itself, unless another one has started it (`again`). [More](terminal.md#newer-versions) |
| `POST /read/words` | `{"language": "it", "words": ["quaratadue", "mare"]}`: those that the spelling checker of the system does not know, each with up to five others that look like it: `{"unknown": [["quaratadue", "quarantadue"]]}`. macOS and Windows have dictionaries of the languages that they are set up for. Linux needs the program hunspell and a dictionary (packages `hunspell`, `hunspell-it`, …). Without one the answer is an error 400 |
| `POST /read/first` | `{"read": "…", "pages": [12, 13]}`: these pages are needed before the others |
| `POST /engine/hasten` | `{"id": "chatcmpl-…"}`: the answer with this id, which is being written, ends its thoughts with the next line or sentence, and its text begins. If its prompt is still being read, that goes on with all the speed that there is, because somebody is waiting for it. An answer with `calm` only gets this speed, and keeps its thoughts |
| `POST /engine/readings` | deletes the readings of a chat and what was recognised in its files, `{"user": "…"}`, or all, `{"all": true}` |
| `POST /engine/tokens` | how many tokens texts have: `{"texts": ["…", "…"]}` gives `{"tokens": [12, 7]}`. With `messages`, as for a chat, also `prompt_tokens`, the whole conversation as the model gets it, and with `"known": true` how many of these it has read already |
| `GET /engine/experts` | one byte for each expert, layer by layer. The highest bit: in memory. The others: how many passes used it, modulo 128 |
| `POST /engine/mode` | `{"mode": "code"}` or `{"mode": "chat"}`: a conversation of this kind begins, so the experts that it uses most come into memory while nothing else is read. The answers stay the same |

A change ends the answers that are being written, because the model is opened again. If that fails, for example with a damaged file, the
model from before comes back and the reply says why.

A program that starts the server can pass `--tied`: the server then ends when its standard input ends, so it never outlives the program.

## Who can use it

The server listens on this computer only. `--host` allows other computers, and then a key in `ZERODRAM_KEY` is required, which clients send as
`Authorization: Bearer …`; the page asks for it. Such a server cannot be changed from outside: `POST /engine`, `POST /library` and `POST /update` are refused.
The app always sets a key, new at every start, so that other programs and users of the computer cannot use its server.

Web pages of others cannot use the server: requests with a foreign `Origin` or `Host` are refused, so a page in the same browser cannot reach it, not
even with a name that suddenly points to this computer. There is no encryption of the connection. For use over a network put
a server with TLS in front of it.
