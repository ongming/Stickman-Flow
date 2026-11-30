/* app.js — Stickman Flow (8-Node Layered Workflow Industrial Dark UI) */

const state = {
  config: null,
  projects: [],
  project: null,
  uiLang: localStorage.getItem("stickman_ui_lang") || "vi",
  panX: 36,
  panY: 36,
  zoom: 0.72,
  toolMode: "select",
  spaceHeld: false,
  wireMode: "all", // all | selected
  runningNodes: new Set(),
  isRunning: false,
  runDepth: 0,
  abortController: null,
  stopRequested: false,
  activePollCancel: null,
  selectedNodeId: null,
  hoveredNodeId: null,
  selectedEdgeId: null,
  inspectedShotIdx: null,
  // UI-only transient toggles
  actorAnim: "shock_jump",
  actorPlaying: true,
  charAssetCat: "all",
  charRenderMode: "rig",
  charOnlineAssets: [],
  charOnlineQuery: "",
  rackLayout: "grid", // grid | strip
  rackLiveAll: false,
  hoveredShotIdx: null,
  bgDefaultMode: "vector_2d",
  playingVoSid: null,
  saveTimer: null,
  renderPollTimer: null,
  bgPollTimer: null,
  draft: {
    topic: "What if you didn't eat for 7 days?",
    num_scenes: 6,
    language: "English",
    bg_mode: "vector_2d",
    voice: "en-US-GuyNeural",
    speed: 1.05,
  },
};

const $ = (id) => document.getElementById(id);

const UI_I18N = {
  vi: {
    new_flow: "Tạo Flow",
    auto_align: "Căn Lề",
    run_all: "Chạy Hết",
    stop: "Dừng",
    add_node: "Thêm Node",
    add_shot: "Thêm Shot",
    fit_view: "Thu Gọn",
    wires_all: "Dây: Tất cả",
    wires_sel: "Dây: Đã chọn",
    empty_title: "Khởi tạo Stickman Video Flow",
    empty_desc: "Pipeline 3 tầng đồng nhất: Tách lớp Nhân vật 60fps / Bối cảnh 2D sạch / Rack Composite Shot / Giọng đọc, Phụ đề & Theme SFX.",
    tpl_title: "Mẫu 8-Node Chuẩn",
    blank_title: "Canvas Trống",
    api_modal_title: "CẤU HÌNH // KHÓA AI ENGINE",
    api_modal_lbl: "GEMINI HOẶC GROQ API KEY (Tùy chọn — bỏ trống vẫn chạy Free)",
    api_modal_hint: "Hệ thống tự động xoay vòng model Gemini Free (fast-fail khi key lỗi) + dự phòng Pollinations AI không cần key.",
    api_clear: "Dùng Zero-Key Free",
    api_save: "Lưu Cấu Hình",
    gen_script: "Tạo Góc Quay (01B)",
    gen_vector: "Tạo Vector 2D",
    gen_ai_bgs: "Tạo Nền AI",
    shuffle_variants: "Đổi Biến Thể",
    match_assets: "Gắn Asset Động",
    sync_shots: "Đồng Bộ Shot",
    read_voice: "Đọc Giọng TTS",
    gen_all_voices: "Tạo Toàn Bộ Giọng",
    render_video: "Xuất Video MP4",
  },
  en: {
    new_flow: "New Flow",
    auto_align: "Auto-Align",
    run_all: "Run All",
    stop: "Stop",
    add_node: "Add Node",
    add_shot: "Add Shot",
    fit_view: "Fit View",
    wires_all: "Wires: All",
    wires_sel: "Wires: Selected",
    empty_title: "Initialize Stickman Video Flow",
    empty_desc: "Unified 3-stage pipeline: 60fps Character Rig / Clean 2D Worlds / Composite Shot Rack / Voiceover, Subtitles & Theme SFX.",
    tpl_title: "8-Node Template",
    blank_title: "Blank Canvas",
    api_modal_title: "CONFIG // AI ENGINE KEYS",
    api_modal_lbl: "GEMINI OR GROQ API KEY (Optional — leave blank for Free)",
    api_modal_hint: "Automatically rotates free Gemini models (fast-fail on bad keys) with zero-key Pollinations AI fallback.",
    api_clear: "Use Zero-Key Free",
    api_save: "Save Config",
    gen_script: "Generate Camera Plan",
    gen_vector: "Gen Vector 2D",
    gen_ai_bgs: "Gen AI BGs",
    shuffle_variants: "Shuffle Variants",
    match_assets: "Match Assets",
    sync_shots: "Sync to Shots",
    read_voice: "Read via Voice",
    gen_all_voices: "Generate All Voices",
    render_video: "Render Final Video",
  },
};

function tUi(key) {
  const dict = UI_I18N[state.uiLang] || UI_I18N.vi;
  return dict[key] || UI_I18N.en[key] || key;
}

function setBtnLabelKeepSvgs(btn, label) {
  if (!btn) return;
  const svgs = Array.from(btn.querySelectorAll(":scope > svg"));
  if (!svgs.length) { btn.textContent = label; return; }
  const first = svgs[0].outerHTML;
  const last = svgs.length > 1 ? svgs[svgs.length - 1].outerHTML : "";
  btn.innerHTML = `${first} ${esc(label)} ${last}`;
}

function applyUiLanguage(lang) {
  state.uiLang = lang === "en" ? "en" : "vi";
  localStorage.setItem("stickman_ui_lang", state.uiLang);
  document.documentElement.lang = state.uiLang;

  document.querySelectorAll("#uiLangSwitch .lang-btn").forEach((b) => {
    b.classList.toggle("active", b.dataset.lang === state.uiLang);
  });

  setBtnLabelKeepSvgs($("btnNewFlow"), tUi("new_flow"));
  setBtnLabelKeepSvgs($("btnAutoAlign"), tUi("auto_align"));
  setBtnLabelKeepSvgs($("btnRunAll"), tUi("run_all"));
  setBtnLabelKeepSvgs($("btnStopRun"), tUi("stop"));
  setBtnLabelKeepSvgs($("btnBannerStop"), tUi("stop"));
  setBtnLabelKeepSvgs($("btnNodePalette"), tUi("add_node"));
  setBtnLabelKeepSvgs($("btnAddShotNode"), tUi("add_shot"));
  setBtnLabelKeepSvgs($("btnFitView"), tUi("fit_view"));
  if ($("wireModeLabel")) {
    $("wireModeLabel").textContent = state.wireMode === "all" ? tUi("wires_all") : tUi("wires_sel");
  }

  const emptyH2 = document.querySelector("#emptyState h2");
  const emptyP = document.querySelector("#emptyState p");
  if (emptyH2) emptyH2.textContent = tUi("empty_title");
  if (emptyP) emptyP.textContent = tUi("empty_desc");
  setBtnLabelKeepSvgs($("btnEmptyCreate"), tUi("tpl_title"));
  setBtnLabelKeepSvgs($("btnEmptyBlank"), tUi("blank_title"));

  const apiTitle = document.querySelector("#apiModal .drawer-header .mono-tag");
  const apiLbl = document.querySelector("#apiModal .field-lbl");
  const apiHint = document.querySelector("#apiModal .hint");
  if (apiTitle) apiTitle.textContent = tUi("api_modal_title");
  if (apiLbl) apiLbl.textContent = tUi("api_modal_lbl");
  if (apiHint) apiHint.textContent = tUi("api_modal_hint");
  if ($("btnClearApiKey")) $("btnClearApiKey").textContent = tUi("api_clear");
  if ($("btnSaveApiKey")) $("btnSaveApiKey").textContent = tUi("api_save");
}

// ── LUCIDE INLINE SVGS (13-14px, stroke 1.8px, ZERO EMOJIS) ────────────────
const ICONS = {
  play: `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><polygon points="6 4 20 12 6 20 6 4"/></svg>`,
  pause: `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="6" y="4" width="4" height="16"/><rect x="14" y="4" width="4" height="16"/></svg>`,
  stop: `<svg width="12" height="12" viewBox="0 0 24 24" fill="currentColor"><rect x="5" y="5" width="14" height="14"/></svg>`,
  refresh: `<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M21 12a9 9 0 1 1-2.64-6.36"/><polyline points="21 3 21 9 15 9"/></svg>`,
  upload: `<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="17 8 12 3 7 8"/><line x1="12" y1="3" x2="12" y2="15"/></svg>`,
  edit: `<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 20h9M16.5 3.5a2.1 2.1 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>`,
  plus: `<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 5v14M5 12h14"/></svg>`,
  x: `<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M18 6L6 18M6 6l12 12"/></svg>`,
  grid: `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="3" y="3" width="7" height="7"/><rect x="14" y="3" width="7" height="7"/><rect x="3" y="14" width="7" height="7"/><rect x="14" y="14" width="7" height="7"/></svg>`,
  strip: `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="2" y="5" width="5" height="14"/><rect x="9.5" y="5" width="5" height="14"/><rect x="17" y="5" width="5" height="14"/></svg>`,
  sfx: `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M11 5L6 9H2v6h4l5 4V5z"/><path d="M15.54 8.46a5 5 0 0 1 0 7.07"/><path d="M19.07 4.93a10 10 0 0 1 0 14.14"/></svg>`,
  sparkles: `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M12 3l1.9 5.1L19 10l-5.1 1.9L12 17l-1.9-5.1L5 10l5.1-1.9L12 3z"/></svg>`,
  download: `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4"/><polyline points="7 10 12 15 17 10"/><line x1="12" y1="15" x2="12" y2="3"/></svg>`,
  film: `<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="2" y="4" width="20" height="16" rx="2"/><path d="M7 4v16M17 4v16M2 9h5M2 15h5M17 9h5M17 15h5"/></svg>`,
  copy: `<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8"><rect x="9" y="9" width="13" height="13" rx="2"/><path d="M5 15H4a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2h9a2 2 0 0 1 2 2v1"/></svg>`,
};

const HOODIE_SWATCHES = [
  { hex: "#e8263e", name: "Crimson" },
  { hex: "#2563eb", name: "Cobalt" },
  { hex: "#eab308", name: "Gold" },
  { hex: "#18181b", name: "Stealth" },
  { hex: "#f97316", name: "Amber" },
];

const SUB_COLOR_SWATCHES = [
  { id: "white", hex: "#ffffff", label: "White" },
  { id: "yellow", hex: "#ffea00", label: "Yellow" },
  { id: "cyan", hex: "#00ffff", label: "Cyan" },
  { id: "green", hex: "#55ff55", label: "Green" },
  { id: "orange", hex: "#ff8800", label: "Orange" },
];

const SUB_POS_OPTIONS = [
  { label: "Top", margin_v: 1420 },
  { label: "Mid", margin_v: 920 },
  { label: "Bot", margin_v: 430 },
];

function stripEmoji(str) {
  return String(str || "")
    .replace(/[\u{1F300}-\u{1FAFF}\u{2600}-\u{27BF}\u{FE0F}]/gu, "")
    .replace(/\s{2,}/g, " ")
    .trim();
}

