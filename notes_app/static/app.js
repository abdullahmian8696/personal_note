// Small progressive enhancements. The app still works without JavaScript.

// 1. Show times in the visitor's own time zone ("5 minutes ago", "3 Dec 2026, 14:33").
const rtf = new Intl.RelativeTimeFormat(undefined, { numeric: "auto" });
const absolute = (d) => d.toLocaleString(undefined, { day: "numeric", month: "short", year: "numeric", hour: "2-digit", minute: "2-digit" });

function relative(d) {
  const seconds = Math.round((d - Date.now()) / 1000);
  const steps = [[60, "second"], [60, "minute"], [24, "hour"], [7, "day"]];
  let value = seconds;
  for (const [size, unit] of steps) {
    if (Math.abs(value) < size) return unit === "second" ? "just now" : rtf.format(value, unit);
    value = Math.round(value / size);
  }
  // Older than a week: short date ("23 Nov"), plus the year if it is not this year.
  const sameYear = d.getFullYear() === new Date().getFullYear();
  return d.toLocaleDateString(undefined, { day: "numeric", month: "short", year: sameYear ? undefined : "numeric" });
}

document.querySelectorAll("time[datetime]").forEach((el) => {
  const d = new Date(el.getAttribute("datetime"));
  if (isNaN(d)) return;
  el.title = absolute(d);
  el.textContent = el.hasAttribute("data-relative") ? relative(d) : absolute(d);
});

// 2. Toast messages: close button + fade out after 5 seconds.
document.querySelectorAll(".toast").forEach((toast) => {
  const hide = () => { toast.classList.add("hide"); setTimeout(() => toast.remove(), 300); };
  toast.querySelector(".toast-close")?.addEventListener("click", hide);
  setTimeout(hide, 5000);
});

// 3. Delete confirmation dialog.
document.querySelectorAll("[data-open]").forEach((btn) => {
  const dialog = document.getElementById(btn.dataset.open);
  btn.addEventListener("click", () => dialog.showModal());
  dialog.querySelectorAll("[data-close]").forEach((c) => c.addEventListener("click", () => dialog.close()));
  dialog.addEventListener("click", (e) => { if (e.target === dialog) dialog.close(); }); // click outside
});

// 4. Show / hide password.
document.querySelectorAll(".password .reveal").forEach((btn) => {
  btn.addEventListener("click", () => {
    const input = btn.previousElementSibling;
    const show = input.type === "password";
    input.type = show ? "text" : "password";
    btn.setAttribute("aria-label", show ? "Hide password" : "Show password");
    btn.classList.toggle("on", show);
  });
});

// 5. Character counter for the note content.
document.querySelectorAll("[data-counter]").forEach((area) => {
  const out = document.getElementById(area.dataset.counter);
  const max = Number(out.dataset.max);
  const update = () => { out.textContent = `${area.value.length.toLocaleString()} / ${max.toLocaleString()}`; };
  area.addEventListener("input", update);
  update();
});

// 6. Sidebar: collapse on desktop (remembered), slide-in drawer on mobile.
const root = document.documentElement;
document.querySelector("[data-sidebar-collapse]")?.addEventListener("click", () => {
  const collapsed = root.classList.toggle("sidebar-collapsed");
  try { localStorage.setItem("sidebar", collapsed ? "collapsed" : "open"); } catch (e) { /* storage blocked */ }
});
const openMenu = () => document.body.classList.add("sidebar-open");
const closeMenu = () => document.body.classList.remove("sidebar-open");
document.querySelectorAll("[data-sidebar-open]").forEach((b) => b.addEventListener("click", openMenu));
document.querySelectorAll("[data-sidebar-close]").forEach((b) => b.addEventListener("click", closeMenu));
document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeMenu(); });

// 7. Greeting based on the visitor's local time.
const greeting = document.querySelector("[data-greeting]");
if (greeting) {
  const h = new Date().getHours();
  greeting.textContent = h < 12 ? "Good morning" : h < 18 ? "Good afternoon" : "Good evening";
}

// 8. Keyboard shortcuts ("/" and Ctrl+K) are in section 17 (command palette).

// 9. Dark mode. "light", "dark" or "system" (follow the device) is saved in this browser.
const media = matchMedia("(prefers-color-scheme: dark)");
const savedTheme = () => { try { return localStorage.getItem("theme") || "system"; } catch (e) { return "system"; } };
function applyTheme(choice) {
  try { localStorage.setItem("theme", choice); } catch (e) { /* storage blocked */ }
  root.dataset.theme = choice === "system" ? (media.matches ? "dark" : "light") : choice;
  document.querySelectorAll("[data-theme-choice]").forEach((b) =>
    b.setAttribute("aria-checked", String(b.dataset.themeChoice === choice)));
}
document.querySelectorAll("[data-theme-toggle]").forEach((btn) =>
  btn.addEventListener("click", () => applyTheme(root.dataset.theme === "dark" ? "light" : "dark")));
document.querySelectorAll("[data-theme-choice]").forEach((btn) =>
  btn.addEventListener("click", () => applyTheme(btn.dataset.themeChoice)));
media.addEventListener("change", () => { if (savedTheme() === "system") applyTheme("system"); });
document.querySelectorAll("[data-theme-choice]").forEach((b) =>
  b.setAttribute("aria-checked", String(b.dataset.themeChoice === savedTheme())));

// 10. Confirmation pop-up for forms with data-confirm="question".
const confirmDialog = document.getElementById("confirm-dialog");
let pendingForm = null;
document.querySelectorAll("form[data-confirm]").forEach((form) => {
  form.addEventListener("submit", (e) => {
    if (form.dataset.confirmed) return;           // already confirmed: let it submit
    e.preventDefault();
    pendingForm = form;
    confirmDialog.querySelector("[data-confirm-text]").textContent = form.dataset.confirm;
    confirmDialog.showModal();
  });
});
confirmDialog?.querySelector("[data-confirm-ok]").addEventListener("click", () => {
  if (!pendingForm) return;
  pendingForm.dataset.confirmed = "1";
  pendingForm.requestSubmit();
});
confirmDialog?.querySelectorAll("[data-close]").forEach((c) => c.addEventListener("click", () => confirmDialog.close()));
confirmDialog?.addEventListener("click", (e) => { if (e.target === confirmDialog) confirmDialog.close(); });

// 11. Warn before leaving a note form with unsaved changes.
//     Autosave and drafts (section 14) send a "notely:saved" event, which clears the warning.
document.querySelectorAll("form[data-warn-unsaved]").forEach((form) => {
  let dirty = false;
  form.addEventListener("input", () => { dirty = true; });
  form.addEventListener("notely:saved", () => { dirty = false; });
  form.addEventListener("submit", () => { dirty = false; });
  window.addEventListener("beforeunload", (e) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } });
});

/* =====================================================================
   TIMERS AND PRODUCTIVITY FEATURES
   12. shared helpers        13. live deadline countdowns   14. autosave + drafts
   15. due-date picker       16. focus (Pomodoro) timer     17. command palette (Ctrl+K)
   18. session timeout warning
   ===================================================================== */

