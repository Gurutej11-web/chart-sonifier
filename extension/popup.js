// The panel that opens from the toolbar button: pick a chart, reread the last
// summary, and change settings.

const $ = (id) => document.getElementById(id);

// Goes through the service worker, which adds our scripts to the page if needed.
async function askPage(message) {
  const [tab] = await chrome.tabs.query({ active: true, currentWindow: true });
  return chrome.runtime.sendMessage({ type: "to-page", tabId: tab?.id, message });
}

// ---- Charts on this page ----

async function showPage() {
  const page = await askPage({ type: "get-state" }).catch(() => null);
  if (!page) {
    $("status").textContent = "Chart Sonifier can't run on this page. Try it on a website.";
    return;
  }
  const { charts, last } = page;
  if (charts === 0) {
    $("status").textContent =
      "No charts found. If you know there's one here, right-click it and choose Listen to this chart.";
  } else {
    $("status").textContent = charts === 1 ? "1 chart on this page." : `${charts} charts on this page.`;
    $("listen").disabled = false;
  }
  if (last) {
    $("last").hidden = false;
    $("summary").textContent = last;
  }
}

// Closing the popup gives the keyboard back to the page, where the player is.
async function tellPageAndClose(type) {
  await askPage({ type });
  window.close();
}

$("listen").addEventListener("click", () => tellPageAndClose("listen-to-nearest"));
$("replay").addEventListener("click", () => tellPageAndClose("replay"));
$("open-data").addEventListener("click", () => tellPageAndClose("open-data"));

// ---- Settings ----

const CHOICES = ["speed", "pitchRange", "shortSummary", "useBrowserVoice", "voiceSpeed"];

async function showSettings() {
  await settingsLoaded;
  for (const name of CHOICES) {
    $(name).value = String(settings[name]);
    $(name).addEventListener("change", () => {
      // Menus only hold text, so turn it back into a number or true/false.
      const { value } = $(name);
      const isText = typeof DEFAULT_SETTINGS[name] === "string";
      saveSetting(name, isText ? value : JSON.parse(value));
    });
  }

  $("server").placeholder = DEFAULT_SETTINGS.server;
  if (settings.server !== DEFAULT_SETTINGS.server) $("server").value = settings.server;
  $("server").addEventListener("change", () => {
    const address = $("server").value.trim().replace(/\/+$/, "");
    const valid = !address || /^https?:\/\/[^/]+$/.test(address);
    $("server").setAttribute("aria-invalid", String(!valid));
    $("server-help").textContent = valid
      ? "Saved. Leave it empty to use the normal server."
      : "That should look like https://chart-sonifier.onrender.com";
    if (valid) saveSetting("server", address || DEFAULT_SETTINGS.server);
  });
}

showPage();
showSettings();
