const $ = (id) => document.getElementById(id);
const setupIds = [
  "host",
  "height",
  "radius",
  "tilt",
  "pipeline",
  "source",
  "class_filter",
  "forward",
  "right",
  "yaw",
  "optical",
  "flip",
];
let setup = {},
  balls = [],
  selected = new Set(),
  frozen = false,
  busy = false,
  generation = 0,
  lastMarker = null,
  lastChange = 0,
  current = null,
  plan = null;
const tracker = new BallTracker();
function tracked(observations) {
  const angle = +$("matchAngle").value,
    area = +$("matchArea").value,
    duplicate = +$("duplicateAngle").value;
  if (
    !Number.isFinite(angle + area + duplicate) ||
    angle <= 0 ||
    area < 0 ||
    area > 100 ||
    duplicate < 0
  )
    throw Error("Invalid matching tolerances.");
  return tracker.update(
    observations,
    performance.now(),
    angle,
    area,
    duplicate,
  );
}
$("resetTracking").onclick = () => {
  tracker.reset();
  if (!frozen) clear("Ball IDs reset; waiting for next frame.");
};
function readSetup() {
  const s = {};
  for (const id of setupIds)
    s[id] = $(id).type === "checkbox" ? $(id).checked : $(id).value;
  return s;
}
function normalizeHost(s) {
  const u = new URL(s.includes("://") ? s : "http://" + s);
  if (!/^[a-zA-Z0-9.-]+$/.test(u.hostname)) throw Error("Invalid hostname");
  return u.hostname;
}
function clear(message) {
  balls = [];
  selected.clear();
  current = null;
  plan = null;
  $("status").textContent = message;
  render();
}
function apply() {
  $("connection").hidden = $("demo").checked;
  try {
    const next = readSetup();
    next.host = $("demo").checked ? next.host : normalizeHost(next.host);
    setup = next;
    generation++;
    tracker.reset();
    frozen = false;
    lastMarker = null;
    lastChange = performance.now();
    hidePreview();
    $("preview").disabled = false;
    $("cameraNote").textContent =
      "Start the stream to see camera video. Freezing detections leaves video running.";
    $("settingsLink").href = "http://" + setup.host + ":5801";
    $("streamLink").href = "http://" + setup.host + ":5800";
    clear("Connecting…");
  } catch (e) {
    generation++;
    frozen = false;
    setup = null;
    hidePreview();
    $("preview").disabled = true;
    $("settingsLink").removeAttribute("href");
    $("streamLink").removeAttribute("href");
    clear("Enter a valid camera address and click Connect.");
  }
}
$("connect").onclick = apply;
$("demo").onchange = $("live").onchange = apply;
$("apply").onclick = () => {
  $("settings").close();
  apply();
};
document
  .querySelectorAll("[data-open]")
  .forEach(
    (button) => (button.onclick = () => $(button.dataset.open).showModal()),
  );
document
  .querySelectorAll("[data-close]")
  .forEach(
    (button) => (button.onclick = () => button.closest("dialog").close()),
  );
