# How it works

The program runs language models of the Llama and Qwen type. Three things take memory: the weights, the conversations and the working
space. Each has its own answer here. Models with experts, and GPUs, have a page of their own: [large.md](large.md).

## 1. Weights: multiplied while they are packed

A weight file is a sequence of blocks of 4 inputs × 32 outputs ([format.md](format.md)). For the next token, and for up to eight
tokens at once, a block is decoded into registers and multiplied right away, so an unpacked copy of a matrix never exists. For
prompts and for many conversations at once a pass has more rows. Then every thread unpacks one panel of 32 columns (49 KB for
135M), multiplies it with all rows and forgets it. The working space therefore depends on the number of rows, not on the size of a
layer: a layer of a model with 1.7 billion parameters would need 58 MB in unpacked form, one panel of it 262 KB.

There are kernels for several kinds of processors: portable ones, NEON with dot products, SME2 for the matrix unit of newer Apple
chips, and for x86-64 AVX2, AVX-VNNI and AVX-512. The program takes the best ones that the processor has. All arithmetic on
activations is integer until a fixed FP32 step at the end of each product, so all of them, any number of threads, any split of a
prompt, and any company in a batch give the same bits. Everything else is written once, with the vector instructions of 64-bit ARM;
for x86-64 the header `x86.hpp` makes these from its own.

Without a limit the file is mapped. The system then owns those pages: it shares them between processes and drops them when memory
is short, because they can be read again from the file.

## 2. Weights that do not fit: read again in every pass

With `--memory`, as many pieces of the file as the limit allows are held in memory. The rest is read again for every pass. A pass
uses the weights strictly in file order, so there is nothing to predict. Three threads read pieces of at most 512 KB ahead into
three slots (four if the limit leaves room), and a slot is free again as soon as its last block was multiplied. The reads bypass the
cache of the system, so the memory does not reappear somewhere else. The size of a piece matters: on the machine that we measured, a
pass took a quarter longer with pieces of 256 KB, and the disk was not faster with larger ones. Neighbours that stay in memory become
one piece, so the threads meet once for a matrix, and not after every 512 KB.

Every pass reads the whole rest of the file. This is why the size of the file matters twice, and why several tokens should share a
pass (see 5): one read of the weights then gives a token to each conversation, or several tokens to one. A prompt is processed with
128 to 1024 tokens per pass, depending on the limit.

## 3. Conversations: small and outside memory

A model remembers a conversation as keys and values, two sets of numbers for every token and layer. In FP32, as the original keeps
them, this is 46,080 bytes per token for the 135M model.

*Exact files* must not lose a bit. But every number of this cache is an integer, the sum that a matrix product gave, times a scale
that its row shares. So the engine stores the integers and the scale: 32 positions form a record, and every block of 4 dimensions ×
32 positions gets the number of bits that its largest integer needs, about 15 on average. That is less than half of FP32, and the numbers
that come back are the same bit for bit.

*Compact files* store 2 to 8 bits. Every group of 4 dimensions has its own width, chosen by what an error there does to the output.
Each row has one half precision scale. A token needs 7,920 bytes, 5.8 times less than FP32.

Attention decodes a small part of the cache at a time into a buffer that is used at once, so a long conversation is never unpacked
as a whole.

**Layers with a window.** Some models let most of their layers see only the last tokens: three of four layers of Muse Glimmer 1.5 see 2,048,
and every other layer of gpt-oss 128. They never look at older records again, so the memory of these goes back to the system. In a record of 32 positions
the layers that see everything come first, then those with a window, so the pages of the second part can be given back while the first part stays. A token
of a long conversation then needs 6.7 KB with Muse Glimmer, not 26.6. What a window needs stays for the end of the conversation and for the place where
the last answer began, and 1,024 tokens more before each of them: a chat goes on there, since the next question comes without the thoughts of the last
answer. If somebody changes an older question, the text is read again, or it comes from a reading on the disk, which has the same records
and says from which place on a conversation can use it. The results are the same bit for bit; `tests/test_window.py` overwrites what is given back, to be
sure that nobody reads it. Conversations in files, see below, still keep everything.

With `--memory` the records leave memory too, those of models with experts only when the limit has no more room for them. When 32
positions are complete they go to a temporary file. A pass then has at
most two layers of the conversation in memory: the one in use and the next one, which a helper thread reads ahead. Only the last,
incomplete records stay.

