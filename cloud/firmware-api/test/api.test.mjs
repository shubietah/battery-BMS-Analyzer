// Independent tests of the firmware API with a local D1 (node:sqlite) and in-memory R2. Run: node --test test/
import {test} from "node:test";
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {DatabaseSync} from "node:sqlite";
import worker, {canonical, validateMetadata, scanSecrets, licenceAllowed} from "../src/index.js";

const here = new URL("..", import.meta.url);

class Stmt {
  constructor(db, sql, args = []) { this.db = db; this.sql = sql; this.args = args; }
  bind(...args) { return new Stmt(this.db, this.sql, args); }
  async first() { return this.db.prepare(this.sql).get(...this.args) ?? null; }
  async all() { return {results: this.db.prepare(this.sql).all(...this.args)}; }
  async run() { this.db.prepare(this.sql).run(...this.args); return {success: true}; }
}

function makeD1(fail = {}) {
  const db = new DatabaseSync(":memory:");
  db.exec(readFileSync(new URL("schema.sql", here), "utf8"));
  db.exec(readFileSync(new URL("migrations/0002_contributions.sql", here), "utf8"));
  return {
    raw: db,
    prepare: sql => new Stmt(db, sql),
    async batch(stmts) {
      if (fail.batch) { fail.batch--; throw new Error("D1 down"); }
      db.exec("BEGIN");
      try { for (const s of stmts) db.prepare(s.sql).run(...s.args); db.exec("COMMIT"); }
      catch (e) { db.exec("ROLLBACK"); throw e; }
      return [];
    },
  };
}

function makeR2() {
  const store = new Map();
  return {
    store,
    async put(key, body, opts = {}) {
      if (opts.onlyIf?.etagDoesNotMatch === "*" && store.has(key)) return null;
      store.set(key, new Uint8Array(body));
      return {key};
    },
    async get(key) { const b = store.get(key); return b ? {body: b} : null; },
    async list() { return {objects: [...store.keys()].map(key => ({key}))}; },
  };
}

const SECRET = "x".repeat(40);
function env(extra = {}) {
  return {FIRMWARE_DB: makeD1(), FIRMWARE_BUCKET: makeR2(), UPLOADS_ENABLED: "true", CLIENT_TOKEN_SECRET: SECRET, ...extra};
}

const call = (e, path, init = {}) => worker.fetch(new Request("https://api.test" + path, init), e);
const sha = async bytes => [...new Uint8Array(await crypto.subtle.digest("SHA-256", bytes))].map(b => b.toString(16).padStart(2, "0")).join("");
const metaHeader = m => Buffer.from(JSON.stringify(m)).toString("base64url");
const META = {kind: "community_image", manufacturer: "Dyson", battery_model: "V6 SV04", controller: "PIC16LF1847",
  hardware_revision: "61462", firmware_version: "FU-Dyson-BMS V1", licence: "GPL-3.0-only",
  source_url: "https://github.com/tinfever/FW-Dyson-BMS/releases/tag/release-v1", app_version: "1.9.0"};

async function client(e) {
  const r = await call(e, "/v1/clients", {method: "POST", headers: {"CF-Connecting-IP": "203.0.113.5"}});
  assert.equal(r.status, 201);
  const j = await r.json();
  return "Bearer " + j.client_id + "." + j.token;
}

async function upload(e, auth, bytes, meta = META, extra = {}) {
  const h = {"Authorization": auth, "Content-Length": String(bytes.length), "X-Content-SHA256": await sha(bytes),
    "X-Contribution": metaHeader(meta), ...extra};
  return call(e, "/v1/contributions", {method: "POST", headers: h, body: bytes});
}

test("canonical JSON matches Python json.dumps(sort_keys, compact, ensure_ascii)", () => {
  assert.equal(canonical({b: 1, a: ["é", null, true], c: {z: "x/y", y: "\n"}}),
    '{"a":["\\u00e9",null,true],"b":1,"c":{"y":"\\n","z":"x/y"}}');
  assert.throws(() => canonical({a: 1.5}));
});

test("uploads are off unless enabled with a strong secret", async () => {
  for (const e of [env({UPLOADS_ENABLED: undefined}), env({CLIENT_TOKEN_SECRET: "short"}), env({UPLOADS_ENABLED: "yes"})]) {
    assert.equal((await call(e, "/v1/clients", {method: "POST"})).status, 403);
    const h = await (await call(e, "/health")).json();
    assert.equal(h.uploads, false);
  }
});

