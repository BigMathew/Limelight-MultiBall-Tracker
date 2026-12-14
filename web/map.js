// Nominal dimensions from BIOBUZZ Arena figures 9-2, 9-3, 9-8 and 9-12.
// https://ftc-resources.firstinspires.org/ftc/game/manual-09
const defaultPose = { x: 24, y: 18, h: 90 };
let pose = { ...defaultPose },
  useFTC = false;
const displayPose = (p) => (useFTC ? toFTC(p) : p);
const fieldPose = (b) => displayPose(projectToField(b, pose));
function waypoint(s) {
  const p = projectToField(s.end, pose);
  const turn = Math.atan2(
    s.end.right - s.start.right,
    s.end.forward - s.start.forward,
  );
  return displayPose({
    ...p,
    h: normalizeDegrees(pose.h - (turn * 180) / Math.PI),
  });
}
function coordinates(p) {
  return "X " + p.x.toFixed(1) + " · Y " + p.y.toFixed(1) + " in";
}
function syncPose() {
  const p = { ...displayPose(pose) };
  for (const id of ["poseX", "poseY"]) {
    const input = $(id);
    input.min = useFTC ? -HALF : 0;
    input.max = useFTC ? HALF : FIELD;
    input.value = +(id === "poseX" ? p.x : p.y).toFixed(6);
  }
  $("heading").value = +p.h.toFixed(6);
  const name = useFTC ? "FTC" : "Pedro";
  $("fieldX").textContent = name + " X (in)";
  $("fieldY").textContent = name + " Y (in)";
  $("poseHelp").textContent =
    "Click the field to position the robot. " +
    (useFTC
      ? "Origin at centre. +X down, +Y right."
      : "Origin at bottom left. +X right, +Y up.") +
    " Heading turns counterclockwise from +X.";
  $("cursor").textContent = "144 × 144 in";
}
function initField() {
  $("ftc").onchange = $("pedro").onchange = () => {
    useFTC = $("ftc").checked;
    syncPose();
    render();
  };
  $("resetPose").onclick = () => {
    pose = { ...defaultPose };
    syncPose();
    render();
  };
  const inputs = ["poseX", "poseY", "heading"].map($);
  for (const input of inputs) {
    input.onchange = () => {
      if (!input.checkValidity()) {
        input.reportValidity();
        syncPose();
        return;
      }
      const p = { ...displayPose(pose) };
      p[input.id === "heading" ? "h" : input.id === "poseX" ? "x" : "y"] =
        input.valueAsNumber;
      p.h = normalizeDegrees(p.h);
      pose = useFTC ? fromFTC(p) : p;
      syncPose();
      render();
    };
  }
  const map = $("map");
  function cursor(event) {
    const rect = map.getBoundingClientRect(),
      { left, top, unit } = layout(rect.width, rect.height);
    return {
      x: (event.clientX - rect.left - left) / unit,
      y: FIELD - (event.clientY - rect.top - top) / unit,
      h: pose.h,
    };
  }
  map.onpointermove = (e) => {
    const p = cursor(e);
    $("cursor").textContent = onField(p)
      ? coordinates(displayPose(p))
      : "144 × 144 in";
  };
  map.onpointerleave = () => {
    $("cursor").textContent = "144 × 144 in";
  };
  map.onclick = (e) => {
    const p = cursor(e);
    if (onField(p)) {
      pose = { x: +p.x.toFixed(2), y: +p.y.toFixed(2), h: pose.h };
      syncPose();
      render();
    }
  };
  syncPose();
}
function layout(w, h) {
  const size = Math.min(w - 62, h - 44);
  return {
    left: (w - size) / 2 + 9,
    top: (h - size) / 2 - 7,
    unit: size / FIELD,
    size,
  };
}
function draw() {
  const canvas = $("map"),
    ctx = canvas.getContext("2d"),
    w = canvas.clientWidth,
    h = canvas.clientHeight,
    dpr = window.devicePixelRatio || 1;
  if (w < 80 || h < 80) return;
  canvas.width = w * dpr;
  canvas.height = h * dpr;
  ctx.scale(dpr, dpr);
  const { left, top, size, unit } = layout(w, h);
  ctx.translate(left, top);
  const muted = getComputedStyle(canvas).getPropertyValue("--muted");
  ctx.font = (size < 350 ? "10" : "12") + "px system-ui";
  ctx.textAlign = "center";
  ctx.textBaseline = "middle";
  ctx.fillStyle = muted;
  for (let i = 0; i <= FIELD; i += 24) {
    ctx.fillText(useFTC ? i - HALF : i, i * unit, size + 15);
    ctx.fillText(useFTC ? i - HALF : FIELD - i, -18, i * unit);
  }
  ctx.fillText(useFTC ? "Y" : "X", size + 17, size + 15);
  ctx.fillText(useFTC ? "X" : "Y", -18, size + 15);
  ctx.scale(unit, unit);
  function path(points, color, width = 1, fill = null, dash = []) {
    ctx.beginPath();
    points.forEach(([x, y], i) => (i ? ctx.lineTo(x, y) : ctx.moveTo(x, y)));
    if (fill) {
      ctx.closePath();
      ctx.fillStyle = fill;
      ctx.fill();
    }
    ctx.lineWidth = width;
    ctx.strokeStyle = color;
    ctx.setLineDash(dash);
    ctx.stroke();
    ctx.setLineDash([]);
  }
  function disk(x, y, r, fill, stroke, width = 0.5) {
    ctx.beginPath();
    ctx.arc(x, y, r, 0, Math.PI * 2);
    ctx.fillStyle = fill;
    ctx.fill();
    ctx.strokeStyle = stroke;
    ctx.lineWidth = width;
    ctx.stroke();
  }
  ctx.fillStyle = "#484c52";
  ctx.fillRect(0, 0, FIELD, FIELD);
  for (let i = 24; i < FIELD; i += 24) {
    path(
      [
        [i, 0],
        [i, 144],
      ],
      "#646970",
      1 / unit,
    );
    path(
      [
        [0, i],
        [144, i],
      ],
      "#646970",
      1 / unit,
    );
  }
  ctx.strokeStyle = "#282c32";
  ctx.lineWidth = 1.2;
  ctx.strokeRect(0, 0, 144, 144);
  // Screen coordinates below run downwards from the upper left.
  for (const color of ["#ff6966", "#6caaff"]) {
    ctx.fillStyle = color;
    ctx.fillRect(0, 142, 23, 2);
    path(
      [
        [0, 24.5],
        [10.5, 24.5],
        [10.5, 46.5],
        [0, 46.5],
      ],
      color,
      1,
      color + "33",
    );
    path(
      [
        [0, 48],
        [0, 96],
      ],
      color,
      1.3,
    );
    ctx.translate(144, 144);
    ctx.rotate(Math.PI);
  }
  for (const [x, y] of [
    [48, 2.4],
    [141.6, 48],
    [96, 141.6],
    [2.4, 96],
  ]) {
    disk(x, y, 2.8, "#e3b759", "#26292e");
    disk(x, y, 1.9, "#292d31", "#ffe1a0");
  }
  // The hive frame is 49.46 by 38.95 in. Cells pivot, so show one static configuration.
  ctx.save();
  ctx.translate(72, 72);
  ctx.strokeStyle = "#24272a";
  ctx.lineWidth = 1;
  ctx.strokeRect(-24.23, -18.975, 48.46, 37.95);
  for (const [x, color, offset] of [
    [-13, "#f47773", -2.7],
    [13, "#77affd", 2.7],
  ]) {
    for (const y of [-13.5, 13.5]) {
      ctx.save();
      ctx.translate(x, y + offset);
      path(
        [
          [-10, -6],
          [0, -8.7],
          [10, -6],
          [10, 6],
          [0, 8.7],
          [-10, 6],
        ],
        "#23252a",
        0.9,
        "#34383f",
      );
      path(
        [
          [-9.6, -5.7],
          [0, -8.3],
          [9.6, -5.7],
          [9.6, 5.7],
          [0, 8.3],
          [-9.6, 5.7],
          [-9.6, -5.7],
        ],
        color,
        0.65,
        color + "30",
      );
      path(
        [
          [-9.5, 0],
          [9.5, 0],
        ],
        color,
        0.5,
      );
      ctx.restore();
    }
  }
  path(
    [
      [-13, 0],
      [13, 0],
    ],
    "#202225",
    3.6,
  );
  path(
    [
      [-12, 0],
      [12, 0],
    ],
    "#f6d169",
    1.8,
  );
  ctx.restore();
  ctx.beginPath();
  ctx.rect(0, 0, FIELD, FIELD);
  ctx.clip();
  function point(local) {
    const p = projectToField(local, pose);
    return [p.x, FIELD - p.y];
  }
  const segments = plan?.segments ?? [],
    r = plan?.robot;
  const outside = balls.filter((b) => !onField(projectToField(b, pose))).length;
  $("outside").textContent = [
    outside
      ? outside +
        (outside === 1
          ? " ball outside the field."
          : " balls outside the field.")
      : "",
    segments.some((s) => !onField(projectToField(s.end, pose)))
      ? "Route leaves the field."
      : "",
  ]
    .filter(Boolean)
    .join(" ");
  if (r)
    for (const { start, end, length, kind } of segments) {
      if (kind !== "Collect" || !length) continue;
      const x = (end.right - start.right) / length,
        y = (end.forward - start.forward) / length;
      const edge = (p, side) =>
        point({
          right: p.right + r.front * x + (side * y * r.width) / 2,
          forward: p.forward + r.front * y - (side * x * r.width) / 2,
        });
      path(
        [edge(start, -1), edge(end, -1), edge(end, 1), edge(start, 1)],
        "#81ddff",
        0.35,
        "#58c4ff38",
      );
    }
  for (const s of segments) {
    const points = [point(s.start), point(s.end)];
    path(points, "#14192299", 3.5 / unit);
    path(points, s.kind === "Collect" ? "white" : "#b0bac7", 2 / unit, null, [
      5 / unit,
      3 / unit,
    ]);
    disk(...points[1], 2.7 / unit, "white", "#252b32", 1 / unit);
  }
  for (const ball of balls) {
    const [x, y] = point(ball),
      active = selected.has(ball.id);
    const radius = Math.max(8 / unit, 2.85);
    disk(
      x,
      y,
      radius,
      active ? "#ffda60" : "#373b42",
      active ? "#382f16" : "white",
      1.3 / unit,
    );
    ctx.fillStyle = active ? "#18191c" : "white";
    ctx.font = "bold " + Math.max(10 / unit, 3.3) + "px system-ui";
    ctx.fillText(ball.id, x, y, radius * 1.6);
  }
  ctx.translate(pose.x, FIELD - pose.y);
  ctx.rotate((-pose.h * Math.PI) / 180);
  const k = Math.max(1, 2.4 / unit);
  ctx.scale(k, k);
  disk(0, 0, 4.6, "#0079bc", "white", 0.52);
  path(
    [
      [2.8, 0],
      [-2, 2.2],
      [-1.1, 0],
      [-2, -2.2],
    ],
    "white",
    0.35,
    "white",
  );
}
