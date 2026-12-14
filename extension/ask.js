// Asking a question about the chart, by typing it or by saying it. The backend
// works out the answer from the chart's data.

const questionForm = document.createElement("form");
questionForm.hidden = true;
const questionLabel = document.createElement("label");
questionLabel.textContent = "Your question";
const questionBox = document.createElement("input");
questionBox.type = "text";
questionBox.id = "chart-sonifier-question";
questionBox.maxLength = 300;
questionBox.autocomplete = "off";
questionLabel.htmlFor = questionBox.id;
const askButton = document.createElement("button");
askButton.type = "submit";
askButton.textContent = "Ask";
const speakButton = document.createElement("button");
speakButton.type = "button";
speakButton.textContent = "Speak";
speakButton.setAttribute("aria-label", "Speak your question");
// Speak comes before Ask, because Enter in the box already asks.
questionForm.append(questionLabel, questionBox, speakButton, askButton);
closeButton.before(questionForm);

// Chrome's speech recognition. It isn't in every browser.
const Recognition = globalThis.SpeechRecognition || globalThis.webkitSpeechRecognition;
speakButton.hidden = !Recognition;

let listening = null; // the speech recognizer, while the microphone is on
let questionTurn = 0; // so only the newest question gets answered out loud

function openQuestion() {
  if (!player.data) return;
  stopSound();
  questionForm.hidden = false;
  questionBox.value = "";
  questionBox.focus();
  const orSpeak = Recognition ? " To say it out loud instead, press Tab, then Space." : "";
  tell(`Type a question and press Enter.${orSpeak}`);
}

function closeQuestion() {
  questionTurn += 1;
  listening?.abort();
  listening = null;
  if (questionForm.hidden) return;
  const focusWasInside = questionForm.contains(document.activeElement);
  questionForm.hidden = true;
  if (focusWasInside) panel.focus({ preventScroll: true });
}

async function askQuestion(question, heard = "") {
  const { data } = player;
  if (!data) return;
  closeQuestion();
  const turn = questionTurn;
  hush();
  // Usually the answer is instant, so only speak up if it isn't.
  const slow = setTimeout(() => tell("One moment…"), 1500);
  let reply = null;
  try {
    reply = await chrome.runtime.sendMessage({
      type: "ask",
      chart: data.chart,
      question,
      series: player.series === ALL ? null : player.series,
    });
  } catch {
    reply = { error: "Something went wrong. Reload the page and try again." };
  }
  clearTimeout(slow);
  if (turn !== questionTurn || player.data !== data) return;
  stopSound();
  tell(heard + (reply?.answer || reply?.error || "Couldn't answer that. Try again."));
}

questionForm.addEventListener("submit", (event) => {
  event.preventDefault();
  const question = questionBox.value.trim();
  if (question) askQuestion(question);
  else tell("Type a question first.");
});

// ---- Saying it out loud ----

const MICROPHONE_PROBLEMS = {
  "not-allowed": "The microphone is blocked on this website. You can type your question instead.",
  "service-not-allowed": "Speech recognition is turned off. You can type your question instead.",
  "audio-capture": "No microphone was found. You can type your question instead.",
  "no-speech": "I didn't hear anything. Try again, or type your question.",
  network: "Speech recognition needs the internet. You can type your question instead.",
};

async function listenForQuestion() {
  if (listening) {
    listening.stop(); // pressing the button again means "I'm done"
    return;
  }
  hush(); // or the microphone would hear us
  stopSound();
  const recognizer = new Recognition();
  listening = recognizer;
  recognizer.lang = "en-US";
  let problem = MICROPHONE_PROBLEMS["no-speech"];

  // The first time, Chrome waits for the student to allow the microphone. Say so,
  // because silence would sound like nothing happened.
  const stillOurs = () => listening === recognizer;
  const reminder = setTimeout(() => {
    if (stillOurs()) tell("Waiting for the microphone. If Chrome asks, choose Allow.");
  }, 2500);
  const giveUp = setTimeout(() => {
    if (!stillOurs()) return;
    problem = "The microphone didn't start. You can type your question instead.";
    recognizer.abort();
  }, 30000);
  const started = () => {
    clearTimeout(reminder);
    clearTimeout(giveUp);
  };

  // Chrome asks for permission first, so beep only once it's really listening.
  recognizer.onaudiostart = () => {
    started();
    if (!stillOurs()) return;
    hush();
    panelText.textContent = "Listening…";
    playBeep();
  };
  recognizer.onerror = (event) => {
    if (event.error === "aborted") return; // we stopped it ourselves
    problem = MICROPHONE_PROBLEMS[event.error] ?? "I couldn't hear that. Try typing it instead.";
  };
  recognizer.onresult = (event) => {
    if (!stillOurs()) return;
    const question = event.results[0][0].transcript.trim().slice(0, 300);
    listening = null;
    // Repeat what was heard, so the student knows if it was misheard.
    if (question) askQuestion(question, `You asked: ${question}. `);
  };
  recognizer.onend = () => {
    started();
    if (!stillOurs()) return; // it worked, or the student moved on
    listening = null;
    questionBox.focus();
    tell(problem);
  };
  recognizer.start();
}

speakButton.addEventListener("click", listenForQuestion);
