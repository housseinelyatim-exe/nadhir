"use strict";
document.documentElement.classList.add("js-enabled");
const byId = (id) => document.getElementById(id);
function element(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text) node.textContent = text;
  return node;
}
function icon(name) {
  const ns = "http://www.w3.org/2000/svg";
  const svg = document.createElementNS(ns, "svg");
  svg.setAttribute("class", "icon");
  svg.setAttribute("aria-hidden", "true");
  const use = document.createElementNS(ns, "use");
  use.setAttribute("href", "#i-" + name);
  svg.append(use);
  return svg;
}
/* Navigation */
const nav = byId("navigation");
const menu = byId("menu-toggle");
const navLinks = [...nav.querySelectorAll("a")];
const sections = navLinks.map((link) => document.querySelector(link.hash));
function setMenu(open) {
  nav.classList.toggle("open", open);
  menu.setAttribute("aria-expanded", String(open));
  menu.replaceChildren(open ? "Close " : "Menu ", icon(open ? "x" : "menu"));
}
menu.addEventListener("click", () =>
  setMenu(menu.getAttribute("aria-expanded") === "false"),
);
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape" && nav.classList.contains("open")) {
    setMenu(false);
    menu.focus();
  }
});
document.addEventListener("click", (event) => {
  if (nav.classList.contains("open") && !event.target.closest(".mast"))
    setMenu(false);
});
nav.addEventListener("click", (event) => {
  const link = event.target.closest("a");
  if (!link) return;
  if (nav.classList.contains("open")) {
    setMenu(false);
    const target = document.querySelector(link.hash);
    target.tabIndex = -1;
    target.focus({ preventScroll: true });
  }
});
matchMedia("(min-width:981px)").addEventListener("change", () =>
  setMenu(false),
);
let sectionStarts = [];
let headerOffset = 0;
let pageHeight = 0;
let currentNavLink;
let scrollQueued = false;
const pendingReveals = new Set();

function reveal(node) {
  pendingReveals.delete(node);
  node.classList.replace("awaiting-reveal", "entered");
}

function revealAtMidpoint() {
  if (!pendingReveals.size) return;
  // Near the footer some elements can never reach the middle of the screen.
  const atBottom = window.scrollY + innerHeight >= pageHeight - 2;
  const trigger = atBottom ? innerHeight : innerHeight / 2;
  const ready = [];
  for (const node of pendingReveals) {
    if (node.getBoundingClientRect().top <= trigger) ready.push(node);
  }
  ready.forEach(reveal);
}

function highlightSection() {
  scrollQueued = false;
  revealAtMidpoint();
  const threshold =
    window.scrollY + headerOffset + Math.min(180, innerHeight * 0.22);
  let activeIndex = 0;
  for (let i = 1; i < sectionStarts.length; i++) {
    if (sectionStarts[i] <= threshold) activeIndex = i;
  }
  if (window.scrollY + innerHeight >= pageHeight - 3)
    activeIndex = navLinks.length - 1;
  const next = navLinks[activeIndex];
  if (next === currentNavLink) return;
  (currentNavLink || nav.querySelector("[aria-current]"))?.removeAttribute(
    "aria-current",
  );
  next.setAttribute("aria-current", "location");
  currentNavLink = next;
}

function measureSections() {
  headerOffset = document.querySelector(".top").offsetHeight;
  sectionStarts = sections.map(
    (section) => section.getBoundingClientRect().top + window.scrollY,
  );
  pageHeight = document.documentElement.scrollHeight;
  highlightSection();
}

addEventListener(
  "scroll",
  () => {
    if (scrollQueued) return;
    scrollQueued = true;
    requestAnimationFrame(highlightSection);
  },
  { passive: true },
);
addEventListener("resize", measureSections);
addEventListener("load", measureSections);
if ("ResizeObserver" in window) {
  const layoutObserver = new ResizeObserver(measureSections);
  sections.forEach((section) => layoutObserver.observe(section));
}
measureSections();

