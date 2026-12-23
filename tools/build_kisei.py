"""JARTIC 交通規制情報(拡張版標準フォーマット k_2.1)から、駐停車に関わる規制を
0.01度ごとのタイルJSONに分けて書き出す。
使い方: python tools/build_kisei.py data/k tokyo kanagawa saitama chiba ibaraki tochigi gumma
出典: 公益財団法人日本道路交通情報センター(JARTIC)「交通規制情報」を加工して作成
"""
import csv, io, json, math, os, re, sys, time, urllib.request, zipfile
from collections import defaultdict, Counter

PAGE = "https://www.jartic.or.jp/service/opendata/"
BASE = "https://www.jartic.or.jp"
BBOX = (34.85, 138.38, 37.16, 140.88)        # 南, 西, 北, 東(関東1都6県、島しょ部を除く)
ALIASES = {"gumma": ["gunma"], "gunma": ["gumma"], "tochigi": ["totigi"], "chiba": ["tiba"]}
MISSING = []
PREFS = ["tokyo", "kanagawa", "saitama", "chiba", "ibaraki", "tochigi", "gumma"]   # 群馬は JARTIC では gumma
CODES = {65: "駐停車禁止", 115: "駐車禁止", 72: "時間制限駐車区間", 70: "駐車可", 71: "停車可"}
# 列番号(説明書 k_2.1 の NO、1始まり)
C_CODE, C_PLA, C_NAME, C_UPD, C_XY = 12, 13, 14, 20, 24
TARGETS = [41 + 9 * i for i in range(5)]      # 対象1〜5: 期間開始,期間終了,時間開始,時間終了,曜日,車両A-D
EXCLS = [86 + 9 * i for i in range(5)]        # 除外1〜5
C_COND, C_SIDE, C_MIN = 131, 136, 165
DATA_MONTHS = set()
UA = {"User-Agent": "parking-check-map/1.0 (GitHub Actions)"}


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def exists(url):
    try:
        req = urllib.request.Request(url, headers=UA, method="HEAD")
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.status == 200
    except Exception:
        return False


def zip_urls(prefs):
    """ZIPは /d/opendata/<更新日時>/typeD_<県>.zip に置かれる。ページのリンクはスクリプトで
    作られるため、ページに見つからなければ今月・先月の1〜15日0時の更新日時を順に試す。"""
    stamp = None
    try:
        html = get(PAGE).decode("utf-8", "replace")
        m = re.search(r"/d/opendata/(\d{12})/typeD_", html)
        print("ページにあるファイル名:", sorted(set(re.findall(r"typeD_([a-z]+)\.zip", html))))
        if m:
            stamp = m.group(1)
    except Exception as e:
        print("ページ取得失敗:", e)
    if not stamp:
        t = time.gmtime(time.time() + 9 * 3600)
        months = [(t.tm_year, t.tm_mon), (t.tm_year - (t.tm_mon == 1), 12 if t.tm_mon == 1 else t.tm_mon - 1)]
        for y, mo in months:
            for d in range(1, 16):
                cand = f"{y:04d}{mo:02d}{d:02d}0000"
                if exists(f"{BASE}/d/opendata/{cand}/typeD_{prefs[0]}.zip"):
                    stamp = cand
                    break
            if stamp:
                break
    if not stamp:
        raise SystemExit("JARTICのZIPが見つかりません")
    out = {p: (f"{BASE}/d/opendata/{stamp}/typeD_{p}.zip", stamp) for p in prefs}
    return out, f"{stamp[:4]}年{int(stamp[4:6])}月{int(stamp[6:8])}日更新"


def cell(row, no):
    return row[no - 1].strip() if len(row) >= no else ""


def num(s):
    try:
        return int(float(s))
    except ValueError:
        return None


def parse_xy(s):
    """'経度 緯度;経度 緯度/...' -> [[[lat,lon],...], ...]"""
    parts = []
    for sec in s.split("/"):
        pts = []
        for p in sec.split(";"):
            xy = p.strip().split()
            if len(xy) >= 2:
                try:
                    lon, lat = float(xy[0]), float(xy[1])
                except ValueError:
                    continue
                pts.append([round(lat, 6), round(lon, 6)])
        if pts:
            parts.append(pts)
    return parts


