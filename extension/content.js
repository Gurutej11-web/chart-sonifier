// Runs on every page. Puts a Listen button on each chart, and reads a chart when
// the student picks one.

const buttons = new Map(); // chart element -> its Listen button

function addButton(chart) {
  const button = document.createElement("button");
  button.type = "button";
  button.className = "chart-sonifier-button";
  button.textContent = "Listen";
  markEnglish(button);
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
  return node instanceof Element && Boolean(node.closest("[class^='chart-sonifier-']"));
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

const CUT_OFF = "Part of this chart didn't fit on the screen, so some may be missing.";

let lastRead = null; // the last chart that worked, for "Play it again"
let reading = null; // the chart being read right now

async function listenTo(chart) {
  if (reading === chart && player.chart === chart) return; // already on it
  reading = chart;
  openPlayer(chart);
  tell("Reading chart…");
  playWaiting();
  // Words now and then too, since a screen reader user may have the sound low.
  const reminder = setInterval(() => {
    if (reading === chart && player.chart === chart) speak("Still reading…");
  }, 8000);

  let error = "Couldn't read this chart.";
  let data = null;
  let cutOff = false;
  let picture = "";
  try {
    const capture = await captureChart(chart);
    cutOff = capture.cutOff;
    picture = capture.dataUrl;
    if (capture.dataUrl) {
      const reply = await chrome.runtime.sendMessage({
        type: "read-chart",
        dataUrl: capture.dataUrl,
      });
      if (reply?.summary) data = reply;
      else error = reply?.error || error;
    } else {
      error = "Couldn't get a picture of this chart.";
    }
  } catch {
    // Happens when the extension was updated while this page was open.
    error = "Something went wrong. Reload the page and try again.";
  }
  clearInterval(reminder);

  // The student closed the player or picked another chart while we waited.
  if (reading !== chart || player.chart !== chart) return;
  reading = null;
  stopSound();
  if (data) {
    data.picture = picture;
    lastRead = { at: Date.now(), chart, data, warning: cutOff ? `${CUT_OFF} ` : "" };
    startPlayer(data, lastRead.warning);
  } else {
    tell(`${error} Press Escape to close.`);
  }
}

function noChart(message) {
  openPlayer(null);
  tell(`${message} Press Escape to close.`);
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

chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (message.type === "get-state") {
    reply({ charts: findCharts().length, last: lastRead && wantedSummary(lastRead.data) });
    return;
  }
  reply(true);
  if (message.type === "replay" && lastRead) {
    reading = null;
    openPlayer(lastRead.chart);
    startPlayer(lastRead.data, lastRead.warning);
  }
  if (message.type === "open-data" && lastRead) openData(lastRead.data, lastRead.warning);
  if (message.type === "listen-to-clicked") {
    // If our script was only just added, we missed the click. Go by the address.
    const bySource = [...document.images].find(
      (image) => message.src && image.currentSrc === message.src,
    );
    const chart = lastRightClick || bySource;
    if (chart) listenTo(chart);
    else noChart("There's no chart there.");
  }
  if (message.type === "listen-to-nearest") {
    const chart = bestChart();
    if (chart) listenTo(chart);
    else noChart("No charts found on this page.");
  }
});

scan();
