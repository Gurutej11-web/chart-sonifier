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

// Pages can't look inside images from other websites, so the service worker looks
// instead. That downloads the image again, so there are limits: not for JPEGs, which
// are nearly always photos, and only so many for each page.
const MOST_CHECKS = 40;
const CHECKS_AT_ONCE = 4;
const waitingChecks = [];
let checksStarted = 0;
let checksRunning = 0;

function checkLater(image, decision) {
  if (!/^https?:/.test(decision.key) || /\.jpe?g$/i.test(fileName(image))) return;
  waitingChecks.push(decision);
  runChecks();
}

function runChecks() {
  while (waitingChecks.length && checksRunning < CHECKS_AT_ONCE && checksStarted < MOST_CHECKS) {
    const decision = waitingChecks.shift();
    checksStarted += 1;
    checksRunning += 1;
    chrome.runtime
      .sendMessage({ type: "check-colors", url: decision.key })
      .then((isChart) => {
        decision.isChart = isChart === true;
        if (decision.isChart) scanSoon(); // from content.js: adds the Listen button
      })
      .catch(() => {}) // the extension was updated while this page was open
      .finally(() => {
        checksRunning -= 1;
        runChecks();
      });
  }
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

  // Frames are often ads, and an ad can have chart-like colors. In there, only
  // pictures that say they're charts count.
  if (window !== top && element.matches("img")) return false;

  // Putting a button on every photo would be a pain with a screen reader, so when in
  // doubt, leave it out. The right-click menu still works on every image.
  const key = element.currentSrc || "";
  const known = decisions.get(element);
  if (known && key && known.key === key) return known.isChart;
  const decision = { key, isChart: false };
  decisions.set(element, decision);
  try {
    decision.isChart = hasChartColors(element);
  } catch {
    if (element.matches("img")) checkLater(element, decision);
  }
  return decision.isChart;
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

// Right-click and the shortcut let the student choose, so they accept any image
// that isn't tiny, even if it doesn't look like a chart to us.
function canListenTo(element) {
  const box = element.getBoundingClientRect();
  return box.width >= 50 && box.height >= 50 && isVisible(element);
}

// The chart at a spot on the page, even with something transparent on top of it.
function chartAtPoint(x, y) {
  for (const element of document.elementsFromPoint(x, y)) {
    const image = element.closest("svg, img, canvas");
    const outermost = image?.closest("svg") ? outerSvg(image) : image;
    if (outermost && canListenTo(outermost)) return outermost;
  }
  return null;
}

function outerSvg(element) {
  let svg = element.closest("svg");
  while (svg.parentElement?.closest("svg")) svg = svg.parentElement.closest("svg");
  return svg;
}

function visibleArea(element) {
  const box = element.getBoundingClientRect();
  const width = Math.min(box.right, innerWidth) - Math.max(box.left, 0);
  const height = Math.min(box.bottom, innerHeight) - Math.max(box.top, 0);
  return Math.max(0, width) * Math.max(0, height);
}

// What the service worker needs to know to pick between the page and its frames.
function describeFrame() {
  const chart = bestChart();
  return {
    charts: findCharts().length,
    // With the focus inside a frame, the page around it just sees an <iframe>.
    focused: document.hasFocus() && document.activeElement?.tagName !== "IFRAME",
    area: chart ? visibleArea(chart) : 0,
    readAt: lastRead?.at ?? 0, // from content.js
  };
}

// How many steps up the page you have to go from the focus to reach a shared
// parent. Fewer steps means the chart is closer to where the student is.
function stepsFromFocus(chart, focused) {
  let steps = 0;
  for (let parent = focused; parent; parent = parent.parentElement) {
    if (parent.contains(chart)) return steps;
    steps += 1;
  }
  return Infinity;
}

// For the keyboard shortcut: the chart nearest the focus, or else the biggest one
// on screen, or else the first one on the page.
function bestChart() {
  const charts = findCharts();
  const focused = document.activeElement;
  if (focused && focused !== document.body && charts.length) {
    const steps = charts.map((chart) => stepsFromFocus(chart, focused));
    const fewest = Math.min(...steps);
    const nearest = charts.filter((_, i) => steps[i] === fewest);
    // If every chart is equally far away, the focus doesn't tell us anything.
    if (nearest.length === 1) return nearest[0];
  }
  const onScreen = charts.filter((chart) => visibleArea(chart) > 0);
  onScreen.sort((a, b) => visibleArea(b) - visibleArea(a));
  return onScreen[0] || charts[0] || null;
}
