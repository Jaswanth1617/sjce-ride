"""Render the SJCE area for clients without external tile access.

Run with python -m shared.build_campus_map (build-only dependency:
mapbox-vector-tile==2.3.0). Optional argument: a directory of X-Y.pbf tiles.
"""
import gzip
import json
import sys
from pathlib import Path
from urllib.request import urlopen
from xml.sax.saxutils import escape

import mapbox_vector_tile

TARGET = Path(__file__).parent / "assets" / "campus"
EXTENT = 4096
ROAD_STYLES = [
    ("minor", 14, "#fff"),
    ("rail", 20, "#afb9c6"),
    ("tertiary", 24, "#fff"),
    ("secondary", 29, "#fff"),
    ("primary", 34, "#ffce71"),
    ("trunk", 41, "#ffbb68"),
    ("motorway", 42, "#ffaa60"),
]


def paths(geometry, tolerance):
    if geometry.geom_type.startswith("Multi"):
        for part in geometry.geoms:
            yield from paths(part, tolerance)
    elif geometry.geom_type == "Polygon":
        for ring in [geometry.exterior, *geometry.interiors]:
            yield from paths(ring, tolerance)
    elif geometry.geom_type in ("LineString", "LinearRing"):
        coords = geometry.simplify(tolerance).coords
        yield "M" + " ".join(f"{round(x)},{round(y)}" for x, y in coords)


def tile(raw):
    from shapely.geometry import shape

    layers = mapbox_vector_tile.decode(raw, default_options={"y_coord_down": True})
    svg = [
        '<svg xmlns="http://www.w3.org/2000/svg" width="512" height="512" viewBox="0 0 4096 4096">',
        '<!-- OpenFreeMap © OpenMapTiles. Data © OpenStreetMap contributors, ODbL. -->',
        '<rect width="4096" height="4096" fill="#f0efe9"/>',
    ]

    def features(layer):
        return layers.get(layer, {}).get("features", [])

    def draw(layer, style, classes=None, tolerance=5):
        parts = []
        for feature in features(layer):
            if classes and feature["properties"].get("class") not in classes:
                continue
            parts.extend(paths(shape(feature["geometry"]), tolerance))
        if parts:
            svg.append(f'<path {style} d="{"".join(parts)}"/>')

    draw("landuse", 'fill="#e3e5eb"', {"commercial", "industrial", "railway"})
    draw("landuse", 'fill="#efe3d4"', {"college", "university", "school", "education"})
    draw("landcover", 'fill="#cde6ca" fill-rule="evenodd"')
    draw("park", 'fill="#b9dfbe" fill-rule="evenodd"')
    draw("water", 'fill="#a9d9f5" fill-rule="evenodd"')
    draw("waterway", 'stroke="#95d1ef" fill="none" stroke-width="13"')
    svg.append('<g stroke-linecap="round" stroke-linejoin="round" fill="none">')
    for road, width, color in ROAD_STYLES:
        dash = ' stroke-dasharray="38 22"' if road == "rail" else ""
        draw("transportation", f'stroke="{color}" stroke-width="{width}"{dash}',
             {road, road + "_link"}, 4)
    svg.append('</g>')
    svg.append('<g font-family="Arial,sans-serif" font-size="154" font-weight="600" '
               'text-anchor="middle" fill="#536579" stroke="#fff" stroke-width="36" paint-order="stroke">')
    placed = []
    for feature in features("place"):
        props = feature["properties"]
        label = props.get("name:en") or props.get("name")
        if not label or len(label) > 22 or feature["geometry"]["type"] != "Point":
            continue
        x, y = map(round, feature["geometry"]["coordinates"])
        half = len(label) * 47 + 55
        if not (half < x < EXTENT - half and 200 < y < EXTENT - 120):
            continue
        if any(abs(y - b) < 465 and abs(x - a) < half + w + 170 for a,b,w in placed):
            continue
        placed.append((x, y, half))
        svg.append(f'<text x="{x}" y="{y}">{escape(label)}</text>')
    return "\n".join(svg + ["</g></svg>"])


if __name__ == "__main__":
    TARGET.mkdir(exist_ok=True)
    cache = Path(sys.argv[1]) if len(sys.argv) > 1 else None
    if not cache:
        with urlopen("https://tiles.openfreemap.org/planet", timeout=30) as stream:
            template = json.load(stream)["tiles"][0]
    for x in range(2958, 2962):
        for y in range(1898, 1902):
            if cache:
                data = (cache / f"{x}-{y}.pbf").read_bytes()
            else:
                with urlopen(template.format(z=12, x=x, y=y), timeout=30) as stream:
                    data = stream.read()
            if data.startswith(b"\x1f\x8b"):
                data = gzip.decompress(data)
            (TARGET / f"{x}-{y}.svg").write_text(tile(data), encoding="utf-8")
