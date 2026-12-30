"use strict";
// Use the existing portal's components and session. No screen-specific data is cached.
function rideNav() {
  if (!$("nav") && page === "support")
    root.insertAdjacentHTML("beforeend", "<nav></nav>");
  const nav = $("nav");
  if (!nav || nav.dataset.bound) return;
  nav.dataset.bound = "true";
  nav.classList.add("ride-nav");
  nav.setAttribute("aria-label", "Ride navigation");
  const links = [
    ["home", "home", "Home"],
    ["pass", "badge", "Bus pass"],
    ["support", "support_agent", "Support"],
    ["profile", "person", "Profile"],
  ];
  nav.innerHTML = links
    .map(
      ([key, symbol, name]) =>
        `<a href="${key === "pass" ? "#pass" : url(key)}" ${key === page || (key === "home" && ["hold", "alarm"].includes(page)) ? 'aria-current="page"' : ""}>${ic(symbol)}<span>${name}</span></a>`,
    )
    .join("");
  bind($('a[href="#pass"]', nav), showPass);
}

function lateCard(l) {
  if (!l) return "";
  return `<div class="panel ${l.verified ? "mint" : "gold"}"><b>${l.verified ? "Late entry verified" : "Pending office verification"}</b>
    <div class="small">Bus ${esc(l.bus)} · ${esc(l.day)} · ${Math.floor((l.actual - l.expected) / 60)} min late<br>Due ${fmt(l.expected)} · Arrived ${fmt(l.actual)}</div>
    ${l.reason ? `<p class="small">${esc(l.reason)}</p>` : ""}</div>`;
}

function passIdentity(p) {
  return `<div class="ride-id"><div class="ride-id-top"><b>SJCE Ride</b><span>${p.eligible ? "Active" : "Expired"}</span></div>
    <div class="ride-name">${p.photo ? `<img alt="College portrait" src="data:image/jpeg;base64,${p.photo}">` : `<div class="letter">${esc(p.name[0])}</div>`}
    <div><h2>${esc(p.name)}</h2>${esc(p.id)} · ${p.role === "teacher" ? "Faculty" : "Student"}<br>${[p.department, p.batch].filter(Boolean).map(esc).join(" · ")}</div></div>
    <div class="row"><b>Route ${esc(p.route)}</b><span>${esc(p.stop)}</span></div>
    <div class="small">${p.valid_until ? "Valid through " + esc(p.valid_until) : "Valid while enrolled for transport"}</div></div>${lateCard(p.late)}`;
}

async function showPass() {
  const p = await api("ride-pass");
  modal(
    "My bus pass",
    passIdentity(p) +
      (p.code
        ? `<div class="ride-qr"><canvas aria-label="Temporary verification QR code"></canvas>
    <b>${p.code.match(/.{4}/g).join(" ")}</b><p class="small">Show this code to authorised staff within 90 seconds.</p>
    <button id="new-code" class="pill">Refresh code</button></div>`
        : "") +
      (U.role === "teacher"
        ? '<button class="action dark" id="verify">Verify a student pass</button>'
        : ""),
  );
  if (p.code) {
    const canvas = $("canvas", dlg),
      side = p.matrix.length;
    canvas.width = canvas.height = side * 6;
    const ctx = canvas.getContext("2d");
    ctx.fillStyle = "#fff";
    ctx.fillRect(0, 0, canvas.width, canvas.height);
    ctx.fillStyle = "#101c17";
    p.matrix.forEach((row, y) =>
      row.forEach((on, x) => {
        if (on) ctx.fillRect(x * 6, y * 6, 6, 6);
      }),
    );
    bind($("#new-code"), showPass);
    const timer = setTimeout(() => {
      if (canvas.isConnected && dlg.open)
        canvas.parentElement.innerHTML =
          '<p>Code expired</p><button class="action" id="refresh-code">Refresh code</button>';
      if ($("#refresh-code")) bind($("#refresh-code"), showPass);
    }, 90000);
    dlg.addEventListener("close", () => clearTimeout(timer), { once: true });
  }
  if ($("#verify")) bind($("#verify"), verifyPass);
}
function verifyPass() {
  modal(
    "Verify a pass",
    `<form class="stack"><label>12-character code<input class="field" name="code" required autocomplete="off" maxlength="14" placeholder="Enter the code under the QR"></label>
    <p class="small" role="alert"></p><button class="action dark" type="submit">Verify pass</button></form>`,
  );
  const form = $("form", dlg);
  form.onsubmit = async (e) => {
    e.preventDefault();
    try {
      const p = await api("check-pass", { code: form.elements.code.value });
      modal("Valid transport pass", passIdentity(p));
    } catch (err) {
      put($('[role="alert"]', form), err.message);
    }
  };
  addQrReader(form);
}

