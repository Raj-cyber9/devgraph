import { forwardRef, useEffect, useImperativeHandle, useRef } from "react";
import { NODE_RADIUS, parseNodePath } from "../lib/layout";
import { stepNodes } from "../lib/physics";

const MIN_K = 0.12;
const MAX_K = 6;
const LENS_PX = 130; // radius of the cursor lens, in screen pixels
const LENS_PULL = 0.8; // how far (fraction of distance) a node leans toward the cursor
const MAX_LABELS = 110;
const clamp = (v, a, b) => Math.min(b, Math.max(a, v));

function hexToRgba(hex, a) {
  const h = hex.replace("#", "");
  const n = parseInt(h.length === 3 ? h.split("").map((c) => c + c).join("") : h, 16);
  return `rgba(${(n >> 16) & 255}, ${(n >> 8) & 255}, ${n & 255}, ${a})`;
}

// Colours come from the CSS tokens so the canvas always matches the theme.
function readPalette() {
  const cs = getComputedStyle(document.documentElement);
  const v = (name, fallback) => cs.getPropertyValue(name).trim() || fallback;
  return {
    bg: v("--bg", "#1d2021"),
    fg: v("--fg", "#ebdbb2"),
    bright: v("--fg-bright", "#fbf1c7"),
    dim: v("--fg-dim", "#a89984"),
    amber: v("--amber", "#fabd2f"),
    aqua: v("--aqua", "#8ec07c"),
    pink: v("--pink", "#d3869b"),
  };
}

const nodePx = (n, k) => NODE_RADIUS[n.type] * (0.75 + 0.25 * Math.min(k, 3));

function createState() {
  return {
    layout: null,
    nodes: [],
    byId: new Map(),
    adj: new Map(),
    links: [],
    labelMap: new Map(),
    cam: { x: 0, y: 0, k: 1, tx: 0, ty: 0, tk: 1 },
    w: 0,
    h: 0,
    dpr: 1,
    mouse: { x: 0, y: 0, inside: false, down: false, travel: 0, panning: false },
    hover: null,
    selectedId: null,
    matches: new Set(),
    mentions: new Set(),
    visSig: "",
    fx: "magnet",
    awake: true,
    lastEvent: 0,
    needFit: true,
    userMoved: false,
    animating: false,
    reduce: false,
    palette: null,
    tick: 0,
    bgKey: "",
  };
}

function wake(s) {
  s.awake = true;
  s.lastEvent = performance.now();
}

function rebuild(s, layout) {
  s.layout = layout;
  s.nodes = layout.nodes.map((n) => ({ ...n, hx: n.x, hy: n.y, vx: 0, vy: 0, visible: true, sx: 0, sy: 0, pr: 0 }));
  s.byId = new Map(s.nodes.map((n) => [n.id, n]));
  s.adj = layout.adj;
  s.links = layout.links.map((l) => [s.byId.get(l.s), s.byId.get(l.t), l.kind]);
  s.labelMap = new Map();
  for (const n of s.nodes) {
    const list = s.labelMap.get(n.label);
    if (list) list.push(n);
    else s.labelMap.set(n.label, [n]);
  }
  s.hover = null;
  s.needFit = true;
  s.userMoved = false;
  s.visSig = "";
}

function computeMatches(s, query) {
  const q = (query || "").trim().toLowerCase();
  s.matches = new Set();
  if (!q) return;
  for (const n of s.nodes) if (n.visible && n.label.toLowerCase().includes(q)) s.matches.add(n.id);
}

function computeMentions(s, labels) {
  s.mentions = new Set();
  for (const label of labels || []) {
    const hits = s.labelMap.get(label);
    // names shared by many nodes (like __init__) would light up half the graph
    if (!hits || hits.length > 4) continue;
    for (const n of hits) if (n.visible) s.mentions.add(n.id);
  }
}

function makeInfo(s, n) {
  const neighbors = { File: 0, Class: 0, Function: 0 };
  for (const id of s.adj.get(n.id) || []) {
    const o = s.byId.get(id);
    if (o) neighbors[o.type] += 1;
  }
  return {
    id: n.id,
    label: n.label,
    type: n.type,
    kind: n.kind || null,
    language: n.language || null,
    path: parseNodePath(n),
    neighbors,
  };
}

