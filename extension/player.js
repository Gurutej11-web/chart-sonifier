// The chart player: a small panel that takes keyboard focus while the student
// explores a chart.
//
// role="application" matters here. Screen readers normally keep the arrow keys and
// letters for themselves. Inside an application, they pass them through to us.

const HINT =
  "Press Space to play it again, arrow keys to explore, Q to ask a question, H to hear all the keys, and Escape to close.";
const ALL_KEYS =
  "Space plays or pauses. Left and Right move between points. Home and End go to the first and last point. Up and Down switch series. S repeats the summary. Q asks a question. T opens the data as a table. V changes the voice. Escape closes the player.";

const panel = document.createElement("div");
panel.className = "chart-sonifier-panel";
panel.hidden = true;
panel.tabIndex = -1;
markEnglish(panel);
panel.setAttribute("role", "application");
// A visible name, so a teacher or helper looking at the screen knows what this is.
// Screen readers already hear it in the panel's label, so they skip this copy.
const panelName = document.createElement("strong");
panelName.textContent = "Chart Sonifier";
panelName.setAttribute("aria-hidden", "true");
const panelText = document.createElement("p");
const closeButton = document.createElement("button");
closeButton.type = "button";
closeButton.textContent = "Close";
closeButton.setAttribute("aria-label", "Close chart player");
closeButton.addEventListener("click", closePlayer);
panel.append(panelName, panelText, closeButton);
document.body.append(panel);

// On a chart with several series, this means "all of them, one after another".
const ALL = -1;

const player = {
  chart: null, // the element on the page
  data: null, // the backend's answer, once there is one
  returnFocus: null,
  series: ALL, // which series is picked
  summaryNext: false, // whether to read the summary after the tones
  point: -1, // which point the student is on, or -1 before the first step
};
let hintGiven = false;

// How long to hold back the words, so a point's tone is heard before its value.
const TONE_FIRST = 200; // milliseconds

// Show text in the panel and say it. Same promise as speak().
function tell(text, delay) {
  panelText.textContent = text;
  return speak(text, delay);
}

