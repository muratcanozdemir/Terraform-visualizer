let width = 1200; // of the drawing panel, in pixels
let height = 800;
const STATUSES = ["added", "changed", "replaced", "removed", "drifted"];
const SYMBOLS = { added: "+", changed: "~", replaced: "±", removed: "−", drifted: "≠" };
const PYTHON_FILES = ["parser_core.py", "risk.py", "compact.py", "configuration.py", "diff.py", "views.py", "report.py", "bridge.py"];
const CONTROLS = ["state-file", "other-file", "example-state", "example-diff", "example-upgrade"];

const $ = (id) => document.getElementById(id);
const svg = d3.select("#graph");
let worker;
let pending = new Map();
let nextId = 0;
let kindOf = ""; // narrow the module to one resource type
let focus = ""; // or show one resource and its neighbours
let latest = 0; // ignore replies to views that have been superseded
let simulation;
let current; // the view being shown
let path = "";
let loaded = false;
let highlight = () => {};

async function fetchText(url) {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`${url}: HTTP ${response.status}`);
  return response.text();
}

function call(method, ...args) {
  return new Promise((resolve, reject) => {
    const id = ++nextId;
    pending.set(id, { resolve, reject });
    worker.postMessage({ id, method, args });
  });
}

function stopWorker(reason) {
  if (worker) worker.terminate();
  worker = undefined;
  for (const { reject } of pending.values()) reject(new Error(reason));
  pending = new Map();
}

async function start() {
  for (const id of [...CONTROLS, "search"]) $(id).disabled = true;
  const [code, ...sources] = await Promise.all(["worker.js", ...PYTHON_FILES].map(fetchText));
  const url = URL.createObjectURL(new Blob([code], { type: "text/javascript" }));
  worker = new Worker(url);
  worker.onmessage = ({ data }) => {
    const waiting = pending.get(data.id);
    pending.delete(data.id);
    if (!waiting) return;
    if (data.error) waiting.reject(new Error(data.error));
    else waiting.resolve(data.result);
  };
  worker.onerror = (event) => stopWorker(event.message || "The Python worker stopped.");
  await call("start", {
    sources: Object.fromEntries(PYTHON_FILES.map((name, i) => [name, sources[i]])),
    vendor: new URL("vendor/", document.baseURI).href,
  });
  for (const id of CONTROLS) $(id).disabled = false;
  $("status").textContent = "Choose a file or open an example.";
}

// A Python traceback ends with the line that explains the failure
function explain(error) {
  const last = error.message.trim().split("\n").pop();
  if (/MemoryError|RangeError|out of memory|allocation failed/i.test(last)) return "This file is too large for the browser. Try the preprocess command (see the README).";
  return last.replace(/^[\w.]*StateError: /, "");
}

function reset() {
  if (simulation) simulation.stop();
  svg.on(".zoom", null).on("click", null);
  svg.selectAll("*").remove();
}

function showTab(name) {
  for (const [tab, panel] of [["tab-map", "map"], ["tab-changes", "report"]]) {
    $(tab).setAttribute("aria-selected", String(panel === name));
    $(panel).hidden = panel !== name;
  }
}

function showStart(show) {
  $("start").hidden = !show;
  $("workspace").hidden = show;
  $("new").hidden = show;
  $("search").hidden = show;
}

const chosenView = () => document.querySelector('input[name="view"]:checked').value;

function unload() {
  loaded = false;
  latest += 1;
  reset();
  $("breadcrumbs").replaceChildren();
  $("legend").replaceChildren();
  showDetails();
  showStart(true);
  $("search").value = "";
  $("search").disabled = true;
  for (const id of ["export-svg", "export-png"]) $(id).disabled = true;
}

