/* ═══════════════════════════════════════════════════════════════
   STARTUP IDEA VALIDATOR — Frontend Application
   Pure Vanilla JS · No framework · No build step
═══════════════════════════════════════════════════════════════ */

const API_URL = "http://localhost:8000";   // matches uvicorn default port

// ─── Application State ───────────────────────────────────────────
const state = {
  screen: "idea",
  idea: "",
  founderInputs: {},
  result: null,
  currentStep: 1,
  totalSteps: 5,
};

// ─── Screen Manager ──────────────────────────────────────────────
const ScreenManager = {
  show(id) {
    document.querySelectorAll(".screen").forEach(s => {
      s.classList.remove("active", "visible");
    });
    const el = document.getElementById(`screen-${id}`);
    if (!el) return;
    el.classList.add("active");
    // Double rAF ensures transition fires after display:flex kicks in
    requestAnimationFrame(() => requestAnimationFrame(() => el.classList.add("visible")));
    state.screen = id;
  },
};

// ─── Question Flow ───────────────────────────────────────────────
const QuestionFlow = {
  render(step) {
    document.querySelectorAll(".question-card").forEach(c => c.classList.remove("active"));
    const card = document.querySelector(`.question-card[data-step="${step}"]`);
    if (card) card.classList.add("active");

    const fill = document.getElementById("progress-fill");
    if (fill) fill.style.width = `${(step / state.totalSteps) * 100}%`;

    const stepNum = document.getElementById("step-num");
    if (stepNum) stepNum.textContent = step;

    const continueBtn = document.getElementById("continue-btn");
    if (continueBtn) {
      continueBtn.textContent = step === state.totalSteps ? "Run Analysis →" : "Continue →";
    }
  },

  next(save = true) {
    if (save) this._save(state.currentStep);
    if (state.currentStep < state.totalSteps) {
      state.currentStep++;
      this.render(state.currentStep);
    } else {
      this._finish();
    }
  },

  skip() {
    this.next(false);
  },

  _save(step) {
    // Field names must match the backend FounderInputs schema exactly
    switch (step) {
      case 1: {
        const v = document.getElementById("q1-input").value.trim();
        if (v) state.founderInputs.problem_validation = v;
        break;
      }
      case 2: {
        const c = parseFloat(document.getElementById("q2-customers").value);
        const w = parseFloat(document.getElementById("q2-wtp").value);
        if (c > 0) state.founderInputs.potential_customers = c;
        if (w > 0) state.founderInputs.willingness_to_pay = w;
        if (c > 0 && w > 0) state.founderInputs.tam = c * w;
        break;
      }
      case 3: {
        const v = document.getElementById("q3-input").value.trim();
        if (v) state.founderInputs.solution_description = v;
        break;
      }
      case 4: {
        const v = document.getElementById("q4-input").value.trim();
        if (v) state.founderInputs.unfair_advantage = v;
        break;
      }
      case 5: {
        const ltv = parseFloat(document.getElementById("q5-ltv").value);
        const cac = parseFloat(document.getElementById("q5-cac").value);
        if (ltv > 0) state.founderInputs.ltv = ltv;
        if (cac > 0) state.founderInputs.cac = cac;
        break;
      }
    }
  },

  computeTAM() {
    const c = parseFloat(document.getElementById("q2-customers").value);
    const w = parseFloat(document.getElementById("q2-wtp").value);
    const fb = document.getElementById("tam-feedback");
    if (!fb) return;
    if (c > 0 && w > 0) {
      fb.textContent = `TAM Estimate: $${formatNumber(c * w)}`;
      fb.className = "live-feedback show success";
    } else {
      fb.className = "live-feedback";
    }
  },

  computeRatio() {
    const ltv = parseFloat(document.getElementById("q5-ltv").value);
    const cac = parseFloat(document.getElementById("q5-cac").value);
    const fb = document.getElementById("ratio-feedback");
    if (!fb) return;
    if (ltv > 0 && cac > 0) {
      const ratio = ltv / cac;
      let text, cls;
      if (ratio >= 3)        { text = `✓ PURSUE — LTV:CAC = ${ratio.toFixed(1)}:1`;       cls = "success"; }
      else if (ratio >= 1.5) { text = `~ WORTH TESTING — LTV:CAC = ${ratio.toFixed(1)}:1`; cls = "warning"; }
      else                   { text = `✗ DO NOT PURSUE — LTV:CAC = ${ratio.toFixed(1)}:1`; cls = "danger"; }
      fb.textContent = text;
      fb.className = `live-feedback show ${cls}`;
    } else {
      fb.className = "live-feedback";
    }
  },

  _finish() {
    ScreenManager.show("loading");
    StageTimer.start();

    // Fire API immediately — non-blocking
    APIClient.analyze(state.idea, state.founderInputs)
      .then(result => {
        state.result = result;
        // Fast-forward any remaining stage animations, then show results
        StageTimer.fastForward().then(() => {
          setTimeout(() => {
            ResultRenderer.render(result);
            ScreenManager.show("results");
          }, 600);
        });
      })
      .catch(err => {
        LoadingError.show(err.message || "Analysis failed. Please try again.");
      });
  },
};