function serviceCalendar() {
  const line = (
    day,
    item,
  ) => `<div class="panel"><div class="row"><b>${esc(item.label || "Regular service")}</b><small>${esc(day)}</small></div>
    <p class="small">${item.closed ? "No buses scheduled" : `To college ${esc(item.college || "—")} · Return ${esc(item.home || "—")}${item.reporting ? "<br>Report by " + esc(item.reporting) : ""}`}</p></div>`;
  modal(
    "College calendar",
    line("Today", D.service) +
      D.calendar.map((x) => line(x.day, x)).join("") +
      (!D.calendar.length
        ? '<p class="small">No upcoming timetable changes.</p>'
        : ""),
  );
}

function parkingMap() {
  const p = D.parking;
  modal(
    "Find my bus",
    `<div class="panel mint"><div class="row"><h2>${p ? "Bus " + esc(p.bus) : "Route " + esc(U.route)}</h2>
    <b>${D.service.closed ? "Closed" : esc(D.slots.home)}</b></div><p>${esc(p?.bay || "Parking bay not assigned yet")}</p></div>
    ${p?.lat != null ? '<div id="bay-map" aria-label="Assigned campus bay"></div>' : ""}
    <p class="small">This is the assigned departure bay. Check the live map for the bus location.</p>`,
  );
  if (p?.lat != null) {
    const point = [p.lat, p.lon],
      bay = L.map("bay-map", { scrollWheelZoom: false }).setView(
        point,
        RideMap.streetsEnabled(D.tiles) ? 17 : 14,
      );
    RideMap.addBasemap(bay, RideMap.streetsEnabled(D.tiles));
    L.circleMarker(point, {
      color: "#123c32",
      fillColor: "#ffca28",
      radius: 10,
      fillOpacity: 1,
    })
      .addTo(bay)
      .bindTooltip(esc(p.bay), { permanent: true, direction: "top" })
      .openTooltip();
    dlg.addEventListener("close", () => bay.remove(), { once: true });
  }
}

function incidentPanel() {
  return (D.incidents || [])
    .map(
      (x) => `<div class="panel ${x.status === "Resolved" ? "mint" : "alert"}">
    <div class="row"><b>${esc(x.kind)}</b><small>${fmt(x.created)}</small></div>
    <p>${esc({ New: "Reported", Dispatched: "Replacement dispatched", Transferred: "Transfer confirmed", Assistance: "Assistance arranged" }[x.status] || x.status)}
    ${x.replacement && ["Dispatched", "Transferred"].includes(x.status) ? " · Bus " + esc(x.replacement) : ""}</p>
    ${x.progress
      .map(
        (
          e,
        ) => `<p class="small">${fmt(e.created)} · ${{ Acknowledge: "Office acknowledged", Verify: "Incident verified", Dispatch: "Replacement requested", Assistance: "Help arranged", Transfer: "Handover confirmed", Resolve: "Case closed" }[e.action]}
      ${e.action === "Dispatch" && x.status === "Dispatched" && x.minutes ? " · Estimated arrival " + fmt(e.created + 60 * x.minutes) : ""}</p>`,
      )
      .join("")}
    ${x.status === "Dispatched" ? '<p class="small">Awaiting a confirmed handover</p>' : ""}</div>`,
    )
    .join("");
}

