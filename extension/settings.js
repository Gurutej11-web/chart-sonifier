// The student's settings. Chrome saves them and shares them between every page,
// the popup and the service worker.

const DEFAULT_SETTINGS = {
  speed: 1, // how fast charts play: 2 is twice as fast
  pitchRange: "normal",
  // The browser's voice is the default, so someone trying it without a screen reader
  // hears words straight away. Screen reader users are told to press V, once.
  useBrowserVoice: true,
  voiceSpeed: 1, // for the browser's voice only. Screen readers have their own.
  voiceHintGiven: false,
  shortSummary: false,
  server: "https://chart-sonifier.onrender.com",
};

const settings = { ...DEFAULT_SETTINGS };

const settingsLoaded = chrome.storage.sync
  .get(DEFAULT_SETTINGS)
  .then((saved) => Object.assign(settings, saved));

// Pages that are already open pick up changes straight away.
chrome.storage.onChanged.addListener((changes) => {
  for (const [name, { newValue }] of Object.entries(changes)) {
    if (name in DEFAULT_SETTINGS) settings[name] = newValue ?? DEFAULT_SETTINGS[name];
  }
});

function saveSetting(name, value) {
  settings[name] = value;
  return chrome.storage.sync.set({ [name]: value });
}