// ─── Stage Timer ─────────────────────────────────────────────────
//  Realistic delays that mirror real pipeline latency (ms)
//  9 stages: fragment, search, extract, forum, psychometric, deep-AI, score, verdict, assemble
const STAGE_DELAYS = [4000, 35000, 8000, 15000, 6000, 50000, 2000, 6000, 2000];

const StageTimer = {
  _current: 0,
  _cancelled: false,
  _timers: [],

  start() {
    this._current = 0;
    this._cancelled = false;
    this._timers = [];
    // Reset all cards to pending
    document.querySelectorAll(".stage-card").forEach(c => {
      c.classList.remove("active", "done");
      const s = c.querySelector(".stage-status");
      s.className = "stage-status pending";
      s.textContent = "⏳";
    });
    this._activate(1);
  },

  _activate(n) {
    if (this._cancelled || n > 9) {
      if (!this._cancelled && n > 9) this._markDone(9);
      return;
    }
    this._current = n;
    if (n > 1) this._markDone(n - 1);
    const card = document.querySelector(`.stage-card[data-stage="${n}"]`);
    if (card) {
      card.classList.add("active");
      const s = card.querySelector(".stage-status");
      s.className = "stage-status spinning";
      s.textContent = "";
    }
    const t = setTimeout(() => this._activate(n + 1), STAGE_DELAYS[n - 1]);
    this._timers.push(t);
  },

  _markDone(n) {
    const card = document.querySelector(`.stage-card[data-stage="${n}"]`);
    if (!card) return;
    card.classList.remove("active");
    card.classList.add("done");
    const s = card.querySelector(".stage-status");
    s.className = "stage-status done-status";
    s.textContent = "✓";
  },

  fastForward() {
    this._cancelled = true;
    this._timers.forEach(t => clearTimeout(t));
    this._timers = [];
    for (let i = 1; i <= 9; i++) this._markDone(i);
    return new Promise(resolve => setTimeout(resolve, 400));
  },
};

// ─── API Client ──────────────────────────────────────────────────
const APIClient = {
  async analyze(idea, founderInputs) {
    const body = { idea };
    const hasData = Object.values(founderInputs).some(
      v => v !== null && v !== undefined && v !== ""
    );
    if (hasData) body.founder_inputs = founderInputs;

    const response = await fetch(`${API_URL}/analyze`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(body),
    });

    if (!response.ok) {
      let detail = `Server error ${response.status}`;
      try {
        const j = await response.json();
        detail = j.detail || JSON.stringify(j);
      } catch {
        detail = await response.text().then(t => t.slice(0, 300)).catch(() => detail);
      }
      throw new Error(detail);
    }

    return response.json();
  },
};

// ─── Loading Error ───────────────────────────────────────────────
const LoadingError = {
  show(msg) {
    StageTimer.fastForward();
    const errMsg = document.getElementById("error-message");
    if (errMsg) errMsg.textContent = msg;
    const errEl = document.getElementById("loading-error");
    if (errEl) errEl.classList.remove("hidden");
  },
};

// ─── Score Gauge ─────────────────────────────────────────────────
const CIRCUMFERENCE = 2 * Math.PI * 50; // ≈ 314.16