function esc(s) {
  return String(s ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function toast(msg, isErr = false) {
  const el = document.createElement("div");
  el.className = "toast" + (isErr ? " err" : "");
  el.textContent = msg;
  $("toastStack").appendChild(el);
  setTimeout(() => el.remove(), 3400);
}

function isAbortError(err) {
  return Boolean(err && (err.name === "AbortError" || state.stopRequested));
}

async function api(url, opts = {}) {
  const { noAbort, ...fetchOpts } = opts;
  if (!noAbort && fetchOpts.signal === undefined && state.abortController) {
    fetchOpts.signal = state.abortController.signal;
  }
  const res = await fetch(url, fetchOpts);
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(data.error || `HTTP ${res.status}`);
  return data;
}

function updateRunUI() {
  const stopBtn = $("btnStopRun");
  const runAllBtn = $("btnRunAll");
  if (stopBtn) stopBtn.classList.toggle("hidden", !state.isRunning);
  if (runAllBtn) runAllBtn.disabled = state.isRunning;
}

function setRunningBanner(active, text = "") {
  const b = $("runBanner");
  if (!active) {
    b.classList.add("hidden");
    return;
  }
  b.classList.remove("hidden");
  $("runBannerText").textContent = text;
}

function beginRun(bannerText) {
  if (state.runDepth === 0) {
    state.stopRequested = false;
    state.abortController = new AbortController();
    state.isRunning = true;
    updateRunUI();
  }
  state.runDepth += 1;
  setRunningBanner(true, bannerText);
}

function endRun() {
  state.runDepth = Math.max(0, state.runDepth - 1);
  if (state.runDepth === 0) {
    state.isRunning = false;
    state.abortController = null;
    state.runningNodes.clear();
    setRunningBanner(false);
    updateRunUI();
    drawWires();
  }
}

async function stopAllRuns() {
  state.stopRequested = true;
  if (state.abortController) {
    try { state.abortController.abort(); } catch (_) {}
  }
  if (state.bgPollTimer) {
    clearInterval(state.bgPollTimer);
    state.bgPollTimer = null;
  }
  if (state.renderPollTimer) {
    clearInterval(state.renderPollTimer);
    state.renderPollTimer = null;
  }
  if (typeof state.activePollCancel === "function") {
    const cancelFn = state.activePollCancel;
    state.activePollCancel = null;
    cancelFn();
  }
  const pid = state.project?.id;
  state.runningNodes.clear();
  state.isRunning = false;
  state.runDepth = 0;
  state.abortController = null;
  setRunningBanner(false);
  updateRunUI();
  drawWires();
  if (pid) {
    try {
      await api(`/api/projects/${pid}/stop`, { method: "POST", noAbort: true });
    } catch (_) {}
  }
  toast("Stopped all running tasks");
}

// ══════════════════════════════════════════════════════════════════════════════
// 1. 2-LANE SWIMLANE COORDINATES (1960x1160) & BACKWARDS-COMPATIBLE SCHEMA
// ══════════════════════════════════════════════════════════════════════════════

const NODE_CATALOG = [
  { id: "node_script",      title: "01 // TOPIC GENERATOR",         sub: "Topic, language & AI prompt" },
  { id: "node_cam_plan",    title: "01B // KỊCH BẢN GÓC QUAY",      sub: "Mô tả chuyển động cảnh quay S01→Cuối" },
  { id: "node_story",       title: "02 // FULL SCRIPT",             sub: "Read & edit complete script" },
  { id: "node_char_prompt", title: "03A // CHARACTER PROMPT",       sub: "Prompt nhân vật, quái thú & asset" },
  { id: "node_char",        title: "03 // CHARACTER ACTOR",         sub: "60fps rig, 5 góc quay & sinh vật" },
  { id: "node_bg",          title: "04 // BACKGROUND GENERATOR",    sub: "Vector 2D or clean AI flat BGs" },
  { id: "node_shots",       title: "05 // VIDEO COMPOSITE SHOTS",   sub: "Shot cards rack & visual composite" },
  { id: "node_voice",       title: "06 // VOICEOVER TTS",           sub: "Edge TTS voice & word timings" },
  { id: "node_sub",         title: "07 // SUBTITLE STYLER",         sub: "Kinetic beat-synced captions" },
  { id: "node_sfx",         title: "08 // THEME SFX & BGM",         sub: "Scene sound cues & music bed" },
  { id: "node_output",      title: "09 // FINAL VIDEO OUTPUT",      sub: "1080x1920 MP4 final merge" },
];
const ALL_NODE_IDS = NODE_CATALOG.map((n) => n.id);

const FIXED_LAYOUT = {
  node_char_prompt: { x: 30,   y: 30 },
  node_char:        { x: 345,  y: 30 },
  node_script:      { x: 30,   y: 470 },
  node_cam_plan:    { x: 345,  y: 470 },
  node_bg:          { x: 710,  y: 30 },
  node_story:       { x: 710,  y: 470 },
  node_sfx:         { x: 710,  y: 860 },
  node_shots:       { x: 1105, y: 30 },
  node_voice:       { x: 1105, y: 740 },
  node_sub:         { x: 1500, y: 740 },
  node_output:      { x: 1905, y: 260 },
};

function getDefaultPositions() {
  return JSON.parse(JSON.stringify(FIXED_LAYOUT));
}

function getNodePos(nodeId) {
  const saved = state.project?.node_positions?.[nodeId];
  if (saved && typeof saved.x === "number" && typeof saved.y === "number") {
    return saved;
  }
  return FIXED_LAYOUT[nodeId] || { x: 400, y: 200 };
}

function setNodePos(nodeId, x, y) {
  if (!state.project) return;
  if (!state.project.node_positions) state.project.node_positions = {};
  state.project.node_positions[nodeId] = { x: Math.round(x), y: Math.round(y) };
}

function normalizeProject(proj) {
  if (!proj) return null;

  const oldIds = ["node_script", "node_char", "node_bg", "node_shots", "node_voice", "node_sub", "node_sfx", "node_output"];
  const hadAllOld8 = Array.isArray(proj.active_nodes) && oldIds.every((id) => proj.active_nodes.includes(id));
  const lacksStoryPos = !proj.node_positions || !proj.node_positions.node_story;

  const np = proj.node_positions || {};
  const lacksCamPlanPos = !np.node_cam_plan;
  const lacksCharPromptPos = !np.node_char_prompt;
  if (!np.node_shots || !np.node_bg || (hadAllOld8 && lacksStoryPos) || lacksCamPlanPos || lacksCharPromptPos) {
    proj.node_positions = getDefaultPositions();
  }

  proj.custom_nodes = Array.isArray(proj.custom_nodes) ? proj.custom_nodes : [];
  const customNodeIds = new Set(proj.custom_nodes.map((c) => c && c.id).filter(Boolean));

  // Active nodes: ensure full 11-node studio graph + preserve custom spawned workflow nodes
  if (Array.isArray(proj.active_nodes) && proj.active_nodes.length >= 4) {
    proj.active_nodes = proj.active_nodes.filter((id) => ALL_NODE_IDS.includes(id) || customNodeIds.has(id));
    if (!proj.active_nodes.includes("node_story")) {
      proj.active_nodes.splice(1, 0, "node_story");
    }
    if (!proj.active_nodes.includes("node_cam_plan")) {
      const idxSc = proj.active_nodes.indexOf("node_script");
      proj.active_nodes.splice(idxSc >= 0 ? idxSc + 1 : 1, 0, "node_cam_plan");
    }
    if (!proj.active_nodes.includes("node_char_prompt")) {
      const idxCh = proj.active_nodes.indexOf("node_char");
      proj.active_nodes.splice(idxCh >= 0 ? idxCh : 0, 0, "node_char_prompt");
    }
  } else {
    proj.active_nodes = [...ALL_NODE_IDS];
    proj.node_positions = getDefaultPositions();
  }

  // Edges: restore full pre-wired DEFAULT_EDGES unless user explicitly clicked Clear All Wires
  if (Array.isArray(proj.edges) && (proj._wires_cleared || proj.edges.length >= 6)) {
    let normalizedEdges = proj.edges
      .map((e, i) => {
        const rawFn = e.fromNode || e.from;
        const rawTn = e.toNode || e.to;
        if (!rawFn || !rawTn || rawFn === rawTn) return null;
        const oriented = orientEdgeByPipeline(
          rawFn, e.fromPort, rawTn, e.toPort, e.color,
          e.fromAnchor || null, e.toAnchor || null, proj
        );
        return {
          id: e.id || `edge_${i}_${Date.now()}`,
          fromNode: oriented.fromNode,
          fromPort: oriented.fromPort,
          toNode: oriented.toNode,
          toPort: oriented.toPort,
          color: oriented.color || e.color || "#71717a",
          ...(!oriented.wasReversed && oriented.fromAnchor ? { fromAnchor: oriented.fromAnchor } : {}),
          ...(!oriented.wasReversed && oriented.toAnchor ? { toAnchor: oriented.toAnchor } : {}),
          ...(e.dashed || oriented.dashed || oriented.fromPort === "vo_sub_out" ? { dashed: true } : {}),
        };
      })
      .filter((e) => e && e.fromNode && e.fromPort && e.toNode && e.toPort);

    // Deduplicate edges pointing to the same (fromNode, fromPort, toNode, toPort)
    const seenEdgeKeys = new Set();
    normalizedEdges = normalizedEdges.filter((e) => {
      const k = `${e.fromNode}|${e.fromPort}|${e.toNode}|${e.toPort}`;
      if (seenEdgeKeys.has(k)) return false;
      seenEdgeKeys.add(k);
      return true;
    });

    normalizedEdges = normalizedEdges.filter((e) => !(e.fromNode === "node_script" && e.toNode === "node_story"));
    if (!normalizedEdges.some((e) => e.fromNode === "node_script" && e.toNode === "node_cam_plan") && !proj._wires_cleared) {
      normalizedEdges.unshift({ id: "e_topic_camplan", fromNode: "node_script", fromPort: "topic_out", toNode: "node_cam_plan", toPort: "topic_plan_in", color: "#a855f7" });
    }
    if (!normalizedEdges.some((e) => e.fromNode === "node_cam_plan" && e.toNode === "node_story") && !proj._wires_cleared) {
      normalizedEdges.unshift({ id: "e_camplan_story", fromNode: "node_cam_plan", fromPort: "plan_to_story", toNode: "node_story", toPort: "topic_in", color: "#a855f7" });
    }
    if (!normalizedEdges.some((e) => e.fromNode === "node_char_prompt" && e.toNode === "node_char") && !proj._wires_cleared) {
      normalizedEdges.unshift({ id: "e_charprompt_char", fromNode: "node_char_prompt", fromPort: "char_prompt_out", toNode: "node_char", toPort: "char_prompt_in", color: "#22c55e" });
    }
    proj.edges = normalizedEdges;
  } else {
    proj.edges = getDefaultEdges();
  }

  proj.character = {
    prompt: "",
    archetype: "stickman",
    species: "human",
    body_state: "normal",
    asset_id: "",
    body_color: "#e8263e",
    accent_color: "#facc15",
    aura_fx: "none",
    facing: "front",
    hoodie_color: "#e8263e",
    eye_style: "oval",
    accessory: "none",
    scale: 1.05,
    ...(proj.character || {}),
  };

  proj.subtitle_style = {
    enabled: true,
    font: "Arial Black",
    color: "white",
    outline_color: "#000000",
    outline_width: 6,
    size: 74,
    margin_v: 430,
    words_per_chunk: 3,
    uppercase: true,
    ...(proj.subtitle_style || {}),
  };

  if (typeof proj.sfx_enabled !== "boolean") proj.sfx_enabled = true;
  if (typeof proj.sfx_master_volume !== "number") proj.sfx_master_volume = 0.40;
  if (typeof proj.bgm_volume !== "number") proj.bgm_volume = 0.14;
  if (!proj.speed) proj.speed = 1.05;

  proj.scenes = (proj.scenes || []).map((sc, idx) => {
    const legacyType = sc.visual_type;
    let bgMode = sc.bg_mode;
    if (!bgMode) {
      if (legacyType === "video") bgMode = "uploaded_video";
      else if (legacyType === "image") {
        bgMode = String(sc.visual_provider || "").startsWith("uploaded")
          ? "uploaded_image"
          : "ai_flat_2d";
      } else {
        bgMode = "vector_2d";
      }
    }
    const bgFile = sc.bg_file ?? sc.visual_file ?? null;
    const anim = sc.stickman_anim || (bgMode === "uploaded_video" ? "none" : "idle_breathe");
    let cues = Array.isArray(sc.sfx_cues) ? sc.sfx_cues : null;
    if (!cues) {
      cues =
        sc.sfx && sc.sfx !== "none"
          ? [{ id: `cue_${idx}_1`, type: sc.sfx, offset_s: 0.0, anchor: "start", volume: 0.45 }]
          : [];
    }
    return {
      ...sc,
      scene_number: idx + 1,
      world_theme: sc.world_theme || "city_street",
      world_physics: sc.world_physics || "normal",
      shot_type: sc.shot_type || "medium",
      camera_motion: sc.camera_motion || "zoom_in",
      bg_mode: bgMode,
      bg_file: bgFile,
      bg_description: sc.bg_description || sc.background || "",
      stickman_anim: anim,
      stickman_x: typeof sc.stickman_x === "number" ? sc.stickman_x : 0.5,
      stickman_y: typeof sc.stickman_y === "number" ? sc.stickman_y : 0.67,
      stickman_scale: typeof sc.stickman_scale === "number" ? sc.stickman_scale : proj.character.scale,
      sfx: sc.sfx || (cues[0]?.type || "whoosh"),
      sfx_cues: cues,
    };
  });

  return proj;
}

// ══════════════════════════════════════════════════════════════════════════════
// 2. CANVAS TRANSFORM, DOT-GRID SYNC, MINIMAP & MULTI-PORT WIRES
// ══════════════════════════════════════════════════════════════════════════════

function applyTransform() {
  $("canvasWorld").style.transform = `translate(${state.panX}px, ${state.panY}px) scale(${state.zoom})`;
  const vp = $("canvasViewport");
  const grid = 20 * state.zoom;
  vp.style.backgroundPosition = `${state.panX}px ${state.panY}px`;
  vp.style.backgroundSize = `${grid}px ${grid}px`;
  $("zoomLabel").textContent = `${Math.round(state.zoom * 100)}%`;
  window.__STICKMAN_ZOOM__ = state.zoom;
  if (window.StickmanPreview) window.StickmanPreview.pokeAll();
  drawMinimap();
}

function fitGraphToView() {
  const cards = Array.from(document.querySelectorAll(".node-card"));
  if (!cards.length) return;
  let minX = Infinity, minY = Infinity, maxX = -Infinity, maxY = -Infinity;
  cards.forEach((c) => {
    const x = parseFloat(c.style.left) || 0;
    const y = parseFloat(c.style.top) || 0;
    minX = Math.min(minX, x);
    minY = Math.min(minY, y);
    maxX = Math.max(maxX, x + c.offsetWidth);
    maxY = Math.max(maxY, y + c.offsetHeight);
  });
  const vp = $("canvasViewport");
  const vw = vp.clientWidth;
  const vh = vp.clientHeight;
  const gw = Math.max(200, maxX - minX + 80);
  const gh = Math.max(200, maxY - minY + 110);
  state.zoom = Math.max(0.35, Math.min(1.0, Math.min(vw / gw, vh / gh)));
  state.panX = (vw - gw * state.zoom) / 2 - minX * state.zoom + 32;
  state.panY = (vh - gh * state.zoom) / 2 - minY * state.zoom + 24;
  applyTransform();
}

function drawMinimap() {
  const canvas = $("minimapCanvas");
  const ctx = canvas.getContext("2d");
  const MW = canvas.width, MH = canvas.height;
  ctx.fillStyle = "#0b0c10";
  ctx.fillRect(0, 0, MW, MH);

  const cards = Array.from(document.querySelectorAll(".node-card"));
  if (!cards.length) return;

  const scale = 0.075;
  cards.forEach((c) => {
    const x = (parseFloat(c.style.left) || 0) * scale + 6;
    const y = (parseFloat(c.style.top) || 0) * scale + 6;
    const w = Math.max(6, c.offsetWidth * scale);
    const h = Math.max(5, c.offsetHeight * scale);
    ctx.fillStyle = c.dataset.nid === state.selectedNodeId ? "#f4f4f5" : "#2e313c";
    ctx.fillRect(x, y, w, h);
  });

  const vp = $("canvasViewport");
  const vx = (-state.panX / state.zoom) * scale + 6;
  const vy = (-state.panY / state.zoom) * scale + 6;
  const vrw = (vp.clientWidth / state.zoom) * scale;
  const vrh = (vp.clientHeight / state.zoom) * scale;
  ctx.strokeStyle = "#a855f7";
  ctx.lineWidth = 1;
  ctx.strokeRect(vx, vy, vrw, vrh);
}

const PIPELINE_FLOW_RULES = {
  "node_script->node_cam_plan":   { fromPort: "topic_out",       toPort: "topic_plan_in",  color: "#a855f7" },
  "node_script->node_story":      { fromPort: "topic_out",       toPort: "topic_in",       color: "#a855f7" },
  "node_script->node_voice":      { fromPort: "topic_out",       toPort: "script_vo_in",   color: "#a855f7" },
  "node_cam_plan->node_story":    { fromPort: "plan_to_story",   toPort: "topic_in",       color: "#a855f7" },
  "node_story->node_bg":          { fromPort: "to_bg",           toPort: "script_bg_in",   color: "#a855f7" },
  "node_story->node_shots":       { fromPort: "to_shots",        toPort: "script_act_in",  color: "#a855f7" },
  "node_story->node_voice":       { fromPort: "to_vo",           toPort: "script_vo_in",   color: "#a855f7" },
  "node_story->node_sfx":         { fromPort: "to_sfx",          toPort: "script_sfx_in",  color: "#a855f7" },
  "node_char_prompt->node_char":  { fromPort: "char_prompt_out", toPort: "char_prompt_in", color: "#22c55e" },
  "node_char->node_shots":        { fromPort: "char_out",        toPort: "char_in",        color: "#22c55e" },
  "node_char->node_output":       { fromPort: "char_out",        toPort: "in_video",       color: "#22c55e" },
  "node_bg->node_shots":          { fromPort: "bg_out",          toPort: "bg_in",          color: "#3b82f6" },
  "node_bg->node_output":         { fromPort: "bg_out",          toPort: "in_video",       color: "#3b82f6" },
  "node_shots->node_output":      { fromPort: "video_out",       toPort: "in_video",       color: "#ef4444" },
  "node_voice->node_sub":         { fromPort: "vo_sub_out",      toPort: "vo_timing_in",   color: "#eab308", dashed: true },
  "node_voice->node_output":      { fromPort: "vo_out",          toPort: "in_voice",       color: "#eab308" },
  "node_sub->node_output":        { fromPort: "sub_out",         toPort: "in_sub",         color: "#06b6d4" },
  "node_sfx->node_output":        { fromPort: "sfx_out",         toPort: "in_sfx",         color: "#f97316" },
};

const PIPELINE_NODE_RANK = {
  node_script: 1,
  node_char_prompt: 1,
  node_cam_plan: 2,
  node_char: 2,
  node_story: 3,
  node_bg: 4,
  node_voice: 4,
  node_sfx: 4,
  node_sub: 5,
  node_shots: 6,
  node_output: 7,
};

function getNodeBaseType(nid, proj = state.project) {
  if (!nid) return "";
  const cn = (proj?.custom_nodes || []).find((c) => c.id === nid);
  if (cn?.baseType) return cn.baseType;
  return String(nid).split("__")[0];
}

function orientEdgeByPipeline(fn, fp, tn, tp, color, fa = null, ta = null, proj = state.project) {
  const bFrom = getNodeBaseType(fn, proj);
  const bTo = getNodeBaseType(tn, proj);
  const fwdRule = PIPELINE_FLOW_RULES[`${bFrom}->${bTo}`];
  const revRule = PIPELINE_FLOW_RULES[`${bTo}->${bFrom}`];
  const rFrom = PIPELINE_NODE_RANK[bFrom] ?? 0;
  const rTo = PIPELINE_NODE_RANK[bTo] ?? 0;

  // Flip backwards edges (e.g. node_shots -> node_char__2 becomes node_char__2 -> node_shots)
  if (!fwdRule && (revRule || (rFrom > rTo && rTo > 0))) {
    const rule = revRule || {};
    return {
      fromNode: tn,
      fromPort: rule.fromPort || tp || "any_out",
      toNode: fn,
      toPort: rule.toPort || fp || "any_in",
      color: rule.color || color || "#71717a",
      ...(rule.dashed ? { dashed: true } : {}),
      fromAnchor: ta || null,
      toAnchor: fa || null,
      wasReversed: true,
    };
  }
  const rule = fwdRule || {};
  return {
    fromNode: fn,
    fromPort: rule.fromPort || fp || "any_out",
    toNode: tn,
    toPort: rule.toPort || tp || "any_in",
    color: rule.color || color || "#71717a",
    ...(rule.dashed ? { dashed: true } : {}),
    fromAnchor: fa || null,
    toAnchor: ta || null,
    wasReversed: false,
  };
}

const DEFAULT_EDGES = [
  { id: "e_charprompt_char", fromNode: "node_char_prompt", fromPort: "char_prompt_out", toNode: "node_char", toPort: "char_prompt_in", color: "#22c55e" },
  { id: "e_topic_camplan", fromNode: "node_script",   fromPort: "topic_out",     toNode: "node_cam_plan", toPort: "topic_plan_in", color: "#a855f7" },
  { id: "e_camplan_story", fromNode: "node_cam_plan", fromPort: "plan_to_story", toNode: "node_story",    toPort: "topic_in",      color: "#a855f7" },
  { id: "e_story_bg",     fromNode: "node_story",  fromPort: "to_bg",         toNode: "node_bg",     toPort: "script_bg_in",  color: "#a855f7" },
  { id: "e_story_shots",  fromNode: "node_story",  fromPort: "to_shots",      toNode: "node_shots",  toPort: "script_act_in", color: "#a855f7" },
  { id: "e_story_vo",     fromNode: "node_story",  fromPort: "to_vo",         toNode: "node_voice",  toPort: "script_vo_in",  color: "#a855f7" },
  { id: "e_story_sfx",    fromNode: "node_story",  fromPort: "to_sfx",        toNode: "node_sfx",    toPort: "script_sfx_in", color: "#a855f7" },
  { id: "e_char_shots",   fromNode: "node_char",   fromPort: "char_out",      toNode: "node_shots",  toPort: "char_in",       color: "#22c55e" },
  { id: "e_bg_shots",     fromNode: "node_bg",     fromPort: "bg_out",        toNode: "node_shots",  toPort: "bg_in",         color: "#3b82f6" },
  { id: "e_voice_sub",    fromNode: "node_voice",  fromPort: "vo_sub_out",    toNode: "node_sub",    toPort: "vo_timing_in",  color: "#eab308", dashed: true },
  { id: "e_shots_out",    fromNode: "node_shots",  fromPort: "video_out",     toNode: "node_output", toPort: "in_video",      color: "#ef4444" },
  { id: "e_voice_out",    fromNode: "node_voice",  fromPort: "vo_out",        toNode: "node_output", toPort: "in_voice",      color: "#eab308" },
  { id: "e_sub_out",      fromNode: "node_sub",    fromPort: "sub_out",       toNode: "node_output", toPort: "in_sub",        color: "#06b6d4" },
  { id: "e_sfx_out",      fromNode: "node_sfx",    fromPort: "sfx_out",       toNode: "node_output", toPort: "in_sfx",        color: "#f97316" },
];

function buildSafeVideoFilename(proj) {
  const raw = String(
    $("nPromptTopic")?.value || proj?.topic || proj?.title || proj?.id || "stickman_video"
  ).trim();
  const safe = raw
    .replace(/[\\/:*?"<>|\r\n\t]+/g, " ")
    .replace(/\s+/g, " ")
    .replace(/^[.\s]+|[.\s]+$/g, "")
    .slice(0, 96);
  return `${safe || String(proj?.id || "stickman_video")}.mp4`;
}

function formatFullScriptDoc(scenes) {
  return (scenes || [])
    .map((sc, i) => {
      const tag = `[S${String(i + 1).padStart(2, "0")}] ${String(sc.narration || "").trim()}`;
      const act = String(sc.action_description || "").trim();
      return act ? `${tag}\n@action: ${act}` : tag;
    })
    .join("\n\n");
}

function interpretActionChoreography(text, currentAnim = null, idx = 0) {
  const low = String(text || "").trim().toLowerCase();
  const rules = [
    ["hero_landing", ["superhero landing", "hero landing", "3-point landing", "tiếp đất siêu anh hùng", "đáp đất ngầu"]],
    ["backflip_spin", ["backflip", "somersault", "flip spin", "lộn nhào", "nhào lộn", "lộn vòng trên không"]],
    ["fall_tumble", ["tumble fall", "spinning fall", "rơi lộn vòng", "rơi xoay tròn", "lộn cổ xuống", "ngã lộn nhào"]],
    ["trip_fall", ["trip and fall", "slip and fall", "faceplant", "trượt chân", "vấp ngã", "té đập mặt"]],
    ["freefall", ["freefall", "free fall", "plummet", "hurtling down", "rơi tự do", "rơi từ trên cao", "lao xuống vực", "đang rơi"]],
    ["walk_stagger", ["stagger", "stumble", "lảo đảo", "loạng choạng", "chao đảo", "bước đi lảo đảo"]],
    ["walk_sneak", ["tiptoe", "sneak", "sneaking", "creep", "stealth", "rón rén", "lén lút", "lom khom", "bước khẽ"]],
    ["walk_casual", ["walk", "walking", "stroll", "stride", "footstep", "đi bộ", "dạo bước", "bước đi", "tản bộ"]],
    ["run_fast", ["sprint", "running", "dash", "chase", "chasing", "flee", "chạy nước rút", "chạy thục mạng", "chạy trốn", "đang chạy", "phi như bay"]],
    ["pose_arms_crossed", ["arms crossed", "cross arms", "cool pose", "khoanh tay", "tạo dáng ngầu", "tư thế tự tin"]],
    ["pose_victory_v", ["victory pose", "peace sign", "strike a pose", "tạo dáng chữ v", "giơ tay chữ v", "pose ăn mừng", "chữ v"]],
    ["jump_leap", ["leap", "jump over", "vault", "high jump", "nhảy vọt", "nhảy qua", "bật nhảy cao", "nhảy lên"]],
    ["celebrate_jump", ["celebrate", "victory jump", "ăn mừng", "nhảy cẫng", "sung sướng"]],
    ["shock_jump", ["startle", "shock jump", "fright", "giật mình", "giật nảy", "hốt hoảng nhảy dựng"]],
    ["climb_ladder", ["climb", "climbing", "leo trèo", "leo lên", "bám vách", "leo cầu thang"]],
    ["crawl_ground", ["crawl", "crawling", "bò trườn", "bò sát đất", "lết trên sàn", "đang bò"]],
    ["slump_desk", ["slump", "face down on desk", "gục mặt xuống bàn", "gục lên bàn", "gục đầu trên bàn"]],
    ["lie_flat_floor", ["lie motionless", "lying on the floor", "nằm bất động", "nằm dưới sàn", "nằm gục dưới sàn", "nằm bệt"]],
    ["kneel_plead", ["kneel", "on knees", "plead", "begging", "quỳ gối", "quỳ sụp", "quỳ xuống", "van xin"]],
    ["sit_think", ["sit down", "sitting", "think", "ponder", "chin rest", "ngồi xuống", "đang ngồi", "ngồi suy tư", "ngồi chống cằm", "suy nghĩ"]],
    ["dodge_lean", ["dodge", "matrix", "lean back", "evade", "né đòn", "ngả người né", "né tránh"]],
    ["kick_attack", ["kick", "high kick", "karate", "tung cú đá", "đá vung chân", "đá bay"]],
    ["punch_combo", ["punch", "boxing", "fight", "combo", "tung cú đấm", "đấm liên hoàn", "ra đòn đấm"]],
    ["fly_sky", ["fly up", "soar", "levitate", "superman fly", "bay vút", "bay lên trời", "đang bay"]],
    ["float_panic", ["zero gravity", "weightless", "floating panic", "lơ lửng", "không trọng lực"]],
    ["swim_tread", ["swim", "drowning", "treading water", "đang bơi", "đạp nước", "vùng vẫy dưới nước"]],
    ["faint_flat", ["faint", "pass out", "ngất xỉu", "xỉu ngang", "bất tỉnh"]],
    ["exhausted_collapse", ["exhausted", "collapsed", "kiệt sức", "gục ngã", "mệt lả"]],
    ["dizzy_stars", ["dizzy", "vertigo", "choáng váng", "chóng mặt", "quay cuồng"]],
    ["mind_blown", ["mind blown", "explode", "nổ não", "ôm đầu", "đau đầu dữ dội"]],
    ["facepalm", ["facepalm", "bất lực", "vỗ trán"]],
    ["cry_fountain", ["cry", "sobbing", "khóc lóc", "nước mắt", "òa khóc"]],
    ["laugh_belly", ["laugh", "hilarious", "cười ngặt nghẽo", "cười lăn"]],
    ["rage_stomp", ["furious", "rage", "tức giận", "dậm chân", "nổi điên"]],
    ["shiver_freeze", ["shiver", "freezing", "run rẩy", "rét run", "lạnh cóng"]],
    ["shield_duck", ["duck", "cover head", "che đầu", "cúi né", "né vật rơi"]],
    ["present_explain", ["explain", "present", "thuyết trình", "giảng giải", "chỉ tay giải thích"]],
    ["idea_point", ["aha", "eureka", "twist", "phát hiện ra", "bóng đèn lóe sáng"]],
    ["scroll_phone", ["scroll phone", "smartphone", "lướt điện thoại", "cầm điện thoại"]],
    ["typing_furious", ["typing", "laptop", "gõ máy tính", "làm việc máy tính"]],
    ["drink_coffee", ["coffee", "uống cà phê", "nhâm nhi"]],
    ["lift_heavy", ["lift weight", "dumbbell", "nâng tạ", "gồng tạ"]],
    ["sleep_snore", ["sleep", "snore", "ngủ gật", "đang ngủ"]],
    ["make_it_rain", ["money rain", "cash", "tung tiền", "rải tiền"]],
    ["panic_wave", ["panic", "help me", "vẫy tay hoảng loạn", "kêu cứu"]],
  ];
  let anim = currentAnim || "idle_breathe";
  for (const [k, kws] of rules) {
    if (kws.some((kw) => low.includes(kw))) {
      anim = k;
      break;
    }
  }
  const res = { stickman_anim: anim };
  if (/từ sau lưng|quay lưng|from behind|ots/.test(low)) res.facing = "back_ots";
  else if (/trái sang phải|từ trái qua phải|left to right|sang phải/.test(low)) res.facing = "side_right";
  else if (/phải sang trái|từ phải qua trái|right to left|sang trái/.test(low)) res.facing = "side_left";
  else if (/bóng đen|silhouette|ngược sáng/.test(low)) res.facing = "silhouette";

  if (/trái sang phải|từ trái qua phải|left to right/.test(low)) {
    res.stickman_x = 0.22; res.stickman_end_x = 0.78;
  } else if (/phải sang trái|từ phải qua trái|right to left/.test(low)) {
    res.stickman_x = 0.78; res.stickman_end_x = 0.22;
  } else if (["walk_casual", "walk_sneak", "run_fast", "crawl_ground", "swim_tread"].includes(anim)) {
    res.stickman_x = idx % 2 === 0 ? 0.24 : 0.76;
    res.stickman_end_x = idx % 2 === 0 ? 0.76 : 0.24;
    if (!res.facing) res.facing = idx % 2 === 0 ? "side_right" : "side_left";
  }

  if (["freefall", "fall_tumble", "hero_landing"].includes(anim) || /rơi xuống|lao xuống|dropping down|falling down/.test(low)) {
    res.stickman_y = 0.26; res.stickman_end_y = 0.74;
  } else if (["fly_sky", "climb_ladder"].includes(anim) || /bay lên|leo lên|rising up/.test(low)) {
    res.stickman_y = 0.74; res.stickman_end_y = 0.32;
  } else if (["jump_leap", "backflip_spin"].includes(anim) && res.stickman_x == null) {
    res.stickman_x = idx % 2 === 0 ? 0.32 : 0.68;
    res.stickman_end_x = idx % 2 === 0 ? 0.68 : 0.32;
    res.stickman_y = 0.67; res.stickman_end_y = 0.67;
  }
  return res;
}

function applyActionInterpretationToScene(sc, parsed, idx = 0) {
  if (!sc || !parsed) return;
  if (parsed.stickman_anim) sc.stickman_anim = parsed.stickman_anim;
  if (parsed.facing) sc.facing = parsed.facing;
  if (parsed.stickman_x != null) sc.stickman_x = parsed.stickman_x;
  if (parsed.stickman_y != null) sc.stickman_y = parsed.stickman_y;
  if (parsed.stickman_end_x != null) sc.stickman_end_x = parsed.stickman_end_x;
  if (parsed.stickman_end_y != null) sc.stickman_end_y = parsed.stickman_end_y;
  if (sc.stickman_x != null && sc.stickman_end_x != null && Math.abs(sc.stickman_x - sc.stickman_end_x) > 0.15) {
    sc.shot_type = "tracking";
  }
}

function countScriptWords(scenes) {
  return (scenes || []).reduce((acc, sc) => {
    const words = String(sc.narration || "").trim().split(/\s+/).filter(Boolean);
    return acc + words.length;
  }, 0);
}

function parseFullScriptToScenes(rawText, scenes, allowExpand = false) {
  if (!Array.isArray(scenes)) return;
  const text = String(rawText || "");
  const splitActionBlock = (block) => {
    const lines = String(block || "").split(/\n/);
    const narrLines = [];
    let actionDesc = null;
    for (const ln of lines) {
      const mAct = ln.match(/^\s*@action\s*:\s*(.+)$/i);
      if (mAct) actionDesc = mAct[1].trim();
      else if (ln.trim()) narrLines.push(ln.trim());
    }
    return { narr: narrLines.join(" ").trim(), actionDesc };
  };
  const tagged = [];
  const re = /\[S(\d+)\]\s*([\s\S]*?)(?=\n+\s*\[S\d+\]|$)/gi;
  let m;
  while ((m = re.exec(text)) !== null) {
    const idx = parseInt(m[1], 10) - 1;
    if (idx >= 0) tagged.push({ idx, ...splitActionBlock(m[2].trim()) });
  }
  if (tagged.length > 0) {
    tagged.forEach(({ idx, narr, actionDesc }) => {
      if (idx < scenes.length) {
        if (narr) scenes[idx].narration = narr;
        if (actionDesc !== null) {
          scenes[idx].action_description = actionDesc;
          applyActionInterpretationToScene(scenes[idx], interpretActionChoreography(actionDesc, scenes[idx].stickman_anim, idx), idx);
        }
      }
    });
    return;
  }
  let parts = text
    .split(/\n\s*\n+/)
    .map((p) => p.trim())
    .filter(Boolean);
  if (parts.length === 1 && text.includes("\n") && scenes.length > 1) {
    parts = text.split(/\n+/).map((p) => p.trim()).filter(Boolean);
  }
  parts.forEach((p, idx) => {
    if (idx < scenes.length) {
      scenes[idx].narration = p;
    } else if (allowExpand) {
      const n = scenes.length + 1;
      scenes.push({
        id: `scene_${n}_${Date.now() % 100000}`,
        scene_number: n,
        title: `Shot ${n}`,
        narration: p,
        bg_mode: state.bgDefaultMode || "vector_2d",
        world_theme: "city_street",
        world_physics: "normal",
        shot_type: "medium",
        camera_motion: "zoom_in",
        stickman_anim: "shock_jump",
        stickman_x: 0.5,
        stickman_y: 0.67,
        stickman_scale: state.project?.character?.scale || 1.05,
        sfx: "whoosh",
        sfx_cues: [{ id: `cue_${n}_1`, type: "whoosh", offset_s: 0.0, anchor: "start", volume: 0.45 }],
        duration_s: 4.0,
        _refresh_prompts: true,
      });
    }
  });
}

function hasScriptToVoiceWire() {
  return (
    hasTypeConnection("node_story", "node_voice") ||
    hasTypeConnection("node_script", "node_voice")
  );
}

function getDefaultEdges() {
  return JSON.parse(JSON.stringify(DEFAULT_EDGES));
}

function getPortColor(portEl) {
  if (!portEl) return "#71717a";
  if (portEl.classList.contains("script")) return "#a855f7";
  if (portEl.classList.contains("char"))   return "#22c55e";
  if (portEl.classList.contains("bg"))     return "#3b82f6";
  if (portEl.classList.contains("video"))  return "#ef4444";
  if (portEl.classList.contains("audio"))  return "#eab308";
  if (portEl.classList.contains("sub"))    return "#06b6d4";
  if (portEl.classList.contains("sfx"))    return "#f97316";
  return "#71717a";
}

function isNodeOnCanvas(nid, proj = state.project) {
  if (!proj || !nid) return false;
  const active = new Set([...(proj.active_nodes || ALL_NODE_IDS), ...(proj.custom_nodes || []).map((c) => c.id)]);
  return active.has(nid);
}

function hasConnection(fromNode, toNode, toPort = null) {
  const proj = state.project;
  if (!proj || !isNodeOnCanvas(fromNode, proj) || !isNodeOnCanvas(toNode, proj)) return false;
  return (proj.edges || []).some((e) => {
    const fn = e.fromNode || e.from;
    const tn = e.toNode || e.to;
    if (fn !== fromNode || tn !== toNode) return false;
    if (toPort && e.toPort !== toPort) return false;
    return true;
  });
}

function hasTypeConnection(fromBase, toBase, toPort = null) {
  const proj = state.project;
  if (!proj) return false;
  return (proj.edges || []).some((e) => {
    const fn = e.fromNode || e.from;
    const tn = e.toNode || e.to;
    if (!isNodeOnCanvas(fn, proj) || !isNodeOnCanvas(tn, proj)) return false;
    if (getNodeBaseType(fn, proj) !== fromBase || getNodeBaseType(tn, proj) !== toBase) return false;
    if (toPort && e.toPort && e.toPort !== toPort) return false;
    return true;
  });
}

function getWiredCustomCharNode() {
  const proj = state.project;
  if (!proj) return null;
  const customChars = (proj.custom_nodes || []).filter((c) => c.baseType === "node_char");
  return customChars.find((c) =>
    (proj.edges || []).some((e) => {
      const fn = e.fromNode || e.from;
      const tn = e.toNode || e.to;
      if (fn !== c.id || !isNodeOnCanvas(fn, proj) || !isNodeOnCanvas(tn, proj)) return false;
      const tb = getNodeBaseType(tn, proj);
      return tb === "node_shots" || tb === "node_output";
    })
  ) || null;
}

function isAnyCharWired() {
  return hasTypeConnection("node_char", "node_shots") || hasTypeConnection("node_char", "node_output");
}

function getEffectiveWiredCharacter() {
  if (hasConnection("node_char", "node_shots") || hasConnection("node_char", "node_output")) {
    return state.project?.character || {};
  }
  const customWired = getWiredCustomCharNode();
  return customWired?.data || state.project?.character || {};
}

function syncWiredCharToProject() {
  const customWired = getWiredCustomCharNode();
  if (
    customWired?.data &&
    !(hasConnection("node_char", "node_shots") || hasConnection("node_char", "node_output")) &&
    state.project?.character
  ) {
    Object.assign(state.project.character, customWired.data);
  }
}

function propagateWireOnConnect(fromNode, toNode) {
  const bFrom = getNodeBaseType(fromNode);
  const bTo = getNodeBaseType(toNode);
  if (bFrom === "node_char_prompt" && bTo === "node_char") {
    const srcCn = (state.project?.custom_nodes || []).find((c) => c.id === fromNode);
    const srcData = srcCn?.data || state.project?.character || {};
    const patch = {};
    ["prompt", "vector_description", "parts", "rig_spec", "archetype", "species", "svg_key", "asset_id",
     "hoodie_color", "body_color", "accent_color", "aura_fx", "eye_style", "accessory", "body_state"].forEach((k) => {
      if (srcData[k] !== undefined) patch[k] = srcData[k];
    });
    if (Object.keys(patch).length) {
      if (toNode === "node_char" && state.project?.character) {
        Object.assign(state.project.character, patch);
      } else {
        const dstCn = (state.project?.custom_nodes || []).find((c) => c.id === toNode);
        if (dstCn) dstCn.data = Object.assign({}, dstCn.data || {}, patch);
      }
    }
  }
  syncWiredCharToProject();
}

function getPortWorldXY(nodeId, portName) {
  const card = document.querySelector(`.node-card[data-nid="${nodeId}"]`);
  if (!card) return null;
  const port = card.querySelector(`.port[data-port="${portName}"]`);
  if (!port) return null;
  const vpRect = $("canvasViewport").getBoundingClientRect();
  const pr = port.getBoundingClientRect();
  return {
    x: (pr.left + pr.width / 2 - vpRect.left - state.panX) / state.zoom,
    y: (pr.top + pr.height / 2 - vpRect.top - state.panY) / state.zoom,
  };
}

function getEdgeEndpointWorldXY(nodeId, portName, customAnchor = null) {
  const card = document.querySelector(`.node-card[data-nid="${nodeId}"]`);
  if (!card) return null;
  if (customAnchor && typeof customAnchor.rx === "number" && typeof customAnchor.ry === "number") {
    const vpRect = $("canvasViewport").getBoundingClientRect();
    const cr = card.getBoundingClientRect();
    return {
      x: (cr.left + clampVal(customAnchor.rx, 0, 1) * cr.width - vpRect.left - state.panX) / state.zoom,
      y: (cr.top + clampVal(customAnchor.ry, 0, 1) * cr.height - vpRect.top - state.panY) / state.zoom,
      side: customAnchor.side || null,
    };
  }
  const byPort = getPortWorldXY(nodeId, portName);
  if (byPort) return byPort;
  const vpRect = $("canvasViewport").getBoundingClientRect();
  const cr = card.getBoundingClientRect();
  return {
    x: (cr.left + cr.width / 2 - vpRect.left - state.panX) / state.zoom,
    y: (cr.top + cr.height / 2 - vpRect.top - state.panY) / state.zoom,
    side: null,
  };
}

function clientToCardBorderAnchor(card, clientX, clientY) {
  const cr = card.getBoundingClientRect();
  const w = Math.max(1, cr.width);
  const h = Math.max(1, cr.height);
  const rawRx = clampVal((clientX - cr.left) / w, 0, 1);
  const rawRy = clampVal((clientY - cr.top) / h, 0, 1);
  const dLeft = Math.abs(clientX - cr.left);
  const dRight = Math.abs(cr.right - clientX);
  const dTop = Math.abs(clientY - cr.top);
  const dBottom = Math.abs(cr.bottom - clientY);
  const m = Math.min(dLeft, dRight, dTop, dBottom);
  if (m === dLeft) return { rx: 0, ry: rawRy, side: "left" };
  if (m === dRight) return { rx: 1, ry: rawRy, side: "right" };
  if (m === dTop) return { rx: rawRx, ry: 0, side: "top" };
  return { rx: rawRx, ry: 1, side: "bottom" };
}

function bezierPathD(p1, p2, fromSide = null, toSide = null) {
  const dist = Math.hypot(p2.x - p1.x, p2.y - p1.y);
  const pull = Math.max(46, Math.min(180, dist * 0.42));
  const vec = (side, fallbackX) => {
    if (side === "left") return { dx: -pull, dy: 0 };
    if (side === "right") return { dx: pull, dy: 0 };
    if (side === "top") return { dx: 0, dy: -pull };
    if (side === "bottom") return { dx: 0, dy: pull };
    return { dx: fallbackX, dy: 0 };
  };
  const c1 = vec(fromSide, Math.max(48, Math.abs(p2.x - p1.x) * 0.45));
  const c2 = vec(toSide, -Math.max(48, Math.abs(p2.x - p1.x) * 0.45));
  return `M ${p1.x.toFixed(1)} ${p1.y.toFixed(1)} C ${(p1.x + c1.dx).toFixed(1)} ${(p1.y + c1.dy).toFixed(1)}, ${(p2.x + c2.dx).toFixed(1)} ${(p2.y + c2.dy).toFixed(1)}, ${p2.x.toFixed(1)} ${p2.y.toFixed(1)}`;
}

function bezierPointAt(p1, p2, fromSide = null, toSide = null, t = 0.08) {
  const dist = Math.hypot(p2.x - p1.x, p2.y - p1.y);
  const pull = Math.max(46, Math.min(180, dist * 0.42));
  const vec = (side, fallbackX) => {
    if (side === "left") return { dx: -pull, dy: 0 };
    if (side === "right") return { dx: pull, dy: 0 };
    if (side === "top") return { dx: 0, dy: -pull };
    if (side === "bottom") return { dx: 0, dy: pull };
    return { dx: fallbackX, dy: 0 };
  };
  const c1 = vec(fromSide, Math.max(48, Math.abs(p2.x - p1.x) * 0.45));
  const c2 = vec(toSide, -Math.max(48, Math.abs(p2.x - p1.x) * 0.45));
  const ax = p1.x + c1.dx, ay = p1.y + c1.dy;
  const bx = p2.x + c2.dx, by = p2.y + c2.dy;
  const u = 1 - t;
  return {
    x: u * u * u * p1.x + 3 * u * u * t * ax + 3 * u * t * t * bx + t * t * t * p2.x,
    y: u * u * u * p1.y + 3 * u * u * t * ay + 3 * u * t * t * by + t * t * t * p2.y,
  };
}

function syncRunningNodesUI() {
  document.querySelectorAll(".node-card").forEach((card) => {
    card.classList.toggle("running", state.runningNodes.has(card.dataset.nid));
  });
}

let _wireRaf = null;
function scheduleDrawWires() {
  if (_wireRaf) return;
  _wireRaf = requestAnimationFrame(() => {
    _wireRaf = null;
    drawWires();
  });
}

function drawWires() {
  syncRunningNodesUI();
  const svg = $("wiresSvg");
  const discBtn = $("wireDisconnectBtn");
  if (!state.project) {
    svg.innerHTML = "";
    if (discBtn) discBtn.classList.add("hidden");
    return;
  }

  const focusId = state.hoveredNodeId || state.selectedNodeId;
  const edges = state.project.edges || [];
  let pathsHtml = "";
  let selectedMid = null;

  edges.forEach((e) => {
    const fn = e.fromNode || e.from;
    const tn = e.toNode || e.to;
    const p1 = getEdgeEndpointWorldXY(fn, e.fromPort, e.fromAnchor);
    const p2 = getEdgeEndpointWorldXY(tn, e.toPort, e.toAnchor);
    if (!p1 || !p2) return;

    const d = bezierPathD(p1, p2, e.fromAnchor?.side || "right", e.toAnchor?.side || "left");
    const isRunning = state.runningNodes.has(tn) || state.runningNodes.has(fn);
    const touchesFocus = focusId && (fn === focusId || tn === focusId);
    const isSelected = state.selectedEdgeId === e.id;

    const cls = ["wire-path"];
    if (e.dashed) cls.push("dashed");
    if (isRunning) cls.push("active-flow");
    if (isSelected) cls.push("selected");
    if (state.wireMode === "selected") {
      if (focusId) cls.push(touchesFocus || isSelected ? "highlighted" : "hidden-wire");
      else if (!isSelected) cls.push("dimmed");
    } else if (focusId && !isSelected) {
      cls.push(touchesFocus ? "highlighted" : "dimmed");
    }

    if (isSelected) {
      selectedMid = { x: (p1.x + p2.x) / 2, y: (p1.y + p2.y) / 2 };
    }

    const fromSide = e.fromAnchor?.side || "right";
    const toSide = e.toAnchor?.side || "left";
    const h1 = bezierPointAt(p1, p2, fromSide, toSide, 0.08);
    const h2 = bezierPointAt(p1, p2, fromSide, toSide, 0.92);
    const col = esc(e.color || "#71717a");
    pathsHtml += `<path d="${d}" class="wire-hit" data-edge-id="${esc(e.id)}" />`;
    pathsHtml += `<path d="${d}" class="${cls.join(" ")}" data-edge-id="${esc(e.id)}" stroke="${col}" />`;
    pathsHtml += `<circle cx="${h1.x.toFixed(1)}" cy="${h1.y.toFixed(1)}" r="${isSelected ? 5.5 : 4.2}" fill="#09090b" stroke="${col}" stroke-width="2" class="wire-handle" data-edge-id="${esc(e.id)}" data-end="from" title="Kéo tự do điểm nối đầu" />`;
    pathsHtml += `<circle cx="${h2.x.toFixed(1)}" cy="${h2.y.toFixed(1)}" r="${isSelected ? 5.5 : 4.2}" fill="#09090b" stroke="${col}" stroke-width="2" class="wire-handle" data-edge-id="${esc(e.id)}" data-end="to" title="Kéo tự do điểm nối cuối" />`;
  });

  pathsHtml += `<path id="previewWire" class="wire-preview hidden" d="" />`;
  svg.innerHTML = pathsHtml;

  if (discBtn) {
    if (selectedMid) {
      discBtn.style.left = `${selectedMid.x.toFixed(1)}px`;
      discBtn.style.top = `${selectedMid.y.toFixed(1)}px`;
      discBtn.style.transform = "translate(-50%, -50%)";
      discBtn.classList.remove("hidden");
    } else {
      discBtn.classList.add("hidden");
    }
  }

  drawMinimap();
}

function deleteSelectedEdge() {
  if (!state.project || !state.selectedEdgeId) return;
  const before = (state.project.edges || []).length;
  state.project.edges = (state.project.edges || []).filter((e) => e.id !== state.selectedEdgeId);
  state.selectedEdgeId = null;
  if (state.project.edges.length !== before) {
    renderGraph();
    scheduleSaveProject();
  } else {
    drawWires();
  }
}

function removeNodeFromCanvas(nid) {
  if (!state.project) return;
  state.project.active_nodes = (state.project.active_nodes || []).filter((id) => id !== nid);
  if (Array.isArray(state.project.custom_nodes)) {
    state.project.custom_nodes = state.project.custom_nodes.filter((c) => c.id !== nid);
  }
  state.project.edges = (state.project.edges || []).filter((e) => {
    const fn = e.fromNode || e.from;
    const tn = e.toNode || e.to;
    return fn !== nid && tn !== nid;
  });
  if (state.selectedNodeId === nid) state.selectedNodeId = null;
  if (state.selectedEdgeId && !(state.project.edges || []).some((e) => e.id === state.selectedEdgeId)) {
    state.selectedEdgeId = null;
  }
  renderGraph();
  renderNodePaletteMenu();
  scheduleSaveProject();
}

function addNodeToCanvas(nid, forceNewInstance = false) {
  if (!state.project || !ALL_NODE_IDS.includes(nid)) return;
  if (!Array.isArray(state.project.active_nodes)) state.project.active_nodes = [];
  if (!Array.isArray(state.project.custom_nodes)) state.project.custom_nodes = [];
  if (!state.project.node_positions) state.project.node_positions = {};

  if (!forceNewInstance && !state.project.active_nodes.includes(nid)) {
    state.project.active_nodes.push(nid);
    if (!state.project.node_positions[nid]) {
      state.project.node_positions[nid] = FIXED_LAYOUT[nid] ? { ...FIXED_LAYOUT[nid] } : { x: 240, y: 200 };
    }
    state.selectedNodeId = nid;
    renderGraph();
    renderNodePaletteMenu();
    scheduleSaveProject();
    return;
  }

  // Primary instance already exists -> spawn a brand-new independent workflow node!
  const sameCount = state.project.custom_nodes.filter((c) => c.baseType === nid).length;
  const seq = sameCount + 2;
  const newId = `${nid}__${Date.now().toString(36).slice(-4)}_${seq}`;
  const catMeta = NODE_CATALOG.find((n) => n.id === nid) || { title: nid };
  const basePos = getNodePos(nid);
  const offsetStep = sameCount + 1;
  state.project.node_positions[newId] = {
    x: Math.round((basePos?.x || 120) + offsetStep * 50),
    y: Math.round((basePos?.y || 120) + offsetStep * 50),
  };

  let initData = { prompt: "", note: "" };
  if (nid === "node_char_prompt") {
    initData = {
      prompt: "",
      category: "all",
      render_mode: "rig",
      asset_id: "",
      archetype: "beast",
      species: "wolf",
      body_color: "#64748b",
      accent_color: "#e2e8f0",
      aura_fx: "none",
      onlineAssets: [],
    };
  } else if (nid === "node_char") {
    initData = {
      facing: "front",
      anim: "shock_jump",
      playing: true,
      archetype: "mythical",
      species: "dragon",
      asset_id: "char_dragon",
      body_color: "#dc2626",
      hoodie_color: "#dc2626",
      accent_color: "#facc15",
      aura_fx: "fire",
      eye_style: "wide_cartoon",
      accessory: "none",
      scale: 1.05,
    };
  }

  state.project.custom_nodes.push({
    id: newId,
    baseType: nid,
    title: `${catMeta.title} #${seq}`,
    data: initData,
  });
  state.project.active_nodes.push(newId);
  state.selectedNodeId = newId;
  renderGraph();
  renderNodePaletteMenu();
  scheduleSaveProject();
  toast(`Đã tạo thêm Node mới: ${catMeta.title} #${seq}`);
}

function loadEightNodePreset() {
  if (!state.project) return;
  state.project._wires_cleared = false;
  state.project.active_nodes = [...ALL_NODE_IDS];
  state.project.node_positions = getDefaultPositions();
  state.project.edges = getDefaultEdges();
  state.selectedEdgeId = null;
  renderGraph();
  renderNodePaletteMenu();
  setTimeout(fitGraphToView, 30);
  scheduleSaveProject();
  toast("Đã khôi phục toàn bộ Nodes & nối dây mặc định!");
}

function clearAllWires() {
  if (!state.project) return;
  state.project._wires_cleared = true;
  state.project.edges = [];
  state.selectedEdgeId = null;
  renderGraph();
  renderNodePaletteMenu();
  scheduleSaveProject();
  toast("Cleared all wires.");
}

function renderNodePaletteMenu() {
  const menu = $("nodePaletteMenu");
  if (!menu) return;
  const activeSet = new Set(state.project?.active_nodes || []);
  const customList = Array.isArray(state.project?.custom_nodes) ? state.project.custom_nodes : [];
  const nodesHtml = NODE_CATALOG.map((n) => {
    const isOn = activeSet.has(n.id);
    const extraCount = customList.filter((c) => c.baseType === n.id).length;
    const totalCount = (isOn ? 1 : 0) + extraCount;
    return `
      <button class="palette-item btn-palette-node" data-nid="${n.id}" title="${isOn ? "Click để tạo thêm 1 bản sao Node mới tự nối workflow" : "Thêm Node vào Canvas"}">
        <div class="palette-item-row">
          <span class="palette-item-title">${esc(n.title)}</span>
          <span class="palette-badge ${isOn ? "on" : ""}">${isOn ? `+ TẠO THÊM (${totalCount})` : "ADD"}</span>
        </div>
        <span class="palette-item-sub">${esc(n.sub)}</span>
      </button>
    `;
  }).join("");

  menu.innerHTML = `
    <div class="popover-head mono-tag">ADD / RESTORE NODES</div>
    ${nodesHtml}
    <div class="popover-sep"></div>
    <div class="popover-head mono-tag">CANVAS ACTIONS</div>
    <button id="btnPaletteAddShot" class="palette-item">
      <span class="palette-item-title">+ Add Shot Card</span>
      <span class="palette-item-sub">Append a new shot to 05 // Composite Shots</span>
    </button>
    <button id="btnPalettePreset8" class="palette-item">
      <span class="palette-item-title">Load Full 9-Node Preset</span>
      <span class="palette-item-sub">Restore all 9 nodes &amp; logical wires</span>
    </button>
    <button id="btnPaletteClearWires" class="palette-item">
      <span class="palette-item-title">Clear All Wires</span>
      <span class="palette-item-sub">Remove all edges on canvas</span>
    </button>
  `;

  menu.querySelectorAll(".btn-palette-node").forEach((btn) => {
    btn.addEventListener("click", () => {
      if (!state.project) return toast("Create or load a flow first.", true);
      addNodeToCanvas(btn.dataset.nid);
      menu.classList.add("hidden");
    });
  });
  $("btnPaletteAddShot")?.addEventListener("click", () => {
    if (!state.project) return toast("Create or load a flow first.", true);
    if (!state.project.active_nodes.includes("node_shots")) {
      state.project.active_nodes.push("node_shots");
    }
    addNewShot();
    menu.classList.add("hidden");
  });
  $("btnPalettePreset8")?.addEventListener("click", () => {
    if (!state.project) return toast("Create or load a flow first.", true);
    loadEightNodePreset();
    menu.classList.add("hidden");
  });
  $("btnPaletteClearWires")?.addEventListener("click", () => {
    if (!state.project) return toast("Create or load a flow first.", true);
    clearAllWires();
    menu.classList.add("hidden");
  });
}

// ══════════════════════════════════════════════════════════════════════════════
// 3. CATALOG HELPERS
// ══════════════════════════════════════════════════════════════════════════════

function getVoicesMap() {
  return state.config?.voices || {
    "en-US-GuyNeural": "Guy — US Male",
    "en-US-AndrewNeural": "Andrew — US Male",
    "en-GB-RyanNeural": "Ryan — UK Male",
    "en-US-AriaNeural": "Aria — US Female",
    "en-US-JennyNeural": "Jenny — US Female",
    "en-AU-WilliamNeural": "William — AU Male",
    "vi-VN-NamMinhNeural": "Nam Minh — Vietnamese Male",
    "vi-VN-HoaiMyNeural": "Hoài My — Vietnamese Female",
  };
}

function getAnimPresetsMap() {
  const fromCfg = state.config?.anim_presets;
  const fallback = window.StickmanPreview?.ANIM_PRESETS || {};
  return { ...fallback, ...(fromCfg || {}) };
}

function getWorldThemesMap() {
  const fromCfg = state.config?.world_themes;
  const fallback = window.StickmanPreview?.WORLD_THEMES || {};
  return { ...fallback, ...(fromCfg || {}) };
}

function getWorldPhysicsMap() {
  return state.config?.world_physics || {
    normal: "Trọng lực chuẩn",
    zero_gravity: "Không trọng lực",
    heavy_crash: "Rơi va đập mạnh",
    time_freeze: "Đóng băng thời gian",
    chaos_storm: "Rung chấn hỗn loạn",
    spotlight_twist: "Chiếu sáng điểm nhấn",
  };
}

function getShotTypesMap() {
  return state.config?.shot_types || {
    closeup: "Cận mặt (Close-Up 1.6×)",
    extreme_closeup: "Siêu cận cảnh (Extreme 2.05×)",
    medium: "Trung cảnh (Medium 1.15×)",
    wide: "Toàn cảnh (Wide 0.90×)",
    low_angle: "Góc thấp ngước lên",
    high_angle: "Góc cao từ trên",
    tracking: "Camera bay bám theo",
    dutch_zoom: "Góc nghiêng kịch tính",
  };
}

function getCameraMotionsMap() {
  return state.config?.camera_motions || {
    zoom_in: "Zoom Vô Mượt",
    zoom_in_fast: "Crash Zoom Vô",
    zoom_out: "Zoom Ra Mở Rộng",
    zoom_out_fast: "Whip Zoom Ra",
    zoom_pulse: "Zoom Nhịp Đập",
    pan_left: "Lia Trái + Zoom",
    pan_right: "Lia Phải + Zoom",
    shake: "Rung Chấn + Zoom",
  };
}

function getTransitionsMap() {
  return state.config?.transitions || {
    auto: "Tự động",
    cut_clean: "Cắt sắc (Cut)",
    zoom_through: "Zoom xuyên cảnh",
    dive_head: "Zoom Xuyên Đầu -> Não",
    dive_chest: "Zoom Xuyên Ngực -> Tim/Máu",
    dive_stomach: "Zoom Xuyên Bụng -> Dạ Dày",
    dive_skin_micro: "Zoom Xuyên Da -> Vi Mô",
    pull_out_body: "Vút Lùi Ra Ngoài",
    zoom_out_reveal: "Mở Rộng Không Gian",
    whip_pan_left: "Lia Trái",
    whip_pan_right: "Lia Phải",
    flash_cut: "Chớp sáng",
    glitch_cut: "Glitch Cut",
    iris_wipe: "Iris Wipe",
  };
}

function getActorModesMap() {
  return state.config?.actor_modes || {
    auto: "Tự động theo cảnh",
    full: "Nhân vật đầy đủ",
    xray_silhouette: "X-Quang xuyên thấu",
    hidden: "Ẩn nhân vật",
  };
}

function getVectorAssetsMap() {
  const m = state.config?.vector_assets || {
    cloud_fluffy: { label: "Mây xốp trắng", default_motion: "drift_ltr", default_layer: "behind", w_px: 360, h_px: 165, zone: "sky" },
    meteor_fire: { label: "Thiên thạch bốc cháy", default_motion: "fall_diag", default_layer: "behind", w_px: 220, h_px: 220, zone: "sky" },
    car_yellow: { label: "Ô tô Sedan (Vàng)", default_motion: "drive_ltr", default_layer: "behind", w_px: 460, h_px: 185, zone: "road_inner" },
    pizza_slice: { label: "Miếng Pizza", default_motion: "float_bob", default_layer: "front", w_px: 72, h_px: 60, zone: "table" },
    cash_bills: { label: "Tiền giấy bay", default_motion: "rain_fall", default_layer: "front", w_px: 92, h_px: 54, zone: "free" },
  };
  window.__VECTOR_ASSETS_META__ = m;
  return m;
}

function getAssetMotionsMap() {
  return state.config?.asset_motions || {
    drift_ltr: "Trôi ngang Trái -> Phải",
    drift_rtl: "Trôi ngang Phải -> Trái",
    drive_ltr: "Chạy trên đường Trái -> Phải",
    drive_rtl: "Chạy trên đường Phải -> Trái",
    float_bob: "Lơ lửng nhấp nhô",
    fall_diag: "Lao chéo từ trên xuống",
    rain_fall: "Rơi liên tục xuống",
    spin_loop: "Xoay tròn liên tục",
    rise_fade: "Bay lên & tan dần",
    rise_loop: "Phóng / trồi lên liên tục",
    pulse_glow: "Nhấp nháy / Phập phồng",
    flicker: "Lóe sáng / Bập bùng",
    orbit: "Quay theo quỹ đạo",
    sway: "Lắc lư tại chỗ",
  };
}

function getSfxCatalogMap() {
  const raw = state.config?.sfx_meta || state.config?.sfx_catalog || {
    whoosh: "Whoosh (Transition)",
    pop: "Pop (Appear)",
    boom: "Boom (Impact)",
    ding: "Ding (Idea / Twist)",
    glitch: "Glitch (Sci-Fi)",
    stomach_growl: "Stomach Growl",
    cartoon_slip: "Cartoon Slip",
    clock_tick: "Clock Tick",
    ice_freeze: "Ice Freeze",
    heartbeat: "Heartbeat",
    none: "None",
  };
  const out = {};
  Object.entries(raw).forEach(([k, v]) => {
    if (typeof v === "string") out[k] = { label: stripEmoji(v), url: `/assets/sfx/${k}.wav` };
    else out[k] = { label: stripEmoji(v.label || k), url: v.url || `/assets/sfx/${k}.wav` };
  });
  return out;
}

function getCharacterOptions() {
  const co = state.config?.character_options || {};
  return {
    hoodie_colors: co.hoodie_colors || HOODIE_SWATCHES.map((s) => ({ hex: s.hex, label: s.name })),
    eye_styles: co.eye_styles || { oval: "Oval 2D", wide_cartoon: "Wide Cartoon", dot: "Minimal Dot" },
    accessories: co.accessories || { none: "None", glasses: "Glasses", headband: "Headband", crown: "Crown", cap: "Cap" },
    scale_range: co.scale_range || { min: 0.80, max: 1.30, step: 0.05, default: 1.05 },
  };
}

function renderModularPartsHtml(charCfg, charCat, cid = "") {
  const curSpecies = String(charCfg?.species || "human").toLowerCase();
  const modOpts = charCat.modular_parts || {};
  const presetParts = charCat.assets?.[`char_${curSpecies}`]?.parts || {};
  const rSpec = { ...presetParts, ...(charCfg?.rig_spec || {}) };
  const cidAttr = cid ? `data-cid="${esc(cid)}"` : "";
  const clsSel = cid ? "cn-mod-part-sel" : "mod-part-sel";
  const clsCol = cid ? "cn-mod-color-inp" : "mod-color-inp";
  const stId = cid ? `id="cnModStatus_${esc(cid)}"` : `id="modRigStatus"`;
  const modSel = (key, lbl, fallback = "none") => {
    const opts = modOpts[key];
    if (!opts) return "";
    const curVal = String(rSpec[key] || fallback);
    return `<div><label class="field-lbl">${lbl}</label><select class="inp inp-sm ${clsSel}" ${cidAttr} data-part="${key}">${Object.entries(opts).map(([ok, ov]) => `<option value="${esc(ok)}" ${curVal === ok ? "selected" : ""}>${esc(ov)}</option>`).join("")}</select></div>`;
  };
  const bCol = charCfg?.body_color || charCfg?.hoodie_color || "#704214";
  const hCol = rSpec.head_color || bCol;
  const tCol = rSpec.tail_color || bCol;
  const lCol = rSpec.limb_color || bCol;
  return `
        <div style="border-top:1px solid rgba(255,255,255,0.08); padding-top:6px; display:flex; flex-direction:column; gap:5px;">
          <div class="row-between">
            <label class="field-lbl" style="margin:0; color:#93c5fd;">BỘ PHẬN RỜI 2D (MIX & MATCH)</label>
            <span class="node-meta" ${stId}>LIVE RIG</span>
          </div>
          <div class="row-2">${modSel("body_shape", "DÁNG THÂN", "oval_horizontal")}${modSel("body_pattern", "HỌA TIẾT", "none")}</div>
          <div class="row-2">${modSel("eye_style", "KIỂU MẮT", "normal")}${modSel("muzzle", "MÕM / MỎ", "none")}</div>
          <div class="row-2">${modSel("horns_ears", "SỪNG / TAI", "none")}${modSel("wings", "ĐÔI CÁNH", "none")}</div>
          <div class="row-2">${modSel("tail", "ĐUÔI", "none")}${modSel("collar_accessory", "PHỤ KIỆN CỔ", "none")}</div>
          <div style="display:grid; grid-template-columns:repeat(3,1fr); gap:4px; align-items:center;">
            <label class="field-lbl" style="display:flex; align-items:center; justify-content:space-between; gap:4px; margin:0;">ĐẦU <input type="color" class="${clsCol}" ${cidAttr} data-part="head_color" value="${esc(hCol)}" style="width:24px; height:18px; border:0; padding:0; background:none; cursor:pointer;" /></label>
            <label class="field-lbl" style="display:flex; align-items:center; justify-content:space-between; gap:4px; margin:0;">ĐUÔI <input type="color" class="${clsCol}" ${cidAttr} data-part="tail_color" value="${esc(tCol)}" style="width:24px; height:18px; border:0; padding:0; background:none; cursor:pointer;" /></label>
            <label class="field-lbl" style="display:flex; align-items:center; justify-content:space-between; gap:4px; margin:0;">CHÂN <input type="color" class="${clsCol}" ${cidAttr} data-part="limb_color" value="${esc(lCol)}" style="width:24px; height:18px; border:0; padding:0; background:none; cursor:pointer;" /></label>
          </div>
        </div>`;
}

function getCharacterCatalog() {
  const cc = state.config?.character_catalog || {};
  return {
    archetypes: cc.archetypes || {
      stickman: "Người que Hoodie",
      animal: "Động vật",
      beast: "Quái thú",
      mythical: "Sinh vật thần thoại",
      asset_sprite: "Sprite Asset Vector",
    },
    facings: cc.facings || {
      front: "Chính diện",
      side_left: "Nghiêng Trái",
      side_right: "Nghiêng Phải",
      back_ots: "Sau lưng",
      silhouette: "Bóng đen",
    },
    assets: cc.assets || {},
    modular_parts: cc.modular_parts || {},
  };
}

function getSubtitleFonts() {
  return state.config?.subtitle_fonts || ["Arial Black", "Impact", "Segoe UI Black"];
}

function getVectorPreviewSig(sc) {
  if (!sc) return "0";
  const h = sc.bg_detail_hints || {};
  const rawKey = `v7|${sc.world_theme || ""}|${sc.shot_type || "medium"}|${sc.layout_variant || "auto"}|${sc.lighting_mood || "auto"}|${sc.bg_seed || ""}|${sc.image_seed || ""}|${h.weather || ""}|${h.color_palette || ""}|${h.atmosphere || ""}|${JSON.stringify(sc.shot_intent || {})}|${JSON.stringify(h.special_elements || [])}`;
  if (sc._sigKey === rawKey && sc._sigVal) return sc._sigVal;
  let hash = 2166136261;
  for (let i = 0; i < rawKey.length; i++) {
    hash ^= rawKey.charCodeAt(i);
    hash = Math.imul(hash, 16777619);
  }
  sc._sigKey = rawKey;
  sc._sigVal = (hash >>> 0).toString(36);
  return sc._sigVal;
}

function getSceneBgUrl(sc) {
  if (!sc || !state.project) return null;
  if (sc.bg_mode === "vector_2d" || !sc.bg_file) {
    return `/api/projects/${encodeURIComponent(state.project.id)}/scenes/${encodeURIComponent(sc.id)}/vector-preview?sig=${getVectorPreviewSig(sc)}`;
  }
  return `/projects/${state.project.id}/${sc.bg_file}?v=${sc.image_seed || 1}`;
}

function getSubtitlePreviewSample() {
  const s0 = state.project?.scenes?.[0];
  const sub = state.project?.subtitle_style || {};
  let txt = "FLOATING AWAY";
  if (s0?.narration) {
    const words = s0.narration.trim().split(/\s+/).slice(0, sub.words_per_chunk || 3);
    if (words.length >= 2) txt = words.join(" ");
  }
  return sub.uppercase !== false ? txt.toUpperCase() : txt;
}

function getSubColorHex(colorId) {
  const found = SUB_COLOR_SWATCHES.find((c) => c.id === String(colorId || "white").toLowerCase());
  return found ? found.hex : "#ffffff";
}

// ══════════════════════════════════════════════════════════════════════════════
// 4. RENDER 8-NODE SWIMLANE GRAPH
// ══════════════════════════════════════════════════════════════════════════════

function renderGraph() {
  const layer = $("nodesLayer");
  const proj = state.project;

  if (window.StickmanPreview) window.StickmanPreview.clearAll();

  if (!proj) {
    layer.innerHTML = "";
    $("wiresSvg").innerHTML = "";
    $("emptyState").classList.remove("hidden");
    return;
  }
  $("emptyState").classList.add("hidden");

  const scenes = proj.scenes || [];
  const voices = getVoicesMap();
  const anims = getAnimPresetsMap();
  const themes = getWorldThemesMap();
  const physicsMap = getWorldPhysicsMap();
  const shotTypes = getShotTypesMap();
  const camMotionsMap = getCameraMotionsMap();
  const transitionsMap = getTransitionsMap();
  const actorModesMap = getActorModesMap();
  const sfxMap = getSfxCatalogMap();
  const subFonts = getSubtitleFonts();
  const charCfg = proj.character || {};
  const sub = proj.subtitle_style || {};
  const totalDur = scenes.reduce((a, s) => a + (parseFloat(s.duration_s) || 4.0), 0);

  const pCharPrompt = getNodePos("node_char_prompt");
  const p01 = getNodePos("node_script");
  const pCamPlan = getNodePos("node_cam_plan");
  const pStory = getNodePos("node_story");
  const p02 = getNodePos("node_char");
  const p03 = getNodePos("node_bg");
  const p04 = getNodePos("node_shots");
  const p05 = getNodePos("node_voice");
  const p06 = getNodePos("node_sub");
  const p07 = getNodePos("node_sfx");
  const p08 = getNodePos("node_output");

  const animOptsHtml = (cur, includeNone = false) => {
    const entries = includeNone ? [["none", "Không chèn người (Ẩn)"], ...Object.entries(anims)] : Object.entries(anims);
    return entries
      .map(([k, v]) => `<option value="${k}" ${cur === k ? "selected" : ""}>${esc(stripEmoji(v))}</option>`)
      .join("");
  };

  const physicsOptsHtml = (cur) =>
    Object.entries(physicsMap)
      .map(([k, v]) => `<option value="${k}" ${cur === k ? "selected" : ""}>${esc(stripEmoji(v))}</option>`)
      .join("");

  const shotOptsHtml = (cur) =>
    Object.entries(shotTypes)
      .map(([k, v]) => `<option value="${k}" ${cur === k ? "selected" : ""}>${esc(stripEmoji(v))}</option>`)
      .join("");

  const camMotionOptsHtml = (cur) =>
    Object.entries(camMotionsMap)
      .map(([k, v]) => `<option value="${k}" ${cur === k ? "selected" : ""}>${esc(stripEmoji(v))}</option>`)
      .join("");

  const transOptsHtml = (cur) =>
    Object.entries(transitionsMap)
      .map(([k, v]) => `<option value="${k}" ${cur === k ? "selected" : ""}>${esc(stripEmoji(v))}</option>`)
      .join("");

  const actorModeOptsHtml = (cur) =>
    Object.entries(actorModesMap)
      .map(([k, v]) => `<option value="${k}" ${cur === k ? "selected" : ""}>${esc(stripEmoji(v))}</option>`)
      .join("");

  const voiceOptsHtml = Object.entries(voices)
    .map(([k, v]) => `<option value="${k}" ${(proj.voice || "en-US-GuyNeural") === k ? "selected" : ""}>${esc(stripEmoji(v))}</option>`)
    .join("");

  const sfxOptsHtml = (cur) =>
    Object.entries(sfxMap)
      .map(([k, v]) => `<option value="${k}" ${cur === k ? "selected" : ""}>${esc(v.label)}</option>`)
      .join("");

  const activeSet = new Set(proj.active_nodes || ALL_NODE_IDS);
  const topicToPlanWired = hasTypeConnection("node_script", "node_cam_plan");
  const planToStoryWired = hasTypeConnection("node_cam_plan", "node_story");
  const topicWired = planToStoryWired || hasTypeConnection("node_script", "node_story");
  const scriptToVoWired = hasScriptToVoiceWire();
  const charPromptWired = hasTypeConnection("node_char_prompt", "node_char");
  const charWired = isAnyCharWired();
  const bgWired = hasTypeConnection("node_bg", "node_shots") || hasTypeConnection("node_bg", "node_output");
  const subWired = hasTypeConnection("node_sub", "node_output") && sub.enabled !== false;
  const vidWired = hasTypeConnection("node_shots", "node_output");
  const voWired = hasTypeConnection("node_voice", "node_output");
  const sfxWired = hasTypeConnection("node_sfx", "node_output") && proj.sfx_enabled !== false;

  const nodeCardCls = (nid, extra = "") =>
    `node-card${extra ? " " + extra : ""}${state.selectedNodeId === nid ? " selected" : ""}${state.runningNodes.has(nid) ? " running" : ""}`;
  const removeNodeBtn = (nid) =>
    `<button class="btn-icon-sq btn-remove-node" data-nid="${nid}" title="Remove node from canvas">${ICONS.x}</button>`;

function renderOnlineVectorLibHtml(q, items, cid = "") {
  const inpCls = cid ? `cn-lib-q` : `n-lib-q`;
  const btnCls = cid ? `cn-lib-search-btn` : `n-lib-search-btn`;
  const pickCls = cid ? `cn-lib-pick-btn` : `n-lib-pick-btn`;
  const dAttr = cid ? `data-cid="${esc(cid)}"` : "";
  const list = Array.isArray(items) ? items : [];
  return `
    <div style="border-top:1px solid #27272a; padding-top:8px;">
      <label class="field-lbl">KHO 2D VECTOR ONLINE (5-GÓC / FLUENT / NOTO / GAME-ICONS)</label>
      <div style="display:flex; gap:4px;">
        <input class="inp inp-sm ${inpCls}" ${dAttr} value="${esc(q || "")}" placeholder="Tìm rết, cua, cá sấu, hươu cao cổ, dragon..." style="flex:1;" />
        <button class="btn-ghost btn-xs ${btnCls}" ${dAttr} type="button">Tìm</button>
      </div>
      ${list.length ? `
        <div style="display:grid; grid-template-columns:repeat(3,1fr); gap:4px; margin-top:6px; max-height:132px; overflow-y:auto;">
          ${list.map((it) => `
            <button type="button" class="btn-ghost btn-xs ${pickCls}" ${dAttr} data-oid="${esc(it.id)}" data-src="${esc(it.source)}" data-lbl="${esc(it.label)}"
              style="flex-direction:column; gap:2px; padding:4px; height:auto; border:1px solid #27272a; background:#0b0e17;" title="${esc(it.label)}">
              <img src="${esc(it.preview_url)}" style="width:32px; height:32px; object-fit:contain;" />
              <span style="font-size:8px; color:#a1a1aa; max-width:100%; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${esc(it.badge || it.source)}</span>
            </button>
          `).join("")}
        </div>
      ` : ""}
    </div>
  `;
}

let html = "";

  // ── NODE 03A: CHARACTER PROMPT (INPUT PROMPT + AI 2D VECTOR BLUEPRINT) ───
  if (activeSet.has("node_char_prompt")) {
    const partsObj = charCfg.parts && typeof charCfg.parts === "object" ? charCfg.parts : {};
    const partsChips = Object.entries(partsObj)
      .filter(([, v]) => v && v !== "none")
      .map(([k, v]) => `<span style="background:#0f172a; border:1px solid #27272a; border-radius:4px; padding:2px 6px; font-size:9px; color:#a1a1aa;">${esc(k)}: <b style="color:#e4e4e7;">${esc(v)}</b></span>`)
      .join("");
    html += `
    <div class="${nodeCardCls("node_char_prompt")}" data-nid="node_char_prompt" style="left:${pCharPrompt.x}px; top:${pCharPrompt.y}px; width:336px;">
      <div class="port port-out char" data-port="char_prompt_out" style="top:160px;" title="Kết nối tới Character Actor (03)"></div>
      <div class="node-head">
        <div class="node-title-wrap"><span class="node-title">03A // CHARACTER PROMPT</span></div>
        <div class="node-head-actions">
          <button id="btnResetStickmanChar" class="btn-xs btn-ghost" title="Đặt lại về Stickman">Stickman</button>
          ${removeNodeBtn("node_char_prompt")}
        </div>
      </div>
      <div class="node-body">
        <div>
          <label class="field-lbl">Ý TƯỞNG NHÂN VẬT / QUÁI THÚ / THẦN THOẠI</label>
          <textarea id="nCharPromptText" class="inp" rows="2" placeholder="VD: Tạo cho tôi một con rết đỏ, hoặc Cua biển...">${esc(charCfg.prompt || proj.character_prompt || "")}</textarea>
        </div>
        <button id="btnGenCharFromPrompt" class="btn-primary btn-sm" style="width:100%; justify-content:center;">${ICONS.sparkles} AI Phân Tích &amp; Vẽ 2D Vector</button>
        <div>
          <label class="field-lbl">MÔ TẢ CHI TIẾT 2D VECTOR (AI TRẢ VỀ)</label>
          <textarea id="nCharVectorDesc" class="script-doc-box" style="min-height:178px; font-size:11px; line-height:1.45;" placeholder="AI sẽ tự viết lại mô tả chi tiết cấu trúc 2D Vector (tỷ lệ, cel-shading, mắt/cuống mắt, khớp chân/càng, 3 góc quay) để hệ thống lắp ghép sắc nét...">${esc(charCfg.vector_description || "")}</textarea>
        </div>
        ${partsChips ? `<div style="display:flex; flex-wrap:wrap; gap:4px;">${partsChips}</div>` : ""}
        ${renderOnlineVectorLibHtml(state.mainOnlineLibQuery, state.mainOnlineLibItems, "")}
      </div>
    </div>
    `;
  }

  // ── NODE 03: CHARACTER ACTOR ─────────────────────────────────────────────
  if (activeSet.has("node_char")) {
  const charOpts = getCharacterOptions();
  const charCat = getCharacterCatalog();
  const curFacing = String(charCfg.facing || "front").toLowerCase();
  const curArch = String(charCfg.archetype || "stickman").toLowerCase();
  const curSpecies = String(charCfg.species || "human").toLowerCase();
  const speciesOptions = {
    human: "Người que (Stickman)",
    centipede: "Rết Đỏ Khổng Lồ (Centipede)",
    millipede: "Cuốn Chiếu (Millipede)",
    caterpillar: "Sâu Bướm (Caterpillar)",
    crab: "Cua Biển (Crab)",
    lobster: "Tôm Hùm (Lobster)",
    scorpion: "Bọ Cạp (Scorpion)",
    spider: "Nhện Độc (Spider)",
    mantis: "Bọ Ngựa (Mantis)",
    butterfly: "Bướm Thần (Butterfly)",
    beetle: "Bọ Cánh Cứng (Beetle)",
    bee: "Ong Mật (Bee)",
    cow: "Bò Sữa / Bò Tót (Cow)",
    giraffe: "Hươu Cao Cổ (Giraffe)",
    elephant: "Voi Khổng Lồ (Elephant)",
    rhino: "Tê Giác (Rhino)",
    hippo: "Hà Mã (Hippo)",
    deer: "Hươu Sao / Tuần Lộc (Deer)",
    horse: "Ngựa (Horse)",
    unicorn: "Kỳ Lân (Unicorn)",
    pig: "Heo Tròn (Pig)",
    rabbit: "Thỏ Trắng (Rabbit)",
    panda: "Gấu Trúc (Panda)",
    tiger: "Hổ Vằn (Tiger)",
    lion: "Sư Tử (Lion)",
    wolf: "Sói (Wolf)",
    fox: "Cáo Đỏ (Fox)",
    cat: "Mèo (Cat)",
    bear: "Gấu (Bear)",
    monkey: "Khỉ (Monkey)",
    crocodile: "Cá Sấu (Crocodile)",
    lizard: "Thằn Lằn / Tắc Kè (Lizard)",
    turtle: "Rùa Chiến (Turtle)",
    snake: "Rắn Hổ Mang (Viper)",
    dinosaur: "Khủng Long T-Rex",
    brachiosaurus: "Khủng Long Cổ Dài",
    asian_dragon: "Rồng Châu Á (Lung)",
    dragon: "Rồng Phương Tây (Winged)",
    shark: "Cá Mập (Shark)",
    whale: "Cá Voi (Whale)",
    dolphin: "Cá Heo (Dolphin)",
    octopus: "Bạch Tuộc (Octopus)",
    jellyfish: "Sứa Phát Sáng (Jellyfish)",
    frog: "Ếch Xanh (Frog)",
    penguin: "Chim Cánh Cụt (Penguin)",
    owl: "Cú Mèo (Owl)",
    eagle: "Đại Bàng (Eagle)",
    duck: "Vịt Vàng (Duck)",
    rooster: "Gà Trống (Rooster)",
    bat: "Dơi Đêm (Bat)",
    werewolf: "Người Sói (Werewolf)",
    shadow_beast: "Quái Thú Bóng Đêm",
    monster: "Quái Vật (Monster)",
    golem: "Golem Đá / Cyber",
    phoenix: "Phượng Hoàng (Phoenix)",
    demon: "Ác Quỷ (Demon)",
    kitsune: "Hồ Ly 9 Đuôi (Kitsune)",
    angel: "Thiên Thần (Angel)",
    reaper: "Tử Thần (Reaper)",
  };
  html += `
    <div class="${nodeCardCls("node_char")}" data-nid="node_char" style="left:${p02.x}px; top:${p02.y}px; width:292px;">
      <div class="port port-in char" data-port="char_prompt_in" style="top:140px;" title="From Character Prompt (03A)"></div>
      <div class="port port-out char" data-port="char_out" style="top:140px;"></div>
      <div class="node-head">
        <div class="node-title-wrap"><span class="node-title">03 // CHARACTER ACTOR</span></div>
        <div class="node-head-actions">
          <span class="node-meta">${esc(curArch.toUpperCase())} · ${esc(curSpecies.toUpperCase())}</span>
          ${removeNodeBtn("node_char")}
        </div>
      </div>
      <div class="node-body">
        <div class="wire-status-strip">
          <span class="wire-pill ${charPromptWired ? "wired" : "unwired"}">PROMPT: ${charPromptWired ? "WIRED" : "MANUAL"}</span>
          <span class="node-meta">${esc(charCat.facings?.[curFacing] || curFacing)}</span>
        </div>
        <div class="actor-stage-wrap">
          <canvas id="actorStageCanvas" class="actor-stage-canvas"></canvas>
          <button id="btnToggleActorPlay" class="actor-play-btn" title="Play / Pause Preview">
            ${state.actorPlaying ? ICONS.pause : ICONS.play}
          </button>
          <button id="btnActorReplay" class="actor-play-btn actor-replay-btn" title="Replay actor preview from the start">
            ${ICONS.refresh}
          </button>
        </div>
        <div>
          <label class="field-lbl">GÓC QUAY NHÂN VẬT (CHÍNH DIỆN / NGHIÊNG / SAU LƯNG)</label>
          <div style="display:grid; grid-template-columns:repeat(5,1fr); gap:3px;">
            ${[["front","Thẳng"],["side_left","N.Trái"],["side_right","N.Phải"],["back_ots","Sau lưng"],["silhouette","Bóng"]].map(([fk, flbl]) => `
              <button class="btn-xs actor-facing-btn ${curFacing === fk ? "btn-primary" : "btn-ghost"}" data-facing="${fk}" title="${esc(charCat.facings?.[fk] || flbl)}" style="padding:4px 2px; font-size:10px; justify-content:center;">${flbl}</button>
            `).join("")}
          </div>
        </div>
        <div class="row-2">
          <div>
            <label class="field-lbl">HÌNH DẠNG / LOÀI</label>
            <select id="nCharSpecies" class="inp inp-sm">
              ${Object.entries(speciesOptions).map(([sk, sv]) => `<option value="${esc(sk)}" ${curSpecies === sk ? "selected" : ""}>${esc(sv)}</option>`).join("")}
            </select>
          </div>
          <div>
            <label class="field-lbl">HIỆU ỨNG HÀO QUANG</label>
            <select id="nCharAura" class="inp inp-sm">
              ${[["none","Không có"],["fire","Lửa cháy (Fire)"],["lightning","Sấm sét (Lightning)"],["shadow","Bóng tối (Shadow)"],["holy","Thần thánh (Holy)"]].map(([ak, av]) => `<option value="${ak}" ${(charCfg.aura_fx || "none") === ak ? "selected" : ""}>${av}</option>`).join("")}
            </select>
          </div>
        </div>
        <div>
          <label class="field-lbl">PREVIEW ACTION</label>
          <select id="nCharAnimPreview" class="inp inp-sm">${animOptsHtml(state.actorAnim)}</select>
        </div>
        <div class="row-between">
          <label class="field-lbl" style="margin:0;">MÀU CHỦ ĐẠO</label>
          <div class="swatch-row">
            ${charOpts.hoodie_colors.map(
              (sw) => `<button class="swatch-sq char-swatch ${((charCfg.body_color || charCfg.hoodie_color || "#e8263e")).toLowerCase() === sw.hex.toLowerCase() ? "active" : ""}" data-hex="${esc(sw.hex)}" title="${esc(stripEmoji(sw.label || sw.name || sw.hex))}" style="background:${esc(sw.hex)};"></button>`
            ).join("")}
          </div>
        </div>
        ${curSpecies === "human" && curArch === "stickman" ? `
        <div class="row-2">
          <div>
            <label class="field-lbl">EYE STYLE</label>
            <select id="nCharEyes" class="inp inp-sm">
              ${Object.entries(charOpts.eye_styles).map(([k, v]) => `<option value="${esc(k)}" ${(charCfg.eye_style || "oval") === k ? "selected" : ""}>${esc(stripEmoji(v))}</option>`).join("")}
            </select>
          </div>
          <div>
            <label class="field-lbl">ACCESSORY</label>
            <select id="nCharAcc" class="inp inp-sm">
              ${Object.entries(charOpts.accessories).map(([k, v]) => `<option value="${esc(k)}" ${(charCfg.accessory || "none") === k ? "selected" : ""}>${esc(stripEmoji(v))}</option>`).join("")}
            </select>
          </div>
        </div>
        <div>
          <label class="field-lbl">DÁNG NGƯỜI (BODY STATE)</label>
          <select id="nCharBodyState" class="inp inp-sm">
            ${[["normal","Chuẩn cân đối"],["bloated_2x","Béo phì / Mập 2x"],["withered_thin","Gầy gò / Hốc hác"],["frozen_solid","Đóng băng"]].map(([bk, bv]) => `<option value="${bk}" ${(charCfg.body_state || "normal") === bk ? "selected" : ""}>${bv}</option>`).join("")}
          </select>
        </div>
        ` : renderModularPartsHtml(charCfg, charCat)}
        <div>
          <div class="row-between">
            <label class="field-lbl" style="margin:0;">ACTOR SCALE</label>
            <span id="charScaleVal" class="node-meta">${Number(charCfg.scale || charOpts.scale_range.default || 1.05).toFixed(2)}x</span>
          </div>
          <div class="range-row">
            <input id="nCharScale" type="range" min="${charOpts.scale_range.min}" max="${charOpts.scale_range.max}" step="${charOpts.scale_range.step}" value="${Number(charCfg.scale || charOpts.scale_range.default || 1.05)}" class="studio-range" />
          </div>
        </div>
      </div>
    </div>
  `;
  }

  // ── NODE 03: BACKGROUND GENERATOR (400, 40) ──────────────────────────────
  if (activeSet.has("node_bg")) {
  const bgThumbsHtml = scenes
    .map((sc, i) => {
      const sceneBgUrl = getSceneBgUrl(sc);
      // The per-scene vector preview URL above is always truthy while a
      // project is open, so the old `!sceneBgUrl` fallback branch was dead
      // code and its "Theme thumbnail" label could never appear. The theme
      // thumbnail (/api/backgrounds/preview/{theme}) is now the real
      // onerror fallback: when the per-scene preview fails to load, the
      // image swaps to it and the card gains a visible "Theme thumbnail"
      // tag instead of silently showing a generic picture.
      const themeThumbUrl = `/api/backgrounds/preview/${encodeURIComponent(sc.world_theme || "city_street")}`;
      const thumbSrc = sceneBgUrl || themeThumbUrl;
      const animCount = Array.isArray(sc.animated_assets) ? sc.animated_assets.length : 0;
      const badge = sc.bg_mode === "ai_flat_2d" ? "AI" : sc.bg_mode === "uploaded_video" ? "VID" : sc.bg_mode === "uploaded_image" ? "IMG" : `VEC${animCount ? " · " + animCount + "A" : ""}`;
      const reviewBadge = sc.needs_review ? `<span class="review-badge" title="${esc((sc.review_reasons || ["Needs review"]).join("; "))}">REVIEW</span>` : "";
      return `
        <div class="bg-thumb-card" title="${esc(sc.bg_description || sc.world_theme)}">
          <div class="bg-thumb-frame">
            <img src="${thumbSrc}" data-theme-thumb="${themeThumbUrl}" alt="BG S0${i + 1}" loading="lazy" onerror="this.onerror=null;this.src=this.dataset.themeThumb;this.alt='Theme thumbnail S0${i + 1}';this.closest('.bg-thumb-card')?.classList.add('is-theme-thumb');" />
          </div>
          <div class="bg-thumb-foot">
            <span>S0${i + 1}</span>
            <span class="theme-thumb-tag">Theme thumbnail</span>
            ${reviewBadge}
            <span class="muted">${badge}</span>
          </div>
        </div>
      `;
    })
    .join("");

  html += `
    <div class="${nodeCardCls("node_bg")}" data-nid="node_bg" style="left:${p03.x}px; top:${p03.y}px; width:340px;">
      <div class="port port-in script" data-port="script_bg_in" style="top:140px;"></div>
      <div class="port port-out bg" data-port="bg_out" style="top:140px;"></div>
      <div class="node-head">
        <div class="node-title-wrap"><span class="node-title">04 // BACKGROUND GENERATOR</span></div>
        <div class="node-head-actions">
          <span class="node-meta">NO ACTOR</span>
          ${removeNodeBtn("node_bg")}
        </div>
      </div>
      <div class="node-body">
        <div>
          <label class="field-lbl">BACKGROUND ENGINE MODE</label>
          <div class="seg-group">
            <button class="seg-btn bg-mode-btn ${state.bgDefaultMode === "vector_2d" ? "active" : ""}" data-mode="vector_2d">Local 2D Vector</button>
            <button class="seg-btn bg-mode-btn ${state.bgDefaultMode === "ai_flat_2d" ? "active" : ""}" data-mode="ai_flat_2d">Call AI (Tranh 2D)</button>
          </div>
        </div>
        <div class="row-2">
          <button id="btnApplyVectorBg" class="${state.bgDefaultMode === "ai_flat_2d" ? "btn-ghost" : "btn-primary"} btn-sm" style="justify-content:center;" title="Tự tạo hoàn toàn trên máy (0s, không cần mạng)">
            ${ICONS.grid} 1. Tạo Local (Offline)
          </button>
          <button id="btnGenAiBgs" class="${state.bgDefaultMode === "ai_flat_2d" ? "btn-primary" : "btn-ghost"} btn-sm" style="justify-content:center;" title="Gọi AI đọc kịch bản, dựng Scene Graph hoặc vẽ nền AI 2D">
            ${ICONS.sparkles} 2. Call AI (Online)
          </button>
        </div>
        <div>
          <label class="field-lbl">CLEAN LAYER PREVIEWS (${scenes.length} SCENES)</label>
          <div class="bg-thumb-grid node-scroll">${bgThumbsHtml}</div>
        </div>
      </div>
    </div>
  `;
  }

  // ── NODE 04: SCENE COMPOSITE SHOTS RACK (790, 40) ────────────────────────
  if (activeSet.has("node_shots")) {
  const shotCardsHtml = scenes
    .map((sc, i) => {
      const durStr = `${(parseFloat(sc.duration_s) || 4.0).toFixed(2)}s`;
      const isVid = sc.bg_mode === "uploaded_video" && sc.bg_file;
      const mediaElem = isVid
        ? `<video src="/projects/${proj.id}/${sc.bg_file}?v=${sc.image_seed || 1}" autoplay loop muted playsinline></video>`
        : `<canvas class="shot-preview-canvas" data-idx="${i}"></canvas>`;
      return `
        <div class="shot-rack-card" data-idx="${i}" data-sid="${sc.id}" tabindex="0">
          <div class="shot-rack-head">
            <span class="mono-tag">SHOT 0${i + 1}</span>
            <div style="display:flex; align-items:center; gap:5px;">
              <span class="node-meta">${durStr}</span>
              ${sc.needs_review ? `<span class="review-badge" title="${esc((sc.review_reasons || ["Needs review"]).join("; "))}">REVIEW</span>` : ""}
              <button class="btn-icon-sq btn-inspect-shot" data-idx="${i}" title="Mở Shot Inspector" style="width:20px; height:20px;">${ICONS.edit}</button>
            </div>
          </div>
          <div class="shot-media-box" data-sid="${sc.id}">
            ${mediaElem}
            <span class="shot-badge-tl">${esc(sc.world_theme || "city")}</span>
            ${charWired ? "" : `<span class="shot-unwired-tag">NO ACTOR WIRE</span>`}
            <input type="file" class="shot-file-inp" data-sid="${sc.id}" accept=".mp4,.mov,.webm,.jpg,.jpeg,.png,.webp" hidden />
            <div class="shot-overlay-bar">
              <button class="shot-overlay-btn btn-regen-shot-bg" data-sid="${sc.id}" title="Tạo lại nền AI sạch cho Shot này">${ICONS.refresh}</button>
              <button class="shot-overlay-btn btn-up-shot-bg" data-sid="${sc.id}" title="Upload ảnh/video nền riêng">${ICONS.upload}</button>
            </div>
          </div>
          <div class="shot-card-body">
            <div class="row-2">
              <select class="inp inp-sm shot-anim-sel" data-idx="${i}" title="Hành động Stickman" ${charWired ? "" : "disabled"}>${animOptsHtml(sc.stickman_anim || "idle_breathe", true)}</select>
              <select class="inp inp-sm shot-phys-sel" data-idx="${i}" title="Vật lý thế giới">${physicsOptsHtml(sc.world_physics || "normal")}</select>
            </div>
            <div class="row-2">
              <select class="inp inp-sm shot-cam-sel" data-idx="${i}" title="Góc máy">${shotOptsHtml(sc.shot_type || "medium")}</select>
              <select class="inp inp-sm shot-motion-sel" data-idx="${i}" title="Zoom Vô/Ra & Chuyển động Camera">${camMotionOptsHtml(sc.camera_motion || "zoom_in")}</select>
            </div>
            <div class="row-2">
              <select class="inp inp-sm shot-trout-sel" data-idx="${i}" title="Chuyển cảnh ra (Dive vào não/ngực/bụng hoặc Cut)">${transOptsHtml(sc.transition_out || "cut_clean")}</select>
              <select class="inp inp-sm shot-amode-sel" data-idx="${i}" title="Chế độ hiển thị nhân vật trong bối cảnh">${actorModeOptsHtml(sc.actor_mode || "auto")}</select>
            </div>
            <textarea class="shot-narration-edit" data-idx="${i}" rows="2">${esc(sc.narration)}</textarea>
          </div>
        </div>
      `;
    })
    .join("");

  html += `
    <div class="${nodeCardCls("node_shots")}" data-nid="node_shots" style="left:${p04.x}px; top:${p04.y}px; width:740px;">
      <div class="port port-in char" data-port="char_in" style="top:60px;"></div>
      <div class="port port-in bg" data-port="bg_in" style="top:160px;"></div>
      <div class="port port-in script" data-port="script_act_in" style="top:380px;"></div>
      <div class="port port-out video" data-port="video_out" style="top:160px;"></div>
      <div class="node-head">
        <div class="node-title-wrap">
          <span class="node-title">05 // VIDEO COMPOSITE SHOTS</span>
          <span class="node-meta">${scenes.length} SHOTS · ${totalDur.toFixed(1)}S</span>
        </div>
        <div class="node-head-actions">
          <button id="btnAutoDirectCams" class="btn-xs btn-ghost" title="Tự động phối góc máy, zoom xuyên cơ thể & chuyển cảnh đa dạng">${ICONS.sparkles} Auto Cam</button>
          <button id="btnPlaySequence" class="btn-xs btn-ghost" title="Xem liền mạch chuỗi chuyển cảnh toàn bộ Shot">${ICONS.play} Sequence</button>
          <button id="btnRackGrid" class="btn-icon-sq ${state.rackLayout === "grid" ? "active" : ""}" title="Grid View">${ICONS.grid}</button>
          <button id="btnRackStrip" class="btn-icon-sq ${state.rackLayout === "strip" ? "active" : ""}" title="Strip View">${ICONS.strip}</button>
          <button id="btnRackLiveAll" class="btn-xs btn-ghost ${state.rackLiveAll ? "active" : ""}" title="Bật/tắt chạy Live 60fps tất cả Shot">Live All</button>
          <button id="btnRackAddShot" class="btn-xs btn-ghost" title="Thêm Shot mới">${ICONS.plus} Add Shot</button>
          ${removeNodeBtn("node_shots")}
        </div>
      </div>
      <div class="node-body">
        <div class="wire-status-strip">
          <span class="wire-pill ${charWired ? "wired" : "unwired"}">ACTOR: ${charWired ? "WIRED" : "UNWIRED"}</span>
          <span class="wire-pill ${bgWired ? "wired" : "unwired"}">BG: ${bgWired ? "WIRED" : "UNWIRED"}</span>
          <span class="wire-pill ${subWired ? "wired" : "unwired"}">SUBTITLES: ${subWired ? "WIRED" : "OFF"}</span>
        </div>
        <div id="shotsRackContainer" class="shots-rack node-scroll ${state.rackLayout}">
          ${shotCardsHtml}
        </div>
      </div>
    </div>
  `;
  }

  // ── NODE 01: TOPIC GENERATOR ──────────────────────────────────────────────
  if (activeSet.has("node_script")) {
  html += `
    <div class="${nodeCardCls("node_script")}" data-nid="node_script" style="left:${p01.x}px; top:${p01.y}px; width:270px;">
      <div class="port port-out script" data-port="topic_out" style="top:120px;" title="Output to Full Script (02)"></div>
      <div class="node-head">
        <div class="node-title-wrap"><span class="node-title">01 // TOPIC GENERATOR</span></div>
        <div class="node-head-actions">
          <button class="btn-xs btn-ghost" id="btnSuggestTopicsNode">Suggest</button>
          ${removeNodeBtn("node_script")}
        </div>
      </div>
      <div class="node-body">
        <div>
          <label class="field-lbl">TOPIC / Ý TƯỞNG</label>
          <textarea id="nPromptTopic" rows="3" class="inp" placeholder="VD: What if... / Vì sao não hay quên? / Mẹo sinh tồn...">${esc(proj.topic)}</textarea>
          <div id="nodeTopicChips" class="topic-chips mt-6 hidden"></div>
        </div>
        <div>
          <label class="field-lbl">CHỦ ĐỀ / THỂ LOẠI (GENRE)</label>
          <select id="nTopicGenre" class="inp inp-sm">
            <option value="mixed" ${(proj.topic_genre || "mixed") === "mixed" ? "selected" : ""}>Mix Đa Dạng (6 thể loại khác nhau)</option>
            <option value="psychology" ${proj.topic_genre === "psychology" ? "selected" : ""}>Tâm lý &amp; Não bộ (Dark Psychology)</option>
            <option value="survival" ${proj.topic_genre === "survival" ? "selected" : ""}>Sinh tồn &amp; Thảm họa (Survival)</option>
            <option value="mystery_horror" ${proj.topic_genre === "mystery_horror" ? "selected" : ""}>Bí ẩn &amp; Kinh dị nhẹ (Mystery)</option>
            <option value="finance_life" ${proj.topic_genre === "finance_life" ? "selected" : ""}>Tài chính &amp; Bẫy đời sống (Money/Work)</option>
            <option value="comedy_daily" ${proj.topic_genre === "comedy_daily" ? "selected" : ""}>Hài hước &amp; Đời thường (Comedy)</option>
            <option value="history_myth" ${proj.topic_genre === "history_myth" ? "selected" : ""}>Lịch sử dị biệt &amp; Giải mã (History)</option>
            <option value="nature_science" ${proj.topic_genre === "nature_science" ? "selected" : ""}>Thiên nhiên &amp; Khoa học lạ (Nature)</option>
            <option value="what_if" ${proj.topic_genre === "what_if" ? "selected" : ""}>Giả tưởng What If (Sci-Fi / Siêu năng lực)</option>
          </select>
        </div>
        <div class="row-2">
          <div>
            <label class="field-lbl">LANGUAGE</label>
            <select id="nPromptLang" class="inp inp-sm">
              <option value="English" ${proj.language === "English" ? "selected" : ""}>English</option>
              <option value="Vietnamese" ${proj.language === "Vietnamese" ? "selected" : ""}>Vietnamese</option>
            </select>
          </div>
          <div>
            <label class="field-lbl">SCENES</label>
            <select id="nPromptCount" class="inp inp-sm">
              ${Array.from(new Set([4, 5, 6, 7, 8, 10, 12, 14, 16, 18, scenes.length, Number(proj.num_scenes || 0)].filter((n) => n >= 3))).sort((a, b) => a - b).map((n) => `<option value="${n}" ${(Number(proj.num_scenes) || scenes.length || 6) === n ? "selected" : ""}>${n} Shots</option>`).join("")}
            </select>
          </div>
        </div>
        <div class="row-between">
          <span class="node-meta">ENGINE: ${esc(proj.model_used || "FREE AI")}</span>
          <span class="node-meta">${Number(proj.num_scenes) && Number(proj.num_scenes) !== scenes.length ? `${scenes.length} -> ${Number(proj.num_scenes)} SCENES` : `${scenes.length} SCENES`}</span>
        </div>
        <button id="btnRunScriptNode" class="btn-primary btn-sm" style="width:100%; justify-content:center;">
          ${esc(tUi("gen_script"))}
        </button>
      </div>
    </div>
  `;
  }

  // ── NODE 01B: CAMERA & MOTION DIRECTOR (BETWEEN TOPIC & FULL SCRIPT) ──────
  if (activeSet.has("node_cam_plan")) {
  const camPlanText = String(proj.camera_plan || "");
  const camPlanCount = (camPlanText.match(/\[S\d+\]/gi) || []).length;
  const planEndNum = Math.max(1, camPlanCount || Number(proj.num_scenes) || scenes.length);
  const isTopicVi = /[àáạảãâầấậẩẫăằắặẳẵèéẹẻẽêềếệểễìíịỉĩòóọỏõôồốộổỗơờớợởỡùúụủũưừứựửữỳýỵỷỹđ]/i.test(String(proj.topic || ""));
  const planLangBadge = isTopicVi ? "VIETNAMESE (TOPIC)" : "ENGLISH (TOPIC)";
  html += `
    <div class="${nodeCardCls("node_cam_plan", "node-story-card")}" data-nid="node_cam_plan" style="left:${pCamPlan.x}px; top:${pCamPlan.y}px; width:330px;">
      <div class="port port-in script"  data-port="topic_plan_in" style="top:130px;" title="From Topic Generator (01)"></div>
      <div class="port port-out script" data-port="plan_to_story" style="top:130px;" title="To Full Script (02)"></div>
      <div class="node-head">
        <div class="node-title-wrap">
          <span class="node-title">01B // KỊCH BẢN GÓC QUAY</span>
        </div>
        <div class="node-head-actions">
          <span class="node-meta">${planLangBadge}</span>
          ${removeNodeBtn("node_cam_plan")}
        </div>
      </div>
      <div class="node-body">
        <div class="wire-status-strip">
          <span class="wire-pill ${topicToPlanWired ? "wired" : "unwired"}">TOPIC: ${topicToPlanWired ? "WIRED" : "MANUAL"}</span>
          <span class="node-meta">S01 → S${String(planEndNum).padStart(2, "0")} MOTION</span>
        </div>
        <textarea id="nCameraPlanDoc" class="script-doc-box" style="min-height:175px;" placeholder="[S01] Toàn cảnh rộng mở bối cảnh + zoom mượt vào...&#10;&#10;[S02] Camera bám theo nhân vật chạy từ trái qua phải...">${esc(camPlanText)}</textarea>
        <div class="row-2">
          <button id="btnGenCamPlan" class="btn-ghost btn-sm" style="justify-content:center;" title="Tự động viết mô tả chuyển động cảnh quay từ đầu tới cuối theo ngôn ngữ đã chọn">${ICONS.sparkles} AI Viết Góc Quay</button>
          <button id="btnApplyCamPlan" class="btn-primary btn-sm" style="justify-content:center;" title="Áp dụng kịch bản góc quay này vào Shots và tạo Full Script (02) + Storyboard (05)">Áp Vào Shots &amp; Tạo Script</button>
        </div>
      </div>
    </div>
  `;
  }

  // ── NODE 02: FULL SCRIPT (READ & EDIT DOCUMENT) ───────────────────────────
  if (activeSet.has("node_story")) {
  const fullScriptText = formatFullScriptDoc(scenes);
  const wordCount = countScriptWords(scenes);
  html += `
    <div class="${nodeCardCls("node_story", "node-story-card")}" data-nid="node_story" style="left:${pStory.x}px; top:${pStory.y}px; width:340px;">
      <div class="port port-in script"  data-port="topic_in" style="top:140px;" title="From Topic Generator (01)"></div>
      <div class="port port-out script" data-port="to_bg"    style="top:65px;"  title="To Background Generator"></div>
      <div class="port port-out script" data-port="to_shots" style="top:135px;" title="To Video Shots"></div>
      <div class="port port-out script" data-port="to_vo"    style="top:215px;" title="To Voiceover TTS"></div>
      <div class="port port-out script" data-port="to_sfx"   style="top:295px;" title="To Theme SFX"></div>
      <div class="node-head">
        <div class="node-title-wrap">
          <span class="node-title">02 // FULL SCRIPT</span>
        </div>
        <div class="node-head-actions">
          <span id="storyMetaBadge" class="node-meta">${scenes.length} SHOTS · ${wordCount}W</span>
          <button id="btnCopyFullScript" class="btn-icon-sq" title="Copy toàn bộ kịch bản" style="width:20px; height:20px;">${ICONS.copy}</button>
          ${removeNodeBtn("node_story")}
        </div>
      </div>
      <div class="node-body">
        <div class="wire-status-strip">
          <span class="wire-pill ${topicWired ? "wired" : "unwired"}">TOPIC: ${topicWired ? "WIRED" : "MANUAL"}</span>
          <span class="node-meta">FORMAT: [S01] + @action: pose</span>
        </div>
        <textarea id="nFullScriptDoc" class="script-doc-box" placeholder="[S01] Mở đầu gây sốc...&#10;@action: Chạy từ trái sang phải rồi nhảy lộn nhào&#10;&#10;[S02] Diễn biến tiếp theo...&#10;@action: Ngồi chống cằm suy tư">${esc(fullScriptText)}</textarea>
        <div class="row-2">
          <button id="btnSyncScriptShots" class="btn-ghost btn-sm" style="justify-content:center;">${esc(tUi("sync_shots"))}</button>
          <button id="btnSyncContextStory" class="btn-ghost btn-sm" style="justify-content:center;" title="Khớp bối cảnh & lớp nước theo lời thoại">Sync Context</button>
        </div>
        <button id="btnStoryToVoice" class="btn-primary btn-sm" style="width:100%; justify-content:center;">${esc(tUi("read_voice"))}</button>
      </div>
    </div>
  `;
  }

  // ── NODE 06: VOICEOVER TTS ───────────────────────────────────────────────
  if (activeSet.has("node_voice")) {
  const voMaxDur = Math.max(1, ...scenes.map((s) => parseFloat(s.duration_s) || 3.5));
  const voRowsHtml = scenes
    .map((sc, i) => {
      const dur = parseFloat(sc.duration_s) || 0;
      const pct = Math.min(100, Math.round((dur / voMaxDur) * 100));
      const isPlaying = state.playingVoSid === sc.id;
      return `
        <div class="vo-row">
          <span class="mono-tag muted">S0${i + 1}</span>
          <div class="vo-bar-track" title="${esc(sc.narration)}">
            <div class="vo-bar-fill" style="width:${sc.audio_file ? pct : 0}%;"></div>
          </div>
          <span class="node-meta" style="text-align:right;">${dur ? dur.toFixed(2) + "s" : "--"}</span>
          <button class="btn-icon-sq btn-play-vo" data-idx="${i}" data-sid="${sc.id}" ${sc.audio_file ? "" : "disabled"} title="Nghe thử" style="width:20px; height:20px;">
            ${isPlaying ? ICONS.stop : ICONS.play}
          </button>
          <button class="btn-icon-sq btn-regen-vo" data-sid="${sc.id}" title="Đọc lại cảnh này" style="width:20px; height:20px;">
            ${ICONS.refresh}
          </button>
        </div>
      `;
    })
    .join("");

  html += `
    <div class="${nodeCardCls("node_voice")}" data-nid="node_voice" style="left:${p05.x}px; top:${p05.y}px; width:340px;">
      <div class="port port-in script" data-port="script_vo_in" style="top:110px;" title="From Full Script (02)"></div>
      <div class="port port-out audio" data-port="vo_out" style="top:100px;" title="To Final Output (09)"></div>
      <div class="port port-out audio" data-port="vo_sub_out" style="top:210px;" title="Timing to Subtitles (07)"></div>
      <div class="node-head">
        <div class="node-title-wrap"><span class="node-title">06 // VOICEOVER TTS</span></div>
        <div class="node-head-actions">
          <button class="btn-xs btn-ghost" id="btnSyncAllVo">Sync All VO</button>
          ${removeNodeBtn("node_voice")}
        </div>
      </div>
      <div class="node-body">
        <div class="wire-status-strip">
          <span class="wire-pill ${scriptToVoWired ? "wired" : "unwired"}">SCRIPT: ${scriptToVoWired ? "WIRED" : "UNWIRED"}</span>
          <span class="wire-pill ${voWired ? "wired" : "unwired"}">OUT: ${voWired ? "TO FINAL" : "DETACHED"}</span>
        </div>
        <div>
          <label class="field-lbl">EDGE TTS VOICE (FREE)</label>
          <select id="nAudioVoice" class="inp inp-sm">${voiceOptsHtml}</select>
        </div>
        <div>
          <label class="field-lbl">SPEECH SPEED</label>
          <div class="pill-strip">
            ${[0.85, 0.95, 1.05, 1.15, 1.25]
              .map((sp) => `<button class="pill-btn vo-speed-pill ${Math.abs((proj.speed || 1.05) - sp) < 0.02 ? "active" : ""}" data-speed="${sp}">${sp.toFixed(2)}x</button>`)
              .join("")}
          </div>
        </div>
        <div class="vo-list node-scroll">${voRowsHtml}</div>
        <button id="btnGenAllVoices" class="btn-primary btn-sm" style="width:100%; justify-content:center;">
          ${ICONS.sfx} Generate All Voices (${scenes.length} Scenes)
        </button>
      </div>
    </div>
  `;
  }

  // ── NODE 07: SUBTITLE STYLER ─────────────────────────────────────────────
  if (activeSet.has("node_sub")) {
  const subColHex = getSubColorHex(sub.color || "white");
  const subFont = sub.font || "Arial Black";
  const subSizePx = Math.round(clampVal(Number(sub.size || 74) * 0.34, 16, 30));
  const subOutPx = Math.max(1, Math.round((Number(sub.outline_width || 6) / 6) * 2.5));
  const curMarginV = Number(sub.margin_v ?? 430);
  const curPosLabel = curMarginV >= 1200 ? "Top" : curMarginV >= 700 ? "Mid" : "Bot";

  html += `
    <div class="${nodeCardCls("node_sub")}" data-nid="node_sub" style="left:${p06.x}px; top:${p06.y}px; width:350px;">
      <div class="port port-in audio" data-port="vo_timing_in" style="top:110px;"></div>
      <div class="port port-out sub" data-port="sub_out" style="top:140px;"></div>
      <div class="node-head">
        <div class="node-title-wrap"><span class="node-title">07 // SUBTITLE STYLER</span></div>
        <div class="node-head-actions">
          <button id="btnBeatTestSub" class="btn-xs btn-ghost">Beat Test</button>
          <input type="checkbox" id="nSubEnabled" class="switch-chk" ${sub.enabled !== false ? "checked" : ""} title="Bật/Tắt phụ đề" />
          ${removeNodeBtn("node_sub")}
        </div>
      </div>
      <div class="node-body">
        <div id="subPreviewBox" class="sub-preview-box ${sub.enabled === false ? "disabled" : ""}">
          <span id="subPreviewText" class="sub-preview-text" style="font-family:'${esc(subFont)}', sans-serif; color:${subColHex}; font-size:${subSizePx}px; -webkit-text-stroke:${subOutPx}px #000000; text-shadow:0 2px 0 #000000;">
            ${esc(getSubtitlePreviewSample())}
          </span>
        </div>
        <div class="row-between">
          <label class="field-lbl" style="margin:0;">COLOR</label>
          <div class="swatch-row">
            ${SUB_COLOR_SWATCHES.map(
              (sw) => `<button class="swatch-sq sub-swatch ${(sub.color || "white").toLowerCase() === sw.id ? "active" : ""}" data-color="${sw.id}" title="${sw.label}" style="background:${sw.hex};"></button>`
            ).join("")}
          </div>
        </div>
        <div class="row-2">
          <div>
            <label class="field-lbl">POSITION</label>
            <div class="seg-group">
              ${SUB_POS_OPTIONS.map(
                (p) => `<button class="seg-btn sub-pos-btn ${curPosLabel === p.label ? "active" : ""}" data-mv="${p.margin_v}">${p.label}</button>`
              ).join("")}
            </div>
          </div>
          <div>
            <label class="field-lbl">WORDS / BEAT</label>
            <div class="seg-group">
              ${[2, 3, 4]
                .map((n) => `<button class="seg-btn sub-chunk-btn ${(sub.words_per_chunk || 3) === n ? "active" : ""}" data-chunk="${n}">${n}w</button>`)
                .join("")}
            </div>
          </div>
        </div>
        <div class="row-2">
          <div>
            <label class="field-lbl">FONT</label>
            <select id="nSubFont" class="inp inp-sm">
              ${subFonts.map((f) => `<option value="${esc(f)}" ${subFont === f ? "selected" : ""}>${esc(f)}</option>`).join("")}
            </select>
          </div>
          <div class="row-between" style="padding-top:14px;">
            <label class="field-lbl" style="margin:0;">UPPERCASE</label>
            <input type="checkbox" id="nSubUpper" class="switch-chk" ${sub.uppercase !== false ? "checked" : ""} />
          </div>
        </div>
        <div class="row-2">
          <div>
            <div class="row-between"><label class="field-lbl" style="margin:0;">SIZE</label><span class="node-meta">${sub.size || 74}</span></div>
            <input id="nSubSize" type="range" min="56" max="96" step="2" value="${sub.size || 74}" class="studio-range" />
          </div>
          <div>
            <div class="row-between"><label class="field-lbl" style="margin:0;">OUTLINE</label><span class="node-meta">${sub.outline_width ?? 6}</span></div>
            <input id="nSubOutline" type="range" min="4" max="10" step="1" value="${sub.outline_width ?? 6}" class="studio-range" />
          </div>
        </div>
      </div>
    </div>
  `;
  }

  // ── NODE 07: THEME SFX & BGM (400, 810) ──────────────────────────────────
  if (activeSet.has("node_sfx")) {
  const sfxRowsHtml = scenes
    .map((sc, sIdx) => {
      const cues = sc.sfx_cues?.length ? sc.sfx_cues : [{ id: `cue_${sIdx}_0`, type: "none", offset_s: 0.0, anchor: "start", volume: 0.45 }];
      const cueRows = cues
        .map((cue, cIdx) => {
          const anchor = cue.anchor || (cue.offset_s > 1.2 ? "end" : cue.offset_s > 0.2 ? "mid" : "start");
          return `
            <div class="sfx-cue-row" data-sidx="${sIdx}" data-cidx="${cIdx}">
              ${cIdx === 0 ? `<span class="mono-tag muted" style="width:26px;">S0${sIdx + 1}</span>` : `<span style="width:26px;"></span>`}
              <span class="muted" style="display:flex;">${ICONS.sfx}</span>
              <select class="inp inp-sm sfx-type-sel" data-sidx="${sIdx}" data-cidx="${cIdx}">
                ${sfxOptsHtml(cue.type || "none")}
              </select>
              <div class="seg-group" style="width:94px; flex-shrink:0;">
                <button class="seg-btn sfx-anchor-btn ${anchor === "start" ? "active" : ""}" data-sidx="${sIdx}" data-cidx="${cIdx}" data-anchor="start">@0s</button>
                <button class="seg-btn sfx-anchor-btn ${anchor === "mid" ? "active" : ""}" data-sidx="${sIdx}" data-cidx="${cIdx}" data-anchor="mid">Mid</button>
                <button class="seg-btn sfx-anchor-btn ${anchor === "end" ? "active" : ""}" data-sidx="${sIdx}" data-cidx="${cIdx}" data-anchor="end">End</button>
              </div>
              <button class="btn-icon-sq btn-play-sfx" data-sfx="${esc(cue.type)}" title="Nghe SFX" style="width:20px; height:20px;">${ICONS.play}</button>
              ${
                cIdx === 0
                  ? `<button class="btn-icon-sq btn-add-sfx-cue" data-sidx="${sIdx}" title="Thêm SFX vào cảnh này" style="width:20px; height:20px;">${ICONS.plus}</button>`
                  : `<button class="btn-icon-sq btn-del-sfx-cue" data-sidx="${sIdx}" data-cidx="${cIdx}" title="Xóa SFX này" style="width:20px; height:20px;">${ICONS.x}</button>`
              }
            </div>
          `;
        })
        .join("");
      return `<div class="sfx-shot-group">${cueRows}</div>`;
    })
    .join("");

  html += `
    <div class="${nodeCardCls("node_sfx")}" data-nid="node_sfx" style="left:${p07.x}px; top:${p07.y}px; width:340px;">
      <div class="port port-in script" data-port="script_sfx_in" style="top:120px;"></div>
      <div class="port port-out sfx" data-port="sfx_out" style="top:160px;"></div>
      <div class="node-head">
        <div class="node-title-wrap"><span class="node-title">08 // THEME SFX &amp; BGM</span></div>
        <div class="node-head-actions">
          <input type="checkbox" id="nSfxEnabled" class="switch-chk" ${proj.sfx_enabled !== false ? "checked" : ""} title="Bật/Tắt SFX" />
          ${removeNodeBtn("node_sfx")}
        </div>
      </div>
      <div class="node-body">
        <button id="btnAutoMatchSfx" class="btn-ghost btn-sm" style="width:100%; justify-content:center;">
          ${ICONS.sparkles} Auto-Match Theme SFX
        </button>
        <div class="sfx-list node-scroll">${sfxRowsHtml}</div>
        <div>
          <label class="field-lbl">BACKGROUND MUSIC (MP3/WAV)</label>
          <div id="nBgmDrop" class="drop-mini">
            <input type="file" id="nBgmInp" accept=".mp3,.wav,.m4a" hidden />
            <span style="overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${proj.bgm_file ? esc(proj.bgm_name || proj.bgm_file) : "Drop BGM or click to attach"}</span>
            ${proj.bgm_file ? `<button id="nBgmDel" class="btn-icon-sq" style="width:18px; height:18px;">${ICONS.x}</button>` : ""}
          </div>
        </div>
          <div class="row-2">
            <div>
              <div class="row-between"><label class="field-lbl" style="margin:0;">SFX GAIN</label><span class="node-meta">${Math.round((proj.sfx_master_volume ?? 0.40) * 100)}%</span></div>
              <input id="nSfxGain" type="range" min="0" max="1" step="0.05" value="${proj.sfx_master_volume ?? 0.40}" class="studio-range" />
            </div>
            <div>
              <div class="row-between"><label class="field-lbl" style="margin:0;">BGM GAIN</label><span class="node-meta">${Math.round((proj.bgm_volume ?? 0.14) * 100)}%</span></div>
              <input id="nBgmGain" type="range" min="0" max="0.6" step="0.02" value="${proj.bgm_volume ?? 0.14}" class="studio-range" />
            </div>
          </div>
          <div>
            <div class="row-between"><label class="field-lbl" style="margin:0;">WORLD AMBIENCE GAIN</label><span class="node-meta">${Math.round((proj.ambience_volume ?? 0.18) * 100)}%</span></div>
            <input id="nAmbGain" type="range" min="0" max="0.5" step="0.02" value="${proj.ambience_volume ?? 0.18}" class="studio-range" />
          </div>
      </div>
    </div>
  `;
  }

  // ── NODE 09: FINAL VIDEO OUTPUT ───────────────────────────────────────────
  if (activeSet.has("node_output")) {
  const outUrl = proj.final_video ? `/projects/${proj.id}/${proj.final_video}?v=${encodeURIComponent(proj.updated_at || Date.now())}` : "";
  html += `
    <div class="${nodeCardCls("node_output")}" data-nid="node_output" style="left:${p08.x}px; top:${p08.y}px; width:310px;">
      <div class="port port-in video" data-port="in_video" style="top:90px;" title="Video Layer (05)"></div>
      <div class="port port-in audio" data-port="in_voice" style="top:200px;" title="Voiceover Layer (06)"></div>
      <div class="port port-in sub"   data-port="in_sub"   style="top:310px;" title="Subtitles ASS (07)"></div>
      <div class="port port-in sfx"   data-port="in_sfx"   style="top:420px;" title="SFX + BGM Bed (08)"></div>
      <div class="node-head">
        <div class="node-title-wrap"><span class="node-title">09 // FINAL VIDEO OUTPUT</span></div>
        <div class="node-head-actions">
          <span class="node-meta">1080x1920</span>
          ${removeNodeBtn("node_output")}
        </div>
      </div>
      <div class="node-body">
        <div class="wire-status-strip">
          <span class="wire-pill ${vidWired ? "wired" : "unwired"}">VID</span>
          <span class="wire-pill ${voWired ? "wired" : "unwired"}">VO</span>
          <span class="wire-pill ${charWired ? "wired" : "unwired"}">CHAR</span>
          <span class="wire-pill ${bgWired ? "wired" : "unwired"}">BG</span>
          <span class="wire-pill ${subWired ? "wired" : "unwired"}">SUB</span>
          <span class="wire-pill ${sfxWired ? "wired" : "unwired"}">SFX</span>
        </div>
        <div class="output-video-box">
          ${
            outUrl
              ? `<video src="${outUrl}" controls playsinline loop></video>`
              : `<div class="shot-placeholder">WAITING FOR RENDER<br/>Merge Video (05) + Voice (06) + Sub (07) + SFX (08)</div>`
          }
        </div>
        <button id="btnRenderNode" class="btn-primary btn-sm" style="width:100%; justify-content:center;">
          ${ICONS.film} Render 1080x1920 MP4
        </button>
        ${
          outUrl
            ? `<a id="btnDownloadVideo" href="${outUrl}" download="${esc(buildSafeVideoFilename(proj))}" class="btn-ghost btn-sm" style="width:100%; justify-content:center;">${ICONS.download} Download MP4</a>`
            : `<button class="btn-ghost btn-sm" disabled style="width:100%; justify-content:center;">Not Rendered Yet</button>`
        }
        <button id="btnGenShortsTitle" class="btn-ghost btn-sm" style="width:100%; justify-content:center; border-color:#3b496b;" title="Tạo 3 tiêu đề viral + hashtag cho video Short">
          ${ICONS.sparkles} Gen Title Shorts
        </button>
        <div id="shortsTitlePanel" class="${proj.shorts_meta?.titles?.length ? "" : "hidden"}" style="display:flex; flex-direction:column; gap:5px; margin-top:2px; background:#0d111c; border:1px solid #25304a; border-radius:8px; padding:8px;">
          <div style="font-size:10px; font-weight:700; letter-spacing:0.05em; color:#94a3b8;">VIRAL SHORTS TITLES · ${esc(String(proj.language || "English").toUpperCase())}</div>
          ${(proj.shorts_meta?.titles || []).map((t, ti) => `
            <div style="display:flex; align-items:center; gap:4px; background:#141a29; border:1px solid #222c44; border-radius:6px; padding:4px 6px;">
              <span style="flex:1; font-size:11px; color:#e2e8f0; line-height:1.3;">${ti + 1}. ${esc(t)}</span>
              <button class="btn-icon-sq copy-shorts-title-btn" data-title="${esc(t)}" title="Copy title" style="width:20px; height:20px; flex-shrink:0;">${ICONS.copy}</button>
            </div>
          `).join("")}
          ${proj.shorts_meta?.description ? `
            <div style="display:flex; align-items:flex-start; gap:4px; background:#111623; border:1px solid #1e263b; border-radius:6px; padding:5px 6px; margin-top:2px;">
              <span style="flex:1; font-size:10px; color:#94a3b8; line-height:1.35;">${esc(proj.shorts_meta.description)}</span>
              <button id="btnCopyShortsDesc" class="btn-icon-sq" title="Copy caption &amp; hashtags" style="width:20px; height:20px; flex-shrink:0;">${ICONS.copy}</button>
            </div>
          ` : ""}
        </div>
      </div>
    </div>
  `;
  }

  // ── CUSTOM SPAWNED WORKFLOW NODES (MULTI-INSTANCE) ───────────────────────
  (proj.custom_nodes || []).forEach((cn) => {
    if (!cn || !cn.id) return;
    const cid = cn.id;
    const baseType = cn.baseType || "node_script";
    const cPos = getNodePos(cid);
    const d = cn.data || {};
    const charOpts = getCharacterOptions();
    const charCat = getCharacterCatalog();

    if (baseType === "node_char_prompt") {
      const pObj = d.parts && typeof d.parts === "object" ? d.parts : {};
      const pChips = Object.entries(pObj)
        .filter(([, v]) => v && v !== "none")
        .map(([k, v]) => `<span style="background:#0f172a; border:1px solid #27272a; border-radius:4px; padding:2px 6px; font-size:9px; color:#a1a1aa;">${esc(k)}: <b style="color:#e4e4e7;">${esc(v)}</b></span>`)
        .join("");
      html += `
      <div class="${nodeCardCls(cid, "custom-node-card")}" data-nid="${esc(cid)}" data-basetype="node_char_prompt" style="left:${cPos.x}px; top:${cPos.y}px; width:336px;">
        <div class="port port-in char" data-port="custom_in" style="top:160px;" title="Input bất kỳ"></div>
        <div class="port port-out char" data-port="char_prompt_out" style="top:160px;" title="Nối tới Character Actor"></div>
        <div class="node-head">
          <div class="node-title-wrap"><span class="node-title">${esc(cn.title || cid)}</span></div>
          <div class="node-head-actions">
            <span class="node-meta">PROMPT AI</span>
            ${removeNodeBtn(cid)}
          </div>
        </div>
        <div class="node-body">
          <div>
            <label class="field-lbl">Ý TƯỞNG NHÂN VẬT / QUÁI THÚ / THẦN THOẠI</label>
            <textarea class="inp cn-char-prompt-txt" data-cid="${esc(cid)}" rows="2" placeholder="VD: Tạo cho tôi một con rồng châu Á, hoặc Sói tuyết...">${esc(d.prompt || "")}</textarea>
          </div>
          <button class="btn-primary btn-sm cn-gen-char-btn" data-cid="${esc(cid)}" style="width:100%; justify-content:center;">${ICONS.sparkles} AI Phân Tích &amp; Vẽ 2D Vector</button>
          <div>
            <label class="field-lbl">MÔ TẢ CHI TIẾT 2D VECTOR (AI TRẢ VỀ)</label>
            <textarea class="script-doc-box cn-char-vector-desc" data-cid="${esc(cid)}" style="min-height:178px; font-size:11px; line-height:1.45;" placeholder="AI sẽ viết lại mô tả chi tiết cấu trúc 2D Vector để ghép các bộ phận thành 1 nhân vật hoàn chỉnh...">${esc(d.vector_description || "")}</textarea>
          </div>
          ${pChips ? `<div style="display:flex; flex-wrap:wrap; gap:4px;">${pChips}</div>` : ""}
          ${renderOnlineVectorLibHtml(d.onlineQuery, d.onlineAssets, cid)}
        </div>
      </div>`;
    } else if (baseType === "node_char") {
      const curFacing = String(d.facing || "front").toLowerCase();
      const cnCat = getCharacterCatalog();
      const cnSpecies = String(d.species || "dragon").toLowerCase();
      const cnArch = String(d.archetype || "beast").toLowerCase();
      html += `
      <div class="${nodeCardCls(cid, "custom-node-card")}" data-nid="${esc(cid)}" data-basetype="node_char" style="left:${cPos.x}px; top:${cPos.y}px; width:292px;">
        <div class="port port-in char" data-port="char_prompt_in" style="top:140px;" title="From Character Prompt"></div>
        <div class="port port-out char" data-port="char_out" style="top:140px;" title="To Shots / Output"></div>
        <div class="node-head">
          <div class="node-title-wrap" style="min-width:0; overflow:hidden;"><span class="node-title" style="overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${esc(cn.title || cid)}</span></div>
          <div class="node-head-actions" style="flex-shrink:0;">
            <span class="node-meta" style="max-width:78px; overflow:hidden; text-overflow:ellipsis; white-space:nowrap;">${esc((d.species || "dragon").toUpperCase())}</span>
            ${removeNodeBtn(cid)}
          </div>
        </div>
        <div class="node-body">
          <div class="actor-stage-wrap">
            <canvas class="actor-stage-canvas custom-actor-canvas" data-cid="${esc(cid)}"></canvas>
          </div>
          <div style="display:grid; grid-template-columns:repeat(5,1fr); gap:3px;">
            ${[["front","Thẳng"],["side_left","N.Trái"],["side_right","N.Phải"],["back_ots","Sau lưng"],["silhouette","Bóng"]].map(([fk, flbl]) => `
              <button class="btn-xs cn-facing-btn ${curFacing === fk ? "btn-primary" : "btn-ghost"}" data-cid="${esc(cid)}" data-facing="${fk}" style="padding:4px 2px; font-size:10px; justify-content:center;">${flbl}</button>
            `).join("")}
          </div>
          <div>
            <label class="field-lbl">PREVIEW ACTION</label>
            <select class="inp inp-sm cn-anim-sel" data-cid="${esc(cid)}">${animOptsHtml(d.anim || state.actorAnim)}</select>
          </div>
          ${cnSpecies !== "human" || cnArch !== "stickman" ? renderModularPartsHtml(d, cnCat, cid) : `
          <div>
            <label class="field-lbl">DÁNG NGƯỜI (BODY STATE)</label>
            <select class="inp inp-sm cn-bodystate-sel" data-cid="${esc(cid)}">
              ${[["normal","Chuẩn cân đối"],["bloated_2x","Béo phì / Mập 2x"],["withered_thin","Gầy gò / Hốc hác"],["frozen_solid","Đóng băng"]].map(([bk, bv]) => `<option value="${bk}" ${(d.body_state || "normal") === bk ? "selected" : ""}>${bv}</option>`).join("")}
            </select>
          </div>`}
          <div class="row-2">
            <button class="btn-ghost btn-sm cn-apply-main-char" data-cid="${esc(cid)}" style="justify-content:center;" title="Đưa nhân vật này làm Actor chính của video">Làm Actor Chính</button>
            <select class="inp inp-sm cn-assign-shot-sel" data-cid="${esc(cid)}" title="Gắn nhân vật này riêng cho 1 Shot">
              <option value="">+ Gắn vào Shot...</option>
              ${scenes.map((sc, sIdx) => `<option value="${sIdx}">Shot ${String(sIdx + 1).padStart(2, "0")}</option>`).join("")}
            </select>
          </div>
        </div>
      </div>`;
    } else {
      const catColorCls = baseType === "node_bg" ? "bg" : baseType === "node_voice" ? "audio" : baseType === "node_sub" ? "sub" : baseType === "node_sfx" ? "sfx" : baseType === "node_shots" || baseType === "node_output" ? "video" : "script";
      html += `
      <div class="${nodeCardCls(cid, "custom-node-card")}" data-nid="${esc(cid)}" data-basetype="${esc(baseType)}" style="left:${cPos.x}px; top:${cPos.y}px; width:260px;">
        <div class="port port-in ${catColorCls}" data-port="custom_in" style="top:110px;"></div>
        <div class="port port-out ${catColorCls}" data-port="custom_out" style="top:110px;"></div>
        <div class="node-head">
          <div class="node-title-wrap"><span class="node-title">${esc(cn.title || cid)}</span></div>
          <div class="node-head-actions">
            <span class="node-meta">WORKFLOW</span>
            ${removeNodeBtn(cid)}
          </div>
        </div>
        <div class="node-body">
          <label class="field-lbl">GHI CHÚ / PROMPT NHÁNH</label>
          <textarea class="inp cn-generic-prompt" data-cid="${esc(cid)}" rows="3" placeholder="Nhập prompt, ghi chú hoặc dữ liệu cho node này rồi kéo dây nối tùy ý...">${esc(d.prompt || d.note || "")}</textarea>
        </div>
      </div>`;
    }
  });

  layer.innerHTML = html;
  initCanvasPreviews();
  bindNodeEvents();
  scheduleDrawWires();
  setTimeout(scheduleDrawWires, 80);
}

function clampVal(v, lo, hi) {
  return v < lo ? lo : v > hi ? hi : v;
}

// ══════════════════════════════════════════════════════════════════════════════
// 5. REGISTER CLIENT-SIDE 60FPS PREVIEWS (NODE 02 & NODE 04)
// ══════════════════════════════════════════════════════════════════════════════

function initCanvasPreviews() {
  if (!window.StickmanPreview || !state.project) return;

  const actorCanvas = $("actorStageCanvas");
  if (actorCanvas) {
    window.StickmanPreview.register(
      actorCanvas,
      () => ({
        mode: "actor_stage",
        logicalWidth: 240,
        logicalHeight: 240,
        anim: state.actorAnim,
        character: state.project?.character || {},
        playing: state.actorPlaying,
      }),
      0.7
    );
  }

  document.querySelectorAll(".custom-actor-canvas").forEach((canvas) => {
    const cid = canvas.dataset.cid;
    window.StickmanPreview.register(
      canvas,
      () => {
        const cn = (state.project?.custom_nodes || []).find((x) => x.id === cid);
        return {
          mode: "actor_stage",
          logicalWidth: 240,
          logicalHeight: 240,
          anim: cn?.data?.anim || state.actorAnim,
          character: cn?.data || {},
          playing: cn?.data?.playing !== false,
        };
      },
      0.7
    );
  });

  const charPromptWired = hasTypeConnection("node_char_prompt", "node_char");
  const charWired = isAnyCharWired();
  const bgWired = hasTypeConnection("node_bg", "node_shots") || hasTypeConnection("node_bg", "node_output");

  document.querySelectorAll(".shot-preview-canvas").forEach((canvas) => {
    const idx = parseInt(canvas.dataset.idx, 10);
    window.StickmanPreview.register(
      canvas,
      () => {
        const sc = state.project?.scenes?.[idx];
        return buildShotPreviewSpec(sc, idx, 180, 320, state.rackLiveAll || state.hoveredShotIdx === idx, charWired, bgWired);
      },
      0.7
    );
  });
}

function buildShotPreviewSpec(sc, idx, logicalWidth, logicalHeight, playing, charWiredOverride, bgWiredOverride) {
  if (!sc) return null;
  const charWired = charWiredOverride != null ? charWiredOverride : isAnyCharWired();
  const bgWired = bgWiredOverride != null ? bgWiredOverride : (hasTypeConnection("node_bg", "node_shots") || hasTypeConnection("node_bg", "node_output"));
  return {
    mode: "shot",
    logicalWidth,
    logicalHeight,
    world_theme: bgWired ? (sc.world_theme || "city_street") : "studio_dark",
    world_physics: sc.world_physics || "normal",
    shot_type: sc.shot_type || "medium",
    camera_motion: sc.camera_motion || "zoom_in",
    camera_fx: sc.camera_fx || "auto",
    transition_in: sc.transition_in || "cut_clean",
    transition_out: sc.transition_out || state.project?.scenes?.[idx + 1]?.transition_in || "cut_clean",
    actor_mode: sc.actor_mode || "auto",
    scene_props: sc.scene_props || [],
    fg_container: sc.fg_container || "auto",
    water_level: sc.water_level || "auto",
    liquid_style: sc.liquid_style || "auto",
    visual_callout: sc.visual_callout || "auto",
    body_state: sc.body_state || "normal",
    eye_state: sc.eye_state || "",
    phone_glow: !!sc.phone_glow,
    rig_attachments: sc.rig_attachments || {},
    story_fx: sc.story_fx || [],
    lighting_mood: sc.lighting_mood || "auto",
    facing: sc.facing || "auto",
    title: sc.title || "",
    narration: sc.narration || "",
    stickman_anim: charWired ? (sc.stickman_anim || "idle_breathe") : "none",
    stickman_x: sc.stickman_x ?? 0.5,
    stickman_y: sc.stickman_y ?? 0.67,
    stickman_end_x: sc.stickman_end_x ?? sc.stickman_x ?? 0.5,
    stickman_end_y: sc.stickman_end_y ?? sc.stickman_y ?? 0.67,
    stickman_scale: sc.stickman_scale ?? state.project?.character?.scale ?? 1.05,
    duration_s: sc.duration_s || 4.0,
    bg_mode: bgWired ? (sc.bg_mode || "vector_2d") : "none",
    bg_url: bgWired ? getSceneBgUrl(sc) : null,
    animated_assets: bgWired && sc.bg_mode !== "uploaded_video" ? (sc.animated_assets || []) : [],
    character: getEffectiveWiredCharacter(),
    character_override: sc.character_override || null,
    playing: !!playing,
  };
}

// ══════════════════════════════════════════════════════════════════════════════
// 6. NODE EVENTS, INSPECTOR & PIPELINE ACTIONS
// ══════════════════════════════════════════════════════════════════════════════

function refreshSubPreview() {
  const box = $("subPreviewBox");
  const txt = $("subPreviewText");
  if (!box || !txt || !state.project) return;
  const sub = state.project.subtitle_style || {};
  box.classList.toggle("disabled", sub.enabled === false);
  txt.textContent = getSubtitlePreviewSample();
  txt.style.fontFamily = `'${sub.font || "Arial Black"}', sans-serif`;
  txt.style.color = getSubColorHex(sub.color || "white");
  txt.style.fontSize = `${Math.round(clampVal(Number(sub.size || 74) * 0.34, 16, 30))}px`;
  const strokePx = Math.max(1, Math.round((Number(sub.outline_width ?? 6) / 6) * 2.5));
  txt.style.webkitTextStroke = `${strokePx}px #000000`;
}

function bindNodeEvents() {
  // Node selection, hover highlight, remove, and drag
  document.querySelectorAll(".node-card").forEach((card) => {
    const nid = card.dataset.nid;
    const head = card.querySelector(".node-head");

    card.addEventListener("mouseenter", () => {
      state.hoveredNodeId = nid;
    });
    card.addEventListener("mouseleave", () => {
      if (state.hoveredNodeId === nid) {
        state.hoveredNodeId = null;
      }
    });
    const startNodeDrag = (e) => {
      if (state.toolMode === "pan" || state.spaceHeld || e.button !== 0 || e.shiftKey) return;
      e.stopPropagation();
      const startX = e.clientX, startY = e.clientY;
      const origX = parseFloat(card.style.left) || 0;
      const origY = parseFloat(card.style.top) || 0;
      let moved = false;

      const onMove = (me) => {
        if (!moved && Math.hypot(me.clientX - startX, me.clientY - startY) < 3) return;
        moved = true;
        const nx = origX + (me.clientX - startX) / state.zoom;
        const ny = origY + (me.clientY - startY) / state.zoom;
        card.style.left = `${nx}px`;
        card.style.top = `${ny}px`;
        setNodePos(nid, nx, ny);
        scheduleDrawWires();
      };
      const onUp = () => {
        window.removeEventListener("mousemove", onMove);
        window.removeEventListener("mouseup", onUp);
        window.removeEventListener("blur", onUp);
        if (moved) scheduleSaveProject();
      };
      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
      window.addEventListener("blur", onUp);
    };

    card.addEventListener("mousedown", (e) => {
      if (e.target.closest(".port, .btn-remove-node")) return;
      document.querySelectorAll(".node-card").forEach((c) => c.classList.remove("selected"));
      card.classList.add("selected");
      state.selectedNodeId = nid;
      state.selectedEdgeId = null;
      scheduleDrawWires();
      if (!e.target.closest("button, a, input, select, textarea, canvas, .shot-card, .node-scroll, .script-list, .node-head")) {
        startNodeDrag(e);
      }
    });

    head.addEventListener("mousedown", (e) => {
      if (e.target.closest("button, input, select")) return;
      startNodeDrag(e);
    });
  });

  document.querySelectorAll(".btn-remove-node").forEach((btn) => {
    btn.addEventListener("click", (e) => {
      e.stopPropagation();
      removeNodeFromCanvas(btn.dataset.nid);
    });
  });

  // Interactive Bezier Wire Dragging + Auto Pipeline Direction Normalization
  const getPortKind = (el) => {
    for (const k of ["script", "char", "bg", "video", "audio", "sub", "sfx"]) {
      if (el?.classList?.contains(k)) return k;
    }
    return "data";
  };

  const resolveSemanticEdge = (fn, fpHint, tn, tpHint, colorHint, fa = null, ta = null) => {
    const fCard = document.querySelector(`.node-card[data-nid="${fn}"]`);
    const tCard = document.querySelector(`.node-card[data-nid="${tn}"]`);
    let fromPort = fpHint || fCard?.querySelector(".port-out")?.dataset?.port || "any_out";
    let toPort = tpHint || null;
    let color = colorHint || getPortColor(fCard?.querySelector(`.port-out[data-port="${fromPort}"]`));

    if (!toPort && tCard) {
      const fPortEl = fCard?.querySelector(`.port-out[data-port="${fromPort}"]`);
      const fKind = getPortKind(fPortEl);
      const tIns = Array.from(tCard.querySelectorAll(".port-in"));
      const matchedIn = tIns.find((ip) => getPortKind(ip) === fKind) || tIns[0];
      toPort = matchedIn?.dataset?.port || "any_in";
    }
    return orientEdgeByPipeline(fn, fromPort, tn, toPort || "any_in", color, fa, ta, state.project);
  };

  const startWireDrag = ({ mode, startNode, startPort, startColor, startAnchor, clientX, clientY }) => {
    const startCard = document.querySelector(`.node-card[data-nid="${startNode}"]`);
    const pStart = getEdgeEndpointWorldXY(startNode, startPort, startAnchor);
    if (!pStart || !startCard) return;

    const validPorts = Array.from(document.querySelectorAll(".port-out, .port-in")).filter(
      (p) => p.closest(".node-card")?.dataset.nid !== startNode
    );
    validPorts.forEach((p) => p.classList.add("port-target-valid"));

    const previewWire = $("previewWire");
    if (previewWire) {
      previewWire.setAttribute("stroke", startColor || "#71717a");
      previewWire.classList.remove("hidden");
    }

    let hoveredPort = null;
    let hoveredCard = null;

    const findDropTarget = (cx, cy) => {
      const el = document.elementFromPoint(cx, cy);
      const directPort = el?.closest?.(".port-out, .port-in");
      if (directPort && directPort.closest(".node-card")?.dataset.nid !== startNode) {
        return { port: directPort, card: directPort.closest(".node-card") };
      }
      let bestPort = null;
      let bestDist = 20;
      validPorts.forEach((ip) => {
        const r = ip.getBoundingClientRect();
        const dist = Math.hypot(cx - (r.left + r.width / 2), cy - (r.top + r.height / 2));
        if (dist < bestDist) {
          bestDist = dist;
          bestPort = ip;
        }
      });
      if (bestPort) return { port: bestPort, card: bestPort.closest(".node-card") };

      const directCard = el?.closest?.(".node-card");
      if (directCard && directCard.dataset.nid !== startNode) {
        return { port: null, card: directCard };
      }
      let magCard = null;
      let magDist = 28;
      document.querySelectorAll(".node-card").forEach((c) => {
        if (c.dataset.nid === startNode) return;
        const r = c.getBoundingClientRect();
        const dx = Math.max(r.left - cx, 0, cx - r.right);
        const dy = Math.max(r.top - cy, 0, cy - r.bottom);
        const d = Math.hypot(dx, dy);
        if (d <= magDist) {
          magDist = d;
          magCard = c;
        }
      });
      if (magCard) return { port: null, card: magCard };
      return { port: null, card: null };
    };

    const onMove = (me) => {
      const vpRect = $("canvasViewport").getBoundingClientRect();
      let targetXY = {
        x: (me.clientX - vpRect.left - state.panX) / state.zoom,
        y: (me.clientY - vpRect.top - state.panY) / state.zoom,
        side: null,
      };
      const { port: candPort, card: candCard } = findDropTarget(me.clientX, me.clientY);
      if (hoveredPort && hoveredPort !== candPort) hoveredPort.classList.remove("port-hover");
      if (hoveredCard && hoveredCard !== candCard) hoveredCard.classList.remove("wire-drop-target");
      hoveredPort = candPort;
      hoveredCard = candCard;
      if (hoveredPort) {
        hoveredPort.classList.add("port-hover");
        const snapped = getPortWorldXY(hoveredCard.dataset.nid, hoveredPort.dataset.port);
        if (snapped) targetXY = { ...snapped, side: hoveredPort.classList.contains("port-out") ? "right" : "left" };
      } else if (hoveredCard) {
        hoveredCard.classList.add("wire-drop-target");
        const bord = clientToCardBorderAnchor(hoveredCard, me.clientX, me.clientY);
        const snapped = getEdgeEndpointWorldXY(hoveredCard.dataset.nid, null, bord);
        if (snapped) targetXY = snapped;
      }
      const pw = $("previewWire");
      if (pw) {
        const pA = mode === "in" ? targetXY : pStart;
        const pB = mode === "in" ? pStart : targetXY;
        pw.setAttribute("d", bezierPathD(pA, pB, pA.side || startAnchor?.side || "right", pB.side || "left"));
      }
    };

    const onUp = (ue) => {
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
      window.removeEventListener("blur", onUp);
      validPorts.forEach((ip) => ip.classList.remove("port-target-valid", "port-hover"));
      document.querySelectorAll(".node-card.wire-drop-target").forEach((c) => c.classList.remove("wire-drop-target"));
      const pw = $("previewWire");
      if (pw) {
        pw.classList.add("hidden");
        pw.setAttribute("d", "");
      }

      const { port: dropPort, card: dropCard } = findDropTarget(ue.clientX, ue.clientY);
      if (!dropCard || !state.project) return;
      const otherNode = dropCard.dataset.nid;
      if (!otherNode || otherNode === startNode) return;

      const dropAnchor = dropPort ? null : clientToCardBorderAnchor(dropCard, ue.clientX, ue.clientY);
      const spec = mode === "in"
        ? resolveSemanticEdge(otherNode, dropPort?.dataset?.port, startNode, startPort, dropPort ? getPortColor(dropPort) : startColor, dropAnchor, startAnchor)
        : resolveSemanticEdge(startNode, startPort, otherNode, dropPort?.dataset?.port, startColor, startAnchor, dropAnchor);

      const finalFromAnchor = spec.wasReversed ? null : spec.fromAnchor;
      const finalToAnchor = spec.wasReversed ? null : spec.toAnchor;

      if (!Array.isArray(state.project.edges)) state.project.edges = [];
      const existing = state.project.edges.find(
        (ed) =>
          (ed.fromNode || ed.from) === spec.fromNode &&
          ed.fromPort === spec.fromPort &&
          (ed.toNode || ed.to) === spec.toNode &&
          ed.toPort === spec.toPort
      );
      if (existing) {
        if (finalFromAnchor) existing.fromAnchor = finalFromAnchor; else delete existing.fromAnchor;
        if (finalToAnchor) existing.toAnchor = finalToAnchor; else delete existing.toAnchor;
        state.selectedEdgeId = existing.id;
      } else {
        const newEdge = {
          id: `edge_${Date.now()}_${Math.random().toString(36).slice(2, 6)}`,
          fromNode: spec.fromNode,
          fromPort: spec.fromPort,
          toNode: spec.toNode,
          toPort: spec.toPort,
          color: spec.color,
          ...(finalFromAnchor ? { fromAnchor: finalFromAnchor } : {}),
          ...(finalToAnchor ? { toAnchor: finalToAnchor } : {}),
          ...(spec.dashed || spec.fromPort === "vo_sub_out" ? { dashed: true } : {}),
        };
        state.project.edges.push(newEdge);
        state.selectedEdgeId = newEdge.id;
      }
      propagateWireOnConnect(spec.fromNode, spec.toNode);
      renderGraph();
      scheduleSaveProject();
    };

    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
    window.addEventListener("blur", onUp);
  };

  document.querySelectorAll(".port-out").forEach((outPort) => {
    outPort.addEventListener("mousedown", (e) => {
      e.stopPropagation();
      e.preventDefault();
      const fromCard = outPort.closest(".node-card");
      if (!fromCard) return;
      startWireDrag({
        mode: "out",
        startNode: fromCard.dataset.nid,
        startPort: outPort.dataset.port,
        startColor: getPortColor(outPort),
        startAnchor: null,
        clientX: e.clientX,
        clientY: e.clientY,
      });
    });
  });

  document.querySelectorAll(".port-in").forEach((inPort) => {
    inPort.addEventListener("mousedown", (e) => {
      e.stopPropagation();
      e.preventDefault();
      const toCard = inPort.closest(".node-card");
      if (!toCard) return;
      startWireDrag({
        mode: "in",
        startNode: toCard.dataset.nid,
        startPort: inPort.dataset.port,
        startColor: getPortColor(inPort),
        startAnchor: null,
        clientX: e.clientX,
        clientY: e.clientY,
      });
    });
  });

  // Allow Shift+Drag from anywhere on a node card to draw a wire without fighting normal node dragging
  document.querySelectorAll(".node-card").forEach((card) => {
    card.addEventListener("mousedown", (e) => {
      if (!e.shiftKey || e.target.closest(".port, button, input, select, textarea, .btn-remove-node")) return;
      e.stopPropagation();
      e.preventDefault();
      const nid = card.dataset.nid;
      const anchor = clientToCardBorderAnchor(card, e.clientX, e.clientY);
      const outEl = card.querySelector(".port-out");
      const inEl = card.querySelector(".port-in");
      const preferIn = anchor.side === "left" && !outEl && inEl;
      startWireDrag({
        mode: preferIn ? "in" : "out",
        startNode: nid,
        startPort: preferIn ? inEl.dataset.port : (outEl?.dataset?.port || "any_out"),
        startColor: preferIn ? getPortColor(inEl) : getPortColor(outEl),
        startAnchor: anchor,
        clientX: e.clientX,
        clientY: e.clientY,
      });
    });
  });

  // Custom Spawned Workflow Nodes Event Handlers
  const propagateCharToWiredActors = (srcNodeId, charSpec) => {
    const edges = state.project?.edges || [];
    const downstreamIds = edges
      .filter((e) => (e.fromNode || e.from) === srcNodeId)
      .map((e) => e.toNode || e.to);
    downstreamIds.forEach((tid) => {
      if (tid === "node_char" && state.project.character) {
        Object.assign(state.project.character, charSpec);
      } else {
        const targetCn = (state.project.custom_nodes || []).find((c) => c.id === tid && c.baseType === "node_char");
        if (targetCn) {
          targetCn.data = Object.assign({}, targetCn.data || {}, charSpec);
        }
      }
    });
    syncWiredCharToProject();
  };

  document.querySelectorAll(".cn-char-vector-desc").forEach((ta) => {
    ta.addEventListener("input", (e) => {
      const cn = (state.project?.custom_nodes || []).find((c) => c.id === ta.dataset.cid);
      if (!cn) return;
      cn.data.vector_description = e.target.value;
      scheduleSaveProject();
    });
  });
  document.querySelectorAll(".cn-char-prompt-txt").forEach((ta) => {
    ta.addEventListener("input", (e) => {
      const cn = (state.project?.custom_nodes || []).find((c) => c.id === ta.dataset.cid);
      if (!cn) return;
      cn.data.prompt = e.target.value;
      scheduleSaveProject();
    });
  });
  document.querySelectorAll(".cn-char-mode").forEach((sel) => {
    sel.addEventListener("change", (e) => {
      const cn = (state.project?.custom_nodes || []).find((c) => c.id === sel.dataset.cid);
      if (!cn) return;
      cn.data.render_mode = e.target.value;
      scheduleSaveProject();
    });
  });
  document.querySelectorAll(".cn-gen-char-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const cid = btn.dataset.cid;
      const cn = (state.project?.custom_nodes || []).find((c) => c.id === cid);
      if (!cn) return;
      const d = cn.data || {};
      state.runningNodes.add(cid);
      drawWires();
      beginRun(`CUSTOM // GENERATING CHARACTER FOR ${cn.title || cid}...`);
      try {
        const res = await api("/api/characters/generate", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            prompt: d.prompt || "",
            category: d.category && d.category !== "all" ? d.category : "auto",
            render_mode: d.render_mode || "rig",
          }),
        });
        const newChar = res.character || {};
        Object.assign(cn.data, newChar);
        propagateCharToWiredActors(cid, newChar);
        scheduleSaveProject();
        renderGraph();
        toast(`Đã tạo nhân vật cho ${cn.title}: ${(newChar.species || "human").toUpperCase()}`);
      } catch (err) {
        if (!isAbortError(err)) toast(err.message, true);
      } finally {
        endRun();
      }
    });
  });
  document.querySelectorAll(".cn-asset-pick").forEach((btn) => {
    btn.addEventListener("click", () => {
      const cid = btn.dataset.cid;
      const aid = btn.dataset.aid;
      const cn = (state.project?.custom_nodes || []).find((c) => c.id === cid);
      const meta = getCharacterCatalog().assets?.[aid];
      if (!cn || !meta) return;
      const patch = {
        asset_id: aid,
        archetype: cn.data.render_mode === "asset_sprite" ? "asset_sprite" : meta.category,
        species: meta.species,
        body_color: meta.body_color,
        hoodie_color: meta.body_color,
        accent_color: meta.accent_color,
        aura_fx: meta.aura_fx || "none",
        eye_style: meta.eye_style || "oval",
      };
      Object.assign(cn.data, patch);
      propagateCharToWiredActors(cid, patch);
      scheduleSaveProject();
      renderGraph();
      toast(`Đã chọn ${meta.label} cho ${cn.title}`);
    });
  });
  async function runOnlineLibSearch(q, cid = "") {
    const query = String(q || "").trim();
    if (!query) return toast("Nhập tên sinh vật để tìm kho SVG Online.", true);
    try {
      const res = await api(`/api/characters/online_library?q=${encodeURIComponent(query)}&limit=15`);
      if (cid) {
        const cn = (state.project?.custom_nodes || []).find((c) => c.id === cid);
        if (cn) {
          cn.data.onlineQuery = query;
          cn.data.onlineAssets = res.items || [];
        }
      } else {
        state.mainOnlineLibQuery = query;
        state.mainOnlineLibItems = res.items || [];
      }
      renderGraph();
    } catch (err) {
      toast(err.message, true);
    }
  }
  async function applyOnlineLibAsset(oid, source, label, cid = "") {
    if (!oid) return;
    try {
      beginRun(`ONLINE VECTOR // LOADING ${label || oid}...`);
      const curCh = cid ? ((state.project?.custom_nodes || []).find((c) => c.id === cid)?.data || {}) : (state.project?.character || {});
      const res = await api("/api/characters/apply_online", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          id: oid,
          source: source || "iconify",
          label: label || "",
          body_color: curCh.body_color || "#e8263e",
          accent_color: curCh.accent_color || "#facc15",
          facing: curCh.facing || "front",
        }),
      });
      const newChar = res.character || {};
      if (cid) {
        const cn = (state.project?.custom_nodes || []).find((c) => c.id === cid);
        if (cn) {
          Object.assign(cn.data, newChar);
          propagateCharToWiredActors(cid, newChar);
        }
      } else if (state.project?.character) {
        Object.assign(state.project.character, newChar);
      }
      scheduleSaveProject();
      renderGraph();
      toast(`Đã áp dụng 2D Vector: ${(newChar.species || "creature").toUpperCase()}`);
    } catch (err) {
      if (!isAbortError(err)) toast(err.message, true);
    } finally {
      endRun();
    }
  }

  document.querySelectorAll(".cn-lib-search-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const cid = btn.dataset.cid;
      const inp = document.querySelector(`.cn-lib-q[data-cid="${cid}"]`);
      runOnlineLibSearch(inp?.value || "", cid);
    });
  });
  document.querySelectorAll(".cn-lib-q").forEach((inp) => {
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); runOnlineLibSearch(inp.value, inp.dataset.cid); } });
  });
  document.querySelectorAll(".cn-lib-pick-btn").forEach((btn) => {
    btn.addEventListener("click", () => applyOnlineLibAsset(btn.dataset.oid, btn.dataset.src, btn.dataset.lbl, btn.dataset.cid));
  });
  document.querySelectorAll(".n-lib-search-btn").forEach((btn) => {
    btn.addEventListener("click", () => runOnlineLibSearch(document.querySelector(".n-lib-q")?.value || "", ""));
  });
  document.querySelectorAll(".n-lib-q").forEach((inp) => {
    inp.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); runOnlineLibSearch(inp.value, ""); } });
  });
  document.querySelectorAll(".n-lib-pick-btn").forEach((btn) => {
    btn.addEventListener("click", () => applyOnlineLibAsset(btn.dataset.oid, btn.dataset.src, btn.dataset.lbl, ""));
  });

  document.querySelectorAll(".cn-asset-search-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      const cid = btn.dataset.cid;
      const cn = (state.project?.custom_nodes || []).find((c) => c.id === cid);
      const inp = document.querySelector(`.cn-asset-search-inp[data-cid="${cid}"]`);
      const q = (inp?.value || "").trim();
      if (!cn || !q) return;
      cn.data.onlineQuery = q;
      try {
        const res = await api(`/api/iconify/search?q=${encodeURIComponent(q)}&limit=8`);
        cn.data.onlineAssets = res.items || [];
        renderGraph();
      } catch (err) {
        toast(err.message, true);
      }
    });
  });
  document.querySelectorAll(".cn-online-pick").forEach((btn) => {
    btn.addEventListener("click", () => {
      const cid = btn.dataset.cid;
      const aid = btn.dataset.aid;
      const cn = (state.project?.custom_nodes || []).find((c) => c.id === cid);
      if (!cn || !aid) return;
      const patch = { asset_id: aid, archetype: "asset_sprite" };
      cn.data.render_mode = "asset_sprite";
      Object.assign(cn.data, patch);
      propagateCharToWiredActors(cid, patch);
      scheduleSaveProject();
      renderGraph();
      toast(`Đã gắn Asset Sprite ${aid.replace(/^ico__/, "")}`);
    });
  });
  async function rebuildCreatureRigTarget(ch, stEl) {
    if (!ch) return;
    if (stEl) stEl.textContent = "BUILDING...";
    try {
      const res = await api("/api/characters/rebuild_rig", {
        method: "POST",
        body: JSON.stringify({
          species: ch.species || "cow",
          body_color: ch.body_color || ch.hoodie_color || "#704214",
          accent_color: ch.accent_color || "#facc15",
          rig_spec: ch.rig_spec || {},
          facing: ch.facing || "front",
        }),
      });
      if (res && res.svg_key) {
        ch.svg_key = res.svg_key;
        ch.rig_spec = res.rig_spec || ch.rig_spec;
        ch.asset_parts = res.parts || ch.asset_parts;
        syncWiredCharToProject();
        scheduleSaveProject();
        if (window.StickmanPreview) window.StickmanPreview.pokeAll();
      }
      if (stEl) stEl.textContent = "LIVE RIG";
    } catch (err) {
      if (stEl) stEl.textContent = "ERR";
    }
  }
  document.querySelectorAll(".cn-facing-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      const cn = (state.project?.custom_nodes || []).find((c) => c.id === btn.dataset.cid);
      if (!cn) return;
      cn.data.facing = btn.dataset.facing || "front";
      syncWiredCharToProject();
      scheduleSaveProject();
      renderGraph();
    });
  });
  document.querySelectorAll(".cn-anim-sel").forEach((sel) => {
    sel.addEventListener("change", (e) => {
      const cn = (state.project?.custom_nodes || []).find((c) => c.id === sel.dataset.cid);
      if (!cn) return;
      cn.data.anim = e.target.value;
      scheduleSaveProject();
      if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    });
  });
  document.querySelectorAll(".cn-bodystate-sel").forEach((sel) => {
    sel.addEventListener("change", (e) => {
      const cn = (state.project?.custom_nodes || []).find((c) => c.id === sel.dataset.cid);
      if (!cn) return;
      cn.data.body_state = e.target.value;
      syncWiredCharToProject();
      scheduleSaveProject();
      if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    });
  });
  document.querySelectorAll(".cn-mod-part-sel, .cn-mod-color-inp").forEach((el) => {
    el.addEventListener("change", (e) => {
      const cn = (state.project?.custom_nodes || []).find((c) => c.id === el.dataset.cid);
      if (!cn) return;
      cn.data.rig_spec = cn.data.rig_spec && typeof cn.data.rig_spec === "object" ? { ...cn.data.rig_spec } : {};
      cn.data.rig_spec[el.dataset.part] = e.target.value;
      rebuildCreatureRigTarget(cn.data, $(`cnModStatus_${cn.id}`));
    });
  });
  document.querySelectorAll(".cn-apply-main-char").forEach((btn) => {
    btn.addEventListener("click", () => {
      const cn = (state.project?.custom_nodes || []).find((c) => c.id === btn.dataset.cid);
      if (!cn || !state.project?.character) return;
      Object.assign(state.project.character, cn.data || {});
      scheduleSaveProject();
      renderGraph();
      toast(`Đã đưa ${cn.title} làm Actor chính!`);
    });
  });
  document.querySelectorAll(".cn-assign-shot-sel").forEach((sel) => {
    sel.addEventListener("change", (e) => {
      const idx = parseInt(e.target.value, 10);
      const cn = (state.project?.custom_nodes || []).find((c) => c.id === sel.dataset.cid);
      if (!cn || isNaN(idx) || !state.project?.scenes?.[idx]) return;
      state.project.scenes[idx].character_override = Object.assign({}, cn.data || {});
      e.target.value = "";
      scheduleSaveProject();
      renderGraph();
      toast(`Đã gắn ${cn.title} riêng cho Shot ${String(idx + 1).padStart(2, "0")}!`);
    });
  });
  document.querySelectorAll(".cn-generic-prompt").forEach((ta) => {
    ta.addEventListener("input", (e) => {
      const cn = (state.project?.custom_nodes || []).find((c) => c.id === ta.dataset.cid);
      if (!cn) return;
      cn.data.prompt = e.target.value;
      cn.data.note = e.target.value;
      scheduleSaveProject();
    });
  });

  // ── Node 01: Topic & Script ──────────────────────────────────────────────
  if ($("nPromptTopic")) {
    const syncDownloadName = () => {
      const dl = $("btnDownloadVideo");
      if (dl && state.project) dl.setAttribute("download", buildSafeVideoFilename(state.project));
    };
    $("nPromptTopic").addEventListener("input", (e) => {
      state.project.topic = e.target.value;
      syncDownloadName();
      scheduleSaveProject();
    });
    $("nPromptLang").addEventListener("change", (e) => {
      state.project.language = e.target.value;
      scheduleSaveProject();
    });
    $("nPromptCount")?.addEventListener("change", (e) => {
      const cnt = parseInt(e.target.value, 10);
      if (!Number.isNaN(cnt) && cnt >= 3) {
        state.project.num_scenes = cnt;
        scheduleSaveProject();
      }
    });
    if ($("nTopicGenre")) {
      $("nTopicGenre").addEventListener("change", (e) => {
        state.project.topic_genre = e.target.value;
        scheduleSaveProject();
      });
    }
    $("btnSuggestTopicsNode").addEventListener("click", async () => {
      setRunningBanner(true, "01 // SUGGESTING VIRAL TOPICS...");
      try {
        const box = $("nodeTopicChips");
        const prevChips = box ? Array.from(box.querySelectorAll(".topic-chip")).map((el) => el.textContent.trim()).filter(Boolean) : [];
        const recentTopics = Array.from(new Set([state.project.topic, ...prevChips].filter(Boolean)));
        const res = await api("/api/topics/suggest", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({
            language: state.project.language || "English",
            genre: ($("nTopicGenre") ? $("nTopicGenre").value : state.project.topic_genre) || "mixed",
            recent_topics: recentTopics,
          }),
          noAbort: true,
        });
        if (box) {
          box.classList.remove("hidden");
          box.innerHTML = (res.topics || []).map((t) => `<span class="topic-chip">${esc(t)}</span>`).join("");
          box.querySelectorAll(".topic-chip").forEach((c) =>
            c.addEventListener("click", () => {
              $("nPromptTopic").value = c.textContent;
              state.project.topic = c.textContent;
              syncDownloadName();
              scheduleSaveProject();
            })
          );
        }
      } catch (err) {
        toast(err.message, true);
      } finally {
        if (!state.isRunning) setRunningBanner(false);
      }
    });
    $("btnRunScriptNode").addEventListener("click", regenerateCurrentProjectScript);
  }

  // ── Node 01B: Camera & Motion Director Plan ──────────────────────────────
  if ($("nCameraPlanDoc")) {
    $("nCameraPlanDoc").addEventListener("input", (e) => {
      state.project.camera_plan = e.target.value;
      state.camPlanDirty = true;
      scheduleSaveProject();
    });
    $("btnGenCamPlan")?.addEventListener("click", async () => {
      if (!state.project?.id) return;
      const topic = ($("nPromptTopic")?.value || state.project.topic || "").trim();
      const lang = $("nPromptLang")?.value || state.project.language || "English";
      const numScenes = parseInt($("nPromptCount")?.value || state.project.num_scenes || state.project.scenes.length || 8, 10);
      state.project.num_scenes = numScenes;
      state.runningNodes.add("node_cam_plan");
      drawWires();
      beginRun("01B // GENERATING CAMERA & MOTION PLAN...");
      try {
        const updated = await api(`/api/projects/${state.project.id}/camera-plan`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ mode: "generate", topic, language: lang, num_scenes: numScenes }),
        });
        state.camPlanDirty = false;
        state.project = normalizeProject(updated);
        renderGraph();
        toast("Đã tạo & áp dụng kịch bản chuyển động cảnh quay từ đầu tới cuối!");
      } catch (err) {
        if (!isAbortError(err)) toast(err.message, true);
      } finally {
        endRun();
      }
    });
    $("btnApplyCamPlan")?.addEventListener("click", async () => {
      if (!state.project?.id) return;
      const planTxt = ($("nCameraPlanDoc")?.value || "").trim();
      const topic = ($("nPromptTopic")?.value || state.project.topic || "").trim();
      if (!topic) return toast("Vui lòng nhập chủ đề ở Node 01 trước.", true);
      const selectedCount = parseInt($("nPromptCount")?.value || state.project.num_scenes || state.project.scenes.length || 8, 10);
      const planBlocksCount = (planTxt.match(/\[S\d+\]/gi) || []).length;
      const numScenes = planBlocksCount >= 3 ? Math.max(selectedCount, planBlocksCount) : selectedCount;
      state.project.num_scenes = numScenes;
      const lang = $("nPromptLang")?.value || state.project.language || "English";
      state.runningNodes.add("node_cam_plan");
      state.runningNodes.add("node_story");
      state.runningNodes.add("node_shots");
      drawWires();
      beginRun("01B // APPLYING CAMERA PLAN & GENERATING FULL SCRIPT...");
      try {
        await flushSave();
        const updated = await api(`/api/projects/${state.project.id}/script`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ topic, num_scenes: numScenes, language: lang, camera_plan: planTxt }),
        });
        state.camPlanDirty = false;
        if (state.stopRequested) return;
        if (!Array.isArray(updated.active_nodes)) updated.active_nodes = [...(state.project.active_nodes || ALL_NODE_IDS)];
        if (!updated.active_nodes.includes("node_cam_plan")) updated.active_nodes.push("node_cam_plan");
        if (!updated.active_nodes.includes("node_story")) updated.active_nodes.push("node_story");
        if (!updated.active_nodes.includes("node_shots")) updated.active_nodes.push("node_shots");
        if (!Array.isArray(updated.edges)) updated.edges = [...(state.project.edges || [])];
        if (!updated.edges.some((e) => (e.fromNode || e.from) === "node_cam_plan" && (e.toNode || e.to) === "node_story")) {
          updated.edges.push({
            id: "e_camplan_story",
            fromNode: "node_cam_plan",
            fromPort: "plan_to_story",
            toNode: "node_story",
            toPort: "topic_in",
            color: "#a855f7",
          });
        }
        state.project = normalizeProject(updated);
        scheduleSaveProject();
        await refreshProjectsDropdown(state.project.id);
        renderGraph();
        toast(`Đã áp dụng góc quay 01B và tạo Full Script (${updated.elapsed_s || "?"}s)!`);
      } catch (err) {
        if (!isAbortError(err)) toast(err.message, true);
      } finally {
        endRun();
      }
    });
  }

  // ── Node 02: Full Script Document ────────────────────────────────────────
  if ($("nFullScriptDoc")) {
    const syncStoryMeta = () => {
      const badge = $("storyMetaBadge");
      if (badge && state.project) {
        badge.textContent = `${state.project.scenes.length} SHOTS · ${countScriptWords(state.project.scenes)}W`;
      }
    };
    $("nFullScriptDoc").addEventListener("input", (e) => {
      parseFullScriptToScenes(e.target.value, state.project.scenes, false);
      document.querySelectorAll(".shot-narration-edit").forEach((ta) => {
        const idx = parseInt(ta.dataset.idx, 10);
        if (state.project.scenes[idx] && document.activeElement !== ta) {
          ta.value = state.project.scenes[idx].narration || "";
        }
      });
      syncStoryMeta();
      refreshSubPreview();
      scheduleSaveProject();
    });
    $("btnCopyFullScript")?.addEventListener("click", async () => {
      const txt = $("nFullScriptDoc")?.value || formatFullScriptDoc(state.project?.scenes);
      try {
        await navigator.clipboard.writeText(txt);
        toast("Copied full script.");
      } catch (_) {
        $("nFullScriptDoc")?.select();
        document.execCommand("copy");
        toast("Copied full script.");
      }
    });
    $("btnSyncScriptShots")?.addEventListener("click", () => {
      const txt = $("nFullScriptDoc")?.value || "";
      parseFullScriptToScenes(txt, state.project.scenes, true);
      scheduleSaveProject();
      renderGraph();
      toast(`Synced script to ${state.project.scenes.length} shots.`);
    });
    $("btnStoryToVoice")?.addEventListener("click", () => runVoices(null));
  }

  // ── Node 03A: Character Prompt (AI Vector Description + Part Assembly) ───
  if ($("nCharPromptText")) {
    $("nCharPromptText").addEventListener("input", (e) => {
      if (!state.project?.character) return;
      state.project.character.prompt = e.target.value;
      state.project.character_prompt = e.target.value;
      scheduleSaveProject();
    });
    $("nCharVectorDesc")?.addEventListener("input", (e) => {
      if (!state.project?.character) return;
      state.project.character.vector_description = e.target.value;
      scheduleSaveProject();
    });
    $("btnResetStickmanChar")?.addEventListener("click", () => {
      if (!state.project?.character) return;
      Object.assign(state.project.character, {
        archetype: "stickman",
        species: "human",
        asset_id: "",
        svg_key: "",
        rig_spec: {},
        vector_description: "",
        parts: {},
        body_color: "#e8263e",
        hoodie_color: "#e8263e",
        accent_color: "#facc15",
        aura_fx: "none",
      });
      scheduleSaveProject();
      renderGraph();
      toast("Đã đặt lại nhân vật Stickman chuẩn!");
    });
    $("btnGenCharFromPrompt")?.addEventListener("click", async () => {
      if (!state.project?.id) return toast("Hãy tạo hoặc mở 1 project trước.", true);
      const prompt = ($("nCharPromptText")?.value || "").trim();
      state.runningNodes.add("node_char_prompt");
      state.runningNodes.add("node_char");
      drawWires();
      beginRun("03A // AI WRITING 2D VECTOR BLUEPRINT & ASSEMBLING...");
      try {
        const updated = await api(`/api/projects/${state.project.id}/character/generate`, {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ prompt, category: "auto", render_mode: "rig" }),
        });
        state.project = normalizeProject(updated);
        renderGraph();
        const ch = state.project.character || {};
        toast(`Đã tạo nhân vật 2D Vector: ${(ch.species || "human").toUpperCase()}!`);
      } catch (err) {
        if (!isAbortError(err)) toast(err.message, true);
      } finally {
        endRun();
      }
    });
  }

  // ── Node 03: Character Actor ─────────────────────────────────────────────
  if ($("btnToggleActorPlay")) {
    $("btnToggleActorPlay").addEventListener("click", () => {
      state.actorPlaying = !state.actorPlaying;
      $("btnToggleActorPlay").innerHTML = state.actorPlaying ? ICONS.pause : ICONS.play;
      // Resume replays the one-shot actor animation from t=0 (the preview
      // loops one-shots via t % cycle, so Play doubles as Replay).
      if (state.actorPlaying && window.StickmanPreview?.replayActor) window.StickmanPreview.replayActor();
      else if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    });
    // Dedicated replay button (Phase 6): Play/Pause used to double as the
    // only replay affordance, so no replay control was ever visible.
    if ($("btnActorReplay")) {
      $("btnActorReplay").addEventListener("click", () => {
        if (window.StickmanPreview?.replayActor) window.StickmanPreview.replayActor();
        else if (window.StickmanPreview) window.StickmanPreview.pokeAll();
      });
    }
    document.querySelectorAll(".actor-facing-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const f = btn.dataset.facing || "front";
        if (!state.project?.character) return;
        state.project.character.facing = f;
        scheduleSaveProject();
        renderGraph();
      });
    });
    $("nCharSpecies")?.addEventListener("change", (e) => {
      const sp = e.target.value;
      const ch = state.project.character;
      ch.species = sp;
      ch.svg_key = "";
      ch.rig_spec = {};
      if (sp === "human") {
        ch.archetype = "stickman";
        ch.asset_id = "";
      } else {
        const meta = getCharacterCatalog().assets?.[`char_${sp}`];
        if (meta) {
          ch.archetype = state.charRenderMode === "asset_sprite" ? "asset_sprite" : meta.category;
          ch.asset_id = `char_${sp}`;
          ch.body_color = meta.body_color;
          ch.hoodie_color = meta.body_color;
          ch.accent_color = meta.accent_color;
          ch.aura_fx = meta.aura_fx || "none";
          ch.rig_spec = meta.parts || {};
        } else {
          ch.archetype = "beast";
        }
      }
      scheduleSaveProject();
      renderGraph();
    });
    $("nCharAura")?.addEventListener("change", (e) => {
      state.project.character.aura_fx = e.target.value;
      scheduleSaveProject();
      if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    });
    $("nCharAnimPreview").addEventListener("change", (e) => {
      state.actorAnim = e.target.value;
      if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    });
    async function rebuildActiveCreatureRig() {
      return rebuildCreatureRigTarget(state.project.character, $("modRigStatus"));
    }
    document.querySelectorAll(".char-swatch").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".char-swatch").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        const ch = state.project.character;
        ch.hoodie_color = btn.dataset.hex;
        ch.body_color = btn.dataset.hex;
        scheduleSaveProject();
        if (ch.species && ch.species !== "human" && ch.svg_key) {
          rebuildActiveCreatureRig();
        } else if (window.StickmanPreview) {
          window.StickmanPreview.pokeAll();
        }
      });
    });
    document.querySelectorAll(".mod-part-sel").forEach((sel) => {
      sel.addEventListener("change", (e) => {
        const part = sel.dataset.part;
        const ch = state.project.character;
        ch.rig_spec = ch.rig_spec && typeof ch.rig_spec === "object" ? { ...ch.rig_spec } : {};
        ch.rig_spec[part] = e.target.value;
        rebuildActiveCreatureRig();
      });
    });
    document.querySelectorAll(".mod-color-inp").forEach((inp) => {
      inp.addEventListener("change", (e) => {
        const part = inp.dataset.part;
        const ch = state.project.character;
        ch.rig_spec = ch.rig_spec && typeof ch.rig_spec === "object" ? { ...ch.rig_spec } : {};
        ch.rig_spec[part] = e.target.value;
        rebuildActiveCreatureRig();
      });
    });
    $("nCharEyes")?.addEventListener("change", (e) => {
      state.project.character.eye_style = e.target.value;
      scheduleSaveProject();
      if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    });
    $("nCharAcc")?.addEventListener("change", (e) => {
      state.project.character.accessory = e.target.value;
      scheduleSaveProject();
      if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    });
    $("nCharBodyState")?.addEventListener("change", (e) => {
      state.project.character.body_state = e.target.value;
      scheduleSaveProject();
      if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    });
    $("nCharScale").addEventListener("input", (e) => {
      const val = parseFloat(e.target.value);
      state.project.character.scale = val;
      $("charScaleVal").textContent = `${val.toFixed(2)}x`;
      state.project.scenes.forEach((sc) => (sc.stickman_scale = val));
      scheduleSaveProject();
      if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    });
  }

  // ── Node 04: Background Generator ────────────────────────────────────────
  if ($("btnApplyVectorBg")) {
    document.querySelectorAll(".bg-mode-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.bgDefaultMode = btn.dataset.mode;
        renderGraph();
      });
    });
    $("btnApplyVectorBg").addEventListener("click", () => {
      state.bgDefaultMode = "vector_2d";
      runVectorBackgrounds(null, true);
    });
    $("btnSyncContextStory")?.addEventListener("click", runSyncProjectContext);
    $("btnGenAiBgs").addEventListener("click", async () => {
      if (state.bgDefaultMode === "ai_flat_2d") {
        await runSyncProjectContext();
        runBackgrounds(null, false);
      } else {
        await runSyncProjectContext();
      }
    });
  }

  // ── Node 04: Composite Shots Rack ────────────────────────────────────────
  if ($("btnRackGrid")) {
    $("btnAutoDirectCams")?.addEventListener("click", async () => {
      if (!state.project?.id) return;
      try {
        const updated = await api(`/api/projects/${state.project.id}/auto-camera`, { method: "POST" });
        state.project = normalizeProject(updated);
        renderGraph();
        if (window.StickmanPreview) window.StickmanPreview.pokeAll();
        toast(state.uiLang === "en" ? "Auto-directed camera & transitions!" : "Đã tự động phối góc máy & chuyển cảnh!");
      } catch (e) {
        toast(e.message, true);
      }
    });
    $("btnRackGrid").addEventListener("click", () => {
      state.rackLayout = "grid";
      $("shotsRackContainer").className = "shots-rack node-scroll grid";
      $("btnRackGrid").classList.add("active");
      $("btnRackStrip").classList.remove("active");
      requestAnimationFrame(drawWires);
    });
    $("btnRackStrip").addEventListener("click", () => {
      state.rackLayout = "strip";
      $("shotsRackContainer").className = "shots-rack node-scroll strip";
      $("btnRackStrip").classList.add("active");
      $("btnRackGrid").classList.remove("active");
      requestAnimationFrame(drawWires);
    });
    $("btnRackLiveAll").addEventListener("click", () => {
      state.rackLiveAll = !state.rackLiveAll;
      $("btnRackLiveAll").classList.toggle("active", state.rackLiveAll);
      if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    });
    $("btnRackAddShot").addEventListener("click", addNewShot);

    document.querySelectorAll(".shot-rack-card").forEach((card) => {
      const idx = parseInt(card.dataset.idx, 10);
      const pokeSelf = () => {
        const cv = card.querySelector(".shot-preview-canvas");
        if (cv && window.StickmanPreview?.renderOnce) window.StickmanPreview.renderOnce(cv);
      };
      card.addEventListener("mouseenter", () => {
        state.hoveredShotIdx = idx;
        pokeSelf();
      });
      card.addEventListener("mouseleave", () => {
        if (state.hoveredShotIdx === idx) state.hoveredShotIdx = null;
        pokeSelf();
      });
    });

    document.querySelectorAll(".shot-anim-sel").forEach((sel) => {
      sel.addEventListener("change", (e) => {
        const idx = parseInt(sel.dataset.idx, 10);
        state.project.scenes[idx].stickman_anim = e.target.value;
        scheduleSaveProject();
        if (window.StickmanPreview) window.StickmanPreview.pokeAll();
      });
    });
    document.querySelectorAll(".shot-phys-sel").forEach((sel) => {
      sel.addEventListener("change", (e) => {
        const idx = parseInt(sel.dataset.idx, 10);
        state.project.scenes[idx].world_physics = e.target.value;
        scheduleSaveProject();
        if (window.StickmanPreview) window.StickmanPreview.pokeAll();
      });
    });
    document.querySelectorAll(".shot-cam-sel").forEach((sel) => {
      sel.addEventListener("change", (e) => {
        const idx = parseInt(sel.dataset.idx, 10);
        state.project.scenes[idx].shot_type = e.target.value;
        scheduleSaveProject();
        if (window.StickmanPreview) window.StickmanPreview.pokeAll();
      });
    });
    document.querySelectorAll(".shot-motion-sel").forEach((sel) => {
      sel.addEventListener("change", (e) => {
        const idx = parseInt(sel.dataset.idx, 10);
        state.project.scenes[idx].camera_motion = e.target.value;
        scheduleSaveProject();
        if (window.StickmanPreview) window.StickmanPreview.pokeAll();
      });
    });
    document.querySelectorAll(".shot-trout-sel").forEach((sel) => {
      sel.addEventListener("change", (e) => {
        const idx = parseInt(sel.dataset.idx, 10);
        state.project.scenes[idx].transition_out = e.target.value;
        if (state.project.scenes[idx + 1] && ["dive_head", "dive_chest", "dive_stomach", "dive_skin_micro", "pull_out_body"].includes(e.target.value)) {
          state.project.scenes[idx + 1].transition_in = e.target.value;
        }
        scheduleSaveProject();
        if (window.StickmanPreview) window.StickmanPreview.pokeAll();
      });
    });
    document.querySelectorAll(".shot-amode-sel").forEach((sel) => {
      sel.addEventListener("change", (e) => {
        const idx = parseInt(sel.dataset.idx, 10);
        state.project.scenes[idx].actor_mode = e.target.value;
        scheduleSaveProject();
        if (window.StickmanPreview) window.StickmanPreview.pokeAll();
      });
    });
    $("btnPlaySequence")?.addEventListener("click", openSequencePlayerModal);
    document.querySelectorAll(".shot-narration-edit").forEach((ta) => {
      ta.addEventListener("input", (e) => {
        const idx = parseInt(ta.dataset.idx, 10);
        state.project.scenes[idx].narration = e.target.value;
        const docTa = $("nFullScriptDoc");
        if (docTa && document.activeElement !== docTa) {
          docTa.value = formatFullScriptDoc(state.project.scenes);
        }
        const badge = $("storyMetaBadge");
        if (badge) badge.textContent = `${state.project.scenes.length} SHOTS · ${countScriptWords(state.project.scenes)}W`;
        if (idx === 0) refreshSubPreview();
        if (window.StickmanPreview) window.StickmanPreview.pokeAll();
        scheduleSaveProject();
      });
    });

    document.querySelectorAll(".shot-media-box").forEach((box) => {
      const sid = box.dataset.sid;
      box.addEventListener("dragover", (e) => { e.preventDefault(); box.classList.add("drop-hover"); });
      box.addEventListener("dragleave", () => box.classList.remove("drop-hover"));
      box.addEventListener("drop", async (e) => {
        e.preventDefault();
        box.classList.remove("drop-hover");
        if (e.dataTransfer?.files?.[0]) await uploadShotBackground(sid, e.dataTransfer.files[0]);
      });
    });
    document.querySelectorAll(".btn-up-shot-bg").forEach((btn) => {
      btn.addEventListener("click", () => {
        const inp = document.querySelector(`.shot-file-inp[data-sid="${btn.dataset.sid}"]`);
        if (inp) inp.click();
      });
    });
    document.querySelectorAll(".shot-file-inp").forEach((inp) => {
      inp.addEventListener("change", async () => {
        if (inp.files?.[0]) await uploadShotBackground(inp.dataset.sid, inp.files[0]);
      });
    });
    document.querySelectorAll(".btn-regen-shot-bg").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sid = btn.dataset.sid;
        const sc = (state.project.scenes || []).find((s) => s.id === sid);
        if (!sc || sc.bg_mode === "vector_2d" || !sc.bg_file) {
          runVectorBackgrounds(sid, true);
        } else {
          runBackgrounds(sid, true);
        }
      });
    });
    document.querySelectorAll(".btn-inspect-shot").forEach((btn) => {
      btn.addEventListener("click", () => openShotInspector(parseInt(btn.dataset.idx, 10)));
    });
  }

  // ── Node 05: Voiceover TTS ───────────────────────────────────────────────
  if ($("nAudioVoice")) {
    $("nAudioVoice").addEventListener("change", (e) => {
      state.project.voice = e.target.value;
      scheduleSaveProject();
    });
    document.querySelectorAll(".vo-speed-pill").forEach((btn) => {
      btn.addEventListener("click", () => {
        state.project.speed = parseFloat(btn.dataset.speed);
        document.querySelectorAll(".vo-speed-pill").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        scheduleSaveProject();
      });
    });
    $("btnSyncAllVo")?.addEventListener("click", () => runVoices(null));
    $("btnGenAllVoices")?.addEventListener("click", () => runVoices(null));
    document.querySelectorAll(".btn-regen-vo").forEach((btn) => {
      btn.addEventListener("click", () => runVoices(btn.dataset.sid));
    });
    document.querySelectorAll(".btn-play-vo").forEach((btn) => {
      btn.addEventListener("click", () => {
        const idx = parseInt(btn.dataset.idx, 10);
        const sc = state.project.scenes[idx];
        const audio = $("audioPreview");
        if (!sc?.audio_file) return;
        if (state.playingVoSid === sc.id && !audio.paused) {
          audio.pause();
          state.playingVoSid = null;
          btn.innerHTML = ICONS.play;
          return;
        }
        state.playingVoSid = sc.id;
        audio.src = `/projects/${state.project.id}/${sc.audio_file}?t=${Date.now()}`;
        audio.onended = () => {
          state.playingVoSid = null;
          renderGraph();
        };
        audio.play().catch((err) => toast(err.message, true));
        document.querySelectorAll(".btn-play-vo").forEach((b) => {
          b.innerHTML = b.dataset.sid === sc.id ? ICONS.stop : ICONS.play;
        });
      });
    });
  }

  // ── Node 06: Subtitle Styler ─────────────────────────────────────────────
  if ($("nSubEnabled")) {
    $("nSubEnabled").addEventListener("change", (e) => {
      state.project.subtitle_style.enabled = e.target.checked;
      refreshSubPreview();
      scheduleSaveProject();
    });
    $("btnBeatTestSub").addEventListener("click", () => {
      const txt = $("subPreviewText");
      if (!txt) return;
      let count = 0;
      const pulse = () => {
        txt.classList.add("beat-pop");
        setTimeout(() => txt.classList.remove("beat-pop"), 110);
      };
      pulse();
      const timer = setInterval(() => {
        count += 1;
        if (count >= 3) { clearInterval(timer); return; }
        pulse();
      }, 450);
    });
    document.querySelectorAll(".sub-swatch").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".sub-swatch").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.project.subtitle_style.color = btn.dataset.color;
        refreshSubPreview();
        scheduleSaveProject();
      });
    });
    document.querySelectorAll(".sub-pos-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".sub-pos-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.project.subtitle_style.margin_v = parseInt(btn.dataset.mv, 10);
        scheduleSaveProject();
      });
    });
    document.querySelectorAll(".sub-chunk-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        document.querySelectorAll(".sub-chunk-btn").forEach((b) => b.classList.remove("active"));
        btn.classList.add("active");
        state.project.subtitle_style.words_per_chunk = parseInt(btn.dataset.chunk, 10);
        refreshSubPreview();
        scheduleSaveProject();
      });
    });
    $("nSubFont").addEventListener("change", (e) => {
      state.project.subtitle_style.font = e.target.value;
      refreshSubPreview();
      scheduleSaveProject();
    });
    $("nSubUpper").addEventListener("change", (e) => {
      state.project.subtitle_style.uppercase = e.target.checked;
      refreshSubPreview();
      scheduleSaveProject();
    });
    $("nSubSize").addEventListener("input", (e) => {
      const val = parseInt(e.target.value, 10);
      state.project.subtitle_style.size = val;
      e.target.previousElementSibling.querySelector(".node-meta").textContent = val;
      refreshSubPreview();
      scheduleSaveProject();
    });
    $("nSubOutline").addEventListener("input", (e) => {
      const val = parseInt(e.target.value, 10);
      state.project.subtitle_style.outline_width = val;
      e.target.previousElementSibling.querySelector(".node-meta").textContent = val;
      refreshSubPreview();
      scheduleSaveProject();
    });
  }

  // ── Node 07: Theme SFX & BGM ─────────────────────────────────────────────
  if ($("nSfxEnabled")) {
    $("nSfxEnabled").addEventListener("change", (e) => {
      state.project.sfx_enabled = e.target.checked;
      scheduleSaveProject();
    });
    $("btnAutoMatchSfx").addEventListener("click", runAutoMatchSfx);
    document.querySelectorAll(".sfx-type-sel").forEach((sel) => {
      sel.addEventListener("change", (e) => {
        const sIdx = parseInt(sel.dataset.sidx, 10);
        const cIdx = parseInt(sel.dataset.cidx, 10);
        const sc = state.project.scenes[sIdx];
        if (!sc.sfx_cues) sc.sfx_cues = [];
        if (!sc.sfx_cues[cIdx]) sc.sfx_cues[cIdx] = { id: `cue_${sIdx}_${cIdx}`, type: e.target.value, offset_s: 0.0, anchor: "start", volume: 0.45 };
        else sc.sfx_cues[cIdx].type = e.target.value;
        if (cIdx === 0) sc.sfx = e.target.value;
        const playBtn = sel.parentElement.querySelector(".btn-play-sfx");
        if (playBtn) playBtn.dataset.sfx = e.target.value;
        scheduleSaveProject();
      });
    });
    document.querySelectorAll(".sfx-anchor-btn").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sIdx = parseInt(btn.dataset.sidx, 10);
        const cIdx = parseInt(btn.dataset.cidx, 10);
        const anchor = btn.dataset.anchor;
        const sc = state.project.scenes[sIdx];
        const dur = parseFloat(sc.duration_s) || 3.5;
        const cue = sc.sfx_cues?.[cIdx];
        if (!cue) return;
        cue.anchor = anchor;
        cue.offset_s = anchor === "start" ? 0.0 : anchor === "mid" ? +(dur * 0.45).toFixed(2) : +Math.max(0, dur - 0.55).toFixed(2);
        btn.parentElement.querySelectorAll(".sfx-anchor-btn").forEach((b) => b.classList.toggle("active", b.dataset.anchor === anchor));
        scheduleSaveProject();
      });
    });
    document.querySelectorAll(".btn-play-sfx").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sfxId = btn.dataset.sfx;
        if (!sfxId || sfxId === "none") return toast("Select an active SFX first.");
        const a = $("audioPreview");
        a.src = `/assets/sfx/${encodeURIComponent(sfxId)}.wav?t=${Date.now()}`;
        a.play().catch((err) => toast(err.message, true));
      });
    });
    document.querySelectorAll(".btn-add-sfx-cue").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sIdx = parseInt(btn.dataset.sidx, 10);
        const sc = state.project.scenes[sIdx];
        if (!sc.sfx_cues) sc.sfx_cues = [];
        sc.sfx_cues.push({
          id: `cue_${sIdx}_${Date.now() % 10000}`,
          type: "pop",
          offset_s: +(Math.max(0.4, (sc.duration_s || 3.5) * 0.45)).toFixed(2),
          anchor: "mid",
          volume: 0.45,
        });
        scheduleSaveProject();
        renderGraph();
      });
    });
    document.querySelectorAll(".btn-del-sfx-cue").forEach((btn) => {
      btn.addEventListener("click", () => {
        const sIdx = parseInt(btn.dataset.sidx, 10);
        const cIdx = parseInt(btn.dataset.cidx, 10);
        state.project.scenes[sIdx].sfx_cues.splice(cIdx, 1);
        scheduleSaveProject();
        renderGraph();
      });
    });

    const bgmDrop = $("nBgmDrop"), bgmInp = $("nBgmInp");
    bgmDrop.addEventListener("click", (e) => !e.target.closest("#nBgmDel") && bgmInp.click());
    bgmDrop.addEventListener("dragover", (e) => e.preventDefault());
    bgmDrop.addEventListener("drop", async (e) => {
      e.preventDefault();
      if (e.dataTransfer?.files?.[0]) await uploadBgm(e.dataTransfer.files[0]);
    });
    bgmInp.addEventListener("change", async () => bgmInp.files?.[0] && (await uploadBgm(bgmInp.files[0])));
    if ($("nBgmDel")) {
      $("nBgmDel").addEventListener("click", async (e) => {
        e.stopPropagation();
        state.project = normalizeProject(await api(`/api/projects/${state.project.id}/bgm`, { method: "DELETE", noAbort: true }));
        renderGraph();
      });
    }
    $("nSfxGain").addEventListener("input", (e) => {
      const val = parseFloat(e.target.value);
      state.project.sfx_master_volume = val;
      e.target.previousElementSibling.querySelector(".node-meta").textContent = `${Math.round(val * 100)}%`;
      scheduleSaveProject();
    });
    $("nBgmGain").addEventListener("input", (e) => {
      const val = parseFloat(e.target.value);
      state.project.bgm_volume = val;
      e.target.previousElementSibling.querySelector(".node-meta").textContent = `${Math.round(val * 100)}%`;
      scheduleSaveProject();
    });
    $("nAmbGain")?.addEventListener("input", (e) => {
      const val = parseFloat(e.target.value);
      state.project.ambience_volume = val;
      e.target.previousElementSibling.querySelector(".node-meta").textContent = `${Math.round(val * 100)}%`;
      scheduleSaveProject();
    });
  }

  // ── Node 08: Final Output ────────────────────────────────────────────────
  if ($("btnRenderNode")) {
    $("btnRenderNode").addEventListener("click", runRender);
  }
  $("btnGenShortsTitle")?.addEventListener("click", async () => {
    if (!state.project) return;
    const btn = $("btnGenShortsTitle");
    const prevHtml = btn.innerHTML;
    btn.disabled = true;
    btn.textContent = "Đang tạo Title...";
    try {
      const topic = ($("nPromptTopic")?.value || state.project.topic || "").trim();
      const language = $("nPromptLang")?.value || state.project.language || "English";
      const meta = await api(`/api/projects/${state.project.id}/shorts-title`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ topic, language }),
      });
      state.project.shorts_meta = meta;
      renderGraph();
      toast(`Đã tạo ${(meta.titles || []).length} tiêu đề Shorts (${meta.model_used || "AI"})!`);
    } catch (err) {
      if (!isAbortError(err)) toast(err.message, true);
    } finally {
      if (btn && document.body.contains(btn)) {
        btn.disabled = false;
        btn.innerHTML = prevHtml;
      }
    }
  });
  document.querySelectorAll(".copy-shorts-title-btn").forEach((b) => {
    b.addEventListener("click", async () => {
      const t = b.dataset.title || "";
      if (!t) return;
      try {
        await navigator.clipboard.writeText(t);
      } catch (_) {}
      const dl = $("btnDownloadVideo");
      if (dl) {
        const clean = t.replace(/[\\/:*?"<>|\r\n\t]+/g, " ").replace(/\s+/g, " ").trim().slice(0, 96);
        if (clean) dl.setAttribute("download", `${clean}.mp4`);
      }
      toast("Đã copy Title (và cập nhật tên file MP4)!");
    });
  });
  $("btnCopyShortsDesc")?.addEventListener("click", async () => {
    const desc = state.project?.shorts_meta?.description || "";
    if (!desc) return;
    try {
      await navigator.clipboard.writeText(desc);
      toast("Đã copy mô tả & hashtags Shorts!");
    } catch (_) {}
  });
}

// ── SHOT INSPECTOR DRAWER ──────────────────────────────────────────────────
function openShotInspector(idx) {
  const sc = state.project?.scenes?.[idx];
  if (!sc) return;
  state.inspectedShotIdx = idx;
  $("drawerTitle").textContent = `SHOT 0${idx + 1} // INSPECTOR`;
  $("inspectorDrawer").classList.remove("hidden");

  const themes = getWorldThemesMap();
  const camMotionsMap = getCameraMotionsMap();
  const bgModes = [
    { id: "vector_2d", label: "Vector 2D (SVG Engine)" },
    { id: "ai_flat_2d", label: "AI 2D Flat BG" },
    { id: "uploaded_image", label: "Uploaded Image" },
    { id: "uploaded_video", label: "Uploaded Video" },
  ];

  $("drawerBody").innerHTML = `
    <div>
      <label class="field-lbl">SHOT TITLE</label>
      <input id="dTitle" class="inp" value="${esc(sc.title)}" />
    </div>
    <div>
      <label class="field-lbl">SPOKEN NARRATION</label>
      <textarea id="dNarr" rows="3" class="inp">${esc(sc.narration)}</textarea>
    </div>
    <div>
      <div class="row-between">
        <label class="field-lbl" style="margin:0;">MÔ TẢ CỬ ĐỘNG / POSE (SCRIPT ACTION)</label>
        <button id="dMatchActionBtn" class="btn-xs btn-ghost" title="Hiểu mô tả tiếng Việt/Anh thành Anim, Hướng nhìn & Đường chạy A→B">${ICONS.sparkles} Khớp Pose</button>
      </div>
      <textarea id="dActionDesc" rows="2" class="inp" style="margin-top:4px;" placeholder="VD: Nhảy lộn nhào từ trái sang phải / Rơi tự do lộn vòng / Ngồi chống cằm suy tư...">${esc(sc.action_description || "")}</textarea>
    </div>
    <div class="row-2">
      <div>
        <label class="field-lbl">ANIMATION / POSE (${Object.keys(getAnimPresetsMap()).length})</label>
        <select id="dAnim" class="inp">
          ${Object.entries(getAnimPresetsMap()).map(([k, v]) => `<option value="${k}" ${(sc.stickman_anim || "idle_breathe") === k ? "selected" : ""}>${esc(v)}</option>`).join("")}
        </select>
      </div>
      <div>
        <label class="field-lbl">GÓC QUAY / HƯỚNG NHÌN (FACING)</label>
        <select id="dFacing" class="inp">
          ${[
            ["auto", "Tự động"],
            ["front", "Chính diện (Front)"],
            ["side_right", "Nghiêng Phải (Right)"],
            ["side_left", "Nghiêng Trái (Left)"],
            ["back_ots", "Sau Lưng (Back OTS)"],
            ["silhouette", "Bóng Đen (Silhouette)"],
          ].map(([k, v]) => `<option value="${k}" ${(sc.facing || "auto") === k ? "selected" : ""}>${esc(v)}</option>`).join("")}
        </select>
      </div>
    </div>
    <div class="row-2">
      <div>
        <label class="field-lbl">WORLD THEME (24)</label>
        <select id="dTheme" class="inp">
          ${Object.entries(themes).map(([k, v]) => `<option value="${k}" ${sc.world_theme === k ? "selected" : ""}>${esc(stripEmoji(v))}</option>`).join("")}
        </select>
      </div>
      <div>
        <label class="field-lbl">BG MODE</label>
        <select id="dBgMode" class="inp">
          ${bgModes.map((m) => `<option value="${m.id}" ${sc.bg_mode === m.id ? "selected" : ""}>${m.label}</option>`).join("")}
        </select>
      </div>
    </div>
    <div class="row-2">
      <div>
        <label class="field-lbl">LAYOUT VARIANT</label>
        <div style="display:flex; gap:4px;">
          <select id="dLayoutVar" class="inp" style="flex:1;">
            <option value="auto" ${(sc.layout_variant || "auto") === "auto" ? "selected" : ""}>Auto</option>
            ${(state.config?.layout_variants || ["A", "B", "C", "D"]).map((lv) => `<option value="${lv}" ${sc.layout_variant === lv ? "selected" : ""}>Layout ${lv}</option>`).join("")}
          </select>
          <button id="dRerollSeedBtn" class="btn-ghost btn-sm" title="Đổi Seed bố cục ngẫu nhiên">${ICONS.refresh}</button>
        </div>
      </div>
      <div>
        <label class="field-lbl">LIGHTING MOOD</label>
        <select id="dLightingMood" class="inp">
          ${Object.entries(state.config?.lighting_moods || { auto: "Tự động", day_sunny: "Ban ngày", golden_sunset: "Hoàng hôn", starry_night: "Đêm ngàn sao", cyber_neon: "Đêm Neon", storm_overcast: "Trời giông", red_emergency: "Báo động đỏ" }).map(([k, v]) => `<option value="${k}" ${(sc.lighting_mood || "auto") === k ? "selected" : ""}>${esc(v)}</option>`).join("")}
        </select>
      </div>
    </div>
    <div class="row-2">
      <div>
        <label class="field-lbl">CAMERA MOTION (12)</label>
        <select id="dCamMotion" class="inp">
          ${Object.entries(camMotionsMap).map(([k, v]) => `<option value="${k}" ${sc.camera_motion === k ? "selected" : ""}>${esc(stripEmoji(v))}</option>`).join("")}
        </select>
      </div>
      <div>
        <label class="field-lbl">CAMERA FX (6)</label>
        <select id="dCamFx" class="inp">
          ${Object.entries(state.config?.camera_fx || { auto: "Auto", radial_burst: "Radial Burst", rgb_glitch: "RGB Glitch", cinema_bars: "Cinema Bars", impact_flash: "Impact Flash", vignette_focus: "Vignette Focus" }).map(([k, v]) => `<option value="${k}" ${(sc.camera_fx || "auto") === k ? "selected" : ""}>${esc(v)}</option>`).join("")}
        </select>
      </div>
    </div>
    <div class="row-2">
      <div>
        <label class="field-lbl">TRANSITION IN</label>
        <select id="dTransitionIn" class="inp">
          ${Object.entries(getTransitionsMap()).map(([k, v]) => `<option value="${k}" ${(sc.transition_in || "cut_clean") === k ? "selected" : ""}>${esc(v)}</option>`).join("")}
        </select>
      </div>
      <div>
        <label class="field-lbl">TRANSITION OUT (DIVE)</label>
        <select id="dTransitionOut" class="inp">
          ${Object.entries(getTransitionsMap()).map(([k, v]) => `<option value="${k}" ${(sc.transition_out || "cut_clean") === k ? "selected" : ""}>${esc(v)}</option>`).join("")}
        </select>
      </div>
    </div>
    <div class="row-2">
      <div>
        <label class="field-lbl">ACTOR MODE (2.5D)</label>
        <select id="dActorMode" class="inp">
          ${Object.entries(getActorModesMap()).map(([k, v]) => `<option value="${k}" ${(sc.actor_mode || "auto") === k ? "selected" : ""}>${esc(v)}</option>`).join("")}
        </select>
      </div>
      <div>
        <label class="field-lbl">ACTOR SCALE (0.25–3.0x)</label>
        <div style="display:flex; gap:4px; align-items:center;">
          <input id="dActorScale" type="number" step="0.05" min="0.25" max="3.0" class="inp" style="flex:1;" value="${Number(sc.stickman_scale ?? 1.05).toFixed(2)}" />
          <button class="btn-xs btn-ghost d-scale-preset" data-val="0.45" data-sm="tiny" title="Tí hon">0.4x</button>
          <button class="btn-xs btn-ghost d-scale-preset" data-val="1.05" data-sm="normal" title="Chuẩn">1x</button>
          <button class="btn-xs btn-ghost d-scale-preset" data-val="2.45" data-sm="giant" title="Khổng lồ">2.5x</button>
        </div>
      </div>
    </div>
    <div class="row-2">
      <div>
        <label class="field-lbl">HAND PROP (12)</label>
        <select id="dHandProp" class="inp">
          ${Object.entries(state.config?.hand_props || { auto: "Auto", none: "None", smartphone: "Smartphone", coffee_mug: "Coffee Mug", laptop: "Laptop", pizza_slice: "Pizza", cash_wad: "Cash Wad", dumbbell: "Dumbbell" }).map(([k, v]) => `<option value="${k}" ${(sc.hand_prop || "auto") === k ? "selected" : ""}>${esc(v)}</option>`).join("")}
        </select>
      </div>
      <div>
        <label class="field-lbl">SCENE VFX (14)</label>
        <select id="dSceneVfx" class="inp">
          ${Object.entries(state.config?.scene_vfx || { auto: "Auto", none: "None", god_rays: "God Rays", rain_splashes: "Rain Splashes", snow_frost: "Snow Frost", fire_embers: "Fire Embers" }).map(([k, v]) => `<option value="${k}" ${(sc.scene_vfx || "auto") === k ? "selected" : ""}>${esc(v)}</option>`).join("")}
        </select>
      </div>
    </div>
    <div>
      <label class="field-lbl">WORLD AMBIENCE SOUND (14)</label>
      <div style="display:flex; gap:4px;">
        <select id="dAmbience" class="inp" style="flex:1;">
          ${Object.entries(state.config?.ambience_catalog || { auto: "Auto", none: "Off", amb_city_traffic: "City Traffic", amb_rain_thunder: "Rain & Thunder", amb_office_room: "Office Room" }).map(([k, v]) => `<option value="${k}" ${(sc.ambience || "auto") === k ? "selected" : ""}>${esc(v)}</option>`).join("")}
        </select>
        <button id="dPlayAmbBtn" class="btn-ghost btn-sm" title="Nghe thử Ambience">${ICONS.play}</button>
      </div>
    </div>
    <div class="row-2">
      <div>
        <label class="field-lbl">FG CONTAINER (10)</label>
        <select id="dFgContainer" class="inp">
          ${Object.entries(state.config?.fg_containers || { auto: "Auto", none: "None", bathtub: "Bathtub", glass_tank: "Glass Tank", pool_edge: "Pool Edge", desk_front: "Desk Front", bed_blanket: "Bed Blanket" }).map(([k, v]) => `<option value="${k}" ${(sc.fg_container || "auto") === k ? "selected" : ""}>${esc(v)}</option>`).join("")}
        </select>
      </div>
      <div>
        <label class="field-lbl">WATER LEVEL (6)</label>
        <select id="dWaterLevel" class="inp">
          ${Object.entries(state.config?.water_levels || { auto: "Auto", none: "None", ankle: "Ankle", waist: "Waist", chest: "Chest", neck: "Neck", full_submerged: "Submerged" }).map(([k, v]) => `<option value="${k}" ${(sc.water_level || "auto") === k ? "selected" : ""}>${esc(v)}</option>`).join("")}
        </select>
      </div>
    </div>
    <div class="row-2">
      <div>
        <label class="field-lbl">LIQUID STYLE (6)</label>
        <select id="dLiquidStyle" class="inp">
          ${Object.entries(state.config?.liquid_styles || { auto: "Auto", clean_bath: "Clean Bath", murky_bacteria: "Murky Bacteria", freezing_ice: "Freezing Ice", boiling_steam: "Boiling", ocean_deep: "Ocean" }).map(([k, v]) => `<option value="${k}" ${(sc.liquid_style || "auto") === k ? "selected" : ""}>${esc(v)}</option>`).join("")}
        </select>
      </div>
      <div>
        <label class="field-lbl">VISUAL CALLOUT (16)</label>
        <select id="dVisualCallout" class="inp">
          ${Object.entries(state.config?.visual_callouts || { auto: "Auto", none: "None", skin_wrinkle: "Wrinkled Skin", bacteria_pores: "Bacteria Pores", temp_drop_cold: "Cold Temp" }).map(([k, v]) => `<option value="${k}" ${(sc.visual_callout || "auto") === k ? "selected" : ""}>${esc(v)}</option>`).join("")}
        </select>
      </div>
    </div>
    <div class="row-2">
      <div>
        <label class="field-lbl">START POS X / Y</label>
        <div style="display:flex; gap:4px;">
          <input id="dActorX" type="number" step="0.02" min="0.10" max="0.90" class="inp" value="${Number(sc.stickman_x ?? 0.50).toFixed(2)}" />
          <input id="dActorY" type="number" step="0.02" min="0.20" max="0.85" class="inp" value="${Number(sc.stickman_y ?? 0.67).toFixed(2)}" />
        </div>
      </div>
      <div>
        <label class="field-lbl">END POS X / Y (DI CHUYỂN A→B)</label>
        <div style="display:flex; gap:4px;">
          <input id="dActorEndX" type="number" step="0.02" min="0.10" max="0.90" class="inp" value="${Number(sc.stickman_end_x ?? sc.stickman_x ?? 0.50).toFixed(2)}" />
          <input id="dActorEndY" type="number" step="0.02" min="0.20" max="0.85" class="inp" value="${Number(sc.stickman_end_y ?? sc.stickman_y ?? 0.67).toFixed(2)}" />
        </div>
      </div>
    </div>
    <div style="display:flex; gap:4px; flex-wrap:wrap; margin-top:-2px;">
      <button class="btn-xs btn-ghost d-path-preset" data-sx="0.50" data-sy="0.67" data-ex="0.50" data-ey="0.67">Đứng yên</button>
      <button class="btn-xs btn-ghost d-path-preset" data-sx="0.22" data-sy="0.67" data-ex="0.78" data-ey="0.67">Đi Trái → Phải</button>
      <button class="btn-xs btn-ghost d-path-preset" data-sx="0.78" data-sy="0.67" data-ex="0.22" data-ey="0.67">Chạy Phải → Trái</button>
      <button class="btn-xs btn-ghost d-path-preset" data-sx="0.22" data-sy="0.70" data-ex="0.78" data-ey="0.32">Bay Lên Chéo</button>
    </div>
    <div>
      <label class="field-lbl">CHARACTER-FREE BG DESCRIPTION</label>
      <textarea id="dBgDesc" rows="2" class="inp">${esc(sc.bg_description || sc.background || "")}</textarea>
    </div>
    <div>
      <div class="row-between">
        <label class="field-lbl" style="margin:0;">ANIMATED BG ASSETS (${(sc.animated_assets || []).length})</label>
        <div style="display:flex; gap:4px;">
          <button id="dAutoAssetsBtn" class="btn-xs btn-ghost">Auto</button>
          <button id="dAddAssetBtn" class="btn-xs btn-ghost">${ICONS.plus} Add</button>
        </div>
      </div>
      <div id="dAssetsList" class="asset-list mt-6">
        ${(() => {
          const assetsMap = getVectorAssetsMap();
          const motionsMap = getAssetMotionsMap();
          const zonesMap = state.config?.anchor_zones || { auto: "Auto", sky: "Sky", wall: "Wall", table: "Table", floor: "Floor", road_inner: "Road Inner", road_outer: "Road Outer", free: "Free" };
          const list = sc.animated_assets || [];
          if (!list.length) return `<span class="node-meta">No animated assets on this shot.</span>`;
          return list.map((item, aIdx) => `
            <div class="asset-row" data-aidx="${aIdx}" style="flex-wrap:wrap; gap:4px; padding:6px; border:1px solid var(--border); border-radius:3px;">
              <img class="asset-thumb-mini" src="/api/vector-assets/${encodeURIComponent(item.asset || "cloud_fluffy")}.png" alt="" />
              <select class="inp inp-sm d-asset-id" data-aidx="${aIdx}" style="flex:1; min-width:110px;">
                ${(!assetsMap[item.asset] && item.asset) ? `<option value="${esc(item.asset)}" selected>${esc(String(item.asset).replace(/^ico__/, "").replace(/__/g, ": "))}</option>` : ""}
                ${Object.entries(assetsMap).map(([k, v]) => `<option value="${k}" ${item.asset === k ? "selected" : ""}>${esc(v.label)}</option>`).join("")}
              </select>
              <select class="inp inp-sm d-asset-mot" data-aidx="${aIdx}" style="flex:1; min-width:110px;">
                ${Object.entries(motionsMap).map(([k, v]) => `<option value="${k}" ${item.motion === k ? "selected" : ""}>${esc(v)}</option>`).join("")}
              </select>
              <button class="btn-icon-sq d-asset-del" data-aidx="${aIdx}" title="Remove asset" style="width:20px; height:20px;">${ICONS.x}</button>
              <div style="display:flex; gap:4px; width:100%; align-items:center;">
                <select class="inp inp-sm d-asset-layer" data-aidx="${aIdx}" style="width:74px;">
                  <option value="behind" ${(item.layer || "behind") === "behind" ? "selected" : ""}>Behind</option>
                  <option value="front" ${item.layer === "front" ? "selected" : ""}>Front</option>
                </select>
                <select class="inp inp-sm d-asset-zone" data-aidx="${aIdx}" style="flex:1;">
                  ${Object.entries(zonesMap).map(([k, v]) => `<option value="${k}" ${(item.zone || "auto") === k ? "selected" : ""}>${esc(v)}</option>`).join("")}
                </select>
                <input type="number" class="inp inp-sm d-asset-size" data-aidx="${aIdx}" step="0.1" min="0.4" max="2.5" value="${Number(item.size_mult ?? 1.0).toFixed(1)}" title="Size multiplier" style="width:54px;" />
                <input type="number" class="inp inp-sm d-asset-speed" data-aidx="${aIdx}" step="0.1" min="0.2" max="3.0" value="${Number(item.speed ?? 1.0).toFixed(1)}" title="Speed multiplier" style="width:54px;" />
              </div>
            </div>
          `).join("");
        })()}
      </div>
    </div>
    <div>
      <div class="row-between">
        <label class="field-lbl" style="margin:0;">OPEN-VOCAB ICON SEARCH (200K+ SVG)</label>
        <button id="dReArchitectBtn" class="btn-xs btn-ghost" title="AI suy nghĩ thiết kế lại cảnh này">${ICONS.sparkles} AI Dựng Lại Cảnh</button>
      </div>
      <div style="display:flex; gap:4px; margin-top:4px;">
        <input id="dIcoQuery" type="text" class="inp inp-sm" style="flex:1;" placeholder="Gõ: nest, wing, crab, frog, sword..." />
        <select id="dIcoTarget" class="inp inp-sm" style="width:128px;">
          <option value="asset:float_bob">+ Nền (Trôi nổi)</option>
          <option value="asset:floor_carpet">+ Rải kín sàn</option>
          <option value="asset:item_rain">+ Mưa rơi</option>
          <option value="rig:back_wings">Khớp: Cánh lưng</option>
          <option value="rig:back_pack">Khớp: Ba lô</option>
          <option value="rig:head_top">Khớp: Đỉnh đầu</option>
          <option value="rig:face_front">Khớp: Mặt</option>
          <option value="rig:hip_tail">Khớp: Đuôi</option>
          <option value="rig:hand_dynamic">Khớp: Tay cầm</option>
        </select>
        <button id="dIcoSearchBtn" class="btn-xs btn-primary">Tìm</button>
      </div>
      <div id="dIcoResults" style="display:flex; flex-wrap:wrap; gap:4px; margin-top:6px;"></div>
      <div style="display:flex; gap:6px; margin-top:6px; align-items:center; flex-wrap:wrap;">
        <span class="node-meta">Khớp xương: ${Object.keys(sc.rig_attachments || {}).length ? Object.entries(sc.rig_attachments || {}).map(([k,v]) => `${k}=${String(v).replace(/^ico__/, "")}`).join(", ") : "Không"}</span>
        ${Object.keys(sc.rig_attachments || {}).length ? `<button id="dClearRigBtn" class="btn-xs btn-ghost">Xóa khớp</button><button id="dApplyRigAllBtn" class="btn-xs btn-ghost">Áp cả video</button>` : ""}
      </div>
    </div>
    <div>
      <label class="field-lbl">AI 2D FLAT BG PROMPT</label>
      <textarea id="dBgPrompt" rows="2" class="inp">${esc(sc.bg_prompt || "")}</textarea>
    </div>
    <div style="display:flex; gap:6px; margin-top:4px;">
      <button id="dUploadBgBtn" class="btn-ghost btn-sm" style="flex:1; justify-content:center;">${ICONS.upload} Upload Custom BG</button>
      <button id="dDelShot" class="btn-ghost btn-sm" style="color:#ef4444;">Delete</button>
    </div>
  `;

  const bindVal = (id, key, isNum = false, rerender = false) => {
    $(id).addEventListener("input", (e) => {
      sc[key] = isNum ? parseFloat(e.target.value) || 0 : e.target.value;
      if (key === "bg_description") sc._refresh_prompts = true;
      if (key === "narration") {
        const docTa = $("nFullScriptDoc");
        if (docTa) docTa.value = formatFullScriptDoc(state.project.scenes);
        const badge = $("storyMetaBadge");
        if (badge) badge.textContent = `${state.project.scenes.length} SHOTS · ${countScriptWords(state.project.scenes)}W`;
        const shotTa = document.querySelector(`.shot-narration-edit[data-idx="${idx}"]`);
        if (shotTa) shotTa.value = sc.narration || "";
        if (idx === 0) refreshSubPreview();
      }
      scheduleSaveProject();
      if (window.StickmanPreview) window.StickmanPreview.pokeAll();
      if (rerender) renderGraph();
    });
  };
  bindVal("dTitle", "title");
  bindVal("dNarr", "narration");
  bindVal("dActionDesc", "action_description");
  $("dActionDesc")?.addEventListener("input", () => {
    const docTa = $("nFullScriptDoc");
    if (docTa) docTa.value = formatFullScriptDoc(state.project.scenes);
  });
  bindVal("dAnim", "stickman_anim", false, true);
  bindVal("dFacing", "facing", false, true);
  $("dMatchActionBtn")?.addEventListener("click", async () => {
    const txt = ($("dActionDesc")?.value || $("dNarr")?.value || "").trim();
    if (!txt) return toast("Nhập mô tả cử động trước (VD: Nhảy lộn nhào từ trái sang phải).");
    sc.action_description = ($("dActionDesc")?.value || "").trim();
    let parsed = null;
    try {
      parsed = await api("/api/actions/interpret", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ text: txt, current_anim: sc.stickman_anim, index: idx }),
      });
    } catch (_) {
      parsed = interpretActionChoreography(txt, sc.stickman_anim, idx);
    }
    applyActionInterpretationToScene(sc, parsed, idx);
    if ($("dAnim")) $("dAnim").value = sc.stickman_anim || "idle_breathe";
    if ($("dFacing")) $("dFacing").value = sc.facing || "auto";
    if ($("dActorX") && sc.stickman_x != null) $("dActorX").value = Number(sc.stickman_x).toFixed(2);
    if ($("dActorY") && sc.stickman_y != null) $("dActorY").value = Number(sc.stickman_y).toFixed(2);
    if ($("dActorEndX") && sc.stickman_end_x != null) $("dActorEndX").value = Number(sc.stickman_end_x).toFixed(2);
    if ($("dActorEndY") && sc.stickman_end_y != null) $("dActorEndY").value = Number(sc.stickman_end_y).toFixed(2);
    const docTa = $("nFullScriptDoc");
    if (docTa) docTa.value = formatFullScriptDoc(state.project.scenes);
    scheduleSaveProject();
    renderGraph();
    if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    toast(`Đã khớp cử động: ${getAnimPresetsMap()[sc.stickman_anim] || sc.stickman_anim}`, "success");
  });
  bindVal("dTheme", "world_theme", false, true);
  bindVal("dBgMode", "bg_mode", false, true);
  bindVal("dLayoutVar", "layout_variant", false, true);
  bindVal("dLightingMood", "lighting_mood", false, true);
  $("dRerollSeedBtn")?.addEventListener("click", () => {
    sc.bg_seed = Math.floor(100 + Math.random() * 99000);
    sc.image_seed = (Number(sc.image_seed) || 1) + 1;
    scheduleSaveProject();
    renderGraph();
    if (window.StickmanPreview) window.StickmanPreview.pokeAll();
  });
  bindVal("dCamMotion", "camera_motion");
  bindVal("dCamFx", "camera_fx");
  bindVal("dTransitionIn", "transition_in");
  bindVal("dTransitionOut", "transition_out", false, true);
  bindVal("dActorMode", "actor_mode", false, true);
  bindVal("dHandProp", "hand_prop");
  bindVal("dSceneVfx", "scene_vfx");
  bindVal("dAmbience", "ambience");
  bindVal("dFgContainer", "fg_container");
  bindVal("dWaterLevel", "water_level");
  bindVal("dLiquidStyle", "liquid_style");
  bindVal("dVisualCallout", "visual_callout");
  $("dPlayAmbBtn")?.addEventListener("click", () => {
    const aid = $("dAmbience")?.value || "auto";
    if (aid === "auto" || aid === "none") return toast("Chọn 1 tiếng nền cụ thể để nghe thử.");
    const a = $("audioPreview");
    a.src = `/assets/ambience/${encodeURIComponent(aid)}.wav?t=${Date.now()}`;
    a.play().catch((err) => toast(err.message, true));
  });
  bindVal("dActorScale", "stickman_scale", true);
  bindVal("dActorX", "stickman_x", true);
  bindVal("dActorY", "stickman_y", true);
  bindVal("dActorEndX", "stickman_end_x", true);
  bindVal("dActorEndY", "stickman_end_y", true);
  document.querySelectorAll(".d-path-preset").forEach((btn) => {
    btn.addEventListener("click", () => {
      sc.stickman_x = parseFloat(btn.dataset.sx);
      sc.stickman_y = parseFloat(btn.dataset.sy);
      sc.stickman_end_x = parseFloat(btn.dataset.ex);
      sc.stickman_end_y = parseFloat(btn.dataset.ey);
      if (sc.stickman_x !== sc.stickman_end_x) sc.shot_type = "tracking";
      $("dActorX").value = sc.stickman_x.toFixed(2);
      $("dActorY").value = sc.stickman_y.toFixed(2);
      $("dActorEndX").value = sc.stickman_end_x.toFixed(2);
      $("dActorEndY").value = sc.stickman_end_y.toFixed(2);
      scheduleSaveProject();
      renderGraph();
      if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    });
  });
  bindVal("dBgDesc", "bg_description");
  bindVal("dBgPrompt", "bg_prompt");

  document.querySelectorAll(".d-scale-preset").forEach((btn) => {
    btn.addEventListener("click", () => {
      sc.stickman_scale = parseFloat(btn.dataset.val) || 1.05;
      sc.scale_mode = btn.dataset.sm || "normal";
      $("dActorScale").value = Number(sc.stickman_scale).toFixed(2);
      sc.image_seed = (Number(sc.image_seed) || 1) + 1;
      scheduleSaveProject();
      renderGraph();
      if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    });
  });

  $("dReArchitectBtn")?.addEventListener("click", async () => {
    await runArchitectScenes(sc.id);
    openShotInspector(idx);
  });

  $("dClearRigBtn")?.addEventListener("click", () => {
    sc.rig_attachments = {};
    scheduleSaveProject();
    if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    openShotInspector(idx);
  });

  $("dApplyRigAllBtn")?.addEventListener("click", () => {
    const srcRig = Object.assign({}, sc.rig_attachments || {});
    (state.project?.scenes || []).forEach((s) => { s.rig_attachments = Object.assign({}, srcRig); });
    scheduleSaveProject();
    if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    toast("Đã áp dụng khớp xương này cho tất cả Shot!");
  });

  const doIcoSearch = async () => {
    const q = ($("dIcoQuery")?.value || "").trim();
    const box = $("dIcoResults");
    if (!q || !box) return;
    box.innerHTML = `<span class="node-meta">Đang tìm "${esc(q)}"...</span>`;
    try {
      const res = await api(`/api/iconify/search?q=${encodeURIComponent(q)}&limit=8`);
      const items = res.items || [];
      if (!items.length) { box.innerHTML = `<span class="node-meta">Không thấy icon phù hợp.</span>`; return; }
      box.innerHTML = items.map((it) => `
        <button class="btn-ghost btn-xs d-ico-pick" data-id="${esc(it.id)}" title="${esc(it.label)}" style="padding:3px; display:flex; align-items:center; gap:4px;">
          <img src="${esc(it.preview_url)}" style="width:24px; height:24px; object-fit:contain;" />
        </button>
      `).join("");
      box.querySelectorAll(".d-ico-pick").forEach((b) => {
        b.addEventListener("click", () => {
          const picked = b.dataset.id;
          const target = $("dIcoTarget")?.value || "asset:float_bob";
          if (target.startsWith("rig:")) {
            const sock = target.slice(4);
            if (!sc.rig_attachments || typeof sc.rig_attachments !== "object") sc.rig_attachments = {};
            sc.rig_attachments[sock] = picked;
          } else {
            const mot = target.split(":")[1] || "float_bob";
            if (!Array.isArray(sc.animated_assets)) sc.animated_assets = [];
            sc.animated_assets.unshift({ id: `ast_${picked}_${Date.now() % 10000}`, asset: picked, motion: mot, layer: "front", y_band: "mid", zone: "free", size_mult: 1.0, speed: 1.0 });
          }
          scheduleSaveProject();
          if (window.StickmanPreview) window.StickmanPreview.pokeAll();
          renderGraph();
          openShotInspector(idx);
        });
      });
    } catch (err) {
      box.innerHTML = `<span class="node-meta">${esc(err.message)}</span>`;
    }
  };
  $("dIcoSearchBtn")?.addEventListener("click", doIcoSearch);
  $("dIcoQuery")?.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); doIcoSearch(); } });

  $("dAutoAssetsBtn")?.addEventListener("click", async () => {
    await runAutoMatchAssets(sc.id);
    openShotInspector(idx);
  });
  $("dAddAssetBtn")?.addEventListener("click", () => {
    if (!Array.isArray(sc.animated_assets)) sc.animated_assets = [];
    const assetsMap = getVectorAssetsMap();
    const firstKey = Object.keys(assetsMap)[0] || "cloud_fluffy";
    const meta = assetsMap[firstKey] || {};
    sc.animated_assets.push({
      id: `ast_${firstKey}_${Date.now() % 10000}`,
      asset: firstKey,
      motion: meta.default_motion || "float_bob",
      layer: meta.default_layer || "front",
      y_band: "mid",
      scale: 0.18,
      speed: 1.0,
    });
    scheduleSaveProject();
    renderGraph();
    openShotInspector(idx);
  });
  document.querySelectorAll(".d-asset-id").forEach((sel) => {
    sel.addEventListener("change", (e) => {
      const aIdx = parseInt(sel.dataset.aidx, 10);
      const assetsMap = getVectorAssetsMap();
      const aid = e.target.value;
      const meta = assetsMap[aid] || {};
      sc.animated_assets[aIdx].asset = aid;
      if (meta.default_motion) sc.animated_assets[aIdx].motion = meta.default_motion;
      if (meta.default_layer) sc.animated_assets[aIdx].layer = meta.default_layer;
      scheduleSaveProject();
      renderGraph();
      openShotInspector(idx);
    });
  });
  document.querySelectorAll(".d-asset-mot").forEach((sel) => {
    sel.addEventListener("change", (e) => {
      const aIdx = parseInt(sel.dataset.aidx, 10);
      sc.animated_assets[aIdx].motion = e.target.value;
      scheduleSaveProject();
      if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    });
  });
  document.querySelectorAll(".d-asset-layer").forEach((sel) => {
    sel.addEventListener("change", (e) => {
      const aIdx = parseInt(sel.dataset.aidx, 10);
      sc.animated_assets[aIdx].layer = e.target.value;
      scheduleSaveProject();
      if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    });
  });
  document.querySelectorAll(".d-asset-zone").forEach((sel) => {
    sel.addEventListener("change", (e) => {
      const aIdx = parseInt(sel.dataset.aidx, 10);
      sc.animated_assets[aIdx].zone = e.target.value;
      delete sc.animated_assets[aIdx].x;
      delete sc.animated_assets[aIdx].y;
      scheduleSaveProject();
      if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    });
  });
  document.querySelectorAll(".d-asset-size").forEach((inp) => {
    inp.addEventListener("input", (e) => {
      const aIdx = parseInt(inp.dataset.aidx, 10);
      sc.animated_assets[aIdx].size_mult = Math.max(0.4, Math.min(2.5, parseFloat(e.target.value) || 1.0));
      scheduleSaveProject();
      if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    });
  });
  document.querySelectorAll(".d-asset-speed").forEach((inp) => {
    inp.addEventListener("input", (e) => {
      const aIdx = parseInt(inp.dataset.aidx, 10);
      sc.animated_assets[aIdx].speed = Math.max(0.2, Math.min(3.0, parseFloat(e.target.value) || 1.0));
      scheduleSaveProject();
      if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    });
  });
  document.querySelectorAll(".d-asset-del").forEach((btn) => {
    btn.addEventListener("click", () => {
      const aIdx = parseInt(btn.dataset.aidx, 10);
      sc.animated_assets.splice(aIdx, 1);
      scheduleSaveProject();
      renderGraph();
      openShotInspector(idx);
    });
  });

  $("dUploadBgBtn").addEventListener("click", () => {
    const inp = document.querySelector(`.shot-file-inp[data-sid="${sc.id}"]`);
    if (inp) inp.click();
  });
  $("dDelShot").addEventListener("click", () => {
    if (state.project.scenes.length <= 1) return toast("Minimum 1 shot required.", true);
    state.project.scenes.splice(idx, 1);
    $("inspectorDrawer").classList.add("hidden");
    scheduleSaveProject();
    renderGraph();
  });
}

