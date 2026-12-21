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


NOT17 = ["any", ["!", ["has", "vt_flag17"]], ["in", ["get", "vt_flag17"], ["literal", [0, 1]]]]


def z16_filter(f):
    """ズーム17以上で絵柄が切り替わる式は、ズーム16の絵柄をそのまま拡大して使う
    (17以上用の細かい道路縁などは出さず、道路を幅のある線で塗るため)"""
    if isinstance(f, list) and f and f[0] == "step" and f[1] == ["zoom"]:
        out = f[2]
        for i in range(3, len(f) - 1, 2):
            if f[i] <= 16:
                out = f[i + 1]
        if "vt_flag17" not in json.dumps(out):
            out = ["all", out, NOT17]
        return out
    return f


def main(src, dst):
    s = json.load(open(src, encoding="utf-8"))
    out = []
    for l in s["layers"]:
        sl0 = l.get("source-layer")
        if sl0 in ("RdEdg", "RdCompt", "RailTrCL") or "地下" in l["id"]:
            continue                      # 17以上だけの道路の縁取り、軌道、地下の線路は出さない
        if sl0 == "RdCL" and (l.get("minzoom") or 0) >= 11:
            continue                      # ズーム11以上の道路は下で作り直す
        if l["id"] == "水域" and l.get("maxzoom") == 17:
            del l["maxzoom"]
        if sl0 in ("RdCL", "RailCL"):     # 道路と線路はズーム16の線を太さを付けて使い続ける
            if l.get("maxzoom") == 17:
                del l["maxzoom"]
            if "filter" in l:
                l["filter"] = z16_filter(l["filter"])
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
            if "text-size" in lay:   # 文字を少し大きく(ズーム17以上で2倍になる指定は1.35倍に抑える)
                lay["text-size"] = json.loads(json.dumps(scale(lay["text-size"], 1.15)).replace('["*", 1.15, ["*", 2, ["var", "size"]]]', '["*", 1.5, ["var", "size"]]').replace('["*", 2, ["var", "size"]]', '["*", 1.3, ["var", "size"]]'))
            p["text-halo-width"] = 1.5
        out.append(l)
    # 道路(ズーム11以上): 種別で色分けし、幅は道路の幅区分から実寸に近く描く。ふち→塗りの順
    W = ["case", ["has", "vt_width"], ["get", "vt_width"], ["match", ["get", "vt_rnkwidth"],
         "3m未満", 300, "3m-5.5m未満", 450, "5.5m-13m未満", 900, "13m-19.5m未満", 1800, "19.5m以上", 2700, 900]]
    W2 = ["match", ["get", "vt_rnkwidth"], "3m未満", 700, "3m-5.5m未満", 1200, "5.5m-13m未満", 1700,
          "13m-19.5m未満", 2200, "19.5m以上", 2700, 1700]

    def width(extra):
        return ["interpolate", ["exponential", 2], ["zoom"], 11, 1 + extra / 100, 14,
                ["*", 2 ** -9, ["+", W2, extra * 4]], 23, ["+", W, extra * 30]]
    # 種別が分からない広い道(幅13m以上)も幹線として黄色にする
    kind = ["case", ["==", ["get", "vt_motorway"], 1], "m",
            ["match", ["get", "vt_rdctg"], "高速自動車国道等", "m", "国道", "n", "都道府県道", "p",
             ["match", ["get", "vt_rnkwidth"], ["13m-19.5m未満", "19.5m以上"], "n", "o"]]]
    fill = ["match", kind, "m", "#f6b26b", "n", "#ffd966", "p", "#fff1b0", "#ffffff"]
    edge = ["match", kind, "m", "#c8782c", "n", "#d4a72c", "p", "#d9c27a", "#c4c4c4"]
    flt = ["all", ["!=", ["get", "vt_rnkwidth"], "不明"],
           ["!", ["in", ["get", "vt_code"], ["literal", [2724, 2734]]]], NOT17]
    tunnel = ["in", ["get", "vt_code"], ["literal", [2704, 2714]]]
    roads = [
        {"id": "道路ふち", "type": "line", "source": "v", "source-layer": "RdCL", "minzoom": 11, "filter": flt,
         "layout": {"line-cap": "round", "line-join": "round", "line-sort-key": ["coalesce", ["get", "vt_lvorder"], 0]},
         "paint": {"line-color": edge, "line-width": width(1.5), "line-opacity": ["case", tunnel, 0.35, 1]}},
        {"id": "道路", "type": "line", "source": "v", "source-layer": "RdCL", "minzoom": 11, "filter": flt,
         "layout": {"line-cap": "round", "line-join": "round", "line-sort-key": ["coalesce", ["get", "vt_lvorder"], 0]},
         "paint": {"line-color": fill, "line-width": width(0), "line-opacity": ["case", tunnel, 0.35, 1]}},
    ]
    at = min(i for i, l in enumerate(out) if l.get("source-layer") in ("RailCL", "BldA"))
    out[at:at] = roads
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
