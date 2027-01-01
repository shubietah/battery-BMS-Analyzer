// Generates the Ed25519 catalogue signing key. Run on the owner's computer, never in CI:
//   node tools/make_catalog_key.mjs > catalog-key.json
// Then: wrangler secret put CATALOG_SIGNING_JWK  (paste the "private_jwk" value)
// and add {"catalog_ed25519": {"<key_id>": "<public_key>"}} to data/library_keys.json in the app repository.
// Keep catalog-key.json offline (password manager); delete the file after storing it.
const kp = await crypto.subtle.generateKey({name: "Ed25519"}, true, ["sign", "verify"]);
const priv = await crypto.subtle.exportKey("jwk", kp.privateKey);
const pub = Buffer.from(await crypto.subtle.exportKey("raw", kp.publicKey)).toString("base64");
const keyId = "catalog-" + new Date().toISOString().slice(0, 7);
console.log(JSON.stringify({key_id: keyId, public_key: pub, private_jwk: JSON.stringify(priv)}, null, 1));
