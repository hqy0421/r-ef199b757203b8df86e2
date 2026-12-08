import {action, element, id, marker, ratio, tabular} from "./dom.js";

function visible(cards, filter) {
  if (filter === "complete") return cards.filter(card => card.summary.complete);
  if (filter === "review" || filter === "unmarked") return cards.filter(card => card.summary.counts[filter] > 0);
  return cards.slice();
}

function source(card) {
  return `${card.title} · r${card.board_revision}`;
}

export class MarkingMatrix {
  constructor(onCard) {
    this.onCard = onCard;
    this.form = id("matrix-filters");
    this.table = id("matrix-table");
    this.form.addEventListener("submit", event => event.preventDefault());
    this.form.addEventListener("input", () => this.draw());
  }

  setPacket(packet) {
    this.packet = packet;
    this.draw();
  }

  draw() {
    if (!this.packet) return;
    const {state, order} = this.form.elements;
    const cards = visible(this.packet.cards, state.value);
    if (order.value === "review") cards.sort((a, b) => b.summary.counts.review - a.summary.counts.review);
    const headers = ["Card", "Source", ...this.packet.criteria.map(item => item.label), "Weight met"];
    const entries = cards.map(card => [
      action(card.label, () => this.onCard(card.id)), source(card),
      ...this.packet.criteria.map(criteria => this.linkMark(card, criteria)),
      ratio(card.summary.met_weight, card.summary.applicable_weight),
    ]);
    this.table.replaceChildren(tabular(headers, entries, "Marking matrix", "There are no cards with this state."));
  }

  linkMark(card, criteria) {
    const result = card.marks[criteria.id] ?? {state: "unmarked"};
    const button = action("", () => this.onCard(card.id, criteria.id));
    button.append(marker(result.state));
    if (result.note) {
      const box = element("div");
      box.append(button, element("p", result.note, "quiet"));
      return box;
    }
    return button;
  }
}