/* Scripted illustration. Temperatures and times are fictional training data. */
const scenario = [
  {
    time: "02:00",
    stage: "Observation",
    temp: 64,
    title: "Routine reading",
    text: "The simulated camera reads the oil dial. Its value enters the station history.",
  },
  {
    time: "02:12",
    stage: "Interpretation",
    temp: 73,
    title: "A trend emerges",
    text: "Successive readings rise. The prototype keeps the earlier values so the change can be reviewed.",
  },
  {
    time: "02:18",
    stage: "Alert",
    temp: 82,
    title: "Temperature watch",
    text: "The sample crosses this scenario’s illustrative watch level of 80 °C. A watch event enters the alert log.",
  },
  {
    time: "02:19",
    stage: "SMS notification",
    temp: 83,
    title: "On-call electrician notified",
    text: "The scenario records a simulated text message to the first contact, with the station and reading.",
  },
  {
    time: "02:24",
    stage: "Voice escalation",
    temp: 85,
    title: "A second contact is called",
    text: "The first alert remains unacknowledged. The scenario records a simulated call to the maintenance lead.",
  },
];
let currentStep = 0;
let playback = null;
const lastStep = scenario.length - 1;
function drawScenario() {
  const state = scenario[currentStep];
  byId("degrees").textContent = state.temp;
  const dialValue = Math.max(0, Math.min(120, state.temp));
  byId("needle").style.transform = `rotate(${dialValue * 1.5}deg)`;
  byId("dial-level").style.strokeDashoffset = String(120 - dialValue);
  byId("event-time").textContent = state.time + " · " + state.stage;
  byId("event-title").textContent = state.title;
  byId("event-body").textContent = state.text;
  byId("step-counter").textContent = currentStep + 1 + " / " + scenario.length;
  document
    .querySelectorAll(".tick")
    .forEach((tick, index) =>
      tick.classList.toggle("on", index <= currentStep),
    );
  byId("next").disabled = currentStep === lastStep;
  const control = playback
    ? ["pause", "Pause"]
    : currentStep === lastStep
      ? ["rotate-ccw", "Replay scenario"]
      : ["play", currentStep ? "Continue scenario" : "Run scenario"];
  byId("run").replaceChildren(icon(control[0]), control[1]);
}
function pauseScenario() {
  clearInterval(playback);
  playback = null;
}
function advance() {
  currentStep = Math.min(currentStep + 1, lastStep);
  if (currentStep === lastStep) pauseScenario();
  drawScenario();
}
byId("run").addEventListener("click", () => {
  if (playback) pauseScenario();
  else {
    if (currentStep === lastStep) currentStep = 0;
    playback = setInterval(advance, 3200);
  }
  drawScenario();
});
byId("next").addEventListener("click", () => {
  pauseScenario();
  advance();
});
document.addEventListener("visibilitychange", () => {
  if (document.hidden && playback) {
    pauseScenario();
    drawScenario();
  }
});
drawScenario();

/* Optional video supersedes the interactive preview only after metadata loads. */
const videoHelp = byId("video-help");
byId("video-info").addEventListener("click", () => {
  videoHelp.hidden = !videoHelp.hidden;
  byId("video-info").setAttribute("aria-expanded", String(!videoHelp.hidden));
});
if (SITE_CONFIG.videoSrc.trim()) {
  const video = document.createElement("video");
  video.controls = true;
  video.playsInline = true;
  video.preload = "metadata";
  video.setAttribute("aria-label", "NADHIR product demonstration");
  if (SITE_CONFIG.videoPoster) video.poster = SITE_CONFIG.videoPoster;
  byId("video-slot").append(video);
  video.addEventListener("loadedmetadata", () => {
    pauseScenario();
    byId("simulation").hidden = true;
    byId("video-placeholder").hidden = true;
    byId("video-slot").hidden = false;
    document.querySelector(".demo-intro p").textContent =
      "Watch the NADHIR product demonstration.";
  });
  video.addEventListener("error", () => {
    byId("simulation").hidden = false;
    byId("video-slot").hidden = true;
    byId("video-placeholder").hidden = false;
    byId("video-info").replaceChildren(icon("play"), "Video unavailable");
    videoHelp.textContent =
      "The recording could not load. Use the interactive scenario above.";
    videoHelp.hidden = false;
    byId("video-info").setAttribute("aria-expanded", "true");
    document.querySelector(".demo-intro p").textContent =
      "Explore the simulated reading and notification sequence.";
    drawScenario();
  });
  byId("hero-demo").addEventListener("click", () => {
    if (!byId("video-slot").hidden) video.play().catch(() => video.focus());
  });
  video.src = SITE_CONFIG.videoSrc;
}