const ScoreGauge = {
  animate(circleId, valueId, value, colorMode) {
    const circle = document.getElementById(circleId);
    const valueEl = document.getElementById(valueId);
    if (!circle || !valueEl) return;

    // Color: green=good, red=bad
    // uniqueness: high = good; risk & competition: low = good
    let color;
    if (colorMode === "positive") {
      color = value >= 60 ? "#10b981" : value >= 35 ? "#f59e0b" : "#ef4444";
    } else {
      color = value <= 35 ? "#10b981" : value <= 65 ? "#f59e0b" : "#ef4444";
    }

    circle.style.stroke = color;
    valueEl.style.color = color;

    const targetOffset = CIRCUMFERENCE - (value / 100) * CIRCUMFERENCE;

    // Defer so CSS transition fires
    requestAnimationFrame(() => {
      circle.style.strokeDashoffset = targetOffset;
    });

    // Animate counter
    const duration = 1500;
    const start = performance.now();
    const tick = now => {
      const p = Math.min((now - start) / duration, 1);
      const eased = 1 - Math.pow(1 - p, 3);
      valueEl.textContent = Math.round(eased * value);
      if (p < 1) requestAnimationFrame(tick);
    };
    requestAnimationFrame(tick);
  },
};

// ─── Typewriter Effect ───────────────────────────────────────────
const Typewriter = {
  write(el, text, speed = 16) {
    if (!el) return;
    el.textContent = "";
    let i = 0;
    const tick = () => {
      if (i < text.length) {
        el.textContent += text[i++];
        setTimeout(tick, speed);
      }
    };
    tick();
  },
};

