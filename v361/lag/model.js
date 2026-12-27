const wait = ms => new Promise(f => setTimeout(f, ms)), out = [], T = performance.now(), all = () => +((performance.now() - T) / 1000).toFixed(2), over = () => all() > 95;
let kept; picker.onchange = () => { kept = [...picker.files]; }; picker.click(); while (!kept && !over()) await wait(20);
if (!engine?.model?.file?.includes('qwen4')) await change({model: 'qwen4-35b.zdram'}); while (!engine?.model && !over()) await wait(200); out.push(['open', all(), engine?.model?.file]);
await wait(6000); out.push(['click', all()]);
const t0 = performance.now(), now = () => +((performance.now() - t0) / 1000).toFixed(2); take(kept); let first = false, mark = 0;
while (!over()) { await wait(20); const f = files[0]; if (!f) continue; if (f.page && !first) first = out.push(['first page', now()]);
  if (f.page >= mark + 25) out.push([f.page, now()]), mark += 25; if (f.ready) { out.push(['ready', now(), f.pages, f.text.length, f.error || '', 'late ' + late(talk, talk.at, files)]); break; } }
for (let i = 0; i < 5; i++) { await wait(3000); const p = early?.progress; out.push(['ahead', now(), p?.done, p?.total]); }
return JSON.stringify({out, memory: engine.memory});