async function open(...files) {
  unload();
  const size = files.reduce((sum, file) => sum + file.size, 0) / 1e6;
  $("status").textContent = size < 1 ? "Processing…" : `Processing ${size.toFixed(0)} MB…`;
  $("cancel").hidden = false;
  for (const id of CONTROLS) $(id).disabled = true;
  try {
    const info = JSON.parse(await call("load", ...files));
    loaded = true;
    path = kindOf = focus = "";
    const counts = STATUSES.filter((s) => info.summary[s]).map((s) => `${info.summary[s]} ${s}`);
    $("status").textContent = `${info.resources} resources, ${info.dependencies} dependencies.`
      + (info.kind === "state" ? "" : ` ${counts.join(", ") || "No changes"}.`);
    $("only-changes-label").hidden = info.kind === "state";
    $("only-changes").checked = false;
    $("search").disabled = false;
    drawLegend(info.kind);
    showStart(false);
    showTab("map");
    $("tab-changes").hidden = info.kind === "state";
    $("change-badge").textContent = counts.length
      ? String(STATUSES.reduce((sum, s) => sum + (info.summary[s] ?? 0), 0))
      : "0";
    $("report-text").value = $("report-status").value = "";
    sortBy = "risk";
    sortReverse = false;
    await render();
    if (info.kind !== "state") await drawReport();
  } catch (error) {
    $("status").textContent = explain(error);
  } finally {
    $("cancel").hidden = true;
    if (worker) for (const id of CONTROLS) $(id).disabled = false;
  }
}

function drawLegend(kind) {
  $("legend").replaceChildren(...(kind === "state" ? [] : STATUSES).map((status) => {
    const item = document.createElement("span");
    item.className = status;
    item.textContent = `${SYMBOLS[status]} ${status}`;
    return item;
  }));
}

async function render() {
  if (!loaded) return;
  const ticket = ++latest;
  let reply;
  try {
    reply = await call("view", path, $("only-changes").checked, kindOf, focus);
  } catch (error) {
    if (ticket === latest) $("status").textContent = explain(error);
    return;
  }
  if (ticket !== latest) return;
  reset();
  // Draw at the panel's real size so text is not scaled down. It has none while hidden.
  width = $("graph").clientWidth || width;
  height = $("graph").clientHeight || height;
  svg.attr("viewBox", `0 0 ${width} ${height}`);
  current = JSON.parse(reply);
  path = current.path;
  drawBreadcrumbs();
  const byId = new Map(current.nodes.map((n) => [n.id, n]));
  ({ graph: drawGraph, layers: drawLayers, matrix: drawMatrix })[chosenView()](byId);
  for (const id of ["export-svg", "export-png"]) $(id).disabled = !current.nodes.length;
  clearSelection();
}

function drawBreadcrumbs() {
  const parts = path ? path.split(".") : [];
  const crumbs = [["root", ""]];
  for (let i = 0; i < parts.length; i += 2) crumbs.push([parts[i + 1], parts.slice(0, i + 2).join(".")]);
  $("breadcrumbs").replaceChildren(...crumbs.flatMap(([name, target], i) => {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = name;
    button.addEventListener("click", () => { path = target; kindOf = focus = ""; render(); });
    return i ? ["/", button] : [button];
  }));
  if (kindOf || focus) $("breadcrumbs").append(`/ ${kindOf || `around ${focus.split(".").slice(-2).join(".")}`}`);
}

function statusClass(node) {
  if (node.kind === "resource") return STATUSES.includes(node.status) ? node.status : "";
  const found = Object.keys(node.counts);
  if (!found.length) return "";
  // A module counts as added or removed only if everything in it was
  const [only] = found;
  const whole = node.counts[only] === node.size;
  return found.length === 1 && (whole || only === "drifted") ? only : "changed";
}

// The full address is in the tooltip and the details line
function title(node) {
  if (node.kind === "group") return node.label;
  return node.kind === "module" ? node.label.replace(/^module\./, "") : node.label.split(".").pop();
}

function badge(node) {
  if (node.kind !== "resource") {
    const changes = STATUSES.filter((s) => node.counts[s]).map((s) => `${SYMBOLS[s]}${node.counts[s]}`);
    return [`${node.size} res`, ...changes].join(" ");
  }
  const marks = [node.mode === "data" ? `data.${node.type}` : node.type];
  if (node.instances > 1) marks.push(`×${node.instances}`);
  if (SYMBOLS[node.status]) marks.push(SYMBOLS[node.status]);
  if (node.drift && node.status !== "drifted") marks.push("≠");
  return marks.join(" ");
}

function clearSelection() {
  highlight(null);
  showDetails();
  let notice = current.nodes.length ? "" : "Nothing to show here.";
  if (current.hidden) {
    notice = `Showing ${current.nodes.length} of ${current.nodes.length + current.hidden}; search to reach the others.`;
  }
  $("notice").textContent = notice;
  $("notice").hidden = !notice;
}

