"""The chat page: what a model writes becomes text and a few harmless elements, never HTML. Needs node, else only the
form of the file is checked."""
import base64
import collections
import io
import json
import random
import re
import shutil
import subprocess
import tempfile
import unittest
import zipfile
from pathlib import Path
from xml.etree import ElementTree

FILE = Path(__file__).parent.parent / 'src' / 'page.inc'
# A small document, enough for the functions that make elements out of text.
BEGIN = r'''
class Node {
  constructor(tag) { this.tag = tag; this.own = {}; this.children = []; }
  setAttribute(k, v) { this.own[k] = String(v); }
  append(...x) { this.children.push(...x); }
  get childNodes() { return this.children; }
  get tagName() { return this.tag.toUpperCase(); }
  get textContent() { return this.children.map(x => x.textContent ?? String(x)).join(''); }
}
const document = {createElement: t => new Node(t), createElementNS: (_, t) => new Node(t), documentElement: {}};
const show = x => x.tag === 'svg' ? 'svg' : x instanceof Node ? x.tag + Object.entries(x.own).filter(([k]) => !/^(rel|target|type|title|aria-.*|stretchy|form|largeop|movablelimits)$/.test(k)).map(([k, v]) =>
  `.${k}=${v}`).join('') + '(' + x.children.map(show).join('') + ')' : String(x);
'''
END = r'''
const answers = JSON.parse(require('fs').readFileSync(0)).map(s => blocks(s.split('\n')).map(x => show(x[1]())).join(''));
console.log(JSON.stringify({answers, words: Object.fromEntries(Object.entries(WORDS).map(([k, v]) => [k, Object.fromEntries(Object.entries(v).map(([k, x]) =>
  [k, [...new Set([x].flat().join().match(/\{\d\}/g))].sort().join()]))]))}));
'''
EXTRACTS = r'''
(async () => {
  const {file, plain} = JSON.parse(require('fs').readFileSync(0)), look = async (f, question, most, more) => {
    const [p] = await extracts([f], question, most, more);
    return p ? {ids: p.ids, text: script(f, p.ids)[0], where: passages(f).filter(i => p.ids.includes(i.id)).map(i => i.title)} : {ids: [], text: '', where: []};
  };
  const first = await look(file, 'What was the name of the lighthouse keeper?', 6000), ids = passages(file).map(p => p.id), parts = [0, 7, 8, 40, ids.length].map(n => script(file, ids.slice(0, n))[0]);
  console.log(JSON.stringify({parts: [first, await look(file, 'How many goats did the keeper of the lighthouse have?', 2500, {later: true, given: new Map([[file, new Set(first.ids)]])}),
    await look(file, 'Quanto pesa la lampada?', 6000), await look(file, 'Riassumi il documento', 6000), await look(plain, 'And the lighthouse?', 6000), await look(file, 'What is on pages 33-35?', 6000)],
    same: [file, plain].every(f => entire(f) === f.text), grows: parts.every((s, i) => !i || s.startsWith(parts[i - 1]))}));
})();
'''
# Conversations without a browser and without a model: the server is a stand-in that writes the same notes every time.
AROUND = r'''
const window = {}, document = {documentElement: {}}, sessionStorage = {getItem: () => ''}, localStorage = {getItem: () => null, setItem() {}}, indexedDB = {open: () => ({})}, log = {};
const [foresee, awake, folded] = Array(3).fill(() => {}), printed = async x => x, small = async () => '';
let early = null;
'''
COMPRESS = r'''
(async () => {
  const {talk: spoken, notes, context} = JSON.parse(require('fs').readFileSync(0)), asked = [], out = {asked}, words = s => (s.match(/\S+/g) || []).length;
  let broken = false;
  globalThis.fetch = async (path, o) => {
    const b = JSON.parse(o.body), size = b.messages.reduce((n, m) => n + words(m.content) + FRAME, 0);
    if (path === '/engine/tokens') return new Response(JSON.stringify({prompt_tokens: size, tokens: b.texts.map(words)}));
    asked.push({size, most: b.max_tokens, messages: b.messages});
    if (broken) throw Object.assign(new Error('stopped'), {name: 'AbortError'});
    return new Response(notes.split(/(?<= )/).map(x => `data: ${JSON.stringify({choices: [{delta: {content: x}}]})}\n\n`).join('') + 'data: [DONE]\n\n');
  };
  engine = {settings: {context}, model: {file: 'a', thoughts: 'choice'}};
  const x = fresh(), roles = ['user', 'assistant'], see = () => history(x, x.at), up = i => path(x)[i].id;
  spoken.forEach((text, i) => put(x, x.at, roles[i % 2], {text}));
  const whole = JSON.stringify(path(x).map(n => n.text));
  await count(x);
  out.before = [total(x, x.at), see().length];
  broken = true;
  out.stopped = [await press(x), path(x).some(n => n.brief)];
  broken = false;
  out.pressed = await press(x);
  out.places = path(x).flatMap((n, i) => n.brief ? [i] : []);
  out.after = [total(x, x.at), counted.total];
  out.seen = see();
  out.same = whole === JSON.stringify(path(x).map(n => n.text));
  out.again = await press(x);
  const q = put(x, x.at, 'user', question(x, x.at, 'Which harbour did the Bellerophon leave from?', []));
  await seek(x, q, new AbortController().signal);
  out.back = [q.parts?.map(p => p.text), see().at(-1).content];
  const end = out.places[0], late = put(x, q.up, 'user', question(x, q.up, 'What about the ' + path(x, q.up)[end].text.split(' ').at(-2) + ' then?', []));
  await seek(x, late, new AbortController().signal);
  out.late = late.parts?.map(p => p.text);
  out.others = [];
  for (const s of ['Thanks, and what about this?', 'What did you tell me about the Bellerophon?']) {
    const n = put(x, q.up, 'user', question(x, q.up, s, []));
    await seek(x, n, new AbortController().signal);
    out.others.push(n.parts?.map(p => p.text) ?? null);
  }
  engine.settings.context = 16384; // there is room for a whole file
  const file = {name: 'a.txt', pages: 1, list: [['', 'Something else. '.repeat(400).trim()]]}, both = put(x, q.up, 'user', question(x, q.up, 'What does it say about the Bellerophon?', [file]));
  await seek(x, both, new AbortController().signal);
  out.both = [both.parts.map(p => p.file?.name || p.name), said(both).startsWith('<file name="a.txt">\nSomething'), unread(books(x, both.id), seen(x, both.id)).length];
  x.at = up(3); // another branch, from before the notes
  out.branch = see().length;
  console.log(JSON.stringify(out));
})();
'''
# Files and a question: what goes with it, and what is done bit by bit.
# Other words for a question, asked for while it is still being written.
OTHERS = r'''
let typed = 0;
(async () => {
  const {file, known, strange} = JSON.parse(require('fs').readFileSync(0)), x = fresh(), me = {x}, asked = [], answers = [], out = {asked, stopped: 0}, none = new AbortController().signal, moment = () => new Promise(f => setTimeout(f, 20));
  globalThis.fetch = (path, o) => new Promise((done, fail) => {
    asked.push(JSON.parse(o.body).messages[0].content.match(/A question about it: (.*)\n\nWrite/)[1]);
    const i = answers.length;
    o.signal.addEventListener('abort', () => answers[i] && (out.stopped++, fail(o.signal.reason))); // those that are still open
    answers.push(() => answers[i] = done(new Response(JSON.stringify({choices: [{message: {content: 'lighthouse, keeper'}}]}))));
  });
  engine = {settings: {context: 65536}, model: {file: 'a', thoughts: 'choice'}};
  const ask = (text, by, signal = none) => synonyms(x, {text, up: x.at}, [file], 1, signal, by);
  out.known = await ask(known, me);
  typed = Date.now();
  out.early = await ask(strange[0], me);
  const first = ask(strange[1], me), second = ask(strange[2], me);
  await moment();
  answers[0]();
  out.same = [await first, await second, asked.length];
  const other = ask(strange[3], me);
  await moment();
  early = me; // it is sent
  const sent = ask(strange[3]);
  await moment();
  answers[1]();
  out.sent = [await other, await sent, asked.length];
  const stop = new AbortController(), third = ask(strange[1], null, stop.signal).catch(e => e.name);
  await moment();
  stop.abort();
  out.left = [await third, asked.length];
  me.guesses = 3;
  me.guess = null;
  out.enough = await ask(strange[1], me);
  console.log(JSON.stringify(out));
})();
'''
# A question that the model reads while it is still being written.
WRITTEN = r'''
(async () => {
  const words = JSON.parse(require('fs').readFileSync(0)), asked = [], out = {asked}, pause = ms => new Promise(f => setTimeout(f, ms));
  globalThis.fetch = async (path, o) => {
    const b = JSON.parse(o.body);
    asked.push([b.messages.map(m => m.content), b.max_tokens, b.continue_final_message, b.store]);
    return new Response('data: [DONE]\n\n');
  };
  engine = {settings: {context: 65536}, model: {file: 'a', thoughts: 'choice'}};
  talk = fresh();
  await new Response('').text(); // node loads this part now, and that can take longer than a pause between two words
  const type = async text => {
    for (const letter of text) {
      box.value += letter;
      box.oninput();
      await pause(2);
    }
  };
  await type(words[0]);
  out.typed = asked.length;
  await pause(400);
  out.still = asked.length;
  await pause(300); // nothing is asked twice
  await type(words[1]);
  await pause(400);
  const all = JSON.stringify([{role: 'user', content: box.value}]);
  out.fits = [covers(all, {text: all}), covers(all, {text: JSON.stringify([{role: 'user', content: words[0]}])}), covers(all, {text: JSON.stringify([{role: 'user', content: 'Else'}])})];
  out.needed = [['What', []], ['Else', []], [undefined, []], ['What', [1]]].map(([draft, parts]) => needed(box.value, {draft, parts}, {parts: []}));
  clearTimeout(foresee.wait);
  console.log(JSON.stringify(out));
})();
'''
# A long document: the stand-in makes the plan it is given, and writes every chapter in ten pieces.
CHAPTERS = r'''
(async () => {
  const {request, plans, change} = JSON.parse(require('fs').readFileSync(0)), out = {}, asked = [], pause = ms => new Promise(f => setTimeout(f, ms));
  let running = 0, most = 0, plan = plans[0], broken = '', steps = [];
  globalThis.paint = n => steps.push(n.text);
  globalThis.fetch = async (path, o) => {
    const b = JSON.parse(o.body), last = b.messages.at(-1), note = b.messages.findLast(m => m.role === 'user').content, name = /Write only the chapter "([^"]*)" now/.exec(note)?.[1];
    asked.push({name, note, count: b.messages.length, had: last.role === 'assistant' ? last.content : '', most: b.max_tokens, effort: b.reasoning_effort, seed: b.seed, beside: running});
    const text = name ? Array.from({length: 10}, (_, i) => i ? ` ${name} ${i}.` : `## ${name}\n\nIt begins.`).slice(last.role === 'assistant' ? 5 : 0) : [plan];
    most = Math.max(most, ++running);
    return new Response(new ReadableStream({async start(c) {
      try {
        for (const x of text) {
          await pause(name ? 3 : 0);
          o.signal.throwIfAborted();
          if (broken && name === broken) throw new Error('the engine has ended');
          c.enqueue(`data: ${JSON.stringify({choices: [{delta: {content: x}}]})}\n\n`);
        }
        c.enqueue(`data: ${JSON.stringify({choices: [{delta: {}, finish_reason: 'stop'}]})}\n\ndata: ${JSON.stringify({choices: [], usage: {completion_tokens: text.length, total_tokens: 100 + text.length}, zerodram: {first_ms: 7}})}\n\ndata: [DONE]\n\n`);
        c.close();
      } catch (e) {
        c.error(e);
      } finally {
        running--;
      }
    }}).pipeThrough(new TextEncoderStream()));
  };
  await new Response('').text(); // node loads this part now
  engine = {settings: {context: 65536, sessions: 8}, model: {file: 'a', thoughts: 'choice'}};
  const go = async (x, up, n = put(x, up.id, 'assistant'), end) => {
    const stop = new AbortController(), me = {};
    await pause(20); // until those that were stopped have ended
    asked.length = steps.length = most = 0;
    if (end) setTimeout(() => stop.abort(), end);
    const result = await compiled(x, up, n, me, {temperature: .6, seed: 5}, stop.signal).catch(e => e.name + ': ' + e.message);
    return {result, text: n.text, book: n.book, use: n.use, most, asked: asked.map(a => ({...a})), grows: steps.every((s, i) => !i || s.startsWith(steps[i - 1])), steps: steps.length};
  };
  const x = fresh(), up = put(x, 0, 'user', question(x, 0, request, [])), n = put(x, up.id, 'assistant');
  out.long = up.long;
  out.whole = await go(x, up, n);
  plan = plans[1];
  const other = put(x, n.id, 'user', question(x, n.id, change, []));
  out.again = [other.long, await go(x, other)];
  plan = plans[0];
  const y = fresh(), task = put(y, 0, 'user', question(y, 0, request, [])), half = put(y, task.id, 'assistant');
  out.halted = await go(y, task, half, 25);
  out.on = await go(y, task, half);
  broken = 'Two';
  out.broken = await go(y, task);
  broken = '';
  plan = 'I would rather not.';
  out.none = await go(y, task);
  const z = fresh(), tale = put(z, 0, 'user', question(z, 0, plans[2], []));
  plan = plans[0];
  out.tale = [tale.long, await go(z, tale)];
  console.log(JSON.stringify(out));
})();
'''
SIGHT = r'''
(async () => {
  const {names, picture, note} = JSON.parse(require('fs').readFileSync(0)), calls = [], none = new AbortController().signal, x = fresh();
  let known = false;
  globalThis.fetch = async (path, o) => {
    calls.push(path);
    if (path === '/see') return (known = true), new Response(JSON.stringify({name: names[1], fine: false}));
    calls.push(JSON.parse(o.body).messages);
    return known ? new Response('{}') : new Response(JSON.stringify({error: {message: 'not seen', code: 'unknown_picture'}}), {status: 409});
  };
  engine = {settings: {context: 65536, eyes: true}, model: {file: 'a', thoughts: 'choice'}};
  photos.set('p', new Blob(['P6']));
  const n = put(x, x.at, 'user', question(x, x.at, 'What is the total?', [picture, note])), ask = () => remembered(x, n.id, none, () => call('/v1/chat/completions', {messages: history(x, n.id)}));
  await seek(x, n, none);
  await ask();
  const size = weigh([picture]), chances = [chance(x, n.id)];
  engine.settings.eyes = false;
  bundles = new WeakMap();
  await call('/v1/chat/completions', {messages: history(x, n.id)});
  engine.settings.eyes = true;
  settings.think = false;
  console.log(JSON.stringify({calls, size, chances: [...chances, chance(x, n.id)], saved: bare(said(n)).includes('\0')}));
})();
'''
LEAVES = r'''
(async () => {
  const {file, plain, asked} = JSON.parse(require('fs').readFileSync(0)), none = new AbortController().signal, out = {wanted: asked.map(depicts), rounds: []}, x = fresh();
  let shown = 0, gone = false;
  globalThis.fetch = async (path, o) => {
    if (path === '/read/page') return calls.push(+o.headers['X-Page']), gone ? new Response('{"error": {"message": "gone"}}', {status: 400}) : new Response(new Blob(['picture'], {type: 'image/jpeg'}));
    if (path === '/see') return calls.push('see ' + o.headers['X-Most']), new Response(JSON.stringify({name: `zerodram:5x6-${String(++shown).padStart(16, '0')}`, fine: true}));
    throw new Error(path);
  };
  let calls = [];
  engine = {settings: {context: 65536, eyes: true}, model: {file: 'a', thoughts: 'choice'}};
  originals.set(file, new File(['%PDF'], file.name));
  const ask = async (text, own = [], more) => {
    calls = [];
    const n = put(x, x.at, 'user', {...question(x, x.at, text, own), ...more});
    const problem = await seek(x, n, none).then(() => '', e => e.message);
    out.rounds.push({calls, problem, files: (n.files || []).map(f => f.name), titles: (n.parts || []).filter(p => !p.file.picture).flatMap(p => [...new Set(passages(p.file).filter(i => p.ids.includes(i.id)).map(i => i.title))]), said: said(n), pictures: area(said(n))});
    put(x, n.id, 'assistant', {text: 'Yes.'});
    return n.id;
  };
  await ask('Explain page 12.', [file]);
  await ask('What does the figure about the lamp show?');
  const keeper = await ask('How many goats did the keeper have?');
  await ask('Now look at the figures, too.', [], {look: keeper});
  await ask('And what is drawn on page 12?');
  gone = true;
  await ask('Explain page 13.');
  await ask('Now look at the figures, too.', [], {look: await ask('What was painted by the brother?')});
  gone = false;
  engine.settings.eyes = false;
  await ask('Explain page 14.');
  engine.settings.eyes = true;
  await ask('What does it say?', [plain]);
  originals.set(plain, new File(['%PDF'], plain.name));
  x.at = 0;
  await ask('What does it say?', [plain]);
  console.log(JSON.stringify(out));
})();
'''
READ = r'''
(async () => {
  const {file, little, wishes} = JSON.parse(require('fs').readFileSync(0)), out = {wishes: wishes.map(wish)}, all = passages(file).map(p => p.id), none = new AbortController().signal;
  globalThis.fetch = async path => new Response(JSON.stringify({choices: [{message: {content: 'lamp, chilos'}}]}));
  engine = {settings: {context: 65536}, model: {file: 'a', thoughts: 'choice'}};
  const ask = async (text, own, parts) => {
    const x = fresh(), n = put(x, x.at, 'user', question(x, x.at, text, own, parts));
    await seek(x, n, none);
    return {x, n, ids: (n.parts || []).flatMap(p => p.ids), size: load(n.parts || []), text: (n.parts || []).map(p => script(p.file, p.ids)[0]).join('')};
  };
  const {x, n} = await ask('Riassumi il documento', [file]), rounds = [];
  for (let o = n;;) {
    const a = put(x, o.id, 'assistant', {text: 'a'}), next = portion(x, a.id, n.task, seen(x, a.id));
    rounds.push({ids: o.portion.flatMap(p => p.ids), size: load(o.portion), given: (o.parts || []).flatMap(p => p.ids), end: !next});
    if (!next) break;
    o = put(x, a.id, 'user', {hidden: true, parts: next.parts, portion: next.portion, task: n.task});
  }
  const keeper = 'What was the name of the lighthouse keeper?', found = await ask(keeper, [file]), begin = grouped(passages(file).slice(0, 12).map(p => ({f: file, p}))), short = f => ({ids: f.ids, size: f.size, text: f.text});
  const read = await ask(keeper, [file], [...begin, ...found.n.parts.map(p => ({...p, ids: p.ids.filter(i => !begin[0].ids.includes(i))}))]), other = await ask(keeper, [file], begin);
  const need = (parts, text = keeper) => lacks([file], text, seen(x, 0, parts), parts);
  const five = async () => { // a short summary, at once and then again with everything
    const {x, n, ids, size} = await ask('Riassumi in 5 punti', [file], begin), after = put(x, n.id, 'assistant', {text: 'a'}), words = {}, best = new Set(ids);
    for (const p of passages(file)) for (const w of p.count.keys()) words[w] = (words[w] || 0) + 1;
    const often = Object.keys(words).filter(w => words[w] > 3 && w.length > 3), share = list => often.filter(w => list.some(p => p.count.has(w))).length / often.length;
    const even = passages(file).filter((_, i, a) => i % Math.ceil(a.length / ids.length) === 0), out = {ids, size, short: n.short, own: share(passages(file).filter(p => best.has(p.id))), even: share(even), said: said(n).includes('that say most about it')};
    file.whole = true;
    const again = put(x, after.id, 'user', question(x, after.id, 'Ora leggi tutto', []));
    await seek(x, again, none);
    file.whole = false;
    return {...out, rest: again.parts.flatMap(p => p.ids)};
  };
  console.log(JSON.stringify({...out, all, rounds, found: short(found), again: read.n.parts.length - begin.length - found.n.parts.length, other: short(other), begin: begin[0].ids,
    little: [(await ask('What does it say?', [little])).ids.length, passages(little).length], both: (await ask(keeper, [little, file])).n.parts.map(p => p.file.name),
    needs: [need([]), need(found.n.parts), need([], 'Riassumi il documento'), need([], 'Riassumi in 5 punti')], five: await five()}));
})();
'''
SOBER = r'''
const plain = x => sober(x, x.at), one = s => { const x = fresh(); put(x, x.at, 'user', {text: s}); return x; }, more = one('hi');
put(more, more.at, 'assistant', {text: '\u{1F600}'});
put(more, more.at, 'user', {text: 'go on'});
const all = JSON.parse(require('fs').readFileSync(0));
console.log(JSON.stringify([...all.map(s => plain(one(s))), plain(more), ...all.map(s => { const x = one(s); return latin(x, x.at); })]));
'''
AVOIDED = r'''
const out = JSON.parse(require('fs').readFileSync(0)).map(([texts, more = {}]) => {
  const x = fresh();
  Object.assign(settings, {system: more.system || ''});
  for (const s of texts) put(x, x.at, 'user', {text: s, ...(more.file && {files: [{name: 'a.txt', text: more.file}]}), ...(more.found && {found: {sources: []}})});
  return avoided(x, x.at);
});
console.log(JSON.stringify(out));
'''
CASES = [
    # text
    ('Hi **you**, *me* and `a <b>`.', 'p(Hi strong(you), em(me) and code(a <b>).)'),
    ('a\nb  \nc', 'p(a\nbbr()c)'),
    ('2 * 3 * 4 and snake_case_name', 'p(2 * 3 * 4 and snake_case_name)'),
    ('**a *b* c** ~~d~~ \\*e\\*', 'p(strong(a em(b) c) s(d) *e*)'),
    ('# A\n\n### B #\n---', 'h1(A)h3(B)hr()'),
    ('> a\n> - b\n\nc', 'blockquote(p(a)ul(li(b)))p(c)'),
    # nothing of this may become an element or a link that does something
    ('<img src=x onerror=alert(1)><script>x</script>', 'p(<img src=x onerror=alert(1)><script>x</script>)'),
    ('[a](javascript:alert(1)) [b](data:text/html,x) ![c](//d.example/x)', 'p(span(a) span(b) span(c))'),
    ('[a](https://b.example/c_(d)?e=1) https://f.example/g.', 'p(a.href=https://b.example/c_(d)?e=1(a) a.href=https://f.example/g(https://f.example/g).)'),
    ('$\\text{<img src=x onerror=alert(1)>}$', 'p(math(mrow(mtext(<img\u00a0src=x\u00a0onerror=alert(1)>))))'),
    # lists
    ('1. a\n   - b\n   - c\n     d\n2. e\n\n   f\n\n3. g', 'ol.start=1(li(aul(li(b)li(c\nd)))li(ep(f))li(g))'),
    ('* a\n+ b\n\n4) c', 'ul(li(a)li(b))ol.start=4(li(c))'),
    ('- [ ] a\n- [x] b', 'ul(li(☐ a)li(☑ b))'),
    # tables
    ('| a | b |\n|:-:|--:|\n| 1 \\| 2 | $x$ |\n| 3 |\n\nd', 'div.class=scroll(table(thead(tr(th.class=center(a)th.class=right(b)))tbody(tr(td.class=center(1 | 2)td.class=right('
     'math(mrow(mi(x)))))tr(td.class=center(3)td.class=right()))))p(d)'),
    ('a | b\nc', 'p(a | b\nc)'),
    # a table right below a line of text, a list or a quote
    ('**A:**\n| b | c |\n|---|---|\n| 10 | d |\ne', 'p(strong(A:))div.class=scroll(table(thead(tr(th(b)th(c)))tbody(tr(td(10)td(d)))))p(e)'),
    ('- a\n| b |\n|---|\n| c |\n\n> d\n| e |\n|---|\n| f |', 'ul(li(a))div.class=scroll(table(thead(tr(th(b)))tbody(tr(td(c)))))blockquote(p(d))'
     'div.class=scroll(table(thead(tr(th(e)))tbody(tr(td(f)))))'),
    ('1. a\n   | b |\n   |---|\n   | c |\n2. d', 'ol.start=1(li(adiv.class=scroll(table(thead(tr(th(b)))tbody(tr(td(c))))))li(d))'),
    ('| a | b |\n|---|--:|\n| ' + 'c ' * 30 + '| 1 |\n---', 'div.class=scroll(table(thead(tr(th.class=long(a)th.class=right(b)))tbody(tr(td.class=long(' + ('c ' * 30).strip() +
     ')td.class=right(1)))))hr()'),
    # formulas
    ('$5 and $10', 'p($5 and $10)'),
    ('$x_i^2 \\le \\frac{1}{2}$', 'p(math(mrow(msubsup(mi(x)mi(i)mn(2))mo(≤)mfrac(mn(1)mn(2)))))'),
    ('\\(\\sqrt[3]{x}\\)', 'p(math(mrow(mroot(mi(x)mn(3)))))'),
    ('$$\n\\sum_{k=1}^n k\n$$', 'div.class=scroll(math.display=block(mrow(munderover(mo(∑)mrow(mi(k)mo.lspace=0.rspace=0(=)mn(1))mi(n))mi(k))))'),
    ('\\[ \\begin{pmatrix} a & b \\\\ c & d \\end{pmatrix} \\]', 'div.class=scroll(math.display=block(mrow(mrow(mo(()mtable(mtr(mtd(mi(a))mtd(mi(b)))mtr(mtd(mi(c))mtd(mi(d))))mo())))))'),
    ('$\\unknown{x}$ $\\frac{1}$ ${$', 'p(math(mrow(mi(unknown)mi(x))) code(\\frac{1}) code({))'),
    ('$A \\xrightarrow[\\Delta]{H^+} B \\rightleftharpoons C$', 'p(math(mrow(mi(A)munderover(mo(→)mpadded.width=+.8em.lspace=.4em(mi.mathvariant=normal(Δ))mpadded.width=+.8em.lspace=.4em(msup(mi(H)mo.lspace=0.rspace=0(+))))mi(B)mo(⇌)mi(C))))'),
    ('$\\underbrace{a}_{n} \\overset{b}{c} {\\rm d}x \\pmod{n}$', 'p(math(mrow(munder(munder(mi(a)mo(⏟))mi(n))mover(mi(c)mi(b))mrow(mrow()mi.mathvariant=normal(d))mi(x)'
     'mrow(mspace.width=.5em()mo(()mi(mod)mspace.width=.3em()mi(n)mo())))))'),
    ('$\\ce{2H2 + O^2- <=> H3C-H}$', 'p(math(mrow(mrow(mn(2)mspace.width=.17em()msub(mi.mathvariant=normal(H)mn(2))mo(+)msup(mi.mathvariant=normal(O)mrow(mn(2)mo.lspace=0.rspace=0(−)))mo(⇌)'
     'msub(mi.mathvariant=normal(H)mn(3))mi.mathvariant=normal(C)mo(−)mi.mathvariant=normal(H)))))'),
    # code, also while it is being written
    ('```py\nif x:  # why\n    return "a"', 'div.class=code(div(span.class=grow(py)button.class=icon(svg)button.class=icon(svg))pre(code(span.class=k(if) x:  span.class=c(# why)\n    '
     'span.class=k(return) span.class=s("a"))))'),
    ('~~~\n```\n~~~\na', 'div.class=code(div(span.class=grow(text)button.class=icon(svg)button.class=icon(svg))pre(code(```)))p(a)'),
]


