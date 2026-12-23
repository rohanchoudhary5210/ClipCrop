// ClipCrop's build of the editor: only the page. HyperFrames' own vite.config.ts also runs its dev server.
import { readFileSync } from "node:fs";
import { resolve } from "node:path";
import tailwindcss from "@tailwindcss/vite";
import react from "@vitejs/plugin-react";
import { defineConfig } from "vite";

const at = (p) => resolve(import.meta.dirname, p);
const { version } = JSON.parse(readFileSync(at("package.json"), "utf8"));

export default defineConfig({
  base: "/cc-editor/",
  plugins: [react(), tailwindcss()],
  define: { __STUDIO_VERSION__: JSON.stringify(version) },
  resolve: {
    alias: {
      // the same five as in vite.config.ts; the reasons are there
      canvas: at("src/shims/canvasBrowserStub.js"),
      "@hyperframes/player/load-limit": at("../player/src/load-limit.ts"),
      "@hyperframes/player": at("../player/src/hyperframes-player.ts"),
      "@hyperframes/core/runtime-script": at("src/shims/runtimeScriptFromStudio.ts"),
      "@hyperframes/studio-server/source-mutation": at("../studio-server/src/helpers/sourceMutation.ts"),
    },
  },
  build: { outDir: at("../../../core/studio/editor"), emptyOutDir: true },
});
