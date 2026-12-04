// map2plotter web UI: one workspace. The settings rail loads a place (downloading the map
// data once), then customizes the plotter SVG with live previews rendered from the cached
// data, and ends in Export. The sheet fills the rest of the window.

import {
  appendLog, applyValues, clearErrors, formValues, loadSaved, postJson, posterCard, save, showBanner, showErrors,
} from "./form.js";
import { Editor, LAYERS } from "./editor.js";
import { Zoom } from "./zoom.js";

const $ = (id) => document.getElementById(id);

const app = $("app");
const locationForm = $("location-form");
const customizeForm = $("customize-form");
const customizeFields = $("customize-fields");
const placeSection = $("place");
const locationBanner = $("location-banner");
const customizeBanner = $("customize-banner");
const loadBtn = $("load");
const loadStatusEl = $("load-status");
const exportBtn = $("export");
const exportPdfBtn = $("export-pdf");
const exportStatusEl = $("export-status");
const cancelBtn = $("cancel");
const jobEl = $("job");
const jobTitleEl = $("job-title");
const jobStatusEl = $("job-status");
const commandEl = $("command");
const logEl = $("log");
const resultsEl = $("results");
const showLogBtn = $("show-log");
const historyEl = $("history");
const historyEmptyEl = $("history-empty");
const postersEl = $("posters");
const openPostersBtn = $("open-posters");
const stageEl = $("stage");
const previewBusy = $("preview-busy");
const previewState = $("preview-state");
const previewLog = $("preview-log");
const overpassSelect = $("overpass-select");
const overpassCustomLabel = $("overpass-custom-label");
const checkServersBtn = $("check-servers");
const checkStatusEl = $("check-status");
const serverStatusEl = $("server-status");

const PREVIEW_DEBOUNCE = 500;  // ms
const PENS_KEY = "map2plotter-pens-v1";
// "bg" is the paper colour of standard posters: shown in standard mode only, never a pen
const PEN_ELEMENTS = [["bg", "Background"], ...LAYERS, ["text", "Text"]];
const NO_TOGGLE = new Set(["bg", "text"]);
const TOOL_KEYS = { m: "move", r: "rect", f: "free", s: "select", h: "pan" };
const themeColors = new Map();  // theme id -> {key: colour}

const state = {
  loaded: null,          // location values of the loaded map, or null
  loadingLocation: null,
  mainJob: null,         // running load or export
  previewJob: null,      // running preview
  previewTimer: null,
  previewPending: false, // a preview was blocked by a load/export and should run afterwards
  previewBusy: false,    // a preview request or render is in progress
  previewQueued: false,  // changes arrived during a render: redraw once it finishes
  mainEvents: null,
  previewEvents: null,
  pens: {},              // pen colour per element: {key: "#rrggbb"}
  previewVersion: 0,     // guards against out-of-order inline SVG loads
  spaceHeld: false,      // Space held down: drags pan
};

const panning = () => state.spaceHeld || editor?.tool === "pan";

const editor = new Editor({
  overlay: $("overlay"),
  toolbar: $("editor-toolbar"),
  textToggles: $("text-toggles"),
  isPanning: () => state.spaceHeld,
  onSafety: showSafetyWarning,
  onChange: () => {
    renderPens();
    recolor();
    schedulePreview(0);
  },
});

const zoom = new Zoom({
  viewport: $("viewport"),
  stage: stageEl,
  label: $("zoom-level"),
  panning,
});

// --- Values ------------------------------------------------------------------

function locationValues() {
  const values = formValues(locationForm);
  if (values.overpass_url === "custom") values.overpass_url = values.overpass_custom.trim();
  delete values.overpass_custom;
  return values;
}

function customizeValues() {
  return { ...formValues(customizeForm), edits: editor.edits, colors: { ...state.pens } };
}

const AREA_KEYS = ["city", "country", "latitude", "longitude", "distance", "width", "height"];

/** Same map area and page size: edits (in page mm) stay valid. */
function sameArea(a, b) {
  return AREA_KEYS.every((k) => String(a?.[k] ?? "") === String(b?.[k] ?? ""));
}

function formatRadius(m) {
  return m >= 1000 ? `${+(m / 1000).toFixed(1)} km` : `${m} m`;
}

// --- Place and sheet ------------------------------------------------------------

