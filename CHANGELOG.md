# Changes

Weight files of an older version have to be made again: every version up to 1.0 changed the format. The engine refuses files of another
format with a message.

## 4.1.2

* **Hard problems without going round in circles.** A puzzle, a calculation with several steps or a question of chance begins with a program that decides by itself, tries all possibilities and prints its steps, and the answer is written from what
  it has printed. What had gone wrong is caught now: the same program written again and again (what it prints twice is the result), a program that was only shown and never ran, one that printed nothing or "inf", one that calculated nothing and printed only what stood in it, and an answer that left aside what had been calculated, which is written once more. Programs are written with little chance, at a temperature of 0.2, and the words around them keep the one that you have set. A text for you that the model only prints with a program is its answer. The explanation of a puzzle goes through its conditions one by one and shows that each of them holds in the solution, instead of making up how one could have thought of it. Of 40 problems that were never used while we worked on it Qwen4 35B solves 38 instead of 36, in the same 26 seconds on average, and of 40 others, which we did use, 35 instead of 32
  ([results](docs/results.md#hard-problems)).
* **An answer that begins to repeat itself finds another way.** Until now it was only stopped. Now what it repeats is taken out, and the model is told to go on in another way: with a program that tries everything, with the result of what
  is there already, or by saying openly what is missing. At most twice. A contract in which it happens stays one file, without what was repeated, and *Continue* leads on. Whoever wants a sentence a hundred times gets it a hundred times.
* **An invoice, a CV or a contract is a file from the beginning**, also if nobody says which one: it stands in a sheet with *Save* for PDF and for Word, and a change to it gives both again. "Mi fai una fattura?", "could you write me a cover letter?" and only "lettera di dimissioni" are enough. Whoever speaks of one gets an answer as before: "my boss does not give me the contract, what can I do?" is a question, and an e-mail is an e-mail.
  The sheet shows exactly what the file holds, and what the model reads of it later is the same. What the model says to you about it stands above and below, and *Copy* leaves it out. A file of yours keeps every word, and a README keeps the code in it. "Put it in Word" takes the paper as it is. A file is not called "Invoice no. [number].pdf" while the number is still a gap, a long name ends with a whole word, what you type into a gap is saved in that gap, and gaps inside of a gap are one. If the model asks for what it has to know first, its question is no file.
  In Italian the model begins with an Italian example now, for 21 kinds of papers: half of an invoice had been in English ("Taxable amount"). In other languages it is told to translate every label. An invoice has the tax and the money of your country, also on a computer that is set to English, a letter of today has today's date, and a date that you name, in words or in figures, gets the right day of the week. A language that you speak ("a CV, I speak German") is not taken for the one of the paper. What a model writes before and after a paper stays out of the file, also when it is more than one sentence.
* **A message that began with a long number stopped the window** (only in 4.1.1, from about 30 digits). Ten of the rules by which the app understands a request could take for ever with such a text, each digit more made it twice as long. They are written in another way, and a test looks at all 1,090 rules now.
* **A cooler Mac while you write, and memory for the others in a pause.** What the model reads ahead while you type took all of the power of the processor, with a pass for every word. Now it reads some words at a time and with the low clock of the
  cores, and so does everything else that nobody waits for; Enter brings all of the power. Five questions of ordinary length are read in 25 pieces instead of 103 while they are typed, with a tenth less energy, and the first word of the answer still comes 0.2 to 0.3 seconds after Enter. Half a minute after an answer the engine takes no more memory, and after five minutes it gives back half of what it keeps for the experts, before another
  program needs it. Long code is coloured with less work, and while another program is in front the window draws eight times a second instead of thirty.
* **A program that was stopped still kept the processor busy.** A loop without an end in Python, stopped by you or by the app after ten seconds, left the chat, but it went on with a whole core until the app was closed, because WebKit cannot end a
  thread in the middle of compiled code. Now Python looks after every few steps whether it shall end. Python is also compiled only once for all programs, and it begins while the model still writes the first one: a small program takes 0.62 instead
  of 0.76 seconds, and a third less energy.
* **Several chapters at once.** "Summarise chapters 2 and 3" and "from chapter 2 to chapter 4" bring these chapters to the model as a whole, as "chapter 3" did already.
* **Repaired in the chats.** A message that waits for the end of an answer is kept with its photos when the window is closed, and is not sent any more when its chat is deleted. What is deleted while an answer is written leaves nothing on the
  disk, also if the engine is just keeping it. An answer that was broken off says so when the app is opened again, and nothing follows one that you have stopped. A name that you have given to a chat stays, even if it is "Prova" or "ok". A
  click on a suggestion can be taken back. A file that cannot be read is no longer left out without a word. Lines of HTML that a model writes without a code block stay visible. *Copy* keeps the lines of a poem and of a signature in Pages and
  Mail, and the code that belongs to a step of a list. "Crea un programma che fa le fatture" gives a program and no invoice, "una presentazione sulle api" is about bees, and only what needs the internet is called a question for it.
  Letters of another script stay out of an answer also after a program has run. Right after the start of a Mac, when its dictionary is not there yet, wrong words no longer count as known. A question about the letters of a word is no longer answered with a letter to somebody. A lesson keeps its worked examples. A letter that a model puts into a block of code is a letter in the file, too. The last line of a flyer or an invitation ("If you need help, I can…") is no longer taken for a word of the model and left out of the file. On a Mac the dictionary sometimes called every word right, when it had just been started, and the first scanned pages after an update could come back without any text, if two versions of the program were open.
* **Repaired in the engine.** Several questions at the same time with little memory could end with an error, because one that only waited held the memory of the one that wrote. The engine no longer takes the text of one conversation for that
  of another one whose file is gone, keeps what it has read of a long text also when its answer is stopped, and keeps nothing for a chat that is deleted meanwhile. A question that is given up while it waits for its turn leaves at once.
* **For other programs:** `"settle": true` in a request ends long thoughts as soon as three short trial answers beside them are the same, and `"block_temperature": {"run": 0.2}` lowers the temperature inside of code blocks with this name ([server](docs/server.md)).

## 4.1.1

* **Games that work.** Ask for Tetris, for chess against the computer or for a game in which a hen crosses the road, and you get one that can be played at once. The app now brings what all games have in common, the field, the clock, keys,
  swipes, points, pause and the end, and the model writes only the rules, beginning with one of 34 games that we have tried. Then **the app plays the new game itself before you have it**: an error, an empty field or a game that is over at
  once goes back to the model, up to twice. Of 23 games that Qwen4 35B wrote for our tests 21 passed this at once and the other two after one correction, with 4.1.0 it was 2 of 4; gpt-oss 20B passed with 8 of 8.
  The name of the game is enough, with or without the word "game".
* **Programs and tools that are tried as well.** The same for programs in Python and for small tools such as a timer or a converter: the model begins with one of 25 programs and 18 tools that work, and the app runs the new one by itself,
  also with wrong answers typed in. What is still wrong stands below the answer, with a button for another attempt. Programs are written with little chance, because a single wrong sign is enough to stop one.
* **Files again, and good ones.** "Create a pdf ..." with a slip in it, or with words such as *Python* or *code*, was taken for something else and gave only text. Now it gives the file, called after its subject, and so do "I need a powerpoint about dogs" and "the
  costs of the house in excel", while a question about Excel or Word gets its answer and no file. For letters, CVs, invoices,
  contracts, flyers, budgets, slides and 50 more kinds the model begins with a good example, and its formulas name the right cells. Tables with every day of a month or with hundreds of numbers come from a program, which calculates them.
  In an Excel file the result of a formula looks like what it is made of, euros with cents and days as dates, a CSV file has the results, and in a PDF a heading no longer stands alone at the end of a page.
* **Gaps to fill in.** What only you know, such as names, dates and prices, is not invented any more: it stays a gap. Type it into the document right in the chat, and the PDF or the Word file has it. Below slides a list says what
  should be looked up before the talk.
* **Python in the chat.** *Run* also knows the blocks above it, programs that ask one question after the other work to the end, "run the program" runs it, and a program that keeps a file, such as an address book, finds it again when it is
  started once more. A game that moves needs a window, so the model writes it for your computer and says how to start it. With an error the model gets the name that Python thinks was meant.
* **An answer begins at once.** The model reads your words while you type them, and now it also reads what the app tells it to do with them: how to write a letter, a game or a table. What many questions have in common is kept on the disk, up to
  2 GB, so it is there the next day, too. On a MacBook Air with 8 GB for the model, typing six letters per second, the first word of a new chat came 0.2 to 0.3 seconds after Enter instead of 1.5 to 2.6; with a text that is pasted
  and sent at once, 0.5 to 1.2 seconds instead of 1.6 to 2.5 ([results](docs/results.md#from-enter-to-the-first-word)).
* **A finished text is read once more.** A compressed model now and then makes up a word. When an answer in Italian is ready, the app asks the spelling dictionary of your system which words it does not know,
  asks the model what they were meant to be, and changes only those for which it gets a word that exists. In a test it mended 35 of 52 wrong words and spoiled 3 of 38 right ones. It also puts small words right, "un studio" becomes "uno
  studio" and "nel VIII secolo" "nell'VIII secolo"; in 1.5 million words of good Italian these rules were never wrong. *Words corrected* below the answer shows what has changed. Names, quotations, programs, dialects and what you have written yourself stay as they are. On Linux it
  needs `hunspell`. Other programs can ask the dictionary with [`POST /read/words`](docs/server.md).
* **Fewer English words in other languages.** The list of words that come only if the model is nearly certain of them has grown from a few hundred to 3,200 for Italian and 2,500 for German, French, Spanish and Portuguese.
* **Letters, essays, speeches and other texts** are recognised as such, 17 kinds, and the model gets such a request as it is, without what stood beside it until now about programs and files. We compared eight ways of telling it how to write, on 128 texts: the less it is told,
  the better it writes ([results](docs/results.md#with-and-without-advice)). Only a speech is told to leave gaps.
* **Word, Excel and PowerPoint files as the standard wants them.** Their main parts had carried a wrong name for their type since 4.0.0: the preview of macOS did not open an Excel file at all, and an office program may call such a file damaged. They have the names of
  the standard now. A formula with a slip, which makes a whole workbook unreadable, stays a text, and 31 more Italian functions have their English name in the file. What does not fit on a slide goes on on the next one.
* **PDF files** have page numbers and their own title, a row of a table is no longer cut in two between pages, and the columns are as wide as what stands in them, so a date or a tax code stays in one piece. Lines to sign keep their length, and small
  numbers as in CO₂ stand close. Several photos become one PDF.
* **Square controls.** The sliders and switches, and the choices of power, colour, appearance and models are square, like the rest of the page.
* **No foreign letters in the middle of a sentence.** Qwen sometimes slipped a Chinese word into an Italian answer. Letters of another script now come only if you, or a file, have used them.
* **Repaired after we had used it like a stranger for a day**, 56 things in all. The most important ones: an answer is saved every three seconds while it is written, so closing the window loses nothing; *Copy* gives formatted text to Word and
  Mail; a link in your message, or "search the internet", counts although the globe is off; a program without an end no longer stops the app; when you ask for a change in a page or a program, the first version stays until a whole new one is
  there; a second message about a file gives a new file, and another task after a game or a program is not taken for a change of it; "summarise chapter 3" reads all of it; the search finds words without their accents and in every script; a chat is not deleted without a question; a question that you ask while the model
  is still being opened waits for it; the fields for a new name of a chat and for the place of a file of weights take letters, every key was lost there until now; what a
  deleted chat had left on the disk goes with it in every case.

## 4.1.0

* **The engine knows two more kinds of models**: Muse Glimmer 1.5 (30 billion weights, all of them needed for every token, a window of 2,048 tokens in three of four layers) and MiniCPM5 (15 billion weights, 2.5 billion for a token). Both can have the network
  that their makers have published, which guesses several tokens at once ([how it works](docs/scout.md)). Muse Glimmer has 8.7 GB in place of 59.6, MiniCPM5 7.2 in place of 30. Muse Glimmer reads all of its file for every token, so it
  wants about 11 GB that other programs leave free, a computer with 24 GB; with less it writes less than a word per second. MiniCPM5 is the one for 8 GB. Of 120 small programs MiniCPM5 got 116 right and Muse Glimmer 114, of 40 calculations 40 and 37
  ([results](docs/results.md#minicpm5-and-muse-glimmer-15)). [How they are made](large/README.md).
* **Steady when the memory is nearly full.** A model that needs all of its weights for every token, such as Muse Glimmer, keeps them in memory while it writes, as far as the other programs can spare that. Before, the system threw away the oldest pages of the
  file, which are the ones that come next, and with a few hundred megabytes too little the model wrote a third as fast. Twenty seconds after an answer all of it is free for others. Only on a Mac, where a program may do that.
* **A window gives memory back.** Layers that see only the last tokens forget the others: half of the layers of gpt-oss, also in a GGUF file, three quarters of those of Muse Glimmer. It holds for conversations in memory, not yet for those in temporary files.
* **Answers that read well.** The chat now tells the models how to write: the answer first, whole sentences instead of lists with bold words, no praise for the question and no summary at the end, and frankly what they do not know. It does so in the
  language of your first message, for English, Italian, German, French, Spanish and Portuguese. Your own instructions come before it, and a switch in the settings turns it off. With Qwen4 35B and eight everyday questions: 33 lines of lists instead of 110, 23 words in
  bold instead of 85, 3 headings instead of 35 ([results](docs/results.md#writing-in-41)).
* **Fewer slips.** The chat leaves out pieces that have less than a tenth of the best one's chance (*Min p* in the settings, 0.1). Other programs
  can ask for more with the new field [`steady`](docs/server.md): inside of a word or a number that has begun, a piece then needs at least that share
  of the best one's chance. In 16 Italian texts of Qwen4 35B, 0.5 made *clacson* of *clissoni* once and *deflusione* of *deflusso* once, so the chat
  does not use it.
* **Books.** Ask for a manual, a textbook or twenty pages, and the model first makes a plan and then writes up to four chapters at the same time, while the document grows on the page. One pass of the engine gives the next word of all four: with Qwen4 35B
  and 6 GB, four chapters took 40 seconds in place of 51 to 60, with the same words.
  Stop it, and it goes on later where it was. "Add a chapter about ..." writes only what has to change.
* **No English words in the middle of an Italian sentence.** A compressed model slips into another language about once in a thousand words. When somebody writes Italian, French, German, Spanish or Portuguese, common English words
  now come only where the model is nearly certain of them, and freely in programs, names, quotations and titles.
* When a program finds nothing in some of the files, the answer says what they are instead: two letters among 298 invoices.
* **The compressor harms no kind of text more than another**, if the sample texts say of which kind they are ([large/README.md](large/README.md)).

## 4.0.9

* **Programs that ask can be run in the chat.** A program in Python that asks with `input()`, such as a calculator or a game, now has the button *Run*,
  and so has one that writes files. When it asks, a field below it takes your answer, and the program goes on from there. Every answer runs it again
  from the beginning, as far as the next question, with the same random numbers, so it is as if it had waited. Until now such programs had no button,
  so the code that you had asked for could not be tried in ZeroDRAM.

## 4.0.8

* **ZeroDRAM Code**, below *New chat*: a place only for programming, marked *Only for code* everywhere. The engine keeps the experts
  that code uses on your computer in memory, and brings them while you write the question, in place of those that only chats use. It
  learns them in a file of their own next to the model. The model still takes every expert it wants, so what is in memory does not change
  the answers (at *precise*). With Qwen4 35B and 4 to 6 GB it read 1.5 to 8.5 % fewer experts, and the speed stayed about the same
  ([measurements](docs/results.md#zerodram-code)). For other questions a normal chat is better. Its chats ask the model for complete programs
  that work, tried where it can, and for only the code when you want only the code. 112 of 120 small programs were right, as in a chat.
* `mode: "code"` in a request, and `POST /engine/mode`, do the same for other programs. `zd_mode()` in the library.

## 4.0.7

* **No more programs without an end.** When a program of the model failed, for example a calculator that waits for `input()`, the model wrote it again and again, up to eight times. Now it stops at the second time that the same
  error or the same program comes back, and a program that waits for somebody to type counts as a program for you: the model writes it in an ordinary block of code, for you to run.
* **The model tries its own programs.** When you ask for a program, such as a calculator, a game or a tool, the model writes it for you and then runs its functions once with a few examples in its closed place, so it sees whether
  they work before it finishes the answer. The program that tries knows what the blocks of the answer define.
* **Files from programs.** A program in Python can write files with `open()`: they come to you with one click, and a folder of them as a `.zip`. Ask for a project "as a zip" and you get the archive. `saveFile('project.zip', {'main.py': …, 'README.md': …})` makes the archive of a whole
  project, and any other kind of file can be given as text or bytes, so the model can pack, convert and compress files with the standard library of Python. The files that you attach are in the folder of
  the program as they came, archives, documents and pictures too, up to 50 MB in all.
* A program in Python that holds a text with blocks of code, such as the README of a project, is no longer cut at the first line with three backticks.
* An answer that stops in the middle of its program goes on from there. A site that you want "in a zip" comes as an archive of its files.
* **No thinking before the answer, for now.** Models went round in circles in their thoughts. Until they can do better, nobody turns thoughts on, and the button and the setting are gone. Models that always think, such as
  gpt-oss, think briefly, and the engine ends their thoughts as soon as they repeat themselves.

## 4.0.6

* **Your picture in the profile.** A click on the round face in your profile chooses a picture, or drop one on it. It is cut to a square and stays on this computer with the rest of the profile, below the chats too. *Remove the picture* brings
  the letter back.
* **Previews as on a telephone, a tablet and a computer.** A page that the model writes is shown whole on a telephone (390 × 844) and on a tablet (820 × 1180), in a frame like theirs, and on a computer in a browser window. Below
  each, its size and how much it is reduced. On a telephone the page fills the width and begins as on a telephone. *Large* shows it at the height of the window.
* **What the model searches on the internet.** A small dropdown above the answer shows the searches and the pages that are being read, one by one: read, being read, or not reachable. Afterwards it lists the sources with their links,
  and *The texts it has read* shows what the model got from them. [More](docs/server.md#the-internet)
* **Clearer code.** Blocks of code have a header with the name of the language (Python, JavaScript, Bash…), numbers for the lines from four lines on, which errors of programs name, a button that wraps long lines, names of functions in
  a colour of their own, and a thin scrollbar.
* **Narrow windows.** Below 1000 pixels the chats cover the page when they are opened, so the conversation keeps its width. In a window as narrow as a telephone the dialogs fill it, code has smaller letters, and the buttons below
  the messages are always there where nothing can point at them.

## 4.0.5

* **Programs in Python.** The model can now calculate with programs in Python as well as in JavaScript, and does so when you ask for Python. It is the real Python 3.14, with its whole standard library, in the same closed place as the
  programs in JavaScript: without the network, without your files and chats, and for at most 10 seconds. It has the same functions for tables, charts and files, and opens the attached text and CSV files with `open()`. It comes the
  first time that it is needed, 13.5 MB from where its makers put it, and only if its checksums are right. After that it needs no network, and a program begins in about a second. Code blocks in Python get the button *Run*, too.
  [More](docs/server.md#programs-and-charts)
* **No button for programs any more.** The model may write and run a program for every question, when it needs exact numbers, without the button `</>`.
* The window *About* has the logo in the middle. While a new version is downloaded, a green bar at its bottom shows how far it is, and how many MB have come.
* Whoever asks for a calculator or a leaflet "in html" gets a page to use, too.

## 4.0.4

* **Thoughts that go round in circles come to an end.** With *in depth*, *programs* and the *internet* all switched on, Qwen4 could think about a site without ever writing it: "Let me write the code now. I'll write the full file.", over and
  over, for up to 8,000 tokens. Now the engine sees when thoughts bring nothing new, ends them, and the model writes its answer. An answer that repeats itself without an end is stopped, too, and says so.
* **"Answer now"**: while a model thinks, a click ends its thoughts, and the answer begins with what it has thought so far. For pages and games it does not write the whole code in its thoughts first any more.
* **Sites that look well made.** Whoever asks for a site gets one page in one piece. The model writes the contents, and ZeroDRAM brings the style: eight sets of colours, four kinds of letters, a layout for computers and telephones, and small
  drawings that fit the subject. The saved file is complete. The model gets a short instruction for exactly that, and neither the one for programs nor pages from the internet, unless somebody asks for a search.
* **A new preview for them**, like a small browser: the page as wide as on a computer, on a tablet or on a telephone, and large with one click. It grows while the model writes. What a page would load from the internet is replaced by
  drawings in its colours and by fonts of your computer, until you allow it. Until now it was squeezed into the width of the chat, with broken pictures. [More](docs/server.md#the-chat)
* **A profile with your own instructions.** A click on your name below the chats opens it: what the model shall know about you, how you want the answers, and instructions in your own words, for all chats. You can read there what the model gets.
  Six colours, larger letters, another typeface and wider text are there, too, and all chats can be saved into one file and read again on another computer. [More](docs/server.md#your-profile)

## 4.0.3

* **ZeroDRAM updates itself.** When there is a newer version, a card beside the chats says so. One click loads it, compares it with its checksum, tries it, puts it in the place of the old one and starts it, on Macs, Windows and Linux. The chats, the
  settings, the models and a message that is not sent yet stay where they are. If something goes wrong, the old version stays as it was. In the terminal: `zerodram update`, and `zerodram update --check` only looks.
* The page looks for newer versions once a day: it asks GitHub for the number of the newest one, and for nothing else. A click on the version number below the chats leads to the switch for this. `ZERODRAM_FROM=` (empty) forbids it for a whole
  computer. [How it works](docs/terminal.md#newer-versions)

## 4.0.2

* **Answers without an end.** At first nothing limits their length but the room of the conversation, up to a million tokens with Qwen4 35B. A limit that was set in an earlier version, and maybe forgotten, is taken back once. Whoever
  wants one can set it in the settings, and an answer that has reached it can go on without it.
* **Every file can be seen in the chat before you save it**: Word documents and PDFs as a page that grows while the model writes, presentations as slides, Excel and CSV files as sheets with the results of their formulas, pictures, web
  pages, and texts. [More](docs/server.md#documents)
* "Write a document about ..." now makes a Word document, without its name. What you say about it afterwards, such as "longer" or "add a chapter", gives the whole document anew.
* **Go up while the model writes.** Slow scrolling was pulled back to the end again and again, up to 20 times a second. Now the page stays where you are, and a button leads back to the end.
* A long program that is being written costs the page a third of the time or less, and about a twentieth if it is folded. The end of an answer with 60,000 letters is drawn in 1 ms instead of 8.
* Excel files have the results of the usual formulas inside. So previews on the telephone and in the Finder show them, too.
* A name that a program misspells does not stop it, but leaves a column empty or without numbers. Now the model is told so, and corrects it. A file that it has made once more is shown once.
* Repaired: whole numbers of 16 digits, such as 2^53 - 1, had a wrong last digit where a program printed them. Sums such as 68065.37999999999 get into tables and files as 68065.38. A search on the internet that had found nothing said that a file has no text. Lists that a program saved as `.json` or `.txt` became tables. A decimal comma in a formula, such as `=B2*0,22`, got into the Excel file, where it has to be a point.

## 4.0.1

* **On Windows a program like any other.** `ZeroDRAM.exe` opens the chat in a window of its own, at once and without a black window with text, and ends when that window is closed. It has an icon now. The program for the terminal is
  `terminal\zerodram.exe`. Chats from 4.0.0 on Windows have stayed in the browser Edge: a double click on `terminal\zerodram.exe` shows them.
* **Installed with one line on Windows, too**, in PowerShell: `irm https://raw.githubusercontent.com/zerodram/zerodram/main/install.ps1 | iex`. It checks what it loads, makes an entry in the start menu, and Windows does not warn.
* Every package for Windows is checked with Microsoft Defender before it is published.
* On Windows with a processor without AVX2 the program says so. Until now it ended without a word.
* Quicker there: the first two seconds of every start were lost with waiting for nobody.
* Repaired: before the first download the page did not say how much room is free on the disk.

## 4.0.0

* **Runs on Windows**, with a program to double-click: the same engine, and the same chat in the browser. PDF files, scanned pages and pictures are read with what Windows 10 and 11 have inside. On GitHub's computers with 16 GB of memory and 4 threads
  gpt-oss 20B fast writes 18 to 23 tokens per second there, and Qwen4 35B 10. [All measurements](docs/results.md#windows-and-linux)
* **Opens GGUF files as they are.** Whoever has gpt-oss, Qwen3 30B or Coder, or a Qwen3 without experts for llama.cpp, Ollama or LM Studio can use the same file here: `zerodram chat MODEL.gguf`, or *Open a GGUF file* in the
  app. Nothing is converted or copied, and the memory limit works as with our own files. A file of Qwen3 30B with 18.6 GB writes 26 tokens per second on a MacBook Air with 16 GB. [Which files, how fast, and how it works](docs/gguf.md).
* **Makes documents.** Ask for a Word document, an Excel table, a presentation or a PDF, and there is a file below the answer. Every other answer can be saved like this, too. Formulas stay formulas. [More](docs/server.md#documents)
* **Calculates instead of guessing.** For tables, charts and exact numbers the model writes a small program, reads what it prints and goes on. The programs run apart from everything, without the network and without your files. [More](docs/server.md#programs-and-charts)
* **Exact answers about hundreds of files.** For a sum, a list or a count the program of the model goes through all of them, from the first line to the last. A ZIP file with 298 invoices of two different layouts and two letters: the total was right to the cent, after 17 to 34 seconds. If some files
  do not fit, the model gets to know where, and corrects its program. [Large files and many of them](docs/server.md#files)
* **On Linux and Windows the memory limit follows what is free.** Half of the memory belongs to the engine; what is beyond that it takes as long as nobody else needs it, and gives it back within a tenth of a second. On a computer with 8 GB gpt-oss 20B fast
  writes 9 tokens per second in place of 1, and Qwen4 35B 10 in place of 4. The limits of containers count as well.
* **Faster on Intel and AMD.** The program asks the memory for the next weights a little ahead of time: 8 to 12% more tokens per second on the servers with Intel processors and with the newest ones of AMD (Zen 5) that we could measure. Older AMD processors do that well enough by themselves.
* **Quicker while you use the Mac.** The model shares the memory with your browser and everything else. Until now it gave back more than a gigabyte as soon as another program needed some, and
  waited long before it took it again. Now it looks ten times a second, gives back only what is missing, and takes what is free at once. Beside a program that works like a browser with twelve tabs, gpt-oss 20B fast
  writes 26 tokens per second instead of 18, and Qwen4 35B 33 instead of 20. The first word comes 0.3 to 0.4 seconds sooner. [Measurements](docs/results.md#beside-a-busy-program), [how it works](docs/large.md#experts-on-demand).
* **Fewer words get lost.** The small file that says which words are likely ([how](docs/selection.md#likely-words-without-the-whole-table)) has a better rule: of 3,354 choices of gpt-oss 20B two now miss a word that could have been drawn, before it was ten. The files are the same.
* **A model without this small file makes it by itself**, from the first 1,024 words that it writes.
* **Installed with one line** on a Mac and on Linux: `curl -fsSL https://raw.githubusercontent.com/zerodram/zerodram/main/install.sh | sh`. It checks what it loads, and the same line renews it.
* The packages are built in public, by GitHub, from the source that you see, and each has a certificate: `gh attestation verify FILE --repo zerodram/zerodram`.
* The project has moved to [github.com/zerodram/zerodram](https://github.com/zerodram/zerodram), and the models to [huggingface.co/zerodram](https://huggingface.co/zerodram). The app for the Mac has a new identifier. Your chats and settings move with it when you open it for the first time.
* `zerodram info` tells the bits per weight and the size of the table of n-grams apart: with Qwen4 35B 3.17 bits, and 3.9 GB for the table.
* Repaired: `--disk N` did not free the room that it promised on a Mac if the file had just been loaded. A request that is too large got no answer at all from time to time, now it gets the reason.

## 3.8.2

* **New in the list of models: gpt-oss 20B fast**, 10.5 GB in place of 11.5. On a MacBook Air with 16 GB it writes 49 tokens per second where the exact file writes 40, since nearly all of it fits into the memory. 681 of its 768 experts are those of OpenAI, bit by bit,
  and the 87 that are rarely asked have fewer bits. We let both files write 120 small programs and ran them: 118 and 120 were right. Of 40 calculations 38 and 36 were.
* An earlier file with the same name wrote wrong programs, so 3.8.1 had left it out ([what went wrong](docs/large.md#a-lighter-file-and-why-its-first-version-could-not-program)). Whoever has loaded it from Hugging Face by hand should load the new one: it has 10,544,218,112 bytes.
* **After a change of the model the first answer comes sooner.** macOS cannot know that nobody wants the pages of a closed model any more. So 9 GB of them stayed in memory, and the next model had to fight for its place. Now they go at once:
  4 seconds after gpt-oss 20B fast was opened in place of Qwen4, an answer of 150 tokens takes 3 seconds, and it was 9 to 33. In the other direction it is 5 to 6 instead of 8 to 23.
* **The Mac stays quicker beside a model.** When you quit the app or stop the server, their memory is free at once. And while a model waits for the next question, it gives memory back at the first sign that another program needs some: when one took 3 GB,
  macOS had to pack 0.9 GB instead of 5.2. The next answer then takes about a second longer. [Measurements](docs/results.md#other-programs).

## 3.8.1

* **Qwen4 writes 11 to 24% faster**: 42 tokens per second instead of 34 with eight questions one after the other in the app's server, automatic power, no fan, and 42 instead of 37.5 with eight others. The answers are the same, word for word. It comes from many small things:
  * To choose a word, a program looks at all 248,320 of them. A small file beside the model now says which ones have a chance: 0.5 milliseconds instead of 3. The scores of these words come from
    the same table as before, so nothing else changes. [How it works](docs/selection.md).
  * The threads wait less for each other between the steps of a pass, and nothing is read twice.
  * A guess costs less, as the network that guesses finds likely words with the same small file.
  * If the computer has memory that nobody uses, the experts take some of it, and give it back at the first sign that another program needs it.
* **Long answers slow down less.** Qwen4 wrote 1,500 tokens near 60 °C with 39 tokens per second in the first ten seconds and 27 to 30 after that. In version 3.6.1 it was 33 and about 20.
* **The first word is there 0.1 to 0.3 seconds after Enter**, before it was 0.3 to 1.3. The model reads your question word by word while you write it. If you pause at its end, it takes a twentieth of a second.
* **gpt-oss 20B: 34 tokens per second instead of 28** with a limit of 8 GB and eight questions one after the other. It chooses words with a small file like the one of Qwen4, and the threads wait less for each other. It also takes some of the memory that nobody uses.
* **Swift Qwen4**: UkisAI has trained Qwen4 further so that it needs fewer words for its thoughts. This changes only a few matrices, each by the product of two thin ones, so the file has 51 megabytes and uses the one of Qwen4.
  In 12 questions with thoughts both models had all 12 right, and this one thought 21% less and was done 18% sooner. [The format](docs/format.md#a-model-that-is-another-one-plus-little) is for all models that somebody trains that way.
* **A question about a long text in another language** gets its first word sooner. The page looks for other words for it while you are still writing: after 6 seconds instead of 8.5 with an English book of 250 pages and an Italian question.
* A request to the server whose beginning is just being read by another one waits for that instead of reading it again.
* **Not in the app yet, a network that guesses for gpt-oss.** The engine can use DFlare by Tencent, which fills up to three places at once. 3 of 4 first guesses are right, where the text written before gave at most 4 of 10. But it reads so much for every guess that
  answers take as long as without it. [What it costs](docs/scout.md#what-it-costs-and-what-it-brings).
* **Not in the app, a lighter gpt-oss** with 8.5 GB and 64 tokens per second. It talks well, but of 16 small programs it wrote 4 that work, and the exact file 16. [What went wrong](docs/large.md#a-lighter-file-and-why-its-first-version-could-not-program).
* The two SmolLM2 are no longer in the list of the app. Their files stay on Hugging Face.

## 3.8.0

* **Conversations of a million tokens with Qwen4**, about 1,900 pages, four times as many as before, with the same weight file and in the same memory. Only the index of a long conversation stays in memory, 0.5
  kilobytes for a token instead of 11. The keys and values lie in an encrypted file, and a token reads the few hundred pages that it needs.
  [How it works](docs/architecture.md#9-a-million-tokens-the-old-part-in-a-file-page-by-page), [results](docs/results.md#long-texts).
* **Long chats are back at once.** A reading that was saved only names the files of its conversation, so nothing is written or read twice: a chat of 139,520 tokens answers 0.95 seconds after a restart
  of the program, and saving it takes 70 megabytes of the disk instead of 1.5 gigabytes. Readings of 3.7 still open.
* **Long texts are read faster**: the search in what came before uses the matrix unit of the processor, and a sample says what a good score is before the search begins.
* **Little memory, long chats**: with a limit of 2 GB a conversation can have 28,640 tokens instead of 10,784, with 3 GB 483,296 instead of 74,528, and from 4 GB on a million.
* **It finds more in very long texts.** With so much to look at, a model overlooks things: asked for a sentence that was hidden in 1,045,000 tokens, Qwen4 said that there was none. So in files with more than about 80,000
  tokens the passages that have most to do with a question stand beside it once more, although the model has read them. The search for passages compares whole words besides their beginnings, puts words first that
  occur only once or twice, and asks the model for other words if the question is in another language than the text.
* **Corrected: questions that were taken for the wish for a summary.** "Explain the Williamson synthesis" in Italian has the word *sintesi*, which also means summary, and the chat page began to summarise all 229 pages
  of a file, part by part. In the same way "translation of mRNA" began a translation, and "answer these questions" asked for new ones. And whoever wanted "a summary
  in three sentences" got a long one, part by part. The new rules were written with 301 sentences. Of 40 others, chosen after that, the old rules have 14 wrong, the new ones none.
* **Thoughts on, thoughts off, and nothing is read again.** The first words of a prompt tell Qwen4 whether it shall think, so whoever changed that in the middle of a chat had all of it read once more, minutes for a long
  document. Now a chat keeps the beginning that it was read with. 16 questions with known answers got 16 right answers in both cases, with thoughts and without. For the server: `"reread": false`.
* The button that has a whole book read says how long that takes, and what has been read of it is kept on the disk from time to time, so that nothing has to be read twice after a break.
* `--tied`, which the app uses, keeps up to 12 gigabytes of saved readings instead of 4. What is new takes at most a fifth of the free disk, and 2 gigabytes always stay free.

## 3.7.0

* **Qwen4 sees pictures**: photos, charts, drawings, screens and handwriting, in the chat, on the command line (`--image FILE`) and through the server (`image_url`). Its part for pictures is a small file
  beside the model, 287 MB instead of 893. In a test with small print it makes as few mistakes as the original. A MacBook Air looks at a picture for 0.7 to 3 seconds, while you write the question, and the
  memory limit stays what it was: the layers of this part come from the file one after the other, and nothing of them stays in memory. The page loads the file with a click for those who have the model
  already. [Pictures](docs/server.md#pictures), [results](docs/results.md#pictures), [how it was made](docs/large.md).
* **Figures in a PDF.** A question about a figure, or about "page 5", brings the page itself as a picture, not only its text. With a scientific PDF of 198 MB and 229 pages the answer begins after 4.7
  seconds. After other answers a click on *Look at the figures, too* does the same.
* **Only as many tokens as the details of a picture need**: 256 for most photos, up to 1,024 for a screen full of small print. The text that was recognised comes along if letters are too small for the model.
* Corrected: **short thoughts had no end.** The engine did not see that they had begun, so their limit was never applied: a riddle could take a minute of thoughts before the first word of the answer.
  And if the model ended its message inside of its thoughts there was no answer at all. Now the answer always comes. The limit is 500 tokens instead of 1,000: in a test with 26 questions as many answers
  are right, 25, and they begin after 10 seconds on average instead of 17.
* **The words flow.** They came in small heaps, `**` and `$` were seen for a moment and then jumped, and a table or a formula was missing until its end was there. Now the page shows an answer in
  even steps, up to 30 times per second, and always as it will look: tables grow cell by cell, formulas sign by sign. In a chat with 400 messages a new one appears after 4 ms instead of 190, as those
  that have not changed stay.
* **Formulas of chemists, and many more signs**: arrows with the conditions of a reaction above and below, equilibria, `\ce{...}`, braces, boxes, and some 150 other commands. One of them that the page did not
  know turned the whole formula into code. Now only its name is left.
* **Two more threads for the last two cores** of Macs with an Apple chip, in the class of long tasks, where every other program comes first: a pass takes 7% less time and 6% less energy. On a cool
  MacBook Air answers of 150 to 300 tokens come with 40 to 46 tokens per second, before it was 38 to 45. Long answers still have the 21 to 29 per second that a fanless computer can keep up near 60 °C.
* Corrected: a question with the number of a page, "explain page 5", often did not bring this page to the model.
* **Fewer words in other alphabets by mistake.** Models that know many languages sometimes put a Chinese word into a sentence in another language. The page now takes letters of a script that is new in the chat
  only where the model is sure of them, `"foreign": false` for the server.

## 3.6.1

* **Files are there at once, and nobody waits for the last page.** The page keeps the pages of a file apart, the model reads ahead while you write, and a question gets
  what has been read and the passages that it needs. With a scientific PDF of 198 MB and 229 pages the answer begins after 4 seconds instead of 14 on a MacBook Air.
  Nine PDFs together take a question after 1.5 seconds. Going back to a long chat takes 0.3 seconds instead of 2.6. A summary or a translation of a whole document is done bit
  by bit, by itself. A short one, "in five points", begins after 10 seconds instead of 49 for 22 pages: the model gets the passages that say most, and a click answers again with all of the
  text. [How it works](docs/server.md#files).
* **Many more kinds of files**: ZIP and other archives, with all documents and pictures inside, whole folders, EPUB, notebooks, e-mails, Pages, Numbers and Keynote.
* **Scans in half the time again**: 64 pages in 8 seconds instead of 12 to 18. A quick look finds the pages that a question is about, and they come first. What was recognised
  stays, so the same scan is there at once the next time. macOS prepares its text recognition when the program starts, not when the first picture comes.
* **Qwen4 guesses its own next words.** Its network was made together with a layer for that. This is now a small file beside the model, 240 MB, trained further with the answers of the
  rounded model: three of four guesses are right, as many as with the original weights in 1.7 GB. The page loads it with a click for those who have the model already.
  The model checks every guess, so the answers are the same, bit for bit. With a limit of 8 GB a MacBook Air writes 36 tokens per second instead of 29, with
  6 GB 29 instead of 25, and with 4 GB or less, where the disk decides, about as many as before. `--no-scout` leaves it out. [How it was made](docs/large.md).
* **Another way to draw words** when the temperature is not zero: every token has dice of its own. The probabilities are the same, but models that guess and models that check agree more
  often. A seed gives another answer than in earlier versions.
* **Two tokens in one pass take a third longer than one**, before it was more than half as long again: their products stay in the registers of the core. That makes all guesses cheaper.
* **More words at the same temperature** where the heat decides: all cores now take the same step of power together. One of them in a higher class had raised the clock of all fast ones.
  A story of 1,500 tokens on a MacBook Air without a fan, at about 58 °C, comes with 21 to 23 tokens per second instead of 18, and a token takes 0.36 joules instead of 0.42 before the
  guesses. For the first ten seconds of an answer the engine has all of its power, and the hottest place of the chip reaches 70 to 75 °C.
* **It leaves other programs alone.** The buffer for experts grows only into memory that nobody needs, and gives some back as soon as the system packs pages of other programs. The
  limit is exact: with 8.59 GB the highest peak in our tests was 8.62, before it was 9.0.
* Texts of 700 to 2,000 tokens go to the neural engine, too: the processor takes the experts that few of the tokens want.
* The first question after the start waits less: the buffer begins with what is in memory already.
* Corrected: a download whose checksum was wrong could wait for ever.

## 3.6.0

* **Long texts are read on the neural engine** of Macs with an Apple chip (macOS 15 or newer), with all models of 8 billion weights or
  more. On a MacBook Air Qwen4 reads 26,600 tokens, about 50 pages, in 45 seconds instead of 159, with the chip near 60 °C, and gpt-oss in 67 instead of
  194. All of the text goes through one layer after the other, so every weight comes from the disk once, or in parts if the limit has no room for that. [How it
  works](docs/architecture.md#8-long-texts-one-sweep-on-the-neural-engine), [results](docs/results.md#long-texts). The bits are not those of the processor, but
  at least as close to exact numbers. `--no-neural` switches it off.
* **A text is read once.** What the model has understood of a long text goes to the disk, up to 4 GB: the next chat about it, or the same one on the next day,
  begins after 0.6 seconds. It goes when the chat is deleted. `--readings MB`, or a switch in the page.
* **Four times longer conversations with Qwen4**: 262,144 tokens, about 480 pages, with the same weight file.
* **The internet, for those who want it.** The globe below the text lets the model search with DuckDuckGo or Wikipedia and read the pages that it finds. The
  answer names its sources. It is off at first. [What leaves the computer](docs/server.md#the-internet).
* **Scans are read in half the time**: 22 pages in 3.7 seconds instead of 6.8, with a third of the work for the processor. The lines of a paragraph in a PDF
  become one paragraph again, which saves the model 3% of the tokens.
* **Read all of it**: a file with more than 60,000 tokens is still searched for passages, but a click gives all of it to the model.
* **Shorter thoughts**: a third shorter on average with Qwen4, and still the right answer to all 14 test questions. `--brief`, `reasoning_effort: low`, or
  *briefly* in the page.
* Several long texts that come at the same time are read one after the other instead of together on the processor.
* **More exact attention** for long texts with gpt-oss, Qwen3 and the models with 8 billion weights: it uses numbers of 16 bits where 8 are not enough.
* DeepSeek V4 reads a long text in one sweep over the file as well. By our measurements with a random model of its size that is several times as fast. The real
  model has not been tried with it.

## 3.3.0

* **gpt-oss-20b by OpenAI**, 20.9 billion weights in 11.5 GB. Its experts are those of the original, bit by bit, and in the answers of 16 conversations it
  predicts the texts as well as the original: the most likely token is the same for 97%. It thinks first or answers at once.
  With a limit of 8 GB it writes 31 tokens per second on a MacBook Air, with 6 GB 13. [Results](docs/results.md#gpt-oss-20b).
* **Its file can be made on any computer**, in minutes and without a GPU: `large/gptoss.py`. It should also work for gpt-oss-120b, but that has not
  been tried.
* **Answers are not cut any more.** The page had a limit of 4,096 tokens, and thoughts counted: long ones left nothing for the answer. Now there is no limit for
  the answer, and thoughts have one of their own. After 1,000 tokens, or 8,000 if you choose *in depth*, the engine ends them with the line, and the model answers.
  Programs say `thinking_budget`, on the command line it is `--thoughts`.
* **No emojis**, unless you write or ask for one: where the model wants an emoji, the best other token follows. A switch in the settings brings them back.
  Programs say `"emoji": false`, on the command line it is `--no-emoji`.
* `run` and `chat` have no limit of 1,024 tokens any more, except with `--raw`.
* **Forecasts learn from their errors with all models that have experts**, now also with Qwen3-30B and gpt-oss. gpt-oss then
  reads 46% less from the disk with 8 GB and 31% less with 6 GB. Its answers come 4 to 6% faster. Qwen3-30B has not been measured again.
* `bench/open.py --pause` waits between the questions, so a computer without a fan does not get hot.
* Corrected: if a lighter copy was interrupted between its last byte and its new name, the program crashed when it should go on.
* Corrected: on computers with an Intel or AMD processor the program could stop for ever in the middle of an answer. Two threads missed each other when one began
  to wait at the very moment in which the other one was done. That was rare: one of 200 runs of a test that does nothing but change threads, on a
  busy computer.

## 3.2.0

* **DeepSeek V4 in 104 instead of 114 GB,** with the same weights and the same answers: `zerodram get deepseek-v4-flash --light 104000`, or a click in the
  list of models. Your computer packs its experts better while they arrive.
* **Still lighter copies**, for experiments: `zerodram get NAME --light MB --for it,en,code` rounds the experts again that the chosen kinds of texts hardly
  ask for, while the original comes from the network. That costs more quality than we had hoped, so the page does not offer it.
  [What it costs](docs/large.md#lighter-copies).
* **A cool Mac without pauses.** `--power auto` keeps the hottest place of the chip at 58 °C, `cool` at 52: the engine asks the sensors, measures its own
  power, and uses as many fast and slow cores as that allows. The app does so by itself on a notebook. On a MacBook Air without a fan Qwen4 then
  writes 26 tokens per second at first and 17.6 on average over two minutes, never above 58 °C; at full power it is 30 at 76 °C. The answers are the
  same, bit for bit. [Power and heat](docs/results.md#power-and-heat).
* **Threads that wait for each other let their cores sleep.** That saves 9% of the energy, at the same speed.
* **It gets to know what you do.** A small file next to a model remembers how often this computer has used every expert, and nothing about the texts. The
  experts of your own subjects are in memory first: with 8 GB the first word of Qwen4 comes after 0.96 instead of 1.30 seconds. With 4 or
  5 GB there is hardly a difference.
* **The engine wastes less time.** Its threads wait less for each other: with 8 GB one pass of Qwen4 takes 27.5 instead of 30.3 milliseconds, and the
  choice of the token 3.7 instead of 3.9.
* **Forecasts learn from their errors.** Every layer finds out by how much its forecasts of the next experts usually miss, corrects them, and
  reads early only what is sure enough. With 4 GB Qwen4 reads 14% less from the disk, at the same speed.
* **A complete model can give back room on the disk.** With `get NAME --disk MB`, or in the page, the experts that are used least leave the disk. They
  come back from the network when an answer needs them.
* **Packed experts.** The same weights in 8 to 11% fewer bytes, without changing any: `python -m zerodram repack`, both ways. Expert by expert the engine
  unpacks them while the rest is on its way from the disk. For DeepSeek V4 and on slow disks that is a gain. Qwen4 on a Mac does not get faster by it, so its
  file stays as it is.
* **NVIDIA GPUs help with Qwen4 and DeepSeek V4.** The experts that are used most stay on the card and are computed there, and only their inputs and results
  travel. When all that a token needs is at hand, an L4 with 12 GB for experts brings a token of DeepSeek V4 from 197 to 144 milliseconds. Otherwise the
  room on the card counts like more memory. The answers are the same, bit for bit.
* **Downloads wait for the network.** When it is away for some minutes, a download goes on by itself afterwards, also while a model is used that
  is not complete yet.
* **A preview of pages and pictures.** Next to HTML and SVG in an answer there is a button that shows the result, in a frame that can reach neither the
  chat nor the network.
* `bench/power.py` and `bench/heat.m` measure energy, speed and temperature, for everybody with a Mac.

## 3.1.0

* **Chats never get full.** When a chat has used 70% of its room, the model writes notes about the old messages, by itself and while nobody
  waits. Then it goes on with the notes and the last messages. What a question needs of the old messages, or of the files among them, comes
  back word for word. You still see everything, can read the notes, and can undo it. In a chat that was not used to tune this, Qwen4 35B
  then answered 27 of 28 questions about names, numbers and decisions right, and 28 with the whole chat, see
  [server.md](docs/server.md#long-chats).
* **What takes the room.** A ring below the text shows how full the chat is. Behind it are the tokens of the instructions, the notes, the
  files, your messages and the answers, a button to compress at once, and at how much the page does it by itself, or never.
* **Messages wait in line.** What you send while an answer is being written goes to the model afterwards.
* **Qwen4 reads long texts faster:** 4,131 tokens in 15.8 instead of 21.1 seconds with 8 GB, and in 20.6 instead of 23.2 with 4 GB. With 2 GB
  the disk decides, and little changes. The answers are the same, bit for bit. Experts are read two layers ahead, those
  that a text uses most stay in the buffer from one part of it to the next, and the rows of the table for word sequences are fetched before
  their turn. The attention scores four tokens at once, and on Apple chips from the M4 on the matrix unit also computes the recurrences.
* **Corrected:** Qwen4 sometimes read a whole chat again from the beginning, 7 to 17 seconds instead of 1 to 2. It happened after edited
  questions and other branches: of several conversations that begin alike the engine took the one with most in common, although that one
  could not go back to the place. `cached_tokens` now counts only what is really used again.
* **Corrected:** With a limit below 3 GB a long conversation of Qwen4 ended with an error after it had been read for minutes, because its
  states did not fit. Now the server knows how long one can be (12,384 tokens with 2 GB), says so at once, and the page compresses before.
* `POST /engine/tokens` counts the tokens of texts and conversations, for programs. `longest` in `GET /engine`: the longest conversation that
  the model and the memory allow.

## 3.0.1

* **Tables in the chat page.** A table right below a line of text, a list or a quote is a table now, no longer the text with its bars. Words and numbers in
  narrow columns are not broken in the middle any more; a table that needs more room can be moved sideways. The line under the last row is gone, which
  together with a rule below it looked like an empty row.

## 3.0.0

* **Qwen4-35B-A3B**, in 17.8 GB instead of 114: 76.9% of 489 questions, 77.7% for the original. With a limit of 8 GB it
  writes 21 to 25 tokens per second on a MacBook Air, 15 with 4 GB, 11 with 3 GB, 5.5 with 2 GB, and 1.5 with 1 GB.
* **DeepSeek-V4-Flash, 284 billion parameters**, in 114 GB instead of 167: 83.1% of right answers in an exam of 498 questions, 84.9% for the
  original. It ran with a limit of 4 GB, at 4.2 seconds for a token from a slow disk, and with the whole file in memory at 0.23 seconds.
* **An app for the Mac**, for Apple chips and Intel: `ZeroDRAM.app` has the engine, the chat page and a list of models inside. It downloads
  a model, goes on after an interruption, checks the file and opens it. [docs/server.md](docs/server.md) describes it. `zerodram get` does the
  same in a terminal, on Linux too, and `./app.sh` makes the app from the source.
* **Files.** Drop a PDF, a scan, a picture, or a document from Word, Excel, PowerPoint or LibreOffice on the page. The words are read out of
  it on this computer, with the text recognition of macOS or with Tesseract, and the page shows what the model gets to read.
* **Files that are longer than the conversation.** With every question go the passages that have most to do with it, and the page shows which
  ones. The model proposes more words to look for, also in the language of the file.
* **Answers read aloud** with the voices of the computer, and the address for other programs in the panel of the engine.
* **The models are on [Hugging Face](https://huggingface.co/zerodram)**, ready to use: Qwen4 35B, DeepSeek V4 Flash, Qwen3 30B, DeepSeek R1 8B,
  Nemotron Cascade 8B and SmolLM2.
* The library knows two more kinds of large files. Format 8 is for the layers of DeepSeek V4: short keys that are values at the same time,
  groups of older tokens, an index that chooses among them, four mixed states, and experts by table. Format 9 is for those of Qwen4:
  recurrences, an attention that chooses 2,048 tokens, and a table for the last two or three tokens. The arithmetic is as strict as everywhere:
  every processor, thread count and limit gives the same bits. `large/deepseek.py` and `large/qwen4.py` make such files from the published
  weights.
* **A model answers before its file is complete.** What is missing comes from the network when it is needed, and stays. On a disk that is
  too small for the file, a part of it is enough, slowly.
* **The first word comes sooner.** The model reads files and the chat while the question is still being written: with a document of 4,116
  tokens the first word came 0.3 seconds after the question instead of 16.5. And long prompts take less time: if the same document comes
  together with the question, it takes 13.6 seconds.
* **Qwen3-30B-A3B writes faster**: 30 to 40 tokens per second instead of 22 to 27 with a limit of 8 GB, measured in turns, 18 to 19 instead
  of 15 to 16 with 4 GB, 6.9 instead of 6.4 with 2 GB, and 2.9 instead of 2.5 with 1 GB. None of this changes a bit of the results:
  * Weights that stay in memory were multiplied in pieces of 512 KB, as if they came from the disk, and all threads waited for each
    other after every piece. Now neighbours are one piece, and the routers and the last matrix are split better, too.
  * The kernels for packed weights got one instruction in place of three for the bits that a block does not store. Small models profit
    most: with one thread the plain compact files need 21% less time for a token.
  * The part of the limit that long prompts need, up to 180 MB, holds experts as long as there is no long prompt. With 4 GB the disk has
    to read 11% less for a token.
  * After long texts the matrix unit of Apple chips does the attention of single tokens, too: 28 ms for a token after 4,096 others instead
    of 35.
  * On a Mac the experts in memory are pages of the file now, not copies. macOS keeps a third of its memory for such pages and packs the
    memory of programs instead, so with other programs open the engine often had much less than its limit, and got slower.
* **Backups, downloads and searches slow it down much less.** They fill the memory of a Mac with pages of files, and these pushed the
  experts out. Now the system holds the experts while the engine works. Next to a program that reads 2 GB per second, Qwen3-30B-A3B writes
  16 to 31 tokens per second with a limit of 8 GB, and version 2.1 wrote 2.2 to 2.4. If a program needs the memory itself, it still gets it.
* **The group in memory**, a new option for computers with little memory (`--prefer 1`, or the slider in the panel of the engine): a token takes
  the experts that are there already, unless another one is clearly better. With a limit of 4 GB Qwen3-30B-A3B writes 28 tokens per second
  like that instead of 19, and Qwen4-35B-A3B 21 instead of 15. This changes the answers a bit, so it is off at
  first. [docs/large.md](docs/large.md#the-group-in-memory)
* An answer that was cut off can go on (`continue_final_message`), and the page has a button for it. `max_tokens: 0` only reads a prompt.
* The number `process` contains the pages of the weight file that the engine keeps in memory, which a Mac does not count for a process.
* **Fixed:** when the model was changed while answers were being written, the server could free the old one a moment too early.

## 2.1.0

* **A chat page** inside of the program: `zerodram serve … --open`. It shows the engine at work, with a map of the experts in memory, and
  changes the memory limit and the model while it runs. Up to four answers at once share the work, answers and questions can branch, and
  thoughts, code, tables and formulas are shown as such. It needs no network, and conversations stay in the browser.
  [docs/server.md](docs/server.md) describes the page and the server.
* **Fixed: on a Mac, large models took more memory than `--memory` allows.** The engine gave back the memory of experts that had to
  leave, but macOS kept it without counting it for the process. After three answers with a limit of 2 GB the program reported 1.8 GB,
  and the computer missed 8.3 GB. With 8 GB it ran out of memory after some answers and got slower. Now this memory really returns:
  1.7 GB are missing with a limit of 2 GB, and at most 7.4 GB with 8. Small models and Linux did not have this problem.
* **Other programs come first.** When the system runs short of memory, the buffer for experts gives a part back, and it grows again when
  there is room. The limit is still the upper end.
* **Models and limits can be changed without a new start**, with the page or with `POST /engine`. `zerodram serve` also takes a folder.
* **DeepSeek-R1-0528-Qwen3-8B and Nemotron-Cascade-8B by NVIDIA**, two models that think before they answer, in 3.6 and 4.3 GB
  instead of 16.4. Their chat formats and longer positions (YaRN) are parts of the files.
* **Thoughts.** The terminal shows them in grey, the server sends them as `reasoning_content`. For models that leave the choice there are
  `--think` and `reasoning_effort`.
* **A head start.** While nobody asks anything, the engine reads the experts ahead that most texts need. The weight files of large models
  say how often each one is used (format 7). Files of 2.0 still work, without this.
* The server reports how far it is with a long prompt, and what an answer took.
* **Fixed: the compressor rounded small scales too much.** The files keep the scales of the inputs and of the columns in half precision.
  It has few steps for numbers below 0.00006, and real models have many of those. Now a common factor brings them into the range where
  half precision is exact. The format and the engine are the same, files that are made again are better: the divergence from the original
  falls from 0.122 to 0.096 for DeepSeek-R1-0528-Qwen3-8B, from 0.275 to 0.169 for Nemotron-Cascade-8B, and from 0.055 to 0.054 for
  Qwen3-30B-A3B.
* **The compressor for large models** also takes models without experts that have a few tokens with very large states, like the first
  one of a text: the error of a token counts in proportion to its state. A matrix whose numbers leave the range is rounded again with
  larger steps.

## 2.0.0

* **Large models.** The engine runs Qwen3-30B-A3B-Instruct, a model with 30 billion parameters, from a file of 10.7 GB, and with
  `--memory` in much less memory than that: 200 MB is enough, with 4 GB it writes 15.3 tokens per second on a
  MacBook Air M4. Most of these parameters belong to experts, of which a token needs few. They are read from the disk
  when a token needs them, the next ones are foreseen, and the memory goes to those that are used most. Models of the
  same family without experts work, too. [docs/large.md](docs/large.md) explains it.
* **A file format for one to three bits per weight** (kind 2). Every block of 128 weights has a width and a step of its own, or is not
  stored at all. Existing files keep their format and their results.
* **NVIDIA GPUs** (`--gpu`), for large models. The weights stay packed in the memory of the GPU, `--gpu-memory` limits it, and the
  results have the same bits as those of the CPU.
* **x86-64.** The engine runs on processors with AVX2, and faster on those with AVX-VNNI or AVX-512. The bits are those of arm64.
* `--skip X` leaves out experts whose share of the result is below X. This is faster and the only option that changes answers.
* The tokenizer and the chat format of Qwen.
* With `--memory` the conversations of large models stay in memory while the limit has room for them, in place of the experts that are
  used least.
* Without `--memory`, a file that is larger than half of the memory of the computer gets a limit of that half.
* The structure of `zd_info` has more numbers, so programs that use the C interface must be compiled again.

## 1.1.0

* **Guesses form a tree.** A pass can check alternatives for the next tokens and what follows each of them. The rows of a pass see
  only their own way, and one way is kept without another pass (`zd_run_tree` and `zd_keep` in C, `Session.tree` and `Session.keep` in
  Python).
* The table of likely next tokens knows up to four tokens for a context. The format of the file is the same: tables of 1.0 work, but
  a new one guesses more often right. If a memory limit leaves room for the table, it stays in memory. With the smallest limit the
  tree and this table save 8% to 18% of the passes. Answers do not change.
* **Less memory.** The selection of the token keeps far fewer candidates, and a pass keeps its buffers and copies nothing.
* **Threads suit processors with fast and slow cores.** A step waits for its blocks instead of its threads, and slow cores leave the
  last blocks to fast ones. More than four threads now help, also while other programs are busy. The number of threads follows from the
  computer and the memory limit, unless `--threads` gives one.
* **The right number of guesses.** The scheduler also counts the time for the choice of a token. In memory it looks a row up only
  when it needs or expects to need it, and starts with an estimate for passes that it has not measured yet. A draft model writes only
  where that is faster than the other guesses.
* **Faster.** Softmax, normalisation and the matrix kernels of compact files need fewer steps, and without a limit a pass takes up to
  1,024 tokens of a prompt. The last bits of the results of compact files differ from 1.0, their quality is the same. Results of
  exact files do not change.
* Together, measured with the eight files in `docs/results.md`: whole answers come 18% to 47% faster than from 1.0.0 without a limit,
  and 12% to 25% faster with the smallest one, with 3% to 21% less memory at the peak.
* `bench/` measures disk reads and the energy of the processor cores, and compares speed, memory and quality with llama.cpp.
* `run --json` and the report of the server count the guesses of the draft model separately.
* The library can be found by programs that link to it on macOS: its name was a relative path.
* Linux: the tests pass with GCC and Clang, the results are those of macOS bit for bit (`bench/bits.py` prints a digest), and files open
  15 times faster than before, because the checksum uses the instructions of the CPU there, too. With a limit the program knows its peak.
* The tests compare the sampling with a second implementation of its rules.

## 1.0.0

* **Conversations of exact files take less than half the memory.** Their cache keeps the integers behind the keys and values, with the
  bits they need, instead of FP32 numbers. Nothing is lost: all results are the same bits. With `--memory` this cache also leaves
  memory for the encrypted temporary file, which only compact files could do before.
* **A table of likely next tokens** can be a part of the weight file (`python -m zerodram guesses`). A model makes it alone, from text that
  it writes itself. It costs no memory and saves about a quarter of the passes for new text. Answers do not change.
* Passes with two to eight tokens and the selection for up to four use packed weights too. They were up to two times slower before, and
  guesses make them frequent.
* Weight file format 5: the numbers of a panel lie next to its weights and are read with them, so less of the file stays in memory.
* `python -m zerodram repack` turns the two storages of a compact file into each other. `samples` lets a model write its own
  calibration chats, including the questions. `tools/make.sh` makes all weight files from public sources, with checksums.
* Repaired: `python -m zerodram convert` stopped with a TypeError in 0.9.9 when a name was given.
* Repaired: the base of the rotary embedding was an option with the value of the small models. It now comes from the source file.
* All code was formatted and rewritten in plain steps. The documents describe the present state.

## 0.9.9

* **Compact files**: integers with a step in proportion to the harm of their error, error feedback, and a trellis code. The 135M model
  takes 65 MB instead of 135 MB and is closer to the original than the INT8 export.
* **`--memory`**: weights that do not fit are read again in every pass; conversations go to an encrypted temporary file.
* **One program without dependencies**: chat, single answers, an OpenAI-style server, measurements. A weight file is one file with
  checksum and tokenizer.
* A pass unpacks one panel of 32 columns per thread instead of half a layer. The working space no longer depends on the size of a
  layer: for the shape of a 1.7B model 58 MB became less than 2 MB.
* `--draft MODEL`: a small model writes ahead and the large one checks many tokens in one pass. Both use the same random numbers, so
  the small one is right more often, also with a temperature.
* The number of guesses follows from the measured time of passes.

## 0.9.8

A new engine and a new weight file, as a library. Results are those of 0.9.7, bit for bit.

* Every block of 4 × 32 weights is stored with the bits that it needs and unpacked just before its use.
* All rows of a prompt share the steps of a layer, up to 512 at a time.
* Certified selection: the best tokens without computing 49,152 scores, proven equal to the full evaluation.
* Results of a token do not depend on how a prompt is split or on the company in a pass (`ZD_ROW`), or are those of the original export
  with one scale for the whole prompt (`ZD_PROMPT`).

Versions up to 0.9.7 were research code with a macOS application and are not a part of this repository.