def in_bbox(pts):
    s, w, n, e = BBOX
    return any(s <= la <= n and w <= lo <= e for la, lo in pts)


def tiles_of(pts):
    las = [p[0] for p in pts]; los = [p[1] for p in pts]
    pad = 0.0002
    keys = set()
    for a in range(math.floor((min(las) - pad) * 100), math.floor((max(las) + pad) * 100) + 1):
        for b in range(math.floor((min(los) - pad) * 100), math.floor((max(los) + pad) * 100) + 1):
            keys.add(f"{a}_{b}")
    return keys


CLIP_PAD = 0.002   # タイルの外側どこまで線を残すか(度)。画面は地点の周り約150mを読むので、それより広く取る


def clip_rec(rec, key):
    """線の規制は、タイル(+余白)にかかる部分だけを残す。長い道路の規制を丸ごと何百枚にも複写しないため。
    面の規制はそのまま(数が少ない)。どの部分もかからなければ None。"""
    a, b = (int(v) for v in key.split("_"))
    s, n = a / 100 - CLIP_PAD, (a + 1) / 100 + CLIP_PAD
    w, e = b / 100 - CLIP_PAD, (b + 1) / 100 + CLIP_PAD

    def hit(p, q):
        return not (max(p[0], q[0]) < s or min(p[0], q[0]) > n or max(p[1], q[1]) < w or min(p[1], q[1]) > e)

    if rec["f"] == 3:
        pts = [q for part in rec["g"] for q in part]
        las = [p[0] for p in pts]; los = [p[1] for p in pts]
        return rec if hit((min(las), min(los)), (max(las), max(los))) else None
    parts = []
    for part in rec["g"]:
        if len(part) == 1:
            if s <= part[0][0] <= n and w <= part[0][1] <= e:
                parts.append(part)
            continue
        run = []
        for i in range(len(part) - 1):
            if hit(part[i], part[i + 1]):
                if not run:
                    run = [part[i]]
                run.append(part[i + 1])
            elif run:
                parts.append(run)
                run = []
        if run:
            parts.append(run)
    if not parts:
        return None
    out = dict(rec)
    out["g"] = parts
    return out


def slots(row, starts):
    out = []
    for c in starts:
        t1, t2, wd = num(cell(row, c + 2)), num(cell(row, c + 3)), num(cell(row, c + 4))
        veh = "".join(cell(row, c + 5 + k) for k in range(4))
        if t1 is None and t2 is None and wd is None and not veh:
            continue
        s = {}
        if t1 is not None and t2 is not None:
            s["t"] = [t1, t2]
        if wd is not None:
            s["w"] = wd
        if veh:
            s["v"] = "|".join(cell(row, c + 5 + k) for k in range(4))
        out.append(s)
    return out


VEH_STAT = Counter()


def records(rows):
    stat = Counter()
    for row in rows:
        code = num(cell(row, C_CODE))
        if code not in CODES:
            continue
        stat["対象種別"] += 1
        if cell(row, C_UPD) == "3":            # 廃止
            stat["廃止"] += 1
            continue
        parts = parse_xy(cell(row, C_XY))
        if not parts:
            stat["座標なし"] += 1
            continue
        if not any(in_bbox(p) for p in parts):
            continue
        rec = {"c": code, "f": num(cell(row, C_PLA)) or 2, "g": parts}
        name = cell(row, C_NAME)
        if name:
            rec["n"] = name
        tg = slots(row, TARGETS)
        if tg:
            rec["o"] = tg
        ex = slots(row, EXCLS)
        if ex:
            rec["x"] = ex
        cond = cell(row, C_COND)
        if cond:
            rec["k"] = cond[:80]
        side = num(cell(row, C_SIDE))
        if side:
            rec["s"] = side
        mins = num(cell(row, C_MIN))
        if mins:
            rec["m"] = mins
        stat[CODES[code]] += 1
        for kind, arr in (("対象", tg), ("除外", ex)):
            for sl in arr:
                if "v" in sl:
                    VEH_STAT[(CODES[code], kind, sl["v"])] += 1
        yield rec
    print("集計:", dict(stat))
    print("車種の値(多い順):", VEH_STAT.most_common(40))


