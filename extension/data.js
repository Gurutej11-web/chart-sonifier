// The page that shows a chart's data as a table, which can be downloaded or copied.

const $ = (id) => document.getElementById(id);

// Puts the data into rows: { head: [...], rows: [[...], ...] }.
//
// Usually each series gets its own column. A scatter plot can have two dots at the
// same x, which wouldn't fit in one cell, so then every dot gets its own row.
function makeTable(chart) {
  const nameOf = (series, i) => series.name || `Series ${i + 1}`;
  const first = chart.x_label || (chart.series.length > 1 ? "Label" : "Name");
  const inLabel = chart.y_unit && chart.y_label.includes(chart.y_unit);
  const unit = chart.y_unit && !inLabel ? ` (${chart.y_unit})` : "";
  const value = `${chart.y_label || "Value"}${unit}`;

  if (chart.series.length === 1) {
    return { head: [first, value], rows: chart.series[0].points.map((p) => [p.x, p.y]) };
  }
  const repeats = chart.series.some((s) => new Set(s.points.map((p) => p.x)).size < s.points.length);
  if (repeats) {
    const rows = chart.series.flatMap((s, i) => s.points.map((p) => [p.x, nameOf(s, i), p.y]));
    return { head: [first, "Series", value], rows };
  }
  const columns = chart.series.map((s) => new Map(s.points.map((p) => [p.x, p.y])));
  return {
    head: [first, ...chart.series.map((s, i) => nameOf(s, i) + (unit || (inLabel ? ` (${chart.y_unit})` : "")))],
    rows: allX(chart).map((x) => [x, ...columns.map((column) => column.get(x) ?? "")]),
  };
}

function showTable(chart, { head, rows }) {
  const caption = document.createElement("caption");
  caption.textContent = `${chart.title || "Chart data"}. ${rows.length} rows, ${head.length} columns.`;

  const addCell = (row, tag, value, column) => {
    const cell = document.createElement(tag);
    // "scope" is how a screen reader knows which heading goes with which cell.
    if (tag === "th") cell.scope = row.parentElement.tagName === "THEAD" ? "col" : "row";
    const isValue = column > 0 && head[column] !== "Series";
    if (isValue) cell.className = "number";
    if (value === "") cell.textContent = "No value";
    else if (!isNumber(value)) cell.textContent = value;
    else cell.textContent = isValue ? sayY(value) : sayX(value);
    row.append(cell);
  };

  const table = $("table");
  table.append(caption);
  const top = table.createTHead().insertRow();
  head.forEach((text, column) => addCell(top, "th", text, column));
  const body = table.createTBody();
  for (const values of rows) {
    const row = body.insertRow();
    values.forEach((value, column) => addCell(row, column ? "td" : "th", value, column));
  }
}

// ---- Download and copy ----

// Spreadsheets run text that starts with = + - or @ as a formula. The labels come
// from a stranger's webpage, so put a ' in front to keep them as plain text.
const safeText = (value) => (isNumber(value) || !/^[=+\-@\t\r]/.test(value) ? String(value) : `'${value}`);

function toCsv({ head, rows }) {
  const cell = (value) => {
    const text = safeText(value);
    return /[",\r\n]/.test(text) ? `"${text.replaceAll('"', '""')}"` : text;
  };
  return [head, ...rows].map((row) => row.map(cell).join(",")).join("\r\n") + "\r\n";
}

// Tabs between cells, because that's what spreadsheets expect from the clipboard.
const toTabs = ({ head, rows }) =>
  [head, ...rows].map((row) => row.map((v) => safeText(v).replace(/\s+/g, " ")).join("\t")).join("\n");

function fileName(title) {
  const plain = title.toLowerCase().replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-|-$/g, "");
  return `${plain.slice(0, 60) || "chart"}.csv`;
}

function download(chart, table) {
  // The ﻿ at the start tells Excel the file is UTF-8, so "°F" comes out right.
  const file = new Blob(["﻿", toCsv(table)], { type: "text/csv" });
  const link = document.createElement("a");
  link.href = URL.createObjectURL(file);
  link.download = fileName(chart.title);
  link.click();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
  $("status").textContent = `Downloaded ${link.download}`;
}

async function copy(table) {
  try {
    await navigator.clipboard.writeText(toTabs(table));
    $("status").textContent = "Copied. You can paste it into a spreadsheet.";
  } catch {
    $("status").textContent = "Couldn't copy. Try Download CSV instead.";
  }
}

// ---- Showing everything ----

function showRedrawn(chart) {
  $("redrawn").append(redraw(chart));
  const shown = chart.series.slice(0, MAX_COLORS);
  if (shown.length > 1) {
    shown.forEach((series, i) => {
      const item = document.createElement("li");
      item.style.setProperty("--color", `var(--series-${i})`);
      item.textContent = series.name || `Series ${i + 1}`;
      $("legend").append(item);
    });
  }
  const notes = [];
  if (chart.chart_type === "pie") notes.push("Pie slices are drawn as bars here.");
  if (chart.chart_type === "bar") notes.push("Bars are always drawn upright here, even if the original's go sideways.");
  if (chart.series.length > MAX_COLORS) notes.push(`Only the first ${MAX_COLORS} series are drawn. The table has them all.`);
  if (chart.notes) notes.push(`Note from the chart reader: ${chart.notes}`);
  $("redrawn-note").textContent = notes.join(" ");
}

async function showPage() {
  const { chart, summary, picture, warning } = await chrome.storage.session.get(null);
  if (!chart) {
    $("problem").hidden = false;
    return;
  }
  const title = chart.title || "Chart data";
  document.title = `${title} - Chart data`;
  $("title").textContent = title;
  $("summary").textContent = summary;
  if (warning) {
    $("warning").textContent = warning.trim();
    $("warning").hidden = false;
  }
  if (picture) $("original").src = picture;
  else $("original").hidden = !($("no-original").hidden = false);

  const table = makeTable(chart);
  showTable(chart, table);
  showRedrawn(chart);
  $("download").addEventListener("click", () => download(chart, table));
  $("copy").addEventListener("click", () => copy(table));
  $("content").hidden = false;
}

showPage();
