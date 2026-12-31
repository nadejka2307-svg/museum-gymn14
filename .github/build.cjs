// From the repository root: node .github/build.cjs  (or --check in CI).
// GitHub Pages serves the generated reading pages directly. No runtime dependencies.
'use strict';
const fs = require('node:fs');
const crypto = require('node:crypto');
const {materialInfo, materialGroups, I18N, chronicleSources} = require('../museum-data.js');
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
const css = version('materials.css');
const fonts = version('fonts.css');

function article(lang, page, id) {
  const dict = I18N[lang];
  const be = lang === 'be';
  const other = be ? 'ru' : 'be';
  const {item:t, title, description, images, path, cover} = materialInfo(lang,page,id);
  const otherPath = materialInfo(other,page,id).path;
  const live = '../../?lang=' + lang + '#/' + page + '/' + id;
  const section = dict[page+'Heading'];
  if (urls.has(home + path) || !/^[a-z0-9-]+$/.test(id)) throw new Error(path);
  urls.add(home + path);
  for (const {file,label} of [...images, cover]) {
    if (!label || !fs.existsSync(file)) throw new Error(path + ' · ' + file);
  }
  const meta = {
    memorial: [[dict.memorialBornLabel,t.born],[dict.memorialUnitLabel,t.unit],
      [dict.memorialRoleLabel,t.role],[dict.memorialAwardsLabel,t.awards?.join(' · ')]],
    archive: [[dict.archiveMetaSource,t.source],[dict.archiveMetaNote,t.note]],
    vitrine: [[dict.vitrineMetaMat,t.material],[dict.vitrineMetaRole,t.role]],
    chronicle: []
  }[page].filter(([,value]) => value);
  const facts = meta.map(([label,value]) => `<dt>${esc(label)}</dt><dd>${esc(value)}</dd>`).join('\n');
  const references = (t.sources || []).map(key => {
    const ref = chronicleSources[key];
    return `<li><a href="../../?lang=${lang}${esc(ref[0])}">${esc(ref[be ? 2 : 1])}</a></li>`;
  });
  if (t.sourceUrl) references.push(`<li><a href="${esc(t.sourceUrl)}" rel="noreferrer">${esc(t.sourceLabel)}</a></li>`);
  const source = references.length || t.note && page==='chronicle'
    ? `<section><h2>${be ? 'Крыніцы і тлумачэнні' : 'Источники и пояснения'}</h2>
      ${t.note ? '<p>'+esc(t.note)+'</p>' : ''}<ul>${references.join('')}</ul></section>` : '';
  const memoir = t.memoir ? `<section><h2>${be ? 'Успаміны Г. В. Будая' : 'Воспоминания Г. В. Будая'}</h2>
    <blockquote lang="ru">${t.memoir.map(p=>'<p>'+esc(p)+'</p>').join('\n')}</blockquote>
    <cite lang="be">${esc(t.credit)}</cite></section>` : '';
  const figures = images.map(({file,label}, n) =>
    `<figure><a href="../../${esc(file)}"><img ${n ? 'loading="lazy"' : 'fetchpriority="high"'} src="../../${esc(file)}" alt="${esc(label)}"></a>${images.length>1 ? '<figcaption>'+esc(label)+'</figcaption>' : ''}</figure>`);
  const body = (t.bio || t.desc || t.body).split('\n').filter(Boolean).map(p=>'<p>'+esc(p)+'</p>').join('\n');
  const pageTitle = esc(title + ' — ' + dict.brandTitle);
  const result = `<!DOCTYPE html>
<html lang="${lang}">
<head>
  <meta charset="utf-8">
  <meta http-equiv="Content-Security-Policy" content="default-src 'none'; base-uri 'none'; style-src 'self'; img-src 'self'; font-src 'self'; form-action 'none'">
  <meta name="referrer" content="no-referrer">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="theme-color" content="#0B120F">
  <title>${pageTitle}</title>
  <meta name="description" content="${esc(description)}">
  <link rel="canonical" href="${home+path}">
  <link rel="alternate" hreflang="${lang}" href="${home+path}">
  <link rel="alternate" hreflang="${other}" href="${home+otherPath}">
  <meta property="og:type" content="article">
  <meta property="og:locale" content="${lang}_BY">
  <meta property="og:url" content="${home+path}">
  <meta property="og:title" content="${pageTitle}">
  <meta property="og:description" content="${esc(description)}">
  <meta property="og:image" content="${home+cover.file}">
  <meta property="og:image:alt" content="${esc(cover.label)}">
  <link rel="stylesheet" href="../../fonts.css?v=${fonts}">
  <link rel="stylesheet" href="../../materials.css?v=${css}">
</head>
<body>
<header><a href="../../?lang=${lang}">${esc(dict.brandTitle)}</a>
  <a lang="${other}" hreflang="${other}" href="../../${otherPath}">${be ? 'По-русски' : 'Па-беларуску'}</a></header>
<main>
  <a class="section" href="../../?lang=${lang}#/${page}">${esc(section)}</a>
  <h1>${esc(title)}</h1>
  <div class="date">${esc(t.date || t.period || t.years || '')}</div>
  <a class="view" href="${live}">${page === 'chronicle' ? (be ? 'Адкрыць на карце' : 'Открыть на карте') : (be ? 'Адкрыць у музеі' : 'Открыть в музее')} <span aria-hidden="true">→</span></a>
  <div class="${page}${images.length ? ' illustrated' : ''}">
    ${figures.length ? '<div class="gallery">'+figures.join('\n')+'</div>' : ''}
    <div>${t.shortRole ? '<p class="lead">'+esc(t.shortRole)+'</p>' : ''}${body}
    ${facts ? '<dl>'+facts+'</dl>' : ''}</div>
  </div>
  ${memoir}
  ${source}
</main>
<footer><a href="${live}">${esc(dict.brandTitle)} <span aria-hidden="true">→</span></a><span>${esc(dict.brandSub)}</span></footer>
</body>
</html>
`;
  if (/\b(?:undefined|null)\b|\[object Object\]/.test(result)) throw new Error('Missing data: ' + path);
  output(path, result.replace(/^[ \t]+$/gm, ''));
}

for (const lang of ['be','ru']) {
  for (const [page,records] of Object.entries(materialGroups)) {
    for (const {id} of records[lang]) article(lang,page,id);
  }
  for (const file of fs.readdirSync('materials/'+lang)) {
    if (file.endsWith('.html') && !urls.has(home+'materials/'+lang+'/'+file))
      throw new Error('Check obsolete page ' + lang + '/' + file);
  }
}
output('sitemap.xml',`<?xml version="1.0" encoding="UTF-8"?>
<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">
${[...urls].map(u=>'  <url><loc>'+esc(u)+'</loc></url>').join('\n')}
</urlset>
`);
console.log('Checked asset versions and '+urls.size+' sitemap addresses.');