async function select(node) {
  if (node.kind === "module") {
    path = node.id;
    kindOf = focus = "";
    render();
    return;
  }
  if (node.kind === "group") {
    path = node.module;
    kindOf = node.type;
    focus = "";
    render();
    return;
  }
  const ticket = latest;
  const { ancestors, descendants, related, blast, risks } = JSON.parse(await call("trace", node.id));
  if (ticket !== latest) return;
  const keys = new Set(related);
  highlight(node.id, (n) => keys.has(n.id));
  showDetails(node, { ancestors, descendants, blast, risks });
}

function element(tag, text, className) {
  const made = document.createElement(tag);
  if (text !== undefined) made.textContent = text;
  if (className) made.className = className;
  return made;
}

// Names come from the user's file, so they are only ever set as text
function showDetails(node, found) {
  $("inspector").hidden = !node;
  $("details").replaceChildren();
  if (!node) return;
  const add = (...children) => $("details").append(...children);
  add(element("h3", node.id));
  const facts = [`${node.instances} instance(s)`];
  if (STATUSES.includes(node.status)) facts.push(node.status);
  if (node.drift) facts.push("changed outside Terraform");
  add(element("p", facts.join(" · ")));

  const stats = element("div", undefined, "stats");
  for (const [label, value] of [["Upstream", found.ancestors], ["Downstream", found.descendants]]) {
    const box = element("div", label);
    box.prepend(element("b", String(value)));
    stats.append(box);
  }
  add(stats);

  const list = (title, items) => {
    const ul = element("ul");
    ul.append(...items.map((item) => element("li", item)));
    add(element("h4", title), ul);
  };
  if (found.risks.length) list("Risk", found.risks);
  if (node.changes?.length) list("Changed attributes", node.changes);
  const { blast } = found;
  if (blast.total) {
    const modules = blast.modules.map((m) => `${m.module || "root"} (${m.count})`);
    if (blast.other_modules) modules.push(`and ${blast.other_modules} more modules`);
    list(`Blast radius: ${blast.total}, ${blast.direct} direct`, modules);
  }
}

function zoomable(initial = d3.zoomIdentity) {
  const root = svg.append("g");
  const zoom = d3.zoom().scaleExtent([0.1, 6]).on("zoom", (event) => root.attr("transform", event.transform));
  svg.call(zoom).call(zoom.transform, initial);
  svg.on("click", clearSelection);
  return root;
}

function fit(contentWidth, contentHeight) {
  const scale = Math.min(1.4, width / contentWidth, height / contentHeight);
  const [x, y] = [(width - contentWidth * scale) / 2, (height - contentHeight * scale) / 2];
  return d3.zoomIdentity.translate(x, y).scale(scale);
}

function addArrow() {
  svg.append("defs").append("marker")
    .attr("id", "arrow").attr("viewBox", "0 -4 8 8").attr("refX", 8)
    .attr("markerWidth", 7).attr("markerHeight", 7).attr("markerUnits", "userSpaceOnUse").attr("orient", "auto")
    .append("path").attr("d", "M0,-4L8,0L0,4");
}

function drawNodes(root, nodes) {
  const node = root.append("g").selectAll("g").data(nodes).join("g")
    .attr("class", (d) => ["node", d.kind === "group" ? "module group" : d.kind, d.mode, d.external ? "external" : statusClass(d)].join(" "))
    .on("click", (event, d) => { event.stopPropagation(); select(d); });
  node.filter((d) => d.kind !== "resource").append("rect")
    .attr("x", -12).attr("y", -10).attr("width", 24).attr("height", 20).attr("rx", 4);
  node.filter((d) => d.kind === "resource").append("circle").attr("r", 8);
  node.append("title").text((d) => d.id);
  node.append("text").attr("x", 16).attr("y", 0).text(title);
  node.append("text").attr("class", "badge").attr("x", 16).attr("y", 12).text(badge);
  return node;
}

function visibleEdges() {
  return $("all-edges").checked ? current.edges : current.edges.filter((e) => !e.implied);
}

function drawLinks(root, links) {
  return root.append("g").selectAll("path").data(links).join("path")
    .attr("class", (d) => `link ${d.status}`)
    .attr("stroke-width", (d) => Math.min(1 + Math.log2(d.weight), 5))
    .attr("marker-end", "url(#arrow)");
}

