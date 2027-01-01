// Global BMS firmware library API (v1.9).
// Read endpoints: /health, /v1/catalog, /v1/match, /v1/blobs/<sha256>.
// Contribution endpoints (/v1/clients, /v1/contributions) answer 403 unless the Worker variable
// UPLOADS_ENABLED is exactly "true". There is no delete, overwrite or admin endpoint: reviews are recorded by
// the owner with `wrangler d1 execute`, never through this API.
//
// Secrets (set with `wrangler secret put`, never in source):
//   CLIENT_TOKEN_SECRET  HMAC key for per-installation upload tokens (required for uploads, >= 32 chars)
//   CATALOG_SIGNING_JWK  Ed25519 private key as JWK JSON (optional; catalogue is signed when present)
// Variables: UPLOADS_ENABLED, CATALOG_KEY_ID, MAX_UPLOAD_BYTES (default 4194304).

export const OPEN_LICENCES = ["GPL-2.0-only", "GPL-2.0-or-later", "GPL-3.0-only", "GPL-3.0-or-later",
  "LGPL-2.1-only", "LGPL-2.1-or-later", "LGPL-3.0-only", "LGPL-3.0-or-later", "MIT", "BSD-2-Clause",
  "BSD-3-Clause", "Apache-2.0", "MPL-2.0", "CC0-1.0", "CC-BY-4.0", "ISC", "Zlib", "Unlicense"];
// Kinds that may be contributed. EEPROM and data flash can hold authentication/unseal keys and serials, and
// ACPI tables are the computer maker's code, so the server refuses them even when a client sends them.
export const UPLOAD_KINDS = ["community_image", "adapter_firmware", "controller_profile", "gauge_firmware", "ec_firmware"];
const REPAIR_KINDS = ["gauge_firmware", "data_flash", "eeprom", "ec_firmware", "community_image"];
const TEXT_FIELDS = ["manufacturer", "battery_model", "controller", "hardware_revision", "firmware_version",
  "memory_layout", "chemistry", "series", "category", "app_version"];
const SHA_RE = /^[0-9a-f]{64}$/;
const REVIEWED = "('verified','bench_tested')";

const baseHeaders = {"Cache-Control": "no-store", "X-Content-Type-Options": "nosniff",
  "Access-Control-Allow-Origin": "*", "Access-Control-Expose-Headers": "Content-Length, X-Content-SHA256"};
const json = (data, status = 200, extra = {}) => Response.json(data, {status, headers: {...baseHeaders, ...extra}});

export function canonical(value) {
  // Same bytes as Python json.dumps(value, sort_keys=True, separators=(",", ":")) with ensure_ascii=True.
  if (value === null || typeof value === "boolean") return JSON.stringify(value);
  if (typeof value === "number") {
    if (!Number.isInteger(value)) throw new Error("canonical JSON allows integers only");
    return String(value);
  }
  if (typeof value === "string") {
    return JSON.stringify(value).replace(/[\u007f-\uffff]/g, c => "\\u" + c.charCodeAt(0).toString(16).padStart(4, "0"));
  }
  if (Array.isArray(value)) return "[" + value.map(canonical).join(",") + "]";
  return "{" + Object.keys(value).sort().map(k => canonical(k) + ":" + canonical(value[k])).join(",") + "}";
}

const hex = buf => [...new Uint8Array(buf)].map(b => b.toString(16).padStart(2, "0")).join("");
const b64 = buf => btoa(String.fromCharCode(...new Uint8Array(buf)));

async function hmacHex(secret, text) {
  const key = await crypto.subtle.importKey("raw", new TextEncoder().encode(secret), {name: "HMAC", hash: "SHA-256"}, false, ["sign"]);
  return hex(await crypto.subtle.sign("HMAC", key, new TextEncoder().encode(text)));
}

function safeEqual(a, b) {
  if (typeof a !== "string" || typeof b !== "string" || a.length !== b.length) return false;
  let d = 0;
  for (let i = 0; i < a.length; i++) d |= a.charCodeAt(i) ^ b.charCodeAt(i);
  return d === 0;
}

async function signBody(env, body) {
  if (!env.CATALOG_SIGNING_JWK) return body;
  const key = await crypto.subtle.importKey("jwk", JSON.parse(env.CATALOG_SIGNING_JWK), {name: "Ed25519"}, false, ["sign"]);
  const sig = await crypto.subtle.sign({name: "Ed25519"}, key, new TextEncoder().encode(canonical(body)));
  return {...body, signature: {alg: "ed25519", key_id: env.CATALOG_KEY_ID || "catalog-1", value: b64(sig)}};
}

