/* Androidアプリだけで読み込む橋渡し(esbuild で www/app-bridge.js にまとめる)。
   index.html の window.PCApp と window.PC_DATA_BASE をここで決める。
   購入: Google Play の買い切り商品 area_<市区町村コード>
   評価: Google Play のアプリ内レビュー
   ファイルの書き出し: 端末に保存して共有画面を出す
   タイマーの知らせ: 画面を閉じていても通知で鳴らす */
import { store, ProductType, Platform } from 'capacitor-plugin-cdv-purchase';
import { InAppReview } from '@capacitor-community/in-app-review';
import { Filesystem, Directory, Encoding } from '@capacitor/filesystem';
import { Share } from '@capacitor/share';
import { LocalNotifications } from '@capacitor/local-notifications';

window.PC_DATA_BASE = __DATA_BASE__;   // データの置き場所(build-www.mjs で決める)

// store.initialize は一度だけ呼ぶ。Google Play につながらない端末(試験用の端末、Playなし)では、エラーで返すか待たせ続けるので、15秒で区切る
let initP = null;
function init() {
  if (!initP) initP = (async () => {
    const codes = Object.keys(await (await fetch('muni.json')).json());
    store.register(codes.map(c => ({ id: 'area_' + c, type: ProductType.NON_CONSUMABLE, platform: Platform.GOOGLE_PLAY })));
    // 受け取りの承認(acknowledge)をしないと、Google Play が3日後に自動で返金する
    store.when().approved(t => t.finish());
    return store.initialize([Platform.GOOGLE_PLAY]);
  })();
  return initP;
}
async function ready() {
  const errs = await Promise.race([init(), new Promise((_, ng) => setTimeout(() => ng(new Error('Google Play につながりません')), 15000))]);
  if (errs && errs.length) throw new Error(errs.map(e => e.message).join(' / '));
  return store;
}
const ownedIds = s => s.products.filter(p => p.owned).map(p => p.id);

window.PCApp = {
  async owned() { return ownedIds(await ready()); },
  async buy(id) {
    const s = await ready(), p = s.get(id, Platform.GOOGLE_PLAY), offer = p && p.getOffer();
    if (!offer) throw new Error('商品が見つかりません: ' + id);
    return new Promise(resolve => {
      let done = false;
      const fin = ok => { if (!done) { done = true; resolve(ok); } };
      s.when().finished(t => { if (t.products.some(x => x.id === id)) fin(true); });
      offer.order().then(err => { if (err) fin(false); });
      setTimeout(() => fin(s.owned(id)), 120000);
    });
  },
  async restore() { const s = await ready(); await s.restorePurchases(); return ownedIds(s); },
  async review() { await InAppReview.requestReview(); },
  async saveFile(name, text) {
    const w = await Filesystem.writeFile({ path: name, data: text, directory: Directory.Cache, encoding: Encoding.UTF8 });
    await Share.share({ title: name, files: [w.uri], dialogTitle: '書き出したファイルの保存先' });
  },
  // 時間どおりの通知(正確なアラーム)は、許可されているときだけ使う。
  // 許可がないのに頼むと設定画面へ飛ぶので、そのときは少し遅れうる通知にして、画面のボタンで許可をもらう
  async notifyAt(at, title, body) {
    let perm = await LocalNotifications.checkPermissions();
    if (perm.display !== 'granted') perm = await LocalNotifications.requestPermissions();
    if (perm.display !== 'granted') return { shown: false };
    const exact = (await LocalNotifications.checkExactNotificationSetting()).exact_alarm === 'granted';
    await LocalNotifications.cancel({ notifications: [{ id: 1 }] }).catch(() => {});
    await LocalNotifications.schedule({ notifications: [{ id: 1, title, body, isExactNotification: exact, schedule: { at: new Date(at), allowWhileIdle: true } }] });
    return { shown: true, exact };
  },
  async allowExact() { return (await LocalNotifications.changeExactNotificationSetting()).exact_alarm === 'granted'; },
  async cancelNotify() { await LocalNotifications.cancel({ notifications: [{ id: 1 }] }).catch(() => {}); }
};
