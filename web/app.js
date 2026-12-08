"use strict";

const byId = id => document.getElementById(id);
const paper = byId("paper");
const typeset = byId("typeset");
const svgNS = "http://www.w3.org/2000/svg";
const titles = {atom: "Symbol", binary: "Operation", frac: "Fraction", root: "Square root", scripts: "Scripts"};
const state = {board: null, parts: [], selected: null, drafts: [], drawing: null, line: null, busy: false};
let examples = [];

async function api(path, data) {
  const options = data === undefined ? {} : {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(data)
  };
  const response = await fetch(path, options);
  const result = await response.json();
  if (!response.ok) throw new Error(result.error);
  return result;
}

function status(message, error = false) {
  const target = byId("status");
  target.textContent = message;
  target.classList.toggle("error", error);
}

async function act(work) {
  if (state.busy) return;
  state.busy = true;
  const controls = [...document.querySelectorAll("button, select, input")].filter(item => !item.disabled);
  controls.forEach(item => { item.disabled = true; });
  status("");
  try {
    await work();
  } catch (error) {
    status(error.message, true);
  } finally {
    controls.forEach(item => { item.disabled = false; });
    state.busy = false;
  }
}

function options(select, list, placeholder) {
  select.replaceChildren(new Option(placeholder, ""));
  for (const [value, label] of list) select.add(new Option(label, value));
}

function paint(strokes, loose = []) {
  paper.replaceChildren();
  const looseSet = new Set(loose);
  for (const entry of strokes) {
    const line = drawStroke(entry.points, entry.id);
    if (looseSet.has(entry.id)) {
      line.classList.add("loose");
      paper.append(looseTag(entry));
    }
  }
}

function looseTag(entry) {
  const xs = entry.points.map(point => point[0]);
  const ys = entry.points.map(point => point[1]);
  const x = Math.min(630, Math.max(...xs) + 10);
  const y = Math.max(12, Math.min(...ys) - 7);
  const group = document.createElementNS(svgNS, "g");
  group.setAttribute("class", "loose-tag");
  const title = document.createElementNS(svgNS, "title");
  title.textContent = `Unused stroke ${entry.id}: kept on the original board and marked; it belongs neither to the re-formed structure nor to neighbouring parts.`;
  const badge = document.createElementNS(svgNS, "circle");
  badge.setAttribute("cx", x);
  badge.setAttribute("cy", y);
  badge.setAttribute("r", 7);
  badge.setAttribute("class", "loose-badge");
  const mark = document.createElementNS(svgNS, "text");
  mark.setAttribute("x", x);
  mark.setAttribute("y", y + 3.8);
  mark.setAttribute("text-anchor", "middle");
  mark.setAttribute("class", "loose-badge-text");
  mark.textContent = "!";
  group.append(title, badge, mark);
  return group;
}

function drawStroke(points, identity) {
  const line = document.createElementNS(svgNS, "polyline");
  line.setAttribute("class", "ink-line");
  if (identity) line.dataset.stroke = identity;
  updateLine(line, points);
  paper.append(line);
  return line;
}

function updateLine(line, points) {
  const vertices = points.map(point => point.join(","));
  if (vertices.every(vertex => vertex === vertices[0])) vertices.push([points[0][0] + 0.1, points[0][1]].join(","));
  line.setAttribute("points", vertices.join(" "));
}

function pointAt(event) {
  const transform = paper.getScreenCTM().inverse();
  const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(transform);
  return [Math.round(Math.min(640, Math.max(0, point.x)) * 10) / 10,
          Math.round(Math.min(300, Math.max(0, point.y)) * 10) / 10];
}

paper.addEventListener("pointerdown", event => {
  if (state.busy || event.button !== 0) return;
  if (state.board) {
    const stroke = event.target.dataset.stroke;
    const owner = state.parts.find(({part}) => part.ink.includes(stroke));
    if (owner) {
      selectNode(owner.part.id);
    } else if (stroke && (state.board.loose || []).includes(stroke)) {
      status(`Stroke ${stroke} was not used in the re-formed part and stays marked on the board; it is not owned by the expression or neighbouring parts.`);
    }
    return;
  }
  if (state.drawing !== null) return;
  if (state.drafts.length >= 180) {
    status("The board has reached 180 strokes.", true);
    return;
  }
  paper.setPointerCapture(event.pointerId);
  state.drawing = event.pointerId;
  const points = [pointAt(event)];
  state.drafts.push(points);
  state.line = drawStroke(points);
});

