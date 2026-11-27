"""D3 OpenStreetMap: Geofabrik extract, city clips and safety/accessibility tags (Doc 1 §6 D3; feeds D5, D11, D12).

  --pbf       find the India Western Zone .osm.pbf link on download.geofabrik.de/asia/india.html (the page is checked,
              not assumed) and download it to raw/osm/india-western-zone_<date>.osm.pbf (~hundreds of MB).
  --clip      osmium extract -b <bbox> per city -> raw/osm/<city>_<date>.osm.pbf (needs osmium-tool on PATH;
              routing/ needs this clip for the OTP graph, Backend Guide §11 step 1).
  --extract   safety / accessibility / landmark tags -> processed/osm_features_<city>.geojson:
              highway=street_lamp, amenity=police|hospital|clinic|taxi (auto stands)|college|university|
              place_of_worship|bus_station, railway/public_transport stations, shop (+ shop=mall, 24/7 shops), lit=yes,
              footway, kerb, wheelchair, IT parks. Uses osmium tags-filter on the city clip when osmium is available,
              else the Overpass API (raw responses saved untouched as raw/osm/<city>_overpass_<group>_<date>.json).

    python d3_osm.py --city pune --extract            # quick start (Overpass)
    python d3_osm.py --city pune --pbf --clip --extract

Licence: OpenStreetMap data (c) OpenStreetMap contributors, ODbL 1.0 - attribution required, share-alike on derived
databases. Recorded in 01_data/LICENCES.md.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

import _dl  # noqa: E402

GEOFABRIK_INDEX = "https://download.geofabrik.de/asia/india.html"
GEOFABRIK_BASE = "https://download.geofabrik.de/asia/"
OVERPASS_URLS = ("https://overpass-api.de/api/interpreter", "https://overpass.kumi.systems/api/interpreter")

KEEP_TAGS = (
    "name", "name:en", "name:mr", "name:hi", "alt_name", "old_name", "official_name", "short_name", "amenity", "shop",
    "highway", "lit", "wheelchair", "kerb", "barrier", "opening_hours", "religion", "railway", "station", "subway",
    "public_transport", "office", "landuse", "footway", "sidewalk", "surface", "taxi", "operator", "network",
)
IT_PARK_NAME = re.compile(r"\b(it park|tech ?park|infotech|software|technology park|cyber ?city|eon|phase [123]|"
                          r"magarpatta|icc|business park|sez)\b", re.I)

OVERPASS_GROUPS: dict[str, str] = {
    "pois": """
[out:json][timeout:240];
(
  node["highway"="street_lamp"]({bbox});
  nwr["amenity"~"^(police|hospital|clinic|taxi|college|university|place_of_worship|bus_station)$"]({bbox});
  nwr["railway"="station"]({bbox});
  nwr["public_transport"="station"]({bbox});
  nwr["shop"="mall"]({bbox});
  nwr["office"="it"]({bbox});
  nwr["landuse"="commercial"]["name"]({bbox});
  node["shop"]({bbox});
  node["barrier"="kerb"]({bbox});
  node["kerb"]({bbox});
  node["wheelchair"]({bbox});
);
out center tags;
""",
    "ways": """