function fitTo(s, list, animate, maxK = 2.4) {
  if (!list.length || !s.w || !s.h) return;
  let x0 = Infinity, y0 = Infinity, x1 = -Infinity, y1 = -Infinity;
  for (const n of list) {
    x0 = Math.min(x0, n.hx);
    y0 = Math.min(y0, n.hy);
    x1 = Math.max(x1, n.hx);
    y1 = Math.max(y1, n.hy);
  }
  const pad = 70;
  const bw = Math.max(x1 - x0, 40);
  const bh = Math.max(y1 - y0, 40);
  const k = clamp(Math.min(Math.max(s.w - pad * 2, 80) / bw, Math.max(s.h - pad * 2, 80) / bh), MIN_K, maxK);
  const c = s.cam;
  c.tx = (x0 + x1) / 2;
  c.ty = (y0 + y1) / 2;
  c.tk = k;
  if (!animate) {
    c.x = c.tx;
    c.y = c.ty;
    c.k = c.tk;
  }
  wake(s);
}

function detectHover(s) {
  const { cam, mouse, w, h } = s;
  const near = (n) => {
    const sx = (n.x - cam.x) * cam.k + w / 2;
    const sy = (n.y - cam.y) * cam.k + h / 2;
    return { d: Math.hypot(sx - mouse.x, sy - mouse.y), r: nodePx(n, cam.k) + 5 };
  };
  // Hysteresis: stay on the current node while the cursor is still on it, so
  // neighbours drifting toward it can't steal the hover.
  if (s.hover && s.hover.visible) {
    const { d, r } = near(s.hover);
    if (d <= r) return s.hover;
  }
  let best = null;
  let bestD = Infinity;
  for (const n of s.nodes) {
    if (!n.visible) continue;
    const { d, r } = near(n);
    if (d <= r && d < bestD) {
      best = n;
      bestD = d;
    }
  }
  return best;
}

function drawNode(ctx, n, fill, hollow) {
  const x = Math.round(n.sx);
  const y = Math.round(n.sy);
  const r = n.pr;
  ctx.fillStyle = fill;
  if (n.type === "Class") {
    const d = r + 2;
    ctx.beginPath();
    ctx.moveTo(x, y - d);
    ctx.lineTo(x + d, y);
    ctx.lineTo(x, y + d);
    ctx.lineTo(x - d, y);
    ctx.closePath();
    ctx.fill();
  } else {
    ctx.fillRect(x - r, y - r, r * 2, r * 2);
    if (n.type === "File" && r >= 5) {
      ctx.fillStyle = hollow;
      ctx.fillRect(x - r + 3, y - r + 3, r * 2 - 6, r * 2 - 6);
    }
  }
}

function brackets(ctx, x, y, r, len, color) {
  ctx.strokeStyle = color;
  ctx.lineWidth = 2;
  ctx.beginPath();
  for (const [sx, sy] of [[-1, -1], [1, -1], [1, 1], [-1, 1]]) {
    ctx.moveTo(x + sx * r, y + sy * (r - len));
    ctx.lineTo(x + sx * r, y + sy * r);
    ctx.lineTo(x + sx * (r - len), y + sy * r);
  }
  ctx.stroke();
}

