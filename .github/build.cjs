// From the repository root: node .github/build.cjs  (or --check in CI).
// GitHub Pages serves static files, so old material addresses use immediate HTML redirects.
'use strict';
const fs = require('node:fs');
const crypto = require('node:crypto');
const {materialInfo, materialGroups, I18N} = require('../museum-data.js');
const home = 'https://nadejka2307-svg.github.io/museum-gymn14/';
const check = process.argv.includes('--check');
const read = file => fs.readFileSync(file,'utf8');
const digest = data => crypto.createHash('sha256').update(data).digest('hex').slice(0,10);
const version = file => digest(fs.readFileSync(file));
const esc = s => String(s).replaceAll('&','&amp;').replaceAll('<','&lt;').replaceAll('>','&gt;').replaceAll('"','&quot;');
const urls = new Set([home]);

function output(path, text) {
  if (fs.existsSync(path) && read(path) === text) return;
  if (check) throw new Error('Run node .github/build.cjs to rebuild ' + path);
  fs.mkdirSync(require('node:path').dirname(path), {recursive:true});
  fs.writeFileSync(path, text);
}

const js = read('museum.js')
  .replace(/(licenses\/geography\.txt\?v=)[\da-f]+/g, (_,prefix) => prefix + version('licenses/geography.txt'))
  .replace(/(overview\.svg\?v=)[\da-f]+/g, (_,prefix) => prefix + version('assets/chronicle-overview.svg'))
  .replace(/("utm": ")[\da-f]+"/, (_,prefix) => prefix + version('assets/chronicle-utm-data.js') + '"');
for (const asset of ['licenses/geography.txt','assets/chronicle-overview.svg','assets/chronicle-utm-data.js']) {
  if (!js.includes(version(asset))) throw new Error('Missing version key for ' + asset);
}
output('museum.js',js);
const index = read('index.html').replace(/((?:href|src)=")([\w./-]+\.(?:css|js))(?:\?v=[\da-f]+)?"/g,
  (_,attr,file) => `${attr}${file}?v=${version(file)}"`);
output('index.html',index);
// Keep bookmarks valid without publishing a second copy of each museum record.
const legacyPaths = new Set();
function redirect(lang, page, id) {
  const {title, description, images, path, cover, card} = materialInfo(lang,page,id);
  if (legacyPaths.has(path) || urls.has(home + card) || !/^[a-z0-9-]+$/.test(id)) throw new Error(path);
  legacyPaths.add(path);
  urls.add(home + card);
  for (const {file,label} of [...images, cover]) {
    if (!label || !fs.existsSync(file)) throw new Error(path + ' · ' + file);
  }
  const target = '../../?lang=' + lang + '#/' + page + '/' + id;
  const canonical = esc(home + card);
  const pageTitle = esc(title + ' — ' + I18N[lang].brandTitle);
  const result = `<!DOCTYPE html>
<html lang="${lang}">
<head>
  <meta charset="utf-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; form-action 'none'">
  <meta name="referrer" content="no-referrer">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="dark">
  <meta http-equiv="refresh" content="0; url=${target}">
  <title>${pageTitle}</title>
  <link rel="canonical" href="${canonical}">
  <meta property="og:type" content="article">
  <meta property="og:locale" content="${lang}_BY">
  <meta property="og:url" content="${canonical}">
  <meta property="og:title" content="${pageTitle}">
  <meta property="og:description" content="${esc(description)}">
  <meta property="og:image" content="${home+cover.file}">
  <meta property="og:image:alt" content="${esc(cover.label)}">
</head>
<body>
  <a href="${target}">${lang === 'be' ? 'Адкрыць у музеі' : 'Открыть в музее'} — ${esc(title)}</a>
</body>
</html>
`;
  if (/\b(?:undefined|null)\b|\[object Object\]/.test(result)) throw new Error('Missing data: ' + path);
  output(path, result);
}

for (const lang of ['be','ru']) {
  for (const [page,records] of Object.entries(materialGroups)) {
    for (const {id} of records[lang]) redirect(lang,page,id);
  }
  for (const file of fs.readdirSync('materials/'+lang)) {
    if (file.endsWith('.html') && !legacyPaths.has('materials/'+lang+'/'+file))
      throw new Error('Check obsolete page ' + lang + '/' + file);
  }
}
output('sitemap.xml',`<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${[...urls].map(u=>'  <url><loc>'+esc(u)+'</loc></url>').join('\n')}
</urlset>
`);
console.log('Checked asset versions and '+urls.size+' sitemap addresses.');
