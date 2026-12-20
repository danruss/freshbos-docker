// Run the production Worker and its SQLite Durable Objects locally. Only the HTTP
// adapter listens outside container loopback. Miniflare's control APIs stay private.
import { readFileSync, readdirSync } from "node:fs";
import { createServer } from "node:http";
import { resolve } from "node:path";
import { pipeline } from "node:stream/promises";
import { Miniflare, Log, LogLevel } from "miniflare";

const root = resolve("worker");
const config = JSON.parse(readFileSync(resolve(root, "worker.config.json"), "utf-8"));
const app = new URL(process.env.APP_URL);
if (app.origin !== process.env.APP_URL || !["https:", "http:"].includes(app.protocol)) {
  throw new Error("APP_URL must be an HTTP or HTTPS origin without a trailing slash");
}
if (!process.env.SETUP_TOKEN || !process.env.SETTINGS_ENCRYPTION_KEY) {
  throw new Error("Missing local secrets. Run ./freshbos init");
}

// Reuse the build's export names, storage bindings, and compatibility flags.
// Do not simulate successful delivery using the development email binding.
const { ASSETS, FILES } = config.env;
const env = { ASSETS, FILES, ENVIRONMENT: { type: "text", value: "production" } };
const settings = [
  "APP_URL",
  "SETUP_TOKEN",
  "SETTINGS_ENCRYPTION_KEY",
  "FRESHBOS_ENCRYPTION_KEY",
  "APP_EVENTS_RETENTION_DAYS",
  "ALLOWED_ORIGINS",
  "UPDATE_CHECK",
  "FRESHBOS_REPOSITORY",
  "ADMIN_SEED_TOKEN",
  "BACKUP_TOKEN",
  "EMAIL_PROVIDER",
  "EMAIL_API_KEY",
  "EMAIL_FROM",
  "SMTP_HOST",
  "SMTP_PORT",
  "SMTP_SECURE",
  "SMTP_USER",
  "SMTP_PASS",
  "SMTP_FROM",
  "STRIPE_SECRET_KEY",
  "STRIPE_PUBLISHABLE_KEY",
  "STRIPE_WEBHOOK_SECRET",
  "PLAID_CLIENT_ID",
  "PLAID_SECRET",
  "PLAID_ENV",
  "PLAID_COUNTRY_CODES",
  "SIMPLEFIN_ALLOWED_HOSTS",
  "SENTRY_DSN",
  "SENTRY_SAMPLE_RATE",
  "SENTRY_TRACES_SAMPLE_RATE",
];
for (const name of settings) {
  const value = process.env[name];
  if (value) env[name] = { type: "text", value };
}

const modulesRoot = resolve(root, "bundle");
const modules = {};
for (const file of readdirSync(modulesRoot, { recursive: true })) {
  if (file.endsWith(".js") || file.endsWith(".mjs")) {
    modules[file] = { type: "esm", contents: readFileSync(resolve(modulesRoot, file)) };
  }
}
const mf = new Miniflare({
  host: "127.0.0.1",
  port: 0,
  cf: false,
  enableDevRegistry: false,
  logRequests: false,
  unsafeLocalExplorer: false,
  log: new Log(LogLevel.WARN),
  resourcePersistencePath: "/data",
  workers: [
    {
      config: {
        name: config.name,
        compatibilityDate: config.compatibilityDate,
        compatibilityFlags: config.compatibilityFlags,
        exports: config.exports,
        env,
        manifest: { mainModule: config.manifest.mainModule, modulesRoot, modules },
        assets: {
          directory: resolve(root, "assets"),
          hasUserWorker: true,
          htmlHandling: "none",
          notFoundHandling: "none",
        },
      },
    },
  ],
});
await mf.ready;

const skip =
  /^(?:mf-|cf-|tailscale-|x-forwarded-|forwarded$|connection$|keep-alive$|proxy-|upgrade$|transfer-encoding$|te$|trailer$|expect$|host$|content-length$)/i;
const server = createServer(async (req, res) => {
  try {
    const host = req.headers.host?.toLowerCase();
    const local = /^(localhost|127\.0\.0\.1)(:\d+)?$/.test(host);
    if (host !== app.host && !local) {
      res.writeHead(421).end("Unexpected host");
      return;
    }
    if (!req.url.startsWith("/") || req.url.startsWith("//")) {
      res.writeHead(400).end();
      return;
    }
    const headers = new Headers();
    for (const [key, value] of Object.entries(req.headers)) {
      if (!skip.test(key)) headers.set(key, value);
    }
    // Use the configured public origin for OAuth, redirects and secure cookies.
    // Never let a client select another origin through a forwarded header.
    const origin = local ? "http://" + host : app.origin;
    headers.set("accept-encoding", "identity");
    const response = await mf.dispatchFetch(origin + req.url, {
      method: req.method,
      headers,
      redirect: "manual",
      body: ["GET", "HEAD"].includes(req.method) ? undefined : req,
      duplex: "half",
    });
    for (const [key, value] of response.headers) {
      if (!skip.test(key) && key !== "set-cookie") res.setHeader(key, value);
    }
    const cookies = response.headers.getSetCookie();
    if (cookies.length) res.setHeader("set-cookie", cookies);
    res.writeHead(response.status);
    if (response.body) await pipeline(response.body, res);
    else res.end();
  } catch (error) {
    console.error("Worker request failed", error.name);
    if (!res.headersSent) res.writeHead(500);
    res.end();
  }
});
server.listen(8787, "0.0.0.0", () => console.log("Freshbos ready at", app.origin));

function stop() {
  server.close(async () => {
    await mf.dispose();
    process.exit(0);
  });
}
process.once("SIGTERM", stop);
process.once("SIGINT", stop);
