import { execFileSync } from "node:child_process";
import { copyFileSync, mkdirSync, rmSync } from "node:fs";

import { build } from "esbuild";

const FONT_FOLDER = "node_modules/@fontsource-variable/inter/files";
const FONTS = [
  "inter-latin-opsz-normal.woff2",
  "inter-latin-ext-opsz-normal.woff2",
];

rmSync("dist", { recursive: true, force: true });
mkdirSync("dist");

// The microphone code runs in the browser's audio thread, which loads its own file.
await build({
  entryPoints: {
    app: "src/main.tsx",
    microphone: "src/audio/microphone-worklet.ts",
  },
  outdir: "dist",
  bundle: true,
  minify: true,
  format: "esm",
  target: "es2022",
  define: { "process.env.NODE_ENV": '"production"' },
});

execFileSync(
  "node_modules/.bin/tailwindcss",
  ["--input", "src/foundations/tokens.css", "--output", "dist/app.css", "--minify"],
  { stdio: "inherit" },
);

copyFileSync("src/index.html", "dist/index.html");
copyFileSync("src/assets/wall.webp", "dist/wall.webp");
for (const font of FONTS) {
  copyFileSync(`${FONT_FOLDER}/${font}`, `dist/${font}`);
}
