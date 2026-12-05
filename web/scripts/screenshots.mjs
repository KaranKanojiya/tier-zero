// Regenerates docs/images/ from a live run of the UI (`make screenshots`).
// Needs the backend, the agent API with the built UI, Ollama and Jaeger running, and a local Chrome
// (CHROME=/path/to/chrome to override). Demo data is reset first so every run looks the same.
import puppeteer from "puppeteer-core";

const BASE = process.env.TZ_UI ?? "http://localhost:8092";
const BACKEND = process.env.TZ_BACKEND_URL ?? "http://localhost:8091";
const JAEGER = process.env.TZ_TRACE_UI ?? "http://localhost:16686";
const CHROME = process.env.CHROME ?? "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome";
const OUT = new URL("../../docs/images/", import.meta.url).pathname;
const MODEL_WAIT = 60_000;

async function resetDemoData() {
  const login = await fetch(`${BACKEND}/auth/demo-login`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ user: "tina" }) });
  const { access_token } = await login.json();
  const r = await fetch(`${BACKEND}/api/demo/reset`, { method: "POST", headers: { Authorization: `Bearer ${access_token}` } });
  if (!r.ok) throw new Error(`demo reset failed: ${r.status}`);
}

const browser = await puppeteer.launch({ executablePath: CHROME, headless: true, defaultViewport: { width: 1280, height: 860, deviceScaleFactor: 1.5 } });
const page = await browser.newPage();

const open = async (user, tab = "chat") => {
  await page.goto(`${BASE}/?as=${user}&tab=${tab}`, { waitUntil: "networkidle0" });
  await page.waitForFunction((u) => document.querySelector(".who select")?.value === u, {}, user);
};
const badges = () => page.$$eval(".badge", (els) => els.length);
const ask = async (text) => {
  const before = await badges();
  const confirms = await page.$$eval(".confirm", (els) => els.length);
  await page.type(".composer input", text);
  await page.click(".composer button");
  await page.waitForFunction((b, c) => document.querySelectorAll(".badge").length > b || document.querySelectorAll(".confirm").length > c,
    { timeout: MODEL_WAIT }, before, confirms);
};
const confirm = async (yes) => {
  const before = await badges();
  const buttons = await page.$$(".confirm .actions button");
  await buttons[yes ? 0 : 1].click();
  await page.waitForFunction((b) => document.querySelectorAll(".badge").length > b, { timeout: MODEL_WAIT }, before);
};
const shot = async (name, fullPage = false) => {
  await new Promise((r) => setTimeout(r, 400));
  await page.screenshot({ path: `${OUT}${name}.png`, fullPage });
  console.log(`docs/images/${name}.png`);
};

try {
  await resetDemoData();

  await open("alice");
  await shot("chat-start");
  await ask("Can I get a refund on my annual plan?");
  // the first answer's trace: it has the model calls and token counts
  const traceId = await page.$$eval(".meta a", (links) => links.map((a) => a.href).find((h) => h.includes("/trace/"))?.split("/trace/")[1]);
  await ask("Great, please refund it. I don't need it anymore.");
  await shot("chat-confirm");
  await confirm(true);
  await shot("chat-refund-approved");

  await open("alice");
  await ask("What's the biggest refund a support agent can approve without a team lead?");
  await shot("chat-not-sure");

  await open("carol");
  await ask("We bought too many seats. Please refund our Business plan invoice.");
  await confirm(true);
  await shot("chat-refund-pending");

  await open("tina", "staff");
  await page.waitForSelector("table");
  await shot("staff-queue");

  await open("alice", "evals");
  await page.waitForSelector(".card h2");
  await shot("evals", true);

  await page.goto(`${BASE}/?as=alice&about=1`, { waitUntil: "networkidle0" });
  await page.waitForSelector(".about");
  await shot("about");

  if (traceId) {
    await page.goto(`${JAEGER}/trace/${traceId}`, { waitUntil: "networkidle0" });
    await new Promise((r) => setTimeout(r, 1500));
    await shot("trace");
  }
  await page.goto(`${JAEGER}/search?service=tier-zero-agent&operation=turn&limit=20&lookback=1h`, { waitUntil: "networkidle0" });
  await new Promise((r) => setTimeout(r, 1500));
  await shot("jaeger-search");
  await page.goto(`${JAEGER}/dependencies`, { waitUntil: "networkidle0" });
  await new Promise((r) => setTimeout(r, 1500));
  await shot("jaeger-dependencies");
} finally {
  await browser.close();
}
