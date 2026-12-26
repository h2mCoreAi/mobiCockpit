// The Worker's checks, with GitHub and the rate limiters faked. Run: node feedback-worker/test.mjs
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const source = readFileSync(new URL("./src/worker.js", import.meta.url), "utf8");     // no package.json needed
const mod = await import("data:text/javascript," + encodeURIComponent(source));
const worker = mod.default;

const sent = [];
let github = 201;
globalThis.fetch = async (url, init) => { sent.push({ url, init }); return new Response('{"message":"secret upstream detail"}', { status: github }); };

const good = { category: "bug", summary: "Radar is wrong", details: "It shows 57474 km while landed.", contact: "", env: { app: "0.7.5", os: "Windows 11", extra: "dropped" } };
const yes = { limit: async () => ({ success: true }) }, no = { limit: async () => ({ success: false }) }, ENV = { GITHUB_TOKEN: "t0ken", RL_IP: yes, RL_ALL: yes };
const call = async (body, { env = ENV, method = "POST", type = "application/json", origin = "http://127.0.0.1:8750", path = "/feedback" } = {}) => {
  const h = { "Content-Type": type };
  if (origin !== null) h.Origin = origin;
  const res = await worker.fetch(new Request("https://w.example" + path, { method, headers: h, body: method === "POST" ? (typeof body === "string" ? body : JSON.stringify(body)) : undefined }), env);
  const text = await res.text();
  assert.ok(!/t0ken|secret upstream/.test(text), "an answer leaked: " + text);
  return { status: res.status, body: text ? JSON.parse(text) : null, headers: res.headers };
};

let r = await call(good);
assert.equal(r.status, 201);
assert.equal(r.headers.get("Access-Control-Allow-Origin"), "http://127.0.0.1:8750");
let issue = JSON.parse(sent.at(-1).init.body);
assert.deepEqual(issue.labels, ["triage", "bug", "source:in-app"]);
assert.equal(issue.title, "[bug] Radar is wrong");
assert.ok(issue.body.includes("fingerprint=") && issue.body.includes("os: Windows 11") && !issue.body.includes("dropped"));
assert.equal(sent.at(-1).url, "https://api.github.com/repos/h2mCoreAi/mobiCockpit-feedback/issues");

await call({ ...good, summary: "hi @someone see #12", details: "```\n</pre> @everyone\n```" });
issue = JSON.parse(sent.at(-1).init.body);
assert.ok(!issue.title.includes("@") && !issue.title.includes("#12"));
assert.ok(issue.body.includes("````text\n```"), "the fence must be longer than the sender's");
assert.equal(await mod.fingerprint(good), await mod.fingerprint({ ...good, summary: "  RADAR is   wrong!" }));

for (const origin of ["http://localhost:8750", "http://192.168.1.20:8750", "http://10.0.0.4:8750", "http://[::1]:8750", "http://my-pc:8750", "http://my-pc.local:8750", null]) assert.equal((await call(good, { origin })).status, 201, String(origin));
await call({ ...good, summary: "@".repeat(120) });
assert.ok(JSON.parse(sent.at(-1).init.body).title.length <= 250);

const before = sent.length;
assert.equal((await call({ ...good, website: "spam" })).status, 200);
for (const bad of [{ ...good, category: "nope" }, { ...good, category: "constructor" }, { ...good, summary: "  " }, { ...good, details: "x".repeat(4001) },
                   { ...good, contact: 5 }, { ...good, env: [] }, [], null]) assert.equal((await call(bad)).status, 400, JSON.stringify(bad)?.slice(0, 80));
assert.equal((await call("{not json")).status, 400);
assert.equal((await call({ ...good, details: "x".repeat(30000) })).status, 413);
assert.equal((await call(good, { type: "text/plain" })).status, 415);
for (const origin of ["https://evil.example", "http://evil.example", "http://8.8.8.8:8750", "null", "http://192.168.1.5.evil.example"]) assert.equal((await call(good, { origin })).status, 403, origin);
assert.equal((await call(good, { method: "GET" })).status, 405);
assert.equal((await call(good, { path: "/" })).status, 404);
assert.equal((await call(good, { method: "OPTIONS" })).status, 204);
assert.equal((await call(good, { env: {} })).status, 503);
assert.equal((await call(good, { env: { ...ENV, RL_IP: no } })).status, 429);
assert.equal((await call(good, { env: { ...ENV, RL_ALL: no } })).status, 429);
for (const lost of ["RL_IP", "RL_ALL"]) assert.equal((await call(good, { env: { ...ENV, [lost]: undefined } })).status, 503, "it must not run without " + lost);
let counted = 0;
const count = { ...ENV, RL_ALL: { limit: async () => { counted += 1; return { success: true }; } } };
await call({ ...good, category: "nope" }, { env: count }); await call("{not json", { env: count }); await call({ ...good, website: "spam" }, { env: count });
assert.equal(counted, 0, "junk must not use up everybody's limit");
assert.equal(sent.length, before, "a refused request reached GitHub");

github = 401;
r = await call(good);
assert.deepEqual([r.status, r.body], [502, { ok: false, error: "unavailable" }]);
console.log("ok");