// 12. Shared helpers -------------------------------------------------------
const config = document.getElementById("app-config")?.dataset || {};
const csrfToken = document.querySelector('meta[name="csrf-token"]')?.content || "";
const pad = (n) => String(n).padStart(2, "0");
// Time of our last request to the server (used by the session timeout, section 18).
let lastPing = Date.now();
function serverActivity() {
  lastPing = Date.now();
  try { localStorage.setItem("notely-last-ping", String(lastPing)); } catch (e) { /* ignore */ }
}
const store = {            // localStorage that never throws (private mode, blocked storage)
  get(key, fallback = null) { try { const v = localStorage.getItem(key); return v ? JSON.parse(v) : fallback; } catch (e) { return fallback; } },
  set(key, value) { try { localStorage.setItem(key, JSON.stringify(value)); } catch (e) { /* ignore */ } },
  remove(key) { try { localStorage.removeItem(key); } catch (e) { /* ignore */ } },
};
const ICON_SVG = {
  bell: '<svg class="icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/></svg>',
  timer: '<svg class="icon" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M10 2h4"/><path d="M12 14l3-3"/><circle cx="12" cy="14" r="8"/></svg>',
};

/** Show a small message in the corner, like the server's flash messages. */
function showToast(message, kind = "info", iconName = "bell") {
  const box = document.querySelector(".toasts");
  if (!box) return;
  const toast = document.createElement("div");
  toast.className = `toast toast-${kind}`;
  toast.setAttribute("role", "status");
  toast.innerHTML = ICON_SVG[iconName] || "";
  const text = document.createElement("span");
  text.textContent = message;                 // textContent: never treat user text as HTML
  const close = document.createElement("button");
  close.className = "toast-close"; close.setAttribute("aria-label", "Dismiss"); close.textContent = "×";
  toast.append(text, close);
  box.append(toast);
  const hide = () => { toast.classList.add("hide"); setTimeout(() => toast.remove(), 300); };
  close.addEventListener("click", hide);
  setTimeout(hide, 8000);
}

/** POST a form to our server with the CSRF token, expecting JSON back. */
async function postForm(url, data) {
  const body = data instanceof FormData ? data : new FormData();
  if (!(data instanceof FormData)) Object.entries(data || {}).forEach(([k, v]) => body.append(k, v));
  if (!body.has("csrf_token")) body.append("csrf_token", csrfToken);
  const response = await fetch(url, { method: "POST", body, credentials: "same-origin",
                                      headers: { Accept: "application/json" } });
  serverActivity();                          // any request keeps the session alive (section 18)
  let json = {};
  try { json = await response.json(); } catch (e) { /* not JSON, e.g. logged out */ }
  return { ok: response.ok && json.ok !== false, status: response.status, json };
}

/** "2d 4h", "3h 12m", "12m 08s" */
function formatDuration(ms) {
  let s = Math.floor(Math.abs(ms) / 1000);
  const d = Math.floor(s / 86400); s %= 86400;
  const h = Math.floor(s / 3600); s %= 3600;
  const m = Math.floor(s / 60); s %= 60;
  if (d) return `${d}d ${h}h`;
  if (h) return `${h}h ${pad(m)}m`;
  return `${m}m ${pad(s)}s`;
}

// One timer for the whole page: everything that changes every second subscribes here.
const tickers = [];
const onTick = (fn) => { tickers.push(fn); fn(); };
setInterval(() => tickers.forEach((fn) => fn()), 1000);

// 13. Live deadline countdowns + reminders ---------------------------------
const SOON_MS = 24 * 3600 * 1000;

function deadlineState(dueMs, done) {
  if (done) return "done";
  const left = dueMs - Date.now();
  if (left < 0) return "overdue";
  return left <= SOON_MS ? "soon" : "later";
}

onTick(() => {
  // Small chips: "Due in 2h 15m", "Overdue by 3h 04m", "Done"
  document.querySelectorAll("[data-due]").forEach((chip) => {
    const due = Date.parse(chip.dataset.due);
    if (isNaN(due)) return;
    const done = chip.dataset.done === "1";
    const state = deadlineState(due, done);
    chip.className = `due due-${state}`;
    const text = chip.querySelector("[data-due-text]");
    text.textContent = done ? "Done" : state === "overdue"
      ? `Overdue by ${formatDuration(due - Date.now())}` : `Due in ${formatDuration(due - Date.now())}`;
    const row = chip.closest(".deadline-row");
    if (row) row.className = `deadline-row deadline-${state}`;
  });
  // Big countdown on the note page: days : hours : minutes : seconds
  document.querySelectorAll("[data-countdown]").forEach((box) => {
    const due = Date.parse(box.dataset.countdown);
    const done = box.dataset.done === "1";
    const state = deadlineState(due, done);
    box.className = `task-banner task-${state}`;
    if (done) return;
    let s = Math.floor(Math.abs(due - Date.now()) / 1000);
    const parts = { days: Math.floor(s / 86400), hours: Math.floor((s % 86400) / 3600),
                    minutes: Math.floor((s % 3600) / 60), seconds: s % 60 };
    Object.entries(parts).forEach(([key, value]) => {
      const el = box.querySelector(`[data-cd="${key}"]`);
      if (el) el.textContent = pad(value);
    });
    box.querySelector("[data-countdown-label]").textContent = state === "overdue" ? "Overdue by" : "Time left";
  });
});

// Reminders: a notification 15 minutes before and at the deadline (while Notely is open).
function remind(id, title, kind, dueMs) {
  const key = `notely-reminded-${id}-${kind}-${dueMs}`;
  try { if (sessionStorage.getItem(key)) return; sessionStorage.setItem(key, "1"); } catch (e) { /* ignore */ }
  const message = kind === "soon" ? `“${title}” is due in 15 minutes.` : `“${title}” is due now.`;
  showToast(message, "info", "bell");
  if ("Notification" in window && Notification.permission === "granted") {
    new Notification("Notely reminder", { body: message, icon: "/static/favicon.svg", tag: key });
  }
}
const scheduled = new Set();
document.querySelectorAll("[data-due][data-note-id]").forEach((chip) => {
  const id = chip.dataset.noteId;
  const due = Date.parse(chip.dataset.due);
  if (chip.dataset.done === "1" || scheduled.has(id) || isNaN(due)) return;
  scheduled.add(id);
  const title = chip.dataset.noteTitle;
  const plan = [["soon", due - 15 * 60 * 1000], ["now", due]];
  plan.forEach(([kind, at]) => {
    const wait = at - Date.now();
    if (wait > 0 && wait < SOON_MS) setTimeout(() => remind(id, title, kind, due), wait);
  });
});
const remindersButton = document.querySelector("[data-enable-reminders]");
if (remindersButton && "Notification" in window && Notification.permission === "default") {
  remindersButton.hidden = false;
  remindersButton.addEventListener("click", async () => {
    const result = await Notification.requestPermission();
    remindersButton.hidden = true;
    showToast(result === "granted" ? "Reminders are on. You’ll be notified before deadlines."
                                   : "Reminders stay off. You can allow notifications in your browser settings.");
  });
}

