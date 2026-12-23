"""国土地理院の市区町村コード表(muni.js)から、関東1都6県の {コード: 名前} を data/muni.json に書く。
買い切りの単位(市区町村)と、アプリ内商品ID(area_<コード>)の元になる。
使い方: python tools/build_muni.py data/muni.json
"""
import json, re, sys, urllib.request

URL = "https://maps.gsi.go.jp/js/muni.js"
PREFS = {8, 9, 10, 11, 12, 13, 14}   # 茨城 栃木 群馬 埼玉 千葉 東京 神奈川


def main(out):
    req = urllib.request.Request(URL, headers={"User-Agent": "parking-check-map/1.0 (GitHub Actions)"})
    text = urllib.request.urlopen(req, timeout=60).read().decode("utf-8", "replace")
    muni = {}
    for m in re.finditer(r"MUNI_ARRAY\[\"(\d+)\"\]\s*=\s*'(\d+),([^,]*),(\d+),([^']*)'", text):
        pref, code, name = int(m.group(2)), m.group(4).zfill(5), m.group(5).replace("\u3000", "")
        if pref in PREFS and name:
            muni[code] = name
    if len(muni) < 300:
        raise SystemExit(f"市区町村が少なすぎます({len(muni)}件)。muni.js の形が変わったかもしれません")
    with open(out, "w", encoding="utf-8") as f:
        json.dump(muni, f, ensure_ascii=False, separators=(",", ":"), sort_keys=True)
    print("市区町村", len(muni), "件")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "data/muni.json")