test("no delete, put or patch endpoints", async () => {
  const e = env();
  for (const method of ["DELETE", "PUT", "PATCH"]) {
    assert.equal((await call(e, "/v1/blobs/" + "a".repeat(64), {method})).status, 405);
  }
  assert.equal((await call(e, "/v1/admin", {method: "POST"})).status, 404);
});

test("contribution is stored content-addressed, pending, unlisted; duplicate is idempotent", async () => {
  const e = env();
  const auth = await client(e);
  const bytes = new TextEncoder().encode(":1000000000\n:00000001FF\n");
  const r = await upload(e, auth, bytes);
  assert.equal(r.status, 201);
  const j = await r.json();
  assert.equal(j.status, "accepted");
  assert.equal(j.review, "pending");
  assert.ok(e.FIRMWARE_BUCKET.store.has("blobs/" + j.sha256));
  const again = await (await upload(e, auth, bytes)).json();
  assert.equal(again.status, "duplicate");
  const rows = e.FIRMWARE_DB.raw.prepare("SELECT count(*) n FROM blobs").get();
  assert.equal(rows.n, 1);
  const cat = await (await call(e, "/v1/catalog?q=dyson")).json();
  assert.equal(cat.entries.length, 0);               // pending uploads are never listed
  assert.equal((await call(e, "/v1/blobs/" + j.sha256)).status, 404);
  // the owner verifies it (outside the API); then it is listed and downloadable
  e.FIRMWARE_DB.raw.prepare("INSERT INTO blob_reviews(sha256,status,reason) VALUES(?, 'verified', 'owner check')").run(j.sha256);
  const cat2 = await (await call(e, "/v1/catalog?q=dyson")).json();
  assert.equal(cat2.entries.length, 1);
  assert.equal(cat2.entries[0].licence, "GPL-3.0-only");
  const dl = await call(e, "/v1/blobs/" + j.sha256);
  assert.equal(dl.status, 200);
  assert.equal(await sha(new Uint8Array(await dl.arrayBuffer())), j.sha256);
  // quarantine hides it again
  e.FIRMWARE_DB.raw.prepare("INSERT INTO blob_reviews(sha256,status,reason) VALUES(?, 'quarantined', 'report')").run(j.sha256);
  assert.equal((await (await call(e, "/v1/catalog?q=dyson")).json()).entries.length, 0);
});

test("append-only tables refuse update and delete", () => {
  const e = env();
  const db = e.FIRMWARE_DB.raw;
  db.prepare("INSERT INTO blobs(sha256,byte_size,r2_key) VALUES(?,?,?)").run("a".repeat(64), 1, "k");
  assert.throws(() => db.prepare("DELETE FROM blobs").run(), /append only/);
  assert.throws(() => db.prepare("UPDATE blobs SET byte_size=2").run(), /append only/);
  assert.throws(() => db.prepare("INSERT INTO blobs(sha256,byte_size,r2_key) VALUES(?,?,?)").run("G".repeat(64), 1, "k"));
});

test("partial failure (R2 stored, D1 down) reconciles on retry", async () => {
  const e = env();
  e.FIRMWARE_DB = makeD1({batch: 1});
  const auth = await client(e);
  const bytes = new TextEncoder().encode("partial-failure-image");
  assert.equal((await upload(e, auth, bytes)).status, 503);
  assert.equal(e.FIRMWARE_BUCKET.store.size, 1);
  assert.equal(e.FIRMWARE_DB.raw.prepare("SELECT count(*) n FROM blobs").get().n, 0);
  const retry = await (await upload(e, auth, bytes)).json();
  assert.equal(retry.status, "duplicate");
  assert.equal(e.FIRMWARE_DB.raw.prepare("SELECT count(*) n FROM blobs").get().n, 1);
  assert.equal(e.FIRMWARE_DB.raw.prepare("SELECT count(*) n FROM blob_reviews").get().n, 1);
});

