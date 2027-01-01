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
    ["home", "home", riderTamil("Home", "முகப்பு")],
    ["pass", "badge", riderTamil("Bus pass", "பயண அட்டை")],
    ["support", "support_agent", riderTamil("Support", "உதவி")],
    ["profile", "person", riderTamil("Profile", "சுயவிவரம்")],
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

const passDate = new Intl.DateTimeFormat("en-IN", {
  timeZone: "Asia/Kolkata",
  day: "numeric",
  month: "short",
  year: "numeric",
});
const passTime = new Intl.DateTimeFormat("en-IN", {
  timeZone: "Asia/Kolkata",
  hour: "2-digit",
  minute: "2-digit",
  second: "2-digit",
});

function passIdentity(p) {
  const validity = p.valid_until
    ? passDate.format(new Date(p.valid_until + "T00:00:00+05:30"))
    : "While enrolled";
  const fields = [
    ["Bus number", p.bus || "Awaiting assignment"],
    ["Route", p.route || "Unassigned"],
    ["Boarding stop", p.stop || "Unassigned"],

    ["Valid through", validity],
  ];
  return `<div class="ride-id">
    <div class="ride-id-top"><b>SJCE Ride</b><span class="${p.eligible ? "" : "pass-inactive"}">${esc(p.status)}</span></div>
    <div class="ride-name">${p.photo ? `<img alt="College portrait" src="data:image/jpeg;base64,${p.photo}">` : `<div class="letter">${esc(p.name[0])}</div>`}
    <div><h2>${esc(p.name)}</h2>${esc(p.id)} · ${p.role === "teacher" ? "Faculty" : "Student"}<br>${[p.department, p.batch].filter(Boolean).map(esc).join(" · ")}</div></div>
    ${p.stopUntil ? `<div class="trip-window"><strong>${riderTamil("Temporary trip", "தற்காலிகப் பயணம்")}</strong>
      <span>${esc(prettyDay(p.stopFrom))} – ${esc(prettyDay(p.stopUntil))} · IST</span></div>` : ""}
    <dl class="pass-fields">${fields.map(([label, value]) => `<div class="row"><dt>${label}</dt><dd>${esc(value)}</dd></div>`).join("")}</dl>
    <div class="pass-clock"><span></span><time></time></div>
  </div>${p.eligible ? "" : '<p class="small">This pass is not valid for travel. Contact the transport office through Support.</p>'}${lateCard(p.late)}`;
}

async function showPass() {
  let pass = await api("ride-pass");
  modal(
    "My bus pass",
    `<div class="stack" id="digital-pass">${passIdentity(pass)}</div>`,
  );
  const panel = $("#digital-pass");
  let snapshot = D,
    synced = performance.now();
  function tickPass() {
    if (!panel.isConnected || !dlg.open) {
      clearInterval(timer);
      return;
    }
    // Follow the normal ride updates without downloading the portrait on every poll.
    if (snapshot !== D && D.now >= pass.now) {
      snapshot = D;
      synced = performance.now();
      const next = {
        ...U,
        ...D.pass,
        bus: T?.bus || D.parking?.bus,
        late: D.late,
        stopFrom: D.temporaryStop?.since,
        stopUntil: D.temporaryStop?.until,
        now: D.now,
        photo: pass.photo,
      };
      const markup = passIdentity(next);
      if (markup !== passIdentity(pass)) panel.innerHTML = markup;
      pass = next;
    }
    const elapsed = performance.now() - synced;
    const current = new Date(pass.now * 1000 + elapsed);
    const stale = elapsed > 12000 || !$("#offline").hidden;
    const badge = $(".ride-id-top span", panel);
    put(badge, stale ? "Offline" : pass.status);
    translatePanel(panel);
    badge.classList.toggle("pass-inactive", stale || !pass.eligible);
    put(
      $(".pass-clock span", panel),
      stale ? "Reconnect to update" : passDate.format(current),
    );
    put(
      $(".pass-clock time", panel),
      stale ? "" : passTime.format(current) + " IST",
    );
  }
  const timer = setInterval(tickPass, 1000);
  tickPass();
  dlg.addEventListener("close", () => clearInterval(timer), { once: true });
}

function prettyDay(day) {
  return passDate.format(new Date(day + "T00:00:00+05:30"));
}

function stopProgress(report) {
  if (!report.start_day || report.status === "Declined") return report.status;
  if (practice) return "Practice only";
  if (report.end_day < D.day)
    return report.status === "Approved" ? "Completed" : "Expired";
  if (report.kind === "Teacher stop update")
    return report.start_day > D.day ? "Scheduled" : "Stop updated";
  if (report.status === "Approved")
    return report.start_day > D.day
      ? "Approved · Scheduled"
      : "Approved · Active";
  return "Pending approval";
}

