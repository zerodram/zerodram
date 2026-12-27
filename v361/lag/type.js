const wait = ms => new Promise(f => setTimeout(f, ms)), T = performance.now(), all = () => +((performance.now() - T) / 1000).toFixed(2), over = () => all() > 100, res = {};
let kept; picker.onchange = () => { kept = [...picker.files]; }; picker.click(); while (!kept && !over()) await wait(20);
if (!engine?.model?.file?.includes('qwen4')) await change({model: 'qwen4-35b.zdram'}); while (!engine?.model && !over()) await wait(200);
const cost = {}; for (const f of ['paint', 'draw', 'panel', 'poll', 'keep', 'buttons', 'foresee', 'chosen', 'meter', 'store', 'save', 'size', 'draft', 'chart', 'heatmap', 'render', 'list', 'chats', 'mark', 'shares', 'layout', 'awake'])
  if (typeof window[f] === 'function') { const old = window[f]; cost[f] = {n: 0, ms: 0, worst: 0}; window[f] = function (...a) { const t = performance.now(); try { return old.apply(this, a); } finally { const d = performance.now() - t, c = cost[f]; c.n++; c.ms += d; c.worst = Math.max(c.worst, d); } }; }
const snap = name => { res[name] = Object.fromEntries(Object.entries(cost).filter(([, c]) => c.ms > 3).map(([k, c]) => [k, `${c.n}× ${c.ms.toFixed(0)} ms, worst ${c.worst.toFixed(0)}`])); for (const c of Object.values(cost)) c.n = c.ms = c.worst = 0; };
const type = async (text, name) => { const x = $('text'), t = []; for (const c of text) { const a = performance.now(); x.value += c; x.dispatchEvent(new InputEvent('input', {bubbles: true, data: c})); document.body.offsetHeight; t.push(performance.now() - a); await wait(1); } t.sort((a, b) => a - b); res[name + ' key'] = `median ${t[t.length >> 1].toFixed(1)} ms, worst ${t.at(-1).toFixed(1)} ms`; snap(name); };
const Q = 'Che cosa sono gli alcani? ';
await type(Q, 'empty'); $('text').value = '';
take(kept); while (!files[0]?.ready && !over()) await wait(50); snap('reading the file'); res.letters = files[0].text.length;
await type(Q, 'with file'); early?.stop.abort();
const a = performance.now(); $('ask').requestSubmit(); document.body.offsetHeight; res.send = (performance.now() - a).toFixed(0) + ' ms'; snap('send');
while (!over() && live.size && all() < 60) await wait(500); snap('answering'); res.after = all(); for (const m of live.values()) m.stop.abort(); await wait(1500); snap('stopped');
await type(Q, 'file in chat'); await wait(2500); snap('rest'); return JSON.stringify(res, null, 1);
