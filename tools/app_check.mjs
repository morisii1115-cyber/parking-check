// エミュレーターの中のアプリ(WebView)に Chrome の点検用の口でつないで、画面を操作しながら確かめる
import { chromium } from 'playwright';
import { execSync } from 'node:child_process';
const shot = n => { try { execSync(`adb exec-out screencap -p > appcheck/${n}.png`); } catch (e) { console.log('screencap', e.message); } };
const log = (...a) => console.log('[点検]', ...a);
const b = await chromium.connectOverCDP('http://127.0.0.1:9222');
const page = b.contexts()[0].pages()[0];
const errors = [];
page.on('console', m => { if (m.type() === 'error' || m.type() === 'warning') errors.push(m.type() + ': ' + m.text().slice(0, 300)); });
page.on('pageerror', e => errors.push('pageerror: ' + e.message));
page.on('dialog', d => { log('ダイアログ:', d.message().slice(0, 80)); d.accept(); });
const ev = f => page.evaluate(f).catch(e => 'ERR ' + e.message);
log('URL', page.url());
log('PCApp', await ev(() => !!window.PCApp), 'データの置き場所', await ev(() => window.PC_DATA_BASE));
log('診断', await ev(() => document.getElementById('diag')?.textContent));
log('同意画面', await ev(() => !!document.getElementById('consent')));
await page.click('#cOk', { timeout: 15000 }).then(() => log('同意した')).catch(e => log('同意ボタンなし', e.message));
await page.waitForTimeout(2000); shot('02_after_consent');
log('判定欄', (await ev(() => document.getElementById('result').innerText)).slice(0, 300));
// 住所で探す
await page.fill('#q', '千代田区大手町1'); await page.click('#btnQ');
await page.waitForSelector('#qres button', { timeout: 20000 }).then(() => log('住所検索OK')).catch(e => log('住所検索の結果なし', e.message));
await page.click('#qres button').catch(() => {});
await page.waitForTimeout(6000); shot('03_search');
log('判定欄', (await ev(() => document.getElementById('result').innerText)).slice(0, 300));
// 無料期間を始める
const trial = await page.$('[data-pay="trial"]');
if (trial) { await trial.click(); await page.waitForTimeout(8000); log('無料期間を始めた'); } else log('無料期間のボタンなし');
await page.evaluate(() => document.getElementById('result').scrollIntoView()).catch(() => {});
await page.waitForTimeout(1500); shot('04_trial_verdict');
log('判定欄', (await ev(() => document.getElementById('result').innerText)).slice(0, 400));
// タイマー(通知の予約)
await page.click('[data-timer]').then(() => log('タイマー開始')).catch(e => log('タイマーのボタンなし', e.message));
await page.waitForTimeout(3000); shot('05_timer');
await page.click('[data-tstop]').catch(() => {});
// 別の市区町村(中央区)へ: 未購入の画面と購入ボタン
await page.fill('#q', '中央区銀座4'); await page.click('#btnQ');
await page.waitForSelector('#qres button', { timeout: 20000 }).catch(() => {});
await page.click('#qres button').catch(() => {});
await page.waitForTimeout(6000);
await page.evaluate(() => document.getElementById('result').scrollIntoView()).catch(() => {});
await page.waitForTimeout(1000); shot('06_other_area');
log('判定欄', (await ev(() => document.getElementById('result').innerText)).slice(0, 300));
const buy = await page.$('[data-pay="buy"]');
if (buy) { await buy.click(); await page.waitForTimeout(10000); shot('07_buy'); log('購入ボタン後', (await ev(() => document.getElementById('result').innerText)).slice(0, 200)); }
// 現在地(エミュレーターの位置は大手町)
await page.evaluate(() => scrollTo(0, 0)).catch(() => {});
await page.click('#btnHere').then(() => log('現在地で調べる')).catch(() => {});
await page.waitForTimeout(10000); shot('08_here');
log('判定欄', (await ev(() => document.getElementById('result').innerText)).slice(0, 200));
// 地図が描けているか
log('地図の種類', await ev(() => document.getElementById('diag')?.textContent));
log('エラーと警告', errors.length); for (const e of errors.slice(0, 40)) log('  ', e);
await b.close().catch(() => {});
