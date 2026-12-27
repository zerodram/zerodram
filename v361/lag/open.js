const wait = ms => new Promise(f => setTimeout(f, ms)), t0 = performance.now(), out = [], now = () => +((performance.now() - t0) / 1000).toFixed(2);
let worst = 0, last = performance.now(), slow = 0; const beat = setInterval(() => { const g = performance.now() - last; last = performance.now(); if (g > 60) slow += g; worst = Math.max(worst, g); }, 10);
picker.click(); let had = false, first = false, mark = 0;
for (let i = 0; i < 9000; i++) { await wait(10); const f = files[0]; if (!f) continue; if (!had) had = out.push(['chosen', now()]); if (f.page && !first) first = out.push(['first page', now()]);
  if (f.page >= mark + 50) out.push([f.page, now()]), mark += 50; if (f.ready) { out.push(['ready', now(), f.pages, f.text.length, f.error || '']); break; } }
clearInterval(beat); return JSON.stringify({out, worst: Math.round(worst), slow: Math.round(slow)});