const teacherStopHelp = "Choose a stop and dates. Your pass updates on the start date. Only another change before the end date passes needs admin approval.";

function stopActionLabel() {
  return U.role === "teacher"
    ? riderTamil("Change stop", "நிறுத்தத்தை மாற்று")
    : riderTamil("Trip change", "பயண மாற்றம்");
}

async function requestStop() {
  const { places, route, stop, day, teacherPeriod: period } = await api("stop-options");
  const teacher = U.role === "teacher";
  const direct = teacher && !period;
  const first = period?.start_day > day ? period.start_day : day;
  const title = period ? "Request another change" : stopActionLabel();
  const routes = [...new Set(places.map(p => p.route))]
    .sort((a, b) => a.localeCompare(b, "en", { numeric: true }));
  if (!places.length) {
    modal(
      title,
      "<p>No alternative stops are available. Contact the transport office through Support.</p>",
    );
    return;
  }
  modal(
    title,
    `<form class="stack" id="stop-request">
    <div class="panel mint small">Regular stop<br><b>${esc(stop)} · Route ${esc(route)}</b></div>
    ${period ? `<div class="small"><b>${esc(period.stop)} · Route ${esc(period.route)}</b><br>${prettyDay(period.start_day)} – ${prettyDay(period.end_day)}<p>Another change needs admin approval. Your pass stays the same until approval.</p></div>` : ""}
    <label>New route<select class="field" required name="route"><option value="">Choose a route</option>${routes.map(id => `<option value="${esc(id)}">${riderTamil("Route ", "வழித்தடம் ")}${esc(id)}</option>`).join("")}</select></label>
    <label>New stop<select class="field" required disabled name="place"><option value="">Choose a route first</option></select></label>
    <div class="ride-pair"><label>From<input required type="date" class="field" name="startDay" min="${day}" value="${first}"></label>
    <label>Through<input required type="date" class="field" name="endDay" min="${first}" value="${period?.end_day || day}"></label></div>
    <p id="stop-duration" class="small" aria-live="polite"></p>
    ${direct ? "" : `<label>Reason for trip change<textarea required rows="2" class="field" maxlength="800" name="details" placeholder="Why do you need to change stops?"></textarea></label>`}
    <p class="small">${practice ? "Practice account. This request stays in your test trip and cannot reach the office." : direct ? "No approval needed. The transport office gets a notification. Choose today to update your pass immediately." : period ? "" : "After approval, your pass, pickup and return will use this stop for the selected dates. Your regular stop returns automatically."}</p>
    <p role="alert" class="small"></p>
    <button type="submit" class="action dark">${direct ? "Change stop" : period ? "Request admin approval" : practice ? "Save test request" : "Send request"}</button>
  </form>`,
  );
  const form = $("#stop-request"),
    { route: routeField, place, startDay, endDay, details } = form.elements;
  routeField.onchange = () => {
    place.disabled = !routeField.value;
    place.replaceChildren(new Option(place.disabled ? "Choose a route first" : "Choose a stop", ""));
    places.forEach((p, index) => {
      if (p.route === routeField.value)
        place.add(new Option(localStop(p.stop), String(index)));
    });
    translatePanel(form);
  };
  if (details) details.oninput = () => details.setCustomValidity("");
  const duration = () => {
    endDay.min = startDay.value || day;
    const days = (endDay.valueAsNumber - startDay.valueAsNumber) / 86400000 + 1;
    put(
      $("#stop-duration", form),
      days > 0
        ? days + (days === 1 ? " day" : " days") + " · Pickup and return · IST"
        : "Choose an end date on or after the start.",
    );
    translatePanel(form);
  };
  startDay.onchange = () => {
    if (endDay.value < startDay.value) endDay.value = startDay.value;
    duration();
  };
  endDay.onchange = duration;
  duration();
  form.onsubmit = async (e) => {
    e.preventDefault();
    const submit = $("button", form),
      selected = places[place.value];
    if (!selected || selected.route !== routeField.value || submit.disabled) return;
    if (details && !details.value.trim()) {
      details.setCustomValidity(riderTamil("Enter a reason.", "காரணத்தை உள்ளிடவும்."));
      details.reportValidity();
      return;
    }
    submit.disabled = true;
    try {
      const result = await api("report", {
        kind: "Stop change",
        route: selected.route,
        stop: selected.stop,
        startDay: startDay.value,
        endDay: endDay.value,
        ...(teacher ? { intent: direct ? "change" : "request" } : {}),
        ...(details ? { details: details.value.trim() } : {}),
      });
      if (result.applied) {
        if (form.isConnected && dlg.open) {
          if (startDay.value === day) {
            await guard(showPass);
          } else {
            modal("Stop scheduled", `<div class="panel stack mint"><b>${esc(selected.stop)} · Route ${esc(selected.route)}</b><span>${prettyDay(startDay.value)} – ${prettyDay(endDay.value)}</span></div><p>Your pass will update on the start date.</p>`);
          }
        }
      } else if (form.isConnected && dlg.open)
        modal(
          "Request #" + result.id,
          `<div class="panel stack mint"><b>${esc(selected.stop)} · Route ${esc(selected.route)}</b><span>${prettyDay(startDay.value)} – ${prettyDay(endDay.value)}</span></div>
        <p>${practice ? "Saved in the test trip only." : "Waiting for approval. Check Support → My reports for updates."}</p>`,
        );
      guard(() => update());
    } catch (error) {
      put($('[role="alert"]', form), appLang() === "ta" ? tamilText(error.message) : error.message);
      submit.disabled = false;
    }
  };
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
    <b>${D.service.closed ? "Closed" : esc(D.slots.home || "—")}</b></div><p>${esc(p?.bay || "Parking bay not assigned yet")}</p></div>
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

function pickupProgress(host, before = null) {
  let bar = $("#pickup-progress");
  if (!bar) {
    bar = document.createElement("ol");
    bar.id = "pickup-progress";
    bar.setAttribute("aria-label", riderTamil("Pickup progress","பயண நிலை"));
    host.insertBefore(bar, before);
  }
  const done = D.hold?.status === "boarded";
  bar.hidden = !done && D.hold?.status !== "waiting";
  if (bar.hidden) return;
  const steps = [
    [true, riderTamil("Requested","கோரப்பட்டது")],
    [D.hold.driverNotified, riderTamil("Driver notified","ஓட்டுநருக்கு தகவல்")],
    [!!D.checkin || done, riderTamil("At stop","நிறுத்தத்தில்")],
    [done, riderTamil("Boarded","ஏறியாச்சு")],
  ];
  const html = steps.map(([ok, name], i) =>
    `<li class="${ok ? "done" : ""}"><b>${ok ? "✓" : i + 1}</b>${name}</li>`).join("");
  if (bar.innerHTML !== html) bar.innerHTML = html;
}

function homeTools(held) {
  const tools = $("#ride-tools") || document.createElement("div");
  if (!tools.id) {
    tools.id = "ride-tools";
    $("#route-timeline").before(tools);
    tools.innerHTML = `<div class="ride-tools">${[
      ["route", riderTamil("My journey", "என் பயணம்")],
      ["alarm", riderTamil("Reminders", "நினைவூட்டல்")],
      ["local_parking", riderTamil("Find bus", "பேருந்து")],
      ["calendar_month", riderTamil("Calendar", "நாட்காட்டி")],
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
    $("#hold-btn").parentElement.after(info);
  }
  let html = incidentPanel();
  if (D.late) html += lateCard(D.late);
  if (D.service.label)
    html += `<div class="ride-note">${ic("calendar_month")}${esc(D.service.label)} · ${D.service.closed ? "No service today" : dir === "college" && D.service.reporting ? "Reporting by " + esc(D.service.reporting) : riderTamil("Return ","வீட்டிற்கு ") + esc(D.slots[dir] || "—")}</div>`;
  if (dir === "home" && !D.service.closed)
    html += `<div class="ride-note">${ic("directions_bus")}${riderTamil("Board at ", "ஏறும் இடம் ")}${esc(localStop(D.boarding))}${D.parking?.bay ? " · " + esc(D.parking.bay) : ""}</div>`;
  const walk = D.prefs.walk,
    i = path.indexOf(D.boarding),
    eta = T?.eta[i];
  if (
    dir === "college" &&
    T &&
    T.fresh &&
    T.phase === "moving" &&
    T.eta.slice(-1)[0] != null
  ) {
    const arrival = D.now + 60 * T.eta.slice(-1)[0];
    const cutoff =
      Date.parse(D.day + "T" + D.service.reporting + ":00+05:30") / 1000;
    html +=
      '<div class="ride-note">' +
      ic("schedule") +
      riderTamil("Campus ETA · ", "கல்லூரி வருகை · ") +
      fmt(arrival) +
      (cutoff && arrival > cutoff ? riderTamil(" · May be late", " · தாமதமாகலாம்") : "") +
      "</div>";
  }
  if (
    dir === "college" &&
    T?.fresh &&
    eta != null &&
    !["boarded", "skipped"].includes(D.hold?.status)
  ) {
    const leave = eta - walk - 2;
    html += `<button id="walk-time" class="ride-note">${ic("directions_walk")}<span>${walk ? riderTamil((leave > 0 ? "Leave in " + leave + " min" : "Leave now") + " · " + walk + " min walk + 2 min buffer", (leave > 0 ? leave + " நிமிடங்களில் புறப்படுக" : "இப்போது புறப்படுக") + " · நடை " + walk + " நிமிடம் + 2 நிமிடங்கள்") : "Set walking time for departure guidance"}</span></button>`;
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