function highlightNodes(node, link, ends) {
  highlight = (selected, isRelated) => {
    node.classed("selected", (n) => n.id === selected).classed("dim", (n) => selected !== null && !isRelated(n));
    link.classed("dim", (l) => selected !== null && !ends(l).every(isRelated));
  };
}

// Stop the line short of the target so the arrowhead is not hidden under the node
function segment(a, b) {
  const length = Math.hypot(b.x - a.x, b.y - a.y) || 1;
  const cut = 13 / length;
  return `M${a.x},${a.y}L${b.x - (b.x - a.x) * cut},${b.y - (b.y - a.y) * cut}`;
}

function drawGraph() {
  const nodes = current.nodes.map((n) => ({ ...n }));
  const links = visibleEdges().map((e) => ({ ...e }));
  addArrow();
  const root = zoomable();
  const link = drawLinks(root, links);
  const node = drawNodes(root, nodes);
  highlightNodes(node, link, (l) => [l.source, l.target]);
  simulation = d3.forceSimulation(nodes)
    .force("link", d3.forceLink(links).id((d) => d.id).distance(130))
    .force("charge", d3.forceManyBody().strength(-500))
    .force("collide", d3.forceCollide(45))
    .force("x", d3.forceX(width / 2).strength(0.05))
    .force("y", d3.forceY(height / 2).strength(0.09))
    .on("tick", () => {
      link.attr("d", (d) => segment(d.source, d.target));
      node.attr("transform", (d) => `translate(${d.x},${d.y})`);
    });
  node.call(d3.drag()
    .on("start", (event, d) => {
      if (!event.active) simulation.alphaTarget(0.3).restart();
      d.fx = d.x;
      d.fy = d.y;
    })
    .on("drag", (event, d) => { d.fx = event.x; d.fy = event.y; })
    .on("end", (event, d) => {
      if (!event.active) simulation.alphaTarget(0);
      d.fx = d.fy = null;
    }));
}

function drawLayers(byId) {
  const longest = Math.max(0, ...current.nodes.map((n) => Math.max(title(n).length * 6, badge(n).length * 5)));
  const COLUMN = Math.max(130, longest + 55);
  const ROW = 70;
  const tallest = Math.max(1, ...current.layers.map((c) => c.length));
  const placed = new Map();
  current.layers.forEach((column, x) => column.forEach((id, y) => {
    placed.set(id, { ...byId.get(id), x: 30 + x * COLUMN, y: 30 + (y + (tallest - column.length) / 2) * ROW });
  }));
  const links = visibleEdges().map((e) => ({ ...e, from: placed.get(e.source), to: placed.get(e.target) }));
  addArrow();
  const root = zoomable(fit(Math.max(1, current.layers.length) * COLUMN, tallest * ROW + 40));
  const link = drawLinks(root, links).attr("d", ({ from, to }) => {
    const middle = (from.x + to.x) / 2;
    return `M${from.x},${from.y}C${middle},${from.y} ${middle},${to.y} ${to.x - 13},${to.y}`;
  });
  const node = drawNodes(root, [...placed.values()]);
  node.attr("transform", (d) => `translate(${d.x},${d.y})`);
  highlightNodes(node, link, (l) => [l.from, l.to]);
}