// ══════════════════════════════════════════════════════════════════════════════
// 7. PERSISTENCE & PIPELINE RUNNERS
// ══════════════════════════════════════════════════════════════════════════════

function scheduleSaveProject() {
  if (!state.project) return;
  $("saveIndicator").textContent = "SAVING...";
  clearTimeout(state.saveTimer);
  state.saveTimer = setTimeout(async () => {
    try {
      const saved = await api(`/api/projects/${state.project.id}`, {
        method: "PUT",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(state.project),
        noAbort: true,
      });
      state.project = normalizeProject(saved);
      $("saveIndicator").textContent = "SAVED";
    } catch (e) {
      toast(e.message, true);
    }
  }, 450);
}

async function flushSave() {
  if (!state.project) return;
  clearTimeout(state.saveTimer);
  const saved = await api(`/api/projects/${state.project.id}`, {
    method: "PUT",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(state.project),
    noAbort: true,
  });
  state.project = normalizeProject(saved);
  $("saveIndicator").textContent = "SAVED";
}

function addNewShot() {
  if (!state.project) return;
  const n = state.project.scenes.length + 1;
  state.project.scenes.push({
    id: `scene_${n}_${Date.now() % 100000}`,
    scene_number: n,
    title: `Shot ${n}`,
    narration: "And then something completely unexpected happened.",
    bg_mode: state.bgDefaultMode || "vector_2d",
    world_theme: "city_street",
    world_physics: "normal",
    shot_type: "medium",
    camera_motion: "zoom_in",
    stickman_anim: "shock_jump",
    stickman_x: 0.5,
    stickman_y: 0.67,
    stickman_scale: state.project.character?.scale || 1.05,
    sfx: "whoosh",
    sfx_cues: [{ id: `cue_${n}_1`, type: "whoosh", offset_s: 0.0, anchor: "start", volume: 0.45 }],
    duration_s: 4.0,
    _refresh_prompts: true,
  });
  renderGraph();
  scheduleSaveProject();
}