export function licenceAllowed(licence) {
  if (typeof licence !== "string" || licence.length > 80) return false;
  const first = licence.trim().split(/\s+/)[0];
  return OPEN_LICENCES.includes(first);
}

export function validateMetadata(meta) {
  const errors = [];
  if (!meta || typeof meta !== "object" || Array.isArray(meta)) return ["metadata must be an object"];
  if (!UPLOAD_KINDS.includes(meta.kind)) errors.push("kind not accepted for contribution");
  for (const f of TEXT_FIELDS) {
    const v = meta[f] ?? "";
    if (typeof v !== "string" || v.length > 128 || /[\u0000-\u001f]/.test(v)) errors.push(f + " invalid");
  }
  for (const f of ["manufacturer", "battery_model"]) if (typeof meta[f] !== "string" || !meta[f].trim()) errors.push(f + " required");
  if (!licenceAllowed(meta.licence)) errors.push("licence must be an open licence that allows redistribution (SPDX id)");
  try {
    const u = new URL(meta.source_url);
    if (u.protocol !== "https:" || u.username || u.password || meta.source_url.length > 300) throw new Error();
  } catch { errors.push("source_url must be an https address of the published source"); }
  const allowed = new Set(TEXT_FIELDS.concat(["kind", "licence", "source_url"]));
  for (const k of Object.keys(meta)) if (!allowed.has(k)) errors.push("unexpected field " + k.slice(0, 40));
  return errors;
}

export function scanSecrets(bytes, kind) {
  // Server-side backstop; the desktop app applies its own stricter rules first.
  const text = new TextDecoder("latin1").decode(bytes);
  const found = [];
  if (/-----BEGIN [A-Z ]*PRIVATE KEY-----/.test(text)) found.push("private key block");
  if (/\bssh-(rsa|ed25519) AAAA/.test(text)) found.push("SSH key");
  if (/\b(password|passwd|api[_-]?key|secret)\s*[:=]\s*\S{4,}/i.test(text)) found.push("credential assignment");
  if (/[A-Za-z0-9._%+-]{2,}@[A-Za-z0-9-]+\.[A-Za-z]{2,}/.test(text) && kind !== "community_image") found.push("e-mail address");
  if (kind === "controller_profile" && /(unseal|full[ _-]?access|auth(entication)?)[ _-]?key/i.test(text)) found.push("security key field");
  return found;
}

async function bump(env, bucket, limit) {
  const hour = new Date().toISOString().slice(0, 13);
  const row = await env.FIRMWARE_DB.prepare(
    "INSERT INTO rate_counters(bucket,hour,n) VALUES(?,?,1) ON CONFLICT(bucket,hour) DO UPDATE SET n=n+1 RETURNING n"
  ).bind(bucket, hour).first();
  return (row?.n ?? limit + 1) <= limit;
}

async function authClient(request, env) {
  const m = /^Bearer ([0-9a-f]{32})\.([0-9a-f]{64})$/.exec(request.headers.get("Authorization") || "");
  if (!m) return null;
  const expect = await hmacHex(env.CLIENT_TOKEN_SECRET, "client:" + m[1]);
  return safeEqual(expect, m[2]) ? m[1] : null;
}

function uploadsOn(env) {
  return env.UPLOADS_ENABLED === "true" && typeof env.CLIENT_TOKEN_SECRET === "string" && env.CLIENT_TOKEN_SECRET.length >= 32;
}

async function register(request, env) {
  if (!uploadsOn(env)) return json({error: "Contributions are not enabled", uploads: false}, 403);
  const ip = request.headers.get("CF-Connecting-IP") || "unknown";
  const bucket = "reg:" + (await hmacHex(env.CLIENT_TOKEN_SECRET, "ip:" + ip)).slice(0, 32);
  if (!(await bump(env, bucket, 20)) || !(await bump(env, "reg:all", 500))) return json({error: "Too many registrations"}, 429, {"Retry-After": "3600"});
  const id = hex(crypto.getRandomValues(new Uint8Array(16)));
  await env.FIRMWARE_DB.prepare("INSERT INTO clients(client_id) VALUES(?)").bind(id).run();
  return json({client_id: id, token: await hmacHex(env.CLIENT_TOKEN_SECRET, "client:" + id)}, 201);
}

