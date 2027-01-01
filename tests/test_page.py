"""The chat page: what a model writes becomes text and a few harmless elements, never HTML. Needs node, else only the
form of the file is checked."""
import base64
import collections
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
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
# Every rule of the page with texts that could make it run for ever: first what collects those that are put together while the page starts.
RULES = r'''const Rule_ = RegExp, made_ = [];
globalThis.RegExp = new Proxy(Rule_, {construct(_, a) { const rule = new Rule_(...a); made_.push([rule.source, rule.flags, 0]); return rule; }});
''', r'''
const slow = [], signs = ['1', '1 ', '1,1', 'a', 'a ', 'ab ', ' ', '\n', '\n- ', '.', ', ', '-', '- ', '| ', '*', '[', '(', '/', '# a\n'];
rules: for (const [body, flags, line] of [...JSON.parse(require('fs').readFileSync(0)), ...made_]) {
  let rule;
  try { rule = new Rule_(body, flags.replace(/[gy]/g, '')); } catch { continue; } // two divisions in one line
  const plain = body.replace(/\\[pP]\{[^}]*\}|\\\w|\(\?[:=!<]+/g, ' '), own = new Set([...plain.matchAll(/[\p{L}\d'’]{1,16}/gu)].map(m => m[0]));
  for (const [, a, b] of body.matchAll(/(\p{L}+)\[(\p{L}+)\]/gu)) for (const c of b) own.add(a + c);
  for (const [, a] of body.matchAll(/(\p{L}{2,})\?/gu)) own.add(a.slice(0, -1));
  const words = [...own], texts = new Set([...signs, ...words.flatMap(w => [w, w + ' '])]);
  for (const front of ['', ...words.slice(0, /^(?:\(\?:)?\^/.test(body) ? 6 : 1).map(w => w + ' ')]) for (const text of texts) for (let k = 14, ms = 0; k <= 26; k += ms > 4 ? 1 : 6) {
    const one = front + text.repeat(k) + ' x?', time = () => { const t = performance.now(); rule.test(one); return performance.now() - t; };
    if ((ms = time()) > 250 && time() > 250) { slow.push([line, front + text, k, Math.round(ms), body.slice(0, 200)]); continue rules; }
  }
}
console.log(JSON.stringify(slow));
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
  const words = JSON.parse(require('fs').readFileSync(0)), asked = [], out = {asked};
  let pause;
  globalThis.remember = () => {};
  globalThis.fetch = async (path, o) => {
    const b = JSON.parse(o.body);
    asked.push([b.messages.map(m => m.content), b.max_tokens, b.continue_final_message, b.store]);
    return new Response('data: [DONE]\n\n');
  };
  engine = {settings: {context: 65536}, model: {file: 'a', thoughts: 'choice'}};
  talk = fresh();
  await new Response('').text(); // node loads this part now
  // A clock of its own: on a slow computer the real one shows a pause where there is none.
  let time = Date.now(), count = 0;
  const jobs = new Map(), rest = async () => { for (let i = 0; i < 12; i++) await new Promise(f => setImmediate(f)); };
  Date.now = performance.now = () => time;
  globalThis.setTimeout = (f, ms = 0, ...all) => (jobs.set(++count, {at: time + ms, go: () => f(...all)}), count);
  globalThis.clearTimeout = id => void jobs.delete(id);
  pause = async ms => {
    for (const end = time + ms;;) {
      await rest();
      const [id, job] = [...jobs].sort((a, b) => a[1].at - b[1].at)[0] || [];
      if (!job || job.at > end) return time = end;
      jobs.delete(id);
      time = Math.max(time, job.at);
      job.go();
    }
  };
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
  // The next message in the same chat.
  out.asked = asked.slice();
  const up = put(talk, talk.at, 'user', question(talk, talk.at, 'write a letter to my landlord', [], []));
  talk.at = put(talk, up.id, 'assistant', {text: 'Dear Mr Hill,\n\nthe heating is broken.'}).id;
  box.value = '';
  asked.length = 0;
  foresee();
  await pause(3000);
  out.early = asked.splice(0).map(([m]) => m.at(-1));
  await type('make it ');
  await pause(400);
  out.later = asked.map(([m]) => m.at(-1));
  out.lead = led(question(talk, talk.at, 'make it', [], []));
  out.general = led(question(talk, talk.at, '', [], []));
  clearTimeout(foresee.wait);
  console.log(JSON.stringify(out));
})();
'''
# Requests that are sent at once: [number of the chat, text]. What is asked before the answer to each of them.
PINNED = r'''
(async () => {
  const out = [], chats = {};
  let asked;
  globalThis.paint = () => {};
  globalThis.fetch = async (path, o) => {
    const b = JSON.parse(o.body), told = path.endsWith('/hasten');
    asked.push(told ? b.id : {texts: b.messages.map(m => [m.role, m.content]), most: b.max_tokens, open: b.continue_final_message, store: b.store});
    return new Response(told ? '{}' : [2, 5].map(done => `data: {"id":"r1","progress":{"done":${done},"total":9}}\n\n`).join('') + 'data: [DONE]\n\n');
  };
  engine = {settings: {context: 65536}, model: {file: 'a', thoughts: 'choice'}};
  for (const [name, text, how = {}] of JSON.parse(require('fs').readFileSync(0))) {
    const x = chats[name] ||= fresh(), me = {stop: new AbortController()};
    x.temporary = how.temporary;
    settings.system = how.system || '';
    engine.settings.alone = how.alone;
    const up = put(x, x.at, 'user', question(x, x.at, text, [], []));
    asked = [];
    await pin(x, up, me, {});
    put(x, up.id, 'assistant', {text: 'Here it is.'});
    out.push({asked, done: me.progress?.done, begins: !asked.length || said(up).startsWith(asked[0].texts.at(-1)[1])});
  }
  console.log(JSON.stringify(out));
})();
'''
# A long document: the stand-in makes the plan it is given, and writes every chapter in ten pieces.
CHAPTERS = r'''
(async () => {
  const {request, plans, change} = JSON.parse(require('fs').readFileSync(0)), out = {}, asked = [], pause = ms => new Promise(f => setTimeout(f, ms));
  let running = 0, most = 0, plan = plans[0], broken = '', steps = [];
  globalThis.paint = n => steps.push(n.text);
  globalThis.preserve = () => {};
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
  settings.think = true; // nobody can turn it on now, but chance() still knows it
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
put(more, more.at, 'user', {hidden: true, text: 'It printed: \u{1F600} emoji. Write in Italian, the language of the question'}); // a note of the app is no word of theirs
if (!latin(more, more.at)) throw new Error('a note counts');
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
    ('H<sub>2</sub>O and 5 m<sup>2</sup>', 'p(H sub(2)O and 5 m sup(2))'.replace('H ', 'H').replace('m ', 'm')),
    # nothing of this may become an element or a link that does something
    ('<img src=x onerror=alert(1)><script>x</script>', 'p(<img src=x onerror=alert(1)><script>x</script>)'),
    ('[a](javascript:alert(1)) [b](data:text/html,x) ![c](//d.example/x)', 'p(span(a) span(b) span(c))'),
    ('[a](https://b.example/c_(d)?e=1) https://f.example/g.', 'p(a.href=https://b.example/c_(d)?e=1(a) a.href=https://f.example/g(https://f.example/g).)'),
    ('$\\text{<img src=x onerror=alert(1)>}$', 'p(math(mrow(mtext(<img\u00a0src=x\u00a0onerror=alert(1)>))))'),
    # lists
    ('1. a\n   - b\n   - c\n     d\n2. e\n\n   f\n\n3. g', 'ol.start=1(li(aul(li(b)li(c\nd)))li(ep(f))li(g))'),
    ('* a\n+ b\n\n4) c', 'ul(li(a)li(b))ol.start=4(li(c))'),
    ('- [ ] a\n- [x] b', 'ul(li.class=tick(☐ a)li.class=tick(☑ b))'),
    # tables
    ('| a | b |\n|:-:|--:|\n| 1 \\| 2 | $x$ |\n| 3 |\n\nd', 'div.class=scroll(table(thead(tr(th.class=center(a)th.class=right(b)))tbody(tr(td.class=center(1 | 2)td.class=right('
     'math(mrow(mi(x)))))tr(td.class=center(3)td.class=right()))))p(d)'),
    ('a | b\nc', 'p(a | b\nc)'),
    ('| a | b |\n|---|---|\n| `||` | `x || y` |', 'div.class=scroll(table(thead(tr(th(a)th(b)))tbody(tr(td(code(||))td(code(x || y))))))'),  # an operator is no border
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
    ('```py\nif x:  # why\n    return "a"', 'div.class=code(div(span.class=grow(Python)button.class=view(Run)button.class=icon(svg)button.class=icon(svg))div.class=body(div.class=nums()pre(code(span.class=k(if) x:  span.class=c(# why)\n    '
     'span.class=k(return) span.class=s("a")))))'),
    ('~~~\n```\n~~~\na', 'div.class=code(div(span.class=grow(Text)button.class=icon(svg)button.class=icon(svg))div.class=body(div.class=nums()pre(code(```))))p(a)'),
]


TOLD = re.compile(r'\n\n\(You cannot calculate reliably.*\)\Z', re.S)  # how programs work, after the first question of every chat


def untold(text):
    return TOLD.sub('', text)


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
        self.assertEqual(re.findall(r'.{9}\beval\b', script[:script.index('function probe(')] + script[script.index('const WRONG = '):script.index('function apart()')] + script[script.index('const shuttle = '):]), [])  # nothing but the closed frame runs programs
        self.assertNotRegex(script, r'(inner|outer)HTML|insertAdjacent|document\.write|\beval\(|new Function|set\w*\(.style')
        self.assertNotRegex(script, r'\(\?<[=!]')  # macOS 12 does not know these, and then nothing of the page would run
        self.assertNotRegex(script, r'onkey(?:down|press)(?:: | = )\(?\w*\)? => (?!\{)')  # a handler whose value is false takes the key away: nobody could type in the field
        names = collections.Counter(re.findall(r'^(?:(?:async )?function\*? |const |let |class )(\w+)', script[:script.index('const STARS = ')] + script[script.index('const PLAY = '):script.index('const SAMPLES = ')] + script[script.index('const sampled = '):], re.M))  # without the examples
        self.assertGreater(len(names), 400)
        self.assertEqual([x for x, n in names.items() if n > 1], [])  # the last function of a name would take the place of the others, without a word
        for language in 'en', 'it':  # a word that has the name of another would take its place
            rest, names, depth = script[script.index(f'\n  {language}: {{') + 8:], [], 0
            for m in re.finditer(r"""'(?:\\.|[^'\\])*'|"(?:\\.|[^"\\])*"|(\w+)(?=: )|([{}])""", rest):
                depth += {'{': 1, '}': -1}.get(m[2], 0)
                if depth < 0:
                    break
                names += [m[1]] if m[1] and not depth else []
            self.assertGreater(len(names), 250)
            self.assertEqual([x for x, n in collections.Counter(names).items() if n > 1], [])
        link = "h('a', {href: 'https://github.com/zerodram/zerodram' + where, target: '_blank', rel: 'noopener'}, t(word))"  # opens in the browser
        self.assertEqual(text.count(link), 1)
        a, b = text.index('- the internet\n'), text.index('const history = ')  # only when somebody turns it on, and only by way of the server
        self.assertEqual(set(re.findall(r'https?://[\w.]+', text[a:b])), {'https://html.duckduckgo.com', 'https://duckduckgo.com'})
        self.assertNotIn('fetch(', text[a:b])
        self.assertEqual({x for x in re.findall(r'https?://[\w.]+', (text[:a] + text[b:]).replace(link, ''))}, {'http://www.w3.org', 'http://schemas.openxmlformats.org'})  # names, not addresses

    def run_script(self, end, data, talks=False):
        """The functions of the page that need no browser, then end. talks: with those for conversations, and 'writing': with what happens while
        somebody writes."""
        script, around = re.search('<script>(.*)</script>', page(), re.S)[1], AROUND if talks else BEGIN
        if talks == 'files':
            around = (FILE.parent.parent / 'tests' / 'dom.js').read_text() + AROUND.replace('document = {documentElement: {}}', 'document = nodocument')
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
    def test_no_rule_takes_for_ever(self):
        """A rule that can read the same words in two ways needs twice the time for every word more: in 4.1.1 a message that began with thirty digits stopped the window. So each rule
        gets its own words, numbers and signs up to 26 times."""
        literal = r'/((?:[^/\\\n\[*]|\\.|\[(?:[^\]\\\n]|\\.)*\])(?:[^/\\\n\[]|\\.|\[(?:[^\]\\\n]|\\.)*\])*)/([dgimsuvy]*)'
        rules = {m.groups(): n for n, line in enumerate(page().split('\n'), 1) for m in re.finditer(literal, line) if re.search(r'[+*{]', m[1])}
        self.assertGreater(len(rules), 800)
        script = re.search('<script>(.*)</script>', page(), re.S)[1]
        whole = RULES[0] + AROUND + "const navigator = {language: 'en'};" + script[:script.index('// While somebody writes')] + RULES[1]
        with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf8') as f:
            f.write(whole)
            f.flush()
            r = subprocess.run(['node', f.name], input=json.dumps([[*k, n] for k, n in rules.items()]), capture_output=True, text=True, timeout=300)
        self.assertEqual(r.returncode, 0, r.stderr[-3000:])
        self.assertEqual(json.loads(r.stdout), [])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_numbers_that_no_program_has_printed(self):
        """An answer that says nothing of what was calculated, but something else. Whoever rounds, or writes another unit, says it."""
        question = 'A test finds 95% of the sick, and 4% of the healthy are positive. 0.8% are sick.'
        cases = [[['0.8197838'], question, 'It is 81.98%.'], [['0.8197838'], question, 'It is 82 percent.'], [['0.8197838'], question, 'It is 3.2%.'], [['0.8197838'], question, 'It is certain.'], [['5400'], '', 'It takes 90 minutes.'],
                 [['1250000.5'], '', 'Sono 1.250.000,50 €'], [['1250000.5'], '', 'Ce sont 1 250 000,5 €'], [['1250000.5'], '', 'Sono 1.520.000,50 €'], [['8'], '', 'It takes 19 moves.'], [['95 and 4'], question, 'It is 17.5%.'],
                 [['45.596'], '12,0 g di H2', 'Da 12,0 g di H2 si formano 51,007 g di NH3.'], [['45.596'], '12,0 g di H2', 'Da 12,0 g di H2 si formano 45,6 g di NH3, e non 60,8.'], [['165 561 396'], '', 'È 165, e al contrario 561.'],
                 [['Anna', '3'], '', 'Anna ha 47 anni.'], [['17.25'], '', '```\n17.25\n```\n\nIt is 19.']]
        self.assertEqual(self.run_script("console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(x => disregards(...x))));", cases, True), ['', '', '3.2', '', '', '', '', '1.520.000,50', '', '', '51,007', '', '', '', '19'])
        same = [('3.33333333333333', 'Ci metti 3 ore e 20 minuti.'), ('205', 'Dura 3 ore e 25 minuti.'), ('15.75', 'Arrivi alle 15:45.'), ('5.332', 'Devi correre a 5 minuti e 20 secondi al km.'), ('2.78', 'Pesa 2 kg e 780 g.'), ('1687.5', 'Spendi circa 1.700 euro.'),
                ('8.26923076923077', 'Servono 9 pullman.'), ('2522880000', 'Sono circa 2,5 miliardi di secondi.'), ('25.0', 'Va a 90 km/h.'), ('0.0277777777777778', 'La probabilità è 1 su 36.'), ('0.0277777777777778', 'It is \\(\\frac{1}{36}\\).'), ('0.00274', 'Una su 365.'),
                ('0.00044668', 'Sono 4,47 × 10⁻⁴ mol/L.'), ('45.596', 'Sono $45{,}6$ g.'), ('358.8\n299', 'Conviene quello annuale: risparmi 59,80 €.'), ('1.15', 'È salito del 15%.'), ('1/130', 'Circa lo 0,77%.'), ('45', 'Sono 4,5 cm.'), ('0.785398', "L'angolo è di 45 gradi."),
                ('2027-03-28', 'Am 28.03.2027.'), ('78.5398', "L'area è 25π cm²."), ('14 settimane', 'Ci vogliono 98 giorni, cioè 14 settimane.'),
                ('4554', 'Dura 1 ora, 15 minuti e 54 secondi.'), ('128', 'Mancano 18 settimane e 2 giorni.'), ('1.5', "Ci metti un'ora e mezza, quindi arrivi alle 16:30."), ('1.7526', 'È alto un metro e 75.'), ('0.0277777777777778', 'Hai una possibilità su 36.'), ('1200', 'Sono 100 euro al mese.')]
        other = [('3.33333333333333', 'Ci metti 3 ore e 33 minuti.', '33'), ('205', 'Dura 3 ore e 35 minuti.', '35'), ('2.75', 'Ci metti 2 ore e 75 minuti.', '75'), ('11592.74', 'Sono 11.500 euro.', '11.500'), ('14.2', 'Ci vogliono 20 anni.', '20'), ('0.1388888', 'La probabilità è 7/36.', '36'), ('51', 'Costano 54 euro.', '54')]
        known = [('357.0', 'quanto è il 15% di 2380?', 'Il 15% di 2380 euro è 375 euro.', '375'), ('600', 'quanto guadagno con 25 ore a 24 euro?', '25 ore a 24 euro fanno 660 euro.', '660'),
                 ('4.716666666666667', 'quanto ci metto a fare 283 km a 60 km/h?', 'Per 283 km a 60 km/h ci metti 4 ore e 43 minuti.', ''), ('962.5', 'ho 1000 euro, quanto mi resta?', 'Dei tuoi 1.000 euro ti restano 926,50 euro.', '926,50')]
        cases = [[[o], '', a] for o, a in same] + [[[o], '', a] for o, a, _ in other] + [[[o], q, a] for o, q, a, _ in known]
        got = self.run_script("console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(x => disregards(...x))));", cases, True)
        self.assertEqual([(a, g) for (_, a), g in zip(same, got) if g], [])
        self.assertEqual(got[len(same):], [w for *_, w in other + known])
        empty = ['Keine Lösung gefunden', 'Aucune solution', 'Ninguna solución', 'Nenhuma solução', 'Nessun numero trovato', 'Non ci sono soluzioni', 'Not found', '(None, inf)', 'Errore: nessuna soluzione', "Non c'è soluzione", 'Nothing found', 'Nichts gefunden', "Il n'y a pas de solution"]
        full = ['0', 'False', 'Non è un numero primo', 'Nessun resto', 'No', 'Trovato: 8', 'Non è una soluzione', 'Not a solution', 'x ist keine Lösung', 'Nessun errore trovato', 'No duplicates found', 'Keine Fehler gefunden']
        self.assertEqual(self.run_script("console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(output => hollow({output, files: [], charts: [], tables: []}))));", empty + full, True), [True] * len(empty) + [False] * len(full))
        found = ['8', 'Moves: 8', 'inf', 'Moves: inf minutes', '[]', 'Solutions: []\nNone', 'Informazioni: nessuna', 'Nessuna soluzione trovata', 'None of 12', '8\nNone', 'infine', 'x = 3\ny = None']
        self.assertEqual(self.run_script("console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(output => hollow({output, files: [], charts: [], tables: []}))));", found, True), [False, False, True, True, True, True, False, True, False, False, False, False])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_emojis(self):
        """Answers have none, unless somebody asks for them."""
        without = ['Hi!', 'Answer without emojis, please', 'rispondi senza emoji', 'Non usare troppe emoji', "Don't use any emoji.", 'smile at the camera']
        wanted = ['Write five emojis for a birthday', 'Aggiungi qualche faccina', 'Non ti capisco. Usa le emoji!', 'What does this emoji mean?']
        self.assertEqual(self.run_script(SOBER, without + wanted, True), [True] * len(without) + [False] * len(wanted) + [True] * (1 + len(without + wanted)))
        self.assertEqual(self.run_script(SOBER, ['How do I say hello in Japanese?', 'Come si scrive ciao in cinese?', 'Traduci questo'], True)[-3:], [False] * 3)  # letters of other scripts

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_words_of_another_language(self):
        """English words are held back where somebody has written another language, and nobody speaks of English or has written some. Not those that
        are said there, too."""
        italian, others = 'Racconta la storia di Roma per una scuola', ['Erzähle mir die Geschichte der Stadt', 'Cuéntame la historia de España para una clase', 'Raconte la vie des abeilles et les fleurs', 'Conte a história do Brasil para uma escola']
        free = [['Tell me the story of Rome'], ['Write a poem'], ['ok'], [italian + ' in inglese'], ['Traduci questa frase per me'], [italian, 'Who was the king of Rome?'], [italian + ': The fall of Rome']]
        held = [[italian], [italian, 'ora più lungo'], [italian + ' con many esempi']]
        more = [[[italian], dict(system='Answer in English')], [[italian], dict(file='The whale is the largest of all animals, and it lives with others.')], [[italian], dict(found=True)], [[italian], dict(file='La balena è il più grande animale.')]]
        out = self.run_script(AVOIDED, [[x] for x in free + held + [[s] for s in others]] + more, True)
        self.assertEqual(out[:len(free)], [[]] * len(free))
        first, again, less, de, es, fr, pt, *rest = out[len(free):]
        self.assertGreater(len(first), 3000)
        self.assertEqual([again, sorted(set(first) - set(less)), rest], [first, ['Many', 'many'], [[], [], [], first]])
        self.assertEqual([es, fr], [pt, pt])
        self.assertGreater(len(set(first) - set(pt)), 500)  # some are at home in one of the languages, or a word of it begins like them
        self.assertFalse({'population', 'institutions', 'will'} & set(pt))
        self.assertEqual(sorted(set(pt) - set(de)), ['Her', 'Most', 'Not', 'Such', 'These', 'her', 'most', 'not', 'such', 'these'])
        self.assertLessEqual({'became', 'becoming', 'However', 'however', 'gradually', 'population', 'institutions', 'throughout'}, set(first))
        self.assertFalse({'Population', 'Became'} & set(first))  # a name, or a title
        self.assertFalse({'come', 'me', 'so', 'no', 'in', 'a', 'i', 'e', 'per', 'on', 'son', 'as', 'or', 'die', 'war', 'for', 'he', 'can', 'must', 'the', 'and', 'of', 'like', 'one', 'under', 'made', 'was', 'has', 'some'} & set(first))
        said = 'team budget query data lake quality analysis marketing meeting file link mouse feedback deadline workout snack smartphone learning working thinking experience writing give paint boat sake sense shelf ready breaking weekly loans size cooling'
        self.assertEqual(set(said.split()) & set(first), set())  # people say these in other languages, too, or a word begins with them: wasabi, giveaway, paintball
        self.assertEqual([len(x) for x in (first, pt)], [len(set(x)) for x in (first, pt)])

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
            language='''Correggi gli errori di grammatica|Correggi i refusi|Proofread this essay|Correggi il testo e ridammelo in word|Traduci tutto in inglese|traducimelo|Puoi tradurre il documento in spagnolo?|Mi traduci questa lettera?|Voglio la traduzione del documento in tedesco
                Please translate everything into English|Can you translate the document to French?''',
            all='''Fammi dieci domande di verifica|Creami un quiz a risposta multipla|Interrogami|Fammi un quiz di quindici domande|Preparami un test su tutto il programma
                Generami venti flashcard|Quiz me on this|Che voto daresti a questo tema?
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
                Rédige un document sur les abeilles|Schreib mir ein Dokument über Bienen
                fammi una guida per usare excel in word''',
            xlsx='''crea un file excel con le spese di casa|fammi un foglio di calcolo per il budget|make an Excel spreadsheet of my workouts|Mettimi questi dati in excel
                genera una tabella excel con i verbi irregolari|create an xlsx with ten planets|voglio un excel con le calorie
                puoi farmi un foglio Excel con le entrate?|can you put this into Excel?|fammi un programma di allenamento in excel''',
            pptx='''Fammi una presentazione su Dante|crea 10 slide sulla rivoluzione francese|make a powerpoint about black holes
                prepara una presentazione powerpoint sul clima|create slides on photosynthesis|scrivi una presentazione powerpoint sui vulcani
                dal pdf fammi delle slide|fammi una presentazione su word in powerpoint''',
            pdf='''scrivi una lettera di dimissioni in pdf|crea un pdf con la ricetta della carbonara|fammi un pdf del riassunto|ora fammi il pdf|save it as a pdf
                generate a PDF with a study plan|Vorrei un PDF con le formule di fisica|pdf
                pdf con la lista della spesa|crea un pdf con il codice python di una calcolatrice|crea un pdf che spiega come funziona python|dammi il codice della calcolatrice in pdf
                non riesco a stamparlo, fammelo in pdf|crea una guida su excel in pdf|write a manual about using excel as a pdf|converti questo excel in pdf''',
            csv='''dammi un csv con le capitali europee|make a CSV of the elements|esporta la tabella in csv''',
            none='''riassumi il pdf|fammi un riassunto del pdf|di cosa parla questo pdf?|fammi un quiz dal pdf|summarize the attached PDF
                what does the word serendipity mean?|give me a word that rhymes with orange|make a list of words|in a word, is it good?|help me excel at math
                I want to excel in my exam|come si crea un pdf?|how do I convert a pdf to word?|scrivi una presentazione di me per il colloquio
                Write a Python script that converts a PDF to Word|cosa c'è nel file excel?|spiegami la tabella del foglio excel|analizza il file excel allegato
                make questions from this pdf|what is a pdf?|Traduci il documento word|correggi gli errori nel documento word|scrivi una poesia sul mare
                fammi 5 domande sulle slide|write a word problem about trains|read the csv and tell me the total|calcola la media dal csv|explain the slides
                scrivi in poche parole|fai un riassunto delle slide della lezione|Create a story about a man who works with Excel files
                Che differenza c'è tra word e pdf?|traduci questo documento|cosa dice il documento?|scrivi un commento al documento|how do I write a document?|come si scrive un documento?
                scrivi una funzione python per esportare in pdf|crea uno script che salva i dati in csv|crea un pdf con python|un programma java che genera file excel|crea un excel con una macro
                non genera più i file pdf|it doesn't make the pdf|pdf con 20 pagine, leggilo e dimmi cosa dice|cera un pdf nella cartella|ho letto un pdf sui gatti|non fare un pdf
                Mi serve un documento d'identità per viaggiare|Mi serve un documento per entrare in Francia?|fammi un riassunto del documento|fammi cinque domande su un documento storico''')
        kinds = {k: [s.strip() for line in v.split('\n') for s in line.split('|')] for k, v in kinds.items()}
        out = iter(self.run_script("console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(wished)));", [s for v in kinds.values() for s in v], True))
        for kind, sentences in kinds.items():
            for s in sentences:
                with self.subTest(s): self.assertEqual(next(out), None if kind == 'none' else kind)

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_program(self):
        """All of the program is valid, also the parts that the other tests here leave out."""
        with tempfile.TemporaryDirectory() as d:
            (Path(d) / 'page.js').write_text(re.search('<script>(.*)</script>', page(), re.S)[1], encoding='utf8')
            r = subprocess.run(['node', '--check', f'{d}/page.js'], capture_output=True, text=True, timeout=60)
        self.assertEqual(r.returncode, 0, r.stderr[-2000:])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_typing_slips(self):
        """What the app does about a request does not depend on a typing slip. The model gets what was typed, and words of their own stay what they are."""
        kinds = dict(pdf='cea un pdf con la ricetta|crea un pfd con la ricetta|genra un pdf sui pianeti|fammi un pdff sui pianeti|crae un pdf su Roma|prepra un pdf sui vulcani|trasfoma la ricetta in pdf|mak a pdf about whales|creat a pdf about whales',
                     docx='cra un file word con un curriculum|crea un file wrod sui vulcani|scrvi una relazione in word|crea un docuento sui vulcani', xlsx='fammi un exel con le spese|crea un file excell con le spese', csv='crea un cvs con dieci nomi',
                     pptx='crea una presntazione su Roma|crea un powerpont sui vulcani',
                     page='cea un gioco del serpente|crea un goco snake|crea un gioco di un serpnte che mangia|fammi un stio web per un bar|crea una calcolatrce in html',
                     none="cera un pdf|c'era un pdf qui|la crema è buona|ho fame|il concerto di ieri|crea un gioco del serpente in pyhton|voglio parlare del figlio|salve, come va?|che cosa sono i cromosomi?")
        kinds = {k: v.split('|') for k, v in kinds.items()}
        script = """
          engine = {settings: {context: 32768}, model: {file: 'a'}};
          console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => {
            const x = fresh(), n = put(x, 0, 'user', question(x, 0, s, []));
            return [n.make || n.wants || (n.site ? 'page' : 'none'), n.text === s];
          })));"""
        out = iter(self.run_script(script, [s for v in kinds.values() for s in v], True))
        for kind, sentences in kinds.items():
            for s in sentences:
                with self.subTest(s): self.assertEqual(next(out), [kind, True])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_kinds_of_texts(self):
        """A letter, a story or an essay is written without a word about programs, and without advice, which made them worse. Only a speech has gaps, and a text that is there is only corrected. Questions and programs about such texts are none."""
        kinds = dict(
            mail="scrivi una mail al professore per chiedere di spostare l'esame|mi scrivi una mail di scuse al cliente?|scrivi il testo di una mail per i clienti|write an email to my landlord because the heating is broken|rispondi a questa mail: Buongiorno, la stanza è libera?",
            story='scrivi un racconto breve su un faro|write a short story about a lighthouse keeper|racconta una storia di pirati', tale='scrivi una favola con un lupo e una bambina|inventa una storia della buonanotte per mia figlia',
            poem='scrivi una poesia sul mare|can you write a poem about the sea?', speech='scrivi un discorso per il matrimonio di mia sorella|potresti scrivere un discorso per la laurea di mio fratello?',
            essay="scrivi un tema sull'amicizia|scrivi un saggio breve sul lavoro minorile|write an essay about climate change", study='scrivi una relazione sulla fotosintesi per la terza media|fammi una ricerca sui vulcani',
            article='scrivi un articolo di blog sui benefici della camminata|scrivi un articolo 300 parole sul clima|scrivi un articolo 2000 battute sul carnevale', summary='fammi un riassunto della rivoluzione francese|fammi un riassunto della storia di Roma|sistema solare: fammi un riassunto per la quinta elementare', post='scrivi un post instagram per la mia pizzeria',
            message='scrivi un messaggio di auguri per il compleanno di mio nonno', personal="scrivi una lettera d'amore|vorrei scrivere una lettera d'amore alla mia ragazza", review='scrivi una recensione positiva per un idraulico',
            rewrite='riscrivi meglio questo testo: ieri siamo andati al mare e era bello|rendi più formale questo messaggio: ciao prof, domani non vengo', bio='scrivi una bio per linkedin', text='scrivi una introduzione per la mia tesi',
            none="""raccontami la storia di Roma|come si scrive una mail formale?|leggi questa mail e dimmi se va bene|che cos'è un saggio breve?|scrivi una funzione che legge un articolo|consigliami un articolo|voglio imparare a scrivere racconti
                quante parole ha un tema?|dammi tre idee per un tema|dammi il testo della canzone Azzurro|mi serve un messaggio di errore più chiaro nel codice|mi fai la sintesi proteica?|scrivi un programma che manda una mail|voglio cambiare tema scuro
                crea un gioco con una storia|scrivi una query sql per la tabella articoli|write a function that parses an email address|crea un'app per i messaggi|fammi una lista di poesie famose|scrivi 5 titoli per un articolo
                risolvi il sistema: 2x + 3y = 12 e x - y = 1|aiutami a sistemare i conti: entrate 1800, affitto 600, spesa 400|voglio migliorare in matematica: ho 5 e studio due ore al giorno
                scrivi l'articolo 3 della Costituzione|scrivi gli articoli determinativi|fammi un toast con prosciutto e formaggio|crea un itinerario a Brindisi|fammi un esempio di discorso diretto e indiretto""")
        kinds = {k: [s.strip() for line in v.split('\n') for s in line.split('|')] for k, v in kinds.items()}
        script = """
          engine = {settings: {context: 32768}, model: {file: 'a', thoughts: 'choice'}};
          console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => {
            const x = fresh(), q = question(x, 0, s, []), n = put(x, 0, 'user', q);
            return [genre(s)?.[0] || 'none', !!q.code, said(n).endsWith(s) || !q.order, !!q.order, !!q.leaf];
          })));"""
        out = iter(self.run_script(script, [s for v in kinds.values() for s in v], True))
        for kind, sentences in kinds.items():
            for s in sentences:
                with self.subTest(s):
                    got, code, last, told, leaf = next(out)
                    self.assertEqual((got, last), (kind, True))
                    if kind != 'none': self.assertEqual((code, told, leaf), (False, kind in ('speech', 'rewrite'), kind in ('mail', 'speech', 'post', 'message', 'personal', 'review', 'bio', 'text')))

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_texts_with_sums(self):
        """A message with a sum in it may be calculated by a program, a story with two dates needs none."""
        sums = 'scrivi un messaggio al gruppo con quanto deve pagare ognuno: 7 persone, cena 243,60 euro, regalo 58 euro|scrivi una mail al cliente con il totale: 3 porte a 245 euro, 2 finestre a 318,50, iva 22%|scrivi un messaggio con la media dei voti: 7, 8 e 6,5'.split('|')
        plain = "scrivi una mail a Marco: ci vediamo il 15 marzo alle 18|scrivi un messaggio a mio fratello: il 15 marzo compie 12 anni|scrivi una lettera d'amore".split('|')
        script = """engine = {settings: {context: 32768}, model: {file: 'a', thoughts: 'choice'}};
          console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => !!question(fresh(), 0, s, []).leaf)));"""
        self.assertEqual(self.run_script(script, sums + plain, True), [False] * len(sums) + [True] * len(plain))

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_language_of_a_request(self):
        """Small words that two languages share do not make an Italian request an English one, and a speech in another language is not told to be Italian."""
        own = dict(it='racconta una storia in cui un cane va a vivere in città|rispondi a questo messaggio in modo simpatico|prepara una lettera a mia figlia in partenza|prepara un invito a una festa a sorpresa in pdf',
                   en='tell me a story in which a dog moves to a city|write a letter to my daughter|what is in a battery?', pt='escreve uma carta a minha filha em Lisboa|conta uma história de um cão', es='escribe una carta a mi hija en Madrid', fr='écris une lettre à ma fille', de='schreib einen Brief an meine Tochter in Berlin')
        script = "console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => tongue(s, ''))));"
        for lang, asked in own.items():
            self.assertEqual(self.run_script(script, asked.split('|'), True), [lang] * len(asked.split('|')), asked)
        # nothing tells the language: then it is the one of the page. The letters of an address do not tell it
        self.assertEqual(self.run_script(script, ['giochiamo a tris', 'lettera a Babbo Natale', 'play a game', 'https://www.example.it/a/in/the'], True), [''] * 4)
        self.assertEqual(self.run_script(script, ['riassumi questo articolo https://www.example.com/the-and-of', 'explain this page to me: https://www.example.it/il-di-che'], True), ['it', 'en'])
        told = self.run_script("console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => question(fresh(), 0, s, []).order || '')));", ['scrivi un discorso in inglese per la scuola sul clima'], True)[0]
        self.assertIn('or in the language that the user names', told)

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_kept_beginnings_have_no_date(self):
        """What a question begins with stays on the disk, and tomorrow it is still the same: the date comes after it."""
        asked = 'crea un pdf sui vulcani|fammi un cv|scrivi una lettera al padrone di casa|crea una fattura in excel|crea una presentazione su roma|tabella delle spese in excel|crea il gioco snake|chi era Dante?|write a letter to my landlord'.split('|')
        script = r"""
            {
              const Now = Date, texts = JSON.parse(require('fs').readFileSync(0)), at = (...when) => { const t = Now.UTC(...when); globalThis.Date = class extends Now { constructor(...a) { a.length ? super(...a) : super(t); } static now() { return t; } }; };
              engine = {settings: {context: 65536, alone: true}, model: {file: 'swift-qwen4-35b.zdram', thoughts: 'choice'}};
              const two = [[2027, 0, 1, 9], [2027, 1, 14, 9]].map(d => (at(...d), texts.map(text => { const x = fresh(), up = put(x, x.at, 'user', question(x, x.at, text, [], [])); return [JSON.stringify(pins(x, up)), said(up)]; })));
              console.log(JSON.stringify(texts.map((_, i) => [two[0][i][0], two[1][i][0], two[0][i][1] === two[1][i][1]])));
            }
        """
        dated = 0
        for text, (one, other, same) in zip(asked, self.run_script(script, asked, 'writing')):
            self.assertEqual(one, other, text)
            self.assertGreater(len(one), 300, text)
            self.assertNotIn('Today is', one, text)
            dated += not same
        self.assertGreater(dated, 3)  # letters and files are told what day it is

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_small_words_that_are_right(self):
        """Names, kings, numbers, letters of mathematics and the nei of the skin are no mistakes."""
        right = ["""Nello guardò il cane e sorrise. Nonno Nello camminava piano.""", 'I nei irregolari e asimmetrici vanno mostrati al medico.', "Intorno all'8000 a.C. nacque l'agricoltura.", 'Kim Jong Un sta al governo.', 'Carlo I Stuart fu giustiziato.', 'Ti manda un sms.',
                 'Se a aumenta, la parabola diventa più stretta.', 'Quando a appartiene ai numeri reali, dove e è il numero di Nepero.', 'Il servizio europeo Copernicus misura la temperatura.', 'Alien: Romulus è un film del 2024.', "L'aragosta alla Thermidor si serve calda.",
                 'Il brasiliano Socrates giocò nella Fiorentina.', 'Bashar al Assad lasciò il paese.']
        wrong = {'Andò nel ufficio del zio.': "Andò nell'ufficio dello zio.", 'Secondo Aristote, e anche secondo Platon, il filosofo è libero.': 'Secondo Aristotele, e anche secondo Platone, il filosofo è libero.', "L'impero romano visse nel XI secolo.": "L'impero romano visse nell'XI secolo."}
        script = "console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => replaced(s, agreed(s)))));"
        self.assertEqual(self.run_script(script, right + list(wrong), 'writing'), right + list(wrong.values()))

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_a_text_is_read_again(self):
        """Words that the dictionary of the system does not know go to the model with their sentences, and what it proposes counts if the dictionary
        has it. Not in programs, not words of the user, and not where somebody speaks of languages. A message that waits ends it."""
        script = r"""
          engine = {reader: true, settings: {context: 32768}, model: {file: 'a', thoughts: 'choice'}};
          const lines = new Map(), paint = () => {};
          (async () => {
            const all = [];
            for (const {ask, text, unknown = [], foreign = [], says = '', code, none, first, own, waits, stops} of JSON.parse(require('fs').readFileSync(0))) {
              const x = fresh(false, code), up = put(x, x.at, 'user', question(x, x.at, ask, [])), n = put(x, up.id, 'assistant', {text, model: 'a'}), me = {}, asked = [], stop = new AbortController();
              if (first) wordless.clear();
              engine.model.thoughts = own ? 'own' : 'choice';
              if (waits) lines.set(x, [{text: 'x'}]);
              globalThis.fetch = async (path, {body, signal}) => {
                const j = JSON.parse(body);
                asked.push(path === '/read/words' ? [j.language, j.words] : j.messages[0].content);
                if (stops && path !== '/read/words') me.respells.abort();
                signal.throwIfAborted();
                if (path === '/read/words') return none ? {ok: false, status: 400, json: async () => ({error: {message: 'there is no dictionary of this language'}})} : {ok: true, json: async () => ({unknown: j.words.filter(w => j.language === 'it' ? unknown.includes(w) : !foreign.includes(w)).map(w => [w])})};
                return {ok: true, json: async () => ({choices: [{message: {content: says}}]})};
              };
              live.set(n, me);
              await respell(x, up, n, me, stop.signal);
              live.delete(n);
              all.push([n.text, n.respelt || [], asked]);
            }
            console.log(JSON.stringify(all));
          })();"""
        ask, text = 'scrivi un racconto breve su un faro', 'La luce girava, lenta, e ogni volta che la beam tagliava il buio lui contava fino a quaratadue. La beam era fioca, come una candela.\n\n```python\nbeam = 1\n```\nIl fotometro segnava poco.'
        story = dict(ask=ask, text=text, unknown=['beam', 'quaratadue', 'fotometro', 'farfista'])
        right = '1. beam → luce\n2. quaratadue → quarantadue\n3. fotometro → fotometro'
        small = 'Un studio del 2012 dice che nell\'753 il stato dei schiavi era quello di uno straniero. Anche i studenti, nel 800, sul isolato: un\' prigione, un\'altro uomo, l\'11 e l\'8 marzo. Dopo i venti c\'era un scadenza.'
        jobs = [
            dict(story, says=right), dict(story, says='1. beam → farfista\n2. quaratadue → quarantadue\n3. fotometro → un misuratore della luce molto fioca'), dict(story, says='1. beam -> **luce**\n3. fotometro -> fotometro'),
            dict(story, says=right, ask=ask + ' con la beam'), dict(story, says=right, ask='come si dice faro in inglese?'), dict(story, says=right, code=True), dict(story, says=right, waits=True), dict(story, says=right, stops=True),
            dict(story, says=right, own=True), dict(ask=ask, text='Lu mari è chinu di luci e lu faru talìa. ' * 3 + 'La notte scura non è di chi la vede, il mare che non si sente.', unknown='lu mari chinu di luci faru talìa'.split(), says=right),
            dict(story, says=right, none=True), dict(story, says=right), dict(ask=ask, text=small, unknown=[], says=''), dict(ask='correggi: un studio, il stato', text='La forma giusta è uno studio e lo stato, non un studio e il stato, con la lettera s.', first=True),
            dict(ask=ask, text='Gli dei stanchi guardavano il mare, e i dei stolti guardavano il cielo che era sopra di loro.'),
            dict(ask=ask, text='Il vecchio disse: «Ho quaratadue anni e un stivale solo.» Poi guardò il mare, e non disse più niente.', unknown=['quaratadue'], says='1. quaratadue → quarantadue'),
            dict(ask='commenta il primo canto di Dante', text='Il canto comincia così: «Nel mezzo del cammin di nostra vita», e la frase dice subito tutto del viaggio.', unknown=['cammin'], says='1. cammin → cammino'),
            dict(ask='write a story about a lighthouse', text='The lamp of the lighthouse was quaratadue and the sea was calm in the night of the storm.', unknown=['quaratadue'], says='1. quaratadue → forty-two'),
            dict(ask="scrivi un tema sull'amicizia", text='Per Aristote l\'amicizia è una cosa rara. Explanation non ce n\'è, e quel Something si spegne senza Explanation. Odoacro e Segus non la conoscevano, l\'American Cancer Society e la NATO nemmeno. Il Consoleato e Augustolo sono lontani.',
                 unknown='Aristote Explanation Something Odoacro Segus Cancer NATO Consoleato Augustolo'.split(), foreign=['explanation', 'something', 'cancer'],
                 says='1. Aristote → virtù\n2. Explanation → spiegazione\n3. Something → qualcosa\n4. Consoleato → Consolato\n5. Augustolo → Augusto'),
            dict(ask=ask, text='Nel VIII secolo i Latini e Etruschi, e Elvira, stavano vicini(anche troppo vicini) fino a allora. Il lato a attraversa il campo, la serie A arriva, è stato/a aggiunto il XII secolo dal XI. Ti promesso che il giuramento della Pallata resta.'),
            dict(ask=ask, text='Cara [nome della sorella], ti vedo[un aggettivo] e a alta voce lo dico, e edera e email restano come sono, e ecco tutto.')]
        out = self.run_script(script, jobs, True)
        mended = text.replace('la beam', 'la luce').replace('La beam', 'La luce').replace('quaratadue', 'quarantadue')
        self.assertEqual(out[0][:2], [mended, [['beam', 'luce'], ['quaratadue', 'quarantadue']]])
        words, question, again = out[0][2]
        self.assertEqual((words[0], again), ('it', ['it', ['luce', 'quarantadue']]))
        self.assertTrue({'beam', 'quaratadue', 'fotometro', 'segnava', 'volta'} <= set(words[1]))
        self.assertFalse({'La', 'La luce', 'e', 'la'} & set(words[1]))
        self.assertIn('1. beam: "La luce girava, lenta, e ogni volta che la beam tagliava il buio', question)
        self.assertNotIn('python', question)
        self.assertEqual(out[1][:2], [text.replace('quaratadue', 'quarantadue'), [['quaratadue', 'quarantadue']]])  # one is unknown, too, and one is a sentence
        self.assertEqual(out[2][1], [['beam', 'luce']])
        self.assertNotIn('beam', out[3][2][0][1])  # the user has written it
        self.assertEqual([r[2] for r in out[4:6]], [[]] * 2)
        self.assertEqual([[q[0] for q in out[i][2]] for i in (6, 8)], [['it']] * 2)  # a message waits, or the model always thinks: only the dictionary is asked, for a dialect stays what it is
        self.assertEqual([r[0] for r in out[4:12]], [r['text'] for r in jobs[4:12]])
        self.assertEqual([len(r[2]) for r in out[7:12]], [2, 1, 1, 1, 0])  # ended in the middle; a model that always thinks; a dialect; no dictionary, which it remembers
        self.assertEqual(out[12][0], 'Uno studio del 2012 dice che nel 753 lo stato degli schiavi era quello di uno straniero. Anche gli studenti, nell\'800, sull\'isolato: una prigione, un altro uomo, l\'11 e l\'8 marzo. Dopo i venti c\'era una scadenza.')
        self.assertEqual(out[12][1][:3], [['Un studio', 'Uno studio'], ["nell'753", 'nel 753'], ['il stato', 'lo stato']])
        self.assertEqual(out[15][0], 'Il vecchio disse: «Ho quarantadue anni e uno stivale solo.» Poi guardò il mare, e non disse più niente.')  # in a story quotations are its own
        self.assertEqual([r[:2] for r in out[13:15] + out[16:18]], [[r['text'], []] for r in jobs[13:15] + jobs[16:18]])  # what the user asks about stays, and gods, Dante and English
        # With a capital letter only foreign words, and long ones that are changed a little: a name is not exchanged for another one. Old names have their list.
        self.assertEqual(out[18][0], "Per Aristotele l'amicizia è una cosa rara. Spiegazione non ce n'è, e quel qualcosa si spegne senza spiegazione. Odoacro e Segus non la conoscevano, l'American Cancer Society e la NATO nemmeno. Il Consolato e Augustolo sono lontani.")
        self.assertEqual(re.findall(r'^\d+\. (\w+):', out[18][2][3], re.M), ['Aristote', 'Explanation', 'Something', 'Consoleato', 'Augustolo'])
        self.assertNotIn('NATO', out[18][2][0][1])
        self.assertEqual([q[0] for q in out[18][2][:3]], ['it', 'en', 'fr'])
        self.assertEqual(out[19][0], "Nell'VIII secolo i Latini ed Etruschi, ed Elvira, stavano vicini (anche troppo vicini) fino ad allora. Il lato a attraversa il campo, la serie A arriva, è stato/a aggiunto il XII secolo dall'XI. Ti prometto che il giuramento della Pallacorda resta.")
        self.assertEqual(out[20][0], 'Cara [nome della sorella], ti vedo [un aggettivo] e ad alta voce lo dico, e edera e email restano come sono, ed ecco tutto.')
        self.assertEqual(out[20][1], [['a alta', 'ad alta'], ['e ecco', 'ed ecco']])  # a space is no word

    def made(self, text, *kinds):
        """What "Save as" makes of an answer: {kind: {name of a part: tree}}, or the text."""
        got = self.run_script('''(async () => {
          const [text, kinds] = JSON.parse(require('fs').readFileSync(0)), out = {};
          for (const k of kinds) out[k] = Buffer.from(await (await produce(k, unmarked(manuscript(text), k))).arrayBuffer()).toString('base64');
          console.log(JSON.stringify(out));
        })();''', [text, kinds], 'files')
        out = []
        for k in kinds:
            data = base64.b64decode(got[k])
            if k in ('txt', 'csv'):
                out.append(data.decode().replace('\r\n', '\n'))
                continue
            with zipfile.ZipFile(io.BytesIO(data)) as z:
                out.append({n: ElementTree.fromstring(z.read(n)) for n in z.namelist()})
        return out if len(out) > 1 else out[0]

    def words(self, tree):  # the paragraphs of a document or of a slide
        return [s for s in (''.join(t.text or '' for t in p.iter() if t.tag.endswith('}t')) for p in tree.iter() if p.tag.endswith('}p')) if s.strip()]

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_types_of_the_parts(self):
        """Office programs open a file only if every part says what it is with the name from the standard (ECMA-376)."""
        main = 'application/vnd.openxmlformats-officedocument.'
        right = {'word/document.xml': 'wordprocessingml.document.main', 'word/styles.xml': 'wordprocessingml.styles', 'word/numbering.xml': 'wordprocessingml.numbering', r'word/footer\d\.xml': 'wordprocessingml.footer', 'xl/workbook.xml': 'spreadsheetml.sheet.main',
                 r'xl/worksheets/sheet\d+\.xml': 'spreadsheetml.worksheet', 'xl/styles.xml': 'spreadsheetml.styles', 'ppt/presentation.xml': 'presentationml.presentation.main', r'ppt/slides/slide\d+\.xml': 'presentationml.slide',
                 r'ppt/slideLayouts/slideLayout\d+\.xml': 'presentationml.slideLayout', r'ppt/slideMasters/slideMaster\d+\.xml': 'presentationml.slideMaster', r'ppt/theme/theme\d+\.xml': 'theme'}
        for book in self.made('# Costs\n\n- one\n- two\n\n| Part | Price |\n|---|---:|\n| Lamp | 3 |\n| Sum | =SUM(B2:B2) |', 'docx', 'xlsx', 'pptx'):
            said = {x.get('PartName')[1:]: x.get('ContentType') for x in book['[Content_Types].xml'] if x.get('PartName')}
            self.assertEqual(said, {n: f'{main}{next((t for k, t in right.items() if re.fullmatch(k, n)), "?")}+xml' for n in book if not n.endswith('.rels') and n != '[Content_Types].xml'})

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_steps_with_a_program_or_a_table(self):
        """A list keeps its points if one of them has a program or a table, in every kind of file, and a table in it is calculated."""
        text = ('# Trip\n\n1. Book the bus.\n\n   It costs 600 €.\n2. Install the program:\n\n   ```bash\n   pip install flask\n   ```\n3. Collect the money:\n\n   | Who | Sum |\n   |---|---:|\n   | Ann | 20,50 € |\n   | Bob | 30,50 € |\n   | All | =SUM(B2:B3) |\n\n'
                '4. Order the cake.\n\nThat is all.')
        plain, word, slides = self.made(text, 'txt', 'docx', 'pptx')
        for s in 'Book the bus.\n', 'It costs 600', 'Install the program:', 'pip install flask', 'Collect the money:', 'Ann\t20,50', '51,00', 'Order the cake.', 'That is all.':
            self.assertIn(s, plain)
        self.assertEqual([s for s in ('Book the bus.', 'pip install flask', 'Collect the money:', '51,00 €', 'Order the cake.', 'That is all.') if s not in self.words(word['word/document.xml'])], [])
        shown = [s for n, t in slides.items() if re.fullmatch(r'ppt/slides/slide\d+\.xml', n) for s in self.words(t)]
        self.assertEqual([s for s in ('Book the bus.', 'Collect the money:', 'Ann', '51,00 €', 'Order the cake.') if s not in shown], [])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_where_a_document_begins_and_ends(self):
        """A sentence of the document that begins like an offer of the model stays, the offers go. And a remark in a program is no title."""
        text = '# Cake\n\nA first paragraph.\n\n- one\n- two'
        stay = ['''Se vuoi una versione più leggera, sostituisci il burro con 80 ml di olio di semi.''', "Se vuoi, puoi aggiungere le noci all'impasto.", 'Conserva la torta sotto una campana. Se preferisci, puoi aggiungere una pallina di gelato.',
                'Se hai bisogno di aiuto, chiama lo sportello del consumatore: 06 1234567.', 'Se vuoi cambiare il formato della data, apri Impostazioni e scegli Lingua.', 'If you want a longer walk, add the path along the river.', 'If you need help, call the front desk.',
                'La somma degli angoli è 180°. Se hai dubbi, rileggi la dimostrazione e aggiungi un disegno.']
        go = ['Se vuoi, posso prepararti uno schema o qualche domanda per esercitarti.', 'Fammi sapere se hai bisogno di altro!', 'Spero che ti sia utile!', "Vuoi che ti prepari anche un riassunto?", 'Se hai domande, chiedi pure!', 'Let me know if you have any questions!',
              '---\n\nSe vuoi, posso adattare il tono della lettera.', "If you'd like, I can make it shorter."]
        both = 'Il totale è 1.250,00 €.', ' Se preferisci, posso cambiare il formato della tabella.'
        first = 'Un ciclo ripete i comandi.\n\n```python\n# stampa i numeri\nfor i in range(3):\n    print(i)\n```\n\n## Esercizi\n\nProva da solo.'
        letter = 'Anna Bianchi\nVia Roma 1\n\nSpett.le Palestra\n\n# Disdetta\n\nCon la presente.'
        got = self.run_script("console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => manuscript(s))));", [f'{text}\n\n{s}' for s in stay + go + [''.join(both)]] + [first, letter, 'Ecco la torta!\n\n# Torta\n\nDue uova.'], 'files')
        self.assertEqual(got[:len(stay)], [f'{text}\n\n{s}' for s in stay])
        self.assertEqual(got[len(stay):len(stay + go)], [text] * len(go))
        self.assertEqual(got[len(stay + go):], [f'{text}\n\n{both[0]}', first, letter, '# Torta\n\nDue uova.'])
        whole = ["# Ripetizioni di inglese\n\nLezioni per tutti i livelli.\n\nSe vuoi migliorare il tuo inglese, posso aiutarti!", '# Sartoria Rosa\n\nRiparazioni e abiti su misura.\n\nPosso accorciare pantaloni, adattare vestiti e creare tende.',
                 '# Sei invitato!\n\nSabato 12 giugno alle 16.\n\nSe vuoi portare qualcosa, fammi sapere: una torta aiuta sempre!', 'Caro Paolo,\n\nti mando il libro che cercavi. A presto, Marta\n\nSpero ti sia utile!', 'Ciao Marco,\n\nti mando il documento che mi hai chiesto.\n\nSe vuoi cambiare qualcosa, fammi sapere.',
                 'Gentile Dott.ssa Neri,\n\nmi candido per il posto di grafico.\n\nSe serve, posso inviare altri esempi del mio lavoro.', '# Modulo\n\nCompila i campi e inserisci i dati richiesti.\n\nNome: ________', 'Ecco la primavera.\n\nIl vento canta piano.',
                 'Here is a quote I have always loved:\n\nImagination is free.', 'Di seguito trova il preventivo richiesto.\n\nPareti: 900 euro.', "# I moduli\n\nIl campo ha un nome.\n\nIl placeholder non sostituisce l'etichetta del campo.", '# Espressioni\n\n**Espressioni con parentesi quadre**\n\n[3 + 2] × 4',
                 '# Domanda\n\n[Nome]\n\nDa compilare a cura della segreteria: numero di tessera [numero]']
        paper = '[Nome e cognome]\n[Indirizzo]\n\nSpett.le [azienda]\n\ncon la presente comunico le mie dimissioni dal [data].\n\nCordiali saluti\n\n[Firma]'
        before = ['Ecco la disdetta:', 'Ecco la delega per il ritiro del pacco.', 'Ecco la lettera di dimissioni, da completare nei campi tra parentesi.', 'Compila i campi tra [parentesi quadre] con i tuoi dati.', 'Here is your cover letter.', 'Hier ist das Kündigungsschreiben:', 'Voici la lettre :', 'Aquí tienes la carta:', 'Ecco le tue dimissioni.', 'Ecco un sollecito di pagamento.', 'Here is a short cover letter.']
        after = ['Completa i campi tra parentesi quadre con i tuoi dati.', 'Da completare: nome, indirizzo, azienda e data.', 'I campi tra parentesi quadre vanno completati prima di stampare.', 'Mancano il nome, la data e la firma.', 'Please fill in the fields in square brackets.', 'Mandami i dati mancanti e completo la lettera.',
                 'Wenn du möchtest, kann ich sie anpassen.', "Si vous voulez, je peux l'adapter.", 'Si quieres, puedo adaptarla.', 'Se quiser, posso adaptá-la.', 'Fammi sapere se vuoi un tono più formale.']
        got = self.run_script("console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => manuscript(s).trim())));", whole + [f'{b}\n\n{paper}' for b in before] + [f'{paper}\n\n{a}' for a in after], 'files')
        self.assertEqual(got[:len(whole)], whole)
        self.assertEqual([x for x, g in zip(before + after, got[len(whole):]) if g != paper], [])
        # what somebody types into the fields lands where it was typed, also if the words above the sheet have brackets
        filled = self.run_script("console.log(JSON.stringify(filledin({filled: {0: 'Anna Verdi', 3: '1 marzo'}, joined: true}, require('fs').readFileSync(0, 'utf8').slice(1, -1).replaceAll('\\\\n', '\\n'))));", f'Compila i campi tra [parentesi quadre].\n\n{paper}', 'files')
        self.assertIn('Anna Verdi\n[Indirizzo]', filled)
        self.assertIn('dimissioni dal 1 marzo', filled)
        self.assertIn('tra [parentesi quadre]', filled)
        # the sentence about them does not come back when all are filled in, and a question of the model is no document
        asks = ['Certo! Per scriverlo mi servono alcuni dati: come ti chiami, che lavoro fai e quali scuole hai frequentato?', 'Volentieri. Per preparare la fattura mi servono:\n\n- il nome del cliente\n- la data', 'Sure! To write your resume I need a few details:\n\n- your name\n- your last job', 'Come si chiama il cliente?']
        papers = ['Ho bisogno di una settimana di ferie dal 3 maggio.\n\nAnna Verdi', '# Invito\n\nSabato è la festa di Marco: ci sarai?', 'Gentile [nome],\n\npuò confermare la visita?', 'Per ricevuta di 150 euro da Marco Neri, per tre ore di lavoro.\n\nAnna Verdi']
        got = self.run_script("const [asks, whole] = JSON.parse(require('fs').readFileSync(0)); console.log(JSON.stringify([asks.map(queries), manuscript(whole)]));", [asks + papers, '# Fattura n. 7\n\nTre ore per Rossi.\n\nCompleta i campi tra parentesi quadre con i tuoi dati.'], 'files')
        self.assertEqual(got, [[True] * len(asks) + [False] * len(papers), '# Fattura n. 7\n\nTre ore per Rossi.'])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_marks_of_a_document(self):
        """Lines to sign stay as long as they are, a new page is a new page, and what stands in the middle or is a footnote has no signs around it."""
        text = ('# Delega\n\nnato il __/__/____, genitore di ______________________________\n\n__Importante__: classe _____\n\n_______________________\n\n<center>**Tesina di Italiano**</center>\n\n<div style="page-break-after: always;"></div>\n\n'
                'Dante andò in esilio[^1].\n\n[^1]: Dal 1302.')
        plain, word = self.made(text, 'txt', 'docx')
        for s in 'il __/__/____, genitore di ______________________________\n', 'Importante: classe _____\n', '\n_______________________\n', '\nTesina di Italiano\n', 'esilio¹.':
            self.assertIn(s, plain)
        self.assertNotRegex(plain, r'[<>^]|\*\*|page-break')
        w = '{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
        self.assertEqual([b.get(w + 'type') for b in word['word/document.xml'].iter(w + 'br') if b.get(w + 'type')], ['page'])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_lines_of_html(self):
        """Marks that only say where something stands are left out of a letter. A program without a fence keeps all of its lines."""
        letter = '<div style="text-align: right;">\nMario Rossi  \nVia Roma 5\n</div>\n<br>\n\nGentile signora,\n\nla ringrazio.'
        school = '# Relazione\n\n<div align="center">\n<b>LICEO GALILEI</b>\n</div>\n\nTesto.'
        card = '<div class="scheda">\n<p>Ciao</p>\n</div>'
        root = '<div id="root"></div>\n<script src="app.js"></script>'
        page = '<header>\n  <h1>Bar</h1>\n</header>\n\n<main>\n  <p id="demo"></p>\n</main>'
        got = self.run_script("console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => textual(s))));", [letter, school, f'Ecco:\n\n{card}\n\nPoi aggiungi il CSS.', root, page, 'Il tag `<p>` va chiuso.\n\n<header> contiene **il titolo**'], 'files')
        for s in got[:2]: self.assertNotRegex(s, '[<>]')
        self.assertEqual([s for s in ('Mario Rossi', 'Via Roma 5', 'Gentile signora,', 'la ringrazio.') if s not in got[0]] + [s for s in ('LICEO GALILEI', 'Testo.') if s not in got[1]], [])
        for text, whole in zip(got[2:5], (card, root, page)):
            self.assertEqual([l for l in whole.split('\n') if l.strip() and l.strip() not in text], [])
        self.assertIn('il titolo', got[5])
        self.assertNotIn('**', got[5])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_questions_for_the_internet(self):
        """Who asks for something that only the internet knows is told that it is off. A question about Google, a lesson about the web or a file called df.info is none."""
        wants = ['cerca su internet chi ha vinto ieri', 'cerca nel web notizie su Marte', 'apri il sito del comune di Lucca', 'guarda il sito della Juventus', 'riassumi https://example.com/a', 'che tempo fa a Roma?', 'previsioni meteo per domani a Milano', 'le ultime notizie su Marte',
                 'search web for cheap hotels in Rome', 'cosa dice Wikipedia su Garibaldi?', 'vai su repubblica.it e dimmi i titoli', 'look online for a good recipe', "what is the weather in London today?", 'puoi cercare online il prezzo di una bici?']
        not_ = ['Come si usa Google Classroom?', 'Cosa fa df.info() in pandas?', 'Scrivi un avviso da pubblicare sul sito della scuola', 'Google Drive non sincronizza più i file, che posso fare?', 'Scrivi una mail al prof.De Luca per chiedere un rinvio', 'Scrivi una circolare: domani scuola chiusa per allerta meteo',
                'dammi 5 consigli per trovare casa online', "scrivi un tema sui pericoli di internet", 'crea un pdf su come trovare lavoro online', 'come faccio a cercare su google?', 'che cosa è il meteo spaziale?', 'scrivi una mail a mario.rossi@example.com', 'How does the web work?']
        got = self.run_script("console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => LINKED.test(s))));", wants + not_, True)
        self.assertEqual([s for s, x in zip(wants + not_, got) if x != (s in wants)], [])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_an_order_that_is_over(self):
        """That the internet is off is said only as long as it is, also if an older version has written it into the conversation."""
        old = 'You cannot open links or search the internet now, because the user has it switched off: the globe below the field turns it on. Say so in one sentence. Do not guess what is behind a link, and give no weather, news or prices of today.'
        got = self.run_script("""
          {
            const before = JSON.parse(require('fs').readFileSync(0)), list = '\\n\\nWrite it as a list.';
            console.log(JSON.stringify([false, true].map(web => (settings.web = web, [OUTSIDE, before, OUTSIDE + list, before + list].map(order => led({leads: true, order}))))));
          }""", old, True)
        self.assertTrue(all('You cannot open links' in s for s in got[0]))
        self.assertEqual(got[1], ['', ''] + ['(Write it as a list.)\n\nThe user writes:\n\n'] * 2)

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_formulas_that_excel_can_read(self):
        """A single formula with a slip makes a whole file unreadable: it is a text then. Names of functions are English in the file, and texts in a formula stay as they are."""
        cells = {'=SOMMA(B2:B3) €': None, '=SOMMA(B2:B3': None, '=B2×C2': None, '=> vedi nota': None, r'=B2\*C2': 'B2*C2', '=CERCA.VERT(A2;A2:B3;2;FALSO)': 'VLOOKUP(A2,A2:B3,2,FALSE)', '=SE(VAL.VUOTO(B2);"";B2)': 'IF(ISBLANK(B2),"",B2)',
                 '=SE(B2>=2;"sì; certo";"no")': 'IF(B2>=2,"sì; certo","no")', '=TESTO(B2;"0,00 €")': 'TEXT(B2,"0,00 €")', '=somma(B2:B3)': 'SUM(B2:B3)', '=WENN(B2>3;FALSCH;WAHR)': 'IF(B2>3,FALSE,TRUE)', '=SE.NON.DISP(B2;"vero; o falso")': '_xlfn.IFNA(B2,"vero; o falso")', "=SUM('My costs'!B2:B3)*1,5": "SUM('My costs'!B2:B3)*1.5"}
        x = '{http://schemas.openxmlformats.org/spreadsheetml/2006/main}'
        book = self.made('| Cosa | B | C |\n|---|---:|---:|\n' + '\n'.join(f'| {c} | 3 | 4 |' for c in cells), 'xlsx')
        got = [c.findtext(x + 'f') for c in book['xl/worksheets/sheet1.xml'].iter(x + 'c') if re.fullmatch(r'A\d+', c.get('r'))][1:]
        self.assertEqual(dict(zip(cells, got)), cells)

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_a_table_that_calculates_stays_as_it_is(self):
        """Only the formula becomes its result: the sides of the columns, bold and links stay. A table that explains formulas is for reading."""
        sums = '| Voce | Importo |\n|:---|---:|\n| [Affitto](https://example.com) | 650,00 € |\n| Luce | 80,50 € |\n| **Totale** | **=SOMMA(B2:B3)** |'
        lesson = '| Formula | Cosa fa |\n|---|---|\n| `=SOMMA(A1:A10)` | somma le celle |\n| =MEDIA(B2:B20) | fa la media |'
        got = self.run_script("console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => resolved(s))));", [sums, lesson], 'files')
        self.assertEqual(got, [sums.replace('=SOMMA(B2:B3)', '730,50 €'), lesson])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_circles_are_taken_out(self):
        """What is left of an answer that went round: one turn of it at most. An answer without circles stays as it is."""
        step = 'So A is a knight.\n\nWait, if A is a knight, then B lies.\n\nIf B lies, then C is a knight.\n\nBut C says that A lies.\n\n'
        rows = '\n'.join(f'- {n}: {n * n}' for n in range(2, 40))
        cases = {
            'letters': '# Result\n\nThe number is ' + '142857' * 60,
            'lines': 'Let us look at the three.\n\n' + step * 6 + 'So A is a kn',
            'mixed': 'First try.\n\n' + ''.join(f'Try {a} with {b}.\nThis does not work.\nLet me look once more.\n' for a, b in [(1, 2), (2, 1), (1, 2), (2, 1), (2, 1), (1, 2), (1, 2), (2, 1)]),
            'table': '| n | square |\n|---|---|\n' + rows, 'short': 'Yes.', 'none': '', 'song': 'Row, row, row your boat\nGently down the stream\nRow, row, row your boat\nLife is but a dream',
        }
        out = self.run_script("const all = JSON.parse(require('fs').readFileSync(0)); console.log(JSON.stringify(Object.fromEntries(Object.entries(all).map(([k, s]) => [k, unwound(s)]))));", cases, True)
        for same in 'table', 'short', 'none', 'song':
            self.assertEqual(out[same], cases[same], same)
        self.assertTrue(out['letters'].startswith('# Result\n\nThe number is 142857'))
        self.assertLess(len(out['letters']), 60)
        self.assertEqual(out['lines'].count('But C says that A lies.'), 1)
        self.assertTrue(out['lines'].startswith('Let us look at the three.\n\nSo A is a knight.'))
        self.assertEqual(out['mixed'].count('Try 1 with 2.'), 1)
        self.assertEqual(out['mixed'].count('Try 2 with 1.'), 1)

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_slides_that_are_too_full(self):
        """What does not fit on a slide goes on on the next one, and a long table has the names of its columns on each."""
        slides = self.made('# Report\n\n## Text\n\n' + '\n\n'.join(f'Paragraph {i}. ' + 'It has some words. ' * 20 for i in range(6)) + '\n\n## Table\n\n| Number | Name |\n|---|---|\n' + '\n'.join(f'| {i} | name {i} |' for i in range(1, 31)), 'pptx')
        pages = [self.words(t) for n, t in sorted(((n, t) for n, t in slides.items() if re.fullmatch(r'ppt/slides/slide\d+\.xml', n)), key=lambda x: int(re.search(r'\d+', x[0])[0]))]
        self.assertTrue(all(sum(map(len, p)) < 1400 for p in pages), [sum(map(len, p)) for p in pages])
        tables = [p for p in pages if 'Number' in p]
        self.assertEqual([p[0] for p in tables], ['Table'] * 4)
        self.assertEqual([s for p in tables for s in p if s.startswith('name ')], [f'name {i}' for i in range(1, 31)])
        few = self.made('# Talk\n\n## One\n\n- a\n- b\n\n## Two\n\n- c', 'pptx')
        self.assertEqual(len([n for n in few if re.fullmatch(r'ppt/slides/slide\d+\.xml', n)]), 3)

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_widths_of_columns(self):
        """In a file short cells stay on one line, no word is cut, and the long cells share the rest. About 88 letters stand beside each other."""
        long = 'una descrizione lunga che occupa certamente più di una riga, perché dice tutto'
        tables = [[['N.', 'Voce', 'Descrizione', 'Importo €'], ['1', 'Voce numero 10', long, '1.250,00'], ['2', 'Altra voce', 'breve', '3,00']], [['A', 'B'], ['1', '2']], [['a', 'b'], [long, long + ' ' + long]],
                  [['Responsabilizzazione'] * 6, ['Responsabilizzazione'] * 6]]
        out = self.run_script("""const cell = s => ({childNodes: [{nodeType: 3, data: s}]});
          console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(t => widths(t.map(r => r.map(cell))))));""", tables, True)
        for t, w in zip(tables, out):
            self.assertAlmostEqual(sum(w), 1)
            self.assertEqual(len(w), len(t[0]))
        first = [88 * w for w in out[0]]
        for k, words in ((0, 'N.'), (1, 'Voce numero 10'), (3, 'Importo €')): self.assertGreaterEqual(first[k], len(words) + 2)
        self.assertGreater(first[2], 40)
        self.assertEqual(*out[1])
        self.assertGreater(out[2][1], out[2][0])
        self.assertEqual(len(set(out[3])), 1)

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_orders_and_questions(self):
        """What is an order for a file, a page or a program, and what is a question about one. After something has been made here, short words change it, and thanks do not."""
        told = [
            ('', '-', """in excel come si fa la media?|in word come metto i numeri di pagina?|come converto un pdf in word?|la prof vuole il tema in word, va bene se lo mando in pdf?|sai fare i pdf?|how do I freeze a row in excel?
                dammi la formula di excel per la media ponderata|dammi la formula excel per la media|scrivi una formula in excel che somma la colonna A|write an excel formula that counts empty cells
                chi ha inventato la calcolatrice?|chi ha creato il gioco Tetris?|quanto costa creare un'app?|voglio creare un sito, cosa mi serve?|ho creato un sito, come lo pubblico?|vorrei comprare un timer da cucina
                is it possible to create an app for free?|sto scrivendo un programma in python, cos'è una lista?|scrivi un programma C che calcola il fattoriale di un numero|write a C program that prints prime numbers
                scrivi un programma cpp che stampa ciao|scrivi un programma in visual basic per la media|scrivi un programma Go che legge un file|scrivi un programma in java che calcola la media
                dammi 5 trucchi per excel|mi serve aiuto con excel|a cosa serve un file csv?|explain vlookup in excel|dove trovo il file scaricato?|mi spieghi come fare un grafico in excel?|come si fa un grafico a torta in excel?
                scrivi la formula per calcolare la media in excel|voglio scaricare word gratis|posso creare un sito gratis?|insegnami a fare un sito
                vorrei vendere il mio pianoforte|write a game review|scrivi uno script per un video di tiktok|una presentazione di me stesso per un colloquio
                come si scrive un curriculum?|cos'è una fattura?|ho ricevuto una fattura sbagliata|dammi un consiglio per il mio curriculum|scrivi una mail al capo|scrivi una lettera d'amore|dammi 5 idee per un volantino|correggi questa lettera: gentile signore
                mi fai vedere come si fa una fattura?|puoi spiegarmi il contratto di affitto?|scrivi cosa deve contenere un contratto|Wie schreibt man einen Lebenslauf?|devo fare una fattura se vendo su vinted?
                il mio capo non mi fa il contratto, che posso fare|scrivi una mail di disdetta alla palestra|fammi un riassunto del contratto|fai il totale di queste fatture|write a resignation email|posso avere un contratto senza busta paga
                devo fare la fattura entro quanti giorni|scrivi una frase per il volantino|contratto a termine quanto dura|fattura elettronica|voglio disdire il contratto con tim come faccio|mi hanno mandato una fattura che non ho chiesto, cosa devo fare
                scrivi le lettere della parola CASA al contrario|metti in ordine alfabetico le lettere di COMPUTER|scrivi una parola con 7 lettere|scrivi la lettera A in corsivo|write the letters of the word BANANA"""),
            ('', 'pdf, docx', """fammi una fattura|fammi una fattura per 3 ore di consulenza a 50 euro|scrivi una lettera di dimissioni|crea il mio curriculum|mi serve un contratto di affitto|mi serve una lettera di presentazione per un lavoro da cameriere
                scrivi una lettera al consiglio d'istituto|crea un volantino per la festa di paese|avviso ai condomini: il 14 febbraio manca l'acqua dalle 9 alle 13|notice to all residents: no water on Friday|scrivi il verbale dell'assemblea di condominio|write a cover letter|make an invoice
                lettera di dimissioni|volantino per smarrimento gatto|disdetta contratto di affitto|curriculum|devo dare le dimissioni, scrivi la lettera|facciamo un volantino|fammi un preventivo x un sito web|Kannst du mir einen Lebenslauf schreiben?|escreva uma carta de apresentação
                ho perso il lavoro fammi un curriculum|per la mia pizzeria crea un volantino|con questi dati fammi una fattura: Rossi, 3 ore, 150 euro|mi serve una fattura, mi aiuti?|grazie ora fammi una fattura|- fammi un curriculum|buongiorno, mi faresti un curriculum?
                mi fai una fattura?|ciao! puoi farmi un curriculum?|scusa, mi prepari una lettera per disdire la palestra?|mi aiuti a scrivere un curriculum?|could you write me a cover letter?|Kannst du mir eine Rechnung schreiben?|écris une lettre de motivation|puedes hacerme una factura?"""), # papers with a form that everybody expects
            ('', 'program', "crea un programma che fa le fatture|make a program that creates invoices|crea un programma che manda gli inviti"), ('', 'tool', 'crea un generatore di fatture|crea un software per i preventivi|make an invoice generator'), ('', 'site', 'crea una brochure in html'),
            ('invoice', 'pdf, docx anew', 'cambia il prezzo in 60 euro|aggiungi una riga per il sopralluogo'), ('invoice', 'docx as it is', 'mandamela in word|mettila in word|ora mettila in un file word|put it in word'), ('invoice', 'pdf, docx as it is', 'mettila in un file'), ('invoice', 'pdf as it is', 'mettila in pdf'), ('invoice', 'docx anew', 'mettila in word senza la data|mettila in word e cambia il prezzo a 70 euro'), ('invoice', '-', 'grazie|quando va pagata?'),
            ('', 'pptx', "devo fare una presentazione sulla fotosintesi, me la fai?|I need a powerpoint about dogs|slide su Napoleone|per la scuola una presentazione sulle api|delle slide su Parigi|devo portare 10 slide su Pompei"),
            ('', 'docx', "devo consegnare una relazione su Pirandello in word, me la scrivi?|la ricerca su Garibaldi in word|mi fai una lettera di presentazione in word?"),
            ('', 'xlsx', 'le spese di casa in excel con i totali|I want an excel sheet with my expenses|i would like an excel file with my workouts|crea una tabella delle spese con le formule in excel'),
            ('', 'pdf', 'can i have a pdf with the rules of chess?|è possibile avere un pdf con le regole del gioco?'),
            ('', 'tool', "make a drawing app|devo comprare un'auto, crea una calcolatrice per la rata"), ('', 'site', 'ho scritto un libro, fammi un sito per venderlo'),
            ('', 'pptx', '10 slide su Garibaldi|mi servono delle slide su Garibaldi'), ('', 'pdf', 'tema su Garibaldi pdf'), ('', 'docx', 'scrivi un tema su Garibaldi (word)'),
            ('', 'docx, pdf', 'scrivi una relazione sui vulcani in word e in pdf'), ('', 'program for xlsx', 'crea un file excel con le spese e un grafico a torta'),
            ('code', '-', 'scrivi un programma in linguaggio C che ordina un array|scrivi una funzione C per il massimo|scrivi un programma in prolog|scrivi un programma rust che legge un file'),
            ('words', 'docx as it is', 'me lo fai in word?|dammi il file|salvalo in word|mettilo in word così lo stampo|generami il word|ok mettilo in word'), ('words', 'pdf as it is', 'in pdf|adesso in pdf|mandami il pdf|save it as a pdf|fanne un pdf'),
            ('words', 'docx', 'mettilo in una tabella in word|mettilo in word ma più corto'), ('thanks', 'docx as it is', 'me lo fai in word?'), ('year', 'docx', 'ok mettila in word'), ('hello', '-', 'fammi un pdf'), ('okay', 'docx anew', 'aggiungi una conclusione'),
            ('letter', 'docx anew', 'mi chiamo Marco Rossi, abito in via Roma 1 a Milano e lavoro alla Fiat|rendila più formale|togli la data'), ('letter', '-', 'grazie|quanto preavviso devo dare?|è legale?'),
            ('sheet', 'xlsx anew', 'metti anche la traduzione|altri 20|ordinali in ordine alfabetico|aggiungi una colonna con la data'), ('sheet', '-', 'quante righe ha?|grazie mille'),
            ('slides', 'pptx anew', 'più slide|fallo in inglese|metti una slide sulla Gioconda'), ('slides', '-', 'when was he born?|chi era Leonardo?'),
            ('game', 'game anew', 'metti la musica|più veloce|fallo più difficile|voglio lo sfondo nero|non mi piace|si è bloccato|vedo solo una pagina bianca|bigger buttons|nothing happens|non parte nemmeno|il serpente non si muove'),
            ('game', '-', 'grazie|bello!|come funziona il codice?|chi ha inventato snake?|che linguaggio hai usato?|mettilo sul mio telefono|357 * 812'), ('game', 'program', 'fallo in python|scrivi un programma che calcola la media'),
            ('game', 'tool', "crea un'app che calcola la media dei voti"), ('game', 'game', 'metti al plurale: il gatto nero|il computer è lento, cosa posso fare'), ('program', 'program', 'scrivi un programma che ordina una lista'), ('program', 'program for zip', 'mettilo in uno zip'),
            ('tool', 'tool anew', 'aggiungi la radice quadrata|i tasti sono troppo piccoli|il tasto uguale non funziona|falla blu'), ('tool', '-', 'ok grazie|quanto fa 3 per 4?'),
            ('program', 'program anew', 'aggiungi il cognome|non funziona|mi dà errore|fallo in inglese'), ('program', '-', 'cosa fa la prima riga?|grazie|fallo in java')]
        told = [(after, want, s.strip()) for after, want, v in told for line in v.split('\n') for s in line.split('|')]
        out = self.run_script(r"""
          engine = {settings: {context: 32768}, model: {file: 'a', thoughts: 'choice'}};
          const F = '`'.repeat(3), page = (title, link, body) => `Ecco.\n\n${F}html\n<!DOCTYPE html>\n<html lang="it"><head><title>${title}</title>${link}</head><body>${body}</body></html>\n${F}\n`, talk_ = ['parlami di Garibaldi', 'Giuseppe Garibaldi nacque a Nizza nel 1807. Da giovane navigò nel Mediterraneo e nel mar Nero, poi dovette lasciare il Piemonte.\n\nCombatté in Sudamerica, dove conobbe Anita. Nel 1860 guidò i Mille da Quarto fino a Napoli e consegnò il Sud a Vittorio Emanuele II.\n\nMorì a Caprera nel 1882, dopo una vita di battaglie e di coltivazioni.'], resign = '# Dimissioni volontarie\n\n[Nome e cognome]\n\nCon la presente comunico le mie dimissioni.', had = {
            game: ['fammi il gioco del serpente', page('Snake', '<script src="game.js"></' + 'script>', "<script>game.play({title: 'Snake', step() {}, draw(g) {}});</" + 'script>')],
            tool: ['fammi una calcolatrice', page('Calcolatrice', '<link rel="stylesheet" href="tool.css">', '<main><button>1</button></main>')],
            program: ['fai un programma in python che saluta', `Ecco.\n\n${F}python\nnome = input("Nome? ")\nprint("Ciao", nome)\n${F}\nPuoi cambiarlo.`],
            invoice: ['fammi una fattura per 3 ore di consulenza a 50 euro', '# Fattura n. 12\n\n| Voce | Importo |\n|---|---|\n| Consulenza, 3 ore | 150 € |'],
            letter: ['scrivi una lettera di dimissioni in word', '# Dimissioni volontarie\n\n[Nome e cognome]\n\nCon la presente comunico le mie dimissioni.'],
            sheet: ['crea un excel con i verbi irregolari inglesi', '## Verbi irregolari\n\n| Verbo | Passato |\n|---|---|\n| go | went |\n| see | saw |'],
            slides: ['fammi una presentazione su Leonardo', '# Leonardo\n\n---\n\n## La vita\n\n- 1452'],
            words: talk_, thanks: [...talk_, 'grazie', 'Prego! Se hai bisogno di altro, sono qui.'], year: [...talk_, 'in che anno è morto?', 'È morto nel 1882, a Caprera.'], hello: ['ciao', 'Ciao! Come posso aiutarti oggi?'],
            okay: ['scrivi una lettera di dimissioni', resign, 'ok mettila in word', resign]};
          console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(([after, , s]) => {
            const x = fresh(false, after === 'code');
            for (let i = 0, all = had[after] || []; i < all.length; i += 2) { const up = put(x, x.at, 'user', question(x, x.at, all[i], [])); put(x, up.id, 'assistant', {text: all[i + 1]}); }
            const q = question(x, x.at, s, []), kind = q.trial || q.site && 'site' || [q.make, ...(q.also || [])].filter(Boolean).join(', ') || q.wants && 'program for ' + q.wants;
            return kind ? kind + (q.copied ? ' as it is' : /This is about the (page|program) that you have|Write all of it anew/.test(q.order || '') ? ' anew' : '') : '-';
          })));""", told, True)
        for (after, want, s), got in zip(told, out):
            with self.subTest(f'{after}: {s}'): self.assertEqual(got, want)

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_slips_around_a_program(self):
        """A right page or program is found although the marks around it are missing, stand in the middle of a line, or name another language or none. A style and a program in blocks of their own come into the page. What is something else stays."""
        site, F = '<!DOCTYPE html>\n<html><head><title>A</title></head><body><button>1</button></body></html>', '`' * 3
        same = [f'Ciao.\n\n{F}html\n{site}\n{F}\nFine.', f'{F}\npip install pandas\n{F}', f'{F}c\nint main() {{ return 0; }}\n{F}', f'{F}text\nuna poesia\nsul mare\n{F}', f'{F}sql\nSELECT 1;\n{F}', 'Il tag <html> apre la pagina.', f'{F}js\nfor (;;) {{}}\n{F}']
        three = f'**index.html**\n{F}html\n<!DOCTYPE html>\n<html><head><link rel="stylesheet" href="style.css"></head><body><p>x</p><script src="script.js"></script></body></html>\n{F}\n**style.css**\n{F}css\np {{ color: red; }}\n{F}\n**script.js**\n{F}js\nconst a = "$&";\n{F}\n'
        slips = [(f'Ecco:\n{site}\nBuon lavoro.', 'html'), (f'Ecco la pagina: {F}html\n{site}\n{F}', 'html'), (f'{F}\n{site}\n{F}', 'html'), (f'{F}xml\n{site}\n{F}', 'html'), (f'{F}javascript\n{site}\n{F}', 'html'), (f'{F}text\n{site}', 'html'),
                 (f'{F}\nnome = input("Nome? ")\nprint(nome)\n{F}', 'python'), (f'{F}text\nimport math\nprint(math.pi)\n{F}', 'python'), (f'Ecco: {F}python\nprint(1)\n{F}', 'python')]
        repairs = re.search(r'const bareframe = .*?\n(?=function correct\()', page(), re.S)[0]
        out = self.run_script(repairs + """console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => { const text = united(reframed(bareframe(s))); return [text, fenced(text).map(p => p.language), pageof(text)]; })));""", same + [s for s, _ in slips] + [three], True)
        for text, (got, *_) in zip(same, out): self.assertEqual(got, text)
        for (text, want), (got, languages, whole) in zip(slips, out[len(same):]):
            with self.subTest(text):
                self.assertEqual(languages, [want])
                if want == 'html': self.assertEqual(whole.strip(), site)
        text, languages, whole = out[-1]
        self.assertEqual(languages, ['html'])
        for part in '<style>\np { color: red; }\n</style>', '<script>\nconst a = "$&";\n</script>', '<p>x</p>': self.assertIn(part, whole)
        self.assertNotRegex(text, r'style\.css|script\.js')

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_pieces_of_a_page(self):
        """An example in three pieces stays as it is, and so does a server with a page in a text. A whole page in three files is one page, and the words below it do not land in it. A program without any marks gets them."""
        F = '`' * 3; block = lambda kind, text: f'{F}{kind}\n{text}\n{F}'
        pieces = 'HTML:\n\n' + block('html', '<button id="b">Premi</button>') + '\n\nCSS:\n\n' + block('css', 'button { color: red; }') + '\n\nJS:\n\n' + block('javascript', 'b.onclick = () => {};')
        server = block('javascript', "const express = require('express');\napp.get('/', (q, r) => r.send(`<!DOCTYPE html>\n<html><body><h1>Ciao</h1></body></html>`));\napp.listen(3000);")
        whole = '<!DOCTYPE html>\n<html><head><link rel="stylesheet" href="style.css"></head><body><p>a</p><script src="script.js"></script></body></html>'
        three = '**index.html**\n\n' + block('html', whole) + '\n\n**style.css**\n\n' + block('css', 'p { color: red }') + '\n\n**script.js**\n\n' + block('javascript', 'const a = 1;') + '\n\nSalva i tre file nella stessa cartella.'
        bare = 'Ecco il programma:\n\nimport random\nn = random.randint(1, 9)\nwhile True:\n    x = int(input("Numero? "))\n    if x == n:\n        break\nprint("Bravo")\n\nBuon divertimento!'
        repairs = re.search(r'const bareframe = .*?\n(?=function correct\()', page(), re.S)[0]
        out = self.run_script(repairs + """console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => { const text = united(reframed(bareframe(s))); return [text, fenced(text).map(p => p.language), pageof(text)]; })));""",
                              [pieces, server, three, bare, 'Ieri sono andato al mare.\n\nEra bello.'], True)
        self.assertEqual([out[0][0], out[1][0], out[4][0]], [pieces, server, 'Ieri sono andato al mare.\n\nEra bello.'])
        text, languages, site = out[2]
        self.assertEqual(languages, ['html'])
        self.assertTrue(site.rstrip().endswith('</html>') and 'color: red' in site and 'const a = 1;' in site, site)
        self.assertTrue(text.endswith('Salva i tre file nella stessa cartella.'), text)
        self.assertEqual(out[3][1], ['python'])
        self.assertTrue(out[3][0].startswith('Ecco il programma:') and out[3][0].endswith('Buon divertimento!'), out[3][0])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_bars_in_a_table(self):
        """The operator || tears no row of a table apart, in the head, in the rows, with and without the marks of a program."""
        tables = {'| a | b | `a || b` | `a && b` |\n|---|---|---|---|\n| vero | falso | vero | falso |': [['a', 'b', 'a || b', 'a && b'], ['vero', 'falso', 'vero', 'falso']],
                  '| Operatore | Nome |\n|---|---|\n| || | OR logico |\n| `||` | `if (a || b)` |\n| a | b |': [['Operatore', 'Nome'], ['||', 'OR logico'], ['||', 'if (a || b)'], ['a', 'b']]}
        out = self.run_script("""const all = (x, tag) => (x.children || []).flatMap(c => c.localName === tag ? [c] : all(c, tag));
          console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => blocks(s.split('\\n')).map(x => x[1]()).flatMap(m => all({children: [m]}, 'tr')).map(r => [...r.children].map(c => c.textContent)))));""", list(tables), 'files')
        self.assertEqual(out, list(tables.values()))

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_a_chapter_by_its_number(self):
        """All of the chapter that is asked for reaches the model, however its number is written, also if the book has a list of its chapters at the beginning."""
        asked = ['riassumi il capitolo 3', 'riassumi il terzo capitolo', 'riassumi il capitolo III', 'riassumi il cap 3', 'fammi 10 domande sul capitolo tre in word',
                 'riassumi i capitoli 2 e 3', 'riassumi i capitoli 2-3', 'schema dal capitolo 2 al capitolo 3', 'summarise chapters 2 and 3', 'riassumi i cap. 2, 3']
        out = self.run_script("""const names = ['', 'Le premesse', 'I moti', 'La prima guerra', 'Il governo'], part = (k, i) => `[${k}-${i}] ` + 'Il testo del paragrafo parla di molte cose e continua con parole comuni di ogni giorno. '.repeat(6);
          const text = 'Indice\\n\\n' + [1, 2, 3, 4].map(k => `Capitolo ${k}: ${names[k]} ........ ${k * 10}`).join('\\n') + '\\n\\n' + [1, 2, 3, 4].map(k => `Capitolo ${k}: ${names[k]}\\n\\n` + Array.from({length: 12}, (_, i) => part(k, i + 1)).join('\\n\\n')).join('\\n\\n');
          call = async () => ({json: async () => ({choices: [{message: {content: 'capitolo, testo'}}]})});
          engine = {settings: {context: 8192, eyes: false}, model: {file: 'a', thoughts: 'choice'}};
          (async () => { const got = [];
            for (const q of JSON.parse(require('fs').readFileSync(0))) { const x = fresh(), n = put(x, 0, 'user', question(x, 0, q, [{name: 'libro.txt', text, pages: 1, list: [['', text]], ready: true, whole: false}])); await seek(x, n, new AbortController().signal); got.push([2, 3].map(k => new Set(said(n).match(RegExp(`\\\\[${k}-\\\\d+\\\\]`, 'g'))).size)); }
            console.log(JSON.stringify(got)); })();""", asked, True)
        self.assertEqual([c for _, c in out], [12] * len(asked))
        self.assertEqual([b for b, _ in out[5:]], [12] * 5)

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_words_around_a_document(self):
        """What the model says to the user before and after a letter does not belong into the file, and the file is called after what it is about. A letter that begins or ends like that by itself stays whole."""
        letter = '# Dimissioni volontarie\n\nSpett.le Rossi srl,\n\ncon la presente comunico le mie dimissioni.\n\nCordiali saluti,\n[Nome]'
        plain = 'Spett.le Rossi srl,\n\ncon la presente comunico le mie dimissioni.\n\nSe avete domande, sono a disposizione.\n\nCordiali saluti,\n[Nome]'
        texts = [letter, 'Ecco la lettera di dimissioni:\n\n' + letter + '\n\nSe vuoi, posso adattarla al tuo contratto e aggiungere il preavviso.', 'Certo! Ecco la tua lettera:\n\n---\n\n' + letter + '\n\n---\n\nFammi sapere se vuoi modificare il tono.',
                 plain, 'Here is the letter:\n\n' + plain + '\n\nLet me know if you want me to change the tone.', '```markdown\n' + letter + '\n```']
        out, names = self.run_script("""document.createElement = tag => { const e = {localName: tag, nodeType: 1, childNodes: [], setAttribute() {}, append(...x) { e.childNodes.push(...x.map(y => typeof y === 'string' ? {nodeType: 3, data: y} : y)); }}; return e; };
          const x = fresh(), up = put(x, 0, 'user', {text: 'scrivi una lettera di dimissioni in word', make: 'docx'}), n = put(x, up.id, 'assistant', {text: ''}), all = JSON.parse(require('fs').readFileSync(0));
          console.log(JSON.stringify([all.map(s => manuscript(s).trim()), [all[0], all[3], 'Oggetto: Disdetta della palestra\\n\\nBuongiorno'].map(s => headed(s, x, n))]));""", texts, True)
        self.assertEqual(out, [letter] * 3 + [plain] * 2 + [letter])
        self.assertEqual(names, ['Dimissioni volontarie', 'Lettera di dimissioni', 'Disdetta della palestra'])
        named = [('fammi una fattura', '# Fattura n. [numero] del [data]', 'Fattura'), ('fammi un cv', '# [Nome e cognome]', 'CV'), ('crea un curriculum per un cuoco', '# [Nome e cognome]', 'Curriculum per un cuoco'), ('fammi un cv', '# Anna Verdi', 'Anna Verdi'),
                 ('write me a cover letter', 'Dear [name],', 'Cover letter'), ('ora scrivimi una lettera di disdetta', 'Gentile [nome],', 'Lettera di disdetta'), ('scrivi il verbale', '# Verbale dell’assemblea del [data]', 'Verbale dell’assemblea'), ('make an invoice', '# Invoice #[number]', 'Invoice'),
                 ('fammi un volantino per la mia pizzeria', '# Alla [Nome] si mangia bene', 'Volantino per la mia pizzeria'),
                 ('scrivi una lettera di reclamo', 'Oggetto: Richiesta di rimborso per il volo cancellato del 12 maggio 2026 da Roma a Milano', 'Richiesta di rimborso per il volo cancellato del 12 maggio'), ('fammi un contratto', '# Contratto di locazione ad uso abitativo tra Mario Rossi e la signora Anna Verdi', 'Contratto di locazione ad uso abitativo tra Mario Rossi'),
                 ('Buongiorno, mi serve una fattura per tre ore di lavoro', '# [Nome]', 'Fattura per tre ore di lavoro'), ('avrei bisogno di una fattura', '# [Nome]', 'Fattura'), ('scrivi una lettera', 'Oggetto: richiesta di attività', 'richiesta di attività')]
        got = self.run_script("""document.createElement = tag => { const e = {localName: tag, nodeType: 1, childNodes: [], setAttribute() {}, append(...x) { e.childNodes.push(...x.map(y => typeof y === 'string' ? {nodeType: 3, data: y} : y)); }}; return e; };
          engine = {settings: {context: 32768}, model: {file: 'a', thoughts: 'choice'}};
          console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(([ask, text]) => { const x = fresh(), up = put(x, 0, 'user', question(x, 0, ask, [])); return headed(text + '\\n\\nTesto.', x, put(x, up.id, 'assistant', {text: ''})); })));""", [n[:2] for n in named], True)
        self.assertEqual(got, [n[2] for n in named])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_what_an_answer_may_be(self):
        """An example in a lesson is no program to run, lines that somebody wants a hundred times are no circle, the code of an answer is not judged by its numbers, and an answer that could run no program ends with what was printed."""
        script, cut = page(), lambda a, b: script[script.index(a):script.index(b, script.index(a))]
        out = self.run_script(cut('const RESULTS = ', 'function rewrite(') + cut('const OFTEN = ', 'function unroll(') + r"""engine = {settings: {context: 32768}, model: {file: 'a', thoughts: 'choice'}};
          const F = '`'.repeat(3), make = (q, text, more) => { const x = fresh(), up = put(x, 0, 'user', question(x, 0, q, [])); return [x, up, put(x, up.id, 'assistant', {text, ...more})]; };
          const ran = output => ({output, files: [], charts: [], tables: [], error: null}), print = `\n\n${F}python\nprint(6 * 7)\n${F}\n`, program = `${F}run python\nprint(51)\n${F}`;
          const lessons = [['spiegami il ciclo for', 'Il ciclo for ripete le istruzioni.'], ['mi spieghi la ricorsione?', 'Ecco un esempio:'], ['come si fa un if?', 'Si scrive `if` e la condizione:'], ['erkläre mir Rekursion', 'Sie ruft sich selbst auf:'], ['differenza tra while e for', 'Ecco:'], ['quanto fa 17% di 340', 'Calcolo:'], ['ho 60 giorni per i ricorsi, quando scade?', 'Ad esempio, dal 3 marzo:'], ['quante combinazioni ci sono con 5 cifre?', 'Proviamo tutte le possibilità.']].map(([q, lead]) => !!borrowed(...make(q, lead + print)));
          const circles = ['scrivi 100 volte non devo parlare in classe', 'ripeti ciao 500 volte', 'escribe cien veces no debo hablar', 'Who of the three is a knight?', 'quante volte 7 sta in 100?', 'lancio un dado 100 volte, qual è la probabilità di avere almeno un 6?', 'quanti numeri di 4 cifre senza ripetizioni ci sono?'].map(q => { const [x, , n] = make(q, 'a', {cut: true, use: {round: true}}); return circled(x, n); });
          const after = text => { const [x, , a] = make('quanto costano 17 biglietti da 3 euro?', program, {ran: ran('51')}), up = put(x, a.id, 'user', {hidden: true, text: '.'}), n = put(x, up.id, 'assistant', {text}); return [x, up, n]; };
          const judged = ['Costano 54 euro.', `Costano 54 euro.${print}`, `${F}\n17 × 3 = 51\n${F}\n\nCostano 54 euro.`].map(s => ignores(...after(s)));
          const [x, , n] = after(program), ends = [];
          for (const goes of [true, true, false]) { n.text = concluded(x, n, goes); ends.push(n.text); if (goes) n.text += '\n\n' + program; }
          console.log(JSON.stringify([lessons, circles, judged, ends, rimmed(`Ecco:\n\n${F}markdown\n# Preventivo\n\nTesto\n${F}\n\nControlla i prezzi.`, 'pdf'), rimmed('# Preventivo\n\nTesto', 'pdf')]));""", None, 'writing')
        self.assertEqual(out, [[False] * 5 + [True] * 3, [False] * 3 + [True] * 4, ['54', '', '54'], ['Il risultato', 'Il risultato', '51'], ['Ecco:', 'Controlla i prezzi.'], ['', '']])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_names_of_sheets(self):
        """Excel allows 31 letters and no / in the name of a sheet, and the formulas of the other sheets follow."""
        long = 'Riepilogo dei costi del 2026/2027 per la sede'
        out = self.run_script("console.log(JSON.stringify(sheetnames(JSON.parse(require('fs').readFileSync(0)))));", [[long, [['Voce', 'Costo'], ['Pane', 2]]], ['Totale', [['Somma', f"='{long}'!B2*2"], ['Testo', long]]]], True)
        name = out[0][0]
        self.assertTrue(len(name) <= 31 and '/' not in name and name.startswith('Riepilogo'), name)
        self.assertEqual(out[1], ['Totale', [['Somma', f"='{name}'!B2*2"], ['Testo', long]]])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_running_what_is_there(self):
        """"Run it" starts the program of the answer before, and makes no new one. A wish for a change does."""
        run = ['esegui il programma', 'avvialo', 'fallo partire', 'run the program', 'run it', 'lancia il programma', 'eseguilo', 'prova il programma']
        change = ['il programma non parte', 'fai il programma più bello', 'aggiungi la sottrazione']
        out = self.run_script("""
          engine = {settings: {context: 32768}, model: {file: 'a', thoughts: 'choice'}};
          console.log(JSON.stringify(['print(sum(range(10)))', 'print(2 * int(input("? ")))'].map(p => JSON.parse(require('fs').readFileSync(0, 'utf8') || globalThis.data).map(s => {
            const x = fresh(); put(x, x.at, 'user', question(x, x.at, 'crea un programma in python che raddoppia', [])), put(x, x.at, 'assistant', {text: 'Ecco:\\n\\n```python\\n' + p + '\\n```'});
            const q = question(x, x.at, s, []);
            return q.program ? 'runs' : /there is a button/.test(q.order || '') ? 'button' : q.trial ? 'anew' : '';
          }))));""".replace("JSON.parse(require('fs').readFileSync(0, 'utf8') || globalThis.data)", 'DATA').replace('console.log', "const DATA = JSON.parse(require('fs').readFileSync(0)); console.log"), run + change, True)
        self.assertEqual(out, [['runs'] * len(run) + ['anew'] * len(change), ['button'] * len(run) + ['anew'] * len(change)])  # a program that asks waits for the user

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
          console.log(JSON.stringify([own, data.map(s => question(x, n.id, s, [])).map(q => [q.make || null, /Write all of it anew/.test(q.order || '')]), data.map(s => question(plain, 2, s, []).make || null), question(x, n.id, 'Ora fammi una presentazione', []).make,
            ['metti una slide sulla Gioconda', "togli l'ultima slide", 'add a slide about costs', 'fammi delle slide su Raffaello', 'metti le slide in pdf'].map(s => {
              const y = fresh();
              put(y, 0, 'user', question(y, 0, 'Fammi una presentazione su Leonardo', [])), put(y, 1, 'assistant', {text: '# Leonardo'});
              const q = question(y, 2, s, []);
              return [q.make, /Write all of it anew/.test(q.order || '')];
            })]));
          }"""
        own, after, plain, slides, parts = self.run_script(script, changes + others, True)
        self.assertEqual([own, slides], ['docx', 'pptx'])
        self.assertEqual(parts, [['pptx', True]] * 3 + [['pptx', False], ['pdf', False]])  # a slide more or less, another presentation, another kind of file
        self.assertEqual(after, [['docx', True]] * len(changes) + [[None, False]] * len(others))
        self.assertEqual(plain, [None] * len(changes + others))

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_tables_that_have_to_be_calculated(self):
        """A table with many rows, dates or prime numbers comes from a program, the others from an example with formulas."""
        wanted = {'crea un excel con 500 numeri casuali': 'program', 'fammi un csv con le date di tutti i lunedì del 2027': 'program', 'crea un excel con il calendario 2027': 'program', 'crea un excel con i primi 100 numeri primi': 'program', 'an excel with all days of march, please make it': 'program',
                  'crea un excel con le spese': 'model', 'crea un excel con i turni di marzo': 'model', 'fammi un excel con il budget mensile': 'model', 'make an excel for my invoices': 'model', 'crea un pdf con il calendario delle lezioni': 'model'}
        found = self.run_script("""engine = {settings: {context: 32768}, model: {file: 'a'}};
          console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => { const q = question(fresh(), 0, s, []); return q.wants && q.code ? 'program' : q.make ? 'model' : ''; })));""", list(wanted), True)
        self.assertEqual(dict(zip(wanted, found)), wanted)

    def test_a_file_is_called_after_its_subject(self):
        """A table without a heading gets the subject of the request as its name, not the whole request."""
        names = {'genra un excel con le spese del mese': 'Spese del mese', "puoi farmi un excel con l'inventario del negozio?": 'Inventario del negozio', 'fammi un excel per gestire le ore di lavoro': 'Gestire le ore di lavoro', 'crea una tabella excel con i turni di marzo': 'Turni di marzo',
                 'crea una presentazione su Roma': 'Roma', 'create an excel with my expenses': 'Expenses', 'make a spreadsheet for a budget': 'Budget', 'fammi un excel': 'fammi un excel', 'Come faccio un excel?': 'Come faccio un excel?', 'la mia chat sul mare': 'la mia chat sul mare'}
        found = self.run_script("console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(matter)));", list(names), True)
        self.assertEqual(dict(zip(names, found)), names)

    def test_games_by_name(self):
        """Who asks for a game gets one that can be played at once, however it is asked for: by its name alone, without a verb, of any kind, and in both kinds of chats. Games for a table or a party, rules, stories, programs in Python and what only sounds like a game are something else."""
        games = '''crea tetris|fammi pacman|gioco di scacchi contro il computer|crea un gioco di biliardo|crea snake|fai un tetris|fammi un campo minato|crea un sudoku|crea il gioco del 15|crea un gioco|fammi un gioco|voglio giocare a tetris|giochiamo a scacchi|fammi giocare a snake
            puoi creare tetris?|mi fai tetris?|crea una versione di space invaders|crea un clone di flappy bird|crea forza 4|fammi tris|crea il tris|crea un gioco di bowling|crea un gioco per imparare le tabelline|crea un gioco di matematica per bambini|fammi un gioco di cucina|crea un gioco sul sistema solare
            gioco del serpente|gioco di macchine|videogioco di calcio|un gioco con una navicella che spara|crea un gioco dove una gallina deve attraversare la strada|crea un gioco di pesca|make tetris|create a chess game|build pac-man|write a pong game|make me a game|snake game|chess game against the computer
            crea l'impiccato|crea il gioco dell'impiccato|gioco dell'impiccato|crea 2048|mi crei un gioco?|crea un giochino per mia figlia|crea un gioco per il mio nipotino|scrivi un gioco|sviluppa un gioco di guerra|crea un gioco di natale|crea un gioco con gli animali|crea battaglia navale|play tetris|voglio un videogioco
            crea blackjack|crea un gioco di logica|fammi un gioco dove devo prendere le monete|crea un gioco di salti|realizza un gioco a livelli|crea un gioco tipo candy crush|programma un gioco|crea un gioco di cavalli|crea un gioco di dinosauri|crea un gioco bellissimo|crea un gioco in cui un gatto salta
            crea la dama|fammi una partita a scacchi contro il computer|crea un gioco di memoria|crea un quiz game|crea un gioco a quiz sulla storia|crea un gioco di parole crociate|gioco dove il giocatore è un gatto che salta|gioco con le macchine|crea un puzzle game|crea un gioco di Super Mario|scacchi contro il computer|tetris in html|fammi un gioco a cui giocare in due|mi puoi fare un gioco di tennis?'''
        others = '''inventa un gioco per bambini|crea un gioco da tavolo sulle macchine|crea un gioco a squadre con una gara di salti|scrivi le regole del gioco del tris|gioco a tennis ogni domenica|crea un gioco di carte per la festa|gioco di parole|scrivi un gioco di parole su Roma|come si gioca a scacchi?
            fammi un tris di primi|crea una dama di compagnia|mi piace giocare a tetris|chi ha inventato tetris?|vorrei imparare a giocare a scacchi|spiegami il gioco degli scacchi|scrivi un articolo sul gioco del Tetris|crea un gioco di prestigio|facciamo un gioco|fai un gioco con me|dammi un gioco da fare in macchina
            crea una storia su un gioco|crea il nome del gioco|crea un personaggio per il mio gioco|consigliami dei giochi|crea una lista di giochi per pc|qual è il miglior gioco di scacchi?|le regole di forza 4|storia di tetris|crea snake in python|crea tetris in java|crea il gioco del serpente in python|quando è uscito pacman?
            gioco di ruolo|crea un gioco di ruolo|crea un sudoku da stampare|crea un gioco di squadra per la palestra|crea un gioco rompighiaccio|write a review of a game|what game should I play?|giochi olimpici|il gioco del calcio è nato in Inghilterra|gioco d'azzardo: quali rischi?|fammi una ricetta|scacchi
            crea una torta a forma di tetris|dama|scrivi una poesia sul gioco|crea un gioco per 20 persone|dimmi tutto su pacman|parlami di tetris|gioco con mio figlio ogni sera|gioco a calcio da dieci anni|il gioco degli scacchi è molto antico|ho perso una partita a scacchi|sudoku: come si risolve?|crea un corso di scacchi|crea un torneo di scacchi per la scuola|crea un volantino per il torneo di tetris|fammi un pdf sul gioco degli scacchi|crea un gioco in python|scrivi snake in pygame|crea una presentazione su tetris'''
        never = '''I love this game|mi piace questo gioco|bel gioco!|il gioco non parte|this is a great game|che bel gioco|il gioco è troppo difficile|grazie per il gioco|gioco bellissimo|questo gioco è noioso|the game does not start|I do not like the game
            spiegami il codice del gioco|perché il serpente non si muove?|what is the best chess game?|my favourite chess game|come funziona il gioco?|il gioco si blocca|non mi piace il gioco|ho finito il gioco|snake è il mio gioco preferito|tetris è un classico|adoro tetris
            quanto è vecchio tetris|tetris è stato inventato in Russia|pong fu il primo videogioco|ho battuto il record a snake|la dama bianca|dama e cavaliere|memory leak in C|il solitario George|bowling alley near me|snake case o camel case?|convert camelCase to snake_case|trasforma i nomi in snake case
            pong in redis|cos'è un 2048 bit key?|genera una chiave RSA 2048|crea una chiave rsa a 2048 bit|crea un certificato 2048|write a function for memory usage|crea un indice memory in mysql|crea una tabella memory|un tris d'assi|crea un tris di antipasti'''
        games, others, never = ([s.strip() for line in v.split('\n') for s in line.split('|')] for v in (games, others, never))
        script = """
          engine = {settings: {context: 32768}, model: {file: 'a'}};
          {
          const kind = (s, code) => { const q = question(fresh(false, code), 0, s, []); return !!q.site && ['game', 'tool'].includes(q.trial); };
          console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => [kind(s, false), kind(s, true)])));
          }"""
        found = self.run_script(script, games + others + never, True)
        for s, (chat, code) in zip(games, found): self.assertTrue(chat and code, s)
        for s, (chat, code) in zip(others, found[len(games):]): self.assertFalse(chat, s)
        for s, (chat, code) in zip(never, found[len(games) + len(others):]): self.assertFalse(chat or code, s)

    def test_sites(self):
        """Somebody who wants a site gets a page in one piece, without programs and a search beside it. Somebody who asks about sites, or wants a text for one, does not."""
        sites = '''crea un sito web curato moderno minimal e carino per una pasticceria|Crea un sito web|fammi una landing page per la mia palestra|mi fai un sito per il mio bar?|sviluppa un sito internet per un dietista
            vorrei una pagina web con il menu del ristorante|Mi serve un sito vetrina per uno studio legale|sito web per un fotografo|una landing page|scrivi il codice html di una pagina di contatti|dammi il codice di un sito per un hotel
            Build me a modern website for a coffee shop|create a landing page for a yoga studio|make a web page about whales|I want a personal website with a dark look|design a homepage for a bank|website for a florist
            write an HTML page with a clock|make a browser game with a snake|crea un gioco html|crea una web app per la lista della spesa|progetta il design di un sito per una libreria
            Crea il gioco del serpente per il browser, semplice e carino|Fai il gioco del serpente in una pagina html|crea il gioco del serpente|make a snake game|write a small tetris game|fammi un gioco di memory con le emoji|build a game for the browser
            fammi una calcolatrice in una pagina web|crea un convertitore di unità in html|crea in html un gioco di memoria|build an interactive quiz in the browser|make a web page that tracks my steps|crea un volantino in html per la festa del paese
            crea un gioco di macchine|fammi un gioco con una navicella spaziale|crea un videogioco|crea un gioco di salti con gli ostacoli|crea un gioco di un serpente che morde una mela|make a game with cars
            crea una pagina portfolio per una fotografa|sviluppa un'applicazione web per le note|crea il gioco del tris con html, css e javascript|mi crei un calendario in html?
            Erstelle eine Website für eine Bäckerei|Crée un site web pour une boulangerie|Crea un sitio web para una panadería|Cria um site para uma padaria'''
        others = '''come si crea un sito web?|how do I build a website?|che cos'è una landing page?|scrivi un articolo per il sito della scuola|scrivi una descrizione per il mio sito web|write a text about our website|riassumi questo sito: www.example.com
            quanto costa un sito web?|what is the best website for recipes?|qual è il sito della Ferrari?|cerca sul sito del comune gli orari|fammi un riassunto della pagina web|crea una lista di siti web di cucina|make a list of websites
            create a python script that downloads a web page|scrivi una email per vendere un sito web|write a review of this site|dimmi di che cosa parla questa pagina web|mi piace il tuo sito|il sito non funziona, perché?|the site is down
            spiegami come funziona l'html|crea una tabella con i siti più visitati|grazie|scrivi una poesia sul mare|Qual è il sito archeologico più grande?|crea una presentazione sui siti web
            crea un gioco da tavolo sulle macchine|inventa un gioco di corsa per bambini|crea un gioco a squadre con una gara di salti|scrivi le regole del gioco del tris|gioco a tennis ogni domenica
            write a snake game in Python|crea un gioco di carte per la festa|inventa un gioco per bambini|come si crea il gioco del serpente?|scrivi un articolo sul gioco del Tetris|scrivi la storia dei giochi per browser|spiegami il gioco del memory
            converti questo testo in html|traduci questa pagina html in italiano|come si fa una calcolatrice in html?|crea un quiz sull'html|scrivi un articolo sul browser web|crea una calcolatrice in python|crea un portfolio di investimenti
            write a script that converts html to markdown|crea un quiz di dieci domande sulla cellula|scrivi un test per la mia app web'''
        sites, others = ([s.strip() for line in v.split('\n') for s in line.split('|')] for v in (sites, others))
        changes = ['cambia i colori in blu', 'aggiungi una sezione con le recensioni', 'make the header smaller', 'Rendilo più elegante']
        script = """
          engine = {settings: {context: 32768}, model: {file: 'a'}};
          Object.assign(settings, {code: true, web: true, deep: true});
          {
          const data = JSON.parse(require('fs').readFileSync(0)), x = fresh(), seen = q => [!!q.site, !!q.web, !!q.code, [...[PAGE, 'Wrong and empty input does no harm', REPAGE].map(o => +(q.order || '').includes(o)), +GAMING.test(q.order)].join('')];
          put(x, 0, 'user', question(x, 0, 'crea un sito web per un bar', []));
          const n = put(x, 1, 'assistant', {text: 'Ecco.\\n\\n```html\\n<!DOCTYPE html>\\n<html><head><link rel="stylesheet" href="kit.css"></head><body>Bar</body></html>\\n```\\n'});
          const game = fresh();
          put(game, 0, 'user', question(game, 0, 'crea un gioco html con un serpente', []));
          const g = put(game, 1, 'assistant', {text: '```html\\n<!DOCTYPE html>\\n<html><body><canvas></canvas></body></html>\\n```\\n'});
          console.log(JSON.stringify([data.sites.map(s => builds(s)), data.others.map(s => builds(s)), seen(x.nodes[1]), data.changes.map(s => seen(question(x, n.id, s, []))), seen(question(x, n.id, 'Grazie!', [])),
            seen(question(fresh(), 0, 'crea un sito web con le ultime notizie, cercale su internet', [])), seen(question(fresh(), 0, 'crea un sito internet per un bar', [])), seen(game.nodes[1]), seen(question(game, g.id, 'rendilo più veloce', [])),
            data.tools.map(toolish), data.looks.map(toolish)]));
          }"""
        tools = ['crea un gioco html con un serpente', 'crea il gioco del serpente per il browser', 'crea una web app per la lista della spesa', 'una pagina html con un timer per la cucina', 'write an HTML page with a clock', "sviluppa un'app web di note", 'pagina web per calcolare la rata del mutuo', 'fammi una tastiera di pianoforte in html',
                 'crea una pagina html per dividere le spese', 'crea un generatore di password in una pagina html', 'make a web page that tracks my water intake']
        looks = ["crea una landing page per un'app di meditazione", "sito web per la mia app", 'fammi un sito per il nostro nuovo gioco da tavolo', 'a website for my new game', "la home page dell'app", 'crea un sito web per una pasticceria', 'site web pour un jeu', 'crea il mio curriculum in html', 'crea un menu del ristorante in html']
        *out, tools, looks = self.run_script(script, dict(sites=sites, others=others, changes=changes, tools=tools, looks=looks), True)
        self.assertEqual((tools, looks), ([True] * len(tools), [False] * len(looks)))
        for said, found, wanted in (sites, out[0], True), (others, out[1], False):
            for s, one in zip(said, found):
                with self.subTest(s): self.assertEqual(one, wanted)
        self.assertEqual(out[2], [True, False, False, '1000'])
        self.assertEqual(out[3], [[True, False, False, '1010']] * len(changes))
        self.assertEqual(out[4][0], False)
        self.assertEqual([out[5][:2], out[6][:2]], [[True, True], [True, False]])
        self.assertEqual(out[7:], [[True, False, False, '0001'], [True, False, False, '0110']])  # one that was made without the kit stays without it

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_programs_that_somebody_wants(self):
        """Somebody who wants a program gets one that runs here, if no other language is named, and the app tries it. A plan for a party is no program,
        and somebody who asks about programs gets an answer."""
        python = """crea una calcolatrice in python|calcolatrice in python|fammi un quiz in python|scrivi uno script python che legge un file csv|crea una calcolatrice con python|write a calculator using python|scrivi un programma che calcola l'area di un cerchio
            fammi un programma per calcolare lo sconto|scrivi uno script che converte i gradi in fahrenheit|crea un programma che chiede il nome e saluta|write a python script that renames files|scrivi una funzione che verifica se un numero è primo
            programma python per gestire i contatti|script python che trova le foto duplicate|crea un gioco a domande in python|crea un programma python per catalogare i miei libri|crea un piano di ammortamento in python|write a python batch rename tool for photos
            crea un gestionale python per un'officina|make a contact book app in python|Schreibe ein Python Programm, das Wörter zählt|crie um programa em python que gera senhas|script python che converte un csv in excel|crea un programma in python con database mysql
            scrivi un programma dove il computer pensa un numero segreto|crea un archivio di libri in python con sqlite3|fammi un programma python con esempi di uso|scrivi un programma python che genera una pagina html"""
        coded = """crea una classe per un conto bancario|scrivi il codice di un bot|fammi un gestionale per una palestra|write a class for a library"""  # in a chat for programs
        others = """spiegami le liste in python|scrivi una guida alle liste in python|crea un corso di python|come si esegue un programma python?|fammi un esempio di ciclo for in python|crea un programma di allenamento per dimagrire|fammi il programma della festa
            scrivi il programma per una gita a Roma|crea un piano di studio per imparare python|scrivi una calcolatrice in java|crea uno script in javascript che ordina una lista|scrivi una funzione excel per la media|crea una query sql|perché python è lento?
            fammi un riassunto del codice civile|quanto fa 3+4 con python|scrivi un programma in c che stampa ciao|fammi un programma c++ per la media|what is a python decorator?|crea un'app android|crea un gioco di un serpente
            fammi degli esempi di funzioni python|fammi 10 domande su python|scrivi 5 esercizi sulle classi in python|differenza tra liste e tuple in python|write a short article about python scripts|crea un quiz su python|converti questo programma python in java
            scrivi un testo sulle funzioni in python|scrivi una mail al mio capo sul programma python|fammi una tabella con le funzioni di python|fammi un curriculum da programmatore python|tutorial python sulle classi|il mio programma python è lento"""
        tools = """crea una calcolatrice|fammi un timer|crea un cronometro|mi serve un convertitore di valute|crea un generatore di password|crea un'app per le spese|crea una to do list|crea una ruota della fortuna|make a stopwatch
            fammi una pagina che genera password robuste|mi serve una pagina per convertire i chilometri in miglia|fammi una pagina che dice che ora è|fammi un'app con le flash card per imparare i verbi inglesi|fammi una pagina per estrarre un nome a caso dalla classe
            fammi un blocco note che salva da solo|fammi un dado virtuale a sei facce|fammi un contatore di parole|fammi un calcolatore di sconto percentuale|fammi la lista della spesa da spuntare al supermercato|fammi un quiz sulle capitali europee con il punteggio
            mi serve una pagina con la tecnica del pomodoro, 50 minuti di studio e 10 di pausa|fammi una rubrica dei contatti con la ricerca|fammi un orologio digitale a schermo intero|make a page that counts words"""
        texts = """imposta un timer di 5 minuti|come funziona un timer?|crea una lista della spesa|fammi un quiz sulla storia romana|scrivi un testo pubblicitario per un'app|vorrei un'app per dimagrire|scrivi la descrizione della mia app|crea una calcolatrice in java
            chi ha inventato la calcolatrice?|in che anno è stata inventata la calcolatrice|quando è stato creato tetris?|chi ha creato snake?|who invented the calculator?|fammi un'app|crea una pagina che parla di calcolatrici|fammi una pagina di appunti sulla fotosintesi
            come si legge il contatore del gas?|spiegami il lancio dei dadi in probabilità|scrivi una mail all'editor della rivista|scrivi un'applicazione dei principi di Newton|crea delle flashcard per ripassare la storia|fammi una checklist per la valigia"""
        runs = {'esegui il programma': 1, 'eseguilo': 1, 'puoi eseguirlo?': 1, 'run it': 1, 'fai girare il programma': 1, 'run the code': 1, 'come si esegue un programma python?': 0, 'quando esegui il codice cosa succede?': 0, 'quando eseguo il codice ottengo un errore': 2,
                'when I run the code I get an error': 2, 'se lancio il programma si chiude': 2, 'il programma non si esegue': 2, 'aggiungi la radice quadrata': 2, 'grazie': 0}
        cut = lambda v: [s.strip() for line in v.split('\n') for s in line.split('|')]
        lists = [cut(v) for v in (python, coded, others, tools, texts)]
        *kinds, first, asking, plain = self.run_script("""
          engine = {settings: {context: 32768}, model: {file: 'a'}};
          {
          const {lists, runs} = JSON.parse(require('fs').readFileSync(0));
          const kind = (text, code) => { const x = fresh(false, code), q = question(x, x.at, text, []); return q.trial || (q.site ? 'site' : ''); };
          const after = said => runs.map(text => { const x = fresh(); put(x, x.at, 'user', question(x, x.at, 'crea una calcolatrice in python', [])); put(x, x.at, 'assistant', {text: said}); const q = question(x, x.at, text, []); return q.program ? 1 : q.trial === 'program' ? 2 : /Your program asks/.test(q.order) ? 3 : 0; });
          console.log(JSON.stringify([...lists.map((all, i) => all.map(t => kind(t, i === 1))), kind('crea una calcolatrice in python', true), after('```python\\na = input()\\nprint(a)\\n```\\n'), after('Ecco:\\n\\n```python\\nprint(2 + 3)\\n```\\n')]));
          }""", dict(lists=lists, runs=list(runs)), True)
        for said, found, wanted in zip(lists, kinds, (['program'], ['program'], ['', 'game'], ['tool'], [''])):
            for text, kind in zip(said, found):
                with self.subTest(text): self.assertIn(kind, wanted)
        self.assertEqual(first, 'program')
        self.assertEqual(dict(zip(runs, plain)), runs)
        self.assertEqual(dict(zip(runs, asking)), {k: 3 if v == 1 else v for k, v in runs.items()})  # nobody can type for a program that the model starts

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_a_program_that_calculates_nothing(self):
        """A model that writes a text into a program and prints it has to write it as its answer, since nobody reads it there. And a result that only stood in the program is none."""
        none = dict(files=[], charts=[], tables=[])
        notice = 'NOTICE TO ALL RESIDENTS\n\nThere will be no water on 14 February from 9 to 13.'
        cases = [[f'text = """\n{notice}\n"""\nprint(text)', dict(none, output=notice), ''], ['print("The solution is the knight on the left")', dict(none, output='The solution is the knight on the left'), 'Who lies?'],
                 ['print("The sum is", 2 + 2, "and nothing else")', dict(none, output='The sum is 4 and nothing else'), 'How much is it?'], ['print(6 * 7)', dict(none, output='42'), 'How much is it?'], ['print("ok, this is a long line of text")', dict(none, output='ok, this is a long line of text', error='NameError'), ''],
                 ['for name in ["Anna sits on the left side", "Anna sits on the right side"]:\n    if "left" in name: # one of two\n        print(name)', dict(none, output='Anna sits on the left side', python=True), 'Where is Anna?'],
                 ["# if it's so\nprint('The solution is if and only if it holds')", dict(none, output='The solution is if and only if it holds', python=True), 'What holds?'],
                 ["print('=' * 40)\nprint('Durante l\\'attesa il pullman non parte')", dict(none, output='=' * 40 + "\nDurante l'attesa il pullman non parte", python=True), ''], ["print('The number of lines in the file is:')\nprint(readText(fileNames[0]).split('\\n').length)", dict(none, output='The number of lines in the file is:\n48'), 'How many lines has this file?']]
        got = self.run_script("""console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(([code, r, asked]) => { const recites = recited(code, r); return [recites, report(r, {lang: 'English', asked, recites, sought: !!asked})]; })));""", cases, True)
        self.assertEqual([recites for recites, _ in got], [True, True, False, False, False, False, True, True, False])
        self.assertIn('Write this text as your answer now', got[0][1])
        self.assertNotIn('do not repeat', got[0][1])
        self.assertIn('Write another complete ```run block that finds the result out', got[1][1])
        self.assertNotIn('calculated nothing', got[2][1] + got[3][1] + got[4][1])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_how_much_chance(self):
        """A program that solves a problem, and what follows from it, leave little to chance. Everything else is as the user has set it."""
        got = self.run_script("""const x = fresh(), ids = {};
          for (const [k, more] of Object.entries({talk: {}, may: {code: true}, must: {code: true, must: true}, page: {trial: 'game'}, table: {make: 'xlsx'}, paper: {make: 'pdf', text: 'mi fai una fattura?'}, tale: {make: 'pdf', text: 'scrivi un racconto in pdf'}})) ids[k] = put(x, x.at, 'user', {text: 'How many?', ...more}).id;
          ids.after = put(x, put(x, ids.must, 'assistant', {text: 'A program', ran: {output: '1', files: [], charts: [], tables: []}}).id, 'user', {hidden: true, text: 'It has printed 1.'}).id;
          ids.chapter = put(x, put(x, ids.talk, 'assistant', {text: 'One.'}).id, 'user', {hidden: true, text: 'Go on.'}).id;
          const look = () => Object.fromEntries(Object.entries(ids).map(([k, id]) => [k, chance(x, id)])), usual = look();
          settings.temperature = .1;
          console.log(JSON.stringify([usual, look()]));""", None, True)
        self.assertEqual(got[0], {'talk': .6, 'may': .6, 'must': .2, 'after': .2, 'chapter': .6, 'page': .2, 'table': .3, 'paper': .3, 'tale': .6})
        self.assertEqual(set(got[1].values()), {.1})

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_a_paper_and_nothing_else(self):
        head = '| | |\n|---|---|\n| **[Name]**<br>[town] | **[Shop]**<br>[town] |'
        letter = f'{head}\n\n[Town], 1 January 2027\n\n**Subject: resignation**\n\nDear [name],\n\nI leave on 15 February.\n\nYours sincerely,\n<br>\n[Name]'
        cases = [(f'The names go into the gaps.\n\n~~~markdown\n{letter}\n~~~\n\nFill in the fields in square brackets.', letter), (f'~~~md\n{letter}\n~~~', letter), (f'```markdown\n{letter}\n```', letter),
                 ('What is missing: ' + 'the number of days. ' * 18 + f'\n\n~~~markdown\n{letter}\n~~~\n\nFill in the gaps.\n\nGood luck.', letter), (f'<example>\n{letter}\n</example>', letter), ('I have added the interest. ' * 20 + f'\n\n---\n\n# Contract\n\nOne.', '# Contract\n\nOne.'),
                 ('# CV\n\n- [Tasks, such as: serving [number] tables]\n- [Town]', '# CV\n\n- [Tasks, such as: serving number tables]\n- [Town]'), ('# Code\n\n`[first [second] third]` and [a link [1]](x)', '# Code\n\n`[first [second] third]` and [a link [1]](x)'), ('# Links\n\n[see [chapter]](https://a.org)', '# Links\n\n[see [chapter]](https://a.org)'),
                 ('# To collect\n\nAt [the office, such as "Post office of [town]" or "branch [name]"] on [date].</br>[Name]', '# To collect\n\nAt [the office, such as "Post office of town" or "branch name"] on [date].<br>[Name]'),
                 ('# Signed\n\n| | |\n|---|---|\n| [Date] | [Name] |\n</br>\n\nIt holds from tomorrow on.', '# Signed\n\n| | |\n|---|---|\n| [Date] | [Name] |\n\nIt holds from tomorrow on.'),
                 (f'Every morning at seven you open the shop, and now it is time to say goodbye.\n\n{letter}', letter), (f'**Registered letter**\n\n{letter}', f'**Registered letter**\n\n{letter}'), (f'Milan, 1 January 2027.\n\n{letter}', f'Milan, 1 January 2027.\n\n{letter}')]
        program = '# Word counter\n\nIt counts words.\n\n## Start\n\n```bash\nnpm start\n```'
        guide = '# A guide to Markdown\n\nMarkdown is a simple way to give a text a form.\n\n```markdown\n# Title\n**bold**\n```\n\nThe sign makes a title.\n\n## Lists\n\n```markdown\n- bread\n- milk\n```\n\nEvery line with a dash is an item.'
        facts = 'Mont Blanc is the highest mountain of the Alps, and it stands on the border between Italy and France. These are the facts:\n\n| | |\n|---|---|\n| **Height** | 4,806 m |\n| **First climbed** | 8 August 1786 |\n\nThe usual way from Italy begins in Val Veny.'
        first = 'Dear Sir or Madam,\n\nmy name is Mark Black, and I would like to work as a waiter in your restaurant. ' + 'I have served tables for six years. ' * 4 + '\n\nYours faithfully,\n\nMark Black'
        long = "[Describe what has happened, for example: on [date] my account was charged with [amount] € for a service that I have never asked for, although I had cancelled it on [date] and nobody has answered]"
        more = [(f'```markdown\n{program}\n\nThen open the page.\n```', f'{program}\n\nThen open the page.'), (f'~~~markdown\n{program}\n\nThen open the page.\n~~~\n\nHave fun.', f'{program}\n\nThen open the page.'), (f'```markdown\n{program}\n```', program), *((s, s) for s in (program, guide, facts, f'# Complaint\n\n{long}')),
                (f'{first}\n\n# Mark Black\n\nWaiter\n\n## Work\n\n- [Place]', f'{first}\n\n# Mark Black\n\nWaiter\n\n## Work\n\n- [Place]'), ('# Jacobi\n\n$[A, [B, C]] + [B, [C, A]] = 0$ and [a gap [in] a gap]', '# Jacobi\n\n$[A, [B, C]] + [B, [C, A]] = 0$ and [a gap in a gap]'),
                (f'Here is the letter:\n\n```markdown\n{head}\n\nDear', f'{head}\n\nDear'), (f'Here is the letter:\n\n<example>\n{letter}\n</example>\n', letter), ('The gaps are between `[ ]`:\n\n# CV of [Name]\n\n- [Tasks, such as: serving [number] tables with [people]]\n- [Years]', '# CV of [Name]\n\n- [Tasks, such as: serving number tables with people]\n- [Years]'),
                (f'{letter}'.replace('\n<br>\n', '\n</br>\n'), letter.replace('\n<br>\n', '\n')), ('**AGREEMENT**\n\nAnna lends Mark her bicycle until 3 May, and he gives it back clean and in one piece.\n\nRead and signed.\n\n| | |\n|---|---|\n| **Anna** | **Mark** |\n| ........ | ........ |',) * 2]
        self.assertEqual(self.run_script("console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => manuscript(s))));", [s for s, _ in cases + more], True), [right for _, right in cases + more])
        # while it grows, and the words around it
        self.assertEqual(self.run_script("console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => [unfenced(s, 'docx'), rimmed(s, 'docx')])));", ['Here:\n\n~~~markdown\n# A', 'Here:\n\n~~~markdown\n# A\n~~~\n\nBye.', '~~~markdown\n# A\n~~', f'```md\n{program}\n\nThen', f'{guide}', '# A\n\n- one'], True),
                         [['# A', ['Here:', '']], ['# A', ['Here:', 'Bye.']], ['# A', ['', '']], [f'{program}\n\nThen', ['', '']], [guide, ['', '']], ['# A\n\n- one', ['', '']]])
        # what somebody has typed stands where the gap was, in the file and for the model. In an older chat nested gaps were filled in one by one, and a file of the user stays as it is
        typed = self.run_script("""{
          const x = fresh(), cv = '# CV\\n\\n- [Tasks: serving [number] tables]\\n- [Town]', F = '```', look = n => [paperwork(x, n), history(x, n.id).at(-1).content, unfilled(x, n)];
          const first = put(x, x.at, 'user', {text: 'my CV', make: 'pdf'}), other = put(x, x.at, 'user', {text: 'as a PDF', make: 'pdf', copied: 'file'}), add = (text, more) => put(x, first.id, 'assistant', {text, ...more});
          console.log(JSON.stringify([add(F + 'markdown\\n' + cv + '\\n' + F, {filled: {0: 'I cook', 1: 'Rome'}, joined: true}), add(cv, {filled: {0: '12', 1: 'Rome'}}), add(cv, {}), put(x, other.id, 'assistant', {text: 'Title\\n\\n' + cv, told: 'The file is there.'})].map(look)));
        }""", None, True)
        paper = '# CV\n\n- [Tasks: serving [number] tables]\n- [Town]'
        merged = paper.replace('[number]', 'number')
        self.assertEqual(typed, [['# CV\n\n- I cook\n- Rome'] * 2 + [merged], [paper.replace('[number]', '12').replace('[Town]', 'Rome')] * 2 + [paper], [merged, paper, merged], [f'Title\n\n{paper}', 'The file is there.', f'Title\n\n{paper}']])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_examples(self):
        """A program, a tool, a document, a table or slides begin with a tried example of the same kind. Every one of them is right itself."""
        asked = {'crea un pdf con la fattura per un sito web': 'invoice', 'fammi un curriculum in pdf': 'cv', 'scrivi una lettera di dimissioni in word': 'resignation', 'crea un pdf con un contratto di affitto': 'contract', 'scrivi una lettera di dimissioni': 'resignation',
                 'fammi una delega per ritirare un pacco': 'authorisation', "scrivi una lettera d'amore a Giulia": '', 'come si scrive una lettera di dimissioni?': '', 'scrivi una poesia sul mare': '', 'crea un pdf con una poesia': '', 'spiegami cosa è un contratto': '',
                 'crea un excel per le spese di casa': 'expenses', 'crea un file excel per gestire il magazzino': 'stock', 'crea un excel con 500 numeri casuali': '', 'crea una presentazione powerpoint sui vulcani': 'talk-subject', 'fammi un powerpoint per la mia tesi di laurea': 'talk-thesis',
                 'crea un pdf sulla seconda guerra mondiale': '', 'scrivi un documento sulla storia di Roma': '', 'crea un pdf con consigli per dormire meglio': 'document', "scrivi un comunicato stampa per l'apertura di una libreria": 'press_release', 'scrivi un racconto in word': '', 'crea una calcolatrice': 'calculator', 'fammi un timer': 'countdown', 'mi serve un convertitore di valute': 'converter', "crea un'app per le spese": 'expenses', 'crea una calcolatrice in python': 'calculator',
                 'fammi una rubrica in python': 'address_book', 'crea snake in python': 'moving_game', 'programma python per gestire i contatti': 'address_book', 'crea un programma python per catalogare i miei libri': 'library', 'crea un quiz in python': 'quiz', 'create an invoice as a PDF': 'invoice', 'write a python program that manages my contacts': 'address_book', 'make a stopwatch': 'stopwatch'}
        found, samples, long = self.run_script("""
          engine = {settings: {context: 32768}, model: {file: 'a'}};
          {
          const asked = JSON.parse(require('fs').readFileSync(0)), whole = 'x '.repeat(3e4);
          const which = text => { const x = fresh(), q = question(x, x.at, text, []); return Object.entries(SAMPLES).flatMap(([kind, all]) => all.map(([k, , , s]) => [k, s, kind])).find(([k, s, kind]) => (q.order || '').includes(localized(s, tongue(text, ''), kind)) || (q.order || '').includes(s) || NATIVE.it[k] && (q.order || '').includes(NATIVE.it[k]))?.[0] || ''; };
          const began = performance.now();
          for (const kind in SAMPLES) sampled(kind, 'crea un programma ' + whole);
          const took = performance.now() - began;
          console.log(JSON.stringify([asked.map(which), Object.fromEntries(Object.entries(SAMPLES).map(([k, all]) => [k, all.map(([name, words, not, text]) => [name, text])])), took]));
          }""", list(asked), True)
        self.assertEqual(dict(zip(asked, found)), asked)
        # A paper in Italian begins with an Italian one. Where there is none, every word is to be translated
        which = {'mi fai una fattura per tre ore di lavoro?': (True, False), 'write me an invoice in Italian': (True, False), 'fammi una fattura in italiano': (True, False), 'fammi una fattura in inglese': (False, False), 'make an invoice for three hours of work': (False, False),
                 'erstelle eine Rechnung für drei Stunden Arbeit': (False, True), 'fammi una fattura in olandese': (False, True), 'crea un excel con una fattura': (False, True), 'fattura': (True, False), 'preventivo ristrutturazione bagno 3000 euro': (False, False), 'invoice': (False, False)}
        orders = self.run_script("""engine = {settings: {context: 32768}, model: {file: 'a'}};
          console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(text => { const x = fresh(); return question(x, x.at, text, []).order || ''; })));""", list(which), True)
        self.assertEqual({q: ('# Fattura n. [numero]' in o, 'Not a word of it stays in English' in o) for q, o in zip(which, orders)}, which)
        # What somebody speaks, or to whom a letter goes, is not the language of the paper
        speaks = {("Write me a CV: I'm a nurse with 10 years of experience, fluent in Spanish.", 'en'): 'en', ('Write a letter to German customers about the new prices', 'en'): 'en', ('Fammi un curriculum: mi chiamo Marco Rossi, diploma di ragioneria, livello B2 in inglese, patente B', 'it'): 'it',
                  ('volantino per lezioni di conversazione in inglese', 'it'): 'it', ('attestato per un corso in lingua inglese', 'it'): 'it', ('Lebenslauf mit guten Kenntnissen in Englisch und Spanisch', 'de'): 'de', ('mon CV, niveau B2 en anglais', 'fr'): 'fr', ('fammi una fattura in inglese', 'it'): 'en',
                  ('una lettera in tedesco per un cliente', 'it'): 'de', ('il mio curriculum in inglese, con conoscenze in tedesco e francese', 'it'): 'en', ('a letter in French to my landlord', 'en'): 'fr'}
        self.assertEqual(self.run_script("console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(([s, l]) => aimed(s, l))));", list(speaks), True), list(speaks.values()))
        # A file that is changed gets the day of the week of a date, too
        self.assertIn('June 20, 2027 is a Sunday', self.run_script("console.log(JSON.stringify(noted(fresh(), '', [], 'pdf', false, null, false, true, 'metti la data: 20 giugno 2027 alle 16')));", None, True))
        # The tax and the money of where somebody lives, else of where people speak so, else a gap. Many use a computer in English who do not live there
        bills = self.run_script("""const [a, b] = ['paper', 'sheet'].map(kind => SAMPLES[kind].find(([k]) => k === 'invoice')[3]), look = s => [/^\\| (?:VAT|IVA|Tax)\\b.*/m.exec(s)[0], s.includes('€')];
          console.log(JSON.stringify([['en', 'de'], ['it-IT', 'de'], ['en-GB', 'en'], ['en-US', 'en'], ['da-DK', 'en'], ['it-IT', 'it'], ['it-CH', 'it'], ['en-US', 'it']].map(([where, lang]) => { navigator.language = where; return [...look(localized(lang === 'it' ? NATIVE.it.invoice : a, lang)), look(localized(b, lang, 'sheet'))[0]]; })));""", None, True)
        self.assertEqual(bills, [['| VAT 19% | | | [19% of this sum] € |', True, '| VAT | 19% | | | =ROUND(E10 * B11,2) |'], ['| VAT 22% | | | [22% of this sum] € |', True, '| VAT | 22% | | | =ROUND(E10 * B11,2) |'],
                                 ['| VAT 20% | | | £[20% of this sum] |', False, '| VAT | 20% | | | =ROUND(E10 * B11,2) |'], ['| Tax 0% | | | $[0% of this sum] |', False, '| Tax | 0% | | | =ROUND(E10 * B11,2) |'],
                                 ['| VAT [rate]% | | | [tax on this sum] € |', True, '| VAT | 0% | | | =ROUND(E10 * B11,2) |'], ['| IVA 22% | | | [22% di questa somma] € |', True, '| VAT | 22% | | | =ROUND(E10 * B11,2) |'],
                                 ['| IVA [aliquota]% | | | [IVA su questa somma] CHF |', False, '| VAT | 0% | | | =ROUND(E10 * B11,2) |'], ['| IVA 22% | | | [22% di questa somma] € |', True, '| VAT | 22% | | | =ROUND(E10 * B11,2) |']])
        rules = self.run_script("""console.log(JSON.stringify(['it-IT', 'en-US', 'it-CH'].map(where => { navigator.language = where; return ['invoice', 'receipt', 'resignation'].map(k => /Sistema di Interscambio|Marca da bollo|Ministero del Lavoro/.test(localized(NATIVE.it[k], 'it', 'paper'))); })));""", None, True)
        self.assertEqual(rules, [[True] * 3, [True] * 3, [False] * 3])
        # The day of the week of a date that is named: the last one and the next one, where the year stays open
        named = self.run_script("""Date = class extends Date { constructor(...a) { a.length ? super(...a) : super(2027, 0, 1, 15, 30); } };
          console.log(JSON.stringify(JSON.parse(require('fs').readFileSync(0)).map(s => weekdays(s).split(': a day')[0].trim())));""",
          ['festa del 20 giugno', 'il pacco ordinato il 3 dicembre', 'chiuso dal 3 al 5 agosto 2027', 'on June 20th, 2027', 'am 3. März', 'il 1° gennaio', 'a letter of 4 July 1776', 'il 31 febbraio', '3,5 marzo', 'marzo', '', 'il 15/03/2027 manca l\'acqua', '4/5/2027', 'am 13.5.2027', 'on 31/31/2027'], True)
        self.assertEqual(named, ['June 20, 2026 was a Saturday, June 20, 2027 is a Sunday', 'December 3, 2026 was a Thursday, December 3, 2027 is a Friday', 'August 3, 2027 is a Tuesday, August 5, 2027 is a Thursday', 'June 20, 2027 is a Sunday', 'March 3, 2026 was a Tuesday, March 3, 2027 is a Wednesday',
                                 'January 1, 2026 was a Thursday, January 1, 2027 is a Friday', '', '', '', '', '', 'March 15, 2027 is a Monday', 'May 4, 2027 is a Tuesday', 'May 13, 2027 is a Thursday', ''])
        self.assertLess(long, 3000)  # milliseconds, also on a busy computer
        self.assertEqual([len(samples[k]) > n for k, n in (('python', 20), ('tool', 15), ('paper', 25), ('sheet', 15), ('deck', 5))], [True] * 5)
        for kind, all in samples.items():
            self.assertEqual(len({name for name, _ in all}), len(all))
            for name, text in all:
                with self.subTest(f'{kind} {name}'):
                    self.assertNotRegex(text, r'https?://|/Users/|[\U0001F300-\U0001FAFF]')
                    if name == 'moving_game':  # it opens a window
                        compile(text, name, 'exec')
                    elif kind == 'python':
                        self.assertNotRegex(text, r'(?m)^\s*(?:import|from) (?!ast|calendar|collections|contextlib|csv|datetime|decimal|hashlib|json|math|operator|os|pathlib|random|re|secrets|shutil|sqlite3|statistics|string|sys|textwrap|time)')
                        with tempfile.TemporaryDirectory() as d:  # whatever somebody types, only the end of what is typed ends it
                            for typed in '1\n1\n2\n3\nx\n\n0\n', '2\nabc\n4\n5\n-1\n1e9\nq\n', '3\n\n1\n2\n2\n7\n':
                                r = subprocess.run([sys.executable, '-I', '-c', text], input=typed, cwd=d, capture_output=True, text=True, timeout=20, env={**os.environ, 'PYTHONIOENCODING': 'utf8'})
                                self.assertTrue(not r.returncode or r.stderr.rstrip().split('\n')[-1].startswith('EOFError'), (typed, r.stderr[-600:]))
                    elif kind == 'tool':
                        self.assertIn('tool.css', text)
                        self.assertNotRegex(text, r'innerHTML|document\.write|\beval\(|alert\(')
                        with tempfile.NamedTemporaryFile('w', suffix='.js', encoding='utf8') as f:
                            f.write(re.search(r'<script>(.*)</script>', text, re.S)[1])
                            f.flush()
                            r = subprocess.run(['node', '--check', f.name], capture_output=True, text=True)
                            self.assertEqual(r.returncode, 0, r.stderr[-600:])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_pages_without_the_internet(self):
        """Nothing in a shown page goes to the internet by itself: drawings and letters of this computer stand in for what it wants from there."""
        text = """<!DOCTYPE html><html><head><title>Bar</title><link rel="preconnect" href="https://fonts.gstatic.com"><link href="https://fonts.googleapis.com/css2?family=Playfair+Display:wght@400;700&family=Inter&display=swap" rel="stylesheet">