function openSequencePlayerModal() {
  const scenes = state.project?.scenes || [];
  if (!scenes.length) {
    toast("Chưa có Shot nào để phát Sequence!", "warn");
    return;
  }
  const existing = document.getElementById("seqPlayerModal");
  if (existing) existing.remove();

  const modal = document.createElement("div");
  modal.id = "seqPlayerModal";
  modal.style.cssText = "position:fixed;inset:0;z-index:9999;background:rgba(4,6,12,0.86);backdrop-filter:blur(8px);display:flex;align-items:center;justify-content:center;padding:16px;";
  modal.innerHTML = `
    <div style="width:min(420px,96vw);background:#0f131f;border:1px solid #27314a;border-radius:14px;box-shadow:0 24px 64px rgba(0,0,0,0.7);display:flex;flex-direction:column;overflow:hidden;">
      <div style="display:flex;align-items:center;justify-content:space-between;padding:10px 14px;border-bottom:1px solid #1f273b;background:#141a29;">
        <div>
          <div style="font-size:12px;font-weight:700;letter-spacing:0.06em;color:#e2e8f0;">SEQUENCE PREVIEW // 9:16 DIVE FLOW</div>
          <div id="seqHudMeta" style="font-size:10px;color:#94a3b8;margin-top:2px;">SHOT 01 / ${String(scenes.length).padStart(2, "0")}</div>
        </div>
        <button id="seqCloseBtn" class="btn-xs btn-ghost" title="Đóng">✕</button>
      </div>
      <div style="position:relative;display:flex;justify-content:center;background:#070910;padding:10px 10px 6px;">
        <canvas id="seqPlayerCanvas" width="360" height="640" style="width:288px;height:512px;border-radius:10px;border:1px solid #263149;background:#090b12;"></canvas>
      </div>
      <div style="padding:8px 14px 12px;display:flex;flex-direction:column;gap:8px;">
        <div style="height:4px;background:#1e2638;border-radius:999px;overflow:hidden;">
          <div id="seqProgBar" style="height:100%;width:0%;background:linear-gradient(90deg,#38bdf8,#a855f7);transition:width 60ms linear;"></div>
        </div>
        <div id="seqNarrationText" style="font-size:11px;line-height:1.4;color:#cbd5e1;min-height:32px;background:#141926;padding:6px 8px;border-radius:6px;border:1px solid #1f283c;"></div>
        <div style="display:flex;align-items:center;justify-content:space-between;gap:6px;">
          <div style="display:flex;gap:6px;">
            <button id="seqPrevBtn" class="btn-xs btn-ghost">⏮ Prev</button>
            <button id="seqToggleBtn" class="btn-xs btn-primary">⏸ Pause</button>
            <button id="seqNextBtn" class="btn-xs btn-ghost">Next ⏭</button>
          </div>
          <span id="seqTimeLabel" style="font-size:10px;font-family:monospace;color:#94a3b8;">0.0s / 0.0s</span>
        </div>
      </div>
    </div>
  `;
  document.body.appendChild(modal);

  const canvas = modal.querySelector("#seqPlayerCanvas");
  const hudMeta = modal.querySelector("#seqHudMeta");
  const narBox = modal.querySelector("#seqNarrationText");
  const progBar = modal.querySelector("#seqProgBar");
  const timeLbl = modal.querySelector("#seqTimeLabel");
  const toggleBtn = modal.querySelector("#seqToggleBtn");

  const durs = scenes.map((s) => Math.max(1.0, Number(s.duration_s || 4.0)));
  const totalDur = durs.reduce((a, b) => a + b, 0);
  const seq = { idx: 0, localT: 0, playing: true, lastMs: performance.now(), rafId: 0, closed: false };

  const updateHud = (sc, dur) => {
    const num = String(seq.idx + 1).padStart(2, "0");
    const tot = String(scenes.length).padStart(2, "0");
    const trOut = sc.transition_out || scenes[seq.idx + 1]?.transition_in || "cut_clean";
    hudMeta.textContent = `SHOT ${num}/${tot} • ${sc.world_theme || "city_street"} • ${sc.shot_type || "medium"} • OUT: ${trOut}`;
    narBox.textContent = sc.narration || sc.title || "(Không có lời thoại)";
    let elapsedTotal = seq.localT;
    for (let i = 0; i < seq.idx; i++) elapsedTotal += durs[i];
    progBar.style.width = `${Math.min(100, (elapsedTotal / Math.max(0.1, totalDur)) * 100).toFixed(1)}%`;
    timeLbl.textContent = `${elapsedTotal.toFixed(1)}s / ${totalDur.toFixed(1)}s (s=${seq.localT.toFixed(1)}/${dur.toFixed(1)})`;
  };

  const drawCurrent = () => {
    const sc = scenes[seq.idx] || scenes[0];
    const dur = durs[seq.idx] || 4.0;
    const spec = buildShotPreviewSpec(sc, seq.idx, 360, 640, seq.playing);
    if (spec) {
      spec.overrideLocalT = seq.localT;
      window.StickmanPreview.renderFrame(canvas, spec, seq.localT, null);
    }
    updateHud(sc, dur);
  };

  const closeModal = () => {
    seq.closed = true;
    if (seq.rafId) cancelAnimationFrame(seq.rafId);
    modal.remove();
  };

  modal.querySelector("#seqCloseBtn").addEventListener("click", closeModal);
  modal.addEventListener("click", (e) => {
    if (e.target === modal) closeModal();
  });
  toggleBtn.addEventListener("click", () => {
    seq.playing = !seq.playing;
    seq.lastMs = performance.now();
    toggleBtn.textContent = seq.playing ? "⏸ Pause" : "▶ Play";
    drawCurrent();
  });
  modal.querySelector("#seqPrevBtn").addEventListener("click", () => {
    seq.idx = (seq.idx - 1 + scenes.length) % scenes.length;
    seq.localT = 0;
    seq.lastMs = performance.now();
    drawCurrent();
  });
  modal.querySelector("#seqNextBtn").addEventListener("click", () => {
    seq.idx = (seq.idx + 1) % scenes.length;
    seq.localT = 0;
    seq.lastMs = performance.now();
    drawCurrent();
  });

  const tick = (nowMs) => {
    if (seq.closed || !document.body.contains(modal)) return;
    if (seq.playing) {
      const dt = Math.min(0.1, Math.max(0, (nowMs - seq.lastMs) / 1000.0));
      seq.lastMs = nowMs;
      seq.localT += dt;
      while (seq.localT >= durs[seq.idx]) {
        seq.localT -= durs[seq.idx];
        seq.idx = (seq.idx + 1) % scenes.length;
      }
      drawCurrent();
    } else {
      seq.lastMs = nowMs;
    }
    seq.rafId = requestAnimationFrame(tick);
  };

  drawCurrent();
  seq.rafId = requestAnimationFrame(tick);
}

