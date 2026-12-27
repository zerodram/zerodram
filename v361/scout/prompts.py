import os, sys, numpy as np
sys.path.insert(0, os.environ['S'] + '/big/next/python')
import zerodram as zd
m = zd.Model(os.environ['M'] + '/qwen4-35b.zdram', 4, 1, int(5e9))
P = {'foto': "Spiegami in modo semplice come funziona la fotosintesi e perché è importante per noi.",
     'code': "Write a Python function that reads a CSV file without the csv module, handles quoted fields, and add three small tests.",
     'tabella': "Fammi una tabella con le differenze tra batteri e virus e poi spiega quando servono gli antibiotici.",
     'story': "Write a short story about a lighthouse keeper who finds a letter in a bottle.",
     'riassunto': "Riassumi in cinque punti questo testo. " + "La città di Matera, in Basilicata, è conosciuta per i Sassi, antichi quartieri scavati nella roccia calcarea. Le grotte furono abitate fin dal Paleolitico e per secoli ospitarono famiglie, animali e botteghe. Negli anni Cinquanta del Novecento il governo italiano decise di trasferire gli abitanti in nuovi quartieri, perché le condizioni igieniche erano molto difficili. I Sassi rimasero quasi vuoti per trent'anni, finché negli anni Ottanta iniziò un lento recupero. Nel 1993 l'UNESCO li dichiarò patrimonio dell'umanità e nel 2019 Matera fu capitale europea della cultura. Oggi le vecchie case nella roccia ospitano alberghi, ristoranti, musei e abitazioni private, e il turismo è diventato una delle attività più importanti della zona, anche se alcuni residenti temono che il quartiere perda la sua anima."}
for k, q in P.items():
    ids = m.chat([dict(role='user', content=q)])
    np.array(ids, 'i4').tofile(f'p-{k}.i32'); print(k, len(ids), repr(m.decode(list(ids)[-12:])))
ids = m.chat([dict(role='user', content="Un serbatoio si riempie con un rubinetto in 6 ore e con un altro in 4 ore, mentre lo scarico lo svuota in 12 ore. Se sono tutti aperti, in quanto tempo si riempie?")])
print(m.decode(list(ids)[-12:]))
