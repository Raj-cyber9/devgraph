import {
  forceSimulation,
  forceLink,
  forceManyBody,
  forceCollide,
  forceX,
  forceY,
} from "d3-force";

// World-unit radius per node type (drawn size also scales a little with zoom).
export const NODE_RADIUS = { File: 7, Class: 5, Function: 3 };

const endId = (end) => (end !== null && typeof end === "object" ? end.id : end);

// Node ids from the backend look like:
//   file:src/flask/app.py   class:Flask:src/flask/app.py   fn:route:src/flask/app.py
export function parseNodePath(node) {
  if (node.path) return node.path;
  // fallback for ids of the form file:<path> / class:<name>:<path> (demo data)
  if (node.type === "File") return node.id.replace(/^file:/, "");
  return node.id.split(":").slice(2).join(":");
}

/**
 * Runs the force simulation to completion *synchronously* and returns frozen
 * positions. Nothing animates afterwards, so filtering never re-shuffles the
 * layout and nodes can never "run away".
 */
function prepare(data) {
  const nodes = data.nodes.map((n) => ({
    id: n.id, label: n.label, type: n.type, path: n.path, language: n.language, kind: n.kind,
  }));
  const known = new Set(nodes.map((n) => n.id));

  const links = [];
  const seen = new Set();
  for (const l of data.links) {
    const s = endId(l.source);
    const t = endId(l.target);
    if (!known.has(s) || !known.has(t) || s === t) continue;
    const key = s < t ? `${s}|${t}` : `${t}|${s}`;
    if (seen.has(key)) continue;
    seen.add(key);
    links.push({ source: s, target: t, kind: l.kind || "contains" });
  }

  // Big graphs need fewer passes to look good, and each pass costs more.
  const ticks = nodes.length <= 1500 ? 300 : Math.max(110, Math.round((300 * 1500) / nodes.length));

  const sim = forceSimulation(nodes)
    .force(
      "link",
      forceLink(links)
        .id((d) => d.id)
        .distance((l) =>
          l.kind === "imports" ? 70 : l.source.type === "File" || l.target.type === "File" ? 36 : 22
        )
        .strength((l) => (l.kind === "imports" ? 0.15 : 0.8))
    )
    .force(
      "charge",
      forceManyBody()
        .strength((d) => (d.type === "File" ? -190 : d.type === "Class" ? -70 : -22))
        .distanceMax(360)
        .theta(0.95)
    )
    .force("collide", forceCollide((d) => NODE_RADIUS[d.type] + 3))
    .force("x", forceX(0).strength(0.035))
    .force("y", forceY(0).strength(0.035))
    .stop();

  // make the simulation cool down exactly when our tick budget runs out
  sim.alphaDecay(1 - Math.pow(sim.alphaMin(), 1 / ticks));
  return { nodes, links, sim, ticks };
}

function finish({ nodes, links }) {
  const adj = new Map(nodes.map((n) => [n.id, new Set()]));
  const outLinks = [];
  for (const l of links) {
    const s = endId(l.source);
    const t = endId(l.target);
    adj.get(s).add(t);
    adj.get(t).add(s);
    outLinks.push({ s, t, kind: l.kind });
  }
  return {
    nodes: nodes.map((n) => ({
      id: n.id, label: n.label, type: n.type, path: n.path, language: n.language, kind: n.kind,
      x: Number.isFinite(n.x) ? n.x : 0,
      y: Number.isFinite(n.y) ? n.y : 0,
    })),
    links: outLinks,
    adj,
  };
}

/** Synchronous layout. Fine for small graphs and tests. */
export function computeLayout(data) {
  const job = prepare(data);
  for (let i = 0; i < job.ticks; i++) job.sim.tick();
  return finish(job);
}

/**
 * Same result, but the simulation runs in ~12ms slices so the page stays
 * responsive. `control.cancelled = true` aborts (returns null).
 */
export async function computeLayoutAsync(data, { onProgress, control } = {}) {
  const job = prepare(data);
  let i = 0;
  while (i < job.ticks) {
    const start = performance.now();
    while (i < job.ticks && performance.now() - start < 12) {
      job.sim.tick();
      i += 1;
    }
    onProgress?.(i / job.ticks);
    await new Promise((resolve) => setTimeout(resolve, 0));
    if (control?.cancelled) return null;
  }
  return finish(job);
}