async function createAndRunNewFlow() {
  beginRun("01 // GENERATING STORYBOARD...");
  try {
    const proj = await api("/api/projects/create", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        ...state.draft,
        active_nodes: [...ALL_NODE_IDS],
        edges: getDefaultEdges(),
      }),
    });
    if (state.stopRequested) return;
    await refreshProjectsDropdown(proj.id);
    await loadProject(proj.id);
    fitGraphToView();
    toast(`Created flow (${proj.elapsed_s || "?"}s via ${proj.model_used || "AI"}).`);
  } catch (err) {
    if (!isAbortError(err)) toast(err.message, true);
  } finally {
    endRun();
  }
}

async function createBlankFlow() {
  beginRun("00 // CREATING BLANK CANVAS...");
  try {
    const proj = await api("/api/projects/blank", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        topic: state.draft?.topic || "What if...",
        language: state.draft?.language || "English",
        active_nodes: [...ALL_NODE_IDS],
        edges: getDefaultEdges(),
        node_positions: getDefaultPositions(),
      }),
    });
    if (state.stopRequested) return;
    await refreshProjectsDropdown(proj.id);
    await loadProject(proj.id);
    fitGraphToView();
    toast("Created blank canvas.");
  } catch (err) {
    if (!isAbortError(err)) toast(err.message, true);
  } finally {
    endRun();
  }
}

