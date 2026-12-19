/* 深度阅读器交互：目录生成与滚动高亮、阅读进度、字号记忆、移动端目录、相关案例 */
(function () {
  "use strict";

  const article = document.getElementById("article");
  const body = document.getElementById("mdBody");
  if (!article || !body) return;

  const docId = article.dataset.doc;
  const docTitle = (document.title.split(" — ")[0] || "").trim();
  const toast = document.getElementById("toast");
  const progress = document.getElementById("progress");
  const toTop = document.getElementById("toTopFloat");
  const sidebar = document.getElementById("sidebar");
  const menuBtn = document.getElementById("menuBtn");
  const backdrop = document.getElementById("sidebarBackdrop");

  function showToast(msg) {
    if (!toast) return;
    toast.textContent = msg;
    toast.classList.add("show");
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => toast.classList.remove("show"), 2000);
  }

  /* ---------- 记住上次阅读 ---------- */
  try {
    localStorage.setItem("dcb:lastRead", JSON.stringify({ id: docId, title: docTitle, ts: Date.now() }));
  } catch (e) { /* ignore */ }

  /* ---------- 字号调节 + 记忆 ---------- */
  const FONT_KEY = "dcb:font";
  const FONT_MIN = 14, FONT_MAX = 20, FONT_DEFAULT = 16.5;
  const fontUp = document.getElementById("fontUp");
  const fontDown = document.getElementById("fontDown");
  let fontSize = FONT_DEFAULT;
  try {
    const saved = parseFloat(localStorage.getItem(FONT_KEY));
    if (saved >= FONT_MIN && saved <= FONT_MAX) fontSize = saved;
  } catch (e) { /* ignore */ }

  function applyFont(save) {
    document.documentElement.style.setProperty("--read-size", fontSize + "px");
    if (fontDown) { fontDown.disabled = fontSize <= FONT_MIN; fontDown.style.opacity = fontSize <= FONT_MIN ? ".4" : ""; }
    if (fontUp) { fontUp.disabled = fontSize >= FONT_MAX; fontUp.style.opacity = fontSize >= FONT_MAX ? ".4" : ""; }
    if (save) {
      try { localStorage.setItem(FONT_KEY, String(fontSize)); } catch (e) { /* ignore */ }
      showToast("正文字号 " + (Number.isInteger(fontSize) ? fontSize : fontSize.toFixed(1)) + "px");
    }
  }
  applyFont(false);
  if (fontUp) fontUp.addEventListener("click", () => {
    if (fontSize >= FONT_MAX) return;
    fontSize = Math.min(FONT_MAX, fontSize + 1);
    applyFont(true);
  });
  if (fontDown) fontDown.addEventListener("click", () => {
    if (fontSize <= FONT_MIN) return;
    fontSize = Math.max(FONT_MIN, fontSize - 1);
    applyFont(true);
  });

  /* ---------- 生成目录（右栏 + 移动端） ---------- */
  let headings = Array.from(body.querySelectorAll("h2[id], h3[id]"));
  if (!headings.length) headings = Array.from(body.querySelectorAll("h4[id]"));
  headings = headings.filter((h) => !h.closest("blockquote") && headingText(h) !== "目录");
  const tocEl = document.getElementById("toc");
  const mobileTocBody = document.getElementById("mobileTocBody");
  const tocLinks = [];

  function headingText(h) {
    const clone = h.cloneNode(true);
    clone.querySelectorAll(".h-anchor").forEach((a) => a.remove());
    return clone.textContent.trim();
  }

  if (headings.length) {
    const html = headings.map((h, i) => {
      const isSub = h.tagName !== "H2";
      return `<a class="toc-link${isSub ? " toc-sub" : ""}" href="#${h.id}" data-target="${h.id}">${String(i + 1).padStart(2, "0")} · ${headingText(h)}</a>`;
    }).join("");
    if (tocEl) {
      tocEl.innerHTML = html;
      tocLinks.push(...tocEl.querySelectorAll(".toc-link"));
    }
    if (mobileTocBody) {
      mobileTocBody.innerHTML = `<div class="toc">${html}</div>`;
      tocLinks.push(...mobileTocBody.querySelectorAll(".toc-link"));
    }
  } else {
    const mobileToc = document.getElementById("mobileToc");
    if (mobileToc) mobileToc.hidden = true;
  }

  // 目录点击：平滑滚动并更新地址栏（不新增历史）
  tocLinks.forEach((a) => {
    a.addEventListener("click", (e) => {
      e.preventDefault();
      const id = a.dataset.target;
      const target = document.getElementById(id);
      if (!target) return;
      target.scrollIntoView({ behavior: "smooth", block: "start" });
      history.replaceState(null, "", "#" + id);
      const mobileToc = document.getElementById("mobileToc");
      if (mobileToc && mobileToc.open) mobileToc.open = false;
      setActive(id);
    });
  });

  /* ---------- 章节链接复制 ---------- */
  body.querySelectorAll(".h-anchor").forEach((a) => {
    a.addEventListener("click", (e) => {
      e.preventDefault();
      const id = a.getAttribute("href").slice(1);
      const url = window.location.href.split("#")[0] + "#" + id;
      const done = () => {
        history.replaceState(null, "", "#" + id);
        showToast("已复制本节链接" + (window.isSecureContext ? "" : "（请在地址栏复制）"));
      };
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(url).then(done).catch(() => fallbackCopy(url, done));
      } else {
        fallbackCopy(url, done);
      }
    });
  });

  function fallbackCopy(text, done) {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.style.position = "fixed";
    ta.style.opacity = "0";
    document.body.appendChild(ta);
    ta.select();
    try { document.execCommand("copy"); } catch (e) { /* ignore */ }
    document.body.removeChild(ta);
    done();
  }

  /* ---------- 阅读进度 + 目录高亮 ---------- */
  let activeId = headings.length ? headings[0].id : "";
  let ticking = false;

  function setActive(id) {
    if (!id || id === activeId) return;
    activeId = id;
    tocLinks.forEach((a) => {
      const on = a.dataset.target === id;
      a.classList.toggle("active", on);
      if (on) a.setAttribute("aria-current", "true"); else a.removeAttribute("aria-current");
    });
  }

  function update() {
    ticking = false;
    const doc = document.documentElement;
    const max = doc.scrollHeight - window.innerHeight;
    const y = window.scrollY || doc.scrollTop;
    if (progress) progress.style.width = (max > 0 ? Math.min(100, Math.max(0, (y / max) * 100)) : 0) + "%";
    if (toTop) toTop.classList.toggle("show", y > 520);

    let current = headings.length ? headings[0].id : "";
    for (const h of headings) {
      if (h.getBoundingClientRect().top <= 130) current = h.id;
      else break;
    }
    // 滚到页面底部时高亮最后一节
    if (max > 0 && y >= max - 4 && headings.length) current = headings[headings.length - 1].id;
    setActive(current);
  }

  function onScroll() {
    if (!ticking) {
      ticking = true;
      window.requestAnimationFrame(update);
    }
  }
  window.addEventListener("scroll", onScroll, { passive: true });
  window.addEventListener("resize", onScroll);
  update();

  /* ---------- 带锚点进入时定位到章节（避开吸顶栏） ---------- */
  function jumpToHash() {
    const raw = (window.location.hash || "").slice(1);
    if (!raw) return;
    let id = raw;
    try { id = decodeURIComponent(raw); } catch (e) { /* ignore */ }
    const target = document.getElementById(id);
    if (!target) return;
    const y = Math.max(0, target.getBoundingClientRect().top + window.scrollY - 78);
    try { window.scrollTo({ top: y, behavior: "instant" }); }
    catch (e) { window.scrollTo(0, y); }
    setActive(id);
    update();
  }
  setTimeout(jumpToHash, 40);
  window.addEventListener("load", () => setTimeout(jumpToHash, 40));
  window.addEventListener("hashchange", jumpToHash);

  if (toTop) {
    toTop.addEventListener("click", () => window.scrollTo({ top: 0, behavior: "smooth" }));
  }
  document.querySelectorAll("[data-to-top]").forEach((a) => {
    a.addEventListener("click", (e) => { e.preventDefault(); window.scrollTo({ top: 0, behavior: "smooth" }); });
  });

  /* ---------- 侧栏：展开 / 收起 ---------- */
  const groups = Array.from(document.querySelectorAll(".sidebar details.nav-group"));
  const toggleAll = document.getElementById("toggleAll");
  function syncToggleLabel() {
    if (!toggleAll) return;
    const allOpen = groups.length > 0 && groups.every((d) => d.open);
    toggleAll.textContent = allOpen ? "收起全部" : "展开全部";
  }
  if (toggleAll) {
    toggleAll.addEventListener("click", () => {
      const allOpen = groups.every((d) => d.open);
      groups.forEach((d) => { d.open = !allOpen; });
      syncToggleLabel();
    });
    groups.forEach((d) => d.addEventListener("toggle", syncToggleLabel));
    syncToggleLabel();
  }

  /* ---------- 移动端目录抽屉 ---------- */
  function closeDrawer() {
    document.body.classList.remove("sidebar-open");
    if (menuBtn) menuBtn.setAttribute("aria-expanded", "false");
  }
  if (menuBtn) {
    menuBtn.addEventListener("click", () => {
      const open = document.body.classList.toggle("sidebar-open");
      menuBtn.setAttribute("aria-expanded", open ? "true" : "false");
      if (open && sidebar) {
        const active = sidebar.querySelector(".side-doc.active");
        if (active) active.scrollIntoView({ block: "center" });
      }
    });
  }
  if (backdrop) backdrop.addEventListener("click", closeDrawer);
  document.addEventListener("keydown", (e) => {
    if (e.key === "Escape") {
      closeDrawer();
      document.querySelectorAll(".site-header.nav-open").forEach((h) => h.classList.remove("nav-open"));
    }
  });

  /* ---------- 顶部移动导航 ---------- */
  document.querySelectorAll("[data-nav-toggle]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const header = btn.closest(".site-header");
      const open = header.classList.toggle("nav-open");
      btn.setAttribute("aria-expanded", open ? "true" : "false");
    });
  });
  document.addEventListener("click", (e) => {
    document.querySelectorAll(".site-header.nav-open").forEach((h) => {
      if (!h.contains(e.target)) h.classList.remove("nav-open");
    });
  });

  /* ---------- 相关案例 ---------- */
  const CASE_DATA = window.CASE_DATA;
  const relatedCard = document.getElementById("relatedCard");
  const relatedEl = document.getElementById("relatedCases");
  if (CASE_DATA && relatedCard && relatedEl) {
    const list = CASE_DATA.cases.filter((c) => (c.related || []).includes(docId)).slice(0, 5);
    if (list.length) {
      relatedEl.innerHTML = list.map((c) => `
        <a href="../atlas.html#case=${encodeURIComponent(c.id)}">
          <strong>${c.name}${c.curated ? " · " + c.title : ""}</strong>
          <span>${c.typeLabel} · ${c.year} · ${c.stage === "pending" ? "在建 / 观察" : "已投产"}</span>
        </a>`).join("");
      relatedCard.hidden = false;
    }
  }

  /* ---------- 快捷键：+ / - 字号，[ / ] 上一页下一篇 ---------- */
  const prevLink = document.querySelector(".doc-pager .pager-card:not(.next):not(.pager-empty)");
  const nextLink = document.querySelector(".doc-pager .pager-card.next:not(.pager-empty)");
  document.addEventListener("keydown", (e) => {
    const tag = (document.activeElement && document.activeElement.tagName) || "";
    if (/input|textarea|select/i.test(tag) || e.metaKey || e.ctrlKey || e.altKey) return;
    if (e.key === "+" || e.key === "=") { if (fontUp) fontUp.click(); }
    else if (e.key === "-" || e.key === "_") { if (fontDown) fontDown.click(); }
    else if (e.key === "[") { if (prevLink) window.location.href = prevLink.getAttribute("href"); }
    else if (e.key === "]") { if (nextLink) window.location.href = nextLink.getAttribute("href"); }
  });
})();
