// Says things out loud, in one of two ways:
//   - With the browser's built-in voice. This is the default, so anyone trying it
//     hears words without setting anything up.
//   - Through the student's own screen reader, by putting text in a "live region"
//     that screen readers watch, so they hear the voice and speed they're used to.
//     Pressing V switches to this.

const liveRegion = document.createElement("div");
liveRegion.className = "chart-sonifier-live";
// "assertive" drops the old message when a new one comes, so holding an arrow key
// doesn't leave a long queue of values to sit through.
liveRegion.setAttribute("aria-live", "assertive");
liveRegion.setAttribute("aria-atomic", "true");
// Our words are English, whatever the page is in. Without this, a screen reader
// would read them with, say, a Spanish voice on a Spanish page.
function markEnglish(element) {
  element.lang = "en";
  element.dir = "ltr";
}
markEnglish(liveRegion);
document.body.append(liveRegion);

const wait = (ms) => new Promise((resolve) => setTimeout(resolve, ms));

// Goes up every time something new is said, so old messages know to give up.
let speechTurn = 0;

function hush() {
  speechTurn += 1;
  speechSynthesis.cancel();
  liveRegion.textContent = "";
}

// Says the text. The promise gives true when it's finished, or false if something
// else was said (or hush was called) before it got to the end.
async function speak(text, delay = 60) {
  hush();
  const turn = speechTurn;
  // Even without a delay, an emptied live region needs a moment. Otherwise the
  // same text twice in a row is only spoken once.
  await wait(delay);
  if (turn !== speechTurn) return false;

  if (settings.useBrowserVoice) {
    await speakWithBrowser(text, turn);
  } else {
    liveRegion.textContent = text;
    // A web page can't tell when a screen reader is done, so estimate it.
    await wait(speakingTime(text));
  }
  return turn === speechTurn;
}

// Around 190 words a minute, which is a typical starting speed. Students who
// listen faster can press Space to skip ahead.
function speakingTime(text) {
  return 400 + (text.split(/\s+/).length / 190) * 60000;
}

async function speakWithBrowser(text, turn) {
  // One sentence at a time, because Chrome can cut off long speech partway. Only
  // splits where a capital letter follows, so "3.5" and "approx. 4" stay whole.
  for (const sentence of text.split(/(?<=[.!?…])\s+(?=[A-Z])/)) {
    if (turn !== speechTurn) return;
    await new Promise((resolve) => {
      const speech = new SpeechSynthesisUtterance(sentence);
      speech.lang = "en-US";
      speech.rate = settings.voiceSpeed;
      speech.onend = resolve;
      speech.onerror = resolve;
      speechSynthesis.speak(speech);
      // Chrome sometimes never reports the end, so don't wait forever.
      setTimeout(resolve, (speakingTime(sentence) / settings.voiceSpeed) * 2 + 2000);
    });
  }
}
