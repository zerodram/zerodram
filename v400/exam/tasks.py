"""tasks.py: 24 more small programs with tests: Python, JavaScript (node), SQL (sqlite3). GOOD has an answer of ours for every one, only to see that the tests are right: python3 tasks.py"""
P = [
 ('roman_to_int(s)', 'returns the integer value of a Roman numeral', "f('MCMXCIV')==1994 and f('LVIII')==58 and f('IX')==9 and f('III')==3"),
 ('flatten(x)', 'returns a flat list of all elements of an arbitrarily nested list', "f([1,[2,[3,[4]],5]])==[1,2,3,4,5] and f([])==[] and f([[],[[]]])==[]"),
 ('lcs(a, b)', 'returns the length of the longest common subsequence of two strings', "f('abcde','ace')==3 and f('abc','def')==0 and f('AGGTAB','GXTXAYB')==4"),
 ('coin_change(coins, amount)', 'returns the smallest number of coins that make up the amount, or -1 if that is impossible', "f([1,2,5],11)==3 and f([2],3)==-1 and f([1],0)==0 and f([1,3,4],6)==2"),
 ('word_count(text)', 'returns a dict that maps every word in lower case to its count. Words consist of letters only, everything else separates them', "f('The cat. the DOG, the end')=={'the':3,'cat':1,'dog':1,'end':1} and f('')=={}"),
 ('transpose(m)', 'returns the transposed matrix as a list of lists', "[list(r) for r in f([[1,2,3],[4,5,6]])]==[[1,4],[2,5],[3,6]] and [list(r) for r in f([[1]])]==[[1]]"),
 ('caesar(s, k)', 'shifts every letter of s by k places in the alphabet, keeps upper and lower case, and leaves other characters as they are', "f('abc XYZ!',3)=='def ABC!' and f('def',-3)=='abc' and f('Hello',26)=='Hello'"),
 ('islands(grid)', 'returns the number of islands in a grid of 0 and 1: groups of 1 that touch horizontally or vertically', "f([[1,1,0],[0,0,1],[1,0,1]])==3 and f([[0]])==0 and f([[1,1],[1,1]])==1"),
 ('max_subarray(a)', 'returns the largest sum of a non-empty contiguous part of the list', "f([-2,1,-3,4,-1,2,1,-5,4])==6 and f([-3,-1,-2])==-1 and f([5])==5"),
 ('to_base(n, b)', 'returns the non-negative integer n written in base b (2 to 16) with lower case digits', "f(255,16)=='ff' and f(10,2)=='1010' and f(0,7)=='0' and f(100,10)=='100'"),
 ('dedupe(a)', 'returns the elements of a list without repetitions, in the order of their first appearance', "f([3,1,3,2,1])==[3,1,2] and f([])==[] and f(['b','a','b'])==['b','a']"),
 ('pascal(n)', 'returns the first n rows of Pascal\'s triangle as a list of lists', "f(4)==[[1],[1,1],[1,2,1],[1,3,3,1]] and f(0)==[] and f(1)==[[1]]"),
 ('combinations(a, k)', 'returns all combinations of k elements of the list a as lists, in the order of their positions. Do not use itertools', "[list(x) for x in f([1,2,3],2)]==[[1,2],[1,3],[2,3]] and [list(x) for x in f([1,2],0)]==[[]] and len(f([1,2,3,4,5],3))==10"),
 ('mode(a)', 'returns a sorted list of the most frequent elements of a list', "f([1,2,2,3,3])==[2,3] and f([5])==[5] and f([1,1,2])==[1]"),
]
J = [
 ('camelCase(s)', 'turns a string like "hello world-again_now" into camel case, "helloWorldAgainNow"', "f('hello world-again_now')==='helloWorldAgainNow' && f('one')==='one'"),
 ('chunk(a, n)', 'splits an array into arrays of n elements, the last one may be shorter', "JSON.stringify(f([1,2,3,4,5],2))==='[[1,2],[3,4],[5]]' && JSON.stringify(f([],3))==='[]'"),
 ('isPalindrome(s)', 'tells whether a string reads the same backwards, without regard to case, spaces and punctuation', "f('A man, a plan, a canal: Panama')===true && f('hello')===false && f('')===true"),
 ('groupBy(a, key)', 'gets an array of objects and the name of a property, and returns an object: value of the property -> array of the objects', "JSON.stringify(f([{t:'a',n:1},{t:'b',n:2},{t:'a',n:3}],'t'))==='{\"a\":[{\"t\":\"a\",\"n\":1},{\"t\":\"a\",\"n\":3}],\"b\":[{\"t\":\"b\",\"n\":2}]}'"),
 ('sumDigits(n)', 'returns the sum of the decimal digits of an integer, which can be negative', "f(1234)===10 && f(-56)===11 && f(0)===0"),
]
SCHEMA = "CREATE TABLE customers(id INTEGER PRIMARY KEY, name TEXT, city TEXT); CREATE TABLE orders(id INTEGER PRIMARY KEY, customer_id INTEGER, day TEXT, amount REAL);"
ROWS = "INSERT INTO customers VALUES (1,'Ada','Rome'),(2,'Bob','Oslo'),(3,'Cem','Rome'),(4,'Dora','Paris'); INSERT INTO orders VALUES (1,1,'2024-01-05',50),(2,1,'2024-02-07',70),(3,2,'2024-02-09',20),(4,3,'2024-03-01',200),(5,2,'2024-03-02',30);"
Q = [
 ('the names of all customers without an order', [('Dora',)]),
 ('the name of every customer that has orders and the total amount of these orders, the largest total first', [('Cem', 200.0), ('Ada', 120.0), ('Bob', 50.0)]),
 ('for every city the number of customers, sorted by the name of the city', [('Oslo', 1), ('Paris', 1), ('Rome', 2)]),
 ('the names of the customers with at least two orders, in alphabetical order', [('Ada',), ('Bob',)]),
 ('for every month (as YYYY-MM) with orders the sum of the amounts, sorted by month', [('2024-01', 50.0), ('2024-02', 90.0), ('2024-03', 230.0)]),
]
T = [('py', h, f'Write a Python function `{h}` that {w}. Only the code.', t) for h, w, t in P] + [('js', h, f'Write a JavaScript function `{h}` that {w}. Only the code.', t) for h, w, t in J] + \
    [('sql', f'query{i + 1}', f'There are two tables in SQLite: customers(id, name, city) and orders(id, customer_id, day, amount), where day is text like 2024-03-01. Write one SQL query that returns {w}. Only the query.', t) for i, (w, t) in enumerate(Q)]
