/* 案例图谱交互：时期 / 类型 / 状态 / 关键词四重筛选，卡片与详情联动 */
(function () {
  "use strict";

  const DATA = window.CASE_DATA;
  if (!DATA) return;
  const CASES = DATA.cases;
  const EXCERPTS = DATA.excerpts || {};
  const TYPES = DATA.types || [];

  const esc = (s) => String(s == null ? "" : s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const escRe = (s) => s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");

  function stripHtml(html) {
    const div = document.createElement("div");
    div.innerHTML = html || "";
    return div.textContent || "";
  }

  CASES.forEach((c) => {
    const ex = EXCERPTS[c.anchor];
    c._excerptText = ex ? stripHtml(ex.html) : "";
    c._hay = [
      c.name, c.en, c.typeLabel, c.year, c.title, c.headline, c.summary,
      c.db, c.vendor, (c.sources || []).map((s) => s[1]).join(" "), c._excerptText
    ].join(" ").toLowerCase();
  });

  const TYPE_LABELS = [["all", "全部"]].concat(TYPES.map(([k, label]) => [k, label]));
  const PERIODS = [
    ["all", "全部时期"], ["early", "2014—2018 起步"], ["breakthrough", "2019—2021 首例突破"],
    ["scale", "2022—2024 规模化"], ["finale", "2025—2026 收官 + 在建"]
  ];

  const state = {
    type: "all", period: "all", stage: "all", q: "",
    selected: null
  };

  const cardsEl = document.getElementById("caseCards");
  const detailEl = document.getElementById("detail");
  const typeChipsEl = document.getElementById("typeChips");
  const metaEl = document.getElementById("resultMeta");
  const searchEl = document.getElementById("caseSearch");
  const timelineEl = document.getElementById("timeline");
  const stageSeg = document.getElementById("stageSeg");
  const clearBtn = document.getElementById("clearFilters");
  const toast = document.getElementById("toast");

  function showToast(msg) {
    if (!toast) return;
    toast.textContent = msg;
    toast.classList.add("show");
    clearTimeout(showToast._t);
    showToast._t = setTimeout(() => toast.classList.remove("show"), 1900);
  }

  /* ---------- 哈希深链 ---------- */
  function caseFromHash() {
    const m = /(?:^|[#&])case=([^&]+)/.exec(window.location.hash || "");
    if (!m) return null;
    let id = m[1];
    try { id = decodeURIComponent(id); } catch (e) { /* ignore */ }
    return CASES.find((c) => c.id === id) || null;
  }

  function setHash(id, replace) {
    const hash = "#case=" + encodeURIComponent(id);
    if (window.location.hash === hash) return;
    if (replace) history.replaceState(null, "", hash);
    else window.location.hash = hash;
  }

  /* ---------- 筛选 ---------- */
  function tokens() {
    return state.q.trim().toLowerCase().split(/\s+/).filter(Boolean);
  }

  function filtered() {
    const tk = tokens();
    return CASES.filter((c) => {
      if (state.type !== "all" && c.group !== state.type) return false;
      if (state.period !== "all" && c.period !== state.period) return false;
      if (state.stage !== "all" && c.stage !== state.stage) return false;
      if (tk.length && !tk.every((t) => c._hay.includes(t))) return false;
      return true;
    });
  }

  function filtersActive() {
    return state.type !== "all" || state.period !== "all" || state.stage !== "all" || !!state.q.trim();
  }

  function highlight(text, tk) {
    let out = esc(text);
    tk.forEach((t) => {
      if (!t) return;
      out = out.replace(new RegExp(escRe(esc(t)), "gi"), (m) => `<mark>${m}</mark>`);
    });
    return out;
  }

  /* ---------- 渲染：筛选器 ---------- */
  function renderTypeChips() {
    typeChipsEl.innerHTML = TYPE_LABELS.map(([val, label]) => {
      const n = val === "all" ? CASES.length : CASES.filter((c) => c.group === val).length;
      return `<button class="chip ${state.type === val ? "active" : ""}" type="button" data-type="${val}" aria-pressed="${state.type === val}">${esc(label)}<span class="n">${n}</span></button>`;
    }).join("");
  }

  function renderCounts() {
    const counts = { all: CASES.length };
    PERIODS.forEach(([p]) => { if (p !== "all") counts[p] = CASES.filter((c) => c.period === p).length; });
    Object.keys(counts).forEach((k) => {
      const el = timelineEl.querySelector(`[data-count="${k}"]`);
      if (el) el.textContent = counts[k] + " 个节点";
    });
    timelineEl.querySelectorAll(".tl-btn").forEach((b) => {
      const on = b.dataset.period === state.period;
      b.classList.toggle("active", on);
      b.setAttribute("aria-selected", on ? "true" : "false");
    });
    stageSeg.querySelectorAll("button").forEach((b) => b.classList.toggle("active", b.dataset.stage === state.stage));
    if (clearBtn) clearBtn.hidden = !filtersActive();
  }

  /* ---------- 渲染：卡片列表 ---------- */
  function renderList() {
    const data = filtered();
    const tk = tokens();
    if (!data.length) {
      cardsEl.innerHTML = `<div class="empty">没有符合条件的案例。试试切换时期、类型或状态，或清除搜索关键词。<br><button class="empty-reset" type="button" id="emptyReset">清除全部筛选</button></div>`;
      metaEl.innerHTML = `显示 <strong>0</strong> / ${CASES.length} 个案例节点`;
      const btn = document.getElementById("emptyReset");
      if (btn) btn.addEventListener("click", clearAll);
      return;
    }
    if (!data.some((c) => c.id === state.selected)) state.selected = data[0].id;
    metaEl.innerHTML = `显示 <strong>${data.length}</strong> / ${CASES.length} 个案例节点${filtersActive() ? " · 筛选生效中" : ""}`;
    cardsEl.innerHTML = data.map((c) => `
      <button class="case-card ${state.selected === c.id ? "active" : ""}" type="button" data-id="${c.id}" aria-pressed="${state.selected === c.id}">
        <div class="cc-top">
          <span class="type-tag">${esc(c.typeLabel)}${c.extra ? " · 单列" : ""}</span>
          <span class="cc-year">${esc(c.year)}</span>
        </div>
        <h3 class="cc-name"><span class="status-dot ${c.stage === "pending" ? "pending" : ""}"></span>${highlight(c.name, tk)}</h3>
        <p class="cc-title">${highlight(c.curated ? c.title : c.headline, tk)}</p>
        <div class="cc-meta"><span>${esc(c.curated ? c.db : (c.db || "机构索引"))}</span><span>${c.stage === "pending" ? "在建 / 观察" : "已投产"}</span></div>
      </button>`).join("");
    cardsEl.querySelectorAll(".case-card").forEach((el) => {
      el.addEventListener("click", () => selectCase(el.dataset.id));
    });
  }

  function updateCardSelection() {
    cardsEl.querySelectorAll(".case-card").forEach((el) => {
      const on = el.dataset.id === state.selected;
      el.classList.toggle("active", on);
      el.setAttribute("aria-pressed", on ? "true" : "false");
    });
  }

  /* ---------- 渲染：详情 ---------- */
  const DOC_TITLES = {
    architecture: "分布式架构", application: "应用架构", accounting: "账务处理与账户体系",
    migration: "迁移工程", delivery: "建设交付实施", security: "安全与合规", testing: "测试与质量保障",
    databases: "分布式数据库", infrastructure: "基础设施", operations: "稳态运维", xinchuang: "金融信创生态全景",
    "credit-card": "信用卡核心", vendors: "厂商与产品", cases: "银行实践案例", verification: "待核实与跟踪清单",
    concepts: "核心概念与工程判断", timeline: "发展时间线"
  };

  function sourceBadges(sources) {
    if (!sources || !sources.length) return "";
    return `<div class="sources">` + sources.map(([level, name]) => {
      const cls = level === "一手" ? "primary" : (level === "权威二手" ? "auth" : (level === "待核实" ? "check" : "second"));
      return `<span class="badge ${cls}">${esc(level)}</span>`;
    }).join("") + `<span class="src-name">${esc(sources.map((s) => s[1]).join(" · "))}</span></div>`;
  }

  function renderDetail() {
    const visible = filtered();
    if (!visible.length) {
      detailEl.innerHTML = `<div style="padding:46px 10px;text-align:center;color:#7d7a70;font-size:13px;line-height:1.9">当前筛选条件下没有案例。<br>试试切换时期或清除搜索关键词。</div>`;
      return;
    }
    const c = visible.find((x) => x.id === state.selected) || visible[0];
    state.selected = c.id;
    const idx = visible.findIndex((x) => x.id === c.id);
    const ex = EXCERPTS[c.anchor];
    const anchorHref = c.anchor ? DATA.meta.caseDoc + "#" + encodeURIComponent(c.anchor) : DATA.meta.caseDoc;

    let bodyHtml = "";
    if (c.curated) {
      bodyHtml += c.metrics && c.metrics.length
        ? `<div class="metrics">${c.metrics.map((m) => `<div class="metric"><strong>${esc(m[0])}</strong><span>${esc(m[1])}</span></div>`).join("")}</div>`
        : "";
      bodyHtml += `<p class="block-label">路径与看点</p><div class="d-body"><p>${esc(c.summary)}</p></div>`;
      if (c.why) bodyHtml += `<div class="why"><p><strong>为什么值得看：</strong>${esc(c.why)}</p></div>`;
      const rows = [];
      if (c.db) rows.push(`<div class="d-meta-row"><dt>数据库</dt><dd>${esc(c.db)}</dd></div>`);
      if (c.vendor) rows.push(`<div class="d-meta-row"><dt>厂商 / 实施</dt><dd>${esc(c.vendor)}</dd></div>`);
      if (c.sources && c.sources.length) rows.push(`<div class="d-meta-row"><dt>证据来源</dt><dd>${sourceBadges(c.sources)}</dd></div>`);
      bodyHtml += `<dl class="d-meta">${rows.join("")}</dl>`;
    } else {
      bodyHtml += `
        <dl class="d-meta">
          <div class="d-meta-row"><dt>机构类型</dt><dd>${esc(c.typeLabel)}</dd></div>
          <div class="d-meta-row"><dt>覆盖时间</dt><dd>${esc(c.year)}</dd></div>
          <div class="d-meta-row"><dt>原文位置</dt><dd>cases.md ·「${esc(c.sectionTitle || "按机构索引")}」${c.detailLabel ? "（" + esc(c.detailLabel) + "）" : ""}</dd></div>
        </dl>`;
    }

    let excerptHtml = "";
    if (ex) {
      if (c.curated) {
        excerptHtml = `
        <details class="excerpt-card excerpt-fold">
          <summary class="excerpt-cap"><span>原文摘录 · 节选自 <b>cases.md「${esc(ex.title)}」</b></span><span class="fold-hint"></span></summary>
          <div class="excerpt-wrap md-body">${ex.html}</div>
        </details>`;
      } else {
        excerptHtml = `
        <div class="excerpt-card">
          <div class="excerpt-cap"><span>原文摘录 · 节选自 <b>cases.md「${esc(ex.title)}」</b></span><a href="${anchorHref}">阅读完整一节 →</a></div>
          <div class="excerpt-wrap md-body">${ex.html}</div>
        </div>`;
      }
    }

    const related = (c.related || []).filter((id) => DOC_TITLES[id]);
    detailEl.innerHTML = `
      <div class="d-top">
        <div class="d-tags">
          <span class="d-tag">${esc(c.typeLabel)}</span>
          <span class="d-tag ${c.stage === "pending" ? "status-pending" : "status-ok"}">${c.stage === "pending" ? "在建 / 观察" : "已投产"}</span>
          <span class="d-tag">${esc(c.year)}</span>
          ${c.curated ? '<span class="d-tag curated">精选条目</span>' : '<span class="d-tag">索引条目</span>'}
        </div>
        <div class="d-nav">
          <button type="button" id="prevCase" aria-label="上一条案例" title="上一条（←）">←</button>
          <button type="button" id="nextCase" aria-label="下一条案例" title="下一条（→）">→</button>
        </div>
      </div>
      <h2>${esc(c.name)}</h2>
      ${c.en ? `<p class="d-en">${esc(c.en)}</p>` : ""}
      <p class="d-headline">${esc(c.curated ? c.headline : c.headline)}</p>
      ${bodyHtml}
      ${excerptHtml}
      <div class="d-foot">
        <a class="primary-link" href="${anchorHref}">在 cases.md 阅读完整一节 →</a>
        ${related.length ? `<a href="docs/${related[0]}.html">相关方法论：${esc(DOC_TITLES[related[0]])} →</a>` : ""}
        <p class="proto-note">第 ${idx + 1} / ${visible.length} 条（当前筛选）· 数据截至 ${esc(DATA.meta.snapshot)}；精选条目的指标为便于扫读做了截取，完整口径、来源链接以 cases.md 原文为准。</p>
      </div>`;

    document.getElementById("prevCase").addEventListener("click", () => stepCase(-1));
    document.getElementById("nextCase").addEventListener("click", () => stepCase(1));
  }

  function selectCase(id, opts) {
    if (!CASES.some((c) => c.id === id)) return;
    state.selected = id;
    updateCardSelection();
    renderDetail();
    setHash(id, true);
    if ((opts && opts.scroll) || window.innerWidth <= 1040) {
      const rect = detailEl.closest(".detail-pane").getBoundingClientRect();
      if (rect.top > window.innerHeight - 120 || window.innerWidth <= 1040) {
        detailEl.closest(".detail-pane").scrollIntoView({ behavior: "smooth", block: "start" });
      }
    }
  }

  function stepCase(delta) {
    const list = filtered();
    if (!list.length) return;
    const idx = list.findIndex((x) => x.id === state.selected);
    const next = list[(idx + delta + list.length) % list.length];
    if (next) {
      selectCase(next.id);
      const activeCard = cardsEl.querySelector('.case-card.active');
      if (activeCard) activeCard.scrollIntoView({ block: "nearest" });
    }
  }

  function refresh() {
    renderCounts();
    renderList();
    renderDetail();
    if (state.selected) setHash(state.selected, true);
  }

  function clearAll() {
    state.type = "all"; state.period = "all"; state.stage = "all"; state.q = "";
    if (searchEl) searchEl.value = "";
    renderTypeChips();
    refresh();
  }

  /* ---------- 事件 ---------- */
  typeChipsEl.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-type]");
    if (!btn) return;
    state.type = btn.dataset.type;
    renderTypeChips();
    refresh();
  });

  timelineEl.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-period]");
    if (!btn) return;
    state.period = btn.dataset.period;
    refresh();
  });

  stageSeg.addEventListener("click", (e) => {
    const btn = e.target.closest("[data-stage]");
    if (!btn) return;
    state.stage = btn.dataset.stage;
    refresh();
  });

  let searchTimer;
  if (searchEl) {
    searchEl.addEventListener("input", () => {
      clearTimeout(searchTimer);
      searchTimer = setTimeout(() => {
        state.q = searchEl.value;
        refresh();
      }, 80);
    });
    searchEl.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && searchEl.value) {
        e.stopPropagation();
        searchEl.value = "";
        state.q = "";
        refresh();
      }
    });
  }
  if (clearBtn) clearBtn.addEventListener("click", clearAll);

  document.addEventListener("keydown", (e) => {
    const tag = (document.activeElement && document.activeElement.tagName) || "";
    const typing = /input|textarea|select/i.test(tag) || document.activeElement.isContentEditable;
    if (e.key === "/" && !typing) {
      e.preventDefault();
      if (searchEl) { searchEl.focus(); searchEl.select(); }
    } else if (!typing && e.key === "ArrowLeft") {
      stepCase(-1);
    } else if (!typing && e.key === "ArrowRight") {
      stepCase(1);
    }
  });

  window.addEventListener("hashchange", () => {
    const c = caseFromHash();
    if (c && c.id !== state.selected) {
      // 若目标案例被当前筛选隐藏，先放宽筛选让深链依然可见
      const visible = filtered();
      if (!visible.some((x) => x.id === c.id)) {
        state.type = "all"; state.period = "all"; state.stage = "all"; state.q = "";
        if (searchEl) searchEl.value = "";
        renderTypeChips();
        renderCounts();
        renderList();
      }
      state.selected = c.id;
      updateCardSelection();
      renderDetail();
    }
  });

  /* ---------- 初始化 ---------- */
  const initial = caseFromHash();
  renderTypeChips();
  if (initial) {
    state.selected = initial.id;
  } else {
    state.selected = null;
  }
  renderCounts();
  renderList();
  renderDetail();
  if (initial) {
    setTimeout(() => {
      const card = cardsEl.querySelector('.case-card.active');
      if (card) card.scrollIntoView({ block: "center" });
    }, 30);
  } else if (state.selected) {
    setHash(state.selected, true);
  }
})();
