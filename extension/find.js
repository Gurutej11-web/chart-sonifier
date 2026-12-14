// Finds the charts on a page and works out what to call them.

const MIN_WIDTH = 200;
const MIN_HEIGHT = 150;

// Whole words only, so "photograph" and "paragraph" don't count as "graph".
const CHART_WORDS =
  /(^|[^a-z])((bar|line|pie|area|scatter|time)?[ _-]?(charts?|graphs?|plots?)|histogram|scatterplot|infographic|dataviz)([^a-z]|$)/i;

// What we decided about each image, so it isn't measured again on every scan.
const decisions = new WeakMap();

function isBigEnough(element) {
  const box = element.getBoundingClientRect();
  return box.width >= MIN_WIDTH && box.height >= MIN_HEIGHT;
}

function isVisible(element) {
  return element.checkVisibility({ opacityProperty: true, visibilityProperty: true });
}

// The words that describe an image: its labels, caption and file name.
function describingText(element) {
  const ids = (element.getAttribute("aria-labelledby") || "").split(/\s+/);
  const labels = ids.map((id) => id && document.getElementById(id)?.textContent);
  const svgTitle = element.matches("svg")
    ? element.querySelector(":scope > title")?.textContent
    : "";
  const caption = element.closest("figure")?.querySelector("figcaption")?.textContent;
  return [
    element.getAttribute("alt"),
    element.getAttribute("aria-label"),
    ...labels,
    svgTitle,
    element.getAttribute("title"),
    caption,
  ]
    .map((text) => (text || "").replace(/\s+/g, " ").trim())
    .filter(Boolean);
}

function fileName(image) {
  const source = image.currentSrc || image.src || "";
  if (!/^https?:/.test(source)) return "";
  return source.split(/[?#]/)[0].split("/").pop();
}

// Charts are mostly one flat background color plus a few solid ones. Photos have
// thousands of slightly different colors. Returns null if the site's security
// rules stop us from reading the pixels.
function hasChartColors(element) {
  const width = 120;
  const height = 90;
  const canvas = document.createElement("canvas");
  canvas.width = width;
  canvas.height = height;
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  ctx.fillStyle = "#fff"; // see-through charts are usually on a white page
  ctx.fillRect(0, 0, width, height);
  ctx.imageSmoothingEnabled = false; // smoothing would invent in-between colors

  let pixels;
  try {
    ctx.drawImage(element, 0, 0, width, height);
    pixels = ctx.getImageData(0, 0, width, height).data;
  } catch {
    return null;
  }

  const counts = new Map();
  for (let i = 0; i < pixels.length; i += 4) {
    // Round each channel to 16 levels so near-identical colors count together.
    const color = ((pixels[i] >> 4) << 8) | ((pixels[i + 1] >> 4) << 4) | (pixels[i + 2] >> 4);
    counts.set(color, (counts.get(color) || 0) + 1);
  }
  const total = width * height;
  const shares = [...counts.values()].sort((a, b) => b - a).map((n) => n / total);
  const background = shares[0];
  const topFew = shares.slice(0, 8).reduce((sum, share) => sum + share, 0);
  // Above 99.5% it's just a blank box.
  return background > 0.35 && background < 0.995 && topFew > 0.95;
}

function svgHasAxis(svg) {
  // An axis means several text labels with numbers in them. Icons have none.
  const labels = [...svg.querySelectorAll("text")];
  return labels.filter((label) => /\d/.test(label.textContent)).length >= 3;
}

function looksLikeChart(element) {
  if (!isBigEnough(element) || !isVisible(element)) return false;
  const words = describingText(element);

  if (element.matches("svg")) {
    return svgHasAxis(element) || words.some((text) => CHART_WORDS.test(text));
  }
  if (element.matches("img")) {
    if (!element.complete || !element.naturalWidth) return false; // still loading
    words.push(fileName(element));
  }
  if (words.some((text) => CHART_WORDS.test(text))) return true;

  // Images that can't be read and have no chart words are left alone. Putting a
  // button on every photo would be a pain with a screen reader. The right-click
  // menu and the shortcut still work on them.
  const key = element.currentSrc || "";
  const known = decisions.get(element);
  if (known && key && known.key === key) return known.isChart;
  const isChart = hasChartColors(element) === true;
  decisions.set(element, { key, isChart });
  return isChart;
}

// Everything that could be a chart, before checking what it looks like.
function possibleCharts() {
  return [...document.querySelectorAll("img, canvas, svg")].filter(
    (element) => !element.parentElement?.closest("svg, button.chart-sonifier-button"),
  );
}

function findCharts() {
  return possibleCharts().filter(looksLikeChart);
}

// A short name for the Listen button. Alt text like "graph" doesn't help anyone,
// so fall back to the nearest heading above the chart.
function chartName(element) {
  const generic = /^(an? |the )?((bar|line|pie|area|scatter) ?)?(image|picture|figure|chart|graph|plot|img)( image)?\.?$/i;
  const name = describingText(element).find((text) => !generic.test(text));
  if (name) return shorten(name);

  const headings = [...document.querySelectorAll("h1, h2, h3, h4, h5, h6")].filter(
    (heading) =>
      heading.textContent.trim() &&
      heading.compareDocumentPosition(element) & Node.DOCUMENT_POSITION_FOLLOWING,
  );
  const nearest = headings.at(-1);
  return nearest ? `under ${shorten(nearest.textContent.replace(/\s+/g, " ").trim())}` : "";
}

function shorten(text, limit = 100) {
  return text.length <= limit ? text : text.slice(0, limit).replace(/\s+\S*$/, "") + "…";
}
