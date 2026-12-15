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

// 8. Press "/" anywhere to jump to the search box.
document.addEventListener("keydown", (e) => {
  const typing = ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName);
  if (e.key === "/" && !typing) {
    const search = document.querySelector(".topbar-search input");
    if (search) { e.preventDefault(); search.focus(); }
  }
});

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
document.querySelectorAll("form[data-warn-unsaved]").forEach((form) => {
  let dirty = false;
  form.addEventListener("input", () => { dirty = true; });
  form.addEventListener("submit", () => { dirty = false; });
  window.addEventListener("beforeunload", (e) => { if (dirty) { e.preventDefault(); e.returnValue = ""; } });
});