test("authentication, size, digest and metadata are enforced", async () => {
  const e = env();
  const auth = await client(e);
  const bytes = new TextEncoder().encode("abc");
  assert.equal((await upload(e, "Bearer " + "0".repeat(32) + "." + "0".repeat(64), bytes)).status, 401);
  assert.equal((await upload(e, auth.slice(0, -1) + (auth.endsWith("0") ? "1" : "0"), bytes)).status, 401);
  assert.equal((await upload(e, auth, bytes, META, {"X-Content-SHA256": "f".repeat(64)})).status, 400);
  const big = env({MAX_UPLOAD_BYTES: "2"});
  const auth2 = await client(big);
  assert.equal((await upload(big, auth2, bytes)).status, 413);
  for (const bad of [{...META, kind: "data_flash"}, {...META, kind: "eeprom"}, {...META, kind: "acpi_reference"},
                     {...META, licence: "Proprietary"}, {...META, licence: ""}, {...META, source_url: "http://x.y"},
                     {...META, manufacturer: ""}, {...META, extra: "1"}, {...META, battery_model: "x".repeat(200)}]) {
    assert.equal((await upload(e, auth, bytes, bad)).status, 422, JSON.stringify(bad).slice(0, 80));
  }
  assert.equal(e.FIRMWARE_BUCKET.store.size, 0);
});

test("secret-bearing content is refused before storage", async () => {
  const e = env();
  const auth = await client(e);
  const pem = new TextEncoder().encode("-----BEGIN RSA PRIVATE KEY-----\nMIIB\n");
  assert.equal((await upload(e, auth, pem)).status, 422);
  const prof = new TextEncoder().encode('{"unseal_key":"0414 3672"}');
  assert.equal((await upload(e, auth, prof, {...META, kind: "controller_profile"})).status, 422);
  assert.deepEqual(scanSecrets(new TextEncoder().encode("plain firmware"), "community_image"), []);
  assert.equal(e.FIRMWARE_BUCKET.store.size, 0);
});

test("rate limits per client and per network address", async () => {
  const e = env();
  for (let i = 0; i < 20; i++) await client(e);
  assert.equal((await call(e, "/v1/clients", {method: "POST", headers: {"CF-Connecting-IP": "203.0.113.5"}})).status, 429);
  const other = await call(e, "/v1/clients", {method: "POST", headers: {"CF-Connecting-IP": "198.51.100.7"}});
  assert.equal(other.status, 201);
  const j = await other.json();
  const auth = "Bearer " + j.client_id + "." + j.token;
  let last;
  for (let i = 0; i < 61; i++) last = await upload(e, auth, new TextEncoder().encode("img" + i));
  assert.equal(last.status, 429);
});

test("catalogue is signed when a key is configured and verifies", async () => {
  const kp = await crypto.subtle.generateKey({name: "Ed25519"}, true, ["sign", "verify"]);
  const jwk = await crypto.subtle.exportKey("jwk", kp.privateKey);
  const e = env({CATALOG_SIGNING_JWK: JSON.stringify(jwk), CATALOG_KEY_ID: "test-1"});
  const body = await (await call(e, "/v1/catalog?q=")).json();
  assert.equal(body.signature.key_id, "test-1");
  const {signature, ...rest} = body;
  const ok = await crypto.subtle.verify({name: "Ed25519"}, kp.publicKey, Buffer.from(signature.value, "base64"),
    new TextEncoder().encode(canonical(rest)));
  assert.ok(ok);
  const h = await (await call(e, "/health")).json();
  assert.equal(h.signed_catalog, true);
});

test("match requires complete identity and never authorizes repair", async () => {
  const e = env();
  assert.equal((await call(e, "/v1/match?manufacturer=a")).status, 400);
  const q = new URLSearchParams({manufacturer: "a", battery_model: "b", controller: "c", hardware_revision: "d",
    firmware_version: "e", kind: "acpi_reference"});
  assert.equal((await call(e, "/v1/match?" + q)).status, 400);
  q.set("kind", "gauge_firmware");
  const j = await (await call(e, "/v1/match?" + q)).json();
  assert.equal(j.repair_authorized, false);
  assert.deepEqual(j.candidates, []);
});

test("licence and metadata validators", () => {
  assert.ok(licenceAllowed("GPL-3.0-only"));
  assert.ok(licenceAllowed("GPL-3.0-only WITH hardware addendum"));
  assert.ok(!licenceAllowed("Proprietary"));
  assert.ok(!licenceAllowed("gpl"));
  assert.deepEqual(validateMetadata(META), []);
  assert.ok(validateMetadata(null).length);
});

test("errors never leak internals", async () => {
  const e = env();
  e.FIRMWARE_DB = {prepare() { throw new Error("secret internal path /var/x"); }};
  const r = await call(e, "/health");
  assert.equal(r.status, 503);
  assert.deepEqual(await r.json(), {error: "Service unavailable"});
});
