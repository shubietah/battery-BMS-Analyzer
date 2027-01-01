// Initial read-only API. Upload and programming are intentionally unavailable.
const json = (data, status = 200) => Response.json(data, {
  status, headers: {"Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}
});
export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method !== "GET") return json({error:"Method not allowed"},405);
    try {
      if (url.pathname === "/health") {
        await env.FIRMWARE_DB.prepare("SELECT count(*) AS n FROM firmware").first();
        await env.FIRMWARE_DB.prepare("SELECT count(*) AS n FROM review_events").first();
        await env.FIRMWARE_BUCKET.list({limit:1});
        return json({service:"bms-firmware-api",status:"ok",uploads:false,repair:false});
      }
      if (url.pathname === "/v1/catalog") {
        const q = (url.searchParams.get("q") || "").trim();
        if (q.length > 128) return json({error:"Search too long"},400);
        const rows = await env.FIRMWARE_DB.prepare(
          "SELECT f.sha256,f.kind,f.byte_size,f.manufacturer,f.battery_model,f.controller,f.hardware_revision,f.firmware_version,r.status "+
          "FROM firmware f JOIN review_events r ON r.sha256=f.sha256 "+
          "WHERE r.id=(SELECT max(id) FROM review_events WHERE sha256=f.sha256) "+
          "AND r.status IN ('verified','bench_tested') AND instr(lower(f.manufacturer||' '||f.battery_model||' '||f.controller),lower(?))>0 "+
          "ORDER BY f.sha256 LIMIT 100"
        ).bind(q).all();
        return Response.json({entries:rows.results,limit:100,repair_authorized:false},{headers:{"Access-Control-Allow-Origin":"*","Cache-Control":"no-store","X-Content-Type-Options":"nosniff"}});
      }
      if (url.pathname === "/v1/match") {
        const keys = ["manufacturer","battery_model","controller","hardware_revision","firmware_version","kind"];
        const values = keys.map(k => (url.searchParams.get(k)||"").trim());
        if (values.some(v => !v || v.length > 128)) return json({error:"Complete identity required"},400);
        if (!["gauge_firmware","data_flash","eeprom","ec_firmware"].includes(values[5]))
          return json({error:"Unsupported repair category"},400);
        const rows = await env.FIRMWARE_DB.prepare(
          "SELECT f.*, r.status FROM firmware f JOIN review_events r ON r.sha256=f.sha256 "+
          "WHERE f.manufacturer=? AND f.battery_model=? AND f.controller=? AND f.hardware_revision=? "+
          "AND f.firmware_version=? AND f.kind=? AND r.id=(SELECT max(id) FROM review_events WHERE sha256=f.sha256) "+
          "AND r.status IN ('verified','bench_tested') LIMIT 50"
        ).bind(...values).all();
        return json({candidates:rows.results,repair_authorized:false});
      }
      return json({error:"Not found"},404);
    } catch {
      return json({error:"Service unavailable"},503);
    }
  }
};
