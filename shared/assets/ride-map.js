"use strict";

let streetRenderer;

const MAP_STYLE_URL = "https://tiles.openfreemap.org/styles/liberty";
const SATELLITE_TILE_URL =
  "https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}";
const SATELLITE_ROADS_URL =
  "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Transportation/MapServer/tile/{z}/{y}/{x}";
const SATELLITE_LABELS_URL =
  "https://server.arcgisonline.com/ArcGIS/rest/services/Reference/World_Boundaries_and_Places/MapServer/tile/{z}/{y}/{x}";

async function loadStreetRenderer() {
  const probe = document.createElement("canvas").getContext("webgl2");
  if (!probe) throw new Error("WebGL 2 is unavailable");
  probe.getExtension("WEBGL_lose_context")?.loseContext();
  await import("/assets/openfreemap/maplibre-gl-csp.js");
  maplibregl.setWorkerUrl("/assets/openfreemap/maplibre-gl-csp-worker.js");
  await import("/assets/openfreemap/leaflet-maplibre-gl.js");
}

function addSatelliteLayers(map) {
  const imagery = L.tileLayer(SATELLITE_TILE_URL, {
    maxZoom: 19,
    attribution:
      'Tiles © <a href="https://www.esri.com/">Esri</a>',
  });
  const roads = L.tileLayer(SATELLITE_ROADS_URL, {
    maxZoom: 19,
    opacity: 0.92,
  });
  const labels = L.tileLayer(SATELLITE_LABELS_URL, {
    maxZoom: 19,
    opacity: 0.95,
  });
  const group = L.layerGroup([imagery, roads, labels]).addTo(map);
  return group;
}

// Keep a street map below the remote layers, including on devices without WebGL.
// The baked tiles are Web Mercator z12, x=2958..2961 and y=1898..1901.
function addCampusMap(map) {
  const pane = map.createPane("campusMap");
  pane.style.zIndex = "190";
  pane.style.pointerEvents = "none";
  const bounds = L.latLngBounds(
    map.unproject([2958 * 256, 1898 * 256], 12),
    map.unproject([2962 * 256, 1902 * 256], 12),
  );
  // A regional street layer remains available outside the campus tile grid.
  const region = map.createPane("regionalMap");
  region.style.zIndex = "180";
  region.style.pointerEvents = "none";
  L.tileLayer("/assets/campus/{x}-{y}.svg", {
    pane: "regionalMap", bounds: [[12.38, 79.65], [13.34, 80.4]],
    minNativeZoom: 9, maxNativeZoom: 9, minZoom: 5, maxZoom: 20, noWrap: true,
  }).addTo(map);
  L.tileLayer("/assets/campus/{x}-{y}.svg", {
    pane: "campusMap",
    bounds,
    minNativeZoom: 12,
    maxNativeZoom: 12,
    minZoom: 9,
    maxZoom: 20,
    noWrap: true,
    attribution: '<a href="https://openfreemap.org/">OpenFreeMap</a> · © <a href="https://openmaptiles.org/">OpenMapTiles</a>',
  }).addTo(map);
}

function bearingDeg(a, b) {
  const toRad = Math.PI / 180;
  const lat1 = a[0] * toRad;
  const lat2 = b[0] * toRad;
  const dLon = (b[1] - a[1]) * toRad;
  const y = Math.sin(dLon) * Math.cos(lat2);
  const x =
    Math.cos(lat1) * Math.sin(lat2) -
    Math.sin(lat1) * Math.cos(lat2) * Math.cos(dLon);
  return ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360;
}

function segmentMeters(a, b) {
  const toRad = Math.PI / 180;
  const dLat = (b[0] - a[0]) * toRad;
  const dLon = (b[1] - a[1]) * toRad * Math.cos(((a[0] + b[0]) * 0.5) * toRad);
  return 6371000 * Math.hypot(dLat, dLon);
}