/** Header summary, section meta and enabled state, from what is loaded and what is typed. */
function updatePlace() {
  const loc = state.loaded;
  const typed = locationValues();
  app.dataset.loaded = String(Boolean(loc));
  updatePrintSize();
  customizeFields.disabled = !loc;
  exportBtn.disabled = exportPdfBtn.disabled = !loc || Boolean(state.mainJob);
  $("mode-summary").textContent = loc
    ? `${loc.city}, ${loc.country}`
    : "No map loaded";
  $("mode-summary").dataset.detail = loc ? `${loc.width} × ${loc.height} mm, ${formatRadius(loc.distance)} radius` : "";
  const standard = customizeForm.elements.style.value === "standard";
  // The city is already in the top bar
  $("place-meta").textContent = loc ? `${loc.width} × ${loc.height} mm, ${standard ? "standard" : "plotter"}` : "";
  loadBtn.textContent = loc && sameArea(loc, typed) ? "Reload map" : "Load map";
  for (const chip of document.querySelectorAll(".chip[data-size]")) {
    const size = chip.dataset.size.split("x").map(Number);
    const typedSize = [Number(typed.width), Number(typed.height)].sort((a, b) => a - b);
    chip.setAttribute("aria-pressed", String(size[0] === typedSize[0] && size[1] === typedSize[1]));
  }
  if (!loc) zoom.setPage(Number(typed.width), Number(typed.height));
}

function setLoaded(location) {
  state.loaded = location;
  updatePlace();
}

// --- OpenStreetMap servers ---------------------------------------------------

const serverLabels = new Map([["auto", "Automatic"]]);

function hostnameOf(url) {
  try {
    return new URL(url).host;
  } catch {
    return url;
  }
}

function updateCustomServerVisibility() {
  overpassCustomLabel.hidden = overpassSelect.value !== "custom";
}

function selectServer(url) {
  if ([...overpassSelect.options].some((o) => o.value === url)) {
    overpassSelect.value = url;
  } else if (url) {
    overpassSelect.value = "custom";
    locationForm.elements.overpass_custom.value = url;
  }
  updateCustomServerVisibility();
}

async function loadServers() {
  const res = await fetch("/api/overpass/servers");
  const { default: fallback, servers } = await res.json();
  for (const server of servers) {
    serverLabels.set(server.url, server.label);
    overpassSelect.append(new Option(server.label, server.url));
  }
  overpassSelect.append(new Option("Custom…", "custom"));
  selectServer(loadSaved().overpass_url || fallback);
}

async function checkServers() {
  checkServersBtn.disabled = true;
  checkStatusEl.textContent = "Checking, up to 15 s";
  const custom = overpassSelect.value === "custom" ? locationForm.elements.overpass_custom.value.trim() : null;
  try {
    const { res, data } = await postJson("/api/overpass/check", { custom });
    if (!res.ok) {
      checkStatusEl.textContent = data?.detail || `Check failed (${res.status})`;
      return;
    }
    const items = data.map((r) => {
      const li = document.createElement("li");
      const name = document.createElement("span");
      name.textContent = serverLabels.get(r.url) || hostnameOf(r.url);
      const result = document.createElement("span");
      result.className = r.ok ? "ok" : "bad";
      result.textContent = r.ok ? `${r.ms} ms` : r.error;
      li.append(name, result);
      const option = [...overpassSelect.options].find((o) => o.value === r.url);
      if (option) option.textContent = `${serverLabels.get(r.url)} (${r.ok ? `${r.ms} ms` : "not answering"})`;
      return li;
    });
    serverStatusEl.replaceChildren(...items);
    serverStatusEl.hidden = false;
    const okCount = data.filter((r) => r.ok).length;
    checkStatusEl.textContent = `${okCount} of ${data.length} answered`;
  } catch {
    checkStatusEl.textContent = "Check failed";
  } finally {
    checkServersBtn.disabled = false;
  }
}

// --- Themes ------------------------------------------------------------------

/** The base theme: file names and the --color overrides of exports are relative to it. */
function selectTheme(id) {
  customizeForm.elements.theme.value = id;
  save(formValues(customizeForm));
}

async function loadFonts() {
  const res = await fetch("/api/fonts");
  const { fonts, default: fallback } = await res.json();
  const select = customizeForm.elements.font;
  select.replaceChildren(...fonts.map((name) => new Option(name, name)));
  const wanted = loadSaved().font;
  select.value = fonts.includes(wanted) ? wanted : fallback;
}

