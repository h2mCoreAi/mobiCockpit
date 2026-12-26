// mobiCockpit in-app feedback: takes one form POST and files it as an issue in a private GitHub repository.
// The GitHub token lives only here, as the Cloudflare secret GITHUB_TOKEN. Nothing a sender typed is logged,
// and no answer ever carries an upstream message.

const REPO = "h2mCoreAi/mobiCockpit-feedback";
const CATEGORIES = { bug: "Bug / Broken", feature: "Feature Request", ui: "UI / Tablet Layout", localization: "Translation / Language", other: "General / Other" };
const MAX_BODY = 20000;                                                  // bytes of the whole request
const LIMITS = { summary: [3, 120], details: [10, 4000], contact: [0, 100] };   // characters
const ENV_KEYS = ["app", "os", "device", "screen", "layout", "tab"];     // nothing else from the sender's `env` is kept
const ENV_MAX = 200;

// The app serves its page over plain http from this PC or the home network (cockpit/web.py, allowed_host), so only such an
// Origin is let in: localhost, a private or link-local address, a bare or .local name. This stops websites from using their
// visitors' browsers; it is not authentication (a script can send any header).
const LOCAL_HOST = /^(localhost|127(\.\d+){3}|10(\.\d+){3}|192\.168(\.\d+){2}|172\.(1[6-9]|2\d|3[01])(\.\d+){2}|169\.254(\.\d+){2}|100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])(\.\d+){2}|\[(::1|f[cd][0-9a-f:]*|fe80:[0-9a-f:]*)\]|[a-z0-9_-]+|[a-z0-9_-]+\.local)$/;
function originAllowed(o) {
  if (o === null) return true;                                         // not a browser
  let u;
  try { u = new URL(o); } catch (e) { return false; }
  return u.protocol === "http:" && u.origin === o && LOCAL_HOST.test(u.hostname);
}

const headers = origin => ({
  "Content-Type": "application/json",
  "Cache-Control": "no-store",
  "Vary": "Origin",
  ...(origin && originAllowed(origin) ? { "Access-Control-Allow-Origin": origin, "Access-Control-Allow-Methods": "POST, OPTIONS", "Access-Control-Allow-Headers": "Content-Type", "Access-Control-Max-Age": "86400" } : {}),
});
const answer = (origin, status, body) => new Response(JSON.stringify(body), { status, headers: headers(origin) });

// Read at most MAX_BODY bytes; null when the request is bigger.
async function readLimited(request) {
  if (Number(request.headers.get("Content-Length") || 0) > MAX_BODY) return null;
  if (!request.body) return "";
  const reader = request.body.getReader(), parts = [];
  let size = 0;
  for (;;) {
    const { done, value } = await reader.read();
    if (done) break;
    size += value.byteLength;
    if (size > MAX_BODY) { await reader.cancel(); return null; }
    parts.push(value);
  }
  const all = new Uint8Array(size);
  let at = 0;
  for (const p of parts) { all.set(p, at); at += p.byteLength; }
  return new TextDecoder().decode(all);
}

// control characters and text-direction overrides out; newlines kept only where the field has lines
function clean(v, lines) {
  let s = v.replace(/\r\n?/g, "\n").replace(/[\u0000-\u0008\u000b-\u001f\u007f\u200b\u202a-\u202e\u2066-\u2069]/g, "");
  if (!lines) s = s.replace(/\s+/g, " ");
  return s.trim();
}

export function validate(data) {
  if (!data || typeof data !== "object" || Array.isArray(data)) return null;
  if (!Object.hasOwn(CATEGORIES, data.category)) return null;
  const out = { category: data.category, env: {} };
  for (const [k, [min, max]] of Object.entries(LIMITS)) {
    const v = data[k] === undefined ? "" : data[k];
    if (typeof v !== "string") return null;
    out[k] = clean(v, k === "details");
    if (out[k].length < min || out[k].length > max) return null;
  }
  if (data.env !== undefined && data.env !== null) {
    if (typeof data.env !== "object" || Array.isArray(data.env)) return null;
    for (const k of ENV_KEYS) if (typeof data.env[k] === "string" && data.env[k]) out.env[k] = clean(data.env[k], false).slice(0, ENV_MAX);
  }
  return out;
}