function routeArrows(line, spacingMeters = 1800) {
  const arrows = [];
  if (!line || line.length < 2) return arrows;
  let total = 0;
  for (let i = 0; i < line.length - 1; i++) total += segmentMeters(line[i], line[i + 1]);
  const targetCount = Math.min(10, Math.max(3, Math.floor(total / spacingMeters)));
  const step = total / (targetCount + 1);
  if (!step || !Number.isFinite(step)) return arrows;

  let nextAt = step;
  let walked = 0;
  for (let i = 0; i < line.length - 1 && arrows.length < targetCount; i++) {
    const a = line[i];
    const b = line[i + 1];
    const len = segmentMeters(a, b);
    if (len < 1) continue;
    while (walked + len >= nextAt && arrows.length < targetCount) {
      const t = (nextAt - walked) / len;
      const lat = a[0] + (b[0] - a[0]) * t;
      const lon = a[1] + (b[1] - a[1]) * t;
      arrows.push({ pos: [lat, lon], angle: bearingDeg(a, b) });
      nextAt += step;
    }
    walked += len;
  }
  return arrows;
}

// Standard encoded polyline, five decimal places. Decode only the selected line.
function decodeLine(text) {
  const pts = [], totals = [0, 0];
  let i = 0;
  while (i < text.length) {
    for (let axis = 0; axis < 2; ++axis) {
      let shift = 0, value = 0, next;
      do {
        next = text.charCodeAt(i++) - 63;
        value |= (next & 31) << shift;
        shift += 5;
      } while (next >= 32);
      totals[axis] += value & 1 ? ~(value >> 1) : value >> 1;
    }
    pts.push(totals.map(n => n / 100000));
  }
  return pts;
}
let publishedPaths;
function collegeShape(points) {
  if (typeof sjcePaths === "undefined") return;
  if (!publishedPaths) publishedPaths = Object.entries(sjcePaths).map(([key, encoded]) => ({
    stops: decodeLine(key), encoded,
  }));
  for (const route of publishedPaths) {
    if (route.stops.length !== points.length) continue;
    for (const reverse of [false, true]) {
      const match = route.stops.every((p, i) =>
        segmentMeters(p, reverse ? points.at(-1 - i) : points[i]) < 300);
      if (!match) continue;
      const [line, pins] = route.encoded.map(decodeLine);
      if (reverse) { line.reverse(); pins.reverse(); }
      return {line, stops: pins, approximate: true};
    }
  }
}

