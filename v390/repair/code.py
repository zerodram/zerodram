"""code.py BUILD MODEL OUT [EFFORT] [ROUNDS]: small Python tasks with tests, one after the other in an open server. Every answer runs in a process of its own, without the internet, for 5 seconds at most"""
import http.client, json, os, re, socket, subprocess, sys, tempfile, time
S = os.environ['S']; B, M, OUT = sys.argv[1:4]; EFFORT = sys.argv[4] if len(sys.argv) > 4 else 'none'; ROUNDS = int(sys.argv[5]) if len(sys.argv) > 5 else 1
T = [
 ('longest_palindrome(s)', 'returns the longest substring of s that is a palindrome (the first one if there are several)', "f('babad')=='bab' and f('cbbd')=='bb' and f('')=='' and f('a')=='a' and f('xabccbay')=='abccba'"),
 ('to_roman(n)', 'returns the Roman numeral of n, 1 to 3999', "f(4)=='IV' and f(1994)=='MCMXCIV' and f(3999)=='MMMCMXCIX' and f(58)=='LVIII'"),
 ('merge(intervals)', 'merges overlapping intervals, given as lists [start, end], and returns them sorted as lists. Intervals that touch are merged too', "[list(x) for x in f([[1,3],[2,6],[8,10],[15,18]])]==[[1,6],[8,10],[15,18]] and [list(x) for x in f([[4,5],[1,4]])]==[[1,5]] and list(f([]))==[]"),
 ('is_valid(s)', 'tells whether the brackets ()[]{} in s are balanced. Other characters are ignored', "f('([a]{b})') and not f('([)]') and f('') and not f('((') and not f(')(')"),
 ('group_anagrams(words)', 'returns a list of lists: the words that are anagrams of each other, in the order of their first appearance', "f(['eat','tea','tan','ate','nat','bat'])==[['eat','tea','ate'],['tan','nat'],['bat']] and f([])==[]"),
 ('primes(n)', 'returns the list of all primes below n, quickly even for n = 1000000', "f(20)==[2,3,5,7,11,13,17,19] and f(2)==[] and len(f(1000000))==78498"),
 ('edit_distance(a, b)', 'returns the Levenshtein distance of two strings', "f('kitten','sitting')==3 and f('','abc')==3 and f('abc','abc')==0 and f('flaw','lawn')==2"),
 ('rotate(matrix)', 'returns a new matrix: the given n x n matrix, a list of lists, turned clockwise by 90 degrees', "[list(r) for r in f([[1,2],[3,4]])]==[[3,1],[4,2]] and [list(r) for r in f([[1,2,3],[4,5,6],[7,8,9]])]==[[7,4,1],[8,5,2],[9,6,3]]"),
 ('evaluate(s)', 'returns the value of an arithmetic expression with integers, + - * /, brackets and spaces as a float. Do not use eval', "abs(f('2*(3+4)-5/2')-11.5)<1e-9 and abs(f('1+2*3')-7)<1e-9 and abs(f(' 8/4/2 ')-1)<1e-9 and abs(f('10-3-2')-5)<1e-9"),
 ('top_k(words, k)', 'returns the k most frequent words, the most frequent first, words with the same count in alphabetical order', "f(['i','love','leetcode','i','love','coding'],2)==['i','love'] and f(['b','a','b','a','c'],3)==['a','b','c']"),
 ('next_permutation(a)', 'returns a new list: the next permutation of the numbers in lexicographic order, or the sorted list if there is none', "f([1,2,3])==[1,3,2] and f([3,2,1])==[1,2,3] and f([1,1,5])==[1,5,1] and f([1,3,2])==[2,1,3]"),
 ('spiral(matrix)', 'returns the elements of a matrix with m rows and n columns in spiral order, clockwise from the upper left corner', "f([[1,2,3],[4,5,6],[7,8,9]])==[1,2,3,6,9,8,7,4,5] and f([[1,2,3,4],[5,6,7,8],[9,10,11,12]])==[1,2,3,4,8,12,11,10,9,5,6,7] and f([[1],[2]])==[1,2]"),
 ('compress(s)', "returns the run-length encoding: every run of equal characters as the character and its count, for example 'aab' becomes 'a2b1'", "f('aab')=='a2b1' and f('')=='' and f('aaabccdddd')=='a3b1c2d4' and f('a'*12)=='a12'"),
 ('knapsack(weights, values, capacity)', 'returns the largest total value of items that fit into the capacity, every item once at most', "f([1,3,4,5],[1,4,5,7],7)==9 and f([2],[3],1)==0 and f([1,2,3],[6,10,12],5)==22"),
 ('topological(graph)', 'gets a dict: node -> list of the nodes that must come after it, and returns a list of all nodes in a valid order, or None if there is a cycle', "(lambda o: o is not None and sorted(o)==['a','b','c','d'] and o.index('a')<o.index('b')<o.index('d') and o.index('a')<o.index('c')<o.index('d'))(f({'a':['b','c'],'b':['d'],'c':['d'],'d':[]})) and f({'a':['b'],'b':['a']}) is None"),
 ('median(a, b)', 'returns the median of all numbers in two sorted lists as a float', "f([1,3],[2])==2.0 and f([1,2],[3,4])==2.5 and f([],[5])==5.0"),
]
with socket.socket() as x: x.bind(('127.0.0.1', 0)); port = x.getsockname()[1]
p = subprocess.Popen([B + '/zerodram', 'serve', M, '--port', str(port), '--power', 'auto', '--readings', '0', *os.environ.get('ARGS', '').split()], env=dict(os.environ, ZERODRAM_CACHE=S + '/t/small/cache-speed', ZERODRAM_FOLDER=os.path.dirname(M)), stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
for _ in range(600):
    try: socket.create_connection(('127.0.0.1', port), 1).close(); break
    except OSError: time.sleep(.05)
def ask(text, seed):
    c = http.client.HTTPConnection('127.0.0.1', port, timeout=200)
    body = dict(messages=[dict(role='user', content=text)], max_tokens=1500, temperature=.6, top_p=.95, top_k=40, seed=seed)
    body.update(reasoning_effort=EFFORT)
    c.request('POST', '/v1/chat/completions', json.dumps(body), {'Content-Type': 'application/json'}); r = json.loads(c.getresponse().read()); c.close(); return r
right = total = words = 0; begin = time.time(); lines = []
for k in range(ROUNDS):
    for i, (head, what, test) in enumerate(T):
        r = ask(f'Write a Python function `{head}` that {what}. Only the code.', 100 * k + i)
        if 'choices' not in r: print(r); break
        text = r['choices'][0]['message']['content']; words += r['usage']['completion_tokens']
        code = re.findall(r'```(?:python|py)?\n(.*?)```', text, re.S); code = '\n'.join(code) if code else text
        name = head.split('(')[0]
        with tempfile.TemporaryDirectory() as d:
            open(d + '/t.py', 'w').write(code + f'\nf = {name}\nprint("RIGHT" if ({test}) else "WRONG")\n')
            try: q = subprocess.run(['/usr/bin/sandbox-exec', '-p', '(version 1)(allow default)(deny network*)(deny file-write*)', '/usr/bin/python3', '-I', d + '/t.py'], capture_output=True, text=True, timeout=5, cwd=d); ok = q.stdout.strip().endswith('RIGHT'); why = q.stderr.strip().split('\n')[-1][:90] or q.stdout.strip()[-20:]
            except subprocess.TimeoutExpired: ok, why = False, 'too long'
        right += ok; total += 1; lines.append(f"{'right' if ok else 'WRONG'} {k} {name} {r['usage']['completion_tokens']} {'' if ok else why}"); print(lines[-1], flush=True)
        open(OUT + f'.{k}.{name}.txt', 'w').write(text)
print(f'{right} of {total} right, {words} words, {time.time() - begin:.0f} s')
p.terminate(); p.wait(20)
