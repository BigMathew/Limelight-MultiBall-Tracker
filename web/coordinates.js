// Canonical field frame: Pedro inches and counterclockwise degrees.
// https://pedropathing.com/docs/pathing/reference/coordinates
const FIELD = 144,
  HALF = FIELD / 2,
  CM_PER_INCH = 2.54;
const normalizeDegrees = (a) => ((a % 360) + 360) % 360;
function fromFTC({ x, y, h }) {
  return { x: y + HALF, y: HALF - x, h: normalizeDegrees(h - 90) };
}
function toFTC({ x, y, h }) {
  return { x: HALF - y, y: x - HALF, h: normalizeDegrees(h + 90) };
}
function projectToField({ forward, right }, pose) {
  const angle = (pose.h * Math.PI) / 180,
    c = Math.cos(angle),
    s = Math.sin(angle);
  return {
    x: pose.x + (forward * c + right * s) / CM_PER_INCH,
    y: pose.y + (forward * s - right * c) / CM_PER_INCH,
    h: pose.h,
  };
}
function onField({ x, y }) {
  return x >= 0 && y >= 0 && x <= FIELD && y <= FIELD;
}
