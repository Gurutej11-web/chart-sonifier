// The service worker. It has the permissions a page script doesn't, so it talks
// to the backend and handles the right-click menu and the keyboard shortcut.

importScripts("settings.js", "colors.js");

const CONTENT_FILES = ["settings.js", "colors.js", "find.js", "capture.js", "speak.js", "sonify.js", "player.js", "ask.js", "content.js"];

// Our scripts run in the page and in every frame inside it. This asks them all what
// they have. Tabs that were already open when the extension was installed don't have
// our scripts yet, so add them first if the page doesn't answer.
async function askFrames(tabId) {
  const ask = async () => {
    const answers = await chrome.scripting.executeScript({
      target: { tabId, allFrames: true },
      func: () => (typeof describeFrame === "function" ? describeFrame() : null),
    });
    return answers.filter((a) => a.result).map((a) => ({ frameId: a.frameId, ...a.result }));
  };
  try {
    const frames = await ask();
    if (frames.length) return frames;
    const target = { tabId, allFrames: true };
    await chrome.scripting.insertCSS({ target, files: ["content.css"] });
    await chrome.scripting.executeScript({ target, files: CONTENT_FILES });
    return await ask();
  } catch (error) {
    // Chrome doesn't allow extensions on some pages, like the settings page.
    console.warn("Chart Sonifier can't run on this page:", error.message);
    return [];
  }
}

// Which frame a message is for. Without frames, it's always the page itself.
function pickFrame(frames, message) {
  if (message.type === "listen-to-nearest") {
    const withCharts = frames.filter((frame) => frame.charts);
    const focused = withCharts.find((frame) => frame.focused);
    return focused ?? withCharts.sort((a, b) => b.area - a.area)[0];
  }
  return [...frames].sort((a, b) => b.readAt - a.readAt)[0]; // the last one listened to
}

async function sendToPage(tabId, message, frameId) {
  const frames = await askFrames(tabId);
  if (!frames.length) return null;
  const frame = frames.find((f) => f.frameId === frameId) ?? pickFrame(frames, message);
  const options = { frameId: frame?.frameId ?? 0 };
  const reply = await chrome.tabs.sendMessage(tabId, message, options).catch(() => null);
  if (message.type !== "get-state" || !reply) return reply;
  return { ...reply, charts: frames.reduce((sum, f) => sum + f.charts, 0) };
}

// ---- Right-click menu and keyboard shortcut ----

chrome.runtime.onInstalled.addListener(() => {
  chrome.contextMenus.create({
    id: "listen-to-chart",
    title: "Listen to this chart",
    // "page" and "link" are here because Chrome doesn't count canvas and SVG
    // charts, or charts inside links, as images.
    contexts: ["image", "page", "link"],
  });
});

chrome.contextMenus.onClicked.addListener((info, tab) => {
  if (!tab?.id) return;
  sendToPage(tab.id, { type: "listen-to-clicked", src: info.srcUrl || "" }, info.frameId);
});

chrome.commands.onCommand.addListener((command, tab) => {
  if (command === "listen-to-chart" && tab?.id) {
    sendToPage(tab.id, { type: "listen-to-nearest" });
  }
});

// ---- Images ----

const READY_TYPES = ["image/png", "image/jpeg", "image/webp"];
const MAX_SIDE = 2000;

async function toDataUrl(blob) {
  const bytes = new Uint8Array(await blob.arrayBuffer());
  let text = "";
  // In pieces, because one huge function call would overflow the stack.
  for (let i = 0; i < bytes.length; i += 0x8000) {
    text += String.fromCharCode(...bytes.subarray(i, i + 0x8000));
  }
  return `data:${blob.type};base64,${btoa(text)}`;
}

// Copy part of a picture into a new PNG, shrinking it if it's very big.
function cropToPng(bitmap, left, top, width, height) {
  const shrink = Math.min(1, MAX_SIDE / Math.max(width, height));
  const canvas = new OffscreenCanvas(
    Math.max(1, Math.round(width * shrink)),
    Math.max(1, Math.round(height * shrink)),
  );
  const ctx = canvas.getContext("2d");
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, canvas.width, canvas.height);
  ctx.drawImage(bitmap, left, top, width, height, 0, 0, canvas.width, canvas.height);
  return canvas.convertToBlob({ type: "image/png" });
}

async function downloadImage(url) {
  const response = await fetch(url, {
    credentials: "include",
    signal: AbortSignal.timeout(15000),
  });
  if (!response.ok) return null;
  const blob = await response.blob();
  if (READY_TYPES.includes(blob.type) && blob.size < 5_000_000) return toDataUrl(blob);
  // Turn other types, like GIF and AVIF, into a PNG. SVG files fail here, and
  // then the page falls back to a screenshot.
  const bitmap = await createImageBitmap(blob);
  return toDataUrl(await cropToPng(bitmap, 0, 0, bitmap.width, bitmap.height));
}