function decodeMeta(raw) {
  if (!raw || raw.length > 4096) throw new Error("size");
  const bin = atob(raw.replace(/-/g, "+").replace(/_/g, "/"));
  return JSON.parse(new TextDecoder().decode(Uint8Array.from(bin, c => c.charCodeAt(0))));
}

async function contribute(request, env) {
  if (!uploadsOn(env)) return json({error: "Contributions are not enabled", uploads: false}, 403);
  const client = await authClient(request, env);
  if (!client) return json({error: "Unknown client"}, 401);
  const max = Math.min(parseInt(env.MAX_UPLOAD_BYTES || "4194304", 10) || 4194304, 16 * 1024 * 1024);
  const declared = parseInt(request.headers.get("Content-Length") || "-1", 10);
  if (!(declared > 0) || declared > max) return json({error: "Size must be 1-" + max + " bytes"}, 413);
  const sha = (request.headers.get("X-Content-SHA256") || "").toLowerCase();
  if (!SHA_RE.test(sha)) return json({error: "X-Content-SHA256 required"}, 400);
  let meta;
  try { meta = decodeMeta(request.headers.get("X-Contribution")); }
  catch { return json({error: "X-Contribution metadata missing or invalid"}, 400); }
  const errors = validateMetadata(meta);
  if (errors.length) return json({error: "Refused", reasons: errors}, 422);
  if (!(await bump(env, "up:" + client, 60)) || !(await bump(env, "up:all", 1000))) return json({error: "Too many uploads"}, 429, {"Retry-After": "3600"});
  const body = new Uint8Array(await request.arrayBuffer());
  if (body.length !== declared || body.length > max) return json({error: "Body length mismatch"}, 400);
  const digest = hex(await crypto.subtle.digest("SHA-256", body));
  if (digest !== sha) return json({error: "SHA-256 does not match the content"}, 400);
  const secrets = scanSecrets(body, meta.kind);
  if (secrets.length) return json({error: "Refused", reasons: secrets.map(s => "contains " + s)}, 422);
  // R2 first (content-addressed, stored only if absent), then D1 rows with INSERT OR IGNORE. A retry after a
  // partial failure finds the object and completes the rows, so R2 and D1 reconcile on the next attempt.
  const key = "blobs/" + sha;
  const put = await env.FIRMWARE_BUCKET.put(key, body, {onlyIf: {etagDoesNotMatch: "*"},
    httpMetadata: {contentType: "application/octet-stream"}, sha256: sha, customMetadata: {kind: meta.kind}});
  const db = env.FIRMWARE_DB;
  const existed = !!(await db.prepare("SELECT 1 FROM blobs WHERE sha256=?").bind(sha).first());
  const status = (put === null || existed) ? "duplicate" : "accepted";
  const v = k => (meta[k] || "").trim();
  await db.batch([
    db.prepare("INSERT OR IGNORE INTO blobs(sha256,byte_size,r2_key) VALUES(?,?,?)").bind(sha, body.length, key),
    db.prepare("INSERT OR IGNORE INTO compat(sha256,kind,manufacturer,battery_model,controller,hardware_revision," +
      "firmware_version,memory_layout,chemistry,series,category,licence,source_url) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)")
      .bind(sha, meta.kind, v("manufacturer"), v("battery_model"), v("controller"), v("hardware_revision"),
        v("firmware_version"), v("memory_layout"), v("chemistry"), v("series"), v("category"), meta.licence.trim(), meta.source_url),
    db.prepare("INSERT INTO blob_reviews(sha256,status,reason) SELECT ?,'pending','new upload' " +
      "WHERE NOT EXISTS (SELECT 1 FROM blob_reviews WHERE sha256=?)").bind(sha, sha),
    db.prepare("INSERT INTO contributions(sha256,client_id,outcome,app_version) VALUES(?,?,?,?)")
      .bind(sha, client, status, v("app_version")),
  ]);
  return json({status, sha256: sha, review: "pending", listed: false}, status === "accepted" ? 201 : 200);
}

