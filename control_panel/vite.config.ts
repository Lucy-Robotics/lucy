import { defineConfig, loadEnv, type Plugin, type ProxyOptions } from "vite";
import react from "@vitejs/plugin-react";
import fs from "fs";
import { fileURLToPath } from "url";
import { panelHost, servedOn } from "./panelHost.ts";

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

// In an installed Lucy, the addons of the user are links to their folder, and Vite names files by their real path.
const ADDON_FOLDERS = [ADDONS, ...fs.readdirSync(ADDONS).map((name) => `${fs.realpathSync(ADDONS + name).replaceAll("\\", "/")}/`)];

// Addons (../modules/addons/*/panel) have no node_modules: resolve their packages from here.
function addonPackages(): Plugin {
  return {
    name: "addon-packages",
    enforce: "pre",
    resolveId(source, importer, options) {
      const file = importer?.replaceAll("\\", "/");
      if (!ADDON_FOLDERS.some((folder) => file?.startsWith(folder)) || /^[./\0]|^\w:/.test(source)) return;
      return this.resolve(source, `${SRC}/main.tsx`, { ...options, skipSelf: true });
    },
  };
}

const CATALOG = fileURLToPath(new URL("../installer/modules.json", import.meta.url));
const CATALOG_ID = "virtual:lucy-catalog";

type CatalogModule = { id: string; name: string; module_type: string; description: string };

/** The modules of Lucy (installer/modules.json), then those of the user (.lucy/installed.json). */
export function catalogModules(catalog: string, installed = "{}"): CatalogModule[] {
  const { modules } = JSON.parse(catalog) as { modules: CatalogModule[] };
  const { user = [] } = JSON.parse(installed) as { user?: CatalogModule[] };
  return [...modules, ...user].map(({ id, name, module_type, description }) => ({ id, name, module_type, description }));
}