function homeTools(held) {
  const tools = $("#ride-tools") || document.createElement("div");
  if (!tools.id) {
    tools.id = "ride-tools";
    $("#route-timeline").before(tools);
    tools.innerHTML = `<div class="ride-tools">${[
      ["route", "Route"],
      ["alarm", "Reminders"],
      ["local_parking", "Find bus"],
      ["calendar_month", "Calendar"],
    ]
      .map(([s, label]) => `<button class="pill">${ic(s)}${label}</button>`)
      .join("")}</div>`;
    const actions = [
      () => $("#route-timeline").scrollIntoView({ behavior: "smooth" }),
      reminderSettings,
      parkingMap,
      serviceCalendar,
    ];
    all("button", tools).forEach((b, i) => bind(b, actions[i]));
  }
  let info = $("#journey-note");
  if (!info) {
    info = document.createElement("div");
    info.id = "journey-note";
    info.className = "stack";
    $("main>section").after(info);
  }
  let html = incidentPanel();
  if (D.late) html += lateCard(D.late);
  if (D.service.label)
    html += `<div class="ride-note">${ic("calendar_month")}${esc(D.service.label)} · ${D.service.closed ? "No service today" : "Reporting by " + esc(D.service.reporting)}</div>`;
  if (dir === "home" && !D.service.closed)
    html += `<div class="ride-note">${ic("directions_bus")}Board at ${esc(D.boarding)}${D.parking?.bay ? " · " + esc(D.parking.bay) : ""}</div>`;
  const walk = D.prefs.walk,
    i = path.indexOf(D.boarding),
    eta = T?.eta[i];
  if (
    dir === "college" &&
    T &&
    T.fresh &&
    T.phase === "moving" &&
    T.eta.at(-1) != null
  ) {
    const arrival = D.now + 60 * T.eta.at(-1);
    const cutoff =
      Date.parse(D.day + "T" + D.service.reporting + ":00+05:30") / 1000;
    html +=
      '<div class="ride-note">' +
      ic("schedule") +
      "Campus ETA · " +
      fmt(arrival) +
      (cutoff && arrival > cutoff ? " · May be late" : "") +
      "</div>";
  }
  if (
    dir === "college" &&
    T?.fresh &&
    eta != null &&
    !["boarded", "skipped"].includes(D.hold?.status)
  ) {
    const leave = eta - walk - 2;
    html += `<button id="walk-time" class="ride-note">${ic("directions_walk")}<span>${walk ? (leave > 0 ? "Leave in " + leave + " min" : "Leave now") + " · " + walk + " min walk + 2 min buffer" : "Set walking time for departure guidance"}</span></button>`;
  }
  if (held && !D.checkin)
    html +=
      '<button id="ready-now" class="action mint">I’m at the boarding point</button>';
  else if (held)
    html +=
      '<div class="ride-note">Checked in · ' +
      (D.checkin.method === "nearby"
        ? "Near boarding point"
        : "Manual confirmation") +
      "</div>";
  if (info.innerHTML !== html) info.innerHTML = html;
  info.hidden = !html;
  if ($("#walk-time")) bind($("#walk-time"), reminderSettings);
  if ($("#ready-now")) bind($("#ready-now"), checkIn);
}

