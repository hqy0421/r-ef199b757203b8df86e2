export async function verifyBrowser(page, origin, until) {
  const evalJS = page.evaluate;
  await page.send("Page.navigate", {url: origin});
  await until(() => evalJS(() => document.getElementById("sample")?.options.length > 3), "native board editor");
  for (const sample of ["xy", "yx"]) {
    await evalJS(name => {
      const field = document.getElementById("sample");
      field.value = name;
      field.dispatchEvent(new Event("change", {bubbles: true}));
      document.getElementById("suggest").click();
    }, sample);
    await until(() => evalJS(name => {
      const expected = name === "xy" ? "x + y" : "y + x";
      return document.querySelector('#typeset svg') && document.querySelector("#archive option:checked").textContent.includes(expected);
    }, sample), "saved " + sample);
  }
  await page.send("Page.navigate", {url: origin + "/lessons/"});
  await until(() => evalJS(() => document.querySelector("#criterion-editor [data-field=label]")), "lesson component loaded");
  await evalJS(() => {
    document.getElementById("new-lesson").open = true;
    document.querySelector("#make-lesson input[name=title]").value = "Equivalence check";
    document.querySelector("#criterion-editor input").value = "Order changes";
    document.querySelector("#make-lesson button[type=submit]").click();
  });
  await until(() => evalJS(() => document.querySelector("#lesson-name").textContent === "Equivalence check"), "lesson saved");
  for (const [i, name] of ["x + y", "y + x"].entries()) {
    await evalJS(expected => {
      const field = document.querySelector("#attach select[name=board]");
      field.value = [...field.options].find(option => option.textContent.startsWith(expected)).value;
      field.dispatchEvent(new Event("change", {bubbles: true}));
      document.querySelector("#attach button[type=submit]").click();
    }, name);
    await until(() => evalJS(n => document.querySelectorAll("#cards tbody tr").length === n, i + 1), "board attached");
  }
  await evalJS(() => document.querySelector('[data-view="variants"]').click());
  await evalJS(() => document.getElementById("variant-run").click());
  await until(() => evalJS(() => document.getElementById("variant-results").textContent.includes("Equivalent polynomial")), "native comparison");
  await evalJS(() => document.querySelector("#variant-results tbody button").click());
  await until(() => evalJS(() => document.querySelectorAll("#variant-pair svg").length === 2), "both frozen expressions");
  await evalJS(() => document.querySelector('[data-view="queue"]').click());
  await until(() => evalJS(() => !document.getElementById("queue-next-item").disabled), "queue active");
  await evalJS(() => document.getElementById("queue-next-item").click());
  await until(() => evalJS(() => !document.getElementById("evidence").hidden), "opens first review result");
  await evalJS(() => {
    const status = document.querySelector("#score select[name=state]");
    status.value = "review";
    status.dispatchEvent(new Event("change", {bubbles: true}));
    document.querySelector("#raw-ink polyline").dispatchEvent(new MouseEvent("click", {bubbles: true}));
    document.getElementById("adopt-evidence").click();
    document.querySelector("#score [name=note]").value = "Explain which operand changed position.";
    document.querySelector("#score button[type=submit]").click();
  });
  await until(() => evalJS(() => document.getElementById("status-line").textContent === "Result saved."), "mark saved");
  await evalJS(() => document.querySelector('[data-view="exports"]').click());
  const payload = await evalJS(async () => {
    const csv = await fetch(document.getElementById("download-csv").href);
    const html = await fetch(document.getElementById("download-print").href);
    return {csv: await csv.text(), html: await html.text()};
  });
  if (!payload.csv.includes("Explain which operand") || !payload.html.includes("Original pen strokes")) {
    throw new Error("Downloaded data did not include the actual result and original evidence.");
  }
  await page.send("Page.reload");
  await until(() => evalJS(() => document.querySelector("#lesson-name")?.textContent === "Equivalence check"), "reopen stored packet");
  await evalJS(() => document.querySelector('[data-view="matrix"]').click());
  await until(() => evalJS(() => document.querySelector("#matrix-table").textContent.includes("Explain which operand")), "persisted marking shown in matrix");
}

