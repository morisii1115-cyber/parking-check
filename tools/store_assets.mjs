// Google Play の掲載素材と、Threads/X 用の宣伝画像を作る(GitHub Actions の手動実行用)。
// 1) 公開ページをスマホ縦(1080x1920)で開いて、地図・判定・近くの白枠・タイマー・よく行く現場を撮る
// 2) 撮った画面に見出しを付けて、Play のスクリーンショット(1080x1920)と宣伝画像(1080x1350)にする
// 3) アイコン(512x512)とフィーチャーグラフィック(1024x500)を描く
// 言い切る宣伝文句は使わない。どの画像にも「判定は目安・現地の標識を確認」を入れる。
import { chromium } from 'playwright';
import { mkdirSync, readFileSync, writeFileSync } from 'node:fs';
const base = 'https://morisii1115-cyber.github.io/parking-check/';
const OUT = 'shots/store/'; mkdirSync(OUT + 'raw', { recursive: true });
// 候補の地点(都内の住宅街・現場になりそうな所)。全部撮ってから選ぶ
const PTS = (process.env.STORE_POINTS || [
  '大手町,35.68680,139.76390', '神田錦町,35.69290,139.76113', '日本橋,35.68390,139.77390', '三軒茶屋,35.64360,139.67050',
  '練馬,35.73500,139.65200'].join(';')).split(';').map(s => { const [n, a, b] = s.split(','); return { n, lat: +a, lon: +b }; });
const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const ctx = await browser.newContext({ viewport: { width: 405, height: 720 }, deviceScaleFactor: 8 / 3, isMobile: true, hasTouch: true, locale: 'ja-JP', timezoneId: 'Asia/Tokyo' });
const now = Date.now();
await ctx.addInitScript(([now]) => {
  localStorage.setItem('pc_terms', '"2026-12-23"');
  localStorage.setItem('pc_sites', JSON.stringify([
    { id: 3, name: '新宿の現場(内装)', lat: 35.69100, lon: 139.69500 },
    { id: 2, name: '日本橋の事務所', lat: 35.68390, lon: 139.77390 },
    { id: 1, name: '三軒茶屋の改修', lat: 35.64360, lon: 139.67050 }]));
}, [now]);
const CLEAN = `#diag,.basesel,#mapNote,#parkNote,header p{display:none!important}`;
const report = [];
async function open(p, extra = '') {
  const page = await ctx.newPage();
  page.on('dialog', d => d.dismiss());
  await page.goto(`${base}?ll=${p.lat},${p.lon}&z=17&s=${now}${extra}`, { waitUntil: 'load', timeout: 60000 }).catch(e => console.log('goto', e.message));
  await page.addStyleTag({ content: CLEAN });
  await page.waitForFunction(() => /周辺データ/.test(document.getElementById('result')?.innerText || ''), null, { timeout: 40000 }).catch(() => console.log('判定が出ない', p.n));
  await page.waitForTimeout(3000);
  await page.fill('#dt', '2026-12-23'); await page.dispatchEvent('#dt', 'change');
  await page.fill('#tm', '10:30'); await page.dispatchEvent('#tm', 'change');
  await page.evaluate(() => document.activeElement && document.activeElement.blur());
  await page.waitForTimeout(2500);
  return page;
}
for (const [i, p] of PTS.entries()) {
  const page = await open(p);
  const line = await page.evaluate(() => document.querySelector('#result .concl')?.textContent || '');
  const near = await page.evaluate(() => document.querySelectorAll('#result .near button').length);
  const diag = await page.evaluate(() => document.getElementById('diag')?.textContent || '');
  report.push({ i, n: p.n, line, near, diag }); console.log(i, p.n, line, near, diag);
  // 地図: 地図の上端を画面の上から少し下に
  await page.evaluate(() => { const r = document.getElementById('mapbox').getBoundingClientRect(); scrollBy(0, r.top - 70); });
  await page.waitForTimeout(800);
  await page.screenshot({ path: `${OUT}raw/${i}_map.png` });
  // 判定
  await page.evaluate(() => { const r = document.getElementById('result').getBoundingClientRect(); scrollBy(0, r.top - 12); });
  await page.waitForTimeout(500);
  await page.screenshot({ path: `${OUT}raw/${i}_result.png` });
  // 近くの白枠
  const hasNear = await page.evaluate(() => { const h = [...document.querySelectorAll('#result h3')].find(x => /近くの白枠/.test(x.textContent)); if (!h) return false; const r = h.getBoundingClientRect(); scrollBy(0, r.top - 12); return true; });
  if (hasNear) { await page.waitForTimeout(500); await page.screenshot({ path: `${OUT}raw/${i}_near.png` }); }
  await page.close();
}
// タイマーとよく行く現場(最初の地点で)
{
  const page = await open(PTS[0]);
  await page.evaluate(() => { const b = [...document.querySelectorAll('[data-timer]')].find(x => /5分/.test(x.textContent)) || document.querySelector('[data-timer]'); b && b.click(); });
  await page.waitForTimeout(65000);   // 残りが4分台になるまで待つ
  await page.evaluate(() => { const r = document.getElementById('result').getBoundingClientRect(); scrollBy(0, r.top - 12); });
  await page.waitForTimeout(500);
  await page.screenshot({ path: `${OUT}raw/timer.png` });
  await page.evaluate(() => { document.getElementById('sitesBox').open = true; const r = document.getElementById('mine').getBoundingClientRect(); scrollBy(0, r.top - 12); });
  await page.waitForTimeout(6000);
  await page.screenshot({ path: `${OUT}raw/sites.png` });
  await page.close();
}
writeFileSync(OUT + 'raw/report.json', JSON.stringify(report, null, 1));