// --- Print: colour profiles and safety margin ------------------------------------------

const fmtMm = (n) => Number(n.toFixed(2)).toLocaleString();

function fillProfiles(profiles, wanted) {
  const select = customizeForm.elements.icc_profile;
  const rgb = new Option("RGB (no conversion)", "");
  select.replaceChildren(rgb, ...profiles.map((p) => {
    const option = new Option(`CMYK: ${p.description}`, p.name);
    option.title = p.name;
    return option;
  }));
  select.value = profiles.some((p) => p.name === wanted) ? wanted : "";
}

function profileStatus(message, error = false) {
  const el = $("profile-status");
  el.hidden = !message;
  el.textContent = message;
  el.classList.toggle("error-text", error);
}

async function loadProfiles() {
  const res = await fetch("/api/profiles");
  const { profiles } = await res.json();
  fillProfiles(profiles, loadSaved().icc_profile);
}

async function uploadProfile(file) {
  profileStatus(`Uploading ${file.name}…`);
  const res = await fetch(`/api/profiles?name=${encodeURIComponent(file.name)}`, {
    method: "POST",
    headers: { "Content-Type": "application/octet-stream" },
    body: file,
  });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    profileStatus(`${file.name} was not added: ${data.detail || res.statusText}`, true);
    return;
  }
  fillProfiles(data.profiles, data.name);
  profileStatus(`Added ${data.name} and selected it.`);
  save(formValues(customizeForm));
  updatePrintSize();
}

function showSafetyWarning(unsafe) {
  const el = $("safety-warning");
  const margin = Number(customizeForm.elements.safety_margin.value) || 0;
  el.hidden = !unsafe.length;
  el.textContent = unsafe.map(({ label, distance }) => distance < 0
    ? `${label} runs ${fmtMm(-distance)} mm past the cut.`
    : `${label} is ${fmtMm(distance)} mm from the cut, inside the ${fmtMm(margin)} mm safety margin.`).join(" ");
}

async function loadThemes() {
  const res = await fetch("/api/themes");
  const themes = await res.json();
  const penTheme = $("pen-theme");
  for (const theme of themes) {
    themeColors.set(theme.id, theme.colors);
    const option = new Option(theme.name, theme.id);
    option.title = theme.description;
    penTheme.append(option);
  }
}

// --- Pens -----------------------------------------------------------------------

function savePens() {
  try {
    localStorage.setItem(PENS_KEY, JSON.stringify(state.pens));
  } catch {
    // Storage unavailable: pens reset on reload
  }
}

function loadSavedPens() {
  try {
    return JSON.parse(localStorage.getItem(PENS_KEY)) || null;
  } catch {
    return null;
  }
}

/** Set every pen from a theme (and make it the base theme, so exports pass fewer --color options). */
function pensFromTheme(themeId) {
  const colors = themeColors.get(themeId) || {};
  state.pens = Object.fromEntries(PEN_ELEMENTS.map(([key]) => [key, (colors[key] || "#000000").toLowerCase()]));
  selectTheme(themeId);
  savePens();
  renderPens();
  recolor();
}

function penCount() {
  const visible = PEN_ELEMENTS.filter(([key]) => key !== "bg" && (key === "text" || !editor.layerHidden(key)));
  return new Set(visible.map(([key]) => state.pens[key])).size;
}

function renderPens() {
  const list = $("pens");
  if (!list.childElementCount) {
    for (const [key, label] of PEN_ELEMENTS) {
      const row = document.createElement("li");
      row.className = "pen";
      row.dataset.key = key;
      const color = document.createElement("input");
      color.type = "color";
      color.setAttribute("aria-label", key === "bg" ? "Background colour" : `${label} pen colour`);
      color.addEventListener("input", () => {
        state.pens[key] = color.value.toLowerCase();
        savePens();
        recolor();
        renderPens();
      });
      const name = document.createElement("span");
      name.className = "pen-name";
      name.textContent = label;
      row.append(color, name);
      if (!NO_TOGGLE.has(key)) {
        const toggle = document.createElement("label");
        toggle.className = "switch";
        toggle.title = `Draw ${label.toLowerCase()}`;
        const box = document.createElement("input");
        box.type = "checkbox";
        box.setAttribute("aria-label", `Draw ${label.toLowerCase()}`);
        box.addEventListener("change", () => editor.setLayerVisible(key, box.checked));
        toggle.append(box);
        row.append(toggle);
      }
      list.append(row);
    }
  }
  for (const row of list.children) {
    const key = row.dataset.key;
    if (key === "bg") row.hidden = customizeForm.elements.style.value !== "standard";
    row.querySelector('input[type="color"]').value = state.pens[key] || "#000000";
    const box = row.querySelector('input[type="checkbox"]');
    if (box) {
      box.checked = !editor.layerHidden(key);
      row.classList.toggle("off", !box.checked);
    }
  }
  const count = penCount();
  $("pen-count").textContent = `${count} pen${count === 1 ? "" : "s"}`;
}

