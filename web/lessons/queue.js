import {lessonPath, readJSON} from "./api.js";
import {action, element, fillChoices, id, marker, metric, tabular} from "./dom.js";

function selectorText(row) {
  return `${row.card_label} · ${row.criterion_label}`;
}

export class QueueView {
  constructor(go, notice) {
    this.go = go;
    this.notice = notice;
    this.form = id("queue-options");
    this.out = id("queue-list");
    this.box = id("queue-details");
    this.pager = id("queue-navigation");
    this.request = null;
    this.requestNumber = 0;
    this.current = "";
    this.page = 0;
    this.pageSize = 20;
    this.form.addEventListener("input", () => {
      this.page = 0;
      this.refresh();
    });
    this.form.addEventListener("submit", event => {
      event.preventDefault();
      this.refresh();
    });
    id("queue-next-item").addEventListener("click", () => this.first());
  }

  load(packet) {
    if (this.packet?.id !== packet.id) {
      this.current = "";
      this.page = 0;
    }
    this.packet = packet;
    this.data = null;
    this.request?.abort();
    this.requestNumber++;
    const select = this.form.elements.criterion;
    fillChoices(select, [["", "Every criterion"], ...packet.criteria.map(row => [row.id, row.label])], select.value);
    this.out.replaceChildren();
    this.box.replaceChildren();
    this.box.hidden = true;
    this.pager.replaceChildren();
    id("queue-summary").replaceChildren();
    id("queue-policy").textContent = "";
    id("queue-next-item").disabled = true;
  }

  async refresh() {
    if (!this.packet) return;
    this.request?.abort();
    const request = new AbortController();
    this.request = request;
    const packet = this.packet;
    const number = ++this.requestNumber;
    const settings = new URLSearchParams(new FormData(this.form));
    settings.set("revision", packet.revision);
    try {
      const base = lessonPath(packet.id, "/queue");
      const data = await readJSON(base + "?" + settings, {signal: request.signal});
      if (number === this.requestNumber && this.packet === packet) {
        this.data = data;
        this.draw();
      }
    } catch (error) {
      if (number === this.requestNumber && error.name !== "AbortError") this.notice(error.message, true);
    }
  }

  first() {
    const row = this.data?.items[0];
    if (row) this.open(row);
  }

  open(row) {
    this.current = row.key;
    this.go(row.card, row.criterion);
  }

  preview(row) {
    this.current = row.key;
    const info = [element("h4", selectorText(row)),
      element("p", row.guide || "Review this marked expression against the selected criterion.")];
    if (row.part) info.push(element("p", "Existing evidence: " + row.part));
    if (row.note) info.push(element("p", row.note, "quiet"));
    info.push(action("Open card at this criterion", () => this.open(row)));
    this.box.replaceChildren(...info);
    this.box.hidden = false;
  }

  draw() {
    const {items, summary, closed} = this.data;
    const policy = id("queue-policy");
    if (closed && summary.review) {
      policy.textContent = "The packet is closed. Follow-up results are available for reading. Reopen it to change marks.";
    } else if (closed) {
      policy.textContent = "The packet is closed. There are no pending follow-ups.";
    } else {
      policy.textContent = "Opening a result retains the corresponding board revision and criterion.";
    }
    id("queue-summary").replaceChildren(
      metric("Still unmarked", summary.unmarked),
      metric("Marked for review", summary.review),
      metric("In this view", items.length),
    );
    const pages = Math.max(1, Math.ceil(items.length / this.pageSize));
    this.page = Math.min(this.page, pages - 1);
    const low = this.page * this.pageSize;
    const visible = items.slice(low, low + this.pageSize);
    const rows = visible.map(row => [
      action(row.card_label, () => this.preview(row)),
      row.board_revision, row.criterion_label, row.weight, marker(row.state),
    ]);
    this.out.replaceChildren(tabular(
      ["Board card", "Revision", "Criterion", "Importance", "Result"], rows, "Open results",
      closed ? "The packet is closed and has no results matching this selection." : "No open results match these filters.",
    ));
    this.box.hidden = true;
    if (visible.some(row => row.key === this.current)) {
      this.preview(visible.find(row => row.key === this.current));
    }
    this.pager.replaceChildren();
    if (pages > 1) this.navigation(pages);
    id("queue-next-item").disabled = !items.length;
  }

  navigation(pages) {
    for (const [label, step] of [["Previous", -1], ["Next", 1]]) {
      const button = action(label, () => {
        this.page += step;
        this.draw();
      });
      button.disabled = !((this.page + step) >= 0 && (this.page + step) < pages);
      this.pager.append(button);
    }
    this.pager.append(element("span", `Page ${this.page + 1} of ${pages}`));
  }
}

