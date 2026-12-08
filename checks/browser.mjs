import assert from "node:assert/strict";
import {spawn} from "node:child_process";
import {once} from "node:events";
import {mkdtemp, rm} from "node:fs/promises";
import {tmpdir} from "node:os";
import {join} from "node:path";
import {setTimeout as delay} from "node:timers/promises";

const directory = await mkdtemp(join(tmpdir(), "inkequate-browser-"));

async function until(work, name) {
  for (let i = 0; i < 120; i++) {
    if (await work()) return;
    await delay(75);
  }
  throw new Error("Timed out: " + name);
}

async function remote(browser) {
  let startup = "";
  browser.stderr.on("data", chunk => {startup += chunk;});
  await until(() => startup.includes("DevTools listening on"), "browser opened");
  const port = /127[.]0[.]0[.]1:(\d+)\/devtools/.exec(startup)[1];
  const tabs = await (await fetch("http://127.0.0.1:" + port + "/json/list")).json();
  const socket = new WebSocket(tabs.find(item => item.type === "page").webSocketDebuggerUrl);
  await once(socket, "open");
  let next = 0;
  const handlers = new Map();
  socket.addEventListener("message", event => {
    const reply = JSON.parse(event.data);
    handlers.get(reply.id)?.(reply);
  });
  function send(method, params = {}) {
    const id = ++next;
    return new Promise((resolve, reject) => {
      const timer = setTimeout(() => {
        handlers.delete(id);
        reject(new Error("Browser request timed out: " + method));
      }, 8000);
      handlers.set(id, reply => {
        clearTimeout(timer);
        handlers.delete(id);
        if (reply.error) reject(new Error(reply.error.message));
        else resolve(reply.result);
      });
      socket.send(JSON.stringify({id, method, params}));
    });
  }
  return {
    send,
    close() {socket.close();},
    async evaluate(action, ...args) {
      const payload = "(" + action.toString() + ")(..." + JSON.stringify(args) + ")";
      const reply = await send("Runtime.evaluate", {
        expression: payload, awaitPromise: true, returnByValue: true,
      });
      if (reply.exceptionDetails) {
        throw new Error(reply.exceptionDetails.exception?.description ?? reply.exceptionDetails.text);
      }
      return reply.result.value;
    },
  };
}

async function release(child) {
  if (child && child.exitCode === null && child.signalCode === null) {
    const closed = once(child, "close");
    child.kill();
    await closed;
  }
}

import {verifyBrowser} from "./lesson-flow.mjs";

let server;
let browser;
let page;
try {
  const exe = process.platform === "win32" ? "py" : "python3";
  const version = process.platform === "win32" ? ["-3.12"] : [];
  server = spawn(exe, [...version, "-B", "-m", "inkequate.web", "--port", "0", "--db", join(directory, "lesson.sqlite")], {
    stdio: ["ignore", "pipe", "pipe"],
  });
  let address = "";
  server.stdout.on("data", data => {address += data;});
  await until(() => address.includes("InkEquate is listening"), "server opened");
  const origin = address.trim().split(" ").at(-1);
  browser = spawn(process.env.CHROMIUM_BIN ?? "chromium", [
    "--headless", "--disable-gpu", "--remote-debugging-port=0",
    "--remote-debugging-address=127.0.0.1", "--window-size=1280,960",
    "--user-data-dir=" + join(directory, "profile"), "about:blank",
  ], {stdio: ["ignore", "ignore", "pipe"]});
  page = await remote(browser);
  await verifyBrowser(page, origin, until);
  console.log("InkEquate browser PASS: native board review, attached revisions, comparisons, marking queue, evidence, downloads, and reopen.");
} catch (error) {
  if (page) console.error(await page.evaluate(() => document.body.innerText));
  throw error;
} finally {
  page?.close();
  await release(browser);
  await release(server);
  await rm(directory, {recursive: true, force: true, maxRetries: 10, retryDelay: 150});
}
