// Gives the official interface in WEB Lava's name and icon. Usage: node tools/dress.mjs WEB (release.mjs does it; twice changes nothing more)
import fs from 'node:fs'; import path from 'node:path';
export function dress(web) {
  fs.cpSync(new URL('../page/icon', import.meta.url), path.join(web, 'static/lava'), { recursive: true });
  const file = path.join(web, 'index.html'); let page = fs.readFileSync(file, 'utf8');
  const swap = (from, to) => { if (!page.includes(to)) { if (!from.test(page)) throw new Error('not in the page: ' + from); page = page.replace(from, to); } };
  swap(/<title>[^<]*<\/title>/, '<title>Lava</title>');
  swap(/<link rel="icon"[^>]*>/, '<link rel="icon" href="/static/lava/favicon.ico" sizes="48x48"><link rel="icon" href="/static/lava/icon.svg" type="image/svg+xml">');
  swap(/<link rel="apple-touch-icon"[^>]*>/, '<link rel="apple-touch-icon" href="/static/lava/apple-180.png">');
  swap(/<img class="ha-logo"[^>]*>/, '<img class="ha-logo" src="/static/lava/icon.svg" alt="Lava">');
  // Lava is not a project of that foundation: the README says where the interface comes from.
  swap(/<div class="ohf-logo">/, '<div class="ohf-logo" style="display:none">');
  page = page.replace(/<link rel="mask-icon"[^>]*>/, '').replace('name="application-name" content="Home Assistant"', 'name="application-name" content="Lava"').replace('name="apple-mobile-web-app-title" content="Home Assistant"', 'name="apple-mobile-web-app-title" content="Lava"');
  fs.writeFileSync(file, page);
  const list = path.join(web, 'manifest.json'), m = JSON.parse(fs.readFileSync(list, 'utf8')), icon = (name, size, purpose) => ({ src: `/static/lava/${name}-${size}.png`, sizes: `${size}x${size}`, type: 'image/png', purpose });
  fs.writeFileSync(list, JSON.stringify({ ...m, name: 'Lava', short_name: 'Lava', theme_color: '#d9281c', icons: [icon('icon', 192, 'any'), icon('icon', 512, 'any'), icon('maskable', 192, 'maskable'), icon('maskable', 512, 'maskable')] }));
}
if (process.argv[1] && import.meta.filename === fs.realpathSync(process.argv[1])) dress(process.argv[2]);
