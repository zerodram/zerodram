const pause = ms => wait(ms);
const until = async (f, s) => { for (const end = performance.now() + 1000 * s; performance.now() < end; await pause(50)) if (f()) return true; return false; };
Object.assign(settings, {web: false, think: false, code: false, side: false, panel: true}); keep(); buttons();
layout({side: false, engine: true});
if (!await until(() => engine?.model, 60)) return 'no engine';
await pause(2500);
const ASK = QUESTION, slow = [];
for (let i = 0; i < 20; i++) { const a = performance.now(); await pause(16); slow.push(performance.now() - a); }
film('go');
await pause(900);
$('text').focus();
for (const x of ASK.match(/.{1,3}/gs)) { $('text').value += x; $('text').oninput(); await pause(45); }
await pause(500);
const begin = performance.now();
$('ask').requestSubmit();
let first = 0, n = null;
await until(() => { n = [...live.keys()][0] || n; if (n?.text && !first) first = performance.now() - begin; return n && !live.size; }, 90);
const all = performance.now() - begin;
await pause(REST);
film('stop');
return JSON.stringify({timer: Math.max(...slow).toFixed(0), first: (first / 1000).toFixed(2), all: (all / 1000).toFixed(1), words: n?.use?.completion_tokens, rate: n?.use && (1000 * (n.use.completion_tokens - 1) / (n.use.total_ms - n.use.first_ms)).toFixed(1), memory: engine.memory, text: n?.text});
