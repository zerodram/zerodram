Tools to repair the lighter gpt-oss, which cannot program (see NOTES.md, "The lighter gpt-oss cannot program").

They expect a folder `$S` with `t/v2` = this folder, a program `temp` that prints a temperature (any text will do), and
`PYTHONPATH`, `ZERODRAM_LIBRARY` of a build of the branch `joint` or later.

1. `gen.py BUILD EXACT OUT.jsonl LEARN|TEST`: the exact file answers the questions of `asks.py`.
2. `uses2.py EXACT LEARN.jsonl`: how often every expert is asked, by kind of text.
3. `mend2.py all EXACT LIGHT ALL.zdram`: the lighter file with the exact records of all experts behind it.
4. `plan.py ALL.zdram.npz`: which experts have to be exact so that no kind of text uses lighter ones too often.
5. `mend2.py pick ALL OUT LIST.npy`, `kl2.py keep|read`: a file for every choice, and its divergence by kind of text.
6. `exam.py BUILD MODEL OUT`: 40 programs that are run (`tasks.py`) and 40 sums (`sums.py`), beside the original.
7. `mend2.py pack IN OUT`: the final file without the records that nobody uses.