paper.addEventListener("pointermove", event => {
  if (event.pointerId !== state.drawing) return;
  const points = state.drafts.at(-1);
  if (points.length >= 499) return;
  points.push(pointAt(event));
  updateLine(state.line, points);
});

paper.addEventListener("pointerup", event => {
  if (event.pointerId !== state.drawing) return;
  const points = state.drafts.at(-1);
  points.push(pointAt(event));
  updateLine(state.line, points);
  state.drawing = null;
  state.line = null;
});

paper.addEventListener("lostpointercapture", event => {
  if (event.pointerId === state.drawing) {
    state.drafts.pop();
    state.line.remove();
    state.drawing = null;
    state.line = null;
  }
});

function draft(example) {
  state.board = null;
  state.selected = null;
  state.parts = [];
  state.drawing = null;
  state.drafts = example ? structuredClone(example.strokes) : [];
  byId("title").value = example?.title ?? "Untitled board";
  byId("sample").value = example?.id ?? "";
  byId("archive").value = "";
  byId("draft-tools").hidden = false;
  byId("node-tools").hidden = true;
  byId("comparison").hidden = true;
  byId("compare-result").textContent = "";
  byId("revision").textContent = "";
  byId("ink-help").textContent = "Draw on the board or start with a sample. Use a dot for multiplication.";
  byId("loose-note").hidden = true;
  byId("loose-note").textContent = "";
  const empty = document.createElement("p");
  empty.className = "empty";
  empty.textContent = "Run the suggestion to see the expression here.";
  typeset.replaceChildren(empty);
  paper.classList.remove("reviewing");
  paint(state.drafts.map(points => ({points})));
  status("");
}

function enumerate(part, path = "Expression") {
  return [{part, path}, ...Object.entries(part.children).flatMap(([role, child]) => enumerate(child, path + " / " + role))];
}

function showBoard(board, selected = board.tree.id) {
  state.board = board;
  state.parts = enumerate(board.tree);
  byId("sample").value = "";
  byId("archive").value = board.id;
  byId("draft-tools").hidden = true;
  byId("node-tools").hidden = false;
  byId("comparison").hidden = false;
  byId("compare-result").textContent = "";
  byId("revision").textContent = board.title + " · r" + board.revision;
  byId("ink-help").textContent = "Suggestion by " + board.adapter + ". Select any saved stroke to find its owner.";
  const loose = board.loose || [];
  const looseNote = byId("loose-note");
  looseNote.hidden = loose.length === 0;
  looseNote.textContent = loose.length
    ? `${loose.length} unused stroke${loose.length === 1 ? "" : "s"} (${loose.join(", ")}) stay${loose.length === 1 ? "s" : ""} marked on the original board in dashed amber. They are not part of the re-formed structure and cannot belong to neighbouring parts.`
    : "";
  paper.classList.add("reviewing");
  paint(board.strokes, loose);
  typeset.innerHTML = board.svg;
  const select = byId("parts");
  select.replaceChildren(...state.parts.map(({part, path}) => new Option(
    path + " · " + (part.value ?? titles[part.kind]) + (board.confirmed.includes(part.id) ? " ✓" : ""), part.id)));
  selectNode(selected);
}

function changeButton(label, operation, value) {
  const button = document.createElement("button");
  button.textContent = label;
  button.addEventListener("click", () => act(async () => {
    const {id, revision} = state.board;
    const next = await api("/api/boards/" + id + "/review", {revision, node: state.selected, operation, value});
    showBoard(next, state.selected);
    status("Saved revision " + next.revision + ".");
  }));
  return button;
}

function reformButton(identity) {
  const button = document.createElement("button");
  button.textContent = "Re-form from strokes";
  button.className = "reform-button";
  button.title = "Rebuild only this selected sub-expression from the strokes already on the board (for example a line into a fraction). Outside parts and confirmations stay; a confirmation inside the selection rejects the change.";
  button.addEventListener("click", () => act(async () => {
    const {id, revision} = state.board;
    const next = await api("/api/boards/" + id + "/review", {
      revision, node: identity, operation: "reform",
    });
    showBoard(next, identity);
    const part = state.parts.find(({part: candidate}) => candidate.id === identity)?.part;
    const loose = next.loose || [];
    status(`Re-formed the selected ${titles[part?.kind] ?? "part"} with the board's existing strokes (saved revision ${next.revision}).`
      + (loose.length ? ` ${loose.length} unused stroke${loose.length === 1 ? "" : "s"} remain marked on the board.` : ""));
  }));
  return button;
}