// For images from other websites, which the page can't look inside. The picture is
// only looked at here, never sent anywhere.
async function checkColors(url) {
  const response = await fetch(url, {
    cache: "force-cache",
    credentials: "omit",
    signal: AbortSignal.timeout(15000),
  });
  if (!response.ok) return false;
  return hasChartColors(await createImageBitmap(await response.blob()));
}

// Chrome only allows two screenshots a second, so if one fails, wait and try again.
async function photographTab(windowId) {
  try {
    return await chrome.tabs.captureVisibleTab(windowId, { format: "png" });
  } catch {
    await pause(1);
    return chrome.tabs.captureVisibleTab(windowId, { format: "png" });
  }
}

async function takeScreenshot(tab, { left, top, width, height, pageWidth }) {
  // This photographs whatever tab is showing, so make sure it's still this one.
  const current = await chrome.tabs.get(tab.id);
  if (!current.active || width < 1 || height < 1) return null;
  const shot = await photographTab(current.windowId);
  const bitmap = await createImageBitmap(await (await fetch(shot)).blob());
  // Screens with extra-sharp displays have more pixels than the page thinks.
  const ratio = bitmap.width / pageWidth;
  const crop = [left, top, width, height].map((n) => Math.round(n * ratio));
  return toDataUrl(await cropToPng(bitmap, ...crop));
}

// ---- Talking to the backend ----

const CANT_CONNECT = "Can't reach the chart reader. Check your internet connection and try again.";

// Two things can make an answer slow. Reading a chart can take a while, and a free
// Render server goes to sleep when nobody uses it and needs a minute to wake up.
//
// Chrome can shut down the service worker if one request takes over 30 seconds, so
// give up before that and ask again. The backend keeps reading in the meantime, and
// gives the next try the same answer.
const TRY_SECONDS = 25;
const GIVE_UP_AFTER = 100; // seconds
const WAKING_PAUSE = 4; // seconds between tries while the server wakes up
const TOO_SLOW = "The chart reader is taking too long. Try again in a minute.";

const pause = (seconds) => new Promise((resolve) => setTimeout(resolve, seconds * 1000));

// Sends JSON to the backend and gives back its answer, or { error } with a message
// that's ready to be spoken.
async function askBackend(path, body) {
  await settingsLoaded;
  const giveUpAt = Date.now() + GIVE_UP_AFTER * 1000;
  while (Date.now() < giveUpAt) {
    try {
      const response = await fetch(`${settings.server}${path}`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(body),
        signal: AbortSignal.timeout(TRY_SECONDS * 1000),
      });
      const reply = await response.json().catch(() => null);
      if (response.ok && reply) return reply;
      if (reply?.error) return { error: reply.error };
      // Our backend always answers with JSON or an error message. Anything else is Render's
      // own "waking up" page.
      await pause(WAKING_PAUSE);
    } catch (error) {
      if (error.name !== "TimeoutError") return { error: CANT_CONNECT };
    }
  }
  return { error: TOO_SLOW };
}

// ---- The data page ----

// Opens the table in a new tab. The chart goes through Chrome's session storage,
// which stays in memory and is wiped when the browser closes. Only the newest chart
// is kept, because the space is limited.
async function openDataPage({ chart, summary, picture, warning }, tab) {
  await chrome.storage.session.clear();
  await chrome.storage.session.set({ chart, summary, warning });
  // A huge picture might not fit. The table still works without it.
  await chrome.storage.session.set({ picture }).catch(() => {});
  await chrome.tabs.create({ url: "data.html", openerTabId: tab.id, index: tab.index + 1 });
  return true;
}

const HANDLERS = {
  "check-colors": (message) => checkColors(message.url),
  "download-image": (message) => downloadImage(message.url),
  screenshot: (message, tab) => takeScreenshot(tab, message),
  "open-data": openDataPage,
  "read-chart": (message) => askBackend("/extract", { data_url: message.dataUrl }),
  ask: ({ chart, question, series }) => askBackend("/ask", { chart, question, series }),
};

chrome.runtime.onMessage.addListener((message, sender, reply) => {
  if (message.type === "to-page" && !sender.tab) {
    sendToPage(message.tabId, message.message).then(reply); // from the popup
    return true;
  }
  const handler = HANDLERS[message.type];
  if (!handler || !sender.tab) return false;
  handler(message, sender.tab).then(reply, (error) => {
    console.warn(`${message.type} failed:`, error);
    reply(null);
  });
  return true; // tells Chrome the reply is coming later
});
