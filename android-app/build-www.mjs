// 画面(index.html など)をアプリの中に入れる。データ(data/)はアプリに入れず、置き場所から読む。
import { build } from 'esbuild';
import { mkdirSync, rmSync, readFileSync, writeFileSync, cpSync, existsSync } from 'node:fs';
const root = new URL('../', import.meta.url).pathname, out = new URL('./www/', import.meta.url).pathname;
rmSync(out, { recursive: true, force: true }); mkdirSync(out, { recursive: true });
let html = readFileSync(root + 'index.html', 'utf8');
if (!html.includes('</head>')) throw new Error('index.html に </head> がありません');
html = html.replace('</head>', '<script src="app-bridge.js"></script>\n</head>');
writeFileSync(out + 'index.html', html);
for (const f of ['terms.html', 'privacy.html']) cpSync(root + f, out + f);
cpSync(root + 'styles', out + 'styles', { recursive: true });
const DATA_BASE = process.env.PC_DATA_BASE || 'https://morisii1115-cyber.github.io/parking-check/';   // データの置き場所。移したらここを変える
await build({ entryPoints: [new URL('./src/bridge.js', import.meta.url).pathname], bundle: true, format: 'iife', target: 'es2020',
  outfile: out + 'app-bridge.js', define: { __DATA_BASE__: JSON.stringify(DATA_BASE) }, logLevel: 'warning' });
// 市区町村の一覧(買い切りの商品の元)。手元になければ、データの置き場所から取る
const muni = root + 'data/muni.json';
if (existsSync(muni)) cpSync(muni, out + 'muni.json');
else {
  const r = await fetch(DATA_BASE + 'data/muni.json');
  if (!r.ok) throw new Error('data/muni.json がありません(データ作りのワークフローで作られます)');
  writeFileSync(out + 'muni.json', await r.text());
}
console.log('www を作りました');