/**
 * Apply pen colours and hidden layers to the inline preview SVG at once. Hiding is instant;
 * the queued redraw then fills the gaps the hidden layer leaves in the layers below it.
 */
function recolor() {
  for (const g of $("preview-svg").querySelectorAll("g[data-key]")) {
    const color = state.pens[g.dataset.key];
    // Standard mode fills the background, water, parks and letters; everything else (and every plotter path) is a stroke
    const fill = g.getAttribute("fill");
    if (color) g.style[fill && fill !== "none" ? "fill" : "stroke"] = color;
    g.style.display = editor.layerHidden(g.dataset.key) ? "none" : "";
  }
}

// --- Job streaming -------------------------------------------------------------

function follow(job, onLine, onStatus) {
  const events = new EventSource(`/api/jobs/${job.id}/events`);
  events.onmessage = (e) => {
    const msg = JSON.parse(e.data);
    if (msg.type === "line") {
      onLine(msg.text);
    } else if (msg.type === "status") {
      events.close();
      onStatus(msg);
    }
  };
  return events;
}

function setStatusText(el, status, running) {
  el.className = `status ${status}`;
  el.textContent = { running, succeeded: "Done", failed: "Failed", cancelled: "Cancelled" }[status] ?? "";
}

function showConsole(open) {
  jobEl.hidden = !open;
  showLogBtn.hidden = open || !commandEl.textContent;
}

function showMainJob(job, title) {
  state.mainJob = job;
  showConsole(true);
  jobTitleEl.textContent = title;
  commandEl.textContent = job.command;
  logEl.textContent = "";
  logEl.hidden = false;
  resultsEl.replaceChildren();
  cancelBtn.hidden = job.status !== "running";
  setStatusText(jobStatusEl, job.status, "Running");
  loadBtn.disabled = job.status === "running";
  updatePlace();
  if (state.mainEvents) state.mainEvents.close();
  state.mainEvents = follow(job, (line) => appendLog(logEl, line), (summary) => finishMainJob(summary));
}

function finishMainJob(job) {
  state.mainJob = null;
  state.mainEvents = null;
  cancelBtn.hidden = true;
  loadBtn.disabled = false;
  setStatusText(jobStatusEl, job.status, "Running");
  if (job.kind === "load") {
    setStatusText(loadStatusEl, job.status, "Loading");
    if (job.status === "succeeded") {
      setLoaded(state.loadingLocation);
      placeSection.open = false;
      pensFromTheme(customizeForm.elements.theme.value);
      showPreview(job.preview);
      refreshLayout().then(() => zoom.fit());
      showConsole(false);
    }
  } else {
    setStatusText(exportStatusEl, job.status, "Exporting");
    if (job.status === "succeeded") {
      const kind = job.files.every((f) => f.toLowerCase().endsWith(".pdf")) ? "PDF" : "SVG";
      jobTitleEl.textContent = job.files.length === 1 ? `Exported 1 ${kind}` : `Exported ${job.files.length} ${kind}s`;
      logEl.hidden = true;
    }
    resultsEl.replaceChildren(...job.files.map((name) => posterCard({ name })));
    loadHistory();
  }
  updatePlace();
  if (state.previewPending && state.loaded) schedulePreview(0);
}

// --- Load ------------------------------------------------------------------------

