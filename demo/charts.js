// Draws the canvas and SVG charts for the demo page by hand, with no library.

const FONT = "sans-serif";
const PLOT = { left: 70, right: 680, top: 50, bottom: 385 };

// Turns a data value into a position between two edges of the plot.
function scale(value, max, from, to) {
  return from + (value / max) * (to - from);
}

function drawPlants() {
  const canvas = document.getElementById("plants");
  const ctx = canvas.getContext("2d");
  ctx.scale(2, 2); // drawn at double size so it stays sharp
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, 700, 450);

  const days = [0, 5, 10, 15, 20, 25];
  const plants = [
    { name: "Sun", color: "#d1495b", heights: [2, 5, 9, 14, 18, 21] },
    { name: "Shade", color: "#00798c", heights: [2, 3, 5, 6, 8, 9] },
  ];
  const x = (day) => scale(day, 25, PLOT.left, PLOT.right);
  const y = (height) => scale(height, 25, PLOT.bottom, PLOT.top);

  ctx.font = `14px ${FONT}`;
  ctx.fillStyle = "#222";
  for (let height = 0; height <= 25; height += 5) {
    ctx.strokeStyle = height === 0 ? "#222" : "#ddd";
    ctx.beginPath();
    ctx.moveTo(PLOT.left, y(height));
    ctx.lineTo(PLOT.right, y(height));
    ctx.stroke();
    ctx.textAlign = "right";
    ctx.fillText(height, PLOT.left - 10, y(height) + 5);
  }
  ctx.textAlign = "center";
  for (const day of days) ctx.fillText(day, x(day), PLOT.bottom + 22);
  ctx.fillText("Day", 375, 435);
  ctx.font = `18px ${FONT}`;
  ctx.fillText("Plant height in sun and shade", 375, 28);
  ctx.font = `14px ${FONT}`;
  ctx.save();
  ctx.translate(22, 217);
  ctx.rotate(-Math.PI / 2);
  ctx.fillText("Height (cm)", 0, 0);
  ctx.restore();

  plants.forEach(({ name, color, heights }, i) => {
    ctx.strokeStyle = ctx.fillStyle = color;
    ctx.lineWidth = 3;
    ctx.beginPath();
    heights.forEach((height, n) => ctx.lineTo(x(days[n]), y(height)));
    ctx.stroke();
    heights.forEach((height, n) => {
      ctx.beginPath();
      ctx.arc(x(days[n]), y(height), 5, 0, 2 * Math.PI);
      ctx.fill();
    });
    ctx.fillRect(95, 62 + i * 24, 14, 14);
    ctx.fillStyle = "#222";
    ctx.textAlign = "left";
    ctx.fillText(name, 117, 74 + i * 24);
  });
}

function drawStudy() {
  const svg = document.getElementById("study");
  const hours = [1, 2, 3, 4, 5, 6, 7, 8];
  const scores = [55, 61, 60, 72, 75, 83, 85, 94];
  const x = (hour) => scale(hour, 9, PLOT.left, PLOT.right);
  const y = (score) => scale(score - 50, 50, PLOT.bottom, PLOT.top);

  const add = (tag, attributes, text = "") => {
    const element = document.createElementNS("http://www.w3.org/2000/svg", tag);
    for (const [name, value] of Object.entries(attributes)) {
      element.setAttribute(name, value);
    }
    element.textContent = text;
    svg.append(element);
  };
  const label = (text, at) =>
    add("text", { "font-family": FONT, "font-size": 14, fill: "#222", ...at }, text);

  for (let score = 50; score <= 100; score += 10) {
    const line = { x1: PLOT.left, x2: PLOT.right, y1: y(score), y2: y(score) };
    add("line", { ...line, stroke: score === 50 ? "#222" : "#ddd" });
    label(score, { x: PLOT.left - 10, y: y(score) + 5, "text-anchor": "end" });
  }
  hours.forEach((hour, i) => {
    add("circle", { cx: x(hour), cy: y(scores[i]), r: 7, fill: "#3d5a80" });
    label(hour, { x: x(hour), y: PLOT.bottom + 22, "text-anchor": "middle" });
  });
  label("Hours studied", { x: 375, y: 435, "text-anchor": "middle" });
  label("Study time and test score", { x: 375, y: 28, "text-anchor": "middle", "font-size": 18 });
  label("Test score (%)", { "text-anchor": "middle", transform: "translate(22 217) rotate(-90)" });
}

// A colorful picture that is not a chart.
function drawSunset() {
  const canvas = document.createElement("canvas");
  canvas.width = 700;
  canvas.height = 300;
  const ctx = canvas.getContext("2d");
  const sky = ctx.createLinearGradient(0, 0, 0, 300);
  sky.addColorStop(0, "#2b2d6e");
  sky.addColorStop(0.5, "#d1495b");
  sky.addColorStop(1, "#f6c667");
  ctx.fillStyle = sky;
  ctx.fillRect(0, 0, 700, 300);
  ctx.fillStyle = "#ffe9a8";
  ctx.beginPath();
  ctx.arc(480, 210, 44, 0, 2 * Math.PI);
  ctx.fill();
  ctx.fillStyle = "#1d1b3a";
  ctx.beginPath();
  ctx.moveTo(0, 300);
  for (let x = 0; x <= 700; x += 10) {
    ctx.lineTo(x, 235 + 25 * Math.sin(x / 60) + 12 * Math.sin(x / 23));
  }
  ctx.lineTo(700, 300);
  ctx.fill();
  document.getElementById("sunset-picture").src = canvas.toDataURL();
}

drawPlants();
drawStudy();
drawSunset();
