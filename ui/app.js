"use strict";

const PYODIDE_URL = "https://cdn.jsdelivr.net/pyodide/v0.26.4/full/";
const CORE_FILES = ["lexer.py", "parser.py", "semantic.py", "codegen.py", "main.py", "shell.py"];
const STORE = { source: "slwb.source", name: "slwb.name", theme: "slwb.theme", live: "slwb.live", split: "slwb.split" };

const TYPES = new Set(["int", "float", "char", "bool"]);
const KEYWORDS = new Set(["const", "if", "else", "for", "while", "return"]);
const PHASES = ["lexical", "syntax", "semantic", "tac"];
const PHASE_INFO = {
  lexical: { name: "Lexical analysis", file: "lexer.py", tab: "tokens" },
  syntax: { name: "Syntax analysis", file: "parser.py", tab: "parser" },
  semantic: { name: "Semantic analysis", file: "semantic.py", tab: "semantic" },
  tac: { name: "Intermediate code", file: "codegen.py", tab: "tac" },
};
const TABS = ["overview", "tokens", "parser", "tree", "semantic", "tac", "errors", "console"];
const VIEW_INFO = {
  overview: ["Summary", "How far the program got through the four phases."],
  tokens: ["Tokens", "Every lexeme the lexer read, with its type, line and column."],
  parser: ["Parser steps", "Replay the recursive descent parser one decision at a time."],
  tree: ["Parse tree", "The tree the parser built. Drag to move, scroll to zoom, click a node to find its line."],
  semantic: ["Symbols & types", "Scopes, declarations, lookups and type checks in the order they happened."],
  tac: ["Three address code", "The intermediate code, and which source line produced each instruction."],
  errors: ["Problems", "Lexical, syntax and semantic errors with their line numbers."],
  console: ["Terminal output", "Exactly what the command line driver prints for this code."],
};
const KIND_COLOR = {
  KEYWORD: "var(--syn-kw)", IDENTIFIER: "var(--syn-fn)", INT_LITERAL: "var(--syn-num)", FLOAT_LITERAL: "var(--syn-num)",
  CHAR_LITERAL: "var(--syn-chr)", OPERATOR: "var(--syn-op)", DELIMITER: "var(--syn-punc)",
};
const SEM_KINDS = { scope: "scope", declare: "declare", lookup: "lookup", type: "type", check: "check", error: "error" };
const TREE_GROUPS = {
  Program: "prog", VarDecl: "decl", VarItem: "decl", FuncDecl: "decl", ParamList: "decl", Param: "decl",
  Block: "stmt", Assign: "stmt", IncDec: "stmt", If: "stmt", For: "stmt", Return: "stmt", CallStmt: "stmt",
  BinOp: "expr", UnaryOp: "expr", Cast: "expr", Call: "expr", Literal: "leaf", Var: "leaf",
};
const RULE_HELP = {
  program: "program → { function | varDecl }",
  topLevel: "looks two tokens ahead: '(' after type ID means a function",
  function: "function → type ID ( [params] ) block",
  param: "param → type ID",
  block: "block → { { statement } }",
  statement: "picks the statement kind from the first token (and the next one for identifiers)",
  varDecl: "varDecl → [const] type ID [= expr] { , ID [= expr] } ;",
  assign: "assign → ID = expr",
  update: "update → ID ++ | ID -- | assign",
  ifStmt: "ifStmt → if ( expr ) block [ else ( ifStmt | block ) ]",
  forStmt: "forStmt → for ( varDecl | assign ; expr ; update ) block",
  returnStmt: "returnStmt → return expr ;",
  call: "call → ID ( [ expr { , expr } ] )",
  expr: "expr → orExpr  (lowest precedence first)",
  orExpr: "orExpr → andExpr { || andExpr }",
  andExpr: "andExpr → eqExpr { && eqExpr }",
  eqExpr: "eqExpr → relExpr { (== | !=) relExpr }",
  relExpr: "relExpr → addExpr [ (< | <= | > | >=) addExpr ]",
  addExpr: "addExpr → mulExpr { (+ | -) mulExpr }",
  mulExpr: "mulExpr → unary { (* | / | %) unary }",
  unary: "unary → - unary | ! unary | ( type ) unary | primary",
  primary: "primary → literal | ID | call | ( expr )",
};

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => Array.from(root.querySelectorAll(sel));

const state = {
  result: null,
  compiledSource: null,
  running: false,
  pending: false,
  tab: "overview",
  dirty: new Set(TABS),
  fileName: localStorage.getItem(STORE.name) || "program.sl",
  tokenKind: null,
  tokenSearch: "",
  semView: "steps",
  semHidden: new Set(),
  tacView: "list",
  treeView: "right",
  focus: null,
  marks: [],
  errorLines: new Map(),
  player: { steps: [], stacks: [], depths: [], index: 0, timer: null },
  tree: { k: 1, x: 0, y: 0, width: 0, height: 0 },
  samples: [],
};

// escapes text so it can be dropped into innerHTML safely
function esc(text) {
  return String(text).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;");
}

function plural(n, word) {
  return `${n} ${word}${n === 1 ? "" : "s"}`;
}

// small popup message at the bottom of the screen
function toast(message) {
  const box = $("#toast");
  box.textContent = message;
  box.classList.add("show");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => box.classList.remove("show"), 2200);
}

function download(name, text, type = "text/plain") {
  const url = URL.createObjectURL(new Blob([text], { type }));
  const link = Object.assign(document.createElement("a"), { href: url, download: name });
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

async function copyText(text, what) {
  try {
    await navigator.clipboard.writeText(text);
    toast(`${what} copied to the clipboard`);
  } catch {
    toast("The browser blocked clipboard access");
  }
}

function emptyState(icon, title, text, action) {
  const icons = {
    play: '<path d="M7 5l12 7-12 7z"/>',
    stop: '<circle cx="12" cy="12" r="9"/><path d="M8 12h8"/>',
    ok: '<path d="M5 13l4 4L19 7"/>',
    code: '<path d="M9 7l-5 5 5 5M15 7l5 5-5 5"/>',
  };
  const button = action ? `<button class="btn ghost small" data-goto="${action.tab}">${esc(action.label)}</button>` : "";
  return `<div class="empty"><div class="empty-inner"><div class="empty-icon"><svg viewBox="0 0 24 24">${icons[icon]}</svg></div>
    <h3>${esc(title)}</h3><p>${text}</p>${button}</div></div>`;
}

// tells the user why a panel is empty: nothing compiled yet, or an earlier phase failed
function blockedPanel(phase) {
  const res = state.result;
  if (!res) return emptyState("play", "Nothing compiled yet", "Press <b>Run</b> or turn on <b>Live</b> to compile the code.");
  const stop = PHASES.indexOf(res.failed_at);
  if (res.failed_at && stop < PHASES.indexOf(phase)) {
    const name = PHASE_INFO[res.failed_at].name.toLowerCase();
    return emptyState("stop", "This phase did not run",
      `The ${name} found errors, so the compiler stopped before this phase (later phases would only report confusing follow-up errors).`,
      { tab: "errors", label: "Show the errors" });
  }
  return null;
}

const backend = {
  mode: null,
  label: "",
  py: null,

  // prefers the local Python server; falls back to running Python inside the browser
  async start() {
    if (!location.protocol.startsWith("http")) throw new Error("opened as a file");
    setBoot("Connecting to the local compiler…");
    try {
      const response = await fetchWithTimeout("api/health", 2000);
      if (response.ok) {
        const info = await response.json();
        this.mode = "server";
        this.label = `Local Python ${info.python}`;
        return;
      }
    } catch { }
    setBoot("Loading Python in your browser. The first visit takes a few seconds…");
    await this.startPyodide();
    this.mode = "browser";
    this.label = "In-browser Python (Pyodide)";
  },

  async startPyodide() {
    await loadScript(PYODIDE_URL + "pyodide.js");
    const py = await window.loadPyodide({ indexURL: PYODIDE_URL });
    const base = "/home/pyodide/smartlang";
    py.FS.mkdirTree(base + "/ui");
    for (const name of CORE_FILES) {
      const response = await fetch("../" + name);
      if (!response.ok) throw new Error(`could not load ${name}`);
      py.FS.writeFile(`${base}/${name}`, await response.text());
    }
    const sample = await fetch("../sample.sl").catch(() => null);
    if (sample && sample.ok) py.FS.writeFile(`${base}/sample.sl`, await sample.text());
    const bridge = await fetch("bridge.py");
    if (!bridge.ok) throw new Error("could not load bridge.py");
    py.FS.writeFile(`${base}/ui/bridge.py`, await bridge.text());
    py.runPython(`import sys, json\nsys.path.insert(0, "${base}/ui")\nimport bridge`);
    this.py = py;
  },

  async compile(source) {
    if (this.mode === "server") {
      const response = await fetch("api/compile", {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ source }),
      });
      const data = await response.json();
      if (!response.ok || data.error) throw new Error(data.error || `server answered ${response.status}`);
      return data;
    }
    this.py.globals.set("_source", source);
    return JSON.parse(this.py.runPython("json.dumps(bridge.compile_source(_source))"));
  },

  async samples() {
    if (this.mode === "server") return (await fetch("api/samples")).json();
    return JSON.parse(this.py.runPython("json.dumps(bridge.samples())"));
  },
};

