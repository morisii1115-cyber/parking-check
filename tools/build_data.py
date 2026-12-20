"""OSMの抽出ファイルから、駐車判定に使う地物を0.01度ごとのタイルJSONに分けて書き出す。
使い方: python tools/build_data.py area.osm.pbf data/t
出力: data/t/<緯度x100>_<経度x100>.json  {"j":交差点,"c":横断歩道,"b":バス停,"h":消火栓,"r":踏切,"d":車庫等の出入口}
各値は [[緯度,経度],...](小数6桁)。data/t/index.json にタイル一覧と作成日時。
"""
import json, os, sys, time, math
from collections import defaultdict

ROADS = {"trunk", "primary", "secondary", "tertiary", "unclassified", "residential",
         "living_street", "trunk_link", "primary_link", "secondary_link", "tertiary_link"}


class Collector:
    def __init__(self):
        self.pts = defaultdict(list)          # kind -> [(lat,lon)]
        self.link = defaultdict(int)          # node id -> 道路のつながり数(端=1, 途中=2)
        self.loc = {}                          # node id -> (lat,lon) 道路の節点
        self.drive_ends = []                   # (node id, lat, lon) 車路の端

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
    return c.finish()


if __name__ == "__main__":
    pts = run_osmium(sys.argv[1])
    n = write_tiles(pts, sys.argv[2])
    print("tiles:", n, {k: len(v) for k, v in pts.items()})
