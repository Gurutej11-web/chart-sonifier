// Gets a picture of a chart, so the backend can read it. There are three ways,
// tried from best to worst:
//   1. Copy the image or canvas straight from the page.
//   2. Have the service worker download the image. It's allowed to read images
//      from other sites, and it uses the student's own logins.
//   3. Take a screenshot and crop it. This works on anything that's visible.

const MAX_SIDE = 2000; // plenty to read a chart, and keeps uploads small

// The color behind an element, for charts with a see-through background. Without
// this, white text on a dark page would end up white on white.
function backgroundBehind(element) {
  for (let parent = element; parent; parent = parent.parentElement) {
    const color = getComputedStyle(parent).backgroundColor;
    if (color !== "transparent" && !/,\s*0\)$|\/\s*0\)$/.test(color)) return color;
  }
  return "#fff";
}

// Many sites offer the same picture in several sizes. The one on the page can be
// tiny, so this finds the address of the biggest, or null if there's nothing better.
function biggerVersion(image) {
  let best = null;
  let bestSize = 1;
  for (const choice of (image.srcset || "").split(/,\s+/)) {
    const [address, size = "1x"] = choice.trim().split(/\s+/);
    // "2x" means twice as sharp, and "800w" means 800 pixels wide.
    const times = size.endsWith("w")
      ? parseFloat(size) / (image.naturalWidth || 1)
      : parseFloat(size);
    if (address && times > bestSize * 1.2) [best, bestSize] = [address, times];
  }
  const url = best && new URL(best, document.baseURI).href;
  return url && /^https?:/.test(url) && url !== image.currentSrc ? url : null;
}

const downloadPicture = (url) => chrome.runtime.sendMessage({ type: "download-image", url });

// Way 1. Returns null if the browser won't let us read the pixels, which happens
// when an image comes from another site.
function copyPixels(element) {
  const width = element.naturalWidth || element.width;
  const height = element.naturalHeight || element.height;
  if (!width || !height) return null;
  const shrink = Math.min(1, MAX_SIDE / Math.max(width, height));
  const copy = document.createElement("canvas");
  copy.width = Math.round(width * shrink);
  copy.height = Math.round(height * shrink);
  const ctx = copy.getContext("2d", { willReadFrequently: true });
  ctx.fillStyle = backgroundBehind(element);
  ctx.fillRect(0, 0, copy.width, copy.height);
  try {
    ctx.drawImage(element, 0, 0, copy.width, copy.height);
    // Some 3D canvases come out empty. Treat one flat color as a failure.
    const pixels = new Uint32Array(ctx.getImageData(0, 0, copy.width, copy.height).data.buffer);
    if (pixels.every((pixel) => pixel === pixels[0])) return null;
    return copy.toDataURL("image/png");
  } catch {
    return null;
  }
}

// ---- Frames ----
//
// A chart in an <iframe> only knows where it is inside that frame. To crop a
// screenshot we need its place in the whole tab, so ask the page around the frame.
// Our script runs there too, and answers below.

const WHERE_AM_I = "chart-sonifier-where-am-i";

// Where this frame's top left corner is in the tab, and how big the tab's page is.
async function placeInTab() {
  if (window === top) return { left: 0, top: 0, width: innerWidth, height: innerHeight };
  const id = crypto.randomUUID();
  return new Promise((resolve) => {
    const finish = (place) => {
      removeEventListener("message", listen);
      resolve(place);
    };
    const listen = ({ source, data }) => {
      if (source === parent && data?.id === id && data.place) finish(data.place);
    };
    addEventListener("message", listen);
    parent.postMessage({ type: WHERE_AM_I, id }, "*");
    setTimeout(finish, 1000, null); // the page around us didn't answer
  });
}

addEventListener("message", async ({ source, data }) => {
  if (data?.type !== WHERE_AM_I || !source) return;
  const frame = [...document.querySelectorAll("iframe")].find((f) => f.contentWindow === source);
  if (!frame) return;
  const ours = await placeInTab(); // this page could be in a frame too
  if (!ours) return;
  const box = frame.getBoundingClientRect();
  const place = {
    ...ours,
    left: ours.left + box.left + frame.clientLeft, // clientLeft is the border
    top: ours.top + box.top + frame.clientTop,
  };
  source.postMessage({ id: data.id, place }, "*");
});

const nextFrame = () => new Promise((resolve) => requestAnimationFrame(resolve));

// Way 3. Scrolls the chart into view, hides our own buttons so they don't cover
// it, and asks the service worker for a screenshot of that part of the tab.
async function screenshot(element) {
  const before = [scrollX, scrollY];
  const fits = element.getBoundingClientRect().height <= innerHeight;
  element.scrollIntoView({ block: fits ? "center" : "start", behavior: "instant" });
  document.documentElement.classList.add("chart-sonifier-hide");
  try {
    await nextFrame();
    await nextFrame(); // by the second frame the changes are on the screen
    const tab = await placeInTab();
    if (!tab) return { dataUrl: null, cutOff: false };
    const inFrame = element.getBoundingClientRect();
    const box = new DOMRect(
      inFrame.x + tab.left,
      inFrame.y + tab.top,
      inFrame.width,
      inFrame.height,
    );
    const left = Math.max(0, box.left);
    const top = Math.max(0, box.top);
    const dataUrl = await chrome.runtime.sendMessage({
      type: "screenshot",
      left,
      top,
      width: Math.min(tab.width, box.right) - left,
      height: Math.min(tab.height, box.bottom) - top,
      pageWidth: tab.width,
    });
    const cutOff =
      box.left < -1 || box.top < -1 || box.right > tab.width + 1 || box.bottom > tab.height + 1;
    return { dataUrl, cutOff };
  } finally {
    document.documentElement.classList.remove("chart-sonifier-hide");
    scrollTo({ left: before[0], top: before[1], behavior: "instant" });
  }
}

// Returns the chart as a data URL, or a null one if nothing worked. cutOff is true
// if part of the chart didn't fit on the screen, so the student can be told.
async function captureChart(element) {
  if (element.matches("img") && element.naturalWidth < 1000) {
    const bigger = biggerVersion(element);
    const downloaded = bigger && (await downloadPicture(bigger));
    if (downloaded) return { dataUrl: downloaded, cutOff: false };
  }
  if (element.matches("img, canvas")) {
    const copied = copyPixels(element);
    if (copied) return { dataUrl: copied, cutOff: false };
  }
  if (element.matches("img") && /^https?:/.test(element.currentSrc)) {
    const downloaded = await downloadPicture(element.currentSrc);
    if (downloaded) return { dataUrl: downloaded, cutOff: false };
  }
  return screenshot(element);
}