async function loadMap(e) {
  e?.preventDefault();
  clearErrors(locationForm, locationBanner);
  const values = locationValues();
  if (state.loaded && !sameArea(state.loaded, values) && !editor.isEmpty()) {
    if (!confirm("Loading a different place or sheet size clears your edits. Continue?")) return;
  }
  save(values);
  const { res, data } = await postJson("/api/load", {
    ...values,
    theme: customizeForm.elements.theme.value,
    style: customizeForm.elements.style.value,
    ...textOptions(),
  });
  if (res.status === 422) {
    showErrors(locationForm, locationBanner, data?.errors || {});
    return;
  }
  if (!res.ok) {
    showBanner(locationBanner, data?.detail || `Request failed (${res.status})`);
    return;
  }
  if (!state.loaded || !sameArea(state.loaded, values)) editor.clear();
  state.loadingLocation = values;
  setStatusText(loadStatusEl, "running", "Loading");
  showMainJob(data, `Loading ${values.city}`);
}

// --- Previews ----------------------------------------------------------------------

function showPreview(preview) {
  if (!preview) return;
  // Inline, so pen colours can be applied without a re-render. White paper, no background.
  const inline = $("preview-svg");
  const version = ++state.previewVersion;
  fetch(preview.url).then((res) => res.text()).then((text) => {
    if (version !== state.previewVersion) return;  // a newer preview is already shown
    const svg = new DOMParser().parseFromString(text, "image/svg+xml").documentElement;
    if (svg.nodeName !== "svg") return;
    inline.replaceChildren(document.importNode(svg, true));
    inline.hidden = false;
    recolor();
  });
  stageEl.classList.remove("outdated");
  previewState.classList.remove("error");
  previewState.textContent = state.loaded
    ? `${state.loaded.width} × ${state.loaded.height} mm, ` +
      (customizeForm.elements.style.value === "standard" ? "standard mode as exported" : "the exact pen paths of the export")
    : "";
}

function previewError(message) {
  stageEl.classList.add("outdated");
  previewState.classList.add("error");
  previewState.textContent = `Preview not updated: ${message}`;
}

// One redraw runs at a time. Changes made meanwhile are collected into a single
// follow-up redraw, instead of restarting the running one on every click.

function updatePreviewBusy() {
  const waiting = Boolean(state.previewTimer);
  const running = state.previewBusy;
  const busy = waiting || running;
  previewBusy.hidden = !busy;
  stageEl.classList.toggle("redrawing", busy);
  if (!busy) return;
  $("busy-title").textContent = running ? "Redrawing preview" : "Changes waiting";
  $("busy-detail").textContent = running && state.previewQueued
    ? "Your newer changes follow right after"
    : running ? "Keep editing; changes are queued" : "Redrawing in a moment";
}

function setPreviewBusy(busy) {
  state.previewBusy = busy;
  updatePreviewBusy();
}

function schedulePreview(delay = PREVIEW_DEBOUNCE) {
  if (!state.loaded) return;
  clearTimeout(state.previewTimer);
  if (state.previewBusy) {
    // A redraw is running: remember the change, it starts when that one finishes
    state.previewTimer = null;
    state.previewQueued = true;
    updatePreviewBusy();
    return;
  }
  state.previewTimer = setTimeout(() => {
    state.previewTimer = null;
    requestPreview();
  }, delay);
  updatePreviewBusy();
}

async function requestPreview() {
  if (state.previewBusy) {
    state.previewQueued = true;
    updatePreviewBusy();
    return;
  }
  state.previewQueued = false;
  setPreviewBusy(true);
  clearErrors(customizeForm, customizeBanner);
  const { res, data } = await postJson("/api/preview", customizeValues());
  if (res.status === 422) {
    setPreviewBusy(false);
    const errors = data?.errors || {};
    showErrors(customizeForm, customizeBanner, errors);
    previewError(Object.values(errors).join("; ") || "invalid settings");
    runQueuedPreview();
    return;
  }
  if (res.status === 409 && state.mainJob) {
    setPreviewBusy(false);
    state.previewPending = true;  // runs again after the load/export
    return;
  }
  if (!res.ok) {
    setPreviewBusy(false);
    previewError(data?.detail || `request failed (${res.status})`);
    runQueuedPreview();
    return;
  }
  state.previewPending = false;
  const job = data;
  state.previewJob = job;
  const lines = [];
  if (state.previewEvents) state.previewEvents.close();
  state.previewEvents = follow(job, (line) => lines.push(line), (summary) => finishPreview(summary, lines));
}

function runQueuedPreview() {
  if (state.previewQueued && state.loaded) {
    state.previewQueued = false;
    requestPreview();
  }
}