function drawLabels(ctx, s, focus, color) {
  const P = s.palette;
  const { w, h, cam, hover } = s;
  const onScreen = (n) => n.visible && n.sx > -40 && n.sx < w + 40 && n.sy > -20 && n.sy < h + 20;
  const cands = [];

  if (hover) {
    cands.push({ n: hover, prio: 0, color: color[hover.type], strong: true });
    for (const id of s.adj.get(hover.id) || []) {
      const n = s.byId.get(id);
      if (n && onScreen(n)) cands.push({ n, prio: 1, color: P.fg });
    }
  } else if (focus) {
    for (const id of focus) {
      const n = s.byId.get(id);
      if (!n || !onScreen(n)) continue;
      const hot = s.mentions.has(id) || s.matches.has(id);
      cands.push({ n, prio: hot ? 0 : 1, color: hot ? P.bright : P.fg, strong: hot });
    }
  } else {
    for (const n of s.nodes) {
      if (!onScreen(n)) continue;
      if (n.type === "File" && cam.k < 0.5) continue;
      if (n.type === "Class" && cam.k < 1.1) continue;
      if (n.type === "Function" && cam.k < 2.0) continue;
      const rank = n.type === "File" ? 0 : n.type === "Class" ? 1 : 2;
      cands.push({ n, prio: 2 + rank, deg: s.adj.get(n.id).size, color: P.dim });
    }
  }

  cands.sort((a, b) => a.prio - b.prio || (b.deg || 0) - (a.deg || 0));

  ctx.font = '500 11px "JetBrains Mono", ui-monospace, Consolas, monospace';
  ctx.textBaseline = "top";
  ctx.textAlign = "center";
  const rects = [];
  let drawn = 0;
  for (const c of cands) {
    if (drawn >= MAX_LABELS) break;
    const text = c.n.label.length > 30 ? `${c.n.label.slice(0, 29)}…` : c.n.label;
    const tw = ctx.measureText(text).width;
    const bw = tw + 8;
    const bh = 16;
    const bx = c.n.sx - bw / 2;
    const by = c.n.sy + c.n.pr + 4;
    if (c.prio > 0 && rects.some((r) => bx < r[0] + r[2] && bx + bw > r[0] && by < r[1] + r[3] && by + bh > r[1])) continue;
    rects.push([bx, by, bw, bh]);
    ctx.globalAlpha = 0.94;
    ctx.fillStyle = P.bg;
    ctx.fillRect(bx, by, bw, bh);
    if (c.strong) {
      ctx.globalAlpha = 1;
      ctx.strokeStyle = c.color;
      ctx.lineWidth = 1;
      ctx.strokeRect(bx + 0.5, by + 0.5, bw - 1, bh - 1);
    }
    ctx.globalAlpha = 1;
    ctx.fillStyle = c.color;
    ctx.fillText(text, c.n.sx, by + 2);
    drawn += 1;
  }
  ctx.globalAlpha = 1;
}

