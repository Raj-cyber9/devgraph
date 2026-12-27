// Pulls code identifiers out of an AI answer so the graph can light them up.
// Only backticked tokens count: `raise_routing_exception()`, `app.py`, `Flask`.
export function extractMentions(markdown) {
  const out = new Set();
  const re = /`([^`\n]{1,80})`/g;
  let m;
  while ((m = re.exec(markdown || ""))) {
    let t = m[1].trim();
    t = t.replace(/:\d+(?:-\d+)?$/, ""); // path:line citations
    t = t.replace(/\(\)$/, "");
    t = t.replace(/^self\./, "");
    if (t.includes("/")) t = t.split("/").pop();
    if (/\s/.test(t)) continue;
    if (!/^[A-Za-z_][\w.]*$/.test(t)) continue;
    // Flask.run -> run, but keep file names like app.py intact
    if (t.includes(".") && !/\.(py|js|jsx|ts|tsx)$/.test(t)) t = t.split(".").pop();
    if (t) out.add(t);
  }
  return [...out].slice(0, 40);
}