// Rows depend on columns
function drawMatrix(byId) {
  const SIZE = 18;
  const LABEL = 300;
  const order = current.layers.flat().map((id) => byId.get(id));
  const index = new Map(order.map((n, i) => [n.id, i]));
  const total = LABEL + order.length * SIZE;
  const root = zoomable(fit(total + 20, total + 20));
  const lines = d3.range(order.length + 1).map((i) => LABEL + i * SIZE);
  for (const at of lines) {
    root.append("line").attr("class", "grid").attr("x1", LABEL).attr("x2", total).attr("y1", at).attr("y2", at);
    root.append("line").attr("class", "grid").attr("y1", LABEL).attr("y2", total).attr("x1", at).attr("x2", at);
  }
  const cell = root.append("g").selectAll("rect").data(current.edges).join("rect")
    .attr("class", (d) => `cell ${d.status}`)
    .attr("x", (d) => LABEL + index.get(d.source) * SIZE + 2)
    .attr("y", (d) => LABEL + index.get(d.target) * SIZE + 2)
    .attr("width", SIZE - 4).attr("height", SIZE - 4);
  cell.append("title").text((d) => `${d.target} depends on ${d.source} (${d.weight})`);
  const heading = (transform) => {
    const label = root.append("g").selectAll("g").data(order).join("g")
      .attr("class", (d) => `node ${d.kind === "group" ? "module group" : d.kind} ${statusClass(d)}`)
      .attr("transform", transform)
      .on("click", (event, d) => { event.stopPropagation(); select(d); });
    label.append("text").attr("class", "cell-label").attr("text-anchor", "end").attr("x", -6).attr("y", 4)
      .text((d) => `${d.kind === "resource" ? "" : "▣ "}${d.label} ${SYMBOLS[statusClass(d)] ?? ""}`);
    return label;
  };
  const rows = heading((d, i) => `translate(${LABEL},${LABEL + i * SIZE + SIZE / 2})`);
  const columns = heading((d, i) => `translate(${LABEL + i * SIZE + SIZE / 2},${LABEL}) rotate(90)`);
  highlight = (selected, isRelated) => {
    for (const labels of [rows, columns]) labels.classed("dim", (n) => selected !== null && !isRelated(n));
    cell.classed("dim", (e) => selected !== null && !(isRelated(byId.get(e.source)) && isRelated(byId.get(e.target))));
  };
}

function readInputs() {
  const [file, other] = [$("state-file").files[0], $("other-file").files[0]];
  if (file) open(...(other ? [file, other] : [file]));
  else if (other) $("status").textContent = "Open the older state first, then add the newer one.";
}

$("state-file").addEventListener("change", () => {
  $("other-file").value = "";
  readInputs();
});
$("other-file").addEventListener("change", readInputs);
for (const radio of document.querySelectorAll('input[name="view"]')) radio.addEventListener("change", render);
$("only-changes").addEventListener("change", render);
$("all-edges").addEventListener("change", render);
$("tab-map").addEventListener("click", () => showTab("map"));
$("tab-changes").addEventListener("click", () => showTab("report"));
$("close-inspector").addEventListener("click", clearSelection);
$("new").addEventListener("click", () => {
  unload();
  // The state already chosen stays, so a newer one can be compared with it
  $("other-file").value = "";
  $("status").textContent = $("state-file").files.length
    ? `${$("state-file").files[0].name} is still selected: add a newer state to compare, or open another.`
    : "";
});
// Choosing the same file again should open it again
$("state-file").addEventListener("click", () => { $("state-file").value = ""; });

let matches = [];
$("search").addEventListener("input", async () => {
  const text = $("search").value;
  if (matches.includes(text)) {
    focus = text;
    kindOf = "";
    await render();
    const found = current.nodes.find((n) => n.id === text);
    if (found) select(found);
    return;
  }
  const found = JSON.parse(await call("search", text));
  if (text !== $("search").value) return;
  matches = found;
  $("matches").replaceChildren(...found.map((address) => new Option(address, address)));
});

async function example(...names) {
  try {
    const files = await Promise.all(names.map(async (name) => new Blob([await fetchText(`examples/${name}`)])));
    $("state-file").value = $("other-file").value = "";
    await open(...files);
  } catch (error) {
    $("status").textContent = error.message;
  }
}

$("example-state").addEventListener("click", () => example("platform.tfstate"));
$("example-diff").addEventListener("click", () => example("platform.tfstate", "platform-drifted.tfstate"));
$("example-upgrade").addEventListener("click", () => example("upgrade-aws-v3.tfstate", "upgrade-aws-v5.tfstate"));

let sortBy = "risk";
let sortReverse = false;
let reportTicket = 0;
const reportArgs = () => [$("report-text").value, $("report-status").value, sortBy, sortReverse];

async function jump(address) {
  focus = address;
  kindOf = "";
  await render();
  const found = current.nodes.find((n) => n.id === address);
  if (found) await select(found);
}

