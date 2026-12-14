// Turns chart data into sound. Higher value = higher pitch, and left to right on
// the chart = left ear to right ear.

// Lowest and highest notes, as MIDI note numbers, where 1 is one piano key and 12
// is an octave. All three start at C3, because laptops can't play much lower.
const PITCH_RANGES = {
  narrow: [48, 72], // two octaves
  normal: [48, 84], // three
  wide: [48, 96], // four
};
const SECONDS_PER_POINT = 0.18;
const LONGEST_SERIES = 5; // seconds
// Four bars at full speed would be over in under a second, so short charts are
// stretched towards this length, up to a limit for each point.
const SHORTEST_SERIES = 2;
const SLOWEST_POINT = 0.4;
const GAP_BETWEEN_SERIES = 0.6;
const POINT_LENGTH = 0.22;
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
  const [lowest, highest] = PITCH_RANGES[settings.pitchRange] ?? PITCH_RANGES.normal;
  if (high === low) return (lowest + highest) / 2;
  const share = (value - low) / (high - low);
  return Math.round(lowest + share * (highest - lowest));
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

function seriesLength(pointCount) {
  const normal = Math.min(LONGEST_SERIES, pointCount * SECONDS_PER_POINT);
  const stretched = Math.min(SHORTEST_SERIES, pointCount * SLOWEST_POINT);
  return Math.max(normal, stretched) / settings.speed;
}

// The list of notes for one series: when each plays, how high, and on which side.
function planNotes(chart, seriesIndex) {
  const range = valueRange(chart);
  const points = chart.series[seriesIndex].points;
  const length = seriesLength(points.length);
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

// Lines play as one unbroken sound that slides from point to point, so you can
// tell a line from a bar chart just by listening.
function playGlide(audio, output, instrument, notes, start) {
  const voice = makeVoice(audio, output, instrument);
  const first = notes[0];
  const last = notes.at(-1);
  const begin = start + first.time;
  const end = start + last.time + last.length;
  voice.oscillator.frequency.setValueAtTime(first.frequency, begin);
  voice.side.setValueAtTime(first.side, begin);
  for (const note of notes.slice(1)) {
    // Our ears hear pitch in ratios, so an exponential slide sounds even.
    voice.oscillator.frequency.exponentialRampToValueAtTime(note.frequency, start + note.time);
    voice.side.linearRampToValueAtTime(note.side, start + note.time);
  }
  voice.volume.setValueAtTime(0, begin);
  voice.volume.linearRampToValueAtTime(instrument.volume, begin + FADE);
  voice.volume.setValueAtTime(instrument.volume, end - FADE);
  voice.volume.linearRampToValueAtTime(0, end);
  voice.oscillator.start(begin);
  voice.oscillator.stop(end);
  return end;
}

// Soft ticks mark the highest and lowest points: a bright one and a dull one.
const HIGH_TICK = { frequency: 3000, length: 0.03 };
const LOW_TICK = { frequency: 600, length: 0.03 };
const TICK_SOUND = { wave: "square", volume: 0.07 };

function playTicks(audio, output, chart, seriesIndex, notes, start) {
  const values = chart.series[seriesIndex].points.map((point) => point.y);
  const high = values.indexOf(Math.max(...values));
  const low = values.indexOf(Math.min(...values));
  if (values[high] === values[low]) return; // flat, so there's no high or low
  for (const [tick, i] of [[HIGH_TICK, high], [LOW_TICK, low]]) {
    const at = start + notes[i].time;
    playNote(audio, output, TICK_SOUND, { ...tick, side: notes[i].side }, at);
  }
}

// Schedules one whole series and returns the time it ends.
function scheduleSeries(audio, output, chart, seriesIndex, start) {
  const instrument = INSTRUMENTS[seriesIndex % INSTRUMENTS.length];
  const notes = planNotes(chart, seriesIndex);
  playTicks(audio, output, chart, seriesIndex, notes, start);
  if (chart.chart_type === "line" && notes.length > 1) {
    return playGlide(audio, output, instrument, notes, start);
  }
  let end = start;
  for (const note of notes) {
    // A little shorter than its slot, so there's silence between bars.
    const short = { ...note, length: note.length * 0.75 };
    end = Math.max(end, playNote(audio, output, instrument, short, start + note.time));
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

// One point on its own, for stepping through with the arrow keys.
function playPoint(chart, seriesIndex, pointIndex) {
  const note = planNotes(chart, seriesIndex)[pointIndex];
  const instrument = INSTRUMENTS[seriesIndex % INSTRUMENTS.length];
  return play((output, start) =>
    playNote(audio, output, instrument, { ...note, length: POINT_LENGTH }, start),
  );
}

// A short beep that means "the microphone is on, go ahead".
function playBeep() {
  const beep = { frequency: frequencyOf(81), side: 0, length: 0.15 };
  return play((output, start) => playNote(audio, output, INSTRUMENTS[0], beep, start));
}

// A quiet pulse while the chart is being read, so silence never leaves the
// student wondering if anything is happening. The next sound replaces it.
const WAITING_SOUND = { wave: "sine", volume: 0.12 };

function playWaiting() {
  return play((output, start) => {
    let end = start;
    for (let second = 0; second < 90; second += 1.5) {
      const pulse = { frequency: frequencyOf(57), side: 0, length: 0.12 };
      end = playNote(audio, output, WAITING_SOUND, pulse, start + second);
    }
    return end;
  });
}