<style>@import url('https://fonts.googleapis.com/css2?family=Dancing+Script&display=swap'); :root { --a: #c98a6b; --b: #e7b3a1 } body { background: url("https://images.example.com/a b(1).jpg") } .x { background: url(#grad) }</style></head>
<body><img src="https://images.example.com/it's.jpg" alt="Bar" srcset="https://images.example.com/2x.jpg 2x"><img src='foto/uno.jpg'><img src="data:image/gif;base64,R0"><svg><image href="https://images.example.com/x.svg"/><use href="#i"/></svg>
<iframe src="https://maps.example.com/embed?q=Lucca" width="300"></iframe><a href="https://www.example.com">Link</a><script>const all = items.map(i => `<img src="${i.photo}">`); el.innerHTML = '<img src="' + url + '">';</script></body></html>"""
        out, fonts, wanted, again = self.run_script("""
          {
          const text = JSON.parse(require('fs').readFileSync(0)), colours = tinge(text), one = dressed(text, colours);
          console.log(JSON.stringify([one, colours, hosts(text), dressed(one, colours) === one]));
          }""", text)
        self.assertEqual(sorted(wanted), ['fonts.googleapis.com', 'images.example.com', 'maps.example.com'])
        self.assertEqual(fonts, ['#c98a6b', '#e7b3a1'])
        self.assertEqual(set(re.findall(r'(?:src|srcset|href)="?(https?://[^">]+)', out)), {'https://fonts.gstatic.com', 'https://www.example.com'})  # the first only gets ready for the letters, and the policy of the frame forbids it
        self.assertNotIn('@import', out)
        for name in 'Playfair Display', 'Inter', 'Dancing Script':
            self.assertIn(f'font-family:"{name}"', out)
        for kept in 'src="data:image/gif;base64,R0"', 'url(#grad)', '<use href="#i"/>', '`<img src="${i.photo}">`', """'<img src="' + url + '">'""", '<a href="https://www.example.com">':
            self.assertIn(kept, out)
        self.assertEqual(out.count('data:image/svg+xml,'), 5)
        self.assertTrue(again)

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_the_kit(self):
        """A page that was written with the kit is a complete file: with its style, and with a drawing for every picture that has no address."""
        text = """<!DOCTYPE html>
<html lang="it" data-theme="cream"><head><title>Bar</title><link rel="stylesheet" href="kit.css"></head><body><section class="hero"><img alt="tazza di caffè"></section>
<img src="croissant.jpg" alt='una "vera" torta' class="wide"><img src="https://images.example.com/a.jpg" alt="mare > monti"><img alt="xyz" src="data:image/gif;base64,R0"><img alt=""></body></html>"""
        whole, closed, plain, motifs, parts, names = self.run_script("""
          {
          const text = JSON.parse(require('fs').readFileSync(0)), at = text.indexOf('<img src="croissant');
          console.log(JSON.stringify([furnished(text), furnished(text, {closed: true}), furnished('<img alt="a">'), ['tazza di caffè', 'foto di una torta al limone', 'A photo of a dog on the beach', 'la nostra famiglia nel laboratorio', 'qwerty', 'cane al mare'].map(s => MOTIFS.findIndex(([d]) => d === motif(s))),
            furnished(text.slice(0, at), {kitted: true, closed: true}) + furnished(text.slice(at), {kitted: true, closed: true, at: 1}),
            ['<header>\\n <a href="#">Farina &amp; <b>Miele</b></a><nav></nav></header><h1>Pane</h1>', '<header><nav></nav></header><h1>Pane\\n caldo</h1>', '<title>Bar</title><h1>Pane</h1>', '<p>Pane</p>'].map(entitling)]));
          }""", text)
        self.assertEqual(names, ['Farina &amp; Miele', 'Pane caldo', '', ''])
        self.assertNotIn('kit.css', whole)
        self.assertEqual([whole.count(w) for w in ('<meta charset="utf-8">', 'name="viewport"', '<title>')], [1, 1, 1])
        self.assertIn('data-theme=cream', whole)
        self.assertEqual([t.count('<span class="art') for t in (whole, closed)], [3, 4])
        self.assertIn('<span class="art wide" role="img" aria-label="una &quot;vera&quot; torta">', whole)
        self.assertIn('<img src="https://images.example.com/a.jpg" alt="mare > monti">', whole)
        self.assertNotIn('images.example.com', closed)
        self.assertIn('<img alt="xyz" src="data:image/gif;base64,R0">', closed)
        self.assertEqual(plain, '<img alt="a">')  # another page keeps what it has
        self.assertEqual(closed, parts)
        coffee, cake, dog, family, nothing, dog_again = motifs
        self.assertEqual((nothing, dog == dog_again, len({coffee, cake, dog, family})), (-1, True, 4))

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_personal(self):
        """The profile: what every conversation begins with. Nothing if somebody has written nothing, or wants to be nobody for a while."""
        own = dict(personal=True, name='', job='', about='', traits=[], system='')
        cases = [own, {**own, 'system': ' Rispondi in italiano.\n'}, {**own, 'name': ' Marta ', 'about': 'Vivo a Bologna'}, {**own, 'traits': ['simple', 'unknown', 'prose']},
                 {**own, 'job': 'Cuoca', 'traits': ['short'], 'system': 'Niente aglio.'}, {**own, 'personal': False, 'name': 'Marta', 'system': 'Niente aglio.'}, {**own, 'name': '  ', 'system': ' \n'}]
        told = self.run_script("""
          {
          const all = JSON.parse(require('fs').readFileSync(0));
          console.log(JSON.stringify(all.map(x => (Object.assign(settings, x), personal()))));
          }""", cases, True)
        nothing, only, name, traits, every, off, blank = told
        self.assertEqual((nothing, only.strip(), off, blank), ('', 'Rispondi in italiano.', '', ''))
        self.assertIn('\n- Name: Marta\n- What else to know: Vivo a Bologna', name)
        self.assertNotIn('What they do', name)
        self.assertEqual((traits.count('\n- '), traits.startswith('How the user wants your answers:')), (2, True))
        self.assertLess(every.index('Cuoca'), every.index('How the user wants'))
        self.assertTrue(every.endswith('\n\nNiente aglio.'))

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_code(self):
        """ZeroDRAM Code: its chats say so to the model, and to the engine, which keeps the experts of code in memory."""
        out = self.run_script("""
          (async () => {
          const posted = [];
          globalThis.fetch = async (path, o) => (posted.push([path, JSON.parse(o.body)]), new Response('{}'));
          engine = {settings: {context: 4096}, model: {file: 'a'}};
          const code = fresh(false, true), chat = fresh(), system = x => history(x, x.at).filter(m => m.role === 'system').map(m => m.content).join();
          for (const x of [code, chat]) put(x, x.at, 'user', {text: 'Ciao'});
          lean(code), lean(code), lean(chat), lean(chat), engine.model.file = 'b', lean(chat);
          await new Promise(done => setTimeout(done, 20));
          console.log(JSON.stringify({kinds: [code.code, 'code' in chat], modes: [whose(code).mode, whose(chat).mode], systems: [system(code), system(chat)], posted}));
          })();""", None, True)
        self.assertEqual((out['kinds'], out['modes']), ([True, False], ['code', 'chat']))
        self.assertIn('ZeroDRAM Code', out['systems'][0])
        self.assertNotIn('ZeroDRAM Code', out['systems'][1])
        self.assertEqual(out['posted'], [['/engine/mode', dict(mode=m)] for m in ('code', 'chat', 'chat')])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_a_page_that_grows(self):
        """A page is shown while it is written: its frame gets every part of it once, cut where a line ends, and in the end all of it."""
        head = '<!DOCTYPE html>\n<html lang="it">\n<head>\n<title>Bar &amp; Co</title>\n<style>\n:root { --a: #c98a6b; --b: #e7b3a1; }\nh1 {\n  color: var(--a);\n}\n</style>\n</head>\n'
        body = '<body>\n' + '\n'.join(f'<section id="s{i}">\n  <h2>Titolo {i}</h2>\n  <img\n    src="https://images.example.com/{i}.jpg"\n    alt="Foto {i}">\n</section>' for i in range(40)) + '\n<script>\nconst a = 1;\n</script>\n</body>\n</html>'
        script = """
          Object.assign(Node.prototype, {
            append(...x) { for (const e of x) (e instanceof Node && (e.box = this), this.children.push(e)); }, remove() { this.box.children.splice(this.box.children.indexOf(this), 1); },
            replaceWith(e) { this.box.children[this.box.children.indexOf(this)] = e; e.box = this.box; }, replaceChildren(...x) { this.children = []; this.append(...x); }, clientWidth: 740, clientHeight: 470});
          Object.defineProperty(Node.prototype, 'lastChild', {get() { return this.children.at(-1); }});
          for (const k of ['style', 'dataset']) Object.defineProperty(Node.prototype, k, {get() { return this['its ' + k] ||= {}; }});
          Object.defineProperty(Node.prototype, 'textContent', {get() { return this.children.map(x => x.textContent ?? String(x)).join(''); }, set(x) { this.children = [x]; }});
          {
          const {text, step} = JSON.parse(require('fs').readFileSync(0)), sent = [], states = [], box = new Node('div');
          let clock = 0, element = null;
          performance.now = () => clock;
          globalThis.settings = {screen: 'desk'};
          globalThis.ResizeObserver = globalThis.IntersectionObserver = class { observe() {} disconnect() {} };
          globalThis.DOMParser = class { parseFromString(s) { return {body: {textContent: s.replace('&amp;', '&')}}; } };
          const frames = b => (b.tag === 'iframe' ? [b] : []).concat((b.children || []).flatMap(c => c instanceof Node ? frames(c) : []));
          for (let k = 0; k < text.length; k += step) {
            clock += 400;
            render(box, 'Ecco.\\n\\n```html\\n' + text.slice(0, k), true);
            for (const f of frames(box)) if (!f.contentWindow) {
              f.contentWindow = {postMessage: m => sent.push(m)};
              f.onload();
              f.onload();
            }
            if (box.children[1]?.site) element ||= box.children[1];
            states.push(!element || element === box.children[1], sent.length);
          }
          render(box, 'Ecco.\\n\\n```html\\n' + text + '\\n```\\n\\nFine.');
          console.log(JSON.stringify({sent, same: states.filter((_, i) => i % 2 === 0).every(Boolean), stays: element === box.children[1], frames: frames(box).length, parts: states.filter((_, i) => i % 2), whole: dressed(text, tinge(text)), title: show(box).includes('Bar & Co')}));
          }"""
        out = self.run_script(script, dict(text=head + body, step=97))
        self.assertEqual((out['same'], out['stays'], out['frames'], out['title']), (True, True, 1, True))
        self.assertEqual(''.join(m['text'] for m in out['sent']), out['whole'])
        self.assertEqual([m['first'] for m in out['sent']], [True] + [False] * (len(out['sent']) - 1))
        self.assertEqual([m['last'] for m in out['sent']], [False] * (len(out['sent']) - 1) + [True])
        self.assertGreater(len(out['sent']), 20)
        for m in out['sent'][:-1]:
            self.assertRegex(m['text'], r'[>};]\n$')
        self.assertNotIn('images.example.com', out['whole'])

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
                 '=(1+2)*3-4/2&"x"': '7x', "=SUM('Altro foglio'!A1:A3)*2": 13, '=10%*50': 5, '=IFERROR(1/0,"no")': 'no', '=IF(AND(B2=2,C2>1),"yes","no")': 'yes', '=COUNTA(A1:A9)': 5, '=SUM(B2:B4,10,B2)': 18, '=1/0': None, '=IFERROR(NOTHING(1)/0,"no")': 'no', '=IFERROR(LOOKUP((1,2)),7)': 7, '=ROUND(1/0,2)': None, '=ROUND(1.005,2)': 1.01, '=ARROTONDA.PER.ECC(2,31;1)': 2.4, '=PMT(3%/12,24,-6000)': 257.8872718773,
                 '=SE(E(B2>1;B3>1);C2;C3)': 1.5, '=VLOOKUP("latte",A2:C4,3,FALSE)': 1.2, '=CERCA.VERT("Uova";A2:C4;3;FALSO)': 2.8, '=SUMPRODUCT(B2:B4,C2:C4)': 9.4, '=MOD(-1,3)': 2, '=MEDIAN(B2:B4)': 2, '=YEAR(DATE(2027,3,1)+400)': 2028,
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
        rows = [['Thing', 'Number', 'Price', 'VAT', 'Day'], ['Bread', '3', '1.50 €', '22%', '2027-03-01'], ['Milk', '2', '1.20 €', '3.125%', '2027-04-15'], ['=B2*C2*2', '=B2*C2*D2', '=SUM(C2:C3)', '=SUM(D2:D3)', '=E3-E2'], ['=C2/C3', '=E2+30', '=AVERAGE(B2:B3)', '=COUNT(C2:C3)', '=B2*-0']]
        looks, csv = self.run_script('''
          const all = [['', JSON.parse(require('fs').readFileSync(0))]], value = reckon(cleared(all));
          const at = [3, 4].flatMap(i => [0, 1, 2, 3, 4].map(k => [i, k]));
          console.log(JSON.stringify([at.map(([i, k]) => shownas(value(0, i, k), value.look(0, i, k))), calculated(all).slice(3).flat()]));''', rows, True)
        self.assertEqual(looks, ['9.00 €', '0.99 €', '2.70 €', '25.125%', '45', '1', '2027-03-31', '2.50', '2', '0'])
        self.assertEqual(csv, [9, .99, 2.7, '25.125%', 45, 1.25, '2027-03-31', 2.5, 2, 0])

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
    def test_programs_for_the_user(self):
        """A program that tries what the model has written for the user gets the code blocks of the answer in its language, and none that ran."""
        got = self.run_script(r'''
const parts = [{text: 'Ecco:\n\n```python\ndef add(a, b):\n    return a + b\n```\n\nE in JavaScript:\n\n```js\nconst add = (a, b) => a + b;\n```\n\n```run python\nprint(add(2, 3))\n```'},
  {text: 'Corretto:\n\n~~~py\ndef add(a, b):\n    return b + a\n~~~\n\n```text\nnot a program\n```'}];
console.log(JSON.stringify([theirs(parts, true), theirs(parts, false), theirs([{text: 'nothing'}], true),
  ['progetto.zip', 'dati.tar.gz', 'run.sh', 'setup.exe', 'Tool.app', 'calc.py', 'a.command'].map(filename), ["x = input('> ')", '# input()', 'print(1)'].map(s => ASKING.test(s)),
  ['Crea un piccolo progetto Python con main.py, utils.py e README.md e dammelo come file zip', 'Comprimi questi file in un archivio', 'Make a zip with these three files', "Cos'è un file zip?", 'Come faccio a comprimere un file?', 'Riassumi il documento', 'Il CAP è nel file'].map(zipped), ['Scrivi un piccolo sito con index.html, style.css e script.js e dammelo in uno zip', 'Fammi un sito per la mia pizzeria'].map(builds),
  ["Ecco:\n\n```run python\nreadme = \x27\x27\x27# Progetto\n\n```bash\npython main.py\n```\n\x27\x27\x27\nprint(len(readme))  # \x27\x27\x27\n```\n\nFatto.", '```run python\nprint(1)\n```', "```run\nconsole.log('a')\n```\nx", "```run python\nx = \x27\x27\x27\n```", 'no program'].map(s => [runblock(s)?.[1] ?? null, runblock(s)?.index ?? null, unrun(s)])]));
''', None, True)
        self.assertEqual(got[:3], [['def add(a, b):\n    return a + b\n', 'def add(a, b):\n    return b + a\n'], ['const add = (a, b) => a + b;\n'], []])
        self.assertEqual(got[3], ['progetto.zip', 'dati.tar.gz', 'run.sh.txt', 'setup.exe.txt', 'Tool.app.txt', 'calc.py', 'a.command.txt'])  # archives keep their names, programs do not
        self.assertEqual(got[4], [True, False, False])  # a program that waits for somebody to type
        self.assertEqual(got[5], [True, True, True, False, False, False, False])  # who wants a zip gets it from a program
        self.assertEqual(got[6], [False, True])  # a site in a zip is packed by a program
        self.assertEqual(got[7], [["readme = '''# Progetto\n\n```bash\npython main.py\n```\n'''\nprint(len(readme))  # '''\n", 7, 'Ecco:\n\n\nFatto.'],  # a README in it
                                  ['print(1)\n', 0, ''], ["console.log('a')\n", 0, 'x'], [None, None, "```run python\nx = '''\n```"], [None, None, 'no program']])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_python(self):
        """Programs in Python: which code blocks can run, which programs are in Python, and how the two modules of Pyodide become scripts."""
        got = self.run_script(r'''
const sourced = 'async function make(a) { return import.meta.url; }\nexport default make;\n//# sourceMappingURL=pyodide.asm.mjs.map\n';
const loaded = 'function o(a) { return a; }var dt = async () => 1, U = "314.0.8";export{dt as loadPyodide,U as version};';
const asmed = scripted(sourced, /\bexport\s+default\s+([\w$]+);?/g, 'self._createPyodideModule = $1;'), loadered = scripted(loaded, /\bexport\s*\{\s*([\w$]+)\s+as\s+loadPyodide\b[^}]*\};?/g, 'self.loadPyodide = $1;');
let wrongly = false;
try { scripted('var x = 1;', /\bexport\s+default\s+([\w$]+);?/g, ''); } catch { wrongly = true; }
globalThis.self = globalThis;
(0, eval)(asmed);
(0, eval)(loadered);
console.log(JSON.stringify({asm: asmed, load: loadered, wrong: wrongly, made: typeof self._createPyodideModule, loads: typeof self.loadPyodide, kept: typeof make,
  runs: [['print(sum([1, 2]))', 'python'], ['import numpy as np', 'py'], ['x = input()', 'python3'], ['print(1)', 'js'], ['console.log(1)', 'js'], ['print(1)', 'ruby']].map(([t, l]) => !!runs(t, l)),
  programs: ['```run python', '```run', '~~~ run py', '```run python3 ', '```runner', '```python'].map(s => PYTHON.test(s))}));
''', None, True)
        self.assertNotIn('export', got['asm'] + got['load'])
        self.assertNotIn('import.meta', got['asm'])
        self.assertNotIn('sourceMappingURL', got['asm'])
        self.assertEqual((got['wrong'], got['made'], got['loads'], got['kept']), (True, 'function', 'function', 'undefined'))  # strict: nothing else leaks out
        self.assertEqual(got['runs'], [True, False, True, True, True, False])  # a program that asks gets its answers below it
        self.assertEqual(got['programs'], [True, False, True, True, False, False])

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
            self.assertTrue('Pay it on Monday.' in after['text'] and untold(after['text']).endswith('What is the total?'), after)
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
        self.assertTrue(message.startswith('<earlier>') and untold(message).endswith('leave from?'))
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
        """The model reads what it has to do, then the finished words, some at a time. After a pause it reads all of them and what comes before an answer. Nothing twice."""
        words = ['What does a lighthouse keeper do in the long nights of a winter in which the sea is frozen and no ship comes by', ' and nobody brings the newspaper?']
        out = self.run_script(WRITTEN, words, 'writing')
        lead = out['asked'][0][0][0]  # with nothing written yet
        self.assertTrue(lead.endswith('The user writes:\n\n'), lead)
        texts, asked = [m[-1][len(lead):] for m, *_ in out['asked']], out['asked']
        self.assertTrue(all(m[-1].startswith(lead) for m, *_ in asked))
        self.assertTrue(all(len(m) == 1 and most == 0 for m, most, *_ in asked), asked)
        self.assertEqual([store for *_, store in asked], ['always'] + [False] * (len(asked) - 1))  # what many questions begin with stays, their words do not
        self.assertEqual(texts[0], '')
        typed = texts[:out['typed']]
        self.assertGreater(len(typed), 2)
        self.assertGreater(min(len(b) - len(a) for a, b in zip(typed, typed[1:])), 40)  # a pass for some words takes little more energy than one for a single word
        for text, (_, _, open, _) in zip(texts, asked):
            if open and text:  # its last word is complete
                self.assertRegex(' '.join(words).replace('  ', ' ') + ' ', '^' + re.escape(text) + r'\s')
        self.assertEqual(asked[out['still'] - 1][0::2], [[lead + words[0]], False])
        self.assertEqual(asked[-1][0::2], [[lead + ''.join(words)], False])
        self.assertEqual([open for *_, open, _ in asked].count(False), 2, asked)
        self.assertEqual(len({(t, a[2]) for t, a in zip(texts, asked)}), len(asked))
        self.assertEqual((out['fits'], out['needed']), ([True, True, False], [True, False, True, False]))
        # In a chat that goes on: the answer, and what most questions are told, so that "why?" has its answer at once. After a letter a change is told something else.
        self.assertEqual(out['early'], ['', out['general']])
        self.assertNotEqual(out['lead'], out['general'])
        self.assertTrue(out['later'] and all(m.startswith(out['lead']) for m in out['later']), out['later'])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_what_is_told_while_it_is_written(self):
        """As soon as the words say what somebody wants, the model reads what belongs to that, and then the words. What it has read for something else is stopped."""
        out = self.run_script(WRITTEN, ['crea un gioco del serpente', ' con tre livelli'], 'writing')
        leads = [m[-1].split('The user writes:\n\n')[0] for m, *_ in out['asked']]
        self.assertGreater(len(set(leads)), 1)
        self.assertIn('game', leads[-1])
        self.assertNotIn('snake', leads[0])
        self.assertTrue(all(m[-1].endswith('The user writes:\n\n' + 'crea un gioco del serpente con tre livelli') for m, _, open, _ in out['asked'][-1:]), out['asked'][-1])

    @unittest.skipUnless(shutil.which('node'), 'node is missing')
    def test_what_many_questions_begin_with(self):
        """It is read by itself once, so the engine can keep it. Nothing of a chat is in it, and what somebody has written stays on a computer that is only theirs."""
        game = 'crea il gioco snake'
        out = self.run_script(PINNED, [[1, game], [2, game], [2, 'crea il gioco tetris'], [3, 'crea il gioco pong', dict(temporary=True)], [4, game, dict(system='Call me Al.')],
                                       [5, game, dict(system='Call me Al.', alone=True)], [6, game, dict(system='Call me Al.', alone=True)], [7, 'crea una fattura in excel']], 'writing')
        self.assertEqual([len(o['asked']) for o in out], [2, 0, 0, 0, 0, 2, 0, 2])
        self.assertTrue(all(o['begins'] for o in out))
        for o in out:
            if o['asked']:
                reads, hurried = o['asked']  # somebody waits
                self.assertEqual((reads['most'], reads['open'], reads['store'], hurried, o['done']), (0, True, 'always', 'r1', 5))
                self.assertEqual(reads['texts'][-1][1].endswith('The user writes:\n\n'), o is not out[7])  # an invoice is told the day, and that is not kept
                self.assertNotRegex(reads['texts'][-1][1], 'crea |Today is')
        self.assertEqual([[role for role, _ in out[i]['asked'][0]['texts']] for i in (0, 5)], [['user'], ['system', 'user']])
        self.assertIn('Call me Al.', out[5]['asked'][0]['texts'][0][1])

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
        texts = ['\n\n'.join(rng.choice(parts)() for _ in range(14)) for _ in range(12)] + ['```html\n<p>a</p>', 'a\n\n```js\nconst a = `b', '| a | b |\n|---|---|\n| 1 |', '- a\n\n\n\n- b']
        marks = ['<div class="card">', '</div>', '<p>Ciao</p>', '<br>', '<div align="center">', '<b>Title</b>', '<div id="root"></div>', '<ul>', '<li>one</li>', '</ul>', '<script>', 'let a = 1;', '</script>', '<center>Menu</center>', 'Just **words**.', '', '', '- a point', '<header> contains **the title**']
        texts += ['\n'.join(rng.choice(marks) for _ in range(rng.randrange(3, 16))) for _ in range(150)]  # HTML without a fence, and what stands around it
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