// 15. Due-date picker: local time <-> UTC, quick presets --------------------
const toLocalInput = (date) =>
  `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
const dueInput = document.getElementById("due_at");
if (dueInput) {
  if (dueInput.dataset.utc) dueInput.value = toLocalInput(new Date(dueInput.dataset.utc));
  document.querySelectorAll("[data-due-preset]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const d = new Date();
      const preset = btn.dataset.duePreset;
      if (preset === "today") { d.setHours(18, 0, 0, 0); if (d < new Date()) d.setDate(d.getDate() + 1); }
      if (preset === "tomorrow") { d.setDate(d.getDate() + 1); d.setHours(9, 0, 0, 0); }
      if (preset === "week") { d.setDate(d.getDate() + 7); d.setSeconds(0, 0); }
      dueInput.value = preset === "clear" ? "" : toLocalInput(d);
      dueInput.dispatchEvent(new Event("input", { bubbles: true }));
    });
  });
}
/** Tell the server our time-zone offset for the chosen date (handles summer time). */
function setOffset(form) {
  const field = form.querySelector("[data-tz-offset]");
  if (!field) return;
  const value = form.querySelector("#due_at")?.value;
  field.value = (value ? new Date(value) : new Date()).getTimezoneOffset();
}
document.querySelectorAll("form [data-tz-offset]").forEach((field) =>
  field.form.addEventListener("submit", () => setOffset(field.form)));

// 14. Autosave (edit page) and drafts (new note page) -----------------------
document.querySelectorAll("form[data-autosave-url], form[data-draft-key]").forEach((form) => {
  const status = form.querySelector("[data-save-status] span");
  const statusBox = form.querySelector("[data-save-status]");
  let timer = null, savedAt = null, saving = false;
  const setStatus = (text, kind = "") => { status.textContent = text; statusBox.dataset.state = kind; };
  onTick(() => {          // "Saved just now" -> "Saved 25s ago"
    if (!savedAt || saving || statusBox.dataset.state !== "saved") return;
    const s = Math.round((Date.now() - savedAt) / 1000);
    const label = form.dataset.autosaveUrl ? "Saved" : "Draft saved";
    status.textContent = s < 5 ? `${label} just now` : s < 60 ? `${label} ${s}s ago` : `${label} ${Math.round(s / 60)}m ago`;
  });

  if (form.dataset.autosaveUrl) {
    // Edit page: save to the server 1.5 s after the user stops typing.
    async function save() {
      clearTimeout(timer);
      saving = true;
      setOffset(form);
      setStatus("Saving…", "saving");
      try {
        const result = await postForm(form.dataset.autosaveUrl, new FormData(form));
        if (result.ok) {
          savedAt = Date.now();
          setStatus("Saved just now", "saved");
          form.dispatchEvent(new Event("notely:saved"));
        } else if (result.status === 400) {
          setStatus(`Not saved: ${result.json.error || "please check the form"}`, "error");
        } else {
          setStatus("Couldn’t save. Retrying…", "error");
          timer = setTimeout(save, 5000);
        }
      } catch (e) {
        setStatus("You’re offline. Retrying…", "error");
        timer = setTimeout(save, 5000);
      }
      saving = false;
    }
    form.addEventListener("input", () => {
      setStatus("Unsaved changes", "dirty");
      clearTimeout(timer);
      timer = setTimeout(save, 1500);
    });
    form.addEventListener("keydown", (e) => {          // Ctrl+S saves right away
      if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "s") { e.preventDefault(); save(); }
    });
    return;
  }

  // New note page: keep a draft in this browser so nothing is lost if the tab closes.
  const key = form.dataset.draftKey;
  const fields = ["title", "content", "due_at"];
  const readForm = () => {
    const data = {};
    fields.forEach((name) => { data[name] = form.elements[name]?.value || ""; });
    data.category = form.querySelector('input[name="category"]:checked')?.value || "personal";
    return data;
  };
  form.addEventListener("input", () => {
    clearTimeout(timer);
    timer = setTimeout(() => {
      const data = readForm();
      if (!data.title && !data.content) { store.remove(key); return; }
      store.set(key, { ...data, savedAt: Date.now() });
      savedAt = Date.now();
      setStatus("Draft saved just now", "saved");
      form.dispatchEvent(new Event("notely:saved"));
    }, 700);
  });
  form.addEventListener("submit", () => store.remove(key));

  const draft = store.get(key);
  const banner = document.querySelector("[data-draft-banner]");
  const emptyForm = !form.elements.title.value && !form.elements.content.value;
  if (draft && banner && emptyForm) {
    banner.hidden = false;
    banner.querySelector("[data-draft-time]").textContent =
      new Date(draft.savedAt).toLocaleString(undefined, { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" });
    banner.querySelector("[data-draft-restore]").addEventListener("click", () => {
      fields.forEach((name) => { if (form.elements[name]) form.elements[name].value = draft[name] || ""; });
      const radio = form.querySelector(`input[name="category"][value="${CSS.escape(draft.category || "personal")}"]`);
      if (radio) radio.checked = true;
      form.elements.content.dispatchEvent(new Event("input", { bubbles: true }));
      banner.hidden = true;
    });
    banner.querySelector("[data-draft-discard]").addEventListener("click", () => {
      store.remove(key); banner.hidden = true;
    });
  }
});

// 16. Focus (Pomodoro) timer -------------------------------------------------
// The state is kept in localStorage, so the timer keeps running while you move
// between pages (and stays in sync between tabs).
const FOCUS_KEY = "notely-focus";
const MODES = {
  focus: { minutes: 25, label: "Focus" },
  short: { minutes: 5, label: "Short break" },
  long: { minutes: 15, label: "Long break" },
};
const RING = 2 * Math.PI * 52;
const PLAY_SVG = '<svg class="icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M6 3l14 9-14 9V3z"/></svg>';
const PAUSE_SVG = '<svg class="icon" width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="6" y="4" width="4" height="16" rx="1"/><rect x="14" y="4" width="4" height="16" rx="1"/></svg>';
const focusEl = document.querySelector("[data-focus]");
const fullMs = (mode) => MODES[mode].minutes * 60 * 1000;
const todayKey = () => new Date().toLocaleDateString("en-CA");          // "2026-12-20"
let focus = store.get(FOCUS_KEY, null) || { mode: "focus", running: false, remaining: fullMs("focus"), rounds: 0 };
const baseTitle = document.title;

function saveFocus() { store.set(FOCUS_KEY, focus); }
function focusLeft() { return focus.running ? Math.max(0, focus.endsAt - Date.now()) : focus.remaining; }
function todayStats() {
  const t = store.get("notely-focus-today", {});
  return t.date === todayKey() ? t : { date: todayKey(), sessions: 0, minutes: 0 };
}

function beep() {
  try {
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    [0, 0.25, 0.5].forEach((delay) => {
      const osc = ctx.createOscillator(), gain = ctx.createGain();
      osc.frequency.value = 880; osc.connect(gain); gain.connect(ctx.destination);
      gain.gain.setValueAtTime(0.18, ctx.currentTime + delay);
      gain.gain.exponentialRampToValueAtTime(0.001, ctx.currentTime + delay + 0.2);
      osc.start(ctx.currentTime + delay); osc.stop(ctx.currentTime + delay + 0.2);
    });
  } catch (e) { /* no audio available */ }
}

function switchMode(mode) {
  focus = { ...focus, mode, running: false, remaining: fullMs(mode) };
  delete focus.endsAt;
  saveFocus(); renderFocus();
}

function startFocus() {
  if (!focus.running) {
    if ("Notification" in window && Notification.permission === "default") Notification.requestPermission();
    focus.running = true;
    focus.endsAt = Date.now() + focus.remaining;
    saveFocus(); renderFocus();
  }
}

function pauseFocus() {
  focus.remaining = focusLeft();
  focus.running = false;
  delete focus.endsAt;
  saveFocus(); renderFocus();
}

async function completeFocus() {
  // Re-read the shared state first: another tab may have finished this session already.
  const latest = store.get(FOCUS_KEY, focus);
  if (!latest.running || latest.endsAt !== focus.endsAt) { focus = latest; renderFocus(); return; }
  const finished = focus.mode;
  let next;
  if (finished === "focus") {
    focus.rounds = (focus.rounds || 0) + 1;
    next = focus.rounds % 4 === 0 ? "long" : "short";   // every 4th break is a long one
  } else {
    next = "focus";
  }
  switchMode(next);
  beep();
  const message = finished === "focus" ? "Focus session complete. Time for a break!"
                                       : "Break is over. Ready to focus again?";
  showToast(message, "success", "timer");
  if ("Notification" in window && Notification.permission === "granted") {
    new Notification("Notely focus timer", { body: message, icon: "/static/favicon.svg" });
  }
  if (finished === "focus") {
    const t = todayStats();
    store.set("notely-focus-today", { ...t, sessions: t.sessions + 1, minutes: t.minutes + MODES.focus.minutes });
    if (config.focusUrl) {
      try { await postForm(config.focusUrl, { minutes: MODES.focus.minutes }); } catch (e) { /* offline */ }
    }
  }
  renderFocus();
}

function renderFocus() {
  const left = focusLeft();
  const time = `${pad(Math.floor(left / 60000))}:${pad(Math.floor((left % 60000) / 1000))}`;
  const label = focus.running ? MODES[focus.mode].label
    : left < fullMs(focus.mode) ? "Paused" : `Ready: ${MODES[focus.mode].label.toLowerCase()}`;
  const active = focus.running || left < fullMs(focus.mode);
  document.title = focus.running ? `⏱ ${time} · ${baseTitle}` : baseTitle;
  document.querySelectorAll("[data-focus-mirror]").forEach((el) => { el.textContent = time; });
  document.querySelectorAll("[data-focus-mirror-label]").forEach((el) => { el.textContent = label; });
  document.querySelectorAll("[data-focus-quickstart]").forEach((btn) => {
    btn.querySelector("svg").outerHTML = focus.running ? PAUSE_SVG : PLAY_SVG;
    btn.lastChild.textContent = focus.running ? " Pause focus session"
      : active ? " Resume focus session" : " Start a focus session";
  });
  if (!focusEl) return;
  focusEl.querySelector("[data-focus-pill]").textContent = active ? time : "Focus";
  focusEl.classList.toggle("is-running", focus.running);
  focusEl.classList.toggle("is-paused", !focus.running && active);
  focusEl.classList.toggle("is-break", focus.mode !== "focus");
  focusEl.querySelector("[data-focus-time]").textContent = time;
  focusEl.querySelector("[data-focus-label]").textContent = label;
  const ring = focusEl.querySelector("[data-focus-ring]");
  ring.style.strokeDasharray = RING;
  ring.style.strokeDashoffset = RING * (left / fullMs(focus.mode));
  const start = focusEl.querySelector("[data-focus-start]");
  start.querySelector("span").textContent = focus.running ? "Pause" : active ? "Resume" : "Start";
  start.querySelector("svg").outerHTML = focus.running ? PAUSE_SVG : PLAY_SVG;
  focusEl.querySelectorAll("[data-focus-mode]").forEach((b) =>
    b.setAttribute("aria-selected", String(b.dataset.focusMode === focus.mode)));
  const t = todayStats();
  focusEl.querySelector("[data-focus-today]").textContent =
    `${t.sessions} session${t.sessions === 1 ? "" : "s"} today · ${t.minutes} min focused`;
}

function openFocusPanel(open) {
  if (!focusEl) return;
  const panel = focusEl.querySelector("[data-focus-panel]");
  panel.hidden = !open;
  focusEl.querySelector("[data-focus-toggle]").setAttribute("aria-expanded", String(open));
}

if (focusEl) {
  focusEl.querySelector("[data-focus-toggle]").addEventListener("click", (e) => {
    e.stopPropagation();
    openFocusPanel(focusEl.querySelector("[data-focus-panel]").hidden);
  });
  focusEl.querySelector("[data-focus-start]").addEventListener("click", () =>
    (focus.running ? pauseFocus() : startFocus()));
  focusEl.querySelector("[data-focus-reset]").addEventListener("click", () => switchMode(focus.mode));
  focusEl.querySelector("[data-focus-skip]").addEventListener("click", () =>
    switchMode(focus.mode === "focus" ? "short" : "focus"));
  focusEl.querySelectorAll("[data-focus-mode]").forEach((b) =>
    b.addEventListener("click", () => switchMode(b.dataset.focusMode)));
  document.addEventListener("click", (e) => { if (!focusEl.contains(e.target)) openFocusPanel(false); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") openFocusPanel(false); });
}
document.querySelectorAll("[data-focus-quickstart]").forEach((b) => b.addEventListener("click", (e) => {
  e.stopPropagation();
  if (focus.running) { pauseFocus(); return; }
  if (focus.mode !== "focus" && focusLeft() === fullMs(focus.mode)) switchMode("focus");
  startFocus();
}));
window.addEventListener("storage", (e) => {      // another tab changed the timer
  if (e.key === FOCUS_KEY) { focus = store.get(FOCUS_KEY, focus); renderFocus(); }
});
onTick(() => {
  if (focus.running && focusLeft() <= 0) completeFocus();
  else renderFocus();
});

// 17. Command palette (Ctrl+K) -------------------------------------------------
const palette = document.getElementById("palette");
if (palette) {
  const input = palette.querySelector("[data-palette-input]");
  const list = palette.querySelector("[data-palette-results]");
  const actions = JSON.parse(document.getElementById("palette-actions").textContent);
  const iconFor = (name) => {
    const el = document.querySelector(`#palette-icons`).content.querySelector(`[data-icon="${name}"] svg`);
    return el ? el.cloneNode(true) : document.createElement("span");
  };
  let items = [], active = 0, requestId = 0, searchTimer = null, noteResults = [];

  // Put text in an element and highlight the part that matches the query (safely).
  function highlighted(el, text, query) {
    const i = query ? text.toLowerCase().indexOf(query.toLowerCase()) : -1;
    if (i < 0) { el.textContent = text; return; }
    const mark = document.createElement("mark");
    mark.textContent = text.slice(i, i + query.length);
    el.append(document.createTextNode(text.slice(0, i)), mark, document.createTextNode(text.slice(i + query.length)));
  }

  function render() {
    const q = input.value.trim();
    const matchedActions = actions.filter((a) => !q || a.label.toLowerCase().includes(q.toLowerCase()));
    items = [];
    list.replaceChildren();
    const section = (title) => {
      const h = document.createElement("div"); h.className = "palette-section"; h.textContent = title;
      list.append(h);
    };
    if (noteResults.length) {
      section(q ? "Notes" : "Recent notes");
      noteResults.forEach((n) => items.push({ kind: "note", data: n, url: n.url }));
    }
    const firstAction = items.length;
    matchedActions.forEach((a) => items.push({ kind: "action", data: a, url: a.url }));
    // "Search all notes" is always the last option
    if (q) items.push({ kind: "search", url: `/notes/?q=${encodeURIComponent(q)}`, label: `Search all notes for “${q}”` });
    items.forEach((item, index) => {
      if (index === firstAction && matchedActions.length) section("Actions");
      if (item.kind === "search") section("Search");
      const row = document.createElement("a");
      row.className = "palette-item"; row.href = item.url.startsWith("js:") ? "#" : item.url;
      row.setAttribute("role", "option"); row.dataset.index = index;
      const main = document.createElement("span"); main.className = "palette-main";
      const title = document.createElement("strong");
      const meta = document.createElement("small");
      if (item.kind === "note") {
        row.append(iconFor("notes"));
        highlighted(title, item.data.title, q);
        meta.textContent = [item.data.category_label, item.data.done ? "Done" : "", item.data.snippet].filter(Boolean).join(" · ");
      } else if (item.kind === "search") {
        row.append(iconFor("search"));
        title.textContent = item.label;
        meta.textContent = "Open the notes page with these results";
      } else {
        row.append(iconFor(item.data.icon));
        highlighted(title, item.data.label, q);
        meta.textContent = item.data.hint;
      }
      main.append(title, meta);
      row.append(main, iconFor("arrow-right"));
      row.addEventListener("mousemove", () => select(index));
      row.addEventListener("click", (e) => { e.preventDefault(); go(item); });
      list.append(row);
    });
    if (!items.length) {
      const empty = document.createElement("p"); empty.className = "palette-empty";
      empty.textContent = `No results for “${q}”`; list.append(empty);
    }
    select(Math.min(active, Math.max(items.length - 1, 0)));
  }

  function select(index) {
    active = index;
    list.querySelectorAll(".palette-item").forEach((row) => {
      const on = Number(row.dataset.index) === index;
      row.setAttribute("aria-selected", String(on));
      if (on) row.scrollIntoView({ block: "nearest" });
    });
  }

  function search() {
    const q = input.value.trim();
    const id = ++requestId;
    fetch(`${config.searchUrl}?q=${encodeURIComponent(q)}`, { credentials: "same-origin" })
      .then((r) => r.json())
      .then((data) => { if (id === requestId) { noteResults = data.results || []; render(); } })
      .catch(() => {});
  }

  function go(item) {
    palette.close();
    if (item.url === "js:theme") return applyTheme(root.dataset.theme === "dark" ? "light" : "dark");
    if (item.url === "js:focus") { startFocus(); openFocusPanel(true); return; }
    window.location.href = item.url;
  }

  window.openPalette = function openPalette() {
    if (palette.open) return;
    input.value = ""; active = 0; noteResults = [];
    palette.showModal();
    render(); search();
    input.focus();
  };

  input.addEventListener("input", () => { active = 0; render(); clearTimeout(searchTimer); searchTimer = setTimeout(search, 120); });
  input.addEventListener("keydown", (e) => {
    if (e.key === "ArrowDown") { e.preventDefault(); select((active + 1) % Math.max(items.length, 1)); }
    if (e.key === "ArrowUp") { e.preventDefault(); select((active - 1 + items.length) % Math.max(items.length, 1)); }
    if (e.key === "Enter" && items[active]) { e.preventDefault(); go(items[active]); }
  });
  palette.addEventListener("click", (e) => { if (e.target === palette) palette.close(); });
  document.querySelectorAll("[data-palette-open]").forEach((el) =>
    el.addEventListener("click", (e) => { e.preventDefault(); openPalette(); }));
  document.addEventListener("keydown", (e) => {
    const typing = ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName);
    if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === "k") { e.preventDefault(); openPalette(); }
    else if (e.key === "/" && !typing) { e.preventDefault(); openPalette(); }
  });
}

