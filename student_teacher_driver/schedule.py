"""SJCE's published morning services. The office owns assignments and overrides."""
import json
from pathlib import Path

SOURCE = Path(__file__).resolve().parents[1] / "shared/assets/sjce-routes.json"
CATALOG = json.loads(SOURCE.read_text(encoding="utf-8"))


def overlay(net):
    # The campus must share the existing network's terminal for combined trips.
    terminal = next((stops[-1] for stops in net["routes"].values()), "SJCE Campus")
    imported = {}
    approximate = set()
    for code, route in CATALOG["routes"].items():
        if not route["stops"] or code in net["routes"]:
            continue
        path = list(route["stops"])[:-1] + [terminal]
        if len(path) != len(set(path)):
            continue
        for stop in path:
            if stop not in net["stops"]:
                net["stops"][stop] = CATALOG["points"][stop][:]
                approximate.add(stop)
        net["routes"][code] = path
        imported[code] = route
    net["published"] = imported
    net["approximate"] = approximate
    return net


def office_config(net):
    # Never freeze a copy of the timetable into a transport-office database.
    routes = {k: v for k, v in net["routes"].items() if k not in net["published"]}
    referenced = {name for path in routes.values() for name in path}
    return {
        **{k: v for k, v in net.items() if k not in ("published", "approximate")},
        "routes": routes,
        "stops": {k: v for k, v in net["stops"].items()
                  if k in referenced or k not in net["approximate"]},
    }


def times(net, code):
    entry = net["published"].get(code)
    if not entry:
        return {}
    return {stop: value for stop, value in zip(net["routes"][code], entry["stops"].values())
            if value and stop != entry.get("check")}


def departures(net):
    return {k: next(iter(v["stops"].values())) for k, v in net["published"].items()}
