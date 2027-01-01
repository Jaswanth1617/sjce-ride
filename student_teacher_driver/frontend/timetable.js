"use strict";
const byId = id => document.getElementById(id);
const services = byId("services"), search = byId("filter");
const clock = value => value ? value.slice(1) + " AM" : "Unlisted";
const normalized = s => s.toLowerCase().replace(/[^a-z0-9]/g, "");
let map, layer, bounds, catalog, selected;

const params = new URLSearchParams(location.search);
const from = params.get("from");
let tab;
try { tab = window.sessionStorage; } catch { /* Public timetable still works. */ }
const adminView = tab?.adminToken && ["admin", "fleet"].includes(from);
if (adminView) {
  const back = from === "fleet" ? "/admin#fleet" : "/admin#dashboard";
  byId("access").href = document.querySelector(".brand").href = back;
  byId("access").textContent = from === "fleet" ? "Back to fleet" : "Back to admin";
} else if (tab?.token) {
  byId("access").href = "/views/home.html";
  byId("access").textContent = "My ride";
}
const expand = byId("expand");
function revealSelected() {
  const active = services.querySelector('[aria-pressed="true"]');
  if (!active) return;
  const box = services.getBoundingClientRect(), item = active.getBoundingClientRect();
  services.scrollTop += item.top - box.top - 75;
  services.scrollLeft += item.left - box.left - 12;
}
function setExpanded(open) {
  services.classList.toggle("expanded", open);
  expand.setAttribute("aria-expanded", String(open));
  expand.textContent = open ? "Collapse" : search.value ? "Show matches" : "Show all";
  revealSelected();
}
expand.onclick = () => setExpanded(!services.classList.contains("expanded"));
function list(autoSelect = true) {
  const q = normalized(search.value);
  const matches = Object.entries(catalog.routes).filter(([id, item]) =>
    [id, item.origin, ...Object.keys(item.stops).slice(0,-1)].some(s =>
      normalized(s).startsWith(q) || s.split(/[^a-z0-9]+/i).some(w => normalized(w).startsWith(q))));
  services.replaceChildren();
  byId("count").textContent = matches.length ? matches.length + (matches.length === 1 ? " route" : " routes") : "No matches. Try a different stop or code.";
  for (const [id, item] of matches) {
    const button = document.createElement("button"), badge = document.createElement("strong");
    badge.textContent = id;
    button.append(badge, item.origin);
    button.dataset.route = id;
    button.setAttribute("aria-pressed", String(selected === id));
    button.onclick = () => {
      show(id);
      if (services.classList.contains("expanded")) setExpanded(false);
    };
    services.append(button);
  }
  expand.hidden = matches.length < 2;
  if (!matches.length) byId("summary-panel").hidden = true;
  else if (autoSelect) {
    const next = matches.some(([id]) => id === selected) ? selected : matches[0][0];
    if (next !== selected || byId("summary-panel").hidden) show(next);
  }
  setExpanded(!expand.hidden && services.classList.contains("expanded"));
}
function fit() {
  if (bounds) map.fitBounds(bounds, {padding:[37,43], maxZoom:15, animate:false});
}
function show(id) {
  selected = id;
  const route = catalog.routes[id];
  const query = new URLSearchParams({route: id});
  if (adminView) query.set("from", from);
  history.replaceState(null, "", "?" + query);
  for (const b of services.children) b.setAttribute("aria-pressed", String(b.dataset.route === id));
  const stops = Object.keys(route.stops);
  byId("summary-panel").hidden = false;
  byId("origin").textContent = route.origin;
  byId("badge").textContent = id;
  byId("warning").hidden = !route.note;
  byId("warning").textContent = route.note || "";
  byId("preview").hidden = !stops.length;
  byId("meta").textContent = "";
  if (!stops.length) return;
  const times = Object.values(route.stops);
  byId("meta").textContent = (stops.length - 1) + (stops.length === 2 ? " pickup" : " pickups") +
    " · " + clock(times[0]) + " → Campus" + (times.slice(-1)[0] ? " " + clock(times.slice(-1)[0]) : "");
  if (!map) {
    map = L.map("map", {scrollWheelZoom:false, zoomSnap:0.1});
    RideMap.addBasemap(map, RideMap.streetsEnabled());
    layer = L.layerGroup().addTo(map);
    byId("fit").onclick = fit;
  }
  layer.clearLayers();
  map.invalidateSize();
  const road = RideMap.drawRoad(layer, stops.map(s => catalog.points[s]), "#1671df", 5);
  bounds = L.latLngBounds([...road.line, ...road.stops]);
  fit();
  const rows = byId("stops");
  rows.replaceChildren();
  stops.forEach((stop, i) => {
    const point = road.stops[i], campus = i === stops.length-1;
    const li = document.createElement("li"), button = document.createElement("button");
    const label = document.createElement("span"), time = document.createElement("time");
    label.textContent = stop;
    time.textContent = clock(times[i]) + (route.check === stop ? " *" : "");
    button.append(label, time);
    li.append(button);
    rows.append(li);
    const text = document.createElement("span");
    text.textContent = stop + " · " + time.textContent;
    const pin = L.circleMarker(point, {
      radius:campus || !i ? 7 : 5, color:campus ? "#123c32" : "#164f91",
      weight:3, fillOpacity:1, fillColor:campus ? "#ffdd64" : !i ? "#49d893" : "#fff",
    }).addTo(layer).bindTooltip(text, {direction:"auto", offset:[0,-6]});
    const highlight = () => {
      for (const child of rows.children) child.firstChild.setAttribute("aria-pressed", String(li === child));
      map.setView(point, 15, {animate:false});
      pin.openTooltip();
    };
    button.onclick = () => { highlight(); byId("map").scrollIntoView({block:"nearest"}); };
    pin.on("click",highlight);
  });
}
async function boot() {
  const response = await fetch("/assets/sjce-routes.json");
  if (!response.ok) throw new Error("Unavailable");
  catalog = await response.json();
  const requested = params.get("route")?.toUpperCase();
  const known = Object.prototype.hasOwnProperty.call(catalog.routes, requested);
  const id = known ? requested : requested ? null : "E72";
  search.addEventListener("input", () => list());
  search.addEventListener("keydown", e => {
    if (e.key === "Enter" && services.firstChild) services.firstChild.click();
  });
  selected = id;
  list(Boolean(id));
  if (requested && !known) {
    // Do not present another bus's timetable as the assigned journey.
    byId("count").textContent = "Route not listed. Choose a published route.";
    setExpanded(true);
  }
}
boot().catch(() => byId("count").textContent = "Could not load the timetable. Reload to try again.");
