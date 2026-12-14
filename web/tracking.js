// One-to-one association: no old observations are appended as extra balls.
class BallTracker {
  constructor() {
    this.reset();
  }
  reset() {
    this.tracks = [];
    this.nextId = 1;
  }
  update(observations, now, angle, areaPercent, duplicateAngle) {
    const areaGap = (a, b) =>
      (Math.abs(a.area - b.area) /
        Math.max(Math.abs(a.area), Math.abs(b.area), 0.0001)) *
      100;
    const compatible = (a, b, tol) =>
      a.label === b.label &&
      Math.abs(a.tx - b.tx) <= tol &&
      Math.abs(a.ty - b.ty) <= tol &&
      areaGap(a, b) <= areaPercent;
    const unique = [];
    for (const b of [...observations].sort((a, b) => b.area - a.area)) {
      if (
        duplicateAngle > 0 &&
        unique.some((a) => compatible(a, b, duplicateAngle))
      )
        continue;
      unique.push(b);
    }
    this.tracks = this.tracks.filter((t) => now - t.seen <= 800);
    const edges = [];
    unique.forEach((b, i) =>
      this.tracks.forEach((t, j) => {
        if (compatible(b, t.raw, angle))
          edges.push({
            i,
            j,
            cost:
              Math.hypot(b.tx - t.raw.tx, b.ty - t.raw.ty) / angle +
              areaGap(b, t.raw) / Math.max(areaPercent, 1),
          });
      }),
    );
    edges.sort((a, b) => a.cost - b.cost);
    const usedBalls = new Set(),
      usedTracks = new Set(),
      matches = new Map();
    for (const e of edges) {
      if (!usedBalls.has(e.i) && !usedTracks.has(e.j)) {
        usedBalls.add(e.i);
        usedTracks.add(e.j);
        matches.set(e.i, e.j);
      }
    }
    const visible = [];
    unique.forEach((raw, i) => {
      let t = matches.has(i) ? this.tracks[matches.get(i)] : null;
      if (!t) {
        t = {
          id: this.nextId++,
          raw: { ...raw },
          smooth: { ...raw },
          seen: now,
        };
        this.tracks.push(t);
      } else {
        for (const key of [
          "tx",
          "ty",
          "area",
          "forward",
          "right",
          "camera_distance",
        ])
          t.smooth[key] = 0.4 * raw[key] + 0.6 * t.smooth[key];
        t.raw = { ...raw };
        t.seen = now;
      }
      t.smooth.distance = Math.hypot(t.smooth.forward, t.smooth.right);
      visible.push({ ...t.smooth, id: t.id });
    });
    return visible.sort((a, b) => a.id - b.id);
  }
}
function solvePointRoute(points, back) {
  if (!points.length) return null;
  let best = null;
  function visit(left, path, last, len) {
    if (!left.length) {
      const total = len + (back ? Math.hypot(last.forward, last.right) : 0);
      if (!best || total < best.length) best = { order: path, length: total };
      return;
    }
    for (let i = 0; i < left.length; i++) {
      const b = left[i];
      visit(
        left.filter((_, j) => i !== j),
        [...path, b],
        b,
        len + Math.hypot(b.forward - last.forward, b.right - last.right),
      );
    }
  }
  visit(points, [], { forward: 0, right: 0 }, 0);
  return best;
}
// Test coverage against a finite swept intake segment, not an infinite line.
function sweptPickup(ball, start, end, robot) {
  const dx = end.right - start.right,
    dy = end.forward - start.forward,
    L = Math.hypot(dx, dy);
  if (L < 1e-8) return false;
  const ux = dx / L,
    uy = dy / L,
    rx = ball.right - start.right,
    fy = ball.forward - start.forward;
  const along = rx * ux + fy * uy,
    across = Math.abs(rx * uy - fy * ux);
  return (
    across <= robot.width / 2 - robot.radius - robot.margin + 1e-7 &&
    along >= robot.front - 1e-7 &&
    along <= L + robot.front - robot.radius - robot.overrun + 1e-7
  );
}
function solveIntakeRoute(points, back, robot) {
  if (!points.length) return null;
  const half = robot.width / 2 - robot.radius - robot.margin;
  if (half < 0)
    throw Error(
      "Intake opening is too narrow for the ball diameter plus both edge clearances.",
    );
  const origin = { right: 0, forward: 0 },
    full = (1 << points.length) - 1;
  let beam = [{ pos: origin, mask: 0, length: 0, segments: [], order: [] }],
    best = null;
  // Every expansion collects at least one new ball; at most n pickup legs.
  for (let depth = 0; depth < points.length && beam.length; depth++) {
    const next = [];
    for (const state of beam) {
      const remaining = full ^ state.mask;
      for (let subset = remaining; subset; subset = (subset - 1) & remaining) {
        const group = points.filter((_, i) => subset & (1 << i));
        const mid = {
          right: group.reduce((v, b) => v + b.right, 0) / group.length,
          forward: group.reduce((v, b) => v + b.forward, 0) / group.length,
        };
        const base = Math.atan2(
          mid.right - state.pos.right,
          mid.forward - state.pos.forward,
        );
        // Centre approach and angular limits that keep the entire group in the mouth.
        let lo = -Math.PI / 2,
          hi = Math.PI / 2;
        for (const b of group) {
          const dx = b.right - state.pos.right,
            dy = b.forward - state.pos.forward,
            d = Math.hypot(dx, dy);
          let delta = Math.atan2(dx, dy) - base;
          delta = Math.atan2(Math.sin(delta), Math.cos(delta));
          const spread =
            d <= half ? Math.PI / 2 : Math.asin(Math.min(1, half / d));
          lo = Math.max(lo, delta - spread);
          hi = Math.min(hi, delta + spread);
        }
        const angles = [base];
        if (lo <= hi) angles.push(base + lo, base + hi, base + (lo + hi) / 2);
        for (const angle of angles) {
          const ux = Math.sin(angle),
            uy = Math.cos(angle);
          const projection = (b) =>
            (b.right - state.pos.right) * ux +
            (b.forward - state.pos.forward) * uy;
          if (
            group.some(
              (b) =>
                Math.abs(
                  (b.right - state.pos.right) * uy -
                    (b.forward - state.pos.forward) * ux,
                ) >
                half + 1e-7,
            )
          )
            continue;
          // If too close to the front edge, back up first. No pickup is credited while backing up.
          const nearest = Math.min(...group.map(projection));
          const retreat = Math.max(
            0,
            robot.front -
              nearest +
              (nearest < robot.front ? robot.radius + 1 : 0),
          );
          const start = {
            right: state.pos.right - retreat * ux,
            forward: state.pos.forward - retreat * uy,
          };
          const length =
            Math.max(...group.map(projection)) +
            retreat +
            robot.radius +
            robot.overrun -
            robot.front;
          if (length <= 1e-8) continue;
          const end = {
            right: start.right + length * ux,
            forward: start.forward + length * uy,
          };
          const hits = points.filter(
            (b, i) =>
              !(state.mask & (1 << i)) && sweptPickup(b, start, end, robot),
          );
          if (!hits.length) continue;
          let mask = state.mask;
          points.forEach((b, i) => {
            if (hits.includes(b)) mask |= 1 << i;
          });
          hits.sort((a, b) => projection(a) - projection(b));
          const segments = [...state.segments];
          if (retreat > 1e-7)
            segments.push({
              start: state.pos,
              end: start,
              length: retreat,
              hits: [],
              kind: "Reposition",
            });
          segments.push({ start, end, length, hits, kind: "Collect" });
          const candidate = {
            pos: end,
            mask,
            length: state.length + retreat + length,
            segments,
            order: [...state.order, ...hits],
          };
          if (mask === full) {
            if (back) {
              const distance = Math.hypot(end.right, end.forward);
              candidate.length += distance;
              candidate.segments.push({
                start: end,
                end: origin,
                length: distance,
                hits: [],
                kind: "Return",
              });
            }
            if (!best || candidate.length < best.length) best = candidate;
          } else if (!best || candidate.length < best.length)
            next.push(candidate);
        }
      }
    }
    // Bounded candidate search keeps live updates responsive. Deduplicate equivalent states.
    next.sort((a, b) => a.length - b.length);
    const seen = new Set();
    beam = [];
    for (const item of next) {
      const key =
        item.mask +
        ":" +
        item.pos.right.toFixed(2) +
        ":" +
        item.pos.forward.toFixed(2);
      if (!seen.has(key)) {
        seen.add(key);
        beam.push(item);
      }
      if (beam.length >= 96) break;
    }
  }
  return best;
}