// Sender text goes inside a code fence longer than any run of backticks in it: no links, mentions, images or markup.
function fenced(text) {
  const longest = Math.max(2, ...(text.match(/`+/g) || []).map(r => r.length));
  const f = "`".repeat(longest + 1);
  return f + "text\n" + text + "\n" + f;
}

// the same report sent twice (or by two people in the same words) gets the same fingerprint
export async function fingerprint(f) {
  const norm = [f.category, f.summary, f.details].join("\n").toLowerCase().replace(/[^\p{L}\p{N}]+/gu, " ").trim();
  const hash = await crypto.subtle.digest("SHA-256", new TextEncoder().encode(norm));
  return [...new Uint8Array(hash)].slice(0, 8).map(b => b.toString(16).padStart(2, "0")).join("");
}

export async function buildIssue(f) {
  const print = await fingerprint(f);
  const env = ENV_KEYS.filter(k => f.env[k]).map(k => k + ": " + f.env[k]).join("\n");
  const title = ("[" + f.category + "] " + f.summary).replace(/@/g, "(at)").replace(/#(?=\d)/g, "no. ").slice(0, 250);      // GitHub refuses a title over 256
  const body = [
    "<!-- mobicockpit-feedback v1 category=" + f.category + " fingerprint=" + print + " -->",
    "| Field | Value |", "| --- | --- |",
    "| Category | " + CATEGORIES[f.category] + " (`" + f.category + "`) |",
    "| Source | in-app |",
    "| Fingerprint | `" + print + "` |",
    "", "## Summary", "", fenced(f.summary),
    "", "## Details", "", fenced(f.details),
    "", "## Contact", "", f.contact ? fenced(f.contact) : "_not given_",
    "", "## Environment", "", env ? fenced(env) : "_not shared_",
  ].join("\n");
  return { title, body, labels: ["triage", f.category, "source:in-app"] };
}

// per sender before anything is read, and one shared ceiling for reports that would really be filed
const over = async (limiter, key) => !(await limiter.limit({ key })).success;

export default {
  async fetch(request, env) {
    const origin = request.headers.get("Origin");
    try {
      if (new URL(request.url).pathname !== "/feedback") return answer(origin, 404, { ok: false, error: "not_found" });
      if (!originAllowed(origin)) return answer(origin, 403, { ok: false, error: "refused" });
      if (request.method === "OPTIONS") return new Response(null, { status: 204, headers: headers(origin) });
      if (request.method !== "POST") return answer(origin, 405, { ok: false, error: "method" });
      // JSON only: a plain web form cannot send it, and a browser must ask first (preflight)
      if (!/^application\/json\b/i.test(request.headers.get("Content-Type") || "")) return answer(origin, 415, { ok: false, error: "invalid" });
      if (!env.RL_IP || !env.RL_ALL) return answer(origin, 503, { ok: false, error: "unavailable" });          // never without its limits
      if (await over(env.RL_IP, request.headers.get("CF-Connecting-IP") || "unknown")) return answer(origin, 429, { ok: false, error: "rate_limited" });
      const text = await readLimited(request);
      if (text === null) return answer(origin, 413, { ok: false, error: "too_large" });
      let data;
      try { data = JSON.parse(text); } catch (e) { return answer(origin, 400, { ok: false, error: "invalid" }); }
      // honeypot: a field no person sees. Answer as if it worked, so a bot learns nothing.
      if (data && data.website) return answer(origin, 200, { ok: true });
      const form = validate(data);
      if (!form) return answer(origin, 400, { ok: false, error: "invalid" });
      if (!env.GITHUB_TOKEN) return answer(origin, 503, { ok: false, error: "unavailable" });
      if (await over(env.RL_ALL, "all")) return answer(origin, 429, { ok: false, error: "rate_limited" });
      const res = await fetch("https://api.github.com/repos/" + REPO + "/issues", {
        method: "POST",
        headers: { "Authorization": "Bearer " + env.GITHUB_TOKEN, "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28", "User-Agent": "mobicockpit-feedback", "Content-Type": "application/json" },
        body: JSON.stringify(await buildIssue(form)),
      });
      if (res.status !== 201) {
        console.log("github answered " + res.status);
        return answer(origin, 502, { ok: false, error: "unavailable" });
      }
      return answer(origin, 201, { ok: true });
    } catch (e) {
      console.log("failed: " + (e && e.name));
      return answer(origin, 502, { ok: false, error: "unavailable" });
    }
  },
};
