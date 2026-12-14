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
    const box = element.getBoundingClientRect();
    const left = Math.max(0, box.left);
    const top = Math.max(0, box.top);
    const dataUrl = await chrome.runtime.sendMessage({
      type: "screenshot",
      left,
      top,
      width: Math.min(innerWidth, box.right) - left,
      height: Math.min(innerHeight, box.bottom) - top,
      pageWidth: innerWidth,
    });
    const cutOff =
      box.left < -1 || box.top < -1 || box.right > innerWidth + 1 || box.bottom > innerHeight + 1;
    return { dataUrl, cutOff };
  } finally {
    document.documentElement.classList.remove("chart-sonifier-hide");
    scrollTo({ left: before[0], top: before[1], behavior: "instant" });
  }
}

// Returns the chart as a data URL, or a null one if nothing worked. cutOff is true
// if part of the chart didn't fit on the screen, so the student can be told.
async function captureChart(element) {
  if (element.matches("img, canvas")) {
    const copied = copyPixels(element);
    if (copied) return { dataUrl: copied, cutOff: false };
  }
  if (element.matches("img") && /^https?:/.test(element.currentSrc)) {
    const downloaded = await chrome.runtime.sendMessage({
      type: "download-image",
      url: element.currentSrc,
    });
    if (downloaded) return { dataUrl: downloaded, cutOff: false };
  }
  return screenshot(element);
}
