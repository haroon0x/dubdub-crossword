/* dubdub crossword engine: minimal editorial viewer */
(function () {
  "use strict";

  const DATA = window.CROSSWORD_VIEW || { runs: [], news: {}, modules: [], config: {}, project: {} };
  const RUNS = Array.isArray(DATA.runs) ? DATA.runs : [];
  const NEWS = DATA.news || {};
  const CONFIG = DATA.config || {};
  const TARGET_MIN = 5;
  const TARGET_MAX = 6;
  const TOTAL_WORDS = 8;

  const TABS = [
    { id: "story", label: "Story" },
    { id: "overview", label: "Overview" },
    { id: "grid", label: "Grid" },
    { id: "players", label: "Players" },
    { id: "creator", label: "Creator" },
    { id: "loop", label: "Loop" },
    { id: "news", label: "News" },
    { id: "system", label: "System" },
  ];

  const PERSONAS = [
    { id: "sports_fan", label: "Sports fan", short: "Sports", fav: ["sports"], limit: 3, color: "#3c6d94" },
    { id: "entertainment_fan", label: "Entertainment fan", short: "Entertainment", fav: ["entertainment"], limit: 4, color: "#9c5269" },
    { id: "current_affairs_fan", label: "Current affairs fan", short: "Current affairs", fav: ["current_affairs"], limit: 6, color: "#8a6b2c" },
  ];
  const PERSONA_BY_ID = {};
  PERSONAS.forEach(function (p) { PERSONA_BY_ID[p.id] = p; });

  const TOPIC_LABEL = { sports: "Sports", entertainment: "Entertainment", current_affairs: "Current affairs", other: "Other" };

  const PIPELINE = [
    { n: "01", title: "News", desc: "Dated corpus, cached.", mod: "crossword/news.py" },
    { n: "02", title: "Candidates", desc: "LLM proposes answers and clues.", mod: "crossword/creator.py" },
    { n: "03", title: "Grid", desc: "Filter, quota, 9x9 packing.", mod: "crossword/grid.py" },
    { n: "04", title: "Clues and sources", desc: "Join ids, positions, sources.", mod: "crossword/creator.py" },
    { n: "05", title: "Validate", desc: "check_puzzle rules must pass.", mod: "crossword/validate.py" },
    { n: "06", title: "Play and improve", desc: "Three plays, one policy update.", mod: "crossword/improve.py" },
  ];

  const SYSTEM_FLOW = [
    { n: "01", title: "News", desc: "One day of dated articles." },
    { n: "02", title: "Creator", desc: "Candidates, clues, sources." },
    { n: "03", title: "Grid", desc: "Packed 9x9, validated." },
    { n: "04", title: "Players", desc: "Three personas, one puzzle." },
    { n: "05", title: "Improver", desc: "Policy patch and memory." },
    { n: "06", title: "Final", desc: "Three unseen days." },
  ];

  const state = {
    runId: null,
    tab: "story",
    slide: 0,
    puzzleId: null,
    selectedWord: null,
    showAnswers: true,
    persona: "sports_fan",
    step: 0,
    timer: null,
    newsDate: null,
    newsTopic: "all",
    newsQuery: "",
    traceAgent: "all",
    animate: false,
  };

  // ---------- small helpers ----------
  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }
  function pretty(value) { return JSON.stringify(value, null, 2); }
  function hostOf(url) {
    try { return new URL(url).hostname.replace(/^www\./, ""); } catch (e) { return url || ""; }
  }
  function fmtDay(ts) {
    if (!ts) return "";
    const s = String(ts);
    const m = s.match(/^(\d{4}-\d{2}-\d{2})/);
    return m ? m[1] : s;
  }
  function fmtTs(ts) {
    if (!ts) return "";
    const d = new Date(ts);
    if (isNaN(d.getTime())) return String(ts);
    const pad = function (n) { return String(n).padStart(2, "0"); };
    return d.getUTCFullYear() + "-" + pad(d.getUTCMonth() + 1) + "-" + pad(d.getUTCDate()) + " " + pad(d.getUTCHours()) + ":" + pad(d.getUTCMinutes()) + " UTC";
  }
  function fmtBytes(n) {
    if (n == null) return "";
    if (n < 1024) return n + " B";
    if (n < 1048576) return (n / 1024).toFixed(1) + " KB";
    return (n / 1048576).toFixed(1) + " MB";
  }
  function humanKey(key) {
    const s = String(key).replace(/[_-]+/g, " ").trim();
    return s.charAt(0).toUpperCase() + s.slice(1);
  }
  function pct(n, d) { return d ? Math.round((100 * n) / d) + "%" : "0%"; }
  function kindLabel(kind) {
    const map = { loop: "Loop", final: "Final", ablation: "Ablation", experiment: "Experiment", sample: "Sample" };
    return map[kind] || humanKey(kind || "run");
  }
  function runOptionLabel(run) {
    if (run.is_sample) return "Sample puzzle";
    if (run.legacy) return run.name + " (legacy)";
    const date = run.manifest && run.manifest.started_at ? fmtDay(run.manifest.started_at) : "";
    const parts = [run.name, kindLabel(run.kind)];
    if (date) parts.push(date);
    return parts.join(" · ");
  }
  function moduleByPath(path) { return (DATA.modules || []).find(function (m) { return m.path === path; }); }
  function moduleStatus(path) { const m = moduleByPath(path); return m ? m.status : "missing"; }
  function statusTag(status) {
    if (status === "implemented") return '<span class="status-tag built">built</span>';
    if (status === "stub") return '<span class="status-tag stub">stub</span>';
    if (status === "missing") return '<span class="status-tag">missing</span>';
    return '<span class="status-tag">' + esc(status || "n/a") + "</span>";
  }
  function topicTag(topic) {
    const key = TOPIC_LABEL[topic] ? topic : "other";
    return '<span class="topic ' + key + '"><span class="dot"></span>' + esc(TOPIC_LABEL[key]) + "</span>";
  }
  function personaColor(id) { return (PERSONA_BY_ID[id] || {}).color || "#8a867d"; }
  function scoreBand(solved) {
    if (solved == null) return { cls: "", label: "" };
    if (solved >= TARGET_MIN && solved <= TARGET_MAX) return { cls: "in", label: "in band" };
    if (solved < TARGET_MIN) return { cls: "out", label: "below band" };
    return { cls: "out", label: "above band" };
  }
  function emptyState(title, text, action) {
    return '<div class="empty"><h3>' + esc(title) + "</h3>" + (text ? "<p>" + text + "</p>" : "") + (action || "") + "</div>";
  }
  function sampleButton(label) {
    const s = RUNS.find(function (r) { return r.is_sample; });
    if (!s) return "";
    return '<p><button type="button" class="link-btn" data-action="use-sample">' + esc(label || "Open the sample puzzle") + "</button></p>";
  }

  // ---------- run + puzzle selection ----------
  function currentRun() {
    return RUNS.find(function (r) { return r.run_id === state.runId; }) || RUNS[0] || null;
  }
  function puzzlesOf(run) { return (run && run.puzzles) || []; }
  function currentPuzzle() {
    const list = puzzlesOf(currentRun());
    if (!list.length) return null;
    return list.find(function (p) { return p.puzzle_id === state.puzzleId; }) || list[0];
  }
  function defaultRunId() {
    const live = RUNS.find(function (r) { return !r.is_sample && puzzlesOf(r).length > 0; });
    if (live) return live.run_id;
    const sample = RUNS.find(function (r) { return r.is_sample; });
    if (sample) return sample.run_id;
    return RUNS.length ? RUNS[RUNS.length - 1].run_id : null;
  }
  function resetPuzzleState() {
    stopPlay();
    state.puzzleId = null;
    state.selectedWord = null;
    state.step = 0;
    const p = currentPuzzle();
    state.puzzleId = p ? p.puzzle_id : null;
    if (p && p.words && p.words.length) state.selectedWord = p.words[0].id;
  }
  function switchRun(runId) {
    if (!RUNS.some(function (r) { return r.run_id === runId; })) return;
    state.runId = runId;
    resetPuzzleState();
    state.animate = true;
    renderChrome();
    render();
  }
  function switchTab(tab) {
    if (!TABS.some(function (t) { return t.id === tab; })) return;
    if (state.tab === tab) return;
    state.tab = tab;
    stopPlay();
    state.animate = true;
    if (location.hash !== "#" + tab) {
      try { history.replaceState(null, "", "#" + tab); } catch (e) { location.hash = tab; }
    }
    renderChrome();
    render();
    window.scrollTo({ top: 0, behavior: "auto" });
  }
  function openPuzzle(puzzleId, keepTab) {
    if (!puzzleId) return;
    state.puzzleId = puzzleId;
    const p = currentPuzzle();
    state.selectedWord = p && p.words && p.words.length ? p.words[0].id : null;
    state.step = 0;
    stopPlay();
    if (!keepTab) state.tab = "grid";
    state.animate = true;
    if (!keepTab && location.hash !== "#grid") {
      try { history.replaceState(null, "", "#grid"); } catch (e) {}
    }
    renderChrome();
    render();
    window.scrollTo({ top: 0, behavior: "auto" });
  }

  // ---------- grid geometry ----------
  function numbering(grid) {
    const nums = {};
    let n = 0;
    if (!grid || grid.length !== 9) return nums;
    for (let r = 0; r < 9; r++) {
      for (let c = 0; c < 9; c++) {
        if (grid[r][c] === "#" || grid[r][c] == null) continue;
        const acrossStart = (c === 0 || grid[r][c - 1] === "#") && c + 1 < 9 && grid[r][c + 1] !== "#";
        const downStart = (r === 0 || grid[r - 1][c] === "#") && r + 1 < 9 && grid[r + 1][c] !== "#";
        if (acrossStart || downStart) { n += 1; nums[r + "," + c] = n; }
      }
    }
    return nums;
  }
  function wordCells(word) {
    const cells = [];
    const dr = word.direction === "down" ? 1 : 0;
    const dc = word.direction === "across" ? 1 : 0;
    for (let i = 0; i < word.answer.length; i++) cells.push([word.row - 1 + dr * i, word.col - 1 + dc * i]);
    return cells;
  }
  function wordsAtCell(puzzle, r, c) {
    return (puzzle.words || []).filter(function (w) {
      return wordCells(w).some(function (cell) { return cell[0] === r && cell[1] === c; });
    });
  }
  function topicForCell(puzzle, r, c) {
    const ws = wordsAtCell(puzzle, r, c);
    return ws.length ? (ws[0].topic || "other") : "other";
  }
  function miniGridHTML(puzzle) {
    if (!puzzle || !puzzle.grid) return "";
    const cells = [];
    for (let r = 0; r < 9; r++) {
      for (let c = 0; c < 9; c++) {
        const ch = puzzle.grid[r] ? puzzle.grid[r][c] : "#";
        if (ch === "#" || ch == null) cells.push('<span class="mc block"></span>');
        else cells.push('<span class="mc ' + esc(topicForCell(puzzle, r, c)) + '"></span>');
      }
    }
    return '<div class="mini-grid" aria-hidden="true">' + cells.join("") + "</div>";
  }
  function gridHTML(puzzle, opts) {
    opts = opts || {};
    const grid = puzzle.grid || [];
    const nums = numbering(grid);
    const selectedId = opts.selectedWordId || null;
    const selWord = selectedId ? (puzzle.words || []).find(function (w) { return w.id === selectedId; }) : null;
    const selCells = new Set();
    if (selWord) wordCells(selWord).forEach(function (cell) { selCells.add(cell[0] + "," + cell[1]); });
    const startKey = selWord ? (selWord.row - 1) + "," + (selWord.col - 1) : null;
    const revealAll = opts.revealAll !== false;
    const revealCells = opts.revealCells || null;
    const interactive = opts.interactive !== false;
    const parts = [];
    for (let r = 0; r < 9; r++) {
      for (let c = 0; c < 9; c++) {
        const ch = grid[r] ? grid[r][c] : "#";
        const key = r + "," + c;
        if (!ch || ch === "#") { parts.push('<div class="cw-cell block" aria-hidden="true"></div>'); continue; }
        const classes = ["cw-cell"];
        if (selCells.has(key)) classes.push("word-hl");
        if (opts.highlightStart && key === startKey) classes.push("active");
        const canShow = revealAll || (revealCells && revealCells.has(key));
        if (!canShow) classes.push("hidden");
        const attrs = interactive
          ? ' data-action="cell" data-r="' + r + '" data-c="' + c + '" role="button" aria-label="Row ' + (r + 1) + ", column " + (c + 1) + '"'
          : "";
        parts.push('<div class="' + classes.join(" ") + '"' + attrs + '><span class="num">' + (nums[key] || "") + '</span><span class="letter">' + esc(ch) + "</span></div>");
      }
    }
    return '<div class="cw-grid">' + parts.join("") + "</div>";
  }

  // ---------- chrome ----------
  function renderFooter() {
    const gen = document.getElementById("gen");
    const meta = document.getElementById("project-meta");
    if (gen) gen.textContent = "Data built " + fmtTs(DATA.generated_at);
    if (meta) {
      const p = DATA.project || {};
      const bits = [];
      if (p.model) bits.push(esc(p.model));
      if (p.host) bits.push(esc(p.host));
      if (p.repo) bits.push('<a href="' + esc(p.repo) + '" target="_blank" rel="noopener">source</a>');
      meta.innerHTML = bits.join(" · ");
    }
  }
  function renderChrome() {
    if (document.body) document.body.classList.toggle("on-story", state.tab === "story");
    const select = document.getElementById("run-select");
    if (select) {
      select.innerHTML = RUNS.map(function (r) {
        return '<option value="' + esc(r.run_id) + '"' + (r.run_id === state.runId ? " selected" : "") + ">" + esc(runOptionLabel(r)) + "</option>";
      }).join("");
    }
    const tabs = document.getElementById("tabs");
    if (tabs) {
      tabs.innerHTML = TABS.map(function (t) {
        const active = state.tab === t.id;
        return '<button type="button" role="tab" aria-selected="' + (active ? "true" : "false") + '" data-tab="' + t.id + '" class="' + (active ? "active" : "") + '">' + esc(t.label) + "</button>";
      }).join("");
    }
    renderFooter();
  }
  function render() {
    const view = document.getElementById("view");
    if (!view) return;
    let html = "";
    if (state.tab === "story") html = renderStory();
    else if (state.tab === "overview") html = renderOverview();
    else if (state.tab === "grid") html = renderGrid();
    else if (state.tab === "players") html = renderPlayers();
    else if (state.tab === "creator") html = renderCreator();
    else if (state.tab === "loop") html = renderLoop();
    else if (state.tab === "news") html = renderNews();
    else html = renderSystem();
    view.innerHTML = html;
    if (state.animate) {
      state.animate = false;
      view.classList.add("animate");
      window.setTimeout(function () { view.classList.remove("animate"); }, 340);
    }
  }

  // ---------- overview ----------
  function runCounts(run) {
    const puzzles = puzzlesOf(run);
    const plays = puzzles.reduce(function (n, p) { return n + ((p.plays || []).length); }, 0) + ((run.plays || []).length);
    return {
      puzzles: puzzles.length,
      plays: plays,
      rounds: (run.rounds || []).length,
      log: (run.improvement_log || []).length,
      traces: (run.traces || []).length,
      news: (run.news_dates || []).length,
    };
  }
  function fact(label, value, mono) {
    if (value == null || value === "") return "";
    return '<div class="fact"><div class="k">' + esc(label) + '</div><div class="v' + (mono ? " mono" : "") + '">' + value + "</div></div>";
  }
  function summaryBlock(run) {
    const summary = run.manifest && run.manifest.summary;
    if (!summary || typeof summary !== "object") return "";
    const entries = Object.entries(summary);
    if (!entries.length) return "";
    const simple = entries.filter(function (e) { const v = e[1]; return v === null || ["string", "number", "boolean"].includes(typeof v); });
    const nested = entries.filter(function (e) { const v = e[1]; return !(v === null || ["string", "number", "boolean"].includes(typeof v)); });
    let html = '<section><div class="section-head"><h2 class="section-title">Summary</h2></div>';
    if (simple.length) {
      html += '<div class="meta-grid">' + simple.map(function (e) { return fact(humanKey(e[0]), esc(e[1] === null ? "none" : String(e[1])), e[0] === "imported_from" || e[0] === "model"); }).join("") + "</div>";
    }
    if (nested.length) {
      const obj = {};
      nested.forEach(function (e) { obj[e[0]] = e[1]; });
      html += '<pre class="code" style="margin-top:20px">' + esc(pretty(obj)) + "</pre>";
    }
    return html + "</section>";
  }
  function renderOverview() {
    const run = currentRun();
    if (!run) return emptyState("No runs yet", "Run <code>python scripts/build_viewer_data.py</code> after a run writes artifacts.");
    const m = run.manifest || {};
    const counts = runCounts(run);
    const kind = run.is_sample ? "Sample" : (run.legacy ? "Legacy " + kindLabel(run.kind) : kindLabel(run.kind));
    const status = m.status || "run";
    const notes = (m.notes || "").trim();
    const head = '<div class="page-head"><div class="page-head-main"><div class="eyebrow">' + esc(kind) + " · " + esc(status) + '</div><h1 class="display">' + esc(run.name || run.run_id) + "</h1>" +
      (notes ? '<p class="lede">' + esc(notes) + "</p>" : "") + "</div></div>";

    let body = '<div class="stack">' + head;

    const facts = [];
    if (!run.is_sample && !run.legacy) facts.push(fact("Run id", esc(run.run_id), true));
    facts.push(fact("Status", esc(status)));
    if (m.started_at) facts.push(fact("Started", esc(fmtTs(m.started_at))));
    if (m.finished_at) facts.push(fact("Finished", esc(fmtTs(m.finished_at))));
    if (m.model) facts.push(fact("Model", esc(m.model), true));
    if (m.base_url_host) facts.push(fact("Host", esc(m.base_url_host), true));
    if ((run.news_dates || []).length) facts.push(fact("Dates", esc(run.news_dates.join(", "))));
    if (m.git_commit) facts.push(fact("Commit", esc(m.git_commit), true));
    if (run.path) facts.push(fact(run.is_sample ? "File" : "Folder", esc(run.path), true));
    if (facts.length) body += '<div class="meta-grid">' + facts.join("") + "</div>";

    const tallies = [
      [counts.puzzles, "puzzles"], [counts.plays, "plays"], [counts.rounds, "rounds"],
      [counts.log, "log entries"], [counts.traces, "trace events"], [counts.news, "news days"],
    ].filter(function (t) { return t[0] > 0; });
    if (tallies.length) {
      body += '<div class="tallies">' + tallies.map(function (t) {
        return '<div class="tally"><div class="n">' + t[0] + '</div><div class="l">' + esc(t[1]) + "</div></div>";
      }).join("") + "</div>";
    }

    const puzzles = puzzlesOf(run);
    if (puzzles.length) {
      body += '<section><div class="section-head"><h2 class="section-title">Puzzles</h2><span class="kicker">' + puzzles.length + " in this run</span></div>" +
        '<div class="puzzle-list">' + puzzles.map(function (p) {
          const plays = (p.plays || []).length;
          const invalid = (p.validation || []).length > 0;
          return '<button type="button" class="puzzle-card" data-action="puzzle" data-puzzle-id="' + esc(p.puzzle_id) + '">' +
            miniGridHTML(p) +
            '<div><div class="pc-title">' + esc(p.label || p.puzzle_id) + "</div>" +
            '<div class="pc-meta">' + esc(p.news_date || "") + " · " + (p.words || []).length + " words" + (plays ? " · " + plays + " plays" : "") + (invalid ? " · invalid" : "") + "</div></div></button>";
        }).join("") + "</div></section>";
    }

    body += summaryBlock(run);

    const policy = run.policy && Object.keys(run.policy).length ? run.policy : null;
    const memory = (run.memory || "").trim();
    const config = run.config && Object.keys(run.config).length ? run.config : null;
    const prompts = run.prompts && Object.keys(run.prompts).length ? run.prompts : null;
    const files = run.files || [];
    if (policy || memory || config || prompts || files.length) {
      body += '<section><div class="section-head"><h2 class="section-title">Record</h2></div>';
      if (policy || memory) {
        body += '<div class="two-col">' +
          '<div><div class="label">Policy</div>' + (policy ? '<pre class="code">' + esc(pretty(policy)) + "</pre>" : '<p class="muted small">No policy snapshot.</p>') + "</div>" +
          '<div><div class="label">Memory</div>' + (memory ? '<pre class="code">' + esc(memory) + "</pre>" : '<p class="muted small">No memory snapshot.</p>') + "</div>" +
          "</div>";
      }
      if (config) body += '<details class="disclosure"><summary>Config</summary><div class="disclosure-body"><pre class="code">' + esc(pretty(config)) + "</pre></div></details>";
      if (prompts) body += '<details class="disclosure"><summary>Prompts</summary><div class="disclosure-body"><pre class="code">' + esc(pretty(prompts)) + "</pre></div></details>";
      body += '<details class="disclosure"><summary>Manifest</summary><div class="disclosure-body"><pre class="code">' + esc(pretty(m)) + "</pre></div></details>";
      if (files.length) {
        body += '<details class="disclosure"><summary>Files (' + files.length + ')</summary><div class="disclosure-body"><div class="file-list">' +
          files.map(function (f) { return "<span>" + esc(f.path) + '</span><span class="f-size">' + esc(fmtBytes(f.bytes)) + "</span>"; }).join("") +
          "</div></div></details>";
      }
      body += "</section>";
    } else if (!puzzles.length) {
      body += '<div class="notice">' + (counts.traces ? "This run holds traces only. Open <button type=\"button\" class=\"link-btn\" data-action=\"tab\" data-tab=\"creator\">Creator</button> to read them." : "No artifacts recorded in this run yet.") + "</div>";
    }

    body += "</div>";
    return body;
  }

  // ---------- grid ----------
  function gridCellClick(r, c) {
    const p = currentPuzzle();
    if (!p) return;
    const ws = wordsAtCell(p, r, c);
    if (!ws.length) return;
    const ids = ws.map(function (w) { return w.id; });
    if (state.selectedWord && ids.indexOf(state.selectedWord) !== -1 && ids.length > 1) {
      state.selectedWord = ids[(ids.indexOf(state.selectedWord) + 1) % ids.length];
    } else {
      state.selectedWord = ids[0];
    }
    render();
  }
  function selectWord(id) { state.selectedWord = id; render(); }
  function toggleAnswers() { state.showAnswers = !state.showAnswers; render(); }
  function puzzleSelectHTML(puzzle) {
    const list = puzzlesOf(currentRun());
    if (list.length < 2) return "";
    return '<select data-puzzle-select aria-label="Select puzzle">' + list.map(function (p) {
      return '<option value="' + esc(p.puzzle_id) + '"' + (puzzle && p.puzzle_id === puzzle.puzzle_id ? " selected" : "") + ">" + esc(p.label || p.puzzle_id) + "</option>";
    }).join("") + "</select>";
  }
  function renderGrid() {
    const run = currentRun();
    const p = currentPuzzle();
    if (!p) {
      return '<div class="stack"><div class="page-head"><div class="page-head-main"><div class="eyebrow">Grid</div><h1 class="display">No puzzle</h1></div></div>' +
        emptyState("This run has no puzzle files", "Puzzle JSON lives in the run's <code>puzzles/</code> folder. " + (run && run.is_sample ? "" : ""), state.runId !== "sample" ? sampleButton() : "") + "</div>";
    }
    const words = p.words || [];
    if (!state.selectedWord || !words.some(function (w) { return w.id === state.selectedWord; })) {
      state.selectedWord = words.length ? words[0].id : null;
    }
    const selWord = words.find(function (w) { return w.id === state.selectedWord; }) || null;
    const across = words.filter(function (w) { return w.direction === "across"; });
    const down = words.filter(function (w) { return w.direction === "down"; });
    const cellSet = new Set();
    let totalLetters = 0;
    words.forEach(function (w) {
      totalLetters += w.answer.length;
      wordCells(w).forEach(function (c) { cellSet.add(c[0] + "," + c[1]); });
    });
    const crossings = totalLetters - cellSet.size;
    const counts = { sports: 0, entertainment: 0, current_affairs: 0, other: 0 };
    words.forEach(function (w) { counts[w.topic] = (counts[w.topic] || 0) + 1; });
    const errs = p.validation || [];

    const clueGroup = function (title, list) {
      if (!list.length) return "";
      return '<div class="clue-group"><div class="spread"><span class="label">' + esc(title) + '</span><span class="kicker">' + list.length + '</span></div><div class="clue-list">' +
        list.map(function (w) {
          const active = w.id === state.selectedWord ? " active" : "";
          return '<button type="button" class="clue-item' + active + '" data-action="word" data-word="' + esc(w.id) + '">' +
            '<span class="cid">' + esc(w.id) + '</span><span class="ctext">' + esc(w.clue) + '</span><span class="clen">' + w.answer.length + "</span></button>";
        }).join("") + "</div></div>";
    };

    let inspector = '<div class="muted small">Select a cell or clue.</div>';
    if (selWord) {
      const src = selWord.source || {};
      const fullReaders = PERSONAS.filter(function (per) { return per.fav.indexOf(selWord.topic) !== -1; });
      const headReaders = PERSONAS.filter(function (per) { return per.fav.indexOf(selWord.topic) === -1; });
      const answer = state.showAnswers ? selWord.answer : "•".repeat(selWord.answer.length).split("").join(" ");
      inspector = '<div class="inspector">' +
        '<div class="spread"><span class="label">' + esc(selWord.id + " " + selWord.direction) + "</span>" + topicTag(selWord.topic) + "</div>" +
        '<div class="answer" aria-label="Answer' + (state.showAnswers ? "" : " hidden") + '">' + esc(answer) + "</div>" +
        '<div class="clue-line">' + esc(selWord.clue) + "</div>" +
        '<div class="source"><a class="src-title" href="' + esc(src.url || "#") + '" target="_blank" rel="noopener">' + esc(src.title || "Source article") + "</a>" +
        '<span class="src-meta">' + esc(hostOf(src.url)) + " · " + esc(src.published_date || "") + "</span></div>" +
        '<dl class="kv"><dt>Length</dt><dd>' + selWord.answer.length + " letters</dd>" +
        "<dt>Start</dt><dd>row " + selWord.row + ", column " + selWord.col + "</dd>" +
        "<dt>Full text</dt><dd>" + (fullReaders.length ? fullReaders.map(function (x) { return esc(x.label); }).join(", ") : "none") + "</dd>" +
        "<dt>Headlines</dt><dd>" + (headReaders.length ? headReaders.map(function (x) { return esc(x.label); }).join(", ") : "none") + "</dd></dl>" +
        "</div>";
    }

    const topicSummary = ["sports", "entertainment", "current_affairs"].filter(function (t) { return counts[t]; }).map(function (t) {
      return '<span class="topic ' + t + '"><span class="dot"></span>' + counts[t] + " " + esc(TOPIC_LABEL[t].toLowerCase()) + "</span>";
    }).join(" ");

    const validity = errs.length
      ? '<div class="validity"><span class="err">Invalid</span><span>' + esc(errs.slice(0, 2).join("; ")) + (errs.length > 2 ? " and " + (errs.length - 2) + " more" : "") + "</span></div>"
      : '<div class="validity"><span class="ok">Valid</span><span>check_puzzle rules</span></div>';

    const head = '<div class="page-head"><div class="page-head-main"><div class="eyebrow">' + esc(run && run.is_sample ? "Sample puzzle" : kindLabel(run && run.kind)) + " · " + esc(p.news_date || "") + '</div><h1 class="display">' + esc(p.label || p.puzzle_id) + '</h1><div class="meta-line">' + esc(p.puzzle_id) + " · " + words.length + " words · " + (p.plays || []).length + " plays</div></div>" +
      '<div class="row">' + puzzleSelectHTML(p) + '<button type="button" class="btn" data-action="toggle-answers" aria-pressed="' + (state.showAnswers ? "true" : "false") + '">' + (state.showAnswers ? "Hide answers" : "Show answers") + "</button></div></div>";

    return '<div class="stack">' + head +
      '<div class="cw-layout">' +
      '<div class="cw-grid-wrap"><div class="cw-board">' + gridHTML(p, { selectedWordId: state.selectedWord, revealAll: state.showAnswers, interactive: true, highlightStart: true }) + "</div>" +
      '<div class="grid-facts"><span><strong>' + words.length + "</strong> words</span><span><strong>" + crossings + "</strong> crossings</span><span>" + topicSummary + "</span></div>" + validity + "</div>" +
      '<div class="stack tight">' + inspector +
      '<div class="clues">' + clueGroup("Across", across) + clueGroup("Down", down) + "</div>" +
      "</div></div></div>";
  }

  // ---------- players ----------
  function playFor(puzzle, persona) {
    return ((puzzle && puzzle.plays) || []).find(function (p) { return p.persona === persona; }) || null;
  }
  function simulate(play, persona, puzzle, maxStep) {
    const limit = PERSONA_BY_ID[persona].limit;
    const answers = {};
    (puzzle.words || []).forEach(function (w) { answers[w.id] = w.answer; });
    const attempts = (play && play.attempts) || [];
    const n = maxStep == null ? attempts.length : Math.min(maxStep, attempts.length);
    let streak = 0, solved = 0, gaveUp = false;
    const solvedIds = new Set();
    const rows = [];
    let active = null;
    for (let i = 0; i < n; i++) {
      if (gaveUp) break;
      const a = attempts[i];
      const correct = a.guess === answers[a.word];
      if (correct) { streak = 0; solved += 1; solvedIds.add(a.word); } else { streak += 1; }
      if (streak >= limit) gaveUp = true;
      rows.push({ index: i, word: a.word, guess: a.guess, correct: correct, streak: streak, solved: solved, gaveUp: gaveUp });
      active = rows[rows.length - 1];
    }
    return { rows: rows, streak: streak, solved: solved, gaveUp: gaveUp, solvedIds: solvedIds, active: active, total: attempts.length, limit: limit };
  }
  function stopPlay() { if (state.timer) { clearInterval(state.timer); state.timer = null; } }
  function setPersona(pid) { stopPlay(); state.persona = pid; state.step = 0; render(); }
  function replayPrev() { stopPlay(); state.step = Math.max(0, state.step - 1); render(); }
  function replayNext() {
    stopPlay();
    const p = currentPuzzle();
    const play = p ? playFor(p, state.persona) : null;
    const total = play ? (play.attempts || []).length : 0;
    state.step = Math.min(total, state.step + 1);
    render();
  }
  function replayReset() { stopPlay(); state.step = 0; render(); }
  function replayPlay() {
    if (state.timer) { stopPlay(); render(); return; }
    const p = currentPuzzle();
    const play = p ? playFor(p, state.persona) : null;
    const total = play ? (play.attempts || []).length : 0;
    if (state.step >= total) state.step = 0;
    state.timer = setInterval(function () {
      if (state.step >= total) { stopPlay(); render(); return; }
      state.step += 1;
      render();
    }, 900);
    render();
  }
  function readingRows(puzzle) {
    const corpus = NEWS[puzzle.news_date];
    if (corpus && corpus.articles && corpus.articles.length) {
      return corpus.articles.map(function (a) {
        return { title: a.title, url: a.url, outlet: a.outlet, topic: a.topic, body: a.body || "" };
      });
    }
    const seen = {};
    const out = [];
    (puzzle.words || []).forEach(function (w) {
      const src = w.source || {};
      const key = (src.url || "") + "|" + (src.title || "");
      if (seen[key]) return;
      seen[key] = true;
      out.push({ title: src.title || "", url: src.url || "", outlet: hostOf(src.url), topic: w.topic, body: "" });
    });
    return out;
  }
  function readingTable(puzzle, persona) {
    const rows = readingRows(puzzle);
    if (!rows.length) return '<p class="muted small">No news corpus cached for this date.</p>';
    const meta = PERSONA_BY_ID[persona];
    const fullCount = rows.filter(function (r) { return meta.fav.indexOf(r.topic) !== -1; }).length;
    return '<div class="kicker" style="margin-bottom:10px">' + fullCount + " read in full · " + (rows.length - fullCount) + " headlines only</div>" +
      '<div class="table-wrap"><table class="table"><thead><tr><th>Article</th><th>Topic</th><th>Access</th></tr></thead><tbody>' +
      rows.map(function (r) {
        const full = meta.fav.indexOf(r.topic) !== -1;
        const body = r.body
          ? '<details class="article-text"><summary>Read full text</summary><div class="body-text">' + esc(r.body) + "</div></details>"
          : "";
        return '<tr><td><a href="' + esc(r.url) + '" target="_blank" rel="noopener">' + esc(r.title) + '</a><div class="faint tiny">' + esc(r.outlet || hostOf(r.url)) + "</div></td><td>" + topicTag(r.topic) + "</td><td>" +
          (full ? '<span class="mark hit">Full text</span>' + body : '<span class="mark none">Headline</span>') + "</td></tr>";
      }).join("") + "</tbody></table></div>";
  }
  function renderPlayers() {
    const run = currentRun();
    const p = currentPuzzle();
    if (!p) {
      return '<div class="stack"><div class="page-head"><div class="page-head-main"><div class="eyebrow">Players</div><h1 class="display">No puzzle</h1></div></div>' +
        emptyState("This run has no puzzle files", "Player replay needs a puzzle with play logs.", state.runId !== "sample" ? sampleButton() : "") + "</div>";
    }
    const plays = p.plays || [];
    const head = '<div class="page-head"><div class="page-head-main"><div class="eyebrow">' + esc(kindLabel(run && run.kind)) + " · " + esc(p.news_date || "") + '</div><h1 class="display">Players</h1><div class="meta-line">' + esc(p.label || p.puzzle_id) + " · target 5-6 of 8 per persona</div></div>" +
      '<div class="row">' + puzzleSelectHTML(p) + "</div></div>";
    if (!plays.length) {
      return '<div class="stack">' + head + emptyState("No plays recorded for " + (p.puzzle_id || "this puzzle"), "Play logs are embedded in the puzzle or stored under the run's <code>plays/</code> folder.") + "</div>";
    }
    if (!playFor(p, state.persona)) {
      const first = PERSONAS.find(function (x) { return playFor(p, x.id); });
      state.persona = first ? first.id : "sports_fan";
    }
    const play = playFor(p, state.persona);
    const attempts = (play && play.attempts) || [];
    if (state.step > attempts.length) state.step = attempts.length;
    const sim = simulate(play, state.persona, p, state.step);
    const meta = PERSONA_BY_ID[state.persona];
    const activeAttempt = sim.active;
    const activeWord = activeAttempt ? (p.words || []).find(function (w) { return w.id === activeAttempt.word; }) : null;
    const revealCells = new Set();
    sim.solvedIds.forEach(function (wid) {
      const w = (p.words || []).find(function (x) { return x.id === wid; });
      if (w) wordCells(w).forEach(function (c) { revealCells.add(c[0] + "," + c[1]); });
    });

    const personaCards = PERSONAS.map(function (per) {
      const pl = playFor(p, per.id);
      const sc = pl ? pl.words_solved : null;
      const band = scoreBand(sc);
      return '<button type="button" class="persona' + (per.id === state.persona ? " active" : "") + '" data-action="persona" data-persona="' + per.id + '" aria-pressed="' + (per.id === state.persona ? "true" : "false") + '">' +
        '<div class="p-name"><span class="dot" style="background:' + per.color + '"></span>' + esc(per.label) + "</div>" +
        '<div class="p-score">' + (sc == null ? "n/a" : sc + "<small>/ 8</small>") + (band.label ? '<span class="band ' + band.cls + '">' + esc(band.label) + "</span>" : "") + "</div>" +
        '<div class="p-note">Full text: ' + esc(per.fav[0].replace("_", " ")) + " · " + per.limit + " miss limit" + (pl && pl.gave_up ? " · gave up" : "") + "</div></button>";
    }).join("");

    const bandLeft = (TARGET_MIN / TOTAL_WORDS) * 100;
    const bandWidth = ((TARGET_MAX - TARGET_MIN + 1) / TOTAL_WORDS) * 100;
    const streakDots = [];
    for (let i = 0; i < meta.limit; i++) streakDots.push('<i class="' + (i < sim.streak ? "on" : "") + '"></i>');

    const attemptRows = attempts.map(function (a, i) {
      const word = (p.words || []).find(function (w) { return w.id === a.word; });
      const expected = word ? word.answer : "?";
      const correct = a.guess === expected;
      const cls = i === state.step - 1 ? " current" : (i >= state.step ? " future" : "");
      let stateHtml = "";
      if (i < state.step) {
        if (!a.guess) stateHtml = '<span class="state miss">pass</span>';
        else if (correct) stateHtml = '<span class="state hit">hit</span>';
        else stateHtml = '<span class="state miss">miss</span>';
      }
      return '<div class="attempt' + cls + '"><span class="idx">' + (i + 1) + '</span><span class="wid">' + esc(a.word) + '</span><span class="guess">' + (a.guess ? esc(a.guess) : '<span class="faint">(empty)</span>') + '<span class="truth">' + (i < state.step ? "vs " + esc(expected) : "") + "</span></span>" + stateHtml + "</div>";
    }).join("");

    let currentHtml = "";
    if (activeAttempt) {
      const correct = activeAttempt.correct;
      currentHtml = '<div class="current-attempt"><div><span class="ca-word">' + esc(activeAttempt.word) + '</span><span class="state ' + (correct ? "hit" : "miss") + '">' + (correct ? "hit" : (activeAttempt.guess ? "miss" : "pass")) + '</span></div>' +
        '<div class="ca-clue">' + esc(activeWord ? activeWord.clue : "") + "</div>" +
        '<div class="ca-line">guess <code>' + (activeAttempt.guess ? esc(activeAttempt.guess) : "(empty)") + "</code> · streak " + activeAttempt.streak + " / " + meta.limit + (activeAttempt.gaveUp ? " · gave up" : "") + "</div></div>";
    } else if (state.step >= attempts.length) {
      currentHtml = '<div class="current-attempt"><div class="ca-line">Final: ' + play.words_solved + " of 8 solved" + (play.gave_up ? ", gave up after " + meta.limit + " misses in a row" : "") + ".</div></div>";
    } else {
      currentHtml = '<div class="current-attempt"><div class="ca-line">Step 0 of ' + attempts.length + ". Press Play or Next.</div></div>";
    }

    const answers = {};
    (p.words || []).forEach(function (w) { answers[w.id] = w.answer; });
    const matrix = '<div class="table-wrap"><table class="table"><thead><tr><th>Persona</th>' + (p.words || []).map(function (w) { return "<th>" + esc(w.id) + "</th>"; }).join("") + "</tr></thead><tbody>" +
      PERSONAS.map(function (per) {
        const pl = playFor(p, per.id);
        const tried = {};
        ((pl && pl.attempts) || []).forEach(function (a) { if (a.guess === answers[a.word]) tried[a.word] = true; else if (!(a.word in tried)) tried[a.word] = false; });
        return "<tr><td>" + esc(per.label) + '<div class="faint tiny">' + (pl ? pl.words_solved + " / 8" : "no play") + "</div></td>" +
          (p.words || []).map(function (w) {
            if (tried[w.id] === true) return '<td><span class="mark hit">solved</span></td>';
            if (tried[w.id] === false) return '<td><span class="mark miss">missed</span></td>';
            return '<td><span class="mark none">-</span></td>';
          }).join("") + "</tr>";
      }).join("") + "</tbody></table></div>";

    return '<div class="stack">' + head +
      '<div class="personas">' + personaCards + "</div>" +
      '<div class="replay-layout">' +
      "<div>" +
      '<div class="replay-controls"><button type="button" class="btn small" data-action="replay-reset">Reset</button><button type="button" class="btn small" data-action="replay-prev"' + (state.step <= 0 ? " disabled" : "") + '>Prev</button>' +
      '<button type="button" class="btn small primary" data-action="replay-play">' + (state.timer ? "Pause" : "Play") + '</button><button type="button" class="btn small" data-action="replay-next"' + (state.step >= attempts.length ? " disabled" : "") + '>Next</button>' +
      '<span class="step-count">step ' + Math.min(state.step, attempts.length) + " / " + attempts.length + "</span></div>" +
      '<div class="cw-board">' + gridHTML(p, { selectedWordId: activeAttempt ? activeAttempt.word : null, revealAll: false, revealCells: revealCells, interactive: false }) + "</div>" +
      '<div class="replay-stat" style="margin-top:16px"><span>Solved <strong>' + sim.solved + "</strong> / 8</span><span>target 5-6</span></div>" +
      '<div class="bar"><div class="band" style="left:' + bandLeft + "%;width:" + bandWidth + '%"></div><div class="fill" style="width:' + pct(sim.solved, TOTAL_WORDS) + '"></div></div>' +
      '<div class="replay-stat"><span>Miss streak ' + sim.streak + " / " + meta.limit + '</span><span class="dots">' + streakDots.join("") + "</span></div>" +
      currentHtml +
      "</div>" +
      "<div>" +
      '<div class="spread" style="margin-bottom:10px"><span class="label">Attempts</span><span class="kicker">recorded ' + play.words_solved + " / 8" + (play.gave_up ? " · gave up" : "") + "</span></div>" +
      '<div class="attempt-list">' + attemptRows + "</div>" +
      '<p class="muted small" style="margin-top:18px">Each persona plans all eight guesses in one call and never sees revealed crossings.</p>' +
      "</div></div>" +

      '<section><div class="section-head"><h2 class="section-title">Solve matrix</h2></div>' + matrix + "</section>" +
      '<section><div class="section-head"><h2 class="section-title">Reading access</h2><span class="kicker">' + esc(meta.label) + "</span></div>" + readingTable(p, state.persona) + "</section>" +
      "</div>";
  }

  // ---------- creator ----------
  function renderCreator() {
    const run = currentRun();
    const p = currentPuzzle();
    const traces = (run && run.traces) || [];
    const model = (run && run.manifest && run.manifest.model) || (DATA.project || {}).model || "unset";
    const head = '<div class="page-head"><div class="page-head-main"><div class="eyebrow">' + esc(run ? (run.is_sample ? "Sample" : kindLabel(run.kind)) : "Run") + ' · creator</div><h1 class="display">Creator</h1>' +
      '<div class="meta-line">' + esc(model) + (p ? " · " + esc(p.puzzle_id) : "") + "</div></div>" +
      (p ? '<div class="row">' + puzzleSelectHTML(p) + "</div>" : "") + "</div>";

    const pipeline = '<div class="flow">' + PIPELINE.map(function (s) {
      const st = moduleStatus(s.mod);
      return '<div class="step"><div class="spread"><span class="n">' + s.n + "</span>" + statusTag(st) + "</div><h4>" + esc(s.title) + "</h4><p>" + esc(s.desc) + "</p></div>";
    }).join("") + "</div>";

    const agents = [];
    traces.forEach(function (t) { const a = t.agent || "event"; if (agents.indexOf(a) === -1) agents.push(a); });
    if (state.traceAgent !== "all" && agents.indexOf(state.traceAgent) === -1) state.traceAgent = "all";
    const filtered = state.traceAgent === "all" ? traces : traces.filter(function (t) { return (t.agent || "event") === state.traceAgent; });

    let tracesHtml;
    if (!traces.length) {
      tracesHtml = emptyState("No traces in this run", "LLM calls and agent events appear here once a run writes JSONL files under <code>traces/</code>.");
    } else {
      const filter = agents.length > 1
        ? '<div class="seg" role="group" aria-label="Filter traces by agent">' + ["all"].concat(agents).map(function (a) {
            return '<button type="button" class="' + (state.traceAgent === a ? "active" : "") + '" data-action="trace-agent" data-agent="' + esc(a) + '">' + esc(a === "all" ? "All" : a) + "</button>";
          }).join("") + "</div>"
        : "";
      tracesHtml = filter + '<div class="trace-list" style="margin-top:18px">' + filtered.slice().reverse().map(function (t) {
        const agent = t.agent || "event";
        const title = t.purpose || (t.event ? String(t.event).replace(/\./g, " ") : "event");
        const sub = [];
        if (t.round != null) sub.push("R" + t.round);
        if (t.model) sub.push(t.model);
        if (t.usage && (t.usage.total_tokens || t.usage.total_token_count)) sub.push((t.usage.total_tokens || t.usage.total_token_count) + " tok");
        if (t.elapsed_s != null) sub.push(Number(t.elapsed_s).toFixed(2) + " s");
        let body = "";
        if (t.system != null && t.system !== "") body += '<div><div class="block-label">System</div><pre class="code">' + esc(t.system) + "</pre></div>";
        if (t.prompt != null && t.prompt !== "") body += '<div><div class="block-label">Prompt</div><pre class="code">' + esc(t.prompt) + "</pre></div>";
        if (t.response != null && t.response !== "") body += '<div><div class="block-label">Response</div><pre class="code">' + esc(t.response) + "</pre></div>";
        if (t.data != null) body += '<div><div class="block-label">Data</div><pre class="code">' + esc(typeof t.data === "string" ? t.data : pretty(t.data)) + "</pre></div>";
        return '<details class="trace"><summary><span class="t-agent">' + esc(agent) + '</span><span class="t-title">' + esc(title) + "</span>" +
          (sub.length ? '<span class="t-sub">' + esc(sub.join(" · ")) + "</span>" : "") +
          '<span class="t-meta">' + esc(fmtTs(t.ts)) + "</span></summary>" +
          '<div class="trace-body">' + (body || '<span class="muted small">No payload.</span>') + "</div></details>";
      }).join("") + "</div>";
    }

    return '<div class="stack">' + head +
      '<section><div class="section-head"><h2 class="section-title">Pipeline</h2><span class="kicker">news to validated puzzle</span></div>' + pipeline + "</section>" +
      '<section><div class="section-head"><h2 class="section-title">Traces</h2><span class="kicker">' + traces.length + (traces.length === 1 ? " event" : " events") + "</span></div>" + tracesHtml + "</section>" +
      "</div>";
  }

  // ---------- loop ----------
  function scoresForRound(r) {
    const s = r.solved || {};
    const out = {};
    PERSONAS.forEach(function (per) { out[per.id] = typeof s[per.id] === "number" ? s[per.id] : null; });
    return out;
  }
  function flatten(obj, prefix, out) {
    out = out || {};
    prefix = prefix || "";
    Object.keys(obj || {}).forEach(function (k) {
      const key = prefix ? prefix + "." + k : k;
      const v = obj[k];
      if (v && typeof v === "object" && !Array.isArray(v)) flatten(v, key, out);
      else out[key] = v;
    });
    return out;
  }
  function policyDiff(before, after) {
    const a = flatten(before);
    const b = flatten(after);
    const keys = Array.from(new Set(Object.keys(a).concat(Object.keys(b)))).sort();
    const rows = [];
    keys.forEach(function (k) {
      if (JSON.stringify(a[k]) !== JSON.stringify(b[k])) rows.push({ key: k, before: a[k], after: b[k] });
    });
    return rows;
  }
  function fmtVal(v) {
    if (v === undefined) return "unset";
    if (typeof v === "string") return '"' + v + '"';
    return JSON.stringify(v);
  }
  function lineChart(rounds) {
    const W = 760, H = 272, padL = 34, padR = 22, padT = 30, padB = 46;
    const plotW = W - padL - padR;
    const plotH = H - padT - padB;
    const n = Math.max(rounds.length, 1);
    const x = function (i) { return padL + (n === 1 ? plotW / 2 : (plotW * i) / (n - 1)); };
    const y = function (v) { return padT + plotH - (v / 8) * plotH; };
    const bandTop = y(TARGET_MAX + 1);
    const bandBottom = y(TARGET_MIN);
    const font = "font-family='-apple-system,BlinkMacSystemFont,Segoe UI,sans-serif'";
    let svg = '<svg viewBox="0 0 ' + W + " " + H + '" role="img" aria-label="Solved words per round against the 5 to 6 target band">';
    svg += '<rect x="' + padL + '" y="' + bandTop + '" width="' + plotW + '" height="' + (bandBottom - bandTop) + '" fill="rgba(28,91,71,0.07)"/>';
    svg += '<line x1="' + padL + '" y1="' + bandBottom + '" x2="' + (W - padR) + '" y2="' + bandBottom + '" stroke="rgba(28,91,71,0.35)" stroke-width="1" stroke-dasharray="3 4"/>';
    svg += '<line x1="' + padL + '" y1="' + bandTop + '" x2="' + (W - padR) + '" y2="' + bandTop + '" stroke="rgba(28,91,71,0.35)" stroke-width="1" stroke-dasharray="3 4"/>';
    svg += "<text x='" + (W - padR) + "' y='" + (bandTop - 9) + "' fill='#1c5b47' font-size='10' text-anchor='end' " + font + " letter-spacing='0.08em'>TARGET 5-6</text>";
    for (let v = 0; v <= 8; v += 2) {
      svg += '<line x1="' + padL + '" y1="' + y(v) + '" x2="' + (W - padR) + '" y2="' + y(v) + '" stroke="#e1dfd6" stroke-width="1"/>';
      svg += "<text x='" + (padL - 10) + "' y='" + (y(v) + 3.5) + "' fill='#817c72' font-size='10' text-anchor='end' " + font + ">" + v + "</text>";
    }
    rounds.forEach(function (r, i) {
      const label = r.round != null ? "R" + r.round : String(i + 1);
      svg += "<text x='" + x(i) + "' y='" + (H - 20) + "' fill='#625f57' font-size='10.5' text-anchor='middle' " + font + ">" + esc(label) + "</text>";
      if (r.news_date) svg += "<text x='" + x(i) + "' y='" + (H - 6) + "' fill='#817c72' font-size='9.5' text-anchor='middle' " + font + ">" + esc(String(r.news_date).slice(5)) + "</text>";
    });
    let lx = padL;
    PERSONAS.forEach(function (per) {
      const pts = [];
      rounds.forEach(function (r, i) {
        const sc = scoresForRound(r)[per.id];
        if (sc != null) pts.push([x(i), y(sc), sc]);
      });
      if (pts.length > 1) {
        svg += '<polyline fill="none" stroke="' + per.color + '" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" points="' + pts.map(function (p) { return p[0] + "," + p[1]; }).join(" ") + '"/>';
      }
      pts.forEach(function (pt) {
        svg += '<circle cx="' + pt[0] + '" cy="' + pt[1] + '" r="3.6" fill="' + per.color + '" stroke="#fbfaf7" stroke-width="1.5"><title>' + esc(per.label + ": " + pt[2] + " of 8") + "</title></circle>";
      });
      svg += '<line x1="' + lx + '" y1="13" x2="' + (lx + 14) + '" y2="13" stroke="' + per.color + '" stroke-width="2"/><text x="' + (lx + 19) + '" y="16.5" fill="#625f57" font-size="10" ' + font + ">" + esc(per.short) + "</text>";
      lx += 128;
    });
    svg += "</svg>";
    return svg;
  }
  function roundTable(rounds) {
    return '<div class="table-wrap"><table class="table"><thead><tr><th>Round</th><th>Date</th>' +
      PERSONAS.map(function (per) { return "<th>" + esc(per.short) + "</th>"; }).join("") + "<th>In band</th></tr></thead><tbody>" +
      rounds.map(function (r, i) {
        const sc = scoresForRound(r);
        const inBand = PERSONAS.filter(function (per) { return sc[per.id] != null && sc[per.id] >= TARGET_MIN && sc[per.id] <= TARGET_MAX; }).length;
        return "<tr><td><strong>" + esc(r.round != null ? "R" + r.round : String(i + 1)) + "</strong></td><td>" + esc(r.news_date || "") + "</td>" +
          PERSONAS.map(function (per) {
            const v = sc[per.id];
            if (v == null) return '<td><span class="faint">-</span></td>';
            const cls = v >= TARGET_MIN && v <= TARGET_MAX ? "in" : "out";
            return '<td><span class="score ' + cls + '">' + v + "</span><span class=\"faint\"> / 8</span></td>";
          }).join("") +
          "<td>" + inBand + " / 3</td></tr>";
      }).join("") + "</tbody></table></div>";
  }
  function renderLoop() {
    const run = currentRun();
    const rounds = (run && run.rounds) || [];
    const log = (run && run.improvement_log) || [];
    const before = run && run.policy_before;
    const after = run && run.policy_after;
    const policy = (run && run.policy) || {};
    const memory = ((run && run.memory) || "").trim();
    const memoryBefore = ((run && run.memory_before) || "").trim();
    const head = '<div class="page-head"><div class="page-head-main"><div class="eyebrow">' + esc(run ? (run.is_sample ? "Sample" : kindLabel(run.kind)) : "Run") + ' · loop</div><h1 class="display">Learning loop</h1>' +
      '<div class="meta-line">Target band 5-6 of 8 · policy and memory are edited between rounds, no weights are trained</div></div></div>';

    let body = '<div class="stack">' + head;

    if (rounds.length) {
      body += '<section><div class="section-head"><h2 class="section-title">Scores</h2><span class="kicker">' + rounds.length + " rounds</span></div>" +
        '<div class="chart">' + lineChart(rounds) + "</div></section>" +
        '<section><div class="section-head"><h2 class="section-title">Rounds</h2></div>' + roundTable(rounds) + "</section>";
    } else {
      const dates = CONFIG.TRAINING_DATES || [];
      body += '<section><div class="notice">No rounds recorded in this run yet.</div>' +
        (dates.length ? '<div class="planned" style="margin-top:24px">' + dates.map(function (d, i) {
          return '<div class="step"><div class="r">R' + (i + 1) + '</div><div class="d">' + esc(d) + "</div></div>";
        }).join("") + "</div>" : "") + "</section>";
    }

    if (log.length) {
      body += '<section><div class="section-head"><h2 class="section-title">Improvement log</h2><span class="kicker">' + log.length + (log.length === 1 ? " entry" : " entries") + "</span></div>" +
        log.map(function (entry) {
          const roundNo = entry.round != null ? entry.round : (entry.round_no != null ? entry.round_no : null);
          const diag = entry.diagnosis || entry.change_summary || "";
          const changes = entry.changes || [];
          return '<div class="log-entry"><div class="le-head"><span class="le-round">' + (roundNo != null ? "Round " + esc(roundNo) : "Update") + '</span><span class="le-date">' + esc(entry.news_date || "") + "</span></div>" +
            (diag ? '<div class="diagnosis">' + esc(diag) + "</div>" : "") +
            (changes.length ? '<ul class="changes">' + changes.map(function (c) { return "<li>" + esc(c) + "</li>"; }).join("") + "</ul>" : "") +
            "</div>";
        }).join("") + "</section>";
    }

    body += '<section><div class="section-head"><h2 class="section-title">Policy</h2></div>';
    if (before && after && JSON.stringify(before) !== JSON.stringify(after)) {
      const rows = policyDiff(before, after);
      body += '<div class="policy-diff">' + rows.map(function (r) {
        return '<div class="diff-row"><span class="dk">' + esc(r.key) + '</span><span class="dv"><span class="old">' + esc(fmtVal(r.before)) + '</span> <span class="faint">to</span> <span class="new">' + esc(fmtVal(r.after)) + "</span></span></div>";
      }).join("") + "</div>" +
        '<details class="disclosure"><summary>Before and after</summary><div class="disclosure-body two-col"><pre class="code">' + esc(pretty(before)) + '</pre><pre class="code">' + esc(pretty(after)) + "</pre></div></details>";
    } else if (Object.keys(policy).length) {
      body += '<pre class="code">' + esc(pretty(policy)) + "</pre>";
    } else {
      body += '<p class="muted small">No policy snapshot in this run.</p>';
    }
    body += "</section>";

    if (memory) {
      body += '<section><div class="section-head"><h2 class="section-title">Memory</h2></div><pre class="code">' + esc(memory) + "</pre>";
      if (memoryBefore && memoryBefore !== memory) {
        body += '<details class="disclosure"><summary>Memory before</summary><div class="disclosure-body"><pre class="code">' + esc(memoryBefore) + "</pre></div></details>";
      }
      body += "</section>";
    }

    if (!rounds.length && !log.length && !Object.keys(policy).length && !memory) {
      body += emptyState("No loop artifacts", "Run the five-round loop or an experiment to fill this page.");
    }

    body += "</div>";
    return body;
  }

  // ---------- news ----------
  function newsDates() { return Object.keys(NEWS).sort(); }
  function newsListHTML() {
    const corpus = NEWS[state.newsDate];
    if (!corpus) return emptyState("No articles for this date", "");
    const q = state.newsQuery.trim().toLowerCase();
    const items = (corpus.articles || []).filter(function (a) {
      if (state.newsTopic !== "all" && a.topic !== state.newsTopic) return false;
      if (q && !((a.title || "") + " " + (a.body || "") + " " + (a.outlet || "")).toLowerCase().includes(q)) return false;
      return true;
    });
    if (!items.length) return emptyState("No matching articles", "Try another topic or search term.");
    return items.map(function (a) {
      const full = PERSONAS.filter(function (per) { return per.fav.indexOf(a.topic) !== -1; });
      const body = a.body || "";
      const preview = body.length > 240 ? body.slice(0, 240).replace(/\s+\S*$/, "") + "..." : body;
      return '<article class="article"><div class="a-meta">' + topicTag(a.topic) + "<span>" + esc(a.outlet || "") + "</span><span>" + esc(a.published_date || "") + "</span></div>" +
        '<h3><a href="' + esc(a.url || "#") + '" target="_blank" rel="noopener">' + esc(a.title || "") + "</a></h3>" +
        (preview ? '<p class="a-preview">' + esc(preview) + "</p>" : "") +
        '<div class="a-access">' + (full.length ? "Full text for " + full.map(function (p) { return p.label; }).join(", ") : "Headlines only") + "</div>" +
        (body ? '<details class="article-text"><summary>Full text</summary><div class="body-text">' + esc(body) + "</div></details>" : "") +
        "</article>";
    }).join("");
  }
  function renderNews() {
    const dates = newsDates();
    const run = currentRun();
    const head = '<div class="page-head"><div class="page-head-main"><div class="eyebrow">News</div><h1 class="display">News</h1><div class="meta-line">' + dates.length + " days cached" + (run && (run.news_dates || []).length ? " · this run uses " + esc(run.news_dates.join(", ")) : "") + "</div></div></div>";
    if (!dates.length) {
      return '<div class="stack">' + head + emptyState("No cached news", "Run <code>python run.py news 2026-12-30</code>, then rebuild viewer data.") + "</div>";
    }
    if (!state.newsDate || dates.indexOf(state.newsDate) === -1) state.newsDate = dates[dates.length - 1];
    const corpus = NEWS[state.newsDate] || { articles: [] };
    const articles = corpus.articles || [];
    const counts = { all: articles.length, sports: 0, entertainment: 0, current_affairs: 0, other: 0 };
    articles.forEach(function (a) { counts[a.topic] = (counts[a.topic] || 0) + 1; });
    const topics = ["all", "sports", "entertainment", "current_affairs"].concat(counts.other ? ["other"] : []);
    if (state.newsTopic !== "all" && topics.indexOf(state.newsTopic) === -1) state.newsTopic = "all";

    return '<div class="stack">' + head +
      '<div class="news-layout">' +
      '<div class="news-controls">' +
      '<select data-news-date aria-label="News date">' + dates.map(function (d) {
        return '<option value="' + esc(d) + '"' + (d === state.newsDate ? " selected" : "") + ">" + esc(d) + "</option>";
      }).join("") + "</select>" +
      '<div class="seg" role="group" aria-label="Filter by topic">' + topics.map(function (t) {
        return '<button type="button" class="' + (state.newsTopic === t ? "active" : "") + '" data-action="news-topic" data-news-topic="' + t + '">' + esc(t === "all" ? "All " + counts.all : (TOPIC_LABEL[t] || t) + " " + (counts[t] || 0)) + "</button>";
      }).join("") + "</div>" +
      '<input type="search" data-news-search placeholder="Search" aria-label="Search articles" value="' + esc(state.newsQuery) + '">' +
      "</div>" +
      '<div id="news-list">' + newsListHTML() + "</div>" +
      "</div></div>";
  }

  // ---------- system ----------
  function renderSystem() {
    const modules = DATA.modules || [];
    const built = modules.filter(function (m) { return m.status === "implemented"; }).length;
    const stubs = modules.filter(function (m) { return m.status === "stub"; }).length;
    const head = '<div class="page-head"><div class="page-head-main"><div class="eyebrow">System</div><h1 class="display">How it runs</h1>' +
      '<p class="lede">A day of news becomes a 9x9 puzzle. Three personas play it. An improver edits the creator policy for the next round.</p></div></div>';

    const flow = '<div class="flow">' + SYSTEM_FLOW.map(function (s) {
      return '<div class="step"><span class="n">' + s.n + "</span><h4>" + esc(s.title) + "</h4><p>" + esc(s.desc) + "</p></div>";
    }).join("") + "</div>";

    const moduleRows = modules.map(function (m) {
      return '<div class="module-row"><span class="m-path">' + esc(m.path) + '</span><span class="m-note">' + esc(m.note || "") + "</span>" + statusTag(m.status) + "</div>";
    }).join("");

    const symbolRows = modules.map(function (m) {
      return '<div class="module-row"><span class="m-path">' + esc(m.path) + '</span><div class="m-syms" style="grid-column:2 / -1; margin-top:0">' + (m.symbols || []).map(function (s) { return '<code>' + esc(s) + "</code>"; }).join("") + "</div></div>";
    }).join("");

    const layoutTree = "runs/<run_id>/\n  manifest.json\n  config/        policy, memory, prompts, per-round snapshots\n  news/          copies of day corpora\n  puzzles/       puzzle JSON files\n  plays/         play logs per puzzle\n  improvement_log.json\n  traces/        events.jsonl, llm_calls.jsonl";
    const traceContract = '{"ts":"2026-12-30T10:00:00Z","round":1,"agent":"creator",\n "event":"llm_call","purpose":"creator.candidates",\n "model":"@cf/openai/gpt-oss-120b","elapsed_s":14.2,\n "usage":{"total_tokens":1200},"prompt":"...","response":"..."}';

    return '<div class="stack">' + head +
      '<section><div class="section-head"><h2 class="section-title">Flow</h2><span class="kicker">' + built + " built · " + stubs + " stubs</span></div>" + flow + "</section>" +
      '<section><div class="section-head"><h2 class="section-title">Modules</h2><span class="kicker">' + modules.length + " files</span></div>" + moduleRows +
      '<details class="disclosure"><summary>Public symbols</summary><div class="disclosure-body">' + symbolRows + "</div></details></section>" +
      '<section><div class="section-head"><h2 class="section-title">Run record</h2><span class="kicker">one folder per run</span></div>' +
      '<div class="two-col"><div><div class="label">Folder layout</div><pre class="code">' + esc(layoutTree) + '</pre></div>' +
      '<div><div class="label">Trace event</div><pre class="code">' + esc(traceContract) + '</pre><p class="muted small" style="margin-top:12px">One JSON object per line. <code>TraceLogger</code> scrubs credentials before writing. Rebuild with <code>python scripts/build_viewer_data.py</code>.</p></div></div></section>' +
      "</div>";
  }

  // ---------- story deck ----------
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const CFG = {
    grid: Number(CONFIG.GRID_SIZE) || 9,
    words: Number(CONFIG.WORD_COUNT) || 8,
    tmin: Number(CONFIG.TARGET_MIN_SOLVED) || 5,
    tmax: Number(CONFIG.TARGET_MAX_SOLVED) || 6,
    trainDates: Array.isArray(CONFIG.TRAINING_DATES) ? CONFIG.TRAINING_DATES.slice() : [],
    finalDates: Array.isArray(CONFIG.FINAL_DATES) ? CONFIG.FINAL_DATES.slice() : [],
    personas: Array.isArray(CONFIG.PERSONAS) ? CONFIG.PERSONAS : [],
    seed: CONFIG.SEED_POLICY || null,
  };
  const PERSONA_BEATS = {
    sports_fan: "Cricket, football, other sport",
    entertainment_fan: "Films, music, celebrities",
    current_affairs_fan: "Politics, business, tech",
  };
  const MODULE_NAMES = {
    "crossword/types.py": "Data model",
    "crossword/config.py": "Settings",
    "crossword/llm.py": "LLM client",
    "crossword/io.py": "Serialization",
    "crossword/validate.py": "Validator wrapper",
    "crossword/prompts.py": "Prompt loader",
    "crossword/trace.py": "Trace logger",
    "crossword/runs.py": "Run store",
    "crossword/news.py": "News fetch and cache",
    "crossword/grid.py": "Grid packer",
    "crossword/creator.py": "Creator agent",
    "crossword/player.py": "Player agents",
    "crossword/improve.py": "Improver agent",
    "crossword/loop.py": "Orchestration loop",
    "run.py": "CLI",
  };
  const STUB_DESC = {
    "crossword/creator.py": "Turns a day of news into candidates, clues and sources.",
    "crossword/player.py": "Public puzzle view, reading packs, guesses and miss streak.",
    "crossword/improve.py": "Reads play logs and writes the bounded policy patch.",
    "crossword/loop.py": "Five-round training loop, frozen ablation and final run.",
  };

  function pad2(n) { return String(n).padStart(2, "0"); }
  function trainDays() { return CFG.trainDates.length || 5; }
  function finalDays() { return CFG.finalDates.length || 3; }
  function parseIsoDay(value) {
    const m = String(value || "").match(/^(\d{4})-(\d{2})-(\d{2})/);
    if (!m) return null;
    return { y: Number(m[1]), m: Number(m[2]), d: Number(m[3]) };
  }
  function dayRangeLabel(dates) {
    if (!dates || !dates.length) return "";
    const a = parseIsoDay(dates[0]);
    const b = parseIsoDay(dates[dates.length - 1]);
    if (!a || !b) return "";
    const ma = MONTHS[a.m - 1] || "";
    const mb = MONTHS[b.m - 1] || "";
    if (a.y === b.y && a.m === b.m) return a.d + "–" + b.d + " " + mb + " " + b.y;
    if (a.y === b.y) return a.d + " " + ma + " – " + b.d + " " + mb + " " + b.y;
    return a.d + " " + ma + " " + a.y + " – " + b.d + " " + mb + " " + b.y;
  }
  function personaFacts() {
    return PERSONAS.map(function (p) {
      const spec = CFG.personas.find(function (s) { return s && s.id === p.id; }) || {};
      return {
        id: p.id,
        label: p.label,
        color: p.color,
        missLimit: spec.miss_limit != null ? spec.miss_limit : p.limit,
        full: PERSONA_BEATS[p.id] || p.label,
      };
    });
  }
  function samplePuzzle() {
    const sample = RUNS.find(function (r) { return r.is_sample; });
    return sample && sample.puzzles && sample.puzzles.length ? sample.puzzles[0] : null;
  }
  function slideCopy(idx, label, title, lede) {
    return '<div class="slide-copy">' +
      '<div class="eyebrow">' + pad2(idx + 1) + " · " + esc(label) + "</div>" +
      '<h1 class="slide-title">' + esc(title) + "</h1>" +
      (lede ? '<p class="slide-lede">' + lede + "</p>" : "") +
      "</div>";
  }

  function slideBrief(idx) {
    const people = personaFacts();
    const puzzle = samplePuzzle();
    const trainRange = dayRangeLabel(CFG.trainDates);
    const finalRange = dayRangeLabel(CFG.finalDates);
    const stats = [
      { n: CFG.grid + " × " + CFG.grid, l: "Grid", d: CFG.words + " connected words with clues and a source title, URL, date" },
      { n: String(people.length || 3), l: "Personas", d: "One shared puzzle each day" },
      { n: String(trainDays()), l: "Training days", d: (trainRange ? trainRange + " · " : "") + "Self-improvement between rounds" },
      { n: String(finalDays()), l: "Final days", d: (finalRange ? finalRange + " · " : "") + "Unseen, ending the day before submission" },
    ];
    return slideCopy(idx, "The brief", "The news, set in nine by nine.",
      "A daily crossword from one day's articles, played by three constrained readers. Five days to improve it, three unseen days to prove it.") +
      '<div class="slide-visual brief-grid">' +
        '<div class="brief-stats">' + stats.map(function (s) {
          return '<div class="brief-stat"><div class="bs-n">' + esc(s.n) + '</div><div class="bs-l">' + esc(s.l) + "</div><p>" + esc(s.d) + "</p></div>";
        }).join("") + "</div>" +
        (puzzle ? '<figure class="brief-art">' + miniGridHTML(puzzle) + "<figcaption>Sample puzzle · bundled fixture</figcaption></figure>" : "") +
      "</div>";
  }

  function slideReaders(idx) {
    const cards = personaFacts().map(function (p) {
      return '<article class="pcard" style="--pc:' + esc(p.color) + '">' +
        '<div class="pcard-head">' +
          '<span class="p-name"><i></i>' + esc(p.label) + "</span>" +
          '<span class="p-limit"><span class="pl-k">Gives up after</span><span class="pl-v"><b>' + esc(p.missLimit) + "</b><em>misses<br>in a row</em></span></span>" +
        "</div>" +
        '<div class="pcard-beat"><span class="label">Full articles</span><div class="pv">' + esc(p.full) + "</div></div>" +
        '<div class="pcard-beat"><span class="label">Headlines only</span><div class="pv muted">Everything else</div></div>' +
      "</article>";
    }).join("");
    return slideCopy(idx, "The readers", "Three readers, one puzzle.",
      "Each persona opens full articles only for its beat, skims headlines for the rest, and leaves after a fixed run of misses.") +
      '<div class="slide-visual">' +
        '<div class="persona-cards">' + cards + "</div>" +
        '<div class="shared-row">' +
          '<p class="shared-rules"><span class="label">Shared by all three</span>Same puzzle · never see answers · no memory between puzzles · an empty guess counts as a miss · a correct guess resets the streak · no time limit</p>' +
          '<div class="target-callout"><span class="tc-main">Solve ' + CFG.tmin + " or " + CFG.tmax + " of " + CFG.words + '.</span><span class="tc-sub">Fewer is too hard. More is too easy.</span></div>' +
        "</div>" +
      "</div>";
  }

  function slideRound(idx) {
    const stages = [
      { n: "01", t: "News corpus", d: "One day of dated articles, fetched and cached." },
      { n: "02", t: "Creator", d: "Proposes candidate answers and clues with metadata." },
      { n: "03", t: "Pack + validate", d: "Code filters, GridBuilder packs " + CFG.words + " to the topic quota, validator passes." },
      { n: "04", t: "Three players", d: "One call per persona, three reading packs; play logs saved." },
      { n: "05", t: "Improver", d: "Reads the logs, proposes a bounded policy and memory patch." },
    ];
    const chips = ["answer", "topic", "article id", "clue", "evidence scope: headline or body", "proper noun", "gloss"];
    return slideCopy(idx, "The round", "One day of news, one round.",
      "The creator proposes; code packs and validates; three players play; the improver edits the policy for tomorrow.") +
      '<div class="slide-visual">' +
        '<div class="round-flow">' + stages.map(function (s) {
          return '<div class="rf-node"><div class="rf-n">' + s.n + '</div><div class="rf-t">' + esc(s.t) + '</div><p class="rf-d">' + esc(s.d) + "</p></div>";
        }).join("") + "</div>" +
        '<div class="candidate-strip"><span class="cs-label">Every candidate carries</span>' + chips.map(function (c) {
          return '<span class="cs-chip">' + esc(c) + "</span>";
        }).join("") + "</div>" +
        '<p class="round-back">The patched policy seeds the next day\'s round.</p>' +
      "</div>";
  }

  function callClusters(count, per, hollow) {
    let html = "";
    const groups = Math.floor(count / per);
    for (let g = 0; g < groups; g++) {
      html += '<span class="call-cluster">';
      for (let k = 0; k < per; k++) html += '<i class="call-sq' + (hollow ? " hollow" : "") + '"></i>';
      html += "</span>";
    }
    return html;
  }

  function slideCalls(idx) {
    const trainN = trainDays();
    const finalN = finalDays();
    const trainCalls = trainN * 5;
    const finalCalls = finalN * 4;
    const ablationCalls = trainN * 4;
    const total = trainCalls + finalCalls + ablationCalls;
    const model = (DATA.project && DATA.project.model) || "unset";
    const rows = [
      { title: "Training", sub: trainN + " rounds × 5 calls", mix: "1 creator · 3 players · 1 improver", n: trainCalls, per: 5, hollow: false },
      { title: "Final run", sub: finalN + " unseen days × 4 calls", mix: "1 creator · 3 players", n: finalCalls, per: 4, hollow: false },
      { title: "Ablation replay", sub: trainN + " days × 4 calls", mix: "Frozen seed creator · 3 players", n: ablationCalls, per: 4, hollow: true },
    ];
    const ledger = '<div class="call-ledger">' + rows.map(function (r) {
      return '<div class="call-row">' +
        '<div><span class="call-title">' + esc(r.title) + '</span><span class="call-sub">' + esc(r.sub) + '</span><span class="call-mix">' + esc(r.mix) + "</span></div>" +
        '<div class="call-units" aria-hidden="true">' + callClusters(r.n, r.per, r.hollow) + "</div>" +
        '<div class="call-n">' + r.n + "</div>" +
      "</div>";
    }).join("") +
      '<div class="call-total"><div><span class="ct-label">Total calls</span><span class="ct-sub">Training, final and ablation together. One square is one call.</span></div><div class="call-total-n">' + total + "</div></div>" +
    "</div>";
    const budget = '<aside class="budget-card">' +
      '<div class="model-line"><span class="label">The model</span><div class="model-name">' + esc(model) + '</div><div class="model-note">Same model for creator, players and improver.</div></div>' +
      '<div class="split">' +
        '<div class="split-col by-llm"><h4>Done by the LLM</h4><ul>' +
          "<li>Creator candidates and clues</li>" +
          "<li>Player guesses, one call each</li>" +
          "<li>Improver policy patch</li>" +
        "</ul></div>" +
        '<div class="split-col by-code"><h4>Done by code</h4><ul>' +
          "<li>News fetch and cache</li>" +
          "<li>Grid packing</li>" +
          "<li>Validation</li>" +
          "<li>Miss-streak simulation</li>" +
          "<li>Scoring</li>" +
        "</ul></div>" +
      "</div>" +
    "</aside>";
    return slideCopy(idx, "The calls", "One model. " + total + " calls.",
      "One distinct model, <code>" + esc(model) + "</code>, makes every call. Each square below is one call; grid packing, validation, simulation and scoring run in code.") +
      '<div class="slide-visual calls-grid">' + ledger + budget + "</div>";
  }

  function slideTraining(idx) {
    const knobs = [
      ["Topic quota", "How many sports, entertainment and current-affairs answers to pack."],
      ["Headline-grounded ratio", "Share of answers that the headline alone must support."],
      ["Proper noun limit", "Cap on names only a specialist would know."],
      ["Clue rules", "Fairness and style constraints on every clue."],
      ["Memory notes", "Short lessons carried into the next round."],
    ];
    let seedLine = "";
    if (CFG.seed && CFG.seed.topic_quota && typeof CFG.seed.topic_quota === "object") {
      const quota = CFG.seed.topic_quota;
      seedLine = "Seed policy v" + (CFG.seed.version != null ? CFG.seed.version : 0) + " · " + Object.keys(quota).map(function (k) {
        return quota[k] + " " + (TOPIC_LABEL[k] || humanKey(k)).toLowerCase();
      }).join(" · ");
    }
    return slideCopy(idx, "Training", "Training edits text, not weights.",
      "No fine-tuning. Each round, the improver, the creator's model in a second mode, edits only the policy and memory for the next round.") +
      '<div class="slide-visual">' +
        '<div class="train-grid">' +
          '<div class="frozen-card"><div class="frozen-n">0</div><div class="frozen-l">Model weights changed</div>' +
            "<p>Same model every round. Creator and improver are two modes of one model, kept as separate stages for clarity and testing.</p></div>" +
          '<div class="knobs">' +
            '<div class="knobs-head"><span class="label">Editable · policy and memory</span><span class="kicker">' + esc(seedLine) + "</span></div>" +
            knobs.map(function (k) {
              return '<div class="knob"><span class="knob-k">' + esc(k[0]) + '</span><span class="knob-d">' + esc(k[1]) + "</span></div>";
            }).join("") +
          "</div>" +
        "</div>" +
        '<div class="saved-strip"><span class="label">Saved every round</span><div class="saved-items"><span><b>01</b>Policy snapshot</span><span><b>02</b>Before / after diff</span><span><b>03</b>Improvement log entry</span></div></div>' +
      "</div>";
  }

  function slideTruth(idx) {
    const trainN = trainDays();
    const finalN = finalDays();
    const rows = [
      ["Format", "check_puzzle.py gives a deterministic pass or fail.", "deterministic", false],
      ["Source", "Cached article text, URL, and published date equal to the news date. Answer and clue facts supported by the cited article.", "cited article", false],
      ["Play", "Guesses and miss streak recomputable by the simulator. Validator verdict must match exactly.", "recomputable", false],
      ["Learning", "Learned creator against frozen seed creator: same " + trainN + " training days, same fixed player; final " + finalN + " days held out.", "paired test", false],
      ["Human fun", "Proxy only. The player is an LLM with one planning call, no feedback and no revealed crossing letters.", "proxy only", true],
    ];
    return slideCopy(idx, "Evaluation", "Five kinds of truth.",
      "Every claim about a puzzle, a play or an improvement has its own check. Four are reproducible from artifacts; the fifth is only a proxy.") +
      '<div class="slide-visual"><div class="truth-list">' + rows.map(function (r, i) {
        return '<div class="truth-row"><span class="truth-n">' + pad2(i + 1) + '</span><span class="truth-name">' + esc(r[0]) + '</span><span class="truth-desc">' + esc(r[1]) + '</span><span class="truth-tag' + (r[3] ? " proxy" : "") + '">' + esc(r[2]) + "</span></div>";
      }).join("") + "</div></div>";
  }

  function slideScoring(idx) {
    const trainN = trainDays();
    const finalN = finalDays();
    const tmin = CFG.tmin;
    const tmax = CFG.tmax;
    const words = CFG.words;
    const mid = (tmin + tmax) / 2;
    const midLabel = mid % 1 === 0 ? String(mid) : mid.toFixed(1);
    const zones = [tmin, tmax - tmin + 1, Math.max(1, words - 1 - tmax)].map(function (n) { return n + "fr"; }).join(" ");
    let cells = "";
    for (let s = 0; s < words; s++) {
      cells += '<span class="scell' + (s >= tmin && s <= tmax ? " in" : "") + '">' + s + "</span>";
    }
    return slideCopy(idx, "Scoring", "Did the policy actually help?",
      "Run the learned creator against the frozen seed creator on the same " + trainN + " training days with the same fixed player. Then test on " + finalN + " unseen days.") +
      '<div class="slide-visual">' +
        '<div class="scale" role="img" aria-label="Target band from ' + tmin + " to " + tmax + " on a " + words + '-word puzzle">' +
          '<div class="scale-zones" style="grid-template-columns:' + zones + '">' +
            '<span class="sz hard">Too hard</span><span class="sz band">In band · solve ' + tmin + " or " + tmax + '</span><span class="sz easy">Too easy</span>' +
          "</div>" +
          '<div class="scale-cells">' + cells + "</div>" +
          '<div class="scale-foot" style="grid-template-columns:' + zones + '"><span>0 solved</span><span class="sf-mid">Midpoint ' + esc(midLabel) + "</span><span>" + words + " solved</span></div>" +
        "</div>" +
        '<div class="formulas">' +
          '<div class="formula"><span class="f-label">Band hit</span><span class="f-body">' + tmin + " ≤ solved ≤ " + tmax + "</span></div>" +
          '<div class="formula"><span class="f-label">Absolute error</span><span class="f-body">| solved − ' + esc(midLabel) + " |</span></div>" +
          '<div class="formula"><span class="f-label">Learning gain</span><span class="f-body">learned − frozen</span></div>' +
        "</div>" +
        '<div class="eval-notes">' +
          '<div class="en-item"><span class="label">Paired comparison</span><p>Learned vs frozen seed · same ' + trainN + " training days · same fixed player. Metrics: per-persona solved, share in band, mean absolute error, too-hard and too-easy rates.</p></div>" +
          '<div class="en-item"><span class="label">Held-out test</span><p>' + finalN + " unseen final days after training ends.</p></div>" +
        "</div>" +
      "</div>";
  }

  function slideStatus(idx) {
    const modules = DATA.modules || [];
    const built = modules.filter(function (m) { return m.status === "implemented"; });
    const stubs = modules.filter(function (m) { return m.status === "stub"; });
    const puzzle = samplePuzzle();
    const newsDates = Object.keys(NEWS).sort();
    const counts = newsDates.map(function (d) { return ((NEWS[d] || {}).articles || []).length; });
    const uniform = counts.length > 0 && counts.every(function (n) { return n === counts[0]; });
    let newsHead = "";
    let newsSub = "";
    if (newsDates.length) {
      newsHead = uniform ? newsDates.length + " days × " + counts[0] + " articles" : newsDates.length + " days";
      newsSub = "Cached news for " + dayRangeLabel([newsDates[0], newsDates[newsDates.length - 1]]);
    }
    const builtRows = built.map(function (m) {
      return '<div class="mod-row"><span class="mod-name">' + esc(MODULE_NAMES[m.path] || m.path) + '</span><span class="mod-path">' + esc(m.path) + "</span></div>";
    }).join("");
    const stubRows = stubs.map(function (m) {
      return '<div class="stub-item"><div class="stub-head"><span class="stub-name">' + esc(MODULE_NAMES[m.path] || m.path) + "</span>" + statusTag("stub") + '</div><p class="stub-desc">' + esc(STUB_DESC[m.path] || m.note || "") + "</p></div>";
    }).join("");
    const lede = stubs.length
      ? "The foundation runs today. The creator, player, improver and loop are still stubs, so no live run is claimed here."
      : "The foundation runs today, and every module reports built.";
    const note = stubs.length
      ? '<div class="pending-note"><div class="pn-title">No live run yet.</div><p>The viewer opens with the bundled sample puzzle until the loop runs end to end.</p></div>'
      : "";
    return slideCopy(idx, "Status", "What is built, what is next.", lede) +
      '<div class="slide-visual status-grid">' +
        '<div class="status-col"><div class="sc-head"><span class="label">In place</span><span class="kicker">' + built.length + (built.length === 1 ? " module" : " modules") + ' + viewer</span></div><div class="mod-list">' + builtRows + "</div></div>" +
        '<div class="status-col"><div class="sc-head"><span class="label">Still stubs</span><span class="kicker">' + stubs.length + (stubs.length === 1 ? " module" : " modules") + '</span></div><div class="stub-list">' + stubRows + "</div>" + note + "</div>" +
        '<div class="status-col evidence-col"><div class="sc-head"><span class="label">Evidence on screen</span><span class="kicker">fixture + cache</span></div><div class="evidence-card">' +
          (puzzle ? '<figure class="evidence-fig">' + miniGridHTML(puzzle) + '<figcaption class="ev-caption">Sample puzzle · bundled fixture</figcaption></figure>' : "") +
          '<div class="evidence-facts">' +
            (newsHead ? '<div class="evidence-fact"><b>' + esc(newsHead) + "</b>" + esc(newsSub) + "</div>" : "") +
            (puzzle ? '<div class="evidence-fact"><b>' + ((puzzle.words || []).length) + " words in the sample</b>Bundled fixture with example plays, not a live run.</div>" : "") +
          "</div>" +
        "</div></div>" +
      "</div>";
  }

  function slidePlayer(idx) {
    const specs = [
      ["Attempts", "One LLM call plans every guess up front"],
      ["Memory", "None carried between puzzles"],
      ["Feedback", "No letters revealed from earlier correct guesses"],
      ["Clues", "Treated mostly as independent questions"],
      ["Empty guess", "Counts as a miss"],
      ["Model and prompt", "Fixed for every day and every persona"],
    ];
    const repo = (DATA.project && DATA.project.repo) || "";
    const repoText = repo.replace(/^https?:\/\//, "").replace(/\/$/, "");
    return slideCopy(idx, "The player", "The player is not a person.",
      "The target band is calibrated to a defined LLM player, not to measured human difficulty. Six rules describe exactly who is playing.") +
      '<div class="slide-visual player-grid">' +
        '<div class="spec-list">' + specs.map(function (s) {
          return '<div class="spec-row"><span class="spec-k">' + esc(s[0]) + '</span><span class="spec-v">' + esc(s[1]) + "</span></div>";
        }).join("") + "</div>" +
        '<aside class="closing"><span class="label">In one line</span>' +
          '<p class="closing-quote">The ' + CFG.tmin + " to " + CFG.tmax + " band describes this player, not human difficulty.</p>" +
          '<p class="closing-note">Score it against the defined player, then read the number as a property of this setup.</p>' +
          '<div class="closing-foot">' + (repo ? '<a href="' + esc(repo) + '" target="_blank" rel="noopener">' + esc(repoText) + "</a>" : "") + "<span>End of walkthrough</span></div>" +
        "</aside>" +
      "</div>";
  }

  const STORY = [
    { id: "brief", label: "Brief", render: slideBrief },
    { id: "readers", label: "Readers", render: slideReaders },
    { id: "round", label: "Round", render: slideRound },
    { id: "calls", label: "Calls", render: slideCalls },
    { id: "training", label: "Training", render: slideTraining },
    { id: "truth", label: "Truth", render: slideTruth },
    { id: "scoring", label: "Scoring", render: slideScoring },
    { id: "status", label: "Status", render: slideStatus },
    { id: "player", label: "Player", render: slidePlayer },
  ];

  function storyFootHTML() {
    const n = STORY.length;
    const i = state.slide;
    return '<div class="story-foot">' +
      '<button type="button" class="btn story-nav" id="story-prev" data-action="slide-prev"' + (i === 0 ? " disabled" : "") + ' aria-label="Previous slide">← Previous</button>' +
      '<nav class="story-rail" aria-label="Slides">' + STORY.map(function (s, idx) {
        const on = idx === i;
        return '<button type="button" data-action="slide" data-slide="' + idx + '" class="' + (on ? "on" : "") + '"' + (on ? ' aria-current="step"' : "") + ' aria-label="Slide ' + (idx + 1) + ": " + esc(s.label) + '"><i></i><span>' + esc(s.label) + "</span></button>";
      }).join("") + "</nav>" +
      '<button type="button" class="btn story-nav primary" id="story-next" data-action="slide-next"' + (i === n - 1 ? " disabled" : "") + ' aria-label="Next slide">Next →</button>' +
    "</div>";
  }

  function renderStory() {
    const n = STORY.length;
    if (state.slide >= n) state.slide = 0;
    if (state.slide < 0) state.slide = n - 1;
    const slide = STORY[state.slide];
    const width = (((state.slide + 1) / n) * 100).toFixed(2);
    return '<section class="story" id="story-deck" aria-roledescription="carousel" aria-label="Project walkthrough">' +
      '<div class="story-head">' +
        '<span class="story-meta"><i></i>The take-home · walkthrough</span>' +
        '<span class="story-count"><b id="story-count-cur">' + pad2(state.slide + 1) + "</b><span>/ " + pad2(n) + "</span></span>" +
      "</div>" +
      '<div class="story-progress" aria-hidden="true"><i id="story-bar-fill" style="width:' + width + '%"></i></div>' +
      '<div class="story-stage enter" id="story-stage" aria-live="polite">' +
        '<article class="slide" aria-label="' + esc(slide.label) + '">' + slide.render(state.slide) + "</article>" +
      "</div>" +
      storyFootHTML() +
    "</section>";
  }

  function goSlide(index) {
    const n = STORY.length;
    if (!n) return;
    const next = Math.max(0, Math.min(n - 1, index));
    if (next === state.slide) return;
    state.slide = next;
    const stage = document.getElementById("story-stage");
    if (state.tab !== "story" || !stage) { render(); return; }
    const slide = STORY[state.slide];
    stage.innerHTML = '<article class="slide" aria-label="' + esc(slide.label) + '">' + slide.render(state.slide) + "</article>";
    stage.classList.remove("enter");
    void stage.offsetWidth;
    stage.classList.add("enter");
    const cur = document.getElementById("story-count-cur");
    if (cur) cur.textContent = pad2(state.slide + 1);
    const fill = document.getElementById("story-bar-fill");
    if (fill) fill.style.width = (((state.slide + 1) / n) * 100).toFixed(2) + "%";
    const rail = document.querySelectorAll(".story-rail [data-slide]");
    Array.prototype.forEach.call(rail, function (btn, idx) {
      const on = idx === state.slide;
      btn.classList.toggle("on", on);
      if (on) btn.setAttribute("aria-current", "step"); else btn.removeAttribute("aria-current");
    });
    const prev = document.getElementById("story-prev");
    const nextBtn = document.getElementById("story-next");
    if (prev) prev.disabled = state.slide === 0;
    if (nextBtn) nextBtn.disabled = state.slide === n - 1;
    const deck = document.getElementById("story-deck");
    if (deck) {
      const top = deck.getBoundingClientRect().top + window.scrollY - 12;
      if (window.scrollY > top) window.scrollTo({ top: Math.max(0, top), behavior: "auto" });
    }
  }

  function onStoryKey(event) {
    if (state.tab !== "story") return;
    if (event.defaultPrevented || event.altKey || event.ctrlKey || event.metaKey) return;
    const t = event.target;
    if (t && (t.tagName === "INPUT" || t.tagName === "TEXTAREA" || t.tagName === "SELECT" || t.isContentEditable)) return;
    if (event.key === "ArrowRight" || event.key === "PageDown") {
      if (state.slide < STORY.length - 1) { event.preventDefault(); goSlide(state.slide + 1); }
    } else if (event.key === "ArrowLeft" || event.key === "PageUp") {
      if (state.slide > 0) { event.preventDefault(); goSlide(state.slide - 1); }
    } else if (event.key === "Home") {
      event.preventDefault();
      goSlide(0);
    } else if (event.key === "End") {
      event.preventDefault();
      goSlide(STORY.length - 1);
    }
  }

  // ---------- events ----------
  function onClick(event) {
    const el = event.target.closest("[data-action]");
    if (!el) return;
    const action = el.dataset.action;
    if (action === "tab") switchTab(el.dataset.tab);
    else if (action === "slide-prev") goSlide(state.slide - 1);
    else if (action === "slide-next") goSlide(state.slide + 1);
    else if (action === "slide") goSlide(Number(el.dataset.slide));
    else if (action === "puzzle") openPuzzle(el.dataset.puzzleId, false);
    else if (action === "cell") gridCellClick(Number(el.dataset.r), Number(el.dataset.c));
    else if (action === "word") selectWord(el.dataset.word);
    else if (action === "toggle-answers") toggleAnswers();
    else if (action === "persona") setPersona(el.dataset.persona);
    else if (action === "replay-reset") replayReset();
    else if (action === "replay-prev") replayPrev();
    else if (action === "replay-next") replayNext();
    else if (action === "replay-play") replayPlay();
    else if (action === "news-topic") { state.newsTopic = el.dataset.newsTopic; render(); }
    else if (action === "trace-agent") { state.traceAgent = el.dataset.agent; render(); }
    else if (action === "use-sample") {
      const sample = RUNS.find(function (r) { return r.is_sample; });
      if (sample) { state.runId = sample.run_id; state.tab = "grid"; resetPuzzleState(); state.animate = true; if (location.hash !== "#grid") { try { history.replaceState(null, "", "#grid"); } catch (e) {} } renderChrome(); render(); }
    }
  }
  function onChange(event) {
    const el = event.target;
    if (el.matches("[data-puzzle-select]")) openPuzzle(el.value, true);
    else if (el.matches("[data-news-date]")) { state.newsDate = el.value; render(); }
  }
  function onInput(event) {
    if (event.target.matches("[data-news-search]")) {
      state.newsQuery = event.target.value;
      const list = document.getElementById("news-list");
      if (list) list.innerHTML = newsListHTML();
    }
  }
  function init() {
    state.runId = defaultRunId();
    const hash = (location.hash || "").replace("#", "");
    if (TABS.some(function (t) { return t.id === hash; })) state.tab = hash;
    resetPuzzleState();

    const select = document.getElementById("run-select");
    if (select) select.addEventListener("change", function (e) { switchRun(e.target.value); });
    const tabs = document.getElementById("tabs");
    if (tabs) tabs.addEventListener("click", function (e) { const b = e.target.closest("[data-tab]"); if (b) switchTab(b.dataset.tab); });
    const view = document.getElementById("view");
    if (view) {
      view.addEventListener("click", onClick);
      view.addEventListener("change", onChange);
      view.addEventListener("input", onInput);
    }
    document.addEventListener("keydown", onStoryKey);
    window.addEventListener("hashchange", function () {
      const h = (location.hash || "").replace("#", "");
      if (h && TABS.some(function (t) { return t.id === h; }) && h !== state.tab) {
        state.tab = h;
        stopPlay();
        state.animate = true;
        renderChrome();
        render();
      }
    });
    renderChrome();
    render();
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