function finishPreview(job, lines) {
  if (state.previewJob?.id !== job.id) return;  // superseded by a newer preview
  state.previewJob = null;
  state.previewEvents = null;
  setPreviewBusy(false);
  if (job.status === "succeeded") {
    previewLog.hidden = true;
    showPreview(job.preview);
  } else if (job.status === "failed") {
    previewError("the redraw failed. Showing the last good preview; output below.");
    previewLog.textContent = lines.join("\n");
    previewLog.hidden = false;
    if (job.not_cached) offerReload();
  }
  runQueuedPreview();
}

function offerReload() {
  customizeBanner.replaceChildren("The map data for this place is no longer cached. ");
  const btn = document.createElement("button");
  btn.type = "button";
  btn.className = "quiet small";
  btn.textContent = "Reload map";
  btn.addEventListener("click", () => loadMap());
  customizeBanner.append(btn);
  customizeBanner.hidden = false;
}

let layoutTimer = null;

/** The text options (text boxes and the first preview depend on them). */
function textOptions() {
  const { font, line_font, title_fill, text_knockout } = customizeForm.elements;
  return {
    font: font.value, line_font: line_font.value, title_fill: title_fill.value, text_knockout: text_knockout.value,
  };
}

async function refreshLayout() {
  if (!state.loaded) return;
  const values = formValues(customizeForm);
  const { res, data } = await postJson("/api/layout", {
    display_city: values.display_city,
    display_country: values.display_country,
    country_label: values.country_label,
    style: values.style,
    ...textOptions(),
  });
  if (res.ok) {
    zoom.setPage(data.width, data.height);
    editor.setPage(data.width, data.height, data.boxes);
  }
}

/**
 * "Data format" of the PDF (the sheet plus the bleed on every side, as print shops list it),
 * the safety margin from the cut and from the PDF edge, and the editor's print guides.
 */
function updatePrintSize() {
  const { elements } = customizeForm;
  const sheet = state.loaded || locationValues();
  const bleed = Math.max(0, Number(elements.bleed.value) || 0);
  const safety = Math.max(0, Number(elements.safety_margin.value) || 0);
  const fmt = fmtMm;
  const [w, h] = [Number(sheet.width), Number(sheet.height)];
  editor.setPrint({
    active: elements.style.value === "standard" && Boolean(state.loaded),  // Needs the loaded sheet
    guides: elements.show_guides.checked,
    bleed,
    safety,
  });
  if (!(w > 0 && h > 0)) return;
  const size = bleed
    ? `PDF: ${fmt(w + 2 * bleed)} × ${fmt(h + 2 * bleed)} mm, trimmed to ${fmt(w)} × ${fmt(h)} mm.`
    : `PDF: ${fmt(w)} × ${fmt(h)} mm, without bleed.`;
  const margin = safety
    ? ` Text stays ${fmt(safety)} mm inside the cut${bleed ? ` (${fmt(safety + bleed)} mm from the PDF edge)` : ""}.`
    : " No safety margin.";
  $("print-size").textContent = size + margin;
  const colour = elements.icc_profile.value ? "CMYK" : "RGB";
  $("print-meta").textContent = `${bleed ? `${fmt(bleed)} mm bleed` : "no bleed"}, ${colour}`;
}

function customizeChanged(e) {
  if (e?.target?.type === "file") return;  // The profile upload has its own handler
  // Pen colours are applied in the browser; pen visibility goes through the editor's edit list
  if (e?.target?.closest?.("#pens, .pen-presets")) return;
  save(formValues(customizeForm));
  // Export-only options: nothing in the preview changes
  if (["all_themes", "bleed", "safety_margin", "icc_profile", "show_guides"].includes(e?.target?.name)) {
    updatePrintSize();
    return;
  }
  if (["display_city", "display_country", "country_label", "font", "line_font"].includes(e?.target?.name)) {
    clearTimeout(layoutTimer);
    layoutTimer = setTimeout(refreshLayout, PREVIEW_DEBOUNCE);
  }
  schedulePreview();
}

// --- Export ----------------------------------------------------------------------

