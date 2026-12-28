"use strict";

let streetRenderer;

const MAP_STYLE_URL = "https://tiles.openfreemap.org/styles/liberty";
const FALLBACK_TILE_URL =
  "https://{s}.basemaps.cartocdn.com/rastertiles/voyager/{z}/{x}/{y}{r}.png";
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

function addFallbackTiles(map) {
  return L.tileLayer(FALLBACK_TILE_URL, {
    maxZoom: 20,
    subdomains: "abcd",
    attribution:
      '© <a href="https://carto.com/attributions">CARTO</a>',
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

const RideMap = {
  streetsEnabled(defaultValue = true) {
    const preference = localStorage.getItem("mapTiles");
    return preference === null ? defaultValue : preference === "yes";
  },

  styleMode() {
    return localStorage.getItem("mapStyle") === "street" ? "street" : "satellite";
  },

  addBasemap(map, showStreets) {
    map.attributionControl.addAttribution(
      '© <a href="https://www.openstreetmap.org/copyright">OpenStreetMap contributors</a>',
    );
    if (!showStreets) return;
    let removed = false;
    let activeLayer = null;
    let activeMode = RideMap.styleMode();
    map.once("unload", () => { removed = true; });

    const clearLayer = () => {
      if (activeLayer) {
        activeLayer.remove();
        activeLayer = null;
      }
    };

    const applyMode = async (mode) => {
      activeMode = mode;
      clearLayer();
      if (mode === "satellite") {
        activeLayer = addSatelliteLayers(map);
        return;
      }
      let fellBack = false;
      try {
        streetRenderer ??= loadStreetRenderer();
        await streetRenderer;
        if (removed || activeMode !== "street") return;
        const streets = L.maplibreGL({
          style: MAP_STYLE_URL,
          attributionControl: false,
        }).addTo(map);
        activeLayer = streets;
        map.attributionControl.addAttribution(
          '<a href="https://openfreemap.org/">OpenFreeMap</a> · © <a href="https://openmaptiles.org/">OpenMapTiles</a>',
        );
        const gl = streets.getMaplibreMap();
        gl.on("error", () => {
          if (!removed && activeMode === "street" && !fellBack && !gl.isStyleLoaded()) {
            fellBack = true;
            streets.remove();
            activeLayer = addFallbackTiles(map);
          }
        });
      } catch {
        if (!removed && activeMode === "street" && !fellBack) {
          fellBack = true;
          activeLayer = addFallbackTiles(map);
        }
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
          localStorage.setItem("mapStyle", next);
          syncLabel();
          applyMode(next);
        });
        return btn;
      },
    });
    new ModeControl().addTo(map);

    map.whenReady(() => {
      if (!removed) applyMode(activeMode);
    });
  },

  drawRoad(layer, points, color = "#1a73e8", weight = 6, options = {}) {
    const borderColor = options.borderColor || "#174ea6";
    const showArrows = options.arrows !== false;
    const key = points
      .map(([lat, lon]) => lat.toFixed(6) + "," + lon.toFixed(6))
      .join(";");
    const shape = rideRoadRoutes[key];
    if (!shape) {
      L.layerGroup([], { attribution: "Road preview unavailable" }).addTo(layer);
      return { line: [], stops: points };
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
