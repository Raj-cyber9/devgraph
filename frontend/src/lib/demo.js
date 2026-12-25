// A small made-up codebase, shown on the empty screen so the graph is
// already something you can poke at before loading a real repository.
function rng(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6d2b79f5) | 0;
    let t = Math.imul(a ^ (a >>> 15), 1 | a);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

const FILES = {
  "app.py": ["App", "Config"],
  "routes.py": ["Router", "Route", "Rule"],
  "models.py": ["User", "Session", "Token"],
  "auth.py": ["AuthManager", "Policy"],
  "views.py": ["View", "ListView"],
  "db.py": ["Database", "Cursor"],
  "cli.py": ["Command", "Runner"],
  "tasks.py": ["Worker", "Queue"],
  "cache.py": ["Cache"],
  "utils.py": [],
};
const METHODS = ["__init__", "get", "set", "load", "dump", "run", "handle", "dispatch", "validate", "parse", "render", "close", "connect", "commit", "build", "resolve"];
const LOOSE = ["slugify", "retry", "chunked", "now_utc"];

export function makeDemoGraph() {
  const rand = rng(7);
  const nodes = [];
  const links = [];
  for (const [file, classes] of Object.entries(FILES)) {
    const fid = `file:${file}`;
    nodes.push({ id: fid, label: file, type: "File", path: file, language: "python" });
    for (const cls of classes) {
      const cid = `class:${cls}:${file}`;
      nodes.push({ id: cid, label: cls, type: "Class", kind: "class", path: file, language: "python" });
      links.push({ source: fid, target: cid });
      const count = 3 + Math.floor(rand() * 4);
      const picked = [...METHODS].sort(() => rand() - 0.5).slice(0, count);
      for (const m of picked) {
        const mid = `fn:${cls}.${m}:${file}`;
        nodes.push({ id: mid, label: m, type: "Function", path: file, language: "python" });
        links.push({ source: cid, target: mid });
      }
    }
    if (file === "utils.py") {
      for (const f of LOOSE) {
        const id = `fn:${f}:${file}`;
        nodes.push({ id, label: f, type: "Function", path: file, language: "python" });
        links.push({ source: fid, target: id });
      }
    }
  }
  const imports = [
    ["routes.py", "app.py"], ["views.py", "models.py"], ["auth.py", "models.py"], ["app.py", "db.py"],
    ["tasks.py", "cache.py"], ["views.py", "routes.py"], ["cli.py", "app.py"], ["auth.py", "utils.py"],
    ["db.py", "utils.py"], ["tasks.py", "db.py"],
  ];
  for (const [a, b] of imports) links.push({ source: `file:${a}`, target: `file:${b}`, kind: "imports" });
  return { nodes, links };
}
