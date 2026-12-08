export class RemoteError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

export async function readJSON(url, init = {}) {
  const response = await fetch(url, init);
  const data = await response.json().catch(() => null);
  if (!response.ok || data === null) {
    throw new RemoteError(data?.error ?? `The service returned HTTP ${response.status}.`, response.status);
  }
  return data;
}

export function jsonBody(data) {
  return {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify(data),
  };
}

export function lessonPath(id, suffix = "") {
  return `/api/lessons/${encodeURIComponent(id)}${suffix}`;
}

export function evidenceOf(lesson, card, signal) {
  return readJSON(lessonPath(lesson, "/cards/" + encodeURIComponent(card)), {signal});
}

export function updateLesson(lesson, data) {
  return readJSON(lessonPath(lesson.id, "/edit"), jsonBody({
    ...data, revision: lesson.revision,
  }));
}

export function downloadable(lesson, name) {
  const settings = new URLSearchParams({revision: lesson.revision});
  return lessonPath(lesson.id, "/" + name) + "?" + settings;
}