function draw(ctx, s, now) {
  const { w, h, cam, hover } = s;
  const P = s.palette;
  const color = { File: P.amber, Class: P.aqua, Function: P.pink };
  const pulse = s.reduce ? 0 : Math.sin(now / 260);

  ctx.setTransform(s.dpr, 0, 0, s.dpr, 0, 0);
  ctx.clearRect(0, 0, w, h);

  // What is "in focus" decides what stays bright and what fades back.
  let focus = null;
  if (hover) {
    focus = new Set(s.adj.get(hover.id));
    focus.add(hover.id);
  } else if (s.matches.size) {
    focus = s.matches;
  } else if (s.mentions.size || s.selectedId) {
    focus = new Set(s.mentions);
    const sel = s.selectedId ? s.byId.get(s.selectedId) : null;
    if (sel) {
      focus.add(sel.id);
      for (const id of s.adj.get(sel.id) || []) focus.add(id);
    }
  }

  for (const n of s.nodes) {
    if (!n.visible) continue;
    n.sx = (n.x - cam.x) * cam.k + w / 2;
    n.sy = (n.y - cam.y) * cam.k + h / 2;
    n.pr = Math.round(nodePx(n, cam.k));
  }

  // links: solid for "contains", dashed for file-to-file imports
  ctx.lineWidth = 1;
  ctx.strokeStyle = hexToRgba(P.dim, focus ? 0.07 : 0.26);
  ctx.beginPath();
  for (const [a, b, kind] of s.links) {
    if (kind === "imports" || !a.visible || !b.visible) continue;
    ctx.moveTo(a.sx, a.sy);
    ctx.lineTo(b.sx, b.sy);
  }
  ctx.stroke();

  ctx.setLineDash([4, 4]);
  ctx.strokeStyle = hexToRgba(P.aqua, focus ? 0.06 : 0.2);
  ctx.beginPath();
  for (const [a, b, kind] of s.links) {
    if (kind !== "imports" || !a.visible || !b.visible) continue;
    ctx.moveTo(a.sx, a.sy);
    ctx.lineTo(b.sx, b.sy);
  }
  ctx.stroke();
  ctx.setLineDash([]);

  if (focus) {
    ctx.lineWidth = 2;
    ctx.strokeStyle = hexToRgba(hover ? P.amber : P.aqua, 0.85);
    ctx.beginPath();
    for (const [a, b] of s.links) {
      if (!a.visible || !b.visible) continue;
      const on = hover ? a === hover || b === hover : focus.has(a.id) && focus.has(b.id);
      if (!on) continue;
      ctx.moveTo(a.sx, a.sy);
      ctx.lineTo(b.sx, b.sy);
    }
    ctx.stroke();
  }

  // nodes: faded ones first, bright ones on top
  for (const pass of [0, 1]) {
    for (const n of s.nodes) {
      if (!n.visible) continue;
      if (n.sx < -30 || n.sx > w + 30 || n.sy < -30 || n.sy > h + 30) continue;
      const lit = !focus || focus.has(n.id);
      if ((pass === 1) !== lit) continue;
      ctx.globalAlpha = lit ? 1 : 0.16;
      drawNode(ctx, n, color[n.type], P.bg);
    }
  }
  ctx.globalAlpha = 1;

  // reticles: hover (amber), selected (bright, pulsing), mentioned (aqua, pulsing)
  if (hover) brackets(ctx, Math.round(hover.sx), Math.round(hover.sy), hover.pr + 6, 5, P.amber);
  const sel = s.selectedId ? s.byId.get(s.selectedId) : null;
  if (sel && sel.visible) brackets(ctx, Math.round(sel.sx), Math.round(sel.sy), sel.pr + 7 + pulse * 1.5, 6, P.bright);
  for (const id of s.mentions) {
    const n = s.byId.get(id);
    if (n && n.visible) brackets(ctx, Math.round(n.sx), Math.round(n.sy), n.pr + 6 + pulse * 1.5, 5, P.aqua);
  }
  if (!hover && s.matches.size) {
    for (const id of s.matches) {
      const n = s.byId.get(id);
      if (n && n.visible) brackets(ctx, Math.round(n.sx), Math.round(n.sy), n.pr + 5, 4, P.pink);
    }
  }

  drawLabels(ctx, s, focus, color);

  // the lens ring that follows the cursor
  const m = s.mouse;
  if (m.inside && !m.panning && s.fx === "magnet") {
    ctx.setLineDash([3, 5]);
    ctx.lineWidth = 1;
    ctx.strokeStyle = hexToRgba(P.amber, 0.3);
    ctx.beginPath();
    ctx.arc(m.x, m.y, LENS_PX, 0, Math.PI * 2);
    ctx.stroke();
    ctx.setLineDash([]);
  }
}

