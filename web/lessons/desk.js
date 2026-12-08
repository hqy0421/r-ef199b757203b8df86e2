import {downloadable, evidenceOf, jsonBody, lessonPath, readJSON, updateLesson} from "./api.js";
import {EvidenceView} from "./board.js";
import {action, fillChoices, id, metric, ratio, tabular} from "./dom.js";
import {Library} from "./library.js";
import {MarkingMatrix} from "./matrix.js";

import {QueueView} from "./queue.js";
import {VariantReview} from "./variants.js";

const paneButtons = Array.from(id("lesson-tabs").querySelectorAll("[data-view]"));
const panes = Array.from(document.querySelectorAll("[data-pane]"));
const attach = id("attach");
let packet;
let boards = [];
let packets = [];
let opening = 0;
let openingCard = 0;
let cardRequest = null;
let mutating = false;

function notice(message, failure = false) {
  const field = id("status-line");
  field.textContent = message;
  field.classList.toggle("error", failure);
}

function tab(view) {
  for (const pane of panes) pane.hidden = pane.id !== view;
  for (const button of paneButtons) {
    if (view === button.dataset.view) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
}

function preferences(key) {
  const url = new URL(location.href);
  url.searchParams.set("lesson", key);
  history.replaceState(null, "", url);
}

const evidence = new EvidenceView(
  (card, criterion, mark) => saveEdit({action: "mark", card, criterion, mark}, "Result saved."),
  card => saveEdit({action: "remove", card}, "Removed the empty card."),
  notice,
);
const queue = new QueueView((card, criterion) => openCard(card, criterion), notice);
const matrix = new MarkingMatrix((card, criterion) => openCard(card, criterion));
const variants = new VariantReview(card => openCard(card), notice);
const library = new Library(makePacket, openPacket, notice);

function lessonHeader(result) {
  id("lesson-name").textContent = result.title;
  id("lesson-goal").textContent = result.purpose;
  id("lesson-goal").hidden = !result.purpose;
  id("attach-box").hidden = result.state !== "open";
  id("close-lesson").textContent = result.state === "open" ? "Close marking packet" : "Reopen marking packet";
  const s = result.summary;
  id("close-lesson").disabled = result.state === "open" && (!s.cards || s.finished !== s.cards);
  id("overview").replaceChildren(
    metric("Marked board cards", ratio(s.finished, s.cards)),
    metric("Unmarked criteria", s.counts.unmarked),
    metric("Needs review", s.counts.review),
    metric("Weighted results met", ratio(s.met_weight, s.applicable_weight)),
  );
  id("exports-state").textContent = `Packet r${result.revision} · ${result.state === "open" ? "working review" : "closed review"}`;
  id("download-criteria").href = downloadable(result, "criteria.csv");
  id("download-print").href = downloadable(result, "handout.html");
  id("download-csv").href = downloadable(result, "review.csv");
}

function showCards() {
  const rows = packet.cards.map(card => {
    const open = action(card.label, () => openCard(card.id));
    open.setAttribute("aria-pressed", String(card.id === evidence.card?.id));
    return [open, card.title, card.board_revision, card.summary.counts.unmarked, card.summary.counts.review];
  });
  id("cards").replaceChildren(tabular(
    ["Card", "Saved board", "Board revision", "Unmarked", "Review"], rows, "Board cards",
    "Attach a saved board to start marking.",
  ));
}

function showPacket(result, newSelection = false) {
  packet = result;
  id("lesson").hidden = false;
  lessonHeader(result);
  matrix.setPacket(result);
  variants.load(result);
  queue.load(result);
  if (id("queue").hidden === false) queue.refresh();
  if (newSelection) {
    openingCard += 1;
    cardRequest?.abort();
    evidence.hide();
    tab("marking");
  } else {
    evidence.updatePacket(result);
  }
  showCards();
  const pos = packets.findIndex(item => item.id === result.id);
  packets = packets.slice();
  if (pos < 0) packets.unshift(result);
  else packets[pos] = result;
  library.updateList(packets, result.id);
  preferences(result.id);
}

async function openPacket(key) {
  const sequence = ++opening;
  try {
    const result = await readJSON(lessonPath(key));
    if (sequence === opening) {
      showPacket(result, result.id !== packet?.id);
      notice("Opened the marking packet.");
    }
  } catch (error) {
    if (sequence === opening) notice(error.message, true);
  }
}

async function makePacket(data) {
  const sequence = ++opening;
  const result = await readJSON("/api/lessons", jsonBody(data));
  if (sequence === opening) {
    showPacket(result, true);
    notice("Created " + result.title + ".");
  }
  return result;
}

async function saveEdit(change, message) {
  if (mutating) return null;
  mutating = true;
  const prior = packet;
  try {
    const result = await updateLesson(prior, change);
    if (packet?.id === prior.id && packet.revision <= result.revision) {
      showPacket(result);
      notice(message);
    }
    return result;
  } finally {
    mutating = false;
  }
}

async function openCard(key, criterion) {
  const lesson = packet;
  const sequence = ++openingCard;
  const wanted = lesson.cards.find(row => row.id === key);
  if (!wanted) return;
  cardRequest?.abort();
  const pending = new AbortController();
  cardRequest = pending;
  try {
    const board = await evidenceOf(lesson.id, key, pending.signal);
    if (sequence === openingCard && packet?.id === lesson.id) {
      const latest = packet.cards.find(row => row.id === key);
      if (!latest) return;
      evidence.load(board, latest, packet, criterion);
      showCards();
      tab("marking");
      id("evidence-title").scrollIntoView({block: "nearest"});
    }
  } catch (error) {
    if (sequence === openingCard) notice(error.message, true);
  }
}

async function loadList(report) {
  try {
    const result = await readJSON("/api/lessons");
    packets = result;
    library.updateList(packets, packet?.id);
    if (report) notice("Reloaded the packet list.");
  } catch (error) {
    notice(error.message, true);
  }
}

function setBoardDescription() {
  const current = boards.find(item => item.id === attach.elements.board.value);
  if (current) attach.elements.label.value = current.title.slice(0, 70);
}

async function loadBoards(report) {
  try {
    boards = await readJSON("/api/boards");
    const select = attach.elements.board;
    fillChoices(select, [["", "Choose a saved board"], ...boards.map(item => [
      item.id, `${item.title} · r${item.revision}`,
    ])], select.value);
    if (report) notice("Reloaded the saved boards.");
  } catch (error) {
    notice(error.message, true);
  }
}

async function attachBoard(event) {
  event.preventDefault();
  const board = boards.find(item => item.id === attach.elements.board.value);
  if (!packet || !board) return;
  event.submitter.disabled = true;
  try {
    await saveEdit({
      action: "attach", board: board.id, board_revision: board.revision, label: attach.elements.label.value,
    }, "Attached the selected board revision.");
  } catch (error) {
    notice(error.message, true);
  } finally {
    event.submitter.disabled = false;
  }
}

async function finish() {
  if (!packet) return;
  const action = packet.state === "open" ? "close" : "reopen";
  try {
    await saveEdit({action}, action === "close" ? "Closed the packet." : "Reopened the packet for marking.");
  } catch (error) {
    notice(error.message, true);
  }
}

for (const button of paneButtons) {
  button.addEventListener("click", () => {
    tab(button.dataset.view);
    if (button.dataset.view === "queue") queue.refresh();
  });
}
id("refresh-library").addEventListener("click", () => loadList(true));
id("refresh-boards").addEventListener("click", () => loadBoards(true));
id("refresh-lesson").addEventListener("click", () => packet && openPacket(packet.id));
id("close-lesson").addEventListener("click", finish);
attach.addEventListener("submit", attachBoard);
attach.elements.board.addEventListener("change", setBoardDescription);
tab("marking");
loadList(false);
loadBoards(false);
const key = new URL(location.href).searchParams.get("lesson");
if (key && /^[A-Za-z0-9_-]{1,64}$/.test(key)) openPacket(key);