async function exportPoster(pdf = false) {
  clearErrors(customizeForm, customizeBanner);
  setStatusText(exportStatusEl, "", "");
  const { res, data } = await postJson("/api/export", { ...customizeValues(), pdf });
  if (res.status === 422) {
    showErrors(customizeForm, customizeBanner, data?.errors || {});
    return;
  }
  if (!res.ok) {
    showBanner(customizeBanner, data?.detail || `Request failed (${res.status})`);
    return;
  }
  clearTimeout(state.previewTimer);
  state.previewTimer = null;
  updatePreviewBusy();
  setStatusText(exportStatusEl, "running", "Exporting");
  showMainJob(data, "Exporting");
}

async function cancelJob() {
  if (!state.mainJob) return;
  cancelBtn.disabled = true;
  try {
    await fetch(`/api/jobs/${state.mainJob.id}/cancel`, { method: "POST" });
  } finally {
    cancelBtn.disabled = false;
  }
}

// --- Exported posters ---------------------------------------------------------------

async function loadHistory() {
  const res = await fetch("/api/posters");
  const posters = await res.json();
  historyEl.replaceChildren(...posters.map(posterCard));
  historyEmptyEl.hidden = posters.length > 0;
  $("poster-count").textContent = posters.length ? String(posters.length) : "";
}

function showPosters(open) {
  postersEl.hidden = !open;
  openPostersBtn.setAttribute("aria-expanded", String(open));
  if (open) $("close-posters").focus();
}

// --- Start-up ------------------------------------------------------------------------

async function restore() {
  const session = await (await fetch("/api/session")).json();
  if (session.loaded) {
    setLoaded(session.location);
    placeSection.open = false;
    const saved = loadSavedPens();
    if (saved) {
      // Colours saved before the background existed: take it from the theme
      const bg = themeColors.get(customizeForm.elements.theme.value)?.bg?.toLowerCase() || "#ffffff";
      state.pens = { bg, ...saved };
      renderPens();
    } else {
      pensFromTheme(customizeForm.elements.theme.value);
    }
    showPreview(session.preview);
    await refreshLayout();
  } else {
    updatePlace();
  }
  const job = await (await fetch("/api/jobs/current")).json();
  if (job && job.status === "running" && job.kind !== "preview") {
    if (job.kind === "load") state.loadingLocation = locationValues();
    showMainJob(job, job.kind === "load" ? "Loading map data" : "Exporting");
  }
}

function typing() {
  const el = document.activeElement;
  return ["INPUT", "SELECT", "TEXTAREA"].includes(el?.tagName) && el.type !== "checkbox";
}

function keyDown(e) {
  if (e.key === "Escape" && !postersEl.hidden) {
    showPosters(false);
    openPostersBtn.focus();
    return;
  }
  if (typing() || e.ctrlKey || e.metaKey || e.altKey) return;
  if (e.key === " " && document.activeElement?.tagName !== "BUTTON") {
    if (!state.spaceHeld) {
      state.spaceHeld = true;
      $("viewport").classList.add("space-pan");
    }
    e.preventDefault();
    return;
  }
  if (!state.loaded) return;
  const tool = TOOL_KEYS[e.key.toLowerCase()];
  if (tool) editor.setTool(tool);
  else if (e.key === "+" || e.key === "=") zoom.in();
  else if (e.key === "-") zoom.out();
  else if (e.key === "0") zoom.fit();
}

function keyUp(e) {
  if (e.key === " ") {
    state.spaceHeld = false;
    $("viewport").classList.remove("space-pan");
  }
}