async function catalog(url, env) {
  const q = (url.searchParams.get("q") || "").trim();
  if (q.length > 128) return json({error: "Search too long"}, 400);
  const rows = await env.FIRMWARE_DB.prepare(
    "SELECT c.sha256,c.kind,b.byte_size,c.manufacturer,c.battery_model,c.controller,c.hardware_revision," +
    "c.firmware_version,c.memory_layout,c.chemistry,c.series,c.licence,c.source_url,r.status " +
    "FROM compat c JOIN blobs b ON b.sha256=c.sha256 JOIN blob_reviews r ON r.sha256=c.sha256 " +
    "WHERE r.id=(SELECT max(id) FROM blob_reviews WHERE sha256=c.sha256) AND r.status IN " + REVIEWED + " " +
    "AND instr(lower(c.manufacturer||' '||c.battery_model||' '||c.controller||' '||c.kind),lower(?))>0 " +
    "ORDER BY c.manufacturer,c.battery_model,c.sha256 LIMIT 100").bind(q).all();
  const body = {schema: 2, generated_at: new Date().toISOString().slice(0, 19) + "Z", query: q,
    entries: rows.results, limit: 100, repair_authorized: false};
  return json(await signBody(env, body));
}

async function match(url, env) {
  const keys = ["manufacturer", "battery_model", "controller", "hardware_revision", "firmware_version", "kind"];
  const values = keys.map(k => (url.searchParams.get(k) || "").trim());
  if (values.some(v => !v || v.length > 128)) return json({error: "Complete identity required"}, 400);
  if (!REPAIR_KINDS.includes(values[5])) return json({error: "Unsupported repair category"}, 400);
  const rows = await env.FIRMWARE_DB.prepare(
    "SELECT c.*, b.byte_size, r.status FROM compat c JOIN blobs b ON b.sha256=c.sha256 JOIN blob_reviews r ON r.sha256=c.sha256 " +
    "WHERE c.manufacturer=? AND c.battery_model=? AND c.controller=? AND c.hardware_revision=? AND c.firmware_version=? " +
    "AND c.kind=? AND r.id=(SELECT max(id) FROM blob_reviews WHERE sha256=c.sha256) AND r.status IN " + REVIEWED + " LIMIT 50"
  ).bind(...values).all();
  return json(await signBody(env, {schema: 2, candidates: rows.results, repair_authorized: false}));
}

async function blob(sha, env) {
  const row = await env.FIRMWARE_DB.prepare(
    "SELECT b.r2_key, b.byte_size FROM blobs b JOIN blob_reviews r ON r.sha256=b.sha256 WHERE b.sha256=? " +
    "AND r.id=(SELECT max(id) FROM blob_reviews WHERE sha256=b.sha256) AND r.status IN " + REVIEWED).bind(sha).first();
  if (!row) return json({error: "Not found"}, 404);
  const obj = await env.FIRMWARE_BUCKET.get(row.r2_key);
  if (!obj) return json({error: "Service unavailable"}, 503);
  return new Response(obj.body, {headers: {...baseHeaders, "Content-Type": "application/octet-stream",
    "Content-Length": String(row.byte_size), "X-Content-SHA256": sha,
    "Content-Disposition": "attachment; filename=\"" + sha + ".bin\""}});
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    try {
      if (request.method === "OPTIONS") return new Response(null, {status: 204, headers: {...baseHeaders,
        "Access-Control-Allow-Methods": "GET, POST", "Access-Control-Max-Age": "600",
        "Access-Control-Allow-Headers": "Authorization, Content-Type, X-Content-SHA256, X-Contribution"}});
      if (request.method === "POST") {
        if (url.pathname === "/v1/clients") return await register(request, env);
        if (url.pathname === "/v1/contributions") return await contribute(request, env);
        return json({error: "Not found"}, 404);
      }
      if (request.method !== "GET") return json({error: "Method not allowed"}, 405, {Allow: "GET, POST, OPTIONS"});
      if (url.pathname === "/health") {
        await env.FIRMWARE_DB.prepare("SELECT count(*) AS n FROM blobs").first();
        await env.FIRMWARE_BUCKET.list({limit: 1});
        return json({service: "bms-firmware-api", status: "ok", schema: 2, uploads: uploadsOn(env),
          signed_catalog: !!env.CATALOG_SIGNING_JWK, repair: false});
      }
      if (url.pathname === "/v1/catalog") return await catalog(url, env);
      if (url.pathname === "/v1/match") return await match(url, env);
      const m = /^\/v1\/blobs\/([0-9a-f]{64})$/.exec(url.pathname);
      if (m) return await blob(m[1], env);
      return json({error: "Not found"}, 404);
    } catch {
      return json({error: "Service unavailable"}, 503);
    }
  }
};