// 18. Session timeout warning -------------------------------------------------
// The server logs a user out after IDLE_TIMEOUT_MINUTES without any request.
// While the user is active we "ping" the server now and then; when they are
// idle, a countdown appears 60 seconds before the logout.
const idleTimeout = Number(config.idleTimeout || 0) * 1000;
let lastActivity = Date.now(), pinging = false;
if (idleTimeout) {
  serverActivity();                                        // loading this page was a request
  const dialog = document.getElementById("timeout-dialog");
  const warnMs = Math.min(60000, idleTimeout / 2);
  const pingEvery = Math.min(5 * 60000, idleTimeout / 3);
  const sharedPing = () => {                               // another tab may have pinged
    try { return Math.max(lastPing, Number(localStorage.getItem("notely-last-ping")) || 0); } catch (e) { return lastPing; }
  };
  async function ping() {
    if (pinging) return;
    pinging = true;
    try {
      const r = await fetch(config.pingUrl, { credentials: "same-origin", headers: { Accept: "application/json" } });
      if (r.status === 401) { window.location.reload(); return; }   // already logged out
      serverActivity();
      if (dialog.open) dialog.close();
    } catch (e) { /* offline: try again on the next activity */ }
    pinging = false;
  }
  let throttle = 0;
  ["mousemove", "keydown", "click", "scroll", "touchstart"].forEach((type) =>
    window.addEventListener(type, () => {
      if (dialog.open || Date.now() - throttle < 1000) return;
      throttle = Date.now();
      lastActivity = Date.now();
      if (Date.now() - sharedPing() > pingEvery) ping();
    }, { passive: true }));
  dialog.querySelector("[data-timeout-stay]").addEventListener("click", () => { lastActivity = Date.now(); ping(); });
  dialog.querySelector("[data-timeout-logout]").addEventListener("click", () =>
    document.getElementById("timeout-logout").submit());
  dialog.addEventListener("cancel", (e) => e.preventDefault());   // Esc must not dismiss silently
  onTick(() => {
    const left = idleTimeout - (Date.now() - sharedPing());
    if (left > warnMs) { if (dialog.open) dialog.close(); return; }
    if (lastActivity > sharedPing() && !dialog.open) { ping(); return; }   // user is active
    if (left <= 0) { document.getElementById("timeout-logout").submit(); return; }
    if (!dialog.open) dialog.showModal();
    dialog.querySelector("[data-timeout-seconds]").textContent = Math.ceil(left / 1000);
  });
}

