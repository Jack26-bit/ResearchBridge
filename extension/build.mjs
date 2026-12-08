import { cp, mkdir, rm } from "node:fs/promises";
import path from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";

const root = path.dirname(fileURLToPath(import.meta.url));
const outdir = path.join(root, "dist");

await rm(outdir, { recursive: true, force: true });
await mkdir(outdir, { recursive: true });

const common = {
  bundle: true,
  target: ["chrome116"],
  jsx: "automatic",
  define: { "process.env.NODE_ENV": '"production"' },
  // Shared UI lives outside extension/; resolve React and fonts from this package.
  nodePaths: [path.join(root, "node_modules")],
  legalComments: "none",
  logLevel: "info",
  minify: false,
  sourcemap: false,
};

await Promise.all([
  build({
    ...common,
    entryPoints: [path.join(root, "src/background/service-worker.ts")],
    outfile: path.join(outdir, "service-worker.js"),
    format: "esm",
  }),
  build({
    ...common,
    entryPoints: [path.join(root, "src/content/content-script.ts")],
    outfile: path.join(outdir, "content-script.js"),
    format: "iife",
  }),
  build({
    ...common,
    entryPoints: [path.join(root, "src/sidepanel/main.tsx")],
    outfile: path.join(outdir, "sidepanel.js"),
    format: "iife",
  }),
  build({
    ...common,
    entryPoints: [path.join(root, "src/popup/main.tsx")],
    outfile: path.join(outdir, "popup.js"),
    format: "iife",
  }),
  build({
    bundle: true,
    entryPoints: [path.join(root, "src/styles.css")],
    outfile: path.join(outdir, "styles.css"),
    nodePaths: [path.join(root, "node_modules")],
    loader: { ".woff2": "file", ".woff": "file" },
    assetNames: "assets/[name]-[hash]",
    legalComments: "none",
    logLevel: "info",
  }),
]);

await cp(path.join(root, "public"), outdir, { recursive: true });
console.log(`Built extension in ${outdir}`);