function openPlayer(chart) {
  stopSound();
  closeQuestion();
  if (panel.hidden) {
    const focused = document.activeElement;
    // With nothing focused, going back to the chart keeps the student's place.
    player.returnFocus = focused === document.body ? null : focused;
  }
  // While a pop-up dialog is open, the browser blocks everything outside it, so the
  // player has to go inside the dialog with the chart.
  const home = chart?.closest("dialog:modal") ?? document.body;
  if (panel.parentElement !== home) home.append(panel, liveRegion);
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
  closeQuestion();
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

// A chart the backend has read: a short introduction, then the tones, then the full
// summary. The tones come early so the student hears the shape of the chart within
// a few seconds.
async function startPlayer(data, warning = "") {
  player.data = data;
  player.warning = warning;
  player.series = data.chart.series.length > 1 ? ALL : 0;
  player.point = -1;
  player.summaryNext = true;
  const finished = await tell(voiceHint() + warning + data.intro);
  if (finished && player.data === data) playChart();
}

// The first chart ever, in the browser's voice: tell screen reader users how to switch.
function voiceHint() {
  if (settings.voiceHintGiven || !settings.useBrowserVoice) return "";
  saveSetting("voiceHintGiven", true);
  return "If you use a screen reader, press V to hear me in its voice. ";
}

async function playChart() {
  const { data } = player;
  if (!data) return;
  hush(); // talking over the tones would hide them
  const allowed = await soundReady();
  if (player.data !== data) return; // closed while we waited
  if (allowed) {
    const everything = data.chart.series.map((_, i) => i);
    const selected = player.series === ALL ? everything : [player.series];
    const finished = await playSeries(data.chart, selected);
    if (!finished || player.data !== data) return;
  }
  // The first time through, the summary follows by itself.
  if (player.summaryNext) tellSummary();
  else if (!allowed) tell("Your browser is blocking sound. Press Space to try again.");
}

const wantedSummary = (data) => (settings.shortSummary ? data.short_summary : data.summary);

function tellSummary() {
  player.summaryNext = false;
  const { intro } = player.data;
  const hint = hintGiven ? "" : ` ${HINT}`;
  hintGiven = true;
  tell(wantedSummary(player.data).slice(intro.length).trim() + hint);
}

function playOrPause() {
  if (isPaused()) resumeSound();
  else if (isPlaying()) pauseSound();
  else playChart();
}

// ---- Exploring with the arrow keys ----

function goToPoint(index) {
  if (!player.data) return;
  const { chart, spoken_points: spoken } = player.data;
  if (player.series === ALL) {
    // Stepping needs one series, so start with the first and say which it is.
    player.series = 0;
    player.announceSeries = true;
  }
  const last = chart.series[player.series].points.length - 1;
  const atEdge = index < 0 || index > last;
  player.point = Math.min(Math.max(index, 0), last);

  let text = spoken[player.series][player.point];
  if (player.announceSeries) text = `${seriesName(player.series)}. ${text}`;
  player.announceSeries = false;
  // Pressing past the end repeats the point, so say why nothing moved.
  if (atEdge && last > 0) text += player.point === 0 ? ". First point." : ". Last point.";

  hush();
  playPoint(chart, player.series, player.point);
  tell(text, TONE_FIRST);
}

const step = (by) => goToPoint(player.point < 0 ? (by > 0 ? 0 : -1) : player.point + by);

const seriesName = (index) => player.data.chart.series[index].name || `Series ${index + 1}`;

function switchSeries(by) {
  if (!player.data) return;
  const { chart, spoken_points: spoken } = player.data;
  const count = chart.series.length;
  if (count === 1) {
    tell("This chart has only one series.");
    return;
  }
  const next = Math.min(Math.max(player.series + by, ALL), count - 1);
  const before = Math.max(player.series, 0);
  player.series = next;
  player.announceSeries = false;
  if (next === ALL) {
    stopSound();
    tell(`All ${count} series. Press Space to play them in order.`);
    return;
  }
  const name = `${seriesName(next)}, ${next + 1} of ${count}`;
  if (player.point < 0) {
    stopSound();
    tell(`${name}. Press Space to play it.`);
    return;
  }
  // Stay at the same place along the chart, so it's easy to compare two lines.
  const x = chart.series[before].points[player.point].x;
  const points = chart.series[next].points;
  const same = points.findIndex((point) => point.x === x);
  player.point = same >= 0 ? same : Math.min(player.point, points.length - 1);
  playPoint(chart, next, player.point);
  tell(`${name}. ${spoken[next][player.point]}`, TONE_FIRST);
}

// Shows the data as a table in a new tab, where the screen reader's own table keys
// work. They can't work in here, because the player takes the arrow keys.
async function openData(data, warning) {
  stopSound();
  hush();
  const { chart, summary, picture } = data;
  const message = { type: "open-data", chart, summary, picture, warning };
  const opened = await chrome.runtime.sendMessage(message).catch(() => false);
  if (!opened) tell("Couldn't open the table. Reload the page and try again.");
}

const KEYS = {
  ArrowRight: () => step(1),
  ArrowLeft: () => step(-1),
  Home: () => goToPoint(0),
  End: () => goToPoint(Infinity),
  ArrowDown: () => switchSeries(1),
  ArrowUp: () => switchSeries(-1),
  " ": playOrPause,
  s: () => {
    stopSound();
    if (player.data) tell(player.warning + wantedSummary(player.data));
  },
  v: () => {
    stopSound();
    saveSetting("useBrowserVoice", !settings.useBrowserVoice);
    tell(settings.useBrowserVoice ? "Browser voice on." : "Screen reader voice on.");
  },
  q: () => openQuestion(), // from ask.js, which loads after this file
  t: () => {
    if (player.data) openData(player.data, player.warning);
  },
  h: () => {
    stopSound();
    tell(ALL_KEYS);
  },
  Escape: () => {
    if (questionForm.hidden) return closePlayer();
    closeQuestion();
    tell("Back to the chart.");
  },
};

panel.addEventListener("keydown", (event) => {
  if (event.ctrlKey || event.metaKey || event.altKey) return;
  if (event.target === questionBox && event.key !== "Escape") {
    event.stopPropagation(); // typing, so leave every letter alone
    return;
  }
  const onButton = event.target.closest("button");
  if (onButton && [" ", "Enter"].includes(event.key)) return; // let it be pressed
  const action = KEYS[event.key.length === 1 ? event.key.toLowerCase() : event.key];
  if (!action) return;
  event.preventDefault(); // stops Space and the arrows from scrolling the page
  event.stopPropagation(); // keeps the page's own shortcuts out of it
  // Space only skips ahead to the tones. Any other key means the student is
  // exploring, so don't interrupt them with the summary later.
  if (event.key !== " ") player.summaryNext = false;
  action();
});