function selectNode(identity) {
  const board = state.board;
  const selection = state.parts.find(({part}) => part.id === identity);
  if (!selection) return;
  state.selected = identity;
  byId("parts").value = identity;
  for (const group of typeset.querySelectorAll("[data-node]")) {
    group.classList.toggle("active", group.dataset.node === identity);
    group.classList.toggle("confirmed", board.confirmed.includes(group.dataset.node));
  }
  for (const stroke of paper.querySelectorAll("[data-stroke]")) {
    stroke.classList.toggle("active", board.evidence[identity].includes(stroke.dataset.stroke));
  }
  const part = selection.part;
  const controls = byId("corrections");
  controls.replaceChildren();
  if (part.kind === "atom" || part.kind === "binary") {
    const labels = part.kind === "atom" ? "0123456789xy" : "+-*";
    const label = document.createElement("select");
    label.setAttribute("aria-label", "Corrected symbol");
    label.replaceChildren(...[...labels].map(value => new Option(value, value)));
    label.value = part.value;
    const apply = document.createElement("button");
    apply.textContent = "Correct";
    apply.addEventListener("click", () => act(async () => {
      const {id, revision} = state.board;
      const next = await api("/api/boards/" + id + "/review", {revision, node: identity, operation: "label", value: label.value});
      showBoard(next, identity);
      status("Saved revision " + next.revision + ".");
    }));
    controls.append(label, apply);
  }
  if (part.kind === "frac") controls.append(changeButton("Swap fraction", "swap"));
  if (part.kind === "scripts" && Object.keys(part.children).length === 2) {
    controls.append(changeButton("Move script", "move-script"));
  }
  controls.append(reformButton(identity));
  const confirmed = board.confirmed.includes(identity);
  controls.append(changeButton(confirmed ? "Release confirmation" : "Confirm part", confirmed ? "unconfirm" : "confirm"));
}

async function refreshArchive(identity) {
  const boards = await api("/api/boards");
  options(byId("archive"), boards.map(board => [board.id, board.title]), "Open a board");
  byId("archive").value = identity;
  options(byId("compare-to"), boards.filter(board => board.id !== identity).map(board => [board.id, board.title]), "Choose a saved board");
}

byId("sample").addEventListener("change", event => draft(examples.find(sample => sample.id === event.target.value)));
byId("new-draft").addEventListener("click", () => draft());
byId("undo").addEventListener("click", () => {
  if (state.drawing !== null || !state.drafts.length) return;
  state.drafts.pop();
  paper.lastElementChild.remove();
});
byId("suggest").addEventListener("click", () => act(async () => {
  const board = await api("/api/boards", {strokes: state.drafts, title: byId("title").value});
  showBoard(board);
  await refreshArchive(board.id);
  status("Suggestion saved. Select the part you want to review.");
}));
byId("archive").addEventListener("change", event => {
  const identity = event.target.value;
  if (!identity) return;
  act(async () => {
    const board = await api("/api/boards/" + identity);
    showBoard(board);
    await refreshArchive(identity);
    status("Opened " + board.title + ".");
  });
});
byId("parts").addEventListener("change", event => selectNode(event.target.value));
typeset.addEventListener("click", event => {
  const group = event.target.closest("[data-node]");
  if (group && !state.busy) selectNode(group.dataset.node);
});
byId("compare").addEventListener("click", () => act(async () => {
  const other = byId("compare-to").value;
  if (!other) throw new Error("Choose a saved board to compare.");
  const result = await api("/api/compare", {left: state.board.id, right: other});
  byId("compare-result").textContent = result.detail + " (r" + result.revisions.join(" and r") + ")";
}));

act(async () => {
  const configuration = await api("/api/samples");
  examples = configuration.samples;
  options(byId("sample"), examples.map(sample => [sample.id, sample.title]), "Load a sample");
  await refreshArchive("");
});
