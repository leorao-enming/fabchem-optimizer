// Capture the real dashboard (running at URL) as numbered PNG screenshots with headless Chrome.
//   node scripts/capture_demo.mjs <chrome> <url> <out-dir>
// Used by scripts/build_demo.py. Every screenshot is the app itself on a frozen case.
import { spawn } from "node:child_process";
import { mkdtempSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";

const [chrome, url, out] = process.argv.slice(2);
const profile = mkdtempSync(join(tmpdir(), "fabchem-demo-"));
const proc = spawn(chrome, ["--headless=new", "--remote-debugging-port=0", "--hide-scrollbars",
  "--no-first-run", `--user-data-dir=${profile}`, "--window-size=1280,720", "about:blank"]);
const ws = await new Promise((ok, no) => {
  let text = "";
  proc.stderr.on("data", (d) => {
    text += d;
    const m = text.match(/ws:\/\/\S+/);
    if (m) ok(m[0]);
  });
  proc.on("exit", () => no(new Error("Chrome ended: " + text)));
});
const socket = new WebSocket(ws);
await new Promise((ok) => (socket.onopen = ok));
let id = 0, session;
const waiting = new Map();
socket.onmessage = (e) => {
  const m = JSON.parse(e.data);
  if (m.id) { waiting.get(m.id)(m); waiting.delete(m.id); }
};
const send = (method, params = {}) => new Promise((ok) => {
  waiting.set(++id, ok);
  socket.send(JSON.stringify({ id, method, params, sessionId: session }));
});
const sleep = (ms) => new Promise((ok) => setTimeout(ok, ms));
const js = async (expression) =>
  (await send("Runtime.evaluate", { expression, awaitPromise: true, returnByValue: true })).result.result.value;
const until = async (condition, what) => {
  for (let i = 0; i < 300; i++) { if (await js(condition)) return; await sleep(200); }
  throw new Error("timeout: " + what);
};
const idle = async () => {
  await sleep(600);
  await until(`!document.querySelector('[data-testid="stStatusWidget"], [data-testid="stSpinner"]')`, "idle");
  await sleep(900);
};
const text = (t) => `document.body.innerText.includes(${JSON.stringify(t)})`;
const shot = async (name) => {
  const r = await send("Page.captureScreenshot", { format: "png" });
  writeFileSync(join(out, name + ".png"), Buffer.from(r.result.data, "base64"));
};
const page = async (name) => {
  await js(`[...document.querySelectorAll('[data-testid="stSidebar"] label')].find(e => e.innerText.trim() === ${JSON.stringify(name)}).click()`);
  await idle();
};
const press = (name) =>
  js(`[...document.querySelectorAll('button')].find(e => e.innerText.trim() === ${JSON.stringify(name)}).click()`);
const show = async (t, offset = 90) => {
  await js(`(() => { const m = document.querySelector('[data-testid="stMain"]');
    const e = [...m.querySelectorAll('h2,h3,[data-testid="stAlert"],[data-testid="stImage"]')]
      .find(e => e.innerText.includes(${JSON.stringify(t)}));
    if (!e) throw new Error("not on page");
    m.scrollTop += e.getBoundingClientRect().top - ${offset}; })()`);
  await sleep(700);
};
const fill = async (label, value) => {
  await js(`document.querySelector('input[aria-label=${JSON.stringify(label)}]').select()`);
  await js(`document.querySelector('input[aria-label=${JSON.stringify(label)}]').focus()`);
  await send("Input.insertText", { text: value });
  await sleep(300);
};
const image = async (n) => {
  await js(`(() => { const m = document.querySelector('[data-testid="stMain"]');
    m.scrollTop += m.querySelectorAll('[data-testid="stImage"]')[${n}].getBoundingClientRect().top - 75; })()`);
  await sleep(900);
};

try {
  const target = (await send("Target.createTarget", { url: "about:blank" })).result.targetId;
  session = (await send("Target.attachToTarget", { targetId: target, flatten: true })).result.sessionId;
  await send("Emulation.setDeviceMetricsOverride", { width: 1280, height: 720, deviceScaleFactor: 1.5, mobile: false });
  await send("Page.navigate", { url });
  await until(text("Run simulation"), "first page");
  await idle();
  await shot("01-form");
  await press("Run simulation");
  await until(text("independently verified"), "simulation");
  await idle();
  await show("independently verified"); await shot("02-result");
  await show("Column temperature"); await shot("03-charts");
  await page("Optimize");
  await press("Run optimization");
  await until(text("reached a verified optimum"), "optimization");
  await idle();
  await show("reached a verified optimum"); await shot("04-optimum");
  await show("Starting points"); await shot("05-starts");
  await page("Simulate");
  await fill("Distillate, wt% IPA", "90");
  await press("Run simulation");
  await until(text("The solver found no solution"), "refusal");
  await idle();
  await show("The solver found no solution", 330); await shot("06-infeasible");
  await page("Cases");
  await js(`[...document.querySelectorAll('[data-testid="stMain"] label')].find(e => e.innerText.includes("Baseline vs optimized")).click()`);
  await idle(); await image(1); await shot("07-monte-carlo");
  await js(`document.querySelector('[data-testid="stMain"]').scrollTop = 0`);
  await js(`[...document.querySelectorAll('[data-testid="stMain"] label')].find(e => e.innerText.includes("Stress scenarios")).click()`);
  await idle(); await image(0); await shot("08-sensitivity");
  await image(3); await shot("09-feasibility");
  await page("Validation and limits"); await js(`document.querySelector('[data-testid="stMain"]').scrollTop = 0`); await sleep(500); await shot("10-validation");
  console.log("captured 10 screenshots");
} finally {
  proc.kill();
}