// ─── Result Renderer ─────────────────────────────────────────────
const ResultRenderer = {
  render(r) {
    // Idea display
    const ideaEl = document.getElementById("idea-display");
    if (ideaEl) ideaEl.textContent = `"${state.idea}"`;

    // 5 score gauges (top-level fields on the response)
    ScoreGauge.animate("gauge-uniqueness",  "gauge-uniqueness-val",  +(r.uniqueness          ?? 0), "positive");
    ScoreGauge.animate("gauge-competition", "gauge-competition-val", +(r.market_competition  ?? 0), "negative");
    ScoreGauge.animate("gauge-execution",   "gauge-execution-val",   +(r.execution_difficulty ?? 0), "negative");
    ScoreGauge.animate("gauge-risk",        "gauge-risk-val",        +(r.risk                ?? 0), "negative");
    ScoreGauge.animate("gauge-viability",   "gauge-viability-val",   +(r.viability           ?? 0), "positive");

    // Final verdict banner (shown at the top of results)
    this._renderVerdict(r.final_verdict);

    // founder_inputs (echoed), unit_economics verdict, ten_x_assessment are all top-level
    this._renderFounder(r.founder_inputs, r.unit_economics, r.ten_x_assessment);

    // Psychometric profile section — hidden from UI (still used by Claude for verdict)
    // this._renderPsychometric(r.psychometric_analysis);

    this._renderMarket(r.market_metrics);
    this._renderSWOT(r.swot);
    // competitor_profiles is the object array; competitors is just a flat name list
    this._renderCompetitors(r.competitor_profiles || []);

    // Summary with typewriter
    Typewriter.write(document.getElementById("summary-text"), r.summary || "No summary available.", 14);

    // search_angles is the correct field name (not search_queries)
    this._renderAngles(r.search_angles || []);
  },

  // fi       = r.founder_inputs  (echoed FounderInputs object, schema field names)
  // ue       = r.unit_economics  (UnitEconomicsAssessment or null)
  // ten_x    = r.ten_x_assessment (string, top-level)
  _renderFounder(fi, ue, ten_x) {
    const section = document.getElementById("founder-section");
    const localFi = state.founderInputs;
    const hasData = Object.keys(localFi).length > 0 || fi;

    if (!hasData) {
      if (section) section.classList.add("hidden");
      return;
    }

    const card = document.getElementById("founder-card");
    if (!card) return;

    // Prefer echoed server data; fall back to local state
    // Schema field names: problem_validation, tam, solution_description, unfair_advantage
    const problem    = fi?.problem_validation    || localFi.problem_validation    || "";
    const tam        = fi?.tam                   ?? localFi.tam                   ?? null;
    const solution   = fi?.solution_description  || localFi.solution_description  || "";
    const advantage  = fi?.unfair_advantage      || localFi.unfair_advantage      || "";

    let html = "";

    const gridItems = [
      problem   && `<div class="founder-item"><label>Problem Statement</label><p>${escHtml(problem)}</p></div>`,
      tam       && `<div class="founder-item"><label>TAM Estimate</label><p>$${formatNumber(tam)}</p></div>`,
      solution  && `<div class="founder-item"><label>Solution</label><p>${escHtml(solution)}</p></div>`,
      advantage && `<div class="founder-item"><label>Unfair Advantage</label><p>${escHtml(advantage)}</p></div>`,
    ].filter(Boolean);

    if (gridItems.length > 0) {
      html += `<div class="founder-row">${gridItems.join("")}</div>`;
    }

    // Unit economics — prefer backend verdict, fall back to local computation
    if (ue) {
      const clsMap = { pursue: "pursue", do_not_pursue: "avoid", test: "test" };
      const labelMap = { pursue: "✓ PURSUE", do_not_pursue: "✗ DO NOT PURSUE", test: "~ WORTH TESTING" };
      const cls   = clsMap[ue.status]  || "test";
      const label = labelMap[ue.status] || "~ WORTH TESTING";
      html += `<span class="unit-badge ${cls}">${label}</span>`;
      html += `<p class="unit-reason">${escHtml(ue.reason)}</p>`;
    } else {
      const ltv = fi?.ltv ?? localFi.ltv;
      const cac = fi?.cac ?? localFi.cac;
      if (ltv && cac) {
        const ratio = ltv / cac;
        let cls, label, reason;
        if (ratio >= 3)        { cls = "pursue"; label = "✓ PURSUE";           reason = `LTV:CAC ratio of ${ratio.toFixed(1)}:1 exceeds the 3:1 benchmark — strong unit economics.`; }
        else if (ratio >= 1.5) { cls = "test";   label = "~ WORTH TESTING";    reason = `LTV:CAC ratio of ${ratio.toFixed(1)}:1 is marginal. Validate assumptions before scaling.`; }
        else                   { cls = "avoid";  label = "✗ DO NOT PURSUE";    reason = `LTV:CAC ratio of ${ratio.toFixed(1)}:1 is below 1.5:1 — unit economics are unsustainable.`; }
        html += `<span class="unit-badge ${cls}">${label}</span>`;
        html += `<p class="unit-reason">${reason}</p>`;
      }
    }

    // 10x assessment — top-level field on the response
    if (ten_x) {
      html += `<div class="comp-detail" style="margin-top:20px">
        <div class="comp-detail-label">10x Assessment (AI)</div>
        <div class="comp-detail-text">${escHtml(ten_x)}</div>
      </div>`;
    }

    card.innerHTML = html;
  },

  _renderMarket(mm) {
    const container = document.getElementById("market-pills");
    if (!container) return;
    if (!mm) { container.innerHTML = "<p style='color:var(--text-secondary);font-size:14px'>Market data unavailable.</p>"; return; }

    // Field names must match the MarketMetrics schema exactly
    const fields = [
      { label: "Market Maturity",        key: "market_maturity" },
      { label: "Entry Barrier",          key: "barrier_to_entry" },
      { label: "Monetisation",           key: "monetisation_difficulty" },
      { label: "Investor Interest",      key: "investor_interest" },
      { label: "Market Size",            key: "estimated_market_size" },
    ];

    container.innerHTML = fields.map(f => {
      const val = mm[f.key] ?? "—";
      return `<div class="market-pill">
        <div class="market-pill-label">${f.label}</div>
        <div class="market-pill-value">${escHtml(String(val))}</div>
      </div>`;
    }).join("");
  },

  _renderSWOT(swot) {
    if (!swot) return;
    const map = {
      strengths:     "swot-strengths",
      weaknesses:    "swot-weaknesses",
      opportunities: "swot-opportunities",
      threats:       "swot-threats",
    };
    Object.entries(map).forEach(([key, elId]) => {
      const el = document.getElementById(elId);
      if (!el) return;
      const items = Array.isArray(swot[key]) ? swot[key] : [];
      el.innerHTML = items.map((item, i) =>
        `<li style="animation-delay:${i * 80}ms">${escHtml(item)}</li>`
      ).join("");
    });
  },

  _renderCompetitors(competitors) {
    const active   = competitors.filter(c => c.status !== "shutdown");
    const shutdown = competitors.filter(c => c.status === "shutdown");

    const activeEl   = document.getElementById("competitors-active");
    const shutdownEl = document.getElementById("competitors-shutdown");

    if (activeEl)   activeEl.innerHTML   = active.length   ? active.map(c => this._compCard(c)).join("")   : "<p style='color:var(--text-secondary);font-size:14px'>No active competitors found.</p>";
    if (shutdownEl) shutdownEl.innerHTML = shutdown.length ? shutdown.map(c => this._compCard(c)).join("") : "<p style='color:var(--text-secondary);font-size:14px'>No shutdown competitors found.</p>";

    // Tab switching
    document.querySelectorAll(".tab-btn").forEach(btn => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".tab-btn").forEach(b => b.classList.remove("active"));
        btn.classList.add("active");
        const tab = btn.dataset.tab;
        if (activeEl)   activeEl.classList.toggle("hidden",   tab !== "active");
        if (shutdownEl) shutdownEl.classList.toggle("hidden", tab !== "shutdown");
      });
    });

    // Expand/collapse competitor bodies
    document.querySelectorAll(".competitor-header").forEach(h => {
      h.addEventListener("click", () => {
        const body  = h.nextElementSibling;
        const arrow = h.querySelector(".competitor-toggle");
        if (body)  body.classList.toggle("open");
        if (arrow) arrow.classList.toggle("open");
      });
    });
  },

  _compCard(c) {
    let statusTag;
    if (c.status === "shutdown")      statusTag = '<span class="competitor-tag tag-shutdown">Shutdown</span>';
    else if (c.status === "acquired") statusTag = '<span class="competitor-tag tag-acquired">Acquired</span>';
    else                              statusTag = '<span class="competitor-tag tag-active">Active</span>';

    // current_gaps and shutdown_reasons are List[str] in the schema — join them for display
    const gapsText     = Array.isArray(c.current_gaps)     && c.current_gaps.length     ? c.current_gaps.join(" • ")     : "";
    const shutdownText = Array.isArray(c.shutdown_reasons) && c.shutdown_reasons.length ? c.shutdown_reasons.join(" • ") : "";

    const details = [
      c.how_they_grew   && `<div class="comp-detail"><div class="comp-detail-label">How They Grew</div><div class="comp-detail-text">${escHtml(c.how_they_grew)}</div></div>`,
      c.business_model  && `<div class="comp-detail"><div class="comp-detail-label">Business Model</div><div class="comp-detail-text">${escHtml(c.business_model)}</div></div>`,
      gapsText          && `<div class="comp-detail"><div class="comp-detail-label">Current Gaps</div><div class="comp-detail-text">${escHtml(gapsText)}</div></div>`,
      shutdownText      && `<div class="comp-detail"><div class="comp-detail-label">Shutdown Reasons</div><div class="comp-detail-text">${escHtml(shutdownText)}</div></div>`,
      c.key_lesson      && `<div class="comp-detail"><div class="comp-detail-label">Key Lesson</div><div class="comp-detail-text">${escHtml(c.key_lesson)}</div></div>`,
    ].filter(Boolean).join("");

    return `<div class="competitor-card">
      <div class="competitor-header">
        <div>
          <div class="competitor-name">${escHtml(c.name || "Unknown")}</div>
          <div class="competitor-meta">${statusTag}</div>
        </div>
        <span class="competitor-toggle">▼</span>
      </div>
      <div class="competitor-body">
        ${details || '<div class="comp-detail-text" style="color:var(--text-secondary)">No additional details available.</div>'}
      </div>
    </div>`;
  },

  _renderVerdict(fv) {
    const banner = document.getElementById("verdict-banner");
    if (!banner) return;
    if (!fv) { banner.innerHTML = ""; return; }

    const clsMap = {
      pursue:         "verdict-pursue",
      test:           "verdict-test",
      do_not_pursue:  "verdict-avoid",
    };
    const labelMap = {
      pursue:        "✓ PURSUE",
      test:          "~ WORTH TESTING",
      do_not_pursue: "✗ DO NOT PURSUE",
    };
    const cls   = clsMap[fv.verdict]  || "verdict-test";
    const label = labelMap[fv.verdict] || "~ WORTH TESTING";
    const confBadge = `<span class="verdict-confidence">${escHtml(fv.confidence)} confidence</span>`;

    const factorsHtml = Array.isArray(fv.key_factors) && fv.key_factors.length
      ? `<ul class="verdict-factors">${fv.key_factors.map(f => `<li>${escHtml(f)}</li>`).join("")}</ul>`
      : "";

    banner.innerHTML = `
      <div class="verdict-banner ${cls}">
        <div class="verdict-top">
          <span class="verdict-label">${label}</span>
          ${confBadge}
        </div>
        <p class="verdict-reasoning">${escHtml(fv.reasoning || "")}</p>
        ${factorsHtml}
      </div>`;
  },

  _renderPsychometric(pa) {
    const section = document.getElementById("psychometric-section");
    const card    = document.getElementById("psychometric-card");
    if (!section || !card) return;

    if (!pa) {
      section.classList.add("hidden");
      return;
    }

    section.classList.remove("hidden");

    const archetypeIcon = {
      visionary:  "🔭",
      executor:   "⚙️",
      analyst:    "📐",
      connector:  "🤝",
    }[pa.personality_archetype] || "🧠";

    const riskColor = { low: "success", medium: "warning", high: "danger" }[pa.risk_tolerance] || "warning";

    const strengthsHtml = Array.isArray(pa.key_strengths) && pa.key_strengths.length
      ? `<ul class="psych-list psych-strengths">${pa.key_strengths.map(s => `<li>${escHtml(s)}</li>`).join("")}</ul>`
      : "";

    const risksHtml = Array.isArray(pa.key_risks) && pa.key_risks.length
      ? `<ul class="psych-list psych-risks">${pa.key_risks.map(r => `<li>${escHtml(r)}</li>`).join("")}</ul>`
      : "";

    card.innerHTML = `
      <div class="psych-header">
        <div class="psych-archetype">
          <span class="psych-archetype-icon">${archetypeIcon}</span>
          <span class="psych-archetype-label">${escHtml(pa.personality_archetype)}</span>
        </div>
        <div class="psych-meta">
          <span class="psych-badge psych-risk-${riskColor}">Risk tolerance: ${escHtml(pa.risk_tolerance)}</span>
          <span class="psych-fit-score">Fit score: <strong>${Math.round(pa.founder_fit_score)}/100</strong></span>
        </div>
      </div>
      <div class="psych-narratives">
        ${pa.execution_capability ? `<div class="psych-narrative"><label>Execution Capability</label><p>${escHtml(pa.execution_capability)}</p></div>` : ""}
        ${pa.market_intuition     ? `<div class="psych-narrative"><label>Market Intuition</label><p>${escHtml(pa.market_intuition)}</p></div>` : ""}
        ${pa.founder_market_fit   ? `<div class="psych-narrative"><label>Founder-Market Fit</label><p>${escHtml(pa.founder_market_fit)}</p></div>` : ""}
      </div>
      ${strengthsHtml || risksHtml ? `
      <div class="psych-lists">
        ${strengthsHtml ? `<div class="psych-list-col"><div class="psych-list-title">Key Strengths</div>${strengthsHtml}</div>` : ""}
        ${risksHtml     ? `<div class="psych-list-col"><div class="psych-list-title">Key Risks</div>${risksHtml}</div>` : ""}
      </div>` : ""}
      ${pa.raw_analysis ? `<div class="psych-raw"><div class="psych-list-title">Full Analysis</div><p>${escHtml(pa.raw_analysis)}</p></div>` : ""}
    `;
  },

  _renderAngles(queries) {
    const list = document.getElementById("angles-list");
    if (!list) return;
    list.innerHTML = queries.map(q => `<li>${escHtml(q)}</li>`).join("");
  },
};

