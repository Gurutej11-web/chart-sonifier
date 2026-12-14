// Turns chart data into sound. Higher value = higher pitch, and left to right on
// the chart = left ear to right ear.

const LOWEST_NOTE = 48; // C3, in MIDI note numbers, where 1 is a piano key
const HIGHEST_NOTE = 84; // C6, three octaves up
const SECONDS_PER_POINT = 0.18;
const LONGEST_SERIES = 5; // seconds
const GAP_BETWEEN_SERIES = 0.6;
const FADE = 0.01; // without a tiny fade, notes start and end with a click

// Each series gets its own instrument. The waves aren't equally loud to the ear,
// so the buzzier ones are turned down.
const INSTRUMENTS = [
  { wave: "sine", volume: 0.4 },
  { wave: "triangle", volume: 0.35 },
  { wave: "square", volume: 0.08 },
];

// ---- From data to notes ----

// One scale for the whole chart, so a higher line really does sound higher.
function valueRange(chart) {
  const values = chart.series.flatMap((series) => series.points.map((point) => point.y));
  return { low: Math.min(...values), high: Math.max(...values) };
}

// Whole piano notes rather than exact frequencies, because steps between notes
// are easier to hear.
function noteFor(value, { low, high }) {
  if (high === low) return (LOWEST_NOTE + HIGHEST_NOTE) / 2;
  const share = (value - low) / (high - low);
  return Math.round(LOWEST_NOTE + share * (HIGHEST_NOTE - LOWEST_NOTE));
}

// Every 12 notes doubles the frequency. Note 69 is the A that orchestras tune to.
const frequencyOf = (note) => 440 * 2 ** ((note - 69) / 12);

// How far across the chart each point is: 0 is the left edge and 1 is the right.
// With a number axis, uneven gaps between points are kept.
function positions(chart, seriesIndex) {
  const points = chart.series[seriesIndex].points;
  const all = chart.series.flatMap((series) => series.points.map((point) => point.x));
  const left = Math.min(...all);
  const right = Math.max(...all);
  if (all.every((x) => typeof x === "number") && right > left) {
    return points.map((point) => (point.x - left) / (right - left));
  }
  if (points.length === 1) return [0.5];
  return points.map((_, i) => i / (points.length - 1));
}

// The list of notes for one series: when each plays, how high, and on which side.
function planNotes(chart, seriesIndex) {
  const range = valueRange(chart);
  const points = chart.series[seriesIndex].points;
  const length = Math.min(LONGEST_SERIES, points.length * SECONDS_PER_POINT);
  const noteLength = length / points.length;
  return positions(chart, seriesIndex).map((position, i) => ({
    time: position * (length - noteLength),
    length: noteLength,
    frequency: frequencyOf(noteFor(points[i].y, range)),
    side: position * 2 - 1, // -1 is the left ear, 1 is the right
  }));
}

// ---- From notes to sound ----

function makeVoice(audio, output, instrument) {
  const oscillator = audio.createOscillator();
  oscillator.type = instrument.wave;
  const volume = audio.createGain();
  volume.gain.value = 0;
  const panner = audio.createStereoPanner();
  oscillator.connect(volume).connect(panner).connect(output);
  return { oscillator, volume: volume.gain, side: panner.pan };
}

function playNote(audio, output, instrument, { frequency, side, length }, start) {
  const voice = makeVoice(audio, output, instrument);
  const end = start + Math.max(length, 3 * FADE);
  voice.oscillator.frequency.value = frequency;
  voice.side.value = side;
  voice.volume.setValueAtTime(0, start);
  voice.volume.linearRampToValueAtTime(instrument.volume, start + FADE);
  voice.volume.setValueAtTime(instrument.volume, end - FADE);
  voice.volume.linearRampToValueAtTime(0, end);
  voice.oscillator.start(start);
  voice.oscillator.stop(end);
  return end;
}

// Schedules one whole series and returns the time it ends.
function scheduleSeries(audio, output, chart, seriesIndex, start) {
  const instrument = INSTRUMENTS[seriesIndex % INSTRUMENTS.length];
  let end = start;
  for (const note of planNotes(chart, seriesIndex)) {
    end = Math.max(end, playNote(audio, output, instrument, note, start + note.time));
  }
  return end;
}

// ---- Playing, pausing and stopping ----

let audio = null; // made on first use, because browsers block it before a key press
let playing = null; // what's playing now: { output, end marker, done }

// Gives false if the browser won't allow sound yet. That can happen when the
// student has only used the Alt+Shift+C shortcut and hasn't touched the page.
async function soundReady() {
  audio ??= new AudioContext();
  if (audio.state !== "running") {
    await Promise.race([audio.resume(), new Promise((resolve) => setTimeout(resolve, 400))]);
  }
  return audio.state === "running";
}

function stopSound() {
  if (!playing) return;
  const { output, finish } = playing;
  playing = null;
  if (audio.state === "suspended") {
    output.disconnect();
  } else {
    output.gain.setTargetAtTime(0, audio.currentTime, FADE / 3);
    setTimeout(() => output.disconnect(), 100);
  }
  finish(false);
}

// Runs schedule(output, startTime), which sets up sounds and returns when they end.
// The promise gives true if it played to the end, or false if it was stopped.
async function play(schedule) {
  stopSound();
  if (!(await soundReady())) return false;
  stopSound(); // in case something else started while we waited
  return new Promise((finish) => {
    const output = audio.createGain();
    output.connect(audio.destination);
    const mine = { output, finish };
    playing = mine;
    const end = schedule(output, audio.currentTime + 0.03);
    // A silent timer inside the audio system. Unlike setTimeout, it pauses too.
    const timer = audio.createConstantSource();
    timer.start();
    timer.stop(end);
    timer.onended = () => {
      if (playing !== mine) return;
      playing = null;
      output.disconnect();
      finish(true);
    };
  });
}

const isPlaying = () => Boolean(playing);
const isPaused = () => Boolean(playing) && audio.state === "suspended";
const pauseSound = () => audio.suspend();
const resumeSound = () => audio.resume();

// Plays these series one after another.
function playSeries(chart, seriesIndexes) {
  return play((output, start) => {
    let end = start;
    seriesIndexes.forEach((index, i) => {
      end = scheduleSeries(audio, output, chart, index, end + (i ? GAP_BETWEEN_SERIES : 0));
    });
    return end;
  });
}
