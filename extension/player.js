// The chart player: a small panel that takes keyboard focus while the student
// explores a chart.
//
// role="application" matters here. Screen readers normally keep the arrow keys and
// letters for themselves. Inside an application, they pass them through to us.

const HINT = "Press Space to play it, arrow keys to explore, and Escape to close.";

const panel = document.createElement("div");
panel.className = "chart-sonifier-panel";
panel.hidden = true;
panel.tabIndex = -1;
panel.setAttribute("role", "application");
const panelText = document.createElement("p");
const closeButton = document.createElement("button");
closeButton.type = "button";
closeButton.textContent = "Close";
closeButton.setAttribute("aria-label", "Close chart player");
closeButton.addEventListener("click", closePlayer);
panel.append(panelText, closeButton);
document.body.append(panel);

const player = {
  chart: null, // the element on the page
  data: null, // the backend's answer, once there is one
  returnFocus: null,
};
let hintGiven = false;

// Show text in the panel and say it. Same promise as speak().
function tell(text) {
  panelText.textContent = text;
  return speak(text);
}

function openPlayer(chart) {
  stopSound();
  if (panel.hidden) {
    const focused = document.activeElement;
    // With nothing focused, going back to the chart keeps the student's place.
    player.returnFocus = focused === document.body ? null : focused;
  }
  player.chart = chart;
  player.data = null;
  const name = chart ? chartName(chart) : "";
  panel.setAttribute("aria-label", name ? `Chart player, ${name}` : "Chart player");
  panel.hidden = false;
  panel.focus({ preventScroll: true });
}

function closePlayer() {
  if (panel.hidden) return;
  hush();
  stopSound();
  const focusWasOurs = panel.contains(document.activeElement);
  panel.hidden = true;
  // Don't pull the focus back if the student has already moved somewhere else.
  if (focusWasOurs) {
    const target = player.returnFocus?.isConnected
      ? player.returnFocus
      : buttons.get(player.chart);
    target?.focus({ preventScroll: true });
  }
  player.chart = player.data = player.returnFocus = null;
}

// Start exploring a chart that the backend has read.
async function startPlayer(data, warning = "") {
  player.data = data;
  player.warning = warning;
  const hint = hintGiven ? "" : ` ${HINT}`;
  hintGiven = true;
  const finished = await tell(`${warning}${data.summary}${hint}`);
  // Play it once the summary is done, unless the student did something else first.
  if (finished && player.data === data) playChart();
}

async function playChart() {
  const { data } = player;
  if (!data) return;
  hush(); // talking over the tones would hide them
  if (!(await soundReady())) {
    tell("Press Space to hear the chart.");
    return;
  }
  if (player.data !== data) return; // closed while we waited
  playSeries(
    data.chart,
    data.chart.series.map((_, i) => i),
  );
}

function playOrPause() {
  if (isPaused()) resumeSound();
  else if (isPlaying()) pauseSound();
  else playChart();
}

const KEYS = {
  " ": playOrPause,
  s: () => {
    stopSound();
    if (player.data) tell(player.warning + player.data.summary);
  },
  v: () => {
    stopSound();
    setBrowserVoice(!voiceSettings.useBrowserVoice);
    tell(voiceSettings.useBrowserVoice ? "Browser voice on." : "Screen reader voice on.");
  },
  Escape: closePlayer,
};

panel.addEventListener("keydown", (event) => {
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  const onButton = event.target.closest("button");
  if (onButton && [" ", "Enter"].includes(event.key)) return; // let it be pressed
  const action = KEYS[event.key.length === 1 ? event.key.toLowerCase() : event.key];
  if (!action) return;
  event.preventDefault(); // stops Space and the arrows from scrolling the page
  event.stopPropagation(); // keeps the page's own shortcuts out of it
  action();
});
