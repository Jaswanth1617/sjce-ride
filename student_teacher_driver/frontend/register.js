"use strict";

async function setupRegistration() {
  const config = await api("config");
  const byInvite = !config.signup;
  const finishLabel = byInvite ? "Activate account" : "Enter SJCE Ride";
  const details = $("#details"), verify = $("#verify"), choose = $("#choose");
  const fields = details.elements, code = verify.elements.code;
  const error = $("#signup-error"), resend = $("#resend");
  if (byInvite) {
    $("#invitation-field").hidden = fields.invitation.disabled = false;
    $("#details [type=submit]").firstChild.data = "Continue ";
    $(".setup-steps i").remove();
    $(".setup-steps").style.gridTemplateColumns = "repeat(2, 1fr)";
  }
  let role, identity, challenge, proof, timer, busy = false, retryAt = 0;
  $("header").insertAdjacentHTML("beforeend", '<button class="pill" type="button" id="signup-lang">' + (appLang() === "ta" ? "English" : "தமிழ்") + '</button>');
  $("#signup-lang").onclick = () => {
    localStorage.lang = appLang() === "ta" ? "en" : "ta";
    document.documentElement.lang = appLang();
    choose.elements.language.value = appLang();
    put($("#signup-lang"), appLang() === "ta" ? "English" : "தமிழ்");
    translatePanel(document.body);
    selectRole(role);
  };
  function selectRole(next) {
    role = next;
    all(".role-row button").forEach(b => b.setAttribute("aria-pressed", String(b.value === role)));
    $("#id-field").hidden = fields.uid.disabled = role === "driver";
    $("#phone-field").hidden = fields.phone.disabled = byInvite && role !== "driver";
    $("#id-copy").textContent = role === "student" ? "Register number" : "Teacher ID";
    fields.uid.placeholder = "Enter your " + $("#id-copy").textContent.toLowerCase();
    $("footer a").href = "/?role=" + role;
    error.hidden = true;
    translatePanel(details);
  }
  function stage(index, title, hint) {
    [details, verify, choose].forEach((form, i) => form.hidden = i !== index);
    all(".setup-steps i").forEach((el, i) => el.classList.toggle("done", i <= index));
    put($("#stage"), byInvite ? (index === 0 ? "Step 1 of 2" : "Step 2 of 2") : "Step " + (index + 1) + " of 3");
    $("h1").lang = appLang();
    put($("h1"), title);
    put($("#explain"), hint);
    $("#restart").hidden = index !== 2;
    error.hidden = true;
    translatePanel(document.body);
    window.scrollTo(0, 0);
    $("h1").focus({preventScroll:true});
  }
  function reset() {
    clearInterval(timer);
    challenge = proof = identity = null;
    verify.reset();
    choose.reset();
    choose.elements.language.value = appLang() === "ta" ? "ta" : "en";
    put($("#choose button"), finishLabel);
    put($("#example"), "");
    stage(0, "Create your account", byInvite
      ? "Ask the transport office for your private activation link. It works once within 24 hours."
      : "Use the details on your college transport record.");
  }
  function countdown() {
    const left = Math.ceil((retryAt - Date.now()) / 1000);
    resend.disabled = busy || left > 0;
    put(resend, left > 0 ? "New OTP in " + left + "s" : "Get new OTP");
    translatePanel(resend);
    if (left <= 0) clearInterval(timer);
  }
  async function perform(fn) {
    if (busy) return;
    busy = true;
    error.hidden = true;
    const controls = all("main button, main input").filter(el => !el.disabled);
    controls.forEach(el => el.disabled = true);
    try { await fn(); }
    catch (e) {
      put(error, appLang() === "ta" ? tamilText(e.message) : e.message);
      error.hidden = false;
      error.scrollIntoView({block:"nearest"});
    } finally {
      busy = false;
      controls.forEach(el => el.disabled = false);
      if (!verify.hidden) countdown();
    }
  }
  async function send() {
    const data = await api("signup-request", identity);
    challenge = data.challenge;
    put($("#example"), data.previewCode);
    code.value = "";
    stage(1, "Verify your number", "Enter the six-digit code for the number ending in " +
      identity.phone.slice(-4) + ". It expires in five minutes.");
    retryAt = Date.now() + data.resendIn * 1000;
    clearInterval(timer);
    timer = setInterval(countdown, 1000);
  }
  const requested = new URLSearchParams(location.search).get("role");
  selectRole(["student", "teacher", "driver"].includes(requested) ? requested : "student");
  reset();
  all(".role-row button").forEach(b => b.onclick = () => selectRole(b.value));
  $("#reveal").onclick = () => {
    const visible = fields.password.type === "password";
    fields.password.type = fields.confirm.type = visible ? "text" : "password";
    $("#reveal").setAttribute("aria-label", visible ? "Hide passwords" : "Show passwords");
    put($("#reveal span"), visible ? "visibility_off" : "visibility");
  };
  details.onsubmit = e => {
    e.preventDefault();
    perform(async () => {
      if (fields.password.value !== fields.confirm.value) throw Error("Passwords must match.");
      if (fields.password.value.length < 15) throw Error("Use at least 15 characters.");
      const phone = fields.phone.value.trim();
      identity = {role, phone, id:role === "driver" ? phone : fields.uid.value.trim()};
      if (byInvite) {
        const match = fields.invitation.value.trim().match(/^https?:\/\/[^/?#]+\/#activate=([A-Za-z0-9_-]{43})$/);
        if (!match) throw Error("Paste the full activation link from the transport office.");
        proof = match[1];
        stage(2, "Choose your language", "Select Tamil or English for your ride and voice alerts.");
      } else {
        await send();
      }
    });
  };
  $("#edit").onclick = $("#restart").onclick = reset;
  resend.onclick = () => perform(send);
  verify.onsubmit = e => {
    e.preventDefault();
    perform(async () => {
      const data = await api("signup-verify", {...identity, challenge, code:code.value});
      proof = data.proof;
      clearInterval(timer);
      verify.reset();
      put($("#example"), "");
      stage(2, "Choose your language", "Select Tamil or English for your ride and voice alerts.");
    });
  };
  choose.onchange = () => {
    const tamil = choose.elements.language.value === "ta";
    $("h1").lang = tamil ? "ta" : "en";
    put($("h1"), tamil ? "உங்கள் மொழி" : "Choose your language");
    put($("#explain"), tamil ? "பயண விவரங்களும் குரல் அறிவிப்புகளும் தமிழில் கிடைக்கும்." :
      "Select Tamil or English for your ride and voice alerts.");
    put($("#choose button"), tamil ? "தொடரவும்" : finishLabel);
  };
  choose.onsubmit = e => {
    e.preventDefault();
    const language = choose.elements.language.value;
    perform(async () => {
      if (byInvite) {
        await api("activate", {role, id:identity.id, token:proof, password:fields.password.value});
        details.reset();
        localStorage.lang = language;
        localStorage.setItem("ride-lang-" + identity.id.toUpperCase(), language);
        store.welcomeLanguage = language;
        sessionStorage.setItem("ride-activated", "1");
        location.replace("/?role=" + role);
        return;
      }
      const data = await api("signup-complete", {...identity, proof, language,
        password:fields.password.value, confirm:fields.confirm.value});
      details.reset();
      store.clear();
      store.token = data.token;
      localStorage.lang = data.language;
      location.replace(url(data.role === "driver" ? "driver" : "home"));
    });
  };
}