function checkIn() {
  modal(
    "At your boarding point?",
    `<b>${esc(D.boarding)}</b><p class="small">Check your distance once, within 150 m of your stop. The server saves the result and discards your coordinates. You can also check in manually.</p>
    <button class="action dark" id="nearby">Check my location</button><button class="action" id="manual">Confirm manually</button><p class="small" role="alert"></p>`,
  );
  const send = async (fields) => {
    await update("ready", fields);
    dlg.close();
    toast("Checked in for this trip");
  };
  bind($("#manual"), () => send({ method: "manual" }));
  bind($("#nearby"), () => {
    if (!navigator.geolocation)
      return put(
        $("[role=alert]", dlg),
        "Location unavailable. Confirm manually.",
      );
    const warning = $("[role=alert]", dlg);
    put(warning, "Checking your distance…");
    navigator.geolocation.getCurrentPosition(
      ({ coords }) => {
        if (dlg.open && warning.isConnected)
          send({
            method: "nearby",
            lat: coords.latitude,
            lon: coords.longitude,
            accuracy: coords.accuracy,
          }).catch((e) => put(warning, e.message));
      },
      () => put(warning, "Location unavailable. Confirm manually."),
      { timeout: 10000, enableHighAccuracy: true },
    );
  });
}

function reminderSettings() {
  const p = D.prefs;
  const selector = (name, label, items) =>
    `<label>${label}<select class="field" name="${name}">${items.map((n) => `<option value="${n}" ${p[name] === n ? "selected" : ""}>${n || "Off"}</option>`).join("")}</select></label>`;
  modal(
    "Ride reminders",
    `<form id="ride-settings" class="stack">
  <label class="row">Arrival alerts<input type="checkbox" name="enabled" ${p.enabled ? "checked" : ""}></label>
  <div class="ride-pair">${selector("stops", "Stops away", [0, 1, 2, 3])}${selector("minutes", "Minutes away", [0, 5, 10, 15])}</div>
  <label>Walk to my stop · minutes<input class="field" name="walk" type="number" min="0" max="90" required value="${p.walk || 0}"></label>
  <div class="row">${["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((name, i) => `<button type="button" data-day="${i}" class="pill" aria-pressed="${p.days.includes(i)}">${name}</button>`).join("")}</div>
  <label class="row">Vibration<input type="checkbox" name="vibrate" ${p.vibrate ? "checked" : ""}></label>
  <button type="button" class="pill" id="test-alert">Test sound</button>
  <div id="push-status" class="small">Keep this tab open for in-app alerts.</div>
  <button class="action dark">Save reminders</button></form>`,
  );
  const form = $("#ride-settings");
  all("[data-day]", form).forEach((b) =>
    bind(b, () =>
      b.setAttribute("aria-pressed", b.getAttribute("aria-pressed") !== "true"),
    ),
  );
  bind($("#test-alert"), () => {
    unlock();
    chime();
  });
  pushControl($("#push-status"));
  form.onsubmit = (e) => {
    e.preventDefault();
    const f = form.elements;
    guard(async () => {
      await update("prefs", {
        prefs: {
          enabled: f.enabled.checked,
          vibrate: f.vibrate.checked,
          walk: +f.walk.value,
          minutes: +f.minutes.value,
          stops: +f.stops.value,
          days: all('[data-day][aria-pressed="true"]', form).map(
            (b) => +b.dataset.day,
          ),
        },
      });
      dlg.close();
      toast("Reminders saved");
    });
  };
}

function pushControl(host) {
  if (
    !D.pushKey ||
    !window.PushManager ||
    !navigator.serviceWorker ||
    !window.Notification
  )
    return;
  const enabled = store.push === "on";
  host.innerHTML = button(
    enabled
      ? "Turn off background notifications"
      : "Enable background notifications",
    "action",
  );
  bind($("button", host), async () => {
    if (enabled) {
      await api("subscribe", { disable: true });
      delete store.push;
    } else {
      if ((await Notification.requestPermission()) !== "granted")
        throw Error("Notifications were not enabled.");
      await navigator.serviceWorker.register("/sw.js");
      const sw = await navigator.serviceWorker.ready;
      const key = Uint8Array.from(
        atob(D.pushKey.replace(/-/g, "+").replace(/_/g, "/")),
        (c) => c.charCodeAt(0),
      );
      const sub = await sw.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey: key,
      });
      await api("subscribe", { subscription: sub.toJSON() });
      store.push = "on";
    }
    pushControl(host);
  });
}
