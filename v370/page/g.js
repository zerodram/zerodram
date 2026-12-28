await use('qwen4-35b.zdram'); const x = talk; await opened;
const db = await new Promise(f => { const r = indexedDB.open('zerodram-pictures', 1); r.onsuccess = () => f(r.result); }); const keys = () => new Promise(f => { const r = db.transaction('pictures').objectStore('pictures').getAllKeys(); r.onsuccess = () => f(r.result.length); });
const saved = () => new Promise(f => { const r = store.transaction('talks').objectStore('talks').getAll(); r.onsuccess = () => f(r.result); });
real(kept.slice(0, 1)); say('Che forme vedi? Rispondi in una riga.'); send(); await until(() => live.size > 0, 30); await over(); note('answer', last().text, last().use?.first_ms); await pause(500);
note('kept', await keys(), (await saved()).length);
// as after a new start: the chat from the store, no picture in this window, a model that knows nothing
await use('compact-135m-fast.zdram'); photos.clear(); bundles = new WeakMap(); const y = (await saved())[0]; talks.set(y.id, y); select(y); files = []; await use('qwen4-35b.zdram'); calls.length = 0; await pause(300);
say('Quante sono in tutto?'); await pause(2500); send(); await until(() => live.size > 0, 5); await over(); note('after a new start', last().text, last().problem, last().use?.first_ms, calls.join(', ')); await pause(300); 
note('shown', document.querySelectorAll('.file.photo img').length, document.querySelector('.file.photo img')?.naturalWidth);
// the first question in other words
calls.length = 0; const n = path(talk)[0]; edit(talk, n, shown.get(n).box); const field = document.querySelector('.editing textarea'); field.value = 'Di che colore è il cerchio? Una parola.'; field.onkeydown(new KeyboardEvent('keydown', {key: 'Enter'})); await until(() => live.size > 0, 5); await over(); note('edited', last().text, last().problem, last().use?.first_ms, JSON.stringify(last().use?.prompt_tokens_details), calls.join(', '), path(talk)[0].files.length);
// a temporary chat keeps nothing
select(fresh(true)); real(kept.slice(1, 2)); say('Che cosa mostra? Una riga.'); send(); await until(() => live.size > 0, 30); await over(); note('temporary', last().text, last().problem); await pause(500); note('kept', await keys(), (await saved()).length);
// both gone
list(); const bins = [...document.querySelectorAll('#talks .talk')]; note('chats', bins.length); [...bins[0].querySelectorAll('button')].at(-1).click(); await pause(700); note('removed', await keys(), (await saved()).length, $('box').open && $('box').innerText.slice(0, 100));
