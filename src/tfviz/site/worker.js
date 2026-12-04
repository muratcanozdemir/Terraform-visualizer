// Runs Python off the main thread. The page starts this from a blob URL, so that it
// inherits the page's Content-Security-Policy; relative URLs do not resolve here.
let python;
let files;

async function start({ sources, vendor }) {
  importScripts(`${vendor}pyodide.js`);
  const runtime = await loadPyodide({ indexURL: vendor });
  for (const [name, source] of Object.entries(sources)) runtime.FS.writeFile(name, source);
  python = runtime.pyimport("bridge");
  files = runtime.FS;
}

async function call(method, args) {
  if (method === "start") return start(...args);
  if (method === "load") {
    // Copied as bytes: converting a huge JavaScript string for Python fails far sooner
    const names = [];
    for (const [i, file] of args.entries()) {
      names.push(`input${i}`);
      files.writeFile(names[i], new Uint8Array(await file.arrayBuffer()));
    }
    return python.load_files(...names);
  }
  return python[method](...args);
}

self.onmessage = async ({ data: { id, method, args } }) => {
  try {
    self.postMessage({ id, result: await call(method, args) });
  } catch (error) {
    self.postMessage({ id, error: error.message });
  }
};
