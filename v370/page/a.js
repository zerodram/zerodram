await use('qwen4-35b.zdram'); note('open', engine.settings.eyes);
real(kept.slice(0, 1)); say('Che forme vedi? Rispondi in una riga.'); send(); note('sent at once', files.length, send.soon, $('go').disabled);
await until(() => live.size > 0, 30); note('goes', path(talk)[0].files[0].sight); await over(); note('answer', last().text, last().problem, last().use?.first_ms);
const old = path(talk)[0].files[0].sight.name; 
// another model and back: it does not remember the picture
await use('compact-135m-fast.zdram'); note('blind', engine.settings.eyes, said(path(talk)[0]).slice(0, 200).replace(/\n/g, '|'));
await use('qwen4-35b.zdram'); note('back', engine.settings.eyes, said(path(talk)[0]).slice(0, 80).replace(/\n/g, '|').replace(/\0/g, '#')); calls.length = 0;
say('E di che colore è il quadrato?'); await pause(2500); note('ahead', calls.join(', '), early?.read); $('ask').requestSubmit(); await until(() => live.size > 0, 5); await over(); note('answer', last().text, last().problem, last().use?.first_ms, calls.join(', '));
note('same name', old === path(talk)[0].files[0].sight.name);