**Privacy of that file.** It has no name: it is created with access for its owner only and unlinked at once, so it disappears with
the process, also after a crash. Its content is encrypted with AES-128 in counter mode. The key comes from the random source of
the system, exists only in the memory of the process, and is never stored. Every record gets its own counter range and a range is
never used twice, also not after a conversation was shortened and continued. This protects what is left on the disk. It does not
protect against somebody who can read the memory of the running process, and it does not detect changes to the file.

## 4. Failures leave nothing behind

A call changes a session only at its very end. If it is cancelled, runs out of disk space, meets a number that is not finite, or
throws, the session is still exactly what it was before. `tests/test_engine.py` tries this with random histories, compared with
the same history in memory, and with a disk that is full.

## 5. Many tokens, one pass

The server has one thread that owns all sessions. Every pass carries the next token of each conversation, guesses for the tokens
after it, and pieces of new prompts, so long prompts do not stop the other answers. Because results do not depend on the company in
a pass, the text of an answer does not depend on who else is served, and the same seed gives the same answer at any load.

**Guesses.** A pass with ten tokens reads the weights once, like a pass with one. So it pays to guess the next tokens and to put them
into the same pass. The model checks them: a guess is used only if it is the token that would have been chosen anyway. This changes
the speed, never the text. There are four sources:

* *The text itself.* If the last tokens already occurred in the conversation, the tokens that followed them there are tried again. This
  costs nothing and helps where text repeats, such as quotes, code or tables.
* *A table in the weight file*, made once from about a million tokens that the model wrote itself (`python -m zerodram guesses`). It
  knows up to four tokens that often follow one, two or three tokens in the language of this model. With the smallest limit it is
  not loaded: a question reads 4 or 8 KB from the file, so it costs no memory. If the limit leaves room for it, it stays in memory,
  because there it saves more time than the same amount of weights.
* *A draft model* (`--draft`), a smaller model with the same tokens, which writes ahead. With sampling, two models usually disagree
  even if their probabilities are almost equal, because each one rolls its own dice. Here every token draws a time of its own, which depends only
  on the seed, the position and the token, and is the shorter the larger its probability. The first one wins. That gives every token exactly its
  probability, and a draft model that draws with the same dice agrees unless it really sees the text in another way.
* *A small file beside the model*, for Qwen4, and one can make another kind for gpt-oss: [scout.md](scout.md). Qwen4 was trained together with a layer that guesses. It takes what the model has just computed for the last
  token, and the token that was chosen after it, and says what may follow. A guess costs 2 milliseconds, a fifteenth of a pass, because the layer starts from what the
  model has thought already. `qwen4-35b.scout` has this layer in 240 MB, with the 65,536 most useful of the 248,320 tokens, trained further with answers of the rounded model, and is right in 3 of 4 cases. It
  draws with the dice that the model will use, like a draft model, but with half the temperature, because it is less sure of the best token than the model will be. For a second guess it goes on from its own result.

Every guess has a chance to be right: from the length of the repeated text, from the table, or from the model that made it, corrected by
how often the guesses of that source were right lately in this conversation. The scheduler also measures how long passes with 1, 2, 3, 4, 6,
8, .. tokens and the choice of a token take on this machine at this moment. Passes with one token show how fast the computer is now, the others only what
their size costs against that, as one pass may have waited for the disk. From all this it takes the number of guesses that gives
the most tokens per second. A pass whose weights come from the disk takes almost the same time with 1 and with 8 tokens, so there
are more guesses. With weights in the cache of the system there are one or two, or none. The next token is then only looked up
for the rows that are needed, or probably will be, because it takes more than a quarter of the time of a pass.

**Alternatives.** Often two or three tokens are about equally likely, so the guesses need not be one line of text. They form a
tree: after the last token and after every guess the scheduler considers a copy and the tokens of the table, and takes the most
likely ones of the whole tree. The chance of a guess is the product of the chances on the way to it, and the table is only asked
where its answer can still matter. One pass computes the whole tree (`zd_run_tree`). Every row sees the conversation and the
guesses on its own way, with the numbers of a pass that has only this way: in compact files the integer softmax and the weights of
the values skip the other rows, in exact files the additions happen in the order of the text. The new keys and values wait outside
of the cache. When the tokens are chosen, `zd_keep` appends those of the way that was right, without another pass. With the same
number of rows this gives about a tenth more tokens per pass than one line. SpecInfer and Sequoia check trees of guesses from a
draft model in a similar way. Here no second model is needed, and the results are those of one pass per token, bit for bit.

