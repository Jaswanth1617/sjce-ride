"""Build approximate road previews from public stops only. No GPS traces are used.

Run python -m shared.build_schedule_paths /path/to/cached/osrm/responses
Each file is the OSRM route JSON named by service code (e.g. E11), requested
as driving, overview=full, geometries=geojson in printed stop order.
"""
import json
import sys
from pathlib import Path
from student_teacher_driver.schedule import CATALOG, SOURCE


def simplify(line, tolerance=0.00011):
    # Douglas-Peucker, roughly 12 metres at Chennai's latitude.
    if len(line) <= 2:
        return line
    a, b = line[0], line[-1]
    dx, dy = b[0]-a[0], b[1]-a[1]
    norm = dx*dx + dy*dy or 1
    far, index = 0, None
    for i, (x, y) in enumerate(line[1:-1], 1):
        x, y = x-a[0], y-a[1]
        t = min(1, max(0, (dx*x + dy*y)/norm))
        d = (x-t*dx)**2 + (y-t*dy)**2
        if d > far:
            far, index = d, i
    if far < tolerance**2:
        return [a, b]
    return simplify(line[:index+1], tolerance)[:-1] + simplify(line[index:], tolerance)


def encode(line):
    previous = [0, 0]
    chars = []
    for point in line:
        for i, value in enumerate(point):
            v = round(value * 100000)
            step = v - previous[i]
            previous[i] = v
            n = step * 2 if step >= 0 else -2 * step - 1
            while n >= 32:
                chars.append(chr(95 + (n & 31)))
                n >>= 5
            chars.append(chr(63+n))
    return "".join(chars)


def build(folder):
    paths = {}
    for code, item in CATALOG["routes"].items():
        if not item["stops"]:
            continue
        result = json.loads((folder/code).read_text())
        points = [CATALOG["points"][s] for s in item["stops"]]
        if result["code"] != "Ok" or len(result["waypoints"]) != len(points):
            raise ValueError(code)
        line = [p[::-1] for p in result["routes"][0]["geometry"]["coordinates"]]
        pins = [p["location"][::-1] for p in result["waypoints"]]
        paths[encode(points)] = [encode(simplify(line)), encode(pins)]
    target = SOURCE.with_name("sjce-paths.js")
    target.write_text("// OSRM driving estimates · © OpenStreetMap contributors, ODbL\n"
                      + "const sjcePaths = " + json.dumps(paths, indent=1) + ";\n")


if __name__ == "__main__":
    build(Path(sys.argv[1]))