// ─── Utilities ───────────────────────────────────────────────────
function formatNumber(n) {
  if (n >= 1e12) return `${(n / 1e12).toFixed(2)}T`;
  if (n >= 1e9)  return `${(n / 1e9).toFixed(2)}B`;
  if (n >= 1e6)  return `${(n / 1e6).toFixed(2)}M`;
  if (n >= 1e3)  return `${(n / 1e3).toFixed(0)}K`;
  return String(Math.round(n));
}

function escHtml(str) {
  const d = document.createElement("div");
  d.textContent = String(str);
  return d.innerHTML;
}

// ─── App Reset ───────────────────────────────────────────────────
function resetApp() {
  state.idea = "";
  state.founderInputs = {};
  state.result = null;
  state.currentStep = 1;

  // Clear inputs
  ["idea-input", "q1-input", "q3-input", "q4-input"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.value = "";
  });
  ["q2-customers", "q2-wtp", "q5-ltv", "q5-cac"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.value = "";
  });

  const charCount = document.getElementById("char-count");
  if (charCount) charCount.textContent = "0";

  // Clear live feedback
  ["tam-feedback", "ratio-feedback"].forEach(id => {
    const el = document.getElementById(id);
    if (el) el.className = "live-feedback";
  });

  // Hide error panel
  const errEl = document.getElementById("loading-error");
  if (errEl) errEl.classList.add("hidden");

  // Reset stage cards
  document.querySelectorAll(".stage-card").forEach(c => {
    c.classList.remove("active", "done");
    const s = c.querySelector(".stage-status");
    if (s) { s.className = "stage-status pending"; s.textContent = "⏳"; }
  });

  // Collapse accordion
  const accContent = document.getElementById("accordion-content");
  if (accContent) accContent.classList.add("hidden");
  const accArrow = document.querySelector(".accordion-arrow");
  if (accArrow) accArrow.classList.remove("open");

  // Reset competitor tabs
  document.querySelectorAll(".tab-btn").forEach((b, i) => {
    b.classList.toggle("active", i === 0);
  });
  const activeList = document.getElementById("competitors-active");
  const shutdownList = document.getElementById("competitors-shutdown");
  if (activeList) activeList.classList.remove("hidden");
  if (shutdownList) shutdownList.classList.add("hidden");

  // Clear verdict banner and psychometric section
  const verdictBanner = document.getElementById("verdict-banner");
  if (verdictBanner) verdictBanner.innerHTML = "";

  const psychSection = document.getElementById("psychometric-section");
  if (psychSection) psychSection.classList.add("hidden");

  const psychCard = document.getElementById("psychometric-card");
  if (psychCard) psychCard.innerHTML = "";

  // Restore textarea border
  const ideaInput = document.getElementById("idea-input");
  if (ideaInput) ideaInput.style.borderColor = "";

  ScreenManager.show("idea");
}