The recurrences of hybrid models have one memory for the whole text, which cannot show a tree. But what the last tokens add to it
is kept token by token until 32 of them are complete, so a few can be taken back without computing anything again. There the guesses
form a line of up to five, which ends where the next 32 tokens are complete. DeepSeek V4 has no guesses.

**A second token for a third more.** Three quarters of the work for one token are not its products, but unpacking the weights from 2 to 4 bits. A second one in the same pass
uses the same numbers, if they do not have to wait in memory. The sums of both, 16 registers, and a block of weights fit into the 32 registers of a core. So every
block is unpacked once and multiplied twice. A pass with two tokens takes 1.33 times as long as one with a single token, before it was about 1.55.

If there is a memory limit, both models share it. What is left after the smallest needs of both goes to the draft model first,
because it reads its weights once per guessed token and the large model only once per pass. The draft model writes only where this
promises more tokens per second than the other guesses. For the 360M model the 135M model never paid in our measurements: it
saves passes, but it needs memory that the large model could use. It is meant for models that are much larger than their draft.

**Reuse.** A new prompt that starts like an earlier one continues from its cache. Only requests with the same `user` field use each
other's cache, so a client cannot find out from the speed whether another `user` asked the same. Requests without that field
count as one user.

## 6. Selection of the token

Only the best token matters, not 49,152 exact scores. An integer pass over the packed table bounds every score, and about 1.4 scores
are computed exactly. The result is proven to be equal to the full evaluation: [selection.md](selection.md).

## 7. Cores of different speed

A pass has some hundred steps, and a step ends when all its blocks are done. Processors with fast and slow cores make this hard:
if every step waited for every thread, the slowest core, or a program that takes a core away, would set the speed. Ten threads
were often slower than four.

So the caller waits for blocks, not for threads. A thread that comes late finds nothing to do, and nobody waited for it. Every
thread also compares its time per block with that of the caller, and a slow one leaves the last blocks of a step to the others.
Without a memory limit the engine takes all cores but two, from four to eight threads (`--threads` changes this), and also with
other busy programs eight are faster than four here. On a Mac with an Apple chip two more threads take the last two cores, but
only in the class of long tasks: there every other program comes first. A pass for two tokens takes 7% less time with them and
6% less energy. With a memory limit that makes it read weights again, four threads are enough: the disk decides, and every
thread needs its own workspace.

Long prompts for models with experts had another place where threads waited. Each takes up to 256 rows of an expert, and the results
have to be added in the order of the experts, as sums of floating-point numbers depend on the order. When every thread waited for its
turn, one on a slow core kept the others from working for three quarters of the time. Now results that come too early are put aside, in
memory that the attention has used just before, and whoever finishes the missing one adds all that follow it. With eight threads,
Qwen3-30B-A3B reads 4,096 tokens in a third less time, and the sums are the same.

After a long text, the attention takes much of the time of the next token: with 4,096 tokens in the cache a query of every head is
compared with 4,096 keys, and as many values are added. In files with a compact cache these are sums of integers, which can be added
in any order, so all threads share one head: each takes some blocks of 128 positions. The products of a block, 16 rows of digits
with 64 columns at a time, are what the matrix unit of Apple chips is made for; it does them about eight times as fast as the
instructions of a core. The powers of the softmax are shared as well. Only their sum, whose order matters, belongs to one thread. This
way Qwen3-30B-A3B writes a token after 4,096 others in 28 ms instead of 35, with the same bits.

**One step of power for all.** macOS chooses the clock of a core by the class of the threads on it. All fast cores share one clock, so a single thread in a higher
class made all of them run at the most expensive speed. With `--power auto` and `cool` all threads now change their class together: some passes at one step, some at the
next one, so that the hottest sensor stays where it should. For the same temperature that is 15% less energy per token (0.36 joules instead of 0.42 in a story of 1,500 tokens). Who waits for the first words
of an answer gets all of the power, and the control begins after them.

## 8. Long texts: one sweep, on the neural engine

A text of thousands of tokens used to go through the model in blocks of 256 or 512 rows, and with a memory limit every block read the experts from the disk
again. On a Mac with an Apple chip a long text now takes one sweep: all its rows go through a layer before the next layer begins. Then each expert is read and
unpacked once, for all rows that want it. What the rows need in between, 29 kilobytes each with Qwen4, takes the place of experts, which have to be read again
in a sweep anyway. If the limit has no room for all rows at once, the text goes in parts, with a sweep for each: 130,000 tokens of Qwen4 take two sweeps with a
limit of 8 GB.