function hidePreview() {
  $("video").hidden = true;
  $("showPreview").setAttribute("aria-expanded", "false");
  $("camera").removeAttribute("src");
}
$("stopPreview").onclick = hidePreview;
$("showPreview").onclick = () => {
  if (!$("video").hidden) return hidePreview();
  $("video").hidden = false;
  $("showPreview").setAttribute("aria-expanded", "true");
  $("preview").click();
};
$("preview").onclick = () => {
  if ($("demo").checked) {
    $("cameraNote").textContent =
      "Demo uses simulated detections; no simulated camera video.";
    return;
  }
  $("camera").src = `http://${setup.host}:5800/?t=${Date.now()}`;
  $("cameraNote").textContent =
    "Connecting to MJPEG stream. If blank, use Open stream or Camera settings.";
};
$("camera").onerror = () => {
  $("cameraNote").textContent =
    "Stream could not load. Try Open stream or Camera settings; detection data may still work.";
};
$("freeze").onclick = () => {
  if (!frozen && !balls.length) return;
  frozen = !frozen;
  generation++;
  $("status").textContent = frozen
    ? ($("demo").checked ? "Demo paused" : "Frozen frame · Video stays live") +
      " · Select up to four balls"
    : "Resuming…";
  if (!frozen) {
    lastMarker = null;
    lastChange = performance.now();
  }
  render();
};
async function poll() {
  if (setup && !frozen && !busy) {
    busy = true;
    const gen = generation;
    try {
      const response = await fetch("/api", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ ...setup, demo: $("demo").checked }),
        signal: AbortSignal.timeout(3000),
      });
      const data = await response.json();
      if (gen !== generation) throw Error("Discarded old request");
      if (!response.ok || data.error)
        throw Error(data.error || "HTTP " + response.status);
      const marker = data.frame ?? data.stamp;
      if (marker != null) {
        if (marker !== lastMarker) {
          lastMarker = marker;
          lastChange = performance.now();
        } else if (performance.now() - lastChange > 2000) {
          throw Error("Stale camera frame (>2 seconds). Live route cleared.");
        }
      }
      current = data;
      balls = tracked(data.balls);
      selected = new Set(
        [...balls]
          .sort((a, b) => a.distance - b.distance)
          .slice(0, 4)
          .map((b) => b.id),
      );
      $("status").textContent =
        `${$("demo").checked ? "Demo · Simulated" : "Live"} · Pipeline ${data.pipeline} · ${data.source ?? ""} · Frame ${data.frame ?? "—"} ${marker == null ? "· No freshness marker available. " : ""}${data.warnings.join(" | ")}`;
      render();
    } catch (e) {
      if (gen === generation) clear("No live results: " + e.message);
    } finally {
      busy = false;
    }
  }
  setTimeout(poll, 250);
}
function escapeText(v) {
  return String(v).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
}
function render() {
  $("count").textContent = balls.length;
  $("status").classList.toggle("off", !current);
  $("freeze").disabled = !balls.length;
  $("freeze").querySelector("span").textContent = frozen ? "Resume" : "Freeze";
  $("freeze")
    .querySelector("path")
    .setAttribute("d", frozen ? "M6 4L19 12L6 20Z" : "M8 5V19 M16 5V19");
  $("hint").textContent = !balls.length
    ? "Waiting for detections."
    : frozen
      ? "Select up to four balls for the route."
      : "Freeze detections to change which balls are on the route.";
  const old = $("accuracyBall").value;
  $("rows").innerHTML = balls
    .map(
      (b) =>
        `<tr><td><input type="checkbox" aria-label="Include ball ${b.id}" data-id="${b.id}" ${selected.has(b.id) ? "checked" : ""} ${frozen ? "" : "disabled"}></td><td><b>B${b.id}</b></td><td>${fieldPose(b).x.toFixed(2)}</td><td>${fieldPose(b).y.toFixed(2)}</td><td>${escapeText(b.label || "—")}</td>${[b.tx, b.ty, b.area, b.forward, b.right, b.camera_distance, b.distance].map((n) => `<td>${n.toFixed(1)}</td>`).join("")}</tr>`,
    )
    .join("");
  $("accuracyBall").innerHTML = balls
    .map((b) => `<option value="${b.id}">Ball ${b.id}</option>`)
    .join("");
  if (balls.some((b) => String(b.id) === old)) $("accuracyBall").value = old;
  $("rows")
    .querySelectorAll("input")
    .forEach(
      (el) =>
        (el.onchange = () => {
          const id = +el.dataset.id;
          if (el.checked && selected.size >= 4) {
            el.checked = false;
            alert("Select at most 4 balls.");
            return;
          }
          if (el.checked) selected.add(id);
          else selected.delete(id);
          updatePlan();
        }),
    );
  $("csv").disabled = !balls.length;
  updatePlan();
  accuracy();
}
function robotSettings() {
  const r = {
    width: +$("intakeWidth").value,
    front: +$("intakeFront").value,
    margin: +$("intakeMargin").value,
    overrun: +$("intakeOverrun").value,
    radius: +setup.radius,
  };
  if (
    Object.values(r).some((v) => !Number.isFinite(v) || v < 0) ||
    r.width <= 0 ||
    ["intakeWidth", "intakeFront", "intakeMargin", "intakeOverrun"].some(
      (id) => $(id).value === "",
    )
  )
    throw Error(
      "Enter valid nonnegative robot dimensions; intake width must be positive.",
    );
  return r;
}
function updatePlan() {
  $("legs").textContent = "";
  $("route").textContent = "";
  plan = null;
  try {
    const points = balls.filter((b) => selected.has(b.id)),
      back = $("returnStart").checked;
    if ($("intakeEnabled").checked) {
      const robot = robotSettings();
      plan = solveIntakeRoute(points, back, robot);
      if (plan) plan.robot = robot;
    } else {
      plan = solvePointRoute(points, back);
      if (plan) {
        let start = { right: 0, forward: 0 };
        plan.segments = [];
        for (const b of plan.order) {
          plan.segments.push({
            start,
            end: b,
            length: Math.hypot(
              b.right - start.right,
              b.forward - start.forward,
            ),
            hits: [b],
            kind: "Collect",
          });
          start = b;
        }
        if (back)
          plan.segments.push({
            start,
            end: { right: 0, forward: 0 },
            length: Math.hypot(start.right, start.forward),
            hits: [],
            kind: "Return",
          });
      }
    }
  } catch (e) {
    $("metrics").textContent = e.message;
    draw();
    return;
  }
  if (!plan) {
    $("metrics").textContent = balls.length
      ? "Select one to four balls."
      : "Waiting for detections";
    draw();
    return;
  }
  const d = +$("testDistance").value,
    t = +$("testTime").value,
    p = +$("pickup").value;
  if (
    !Number.isFinite(d + t + p) ||
    d <= 0 ||
    t <= 0 ||
    p < 0 ||
    $("pickup").value === ""
  ) {
    plan.seconds = null;
    $("metrics").textContent =
      "Enter positive test distance/time and a nonnegative pickup delay.";
  } else {
    plan.speed = d / t;
    plan.seconds = plan.length / 100 / plan.speed + p * plan.order.length;
    $("metrics").innerHTML = [
      ["Distance", plan.length / 100, "m"],
      ["Est. time", plan.seconds, "s"],
      ["Speed", plan.speed, "m/s"],
    ]
      .map(
        ([label, n, unit]) =>
          `<div><small>${label}</small><b>${n.toFixed(2)} <small>${unit}</small></b></div>`,
      )
      .join("");
  }
  $("route").innerHTML = plan.segments
    .map(
      (s, i) =>
        `<div class="step"><i>${i + 1}</i><span>${s.hits.length ? s.hits.map((b) => "Ball " + b.id).join(" + ") : s.kind}<small>${coordinates(waypoint(s))}</small></span><small>${(s.length / 100).toFixed(2)} m</small></div>`,
    )
    .join("");
  const list = document.createElement("ol");
  plan.segments.forEach((s, i) => {
    const li = document.createElement("li");
    const wp = waypoint(s);
    li.textContent = `${s.kind} · ${coordinates(wp)} · ${wp.h.toFixed(1)}° · ${(s.length / 100).toFixed(2)} m${s.hits.length ? " · " + s.hits.map((b) => "B" + b.id).join(", ") : ""}`;
    list.appendChild(li);
  });
  $("legs").appendChild(list);
  draw();
}
function accuracy() {
  const b = balls.find((b) => b.id === +$("accuracyBall").value),
    m = +$("measured").value;
  $("error").textContent =
    b && $("measured").value !== "" && Number.isFinite(m) && m >= 0
      ? `Absolute error: ${Math.abs(b.camera_distance - m).toFixed(1)} cm`
      : "";
}
for (const id of [
  "testDistance",
  "testTime",
  "pickup",
  "returnStart",
  "intakeEnabled",
  "intakeWidth",
  "intakeFront",
  "intakeMargin",
  "intakeOverrun",
])
  $(id).oninput = updatePlan;
