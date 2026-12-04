const WIDTH = 1200;
const HEIGHT = 800;
const svg = d3.select("#graph");
const input = document.getElementById("state-file");
const statusLine = document.getElementById("status");
const details = document.getElementById("details");
let python;
let simulation;

async function start() {
  const runtime = await loadPyodide();
  const source = await fetch("parser.py").then((response) => {
    if (!response.ok) throw new Error(`parser.py: HTTP ${response.status}`);
    return response.text();
  });
  runtime.FS.writeFile("parser.py", source);
  runtime.runPython(`
import json, parser
def load(text):
    global graph
    graph = parser.parse_state(text)
    return json.dumps(graph)
def trace(resource_id):
    return json.dumps(parser.lineage(graph, resource_id))
`);
  python = { load: runtime.globals.get("load"), trace: runtime.globals.get("trace") };
  input.disabled = false;
  statusLine.textContent = "Choose a .tfstate file.";
}

input.addEventListener("change", async () => {
  const file = input.files[0];
  if (!file) return;
  if (simulation) simulation.stop();
  svg.selectAll("*").remove();
  try {
    const graph = JSON.parse(python.load(await file.text()));
    draw(graph);
    statusLine.textContent = `${graph.nodes.length} resources, ${graph.edges.length} dependencies.`;
  } catch (error) {
    // A Python traceback ends with the line that explains the failure
    statusLine.textContent = error.message.trim().split("\n").pop().replace(/^parser\.StateError: /, "");
  }
});

function draw({ nodes, edges }) {
  const links = edges.map((edge) => ({ ...edge }));
  const root = svg.append("g");
  svg.call(d3.zoom().on("zoom", (event) => root.attr("transform", event.transform)));
  svg.append("defs").append("marker")
    .attr("id", "arrow").attr("viewBox", "0 -4 8 8").attr("refX", 16)
    .attr("markerWidth", 7).attr("markerHeight", 7).attr("orient", "auto")
    .append("path").attr("d", "M0,-4L8,0L0,4");

  const link = root.append("g").selectAll("line").data(links).join("line")
    .attr("class", "link").attr("marker-end", "url(#arrow)");
  const node = root.append("g").selectAll("g").data(nodes).join("g")
    .attr("class", (d) => `node ${d.mode}`)
    .call(d3.drag()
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
  node.append("circle").attr("r", 8);
  node.append("text").attr("x", 11).attr("y", 4).text((d) => d.id);

  function clear() {
    node.classed("dim", false).classed("selected", false);
    link.classed("dim", false);
    details.textContent = "Click a resource to highlight what it depends on and what depends on it.";
  }

  svg.on("click", clear);
  node.on("click", (event, d) => {
    event.stopPropagation();
    const { ancestors, descendants } = JSON.parse(python.trace(d.id));
    const up = new Set([d.id, ...ancestors]);
    const down = new Set([d.id, ...descendants]);
    node.classed("dim", (n) => !up.has(n.id) && !down.has(n.id))
      .classed("selected", (n) => n.id === d.id);
    link.classed("dim", (l) => !(up.has(l.source.id) && up.has(l.target.id))
      && !(down.has(l.source.id) && down.has(l.target.id)));
    details.textContent = `${d.id} (${d.instances} instance(s)). Upstream: ${ancestors.length}, `
      + `downstream: ${descendants.length}.`;
  });
  clear();

  simulation = d3.forceSimulation(nodes)
    .force("link", d3.forceLink(links).id((d) => d.id).distance(90))
    .force("charge", d3.forceManyBody().strength(-300))
    .force("x", d3.forceX(WIDTH / 2).strength(0.06))
    .force("y", d3.forceY(HEIGHT / 2).strength(0.08))
    .on("tick", () => {
      link.attr("x1", (d) => d.source.x).attr("y1", (d) => d.source.y)
        .attr("x2", (d) => d.target.x).attr("y2", (d) => d.target.y);
      node.attr("transform", (d) => `translate(${d.x},${d.y})`);
    });
}

start().catch((error) => {
  statusLine.textContent = `Could not start: ${error.message}`;
});
