"""国土地理院最適化ベクトルタイルの標準スタイル(gsi-cyberjapan/optimal_bvmap の style/std.json)を、
道路・建物・文字が見やすい配色に加工して styles/gsi.json を作る。
使い方: python tools/make_gsi_style.py std.json styles/gsi.json
出典: 国土地理院最適化ベクトルタイル(加工して作成)"""
import json, re, sys

# (レイヤーの種類, 元の色) -> 新しい色。透明度は元の値を残す
ROAD = {
    (100, 195, 115): (240, 156, 72),    # 高速道路: 緑 -> 橙
    (235, 130, 120): (255, 207, 90),    # 国道: 赤 -> 黄
    (255, 255, 0): (255, 236, 160),     # 都道府県道: 黄 -> 薄い黄
    (173, 173, 173): (196, 196, 196),   # 一般道のふち
    (100, 100, 100): (150, 150, 150),   # 細い道・ふち
    (0, 0, 0): (196, 120, 50),          # 高速道路のふち
}
LAND = (243, 241, 236)
WATER = (160, 205, 240)
BLD = (222, 218, 211)
BLD_EDGE = (200, 194, 186)


def recolor(val, table):
    def sub(m):
        r, g, b, a = [x.strip() for x in m.group(1).split(",")]
        key = (int(r), int(g), int(b))
        if key in table:
            r, g, b = table[key]
        return f"rgba({r},{g},{b},{a})"
    return json.loads(re.sub(r"rgba\(([^)]*)\)", sub, json.dumps(val)))


def scale(e, k):
    """ズーム式の出力値だけを k 倍する(ズーム式は式の一番外側に置く決まりがあるため)"""
    if isinstance(e, (int, float)):
        return round(e * k, 2)
    if isinstance(e, list) and e:
        if e[0] == "interpolate":
            return e[:3] + [v if i % 2 == 0 else scale(v, k) for i, v in enumerate(e[3:])]
        if e[0] == "step":
            return e[:2] + [scale(e[2], k)] + [v if i % 2 == 0 else scale(v, k) for i, v in enumerate(e[3:])]
        if e[0] == "let":
            return e[:-1] + [scale(e[-1], k)]
        if e[0] in ("match", "case"):
            return e
        return ["*", k, e]
    return e


def main(src, dst):
    s = json.load(open(src, encoding="utf-8"))
    out = []
    for l in s["layers"]:
        sl, p = l.get("source-layer"), l.get("paint", {})
        if l["type"] == "background" or sl == "AdmArea":
            tb = {(255, 255, 255): LAND, (190, 210, 255): WATER}
            for k in list(p):
                if "color" in k:
                    p[k] = recolor(p[k], tb)
        elif sl in ("WA", "RvrCL"):
            for k in list(p):
                if "color" in k:
                    p[k] = recolor(p[k], {(190, 210, 255): WATER})
        elif sl == "RdCL":
            for k in list(p):
                if "color" in k:
                    p[k] = recolor(p[k], ROAD)
        elif sl in ("BldA", "StrctArea"):
            if l["type"] == "fill":
                p["fill-color"] = "rgba(%d,%d,%d,1)" % BLD
            elif l["type"] == "line":
                p["line-color"] = "rgba(%d,%d,%d,1)" % BLD_EDGE
                p["line-width"] = 0.6
        elif sl == "Anno" and l["type"] == "symbol":
            lay = l.setdefault("layout", {})
            if "text-size" in lay:   # 文字を少し大きく
                lay["text-size"] = scale(lay["text-size"], 1.15)
            p["text-halo-width"] = 1.5
        out.append(l)
    # 建物を立体に(高さのデータはないので、建物の種類でおおよその高さを決めた見た目だけ)
    idx = max(i for i, l in enumerate(out) if l.get("source-layer") == "BldA") + 1
    out.insert(idx, {
        "id": "建物の立体", "type": "fill-extrusion", "source": "v", "source-layer": "BldA", "minzoom": 15,
        "paint": {
            "fill-extrusion-color": "rgba(%d,%d,%d,1)" % BLD,
            "fill-extrusion-height": ["match", ["get", "vt_code"], 3101, 7, 3102, 18, 3103, 45, 3111, 4, 3112, 6, 5],
            "fill-extrusion-opacity": ["interpolate", ["linear"], ["zoom"], 15, 0, 16, 0.8],
        },
    })
    s["layers"] = out
    s["name"] = "地理院ベース(見やすい配色)"
    s["sources"]["v"]["attribution"] = "国土地理院最適化ベクトルタイルを加工して作成"
    json.dump(s, open(dst, "w", encoding="utf-8"), ensure_ascii=False, separators=(",", ":"))
    print("layers:", len(out), "->", dst)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
