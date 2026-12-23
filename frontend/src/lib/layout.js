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
  if (node.type === "File") return node.id.replace(/^file:/, "");
  return node.id.split(":").slice(2).join(":");
}

/**
 * Runs the force simulation to completion *synchronously* and returns frozen
 * positions. Nothing animates afterwards, so filtering never re-shuffles the
 * layout and nodes can never "run away".
 */
export function computeLayout(data) {
  const nodes = data.nodes.map((n) => ({ id: n.id, label: n.label, type: n.type }));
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
    links.push({ source: s, target: t });
  }

  const sim = forceSimulation(nodes)
    .force(
      "link",
      forceLink(links)
        .id((d) => d.id)
        .distance((l) => (l.source.type === "File" || l.target.type === "File" ? 36 : 22))
        .strength(0.8)
    )
    .force(
      "charge",
      forceManyBody()
        .strength((d) => (d.type === "File" ? -190 : d.type === "Class" ? -70 : -22))
        .distanceMax(420)
    )
    .force("collide", forceCollide((d) => NODE_RADIUS[d.type] + 3))
    .force("x", forceX(0).strength(0.035))
    .force("y", forceY(0).strength(0.035))
    .stop();

  const ticks = Math.ceil(Math.log(sim.alphaMin()) / Math.log(1 - sim.alphaDecay()));
  for (let i = 0; i < ticks; i++) sim.tick();

  const adj = new Map(nodes.map((n) => [n.id, new Set()]));
  const outLinks = [];
  for (const l of links) {
    const s = endId(l.source);
    const t = endId(l.target);
    adj.get(s).add(t);
    adj.get(t).add(s);
    outLinks.push({ s, t });
  }

  return {
    nodes: nodes.map((n) => ({
      id: n.id,
      label: n.label,
      type: n.type,
      x: Number.isFinite(n.x) ? n.x : 0,
      y: Number.isFinite(n.y) ? n.y : 0,
    })),
    links: outLinks,
    adj,
  };
}
