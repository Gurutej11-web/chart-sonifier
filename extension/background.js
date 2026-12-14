// The service worker. It has the permissions a page script doesn't, so it talks
// to the backend and handles the right-click menu and the keyboard shortcut.

const CONTENT_FILES = ["find.js", "content.js"];

// Send a message to the page. Tabs that were already open when the extension was
// installed don't have our scripts yet, so add them first if nobody answers.
async function sendToPage(tabId, message) {
  try {
    await chrome.tabs.sendMessage(tabId, message);
  } catch {
    try {
      await chrome.scripting.insertCSS({ target: { tabId }, files: ["content.css"] });
      await chrome.scripting.executeScript({ target: { tabId }, files: CONTENT_FILES });
      await chrome.tabs.sendMessage(tabId, message);
    } catch (error) {
      // Chrome doesn't allow extensions on some pages, like the settings page.
      console.warn("Chart Sonifier can't run on this page:", error.message);
    }
  }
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
  if (tab?.id) sendToPage(tab.id, { type: "listen-to-clicked", src: info.srcUrl || "" });
});

chrome.commands.onCommand.addListener((command, tab) => {
  if (command === "listen-to-chart" && tab?.id) {
    sendToPage(tab.id, { type: "listen-to-nearest" });
  }
});
