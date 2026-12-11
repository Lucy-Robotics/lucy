import { defineConfig, loadEnv, type Plugin } from "vite";
import react from "@vitejs/plugin-react";
import fs from "fs";
import { fileURLToPath } from "url";

const ROSLIB_THIS = "var ROSLIB = this.ROSLIB ||";

function roslibGlobalThis(): Plugin {
  return {
    name: "roslib-global-this",
    enforce: "pre",
    transform(code, id) {
      if (!id.endsWith("/roslib/src/RosLib.js")) return;
      if (!code.includes(ROSLIB_THIS)) this.error(`roslib no longer starts with "${ROSLIB_THIS}"`);
      return { code: code.replace(ROSLIB_THIS, "var ROSLIB = globalThis.ROSLIB ||"), map: null };
    },
  };
}

const SRC = fileURLToPath(new URL("./src", import.meta.url));

// Features (../modules/features/*/panel) have no node_modules: resolve their packages from here.
function featurePackages(): Plugin {
  return {
    name: "feature-packages",
    enforce: "pre",
    resolveId(source, importer, options) {
      if (!importer?.includes("/modules/features/") || /^[./\0]|^\w:/.test(source)) return;
      return this.resolve(source, `${SRC}/main.tsx`, { ...options, skipSelf: true });
    },
  };
}

const FEATURES = fileURLToPath(new URL("../modules/features", import.meta.url));
const SELECTION = fileURLToPath(new URL("../workspace/config/modules.json.local", import.meta.url));
const FEATURE_GLOB = "modules/features/*/panel/index.tsx";

/** Panel features to build: LUCY_PANEL_FEATURES (comma list), else the modules install.py saved, else all. */
export function selectedFeatures(env: Record<string, string | undefined>): string[] | undefined {
  let ids: string[] | undefined = env.LUCY_PANEL_FEATURES?.split(",").map((id) => id.trim()).filter(Boolean);
  if (!ids && fs.existsSync(SELECTION)) ids = JSON.parse(fs.readFileSync(SELECTION, "utf8")).modules;
  return ids?.filter((id) => fs.existsSync(`${FEATURES}/${id}/panel/index.tsx`)).sort();
}

// Narrows the feature glob in panelFeatures.ts, so unselected features stay out of the bundle.
export function featureSelection(ids: string[] | undefined): Plugin {
  const only = !ids ? "*" : ids.length === 0 ? "__none__" : ids.length === 1 ? ids[0] : `{${ids.join(",")}}`;
  return {
    name: "feature-selection",
    enforce: "pre",
    transform(code, id) {
      if (!ids || !id.endsWith("/src/features/panelFeatures.ts")) return;
      if (!code.includes(FEATURE_GLOB)) this.error(`panelFeatures.ts no longer globs "${FEATURE_GLOB}"`);
      return { code: code.replace(FEATURE_GLOB, `modules/features/${only}/panel/index.tsx`), map: null };
    },
  };
}

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), "");

  // VITE_HTTPS=true must serve https: missing paths or unreadable certs are a
  // hard error, not a silent fall back to http.
  let https: { key: Buffer; cert: Buffer } | undefined;
  if (env.VITE_HTTPS === "true") {
    if (!env.VITE_SSL_KEY_PATH || !env.VITE_SSL_CERT_PATH) {
      throw new Error(
        "[vite] VITE_HTTPS=true but VITE_SSL_KEY_PATH / VITE_SSL_CERT_PATH are not set. " +
          "Set both to your cert/key paths, or set VITE_HTTPS=false."
      );
    }
    try {
      https = {
        key: fs.readFileSync(env.VITE_SSL_KEY_PATH),
        cert: fs.readFileSync(env.VITE_SSL_CERT_PATH),
      };
    } catch {
      throw new Error(
        `[vite] VITE_HTTPS=true but the cert/key files could not be read ` +
          `(cert: ${env.VITE_SSL_CERT_PATH}, key: ${env.VITE_SSL_KEY_PATH}). ` +
          "Add the certificates, or set VITE_HTTPS=false."
      );
    }
  }

  // Vite 5.4.12+ blocks requests whose host header isn't whitelisted, which breaks reverse proxies (e.g. Caddy).
  // Allow the public host from the env.
  const allowedHosts = env.VITE_ALLOWED_HOST
    ? env.VITE_ALLOWED_HOST.split(",").map((h) => h.trim()).filter(Boolean)
    : undefined;
  const port = parseInt(env.VITE_PORT || "4004");

  return {
    plugins: [react(), roslibGlobalThis(), featurePackages(), featureSelection(selectedFeatures(env))],
    resolve: { alias: { "@panel": SRC } },
    server: {
      fs: { allow: [".", "../modules/features"] },
      https,
      host: true,
      allowedHosts,
      port,
      hmr: https
        ? { protocol: "wss", clientPort: port }
        : undefined,
      proxy: {
        "^/rosbridge": {
          target: `ws://127.0.0.1:${env.PORT_ROSBRIDGE || process.env.PORT_ROSBRIDGE || "9090"}`,
          ws: true,
          changeOrigin: true,
          secure: false,
          rewrite: (path) => path.replace(/^\/rosbridge/, ""),
        },
      },
    },
    preview: { port, strictPort: true },
  };
});
