"""OSMの抽出ファイルから、駐車判定に使う地物を0.01度ごとのタイルJSONに分けて書き出す。
使い方: python tools/build_data.py area.osm.pbf data/t
出力: data/t/<緯度x100>_<経度x100>.json  {"j":交差点,"c":横断歩道,"b":バス停,"h":消火栓,"r":踏切,"d":車庫等の出入口}
各値は [[緯度,経度],...](小数6桁)。data/t/index.json にタイル一覧と作成日時。
3つ目の引数(例 data/w)を付けると、道路の線も同じタイル名で書き出す。
道路は {"v":2,"l":[[種類,幅dm,車線,一方通行, y0,x0,dy1,dx1,...],...]}。座標は整数列(タイルの南西端からの1e-5度単位、2点目以降は差分)。
トンネルと私道(access=private/no)は入れない。
"""
import json, os, re, sys, time, math
from collections import defaultdict

ROADS = {"trunk", "primary", "secondary", "tertiary", "unclassified", "residential",
         "living_street", "trunk_link", "primary_link", "secondary_link", "tertiary_link"}


CLS = {"trunk": 1, "primary": 2, "secondary": 3, "tertiary": 4, "unclassified": 5,
       "residential": 6, "living_street": 7}


def road_meta(tags):
    """[道路の種類, 幅(0.1m単位、不明0), 車線数(不明0), 一方通行1]"""
    hw = tags.get("highway", "")
    cls = CLS.get(hw, 8 if hw.endswith("_link") else 0)
    w = 0
    m = re.match(r"\s*([0-9]+(?:\.[0-9]+)?)\s*(m)?\s*$", tags.get("width", ""))
    if m:
        w = min(999, round(float(m.group(1)) * 10))
    try:
        lanes = min(9, int(tags.get("lanes", "0").split(";")[0]))
    except ValueError:
        lanes = 0
    one = 1 if tags.get("oneway") in ("yes", "1", "-1") else 0
    return [cls, w, lanes, one]


class Collector:
    def __init__(self):
        self.pts = defaultdict(list)          # kind -> [(lat,lon)]
        self.link = defaultdict(int)          # node id -> 道路のつながり数(端=1, 途中=2)
        self.loc = {}                          # node id -> (lat,lon) 道路の節点
        self.drive_ends = []                   # (node id, lat, lon) 車路の端
        self.lines = []                        # [(lat,lon),...] 道路の線

    def node(self, nid, tags, lat, lon):
        hw = tags.get("highway")
        if (hw == "crossing" and tags.get("crossing") not in ("unmarked", "no", "informal")) or tags.get("crossing") in ("marked", "zebra", "traffic_signals", "uncontrolled"):
            self.pts["c"].append((lat, lon))
        if hw == "bus_stop":
            self.pts["b"].append((lat, lon))
        if tags.get("emergency") == "fire_hydrant":
            self.pts["h"].append((lat, lon))
        if tags.get("railway") == "level_crossing":
            self.pts["r"].append((lat, lon))

    def way(self, tags, nodes):
        """nodes: [(id, lat, lon)]  lat/lonは不明ならNone"""
        hw = tags.get("highway")
        if hw in ROADS and len(nodes) >= 2:
            last = len(nodes) - 1
            for i, (nid, lat, lon) in enumerate(nodes):
                self.link[nid] += 1 if i in (0, last) else 2
                if lat is not None:
                    self.loc[nid] = (lat, lon)
            if tags.get("tunnel") in (None, "no") and tags.get("access") not in ("private", "no") and tags.get("area") != "yes":
                pts = [(lat, lon) for _, lat, lon in nodes if lat is not None]
                if len(pts) >= 2:
                    self.lines.append((road_meta(tags), pts))
        elif hw == "service" and tags.get("service") in ("driveway", "parking_aisle") and len(nodes) >= 2:
            for nid, lat, lon in (nodes[0], nodes[-1]):
                if lat is not None:
                    self.drive_ends.append((nid, lat, lon))

    def finish(self):
        for nid, n in self.link.items():
            if n >= 3 and nid in self.loc:
                self.pts["j"].append(self.loc[nid])
        for nid, lat, lon in self.drive_ends:
            if nid in self.link:
                self.pts["d"].append((lat, lon))
        return self.pts