const GraphCanvas = forwardRef(function GraphCanvas(
  { layout, visible, query, mentionLabels, selectedId, fx, onNodeClick, onBackgroundClick, onHover },
  ref
) {
  const wrapRef = useRef(null);
  const canvasRef = useRef(null);
  const S = useRef(null);
  if (S.current === null) S.current = createState();

  // latest callbacks, readable from the long-lived event handlers
  const cb = useRef({});
  cb.current = { onNodeClick, onBackgroundClick, onHover };

  useImperativeHandle(
    ref,
    () => ({
      fit: () => {
        const s = S.current;
        fitTo(s, s.nodes.filter((n) => n.visible), true);
        s.userMoved = false;
      },
      zoomBy: (f) => {
        const s = S.current;
        s.cam.tk = clamp(s.cam.tk * f, MIN_K, MAX_K);
        s.userMoved = true;
        wake(s);
      },
      focusMatches: () => {
        const s = S.current;
        const list = [...s.matches].map((id) => s.byId.get(id)).filter(Boolean);
        if (!list.length) return;
        fitTo(s, list, true, 2.2);
        s.userMoved = true;
      },
    }),
    []
  );

  // Keep the engine in step with React props.
  useEffect(() => {
    const s = S.current;
    if (s.layout !== layout) {
      rebuild(s, layout);
      cb.current.onHover?.(null);
    }
    for (const n of s.nodes) n.visible = !!visible[n.type];
    s.selectedId = selectedId || null;
    s.fx = fx;
    computeMatches(s, query);
    computeMentions(s, mentionLabels);
    s.animating = !s.reduce && (s.mentions.size > 0 || !!s.selectedId);
    if (s.hover && !s.hover.visible) {
      s.hover = null;
      cb.current.onHover?.(null);
    }
    const sig = `${visible.File}${visible.Class}${visible.Function}`;
    if (sig !== s.visSig) {
      const first = s.visSig === "";
      s.visSig = sig;
      if (!first && !s.userMoved) fitTo(s, s.nodes.filter((n) => n.visible), true);
    }
    wake(s);
  }, [layout, visible, query, mentionLabels, selectedId, fx]);

  // Canvas, events and the render loop live for the lifetime of the component.
  useEffect(() => {
    const s = S.current;
    const canvas = canvasRef.current;
    const wrap = wrapRef.current;
    const ctx = canvas.getContext("2d");
    s.palette = readPalette();
    s.reduce = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches ?? false;
    canvas.style.cursor = "crosshair";

    const resize = () => {
      const r = wrap.getBoundingClientRect();
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      s.w = Math.max(1, Math.floor(r.width));
      s.h = Math.max(1, Math.floor(r.height));
      s.dpr = dpr;
      canvas.width = s.w * dpr;
      canvas.height = s.h * dpr;
      canvas.style.width = `${s.w}px`;
      canvas.style.height = `${s.h}px`;
      if (!s.userMoved) s.needFit = true;
      wake(s);
    };
    const ro = new ResizeObserver(resize);
    ro.observe(wrap);
    resize();
    document.fonts?.ready.then(() => wake(s));

    const pos = (e) => {
      const r = canvas.getBoundingClientRect();
      return [e.clientX - r.left, e.clientY - r.top];
    };

    const applyHover = (n) => {
      if (n === s.hover) return;
      s.hover = n;
      canvas.style.cursor = s.mouse.panning ? "grabbing" : n ? "pointer" : "crosshair";
      cb.current.onHover?.(n ? makeInfo(s, n) : null);
    };

    const onMove = (e) => {
      const [x, y] = pos(e);
      const m = s.mouse;
      m.inside = true;
      if (m.down) {
        const dx = x - m.x;
        const dy = y - m.y;
        m.travel += Math.abs(dx) + Math.abs(dy);
        if (m.travel > 4) {
          if (!m.panning) {
            m.panning = true;
            canvas.style.cursor = "grabbing";
            applyHover(null);
          }
          s.cam.x -= dx / s.cam.k;
          s.cam.y -= dy / s.cam.k;
          s.cam.tx = s.cam.x;
          s.cam.ty = s.cam.y;
          s.userMoved = true;
        }
      }
      m.x = x;
      m.y = y;
      wake(s);
    };

    const onDown = (e) => {
      if (e.button !== 0) return;
      const [x, y] = pos(e);
      const m = s.mouse;
      m.x = x;
      m.y = y;
      m.inside = true;
      m.down = true;
      m.travel = 0;
      m.panning = false;
      applyHover(detectHover(s)); // touch screens never fire a hover first
      try {
        canvas.setPointerCapture(e.pointerId);
      } catch {
        /* pointer capture is optional */
      }
      wake(s);
    };

    const onUp = (e) => {
      const m = s.mouse;
      if (!m.down) return;
      m.down = false;
      const wasPanning = m.panning;
      m.panning = false;
      try {
        canvas.releasePointerCapture(e.pointerId);
      } catch {
        /* ignore */
      }
      canvas.style.cursor = s.hover ? "pointer" : "crosshair";
      if (!wasPanning && m.travel <= 4) {
        if (s.hover) cb.current.onNodeClick?.(makeInfo(s, s.hover));
        else cb.current.onBackgroundClick?.();
      }
      wake(s);
    };

    const onLeave = () => {
      const m = s.mouse;
      if (m.down) return;
      m.inside = false;
      applyHover(null);
      wake(s);
    };

    const onWheel = (e) => {
      e.preventDefault();
      const [x, y] = pos(e);
      const c = s.cam;
      const k2 = clamp(c.k * Math.exp(-e.deltaY * 0.0015), MIN_K, MAX_K);
      const wx = (x - s.w / 2) / c.k + c.x;
      const wy = (y - s.h / 2) / c.k + c.y;
      c.k = c.tk = k2;
      c.x = c.tx = wx - (x - s.w / 2) / k2;
      c.y = c.ty = wy - (y - s.h / 2) / k2;
      s.userMoved = true;
      wake(s);
    };

    const onDbl = () => {
      fitTo(s, s.nodes.filter((n) => n.visible), true);
      s.userMoved = false;
    };

    canvas.addEventListener("pointermove", onMove);
    canvas.addEventListener("pointerdown", onDown);
    canvas.addEventListener("pointerup", onUp);
    canvas.addEventListener("pointercancel", onUp);
    canvas.addEventListener("pointerleave", onLeave);
    canvas.addEventListener("wheel", onWheel, { passive: false });
    canvas.addEventListener("dblclick", onDbl);

    let raf = 0;
    const frame = (now) => {
      raf = requestAnimationFrame(frame);
      if (!s.awake || !s.w || !s.nodes.length) return;

      if (s.needFit) {
        fitTo(s, s.nodes.filter((n) => n.visible), false);
        s.needFit = false;
      }

      const c = s.cam;
      const ddx = c.tx - c.x;
      const ddy = c.ty - c.y;
      const ddk = c.tk - c.k;
      const camBusy = (Math.abs(ddx) + Math.abs(ddy)) * c.k > 0.2 || Math.abs(ddk) > 0.001;
      if (camBusy) {
        c.x += ddx * 0.2;
        c.y += ddy * 0.2;
        c.k += ddk * 0.2;
      } else {
        c.x = c.tx;
        c.y = c.ty;
        c.k = c.tk;
      }

      const m = s.mouse;
      if (m.inside && !m.panning) applyHover(detectHover(s));

      const hv = s.hover;
      const magnet = s.fx === "magnet";
      const energy = stepNodes(s.nodes, {
        active: magnet && m.inside && !m.panning,
        mx: (m.x - s.w / 2) / c.k + c.x,
        my: (m.y - s.h / 2) / c.k + c.y,
        radius: LENS_PX / c.k,
        pull: LENS_PULL,
        spring: 0.1,
        damp: 0.7,
        focusSet: magnet && hv ? s.adj.get(hv.id) : null,
        focusId: hv ? hv.id : null,
        focusX: hv ? hv.x : 0,
        focusY: hv ? hv.y : 0,
        focusPull: 0.16,
      });

      // the dot grid drifts slower than the graph, which gives a sense of depth
      const bx = Math.round(s.w / 2 - c.x * c.k * 0.25);
      const by = Math.round(s.h / 2 - c.y * c.k * 0.25);
      const key = `${bx},${by}`;
      if (key !== s.bgKey) {
        wrap.style.backgroundPosition = `${bx}px ${by}px`;
        s.bgKey = key;
      }

      const idle = !camBusy && energy < 0.05 && now - s.lastEvent > 300;
      const skip = s.animating && idle && (++s.tick & 1) === 1; // pulsing only needs ~30fps
      if (!skip) draw(ctx, s, now);
      if (idle && !s.animating) s.awake = false;
    };
    raf = requestAnimationFrame(frame);

    return () => {
      cancelAnimationFrame(raf);
      ro.disconnect();
      canvas.removeEventListener("pointermove", onMove);
      canvas.removeEventListener("pointerdown", onDown);
      canvas.removeEventListener("pointerup", onUp);
      canvas.removeEventListener("pointercancel", onUp);
      canvas.removeEventListener("pointerleave", onLeave);
      canvas.removeEventListener("wheel", onWheel);
      canvas.removeEventListener("dblclick", onDbl);
    };
  }, []);

  return (
    <div className="canvas-wrap" ref={wrapRef}>
      <canvas ref={canvasRef} aria-label="Interactive graph of the repository" role="img" />
    </div>
  );
});

export default GraphCanvas;
