import { vi } from "vitest";

// A 2D context that records what was drawn and never throws.
export function makeCtx() {
  const calls = { fillRect: 0, arcs: 0, strokes: 0, text: [], moveTo: 0 };
  const target = {
    measureText: (t) => ({ width: String(t).length * 6.6 }),
    fillRect: () => { calls.fillRect++; },
    arc: () => { calls.arcs++; },
    stroke: () => { calls.strokes++; },
    moveTo: () => { calls.moveTo++; },
    fillText: (t) => { calls.text.push(t); },
  };
  const ctx = new Proxy(target, {
    get: (t, k) => (k in t ? t[k] : k === "calls" ? calls : () => {}),
    set: () => true,
  });
  return { ctx, calls };
}

export const state = { calls: null };
HTMLCanvasElement.prototype.getContext = function () {
  const { ctx, calls } = makeCtx();
  state.calls = calls;
  return ctx;
};
HTMLCanvasElement.prototype.setPointerCapture = () => {};
HTMLCanvasElement.prototype.releasePointerCapture = () => {};
Element.prototype.getBoundingClientRect = function () {
  return { left: 0, top: 0, width: 900, height: 600, right: 900, bottom: 600, x: 0, y: 0, toJSON() {} };
};
Element.prototype.scrollIntoView = () => {};
globalThis.ResizeObserver = class { constructor(cb){ this.cb = cb; } observe(){ this.cb([]); } disconnect(){} };
window.matchMedia = window.matchMedia || (() => ({ matches: false, addEventListener(){}, removeEventListener(){} }));
globalThis.PointerEvent = globalThis.PointerEvent || globalThis.MouseEvent;

// Manual animation-frame clock: tests decide exactly when a frame runs.
let queue = [];
globalThis.requestAnimationFrame = (cb) => { queue.push(cb); return queue.length; };
globalThis.cancelAnimationFrame = () => {};
window.requestAnimationFrame = globalThis.requestAnimationFrame;
export function stepFrames(n = 1) {
  for (let i = 0; i < n; i++) {
    const run = queue;
    queue = [];
    const t = performance.now();
    for (const cb of run) cb(t);
  }
}