async function drawReport() {
  const ticket = ++reportTicket;
  const { total, rows } = JSON.parse(await call("report", ...reportArgs()));
  if (ticket !== reportTicket) return;
  $("report-count").textContent = rows.length < total
    ? `Showing ${rows.length} of ${total} changes; filter to narrow.`
    : `${total} change(s).`;
  $("report-rows").replaceChildren(...rows.map((row) => {
    const line = document.createElement("tr");
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = row.id;
    button.addEventListener("click", () => {
      showTab("map");
      jump(row.id);
    });
    const status = row.status + (row.drift && row.status !== "drifted" ? ", drifted" : "");
    for (const content of [button, status, row.risk, row.changes.join(", ")]) {
      const cell = document.createElement("td");
      cell.append(content);
      line.append(cell);
    }
    return line;
  }));
}

function download(name, blob) {
  const link = document.createElement("a");
  link.href = URL.createObjectURL(blob);
  link.download = name;
  document.body.append(link);
  link.click();
  link.remove();
  // A browser may ask where to save before it reads the file, so do not take it away early
  setTimeout(() => URL.revokeObjectURL(link.href), 5 * 60_000);
  $("status").textContent = `Saved ${name} to your downloads.`;
}

$("report-text").addEventListener("input", drawReport);
$("report-status").addEventListener("change", drawReport);
for (const header of document.querySelectorAll("[data-sort]")) {
  header.addEventListener("click", () => {
    sortReverse = sortBy === header.dataset.sort && !sortReverse;
    sortBy = header.dataset.sort;
    drawReport();
  });
}
$("report-download").addEventListener("click", async () => {
  const text = await call("report_markdown", ...reportArgs());
  download("terraform-changes.md", new Blob([text], { type: "text/markdown" }));
});

async function exportImage(make) {
  try {
    await make();
  } catch (error) {
    $("status").textContent = `Export failed: ${error.message}`;
  }
}

$("export-svg").addEventListener("click", () => exportImage(() => {
  download("terraform-graph.svg", new Blob([standaloneSvg().text], { type: "image/svg+xml" }));
}));
$("export-png").addEventListener("click", () => exportImage(async () => {
  const { text, width, height } = standaloneSvg();
  const image = new Image();
  image.src = URL.createObjectURL(new Blob([text], { type: "image/svg+xml" }));
  await image.decode();
  // Browsers refuse very large canvases
  const scale = Math.min(2, 8000 / Math.max(width, height));
  const canvas = document.createElement("canvas");
  canvas.width = Math.ceil(width * scale);
  canvas.height = Math.ceil(height * scale);
  canvas.getContext("2d").drawImage(image, 0, 0, canvas.width, canvas.height);
  URL.revokeObjectURL(image.src);
  const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
  if (!blob) throw new Error("the image is too large for this browser");
  download("terraform-graph.png", blob);
}));

// The whole drawing, not just what is zoomed into, with the stylesheet written into it.
// Attributes rather than style="", which the Content-Security-Policy would block.
function standaloneSvg() {
  const original = $("graph");
  const box = original.querySelector(":scope > g").getBBox();
  const pad = 20;
  const [width, height] = [Math.ceil(box.width + pad * 2), Math.ceil(box.height + pad * 2)];
  const copy = original.cloneNode(true);
  const sources = original.querySelectorAll("*");
  copy.querySelectorAll("*").forEach((element, i) => {
    const style = getComputedStyle(sources[i]);
    for (const name of ["fill", "stroke", "stroke-width", "stroke-dasharray", "opacity", "font-size", "font-family"]) {
      element.setAttribute(name, style.getPropertyValue(name));
    }
    element.removeAttribute("class");
  });
  copy.querySelector(":scope > g").removeAttribute("transform");
  copy.removeAttribute("id");
  copy.setAttribute("xmlns", "http://www.w3.org/2000/svg");
  copy.setAttribute("viewBox", `${box.x - pad} ${box.y - pad} ${width} ${height}`);
  copy.setAttribute("width", width);
  copy.setAttribute("height", height);
  return { text: new XMLSerializer().serializeToString(copy), width, height };
}

function boot() {
  start().catch((error) => {
    $("status").textContent = `Could not start: ${error.message}`;
  });
}

// Python cannot be interrupted, so cancelling replaces the worker
$("cancel").addEventListener("click", () => {
  stopWorker("Cancelled.");
  unload();
  $("cancel").hidden = true;
  $("state-file").value = $("other-file").value = "";
  boot();
});

boot();
