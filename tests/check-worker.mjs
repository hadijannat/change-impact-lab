import { strict as assert } from "node:assert";
import { execFileSync } from "node:child_process";
import { pathToFileURL } from "node:url";
const { default: service } = await import(pathToFileURL(process.argv[2]));
const cases = JSON.parse(
  execFileSync(
    process.env.PYTHON || "python3",
    [
      "-c",
      'from impact import *; g=make_graph(); print(json.dumps([review(g,n["id"],s) for n in export(g)["notices"] for s in range(46)]))',
    ],
    { encoding: "utf8" },
  ),
);
const get = (path, method = "GET") =>
  service.fetch(new Request("https://example.test" + path, { method }));
for (const [i, r] of cases.entries()) {
  const response = await get(
    "/api/impact?notice=" + r.id + "&shift=" + (i % 46),
  );
  assert.equal(response.status, 200);
  assert.deepEqual(await response.json(), r);
}
for (const path of [
  "/",
  "/review.css",
  "/review.js",
  "/api/graph",
  "/api/traces",
]) {
  const response = await get(path);
  assert.equal(response.status, 200);
  assert.ok((await response.text()).length > 300);
}
for (const query of [
  "shift=46",
  "shift=-2",
  "shift=3.1",
  "notice=EC-002",
  "notice=EC-017&notice=EC-024",
  "extra=1",
  "shift=",
  "notice=__proto__",
]) {
  assert.equal((await get("/api/impact?" + query)).status, 400);
}
assert.equal((await get("/api/impact", "POST")).status, 405);
assert.equal((await get("/missing")).status, 404);
console.log(
  cases.length +
    " complete change reviews agree between the Python RDF reference and JavaScript Worker. Route checks passed.",
);
