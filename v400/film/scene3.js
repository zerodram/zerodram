const pause = ms => wait(ms);
const until = async (f, s) => { for (const end = performance.now() + 1000 * s; performance.now() < end; await pause(50)) if (f()) return true; return false; };
Object.assign(settings, {web: false, think: false, code: true, side: false, panel: true}); keep(); buttons();
layout({side: false, engine: true});
if (!await until(() => engine?.model, 60)) return 'no engine';
const ASK = QUESTION, bytes = Uint8Array.from(atob('BYTES'), x => x.charCodeAt(0));
await pause(2500);
film('go');
await pause(1200);
take([new File([bytes], 'NAME')]);
await until(() => files.length && files.every(f => f.ready), 60);
await pause(700);
$('text').focus();
for (const x of ASK.match(/.{1,3}/gs)) { $('text').value += x; $('text').oninput(); await pause(45); }
await pause(500);
const begin = performance.now();
$('ask').requestSubmit();
let first = 0, quiet = 0, n = null;
await until(() => { const m = [...live.keys()][0]; if (m) n = m, quiet = 0; else if (!quiet) quiet = performance.now(); if (n?.text && !first) first = performance.now() - begin; return n && !live.size && performance.now() - quiet > 1500; }, 100);
const all = performance.now() - begin - 1500;
await pause(900);
const glide = async (to, ms) => { // somebody looks at the result
  const from = log.scrollTop;
  for (let t = 0; t <= 1; t += 33 / ms) (log.scrollTop = from + (to - from) * t * t * (3 - 2 * t), await pause(33));
  log.scrollTop = to;
};
const grid = [...document.querySelectorAll('.grid')].at(-1), bottom = log.scrollHeight - log.clientHeight;
if (grid) {
  await glide(Math.min(bottom, log.scrollTop + grid.getBoundingClientRect().top - log.getBoundingClientRect().top - 96), 700);
  await pause(1700);
  await glide(bottom, 900);
}
await pause(REST);
film('stop');
const said = path(talk, talk.at).filter(x => x.role !== 'user').map(x => ({text: x.text, ran: x.ran && {ms: x.ran.ms, error: x.ran.error, output: x.ran.output?.slice(0, 1500), files: x.ran.files?.map(f => f.name), charts: x.ran.charts?.length}, rate: x.use && (1000 * (x.use.completion_tokens - 1) / (x.use.total_ms - x.use.first_ms)).toFixed(1), words: x.use?.completion_tokens}));
return JSON.stringify({first: (first / 1000).toFixed(2), all: (all / 1000).toFixed(1), memory: engine.memory.process, said});
