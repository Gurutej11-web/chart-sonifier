// Runs on every page. Puts a Listen button on each chart.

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
  return node instanceof Element && node.matches(".chart-sonifier-button");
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

scan();
