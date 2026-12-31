// Adds to a release folder what the page needs for Matter: the names and icons of its entities (page/matter.json), and the services of locks
// and slats. Usage: node tools/matter-texts.mjs RELEASE. tools/release.mjs runs it; run it by hand on a release made before. Twice is fine.
import fs from 'node:fs';
const R = process.argv[2], own = JSON.parse(fs.readFileSync(new URL('../page/matter.json', import.meta.url)));
const add = (f, x) => { const all = JSON.parse(fs.readFileSync(R + '/' + f)); for (const [k, v] of Object.entries(x)) all[k] = f === 'services.json' ? { ...all[k], ...v } : v; fs.writeFileSync(R + '/' + f, JSON.stringify(all)); };
for (const l of ['fr', 'en']) add(`translations/${l}/entity.json`, own[l]);
add('icons/entity.json', own.icons); add('services.json', own.services);
