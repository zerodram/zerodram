# Guesses from a network: MODEL.scout

A pass with two words takes less time than two passes with one. So the engine guesses the next words, puts them into the same pass, and keeps
those that the model would have chosen itself. [Where guesses come from](architecture.md#5-many-tokens-one-pass), and how they are chosen, is
described there. This page is about the best source: a small network in a file beside the model. It changes how long an answer takes, and never a
word of it. `--no-scout` leaves it out.

There are several kinds, since the makers of the models went different ways.

| model | file | the network | what it starts from | a guess is right |
| --- | --- | --- | --- | --- |
| Qwen4 35B | `qwen4-35b.scout`, 240 MB | one more layer, trained together with the model, by Alibaba | what the model has computed for the last word, and the word after it | 3 of 4 |
| Muse Glimmer 1.5 30B | `muse-glimmer-30b.scout`, 1.5 GB | five layers that fill several empty places at once, and small tables for the way from word to word: DFlash 2, by Meta | what five layers of the model have made of the last 256 words and of the first 16 | [see below](#a-way-through-the-likely-words) |
| MiniCPM5 15B | `minicpm5-15b.scout`, 254 MB | five layers that fill several empty places at once, and a small table for the way from word to word: DSpark, by OpenBMB | what five layers of the model have made of the last 256 words and of the first 16 | 1 of 3 in texts that others have written |
| gpt-oss 20B, [not in the app yet](#what-it-costs-and-what-it-brings) | 386 MB | eight layers that fill several empty places at once: DFlare, by Tencent | what seven layers of the model have made of the last 256 words and of the first 16 | 3 of 4, see below |

## Several words in one go

gpt-oss has no layer that guesses. Until version 3.8 it had only a table of word sequences and the text itself, and no more than 40% of
those guesses were right. Others have trained networks for it, and we compared two with twelve new answers of the model, eight of them in
Italian, at 667 places. A guess counts here if it is the word that the model has written, with the random numbers of that answer.

| right up to the place | 1 | 2 | 3 | 4 | words in a pass with 5 |
| --- | --- | --- | --- | --- | --- |
| DFlash, by z-lab | 71% | 45% | 29% | 18% | 2.9 |
| **DFlare**, by Tencent | **76%** | **51%** | **32%** | **20%** | **3.1** |

It works like this. The last word and some empty places after it go through the network together, and each place gets the word that belongs
there. The places see each other and the conversation, but a guess does not depend on what came out for the one before it. So three words cost as
much as one: about 5 milliseconds, a third of a pass.

What the network sees of the conversation are not the words but what the model has made of them: the states after its layers 2, 5, 8, 13, 16, 19 and
22. Each of the eight layers mixes these seven with shares of its own and makes keys and values from the result. The engine does this once
for every word, right after the pass, and keeps the result with the conversation: 4.5 MB, for the first 16 words and the last 256. To see
only the last 64 words is much worse (52% for the first place), and more than these brings nothing. The beginning is needed since every chat begins in
the same way, and the network looks there when nothing else is of interest.

A conversation that comes back from the disk has no such states. It gets those of the common beginning from the file, and learns the others as it goes on.

## A way through the likely words

Empty places that are filled in one go have a weakness: every place gets the word that is most likely there, but two likely words need not go together. After "on the" the first place may want *other hand* and
the second one *next day*. The network that Meta has published for Muse Glimmer 1.5 has two answers to this.

* **Every place is mixed with the one before it**, before and after the heads and the hidden units of each layer. How much of it is taken depends on the place itself, for every 16 numbers of the state.
* **The network does not choose words, but sixteen for every place.** Two tables have 256 numbers for each of the 202,048 words, one for a word that goes before and one for a word that comes after it. Their product, weighed by the
  state of the place, is added to the score of the word. So the engine goes from place to place and takes the best word after the one that it has just taken. This costs next to nothing, 16 short products for a place.

No model in our list needs guesses more: it has no experts, so every pass reads the whole file, 8.7 GB. On a MacBook Air M4 a pass with one word takes about 108 milliseconds, one with 4 words 186, with 8 words 286, and with 16
words 383. (These are times of a file with random numbers that has layers of the same shape.) So 16 words cost less than four passes with one.

We have measured how often a guess is right with the weights that Meta has published, not yet rounded, in three answers of the model itself and one text with code, at 176 places. A place counts here if the words before it are those that the model would
have written, too: only then a guess has a chance.

| right up to the place | 1 | 2 | 3 | 4 | 5 | 6 | 7 | words in a pass with 8 |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| in the average | 84% | 72% | 66% | 62% | 60% | 54% | 53% | 5.5 |

With 15 empty places it would be 9.0 words in a pass with 16. The network gets the last 256 words and the first 16 here, as in the engine; with the whole text the numbers are the same. With only the last 64 it is 3.7 instead of 4.5 right guesses.

Its original has 2.8 billion weights, 5.6 GB. Ours has 4 bits for each of them. It is made from the states of the *rounded* model (`large/glimmer.py run --after`, `large/flash.py`), since these are the ones it will see.

The network that OpenBMB has published for MiniCPM5 is a relative with less in it: it mixes no places, and its two tables count the same whatever the state is. In exchange the place of the last word works,
too. It guesses the word after it, the first empty place guesses the second one, and so on. So one guess needs one row in place of two. Our file writes it down as a network of the other kind, with numbers for the missing parts that change
nothing, and says which word a place stands for. Its card promises 3.4 to 3.8 words in a pass for answers without thoughts, if all seven places are used.

## Which guesses are worth it

A row more in a pass costs time: other words need other experts. So the engine wants to know how likely a guess is. The network has a
score for every word, and the share of the best one among the first 16 says it well, once it is corrected. At half of all places it is
99% sure, and is right there in 97% of the cases. The file has two numbers for every place that turn a share into a chance, and the
engine follows how often it was right lately in this conversation. A guess goes along if it brings more words per second than the pass does without it.

If many experts have to come from the disk, the time for those of the guesses is more than what the guesses save. So this network is only used if
the memory limit has room for four fifths of the model's file. For gpt-oss 20B that is 9.7 GB, and half of the memory of a computer with 24 GB.

Whoever asks it pays for the answer, also if no guess is sure enough to go along. In some texts that is so most of the time, and a warm computer, which has less power
for wide passes, gains less from a guess. So the engine compares: what eight passes with the network promise, in words, against the passes without it that fit into the same time. If that is
less, the network rests for 48 passes, and twice as long every time that it fails again. None of this changes a word of the answer.

If several conversations write at the same time, these networks rest. A guess needs a row in the pass, as the next word of another conversation does, but that one is right for sure, and the network would have to think about one conversation
after the other. The layer of Qwen4 stays on, as it takes all of them together.

## What it costs, and what it brings

With Qwen4 the guesses made answers 16 to 24% faster when they were new ([measured](results.md#qwen4-35b)). Its network is one layer and takes 2 milliseconds, and a second word in a pass costs [a third](architecture.md) of the first.

For gpt-oss they bring nothing yet, though they are right just as often. Milliseconds on a MacBook Air M4, with the [first version of the lighter file](large.md#a-lighter-file-and-why-its-first-version-could-not-program), which fits into memory as a whole:

| words in the pass | 1 | 2 | 3 | 4 |
| --- | --- | --- | --- | --- |
| the pass | 13 to 16 | 19 to 22 | 26 to 29 | 31 to 35 |
| the network, and the choice of its words | | 5 to 6 | 6 to 7 | 7 to 9 |

The experts of gpt-oss are large, so a second word costs nearly half of the first, and the network reads its 386 MB for every guess, a quarter to a third of what a pass with one word reads. With three of four guesses right, two words together take as
long as one after the other. Eight questions had 64 tokens per second with it and 63 without in the middle, and 56 to 74 against 61 to 69 from the slowest to the quickest one: texts that are easy to guess gain, the others lose a little.
So the app does not fetch such a file. It would pay with fewer bits, or with fewer layers than eight, and that is still to be done.

## What was changed

The original has 767 million weights in 16 bits, 1.5 GB. For every guess nearly all of them are read, so our file has 4 bits. They were
rounded layer by layer with what goes into every matrix in answers of the model: what the rounding of one weight does wrong, those that say the same
make up for. It has four places in place of eight, since the later ones are seldom right. The program that does it is
[`large/flare.py`](../large/flare.py), and it takes five minutes on a laptop.

The layout is described in `src/flare.hpp`: a head of 4,096 bytes with the shape, the digest of the model's file and a CRC-32C of every megabyte, then
the vectors, and for every layer five products in panels of 16 outputs, or seven with those that mix the places. Inputs are rounded to 8 bits for every row. On Apple's chips from the
M2 on, and on ARM servers with the same instructions, two rows are multiplied at once (`smmla`).

DFlare is `AngelSlim/Gpt-oss-20b-dflare` on Hugging Face, with the Apache License 2.0. So is `meta-models/Muse-Glimmer-1.5-30B-assistant`, the network for Muse Glimmer; what DFlash 2 is, [Inco AI has described](https://inco.ai/blog/dflash2/). The one for MiniCPM5 is `openbmb/MiniCPM5-15B-A2.5B-DSpark`, also Apache 2.0. The layer of Qwen4 comes from `Qwen/Qwen4-35B-A3B`, with
the same licence; it was trained further with answers of the rounded model. All these files keep this licence. None of these makers has to do with
this project.

## A network of your own

`MODEL.scout` beside `MODEL.zdram` is used if it was made for exactly this file. For a model with the layers of gpt-oss or Qwen3, `large/flare.py`
writes one from a DFlare network, and `Session.ahead` in Python shows what it guesses:

```python
m = zd.Model('gpt-oss-20b.zdram')
m.flare('gpt-oss-20b.scout')
with m.session(4096) as s:
    s.append(ids[:-1])
    word, score = m.select(s.ahead(ids[-1], 3), 4)   # four likely words for each of the next three places
```
