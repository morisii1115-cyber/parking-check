// エミュレーターの中のアプリ(WebView)に Chrome の点検用の口(CDP)でつないで、画面を操作しながら確かめる。
// WebView は Playwright の接続に対応しないので、CDP を直接使う。
import { execSync } from 'node:child_process';
const shot = n => { try { execSync(`adb exec-out screencap -p > appcheck/${n}.png`); } catch (e) { console.log('screencap', e.message); } };
const log = (...a) => console.log('[点検]', ...a);
const sleep = ms => new Promise(r => setTimeout(r, ms));
const list = await (await fetch('http://127.0.0.1:9222/json')).json();
const t = list.find(x => x.type === 'page'); log('ページ', t && t.url);
const ws = new WebSocket(t.webSocketDebuggerUrl);
await new Promise(r => ws.addEventListener('open', r));
let id = 0; const wait = new Map(), errors = [];
ws.addEventListener('message', e => {
  const m = JSON.parse(e.data);
  if (m.id && wait.has(m.id)) { wait.get(m.id)(m); wait.delete(m.id); return; }
  if (m.method === 'Runtime.consoleAPICalled' && /error|warning/.test(m.params.type)) errors.push(m.params.type + ': ' + m.params.args.map(a => a.value ?? a.description ?? '').join(' ').slice(0, 300));
  if (m.method === 'Runtime.exceptionThrown') errors.push('例外: ' + (m.params.exceptionDetails.exception?.description || m.params.exceptionDetails.text).slice(0, 300));
  if (m.method === 'Page.javascriptDialogOpening') { log('ダイアログ:', m.params.message.slice(0, 80)); send('Page.handleJavaScriptDialog', { accept: true }); }
});
const send = (method, params = {}) => new Promise(r => { const i = ++id; wait.set(i, r); ws.send(JSON.stringify({ id: i, method, params })); setTimeout(() => { if (wait.has(i)) { wait.delete(i); r({ result: { exceptionDetails: { text: '応答なし(20秒)' } } }); } }, 20000); });
const ev = async expr => { const r = await send('Runtime.evaluate', { expression: expr, awaitPromise: true, returnByValue: true }); return r.result?.exceptionDetails ? 'ERR ' + r.result.exceptionDetails.text : r.result?.result?.value; };
const click = sel => ev(`(()=>{const e=document.querySelector(${JSON.stringify(sel)});if(!e)return false;e.click();return true})()`);
const text = () => ev(`document.getElementById('result').innerText.slice(0,400)`);
const waitFor = async (expr, ms = 20000) => { const end = Date.now() + ms; while (Date.now() < end) { if (await ev(expr)) return true; await sleep(500); } return false; };
await send('Runtime.enable'); await send('Page.enable');
log('PCApp', await ev('!!window.PCApp'), 'データの置き場所', await ev('window.PC_DATA_BASE'));
log('診断', await ev(`document.getElementById('diag').textContent`));
log('同意画面', await ev(`!!document.getElementById('consent')`));
// 確認の窓(confirm/alert)は、Android の本物の窓が残らないように、ページの中で「OK」を押したことにする
await ev(`window.confirm=m=>{console.warn('確認: '+m);return true};window.alert=m=>console.warn('お知らせ: '+m)`);
log('同意', await click('#cOk')); await sleep(2000); shot('02_after_consent');
log('判定欄', await text());
const search = async q => {
  await ev(`(()=>{const i=document.getElementById('q');i.value=${JSON.stringify(q)};document.getElementById('btnQ').click()})()`);
  log('住所検索', q, await waitFor(`!!document.querySelector('#qres button')`));
  await click('#qres button'); await sleep(7000);
  await ev(`document.getElementById('result').scrollIntoView()`); await sleep(1000);
};
await search('千代田区大手町1'); shot('03_search'); log('判定欄', await text());
log('無料期間ボタン', await click('[data-pay="trial"]')); await sleep(9000);
await ev(`document.getElementById('result').scrollIntoView()`); await sleep(1000); shot('04_trial_verdict');
log('判定欄', await text());
log('タイマー', await click('[data-timer]')); await sleep(4000); shot('05_timer');
log('タイマー表示', await ev(`document.getElementById('timerBar').innerText`));
log('いま前に出ている画面', execSync(`adb shell dumpsys activity activities | grep -m1 -E 'topResumedActivity|mResumedActivity' || true`).toString().trim());
await click('[data-tstop]');
await search('中央区銀座4'); shot('06_other_area'); log('判定欄', await text());
log('購入ボタン', await click('[data-pay="buy"]')); await sleep(12000); shot('07_buy');
log('購入後', await text());
await ev('scrollTo(0,0)'); log('現在地', await click('#btnHere')); await sleep(12000); shot('08_here');
log('判定欄', await text());
log('書き出し', await click('#btnExp')); await sleep(5000); shot('09_export');
log('書き出しの表示', await ev(`document.getElementById('bkMsg').textContent`));
log('地図の種類', await ev(`document.getElementById('diag').textContent`));
log('エラーと警告', errors.length); for (const e of errors.slice(0, 50)) log('  ', e);
ws.close();