// Timetables can also be opened directly, without either portal.
function mapPrefs() {
  if (typeof devicePrefs !== "undefined") return devicePrefs;
  try { return window.localStorage; } catch { return null; }
}
const RideMap = {
  streetsEnabled(defaultValue = true) {
    const preference = mapPrefs()?.getItem("mapTiles") ?? null;
    return preference === null ? defaultValue : preference === "yes";
  },

  styleMode() {
    return mapPrefs()?.getItem("mapStyle") === "satellite" ? "satellite" : "street";
  },

  addBasemap(map, showStreets) {
    // Vehicle positions must remain visible even beside permanent stop labels.
    map.createPane("vehicles").style.zIndex = "670";
    map.attributionControl.setPrefix(false);
    map.attributionControl.addAttribution(
      '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
    );
    addCampusMap(map);
    map.attributionControl.addAttribution('<a href="https://github.com/ungalsoththu/ChennaiGTFS">UngalSoththu / ChennaiGTFS</a> · OSRM');
    if (!showStreets) return;
    let removed = false;
    let activeLayer = null;
    let generation = 0;
    let timer;
    map.once("unload", () => {
      removed = true;
      clearTimeout(timer);
    });

    const applyMode = async (mode) => {
      const request = ++generation;
      clearTimeout(timer);
      activeLayer?.remove();
      activeLayer = null;
      if (mode === "satellite") {
        // Transparent gaps in the image layer reveal the local map.
        activeLayer = addSatelliteLayers(map);
        return;
      }
      // MapLibre can insert an opaque canvas even if its style never loads.
      // Do not reveal it until it has rendered the visible street tiles.
      let streets;
      const fallback = () => {
        if (removed || request !== generation) return;
        clearTimeout(timer);
        generation++;
        activeLayer?.remove();
        activeLayer = null;
      };
      try {
        if (!streetRenderer) streetRenderer = loadStreetRenderer();
        await streetRenderer;
        if (removed || request !== generation) return;
        streets = L.maplibreGL({
          style: MAP_STYLE_URL,
          attributionControl: false,
        }).addTo(map);
        activeLayer = streets;
        const gl = streets.getMaplibreMap();
        const canvas = gl.getCanvas();
        canvas.style.visibility = "hidden";
        gl.once("idle", () => {
          if (removed || request !== generation) return;
          clearTimeout(timer);
          canvas.style.visibility = "visible";
        });
        gl.on("error", () => {
          if (!gl.isStyleLoaded() || !gl.areTilesLoaded()) fallback();
        });
        timer = setTimeout(fallback, 9000);
      } catch {
        fallback();
      }
    };

    // Compact bottom-left Satellite / Street toggle pill
    const ModeControl = L.Control.extend({
      options: { position: "bottomleft" },
      onAdd() {
        const btn = L.DomUtil.create("button", "map-mode-btn");
        btn.type = "button";
        const syncLabel = () => {
          const isSat = RideMap.styleMode() === "satellite";
          btn.textContent = isSat ? "Street map" : "Satellite";
          btn.setAttribute("aria-label", isSat ? "Switch to street map" : "Switch to satellite map");
        };
        syncLabel();
        L.DomEvent.disableClickPropagation(btn);
        L.DomEvent.on(btn, "click", (e) => {
          L.DomEvent.preventDefault(e);
          const next = RideMap.styleMode() === "satellite" ? "street" : "satellite";
          try { mapPrefs()?.setItem("mapStyle", next); } catch { /* Storage full. */ }
          syncLabel();
          applyMode(next);
        });
        return btn;
      },
    });
    new ModeControl().addTo(map);

    map.whenReady(() => {
      if (!removed) applyMode(RideMap.styleMode());
    });
  },

  drawRoad(layer, points, color = "#1a73e8", weight = 6, options = {}) {
    const borderColor = options.borderColor || "#174ea6";
    const showArrows = options.arrows !== false;
    const key = points
      .map(([lat, lon]) => lat.toFixed(6) + "," + lon.toFixed(6))
      .join(";");
    const shape = (typeof rideRoadRoutes !== "undefined" && rideRoadRoutes[key]) || collegeShape(points);
    if (!shape) {
      L.polyline(points, { color, weight: 3, dashArray: "5 9", opacity: 0.72 })
        .addTo(layer).bindTooltip("Stop order only · road path unavailable");
      return { line: points, stops: points, schematic: true };
    }
    const lineOpts = {
      interactive: false,
      lineCap: "round",
      lineJoin: "round",
    };
    // Google Maps style: bright white halo + darker border casing + solid road core
    L.polyline(shape.line, {
      ...lineOpts,
      color: "#ffffff",
      opacity: 0.92,
      weight: weight + 6,
    }).addTo(layer);
    L.polyline(shape.line, {
      ...lineOpts,
      color: borderColor,
      opacity: 0.96,
      weight: weight + 2.5,
    }).addTo(layer);
    L.polyline(shape.line, {
      ...lineOpts,
      color,
      opacity: 1,
      weight,
    }).addTo(layer);

    if (showArrows) {
      for (const arrow of routeArrows(shape.line, options.arrowSpacing || 2000)) {
        const icon = L.divIcon({
          className: "route-arrow",
          iconSize: [14, 14],
          iconAnchor: [7, 7],
          html: `<svg width="14" height="14" viewBox="0 0 14 14" style="transform:rotate(${arrow.angle.toFixed(1)}deg)"><path d="M3.2 9.4 7 4.4l3.8 5" fill="none" stroke="#ffffff" stroke-width="2.2" stroke-linecap="round" stroke-linejoin="round"/></svg>`,
        });
        L.marker(arrow.pos, { icon, interactive: false, keyboard: false }).addTo(layer);
      }
    }
    return shape;
  },
};