[out:json][timeout:240];
(
  way["highway"="footway"]({bbox});
  way["lit"="yes"]({bbox});
);
out geom tags;
""",
}


# ---------------------------------------------------------------- classification (shared by D5, D11, D12)
def classify(tags: dict[str, str], geom_type: str = "Point") -> str | None:
    """One kind per OSM object, most specific first. None = not a feature we keep."""
    amenity, shop, railway = tags.get("amenity", ""), tags.get("shop", ""), tags.get("railway", "")
    name = tags.get("name", "") or tags.get("name:en", "")
    if tags.get("highway") == "street_lamp":
        return "street_lamp"
    if amenity == "police":
        return "police"
    if amenity in ("hospital", "clinic"):
        return amenity
    if amenity == "taxi":
        return "auto_stand"
    if amenity in ("college", "university"):
        return amenity
    if railway == "station" or tags.get("public_transport") == "station":
        metro = tags.get("station") == "subway" or tags.get("subway") == "yes" or "metro" in name.lower()
        return "metro_station" if metro else "rail_station"
    if amenity == "bus_station":
        return "bus_station"
    if amenity == "place_of_worship":
        return "temple" if tags.get("religion") == "hindu" else "place_of_worship"
    if shop == "mall":
        return "mall"
    if tags.get("office") == "it" or (tags.get("landuse") == "commercial" and IT_PARK_NAME.search(name)):
        return "it_park"
    if shop:
        return "shop_24h" if tags.get("opening_hours", "").strip() == "24/7" else "shop"
    if tags.get("highway") == "footway":
        return "footway"
    if tags.get("lit") == "yes" and geom_type != "Point":
        return "lit_way"
    if tags.get("barrier") == "kerb" or "kerb" in tags:
        return "kerb"
    if "wheelchair" in tags:
        return "wheelchair"
    return None


def make_feature(osm_type: str, osm_id: int, tags: dict[str, str], geometry: dict[str, Any]) -> dict[str, Any] | None:
    kind = classify(tags, geometry["type"])
    if kind is None:
        return None
    kept = {k: v for k, v in tags.items() if k in KEEP_TAGS}
    return {
        "type": "Feature",
        "geometry": geometry,
        "properties": {"kind": kind, "osm_type": osm_type, "osm_id": osm_id, "name": tags.get("name", ""),
                       "name_mr": tags.get("name:mr", ""), "name_hi": tags.get("name:hi", ""), "tags": kept},
    }


def overpass_to_features(data: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    for el in data.get("elements", []):
        tags = el.get("tags") or {}
        if el["type"] == "node":
            geom: dict[str, Any] = {"type": "Point", "coordinates": [el["lon"], el["lat"]]}
        elif "geometry" in el and el["type"] == "way":
            coords = [[p["lon"], p["lat"]] for p in el["geometry"]]
            if len(coords) < 2:
                continue
            geom = {"type": "LineString", "coordinates": coords}
        elif "center" in el:
            geom = {"type": "Point", "coordinates": [el["center"]["lon"], el["center"]["lat"]]}
        else:
            continue
        f = make_feature(el["type"], el["id"], tags, geom)
        if f:
            out.append(f)
    return out


def _centroid(geom: dict[str, Any]) -> dict[str, Any]:
    if geom["type"] in ("Point", "LineString"):
        return geom
    ring = geom["coordinates"][0] if geom["type"] == "Polygon" else geom["coordinates"][0][0]
    lon = sum(p[0] for p in ring) / len(ring)
    lat = sum(p[1] for p in ring) / len(ring)
    return {"type": "Point", "coordinates": [lon, lat]}


# ---------------------------------------------------------------- Geofabrik + osmium
def geofabrik_zone_url(zone: str = "western-zone") -> str:
    with _dl.http_client() as client:
        html = client.get(GEOFABRIK_INDEX).text
    m = re.search(rf'href="([^"]*{re.escape(zone)}-latest\.osm\.pbf)"', html)
    if not m:
        raise RuntimeError(f"no {zone}-latest.osm.pbf link on {GEOFABRIK_INDEX}; check the page by hand")
    href = m.group(1)
    return href if href.startswith("http") else GEOFABRIK_BASE + href.lstrip("/")


def download_pbf(zone: str = "western-zone") -> Path:
    url = geofabrik_zone_url(zone)
    print(f"Geofabrik link found on the page: {url}")
    return _dl.stream_download(url, _dl.raw_path("osm", f"india-{zone}", "osm.pbf"))


def osmium() -> str | None:
    return shutil.which("osmium")


DOCKER_OSMIUM_IMAGE = "debian:bookworm-slim"  # official image; osmium-tool from the Debian repository


def clip_city(zone_pbf: Path, city: str) -> Path | None:
    """osmium extract -b <bbox> -> raw/osm/<city>_<date>.osm.pbf (never overwritten).

    Uses the osmium CLI when it is on PATH, else runs osmium-tool in an official Debian container (needs Docker)."""
    out = _dl.raw_path("osm", city, "osm.pbf")
    if out.exists():
        return out
    bbox = ",".join(str(x) for x in _dl.CITY_BBOX[city])
    exe = osmium()
    if exe:
        subprocess.run([exe, "extract", "-b", bbox, "-s", "smart", str(zone_pbf), "-o", str(out)], check=True)
        return out
    docker = shutil.which("docker")
    if not docker:
        print("osmium not found and no Docker: install osmium-tool (conda install -c conda-forge osmium-tool, or "
              "WSL/apt) to clip")
        return None
    osm_dir = zone_pbf.parent.resolve()
    tmp_name = out.name + ".part"
    script = (f"apt-get update -qq >/dev/null && apt-get install -y -qq osmium-tool >/dev/null && "
              f"osmium extract -b {bbox} -s smart /data/{zone_pbf.name} -o /data/{tmp_name} -f pbf --overwrite")
    print(f"osmium not on PATH: clipping {city} in {DOCKER_OSMIUM_IMAGE} (apt osmium-tool)")
    subprocess.run([docker, "run", "--rm", "-v", f"{osm_dir}:/data", DOCKER_OSMIUM_IMAGE, "sh", "-c", script],
                   check=True)
    (osm_dir / tmp_name).replace(out)
    return out


def extract_with_osmium(city_pbf: Path) -> list[dict[str, Any]]:
    exe = osmium()
    assert exe
    tmp = city_pbf.with_name(city_pbf.stem + ".filtered.osm.pbf")
    exp = city_pbf.with_name(city_pbf.stem + ".filtered.geojsonseq")
    filters = ["n/highway=street_lamp",
               "nwr/amenity=police,hospital,clinic,taxi,college,university,place_of_worship,bus_station",
               "nwr/railway=station", "nwr/public_transport=station", "nwr/shop", "nwr/office=it",
               "nwr/landuse=commercial", "w/highway=footway", "w/lit=yes", "n/barrier=kerb", "n/kerb", "n/wheelchair"]
    subprocess.run([exe, "tags-filter", str(city_pbf), *filters, "-o", str(tmp), "--overwrite"], check=True)
    subprocess.run([exe, "export", str(tmp), "-f", "geojsonseq", "-o", str(exp), "--overwrite",
                    "-a", "type,id"], check=True)
    feats = []
    for line in exp.read_text(encoding="utf-8").splitlines():
        line = line.strip().lstrip("\x1e")
        if not line:
            continue
        f = json.loads(line)
        props = f.get("properties", {})
        tags = {k: str(v) for k, v in props.items() if not k.startswith("@")}
        feat = make_feature(props.get("@type", "node"), int(props.get("@id", 0)), tags, _centroid(f["geometry"]))
        if feat:
            feats.append(feat)
    tmp.unlink(missing_ok=True)
    exp.unlink(missing_ok=True)
    return feats


# ---------------------------------------------------------------- pyosmium (reads the local .osm.pbf, no CLI needed)
FILTER_KEYS = ("highway", "amenity", "railway", "public_transport", "shop", "office", "landuse", "barrier", "kerb",
               "wheelchair", "lit")


def extract_with_pyosmium(pbf: Path, city: str) -> list[dict[str, Any]]:
    """Scan a zone or city .osm.pbf with pyosmium (pip install osmium); keep tagged nodes and ways in the city bbox.

    Closed ways (campuses, malls) become their centroid; footway / lit ways stay linestrings. Multipolygon relations
    are skipped (a few large campuses; their gates/buildings are usually tagged as nodes or ways too)."""
    import osmium

    min_lon, min_lat, max_lon, max_lat = _dl.CITY_BBOX[city]
    feats: list[dict[str, Any]] = []

    def inside(lat: float, lon: float) -> bool:
        return min_lat <= lat <= max_lat and min_lon <= lon <= max_lon

    def wanted(tags: Any) -> dict[str, str] | None:
        if not any(k in tags for k in FILTER_KEYS):
            return None
        d = {t.k: t.v for t in tags}
        return d if classify(d, "LineString") or classify(d, "Point") else None

    class Handler(osmium.SimpleHandler):  # type: ignore[misc]
        def node(self, n: Any) -> None:
            if not n.tags or not n.location.valid() or not inside(n.location.lat, n.location.lon):
                return
            d = wanted(n.tags)
            if d:
                f = make_feature("node", n.id, d, {"type": "Point", "coordinates": [n.location.lon, n.location.lat]})
                if f:
                    feats.append(f)

        def way(self, w: Any) -> None:
            d = wanted(w.tags)
            if not d:
                return
            try:
                coords = [[nd.location.lon, nd.location.lat] for nd in w.nodes if nd.location.valid()]
            except osmium.InvalidLocationError:
                return
            if len(coords) < 2 or not any(inside(lat, lon) for lon, lat in coords):
                return
            linear = d.get("highway") == "footway" or (d.get("lit") == "yes" and "highway" in d)
            if linear:
                geom: dict[str, Any] = {"type": "LineString", "coordinates": coords}
            else:
                geom = {"type": "Point", "coordinates": [sum(c[0] for c in coords) / len(coords),
                                                         sum(c[1] for c in coords) / len(coords)]}
            f = make_feature("way", w.id, d, geom)
            if f:
                feats.append(f)

    Handler().apply_file(str(pbf), locations=True, idx="flex_mem")
    return feats


def pyosmium_available() -> bool:
    try:
        import osmium  # noqa: F401
    except ImportError:
        return False
    return True


# ---------------------------------------------------------------- Overpass
def overpass_bbox(city: str) -> str:
    min_lon, min_lat, max_lon, max_lat = _dl.CITY_BBOX[city]
    return f"{min_lat},{min_lon},{max_lat},{max_lon}"


def overpass_post(query: str, attempts: int = 4) -> bytes:
    """POST to Overpass with backoff, trying the public mirror when the main instance is overloaded (429/5xx)."""
    import time

    import httpx

    last: Exception | None = None
    for i in range(attempts):
        url = OVERPASS_URLS[i % len(OVERPASS_URLS)]
        try:
            with _dl.http_client(timeout=300) as client:
                r = client.post(url, data={"data": query})
            if r.status_code == 200 and r.content.lstrip().startswith(b"{"):
                return bytes(r.content)
            last = RuntimeError(f"{url}: HTTP {r.status_code}")
        except httpx.HTTPError as exc:
            last = exc
        wait = 15 * (i + 1)
        print(f"  overpass attempt {i + 1} failed ({last}); retrying in {wait}s")
        time.sleep(wait)
    raise RuntimeError(f"Overpass unavailable after {attempts} attempts: {last}")


def extract_with_overpass(city: str, groups: list[str]) -> list[dict[str, Any]]:
    feats: list[dict[str, Any]] = []
    for group in groups:
        raw = _dl.raw_path("osm", f"{city}_overpass_{group}", "json")
        if not raw.exists():
            query = OVERPASS_GROUPS[group].replace("{bbox}", overpass_bbox(city))
            _dl.save_raw(raw, overpass_post(query))
        data = json.loads(raw.read_text(encoding="utf-8"))
        got = overpass_to_features(data)
        print(f"  overpass {group}: {len(data.get('elements', []))} elements -> {len(got)} features")
        feats += got
    return feats


def write_features(city: str, feats: list[dict[str, Any]]) -> Path:
    bbox = _dl.CITY_BBOX[city]
    kept = []
    for f in feats:
        lon, lat = (f["geometry"]["coordinates"] if f["geometry"]["type"] == "Point"
                    else f["geometry"]["coordinates"][0])
        if _dl.in_bbox(lat, lon, bbox):
            kept.append(f)
    out = _dl.PROCESSED / f"osm_features_{city}.geojson"
    _dl.write_json(out, {"type": "FeatureCollection",
                         "metadata": {"city": city, "source": "OpenStreetMap", "licence": "ODbL 1.0",
                                      "attribution": "(c) OpenStreetMap contributors", "built": _dl.today()},
                         "features": kept})
    counts: dict[str, int] = {}
    for f in kept:
        counts[f["properties"]["kind"]] = counts.get(f["properties"]["kind"], 0) + 1
    print(f"{out}: {len(kept)} features " + ", ".join(f"{k}={v}" for k, v in sorted(counts.items())))
    return out


def main(argv: list[str] | None = None) -> int:
    _dl.setup_logging()
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--city", default="pune", choices=list(_dl.CITY_BBOX))
    ap.add_argument("--pbf", action="store_true")
    ap.add_argument("--clip", action="store_true")
    ap.add_argument("--extract", action="store_true")
    ap.add_argument("--groups", default="pois,ways", help="Overpass groups (pois,ways)")
    ap.add_argument("--engine", default="auto", choices=["auto", "osmium", "pyosmium", "overpass"],
                    help="auto: osmium CLI on the city clip, else pyosmium on the local .osm.pbf, else Overpass")
    args = ap.parse_args(argv)
    if not (args.pbf or args.clip or args.extract):
        args.extract = True
    zone_pbf = _dl.latest_raw("osm", "india-western-zone", "osm.pbf")
    if args.pbf:
        zone_pbf = download_pbf()
    city_pbf = _dl.latest_raw("osm", args.city, "osm.pbf")
    if args.clip:
        if not zone_pbf:
            print("no zone .osm.pbf in raw/osm/: run with --pbf first")
            return 1
        city_pbf = clip_city(zone_pbf, args.city) or city_pbf
    if args.extract:
        engine = args.engine
        if engine == "auto":
            engine = ("osmium" if city_pbf and osmium() else
                      "pyosmium" if (city_pbf or zone_pbf) and pyosmium_available() else "overpass")
        print(f"extracting {args.city} tags with {engine}")
        if engine == "osmium":
            assert city_pbf, "osmium engine needs the city clip (--clip)"
            feats = extract_with_osmium(city_pbf)
        elif engine == "pyosmium":
            src = city_pbf or zone_pbf
            assert src, "pyosmium engine needs a .osm.pbf in raw/osm (--pbf)"
            feats = extract_with_pyosmium(src, args.city)
        else:
            feats = extract_with_overpass(args.city, [g for g in args.groups.split(",") if g])
        write_features(args.city, feats)
    return 0


if __name__ == "__main__":
    sys.exit(main())
