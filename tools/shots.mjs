// 公開ページをスマホの画面幅で開いて画面写真を撮る(GitHub Actions の手動実行用)
import { chromium } from 'playwright';
const base = 'https://morisii1115-cyber.github.io/parking-check/';
const pts = (process.env.SHOT_POINTS || '35.692898,139.761126;35.7135,139.8655').split(';');
const browser = await chromium.launch({ args: ['--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'] });
const ctx = await browser.newContext({ viewport: { width: 412, height: 915 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true, locale: 'ja-JP', timezoneId: 'Asia/Tokyo' });
for (const b of ['std', 'gsi']) for (const [i, ll] of pts.entries()) {
  const page = await ctx.newPage();
  page.on('console', m => { if (m.type() === 'error') console.log(b, i, 'console:', m.text().slice(0, 200)) });
  await page.goto(`${base}?base=${b}&ll=${ll}&shot=${Date.now()}`, { waitUntil: 'networkidle', timeout: 60000 }).catch(e => console.log('goto', e.message));
  await page.waitForTimeout(9000);
  const d = await page.evaluate(() => document.getElementById('diag')?.textContent || '');
  console.log(b, i, 'diag:', d);
  const box = await page.$('#mapbox');
  if (box) await box.screenshot({ path: `shots/${b}_${i}_map.png` });
  await page.screenshot({ path: `shots/${b}_${i}_full.png`, fullPage: false });
  await page.goto(`${base}?base=${b}&ll=${ll}&z=16&shot=${Date.now()}`, { waitUntil: 'networkidle', timeout: 60000 }).catch(e => console.log('goto', e.message));
  await page.waitForTimeout(8000);
  const box2 = await page.$('#mapbox');
  if (box2) await box2.screenshot({ path: `shots/${b}_${i}_z16.png` });
  await page.close();
}
await browser.close();
