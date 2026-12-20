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
