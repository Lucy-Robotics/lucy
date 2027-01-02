import fs from "fs";
import net from "net";
import os from "os";
import path from "path";
import type { PreviewServer, Plugin, ViteDevServer } from "vite";

const LOCALHOST = "127.0.0.1";
const EVERY_NETWORK = "0.0.0.0";

type Env = Record<string, string | undefined>;

function dataDir(env: Env): string {
  const explicit = env.LUCY_DATA_DIR?.trim();
  if (explicit) return explicit.replace(/^~(?=\/)/, os.homedir());
  const xdg = env.XDG_DATA_HOME?.trim() ?? "";
  return path.join(path.isAbsolute(xdg) ? xdg : path.join(os.homedir(), ".local", "share"), "lucy");
}

export function panelHost(env: Env): string {
  const file = path.join(dataDir(env), "panel_host");
  const saved = fs.existsSync(file) ? fs.readFileSync(file, "utf8").trim() : "";
  if (net.isIPv4(saved)) return saved;
  const fallback = env.LUCY_PANEL_HOST?.trim() || LOCALHOST;
  if (!net.isIPv4(fallback)) throw new Error(`LUCY_PANEL_HOST ${fallback} is not an IPv4 address`);
  return fallback;
}

export function servedOn(host: string): { host: string; plugin: Plugin } {
  const alsoOn = host === LOCALHOST || host === EVERY_NETWORK ? undefined : host;
  const open = ({ httpServer }: ViteDevServer | PreviewServer) => {
    httpServer?.once("listening", () => {
      const { port } = httpServer.address() as net.AddressInfo;
      const extra = net.createServer((socket) => httpServer.emit("connection", socket));
      extra.on("error", (error) => console.error(`Control Panel: not open on ${alsoOn}:${port}, ${error.message}`));
      extra.listen(port, alsoOn);
      httpServer.once("close", () => extra.close());
    });
  };
  return {
    host: alsoOn ? LOCALHOST : host,
    plugin: { name: "panel-host", ...(alsoOn && { configureServer: open, configurePreviewServer: open }) },
  };
}