def read_zip(blob):
    rows = []
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for name in z.namelist():
            if not name.lower().endswith(".csv"):
                continue
            mm = re.search(r"_(\d{4})(\d{2})_k_", name)
            if mm:
                DATA_MONTHS.add(f"{mm.group(1)}年{int(mm.group(2))}月時点")
            raw = z.read(name)
            for enc in ("cp932", "utf-8-sig"):
                try:
                    text = raw.decode(enc)
                    break
                except UnicodeDecodeError:
                    continue
            r = csv.reader(io.StringIO(text))
            header = next(r, [])
            print(name, "列数", len(header), "| 12:", header[11:14], "| 24:", header[23:24],
                  "| 41-45:", header[40:45], "| 131:", header[130:131], "| 165:", header[164:165])
            print("車種の列:", header[45:49], header[90:94], "| 除外の列:", header[85:94])
            rows.extend(r)
    return rows


def main(out, prefs):
    urls, month = zip_urls(prefs)
    tiles = defaultdict(list)
    total = 0
    for p, (url, stamp) in urls.items():
        blob = None
        for alt in [url] + [url.replace(f"typeD_{p}.zip", f"typeD_{n}.zip") for n in ALIASES.get(p, [])]:
            print("取得:", alt)
            try:
                blob = get(alt)
                break
            except Exception as e:
                print("  取れませんでした:", e)
        if blob is None:
            MISSING.append(p)
            continue
        for rec in records(read_zip(blob)):
            rec["i"] = total                    # 同じ規制が隣のタイルにも入るので、画面側で重ねないための番号
            total += 1
            pts = [q for part in rec["g"] for q in part]
            for key in tiles_of(pts):
                tiles[key].append(rec)
    os.makedirs(out, exist_ok=True)
    for name in os.listdir(out):
        if name.endswith(".json"):
            os.remove(os.path.join(out, name))
    written = {}
    for key, recs in tiles.items():
        part = [c for c in (clip_rec(r, key) for r in recs) if c]
        if not part:
            continue
        written[key] = 1
        with open(os.path.join(out, key + ".json"), "w", encoding="utf-8") as f:
            json.dump(part, f, ensure_ascii=False, separators=(",", ":"))
    if DATA_MONTHS:
        month = "・".join(sorted(DATA_MONTHS))
    # 停められる区間(白枠・駐車可・停車可)だけを0.1度ごとにまとめた軽いファイル(近くの白枠の一覧と強調表示用)
    pdir = os.path.join(out, "p")
    os.makedirs(pdir, exist_ok=True)
    for name in os.listdir(pdir):
        if name.endswith(".json"):
            os.remove(os.path.join(pdir, name))
    old = os.path.join(out, "park.json")
    if os.path.exists(old):
        os.remove(old)
    ptiles, seen = defaultdict(list), {}
    for recs in tiles.values():
        for r in recs:
            if r["c"] in (72, 70, 71) and id(r) not in seen:
                seen[id(r)] = len(seen)
                p = {k: r[k] for k in ("c", "g", "o", "m", "n", "s", "k", "x") if k in r}
                p["i"] = seen[id(r)]
                pts = [q for part in r["g"] for q in part]
                keys = {f"{math.floor(la * 10)}_{math.floor(lo * 10)}" for la, lo in pts}
                for key in keys:
                    ptiles[key].append(p)
    for key, recs in ptiles.items():
        with open(os.path.join(pdir, key + ".json"), "w", encoding="utf-8") as f:
            json.dump(recs, f, ensure_ascii=False, separators=(",", ":"))
    print("停められる区間", len(seen), "件 / 0.1度タイル", len(ptiles))
    meta = {"built": time.strftime("%Y-%m-%d"), "month": month, "tiles": sorted(written), "ptiles": sorted(ptiles), "count": total,
            "source": "公益財団法人日本道路交通情報センター(JARTIC)「交通規制情報」を加工して作成"}
    with open(os.path.join(out, "index.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, separators=(",", ":"))
    print("規制", total, "件 / タイル", len(written), "/", month)
    if MISSING:
        print("::warning::取れなかった県:", ", ".join(MISSING))
    if len(MISSING) == len(prefs):
        raise SystemExit("どの県のデータも取れませんでした")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:] or PREFS)