GOOD = {
 'roman_to_int(s)': "def roman_to_int(s):\n v=dict(I=1,V=5,X=10,L=50,C=100,D=500,M=1000); a=[v[c] for c in s]\n return sum(-x if i+1<len(a) and x<a[i+1] else x for i,x in enumerate(a))",
 'flatten(x)': "def flatten(x): return [z for y in x for z in (flatten(y) if isinstance(y,list) else [y])]",
 'lcs(a, b)': "def lcs(a,b):\n d=[0]*(len(b)+1)\n for x in a:\n  p=0\n  for j,y in enumerate(b): p,d[j+1]=d[j+1],(p+1 if x==y else max(d[j],d[j+1]))\n return d[-1]",
 'coin_change(coins, amount)': "def coin_change(c,n):\n d=[0]+[10**9]*n\n for i in range(1,n+1): d[i]=min([d[i-x]+1 for x in c if x<=i]+[10**9])\n return d[n] if d[n]<10**9 else -1",
 'word_count(text)': "import re\ndef word_count(t):\n d={}\n for w in re.findall('[a-z]+',t.lower()): d[w]=d.get(w,0)+1\n return d",
 'transpose(m)': "def transpose(m): return [list(x) for x in zip(*m)]",
 'caesar(s, k)': "def caesar(s,k): return ''.join(chr((ord(c)-b+k)%26+b) if c.isalpha() else c for c in s for b in [97 if c.islower() else 65])",
 'islands(grid)': "def islands(g):\n s={(i,j) for i,r in enumerate(g) for j,x in enumerate(r) if x}; n=0\n while s:\n  n+=1; q=[s.pop()]\n  while q:\n   i,j=q.pop()\n   for p in ((i+1,j),(i-1,j),(i,j+1),(i,j-1)):\n    if p in s: s.remove(p); q.append(p)\n return n",
 'max_subarray(a)': "def max_subarray(a):\n b=c=a[0]\n for x in a[1:]: c=max(x,c+x); b=max(b,c)\n return b",
 'to_base(n, b)': "def to_base(n,b): return '0' if n==0 else (to_base(n//b,b) if n>=b else '')+'0123456789abcdef'[n%b]",
 'dedupe(a)': "def dedupe(a): return list(dict.fromkeys(a))",
 "pascal(n)": "def pascal(n):\n r=[]\n for i in range(n): r.append([1]+[r[-1][j]+r[-1][j+1] for j in range(i-1)]+[1] if i else [1])\n return r",
 'combinations(a, k)': "def combinations(a,k):\n if k==0: return [[]]\n return [[x]+c for i,x in enumerate(a) for c in combinations(a[i+1:],k-1)]",
 'mode(a)': "def mode(a): m=max(map(a.count,a)); return sorted({x for x in a if a.count(x)==m})",
 'camelCase(s)': "function camelCase(s){return s.split(/[\\s_-]+/).map((w,i)=>i?w[0].toUpperCase()+w.slice(1):w).join('')}",
 'chunk(a, n)': "const chunk=(a,n)=>a.length?[a.slice(0,n),...chunk(a.slice(n),n)]:[]",
 'isPalindrome(s)': "function isPalindrome(s){s=s.toLowerCase().replace(/[^a-z0-9]/g,'');return s===[...s].reverse().join('')}",
 'groupBy(a, key)': "function groupBy(a,k){const o={};for(const x of a)(o[x[k]]??=[]).push(x);return o}",
 'sumDigits(n)': "const sumDigits=n=>[...String(Math.abs(n))].reduce((a,b)=>a+ +b,0)",
 'query1': "SELECT name FROM customers WHERE id NOT IN (SELECT customer_id FROM orders)",
 'query2': "SELECT name, SUM(amount) t FROM customers JOIN orders ON customers.id=customer_id GROUP BY customers.id ORDER BY t DESC",
 'query3': "SELECT city, COUNT(*) FROM customers GROUP BY city ORDER BY city",
 'query4': "SELECT name FROM customers JOIN orders ON customers.id=customer_id GROUP BY customers.id HAVING COUNT(*)>=2 ORDER BY name",
 'query5': "SELECT strftime('%Y-%m',day) m, SUM(amount) FROM orders GROUP BY m ORDER BY m",
}
import os, re, subprocess, sys, tempfile
BOX = ['/usr/bin/sandbox-exec', '-p', '(version 1)(allow default)(deny network*)(deny file-write*)']
def codes_of(text):
    """The programs of an answer. Some have a second block with an example or a correction: then all of them together, the first and the last one are tried"""
    c = re.findall(r'```[a-zA-Z0-9+#]*\n(.*?)```', text, re.S); return list(dict.fromkeys(['\n'.join(c), c[0], c[-1]] if c else [text]))