The large products go to the neural engine of the chip. It multiplies matrices in half precision, 5 to 7 x 10¹² products per second on an M4. That is five
times as fast as all cores together, and a long text takes little more than a third of the energy. But it can do little else, each call costs up to a third of
a millisecond, and its numbers end at 65,504. So the work is divided:

* **The neural engine only multiplies.** It gets blocks of 1,024 rows and the weights as numbers, not as a compiled network: nothing is stored on the disk, and
  it works with every file. Each row is multiplied by a power of two that puts its largest number between 4 and 8.
* **The processor does everything else**, in small steps for one block while the neural engine is busy with another: unpacking weights, normalizing, sigmoids,
  gates, the choice of experts, adding results, the recurrences of Qwen4, whose state is a chain of small products, and the search of the attention.
* **The attention of the other models** compares every token with all earlier ones: 134 million comparisons for each head and 16,384 tokens. Its keys and
  values are bytes. Queries get two digits, and weights of the sum the second one only where it matters: 3 to 5 of 100. So the matrix unit of the processor
  does it with whole numbers, several times as exactly as before.

**Shorter texts** of about 700 to 2,000 tokens, such as a question with some passages of a file, take the same sweep, but most of the experts are wanted by a few of
their tokens only. For those the way to the neural engine takes longer than the work. So the processor computes the experts with few rows, the neural engine
those with many, both at the same time, and whoever is done first takes the next one of the other. The programs for the neural engine, which macOS prepares
once for every computer, load when a model is opened. If the system is still busy with that, the processor begins without them.

