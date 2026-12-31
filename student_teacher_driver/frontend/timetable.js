"use strict";
const byId = id => document.getElementById(id);
const services = byId("services"), search = byId("filter");
const clock = value => value ? value.slice(1) + " AM" : "Unlisted";
const normalized = s => s.toLowerCase().replace(/[^a-z0-9]/g, "");
let map, layer, bounds, catalog, selected;

if (sessionStorage.token) {
  byId("access").href = "/views/home.html";
  byId("access").textContent = "My ride";
}
function list() {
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
    button.onclick = () => show(id);
    services.append(button);
  }
  if (!matches.length) byId("summary-panel").hidden = true;
  else if (!matches.some(([id]) => id === selected) || byId("summary-panel").hidden)
    show(matches[0][0]);
}
function fit() {
  if (bounds) map.fitBounds(bounds, {padding:[37,43], maxZoom:15, animate:false});
}
function show(id) {
  selected = id;
  const route = catalog.routes[id];
  history.replaceState(null, "", "?route=" + id);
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
    " · " + clock(times[0]) + " → Campus" + (times.at(-1) ? " " + clock(times.at(-1)) : "");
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
  const requested = new URLSearchParams(location.search).get("route");
  const id = Object.hasOwn(catalog.routes, requested) ? requested : "E72";
  search.addEventListener("input",list);
  search.addEventListener("keydown", e => {
    if (e.key === "Enter" && services.firstChild) services.firstChild.click();
  });
  selected = id;
  list();
  show(id);
  const active = services.querySelector('[aria-pressed="true"]');
  if (active) {
    services.scrollTop = active.offsetTop - services.offsetTop - 75;
    services.scrollLeft = active.offsetLeft - services.offsetLeft - 12;
  }
}
boot().catch(() => byId("count").textContent = "Could not load the timetable. Reload to try again.");