// ─── Boot / Event Wiring ─────────────────────────────────────────
function init() {

  /* ── Screen 1 ── */
  const ideaInput = document.getElementById("idea-input");
  const charCount = document.getElementById("char-count");

  if (ideaInput) {
    ideaInput.addEventListener("input", () => {
      if (charCount) charCount.textContent = ideaInput.value.length;
    });
  }

  document.getElementById("start-btn")?.addEventListener("click", () => {
    const idea = (ideaInput?.value ?? "").trim();
    if (!idea || idea.length < 10) {
      if (ideaInput) { ideaInput.style.borderColor = "var(--danger)"; ideaInput.focus(); }
      return;
    }
    if (ideaInput) ideaInput.style.borderColor = "";
    state.idea = idea;
    state.currentStep = 1;
    state.founderInputs = {};
    QuestionFlow.render(1);
    ScreenManager.show("questionnaire");
  });

  /* ── Screen 2 ── */
  document.getElementById("continue-btn")?.addEventListener("click", () => QuestionFlow.next(true));
  document.getElementById("skip-btn")?.addEventListener("click", () => QuestionFlow.skip());

  document.getElementById("q2-customers")?.addEventListener("input", () => QuestionFlow.computeTAM());
  document.getElementById("q2-wtp")?.addEventListener("input",       () => QuestionFlow.computeTAM());
  document.getElementById("q5-ltv")?.addEventListener("input",       () => QuestionFlow.computeRatio());
  document.getElementById("q5-cac")?.addEventListener("input",       () => QuestionFlow.computeRatio());

  /* ── Screen 3 error ── */
  document.getElementById("retry-btn")?.addEventListener("click", () => {
    const errEl = document.getElementById("loading-error");
    if (errEl) errEl.classList.add("hidden");
    QuestionFlow._finish();
  });
  document.getElementById("back-btn")?.addEventListener("click", resetApp);

  /* ── Screen 4 ── */
  document.getElementById("start-over-btn")?.addEventListener("click",   resetApp);
  document.getElementById("start-over-btn-2")?.addEventListener("click", resetApp);

  document.getElementById("accordion-btn")?.addEventListener("click", () => {
    const content = document.getElementById("accordion-content");
    const arrow   = document.querySelector(".accordion-arrow");
    content?.classList.toggle("hidden");
    arrow?.classList.toggle("open");
  });

  /* ── First screen ── */
  ScreenManager.show("idea");
}

document.addEventListener("DOMContentLoaded", init);
