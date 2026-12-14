// Runs on every page. Puts a Listen button on each chart, and reads a chart when
// the student picks one.

const buttons = new Map(); // chart element -> its Listen button

function addButton(chart) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "chart-sonifier-button";
  button.textContent = "Listen";
  const name = chartName(chart);
  // The label starts with the visible word, so voice control users can say it.
  button.setAttribute("aria-label", name ? `Listen to chart: ${name}` : "Listen to chart");

  // Right after the chart, so Tab reaches it at the right moment. A button can't
  // go inside a link or another button, and <picture> only allows images.
  button.addEventListener("click", (event) => {
    event.preventDefault();
    event.stopPropagation();
    // Only real clicks count, so a web page can't press the button itself.
    if (event.isTrusted) listenTo(chart);
  });
  const outer = chart.closest("a, button, picture") || chart;
  outer.after(button);
  buttons.set(chart, button);
  placeButton(chart, button);
}

// Put the button in the chart's top-right corner. Measuring where the button is
// now and moving it by the difference works whatever the page's layout is.
function placeButton(chart, button) {
  const target = chart.getBoundingClientRect();
  const now = button.getBoundingClientRect();
  const left = (parseFloat(button.style.left) || 0) + target.right - now.right - 8;
  const top = (parseFloat(button.style.top) || 0) + target.top - now.top + 8;
  button.style.left = `${left}px`;
  button.style.top = `${top}px`;
}

function scan() {
  for (const [chart, button] of buttons) {
    const gone = !chart.isConnected || !button.isConnected;
    if (gone || !isBigEnough(chart) || !isVisible(chart)) {
      button.remove();
      buttons.delete(chart);
    } else {
      placeButton(chart, button);
    }
  }
  for (const chart of findCharts()) {
    if (!buttons.has(chart)) addButton(chart);
  }
}

// Pages change all the time, so wait for things to settle before scanning again.
let scanTimer;
function scanSoon() {
  clearTimeout(scanTimer);
  scanTimer = setTimeout(scan, 300);
}

function isOurs(node) {
  return node instanceof Element && node.matches(".chart-sonifier-button, .chart-sonifier-status");
}

new MutationObserver((changes) => {
  const pageChanged = changes.some(({ target, addedNodes, removedNodes }) => {
    const nodes = [...addedNodes, ...removedNodes];
    return !isOurs(target) && !(nodes.length && nodes.every(isOurs));
  });
  if (pageChanged) scanSoon();
}).observe(document.body, {
  childList: true,
  subtree: true,
  attributes: true,
  attributeFilter: ["src", "srcset", "class", "style", "hidden"],
});
new ResizeObserver(scanSoon).observe(document.body);
// "load" doesn't bubble, but it can be caught on the way down.
document.addEventListener("load", scanSoon, true);

// ---- Reading a chart ----

// A small message box. role="status" makes screen readers speak what's in it.
const status = document.createElement("div");
status.className = "chart-sonifier-status";
status.setAttribute("role", "status");
document.body.append(status);

function say(text) {
  status.textContent = text;
}

let reading = null; // the chart being read right now

async function listenTo(chart) {
  if (reading === chart) return; // already on it
  reading = chart;
  say("Reading chart…");
  let message;
  try {
    const { dataUrl, cutOff } = await captureChart(chart);
    const reply =
      dataUrl && (await chrome.runtime.sendMessage({ type: "read-chart", dataUrl }));
    if (!dataUrl) message = "Couldn't get a picture of this chart.";
    else message = reply?.error || reply?.summary || "Couldn't read this chart.";
    if (cutOff && reply?.summary) {
      message = `Part of this chart didn't fit on the screen, so some may be missing. ${message}`;
    }
  } catch {
    // Happens when the extension was updated while this page was open.
    message = "Something went wrong. Reload the page and try again.";
  }
  if (reading !== chart) return; // the student has moved on to another chart
  reading = null;
  say(message);
}

// Remember where the last right-click was, because Chrome doesn't tell us.
let lastRightClick = null;
document.addEventListener(
  "contextmenu",
  (event) => {
    lastRightClick = chartAtPoint(event.clientX, event.clientY);
  },
  true,
);

chrome.runtime.onMessage.addListener((message) => {
  if (message.type === "listen-to-clicked") {
    // If our script was only just added, we missed the click. Go by the address.
    const bySource = [...document.images].find(
      (image) => message.src && image.currentSrc === message.src,
    );
    const chart = lastRightClick || bySource;
    if (chart) listenTo(chart);
    else say("There's no chart there.");
  }
  if (message.type === "listen-to-nearest") {
    const chart = bestChart();
    if (chart) listenTo(chart);
    else say("No charts found on this page.");
  }
});

scan();