$("measured").oninput = accuracy;
$("accuracyBall").onchange = accuracy;
window.addEventListener("resize", draw);
$("csv").onclick = () => {
  if (!balls.length) return;
  const cols = [
    "saved_at",
    "mode",
    "pipeline",
    "frame",
    "ball_id",
    "class",
    "tx_deg",
    "ty_deg",
    "area",
    "forward_cm",
    "right_cm",
    "camera_distance_cm",
    "robot_distance_cm",
    "route_order",
    "route_m",
    "estimate_s",
    "speed_m_s",
    "pickup_s",
    "return_to_start",
    "measured_camera_cm",
    "absolute_error_cm",
    "pickup_waypoint",
    "waypoint_forward_cm",
    "waypoint_right_cm",
    "intake_enabled",
    "intake_width_cm",
    "intake_front_cm",
    "edge_clearance_cm",
    "extra_drive_cm",
    ...setupIds,
    "field_system",
    "robot_x_in",
    "robot_y_in",
    "robot_heading_deg",
    "ball_x_in",
    "ball_y_in",
    "waypoint_x_in",
    "waypoint_y_in",
    "waypoint_heading_deg",
  ];
  const time = new Date().toISOString();
  const rows = balls.map((b) => {
    const idx = plan ? plan.order.findIndex((x) => x.id === b.id) : -1;
    const leg = plan
      ? plan.segments.findIndex((s) => s.hits.some((x) => x.id === b.id))
      : -1;
    const end = leg >= 0 ? plan.segments[leg].end : null;
    const wp = end ? waypoint(plan.segments[leg]) : null;
    const robot = displayPose(pose),
      ball = fieldPose(b);
    const m =
      $("measured").value !== "" && +$("accuracyBall").value === b.id
        ? +$("measured").value
        : null;
    return [
      time,
      $("demo").checked ? "demo" : frozen ? "frozen" : "live",
      current.pipeline,
      current.frame,
      b.id,
      b.label,
      b.tx,
      b.ty,
      b.area,
      b.forward,
      b.right,
      b.camera_distance,
      b.distance,
      idx < 0 ? "" : idx + 1,
      plan ? plan.length / 100 : "",
      plan?.seconds ?? "",
      plan?.seconds != null ? plan.speed : "",
      $("pickup").value,
      $("returnStart").checked,
      m ?? "",
      m != null ? Math.abs(b.camera_distance - m) : "",
      leg >= 0 ? leg + 1 : "",
      end?.forward ?? "",
      end?.right ?? "",
      $("intakeEnabled").checked,
      $("intakeWidth").value,
      $("intakeFront").value,
      $("intakeMargin").value,
      $("intakeOverrun").value,
      ...setupIds.map((id) => setup[id]),
      useFTC ? "FTC" : "Pedro",
      robot.x,
      robot.y,
      robot.h,
      ball.x,
      ball.y,
      wp?.x,
      wp?.y,
      wp?.h,
    ];
  });
  const quote = (v) => '"' + String(v ?? "").replace(/"/g, '""') + '"';
  const blob = new Blob(
      [[cols, ...rows].map((row) => row.map(quote).join(",")).join("\r\n")],
      { type: "text/csv" },
    ),
    url = URL.createObjectURL(blob),
    a = document.createElement("a");
  a.href = url;
  a.download = "limelight_balls_" + Date.now() + ".csv";
  a.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
};
initField();
new ResizeObserver(draw).observe($("map"));
apply();
poll();