async function regenerateCurrentProjectScript() {
  const topic = ($("nPromptTopic")?.value || "").trim();
  if (!topic) return toast("Enter a topic first.", true);
  const numScenes = parseInt($("nPromptCount").value, 10);
  const lang = $("nPromptLang").value;
  if (state.project) state.project.num_scenes = numScenes;

  state.runningNodes.add("node_script");
  state.runningNodes.add("node_cam_plan");
  drawWires();
  beginRun("01 // GENERATING CAMERA & MOTION PLAN (01B)...");
  try {
    if (!state.project?.id) {
      const blank = await api("/api/projects/blank", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          topic,
          num_scenes: numScenes,
          language: lang,
          bg_mode: state.bgDefaultMode,
          voice: $("nAudioVoice")?.value || "en-US-GuyNeural",
          speed: 1.05,
        }),
      });
      state.project = normalizeProject(blank);
    } else {
      state.project.topic = topic;
      state.project.language = lang;
      state.project.num_scenes = numScenes;
      await flushSave();
    }

    const updated = await api(`/api/projects/${state.project.id}/camera-plan`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ mode: "generate", topic, language: lang, num_scenes: numScenes }),
    });
    state.camPlanDirty = false;
    if (state.stopRequested) return null;
    if (!Array.isArray(updated.active_nodes)) updated.active_nodes = [...(state.project.active_nodes || ALL_NODE_IDS)];
    if (!updated.active_nodes.includes("node_cam_plan")) {
      updated.active_nodes.push("node_cam_plan");
    }
    if (!Array.isArray(updated.edges)) updated.edges = [...(state.project.edges || [])];
    if (!updated.edges.some((e) => (e.fromNode || e.from) === "node_script" && (e.toNode || e.to) === "node_cam_plan")) {
      updated.edges.push({
        id: "e_topic_camplan",
        fromNode: "node_script",
        fromPort: "topic_out",
        toNode: "node_cam_plan",
        toPort: "topic_plan_in",
        color: "#a855f7",
      });
    }
    state.project = normalizeProject(updated);
    scheduleSaveProject();
    await refreshProjectsDropdown(state.project.id);
    renderGraph();
    toast("Đã tạo Kịch Bản Góc Quay (01B)! Xem/sửa rồi bấm 'Áp Vào Shots & Tạo Script'.");
    return state.project;
  } catch (err) {
    if (!isAbortError(err)) {
      toast(err.message, true);
      throw err;
    }
    return null;
  } finally {
    state.runningNodes.delete("node_script");
    state.runningNodes.delete("node_story");
    state.runningNodes.delete("node_shots");
    syncRunningNodesUI();
    endRun();
  }
}

