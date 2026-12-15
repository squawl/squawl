// Shared by every page on squawl.ai: the nav, the theme switch, GitHub stars and copy buttons.
(() => {
// Nav: a floating pill once you scroll.
const nav = document.querySelector("nav");
addEventListener("scroll", () => nav.classList.toggle("pill", scrollY > 40), { passive: true });
nav.classList.toggle("pill", scrollY > 40);

// Theme switch. Follows the system until you flip it; remembers your choice.
const root = document.documentElement, systemDark = matchMedia("(prefers-color-scheme: dark)");
const themeBtn = document.getElementById("theme");
const darkSources = [...document.querySelectorAll('source[media="(prefers-color-scheme: dark)"]')];
function applyTheme() {
  const pref = root.dataset.theme;  // "light", "dark", or unset (follow the system)
  const dark = pref ? pref === "dark" : systemDark.matches;
  root.classList.toggle("is-dark", dark);
  // <picture> only follows the system, so point the dark images at the chosen theme.
  darkSources.forEach((src) => (src.media = pref ? (dark ? "all" : "not all") : "(prefers-color-scheme: dark)"));
  themeBtn.setAttribute("aria-pressed", dark);
  themeBtn.title = dark ? "Switch to light mode" : "Switch to dark mode";
}
themeBtn.addEventListener("click", () => {
  const next = root.classList.contains("is-dark") ? "light" : "dark";
  if (next === (systemDark.matches ? "dark" : "light")) delete root.dataset.theme;  // back in step with the system
  else root.dataset.theme = next;
  try { root.dataset.theme ? localStorage.setItem("squawl-theme", root.dataset.theme) : localStorage.removeItem("squawl-theme"); } catch (e) {}
  applyTheme();
});
systemDark.addEventListener("change", applyTheme);
applyTheme();

// The phone menu: a blob with the same links as the top menu and footer, and the theme switch.
(() => {
  const bar = nav.querySelector("ul"), button = document.createElement("button"), menu = document.createElement("div");
  button.type = "button"; button.className = "menu-button"; button.innerHTML = "<span></span>";
  button.setAttribute("aria-label", "Menu"); button.setAttribute("aria-controls", "menu");
  menu.id = "menu"; menu.className = "menu";
  const links = [...bar.querySelectorAll(".hide-sm a"), ...document.querySelectorAll("#footer nav a")], seen = new Set();
  links.forEach((a) => {
    if (seen.has(a.textContent)) return;
    seen.add(a.textContent);
    menu.append(a.cloneNode(true));
  });
  const row = document.createElement("div"); row.className = "row"; row.innerHTML = "<span>Dark mode</span>"; menu.append(row);
  const item = document.createElement("li"); item.append(button); bar.append(item); nav.append(menu);
  const open = (yes) => { menu.hidden = !yes; button.setAttribute("aria-expanded", yes); };
  open(false);
  button.addEventListener("click", () => open(menu.hidden));
  menu.addEventListener("click", (e) => { if (e.target.closest("a")) open(false); });
  document.addEventListener("click", (e) => { if (!menu.hidden && !nav.contains(e.target)) open(false); });
  addEventListener("keydown", (e) => { if (e.key === "Escape" && !menu.hidden) { open(false); button.focus(); } });
  const home = themeBtn.parentElement, small = matchMedia("(max-width: 760px)");
  const settle = () => { (small.matches ? row : home).append(themeBtn); home.hidden = small.matches; if (!small.matches) open(false); };
  small.addEventListener("change", settle);
  settle();
})();

// GitHub stars: fetched once per visit; hidden if GitHub can't be reached.
(async () => {
  const el = document.getElementById("stars");
  let n = Number(sessionStorage.getItem("squawl-stars"));
  if (!n) {
    try {
      const r = await fetch("https://api.github.com/repos/squawl/squawl");
      if (!r.ok) return;
      n = (await r.json()).stargazers_count;
      sessionStorage.setItem("squawl-stars", n);
    } catch (e) { return; }
  }
  if (!n) return;
  const fmt = (v) => (v >= 1000 ? (v / 1000).toFixed(1).replace(/\.0$/, "") + "k" : String(v));
  el.hidden = false;
  const t0 = performance.now();
  (function count(t) {
    const p = matchMedia("(prefers-reduced-motion: reduce)").matches ? 1 : Math.min(1, (t - t0) / 1100);
    el.textContent = " ★ " + fmt(Math.round(n * (1 - Math.pow(1 - p, 3))));
    if (p < 1) requestAnimationFrame(count);
  })(t0);
})();

// Copy buttons: every code block gets one.
document.querySelectorAll("pre").forEach((pre) => {
  let btn = pre.querySelector(".copy");
  if (!btn) {
    btn = document.createElement("button");
    btn.className = "copy";
    btn.type = "button";
    btn.textContent = "Copy";
    pre.prepend(btn);
  }
  btn.addEventListener("click", async () => {
    try { await navigator.clipboard.writeText(pre.querySelector("code").innerText); btn.textContent = "Copied!"; } catch { btn.textContent = "Select & copy"; }
    setTimeout(() => (btn.textContent = "Copy"), 1500);
  });
});

  // Footer: Squawl peeks up when the footer comes into view and its eye follows the cursor.
  const footer = document.getElementById("footer"), peek = document.getElementById("peek");
  if (footer && peek) {
    const still = matchMedia("(prefers-reduced-motion: reduce)").matches;
    const pupil = peek.querySelector(".pupil");
    new IntersectionObserver(([e]) => footer.classList.toggle("seen", e.isIntersecting), { threshold: 0.5 }).observe(footer);
    if (!still) {
      addEventListener("pointermove", (e) => {
        if (!footer.classList.contains("seen")) return;
        const r = peek.getBoundingClientRect(), dx = e.clientX - (r.left + r.width / 2), dy = e.clientY - (r.top + r.height / 2);
        const d = Math.hypot(dx, dy) || 1, k = Math.min(1, d / 300);
        pupil.style.translate = `${(dx / d) * 9 * k}px ${(dy / d) * 8 * k}px`;
      }, { passive: true });
      peek.addEventListener("click", () => peek.querySelector("svg").animate(
        [{ transform: "translateY(6px)" }, { transform: "translateY(-14px) scale(.95, 1.06)" }, { transform: "translateY(6px)" }],
        { duration: 450, easing: "cubic-bezier(.3,.7,.4,1)" }));
    }
  }

  // Cookie consent for Google Analytics. Nothing is stored until the visitor allows it,
  // and "Cookies" in the footer brings the choice back.
  const KEY = "squawl-consent";
  const consent = (value) => window.gtag && window.gtag("consent", "update", { analytics_storage: value });
  function remember(value) {
    try { localStorage.setItem(KEY, value); localStorage.setItem(KEY + "-at", new Date().toISOString()); } catch (e) {}
  }
  function banner() {
    if (document.querySelector(".consent")) return;
    const box = document.createElement("div");
    box.className = "consent"; box.setAttribute("role", "dialog"); box.setAttribute("aria-label", "Cookies");
    box.innerHTML = '<p>We use Google Analytics cookies to count visits and see which pages help. ' +
      'Nothing is stored unless you allow it. <a href="https://policies.google.com/technologies/partner-sites" ' +
      'target="_blank" rel="noopener">How Google uses this data</a></p>' +
      '<div class="row"><button type="button" class="yes">Allow</button><button type="button" class="no">No thanks</button></div>';
    box.querySelector(".yes").onclick = () => { remember("granted"); consent("granted"); box.remove(); };
    box.querySelector(".no").onclick = () => { remember("denied"); consent("denied"); box.remove(); };
    document.body.append(box);
  }
  let choice = null;
  try { choice = localStorage.getItem(KEY); } catch (e) {}
  if (!choice) banner();
  const settings = document.getElementById("cookie-settings");
  if (settings) settings.addEventListener("click", banner);

  // Buttons that copy a link, like the one under each blog post.
  document.querySelectorAll(".share [data-copy]").forEach((b) => b.addEventListener("click", async () => {
    const note = b.closest(".share").querySelector("[role=status]");
    try { await navigator.clipboard.writeText(b.dataset.copy); note.textContent = "Link copied"; }
    catch (e) { note.textContent = b.dataset.copy; }
  }));

  // Videos: a cover that grows into a big player when you tap or click it.
  const covers = document.querySelectorAll("a.teaser");
  if (covers.length) {
    const box = document.createElement("div");
    box.className = "lightbox"; box.hidden = true;
    box.setAttribute("role", "dialog"); box.setAttribute("aria-modal", "true"); box.setAttribute("aria-label", "Video");
    box.innerHTML = '<div class="player"><video controls playsinline></video></div>'
      + '<button type="button" class="close" aria-label="Close the video">&times;</button>';
    document.body.append(box);
    const player = box.querySelector(".player"), video = box.querySelector("video"), x = box.querySelector(".close");
    const calm = matchMedia("(prefers-reduced-motion: reduce)");
    let cover = null;
    const fromCover = () => {
      const a = cover.getBoundingClientRect(), b = player.getBoundingClientRect();
      return `translate(${a.left - b.left + (a.width - b.width) / 2}px, ${a.top - b.top + (a.height - b.height) / 2}px) scale(${a.width / b.width})`;
    };
    const close = () => {
      if (box.hidden) return;
      video.pause();
      const done = () => { box.hidden = true; document.body.style.overflow = ""; cover.focus({ preventScroll: true }); };
      if (calm.matches) return done();
      player.animate([{ transform: "none" }, { transform: fromCover() }], { duration: 320, easing: "cubic-bezier(.4,0,.6,1)" });
      box.animate([{ opacity: 1 }, { opacity: 0 }], { duration: 320 }).onfinish = done;
    };
    covers.forEach((a) => a.addEventListener("click", (e) => {
      if (e.ctrlKey || e.metaKey || e.shiftKey) return;  // open the file in a tab, like any link
      e.preventDefault();
      cover = a;
      if (video.getAttribute("src") !== a.href) { video.src = a.href; video.poster = a.querySelector("img").src; }
      video.setAttribute("aria-label", a.querySelector("img").alt);
      box.hidden = false; document.body.style.overflow = "hidden";
      if (!calm.matches) {
        player.animate([{ transform: fromCover(), borderRadius: "40px" }, { transform: "none" }], { duration: 420, easing: "cubic-bezier(.2,.8,.2,1)" });
        box.animate([{ opacity: 0 }, { opacity: 1 }], { duration: 260 });
      }
      video.play().catch(() => {});
      x.focus({ preventScroll: true });
    }));
    x.addEventListener("click", close);
    box.addEventListener("click", (e) => { if (e.target === box) close(); });
    addEventListener("keydown", (e) => { if (e.key === "Escape") close(); });
  }

  // Tabs. "Linux / macOS" starts on yours.
  document.querySelectorAll(".tabs").forEach((tabs) => {
    const buttons = [...tabs.querySelectorAll("button")];
    const pick = (btn) => buttons.forEach((b) => {
      b.setAttribute("aria-selected", b === btn);
      document.getElementById(b.dataset.tab).hidden = b !== btn;
    });
    buttons.forEach((b) => b.addEventListener("click", () => pick(b)));
    const mac = buttons.find((b) => b.dataset.tab === "on-mac");
    if (mac && /Mac/.test(navigator.platform) && !navigator.maxTouchPoints) pick(mac);
  });
})();