locationForm.addEventListener("submit", loadMap);
locationForm.addEventListener("input", updatePlace);
locationForm.addEventListener("change", () => {
  updateCustomServerVisibility();
  save(locationValues());
  updatePlace();
});
for (const chip of document.querySelectorAll(".chip[data-size]")) {
  chip.addEventListener("click", () => {
    // Keep the current orientation: landscape stays landscape
    const [short, long] = chip.dataset.size.split("x");
    const { width, height } = locationForm.elements;
    const landscape = Number(width.value) > Number(height.value);
    [width.value, height.value] = landscape ? [long, short] : [short, long];
    save(locationValues());
    updatePlace();
  });
}
$("swap-size").addEventListener("click", () => {
  const { width, height } = locationForm.elements;
  [width.value, height.value] = [height.value, width.value];
  save(locationValues());
  updatePlace();
});
customizeForm.addEventListener("change", customizeChanged);
customizeForm.addEventListener("submit", (e) => e.preventDefault());
// The footer options live outside the form element, so their change does not bubble to the form.
// The style changes the preview too; "one SVG per theme" is export-only.
const STYLE_HINTS = {
  plotter: "Pen strokes with hatched fills, ready for the plotter.",
  standard: "Filled water and parks, roads at their real width, for screens and printing.",
};
function updateStyleHint() {
  const style = customizeForm.elements.style.value;
  // Each mode shows its own settings; the other mode's values are kept for switching back
  $("plotter-options").hidden = style === "standard";
  $("print-options").hidden = style !== "standard";
  updatePrintSize();
  $("style-hint").textContent = STYLE_HINTS[style] || "";
  exportPdfBtn.hidden = style !== "standard";  // PDF for print shops; the plotter needs SVG
  // Text options for pen paths only: greyed out (value kept) in standard mode
  for (const label of customizeForm.querySelectorAll(".plotter-only")) {
    label.classList.toggle("off", style === "standard");
    for (const el of label.querySelectorAll("select, input")) el.disabled = style === "standard";
  }
  $("font-hint").textContent = style === "standard"
    ? "Every line is set in the font, the city in bold. Characters it can't draw, such as CJK, are left out. Drag a line on the sheet to move it."
    : "The pen traces the outline of the city in the font's bold; the smaller lines use a single-stroke pen font. Characters a font can't draw, such as CJK, are left out. Drag a line on the sheet to move it.";
  for (const row of $("pens").children) if (row.dataset.key === "bg") row.hidden = style !== "standard";
  // No text background only in standard mode: the pen would draw the map through the letters
  const knockout = customizeForm.elements.text_knockout;
  const none = knockout.querySelector('option[value="none"]');
  none.hidden = none.disabled = style !== "standard";
  if (style !== "standard" && knockout.value === "none") {
    knockout.value = "box";
    save(formValues(customizeForm));
  }
}
customizeForm.elements.all_themes.addEventListener("change", () => save(formValues(customizeForm)));
customizeForm.elements.bleed.addEventListener("input", updatePrintSize);
customizeForm.elements.safety_margin.addEventListener("input", updatePrintSize);
$("upload-profile").addEventListener("click", () => $("profile-file").click());
$("profile-file").addEventListener("change", (e) => {
  const [file] = e.target.files;
  e.target.value = "";
  if (file) uploadProfile(file);
});
for (const radio of customizeForm.elements.style) {
  radio.addEventListener("change", () => {
    save(formValues(customizeForm));
    updateStyleHint();
    updatePlace();
    refreshLayout();  // Standard mode sets the small lines in the font: other boxes
    if (state.loaded) schedulePreview(0);
  });
}
$("pen-theme").addEventListener("change", (e) => {
  if (e.target.value) pensFromTheme(e.target.value);
  e.target.value = "";
});
$("single-pen").addEventListener("click", () => {
  state.pens = Object.fromEntries(PEN_ELEMENTS.map(([key]) => [key, "#000000"]));
  savePens();
  renderPens();
  recolor();
});
$("zoom-in").addEventListener("click", () => zoom.in());
$("zoom-out").addEventListener("click", () => zoom.out());
$("zoom-fit").addEventListener("click", () => zoom.fit());
document.addEventListener("keydown", keyDown);
document.addEventListener("keyup", keyUp);
window.addEventListener("blur", () => keyUp({ key: " " }));
exportBtn.addEventListener("click", () => exportPoster(false));
exportPdfBtn.addEventListener("click", () => exportPoster(true));
cancelBtn.addEventListener("click", cancelJob);
checkServersBtn.addEventListener("click", checkServers);
$("close-job").addEventListener("click", () => showConsole(false));
showLogBtn.addEventListener("click", () => showConsole(true));
openPostersBtn.addEventListener("click", () => showPosters(postersEl.hidden));
$("close-posters").addEventListener("click", () => {
  showPosters(false);
  openPostersBtn.focus();
});
$("copy").addEventListener("click", async () => {
  try {
    await navigator.clipboard.writeText(commandEl.textContent);
    $("copy").textContent = "Copied";
    setTimeout(() => { $("copy").textContent = "Copy command"; }, 1500);
  } catch {
    // Clipboard unavailable: the command stays selectable
  }
});

const saved = loadSaved();
applyValues(locationForm, saved);
applyValues(customizeForm, saved);
updateStyleHint();
updateCustomServerVisibility();
updatePlace();
Promise.all([loadThemes(), loadServers(), loadFonts(), loadProfiles()]).then(restore);
loadHistory();
