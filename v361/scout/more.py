import os, sys, numpy as np
sys.path.insert(0, os.environ['S'] + '/big/next/python')
import zerodram as zd
m = zd.Model(os.environ['M'] + '/qwen4-35b.zdram', 4, 1, int(5e9))
P = {'a-storia': "Raccontami in breve la storia dell'Impero Romano d'Oriente, dai suoi inizi alla caduta di Costantinopoli.",
     'a-js': "Scrivi una piccola pagina HTML con JavaScript che mostra un orologio analogico, e spiega il codice.",
     'a-math': "Explain how to solve 3x^2 - 12x + 9 = 0 in three different ways, with all steps.",
     'a-mail': "Scrivi una mail gentile ma ferma a un fornitore che è in ritardo di due settimane con una consegna, poi una versione più breve.",
     'a-chim': "Che cos'è l'effetto mesomero? Fai due esempi e confrontalo con l'effetto induttivo in un elenco puntato.",
     'a-plan': "Give me a one week training plan for a beginner who wants to run 5 km, as a table, and some advice."}
for k, q in P.items(): np.array(m.chat([dict(role='user', content=q)]), 'i4').tofile(f'cal/p-{k}.i32')
z = np.load(os.environ['S'] + '/t/dna/texts.npz')
for k in ('it1', 'it2', 'it3', 'en1', 'en3', 'es', 'fr', 'de', 'zh1', 'py1', 'cpp', 'pt'): np.asarray(z[k]).ravel()[:1024].astype('i4').tofile(f'cal/p-t-{k}.i32')