// ===========================================================================
// v6: knowledge-management features
// ===========================================================================

// 20. Time zone: the server converts dates for charts and "today" with this --
try {
  document.cookie = `tz_offset=${new Date().getTimezoneOffset()}; path=/; max-age=31536000; SameSite=Lax`;
} catch (e) { /* cookies blocked: the server falls back to UTC */ }
document.querySelectorAll("input[type=datetime-local][data-utc]").forEach((input) => {
  if (input.id !== "due_at") input.value = toLocalInput(new Date(input.dataset.utc));
});
// every form with a tz_offset field (tasks, reminders, extract) sends the offset
document.querySelectorAll("form [data-tz-offset]").forEach((field) =>
  field.form.addEventListener("submit", () => {
    if (!field.value) {
      const picked = field.form.querySelector("input[type=datetime-local]")?.value;
      field.value = (picked ? new Date(picked) : new Date()).getTimezoneOffset();
    }
  }));

const escapeHtml = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const fire = (el) => el.dispatchEvent(new Event("input", { bubbles: true }));

// 21. Markdown editor: toolbar, shortcuts, Write / Preview / Split, focus mode
const editor = document.querySelector("[data-editor]");
const contentArea = document.getElementById("content");
const editorForm = document.querySelector("[data-editor-form]");
if (editor && contentArea) {
  const panes = editor.querySelector("[data-panes]");
  const preview = editor.querySelector("[data-preview]");

  /** Wrap the selection (or a placeholder) with before/after text. */
  function wrap(before, after = before, placeholder = "text") {
    const { selectionStart: s, selectionEnd: e, value } = contentArea;
    const chosen = value.slice(s, e) || placeholder;
    contentArea.setRangeText(before + chosen + after, s, e, "end");
    if (s === e) contentArea.setSelectionRange(s + before.length, s + before.length + chosen.length);
    contentArea.focus(); fire(contentArea);
  }
  /** Add a prefix to every selected line ("- ", "1. ", "> "). */
  function prefixLines(make) {
    const { value } = contentArea;
    const start = value.lastIndexOf("\n", contentArea.selectionStart - 1) + 1;
    let end = value.indexOf("\n", contentArea.selectionEnd);
    if (end === -1) end = value.length;
    const lines = value.slice(start, end).split("\n").map((line, i) => make(i) + line);
    contentArea.setRangeText(lines.join("\n"), start, end, "end");
    contentArea.focus(); fire(contentArea);
  }
  function block(text) {
    const s = contentArea.selectionStart;
    const lead = s > 0 && contentArea.value[s - 1] !== "\n" ? "\n\n" : "";
    contentArea.setRangeText(lead + text + "\n", s, contentArea.selectionEnd, "end");
    contentArea.focus(); fire(contentArea);
  }
  const ACTIONS = {
    h2: () => prefixLines(() => "## "),
    bold: () => wrap("**"),
    italic: () => wrap("*"),
    underline: () => wrap("<u>", "</u>"),
    ul: () => prefixLines(() => "- "),
    ol: () => prefixLines((i) => `${i + 1}. `),
    check: () => prefixLines(() => "- [ ] "),
    link: () => {
      const { selectionStart: s, selectionEnd: e, value } = contentArea;
      const label = value.slice(s, e) || "link text";
      contentArea.setRangeText(`[${label}](https://)`, s, e, "end");
      const urlStart = s + label.length + 3;
      contentArea.setSelectionRange(urlStart, urlStart + 8);
      contentArea.focus(); fire(contentArea);
    },
    code: () => (contentArea.value.slice(contentArea.selectionStart, contentArea.selectionEnd).includes("\n")
      ? wrap("```\n", "\n```", "code") : wrap("`", "`", "code")),
    quote: () => prefixLines(() => "> "),
    table: () => block("| Column 1 | Column 2 |\n| --- | --- |\n| Value | Value |"),
  };
  editor.querySelectorAll("[data-md]").forEach((btn) =>
    btn.addEventListener("click", () => ACTIONS[btn.dataset.md]?.()));
  contentArea.addEventListener("keydown", (event) => {
    if (!(event.ctrlKey || event.metaKey) || event.altKey) return;
    const map = { b: "bold", i: "italic", u: "underline", k: "link" };
    const action = map[event.key.toLowerCase()];
    if (action) { event.preventDefault(); event.stopPropagation(); ACTIONS[action](); }
  });
  // continue lists when pressing Enter
  contentArea.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || event.shiftKey || event.ctrlKey || event.metaKey) return;
    const s = contentArea.selectionStart;
    const lineStart = contentArea.value.lastIndexOf("\n", s - 1) + 1;
    const line = contentArea.value.slice(lineStart, s);
    const m = line.match(/^(\s*)([-*+] \[[ xX]\] |[-*+] |(\d+)\. )/);
    if (!m) return;
    event.preventDefault();
    if (line.trim() === m[2].trim()) {                       // empty item: end the list
      contentArea.setRangeText("", lineStart, s, "end");
    } else {
      const next = m[3] ? `${Number(m[3]) + 1}. ` : m[2].replace(/\[[xX]\]/, "[ ]");
      contentArea.setRangeText(`\n${m[1]}${next}`, s, contentArea.selectionEnd, "end");
    }
    fire(contentArea);
  });

  // preview from the server (same Markdown + sanitiser as the saved note)
  let previewTimer = 0;
  let lastPreview = null;
  async function renderPreview() {
    if (panes.dataset.panes === "write") return;
    if (contentArea.value === lastPreview) return;
    lastPreview = contentArea.value;
    const { ok, json } = await postForm(editorForm.dataset.previewUrl, { content: contentArea.value });
    preview.innerHTML = ok ? (json.html || '<p class="muted">Nothing to preview yet.</p>')
                           : '<p class="muted">Preview is unavailable right now.</p>';
  }
  contentArea.addEventListener("input", () => { clearTimeout(previewTimer); previewTimer = setTimeout(renderPreview, 350); });
  editor.querySelectorAll("[data-view]").forEach((tab) => tab.addEventListener("click", () => {
    panes.dataset.panes = tab.dataset.view;
    editor.querySelectorAll("[data-view]").forEach((t) => t.setAttribute("aria-selected", String(t === tab)));
    store.set("notely-editor-view", tab.dataset.view);
    lastPreview = null;
    renderPreview();
    if (tab.dataset.view !== "preview") contentArea.focus();
  }));
  const savedView = store.get("notely-editor-view");
  if (savedView && savedView !== "write" && !(savedView === "split" && innerWidth < 900)) {
    editor.querySelector(`[data-view="${savedView}"]`)?.click();
  }

  // live statistics: words, characters, reading time
  const stats = editor.querySelector("[data-stats]");
  const updateStats = () => {
    const text = contentArea.value;
    const words = (text.replace(/[#>*_`\-[\]()|]/g, " ").match(/\S+/g) || []).length;
    const minutes = Math.max(1, Math.round(words / 200));
    const max = Number(stats.dataset.max || 0);
    stats.textContent = `${words.toLocaleString()} word${words === 1 ? "" : "s"} · ${text.length.toLocaleString()}${max ? ` / ${max.toLocaleString()}` : ""} characters · ${words ? `${minutes} min read` : "0 min read"}`;
    stats.classList.toggle("over", max && text.length > max * 0.95);
  };
  if (stats) { contentArea.addEventListener("input", updateStats); updateStats(); }

  // distraction-free mode
  const focusBtn = editor.querySelector("[data-writing-mode]");
  const setFocusMode = (on) => {
    document.body.classList.toggle("writing-mode", on);
    focusBtn.setAttribute("aria-pressed", String(on));
    if (on) contentArea.focus();
  };
  focusBtn?.addEventListener("click", () => setFocusMode(!document.body.classList.contains("writing-mode")));
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape" && document.body.classList.contains("writing-mode")) setFocusMode(false);
  });
}

