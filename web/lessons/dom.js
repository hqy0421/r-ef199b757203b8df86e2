export const id = name => document.getElementById(name);

export function element(tag, content, style) {
  const item = document.createElement(tag);
  if (content !== undefined) item.textContent = content;
  if (style) item.className = style;
  return item;
}

export function action(label, execute) {
  const button = element("button", label);
  button.type = "button";
  button.addEventListener("click", execute);
  return button;
}

export function labelWith(caption, input) {
  const label = element("label", caption);
  label.append(input);
  return label;
}

export function fillChoices(select, options, current) {
  select.replaceChildren(...options.map(([value, label]) => new Option(label, value)));
  if (options.some(([value]) => value === current)) select.value = current;
}

export function tabular(headings, rows, caption, empty) {
  if (!rows.length) return element("p", empty, "quiet");
  const container = element("div", undefined, "scroller");
  container.tabIndex = 0;
  const table = element("table");
  table.setAttribute("aria-label", caption);
  const header = table.createTHead().insertRow();
  for (const name of headings) {
    const cell = element("th", name);
    cell.scope = "col";
    header.append(cell);
  }
  const body = table.createTBody();
  for (const row of rows) {
    const target = body.insertRow();
    row.forEach((value, i) => {
      const cell = element(i === 0 ? "th" : "td");
      if (i === 0) cell.scope = "row";
      if (value instanceof Node) cell.append(value);
      else cell.textContent = String(value ?? "");
      target.append(cell);
    });
  }
  container.append(table);
  return container;
}

export function metric(label, value) {
  const card = element("div", undefined, "metric");
  card.append(element("span", label), element("strong", value));
  return card;
}

export function time(value) {
  return new Date(value).toLocaleString(undefined, {dateStyle: "short", timeStyle: "short"});
}

export function ratio(value, whole) {
  return whole ? `${value} / ${whole}` : "Unavailable";
}

export const outcomes = {
  unmarked: "Unmarked", met: "Meets criterion",
  review: "Needs review", not_applicable: "Not applicable",
};

export function marker(key) {
  const tag = element("span", outcomes[key]);
  tag.dataset.finding = key;
  return tag;
}

