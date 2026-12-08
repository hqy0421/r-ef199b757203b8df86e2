import {action, element, fillChoices, id, labelWith, ratio, tabular, time} from "./dom.js";

const MAX_CRITERIA = 8;

export class Library {
  constructor(onCreate, open, notice) {
    this.onCreate = onCreate;
    this.open = open;
    this.notice = notice;
    this.listing = id("packets");
    this.form = id("make-lesson");
    this.search = id("packet-search");
    this.criterionList = id("criterion-editor");
    this.addControl = id("add-criterion");
    this.items = [];
    this.selected = "";
    this.search.addEventListener("submit", e => e.preventDefault());
    this.search.addEventListener("input", () => this.draw());
    this.form.addEventListener("submit", e => this.create(e));
    this.addControl.addEventListener("click", () => this.addCriterion());
    this.reset();
  }

  reset() {
    this.form.reset();
    this.criterionList.replaceChildren();
    this.addCriterion();
  }

  addCriterion() {
    if (this.criterionList.children.length >= MAX_CRITERIA) return;
    const row = element("li");
    const caption = element("input");
    caption.type = "text";
    caption.required = true;
    caption.maxLength = 48;
    caption.dataset.field = "label";
    const weight = element("select");
    weight.dataset.field = "weight";
    fillChoices(weight, [1, 2, 3, 4].map(n => [String(n), String(n)]), "1");
    const guidance = element("textarea");
    guidance.rows = 1;
    guidance.maxLength = 240;
    guidance.dataset.field = "guide";
    const toolbar = element("div", undefined, "bar");
    const remove = action("Remove criterion", () => {
      if (this.criterionList.children.length > 1) row.remove();
      this.checkCount();
    });
    remove.dataset.remove = "true";
    toolbar.append(labelWith("Criterion", caption), labelWith("Importance", weight), remove);
    row.append(toolbar, labelWith("What to look for", guidance));
    this.criterionList.append(row);
    this.checkCount();
  }

  checkCount() {
    const size = this.criterionList.children.length;
    this.addControl.disabled = size >= MAX_CRITERIA;
    for (const button of this.criterionList.querySelectorAll("[data-remove]")) {
      button.disabled = size === 1;
    }
  }

  criteria() {
    return Array.from(this.criterionList.children, row => {
      const field = name => row.querySelector(`[data-field="${name}"]`);
      return {label: field("label").value, weight: Number(field("weight").value), guide: field("guide").value};
    });
  }

  async create(event) {
    event.preventDefault();
    const {title, purpose} = this.form.elements;
    const submit = event.submitter;
    submit.disabled = true;
    try {
      const lesson = await this.onCreate({title: title.value, purpose: purpose.value, criteria: this.criteria()});
      if (lesson) {
        this.reset();
        id("new-lesson").open = false;
      }
    } catch (error) {
      this.notice(error.message, true);
    } finally {
      submit.disabled = false;
    }
  }

  updateList(items, selected) {
    this.items = items;
    this.selected = selected ?? "";
    this.draw();
  }

  draw() {
    const {search, state} = this.search.elements;
    const input = search.value.trim().toLowerCase();
    const match = this.items.filter(lesson =>
      (!state.value || lesson.state === state.value) &&
      (!input || [lesson.title, lesson.purpose].some(value => value.toLowerCase().includes(input))),
    );
    const rows = match.map(lesson => {
      const label = action(lesson.title, () => this.open(lesson.id));
      label.setAttribute("aria-pressed", String(lesson.id === this.selected));
      return [
        label, lesson.state === "open" ? "Open" : "Closed",
        ratio(lesson.summary.finished, lesson.summary.cards), time(lesson.modified),
      ];
    });
    this.listing.replaceChildren(tabular(
      ["Lesson", "State", "Marked cards", "Updated"], rows,
      "Saved lesson packets", "No packets match the current filter.",
    ));
  }
}