// ---- 見出しを付けた画像 ----
const img = f => 'data:image/png;base64,' + readFileSync(f).toString('base64');
const FONT = `font-family:"Noto Sans CJK JP","Noto Sans JP",sans-serif`;
const NOTE = '判定は公開データにもとづく目安です。必ず現地の標識を確認してください。';
async function render(html, w, h, path) {
  const page = await browser.newPage({ viewport: { width: w, height: h }, deviceScaleFactor: 1 });
  await page.setContent(`<!doctype html><html><head><meta charset="utf-8"><style>*{box-sizing:border-box;margin:0}body{width:${w}px;height:${h}px;overflow:hidden;${FONT}}</style></head><body>${html}</body></html>`);
  await page.waitForTimeout(300);
  await page.screenshot({ path, omitBackground: false });
  await page.close();
}
// 駐車禁止の標識の形(青地に赤い輪と斜線)。ring=true で外側に白い縁を付ける(青い背景の上で使うとき)
const ICON = (s, ring) => `<svg width="${s}" height="${s}" viewBox="0 0 40 40">${ring ? '<circle cx="20" cy="20" r="19.6" fill="#fff"/>' : ''}<circle cx="20" cy="20" r="16.4" fill="#1f56b8" stroke="#d7261e" stroke-width="4.6"/><path d="M8.9 8.9 31.1 31.1" stroke="#d7261e" stroke-width="4.6"/></svg>`;
function frame(shot, title, sub, w, h, phoneW) {
  return `<div style="width:${w}px;height:${h}px;background:linear-gradient(170deg,#1e50a2 0%,#163d7c 100%);color:#fff;display:flex;flex-direction:column;align-items:center;padding:${Math.round(h * .045)}px 60px 0">
  <div style="font-weight:800;font-size:${Math.round(w * (w === h ? .066 : h < 1500 ? .058 : .062))}px;line-height:1.3;text-align:center;letter-spacing:.02em;white-space:nowrap">${title}</div>
  ${sub ? `<div style="font-size:${Math.round(w * .034)}px;margin-top:14px;opacity:.92;text-align:center;line-height:1.5">${sub}</div>` : ''}
  <div style="margin-top:${Math.round(h * .03)}px;width:${phoneW}px;flex:1;border-radius:46px 46px 0 0;border:14px solid #0d1b33;border-bottom:0;overflow:hidden;background:#fff;box-shadow:0 20px 60px #0007">
   <img src="${shot}" style="width:100%;display:block"></div>
  <div style="position:absolute;left:0;right:0;bottom:0;background:#0d1b33e6;color:#fff;font-size:${Math.round(w * .024)}px;padding:14px 20px;text-align:center">${NOTE}</div></div>`;
}
const R = OUT + 'raw/';
const pick = (process.env.STORE_PICK || '3,3,2').split(',').map(Number);   // 地図・判定・白枠に使う地点の番号
const PLAY = [
  [`${R}${pick[0]}_map.png`, '停める前に、規制をすぐ確認', '地図をタップすると、標識の区間と<br>交差点・横断歩道からの距離で目安を表示'],
  [`${R}${pick[1]}_result.png`, '停車OK・駐車NGを1行で', '理由と注意も、いっしょに表示'],
  [`${R}${pick[2]}_near.png`, '近くの白枠・駐車できる区間', '時間帯と上限時間も一覧で確認'],
  [`${R}timer.png`, '積み下ろし5分のタイマー', '画面を閉じていても、通知でお知らせ'],
  [`${R}sites.png`, 'よく行く現場をまとめて確認', '保存した現場の今の判定が一覧に'],
];
for (const [k, [f, t, s]] of PLAY.entries()) {
  try { await render(frame(img(f), t, s, 1080, 1920, 860), 1080, 1920, `${OUT}play_${k + 1}.png`); } catch (e) { console.log('play', k, e.message); }
}
const PROMO = [
  [`${R}${pick[0]}_map.png`, 'ここ、停めていいんだっけ?', '地図をタップで、規制の目安がすぐ分かる'],
  [`${R}${pick[1]}_result.png`, '交差点5m、横断歩道5m…', '覚えきれない距離のルールを、地図で確認'],
  [`${R}${pick[2]}_near.png`, '近くの白枠、どこにある?', '現場に着く前に、候補を見ておける'],
  [`${R}timer.png`, '材料下ろしの5分をタイマーで', '画面を閉じていても通知でお知らせ'],
];
for (const [k, [f, t, s]] of PROMO.entries()) {
  try { await render(frame(img(f), t, s, 1080, 1350, 700), 1080, 1350, `${OUT}promo_${k + 1}.png`); } catch (e) { console.log('promo', k, e.message); }
}
// アイコン 512x512(角丸は Google Play が付ける)
await render(`<div style="width:512px;height:512px;background:#fff;display:grid;place-items:center">${ICON(420)}</div>`, 512, 512, `${OUT}icon_512.png`);
// フィーチャーグラフィック 1024x500
await render(`<div style="width:1024px;height:500px;background:linear-gradient(120deg,#1e50a2,#163d7c);color:#fff;display:flex;align-items:center;padding:0 56px;gap:34px;position:relative;overflow:hidden">
 ${ICON(150, true)}
 <div style="flex:1"><div style="font-weight:800;font-size:58px;letter-spacing:.03em;white-space:nowrap">駐車チェック地図</div>
 <div style="font-size:30px;margin-top:14px;line-height:1.45">停める前に、ここの規制を確認</div>
 <div style="font-size:22px;margin-top:16px;opacity:.85">関東1都6県に対応 ・ 判定は目安です</div></div>
 <div style="width:250px;height:560px;margin-top:120px;border-radius:30px;border:10px solid #0d1b33;overflow:hidden;background:#fff;box-shadow:0 10px 40px #0008"><img src="${img(`${R}${pick[1]}_result.png`)}" style="width:100%"></div></div>`, 1024, 500, `${OUT}feature_1024x500.png`);
await browser.close();
console.log('done');
