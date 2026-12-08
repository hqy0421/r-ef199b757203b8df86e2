import {action, element, fillChoices, id, labelWith, marker} from "./dom.js";

const SVG = "http://www.w3.org/2000/svg";

function paintOne(entry) {
  const item = document.createElementNS(SVG, "polyline");
  const vertices = entry.points.map(point => point.join(","));
  if (vertices.every(pos => pos === vertices[0])) {
    const [x, y] = entry.points[0];
    vertices.push(`${x + .12},${y}`);
  }
  item.setAttribute("points", vertices.join(" "));
  item.setAttribute("class", "mark-ink");
  item.dataset.stroke = entry.id;
  return item;
}

function orderedNodes(tree) {
  return [tree, ...Object.values(tree.children).flatMap(orderedNodes)];
}

export class EvidenceView {
  constructor(change, remove, notice) {
    Object.assign(this, {change, remove, notice});
    this.raw = id("raw-ink");
    this.tree = id("frozen-tree");
    this.form = id("score");
    this.list = id("active-criterion");
    this.parts = element("select");
    this.raw.addEventListener("click", e => this.clickStroke(e));
    this.tree.addEventListener("click", e => this.clickMath(e));
    this.list.addEventListener("change", () => this.showMark());
    this.parts.addEventListener("change", () => this.choose(this.parts.value));
    id("part-choice").append(labelWith("Find evidence by expression role", this.parts));
    id("adopt-evidence").addEventListener("click", () => this.notePart(this.selected));
    id("clear-evidence").addEventListener("click", () => this.notePart(null));
    id("remove-card").addEventListener("click", () => this.removeCard());
    this.form.addEventListener("submit", e => this.save(e));
    this.form.elements.state.addEventListener("change", () => this.resultChanged());
  }

  hide() {
    id("evidence").hidden = true;
    this.board = null;
    this.card = null;
  }

  load(board, card, packet, criterion) {
    this.board = board;
    this.card = card;
    this.packet = packet;
    this.nodes = orderedNodes(board.tree);
    this.byStroke = new Map();
    for (const node of this.nodes) {
      for (const stroke of node.ink) this.byStroke.set(stroke, node.id);
    }
    id("evidence").hidden = false;
    id("evidence-title").textContent = card.label;
    id("evidence-version").textContent = `${board.title} · attached board r${board.revision}`;
    this.raw.replaceChildren(...board.strokes.map(paintOne));
    const looseStrokes = new Set(board.loose || board.unused || []);
    for (const path of this.raw.querySelectorAll("[data-stroke]")) {
      path.classList.toggle("loose", looseStrokes.has(path.dataset.stroke));
    }
    this.tree.innerHTML = board.svg;
    const known = [["", "No part selected"], ...this.nodes.map(node => [
      node.id, board.part_paths[node.id].path + (node.value ? " · " + node.value : ""),
    ])];
    fillChoices(this.parts, known);
    fillChoices(this.list, packet.criteria.map(row => [row.id, row.label]), criterion);
    this.showMark();
  }

  updatePacket(packet) {
    const found = packet.cards.find(item => item.id === this.card?.id);
    if (found && this.card) {
      this.card = found;
      this.packet = packet;
      this.showMark();
    } else if (this.card) {
      this.hide();
    }
  }

  clickMath(event) {
    const target = event.target.closest("[data-node]");
    if (target) this.choose(target.dataset.node);
  }

  clickStroke(event) {
    const chosen = this.byStroke?.get(event.target.dataset.stroke);
    this.choose(chosen ?? "");
  }

  choose(node) {
    if (!this.board) return;
    this.selected = this.board.part_paths[node] ? node : "";
    this.parts.value = this.selected;
    const strokes = new Set(this.board.evidence[this.selected] ?? []);
    for (const path of this.raw.querySelectorAll("[data-stroke]")) {
      path.classList.toggle("active", strokes.has(path.dataset.stroke));
    }
    for (const item of this.tree.querySelectorAll("[data-node]")) {
      item.classList.toggle("active", this.selected === item.dataset.node);
    }
    const result = this.board.part_paths[this.selected];
    id("selected-evidence").textContent = result
      ? `${result.path} · ${strokes.size} matching pen strokes` : "Choose a visible expression part or stroke.";
    id("adopt-evidence").disabled = !result || this.form.elements.state.value === "unmarked";
  }

  notePart(node) {
    this.markNode = node || null;
    id("score-evidence").textContent = this.markNode
      ? "Result evidence: " + this.board.part_paths[this.markNode].path
      : "No evidence linked to this result.";
  }

  showMark() {
    if (!this.card) return;
    const row = this.packet.criteria.find(item => item.id === this.list.value);
    const result = this.card.marks[row.id];
    const closed = this.packet.state !== "open";
    id("remove-card").hidden = closed || Object.keys(this.card.marks).length > 0;
    this.form.hidden = closed;
    id("closed-mark").hidden = !closed;
    const status = result?.state ?? "unmarked";
    this.form.elements.state.value = status;
    this.form.elements.note.value = result?.note ?? "";
    id("criterion-guide").textContent = row.guide || "Check the board against the selected criterion.";
    this.notePart(result?.node);
    this.choose(result?.node ?? "");
    this.resultChanged();
    if (closed) {
      const details = [marker(status)];
      if (result?.node) details.push(element("p", this.board.part_paths[result.node].path, "quiet"));
      if (result?.note) details.push(element("p", result.note));
      id("closed-mark").replaceChildren(...details);
    }
  }

  resultChanged() {
    const {state, note} = this.form.elements;
    const blank = state.value === "unmarked";
    if (blank) {
      note.value = "";
      this.notePart(null);
    }
    note.disabled = blank;
    note.required = state.value === "review";
    id("adopt-evidence").disabled = blank || !this.selected;
    id("clear-evidence").disabled = blank;
  }

  async save(event) {
    event.preventDefault();
    const {state, note} = this.form.elements;
    const submit = event.submitter;
    submit.disabled = true;
    try {
      await this.change(this.card.id, this.list.value, {
        state: state.value, node: this.markNode, note: note.value,
      });
    } catch (error) {
      this.notice(error.message, true);
    } finally {
      submit.disabled = false;
    }
  }

  async removeCard() {
    if (this.card && window.confirm("Remove this empty lesson card? The saved board stays in InkEquate.")) {
      try {
        await this.remove(this.card.id);
      } catch (error) {
        this.notice(error.message, true);
      }
    }
  }
}

