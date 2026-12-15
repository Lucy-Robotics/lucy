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
const ADDONS = fileURLToPath(new URL("../modules/addons/", import.meta.url)).replaceAll("\\", "/");

// Addons (../modules/addons/*/panel) have no node_modules: resolve their packages from here.
function addonPackages(): Plugin {
  return {
    name: "addon-packages",
    enforce: "pre",
    resolveId(source, importer, options) {
      if (!importer?.replaceAll("\\", "/").startsWith(ADDONS) || /^[./\0]|^\w:/.test(source)) return;
      return this.resolve(source, `${SRC}/main.tsx`, { ...options, skipSelf: true });
    },
  };
}

const SELECTION = fileURLToPath(new URL("../.lucy/installed.json", import.meta.url));
const LUCYD_WS = fileURLToPath(new URL("../.lucy/run/lucyd.ws", import.meta.url));
const MODULE_GLOB = "modules/addons/*/panel/index.tsx";

/**
 * Target of the ^/lucyd WebSocket proxy: the address the running lucyd wrote to
 * .lucy/run/lucyd.ws, else PORT_LUCYD, else the default port 7421.
 */
export function lucydWsTarget(
  env: Record<string, string | undefined>,
  readFile: (path: string) => string = (path) => fs.readFileSync(path, "utf8"),
): string {
  try {
    const address = readFile(LUCYD_WS).trim();
    if (address) return `ws://${address}`;
  } catch {
    // No running lucyd: fall through to the env/default port.
  }
  const port = env.PORT_LUCYD || process.env.PORT_LUCYD || "7421";
  return `ws://127.0.0.1:${port}`;
}

/** Port of a `/rosbridge-port/<port>` request, only inside lucyd's 21000-21999 range. */
export function instancePort(url: string | undefined): number | undefined {
  const match = /^\/rosbridge-port\/(\d+)(?:[/?]|$)/.exec(url ?? "");
  const port = match ? Number(match[1]) : NaN;
  return port >= 21000 && port <= 21999 ? port : undefined;
}

/** Modules whose panel to build: LUCY_PANEL_MODULES (comma list), else the modules install.py saved, else all. */
export function selectedModules(env: Record<string, string | undefined>): string[] | undefined {
  let ids: string[] | undefined = env.LUCY_PANEL_MODULES?.split(",").map((id) => id.trim()).filter(Boolean);
  if (!ids && fs.existsSync(SELECTION)) ids = JSON.parse(fs.readFileSync(SELECTION, "utf8")).modules;
  return ids?.filter((id) => fs.existsSync(`${ADDONS}${id}/panel/index.tsx`)).sort();
}

export function moduleSelection(ids: string[] | undefined): Plugin {
  const only = !ids ? "*" : ids.length === 0 ? "__none__" : ids.length === 1 ? ids[0] : `{${ids.join(",")}}`;
  return {
    name: "module-selection",
    enforce: "pre",
    transform(code, id) {
      if (!ids || !id.endsWith("/src/features/panelModules.ts")) return;
      if (!code.includes(MODULE_GLOB)) this.error(`panelModules.ts no longer globs "${MODULE_GLOB}"`);
      return { code: code.replace(MODULE_GLOB, `modules/addons/${only}/panel/index.tsx`), map: null };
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
    plugins: [react(), roslibGlobalThis(), addonPackages(), moduleSelection(selectedModules(env))],
    resolve: { alias: { "@panel": SRC } },
    server: {
      fs: { allow: [".", "../addons"] },
      https,
      host: true,
      allowedHosts,
      port,
      hmr: https
        ? { protocol: "wss", clientPort: port }
        : undefined,
      proxy: {
        // Per-instance rosbridge (lucyd allocates 21000-21999). Must come before ^/rosbridge,
        // which would also match this prefix.
        "^/rosbridge-port/\\d+": {
          target: "ws://127.0.0.1:21000",
          ws: true,
          changeOrigin: true,
          secure: false,
          router: (req) => {
            const port = instancePort(req.url);
            // Out of range: aim at a port nothing listens on, so the request fails.
            return `ws://127.0.0.1:${port ?? 1}`;
          },
          rewrite: (path) => path.replace(/^\/rosbridge-port\/\d+/, ""),
        },
        "^/rosbridge": {
          target: `ws://127.0.0.1:${env.PORT_ROSBRIDGE || process.env.PORT_ROSBRIDGE || "9090"}`,
          ws: true,
          changeOrigin: true,
          secure: false,
          rewrite: (path) => path.replace(/^\/rosbridge/, ""),
        },
        "^/lucyd": {
          target: lucydWsTarget(env),
          ws: true,
          changeOrigin: true,
          secure: false,
          rewrite: (path) => path.replace(/^\/lucyd/, ""),
        },
      },
    },
    preview: { port, strictPort: true },
  };
});
