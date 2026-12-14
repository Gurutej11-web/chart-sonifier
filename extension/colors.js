// Guesses from its colors whether a picture is a chart. Used by the page, and by the
// service worker for images that the page isn't allowed to look inside.

// Charts are mostly one flat background color plus a few solid ones. Photos have
// thousands of slightly different colors. Throws an error if the site's security
// rules stop us from reading the pixels.
function hasChartColors(picture) {
  const width = 120;
  const height = 90;
  const canvas = new OffscreenCanvas(width, height);
  const ctx = canvas.getContext("2d", { willReadFrequently: true });
  ctx.fillStyle = "#fff"; // see-through charts are usually on a white page
  ctx.fillRect(0, 0, width, height);
  ctx.imageSmoothingEnabled = false; // smoothing would invent in-between colors
  ctx.drawImage(picture, 0, 0, width, height);
  const pixels = ctx.getImageData(0, 0, width, height).data;

  const counts = new Map();
  for (let i = 0; i < pixels.length; i += 4) {
    // Round each channel to 16 levels so near-identical colors count together.
    const color = ((pixels[i] >> 4) << 8) | ((pixels[i + 1] >> 4) << 4) | (pixels[i + 2] >> 4);
    counts.set(color, (counts.get(color) || 0) + 1);
  }
  const total = width * height;
  const shares = [...counts.values()].sort((a, b) => b - a).map((n) => n / total);
  const background = shares[0];
  const topFew = shares.slice(0, 8).reduce((sum, share) => sum + share, 0);
  // Above 99.5% it's just a blank box.
  return background > 0.35 && background < 0.995 && topFew > 0.95;
}