async function runVoices(onlySid = null) {
  await flushSave();
  if (state.stopRequested) return;
  if (!hasScriptToVoiceWire()) {
    toast("Chưa nối dây từ Full Script (02) vào Voiceover TTS (06)!", true);
    return;
  }
  state.runningNodes.add("node_voice");
  drawWires();
  beginRun("06 // SYNTHESIZING EDGE TTS VOICE & TIMING...");
  try {
    const res = await api(`/api/projects/${state.project.id}/voices`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        scene_id: onlySid,
        voice: state.project.voice,
        speed: state.project.speed || 1.05,
      }),
    });
    if (state.stopRequested) return;
    state.project = normalizeProject(res);
    renderGraph();
    toast("Voiceover & WordBoundary timings synced.");
  } catch (err) {
    if (!isAbortError(err)) {
      toast(err.message, true);
      throw err;
    }
  } finally {
    state.runningNodes.delete("node_voice");
    syncRunningNodesUI();
    endRun();
  }
}

async function runSyncProjectContext() {
  if (!state.project?.id) return;
  await flushSave();
  try {
    const updated = await api(`/api/projects/${state.project.id}/sync-context`, { method: "POST" });
    state.project = normalizeProject(updated);
    renderGraph();
    if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    toast(state.uiLang === "en" ? "Synced visuals & water/callout context to script!" : "Đã khớp bối cảnh, mực nước & kính lúp theo lời thoại!");
  } catch (err) {
    if (!isAbortError(err)) toast(err.message, true);
  }
}

