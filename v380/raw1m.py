"""The lines of the raw file about the million, from the logs of the night (numbers as they were printed)."""
import json, sys
base = dict(date='2026-12-28', system='macOS-27.3-arm64-arm-64bit', cpu='Apple M4', model='Mac16,12', memory=17179869184, program='zerodram 3.8.0', file='qwen4-35b.zdram', limit_mb=0,
            power="Now drawing from 'AC Power'")
out = [dict(base, time='05:38 to 06:02', commit='49c4875', options=['--power', 'auto'], text='manual of Perl 5.34, 3,931,128 bytes, with two invented notes after 540,000 and 800,000 tokens',
            note='the first half was known from a saved reading; memory in GB, as printed by the script')]
Q = [('The text contains two notes for the archivist. What do they say, word for word?', 1045093, 523808, 1458.34, 130, 11.8, 'says that they are not in the text'),
     ('Which manual page does the text begin with, and which is the last one?', 1045254, 1045222, 1.70, 84, 20.6, 'the first one is right, the last one (perldebug) is wrong')]
for q, n, k, f, w, r, a in Q: out.append(dict(question=q, prompt=n, known=k, first_s=f, tokens=w, tokens_per_second=r, answer=a, memory=dict(process=8.58, process_peak=8.69, conversations=11.34, conversations_on_disk=10.62)))
out.append(dict(base, time='06:03', commit='49c4875', options=['--power', 'auto'], note='after a restart of the server; every question alone after the text'))
for q, n, f, w, r, a in [('Which number opens the blue cabinet?', 1045081, 1.92, 70, 12.8, 'says that there is only a note about a grey cabinet: wrong'),
                         ('To whom does the grey cabinet belong, and on which day does it stay closed?', 1045091, 1.69, 64, 15.3, 'right'),
                         ("Quote the sentence of the text that begins with 'Note for the archivist: the blue cabinet'.", 1045094, 1.79, 70, 17.2, 'right'),
                         ('Which manual page is the last one in this text?', 1045085, 1.35, 70, 20.9, 'right (perlrequick)')]:
    out.append(dict(question=q, prompt=n, known=1045056, first_s=f, tokens=w, tokens_per_second=r, answer=a))
out.append(dict(base, time='06:15', commit='49c4875', options=['--power', 'auto'], note='the same, with the passages that the chat page puts beside such a question'))
for q, n, f, w, r, a in [('Which number opens the blue cabinet?', 1045573, 8.92, 71, 9.4, 'right'), ('The text contains two notes for the archivist. What do they say, word for word?', 1046102, 9.21, 90, 14.1, 'right, both'),
                         ('What does the function wantarray return?', 1045950, 8.28, 90, 16.6, 'right'), ('Which variable contains the process number of the running script?', 1045977, 7.92, 90, 14.3, 'right'),
                         ('How do I set a breakpoint in the debugger that only stops if a condition is true?', 1045890, 7.59, 90, 13.9, 'right'),
                         ('Who wrote the first version of perlrequick, and in which year?', 1046102, 8.34, 90, 15.4, 'says that the text does not tell it: right')]:
    out.append(dict(question=q, prompt=n, known=1045056, first_s=f, tokens=w, tokens_per_second=r, answer=a))
for x in out: print(json.dumps(x))
