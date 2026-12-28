await use('qwen4-35b.zdram'); await pause(600); real(kept); say('Che cosa vedi?'); await until(() => files.every(f => f.ready), 60); await pause(300); note('hint', $('hint').innerText, eyes(), files.map(told).join()); 
view = 'models'; draw(); await pause(600); note('card', document.querySelector('[data-id="qwen4-35b"]')?.innerText.replace(/\n/g, ' | ')); view = 'talk'; draw();