def page():
    text = FILE.read_text()
    assert text.startswith('R"page(<!doctype html>') and text.endswith('</html>\n)page"\n') and text.count(')page"') == 1
    return text[7:-8]

GROWING = r'''
const text = s => blocks(s.split('\n')).map(([, make]) => make().textContent).join('').replace(/\s+/g, ' ');
console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => [text(s), Array.from({length: s.length + 1}, (_, i) => text(growing(s.slice(0, i))))])));
'''


class Page(unittest.TestCase):
    def test_file(self):
        """One file without anything from elsewhere, that the content security policy of the server allows."""
        text = page()
        for tag in 'style', 'script':
            self.assertEqual((text.count(f'<{tag}>'), len(re.findall(rf'<{tag}\b', text)), text.count(f'</{tag}>')), (1, 1, 1))
        plain = re.sub(r'<(style|script)>.*?</\1>', '', text, flags=re.S)
        self.assertNotRegex(plain, r'\s(style|on\w+)=')
        script = re.search('<script>(.*)</script>', text, re.S)[1]
        self.assertEqual(re.findall(r'.{9}\beval\b', script[:script.index('function apart()')] + script[script.index('const shuttle = '):]), [])  # nothing but the closed frame runs programs
        self.assertNotRegex(script, r'(inner|outer)HTML|insertAdjacent|document\.write|\beval\(|new Function|set\w*\(.style')
        self.assertNotRegex(script, r'\(\?<[=!]')  # macOS 12 does not know these, and then nothing of the page would run
        for language in 'en', 'it':  # a word that has the name of another would take its place
            rest, names, depth = script[script.index(f'\n  {language}: {{') + 8:], [], 0
            for m in re.finditer(r"""'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|(\w+)(?=: )|([{}])""", rest):
                depth += {'{': 1, '}': -1}.get(m[2], 0)
                if depth < 0:
                    break
                names += [m[1]] if m[1] and not depth else []
            self.assertGreater(len(names), 250)
            self.assertEqual([x for x, n in collections.Counter(names).items() if n > 1], [])
        link = "h('a', {href: 'https://github.com/zerodram/zerodram/releases', target: '_blank', rel: 'noopener'}, t('history'))"  # opens in the browser
        self.assertEqual(text.count(link), 1)
        a, b = text.index('- the internet\n'), text.index('const history = ')  # only when somebody turns it on, and only by way of the server
        self.assertEqual(set(re.findall(r'https?://[\w.]+', text[a:b])), {'https://html.duckduckgo.com', 'https://duckduckgo.com'})
        self.assertNotIn('fetch(', text[a:b])
        self.assertEqual({x for x in re.findall(r'https?://[\w.]+', (text[:a] + text[b:]).replace(link, ''))}, {'http://www.w3.org', 'http://schemas.openxmlformats.org'})  # names, not addresses

    def run_script(self, end, data, talks=False):
        """The functions of the page that need no browser, then end. talks: with those for conversations, and 'writing': with what happens while
        somebody writes."""
        script, around = re.search('<script>(.*)</script>', page(), re.S)[1], AROUND if talks else BEGIN
        last = script.index('async function answer(') if talks == 'chapters' else script.index('// While somebody writes') if talks else script.index('// ---', script.index('function extracts('))
        if talks == 'chapters':
            around = around.replace('[foresee, awake, folded] = Array(3)', '[awake, folded, tell] = Array(3)').replace('let early = null;', '')
        if talks == 'writing':
            around = around.replace('[foresee, awake, folded] = Array(3)', '[awake, folded, tell, size, buttons, send] = Array(6)').replace('let early = null;', 'const box = {value: ""}, shopping = () => false; document.getElementById = () => box;')
            key = script.index("$('text').oninput = ")
            end, last = script[key:script.index("$('text').onkeydown = ")] + end, script.index('// Is there no room for this question')
        script = around + "const navigator = {language: 'en'};" + script[:last] + end
        with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf8') as f:  # an argument may have 128 KB at most on Linux
            f.write(script)
            f.flush()
            r = subprocess.run(['node', f.name], input=json.dumps(data), capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-3000:])
        return json.loads(r.stdout)

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_emojis(self):
        """Answers have none, unless somebody asks for them."""
        without = ['Hi!', 'Answer without emojis, please', 'rispondi senza emoji', 'Non usare troppe emoji', "Don't use any emoji.", 'smile at the camera']
        wanted = ['Write five emojis for a birthday', 'Aggiungi qualche faccina', 'Non ti capisco. Usa le emoji!', 'What does this emoji mean?']
        self.assertEqual(self.run_script(SOBER, without + wanted, True), [True] * len(without) + [False] * len(wanted) + [True] * (1 + len(without + wanted)))
        self.assertEqual(self.run_script(SOBER, ['How do I say hello in Japanese?', 'Come si scrive ciao in cinese?', 'Traduci questo'], True)[-3:], [False] * 3)  # letters of other scripts

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_words_of_another_language(self):
        """English words are held back where somebody has written another language, and nobody speaks of English or has written some."""
        italian, others = 'Racconta la storia di Roma per una scuola', ['Erzähle mir die Geschichte der Stadt', 'Cuéntame la historia de España para una clase', 'Raconte la vie des abeilles et les fleurs', 'Conte a história do Brasil para uma escola']
        free = [['Tell me the story of Rome'], ['Write a poem'], ['ok'], [italian + ' in inglese'], ['Traduci questa frase per me'], [italian, 'Who was the king of Rome?'], [italian + ': The fall of Rome']]
        held = [[italian], [italian, 'ora più lungo'], [italian + ' con many esempi']]
        more = [[[italian], dict(system='Answer in English')], [[italian], dict(file='The whale is the largest of all animals, and it lives with others.')], [[italian], dict(found=True)], [[italian], dict(file='La balena è il più grande animale.')]]
        out = self.run_script(AVOIDED, [[x] for x in free + held + [[s] for s in others]] + more, True)
        self.assertEqual(out[:len(free)], [[]] * len(free))
        first, again, less, de, es, fr, pt, *rest = out[len(free):]
        self.assertGreater(len(first), 150)
        self.assertEqual([again, sorted(set(first) - set(less)), rest], [first, ['many'], [[], [], [], first]])
        self.assertEqual([sorted(set(first) - set(x)) for x in (de, es, fr, pt)], [['after', 'her', 'most', 'not', 'such', 'these'], [], [], []])
        self.assertFalse({'come', 'me', 'so', 'no', 'in', 'a', 'i', 'e', 'per', 'on', 'son', 'as', 'or', 'die', 'also', 'war', 'for', 'he', 'can', 'must', 'the', 'and', 'of', 'like', 'one', 'under', 'made', 'was', 'will', 'has', 'some'} & set(first))

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_long_files(self):
        """Of a file that is too long, the passages go to the model that have to do with the question."""
        rng = random.Random(1)
        words = [''.join(rng.choice('bcdfglmnprst') + rng.choice('aeiou') for _ in range(rng.randint(2, 4))) for _ in range(900)]
        line = lambda: ' '.join(rng.choice(words) for _ in range(rng.randint(6, 16))).capitalize() + '.'
        pages = [[' '.join(line() for _ in range(rng.randint(3, 9))) for _ in range(4)] for _ in range(300)]
        pages[186][2] += ' The keeper of the lighthouse was called Ambrose Tully and had eleven goats.'
        pages[240][1] = 'Nel faro c\'è una lampada che pesa quarantadue chili. ' + pages[240][1]
        text = '\n\n'.join(f'[page {i + 1}]\n' + '\n\n'.join(p) for i, p in enumerate(pages))
        out = self.run_script(EXTRACTS, dict(file=dict(name='a.pdf', pages=300, text=text), plain=dict(name='b.txt', text='x' * 5000 + '\n\n' + text)))
        first, later, italian, whole, plain, named = out['parts']
        self.assertTrue(out['same'])  # the passages are the text
        self.assertTrue(out['grows'])  # what the model has read stays the beginning of what it gets later
        for part, most in (first, 6000), (later, 2500), (italian, 6000), (whole, 6000), (plain, 6000):
            self.assertLess(len(part['text']) / 3.4, most * 1.1)
        self.assertIn('Ambrose Tully', first['text'])
        self.assertIn('page 187', first['where'])
        self.assertTrue(first['text'].startswith('[page 1]\n' + pages[0][0]))  # how the file begins
        self.assertEqual(set(first['ids']) & set(later['ids']), set())
        self.assertNotIn('Ambrose Tully', later['text'])  # it was given before
        self.assertIn('quarantadue', italian['text'])
        self.assertGreater(len(whole['where']), 15)  # nothing to look for: a little from everywhere
        self.assertGreater(int(whole['where'][-1].split()[1]), 280)
        self.assertIn('Ambrose Tully', plain['text'])
        self.assertEqual({w for w in named['where']}, {'page 1', 'page 33', 'page 34', 'page 35'})  # somebody asks for them

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_files_of_a_question(self):
        """What was read while the question was written is not looked for again, and a whole document is done bit by bit."""
        rng = random.Random(3)
        words = [''.join(rng.choice('bcdfglmnprst') + rng.choice('aeiou') for _ in range(rng.randint(2, 4))) for _ in range(900)]
        line = lambda: ' '.join(rng.choice(words) for _ in range(rng.randint(6, 16))).capitalize() + '.'
        pages = ['\n\n'.join(' '.join(line() for _ in range(rng.randint(3, 9))) for _ in range(4)) for _ in range(60)]
        pages[41] += ' The keeper of the lighthouse was called Ambrose Tully.'
        document = lambda name, pages: dict(name=name, pages=len(pages), list=[[f'page {i + 1}', p] for i, p in enumerate(pages)])
        bits, whole, none = [('Riassumi il documento', 8000), ('Traduci tutto in inglese', 2500), ('Make an outline', 8000)], ['Riassumi in una frase', 'Fammi 10 domande'], [
            'Riassumi il capitolo 3', 'What is on page 3?', 'Chi era il guardiano?', 'Translate page 7']
        out = self.run_script(READ, dict(file=document('a.pdf', pages), little=document('b.pdf', ['A short text about a lamp.', 'And its end.']), wishes=[t for t, _ in bits] + whole + none), True)
        self.assertEqual(out['wishes'], [dict(parts=n) for _, n in bits] + [dict(all=True)] * len(whole) + [None] * len(none))
        rounds = out['rounds']
        self.assertEqual([i for r in rounds for i in r['ids']], out['all'])  # all of it, in order, and nothing twice
        self.assertEqual([r['ids'] for r in rounds], [r['given'] for r in rounds])
        self.assertGreater(len(rounds), 2)
        self.assertLess(max(r['size'] for r in rounds), 1.4 * 8000)
        self.assertEqual([r['end'] for r in rounds], [False] * (len(rounds) - 1) + [True])
        self.assertIn('Ambrose Tully', out['found']['text'])
        self.assertLess(out['found']['size'], 2200)
        self.assertEqual(out['again'], 0)
        self.assertEqual(out['other']['ids'][:len(out['begin'])], out['begin'])  # the model has read them, so they stay first
        self.assertEqual(len(set(out['other']['ids'])), len(out['other']['ids']))
        self.assertIn('Ambrose Tully', out['other']['text'])
        self.assertEqual(*out['little'])
        self.assertIn('a.pdf', out['both'])
        more, nothing, much, few = out['needs']
        self.assertTrue(0 < more < 2200 and nothing == 0 and much == 8000 and 4900 < few < 5100, out['needs'])
        five = out['five']  # in short: at once, from the passages that say most. The rest comes when somebody wants it
        self.assertEqual(five['ids'][:len(out['begin'])], out['begin'])
        self.assertTrue(4000 < five['size'] < 5000 + sum(r['size'] for r in rounds) * len(out['begin']) / len(out['all']) * 1.1, five['size'])
        self.assertTrue(five['short'] and five['said'])
        self.assertGreater(five['own'], five['even'])
        self.assertEqual(sorted(five['ids'] + five['rest']), out['all'])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_wishes(self):
        """Is a sentence a wish for a file as a whole, or a question for which some passages of it are enough?"""
        kinds = dict(
            bits='''Riassumi questo documento|riassumilo|Fammi un riassunto dettagliato|Fai una sintesi completa del documento|Riassumi bene tutto quanto|riassunto
                Prepara degli appunti ordinati da questo file|Fammi uno schema per ripassare|puoi schematizzare il contenuto?|Riassumi la relazione|Riassumi ciò che è importante
                Mi puoi fare un riassunto per l'esame di domani?|Fammi una mappa concettuale del testo|Quali sono i punti principali del testo?|Summarize the attached report
                Can you summarize this for me?|Make study notes from this pdf|Write a detailed summary of the whole file|Outline this chapter''',
            short='''Riassumi in tre frasi|Riassumi tutto in due righe|Sintetizza in massimo cento parole|Dammi un riassunto di circa 300 parole|Un riassunto veloce
                fammi un breve riassunto di massimo 200 parole|Riassumi la lettera in due frasi|riassunto in poche righe|Summarize the document in five sentences
                give me a two-line summary|Give me the gist in one paragraph|Summarize this in three bullet points|Short summary please''',
            language='''Traduci tutto in inglese|traducimelo|Puoi tradurre il documento in spagnolo?|Mi traduci questa lettera?|Voglio la traduzione del documento in tedesco
                Please translate everything into English|Can you translate the document to French?''',
            all='''Fammi dieci domande di verifica|Creami un quiz a risposta multipla|Interrogami|Fammi un quiz di quindici domande|Preparami un test su tutto il programma
                Generami venti flashcard|Quiz me on this|Correggi gli errori di grammatica|Correggi i refusi|Proofread this essay|Che voto daresti a questo tema?
                Cosa ne pensi di questo testo?|Dammi un parere sul testo|Valuta questo tema''',
            question='''Riassumi il capitolo 3|Riassumi la fotosintesi|Riassumi le differenze tra RNA e DNA|Riassumi quello che hai appena detto|riassumimi il ciclo di Krebs in tre frasi
                Fammi un riassunto del metabolismo dei grassi in cinque punti|Spiegami la sintesi di Williamson|Come avviene la sintesi del glicogeno?|Dove avviene la sintesi dei lipidi?
                Che differenza c'è tra trascrizione e traduzione?|Traduci la parola enhancer|Traduci in inglese il termine "legame a ponte"|Come si traduce promoter?
                Quando si usa il test del chi quadro?|Fammi due domande sulla glicolisi|Fammi una domanda difficile sul ciclo di Calvin|Correggi il mio ragionamento: l'entropia diminuisce sempre
                Analizza la figura 5|Commenta il grafico a pagina 12|Scrivi un tema sulla libertà|In quali appunti si parla di tautomeria?|In tre frasi, che cos'è un enzima?
                Che voto prende chi sbaglia due domande?|Quante pagine ha il documento?|Scrivi una lettera di presentazione|Rifallo più corto|Continua
                Summarize the results of the second experiment|Translate "chromatin" into Italian|Which tests were used in the study?|What does the summary at the end say about costs?
                Is there a review of the literature in it?|Who is the author of the report?|Explain the notes on page 9''')
        kinds = {k: [s.strip() for line in v.split('\n') for s in line.split('|')] for k, v in kinds.items()}
        meaning = dict(bits=dict(parts=8000), short=dict(all=True), language=dict(parts=2500), all=dict(all=True), question=None)
        out = iter(self.run_script("console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(wish)));", [s for v in kinds.values() for s in v], True))
        for kind, sentences in kinds.items():
            for s in sentences:
                with self.subTest(s): self.assertEqual(next(out), meaning[kind])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_files_to_make(self):
        """Does somebody want a file, and which kind? Files that are there already are none, and neither are questions about such files."""
        kinds = dict(
            docx='''Fammi un documento Word sulla fotosintesi|scrivi una relazione in word sul riscaldamento globale|riassumi il pdf in word
                trasforma questo pdf in un file word|convertilo in docx|Write a report about whales as a Word document|make me a word file with a letter to my landlord
                esporta in word|in word per favore|mettilo in un documento word|Crea un .docx con il mio curriculum|Crée un document Word sur les abeilles
                Erstelle ein Word-Dokument über Bienen|Haz un documento de Word sobre las abejas
                genera un documento sulla seconda guerra mondiale con tutti i dettagli|Scrivi un documento sulla storia di Roma|crea un bel documento, lungo e discorsivo, sulla pizza
                write a document about whales|Write me a long, detailed document on the French Revolution|Vorrei un documento completo sulle balene|Mi puoi fare un documento sui vulcani?
                Rédige un document sur les abeilles|Schreib mir ein Dokument über Bienen''',
            xlsx='''crea un file excel con le spese di casa|fammi un foglio di calcolo per il budget|make an Excel spreadsheet of my workouts|Mettimi questi dati in excel
                genera una tabella excel con i verbi irregolari|create an xlsx with ten planets|voglio un excel con le calorie
                puoi farmi un foglio Excel con le entrate?|can you put this into Excel?|fammi un programma di allenamento in excel''',
            pptx='''Fammi una presentazione su Dante|crea 10 slide sulla rivoluzione francese|make a powerpoint about black holes
                prepara una presentazione powerpoint sul clima|create slides on photosynthesis|scrivi una presentazione powerpoint sui vulcani
                dal pdf fammi delle slide''',
            pdf='''scrivi una lettera di dimissioni in pdf|crea un pdf con la ricetta della carbonara|fammi un pdf del riassunto|ora fammi il pdf|save it as a pdf
                generate a PDF with a study plan|Vorrei un PDF con le formule di fisica|pdf''',
            csv='''dammi un csv con le capitali europee|make a CSV of the elements|esporta la tabella in csv''',
            none='''riassumi il pdf|fammi un riassunto del pdf|di cosa parla questo pdf?|fammi un quiz dal pdf|summarize the attached PDF
                what does the word serendipity mean?|give me a word that rhymes with orange|make a list of words|in a word, is it good?|help me excel at math
                I want to excel in my exam|come si crea un pdf?|how do I convert a pdf to word?|scrivi una presentazione di me per il colloquio
                Write a Python script that converts a PDF to Word|cosa c'è nel file excel?|spiegami la tabella del foglio excel|analizza il file excel allegato
                make questions from this pdf|what is a pdf?|Traduci il documento word|correggi gli errori nel documento word|scrivi una poesia sul mare
                fammi 5 domande sulle slide|write a word problem about trains|read the csv and tell me the total|calcola la media dal csv|explain the slides
                scrivi in poche parole|fai un riassunto delle slide della lezione|Create a story about a man who works with Excel files
                Che differenza c'è tra word e pdf?|traduci questo documento|cosa dice il documento?|scrivi un commento al documento|how do I write a document?|come si scrive un documento?
                Mi serve un documento d'identità per viaggiare|Mi serve un documento per entrare in Francia?|fammi un riassunto del documento|fammi cinque domande su un documento storico''')
        kinds = {k: [s.strip() for line in v.split('\n') for s in line.split('|')] for k, v in kinds.items()}
        out = iter(self.run_script("console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(wished)));", [s for v in kinds.values() for s in v], True))
        for kind, sentences in kinds.items():
            for s in sentences:
                with self.subTest(s): self.assertEqual(next(out), None if kind == 'none' else kind)

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_files_to_change(self):
        """What somebody says about a file that was made here gives the whole file anew. A question about it does not."""
        changes = ['e troppo a punti dev essere proprio discorsivo e completo come un vero e proprio libro di testo', 'Aggiungi un capitolo sulla Resistenza', 'Rendilo più lungo', 'too short, make it longer', 'Puoi togliere la tabella?',
                   'add a section about whales', 'manca la conclusione', 'riscrivilo in inglese', 'The second chapter should be simpler']
        others = ['Chi era Churchill?', 'Grazie!', 'Perché la guerra è finita nel 1945?', 'What does the second chapter say?', 'ok', 'Quanto fa 3 per 4?', 'Come si aggiunge una tabella in Word?']
        script = """
          engine = {settings: {context: 32768}, model: {file: 'a'}};
          {
          const data = JSON.parse(require('fs').readFileSync(0)), x = fresh();
          put(x, 0, 'user', question(x, 0, 'Scrivi un documento sulla guerra', []));
          const own = x.nodes[1].make, n = put(x, 1, 'assistant', {text: '# La guerra'}), plain = fresh();
          put(plain, 0, 'user', {text: 'Ciao'}), put(plain, 1, 'assistant', {text: 'Ciao!'});
          console.log(JSON.stringify([own, data.map(s => question(x, n.id, s, [])).map(q => [q.make || null, /Write all of it anew/.test(q.order || '')]), data.map(s => question(plain, 2, s, []).make || null), question(x, n.id, 'Ora fammi una presentazione', []).make]));
          }"""
        own, after, plain, slides = self.run_script(script, changes + others, True)
        self.assertEqual([own, slides], ['docx', 'pptx'])
        self.assertEqual(after, [['docx', True]] * len(changes) + [[None, False]] * len(others))
        self.assertEqual(plain, [None] * len(changes + others))

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_manner(self):
        """What a model is told about its writing, in the language of the first message, and before it what the user wants."""
        first = {'Perch\u00e9 il cielo \u00e8 blu?': 'it', 'Why is the sky blue?': 'en', 'Warum ist der Himmel blau?': 'de', 'Pourquoi le ciel est bleu ?': 'fr', '\u00bfPor qu\u00e9 el cielo es azul?': 'es', 'Por que o c\u00e9u n\u00e3o \u00e9 verde?': 'pt', 'ok': 'en', 'Come stai?': 'it', 'Wie geht es dir?': 'de',
                 'Comment vas-tu ?': 'fr', '\u00bfC\u00f3mo est\u00e1s?': 'es', 'Tell me a story': 'en', 'Quanto fa 12 per 8?': 'it', 'Spiegami i buchi neri': 'it', 'fammi una tabella': 'it', 'Fais une liste de villes': 'fr', 'Escreva um poema': 'pt'}
        script = """
          engine = {settings: {context: 32768}, model: {file: 'a', weights: 3.5e10}};
          const out = {}, system = (x, up, draft) => history(x, up, draft).filter(m => m.role === 'system').map(m => m.content);
          out.first = JSON.parse(require('fs').readFileSync(0)).map(s => { const x = fresh(), up = put(x, 0, 'user', {text: s}); return [system(x, up.id), system(fresh(), 0, s), MANNER]; });
          const x = fresh(), one = put(x, 0, 'user', {text: 'Come stai?'}), two = put(x, one.id, 'assistant', {text: 'Bene'}), three = put(x, two.id, 'user', {text: 'And what is the time in the city?'});
          out.stays = system(x, three.id);
          settings.system = 'Parla come Dante.';
          out.own = system(x, three.id);
          settings.manner = false;
          out.off = system(x, three.id);
          settings.system = ' ';
          out.none = system(x, three.id);
          settings.manner = true;
          engine.model.weights = 1.3e8;
          out.small = system(x, three.id);
          console.log(JSON.stringify(out));"""
        out = self.run_script(script, [*first], True)
        for (text, lang), (said, ahead, manner) in zip(first.items(), out['first']):
            with self.subTest(text):
                self.assertEqual((said, ahead), ([manner[lang]],) * 2)  # what is read while somebody writes stays right
        self.assertEqual(sorted(manner), sorted({*first.values()}))
        self.assertEqual((out['stays'], out['off'], out['none'], out['small']), ([manner['it']], ['Parla come Dante.'], [], []))
        self.assertTrue(out['own'][0].startswith(manner['it']) and out['own'][0].endswith(':\n\nParla come Dante.'))
        self.assertTrue(all(600 < len(s) < 1400 for s in manner.values()))

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_long_documents(self):
        """What asks for one, and how long it gets."""
        sizes = {'Scrivi un documento di 10 pagine sulla fotosintesi': (4000, 5), 'fammi un libro sulla storia di Roma': (8000, 11), 'write a 3,000 words article about whales': (3000, 4), 'Genera un documento sulla seconda guerra mondiale con 12 capitoli': (8400, 12),
                 'Prepara una dispensa di biologia': (4500, 6), 'crea un documento molto dettagliato e discorsivo sulla cellula': (4500, 6), 'Scrivi un vero e proprio libro di testo sulla chimica': (8000, 11), 'Make a PDF of twenty pages about bees': (8000, 11),
                 'puoi scrivermi un manuale di giardinaggio?': (8000, 11), 'scrivi un romanzo di cinque capitoli': (3500, 5), 'Write a book': (8000, 11)}
        usual = ['Scrivi un documento sulla fotosintesi', 'Scrivi un breve documento sui libri', 'Consigliami un libro', 'fammi un riassunto del libro Cuore', 'Crea una presentazione di 20 pagine', 'Quante pagine ha un libro?', 'Scrivi un documento di 2 pagine', 'dammi un libro da leggere',
                 'Come si scrive un libro?', 'Scrivi 200 parole sul mare', 'What is a book?', 'Preparami un foglio Excel completo e dettagliato', 'Ho letto un libro di 300 pagine', 'crea una tabella con 12 capitoli di spesa', 'Fai un libro in 3 righe', 'Riassumi il manuale']
        script = """
          engine = {settings: {context: 32768}, model: {file: 'a'}};
          console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => question(fresh(), 0, s, [])).map(q => [q.long && [q.long.words, q.long.chapters], !!q.long?.tale, q.make || null])));"""
        found = self.run_script(script, [*sizes, *usual], True)
        for text, (long, tale, make) in zip([*sizes, *usual], found):
            with self.subTest(text):
                self.assertEqual(tuple(long or ()), sizes.get(text, ()))
                self.assertEqual(tale, 'romanzo' in text)
        self.assertEqual([make for _, _, make in found][:len(sizes)], ['docx', 'docx', None, 'docx', 'docx', 'docx', 'docx', 'pdf', 'docx', None, 'docx'])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_chapters_at_the_same_time(self):
        """First a plan, then four chapters at once, and one after the other in a story. What can be read only grows."""
        names = ['One', 'Two', 'Three', 'Four', 'Five', 'Six']
        plans = ['# A Book | about it\n\n' + '\n'.join(f'{i + 1}. **{x}** | tells {x}' for i, x in enumerate(names)), 'Title: Another Book\nOne | same\nTwo | same\nNew | what is new\n| Six | "same" |', 'Scrivi un romanzo di sei capitoli']
        text = lambda x: f'## {x}\n\nIt begins.' + ''.join(f' {x} {i}.' for i in range(1, 10))
        out = self.run_script(CHAPTERS, dict(request='Scrivi un libro in sei capitoli sul mare', plans=plans, change='Aggiungi un capitolo sulle novità, in tutto 5000 parole'), 'chapters')
        whole, asked = out['whole'], out['whole']['asked']
        self.assertIs(whole['result'], True, whole)
        self.assertEqual(out['long'], {'words': 4200, 'chapters': 6, 'fixed': True})
        self.assertEqual(whole['text'], '# A Book\n\n' + '\n\n'.join(map(text, names)))
        self.assertEqual((whole['result'], whole['most'], whole['grows'], whole.get('book')), (True, 4, True, None))
        self.assertEqual([a.get('name') for a in asked], [None, *names])
        self.assertEqual([a['beside'] for a in asked[:5]], [0, 0, 1, 2, 3])
        self.assertIn('then 6 chapters', asked[0]['note'])
        first = asked[1]['note'].index('Write only the chapter')
        self.assertTrue(all(a['note'].startswith(asked[1]['note'][:first]) and a['count'] == 1 for a in asked[1:]))  # so the engine reads that once
        self.assertEqual([('opens' in a['note'][first:], 'closes' in a['note'][first:]) for a in asked[1:]], [(True, False)] + [(False, False)] * 4 + [(False, True)])
        self.assertEqual(({a['effort'] for a in asked}, len({a['seed'] for a in asked})), ({'none'}, 7))
        self.assertEqual((whole['use']['completion_tokens'], whole['use']['total_tokens'], whole['use']['first_ms']), (61, 110, 7))
        long, again = out['again']
        self.assertEqual((long['again'], long['words']), (True, 5000))
        self.assertEqual(([a.get('name') for a in again['asked']], again['text']), ([None, 'New'], '# Another Book\n\n' + '\n\n'.join(map(text, ['One', 'Two', 'New', 'Six']))))  # the others stay as they are
        self.assertEqual([a['count'] for a in again['asked']], [3, 3])  # with the document as it was
        halted, on = out['halted'], out['on']
        self.assertTrue(halted['result'].startswith('AbortError'), halted['result'])
        self.assertTrue(whole['text'].startswith(halted['text']) and 'done' in str(halted['book']) or halted['text'] == '# A Book', halted['text'])
        self.assertEqual((on['result'], on['text'].count('## '), on['text'].split('\n')[0]), (True, 6, '# A Book'))
        self.assertTrue(all(a.get('name') for a in on['asked']))  # there is a plan already
        self.assertEqual((out['broken']['result'], len(out['broken']['book']['parts'])), ('Error: the engine has ended', 6))
        self.assertEqual((out['none']['result'], out['none']['text'], out['none'].get('book')), (False, '', None))
        long, tale = out['tale']
        self.assertEqual((long['tale'], tale['most'], [a['count'] for a in tale['asked']]), (True, 1, [1, 1, 3, 5, 7, 9, 11]))

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_formulas_of_a_table(self):
        """The preview of a table shows what its formulas give, and the file has it, too."""
        rows = [['Voce', 'Numero', 'Prezzo', 'Totale'], ['Pane', 2, '1.50', '=B2*C2'], ['Latte', 3, '1.20', '=B3*C3'], ['Uova', 1, '€ 2.80', '=B4*C4'], ['Totale', '=SOMMA(B2:B4)', '20%', '=SUM(D2:D4)']]
        given = {'=D5*C5': 1.88, '=SE(D5>5;"caro";"ok")': 'caro', '=IF(B2=0,0,C2/B2)': .75, '=B2*0,5': 1, '=MEDIA(B2:B4)': 2, '=MAX(C2:C4)-MIN(C2:C4)': 1.6, '=ROUND(D5/3,2)': 3.13, '=SUMIF(A2:A4,"pane",D2:D4)': 3, '=COUNTIF(B2:B4,">1")': 2, '=-2^2': 4,
                 '=(1+2)*3-4/2&"x"': '7x', "=SUM('Altro foglio'!A1:A3)*2": 13, '=10%*50': 5, '=IFERROR(1/0,"no")': 'no', '=IF(AND(B2=2,C2>1),"yes","no")': 'yes', '=COUNTA(A1:A9)': 5, '=SUM(B2:B4,10,B2)': 18, '=1/0': None,
                 '=LOOKUP(A1)': 'unknown', '=SUM(': 'unknown', '=F1': 'circle', '=SUM(E1:F40)': 'circle', '=B2 C2': 'unknown', '=Other!A1': 'unknown'}
        sheets = [['Spesa', rows], ['Altro foglio', [[1], [2], [3.5]]]]
        for i, formula in enumerate(given): sheets.append([f'S{i}', [[0, 0, 0, 0, 0, formula]]])
        script = """
          {
          const sheets = JSON.parse(require('fs').readFileSync(0)), given = sheets.splice(2), out = [];
          for (const [, [r]] of given) {
            const all = [[sheets[0][0], sheets[0][1].map((x, i) => i ? x : [...x, '', r[5]])], sheets[1]], value = reckon(cleared(all));
            try { out.push(value(0, 0, 5)); } catch (e) { out.push(e.message); }
          }
          console.log(JSON.stringify(out));
          }"""
        out = self.run_script(script, sheets, True)
        for (formula, want), got in zip(given.items(), out):
            with self.subTest(formula): self.assertAlmostEqual(got, want, 9) if isinstance(want, float) else self.assertEqual(got, want)

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_archives(self):
        """The archive that a file of an office program is, also from a browser that cannot compress, like the one of macOS 12."""
        parts = {'[Content_Types].xml': '<a/>' * 300, 'word/è.xml': 'perché ' * 99, 'empty': ''}
        for packs in True, False:
            out = self.run_script(f"if (!{json.dumps(packs)}) delete globalThis.CompressionStream; archive(JSON.parse(require('fs').readFileSync(0))).then(async b => console.log(JSON.stringify(Buffer.from(await b.arrayBuffer()).toString('base64'))));", parts, True)
            with self.subTest(packs=packs), zipfile.ZipFile(io.BytesIO(base64.b64decode(out))) as z:
                self.assertIsNone(z.testzip())
                self.assertEqual({n: z.read(n).decode() for n in z.namelist()}, parts)
                self.assertEqual({i.compress_type for i in z.infolist()}, {zipfile.ZIP_DEFLATED if packs else zipfile.ZIP_STORED})

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_questions_for_programs(self):
        """Which questions about texts need a program that goes through all of them: how often something is there, sums, and what many forms say."""
        file = lambda name, *pages: dict(name=name, pages=len(pages), list=[[f'page {i + 1}', p] for i, p in enumerate(pages)])
        word = lambda r, n: ' '.join(''.join(r.choice('aeioulmnrst') for _ in range(r.randrange(4, 9))) for _ in range(n))
        for text, right in (('Mostra il grafico a pagina 12', False), ('Show the chart on page 3', False), ('Fai un grafico dei dati di pagina 12', True), ('Mostra un grafico delle vendite', True), ('Cosa dice il grafico?', False)):
            with self.subTest(text): self.assertEqual(self.run_script(f'console.log(JSON.stringify(plots({json.dumps(text)})));', None, True), right)
        r = random.Random(4)
        files = dict(
            bills=[file(f'bill-{i}.pdf', f"""INVOICE No. {i}\nSupplier: Office Goods, Mill Road 14\nCustomer: {word(r, 2)}\nDate: {i + 3}/05/2026\n{word(r, 2)} 4 x 48.90 = 195.60\n
                Net 195.60\nVAT 22% 43.03\nTotal to pay 238.63 EUR\nThe goods belong to the supplier until everything is paid.""") for i in range(5)],
            papers=[file(f'paper {i}.pdf', *(word(r, 200) for _ in range(4))) for i in range(4)],
            book=[file('book.pdf', *(word(r, 300) for _ in range(20)))],
            account=[file('account.pdf', *('\n'.join(f'{d}/03/2026 {word(r, 2)} {r.randrange(9, 90)},{r.randrange(10, 99)}' for d in range(1, 20)) for _ in range(3)))])
        yes = dict(
            bills="""Fai una tabella con numero, cliente, data e totale di tutte le fatture|Quanto fa la somma dei totali?|Qual è la fattura più alta?|In quali fatture compare il toner?|Crea un Excel con tutte le fatture
                Quanto ha speso in tutto la Rossi?|Make a table of all invoices|How much did Miller pay altogether?|Elenca i clienti|ordina le fatture per data""",
            papers='Quali documenti parlano di clima?|Which files mention the climate?|Quante parole ci sono in tutto?',
            book='Quante volte compare la parola mare?|In quali pagine si parla di Ismaele?|On which pages is Ahab mentioned?|Conta le parole del testo|How many times does the captain speak?',
            account='Quanto ho speso in totale al supermercato?|Qual è la somma dei bonifici?|What is the total of March?')
        no = dict(
            bills='Riassumi questi documenti|Chi è il fornitore?|Cosa significa imponibile?|Scrivi una mail al fornitore|Translate everything into Italian',
            papers="Fai una tabella che confronta i metodi di tutti gli articoli|Qual è l'articolo più interessante?|Qual è il tema comune?|Quanto è importante il clima?",
            book='Quante volte al giorno mangia?|Chi è Ahab?|Cosa conta di più per Ahab?|How many times a day does he pray?|Perché prova un totale disinteresse?|In media quanto dura un viaggio?',
            account='Di che banca è?|Riassumilo|Che cosa ho comprato il 3 marzo?')
        asked = [(right, kind, s.strip()) for right, all in ((True, yes), (False, no)) for kind, v in all.items() for line in v.split('\n') for s in line.split('|')]
        out = self.run_script("const {texts, asked: all} = JSON.parse(require('fs').readFileSync(0)); console.log(JSON.stringify(all.map(([kind, s]) => throughout(texts[kind], s))));", dict(texts=files, asked=[a[1:] for a in asked]), True)
        for (right, kind, s), got in zip(asked, out):
            with self.subTest(f'{kind}: {s}'): self.assertEqual(got, right)

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_numbers(self):
        """Numbers of a table are recognised as a whole: a comma means one thing in all of it. Codes and telephone numbers stay as they are."""
        tables = [([['1.234,50', '7'], ['3,5', '-2']], [[1234.5, 7], [3.5, -2]]), ([['1,234.50', '1,000'], ['3.5', 'x']], [[1234.5, 1000], [3.5, 'x']]), ([['12%', '€ 3.20', '5 kg']], [[.12, 3.2, '5 kg']]),
                  ([['007', '+39 333 1234567', '1.2.3', '12/2026']], [['007', '+39 333 1234567', '1.2.3', '12/2026']]), ([['0', '0.5', '']], [[0, .5, '']])]
        out = self.run_script("console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(t => figured(t).map(r => r.map(x => typeof x === 'object' && x ? x.v : x)))));", [t for t, _ in tables], True)
        for (table, right), got in zip(tables, out):
            with self.subTest(table): self.assertEqual(got, right)

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_charts(self):
        """What a program gives becomes a drawing, or a message that says what is missing."""
        good = [dict(type='bar', title='A & <b>', labels=['x', 'y'], series=[dict(name='n', values=[1, '2,5'])]), dict(type='line', labels=list(range(40)), series=[dict(name='a', values=list(range(40))), dict(name='b', values=[None] * 40)]),
                dict(type='pie', labels=['a', 'b', 'c'], series=[dict(values=[1, 2, 3])]), dict(type='points', series=[dict(name='p', values=[[1, 2], [3, 4]])]), dict(type='cloud', labels=['a'], series=[dict(values=[0])]),
                dict(type='bar', labels=[f'a very long name of a thing {i}' for i in range(12)], series=[dict(values=[-i for i in range(12)])])]
        bad = [dict(), dict(type='bar'), None, dict(type='bar', labels=['a'], series=[dict(values=['x'])])]
        out = self.run_script("console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(x => { try { return figure(plot(x)); } catch (e) { return {error: e.message}; } })));", good + bad, True)
        for x, svg in zip(good, out):
            with self.subTest(x):
                self.assertIsInstance(svg, str, svg)
                self.assertIn(x.get('title', ''), ''.join(ElementTree.fromstring(svg).itertext()))
                self.assertNotRegex(svg, r'NaN|undefined|Infinity|<script')
        for x, r in zip(bad, out[len(good):]):
            with self.subTest(x): self.assertGreater(len(r['error']), 10)
        values = [53560, 47630.47, 1200, 100, 20.5, 2.25, .5, -30]
        svg, = self.run_script("console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(x => figure(plot(x)))));", [dict(type='bar', labels=[f'the name of number {i}' for i in range(8)], series=[dict(values=values)])], True)
        said = [e.text for e in ElementTree.fromstring(svg).iter() if e.text]
        for text in ('53,560', '47,630', '1,200', '100', '20.5', '2.25', '0.5', '-30'):
            with self.subTest(text): self.assertIn(text, said)

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_pictures(self):
        """A model that sees gets the picture itself, and once more if it does not remember it. Others get what was recognised in it."""
        names = ['zerodram:%dx%d-%016x' % x for x in ((3, 4, 1), (5, 6, 2))]
        picture = dict(name='bill.png', picture=True, photo='p', pages=1, list=[['page 1', 'Total 42 euro']], sight=dict(name=names[0], fine=False))
        note = dict(name='note.txt', list=[['', 'Pay it on Monday.']])
        out = self.run_script(SIGHT, dict(names=names, picture=picture, note=note), True)
        paths, asked = [c for c in out['calls'] if isinstance(c, str)], [c for c in out['calls'] if not isinstance(c, str)]
        self.assertEqual(paths, ['/v1/chat/completions', '/see'] + ['/v1/chat/completions'] * 2)
        for name, messages in zip(names, asked):
            before, seen, after = messages[-1]['content']
            self.assertEqual(seen, dict(type='image_url', image_url=dict(url=name)))
            self.assertIn('bill.png', before['text'])
            self.assertTrue('Pay it on Monday.' in after['text'] and after['text'].endswith('What is the total?'), after)
            self.assertNotIn('Total 42', before['text'] + after['text'])
        blind = asked[2][-1]['content']
        self.assertTrue('Total 42 euro' in blind and 'cannot see' in blind and 'Pay it on Monday.' in blind and 'zerodram:' not in blind, blind)
        self.assertGreaterEqual(out['size'], 12)
        self.assertEqual(out['chances'], [.6, .3])  # with thoughts, and without
        self.assertFalse(out['saved'])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_pages_with_figures(self):
        """A model that sees gets the pages of a PDF themselves if somebody asks for what is drawn there, or names a page."""
        rng = random.Random(5)
        words = [''.join(rng.choice('bcdfglmnprst') + rng.choice('aeiou') for _ in range(rng.randint(2, 4))) for _ in range(700)]
        pages = [' '.join(rng.choice(words) for _ in range(150)) + '.' for _ in range(40)]
        for i, s in ((11, 'The tower has nine floors.'), (22, 'Figure 4 shows the lamp and its mirror.'), (30, 'The keeper had seven goats.'), (35, 'The brother painted the door.')):
            pages[i] += ' ' + s
        document = lambda name, pages: dict(name=name, pages=len(pages), list=[[f'page {i + 1}', p] for i, p in enumerate(pages)])
        asked = {'What does the picture show?': True, 'Spiegami la figura 3': True, 'Cosa c\'è a pagina 7?': True, 'Descrivi fig. 2': True, 'Come funziona la fotosintesi?': False,
                 'Can you figure out the answer?': False, 'Immagina di essere un re': False, 'What is a lamp?': False}
        out = self.run_script(LEAVES, dict(file=document('guide.pdf', pages), plain=document('note.pdf', ['Two lamps.', 'And a door.']), asked=list(asked)), True)
        self.assertEqual(out['wanted'], list(asked.values()))
        page, figure, keeper, look, again, gone, brother, lost, blind, text, short = out['rounds']
        self.assertEqual(page['calls'], [12, 'see 784'])
        self.assertEqual((page['files'], page['titles']), (['guide.pdf', 'guide.pdf, page 12'], ['page 1', 'page 12']))  # it is about this page only
        self.assertIn('nine floors', page['said'])
        self.assertIn('<picture name="guide.pdf, page 12">', page['said'])
        self.assertEqual(page['pictures'], 32)
        self.assertNotIn('very small', page['said'])  # its text is there already
        self.assertIn(23, figure['calls'])
        self.assertLessEqual(len(figure['files']), 2)
        self.assertEqual((keeper['calls'], keeper['files']), ([], []))  # nobody has asked for a picture
        self.assertIn('seven goats', keeper['said'])
        self.assertEqual((look['calls'][0], look['titles'], look['problem']), (31, [], ''))
        self.assertGreaterEqual(look['pictures'], 32)
        self.assertEqual((again['calls'], again['pictures']), ([], 0))  # the model has seen it
        self.assertEqual((gone['calls'], gone['files'], gone['titles'], gone['problem']), ([13], [], ['page 13'], ''))  # the text alone will do,
        self.assertEqual((brother['problem'], lost['problem'], lost['pictures']), ('', 'gone', 0))  # but not if somebody wants to see them
        self.assertEqual((blind['calls'], blind['titles']), ([], ['page 14']))
        self.assertEqual((text['calls'], short['calls'][:2]), ([], [1, 2]))  # there cannot be much but drawings

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_compression(self):
        """Notes take the place of the old messages for the model. The conversation itself stays as it is."""
        rng = random.Random(2)
        words = [''.join(rng.choice('bcdfglmnprst') + rng.choice('aeiou') for _ in range(rng.randint(2, 4))) for _ in range(900)]
        talk = [' '.join(rng.choice(words) for _ in range(20 + 130 * (i % 2))) for i in range(24)]
        talk[4] += ' The Bellerophon left the harbour of Leith on a Tuesday.'
        notes = 'Ship: Bellerophon. Open: nothing.'
        out = self.run_script(COMPRESS, dict(talk=talk, notes=notes, context=4096), True)
        self.assertEqual(out['before'][1], 24)
        self.assertEqual(out['stopped'], [False, False])  # as if nothing had happened
        self.assertTrue(out['pressed'] and out['same'])
        self.assertEqual(out['asked'][0]['messages'], out['asked'][1]['messages'])
        full = [dict(role=('user', 'assistant')[i % 2], content=x) for i, x in enumerate(talk)]
        self.assertEqual(out['asked'][1]['messages'][:-1], full)  # so the model has read all but the last message before
        place, = out['places']
        self.assertEqual(place % 2, 1)  # after an answer
        system, *left = out['seen']
        self.assertEqual((system['role'], left), ('system', full[place + 1:]))
        self.assertIn(f'<summary>\n{notes}\n</summary>', system['content'])
        self.assertGreater(len(left), 1)  # the last messages stay
        self.assertLess(out['after'][0], .5 * out['before'][0])
        self.assertFalse(out['again'])  # there is nothing left to compress
        (passage,), message = out['back']
        self.assertIn('harbour of Leith', passage)
        self.assertLess(len(passage), 2500)
        self.assertTrue(message.startswith('<earlier>') and message.endswith('leave from?'))
        self.assertIn(talk[place].split()[-2], out['late'][0])  # from the last old answer, which nobody has replied to
        nothing, (said,) = out['others']
        self.assertIsNone(nothing)
        self.assertIn('harbour of Leith', said)
        self.assertEqual(out['both'], [['a.txt', ''], True, 0])  # the file first, whole, so nobody needs to look into it later
        self.assertEqual(out['branch'], 4)
        # More than the model can read at once, for instance after a change of the model: several times, always with room to write.
        out = self.run_script(COMPRESS, dict(talk=talk, notes=notes, context=1024), True)
        self.assertTrue(out['pressed'] and out['same'])
        self.assertGreater(len(out['places']), 2)
        for x in out['asked'][1:]:
            self.assertLess(x['size'] + 100, 1024)
            self.assertGreater(x['most'], 100)
        self.assertIn(notes, out['asked'][-1]['messages'][0]['content'])  # with what the earlier notes say
        self.assertLess(out['after'][0], 1024 / 2)

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_other_words(self):
        """The model is asked for other words while somebody writes: not too early, not twice for the same, and not again when the question is sent."""
        file = dict(name='a.txt', pages=2, list=[['', 'The keeper of the lighthouse counts the ships. ' * 30], ['', 'A storm broke the lamp last winter. ' * 30]])
        strange = ['guardiano faro', 'guardiano faro isola tempesta', 'guardiano faro isola tempesta inverno', 'cuoco nave porto mercato']
        out = self.run_script(OTHERS, dict(file=file, known='Come faccio a sapere chi conta ships dal lighthouse?', strange=strange), True)
        self.assertEqual((out['known'], out['early']), ('', None))  # the file has these words; two words are not a question yet
        self.assertEqual(out['same'], [' lighthouse, keeper'] * 2 + [1])
        self.assertEqual(out['sent'], [' lighthouse, keeper'] * 2 + [2])
        self.assertEqual((out['left'], out['stopped'], out['enough']), (['AbortError', 3], 1, ''))
        self.assertEqual(out['asked'], [strange[1], strange[3], strange[1]])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_a_question_while_it_is_written(self):
        """The model reads the finished words. After a pause it reads all of it and what comes before an answer. Nothing twice."""
        words = ['What does a lighthouse', ' keeper do in winter?']
        out = self.run_script(WRITTEN, words, 'writing')
        texts, asked = [m[-1] for m, *_ in out['asked']], out['asked']
        self.assertTrue(all(len(m) == 1 and most == 0 and store is False for m, most, _, store in asked), asked)
        self.assertGreater(out['typed'], 1)
        for text, (_, _, open, _) in zip(texts, asked):
            if open:  # its last word is complete
                self.assertRegex(' '.join(words).replace('  ', ' ') + ' ', '^' + re.escape(text) + r'\s')
        self.assertEqual(asked[out['still'] - 1][0::2], [[words[0]], False])
        self.assertEqual(asked[-1][0::2], [[''.join(words)], False])
        self.assertEqual([open for *_, open, _ in asked].count(False), 2, asked)
        self.assertEqual(len({(t, a[2]) for t, a in zip(texts, asked)}), len(asked))
        self.assertEqual((out['fits'], out['needed']), ([True, True, False], [True, False, True, False]))

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_growing(self):
        """An answer is shown while it is written. No mark is seen that means something, and nothing that goes away again."""
        texts = ['The **light phase** makes `ATP`, and $E = h\\nu$ in *little* time costs 5$ or $7, so \\(x^2\\) ends, ~~no~~ **yes** [1]. See [here](https://a.it/b_c), [2].',
                 '# Title\n\n- **one**: a\n- two\n  - deeper *still*\n\n1. first\n2. second `a*b`\n\n> **quoted**\n\n---\n\n2024 was a year. 12. No', '2 * 3 * 4 = 24, a_b_c ** 2 and __init__',
                 'It is $6CO_2 + 6H_2O \\rightarrow C_6H_{12}O_6$ at $25 \\text{ C}$, for $10^{-7}$ or $20 a month, |x| = 3.\n\n'
                 '$$\\Delta G = \\left(\\frac{\\partial H}{\\partial T}\\right)_p - \\sqrt{2}\\sum_{i=1}^n x_i$$\n\n| $T$ | **Name of it** |\n| :--- | ---: |\n| $\\alpha$ | $1$ |',
                 'Look 🧪:\n\n| Name | Mass |\n|---|---:|\n| **H** | `1` |\n| He | $4$ |\n\nEnd.', 'So\n\n```python\nx = "**a🧪**" # `b`\n```\n\nand\n\n$$\n\\frac{a}{b}\n$$\n\n\\[a = b\\]\n\nend']
        for source, (whole, shown) in zip(texts, self.run_script(GROWING, texts)):
            self.assertEqual(shown[-1], whole)
            for i, s in enumerate(shown):
                self.assertTrue(whole.startswith(s.strip()), (source[:i], s))
            late = max(i - max(j for j in range(i + 1) if shown[j] != shown[j - 1] or not j) for i in range(len(shown)))
            self.assertLess(late, 32)  # letters that nobody sees yet

    def test_a_text_that_grows(self):
        """While an answer is written, only what changes is made again. In the end it is the same as if it had come at once."""
        rng = random.Random(4)
        word = lambda: rng.choice('guerra pace **storia** `x_1` *città* governo $x^2$ alleanza [a](https://b.c/d) 1945 ~~no~~'.split())
        said = lambda n: ' '.join(word() for _ in range(n)) + '.'
        parts = [lambda: '## ' + said(3), lambda: said(40), lambda: '- ' + said(5) + '\n- ' + said(4) + '\n  - ' + said(3) + '\n\n  ' + said(5) + '\n- ' + said(2), lambda: '1. ' + said(4) + '\n2. ' + said(3),
                 lambda: '| a | b |\n|---|---:|\n' + '\n'.join(f'| {said(2)} | {rng.random():.2f} |' for _ in range(5)), lambda: '```python\n' + '\n'.join(f'def f{i}(x):  # {i}\n    return "a" * {i}' for i in range(rng.choice([2, 150]))) + '\n```',
                 lambda: '> ' + said(9) + '\n> - ' + said(3), lambda: '$$\n\\frac{a}{b}\n$$', lambda: '---', lambda: '```run\nprint(1)\n```', lambda: 'a:\n```\nplain\n```\nb', lambda: '- x\n  ```js\n  let a = 1;\n  ```\n- y']
        texts = ['\n\n'.join(rng.choice(parts)() for _ in range(14)) for _ in range(12)] + ['```html\n<html><body>a</body></html>', 'a\n\n```js\nconst a = `b', '| a | b |\n|---|---|\n| 1 |', '- a\n\n\n\n- b']
        script = """
          Object.assign(Node.prototype, {
            append(...x) { for (const e of x) (e instanceof Node && (e.box = this), this.children.push(e)); }, remove() { this.box.children.splice(this.box.children.indexOf(this), 1); },
            replaceWith(e) { this.box.children[this.box.children.indexOf(this)] = e; e.box = this.box; }, replaceChildren(...x) { this.children = []; this.append(...x); }});
          Object.defineProperty(Node.prototype, 'lastChild', {get() { return this.children.at(-1); }});
          let seed = 1;
          const random = () => (seed = (seed * 1103515245 + 12345) & 0x7fffffff) / 0x7fffffff, made = [];
          for (const text of JSON.parse(require('fs').readFileSync(0))) for (const most of [9, 200]) {
            const box = new Node('div'), whole = new Node('div'), first = new Node('div');
            for (let k = 0; k < text.length;) render(box, text.slice(0, k += 1 + Math.floor(random() * most)), true);
            const early = box.children[0];
            render(box, text);
            render(whole, text);
            made.push([show(box) === show(whole), box.children.length === whole.children.length, text.length < 900 || early === box.children[0]]);
          }
          console.log(JSON.stringify(made));"""
        self.assertEqual(self.run_script(script, texts), [[True, True, True]] * 2 * len(texts))

    def test_text(self):
        out = self.run_script(END, [c for c, _ in CASES])
        for (text, want), got in zip(CASES, out['answers']):
            with self.subTest(text):
                self.assertEqual(got, want)
        self.assertEqual(out['words']['en'], out['words']['it'])


if __name__ == '__main__':
    unittest.main()