def check(kind, head, test, text):
    tries = [run_one(kind, head, test, code) for code in codes_of(text)]; return next((t for t in tries if t[0]), tries[0])
def run_one(kind, head, test, code):
    """Runs an answer in a process of its own: no internet, no writing, 5 seconds. Returns whether it is right, and what went wrong"""
    name = head.split('(')[0]
    with tempfile.TemporaryDirectory() as d:
        if kind == 'py': src, run, end = code + f'\nf = {name}\nprint("RIGHT" if ({test}) else "WRONG")\n', ['/usr/bin/python3', '-I'], '.py'
        elif kind == 'js': src, run, end = re.sub(r'^\s*(export default |export |module\.exports.*$)', '', code, flags=re.M) + f'\n;const f = {name};\nconsole.log(({test}) ? "RIGHT" : "WRONG");\n', [os.environ.get('NODE', '/opt/homebrew/bin/node')], '.js'
        else:
            src = f'import sqlite3, decimal\nc = sqlite3.connect(":memory:")\nc.executescript({SCHEMA + ROWS!r})\nr = [tuple(x) for x in c.execute({code.strip().rstrip(";")!r}).fetchall()]\nprint("RIGHT" if r == {test!r} else "WRONG " + repr(r)[:60])\n'; run, end = ['/usr/bin/python3', '-I'], '.py'
        open(d + '/t' + end, 'w').write(src)
        try: q = subprocess.run([*BOX, *run, d + '/t' + end], capture_output=True, text=True, timeout=5, cwd=d)
        except subprocess.TimeoutExpired: return False, 'too long'
        last = q.stdout.strip().split('\n')[-1]; return last == 'RIGHT', (q.stderr.strip().split('\n')[-1] or last)[:90]
if __name__ == '__main__':
    bad = [(h, why) for k, h, _, t in T for ok, why in [check(k, h, t, GOOD[h])] if not ok]; print(len(T), 'tasks, our answers that fail:', bad)