def tile_key(lat, lon):
    return f"{math.floor(lat * 100)}_{math.floor(lon * 100)}"


def write_tiles(pts, out):
    os.makedirs(out, exist_ok=True)
    tiles = defaultdict(lambda: defaultdict(list))
    for kind, arr in pts.items():
        seen = set()
        for lat, lon in arr:
            p = (round(lat, 6), round(lon, 6))
            if p in seen:
                continue
            seen.add(p)
            tiles[tile_key(*p)][kind].append(list(p))
    for name in os.listdir(out):
        if name.endswith(".json"):
            os.remove(os.path.join(out, name))
    for key, kinds in tiles.items():
        with open(os.path.join(out, key + ".json"), "w") as f:
            json.dump(kinds, f, separators=(",", ":"))
    with open(os.path.join(out, "index.json"), "w") as f:
        json.dump({"built": time.strftime("%Y-%m-%d"), "tiles": sorted(tiles)}, f, separators=(",", ":"))
    return len(tiles)


def simplify(pts, tol=1.5e-5):
    """Douglas-Peucker(度のまま、約1.5m)"""
    if len(pts) < 3:
        return pts
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    k = math.cos(math.radians(pts[0][0]))
    while stack:
        a, b = stack.pop()
        (y1, x1), (y2, x2) = pts[a], pts[b]
        dx, dy = (x2 - x1) * k, y2 - y1
        L = math.hypot(dx, dy) or 1e-12
        best, bi = 0, -1
        for i in range(a + 1, b):
            y, x = pts[i]
            d = abs((x - x1) * k * dy - (y - y1) * dx) / L
            if d > best:
                best, bi = d, i
        if best > tol:
            keep[bi] = True
            stack += [(a, bi), (bi, b)]
    return [p for p, f in zip(pts, keep) if f]


def write_roads(lines, out):
    os.makedirs(out, exist_ok=True)
    tiles = defaultdict(list)

    def emit(key, piece, meta):
        la0, lo0 = (int(v) / 100 for v in key.split("_"))
        enc, py, px = [], None, None
        for lat, lon in piece:
            y, x = round((lat - la0) * 1e5), round((lon - lo0) * 1e5)
            enc += [y, x] if py is None else [y - py, x - px]
            py, px = y, x
        tiles[key].append(meta + enc)

    for meta, pts in lines:
        pts = simplify(pts)
        piece, key = [pts[0]], tile_key(*pts[0])
        for p in pts[1:]:
            piece.append(p)
            k2 = tile_key(*p)
            if k2 != key:               # タイルをまたぐ線は両方のタイルに入れる
                emit(key, piece, meta)
                piece, key = [piece[-2], p], k2
        if len(piece) >= 2:
            emit(key, piece, meta)
    for name in os.listdir(out):
        if name.endswith(".json"):
            os.remove(os.path.join(out, name))
    for key, arr in tiles.items():
        with open(os.path.join(out, key + ".json"), "w") as f:
            json.dump({"v": 2, "l": arr}, f, separators=(",", ":"))
    with open(os.path.join(out, "index.json"), "w") as f:
        json.dump({"built": time.strftime("%Y-%m-%d"), "v": 2, "tiles": sorted(tiles)}, f, separators=(",", ":"))
    return len(tiles)


def run_osmium(path):
    import osmium

    c = Collector()

    class H(osmium.SimpleHandler):
        def node(self, n):
            if len(n.tags):
                c.node(n.id, dict(n.tags), n.location.lat, n.location.lon)

        def way(self, w):
            hw = w.tags.get("highway")
            if not hw:
                return
            nodes = []
            for nd in w.nodes:
                ok = nd.location.valid()
                nodes.append((nd.ref, nd.location.lat if ok else None, nd.location.lon if ok else None))
            c.way(dict(w.tags), nodes)

    H().apply_file(path, locations=True)
    pts = c.finish()
    return pts, c.lines


if __name__ == "__main__":
    pts, lines = run_osmium(sys.argv[1])
    n = write_tiles(pts, sys.argv[2])
    print("tiles:", n, {k: len(v) for k, v in pts.items()})
    if len(sys.argv) > 3:
        print("road tiles:", write_roads(lines, sys.argv[3]), "lines:", len(lines))
