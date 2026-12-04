const WIDTH = 1200;
const HEIGHT = 800;
const STATUSES = ["added", "changed", "replaced", "removed", "drifted"];
const SYMBOLS = { added: "+", changed: "~", replaced: "±", removed: "−", drifted: "≠" };
const PYTHON_FILES = ["parser_core.py", "diff.py", "views.py", "bridge.py"];

const $ = (id) => document.getElementById(id);
const svg = d3.select("#graph");
let python;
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

async function start() {
  const runtime = await loadPyodide();
  const sources = await Promise.all(PYTHON_FILES.map(fetchText));
  sources.forEach((source, i) => runtime.FS.writeFile(PYTHON_FILES[i], source));
  python = runtime.pyimport("bridge");
  for (const id of ["state-file", "other-file", "example-state", "example-diff"]) $(id).disabled = false;
  $("status").textContent = "Choose a file or open an example.";
}

function reset() {
  if (simulation) simulation.stop();
  svg.on(".zoom", null).on("click", null);
  svg.selectAll("*").remove();
}

function open(text, other) {
  try {
    const info = JSON.parse(other === undefined ? python.load(text) : python.load(text, other));
    loaded = true;
    path = "";
    const counts = STATUSES.filter((s) => info.summary[s]).map((s) => `${info.summary[s]} ${s}`);
    $("status").textContent = `${info.resources} resources, ${info.dependencies} dependencies.`
      + (info.kind === "state" ? "" : ` ${counts.join(", ") || "No changes"}.`);
    $("only-changes-label").hidden = info.kind === "state";
    $("only-changes").checked = false;
    drawLegend(info.kind);
    render();
  } catch (error) {
    loaded = false;
    reset();
    $("breadcrumbs").replaceChildren();
    $("legend").replaceChildren();
    $("details").textContent = "";
    // A Python traceback ends with the line that explains the failure
    $("status").textContent = error.message.trim().split("\n").pop().replace(/^[\w.]*StateError: /, "");
  }
}

function drawLegend(kind) {
  const legend = $("legend");
  legend.replaceChildren("Boxes are modules (click to drill down); circles are resources.");
  if (kind === "state") return;
  for (const status of STATUSES) {
    const box = d3.create("svg").attr("class", `swatch-box`).attr("width", 12).attr("height", 12);
    box.append("rect").attr("class", `swatch ${status}`).attr("width", 12).attr("height", 12);
    legend.append(box.node(), `${SYMBOLS[status]} ${status}`);
  }
}

function render() {
  if (!loaded) return;
  reset();
  current = JSON.parse(python.view(path, $("only-changes").checked));
  drawBreadcrumbs();
  const byId = new Map(current.nodes.map((n) => [n.id, n]));
  ({ graph: drawGraph, layers: drawLayers, matrix: drawMatrix })[$("view").value](byId);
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
    button.addEventListener("click", () => { path = target; render(); });
    return i ? ["/", button] : [button];
  }));
}

function statusClass(node) {
  if (node.kind === "resource") return STATUSES.includes(node.status) ? node.status : "";
  const found = Object.keys(node.counts);
  if (!found.length) return "";
  // A module counts as added or removed only if everything in it was
  const [only] = found;
  const whole = node.counts[only] === node.members.length;
  return found.length === 1 && (whole || only === "drifted") ? only : "changed";
}

// The full address is in the tooltip and the details line
function title(node) {
  return node.kind === "module" ? node.label.replace(/^module\./, "") : node.label.split(".").pop();
}

function badge(node) {
  if (node.kind === "module") {
    const changes = STATUSES.filter((s) => node.counts[s]).map((s) => `${SYMBOLS[s]}${node.counts[s]}`);
    return [`${node.members.length} res`, ...changes].join(" ");
  }
  const marks = [node.mode === "data" ? `data.${node.type}` : node.type];
  if (node.instances > 1) marks.push(`×${node.instances}`);
  if (SYMBOLS[node.status]) marks.push(SYMBOLS[node.status]);
  if (node.drift && node.status !== "drifted") marks.push("≠");
  return marks.join(" ");
}

function clearSelection() {
  highlight(null);
  $("details").textContent = current.nodes.length
    ? "Click a module to open it, or a resource to trace what it depends on and what depends on it."
    : "Nothing to show here.";
}

