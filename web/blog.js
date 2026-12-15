// The blog list: "/" to search, and more posts as you scroll. Every post is already in the page.
(() => {
  const box = document.getElementById("search-box");
  const typing = (el) => el.closest("input, textarea, select, [contenteditable]");
  addEventListener("keydown", (e) => {
    if (e.key !== "/" || e.ctrlKey || e.metaKey || e.altKey || typing(e.target)) return;
    e.preventDefault();
    if (box) box.querySelector("input").focus(); else location.href = "/blog/#search";
  });
  if (!box) return;

  const input = box.querySelector("input"), status = document.getElementById("found"), more = document.getElementById("more");
  const items = [...document.querySelectorAll(".posts li")], STEP = 8;
  let shown = STEP, words = null;
  box.hidden = false;

  const simple = (s) => s.toLowerCase().normalize("NFD").replace(/\p{M}/gu, "");
  function draw() {
    const wanted = simple(input.value).split(/\s+/).filter(Boolean);
    const hits = items.filter((li) => {
      const text = simple(li.textContent + " " + ((words && words[li.dataset.slug]) || ""));
      return wanted.every((w) => text.includes(w));
    });
    items.forEach((li) => { li.hidden = true; });
    hits.slice(0, shown).forEach((li) => { li.hidden = false; });
    more.hidden = hits.length <= shown;
    status.textContent = !wanted.length ? "" : hits.length ? `${hits.length} ${hits.length === 1 ? "post" : "posts"}` : "Nothing found. Try another word.";
  }
  // What the posts say inside is fetched once, when someone starts to search.
  async function load() {
    if (words) return;
    words = {};
    try { words = await (await fetch("/blog/search.json")).json(); draw(); } catch (e) { /* titles and summaries still work */ }
  }
  input.addEventListener("focus", load);
  input.addEventListener("input", () => {
    shown = STEP;
    history.replaceState(null, "", input.value ? "?q=" + encodeURIComponent(input.value) : location.pathname);
    draw();
  });
  input.addEventListener("keydown", (e) => {
    if (e.key === "Escape") { input.value = ""; input.dispatchEvent(new Event("input")); input.blur(); }
    if (e.key === "Enter") { const first = items.find((li) => !li.hidden); if (first && input.value) first.querySelector("a").click(); }
  });
  function reveal() {
    while (!more.hidden && more.getBoundingClientRect().top < innerHeight + 300) { shown += STEP; draw(); }
  }
  new IntersectionObserver(reveal, { rootMargin: "300px" }).observe(more);
  addEventListener("scroll", reveal, { passive: true });

  input.value = new URLSearchParams(location.search).get("q") || "";
  if (input.value) load();
  draw();
  if (location.hash === "#search") input.focus();
})();
