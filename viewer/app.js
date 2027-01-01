/* dubdub crossword engine - static observability viewer */
(function () {
  "use strict";

  const DATA = window.CROSSWORD_VIEW || { puzzles: [], news: {}, modules: [], rounds: [], improvement_log: [], traces: [], project: {}, config: {}, policy: {}, memory: "" };

  const TABS = [
    { id: "overview", label: "Overview" },
    { id: "grid", label: "Grid & clues" },
    { id: "players", label: "Players" },
    { id: "creator", label: "Creator & traces" },
    { id: "loop", label: "Learning loop" },
    { id: "news", label: "News corpus" },
    { id: "architecture", label: "Architecture" },
  ];

  const PERSONAS = ["sports_fan", "entertainment_fan", "current_affairs_fan"];
  const PERSONA_META = {
    sports_fan: { label: "Sports fan", fav: ["sports"], limit: 3, color: "#38bdf8", short: "Sports" },
    entertainment_fan: { label: "Entertainment fan", fav: ["entertainment"], limit: 4, color: "#f472b6", short: "Entertainment" },
    current_affairs_fan: { label: "Current affairs fan", fav: ["current_affairs"], limit: 6, color: "#fbbf24", short: "Current affairs" },
  };
  const TOPIC_LABEL = { sports: "Sports", entertainment: "Entertainment", current_affairs: "Current affairs", other: "Other" };
  const TOPIC_COLOR = { sports: "#38bdf8", entertainment: "#f472b6", current_affairs: "#fbbf24", other: "#94a3b8" };
  const TARGET_MIN = 5, TARGET_MAX = 6, WORD_TOTAL = 8;

  const state = {
    tab: "overview",
    puzzleIndex: 0,
    selectedWord: null,
    showAnswers: true,
    persona: "sports_fan",
    step: 0,
    playTimer: null,
    newsDate: null,
    newsTopic: "all",
    newsQuery: "",
  };

  // ---------- small helpers ----------
  function esc(value) {
    return String(value == null ? "" : value).replace(/[&<>"']/g, function (ch) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[ch];
    });
  }
  function jsonBlock(value) { return esc(JSON.stringify(value, null, 2)); }
  function hostOf(url) {
    try { return new URL(url).hostname.replace(/^www\./, ""); } catch (e) { return url || ""; }
  }
  function pct(n, d) { return d ? Math.round((100 * n) / d) + "%" : "0%"; }
  function moduleByPath(path) { return (DATA.modules || []).find(function (m) { return m.path === path; }); }
  function badge(status) {
    if (status === "implemented") return '<span class="pill green">built</span>';
    if (status === "stub") return '<span class="pill amber">stub</span>';
    return '<span class="pill">' + esc(status || "n/a") + "</span>";
  }
  function topicChip(topic) {
    const c = TOPIC_COLOR[topic] || TOPIC_COLOR.other;
    return '<span class="chip"><span class="topic-dot" style="background:' + c + '"></span>' + esc(TOPIC_LABEL[topic] || topic) + "</span>";
  }
  function scoreBand(solved) {
    if (solved == null) return { label: "no plays", cls: "" };
    if (solved >= TARGET_MIN && solved <= TARGET_MAX) return { label: "in target band", cls: "green" };
    if (solved < TARGET_MIN) return { label: "too hard", cls: "rose" };
    return { label: "too easy", cls: "amber" };
  }

  // ---------- puzzle geometry ----------
  function currentPuzzle() {
    const list = DATA.puzzles || [];
    return list[state.puzzleIndex] || list[0] || null;
  }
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
  function allNumbersInPuzzle(puzzle) {
    const nums = numbering(puzzle.grid);
    for (let r = 0; r < 9; r++) for (let c = 0; c < 9; c++) if (puzzle.grid[r][c] === "#") nums[r + "," + c] = null;
    return nums;
  }
  function miniGridHTML(puzzle) {
    if (!puzzle || !puzzle.grid) return "";
    const cells = [];
    for (let r = 0; r < 9; r++) for (let c = 0; c < 9; c++) {
      const ch = puzzle.grid[r][c];
      cells.push('<span class="mc' + (ch === "#" ? " block" : "") + '"' + (ch !== "#" ? ' style="background:' + (topicColorForCell(puzzle, r, c)) + '"' : "") + "></span>");
    }
    return '<div class="mini-grid">' + cells.join("") + "</div>";
  }
  function topicColorForCell(puzzle, r, c) {
    const ws = wordsAtCell(puzzle, r, c);
    const topic = ws.length ? ws[0].topic : "other";
    return topic === "sports" ? "#1e4b6b" : topic === "entertainment" ? "#5b2c4a" : topic === "current_affairs" ? "#5a4a1f" : "#223050";
  }
  function gridHTML(puzzle, opts) {
    opts = opts || {};
    const grid = puzzle.grid || [];
    const nums = numbering(grid);
    const selectedId = opts.selectedWordId || null;
    const selWord = selectedId ? (puzzle.words || []).find(function (w) { return w.id === selectedId; }) : null;
    const selCells = new Set();
    if (selWord) wordCells(selWord).forEach(function (cell) { selCells.add(cell[0] + "," + cell[1]); });
    const revealAll = opts.revealAll !== false;
    const revealCells = opts.revealCells || null;
    const interactive = opts.interactive !== false;
    const parts = [];
    for (let r = 0; r < 9; r++) {
      for (let c = 0; c < 9; c++) {
        const ch = grid[r] ? grid[r][c] : "#";
        const key = r + "," + c;
        if (!ch || ch === "#") { parts.push('<div class="cw-cell block"></div>'); continue; }
        const classes = ["cw-cell"];
        if (selCells.has(key)) classes.push("word-hl");
        if (opts.activeCellKey === key) classes.push("active");
        const canShow = revealAll || (revealCells && revealCells.has(key));
        if (!canShow) classes.push("hidden");
        const num = nums[key] || "";
        const click = interactive ? ' onclick="gridCellClick(' + r + "," + c + ')"' : "";
        parts.push('<div class="' + classes.join(" ") + '"' + click + '><span class="num">' + num + '</span><span class="letter">' + esc(ch) + "</span></div>");
      }
    }
    return '<div class="cw-grid">' + parts.join("") + "</div>";
  }

  // ---------- top + tabs ----------
  function renderTop() {
    const el = document.getElementById("topmeta");
    const p = DATA.project || {};
    const built = (DATA.modules || []).filter(function (m) { return m.status === "implemented"; }).length;
    const stubs = (DATA.modules || []).filter(function (m) { return m.status === "stub"; }).length;
    el.innerHTML =
      '<span class="pill cyan">model <strong>' + esc(p.model || "unset") + "</strong></span>" +
      (p.base_url ? '<span class="pill">host <strong>' + esc(hostOf(p.base_url)) + "</strong></span>" : "") +
      '<span class="pill green">' + built + " modules built</span>" +
      '<span class="pill amber">' + stubs + " stubs</span>" +
      '<a class="pill" href="' + esc(p.repo || "#") + '" target="_blank" rel="noopener">repo</a>';
    document.getElementById("gen").textContent = "data generated " + (DATA.generated_at || "").replace("T", " ").slice(0, 19) + " UTC";
  }
  function renderTabs() {
    const el = document.getElementById("tabs");
    el.innerHTML = TABS.map(function (t) {
      return '<button class="' + (state.tab === t.id ? "active" : "") + '" onclick="setTab(\'' + t.id + '\')">' + esc(t.label) + "</button>";
    }).join("");
  }
  function setTab(tab) {
    state.tab = tab;
    stopPlay();
    if (location.hash !== "#" + tab) history.replaceState(null, "", "#" + tab);
    renderTabs();
    render();
    window.scrollTo({ top: 0, behavior: "smooth" });
  }

  function render() {
    const view = document.getElementById("view");
    let html = "";
    if (state.tab === "overview") html = renderOverview();
    else if (state.tab === "grid") html = renderGrid();
    else if (state.tab === "players") html = renderPlayers();
    else if (state.tab === "creator") html = renderCreator();
    else if (state.tab === "loop") html = renderLoop();
    else if (state.tab === "news") html = renderNews();
    else html = renderArchitecture();
    view.innerHTML = html;
  }

  // ---------- overview ----------
  function flowNode(icon, title, desc, status, tab) {
    const st = status === "implemented" ? '<span class="status built">built</span>' : status === "stub" ? '<span class="status stub">stub</span>' : '<span class="status">' + esc(status || "data") + "</span>";
    return '<div class="flow-node" onclick="setTab(\'' + tab + '\')"><div class="fn-top"><span class="fn-ico">' + icon + '</span>' + st + "</div><strong>" + esc(title) + "</strong><p>" + esc(desc) + "</p></div>";
  }
  function renderOverview() {
    const modules = DATA.modules || [];
    const built = modules.filter(function (m) { return m.status === "implemented"; }).length;
    const stubs = modules.filter(function (m) { return m.status === "stub"; }).length;
    const puzzles = DATA.puzzles || [];
    const newsDays = Object.keys(DATA.news || {}).length;
    const statusOf = function (path) { const m = moduleByPath(path); return m ? m.status : "stub"; };
    const personasHTML = PERSONAS.map(function (pid) {
      const meta = PERSONA_META[pid];
      return '<div class="flow-node persona" onclick="setTab(\'players\')"><div class="fn-top"><span class="fn-ico" style="color:' + meta.color + '">P</span><span class="status stub">stub</span></div><strong>' + meta.label + "</strong><p>full " + esc(meta.fav[0].replace("_", " ")) + " only, gives up after " + meta.limit + " misses</p></div>";
    }).join("");
    const flow = '<div class="flow">' +
      flowNode("N", "News corpus", "Google News RSS, exact date, cached JSON", statusOf("crossword/news.py"), "news") +
      '<div class="flow-arrow">&#8594;</div>' +
      flowNode("C", "Creator agent", "propose answers, clues, sources", statusOf("crossword/creator.py"), "creator") +
      '<div class="flow-arrow">&#8594;</div>' +
      flowNode("G", "Grid + validator", "9x9 packer, numbering, checks", "implemented", "grid") +
      '<div class="flow-arrow">&#8594;</div>' +
      '<div class="flow-group">' + personasHTML + "</div>" +
      '<div class="flow-arrow">&#8594;</div>' +
      flowNode("L", "Play logs", "attempts, misses, solved", "data", "players") +
      '<div class="flow-arrow">&#8594;</div>' +
      flowNode("I", "Improver", "diagnosis, policy patch, memory", statusOf("crossword/improve.py"), "loop") +
      '<div class="flow-arrow">&#8594;</div>' +
      flowNode("P", "Policy + memory", "in-context next round", "state", "loop") +
      "</div>";

    const stateNote = stubs > 0
      ? '<div class="msg-box amber"><strong>Current state:</strong> ' + built + " modules are built (news fetch, grid, validator, LLM client, serialization, prompts) and " + stubs + " are still stubs (creator, player, improver, loop). The grid viewer and player replay below use the bundled sample puzzle until live runs write into <code>runs/</code>.</div>"
      : '<div class="msg-box"><strong>Current state:</strong> all core modules are implemented.</div>';

    return '<div class="stack">' + stateNote +
      '<div class="stats">' +
      '<div class="stat"><div class="k">Grid</div><div class="v">9 x 9</div><div class="d">exactly 8 connected words</div></div>' +
      '<div class="stat"><div class="k">Personas</div><div class="v">3</div><div class="d">same puzzle, different reading packs</div></div>' +
      '<div class="stat"><div class="k">Target band</div><div class="v">5 to 6 / 8</div><div class="d">per persona, per puzzle</div></div>' +
      '<div class="stat"><div class="k">Loop</div><div class="v">5 rounds</div><div class="d">then 3 unseen final days</div></div>' +
      '<div class="stat"><div class="k">Puzzles loaded</div><div class="v">' + puzzles.length + '</div><div class="d">' + (puzzles.filter(function (p) { return p.kind === "sample"; }).length ? "includes the sample fixture" : "from runs and submission") + "</div></div>" +
      '<div class="stat"><div class="k">News days cached</div><div class="v">' + newsDays + '</div><div class="d">data/news/*.json</div></div>' +
      "</div>" +

      '<div class="panel"><div class="between"><h2>End-to-end flow</h2><span class="pill">click any node to jump</span></div><p class="muted small" style="margin:4px 0 8px">One round: the creator turns a day of news into a validated puzzle, three isolated personas play it with different reading access, then the improver reads their play logs and rewrites the creator policy and memory for the next round.</p>' + flow + "</div>" +

      '<div class="grid-2">' +
      '<div class="panel"><h3>What "training" means here</h3><p class="muted small">No model weights are trained or fine-tuned. The LLM stays frozen. The creator "learns" by editing its own policy JSON and memory notes after reading how the personas played. Those edits are fed back into the next creator prompt, in context. The improvement log shows every policy diff and score change, and the ablation replays the frozen seed policy on the same days for comparison.</p></div>' +
      '<div class="panel"><h3>What you can inspect here</h3><ul class="muted small" style="margin:6px 0 0; padding-left:18px; line-height:1.9">' +
      "<li><strong>Grid &amp; clues</strong>: clickable 9x9 grid, word highlighting, clue lists, answer toggle, source links, validator result.</li>" +
      "<li><strong>Players</strong>: step-by-step replay of each persona, miss streak, solved letters on the grid, and exactly what each persona read in full versus headline only.</li>" +
      "<li><strong>Creator &amp; traces</strong>: pipeline stages, placed word cards, and raw agent LLM traces when runs write them.</li>" +
      "<li><strong>Learning loop</strong>: per-round scores versus the 5 to 6 target band, policy version diffs and memory notes.</li>" +
      "<li><strong>News corpus</strong>: every cached article by date and topic, with the per-persona read access view.</li>" +
      "<li><strong>Architecture</strong>: module status, symbols, data flow, and the trace JSONL contract.</li></ul></div></div>" +

      '<div class="panel"><div class="between"><h2>Puzzles in the repo</h2><span class="pill">' + puzzles.length + ' loaded</span></div><p class="muted small" style="margin:4px 0 10px">Newest run artifacts appear automatically after <code>python scripts/build_viewer_data.py</code>.</p><div class="puzzle-grid">' +
      (puzzles.length ? puzzles.map(function (p, i) { return puzzleCard(p, i); }).join("") : '<div class="muted">No puzzles found.</div>') +
      "</div></div></div>";
  }
  function puzzleCard(p, i) {
    const words = p.words || [];
    const counts = { sports: 0, entertainment: 0, current_affairs: 0, other: 0 };
    words.forEach(function (w) { counts[w.topic] = (counts[w.topic] || 0) + 1; });
    const errs = p.validation || [];
    return '<div class="puzzle-card" onclick="selectPuzzle(' + i + ')"><div class="between"><h4>' + esc(p.label || p.puzzle_id) + "</h4>" + (errs.length ? '<span class="chip miss">invalid</span>' : '<span class="chip hit">valid</span>') + '</div><div class="meta">' + esc(p.puzzle_id) + " | " + esc(p.news_date) + " | " + words.length + " words | " + (p.plays || []).length + " plays</div>" +
      '<div class="row" style="gap:5px">' + Object.keys(counts).filter(function (k) { return counts[k]; }).map(function (k) { return '<span class="chip"><span class="topic-dot" style="background:' + TOPIC_COLOR[k] + '"></span>' + esc(TOPIC_LABEL[k]) + " " + counts[k] + "</span>"; }).join("") + "</div>" +
      miniGridHTML(p) + "</div>";
  }
  function selectPuzzle(i) {
    state.puzzleIndex = i;
    const p = currentPuzzle();
    state.selectedWord = p && p.words && p.words.length ? p.words[0].id : null;
    state.step = 0;
    stopPlay();
    setTab("grid");
  }

  // ---------- grid tab ----------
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
  function renderGrid() {
    const p = currentPuzzle();
    if (!p) return '<div class="empty-state"><h3>No puzzle loaded</h3><p>Add puzzle JSON files under runs/ or submission/ and rebuild viewer data.</p></div>';
    if (!state.selectedWord && p.words && p.words.length) state.selectedWord = p.words[0].id;
    const selWord = (p.words || []).find(function (w) { return w.id === state.selectedWord; }) || null;
    const words = p.words || [];
    const clues = words.slice().sort(function (a, b) { return parseInt(a.id, 10) - parseInt(b.id, 10) || (a.id.endsWith("A") ? -1 : 1); });
    const across = clues.filter(function (w) { return w.direction === "across"; });
    const down = clues.filter(function (w) { return w.direction === "down"; });
    const clueList = function (list) {
      if (!list.length) return '<div class="muted small">none</div>';
      return list.map(function (w) {
        const act = w.id === state.selectedWord ? " active" : "";
        return '<div class="clue-item' + act + '" onclick="selectWord(\'' + esc(w.id) + '\')"><span class="cid">' + esc(w.id) + '</span><span class="ctext">' + esc(w.clue) + '</span><span class="clen">' + esc(w.topic.replace("_", " ")) + " " + w.answer.length + "</span></div>";
      }).join("");
    };
    const totalLetters = words.reduce(function (s, w) { return s + w.answer.length; }, 0);
    const cells = new Set();
    words.forEach(function (w) { wordCells(w).forEach(function (c) { cells.add(c[0] + "," + c[1]); }); });
    const crossings = totalLetters - cells.size;
    const counts = { sports: 0, entertainment: 0, current_affairs: 0, other: 0 };
    words.forEach(function (w) { counts[w.topic] = (counts[w.topic] || 0) + 1; });
    const errs = p.validation || [];
    const answersHidden = !state.showAnswers;

    const inspector = selWord ? (function () {
      const w = selWord;
      const src = w.source || {};
      const fullReaders = PERSONAS.filter(function (pid) { return PERSONA_META[pid].fav.indexOf(w.topic) !== -1; });
      const headlineReaders = PERSONAS.filter(function (pid) { return !fullReaders.includes(pid); });
      const extra = [];
      if (w.proper_noun != null) extra.push("proper noun: " + (w.proper_noun ? "yes" : "no"));
      if (w.evidence_scope) extra.push("evidence: " + w.evidence_scope);
      return '<div class="panel inspector"><div class="between"><h3>Word inspector</h3>' + topicChip(w.topic) + "</div>" +
        '<div class="wc-answer" style="font-size:24px;font-weight:700;letter-spacing:.08em;margin:2px 0">' + (answersHidden ? "• ".repeat(w.answer.length).trim() : esc(w.answer)) + "</div>" +
        '<div style="font-size:14px">' + esc(w.clue) + "</div>" +
        '<dl class="kv"><dt>id</dt><dd>' + esc(w.id) + " (" + esc(w.direction) + ")</dd>" +
        "<dt>start</dt><dd>row " + w.row + ", col " + w.col + ", " + w.answer.length + " letters</dd>" +
        "<dt>answer</dt><dd>" + (answersHidden ? "hidden, toggle answers" : esc(w.answer)) + "</dd>" +
        (extra.length ? "<dt>metadata</dt><dd>" + esc(extra.join(" | ")) + "</dd>" : "") +
        "<dt>full-text readers</dt><dd>" + (fullReaders.length ? fullReaders.map(function (pid) { return '<span class="chip" style="color:' + PERSONA_META[pid].color + '">' + PERSONA_META[pid].label + "</span>"; }).join(" ") : '<span class="faint">none</span>') + "</dd>" +
        "<dt>headline-only readers</dt><dd>" + (headlineReaders.length ? headlineReaders.map(function (pid) { return '<span class="chip">' + PERSONA_META[pid].label + "</span>"; }).join(" ") : '<span class="faint">none</span>') + "</dd></dl>" +
        '<div class="source-box"><div class="faint tiny" style="text-transform:uppercase;letter-spacing:.07em;margin-bottom:3px">Source article</div><a href="' + esc(src.url || "#") + '" target="_blank" rel="noopener">' + esc(src.title || "missing title") + "</a><div class=\"muted tiny\" style=\"margin-top:4px\">" + esc(hostOf(src.url)) + " | published " + esc(src.published_date || "") + "</div></div>" +
        "</div>";
    })() : '<div class="panel muted">Click a cell or clue to inspect a word.</div>';

    return '<div class="stack">' +
      '<div class="section-head"><div><h2>Grid &amp; clues</h2><p>Puzzle <strong>' + esc(p.label || p.puzzle_id) + "</strong> (" + esc(p.puzzle_id) + "), news date " + esc(p.news_date) + ". Click cells or clues; letters come from the bundled file, not from a model.</p></div>" +
      '<div class="row"><select onchange="selectPuzzle(Number(this.value))">' + (DATA.puzzles || []).map(function (x, i) { return '<option value="' + i + '"' + (i === state.puzzleIndex ? " selected" : "") + ">" + esc(x.label || x.puzzle_id) + "</option>"; }).join("") + "</select>" +
      '<button class="btn ' + (state.showAnswers ? "primary" : "") + '" onclick="toggleAnswers()">' + (state.showAnswers ? "Hide answers" : "Show answers") + "</button></div></div>" +

      '<div class="cw-layout">' +
      '<div class="stack"><div class="panel"><div class="cw-grid-wrap">' + gridHTML(p, { selectedWordId: state.selectedWord, revealAll: state.showAnswers, interactive: true }) +
      '<div class="cw-legend"><span><span class="legend-dot" style="background:#f4f1e8"></span>letter cell</span><span><span class="legend-dot" style="background:#0d1428;border:1px solid #263354"></span>block</span><span><span class="legend-dot" style="background:#bfe6fb"></span>active word</span><span><span class="legend-dot" style="background:#5eead4"></span>selected cell</span></div>' +
      '</div></div>' +
      '<div class="grid-3">' +
      '<div class="stat"><div class="k">Words</div><div class="v">' + words.length + '</div><div class="d">' + (words.length === 8 ? "exact count" : "expected 8") + "</div></div>" +
      '<div class="stat"><div class="k">Crossings</div><div class="v">' + crossings + '</div><div class="d">' + cells.size + " letter cells</div></div>" +
      '<div class="stat"><div class="k">Topics</div><div class="v" style="font-size:14px;line-height:1.7">' + ["sports", "entertainment", "current_affairs"].map(function (t) { return '<span style="color:' + TOPIC_COLOR[t] + '">' + counts[t] + "</span>"; }).join(" : ") + '</div><div class="d">sports : ent : current</div></div>' +
      "</div></div>" +

      '<div class="stack">' +
      '<div class="panel"><div class="between"><h3>Across</h3><span class="chip">' + across.length + '</span></div><div class="clue-list" style="margin-top:8px">' + clueList(across) + '</div><div class="between" style="margin-top:14px"><h3>Down</h3><span class="chip">' + down.length + '</span></div><div class="clue-list" style="margin-top:8px">' + clueList(down) + "</div></div>" +
      inspector +
      '<div class="panel"><div class="between"><h3>Validator</h3>' + (errs.length ? '<span class="pill rose">FAIL</span>' : '<span class="pill green">PASS</span>') + '</div>' +
      (errs.length ? '<ul class="small" style="color:var(--rose);margin:8px 0 0;padding-left:18px">' + errs.map(function (e) { return "<li>" + esc(e) + "</li>"; }).join("") + "</ul>" :
        '<ul class="small muted" style="margin:8px 0 0;padding-left:18px;line-height:1.8"><li>9 strings of 9 chars, A-Z or #</li><li>8 unique word ids and answers</li><li>grid runs match listed words</li><li>all letter cells connected</li><li>sources dated ' + esc(p.news_date) + "</li><li>one play per persona in plays</li></ul>") +
      "</div>" +
      "</div></div></div>";
  }

  // ---------- players tab ----------
  function playFor(puzzle, persona) {
    return ((puzzle && puzzle.plays) || []).find(function (x) { return x.persona === persona; }) || null;
  }
  function simulate(play, persona, puzzle, maxStep) {
    const limit = PERSONA_META[persona].limit;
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
  function setPersona(pid) { state.persona = pid; state.step = 0; stopPlay(); render(); }
  function stopPlay() { if (state.playTimer) { clearInterval(state.playTimer); state.playTimer = null; } }
  function replayPrev() { stopPlay(); state.step = Math.max(0, state.step - 1); render(); }
  function replayNext() { stopPlay(); const p = currentPuzzle(); const play = p ? playFor(p, state.persona) : null; const total = play ? (play.attempts || []).length : 0; state.step = Math.min(total, state.step + 1); render(); }
  function replayReset() { stopPlay(); state.step = 0; render(); }
  function replayPlay() {
    if (state.playTimer) { stopPlay(); render(); return; }
    const p = currentPuzzle(); const play = p ? playFor(p, state.persona) : null; const total = play ? (play.attempts || []).length : 0;
    if (state.step >= total) state.step = 0;
    state.playTimer = setInterval(function () {
      if (state.step >= total) { stopPlay(); render(); return; }
      state.step += 1; render();
    }, 900);
    render();
  }
  function readingRows(puzzle) {
    const corpus = (DATA.news || {})[puzzle.news_date];
    if (corpus && corpus.articles && corpus.articles.length) return corpus.articles.map(function (a) { return { title: a.title, url: a.url, outlet: a.outlet, topic: a.topic, body: a.body, id: a.id }; });
    const seen = {};
    const out = [];
    (puzzle.words || []).forEach(function (w) {
      const src = w.source || {};
      const key = (src.url || "") + "|" + (src.title || "");
      if (seen[key]) return;
      seen[key] = true;
      out.push({ title: src.title || "", url: src.url || "", outlet: hostOf(src.url), topic: w.topic, body: "", id: "src" });
    });
    return out;
  }
  function readingTable(puzzle, persona) {
    const rows = readingRows(puzzle);
    if (!rows.length) return '<div class="muted small">No reading pack available for this date yet. Cache news under data/news to see full text.</div>';
    const meta = PERSONA_META[persona];
    const fullCount = rows.filter(function (r) { return meta.fav.indexOf(r.topic) !== -1; }).length;
    return '<div class="between" style="margin-bottom:8px"><span class="muted small">' + fullCount + " articles read in full, " + (rows.length - fullCount) + " headline only (favourite topic: " + esc(meta.fav[0].replace("_", " ")) + ")</span></div>" +
      '<table class="reading-table"><thead><tr><th>Article</th><th>Topic</th><th>' + esc(meta.label) + " access</th></tr></thead><tbody>" +
      rows.map(function (r) {
        const full = meta.fav.indexOf(r.topic) !== -1;
        const body = r.body ? '<details class="body-details"><summary>read full article text</summary><div class="body-text">' + esc(r.body.slice(0, 1800)) + (r.body.length > 1800 ? " ..." : "") + "</div></details>" : "";
        return "<tr><td><a href=\"" + esc(r.url) + "\" target=\"_blank\" rel=\"noopener\">" + esc(r.title) + '</a><div class="faint tiny">' + esc(r.outlet || "") + "</div></td><td>" + topicChip(r.topic) + "</td><td>" + (full ? '<span class="chip hit">FULL TEXT</span>' + body : '<span class="chip">HEADLINE ONLY</span>') + "</td></tr>";
      }).join("") + "</tbody></table>";
  }
  function renderPlayers() {
    const p = currentPuzzle();
    if (!p) return '<div class="empty-state"><h3>No puzzle loaded</h3></div>';
    const plays = p.plays || [];
    if (plays.length === 0) {
      return '<div class="stack"><div class="section-head"><div><h2>Players</h2><p>Three personas, same puzzle, different reading packs. Plays appear here once player code writes them.</p></div></div><div class="panel empty-state"><h3>No plays recorded for ' + esc(p.puzzle_id) + '</h3><p>This file has no <code>plays</code> yet. Use the sample puzzle or run the player agent on this puzzle and rebuild viewer data.</p></div></div>';
    }
    if (!playFor(p, state.persona)) state.persona = PERSONAS.find(function (pid) { return playFor(p, pid); }) || "sports_fan";
    const play = playFor(p, state.persona);
    const attempts = (play && play.attempts) || [];
    const sim = simulate(play, state.persona, p, state.step);
    const finalSim = simulate(play, state.persona, p, attempts.length);
    const meta = PERSONA_META[state.persona];
    const activeAttempt = sim.active;
    const activeWord = activeAttempt ? p.words.find(function (w) { return w.id === activeAttempt.word; }) : null;
    const revealCells = new Set();
    sim.solvedIds.forEach(function (wid) { const w = p.words.find(function (x) { return x.id === wid; }); if (w) wordCells(w).forEach(function (cell) { revealCells.add(cell[0] + "," + cell[1]); }); });
    const targetLeft = (TARGET_MIN / WORD_TOTAL) * 100, targetWidth = ((TARGET_MAX - TARGET_MIN + 1) / WORD_TOTAL) * 100;
    const bar = '<div class="bar-track" style="margin:6px 0 3px"><div class="band" style="left:' + targetLeft + "%;width:" + targetWidth + '%"></div><div class="bar-fill" style="width:' + pct(sim.solved, WORD_TOTAL) + '"></div></div>';
    const streakDots = [];
    for (let i = 0; i < meta.limit; i++) streakDots.push('<span class="dot' + (i < sim.streak ? " on" : "") + '"></span>');
    const attemptRows = attempts.map(function (a, i) {
      const expected = (p.words.find(function (w) { return w.id === a.word; }) || {}).answer || "?";
      const correct = a.guess === expected;
      const cls = i === state.step - 1 ? " current" : i >= state.step ? " future" : "";
      let chip = '<span class="chip">pending</span>';
      if (i < state.step) chip = correct ? '<span class="chip hit">hit</span>' : (a.guess ? '<span class="chip miss">miss</span>' : '<span class="chip pass">pass</span>');
      return '<div class="attempt-row' + cls + '"><span class="who">' + (i + 1) + '</span><span class="who">' + esc(a.word) + '</span><span class="guess">' + (a.guess ? esc(a.guess) : '<span class="faint">(empty)</span>') + '<span class="truth">' + (i < state.step ? "vs " + esc(expected) : "") + "</span></span>" + chip + "</div>";
    }).join("");

    const personaCards = PERSONAS.map(function (pid) {
      const pl = playFor(p, pid);
      const sc = pl ? pl.words_solved : null;
      const band = scoreBand(sc);
      const m = PERSONA_META[pid];
      const liveLine = pid === state.persona ? ' | replay at step: ' + sim.solved + "/8" : "";
      return '<div class="persona-card' + (pid === state.persona ? " active" : "") + '" onclick="setPersona(\'' + pid + '\')">' +
        '<h3><span class="topic-dot" style="background:' + m.color + '"></span>' + esc(m.label) + '</h3>' +
        '<div class="score">' + (sc == null ? "n/a" : sc + " <small>/ 8</small>") + ' <span class="chip ' + band.cls + '" style="margin-left:6px">' + esc(band.label) + "</span></div>" +
        '<div class="desc">reads full ' + esc(m.fav[0].replace("_", " ")) + " only, gives up after " + m.limit + " misses in a row" + (pl && pl.gave_up ? ", gave up" : "") + "</div>" +
        '<div style="margin-top:8px" class="tiny muted">recorded result' + liveLine + "</div></div>";
    }).join("");

    const wordMatrix = '<table class="data-table"><thead><tr><th>Persona</th>' + (p.words || []).map(function (w) { return "<th>" + esc(w.id) + "<br><span class=faint>" + esc(w.topic.replace("_", " ")) + "</span></th>"; }).join("") + "</tr></thead><tbody>" +
      PERSONAS.map(function (pid) {
        const pl = playFor(p, pid);
        const answers = {}; (p.words || []).forEach(function (w) { answers[w.id] = w.answer; });
        const tried = {}; ((pl && pl.attempts) || []).forEach(function (a) { if (a.guess === answers[a.word]) tried[a.word] = true; else if (!(a.word in tried)) tried[a.word] = false; });
        return "<tr><td><strong>" + esc(PERSONA_META[pid].label) + "</strong><br><span class=faint>" + (pl ? pl.words_solved + "/8" : "no play") + "</span></td>" + (p.words || []).map(function (w) {
          return "<td>" + (tried[w.id] ? '<span class="chip hit">solved</span>' : w.id in tried ? '<span class="chip miss">missed</span>' : '<span class="chip">unseen</span>') + "</td>";
        }).join("") + "</tr>";
      }).join("") + "</tbody></table>";

    return '<div class="stack">' +
      '<div class="section-head"><div><h2>Players</h2><p>Replay how each persona played <strong>' + esc(p.label || p.puzzle_id) + "</strong>. The player never sees the answer key. After every attempt the grid shows only letters from words already solved.</p></div>" +
      '<div class="row"><select onchange="selectPuzzle(Number(this.value))">' + (DATA.puzzles || []).map(function (x, i) { return '<option value="' + i + '"' + (i === state.puzzleIndex ? " selected" : "") + ">" + esc(x.label || x.puzzle_id) + "</option>"; }).join("") + "</select></div></div>" +
      '<div class="persona-cards">' + personaCards + "</div>" +

      '<div class="grid-2">' +
      '<div class="panel"><div class="between"><h3>' + esc(meta.label) + ' replay</h3><span class="chip ' + (sim.gaveUp ? "miss" : sim.solved >= TARGET_MIN && sim.solved <= TARGET_MAX ? "hit" : "") + '">step ' + Math.min(state.step, attempts.length) + " / " + attempts.length + (sim.gaveUp ? " | gave up" : "") + "</span></div>" +
      '<div class="replay-controls" style="margin:10px 0"><button class="btn" onclick="replayReset()">Reset</button><button class="btn" onclick="replayPrev()" ' + (state.step <= 0 ? "disabled" : "") + '>Prev</button><button class="btn ' + (state.playTimer ? "primary" : "") + '" onclick="replayPlay()">' + (state.playTimer ? "Pause" : "Play replay") + '</button><button class="btn" onclick="replayNext()" ' + (state.step >= attempts.length ? "disabled" : "") + ">Next</button></div>" +
      gridHTML(p, { selectedWordId: activeAttempt ? activeAttempt.word : null, revealAll: false, revealCells: revealCells, interactive: false }) +
      '<div class="row" style="margin-top:10px;justify-content:space-between"><span class="muted small">solved so far: <strong>' + sim.solved + "</strong> / 8</span><span class=\"muted small\">target band 5 to 6</span></div>" + bar +
      '<div class="row" style="justify-content:space-between"><span class="muted small">miss streak: ' + sim.streak + " / " + meta.limit + '</span><span class="streak-dots">' + streakDots.join("") + "</span></div>" +
      (activeAttempt ? '<div class="msg-box" style="margin-top:12px"><strong>' + esc(activeAttempt.word) + "</strong>: " + (activeWord ? esc(activeWord.clue) : "") + "<br>guess <code>" + (activeAttempt.guess || "(empty)") + "</code> | " + (activeAttempt.correct ? '<span class="chip hit">correct</span>' : '<span class="chip miss">miss</span>') + " | streak " + activeAttempt.streak + "</div>" : '<div class="msg-box" style="margin-top:12px">Step ' + state.step + " of " + attempts.length + ". Press Play replay or Next to observe the next attempt.</div>") +
      "</div>" +

      '<div class="panel"><div class="between"><h3>Attempt timeline</h3><span class="pill">' + (play.gave_up ? "gave_up: true" : "gave_up: false") + "</span></div>" +
      '<div class="attempt-list" style="margin-top:8px">' + attemptRows + "</div>" +
      '<div class="between" style="margin-top:10px"><span class="muted small">Recorded result: ' + play.words_solved + " / 8" + (play.gave_up ? " (gave up after " + meta.limit + " misses in a row)" : "") + "</span></div>" +
      '<div class="msg-box amber" style="margin-top:10px"><strong>How this differs from a real person:</strong> the player LLM plans the order in one call, never sees letters revealed by earlier correct guesses, and treats each clue mostly on its own. Empty guesses count as misses and still count toward the give-up streak.</div>' +
      "</div></div>" +

      '<div class="panel"><h3>Solve matrix</h3><p class="muted small" style="margin:4px 0 8px">Which persona solved which word. This is the main signal the improver reads.</p>' + wordMatrix + "</div>" +

      '<div class="panel"><div class="between"><h3>Reading access for ' + esc(meta.label) + '</h3><span class="chip ok">' + esc(meta.fav[0].replace("_", " ")) + " full, everything else headline only</span></div><p class=\"muted small\" style=\"margin:4px 0 10px\">All three personas see all headlines. Only favourite-topic articles are read in full. Switch persona cards above to compare what each one could actually see.</p>" + readingTable(p, state.persona) + "</div>" +

      "</div>";
  }

  // ---------- creator & traces tab ----------
  function renderCreator() {
    const p = currentPuzzle();
    const creatorMod = moduleByPath("crossword/creator.py");
    const gridMod = moduleByPath("crossword/grid.py");
    const valMod = moduleByPath("crossword/validate.py");
    const newsMod = moduleByPath("crossword/news.py");
    const stages = [
      { n: "01", title: "News corpus", desc: "One day of dated articles, cached JSON.", mod: newsMod },
      { n: "02", title: "Candidate answers + clues", desc: "LLM reads news digest + policy, returns JSON candidates.", mod: creatorMod },
      { n: "03", title: "Filter + quota + grid fit", desc: "Rule checks, topic quota, 9x9 packer picks 8 that fit.", mod: gridMod },
      { n: "04", title: "Attach clues + sources", desc: "Join ids, positions, topics, source title, url, date.", mod: creatorMod },
      { n: "05", title: "Validate", desc: "Bundled check_puzzle rules must pass before play.", mod: valMod },
      { n: "06", title: "Play + improve", desc: "Three personas play, improver updates policy.", mod: moduleByPath("crossword/improve.py") },
    ];
    const pipeline = '<div class="pipeline">' + stages.map(function (s) {
      const st = s.mod ? s.mod.status : "stub";
      return '<div class="stage"><span class="status">' + badge(st) + '</span><span class="stage-num">' + s.n + "</span><h4>" + esc(s.title) + "</h4><p>" + esc(s.desc) + "</p></div>";
    }).join("") + "</div>";

    const words = (p && p.words) || [];
    const wordCards = words.map(function (w) {
      const src = w.source || {};
      const meta = [];
      meta.push(w.id + " " + w.direction);
      meta.push("r" + w.row + " c" + w.col);
      meta.push(w.answer.length + " letters");
      if (w.evidence_scope) meta.push("evidence: " + w.evidence_scope);
      if (w.proper_noun != null) meta.push("proper noun: " + (w.proper_noun ? "yes" : "no"));
      return '<div class="word-card"><div class="wc-top"><span class="wc-id">' + esc(w.id) + "</span>" + topicChip(w.topic) + '</div><div class="wc-answer">' + esc(w.answer) + '</div><div class="wc-clue">' + esc(w.clue) + '</div><div class="wc-meta">' + esc(meta.join(" | ")) + '</div><div class="wc-meta" style="margin-top:5px"><a href="' + esc(src.url || "#") + '" target="_blank" rel="noopener">' + esc(src.title || "") + "</a></div></div>";
    }).join("");

    const traces = DATA.traces || [];
    let tracesHTML;
    if (!traces.length) {
      tracesHTML = '<div class="empty-state"><h3>No live agent traces yet</h3><p>When creator, player or improver code writes JSONL events to <code>runs/traces/*.jsonl</code> (or <code>llm.py</code> logs calls there), every prompt, response, latency and token count appears here as an inspectable timeline.</p><p class="tiny faint" style="margin-top:10px">Expected one JSON object per line: {ts, round, agent, event, purpose, model, elapsed_s, usage, prompt, response, data}</p></div>';
    } else {
      tracesHTML = '<div class="trace-list">' + traces.slice().reverse().map(function (t) {
        const title = [t.round != null ? "R" + t.round : "", t.agent || t.event || "event", t.purpose || "", t.model || ""].filter(Boolean).join(" | ");
        const badges = [];
        if (t.elapsed_s != null) badges.push('<span class="chip">' + t.elapsed_s + " s</span>");
        if (t.usage && (t.usage.total_tokens || t.usage.total_token_count)) badges.push('<span class="chip">' + (t.usage.total_tokens || t.usage.total_token_count) + " tok</span>");
        let body = "";
        if (t.system) body += '<div><div class="faint tiny">SYSTEM</div><pre>' + esc(t.system) + "</pre></div>";
        if (t.prompt) body += '<div><div class="faint tiny">PROMPT</div><pre>' + esc(t.prompt) + "</pre></div>";
        if (t.response) body += '<div><div class="faint tiny">RESPONSE</div><pre>' + esc(t.response) + "</pre></div>";
        if (t.data) body += '<div><div class="faint tiny">DATA</div><pre>' + jsonBlock(t.data) + "</pre></div>";
        return '<details class="trace-item"><summary><strong>' + esc(title) + "</strong>" + badges.join("") + '<span class="faint tiny">' + esc((t.ts || "").replace("T", " ").slice(0, 19)) + "</span></summary><div class=\"trace-body\">" + (body || '<span class="muted small">no payload</span>') + "</div></details>";
      }).join("") + "</div>";
    }

    return '<div class="stack">' +
      '<div class="section-head"><div><h2>Creator &amp; agent traces</h2><p>The creator is an LLM plus deterministic code. Its inputs are the dated news digest, current policy and memory; its outputs are candidates, then a packed and validated puzzle.</p></div>' +
      '<div class="row"><span class="pill">creator: ' + esc(creatorMod ? creatorMod.status : "unknown") + "</span><span class=\"pill\">model <strong>" + esc((DATA.project || {}).model || "unset") + "</strong></span></div></div>" +
      '<div class="panel"><h3>Creator pipeline stages</h3><p class="muted small" style="margin:4px 0 10px">Stage badges show which code is built versus still stubbed. With stubs, this page shows the bundled sample puzzle as the worked artifact.</p>' + pipeline + "</div>" +
      '<div class="panel"><div class="between"><h3>Puzzle under inspection: ' + esc(p ? (p.label || p.puzzle_id) : "none") + '</h3>' + (p && p.kind ? '<span class="pill cyan">' + esc(p.kind) + " source</span>" : "") + "</div>" +
      '<p class="muted small" style="margin:4px 0 10px">' + (p ? "news_date " + esc(p.news_date) + " | " + (p.words || []).length + " words | " + ((p.validation || []).length ? "validator FAIL" : "validator PASS") : "") + "</p>" +
      '<div class="word-cards">' + (wordCards || '<div class="muted">No words.</div>') + "</div></div>" +
      '<div class="panel"><div class="between"><h3>Agent trace timeline</h3><span class="pill">' + traces.length + ' events</span></div><p class="muted small" style="margin:4px 0 8px">Raw observability stream from runs/traces JSONL files. Expand a row to read the exact prompt and response.</p>' + tracesHTML + "</div>" +
      "</div>";
  }

  // ---------- learning loop tab ----------
  function scoresForRound(r) {
    const s = r.solved || {};
    const out = {};
    PERSONAS.forEach(function (pid) { out[pid] = typeof s[pid] === "number" ? s[pid] : null; });
    return out;
  }
  function lineChart(rounds) {
    const W = 720, H = 250, padL = 42, padR = 20, padT = 22, padB = 42;
    const plotW = W - padL - padR, plotH = H - padT - padB;
    const n = Math.max(rounds.length, 1);
    const x = function (i) { return padL + (n === 1 ? plotW / 2 : (plotW * i) / (n - 1)); };
    const y = function (v) { return padT + plotH - (v / 8) * plotH; };
    const bandTop = y(TARGET_MAX + 1), bandBottom = y(TARGET_MIN);
    let svg = '<svg viewBox="0 0 ' + W + " " + H + '" style="width:100%;max-width:820px;height:auto" role="img" aria-label="Scores per round versus target band">';
    svg += '<rect x="' + padL + '" y="' + bandTop + '" width="' + plotW + '" height="' + (bandBottom - bandTop) + '" fill="rgba(74,222,128,0.10)"/>';
    svg += '<line x1="' + padL + '" y1="' + bandBottom + '" x2="' + (W - padR) + '" y2="' + bandBottom + '" stroke="rgba(74,222,128,0.6)" stroke-dasharray="4 4"/>';
    svg += '<line x1="' + padL + '" y1="' + bandTop + '" x2="' + (W - padR) + '" y2="' + bandTop + '" stroke="rgba(74,222,128,0.6)" stroke-dasharray="4 4"/>';
    svg += '<text x="' + (W - padR) + '" y="' + (bandTop - 6) + '" fill="#4ade80" font-size="10" text-anchor="end">target band 5 to 6</text>';
    for (let v = 0; v <= 8; v += 2) {
      svg += '<line x1="' + padL + '" y1="' + y(v) + '" x2="' + (W - padR) + '" y2="' + y(v) + '" stroke="#1d2947" stroke-width="1"/>';
      svg += '<text x="' + (padL - 8) + '" y="' + (y(v) + 4) + '" fill="#6b7a9c" font-size="10" text-anchor="end">' + v + "</text>";
    }
    rounds.forEach(function (r, i) {
      const label = r.round != null ? "R" + r.round : String(i + 1);
      svg += '<text x="' + x(i) + '" y="' + (H - 16) + '" fill="#93a1bf" font-size="10" text-anchor="middle">' + esc(label) + "</text>";
      if (r.news_date) svg += '<text x="' + x(i) + '" y="' + (H - 4) + '" fill="#6b7a9c" font-size="9" text-anchor="middle">' + esc(r.news_date.slice(5)) + "</text>";
    });
    PERSONAS.forEach(function (pid) {
      const meta = PERSONA_META[pid];
      const pts = [];
      rounds.forEach(function (r, i) {
        const sc = scoresForRound(r)[pid];
        if (sc != null) pts.push([x(i), y(sc), sc]);
      });
      if (pts.length > 1) {
        svg += '<polyline fill="none" stroke="' + meta.color + '" stroke-width="2.2" points="' + pts.map(function (p) { return p[0] + "," + p[1]; }).join(" ") + '"/>';
      }
      pts.forEach(function (p) {
        svg += '<circle cx="' + p[0] + '" cy="' + p[1] + '" r="4" fill="' + meta.color + '" stroke="#0b1020" stroke-width="1.5"><title>' + meta.label + ": " + p[2] + "/8</title></circle>";
      });
    });
    let lx = padL;
    PERSONAS.forEach(function (pid) {
      svg += '<rect x="' + lx + '" y="8" width="9" height="9" rx="2" fill="' + PERSONA_META[pid].color + '"/><text x="' + (lx + 13) + '" y="16" fill="#93a1bf" font-size="10">' + PERSONA_META[pid].short + "</text>";
      lx += 130;
    });
    svg += "</svg>";
    return svg;
  }
  function renderLoop() {
    const rounds = DATA.rounds || [];
    const policy = DATA.policy || {};
    const cfg = DATA.config || {};
    const trainDates = cfg.TRAINING_DATES || ["2026-12-26", "2026-12-27", "2026-12-28", "2026-12-29", "2026-12-30"];
    let content = "";
    if (rounds.length) {
      content += '<div class="panel"><div class="between"><h2>Score history</h2><span class="pill">' + rounds.length + " rounds</span></div><p class=\"muted small\" style=\"margin:4px 0 8px\">Solved words per persona per round. Green band is the 5 to 6 target.</p><div class=\"chart-wrap\">" + lineChart(rounds) + "</div></div>";
      content += '<div class="panel"><h3>Round table</h3><div style="overflow-x:auto"><table class="data-table"><thead><tr><th>Round</th><th>News date</th><th>Puzzle</th>' + PERSONAS.map(function (pid) { return "<th>" + esc(PERSONA_META[pid].short) + "</th>"; }).join("") + "<th>In band</th><th>Creator changes</th></tr></thead><tbody>" +
        rounds.map(function (r) {
          const sc = scoresForRound(r);
          const inBand = PERSONAS.filter(function (pid) { return sc[pid] != null && sc[pid] >= TARGET_MIN && sc[pid] <= TARGET_MAX; }).length;
          const changes = (r.changes || []).map(function (c) { return "<li>" + esc(c) + "</li>"; }).join("");
          return "<tr><td><strong>" + esc(r.round != null ? "R" + r.round : "-") + "</strong></td><td>" + esc(r.news_date || "-") + "</td><td>" + esc(r.puzzle_id || "-") + "</td>" +
            PERSONAS.map(function (pid) { const v = sc[pid]; const band = v == null ? "" : v >= TARGET_MIN && v <= TARGET_MAX ? " hit" : " miss"; return "<td>" + (v == null ? "-" : '<span class="chip' + band + '">' + v + "/8</span>") + "</td>"; }).join("") +
            "<td>" + inBand + "/3</td><td>" + (changes ? "<ul style='margin:0;padding-left:16px'>" + changes + "</ul>" : esc(r.diagnosis || r.change_summary || "-")) + "</td></tr>";
        }).join("") + "</tbody></table></div></div>";
    } else {
      content += '<div class="msg-box amber"><strong>No learning rounds yet.</strong> This page is wired to read <code>runs/loop/round-*/log_entry.json</code>, policy snapshots and optional <code>runs/loop/improvement_log.json</code>. Run the 5-round loop and rebuild viewer data to see real score lines, policy diffs and the creator diagnosis per round.</div>';
      content += '<div class="panel"><h3>Planned 5-round protocol</h3><p class="muted small" style="margin:4px 0 10px">Each round uses a different day of news. After each round, the improver reads all three play logs and updates the policy and memory before the next puzzle.</p><div class="round-cols">' +
        trainDates.map(function (d, i) {
          return '<div class="round-col pending"><h4>R' + (i + 1) + '</h4><div class="date">' + esc(d) + '</div><p>create puzzle</p><p>3 personas play</p><p>read play logs</p><p>update policy + memory</p><p class="faint" style="margin-top:6px">pending run</p></div>';
        }).join("") + "</div></div>";
      content += '<div class="panel"><div class="between"><h3>Target band reference</h3><span class="pill">5 or 6 of 8 words</span></div><p class="muted small" style="margin:4px 0 8px">Empty chart slot: score lines appear here once rounds exist. Anything below 5 is too hard for that persona, above 6 is too easy.</p><div class="chart-wrap">' + lineChart([]) + "</div></div>";
    }
    if (DATA.improvement_log && DATA.improvement_log.length) {
      content += '<div class="panel"><h3>Improvement log (code written)</h3><pre class="policy-pre">' + jsonBlock(DATA.improvement_log) + "</pre></div>";
    }
    content += '<div class="grid-2"><div class="panel"><h3>Current policy (state/policy.json)</h3><pre class="policy-pre">' + jsonBlock(policy) + "</pre></div><div class=\"panel\"><h3>Creator memory (state/memory.md)</h3><pre class=\"policy-pre\">" + esc(DATA.memory || "(empty)") + "</pre></div></div>";
    return '<div class="stack"><div class="section-head"><div><h2>Learning loop</h2><p>The creator improves itself between rounds by editing its policy and memory after reading play logs. No model weights are trained.</p></div><span class="pill">target 5 to 6 / 8 per persona</span></div>' + content + "</div>";
  }

  // ---------- news tab ----------
  function newsDates() { return Object.keys(DATA.news || {}).sort(); }
  function setNewsDate(d) { state.newsDate = d; render(); }
  function setNewsTopic(t) { state.newsTopic = t; render(); }
  function setNewsQuery(q) {
    state.newsQuery = q;
    const el = document.getElementById("news-list");
    if (el) el.innerHTML = newsListHTML();
  }
  function newsListHTML() {
    const corpus = (DATA.news || {})[state.newsDate];
    if (!corpus) return '<div class="empty-state"><h3>No articles for this date</h3></div>';
    const q = state.newsQuery.trim().toLowerCase();
    const items = (corpus.articles || []).filter(function (a) {
      if (state.newsTopic !== "all" && a.topic !== state.newsTopic) return false;
      if (q && !((a.title || "") + " " + (a.body || "") + " " + (a.outlet || "")).toLowerCase().includes(q)) return false;
      return true;
    });
    if (!items.length) return '<div class="empty-state"><h3>No matching articles</h3><p>Try a different topic or search term.</p></div>';
    return items.map(function (a) {
      const chips = PERSONAS.map(function (pid) {
        const full = PERSONA_META[pid].fav.indexOf(a.topic) !== -1;
        return '<span class="chip" style="opacity:' + (full ? "1" : ".62") + '">' + PERSONA_META[pid].short + ": " + (full ? "full" : "headline") + "</span>";
      }).join("");
      return '<div class="news-card"><div class="news-meta">' + topicChip(a.topic) + "<span>" + esc(a.outlet) + "</span><span>|</span><span>" + esc(a.published_date) + '</span></div><h3><a href="' + esc(a.url) + '" target="_blank" rel="noopener">' + esc(a.title) + '</a></h3><div class="row" style="gap:4px">' + chips + '</div><div class="news-body">' + esc((a.body || "").slice(0, 260)) + ((a.body || "").length > 260 ? " ..." : "") + (a.body && a.body.length > 260 ? '<details class="body-details"><summary>show full article text</summary><div class="body-text">' + esc(a.body) + "</div></details>" : "") + "</div></div>";
    }).join("");
  }
  function renderNews() {
    const dates = newsDates();
    if (!dates.length) {
      return '<div class="stack"><div class="section-head"><div><h2>News corpus</h2><p>One JSON file per day under data/news/.</p></div></div><div class="panel empty-state"><h3>No cached news yet</h3><p>Run <code>python run.py news 2026-12-30</code> (or fetch several days) to fill <code>data/news/</code>, then run <code>python scripts/build_viewer_data.py</code> and reload this page.</p></div></div>';
    }
    if (!state.newsDate || dates.indexOf(state.newsDate) === -1) state.newsDate = dates[dates.length - 1];
    const corpus = DATA.news[state.newsDate];
    const articles = corpus.articles || [];
    const counts = { all: articles.length, sports: 0, entertainment: 0, current_affairs: 0, other: 0 };
    articles.forEach(function (a) { counts[a.topic] = (counts[a.topic] || 0) + 1; });
    const topics = ["all", "sports", "entertainment", "current_affairs", "other"];
    return '<div class="stack">' +
      '<div class="section-head"><div><h2>News corpus</h2><p>Dated articles used by creator and players. Headline-only readers see the title; full-text readers see the body for their favourite topic.</p></div>' +
      '<div class="row"><select onchange="setNewsDate(this.value)">' + dates.map(function (d) { return '<option value="' + esc(d) + '"' + (d === state.newsDate ? " selected" : "") + ">" + esc(d) + "</option>"; }).join("") + "</select></div></div>" +
      '<div class="stats"><div class="stat"><div class="k">Articles</div><div class="v">' + articles.length + '</div><div class="d">' + esc(corpus.news_date) + '</div></div><div class="stat"><div class="k">Sports</div><div class="v" style="color:var(--sports)">' + (counts.sports || 0) + '</div><div class="d">full text for sports fan</div></div><div class="stat"><div class="k">Entertainment</div><div class="v" style="color:var(--ent)">' + (counts.entertainment || 0) + '</div><div class="d">full text for entertainment fan</div></div><div class="stat"><div class="k">Current affairs</div><div class="v" style="color:var(--ca)">' + (counts.current_affairs || 0) + '</div><div class="d">full text for current affairs fan</div></div></div>' +
      '<div class="news-controls"><button class="btn ' + (state.newsTopic === "all" ? "active" : "") + '" onclick="setNewsTopic(\'all\')">All ' + counts.all + "</button>" +
      topics.slice(1).map(function (t) { return '<button class="btn ' + (state.newsTopic === t ? "active" : "") + '" onclick="setNewsTopic(\'' + t + '\')">' + esc(TOPIC_LABEL[t]) + " " + (counts[t] || 0) + "</button>"; }).join("") +
      '<input type="search" placeholder="search title, outlet, body" value="' + esc(state.newsQuery) + '" oninput="setNewsQuery(this.value)" style="min-width:240px;flex:1"></div>' +
      '<div class="news-list" id="news-list">' + newsListHTML() + "</div>" +
      "</div>";
  }

  // ---------- architecture tab ----------
  function renderArchitecture() {
    const modules = DATA.modules || [];
    const cards = modules.map(function (m) {
      return '<div class="module-card"><div class="mc-head"><span class="mc-path">' + esc(m.path) + "</span>" + badge(m.status) + "</div><div strong>" + esc(m.name || "") + "</div>" +
        (m.note ? '<p>' + esc(m.note) + "</p>" : '<p class="faint">' + (m.todo_count ? m.todo_count + " TODO stubs remaining." : "Implemented.") + "</p>") +
        '<div class="syms">' + (m.symbols || []).map(function (s) { return "<code>" + esc(s) + "</code>"; }).join("") + "</div></div>";
    }).join("");
    const traceExample = '{"ts":"2026-12-30T10:00:00Z","round":1,"agent":"creator","event":"llm_call","purpose":"candidates","model":"@cf/openai/gpt-oss-120b","elapsed_s":14.2,"usage":{"total_tokens":1200},"prompt":"...","response":"...","data":{}}';
    return '<div class="stack">' +
      '<div class="section-head"><div><h2>Architecture &amp; observability</h2><p>Modules, data flow, and the contract for traces that feed this viewer.</p></div></div>' +
      '<div class="grid-2"><div class="panel"><h3>Layers</h3><table class="data-table"><thead><tr><th>Layer</th><th>Responsibility</th></tr></thead><tbody>' +
      "<tr><td><strong>News</strong></td><td>Fetch date-filtered articles per topic, cache JSON, build creator digest and per-persona reading packs (full text for favourite topics, headline only otherwise).</td></tr>" +
      "<tr><td><strong>Creator</strong></td><td>LLM proposes candidate answers and clues from the news digest under the current policy; code filters, picks 8, packs the grid, attaches sources, validates.</td></tr>" +
      "<tr><td><strong>Grid</strong></td><td>Deterministic backtracking packer, standard crossword numbering, layout checks matching check_puzzle.py.</td></tr>" +
      "<tr><td><strong>Players</strong></td><td>Three stateless persona calls on the same model, each with its own reading pack and miss limit. A simulator counts streaks and writes attempts.</td></tr>" +
      "<tr><td><strong>Improver</strong></td><td>Reads play logs, diagnoses miss patterns, writes a bounded policy patch and memory note, logs scores and changes.</td></tr>" +
      "<tr><td><strong>Orchestration</strong></td><td>Runs 5 training rounds, optional frozen-policy ablation, then final-1..3 on unseen days and copies submission files.</td></tr>" +
      "</tbody></table></div>" +
      '<div class="panel"><h3>What is real, what is stubbed</h3>' +
      '<p class="muted small">' + modules.filter(function (m) { return m.status === "implemented"; }).length + " implemented modules, " + modules.filter(function (m) { return m.status === "stub"; }).length + " stub modules, read from source at build time.</p>" +
      '<p class="muted small" style="margin-top:8px"><strong>Built:</strong> LLM client, news fetch + cache, 9x9 grid packer, numbering, validator wrapper, JSON I/O, prompt loader, viewer data builder.</p>' +
      '<p class="muted small"><strong>Stubs to fill:</strong> creator agent, player agent and simulator, improver, loop and final runner.</p>' +
      '<p class="muted small"><strong>No weights are trained.</strong> Learning means the improver rewrites policy JSON and memory notes, which are injected into the next creator prompt in context.</p></div></div>' +
      '<div class="panel"><div class="between"><h3>Module map</h3><span class="pill">' + modules.length + ' files</span></div><div class="module-grid" style="margin-top:10px">' + cards + "</div></div>" +
      '<div class="panel"><h3>Observability contract</h3><p class="muted small">To make new agents visible here, append JSON lines to <code>runs/traces/&lt;name&gt;.jsonl</code> with any of these fields, then run <code>python scripts/build_viewer_data.py</code> and reload.</p><pre class="policy-pre">' + esc(traceExample) + "</pre>" +
      '<p class="muted small" style="margin-top:8px">Runs can also write <code>runs/loop/round-N/puzzle.json</code>, <code>log_entry.json</code>, <code>policy_before.json</code>, <code>policy_after.json</code>, <code>runs/loop/improvement_log.json</code>, and <code>runs/final/final-*.json</code>. The viewer discovers them automatically. Keys never go into <code>data.js</code>; only <code>LLM_MODEL</code> and base URL host are shown.</p></div>' +
      '<div class="panel"><h3>How to regenerate this page</h3><pre class="policy-pre">python scripts/build_viewer_data.py\n# then open viewer/index.html in a browser, or serve it:\npython -m http.server 8000 --directory viewer</pre></div>' +
      "</div>";
  }

  // expose handlers used by inline onclick attributes
  window.setTab = setTab;
  window.selectPuzzle = selectPuzzle;
  window.gridCellClick = gridCellClick;
  window.selectWord = selectWord;
  window.toggleAnswers = toggleAnswers;
  window.setPersona = setPersona;
  window.replayPrev = replayPrev;
  window.replayNext = replayNext;
  window.replayPlay = replayPlay;
  window.replayReset = replayReset;
  window.setNewsDate = setNewsDate;
  window.setNewsTopic = setNewsTopic;
  window.setNewsQuery = setNewsQuery;

  function init() {
    const hash = (location.hash || "").replace("#", "");
    if (TABS.some(function (t) { return t.id === hash; })) state.tab = hash;
    const p = currentPuzzle();
    if (p && p.words && p.words.length) state.selectedWord = p.words[0].id;
    const dates = newsDates();
    if (dates.length) state.newsDate = dates[dates.length - 1];
    renderTop();
    renderTabs();
    render();
    window.addEventListener("hashchange", function () {
      const h = (location.hash || "").replace("#", "");
      if (TABS.some(function (t) { return t.id === h; }) && h !== state.tab) {
        state.tab = h; stopPlay(); renderTabs(); render();
      }
    });
  }

  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", init);
  else init();
})();