function moduleCatalog(): Plugin {
  return {
    name: "lucy-catalog",
    resolveId: (source) => (source === CATALOG_ID ? `\0${CATALOG_ID}` : undefined),
    load(id) {
      if (id !== `\0${CATALOG_ID}`) return;
      [CATALOG, SELECTION].forEach((file) => this.addWatchFile(file));
      const installed = fs.existsSync(SELECTION) ? fs.readFileSync(SELECTION, "utf8") : undefined;
      const modules = fs.existsSync(CATALOG) ? catalogModules(fs.readFileSync(CATALOG, "utf8"), installed) : [];
      return `export default ${JSON.stringify(modules)};`;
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

const LUCYD_INSTANCES = fileURLToPath(new URL("../.lucy/run/instances.json", import.meta.url));

/**
 * Target of the ^/api proxy: the lucy_api of the first robot lucyd runs, else PORT_API.
 * A phone cannot ask lucyd (loopback only), so this is how it reaches the robot.
 */
export function robotApiTarget(
  defaultPort: string,
  readFile: (path: string) => string = (path) => fs.readFileSync(path, "utf8"),
): URL {
  let port: number | undefined;
  try {
    const instances = JSON.parse(readFile(LUCYD_INSTANCES)) as { port_of?: Record<string, number> }[];
    port = instances
      .flatMap(({ port_of }) => Object.entries(port_of ?? {}))
      .find(([unit]) => unit.startsWith("core.api@"))?.[1];
  } catch {
    // No lucyd, or an unreadable snapshot: the default port.
  }
  return new URL(`http://127.0.0.1:${port ?? defaultPort}`);
}

/** True for 127.0.0.0/8, ::1 and ::ffff:127.x.x.x (an IPv4 loopback seen on a dual-stack socket). */
export function isLoopbackAddress(address: string | undefined): boolean {
  if (!address) return false;
  const v4 = address.toLowerCase().replace(/^::ffff:/, "");
  return v4 === "::1" || /^127\.\d{1,3}\.\d{1,3}\.\d{1,3}$/.test(v4);
}

const LUCYD_PATH = /^\/lucyd/;
const LOCAL_HOST = /^(localhost|127(\.\d{1,3}){3}|\[::1\])(:\d+)?$/i;
const PROXY_HEADERS = ["forwarded", "x-forwarded-for", "x-real-ip", "via"];

/** A reverse proxy on this machine also connects from loopback: its headers or the public Host tell it apart. */
function isLocalRequest({ socket, headers }: GuardReq): boolean {
  return (
    isLoopbackAddress(socket?.remoteAddress) &&
    LOCAL_HOST.test(String(headers.host)) &&
    !PROXY_HEADERS.some((name) => name in headers)
  );
}

interface GuardServer {
  middlewares: { use(handler: (req: GuardReq, res: GuardRes, next: () => void) => void): unknown };
  httpServer?: {
    prependListener(event: "upgrade", listener: (req: GuardReq, socket: { destroy(): void }) => void): unknown;
  } | null;
}
interface GuardReq {
  url?: string;
  headers: Record<string, string | string[] | undefined>;
  socket?: { remoteAddress?: string };
}
interface GuardRes {
  statusCode: number;
  end(body?: string): unknown;
}

/**
 * The dev and preview servers listen on the LAN (`host: true`) and lucyd can start and stop hardware units,
 * so the ^/lucyd relay only serves local requests: open the panel on localhost to use it. A proxy that sends
 * neither the public Host nor a forwarding header looks local, so it must block /lucyd itself. HTTP gets a
 * 403, a WebSocket upgrade has its socket destroyed. The middleware is registered directly, so it runs
 * before Vite's proxy middleware; the upgrade listener is prepended and also rewrites req.url, which
 * protects in either listener order because the proxy reads req.url when it handles the event.
 * The same pattern as the ^/lucyd proxy is used so /lucydfoo is guarded too.
 */
export function guardLucydRelay(server: GuardServer): void {
  server.middlewares.use((req, res, next) => {
    if (!LUCYD_PATH.test(req.url ?? "") || isLocalRequest(req)) return next();
    res.statusCode = 403;
    res.end("lucyd relay is limited to loopback clients");
  });
  server.httpServer?.prependListener("upgrade", (req, socket) => {
    if (!LUCYD_PATH.test(req.url ?? "") || isLocalRequest(req)) return;
    // destroy() does not stop Vite's own proxy upgrade listener: make its ^/lucyd match
    // fail so it cannot forward the request, whichever listener runs first.
    req.url = "/__lucyd_forbidden";
    socket.destroy();
  });
}

export function lucydLoopbackOnly() {
  const guard = (server: unknown) => guardLucydRelay(server as GuardServer);
  return { name: "lucyd-loopback-only", configureServer: guard, configurePreviewServer: guard } satisfies Plugin;
}

const INSTANCE_PORTS = { min: 21000, max: 21999 } as const;

/** Port of a `/api-port/<port>` request, only inside lucyd's 21000-21999 range. */
export function instancePort(url: string | undefined): number | undefined {
  const match = /^\/api-port\/(\d+)(?:[/?]|$)/.exec(url ?? "");
  const port = match ? Number(match[1]) : NaN;
  return port >= INSTANCE_PORTS.min && port <= INSTANCE_PORTS.max ? port : undefined;
}

/** Proxy entries forwarding `/api-port/<port>` to 127.0.0.1:<port>, for every lucyd instance port. */
export function instanceProxies(): Record<string, ProxyOptions> {
  const entries: Record<string, ProxyOptions> = {};
  for (let port = INSTANCE_PORTS.min; port <= INSTANCE_PORTS.max; port++) {
    entries[`^/api-port/${port}(/|\\?|$)`] = {
      target: `ws://127.0.0.1:${port}`,
      ws: true,
      changeOrigin: true,
      secure: false,
      rewrite: (path) => path.replace(/^\/api-port\/\d+/, ""),
    };
  }
  return entries;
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
  const served = servedOn(panelHost(env));
  const port = parseInt(env.VITE_PORT || "4004");
  const apiPort = env.PORT_API || process.env.PORT_API || "9180";

  return {
    plugins: [react(), lucydLoopbackOnly(), roslibGlobalThis(), addonPackages(), moduleCatalog(), moduleSelection(selectedModules(env)), served.plugin],
    resolve: { alias: { "@panel": SRC } },
    server: {
      fs: { allow: [".", "../addons"] },
      https,
      host: served.host,
      allowedHosts,
      port,
      hmr: https
        ? { protocol: "wss", clientPort: port }
        : undefined,
      proxy: {
        // Per-instance lucy_api (lucyd allocates 21000-21999). One entry per port: Vite's
        // proxy is plain http-proxy, which has no `router` to pick the target per request.
        ...instanceProxies(),
        "^/api/": {
          // Read at each request: robots start and stop while the panel runs.
          get target() {
            return robotApiTarget(apiPort);
          },
          ws: true,
          changeOrigin: true,
          rewrite: (path) => path.replace(/^\/api/, ""),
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