The results are not those of the processor bit by bit, because half precision rounds at other places. The neural engine is at least as close to exact numbers
as the processor ([results](results.md#long-texts)). Short prompts and the writing of answers stay on the processor: for one token the way to the neural engine
takes longer than the work. `--no-neural` and the flag `ZD_NEURAL` in the C interface decide whether it is used.

DeepSeek V4 goes the same way, tested with small random models and with a random one that has layers of the real size. The real one was not at hand.

## 9. A million tokens: the old part in a file, page by page

In 30 of its 40 layers Qwen4 has a state of fixed size. In the other ten a token compares itself with an index of all earlier ones and then reads the keys and
values of the 2,048 that suit it best. Keys and values are 10.7 kilobytes for every token, 11 gigabytes for a million, but the index is only 0.5. So the index
stays in memory, and the rest does not have to:

* **The old part goes to a file**, 1,024 tokens at a time, as soon as a conversation has more than about 500 megabytes of keys and values. The file is encrypted, like the
  temporary files of the other models. The last tokens stay in memory.
* **A part is exactly one page of the disk**, 16 kilobytes: what 16 tokens have in one layer. A token wants a few hundred places all over the text in each of these layers, and
  an SSD reads small places nearly as fast as large ones if it gets many at once, but not if they lie across the borders of its pages. So the scales of the bytes, 1% of the numbers, are with
  the index in memory. Parts of 32 tokens, twice as large and not on the borders, took three times as long for each.
* **What has been read stays for a while.** The next tokens want most of it again: after 524,288 tokens a token
  wants 4,200 to 6,700 parts, and in the middle of an answer 400 to 650 of them have to be read. This memory grows with the square root of what is in the file, up to a gigabyte: more would take it from the experts, and then
  those would have to be read more often. The rule comes from traces of real answers.
* **The search goes through all of the index**, 128 bytes for every four tokens. While a text is read, the matrix unit of the processor compares 32 questions with 32 keys at a time. Of the scores only
  the best 512 count. So a sample of 4,096 groups says first what a good score will be, and whatever is below needs no more work. If fewer than 512 were above it, the search for this token starts again without the sample:
  that happens to 6 of 1,000.
* **The bits are the same.** Where a number lies changes nothing in the results. The tests compare conversations with and without a file, after cuts, in copies, and next to others.
* **A saved reading only names these files.** What has to be written for it is the state of the recurrences and what is new. A conversation of 139,520 tokens that is opened again
  after a restart answers after 0.95 seconds, and saving it took 70 megabytes instead of 1.5 gigabytes. Several readings can share a file. It goes with the last one that needs it.

## 10. Pictures

**A picture is a stretch of tokens.** The eye turns 32 × 32 pixels into one vector, and in the model these vectors take the places of tokens, each with its row and its column. In a session they have numbers below zero, made
from a checksum of the pixels. So the cache of conversations, the readings on the disk and the check whether two chats begin alike need to know nothing about pictures: the same picture has the
same numbers everywhere, and the vectors are only needed while the model reads them.

**The eye is not in memory.** Its layers come from the file one after the other while they work. A picture of 1,024 tokens takes about 110 MB for a moment, for which the buffer of the experts makes room, and nothing once it has been
seen. Its products use the same kernels and the same blocks of whole numbers as the experts of the model, so all processors see the same, bit for bit.

**Only as many tokens as the details need.** The original sees every picture with as many tokens as its pixels allow. But a photo from a telephone has twelve million of them and hardly more to say than a small one. The engine makes the
picture smaller, looks which places lose more than 30% of their contrast, and takes the first of the sizes 256, 400, 576, 784 and 1,024 with fewer than three such places in a thousand. Most photos need 256.

**Others go on meanwhile.** The eye works in short steps, and answers that are being written take turns with it.

## Source files

| file | content |
|---|---|
| `include/zerodram.h` | the C interface |
| `src/engine.cpp`, `model.hpp`, `session.hpp` | opening and checking files, the pass over the layers, sessions |
| `src/feed.hpp`, `grip.cpp` | reading pieces of the file ahead, and holding those that every token needs |
| `src/kernels.hpp`, `neon.cpp`, `sme.cpp`, `avx.cpp`, `math.hpp`, `lanes.hpp` | decoding and products, attention, softmax, sigmoid |
| `src/port.hpp`, `x86.hpp`, `ahead.hpp` | what depends on the processor |
| `src/grid.cpp`, `experts.cpp`, `uses.hpp` | weight blocks of large models, experts: reading, foreseeing, making room |
| `src/cuda.cu`, `gpu.hpp`, `card.cpp` | the engine for NVIDIA GPUs, and a helper that computes only experts: a library that is loaded only when it is needed |
| `src/neural.mm`, `neural.hpp`, `bridge.hpp`, `blocks.hpp` | the neural engine: a library that is loaded only when it is needed, the way to it, blocks of rows |
| `src/sweep.hpp`, `recurrence.hpp`, `whole.hpp`, `gaze.hpp`, `soft.hpp`, `dive.hpp`, `fleet.hpp` | long texts in one sweep: Qwen4, the models with attention, DeepSeek V4, experts |
| `src/attic.cpp`, `flow.hpp`, `past.hpp` | the old part of a very long conversation in a file, what a session of Qwen4 and of DeepSeek V4 keeps |
| `src/quads.hpp`, `unit.hpp` | the search in the index of a conversation, who uses the matrix unit |
| `src/shelf.cpp`, `cache.hpp` | texts that have been read, on the disk, and the folder for what can be made again |
| `src/eye.cpp`, `picture.hpp`, `pixels.cpp` | what a model sees: the network for pictures, their places in a conversation, pictures from files |
| `src/web.cpp`, `reader.mm`, `reader.sh` | opening public pages for the chat page, reading PDFs and pictures on a Mac and on Linux |
| `src/exact.cpp` | the cache of exact files |
| `src/head.cpp`, `sieve.cpp`, `sift.cpp` | token selection, likely words without the whole table, and making the file for that |
| `src/guest.cpp`, `strips.cpp`, `foreign.hpp` | GGUF files: opening them, products with their blocks |
| `src/cipher.cpp`, `sha.hpp`, `map.hpp`, `pool.hpp` | encryption, checksum, pages, threads |
| `src/system.cpp` | what the system says about memory: of the process, and whether other programs need some |
| `src/text.cpp`, `unicode.inc` | tokenizer |
| `src/scheduler.cpp`, `host.cpp`, `main.cpp` | shared passes and guesses, opening models with their limits, the program |
| `src/server.cpp`, `json.hpp`, `page.inc` | HTTP, the chat page ([server.md](server.md)) |
| `src/library.cpp`, `source.cpp`, `child.cpp` | the models that can be downloaded, files of which only a part is here |
| `src/app.mm` | the window of the app for the Mac |
| `src/windows/` | what Windows does in another way: files, mapped memory, programs, sockets and the console with the names that the engine knows, and the reader for PDFs and pictures |
| `src/round.cpp`, `pack.cpp` | used by the converter and the compressor only |
| `python/zerodram/` | bindings, converter, compressor, table of likely tokens, writer of large files |
| `large/` | the compressor for large models, for a GPU |