function fetchWithTimeout(url, ms) {
  const control = new AbortController();
  const timer = setTimeout(() => control.abort(), ms);
  return fetch(url, { signal: control.signal, cache: "no-store" }).finally(() => clearTimeout(timer));
}

function loadScript(src) {
  return new Promise((resolve, reject) => {
    const tag = Object.assign(document.createElement("script"), { src, onload: resolve, onerror: () => reject(new Error("could not download Pyodide")) });
    document.head.append(tag);
  });
}

function setBoot(text) {
  $("#bootText").textContent = text;
}

const SYNTAX = /(\/\*[\s\S]*?(?:\*\/|$))|(\/\/[^\n]*)|('(?:\\.|[^'\\\n])*'?)|("(?:\\.|[^"\\\n])*"?)|(\d+(?:\.\d+)?(?:[A-Za-z_]\w*)?)|([A-Za-z_]\w*)|(&&|\|\||[=!<>]=|\+\+|--|[-+*/%=<>!])|([(){};,])|([@#$`?~&|.\\])/g;

// colours the source for the editor; this is only for looks, the real lexer is the Python one
function highlight(src) {
  let out = "";
  let last = 0;
  for (const m of src.matchAll(SYNTAX)) {
    out += esc(src.slice(last, m.index));
    const text = m[0];
    let cls = null;
    if (m[1] || m[2]) cls = "t-com";
    else if (m[3]) cls = text.length === 3 || /^'\\.'$/.test(text) ? "t-chr" : "t-bad";
    else if (m[4]) cls = "t-bad";
    else if (m[5]) cls = /[A-Za-z_]/.test(text) ? "t-bad" : "t-num";
    else if (m[6]) {
      if (TYPES.has(text)) cls = "t-type";
      else if (KEYWORDS.has(text)) cls = "t-kw";
      else if (text === "true" || text === "false") cls = "t-lit";
      else if (/^\s*\(/.test(src.slice(m.index + text.length))) cls = "t-fn";
    } else if (m[7]) cls = "t-op";
    else if (m[8]) cls = "t-punc";
    else if (m[9]) cls = "t-bad";
    out += cls ? `<span class="${cls}">${esc(text)}</span>` : esc(text);
    last = m.index + text.length;
  }
  return out + esc(src.slice(last));
}

const editor = {
  // wires up the textarea and the layers drawn behind it
  init() {
    this.ta = $("#code");
    this.hl = $("#hlLayer");
    this.markLayer = $("#markLayer");
    this.lineLayer = $("#lineLayer");
    this.layers = $("#layers");
    this.gutter = $("#gutterInner");
    this.lineHeight = parseFloat(getComputedStyle(document.documentElement).getPropertyValue("--line-h")) || 21;
    this.ta.addEventListener("input", () => this.changed());
    this.ta.addEventListener("scroll", () => this.syncScroll());
    this.ta.addEventListener("keydown", (e) => this.keys(e));
    ["click", "keyup", "select", "focus"].forEach((ev) => this.ta.addEventListener(ev, () => this.cursorMoved()));
    new ResizeObserver(() => this.syncScroll()).observe(this.ta);
  },

  get value() {
    return this.ta.value;
  },

  set value(text) {
    this.ta.value = text;
    this.ta.scrollTop = 0;
    this.ta.scrollLeft = 0;
    this.changed();
  },

  changed() {
    state.marks = [];
    state.focus = null;
    this.render();
    clearTimeout(this.saveTimer);
    this.saveTimer = setTimeout(() => localStorage.setItem(STORE.source, this.value), 300);
    if ($("#autoRun").checked) {
      clearTimeout(this.liveTimer);
      this.liveTimer = setTimeout(() => runCompile(), 550);
    } else if (state.result && this.value !== state.compiledSource) {
      setStatus("idle", "Code changed. Press Run to compile again.");
    }
  },

  render() {
    this.hl.innerHTML = highlight(this.value) + "\n";
    this.renderGutter();
    this.renderMarks();
    this.renderLines();
  },

  lineCount() {
    return this.value.split("\n").length;
  },

  cursor() {
    const before = this.value.slice(0, this.ta.selectionStart).split("\n");
    return { line: before.length, col: before[before.length - 1].length + 1 };
  },

  renderGutter() {
    const current = this.cursor().line;
    let html = "";
    for (let i = 1; i <= this.lineCount(); i++) {
      const err = state.errorLines.get(i);
      const cls = `gutter-line${err ? " has-error" : ""}${i === current ? " current" : ""}`;
      html += `<div class="${cls}"${err ? ` title="${esc(err)}"` : ""}>${i}</div>`;
    }
    this.gutter.innerHTML = html;
  },

  renderLines() {
    const h = this.lineHeight;
    const current = this.cursor().line;
    let html = document.activeElement === this.ta ? `<div class="line-bg current" style="top:${(current - 1) * h}px"></div>` : "";
    for (const line of state.errorLines.keys()) html += `<div class="line-bg error" style="top:${(line - 1) * h}px"></div>`;
    if (state.focus) html += `<div class="line-bg focus" style="top:${(state.focus - 1) * h}px"></div>`;
    this.lineLayer.innerHTML = html;
  },

  // draws coloured boxes behind tokens (the parser's current token, a clicked token, an error)
  renderMarks() {
    if (!state.marks.length) {
      this.markLayer.textContent = "";
      return;
    }
    const lines = this.value.split("\n");
    const byLine = new Map();
    for (const mark of state.marks) {
      if (!byLine.has(mark.line)) byLine.set(mark.line, []);
      byLine.get(mark.line).push(mark);
    }
    const out = lines.map((text, i) => {
      const marks = (byLine.get(i + 1) || []).sort((a, b) => a.col - b.col);
      let html = "";
      let pos = 0;
      for (const mark of marks) {
        const start = Math.max(mark.col - 1, pos);
        const end = Math.min(start + Math.max(mark.len, 1), Math.max(text.length, start + 1));
        html += esc(text.slice(pos, start)) + `<mark class="${mark.cls}">${esc(text.slice(start, end) || " ")}</mark>`;
        pos = end;
      }
      return html + esc(text.slice(pos));
    });
    this.markLayer.innerHTML = out.join("\n");
  },

  syncScroll() {
    const { scrollLeft: x, scrollTop: y } = this.ta;
    this.layers.style.transform = `translate(${-x}px, ${-y}px)`;
    this.gutter.style.transform = `translateY(${-y}px)`;
  },

  cursorMoved() {
    const { line, col } = this.cursor();
    $("#cursorPos").textContent = `Ln ${line}, Col ${col}`;
    if (line !== this.lastLine) {
      this.lastLine = line;
      this.renderGutter();
      this.renderLines();
    }
  },

  // scrolls a line into the middle of the editor and highlights it
  reveal(line, marks = []) {
    if (!line) return;
    state.focus = line;
    state.marks = marks;
    this.renderMarks();
    this.renderLines();
    const top = (line - 1) * this.lineHeight;
    const view = this.ta.clientHeight;
    if (top < this.ta.scrollTop + 20 || top > this.ta.scrollTop + view - 60) {
      this.ta.scrollTop = Math.max(0, top - view / 3);
    }
    if (marks[0]) {
      const left = (marks[0].col - 1) * this.charWidth();
      if (left < this.ta.scrollLeft || left > this.ta.scrollLeft + this.ta.clientWidth - 80) this.ta.scrollLeft = Math.max(0, left - 60);
    }
  },

  charWidth() {
    if (!this.cw) {
      const probe = Object.assign(document.createElement("span"), { textContent: "0".repeat(50) });
      this.hl.append(probe);
      this.cw = probe.getBoundingClientRect().width / 50 || 8;
      probe.remove();
    }
    return this.cw;
  },

  insert(text) {
    this.ta.focus();
    if (!document.execCommand("insertText", false, text)) {
      this.ta.setRangeText(text, this.ta.selectionStart, this.ta.selectionEnd, "end");
      this.changed();
    }
  },

  // tab indents, enter keeps the indentation, a closing brace on an empty line moves back
  keys(e) {
    const ta = this.ta;
    if (e.key === "Tab" && !e.ctrlKey && !e.altKey) {
      e.preventDefault();
      if (e.shiftKey) {
        const lineStart = ta.value.lastIndexOf("\n", ta.selectionStart - 1) + 1;
        const spaces = ta.value.slice(lineStart).match(/^ {1,4}/);
        if (spaces) {
          ta.setSelectionRange(lineStart, lineStart + spaces[0].length);
          this.insert("");
        }
      } else {
        this.insert("    ");
      }
    } else if (e.key === "Enter" && !e.ctrlKey && !e.metaKey && !e.shiftKey) {
      e.preventDefault();
      const before = ta.value.slice(0, ta.selectionStart);
      const lineStart = before.lastIndexOf("\n") + 1;
      const indent = before.slice(lineStart).match(/^\s*/)[0];
      const opens = /\{\s*$/.test(before);
      const closes = /^\s*\}/.test(ta.value.slice(ta.selectionEnd));
      if (opens && closes) {
        this.insert(`\n${indent}    \n${indent}`);
        ta.selectionStart = ta.selectionEnd = ta.selectionStart - indent.length - 1;
      } else {
        this.insert("\n" + indent + (opens ? "    " : ""));
      }
    } else if (e.key === "}") {
      const lineStart = ta.value.lastIndexOf("\n", ta.selectionStart - 1) + 1;
      const typed = ta.value.slice(lineStart, ta.selectionStart);
      if (/^ {4,}$/.test(typed)) {
        e.preventDefault();
        ta.setSelectionRange(ta.selectionStart - 4, ta.selectionStart);
        this.insert("}");
      }
    }
  },
};

// sends the code to the compiler and refreshes everything with the answer
async function runCompile(force = false) {
  if (!backend.mode) return;
  const source = editor.value;
  if (!force && state.result && source === state.compiledSource) return;
  if (!source.trim()) {
    state.result = null;
    state.errorLines = new Map();
    applyResult();
    setStatus("idle", "The editor is empty. Type some SmartLang or pick an example.");
    return;
  }
  if (state.running) {
    state.pending = true;
    return;
  }
  state.running = true;
  $("#runBtn").classList.add("busy");
  setStatus("busy", "Compiling…");
  $$(".stage").forEach((s) => { s.className = "stage running"; });
  try {
    state.result = await backend.compile(source);
    state.compiledSource = source;
    applyResult();
  } catch (err) {
    state.result = null;
    applyResult();
    setStatus("bad", `Could not compile: ${err.message}`);
    toast("The compiler could not be reached");
  } finally {
    state.running = false;
    $("#runBtn").classList.remove("busy");
    if (state.pending) {
      state.pending = false;
      runCompile();
    }
  }
}

function setStatus(kind, text) {
  const pill = $("#statusPill");
  pill.className = `status-pill ${kind === "idle" ? "" : kind}`;
  pill.textContent = { ok: "compiled", bad: "errors", busy: "working", idle: "ready" }[kind];
  $("#statusText").textContent = text;
}

function applyResult() {
  const res = state.result;
  state.errorLines = new Map();
  if (res) for (const err of res.errors) if (err.line && !state.errorLines.has(err.line)) state.errorLines.set(err.line, err.full);
  state.marks = [];
  state.focus = null;
  editor.render();
  updatePipeline();
  updateCounts();
  stopPlayer();
  buildPlayer();
  state.dirty = new Set(TABS);
  renderTab(state.tab);
  if (!res) return;
  const ms = res.stats.ms;
  if (res.ok) setStatus("ok", `All four phases passed in ${ms} ms: ${plural(res.stats.tokens, "token")}, ${plural(res.stats.instructions, "TAC instruction")}.`);
  else setStatus("bad", `${plural(res.errors.length, PHASE_INFO[res.failed_at].name.toLowerCase().replace(" analysis", "") + " error")} — compilation stopped (${ms} ms).`);
}

function updatePipeline() {
  const res = state.result;
  for (const stage of $$(".stage")) {
    const phase = stage.dataset.phase;
    const info = res && res.phases[phase];
    stage.className = `stage ${info ? info.status : ""}`;
    let text = "not run";
    if (info && info.status === "failed") text = plural(info.errors, "error");
    else if (info && info.status === "skipped") text = "skipped";
    else if (info) {
      const s = res.stats;
      text = { lexical: plural(s.tokens, "token"), syntax: plural(s.nodes, "node"),
        semantic: plural(s.symbols, "symbol"), tac: plural(s.instructions, "instruction") }[phase];
    }
    $(".stage-status", stage).textContent = text;
    stage.title = `${PHASE_INFO[phase].name}: ${text}`;
  }
}

function updateCounts() {
  const res = state.result;
  const set = (key, value) => { $(`[data-count="${key}"]`).textContent = value || ""; };
  set("tokens", res && res.tokens.length);
  set("steps", res && res.trace.length);
  set("tac", res && res.stats.instructions);
  set("errors", res && res.errors.length);
}

function switchTab(name) {
  state.tab = name;
  for (const tab of $$("#tabs [role=tab]")) tab.setAttribute("aria-selected", String(tab.dataset.tab === name));
  $("#viewTitle").textContent = VIEW_INFO[name][0];
  $("#viewSub").textContent = VIEW_INFO[name][1];
  for (const panel of $$(".panel")) panel.classList.toggle("active", panel.dataset.panel === name);
  if (name !== "parser") stopPlayer();
  renderTab(name);
}

// panels are drawn only when they are shown, and only once per compile
function renderTab(name) {
  if (!state.dirty.has(name)) {
    if (name === "parser") showStep(state.player.index);
    return;
  }
  state.dirty.delete(name);
  ({ overview: renderOverview, tokens: renderTokens, parser: renderParser, tree: renderTree,
    semantic: renderSemantic, tac: renderTac, errors: renderErrors, console: renderConsole })[name]();
}

function renderOverview() {
  const res = state.result;
  const body = $("#overviewPanel");
  if (!res) {
    body.innerHTML = `<div class="panel-body">${emptyState("code", "Ready when you are",
      "Write SmartLang in the editor above, pick one of the examples, or drop a <code>.sl</code> file. Then press <b>Compile</b> (Ctrl+Enter).")}</div>`;
    return;
  }
  const s = res.stats;
  const hero = res.ok
    ? `<div class="hero ok"><div class="hero-icon"><svg viewBox="0 0 24 24"><path d="M5 13l4 4L19 7"/></svg></div>
       <div><h2>Compiled successfully</h2><p>The program passed every check and was translated into ${plural(s.instructions, "three address instruction")} in ${s.ms} ms.</p></div></div>`
    : `<div class="hero bad"><div class="hero-icon"><svg viewBox="0 0 24 24"><path d="M6 6l12 12M18 6L6 18"/></svg></div>
       <div><h2>Stopped at ${PHASE_INFO[res.failed_at].name.toLowerCase()}</h2><p>${plural(res.errors.length, "error")} found. Later phases were skipped. Click an error to jump to its line.</p></div></div>`;
  const stats = {
    lexical: [[s.tokens, "tokens"], [res.errors.filter((e) => e.phase === "lexical").length, "errors"]],
    syntax: [[s.nodes, "tree nodes"], [s.steps, "parser steps"]],
    semantic: [[s.scopes, "scopes"], [s.symbols, "symbols"]],
    tac: [[s.instructions, "instructions"], [s.temps, "temps"], [s.labels, "labels"]],
  };
  const cards = PHASES.map((phase, i) => {
    const info = res.phases[phase];
    const numbers = info.status === "ok" ? stats[phase].map(([n, label]) => `<div class="pc-stat"><b>${n ?? 0}</b><span>${label}</span></div>`).join("")
      : info.status === "failed" ? `<div class="pc-stat"><b style="color:var(--bad)">${info.errors}</b><span>errors</span></div>`
      : `<div class="pc-stat"><span>did not run</span></div>`;
    return `<button class="phase-card" data-goto="${PHASE_INFO[phase].tab}">
      <div class="pc-top"><span class="pc-name">${i + 1}. ${PHASE_INFO[phase].name}</span><span class="badge ${info.status}">${info.status}</span></div>
      <div class="pc-file">${PHASE_INFO[phase].file}</div><div class="pc-stats" style="margin-top:8px">${numbers}</div></button>`;
  }).join("");
  let more;
  if (res.errors.length) {
    more = `<div class="section-title">Errors</div>${res.errors.slice(0, 6).map(errorButton).join("")}
      ${res.errors.length > 6 ? `<button class="btn ghost small" data-goto="errors">Show all ${res.errors.length}</button>` : ""}`;
  } else {
    more = `<div class="section-title">Look inside</div><div class="phase-grid">
      ${guide("parser", "Watch the parser", "Play the recursive descent step by step and see which rule handles each token.")}
      ${guide("tree", "Explore the parse tree", "Zoom, pan and click any node to find it in the code.")}
      ${guide("semantic", "Follow the type checks", "Every scope, declaration, lookup and operator check, in order.")}
      ${guide("tac", "Source ↔ TAC", "See exactly which instructions each line of code turned into.")}</div>`;
  }
  body.innerHTML = `<div class="panel-body">${hero}<div class="phase-grid">${cards}</div>${more}</div>`;
}

function guide(tab, title, text) {
  return `<button class="phase-card" data-goto="${tab}"><div class="pc-name">${title}</div><div class="muted" style="font-size:12.5px;margin-top:4px">${text}</div></button>`;
}

function sourceLine(line) {
  return (state.compiledSource || editor.value).split("\n")[line - 1] || "";
}

function errorButton(err) {
  const where = err.line ? `line ${err.line}` : "—";
  const src = err.line ? `<span class="err-src">${esc(sourceLine(err.line).trim())}</span>` : "";
  return `<button class="err-item" data-line="${err.line || ""}"><span class="err-line">${where}</span>
    <span><span class="err-msg">${esc(err.message)}</span>${src}</span></button>`;
}

function renderTokens() {
  const res = state.result;
  const body = $("#tokensBody");
  const chips = $("#tokenChips");
  if (!res) {
    chips.innerHTML = "";
    body.innerHTML = blockedPanel("lexical");
    return;
  }
  const counts = {};
  for (const t of res.tokens) counts[t.kind] = (counts[t.kind] || 0) + 1;
  chips.innerHTML = Object.entries(counts).map(([kind, n]) =>
    `<button class="chip ${state.tokenKind === kind ? "on" : ""}" data-kind="${kind}"><span class="dot" style="background:${KIND_COLOR[kind]}"></span>${kind.toLowerCase().replace("_", " ")} <b>${n}</b></button>`).join("");
  const query = state.tokenSearch.toLowerCase();
  const rows = res.tokens.map((t, i) => ({ ...t, i }))
    .filter((t) => (!state.tokenKind || t.kind === state.tokenKind) && (!query || t.value.toLowerCase().includes(query)))
    .map((t) => `<tr data-token="${t.i}"><td class="num">${t.i + 1}</td><td><span class="kind"><span class="dot" style="background:${KIND_COLOR[t.kind]}"></span>${t.kind}</span></td>
      <td><code>${esc(t.value)}</code></td><td class="num">${t.line}</td><td class="num">${t.col}</td></tr>`).join("");
  const lexErrors = res.errors.filter((e) => e.phase === "lexical");
  const alert = lexErrors.length ? `<div class="section-title" style="margin-top:0">Lexical errors</div>${lexErrors.map(errorButton).join("")}<div class="section-title">Tokens that were read</div>` : "";
  body.innerHTML = `${alert}<table class="data-table"><thead><tr><th>#</th><th>Type</th><th>Lexeme</th><th>Line</th><th>Col</th></tr></thead>
    <tbody>${rows || `<tr><td colspan="5" class="muted">No tokens match.</td></tr>`}</tbody></table>`;
}

function tokenMark(index, cls) {
  const t = state.result && state.result.tokens[index];
  return t ? { line: t.line, col: t.col, len: t.value.length, cls } : null;
}

// works out, for every step, the rule stack and the indentation, so jumping around is instant
function buildPlayer() {
  const res = state.result;
  const brief = $("#briefTrace").checked;
  const steps = res ? res.trace.filter((s) => !(brief && s.ladder)) : [];
  const stacks = [];
  const depths = [];
  const stack = [];
  for (const step of steps) {
    if (step.action === "exit" || step.action === "fail") stack.pop();
    depths.push(stack.length);
    if (step.action === "enter") stack.push(step.rule);
    stacks.push(step.action === "exit" || step.action === "fail" ? [...stack, `${step.rule}`] : stack.slice());
  }
  Object.assign(state.player, { steps, stacks, depths, index: 0 });
  state.dirty.add("parser");
}

const ACTION_MARK = { enter: ">", exit: "<", match: "=", fail: "x", error: "!", recover: "~" };

function renderParser() {
  const p = state.player;
  const blocked = blockedPanel("syntax");
  const view = $("#parserView");
  const disabled = !!blocked || !p.steps.length;
  $$("#player button, #player input, #player select").forEach((el) => { el.disabled = disabled; });
  if (disabled) {
    view.innerHTML = blocked || emptyState("play", "No steps", "There is nothing to show.");
    view.dataset.built = "";
    return;
  }
  if (!view.dataset.built) {
    view.innerHTML = `<div class="now" id="stepNow"></div>
      <div class="stack-wrap"><span class="label">Rule stack</span><div class="rule-stack" id="ruleStack"></div></div>
      <div class="stack-wrap"><span class="label">Input</span><div class="token-strip" id="tokenStrip"></div></div>
      <div class="step-log" id="stepLog" tabindex="0" aria-label="Parser steps"></div>`;
    view.dataset.built = "1";
  }
  $("#stepSlider").max = p.steps.length - 1;
  $("#stepLog").innerHTML = p.steps.map((s, i) =>
    `<div class="step-row a-${s.action}" data-step="${i}"><span class="sn">${i + 1}</span><span class="sl">${s.line || ""}</span><span class="sa">${"  ".repeat(p.depths[i])}${ACTION_MARK[s.action]} ${esc(stepLabel(s))}</span></div>`).join("");
  showStep(p.index, true);
}

function stepLabel(step) {
  if (step.action === "enter") return step.rule;
  if (step.action === "exit") return step.rule + (step.node ? `  => ${step.node}` : "");
  if (step.action === "fail") return `${step.rule} (gave up)`;
  return step.text;
}

function describeStep(step) {
  const tok = state.result.tokens[step.token];
  const tokText = tok ? `<code>${esc(tok.value)}</code> (${tok.kind.toLowerCase().replace("_", " ")}, line ${tok.line})` : "the end of the file";
  switch (step.action) {
    case "enter": return [`Entering <code>${step.rule}</code>`, `Next token is ${tokText}. ${esc(RULE_HELP[step.rule] || "")}`];
    case "match": return [`Matched ${tokText}`, "This is the token the grammar expected here, so the parser consumes it and moves on."];
    case "exit": return [`Finished <code>${step.rule}</code>${step.node ? ` and built a <b>${step.node}</b> node` : ""}`, "Control returns to the rule that called it."];
    case "fail": return [`<code>${step.rule}</code> gave up`, "A syntax error was raised inside this rule, so it stops and passes the error up to the statement loop."];
    case "error": return [esc(step.text), "The error is recorded. Instead of stopping, the parser now recovers so it can find later errors too."];
    case "recover": return ["Panic mode recovery", esc(step.text) + ". Parsing continues from that safe point."];
    default: return [esc(step.text), ""];
  }
}

// moves the player to one step and updates the description, stack, input strip, log and editor
function showStep(index, force = false) {
  const p = state.player;
  if (!p.steps.length || !$("#stepLog")) return;
  index = Math.max(0, Math.min(index, p.steps.length - 1));
  const previous = p.index;
  p.index = index;
  const step = p.steps[index];
  const [title, sub] = describeStep(step);
  $("#stepNow").className = `now a-${step.action}`;
  $("#stepNow").innerHTML = `<div class="now-icon">${ACTION_MARK[step.action]}</div><div><div class="now-title">${title}</div><div class="now-sub">${sub}</div></div>`;
  const stack = p.stacks[index];
  $("#ruleStack").innerHTML = stack.length ? stack.map((r, i) => `<span class="rule-pill ${i === stack.length - 1 ? "top" : ""}">${r}</span>`).join('<span class="rule-sep">›</span>') : '<span class="muted">empty</span>';
  const tokens = state.result.tokens;
  const center = step.token ?? Math.min(step.pos, tokens.length - 1);
  const from = Math.max(0, center - 5);
  const strip = [];
  for (let i = from; i < Math.min(tokens.length, from + 16); i++) {
    const cls = step.action === "match" && i === step.token ? "just" : i === step.pos && step.action !== "match" ? "cur" : i < step.pos ? "done" : "";
    strip.push(`<span class="tok ${cls}" title="${tokens[i].kind} at line ${tokens[i].line}">${esc(tokens[i].value)}<small>${tokens[i].kind.split("_")[0].toLowerCase()}</small></span>`);
  }
  if (step.pos >= tokens.length) strip.push('<span class="tok cur">EOF<small>end</small></span>');
  const stripBox = $("#tokenStrip");
  stripBox.innerHTML = strip.join("");
  const focusTok = $(".cur, .just", stripBox);
  if (focusTok) stripBox.scrollLeft = focusTok.offsetLeft - stripBox.offsetLeft - stripBox.clientWidth / 2 + focusTok.offsetWidth / 2;
  $("#stepSlider").value = index;
  $("#stepCount").textContent = `${index + 1} / ${p.steps.length}`;
  const log = $("#stepLog");
  log.querySelector(`[data-step="${previous}"]`)?.classList.remove("current");
  const row = log.querySelector(`[data-step="${index}"]`);
  if (row) {
    row.classList.add("current");
    if (force || previous !== index) keepVisible(log, row);
  }
  const cls = step.action === "match" ? "matched" : step.action === "error" || step.action === "fail" ? "problem" : "lookahead";
  const mark = tokenMark(step.token ?? step.pos, cls);
  if (mark && state.tab === "parser") editor.reveal(mark.line, [mark]);
}

// scrolls a list just enough to keep one row in view, without touching the rest of the page
function keepVisible(box, row) {
  const top = row.offsetTop - box.offsetTop;
  if (top < box.scrollTop + 20) box.scrollTop = Math.max(0, top - 40);
  else if (top + row.offsetHeight > box.scrollTop + box.clientHeight - 20) box.scrollTop = top - box.clientHeight + row.offsetHeight + 40;
}

function stopPlayer() {
  clearInterval(state.player.timer);
  state.player.timer = null;
  $("#player").classList.remove("playing");
}

function togglePlay() {
  const p = state.player;
  if (p.timer) return stopPlayer();
  if (!p.steps.length) return;
  if (p.index >= p.steps.length - 1) showStep(0);
  $("#player").classList.add("playing");
  p.timer = setInterval(() => {
    if (p.index >= p.steps.length - 1) return stopPlayer();
    showStep(p.index + 1);
  }, 1000 / Number($("#speedSelect").value));
}

function stepTo(where) {
  const p = state.player;
  stopPlayer();
  const target = { first: 0, prev: p.index - 1, next: p.index + 1, last: p.steps.length - 1 }[where];
  showStep(target);
}

function nextError() {
  const p = state.player;
  const order = [...p.steps.keys()].slice(p.index + 1).concat([...p.steps.keys()].slice(0, p.index + 1));
  const hit = order.find((i) => p.steps[i].action === "error");
  if (hit === undefined) return toast("The parser found no syntax errors in this program");
  stopPlayer();
  showStep(hit);
}

// lays the tree out either sideways (depth goes right) or top-down (depth goes down)
function layoutTree(root, dir) {
  const boxH = 30;
  const all = [];
  const measure = (n, depth) => {
    n.depth = depth;
    n.w = Math.max(54, n.label.length * 7.3 + 22);
    all.push(n);
    n.children.forEach((c) => measure(c, depth + 1));
  };
  measure(root, 0);
  if (dir === "down") {
    const gap = 14;
    const spanOf = (n) => {
      n.children.forEach(spanOf);
      const kids = n.children.reduce((sum, c) => sum + c.span, 0) + gap * Math.max(0, n.children.length - 1);
      n.span = Math.max(n.w, kids);
    };
    const place = (n, left) => {
      n.cy = n.depth * 66 + boxH / 2;
      if (n.children.length) {
        const total = n.children.reduce((sum, c) => sum + c.span, 0) + gap * (n.children.length - 1);
        let x = left + (n.span - total) / 2;
        for (const c of n.children) {
          place(c, x);
          x += c.span + gap;
        }
        n.cx = (n.children[0].cx + n.children[n.children.length - 1].cx) / 2;
      } else {
        n.cx = left + n.span / 2;
      }
    };
    spanOf(root);
    place(root, 0);
    return { nodes: all, width: root.span, height: Math.max(...all.map((n) => n.cy)) + boxH };
  }
  const gap = 8;
  const colW = [];
  for (const n of all) colW[n.depth] = Math.max(colW[n.depth] || 0, n.w);
  const colX = [];
  colW.forEach((w, d) => { colX[d] = d === 0 ? 0 : colX[d - 1] + colW[d - 1] + 46; });
  const spanOf = (n) => {
    n.children.forEach(spanOf);
    const kids = n.children.reduce((sum, c) => sum + c.span, 0) + gap * Math.max(0, n.children.length - 1);
    n.span = Math.max(boxH, kids);
  };
  const place = (n, top) => {
    n.cx = colX[n.depth] + n.w / 2;
    if (n.children.length) {
      const total = n.children.reduce((sum, c) => sum + c.span, 0) + gap * (n.children.length - 1);
      let y = top + (n.span - total) / 2;
      for (const c of n.children) {
        place(c, y);
        y += c.span + gap;
      }
      n.cy = n.children[0].cy;
    } else {
      n.cy = top + n.span / 2;
    }
  };
  spanOf(root);
  place(root, 0);
  const last = colW.length - 1;
  return { nodes: all, width: colX[last] + colW[last], height: root.span };
}

function edgePath(parent, child, dir) {
  if (dir === "down") {
    const y1 = parent.cy + 15;
    const y2 = child.cy - 15;
    const mid = (y1 + y2) / 2;
    return `M${parent.cx},${y1} C${parent.cx},${mid} ${child.cx},${mid} ${child.cx},${y2}`;
  }
  const x1 = parent.cx + parent.w / 2;
  const x2 = child.cx - child.w / 2;
  const mid = (x1 + x2) / 2;
  return `M${x1},${parent.cy} C${mid},${parent.cy} ${mid},${child.cy} ${x2},${child.cy}`;
}

function renderTree() {
  const body = $("#treeBody");
  const blocked = blockedPanel("syntax");
  if (blocked) {
    body.innerHTML = blocked;
    return;
  }
  const res = state.result;
  const note = res.failed_at === "syntax" ? `<div class="tree-legend" style="top:10px;bottom:auto;color:var(--warn)">Partial tree: statements with syntax errors were dropped</div>` : "";
  if (state.treeView === "text") {
    body.innerHTML = `<pre class="tree-text">${esc(res.tree_text)}</pre>${note}`;
    return;
  }
  const dir = state.treeView;
  const root = JSON.parse(JSON.stringify(res.tree));
  const layout = layoutTree(root, dir);
  const edges = [];
  const walk = (n) => n.children.forEach((c) => { edges.push(`<path class="edge" d="${edgePath(n, c, dir)}"/>`); walk(c); });
  walk(root);
  const shapes = layout.nodes.map((n) => `<g class="tn g-${TREE_GROUPS[n.kind] || "expr"}" data-line="${n.line || ""}"><title>${esc(n.label)} (line ${n.line})</title>
    <rect x="${n.cx - n.w / 2}" y="${n.cy - 15}" width="${n.w}" height="30" rx="7"/><text x="${n.cx}" y="${n.cy}">${esc(n.label)}</text></g>`).join("");
  Object.assign(state.tree, { width: layout.width, height: layout.height, rootX: root.cx, rootY: root.cy, dir });
  body.innerHTML = `<svg id="treeSvg" xmlns="http://www.w3.org/2000/svg"><g id="treeG">${edges.join("")}${shapes}</g></svg>
    <div class="tree-legend"><span><i style="border-color:var(--syn-type)"></i>declarations</span><span><i style="border-color:var(--syn-kw)"></i>statements</span>
    <span><i style="border-color:var(--syn-fn)"></i>expressions</span><span><i style="border-color:var(--syn-num)"></i>leaves</span>
    <span class="muted">drag to move · scroll to zoom · click a node to find it</span></div>${note}`;
  startTreeView();
  bindTreePanZoom($("#treeSvg"));
}

// shows the whole tree if it is small enough to read, otherwise starts at a readable size near the root
function startTreeView() {
  const svg = $("#treeSvg");
  if (!svg) return;
  const box = svg.getBoundingClientRect();
  const t = state.tree;
  if (!box.width) return;
  const fit = Math.min((box.width - 40) / t.width, (box.height - 80) / t.height, 1.3);
  if (fit >= 0.6) return fitTree();
  t.k = 0.9;
  if (t.dir === "down") {
    t.x = box.width / 2 - t.rootX * t.k;
    t.y = 24;
  } else {
    t.x = 24;
    t.y = 24 - (t.rootY - 15) * t.k;
  }
  applyTreeTransform();
}

function applyTreeTransform() {
  const t = state.tree;
  const g = $("#treeG");
  if (g) g.setAttribute("transform", `translate(${t.x},${t.y}) scale(${t.k})`);
  $("#zoomLabel").textContent = `${Math.round(t.k * 100)}%`;
}

function fitTree() {
  const svg = $("#treeSvg");
  if (!svg) return;
  const box = svg.getBoundingClientRect();
  const t = state.tree;
  if (!box.width) return;
  t.k = Math.min((box.width - 40) / t.width, (box.height - 70) / t.height, 1.4);
  t.k = Math.max(t.k, 0.08);
  t.x = (box.width - t.width * t.k) / 2;
  t.y = (box.height - 40 - t.height * t.k) / 2;
  applyTreeTransform();
}

function zoomTree(factor, cx, cy) {
  const svg = $("#treeSvg");
  if (!svg) return;
  const t = state.tree;
  const box = svg.getBoundingClientRect();
  cx = cx ?? box.width / 2;
  cy = cy ?? box.height / 2;
  const k = Math.max(0.05, Math.min(4, t.k * factor));
  t.x = cx - (cx - t.x) * (k / t.k);
  t.y = cy - (cy - t.y) * (k / t.k);
  t.k = k;
  applyTreeTransform();
}

function bindTreePanZoom(svg) {
  let drag = null;
  svg.addEventListener("wheel", (e) => {
    e.preventDefault();
    const box = svg.getBoundingClientRect();
    zoomTree(e.deltaY < 0 ? 1.12 : 1 / 1.12, e.clientX - box.left, e.clientY - box.top);
  }, { passive: false });
  svg.addEventListener("pointerdown", (e) => {
    drag = { x: e.clientX, y: e.clientY, tx: state.tree.x, ty: state.tree.y, moved: false };
    svg.setPointerCapture(e.pointerId);
  });
  svg.addEventListener("pointermove", (e) => {
    if (!drag) return;
    const dx = e.clientX - drag.x;
    const dy = e.clientY - drag.y;
    if (Math.abs(dx) + Math.abs(dy) > 3) {
      drag.moved = true;
      svg.classList.add("dragging");
    }
    state.tree.x = drag.tx + dx;
    state.tree.y = drag.ty + dy;
    applyTreeTransform();
  });
  svg.addEventListener("pointerup", (e) => {
    svg.classList.remove("dragging");
    const wasDrag = drag && drag.moved;
    drag = null;
    if (wasDrag) return;
    const node = document.elementFromPoint(e.clientX, e.clientY)?.closest(".tn");
    if (node && node.dataset.line) editor.reveal(Number(node.dataset.line));
  });
}

// copies the computed colours into the SVG so the downloaded file looks the same outside the page
function downloadTree() {
  const svg = $("#treeSvg");
  if (!svg) return toast("Switch to the diagram view first");
  const t = state.tree;
  const clone = svg.cloneNode(true);
  const originals = $$("*", svg);
  $$("*", clone).forEach((el, i) => {
    const style = getComputedStyle(originals[i]);
    for (const prop of ["fill", "stroke", "stroke-width", "font-family", "font-size", "font-weight", "dominant-baseline", "text-anchor"]) {
      el.style.setProperty(prop, style.getPropertyValue(prop));
    }
  });
  clone.querySelector("#treeG").setAttribute("transform", "translate(20,30)");
  clone.setAttribute("width", t.width + 40);
  clone.setAttribute("height", t.height + 40);
  clone.setAttribute("viewBox", `0 0 ${t.width + 40} ${t.height + 40}`);
  const bg = document.createElementNS("http://www.w3.org/2000/svg", "rect");
  Object.entries({ width: "100%", height: "100%", fill: getComputedStyle(document.body).backgroundColor }).forEach(([k, v]) => bg.setAttribute(k, v));
  clone.prepend(bg);
  download("parse_tree.svg", new XMLSerializer().serializeToString(clone), "image/svg+xml");
}

function renderSemantic() {
  const body = $("#semanticBody");
  const chips = $("#semChips");
  const blocked = blockedPanel("semantic");
  if (blocked) {
    chips.innerHTML = "";
    body.innerHTML = blocked;
    return;
  }
  const res = state.result;
  if (state.semView === "tables") {
    chips.innerHTML = "";
    body.innerHTML = res.scopes.map((scope) => {
      const rows = scope.symbols.map((s) => {
        let details = s.kind === "function" ? `<span class="tag">(${s.params.join(", ")})</span>` : "";
        if (s.const) details += ' <span class="tag">const</span>';
        if (s.tac !== s.name) details += ` <span class="tag warn">TAC name ${esc(s.tac)}</span>`;
        return `<tr data-line="${s.line}"><td><code>${esc(s.name)}</code></td><td>${s.kind}</td><td><code>${s.type}</code></td><td class="num">${s.line}</td><td>${details}</td></tr>`;
      }).join("");
      const table = rows ? `<table class="data-table"><thead><tr><th>Name</th><th>Kind</th><th>Type</th><th>Line</th><th>Details</th></tr></thead><tbody>${rows}</tbody></table>`
        : '<div class="empty-scope">no names declared here</div>';
      return `<div class="scope-card" style="margin-left:${scope.level * 22}px"><div class="scope-head"><span class="lvl">level ${scope.level}</span>${esc(scope.name)}
        <span class="parent">${scope.parent ? `inside ${esc(scope.parent)}` : "outermost scope"}</span></div>${table}</div>`;
    }).join("");
    return;
  }
  const counts = {};
  for (const s of res.semantic_steps) counts[s.kind] = (counts[s.kind] || 0) + 1;
  chips.innerHTML = Object.keys(SEM_KINDS).filter((k) => counts[k]).map((k) =>
    `<button class="chip ${state.semHidden.has(k) ? "" : "on"}" data-semkind="${k}"><span class="dot k-${k}" style="background:var(--c)"></span>${k} <b>${counts[k]}</b></button>`).join("");
  body.innerHTML = res.semantic_steps.map((s, i) => state.semHidden.has(s.kind) ? "" :
    `<div class="sem-row k-${s.kind}" ${lineFrom(s.text) ? `data-line="${lineFrom(s.text)}"` : ""}><span class="sn">${i + 1}</span><span class="sem-tag">${s.kind}</span>
     <span class="sem-text">${"  ".repeat(s.level)}${esc(s.text)}</span></div>`).join("");
}

function lineFrom(text) {
  const m = /line (\d+)/.exec(text);
  return m ? Number(m[1]) : null;
}

// colours the parts of a TAC instruction: keywords, temporaries and labels
function tacHtml(text) {
  return esc(text)
    .replace(/\b(ifFalse|if|goto|param|call|return|minus|not|function|end)\b/g, '<span class="tac-kw">$1</span>')
    .replace(/\b(t\d+)\b/g, '<span class="tac-tmp">$1</span>')
    .replace(/\b(L\d+)\b/g, '<span class="tac-lbl">$1</span>');
}

function renderTac() {
  const body = $("#tacBody");
  const blocked = blockedPanel("tac");
  if (blocked) {
    body.innerHTML = blocked;
    return;
  }
  const items = state.result.tac;
  if (state.tacView === "list") {
    const rows = items.map((it) => {
      const src = it.line ? `<span class="src-chip">line ${it.line}</span>` : "";
      if (it.type === "instr") return `<tr data-line="${it.line || ""}"><td class="num">${it.n}</td><td>${tacHtml(it.text)}</td><td class="src">${src}</td></tr>`;
      return `<tr class="t-${it.type}" data-line="${it.line || ""}"><td></td><td>${tacHtml(it.text)}</td><td class="src">${it.type === "header" ? src : ""}</td></tr>`;
    }).join("");
    body.innerHTML = `<table class="data-table tac-table"><tbody>${rows}</tbody></table>`;
    return;
  }
  const groups = [];
  for (const it of items) {
    if (it.type === "header" && !it.text.startsWith("function")) continue;
    const last = groups[groups.length - 1];
    if (last && last.line === it.line) last.items.push(it);
    else groups.push({ line: it.line, items: [it] });
  }
  body.innerHTML = groups.map((g) => `<div class="map-group" data-line="${g.line || ""}">
    <div class="map-src">${g.line ? `<span class="ln">${g.line}</span>${highlight(sourceLine(g.line).trim())}` : '<span class="muted">(program)</span>'}</div>
    <div class="map-tac">${g.items.map((it) => it.type === "instr" ? tacHtml(it.text) : `<span class="tac-lbl">${tacHtml(it.text)}</span>`).join("\n")}</div></div>`).join("");
}

function renderErrors() {
  const body = $("#errorsBody");
  const res = state.result;
  if (!res) {
    body.innerHTML = emptyState("play", "Nothing compiled yet", "Run the compiler to check the code for errors.");
    return;
  }
  if (!res.errors.length) {
    body.innerHTML = emptyState("ok", "No errors", "The lexer, parser and semantic analyzer all accepted this program.");
    return;
  }
  body.innerHTML = PHASES.filter((p) => res.errors.some((e) => e.phase === p)).map((phase) => `<div class="err-group">
    <div class="section-title" style="margin-top:0">${PHASE_INFO[phase].name} · ${plural(res.errors.filter((e) => e.phase === phase).length, "error")}</div>
    ${res.errors.filter((e) => e.phase === phase).map(errorButton).join("")}</div>`).join("");
}

function renderConsole() {
  const res = state.result;
  const out = $("#consoleOut");
  if (!res) {
    out.textContent = "Run the compiler to see the command line output here.";
    return;
  }
  out.innerHTML = res.console.split("\n").map((line) => {
    if (/error at line|errors? found|Compilation stopped/.test(line)) return `<span class="c-err">${esc(line)}</span>`;
    if (/Compilation finished|No semantic errors/.test(line)) return `<span class="c-ok">${esc(line)}</span>`;
    if (/^\s*(PHASE|=====|LEXICAL ERRORS|SYNTAX ERRORS|SEMANTIC ERRORS)/.test(line)) return `<span class="c-head">${esc(line)}</span>`;
    return esc(line);
  }).join("\n");
}

function loadSource(text, name) {
  editor.value = text.replace(/\r\n/g, "\n");
  state.fileName = name || "program.sl";
  localStorage.setItem(STORE.name, state.fileName);
  $("#fileName").textContent = state.fileName;
  editor.ta.focus();
  editor.ta.setSelectionRange(0, 0);
  if (!$("#autoRun").checked) runCompile(true);
}

function openFile(file) {
  if (!file) return;
  if (file.size > 400 * 1024) return toast("That file is too large for a SmartLang program");
  const reader = new FileReader();
  reader.onload = () => {
    loadSource(String(reader.result), file.name);
    toast(`Opened ${file.name}`);
  };
  reader.readAsText(file);
}

function fillSamples() {
  const select = $("#sampleSelect");
  const groups = { "Project files": [], "Small examples": [] };
  state.samples.forEach((s, i) => groups[s.name.startsWith("example:") ? "Small examples" : "Project files"].push(
    `<option value="${i}">${esc(s.name.replace("example: ", ""))}</option>`));
  select.innerHTML = '<option value="">Examples…</option>' + Object.entries(groups).filter(([, o]) => o.length)
    .map(([label, options]) => `<optgroup label="${label}">${options.join("")}</optgroup>`).join("");
}

function setTheme(theme) {
  document.documentElement.dataset.theme = theme;
  localStorage.setItem(STORE.theme, theme);
  $("#themeBtn").innerHTML = theme === "dark"
    ? '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>'
    : '<svg viewBox="0 0 24 24"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>';
  if (state.tab === "tree") renderTree();
  else state.dirty.add("tree");
}

function setSplit(percent) {
  percent = Math.max(20, Math.min(75, percent));
  $("#workspace").style.setProperty("--top", `${percent}%`);
  localStorage.setItem(STORE.split, percent);
  editor.syncScroll();
}

function bindSplitter() {
  const bar = $("#splitter");
  bar.addEventListener("pointerdown", (e) => {
    bar.setPointerCapture(e.pointerId);
    bar.classList.add("dragging");
    const box = $("#workspace").getBoundingClientRect();
    const move = (ev) => setSplit(((ev.clientY - box.top) / box.height) * 100);
    const up = () => {
      bar.classList.remove("dragging");
      bar.removeEventListener("pointermove", move);
      bar.removeEventListener("pointerup", up);
      if (state.tab === "tree") startTreeView();
    };
    bar.addEventListener("pointermove", move);
    bar.addEventListener("pointerup", up);
  });
  bar.addEventListener("keydown", (e) => {
    const now = parseFloat(localStorage.getItem(STORE.split)) || 46;
    if (e.key === "ArrowUp") setSplit(now - 2);
    if (e.key === "ArrowDown") setSplit(now + 2);
  });
}

function typingInField(e) {
  const tag = e.target.tagName;
  return tag === "TEXTAREA" || (tag === "INPUT" && !["checkbox", "range"].includes(e.target.type)) || tag === "SELECT";
}

// keyboard shortcuts that work anywhere on the page
function onKey(e) {
  const ctrl = e.ctrlKey || e.metaKey;
  if (ctrl && e.key === "Enter") {
    e.preventDefault();
    runCompile(true);
  } else if (ctrl && e.key.toLowerCase() === "s") {
    e.preventDefault();
    download(state.fileName, editor.value);
  } else if (ctrl && e.key.toLowerCase() === "o") {
    e.preventDefault();
    $("#fileInput").click();
  } else if (e.altKey && /^[1-8]$/.test(e.key)) {
    e.preventDefault();
    switchTab(TABS[Number(e.key) - 1]);
  } else if (!typingInField(e) && !ctrl && !e.altKey) {
    if (e.key === "?") $("#helpDialog").showModal();
    else if (state.tab === "parser" && state.player.steps.length) {
      const keys = { ArrowLeft: "prev", ArrowRight: "next", Home: "first", End: "last" };
      if (keys[e.key]) {
        e.preventDefault();
        stepTo(keys[e.key]);
      } else if (e.key === " ") {
        e.preventDefault();
        togglePlay();
      }
    }
  }
}

// one click handler for everything that can point back at a line of code
function onClick(e) {
  const go = e.target.closest("[data-goto]");
  if (go) return switchTab(go.dataset.goto);
  const tokenRow = e.target.closest("[data-token]");
  if (tokenRow) {
    const mark = tokenMark(Number(tokenRow.dataset.token), "pick");
    return editor.reveal(mark.line, [mark]);
  }
  const step = e.target.closest(".step-row");
  if (step) {
    stopPlayer();
    return showStep(Number(step.dataset.step));
  }
  const err = e.target.closest(".err-item");
  if (err && err.dataset.line) {
    const line = Number(err.dataset.line);
    const text = sourceLine(line);
    return editor.reveal(line, [{ line, col: text.search(/\S/) + 1, len: text.trim().length, cls: "problem" }]);
  }
  const lined = e.target.closest("#semanticBody [data-line], #tacBody [data-line]");
  if (lined && lined.dataset.line) editor.reveal(Number(lined.dataset.line));
}

function bindEvents() {
  document.addEventListener("keydown", onKey);
  document.addEventListener("click", onClick);
  $("#runBtn").addEventListener("click", () => runCompile(true));
  $("#tabs").addEventListener("click", (e) => { const t = e.target.closest("[role=tab]"); if (t) switchTab(t.dataset.tab); });
  $$(".stage").forEach((s) => s.addEventListener("click", () => switchTab(s.dataset.tab)));
  $("#themeBtn").addEventListener("click", () => setTheme(document.documentElement.dataset.theme === "dark" ? "light" : "dark"));
  $("#helpBtn").addEventListener("click", () => $("#helpDialog").showModal());
  $("#retryBtn").addEventListener("click", () => location.reload());

  $("#autoRun").addEventListener("change", (e) => {
    localStorage.setItem(STORE.live, e.target.checked ? "1" : "0");
    if (e.target.checked) runCompile();
  });
  $("#sampleSelect").addEventListener("change", (e) => {
    const sample = state.samples[Number(e.target.value)];
    e.target.value = "";
    if (sample) {
      loadSource(sample.source, sample.name.replace("example: ", "") + (sample.name.endsWith(".sl") ? "" : ".sl"));
      toast(`Loaded ${sample.name}`);
    }
  });
  $("#openBtn").addEventListener("click", () => $("#fileInput").click());
  $("#fileInput").addEventListener("change", (e) => { openFile(e.target.files[0]); e.target.value = ""; });
  $("#saveBtn").addEventListener("click", () => download(state.fileName, editor.value));

  const ed = $("#editor");
  ed.addEventListener("dragover", (e) => { e.preventDefault(); ed.classList.add("dragover"); });
  ed.addEventListener("dragleave", (e) => { if (!ed.contains(e.relatedTarget)) ed.classList.remove("dragover"); });
  ed.addEventListener("drop", (e) => { e.preventDefault(); ed.classList.remove("dragover"); openFile(e.dataTransfer.files[0]); });

  $("#tokenSearch").addEventListener("input", (e) => { state.tokenSearch = e.target.value; renderTokens(); });
  $("#tokenChips").addEventListener("click", (e) => {
    const chip = e.target.closest("[data-kind]");
    if (!chip) return;
    state.tokenKind = state.tokenKind === chip.dataset.kind ? null : chip.dataset.kind;
    renderTokens();
  });

  $("#player").addEventListener("click", (e) => {
    const b = e.target.closest("[data-step]");
    if (b) stepTo(b.dataset.step);
    if (e.target.closest("[data-jump=error]")) nextError();
  });
  $("#playBtn").addEventListener("click", togglePlay);
  $("#stepSlider").addEventListener("input", (e) => { stopPlayer(); showStep(Number(e.target.value)); });
  $("#speedSelect").addEventListener("change", () => { if (state.player.timer) { stopPlayer(); togglePlay(); } });
  $("#briefTrace").addEventListener("change", () => {
    const old = state.player.steps[state.player.index];
    buildPlayer();
    if (old) {
      const near = state.player.steps.findIndex((s) => s.pos >= old.pos && s.line >= (old.line || 0));
      state.player.index = Math.max(0, near);
    }
    renderTab("parser");
  });

  $("[data-treeview=right]").parentElement.addEventListener("click", (e) => {
    const b = e.target.closest("[data-treeview]");
    if (!b) return;
    state.treeView = b.dataset.treeview;
    $$("[data-treeview]").forEach((x) => x.classList.toggle("on", x === b));
    renderTree();
  });
  $("#zoomIn").addEventListener("click", () => zoomTree(1.25));
  $("#zoomOut").addEventListener("click", () => zoomTree(0.8));
  $("#zoomFit").addEventListener("click", fitTree);
  $("#treeDownload").addEventListener("click", downloadTree);

  $("[data-semview=steps]").parentElement.addEventListener("click", (e) => {
    const b = e.target.closest("[data-semview]");
    if (!b) return;
    state.semView = b.dataset.semview;
    $$("[data-semview]").forEach((x) => x.classList.toggle("on", x === b));
    renderSemantic();
  });
  $("#semChips").addEventListener("click", (e) => {
    const chip = e.target.closest("[data-semkind]");
    if (!chip) return;
    const k = chip.dataset.semkind;
    state.semHidden.has(k) ? state.semHidden.delete(k) : state.semHidden.add(k);
    renderSemantic();
  });

  $("[data-tacview=list]").parentElement.addEventListener("click", (e) => {
    const b = e.target.closest("[data-tacview]");
    if (!b) return;
    state.tacView = b.dataset.tacview;
    $$("[data-tacview]").forEach((x) => x.classList.toggle("on", x === b));
    renderTac();
  });
  $("#tacBody").addEventListener("mouseover", (e) => {
    const row = e.target.closest("[data-line]");
    if (row && row.dataset.line && Number(row.dataset.line) !== state.focus) {
      state.focus = Number(row.dataset.line);
      editor.renderLines();
    }
  });
  $("#tacCopy").addEventListener("click", () => state.result?.tac_text ? copyText(state.result.tac_text, "Three address code") : toast("No TAC yet"));
  $("#tacDownload").addEventListener("click", () => state.result?.tac_text ? download(state.fileName.replace(/\.\w+$/, "") + ".tac", state.result.tac_text) : toast("No TAC yet"));
  $("#consoleCopy").addEventListener("click", () => state.result ? copyText(state.result.console, "Console output") : toast("Nothing to copy yet"));

  window.addEventListener("resize", () => { if (state.tab === "tree") startTreeView(); });
}

// starts everything: theme, editor, backend, examples, then the first compile
async function boot() {
  editor.init();
  setTheme(localStorage.getItem(STORE.theme) || "light");
  setSplit(parseFloat(localStorage.getItem(STORE.split)) || 46);
  $("#autoRun").checked = localStorage.getItem(STORE.live) !== "0";
  bindSplitter();
  bindEvents();
  renderOverview();
  try {
    await backend.start();
  } catch (err) {
    console.error(err);
    $("#boot").classList.add("failed");
    setBoot(location.protocol.startsWith("http")
      ? "Could not start the compiler (no local server, and Python could not be loaded in the browser)."
      : "This page was opened straight from a file, so it cannot run Python.");
    $("#bootHelp").hidden = false;
    return;
  }
  $("#modeLabel").textContent = backend.label;
  $("#modeLabel").title = backend.mode === "server" ? "Compiling with python main.py on this computer" : "Compiling with Python running inside this browser tab";
  try {
    state.samples = await backend.samples();
  } catch {
    state.samples = [];
  }
  fillSamples();
  const saved = localStorage.getItem(STORE.source);
  const first = state.samples.find((s) => s.name === "sample.sl") || state.samples[0];
  editor.value = saved && saved.trim() ? saved : first ? first.source : "";
  if (!saved && first) {
    state.fileName = first.name.split("/").pop();
    localStorage.setItem(STORE.name, state.fileName);
  }
  $("#fileName").textContent = state.fileName;
  clearTimeout(editor.liveTimer);
  await runCompile(true);
  $("#boot").classList.add("hidden");
  editor.ta.focus({ preventScroll: true });
  editor.ta.setSelectionRange(0, 0);
  editor.ta.scrollTop = 0;
  editor.ta.scrollLeft = 0;
  editor.cursorMoved();
}

boot();
