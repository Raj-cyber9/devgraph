/**
 * One physics step for every visible node.
 *
 * The design rule that keeps this stable: a node's *target* is computed from its
 * fixed "home" position (hx, hy), never from where it currently is. The cursor
 * can only bend the target part of the way toward itself (pull < 1), and a
 * damped spring chases that target. So there is no feedback loop and nodes
 * always settle back to their home position once the cursor leaves.
 *
 * p = {
 *   active, mx, my, radius, pull,          // cursor lens (world units)
 *   spring, damp,                          // spring constants
 *   focusSet, focusId, focusX, focusY, focusPull  // neighbours lean toward hovered node
 * }
 * Returns a rough "energy" value so the caller can go to sleep when settled.
 */
export function stepNodes(nodes, p) {
  let energy = 0;
  for (const n of nodes) {
    if (!n.visible) continue;

    let tx = n.hx;
    let ty = n.hy;

    if (p.active) {
      const dx = p.mx - n.hx;
      const dy = p.my - n.hy;
      const d = Math.hypot(dx, dy);
      if (d < p.radius && d > 0.001) {
        const f = p.pull * Math.pow(1 - d / p.radius, 1.5);
        tx += dx * f;
        ty += dy * f;
      }
    }

    if (p.focusSet && n.id !== p.focusId && p.focusSet.has(n.id)) {
      tx += (p.focusX - tx) * p.focusPull;
      ty += (p.focusY - ty) * p.focusPull;
    }

    n.vx = (n.vx + (tx - n.x) * p.spring) * p.damp;
    n.vy = (n.vy + (ty - n.y) * p.spring) * p.damp;
    n.x += n.vx;
    n.y += n.vy;

    energy += Math.abs(n.vx) + Math.abs(n.vy) + Math.abs(tx - n.x) + Math.abs(ty - n.y);
  }
  return energy;
}