// 22. Smart suggestions (category, tags, title, priority) --------------------
const suggestBox = document.querySelector("[data-suggest]");
if (suggestBox && editorForm) {
  const box = suggestBox.querySelector("[data-suggest-box]");
  const items = suggestBox.querySelector("[data-suggest-items]");
  const runBtn = suggestBox.querySelector("[data-suggest-run]");
  let current = [];
  const titleInput = editorForm.elements.title;
  const tagsInput = editorForm.elements.tags;
  const setRadio = (name, value) => {
    const radio = editorForm.querySelector(`input[name="${name}"][value="${value}"]`);
    if (radio) { radio.checked = true; radio.dispatchEvent(new Event("change", { bubbles: true })); fire(radio); }
  };
  const addTags = (tags) => {
    const have = tagsInput.value.split(/[,\s#]+/).filter(Boolean);
    const lower = have.map((t) => t.toLowerCase());
    tags.forEach((t) => { if (!lower.includes(t.toLowerCase())) have.push(t); });
    tagsInput.value = have.join(", ");
    fire(tagsInput);
  };
  function render(data) {
    current = [];
    if (data.category) current.push({ label: "Category", value: data.category_label, why: data.category_reason, apply: () => setRadio("category", data.category) });
    if (data.tags?.length) current.push({ label: "Tags", value: data.tags.map((t) => `#${t}`).join(" "), why: "Keywords that stand out in this note", apply: () => addTags(data.tags) });
    if (data.title && data.title !== titleInput.value.trim()) current.push({ label: "Title", value: data.title, why: titleInput.value.trim() ? "A shorter title from the content" : "Your note has no title yet", apply: () => { titleInput.value = data.title; fire(titleInput); } });
    if (data.priority) current.push({ label: "Priority", value: data.priority_label, why: data.priority_reason, apply: () => setRadio("priority", data.priority) });
    items.innerHTML = current.length ? "" : '<p class="muted">No suggestions. This note already looks organised.</p>';
    current.forEach((s, i) => {
      const row = document.createElement("div");
      row.className = "suggest-item";
      row.innerHTML = `<div><small>${escapeHtml(s.label)}</small><strong>${escapeHtml(s.value)}</strong>${s.why ? `<span class="muted">${escapeHtml(s.why)}</span>` : ""}</div>
        <button type="button" class="btn btn-secondary btn-sm" data-i="${i}">Apply</button>`;
      row.querySelector("button").addEventListener("click", (e) => {
        s.apply(); s.done = true; e.target.textContent = "Applied ✓"; e.target.disabled = true;
      });
      items.appendChild(row);
    });
    suggestBox.querySelector("[data-suggest-all]").hidden = current.length < 2;
    box.hidden = false;
  }
  runBtn.addEventListener("click", async () => {
    runBtn.disabled = true;
    const { ok, json } = await postForm(editorForm.dataset.suggestUrl,
      { title: titleInput.value, content: contentArea?.value || "" });
    runBtn.disabled = false;
    if (!ok) { showToast(json.error || "Couldn’t get suggestions right now.", "info", "sparkles"); return; }
    render(json);
  });
  suggestBox.querySelector("[data-suggest-all]").addEventListener("click", () => {
    current.filter((s) => !s.done).forEach((s) => s.apply());
    box.hidden = true;
    showToast("Suggestions applied. Remember to save.", "success", "sparkles");
  });
  suggestBox.querySelector("[data-suggest-close]").addEventListener("click", () => { box.hidden = true; });
}

// 23. AI assistant drawer ----------------------------------------------------
const assistant = document.querySelector("[data-assistant]");
if (assistant && contentArea) {
  const resultBox = assistant.querySelector("[data-assistant-result]");
  const previewBox = assistant.querySelector("[data-assistant-preview]");
  const scope = assistant.querySelector("[data-assistant-scope]");
  const empty = assistant.querySelector("[data-assistant-empty]");
  let range = null;
  let result = "";
  const selection = () => {
    const { selectionStart: s, selectionEnd: e } = contentArea;
    return e > s ? { s, e } : null;
  };
  const describeScope = () => {
    range = selection();
    scope.textContent = range ? `Working on the selected text (${(range.e - range.s).toLocaleString()} characters)` : "Working on the whole note";
  };
  const open = () => { assistant.hidden = false; document.body.classList.add("assistant-open"); describeScope(); };
  const close = () => { assistant.hidden = true; document.body.classList.remove("assistant-open"); };
  document.querySelectorAll("[data-assistant-open]").forEach((b) => b.addEventListener("click", () => (assistant.hidden ? open() : close())));
  assistant.querySelector("[data-assistant-close]").addEventListener("click", close);
  contentArea.addEventListener("select", () => { if (!assistant.hidden) describeScope(); });
  contentArea.addEventListener("mouseup", () => { if (!assistant.hidden) describeScope(); });
  contentArea.addEventListener("keyup", () => { if (!assistant.hidden) describeScope(); });

  assistant.querySelectorAll("[data-assist]").forEach((btn) => btn.addEventListener("click", async () => {
    describeScope();
    const text = range ? contentArea.value.slice(range.s, range.e) : contentArea.value;
    if (!text.trim()) { showToast("Write something first, then ask the assistant.", "info", "sparkles"); return; }
    assistant.querySelectorAll("[data-assist]").forEach((b) => { b.disabled = true; });
    btn.classList.add("loading");
    const { ok, json } = await postForm(assistant.dataset.url,
      { action: btn.dataset.assist, text, title: editorForm?.elements.title?.value || "" });
    assistant.querySelectorAll("[data-assist]").forEach((b) => { b.disabled = false; });
    btn.classList.remove("loading");
    if (!ok) { showToast(json.error || "The assistant couldn’t answer right now.", "error", "sparkles"); return; }
    result = json.result;
    assistant.querySelector("[data-assistant-label]").textContent = json.label;
    assistant.querySelector("[data-assistant-mode]").textContent = json.mode === "claude" ? "Claude" : "Built-in";
    const note = assistant.querySelector("[data-assistant-note]");
    note.textContent = json.note || ""; note.hidden = !json.note;
    const rendered = await postForm(editorForm.dataset.previewUrl, { content: result });
    previewBox.innerHTML = rendered.ok ? rendered.json.html : `<pre>${escapeHtml(result)}</pre>`;
    resultBox.hidden = false; empty.hidden = true;
  }));
  assistant.querySelectorAll("[data-apply]").forEach((btn) => btn.addEventListener("click", async () => {
    const how = btn.dataset.apply;
    if (how === "copy") {
      try { await navigator.clipboard.writeText(result); showToast("Copied to the clipboard.", "success", "check"); }
      catch (e) { showToast("Copy isn’t allowed here. Select the text and copy it instead.", "info"); }
      return;
    }
    if (how === "replace") {
      const { s, e } = range || { s: 0, e: contentArea.value.length };
      contentArea.setRangeText(result, s, e, "select");
    } else if (how === "insert") {
      const at = range ? range.e : contentArea.value.length;
      contentArea.setRangeText(`\n\n${result}\n`, at, at, "select");
    }
    if (how !== "discard") { fire(contentArea); showToast(how === "replace" ? "Text replaced. Ctrl+Z undoes it." : "Added below.", "success", "sparkles"); }
    resultBox.hidden = true; empty.hidden = false; result = "";
    describeScope();
  }));
}

// 24. Note page: extract tasks dialog --------------------------------------
const extractBtn = document.querySelector("[data-extract-tasks]");
const extractDialog = document.getElementById("extract-dialog");
if (extractBtn && extractDialog) {
  const list = extractDialog.querySelector("[data-extract-list]");
  const emptyMsg = extractDialog.querySelector("[data-extract-empty]");
  const submit = extractDialog.querySelector("[data-extract-submit]");
  const hintDate = (hint) => {
    if (!hint) return "";
    const d = new Date();
    const days = ["sunday", "monday", "tuesday", "wednesday", "thursday", "friday", "saturday"];
    if (hint === "today") d.setHours(18, 0, 0, 0);
    else if (hint === "tomorrow") { d.setDate(d.getDate() + 1); d.setHours(9, 0, 0, 0); }
    else if (hint === "next week") { d.setDate(d.getDate() + 7); d.setHours(9, 0, 0, 0); }
    else if (days.includes(hint)) {
      const diff = (days.indexOf(hint) - d.getDay() + 7) % 7 || 7;
      d.setDate(d.getDate() + diff); d.setHours(9, 0, 0, 0);
    } else return "";
    return toLocalInput(d);
  };
  extractBtn.addEventListener("click", async () => {
    extractBtn.disabled = true;
    const { ok, json, status } = await postForm(extractBtn.dataset.url, {});
    extractBtn.disabled = false;
    if (!ok) { showToast(status === 403 ? "Unlock the note first." : "Couldn’t read tasks from this note.", "error"); return; }
    list.innerHTML = "";
    json.tasks.forEach((task) => {
      const row = document.createElement("div");
      row.className = "extract-row";
      row.innerHTML = `
        <input type="checkbox" checked aria-label="Include this task">
        <input name="text" maxlength="200" value="${escapeHtml(task.text)}" aria-label="Task">
        <select name="priority" aria-label="Priority">
          ${["None", "Low", "Medium", "High"].map((p, i) => `<option value="${i}" ${i === task.priority ? "selected" : ""}>${p}</option>`).join("")}
        </select>
        <input type="datetime-local" name="due_at" value="${hintDate(task.due_hint)}" aria-label="Due date">`;
      const box = row.querySelector("input[type=checkbox]");
      box.addEventListener("change", () => {
        row.classList.toggle("off", !box.checked);
        row.querySelectorAll("[name]").forEach((f) => { f.disabled = !box.checked; });
        submit.disabled = !list.querySelector("input[type=checkbox]:checked");
      });
      list.appendChild(row);
    });
    emptyMsg.hidden = json.tasks.length > 0;
    submit.disabled = json.tasks.length === 0;
    extractDialog.showModal();
  });
}

// 25. Small menus (export menu) ---------------------------------------------
document.querySelectorAll("[data-menu]").forEach((menu) => {
  const toggle = menu.querySelector("[data-menu-toggle]");
  const panel = menu.querySelector("[data-menu-panel]");
  const set = (open) => { panel.hidden = !open; toggle.setAttribute("aria-expanded", String(open)); };
  toggle.addEventListener("click", (e) => { e.stopPropagation(); set(panel.hidden); });
  document.addEventListener("click", (e) => { if (!menu.contains(e.target)) set(false); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") set(false); });
});

// 26. Reminder bell: toggle + poll the server every minute ------------------
const bell = document.querySelector("[data-bell]");
if (bell) {
  const toggle = bell.querySelector("[data-bell-toggle]");
  const panel = bell.querySelector("[data-bell-panel]");
  const count = bell.querySelector("[data-bell-count]");
  const set = (open) => { panel.hidden = !open; toggle.setAttribute("aria-expanded", String(open)); };
  toggle.addEventListener("click", (e) => { e.stopPropagation(); set(panel.hidden); });
  document.addEventListener("click", (e) => { if (!bell.contains(e.target)) set(false); });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") set(false); });

  const SEEN = "notely-seen-reminders";
  const seen = new Set((() => { try { return JSON.parse(sessionStorage.getItem(SEEN) || "[]"); } catch (e) { return []; } })());
  const remember = () => { try { sessionStorage.setItem(SEEN, JSON.stringify([...seen].slice(-200))); } catch (e) { /* ignore */ } };
  async function poll(first = false) {
    if (!config.remindersUrl || document.hidden) return;
    try {
      const r = await fetch(config.remindersUrl, { credentials: "same-origin", headers: { Accept: "application/json" } });
      if (!r.ok) return;
      const data = await r.json();
      count.textContent = data.count; count.hidden = !data.count;
      const fresh = data.reminders.filter((rem) => !seen.has(`${rem.id}-${rem.remind_at}`));
      fresh.forEach((rem) => {
        seen.add(`${rem.id}-${rem.remind_at}`);
        if (first) return;                                     // page load already shows the bell count
        showToast(`Reminder: “${rem.title}”`, "info", "bell");
        if (data.notify && "Notification" in window && Notification.permission === "granted") {
          const n = new Notification("Notely reminder", { body: rem.title, tag: `reminder-${rem.id}` });
          n.onclick = () => { window.focus(); window.location.href = rem.url; };
        }
      });
      if (!first && fresh.length && panel.hidden) bell.classList.add("ring");
      setTimeout(() => bell.classList.remove("ring"), 1500);
      remember();
    } catch (e) { /* offline: try again next minute */ }
  }
  poll(true);
  setInterval(poll, 60 * 1000);
  document.addEventListener("visibilitychange", () => { if (!document.hidden) poll(); });
}

// 27. Dashboard: week / month chart and recent tabs ---------------------------
function segmented(selector, attr, onSwitch) {
  document.querySelectorAll(`[${selector}]`).forEach((btn) => btn.addEventListener("click", () => {
    const group = btn.closest("[role=tablist]");
    group.querySelectorAll("button").forEach((b) => b.setAttribute("aria-selected", String(b === btn)));
    document.querySelectorAll(`[${attr}]`).forEach((el) => { el.hidden = el.getAttribute(attr) !== btn.getAttribute(selector); });
    onSwitch?.(btn.getAttribute(selector));
  }));
}
segmented("data-chart-tab", "data-chart", (which) => {
  const caption = document.querySelector("[data-chart-caption]");
  if (caption) caption.textContent = which === "week" ? "Notes created in the last 7 days · click a bar to see them"
                                                      : "Notes created and tasks completed per month · click a bar";
  const legend = document.querySelector("[data-chart-legend]");
  if (legend) legend.hidden = which === "week";
});
segmented("data-recent-tab", "data-recent");

// 28. Import: show chosen file names ----------------------------------------
document.querySelectorAll("[data-dropzone]").forEach((zone) => {
  const input = zone.querySelector("input[type=file]");
  const text = zone.querySelector("[data-dropzone-text]");
  const show = () => {
    const n = input.files.length;
    text.textContent = n ? (n === 1 ? input.files[0].name : `${n} files selected`) : "Drop files here or choose files";
    zone.classList.toggle("has-files", n > 0);
  };
  input.addEventListener("change", show);
  ["dragenter", "dragover"].forEach((t) => zone.addEventListener(t, (e) => { e.preventDefault(); zone.classList.add("drag"); }));
  ["dragleave", "drop"].forEach((t) => zone.addEventListener(t, () => zone.classList.remove("drag")));
  zone.addEventListener("drop", (e) => { e.preventDefault(); input.files = e.dataTransfer.files; show(); });
});