/* Editable team, partners and contact information */
function picture(className, path, fallback) {
  const box = element("div", className);
  if (!path) {
    box.append(icon(fallback));
    return box;
  }
  const img = new Image();
  img.alt = ""; // The adjacent heading identifies the person or organization.
  img.loading = "lazy";
  img.addEventListener("error", () => box.replaceChildren(icon(fallback)), {
    once: true,
  });
  img.src = path;
  box.append(img);
  return box;
}
for (const member of teamMembers) {
  const entry = element("article", "member");
  const details = element("div");
  details.append(
    element("h3", "", member.name),
    element("p", "member-role", member.role),
  );
  entry.append(picture("avatar", member.photo, "circle-user-round"), details);
  if (member.description)
    entry.append(element("p", "member-desc", member.description));
  byId("team-list").append(entry);
}
for (const partner of partners) {
  const entry = element("article", "partner");
  const heading = element("h3", "", partner.name);
  if (/^https?:\/\//i.test(partner.website)) {
    const link = element("a", "", partner.name);
    link.href = partner.website;
    heading.replaceChildren(link);
  }
  entry.append(picture("partner-icon", partner.logo, "building"), heading);
  byId("partner-list").append(entry);
}
const locationText = SITE_CONFIG.location?.trim();
if (locationText) byId("contact-location").textContent = locationText;
function setContact(id, value, protocol) {
  value = value?.trim();
  if (!value) return;
  const a = element("a", "", value);
  a.href =
    protocol + (protocol === "tel:" ? value.replace(/[^+\d]/g, "") : value);
  byId(id).replaceChildren(a);
}
setContact("contact-email", SITE_CONFIG.email, "mailto:");
setContact("contact-phone", SITE_CONFIG.telephone, "tel:");

/* Public HTTPS form service, AJAX delivery. A blank endpoint never sends. */
const form = byId("inquiry");
const submit = byId("send");
const feedback = byId("form-status");
let endpoint = "";
try {
  const configured = new URL(SITE_CONFIG.formEndpoint);
  if (configured.protocol === "https:") endpoint = configured.href;
} catch {
  // An empty or invalid endpoint still allows the visitor to compose an inquiry.
}
form.addEventListener("input", (event) => {
  if (event.target.setCustomValidity) event.target.setCustomValidity("");
});
form.addEventListener("submit", async (event) => {
  event.preventDefault();
  if (submit.disabled) return;
  for (const field of form.querySelectorAll("[required]")) {
    field.setCustomValidity(
      field.value.trim() ? "" : "Enter a value for this field.",
    );
  }
  if (!form.reportValidity()) return;
  const data = new FormData(form);
  if (data.get("_gotcha")) return;
  if (!endpoint) {
    feedback.classList.add("error");
    feedback.textContent = "Your inquiry hasn’t been sent. You can copy your message from this form and try again later.";
    return;
  }
  submit.disabled = true;
  form.setAttribute("aria-busy", "true");
  submit.textContent = "Sending…";
  feedback.classList.remove("error");
  feedback.textContent = "Submitting your inquiry…";
  const controller = new AbortController();
  const deadline = setTimeout(() => controller.abort(), 20000);
  try {
    const result = await fetch(endpoint, {
      method: "POST",
      body: data,
      headers: { Accept: "application/json" },
      signal: controller.signal,
    });
    if (!result.ok) throw new Error("Submission rejected");
    form.reset();
    feedback.textContent =
      "Your inquiry was submitted. Thank you for contacting NADHIR.";
  } catch {
    feedback.textContent =
      "Delivery could not be confirmed. Your inquiry is still here. Check your connection and try again.";
    feedback.classList.add("error");
  } finally {
    clearTimeout(deadline);
    submit.disabled = false;
    submit.textContent = "Send inquiry";
    form.removeAttribute("aria-busy");
  }
});
submit.disabled = false;
/* Only hide entries after the scroll and layout handlers are ready. */
function startReveals() {
  if (
    matchMedia("(prefers-reduced-motion: reduce)").matches
  )
    return;
  const groups = document.querySelectorAll(
    ".process, .values-grid, .people, .partner-list",
  );
  const elements = [
    ...document.querySelectorAll(
      "main .section h2, .about .prose p, .solution-top p, .benefit, .demo-intro p, .team-head p, #partners .prose, .contact-copy > p:not(.section-label)",
    ),
  ];
  groups.forEach((group) => {
    [...group.children].forEach((card, index) => {
      card.style.setProperty("--entry-delay", Math.min(index, 3) * 120 + "ms");
      elements.push(card);
    });
  });
  elements.forEach((node) => {
    pendingReveals.add(node);
    node.classList.add("awaiting-reveal");
  });
  // Keyboard navigation must expose the focused card immediately.
  document.addEventListener("focusin", (event) => {
    const card = event.target.closest(".awaiting-reveal");
    if (card) reveal(card);
  });
  measureSections();
}
startReveals();
