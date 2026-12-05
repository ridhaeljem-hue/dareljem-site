/* Lit les données du site dans assets/js/app.js (textes FR/EN, expériences, avis, FAQ…)
   et les affiche en JSON. Utilisé par scripts/seo.py pendant la publication :
   app.js reste la seule source à modifier. */
const fs = require('fs');
const path = require('path');
const vm = require('vm');

const src = fs.readFileSync(path.join(__dirname, '..', 'assets', 'js', 'app.js'), 'utf8');
const start = src.indexOf('const T = {');
const end = src.indexOf('let POSTS');
if (start < 0 || end < 0) throw new Error('Repères introuvables dans app.js (const T / let POSTS)');
const code = src.slice(start, end) + '\n;({ T, EXP, QUOTES, BONUS, FAQ, PRO, CATS })';
process.stdout.write(JSON.stringify(vm.runInNewContext(code, {})));