async function runArchitectScenes(onlySid = null) {
  if (!state.project?.id) return;
  await flushSave();
  toast(onlySid ? "AI đang suy nghĩ dựng lại cảnh này..." : "AI đang suy nghĩ thiết kế Scene Graph đa lớp...");
  state.runningNodes.add("node_bg");
  syncRunningNodesUI();
  try {
    const updated = await api(`/api/projects/${state.project.id}/architect-scenes`, {
      method: "POST",
      body: JSON.stringify({ scene_id: onlySid, use_ai: true }),
    });
    state.project = normalizeProject(updated);
    renderGraph();
    if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    toast("AI đã dựng xong bố cục & Scene Graph!");
  } catch (err) {
    if (!isAbortError(err)) toast(err.message, true);
  } finally {
    state.runningNodes.delete("node_bg");
    syncRunningNodesUI();
  }
}

async function runAutoMatchAssets(onlySid = null) {
  await flushSave();
  if (state.stopRequested) return;
  state.runningNodes.add("node_bg");
  drawWires();
  beginRun("04 // AUTO-MATCHING MOVING VECTOR ASSETS...");
  try {
    const res = await api(`/api/projects/${state.project.id}/vector-assets/match`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ scene_id: onlySid }),
    });
    if (state.stopRequested) return;
    state.project = normalizeProject(res);
    renderGraph();
    if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    toast("Matched animated vector assets to script.");
  } catch (err) {
    if (!isAbortError(err)) toast(err.message, true);
  } finally {
    state.runningNodes.delete("node_bg");
    syncRunningNodesUI();
    endRun();
  }
}

async function runVectorBackgrounds(onlySid = null, forceReroll = false) {
  await flushSave();
  if (state.stopRequested) return;
  state.runningNodes.add("node_bg");
  drawWires();
  beginRun(forceReroll ? "04 // SHUFFLING VECTOR VARIANTS..." : "04 // GENERATING HUMAN-SCALE VECTOR BGs...");
  try {
    const startRes = await api(`/api/projects/${state.project.id}/vector-bgs`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ scene_id: onlySid, force_reroll: forceReroll }),
    });
    if (state.stopRequested) return;

    if (startRes.status === "running") {
      await new Promise((resolve, reject) => {
        clearInterval(state.bgPollTimer);
        state.activePollCancel = () => {
          clearInterval(state.bgPollTimer);
          state.bgPollTimer = null;
          reject(new DOMException("Aborted", "AbortError"));
        };
        state.bgPollTimer = setInterval(async () => {
          if (state.stopRequested) {
            clearInterval(state.bgPollTimer);
            state.bgPollTimer = null;
            state.activePollCancel = null;
            reject(new DOMException("Aborted", "AbortError"));
            return;
          }
          try {
            const st = await api(`/api/projects/${state.project.id}/bg-status`);
            if (st.status === "running") {
              setRunningBanner(true, `04 // ${st.message || "GENERATING SVG VECTOR"} (${st.pct || 0}%)`);
            } else if (st.status === "done") {
              clearInterval(state.bgPollTimer);
              state.bgPollTimer = null;
              state.activePollCancel = null;
              resolve(st);
            } else if (st.status === "cancelled") {
              clearInterval(state.bgPollTimer);
              state.bgPollTimer = null;
              state.activePollCancel = null;
              reject(new DOMException("Aborted", "AbortError"));
            } else if (st.status === "error") {
              clearInterval(state.bgPollTimer);
              state.bgPollTimer = null;
              state.activePollCancel = null;
              reject(new Error(st.error || "Vector SVG generation failed"));
            }
          } catch (e) {
            clearInterval(state.bgPollTimer);
            state.bgPollTimer = null;
            state.activePollCancel = null;
            reject(e);
          }
        }, 700);
      });
      if (state.stopRequested) return;
      await loadProject(state.project.id);
    }
    if (state.stopRequested) return;
    if (window.StickmanPreview) window.StickmanPreview.pokeAll();
    toast("Detailed SVG Vector backgrounds ready.");
  } catch (err) {
    if (!isAbortError(err)) toast(err.message, true);
  } finally {
    state.activePollCancel = null;
    state.runningNodes.delete("node_bg");
    syncRunningNodesUI();
    endRun();
  }
}

async function runBackgrounds(onlySid = null, forceNew = false) {
  await flushSave();
  if (state.stopRequested) return;
  state.runningNodes.add("node_bg");
  drawWires();
  beginRun(onlySid ? "03 // REGENERATING CLEAN AI BACKGROUND..." : "03 // GENERATING AI 2D BACKGROUNDS...");
  try {
    const startRes = await api(`/api/projects/${state.project.id}/backgrounds`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ scene_id: onlySid, force_new_seed: forceNew }),
    });
    if (state.stopRequested) return;

    if (startRes.status === "running") {
      await new Promise((resolve, reject) => {
        clearInterval(state.bgPollTimer);
        state.activePollCancel = () => {
          clearInterval(state.bgPollTimer);
          state.bgPollTimer = null;
          reject(new DOMException("Aborted", "AbortError"));
        };
        state.bgPollTimer = setInterval(async () => {
          if (state.stopRequested) {
            clearInterval(state.bgPollTimer);
            state.bgPollTimer = null;
            state.activePollCancel = null;
            reject(new DOMException("Aborted", "AbortError"));
            return;
          }
          try {
            const st = await api(`/api/projects/${state.project.id}/bg-status`);
            if (st.status === "running") {
              setRunningBanner(true, `03 // ${st.message || "GENERATING BG"} (${st.pct || 0}%)`);
            } else if (st.status === "done") {
              clearInterval(state.bgPollTimer);
              state.bgPollTimer = null;
              state.activePollCancel = null;
              resolve(st);
            } else if (st.status === "cancelled") {
              clearInterval(state.bgPollTimer);
              state.bgPollTimer = null;
              state.activePollCancel = null;
              reject(new DOMException("Aborted", "AbortError"));
            } else if (st.status === "error") {
              clearInterval(state.bgPollTimer);
              state.bgPollTimer = null;
              state.activePollCancel = null;
              reject(new Error(st.error || "Background generation failed"));
            }
          } catch (e) {
            clearInterval(state.bgPollTimer);
            state.bgPollTimer = null;
            state.activePollCancel = null;
            reject(e);
          }
        }, 1000);
      });
      if (state.stopRequested) return;
      await loadProject(state.project.id);
    } else if (startRes.scenes) {
      state.project = normalizeProject(startRes);
      renderGraph();
    }
    if (state.stopRequested) return;
    toast("Clean 2D backgrounds ready.");
  } catch (err) {
    if (!isAbortError(err)) toast(err.message, true);
  } finally {
    state.activePollCancel = null;
    state.runningNodes.delete("node_bg");
    syncRunningNodesUI();
    endRun();
  }
}

async function runAutoMatchSfx() {
  await flushSave();
  if (state.stopRequested) return;
  state.runningNodes.add("node_sfx");
  drawWires();
  beginRun("08 // AUTO-MATCHING THEME SFX...");
  try {
    const res = await api(`/api/projects/${state.project.id}/sfx/suggest`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({}),
    });
    if (state.stopRequested) return;
    state.project = normalizeProject(res);
    renderGraph();
    toast("Theme SFX cues matched to scenes.");
  } catch (err) {
    if (!isAbortError(err)) toast(err.message, true);
  } finally {
    state.runningNodes.delete("node_sfx");
    syncRunningNodesUI();
    endRun();
  }
}

async function uploadShotBackground(sid, file) {
  setRunningBanner(true, `03 // UPLOADING ${file.name}...`);
  try {
    const fd = new FormData();
    fd.append("file", file);
    const res = await api(`/api/projects/${state.project.id}/backgrounds/${sid}/upload`, {
      method: "POST",
      body: fd,
    });
    state.project = normalizeProject(res);
    renderGraph();
    toast(`Attached clean background: ${file.name}.`);
  } catch (err) {
    if (!isAbortError(err)) toast(err.message, true);
  } finally {
    if (!state.isRunning) setRunningBanner(false);
  }
}

async function uploadBgm(file) {
  const fd = new FormData();
  fd.append("file", file);
  const res = await api(`/api/projects/${state.project.id}/bgm`, { method: "POST", body: fd, noAbort: true });
  state.project = normalizeProject(res);
  renderGraph();
  toast(`Attached BGM: ${file.name}.`);
}

async function runRender() {
  await flushSave();
  if (state.stopRequested) return;
  if (!hasTypeConnection("node_shots", "node_output")) {
    toast("Chưa nối dây Video (05 // Shots) vào Final Output (09)!", true);
    return;
  }
  const renderFlags = {
    use_character: isAnyCharWired(),
    use_background: hasTypeConnection("node_bg", "node_shots") || hasTypeConnection("node_bg", "node_output"),
    use_voice: hasTypeConnection("node_voice", "node_output"),
    use_subtitles: (state.project?.subtitle_style?.enabled !== false) && hasTypeConnection("node_sub", "node_output"),
    use_sfx: (state.project?.sfx_enabled !== false) && hasTypeConnection("node_sfx", "node_output"),
  };
  syncWiredCharToProject();

  state.runningNodes.add("node_output");
  drawWires();
  beginRun("09 // RENDERING 1080x1920 MP4...");
  try {
    await api(`/api/projects/${state.project.id}/render`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(renderFlags),
    });
    if (state.stopRequested) return;
    await new Promise((resolve, reject) => {
      clearInterval(state.renderPollTimer);
      state.activePollCancel = () => {
        clearInterval(state.renderPollTimer);
        state.renderPollTimer = null;
        reject(new DOMException("Aborted", "AbortError"));
      };
      state.renderPollTimer = setInterval(async () => {
        if (state.stopRequested) {
          clearInterval(state.renderPollTimer);
          state.renderPollTimer = null;
          state.activePollCancel = null;
          reject(new DOMException("Aborted", "AbortError"));
          return;
        }
        try {
          const st = await api(`/api/projects/${state.project.id}/render-status`);
          if (st.status === "running") setRunningBanner(true, `08 // ${st.message} (${st.pct || 0}%)`);
          else if (st.status === "done") {
            clearInterval(state.renderPollTimer);
            state.renderPollTimer = null;
            state.activePollCancel = null;
            resolve(st);
          } else if (st.status === "cancelled") {
            clearInterval(state.renderPollTimer);
            state.renderPollTimer = null;
            state.activePollCancel = null;
            reject(new DOMException("Aborted", "AbortError"));
          } else if (st.status === "error") {
            clearInterval(state.renderPollTimer);
            state.renderPollTimer = null;
            state.activePollCancel = null;
            reject(new Error(st.error));
          }
        } catch (e) {
          clearInterval(state.renderPollTimer);
          state.renderPollTimer = null;
          state.activePollCancel = null;
          reject(e);
        }
      }, 750);
    });
    if (state.stopRequested) return;
    await refreshProjectsDropdown(state.project.id);
    await loadProject(state.project.id);
    toast("Final 1080x1920 MP4 rendered.");
  } catch (err) {
    if (!isAbortError(err)) {
      toast(err.message, true);
      throw err;
    }
  } finally {
    state.activePollCancel = null;
    state.runningNodes.delete("node_output");
    syncRunningNodesUI();
    endRun();
  }
}

async function runFullPipeline() {
  if (!state.project) return createAndRunNewFlow();
  beginRun("RUNNING FULL PIPELINE...");
  try {
    if (hasTypeConnection("node_voice", "node_output")) {
      if (!hasScriptToVoiceWire()) {
        toast("Chưa nối dây Script (02) vào Voiceover (06) — bỏ qua tạo giọng đọc hoặc hãy nối dây rồi chạy lại.", true);
        return;
      }
      await runVoices(null);
      if (state.stopRequested) return;
    }
    if (
      (hasTypeConnection("node_bg", "node_shots") || hasTypeConnection("node_bg", "node_output")) &&
      (state.bgDefaultMode === "ai_flat_2d" || state.project.scenes.some((s) => s.bg_mode === "ai_flat_2d" && !s.bg_file))
    ) {
      await runBackgrounds(null, false);
      if (state.stopRequested) return;
    }
    if (hasTypeConnection("node_sfx", "node_output")) {
      await runAutoMatchSfx();
      if (state.stopRequested) return;
    }
    await runRender();
  } catch (err) {
    if (!isAbortError(err)) toast(err.message, true);
  } finally {
    endRun();
  }
}

// ══════════════════════════════════════════════════════════════════════════════
// 8. INIT & GLOBAL CANVAS PAN / ZOOM / DOCK CONTROLS
// ══════════════════════════════════════════════════════════════════════════════

async function refreshProjectsDropdown(selectId = null) {
  const res = await api("/api/projects");
  state.projects = res.projects || [];
  const sel = $("projectSelect");
  sel.innerHTML = state.projects.length
    ? state.projects.map((p) => `<option value="${p.id}">${esc(p.title)} (${p.scene_count} shots)</option>`).join("")
    : `<option value="">No Flows</option>`;
  if (selectId) sel.value = selectId;
}

async function loadProject(pid) {
  const raw = await api(`/api/projects/${pid}`);
  state.project = normalizeProject(raw);
  const hasAiBg = state.project.scenes.some((s) => s.bg_mode === "ai_flat_2d");
  state.bgDefaultMode = hasAiBg ? "ai_flat_2d" : "vector_2d";
  $("projectSelect").value = state.project.id;
  $("inspectorDrawer").classList.add("hidden");
  renderGraph();
}

async function init() {
  state.config = await api("/api/config");
  $("apiBadgeText").textContent = state.config.has_api_key ? `KEY: ${state.config.masked_key}` : "AUTO FREE";

  await refreshProjectsDropdown();
  if (state.projects.length > 0) {
    await loadProject(state.projects[0].id);
    setTimeout(fitGraphToView, 60);
  } else {
    renderGraph();
  }

  bindGlobalListeners();
  applyTransform();
}

function bindGlobalListeners() {
  const vp = $("canvasViewport");

  // Wire endpoint handle dragging (move attachment point anywhere around a node OR reconnect magnetically) + Wire selection
  $("wiresSvg").addEventListener("mousedown", (e) => {
    const handle = e.target.closest(".wire-handle");
    if (handle && state.project) {
      e.stopPropagation();
      e.preventDefault();
      const edgeId = handle.dataset.edgeId;
      const end = handle.dataset.end; // "from" | "to"
      const edge = (state.project.edges || []).find((ed) => ed.id === edgeId);
      if (!edge) return;
      state.selectedEdgeId = edgeId;
      const fn = edge.fromNode || edge.from;
      const tn = edge.toNode || edge.to;
      const fixedNode = end === "to" ? fn : tn;
      const fixedPort = end === "to" ? edge.fromPort : edge.toPort;
      const fixedAnchor = end === "to" ? edge.fromAnchor : edge.toAnchor;
      const pFixed = getEdgeEndpointWorldXY(fixedNode, fixedPort, fixedAnchor);
      if (!pFixed) return;

      const previewWire = $("previewWire");
      if (previewWire) {
        previewWire.setAttribute("stroke", edge.color || "#71717a");
        previewWire.classList.remove("hidden");
      }

      let hovCard = null;
      const findMagCard = (cx, cy) => {
        const el = document.elementFromPoint(cx, cy);
        const direct = el?.closest?.(".node-card");
        if (direct && direct.dataset.nid !== fixedNode) return direct;
        let best = null;
        let bestD = 26;
        document.querySelectorAll(".node-card").forEach((c) => {
          if (c.dataset.nid === fixedNode) return;
          const r = c.getBoundingClientRect();
          const dx = Math.max(r.left - cx, 0, cx - r.right);
          const dy = Math.max(r.top - cy, 0, cy - r.bottom);
          const d = Math.hypot(dx, dy);
          if (d <= bestD) { bestD = d; best = c; }
        });
        return best;
      };

      const onMove = (me) => {
        const vpRect = $("canvasViewport").getBoundingClientRect();
        let targetXY = {
          x: (me.clientX - vpRect.left - state.panX) / state.zoom,
          y: (me.clientY - vpRect.top - state.panY) / state.zoom,
          side: null,
        };
        const c = findMagCard(me.clientX, me.clientY);
        if (hovCard && hovCard !== c) hovCard.classList.remove("wire-drop-target");
        hovCard = c;
        if (hovCard) {
          hovCard.classList.add("wire-drop-target");
          const bord = clientToCardBorderAnchor(hovCard, me.clientX, me.clientY);
          const snapped = getEdgeEndpointWorldXY(hovCard.dataset.nid, null, bord);
          if (snapped) targetXY = snapped;
        }
        const pw = $("previewWire");
        if (pw) {
          const pA = end === "to" ? pFixed : targetXY;
          const pB = end === "to" ? targetXY : pFixed;
          pw.setAttribute("d", bezierPathD(pA, pB, pA.side || "right", pB.side || "left"));
        }
      };

      const onUp = (ue) => {
        window.removeEventListener("mousemove", onMove);
        window.removeEventListener("mouseup", onUp);
        window.removeEventListener("blur", onUp);
        document.querySelectorAll(".node-card.wire-drop-target").forEach((c) => c.classList.remove("wire-drop-target"));
        const pw = $("previewWire");
        if (pw) { pw.classList.add("hidden"); pw.setAttribute("d", ""); }

        const dropCard = findMagCard(ue.clientX, ue.clientY);
        if (dropCard) {
          const newNid = dropCard.dataset.nid;
          const newAnchor = clientToCardBorderAnchor(dropCard, ue.clientX, ue.clientY);
          const candFn = end === "from" ? newNid : fn;
          const candTn = end === "to" ? newNid : tn;
          const candFp = end === "from" ? (newNid !== fn ? null : edge.fromPort) : edge.fromPort;
          const candTp = end === "to" ? (newNid !== tn ? null : edge.toPort) : edge.toPort;
          const candFa = end === "from" ? newAnchor : (edge.fromAnchor || null);
          const candTa = end === "to" ? newAnchor : (edge.toAnchor || null);
          const oriented = orientEdgeByPipeline(candFn, candFp, candTn, candTp, edge.color, candFa, candTa, state.project);
          edge.fromNode = oriented.fromNode;
          edge.fromPort = oriented.fromPort;
          edge.toNode = oriented.toNode;
          edge.toPort = oriented.toPort;
          edge.color = oriented.color;
          if (!oriented.wasReversed && oriented.fromAnchor) edge.fromAnchor = oriented.fromAnchor; else delete edge.fromAnchor;
          if (!oriented.wasReversed && oriented.toAnchor) edge.toAnchor = oriented.toAnchor; else delete edge.toAnchor;
          propagateWireOnConnect(edge.fromNode, edge.toNode);
          renderGraph();
          scheduleSaveProject();
        }
      };

      window.addEventListener("mousemove", onMove);
      window.addEventListener("mouseup", onUp);
      window.addEventListener("blur", onUp);
      return;
    }

    const hit = e.target.closest(".wire-hit");
    if (!hit) return;
    e.stopPropagation();
    state.selectedEdgeId = hit.dataset.edgeId;
    state.selectedNodeId = null;
    document.querySelectorAll(".node-card").forEach((c) => c.classList.remove("selected"));
    drawWires();
  });

  $("wireDisconnectBtn").addEventListener("click", (e) => {
    e.stopPropagation();
    deleteSelectedEdge();
  });

  vp.addEventListener("mousedown", (e) => {
    const onNode = e.target.closest(".node-card");
    const onWire = e.target.closest(".wire-hit, .wire-handle, #wireDisconnectBtn");
    if (!onNode && !onWire) {
      $("inspectorDrawer").classList.add("hidden");
      document.querySelectorAll(".node-card").forEach((c) => c.classList.remove("selected"));
      state.selectedNodeId = null;
      state.selectedEdgeId = null;
      drawWires();
    }
    if ((onNode || onWire) && state.toolMode !== "pan" && !state.spaceHeld && e.button !== 1) return;
    e.preventDefault();
    vp.classList.add("panning");
    const sx = e.clientX, sy = e.clientY;
    const ox = state.panX, oy = state.panY;
    const onMove = (me) => {
      state.panX = ox + (me.clientX - sx);
      state.panY = oy + (me.clientY - sy);
      applyTransform();
    };
    const onUp = () => {
      vp.classList.remove("panning");
      window.removeEventListener("mousemove", onMove);
      window.removeEventListener("mouseup", onUp);
    };
    window.addEventListener("mousemove", onMove);
    window.addEventListener("mouseup", onUp);
  });

  // Guard wheel zoom inside scrollable inner node lists and textareas
  vp.addEventListener(
    "wheel",
    (e) => {
      if (e.target.closest(".node-scroll, .script-list, textarea")) return;
      e.preventDefault();
      const rect = vp.getBoundingClientRect();
      const mx = e.clientX - rect.left, my = e.clientY - rect.top;
      const oldZ = state.zoom;
      const factor = e.deltaY < 0 ? 1.09 : 0.91;
      state.zoom = Math.max(0.32, Math.min(1.6, oldZ * factor));
      state.panX = mx - (mx - state.panX) * (state.zoom / oldZ);
      state.panY = my - (my - state.panY) * (state.zoom / oldZ);
      applyTransform();
    },
    { passive: false }
  );

  window.addEventListener("keydown", (e) => {
    if (["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) return;
    if ((e.key === "Delete" || e.key === "Backspace") && state.selectedEdgeId) {
      e.preventDefault();
      deleteSelectedEdge();
      return;
    }
    if (e.code === "Space") { state.spaceHeld = true; vp.classList.add("pan-mode"); }
    if (e.key === "v" || e.key === "V") setToolMode("select");
    if (e.key === "h" || e.key === "H") setToolMode("pan");
  });
  window.addEventListener("keyup", (e) => {
    if (e.code === "Space") {
      state.spaceHeld = false;
      if (state.toolMode !== "pan") vp.classList.remove("pan-mode");
    }
  });

  function setToolMode(m) {
    state.toolMode = m;
    $("toolSelect").classList.toggle("active", m === "select");
    $("toolPan").classList.toggle("active", m === "pan");
    vp.classList.toggle("pan-mode", m === "pan");
  }
  $("toolSelect").addEventListener("click", () => setToolMode("select"));
  $("toolPan").addEventListener("click", () => setToolMode("pan"));

  $("btnToggleWires").addEventListener("click", () => {
    state.wireMode = state.wireMode === "all" ? "selected" : "all";
    $("wireModeLabel").textContent = state.wireMode === "all" ? "Wires: All" : "Wires: Selected";
    $("btnToggleWires").classList.toggle("active", state.wireMode === "selected");
    drawWires();
  });

  $("btnZoomIn").addEventListener("click", () => { state.zoom = Math.min(1.6, state.zoom + 0.1); applyTransform(); });
  $("btnZoomOut").addEventListener("click", () => { state.zoom = Math.max(0.32, state.zoom - 0.1); applyTransform(); });
  $("btnFitView").addEventListener("click", fitGraphToView);

  $("btnAutoAlign").addEventListener("click", () => {
    if (!state.project) return;
    state.project.node_positions = getDefaultPositions();
    renderGraph();
    setTimeout(fitGraphToView, 30);
    scheduleSaveProject();
  });

  $("btnAddShotNode").addEventListener("click", addNewShot);
  $("projectSelect").addEventListener("change", (e) => e.target.value && loadProject(e.target.value));

  // UI Language Switcher (VI / EN)
  applyUiLanguage(state.uiLang);
  document.querySelectorAll("#uiLangSwitch .lang-btn").forEach((btn) => {
    btn.addEventListener("click", () => {
      applyUiLanguage(btn.dataset.lang);
      renderGraph();
      if (!$("inspectorDrawer")?.classList.contains("hidden") && state.inspectedShotIdx != null) {
        openShotInspector(state.inspectedShotIdx);
      }
    });
  });

  // New Flow menu (8-Node Template vs Blank Canvas)
  $("btnNewFlow").addEventListener("click", (e) => {
    e.stopPropagation();
    $("nodePaletteMenu")?.classList.add("hidden");
    $("newFlowMenu").classList.toggle("hidden");
  });
  $("btnNewTemplate").addEventListener("click", () => {
    $("newFlowMenu").classList.add("hidden");
    createAndRunNewFlow();
  });
  $("btnNewBlank").addEventListener("click", () => {
    $("newFlowMenu").classList.add("hidden");
    createBlankFlow();
  });
  $("btnEmptyCreate").addEventListener("click", createAndRunNewFlow);
  $("btnEmptyBlank")?.addEventListener("click", createBlankFlow);

  // Node Palette menu (+ Add Node)
  $("btnNodePalette").addEventListener("click", (e) => {
    e.stopPropagation();
    $("newFlowMenu")?.classList.add("hidden");
    renderNodePaletteMenu();
    $("nodePaletteMenu").classList.toggle("hidden");
  });

  document.addEventListener("mousedown", (e) => {
    if (!e.target.closest(".dropdown-wrap")) {
      $("newFlowMenu")?.classList.add("hidden");
    }
    if (!e.target.closest(".dock-popover-anchor")) {
      $("nodePaletteMenu")?.classList.add("hidden");
    }
  });

  $("btnRunAll").addEventListener("click", runFullPipeline);
  $("btnStopRun").addEventListener("click", stopAllRuns);
  $("btnBannerStop").addEventListener("click", stopAllRuns);

  $("btnDeleteFlow").addEventListener("click", async () => {
    if (!state.project || !confirm("Delete this flow?")) return;
    await api(`/api/projects/${state.project.id}`, { method: "DELETE" });
    await refreshProjectsDropdown();
    if (state.projects.length) await loadProject(state.projects[0].id);
    else { state.project = null; renderGraph(); }
  });

  $("btnCloseDrawer").addEventListener("click", () => $("inspectorDrawer").classList.add("hidden"));

  // API Modal
  $("apiConfigBtn").addEventListener("click", () => $("apiModal").classList.remove("hidden"));
  $("btnCloseApiModal").addEventListener("click", () => $("apiModal").classList.add("hidden"));
  $("btnSaveApiKey").addEventListener("click", async () => {
    const res = await api("/api/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ api_key: $("apiKeyInput").value.trim() }),
    });
    $("apiKeyInput").value = "";
    $("apiBadgeText").textContent = res.has_api_key ? `KEY: ${res.masked_key}` : "AUTO FREE";
    $("apiModal").classList.add("hidden");
    toast("API Key updated.");
  });
  $("btnClearApiKey").addEventListener("click", async () => {
    await api("/api/config", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ clear_key: true }),
    });
    $("apiBadgeText").textContent = "AUTO FREE";
    $("apiModal").classList.add("hidden");
    toast("Switched to Zero-Key Free mode.");
  });

  window.addEventListener("resize", () => requestAnimationFrame(drawWires));
}

document.addEventListener("DOMContentLoaded", init);
