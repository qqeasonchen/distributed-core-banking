/* 知识门户交互：全站搜索、内容地图过滤、角色路径、移动导航 */
(function () {
  "use strict";

  const DATA = window.DCB_SEARCH;
  if (!DATA) return;
  const DOCS = DATA.docs;
  const BY_ID = {};
  DOCS.forEach((d) => { BY_ID[d.id] = d; });

  const esc = (s) => String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const escRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

  /* ---------- 预计算搜索字段 ---------- */
  DOCS.forEach((d) => {
    d._headings = (d.headings || []).map((h) => ({ ...h, lower: h.text.toLowerCase() }));
    d._titleL = d.title.toLowerCase();
    d._descL = (d.desc + " " + d.tags + " " + d.en).toLowerCase();
    d._textL = (d.text || "").toLowerCase();
    d._hay = [d._titleL, d._descL, d._headings.map((h) => h.lower).join(" "), d._textL].join(" ");
  });

  function highlight(text, tokens) {
    let out = esc(text);
    tokens.forEach((t) => {
      if (!t) return;
      out = out.replace(new RegExp(escRe(esc(t)), "gi"), (m) => `<mark>${m}</mark>`);
    });
    return out;
  }

  function searchDocs(raw) {
    const tokens = raw.trim().toLowerCase().split(/\s+/).filter(Boolean);
    if (!tokens.length) return { tokens, results: [] };
    const results = [];
    DOCS.forEach((d) => {
      if (!tokens.every((t) => d._hay.includes(t))) return;
      let score = 0;
      tokens.forEach((t) => {
        if (d._titleL.includes(t)) score += 12;
        if (d._descL.includes(t)) score += 5;
        const hMatch = d._headings.find((h) => h.lower.includes(t));
        if (hMatch) score += 4;
        const occurrences = d._textL.split(t).length - 1;
        score += Math.min(occurrences, 25) * 0.4;
      });
      if (d.knowledge) score += 0.6;
      // 命中的第一个小标题：用于结果跳转
      let anchor = "";
      let headingHit = "";
      for (const h of d._headings) {
        if (tokens.some((t) => h.lower.includes(t))) { anchor = h.id; headingHit = h.text; break; }
      }
      // 摘要片段
      let snippet = d.desc;
      const first = tokens.map((t) => d._textL.indexOf(t)).filter((i) => i >= 0).sort((a, b) => a - b)[0];
      if (first !== undefined) {
        const start = Math.max(0, first - 46);
        const end = Math.min(d.text.length, first + 108);
        snippet = (start > 0 ? "…" : "") + d.text.slice(start, end).replace(/\s+/g, " ") + (end < d.text.length ? "…" : "");
      }
      results.push({ doc: d, score, anchor, headingHit, snippet });
    });
    results.sort((a, b) => b.score - a.score || a.doc.title.localeCompare(b.doc.title, "zh"));
    return { tokens, results: results.slice(0, 10), total: results.length };
  }

  /* ---------- DOM ---------- */
  const input = document.getElementById("docSearch");
  const panel = document.getElementById("searchPanel");
  const searchBtn = document.getElementById("searchBtn");
  const metaEl = document.getElementById("searchMeta");
  const emptyEl = document.getElementById("emptyState");
  const groups = Array.from(document.querySelectorAll(".group-card"));
  const chips = Array.from(document.querySelectorAll(".doc-chip"));
  const initialMeta = metaEl ? metaEl.textContent : "";
  const toast = document.getElementById("toast");

  let currentResults = [];
  let activeIndex = -1;
  let panelOpen = false;

  function showToast(msg) {
    if (!toast) return;
    toast.textContent = msg;
    toast.classList.add("show");
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => toast.classList.remove("show"), 2000);
  }

  function openResult(r) {
    const url = "docs/" + r.doc.id + ".html" + (r.anchor ? "#" + encodeURIComponent(r.anchor) : "");
    window.location.href = url;
  }

  function renderPanel(result, q) {
    if (!q.trim()) { closePanel(); return; }
    currentResults = result.results;
    activeIndex = -1;
    if (!currentResults.length) {
      panel.innerHTML = `<div class="sr-empty">没有找到包含「${esc(q.trim())}」的文档。<br>试试更短的关键词，例如「热点账户」「OceanBase」「一表通」。</div>`;
    } else {
      panel.innerHTML =
        `<div class="sp-head"><span>全站搜索 · 匹配 <b>${result.total}</b> 篇文档</span><span>↑↓ 选择 · Enter 打开 · Esc 关闭</span></div>` +
        currentResults.map((r, i) => `
          <div class="sr-item" role="option" data-index="${i}" id="sr-${i}">
            <div class="sr-title"><span>${highlight(r.doc.title, result.tokens)}</span><span class="sr-path">${esc(r.doc.en)} · ${esc(r.doc.groupTitle)}</span></div>
            <div class="sr-meta">${r.doc.knowledge ? "知识层" : "资料层"} · 约 ${r.doc.minutes} 分钟${r.headingHit ? " · 命中章节「" + highlight(r.headingHit, result.tokens) + "」" : ""}</div>
            <div class="sr-snippet">${highlight(r.snippet, result.tokens)}</div>
          </div>`).join("") +
        `<div class="sp-foot"><span><b>Enter</b> 打开最佳匹配</span><span><b>点击「检索」</b> 过滤下方内容地图</span></div>`;
    }
    panel.hidden = false;
    panelOpen = true;
    panel.querySelectorAll(".sr-item").forEach((el) => {
      el.addEventListener("mousedown", (e) => { e.preventDefault(); });
      el.addEventListener("click", () => {
        const r = currentResults[Number(el.dataset.index)];
        if (r) openResult(r);
      });
    });
  }

  function closePanel() {
    panel.hidden = true;
    panelOpen = false;
    activeIndex = -1;
    input.setAttribute("aria-expanded", "false");
  }

  function setActive(i) {
    const items = Array.from(panel.querySelectorAll(".sr-item"));
    if (!items.length) return;
    activeIndex = (i + items.length) % items.length;
    items.forEach((el, idx) => {
      el.classList.toggle("active", idx === activeIndex);
      el.setAttribute("aria-selected", idx === activeIndex ? "true" : "false");
    });
    items[activeIndex].scrollIntoView({ block: "nearest" });
  }

  function filterMap(raw) {
    const tokens = raw.trim().toLowerCase().split(/\s+/).filter(Boolean);
    let matchedDocs = 0;
    chips.forEach((chip) => {
      const d = BY_ID[chip.dataset.doc];
      const ok = !tokens.length || (d && tokens.every((t) => d._hay.includes(t)));
      chip.classList.toggle("hidden", !!tokens.length && !ok);
      if (ok && tokens.length) matchedDocs++;
    });
    groups.forEach((g) => {
      const visible = g.querySelectorAll(".doc-chip:not(.hidden)").length;
      g.classList.toggle("hidden", !!tokens.length && visible === 0);
    });
    if (emptyEl) emptyEl.classList.toggle("show", !!tokens.length && matchedDocs === 0);
    if (metaEl) {
      metaEl.textContent = tokens.length
        ? `「${raw.trim()}」匹配 ${matchedDocs} 篇正文 · 点击「检索」结果中的文档或章节打开`
        : initialMeta;
    }
  }

  function runSearch(raw, opts) {
    const result = searchDocs(raw);
    filterMap(raw);
    renderPanel(result, raw);
    input.setAttribute("aria-expanded", result.results.length ? "true" : "false");
    if (opts && opts.scrollMap) {
      closePanel();
      const map = document.getElementById("map");
      if (map) map.scrollIntoView({ behavior: "smooth", block: "start" });
    }
  }

  if (input && panel) {
    input.setAttribute("aria-expanded", "false");
    input.setAttribute("aria-controls", "searchPanel");
    input.addEventListener("input", () => runSearch(input.value));
    input.addEventListener("focus", () => { if (input.value.trim() && !panelOpen) runSearch(input.value); });
    input.addEventListener("keydown", (e) => {
      if (e.key === "ArrowDown") { e.preventDefault(); if (!panelOpen && input.value.trim()) runSearch(input.value); setActive(activeIndex + 1); }
      else if (e.key === "ArrowUp") { e.preventDefault(); setActive(activeIndex - 1); }
      else if (e.key === "Enter") {
        e.preventDefault();
        const pick = activeIndex >= 0 ? currentResults[activeIndex] : currentResults[0];
        if (panelOpen && pick) openResult(pick);
        else runSearch(input.value, { scrollMap: true });
      } else if (e.key === "Escape") { closePanel(); }
    });
    document.addEventListener("click", (e) => {
      if (!panelOpen) return;
      if (!e.target.closest("#searchWrap")) closePanel();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && panelOpen) closePanel();
      if (e.key === "/" && !panelOpen && !/input|textarea|select/i.test(document.activeElement.tagName)) {
        e.preventDefault();
        input.focus();
        input.select();
      }
    });
    if (searchBtn) {
      searchBtn.addEventListener("click", () => runSearch(input.value, { scrollMap: true }));
    }
  }

  /* ---------- 快捷关键词 ---------- */
  document.querySelectorAll(".quick button[data-q]").forEach((b) => {
    b.addEventListener("click", () => {
      input.value = b.dataset.q;
      runSearch(input.value);
      input.focus();
      // 让下拉结果进入视口
      if (panel && !panel.hidden) panel.scrollIntoView({ behavior: "smooth", block: "nearest" });
    });
  });

  /* ---------- 清除筛选 ---------- */
  const resetBtn = document.getElementById("resetSearch");
  if (resetBtn) {
    resetBtn.addEventListener("click", () => {
      if (input) input.value = "";
      currentResults = [];
      filterMap("");
      closePanel();
      if (input) input.focus();
    });
  }

  /* ---------- 阅读路径 ---------- */
  const PATHS = {
    beginner: {
      label: "路径 01 · 建立直觉",
      title: "先懂账，再懂「分布式」",
      desc: "不从中间件开始。先理解核心系统为什么难、难在哪，再回头看分布式解决了什么、又引入了什么。",
      steps: [
        ["核心概念与工程判断", "concepts", "读懂复式记账、账户与强一致底线"],
        ["发展时间线", "timeline", "用 2014—2026 四个阶段建立坐标"],
        ["分布式架构", "architecture", "单元化、多活与流量路由是什么"],
        ["账务处理与账户体系", "accounting", "热点账户、业会分离、双余额日切"]
      ],
      cta: "从核心概念开始阅读 →",
      href: "docs/concepts.html"
    },
    architect: {
      label: "路径 02 · 工程方案",
      title: "把架构、迁移与安全连成闭环",
      desc: "这一路径按「怎么拆 → 事务放哪 → 怎么迁 → 怎么守底线」排列，适合方案评审前通读。",
      steps: [
        ["分布式架构", "architecture", "单元化、多活与两地三中心"],
        ["迁移工程", "migration", "不停机换引擎、回放与灰度切换"],
        ["测试与质量保障", "testing", "混沌、压测与四层对账"],
        ["安全与合规", "security", "国密、密钥体系与供应链治理"]
      ],
      cta: "从分布式架构开始 →",
      href: "docs/architecture.html"
    },
    leader: {
      label: "路径 03 · 决策视角",
      title: "先看真实路径，再算组织与成本",
      desc: "不从技术细节切入。先看不同规模银行怎么选路线，再用交付与成本框架校准预期。",
      steps: [
        ["银行实践案例", "cases", "大行收官、股份行分化、农信换芯"],
        ["建设交付实施", "delivery", "五大建设模式与项目启动三件事"],
        ["投入与成本", "delivery", "科技投入基线、五年 TCO 与组织保障"],
        ["厂商与产品", "vendors", "交付格局与选型边界"]
      ],
      cta: "打开案例图谱 →",
      href: "atlas.html"
    }
  };

  const panelEl = document.getElementById("pathPanel");
  function renderPath(key) {
    const p = PATHS[key];
    if (!p || !panelEl) return;
    panelEl.innerHTML = `
      <p class="p-label">${p.label}</p>
      <h3 class="pt">${p.title}</h3>
      <p class="p-desc">${p.desc}</p>
      <ol class="steps">
        ${p.steps.map((s, i) => `
          <li><a href="docs/${s[1]}.html">
            <span class="s-n">STEP 0${i + 1}</span>
            <strong>${s[0]}</strong>
            <span class="s-d">${s[2]}</span>
          </a></li>`).join("")}
      </ol>
      <a class="path-cta" href="${p.href}">${p.cta}</a>`;
  }
  const tabs = Array.from(document.querySelectorAll(".path-tab"));
  tabs.forEach((btn) => {
    btn.addEventListener("click", () => {
      tabs.forEach((b) => { b.classList.remove("active"); b.setAttribute("aria-selected", "false"); });
      btn.classList.add("active");
      btn.setAttribute("aria-selected", "true");
      renderPath(btn.dataset.path);
    });
  });
  if (panelEl) renderPath("beginner");

  /* ---------- 继续阅读 ---------- */
  const resumeSlot = document.getElementById("resumeSlot");
  if (resumeSlot) {
    try {
      const raw = localStorage.getItem("dcb:lastRead");
      if (raw) {
        const saved = JSON.parse(raw);
        if (saved && BY_ID[saved.id]) {
          const d = BY_ID[saved.id];
          resumeSlot.innerHTML =
            `<a class="resume-chip" href="docs/${d.id}.html"><small>继续上次阅读</small><span>${esc(d.title)}</span><span>· ${esc(d.groupTitle)} →</span></a>`;
        }
      }
    } catch (e) { /* localStorage 不可用时静默降级 */ }
  }

  /* ---------- 移动端导航 ---------- */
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

  /* ---------- 聚焦搜索 ---------- */
  function focusSearch() {
    if (!input) return;
    input.focus();
    input.scrollIntoView({ behavior: "smooth", block: "center" });
  }
  const params = new URLSearchParams(window.location.search);
  if (params.get("focus") === "search" || window.location.hash === "#search") {
    setTimeout(focusSearch, 60);
    if (window.location.hash === "#search") history.replaceState(null, "", window.location.pathname + window.location.search);
  }
  document.addEventListener("keydown", (e) => {
    if (e.key === "s" && e.metaKey) { e.preventDefault(); focusSearch(); }
  });
  window.__dcbFocusSearch = focusSearch;
})();
