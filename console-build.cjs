/* Build a static, guest-free replay site after checking the bundled evidence. */
const fs = require("node:fs");
const path = require("node:path");
const { execFileSync } = require("node:child_process");
const { createHash } = require("node:crypto");
const { gunzipSync } = require("node:zlib");

process.chdir(__dirname);
execFileSync("python", ["tests/check_all.py"], { stdio: "inherit" });

const out = "build/grip-pact-public";
fs.cpSync("console", out, { recursive: true });
const read = file => fs.readFileSync(path.join(out, file), "utf8");
const write = (file, value) => fs.writeFileSync(path.join(out, file), value);

function edit(file, ...pairs) {
  let text = read(file);
  for (const [from, to] of pairs) {
    if (!text.includes(from)) throw Error("Unexpected source in " + file);
    text = text.replaceAll(from, to);
  }
  write(file, text);
}

function hashes(dir) {
  return fs.readdirSync(path.join(out, dir))
    .filter(f => f.endsWith(".json") && f !== "exploration.json")
    .map(f => JSON.parse(read(dir + "/" + f)));
}

const evidence = hashes("evidence");
if (evidence.length !== 52) throw Error("Incomplete recording bundle");
write("traces.json", JSON.stringify(evidence));
const arena = hashes("arena/records");
arena.push(...JSON.parse(gunzipSync(fs.readFileSync(out + "/arena/scale.json.gz"))));
const digest = data => createHash("sha256").update(JSON.stringify(data)).digest("hex");

write("recordings.js", `
const approved = new Set(${JSON.stringify([...arena, ...evidence].map(digest))});
export async function recording(data) {
  const bytes = new TextEncoder().encode(JSON.stringify(data));
  const hash = await crypto.subtle.digest("SHA-256", bytes);
  const hex = Array.from(new Uint8Array(hash), b => b.toString(16).padStart(2,"0")).join("");
  return Response.json(data, {status: approved.has(hex) ? 200 : 422});
}
`);

write("capabilities.json", '{"guest":false}');
for (const file of ["arena/app.js", "cell.js", "lab.js"])
  edit(file, ['"/capabilities"', '"/capabilities.json"']);

edit("arena/app.js",
  ['post("audit-record", data)', 'recording(data)'],
  ["Offline · recordings", "QNX 8 · recorded runs"],
  ["Use the local lab server.", "Choose a bundled recording."]);
// Load the public trace set in one request instead of 52 sequential round trips.
const lab = read("lab.js");
const begin = lab.indexOf('    for (const name of Object.keys(profiles))', lab.indexOf('$("bundle").onclick'));
const end = lab.indexOf("    for (const r of batch)", begin);
if (begin < 0 || end < begin) throw Error("Unexpected trace loader");
write("lab.js", lab.slice(0, begin) + `
    const traces = await (await fetch("traces.json")).json();
    if (traces.length !== 52) throw Error();
    for (const trace of traces) {
      if (!(await recording(trace)).ok) throw Error();
      batch.push(trace);
    }

` + lab.slice(end));
edit("lab.js",
  ['fetch("/verify", { method: "POST", body: file })', 'recording(JSON.parse(await file.text()))']);
for (const file of ["lab.js", "arena/app.js"])
  write(file, 'import { recording } from "/recordings.js";\n' + read(file));

for (const file of ["index.html", "arena/index.html", "traces.html"])
  edit(file, ["/index.html", "/simulator.html"]);
edit("traces.html", ["Load QNX traces", "Open bundled traces"], ['id="bundle"', 'id="bundle" disabled']);
edit("lab.js", ['$("bundle").onclick', '$("bundle").disabled = false;\n$("bundle").onclick']);
write("simulator.html", read("index.html"));
write("index.html", read("handoff.html"));
write("vercel.json", JSON.stringify({framework:null,buildCommand:null,
  rewrites:[{source:"/capabilities",destination:"/capabilities.json"}]}));