function select(node) {
  if (node.kind === "module") {
    path = node.id;
    render();
    return;
  }
  const { ancestors, descendants } = JSON.parse(python.trace(node.id));
  const related = new Set([node.id, ...ancestors, ...descendants]);
  highlight(node.id, (n) => n.members.some((m) => related.has(m)));
  const parts = [`${node.id} (${node.instances} instance(s)). Upstream: ${ancestors.length}, `
    + `downstream: ${descendants.length}.`];
  if (STATUSES.includes(node.status)) parts.push(`Status: ${node.status}.`);
  if (node.drift) parts.push("Changed outside Terraform.");
  if (node.changes?.length) parts.push(`Changed attributes: ${node.changes.join(", ")}.`);
  $("details").textContent = parts.join(" ");
}

function zoomable(initial = d3.zoomIdentity) {
  const root = svg.append("g");
  const zoom = d3.zoom().scaleExtent([0.1, 6]).on("zoom", (event) => root.attr("transform", event.transform));
  svg.call(zoom).call(zoom.transform, initial);
  svg.on("click", clearSelection);
  return root;
}

function fit(width, height) {
  const scale = Math.min(1.4, WIDTH / width, HEIGHT / height);
  return d3.zoomIdentity.translate((WIDTH - width * scale) / 2, (HEIGHT - height * scale) / 2).scale(scale);
}

function addArrow() {
  svg.append("defs").append("marker")
    .attr("id", "arrow").attr("viewBox", "0 -4 8 8").attr("refX", 8)
    .attr("markerWidth", 7).attr("markerHeight", 7).attr("markerUnits", "userSpaceOnUse").attr("orient", "auto")
    .append("path").attr("d", "M0,-4L8,0L0,4");
}

function drawNodes(root, nodes) {
  const node = root.append("g").selectAll("g").data(nodes).join("g")
    .attr("class", (d) => ["node", d.kind, d.mode, d.external ? "external" : statusClass(d)].join(" "))
    .on("click", (event, d) => { event.stopPropagation(); select(d); });
  node.filter((d) => d.kind === "module").append("rect")
    .attr("x", -12).attr("y", -10).attr("width", 24).attr("height", 20).attr("rx", 4);
  node.filter((d) => d.kind === "resource").append("circle").attr("r", 8);
  node.append("title").text((d) => d.id);
  node.append("text").attr("x", 16).attr("y", 0).text(title);
  node.append("text").attr("class", "badge").attr("x", 16).attr("y", 12).text(badge);
  return node;
}

function visibleEdges() {
  return $("hide-implied").checked ? current.edges.filter((e) => !e.implied) : current.edges;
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
    .force("x", d3.forceX(WIDTH / 2).strength(0.05))
    .force("y", d3.forceY(HEIGHT / 2).strength(0.09))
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
      .attr("class", (d) => `node ${d.kind} ${statusClass(d)}`)
      .attr("transform", transform)
      .on("click", (event, d) => { event.stopPropagation(); select(d); });
    label.append("text").attr("class", "cell-label").attr("text-anchor", "end").attr("x", -6).attr("y", 4)
      .text((d) => `${d.kind === "module" ? "▣ " : ""}${d.label} ${SYMBOLS[statusClass(d)] ?? ""}`);
    return label;
  };
  const rows = heading((d, i) => `translate(${LABEL},${LABEL + i * SIZE + SIZE / 2})`);
  const columns = heading((d, i) => `translate(${LABEL + i * SIZE + SIZE / 2},${LABEL}) rotate(90)`);
  highlight = (selected, isRelated) => {
    for (const labels of [rows, columns]) labels.classed("dim", (n) => selected !== null && !isRelated(n));
    cell.classed("dim", (e) => selected !== null && !(isRelated(byId.get(e.source)) && isRelated(byId.get(e.target))));
  };
}

async function readInputs() {
  const [file, other] = [$("state-file").files[0], $("other-file").files[0]];
  if (!file) return;
  open(await file.text(), other ? await other.text() : undefined);
}

$("state-file").addEventListener("change", () => {
  $("other-file").value = "";
  readInputs();
});
$("other-file").addEventListener("change", readInputs);
$("view").addEventListener("change", render);
$("only-changes").addEventListener("change", render);
$("hide-implied").addEventListener("change", render);

async function example(...names) {
  try {
    const texts = await Promise.all(names.map((name) => fetchText(`examples/${name}`)));
    $("state-file").value = $("other-file").value = "";
    open(...texts);
  } catch (error) {
    $("status").textContent = error.message;
  }
}

$("example-state").addEventListener("click", () => example("platform.tfstate"));
$("example-diff").addEventListener("click", () => example("platform.tfstate", "platform-drifted.tfstate"));

start().catch((error) => {
  $("status").textContent = `Could not start: ${error.message}`;
});
