// Draws a chart from its data, so a sighted person can compare it with the original.

const WIDTH = 640;
const HEIGHT = 410;
const EDGE = { left: 72, right: 16, top: 16, bottom: 62 };
const MAX_COLORS = 8; // more than this and people can't tell them apart
const WIDEST_BAR = 24;

const isNumber = (value) => typeof value === "number";
const isYear = (x) => Number.isInteger(x) && x >= 1000 && x <= 2999;

// 42000 -> "42,000", but 2019 stays 2019 when it's on the bottom axis.
const sayX = (x) => (isNumber(x) && !isYear(x) ? x.toLocaleString("en-US") : String(x));
const sayY = (y) => y.toLocaleString("en-US", { maximumSignificantDigits: 12 });

// Every x value on the chart, in order, without repeats.
function allX(chart) {
  const xs = [...new Set(chart.series.flatMap((s) => s.points.map((p) => p.x)))];
  return xs.every(isNumber) ? xs.sort((a, b) => a - b) : xs;
}

// Round numbers that cover low to high in about five steps: 0, 20, 40, 60...
function niceTicks(low, high) {
  if (low === high) {
    const room = Math.abs(low) || 1;
    [low, high] = [low - room, high + room];
  }
  const rough = (high - low) / 5;
  const power = 10 ** Math.floor(Math.log10(rough));
  const step = [1, 2, 5, 10].find((n) => n * power >= rough) * power;
  const ticks = [];
  for (let i = Math.floor(low / step); i <= Math.ceil(high / step); i++) {
    ticks.push(Number((i * step).toPrecision(12))); // avoids 0.30000000000000004
  }
  return ticks;
}

function draw(parent, tag, attributes, text) {
  const node = document.createElementNS("http://www.w3.org/2000/svg", tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  if (text !== undefined) node.textContent = text;
  parent.append(node);
  return node;
}

const shorten = (text, length) => (text.length > length ? `${text.slice(0, length - 1)}…` : text);

// A bar with a rounded end, and a square side where it meets the zero line.
function barShape(x, width, zero, end) {
  const round = Math.min(4, width / 2, Math.abs(end - zero));
  const turn = end < zero ? round : -round;
  return (
    `M${x},${zero}V${end + turn}Q${x},${end} ${x + round},${end}` +
    `H${x + width - round}Q${x + width},${end} ${x + width},${end + turn}V${zero}Z`
  );
}

function redraw(chart) {
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("viewBox", `0 0 ${WIDTH} ${HEIGHT}`);
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "The same chart, drawn from the data table");

  const series = chart.series.slice(0, MAX_COLORS);
  const xs = allX({ series });
  const ys = series.flatMap((s) => s.points.map((p) => p.y));
  const asBars = !["line", "scatter"].includes(chart.chart_type);
  const right = WIDTH - EDGE.right;
  const bottom = HEIGHT - EDGE.bottom;

  // Up the side. Bars have to start at zero, or their lengths would mislead.
  const ticksY = niceTicks(...[Math.min, Math.max].map((f) => f(...ys, ...(asBars ? [0] : []))));
  const lowY = ticksY[0];
  const highY = ticksY.at(-1);
  const toY = (y) => bottom - ((y - lowY) / (highY - lowY)) * (bottom - EDGE.top);
  for (const tick of ticksY) {
    draw(svg, "line", { class: "grid", x1: EDGE.left, x2: right, y1: toY(tick), y2: toY(tick) });
    const place = { x: EDGE.left - 8, y: toY(tick) + 4, "text-anchor": "end" };
    draw(svg, "text", place, sayY(tick));
  }

  // Along the bottom. Numbers keep their real spacing, and words get equal slots.
  const spread = !asBars && xs.length > 1 && xs.every(isNumber);
  const slot = (right - EDGE.left) / xs.length;
  let toX = (x) => EDGE.left + (xs.indexOf(x) + 0.5) * slot;
  let ticksX = xs;
  if (spread) {
    ticksX = niceTicks(xs[0], xs.at(-1));
    const [first, last] = [ticksX[0], ticksX.at(-1)];
    toX = (x) => EDGE.left + 12 + ((x - first) / (last - first)) * (right - EDGE.left - 24);
  }
  const skip = Math.ceil(ticksX.length / 12); // labels would overlap beyond 12
  const longest = Math.max(4, Math.floor(((right - EDGE.left) / Math.min(ticksX.length, 12)) / 7.5));
  ticksX.forEach((tick, i) => {
    if (i % skip) return;
    const label = shorten(sayX(tick), longest);
    draw(svg, "text", { x: toX(tick), y: bottom + 20, "text-anchor": "middle" }, label);
  });

  const zero = Math.min(Math.max(lowY, 0), highY);
  const axisY = asBars ? toY(zero) : bottom;
  draw(svg, "line", { class: "axis", x1: EDGE.left, x2: right, y1: axisY, y2: axisY });
  const middle = (EDGE.left + right) / 2;
  draw(svg, "text", { x: middle, y: HEIGHT - 12, "text-anchor": "middle" }, shorten(chart.x_label, 70));
  const side = { transform: `translate(14 ${(EDGE.top + bottom) / 2}) rotate(-90)`, "text-anchor": "middle" };
  draw(svg, "text", side, shorten(chart.y_label, 46));

  const barWidth = Math.min(WIDEST_BAR, (slot * 0.8) / series.length - 2);
  series.forEach((s, index) => {
    const group = draw(svg, "g", { style: `--color: var(--series-${index})` });
    if (chart.chart_type === "line") {
      const path = s.points.map((p) => `${toX(p.x)},${toY(p.y)}`).join(" ");
      draw(group, "polyline", { class: "line", points: path });
    }
    for (const p of s.points) {
      let mark;
      if (asBars) {
        const left = toX(p.x) + (index - series.length / 2) * (barWidth + 2) + 1;
        const shape = barShape(left, Math.max(barWidth, 1), toY(zero), toY(p.y));
        mark = draw(group, "path", { class: "mark bar", d: shape });
      } else {
        mark = draw(group, "circle", { class: "mark dot", cx: toX(p.x), cy: toY(p.y), r: 5 });
      }
      // Browsers show this when the mouse is over the bar or dot.
      draw(mark, "title", {}, `${s.name ? `${s.name}, ` : ""}${sayX(p.x)}: ${sayY(p.y)} ${chart.y_unit}`);
    }
  });
  return svg;
}
