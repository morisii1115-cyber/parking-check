"""JARTIC 交通規制情報(拡張版標準フォーマット k_2.1)から、駐停車に関わる規制を
0.01度ごとのタイルJSONに分けて書き出す。
使い方: python tools/build_kisei.py data/k tokyo chiba
出典: 公益財団法人日本道路交通情報センター(JARTIC)「交通規制情報」を加工して作成
"""
import csv, io, json, math, os, re, sys, time, urllib.request, zipfile
from collections import defaultdict, Counter

PAGE = "https://www.jartic.or.jp/service/opendata/"
BASE = "https://www.jartic.or.jp"
BBOX = (35.50, 139.55, 35.83, 140.00)        # 南, 西, 北, 東(23区+市川市)
CODES = {65: "駐停車禁止", 115: "駐車禁止", 72: "時間制限駐車区間", 70: "駐車可", 71: "停車可"}
# 列番号(説明書 k_2.1 の NO、1始まり)
C_CODE, C_PLA, C_NAME, C_UPD, C_XY = 12, 13, 14, 20, 24
TARGETS = [41 + 9 * i for i in range(5)]      # 対象1〜5: 期間開始,期間終了,時間開始,時間終了,曜日,車両A-D
EXCLS = [86 + 9 * i for i in range(5)]        # 除外1〜5
C_COND, C_SIDE, C_MIN = 131, 136, 165
UA = {"User-Agent": "parking-check-map/1.0 (GitHub Actions)"}


def get(url):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=120) as r:
        return r.read()


def zip_urls(prefs):
    html = get(PAGE).decode("utf-8", "replace")
    out = {}
    for p in prefs:
        m = re.search(r'href="(/d/opendata/(\d+)/typeD_%s\.zip)"' % p, html)
        if not m:
            raise SystemExit("ZIPのリンクが見つかりません: " + p)
        out[p] = (BASE + m.group(1), m.group(2))
    mm = re.search(r"「交通規制情報」\s*\((\d{4})年(\d{1,2})月分\)", html)
    month = f"{mm.group(1)}年{int(mm.group(2))}月分" if mm else ""
    return out, month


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
            s["v"] = 1
        out.append(s)
    return out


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
        yield rec
    print("集計:", dict(stat))


def read_zip(blob):
    rows = []
    with zipfile.ZipFile(io.BytesIO(blob)) as z:
        for name in z.namelist():
            if not name.lower().endswith(".csv"):
                continue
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
            rows.extend(r)
    return rows


def main(out, prefs):
    urls, month = zip_urls(prefs)
    tiles = defaultdict(list)
    total = 0
    for p, (url, stamp) in urls.items():
        print("取得:", url)
        for rec in records(read_zip(get(url))):
            total += 1
            pts = [q for part in rec["g"] for q in part]
            for key in tiles_of(pts):
                tiles[key].append(rec)
    os.makedirs(out, exist_ok=True)
    for name in os.listdir(out):
        if name.endswith(".json"):
            os.remove(os.path.join(out, name))
    for key, recs in tiles.items():
        with open(os.path.join(out, key + ".json"), "w", encoding="utf-8") as f:
            json.dump(recs, f, ensure_ascii=False, separators=(",", ":"))
    meta = {"built": time.strftime("%Y-%m-%d"), "month": month, "tiles": sorted(tiles), "count": total,
            "source": "公益財団法人日本道路交通情報センター(JARTIC)「交通規制情報」を加工して作成"}
    with open(os.path.join(out, "index.json"), "w", encoding="utf-8") as f:
        json.dump(meta, f, ensure_ascii=False, separators=(",", ":"))
    print("規制", total, "件 / タイル", len(tiles), "/", month)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2:] or ["tokyo", "chiba"])
