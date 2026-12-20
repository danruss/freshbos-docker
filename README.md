# Freshbos for Docker and Tailscale

[Quick start](#quick-start) · [Run FreshExport locally](#run-freshexport-locally) · [Tailscale](#private-tailnet-access) · [Commands](#commands) · [Backups](#back-up-and-restore) · [Troubleshooting](#troubleshooting)

Run [Freshbos](https://github.com/wesbos/freshbos) on one computer and open it from a browser on your private tailnet. This fork keeps the upstream invoicing and accounting app, including multiple businesses. It adds a Docker runtime, private HTTPS, backups and a command-line manager.

**Moving from FreshBooks?** You can [import directly into Freshbos](docs/importing-from-freshbooks.md). For a separate copy of your records, use [FreshExport](https://freshexport.escvt.com/) to download CSV, JSON, or files for Xero and QuickBooks Online right in your browser.

**Beta software.** The Docker runtime uses Miniflare and workerd, Cloudflare's local Workers tooling. Start with sample data, check the numbers and test a restore before relying on it for your books. Keep it private. There is no public proxy in this setup.

## Quick start

Use a macOS or Linux host with Git, Python 3.9+, OpenSSL, a running local Docker engine, Buildx and modern Docker Compose v2. The first build downloads packages and images. You don't need a Cloudflare account, a separate database, Node or pnpm on the host.

```sh
git clone https://github.com/danruss/freshbos-docker.git
cd freshbos-docker
./freshbos up
./freshbos token
```

Open [localhost:8787](http://localhost:8787). Enter the setup token when prompted, create your business and owner login, then save the login and a private copy of `.freshbos/app.env` in a secure location. The token also protects recovery. The settings encryption key in that file must stay with the installation.

**Going straight to Tailscale?** Run `./freshbos tailnet` in place of `./freshbos up`. You can also turn it on later. Both commands generate the secrets once, build the image, start the container in the background and verify health and first-run protection.

**Apple Silicon Mac with Docker Desktop startup trouble?** Run `./docker/mac-engine.sh` before the first start. See [the Mac instructions](#apple-silicon-mac).

## Run FreshExport locally

**Not comfortable running this export online?** Run [FreshExport](https://github.com/danruss/freshexport) on your own computer. It's a separate tool for downloading records. You can use [Freshbos's direct importer](docs/importing-from-freshbooks.md) without installing FreshExport.

With Git and Docker Compose installed, open a terminal in your projects folder and run these commands.

```sh
git clone https://github.com/danruss/freshexport.git
cd freshexport
docker compose up --build
```

If you use this fork's [Apple Silicon helper](#apple-silicon-mac), replace the last command with `docker --context colima-freshbos compose up --build`. With Node.js 22.15+ and OpenSSL 3 or later, you can use `npm start` instead of Docker.

1. Keep the terminal open and visit [https://127.0.0.1:8788/](https://127.0.0.1:8788/) on the same computer. The server generates a temporary HTTPS certificate. If your browser shows a warning, verify that the certificate's SHA-256 fingerprint matches the terminal before continuing.
2. Register `https://127.0.0.1:8788/callback/` in a dedicated FreshBooks developer app. Follow the steps in the local tab. Your browser still connects to FreshBooks, and the sign-in response returns to your computer.
3. Download your files, click **Clear session**, and press **Ctrl+C** in the terminal to stop the server.

See the [FreshExport local setup guide](https://github.com/danruss/freshexport#run-freshexport-locally) for certificate options and updates.

## Private tailnet access

Install [Tailscale](https://tailscale.com/download) on the Docker host and your client devices. Sign into the same tailnet, enable MagicDNS and HTTPS certificates, and allow the intended users to reach the host's HTTPS port in your tailnet policy. The command uses the host's signed-in CLI. It also finds the macOS app when the CLI is outside PATH.

```sh
./freshbos tailnet
./freshbos status
./freshbos token
```

Open the printed HTTPS URL, such as `https://books.example-tailnet.ts.net`. Use that URL for sign-in, sharing and integrations while tailnet mode is on. The first certificate can take a minute. A certificate's hostname can appear in public certificate transparency logs. App access still requires tailnet connectivity and Freshbos authentication, except for Freshbos's own setup and share-link flows.

- Docker publishes only `127.0.0.1:8787`. [Tailscale Serve](https://tailscale.com/docs/reference/tailscale-cli/serve) terminates HTTPS and proxies to that loopback address. Freshbos gets the HTTPS origin for redirects and secure cookies.
- The manager requests a background Serve rule. It never enables Funnel, edits ACLs, tags your device, or stores Tailscale credentials in Docker. Review who can connect in the tailnet policy.
- If port 443 is already used on the tailnet, use `./freshbos tailnet --https-port 8443`. The manager refuses to replace other handlers. Switch back with `./freshbos local` before changing an existing listener.
- Anyone following a client or payment link needs tailnet access. Internet services cannot deliver incoming webhooks to a private endpoint. Plan accordingly before enabling payment or bank integrations.
- The host must stay awake with Docker and Tailscale running. A sleeping laptop cannot serve requests or run scheduled work.

### Named Tailscale Service

For a stable name independent of the device, a tailnet administrator must [define a Service](https://tailscale.com/docs/features/tailscale-services) such as `svc:freshbos` with TCP 443 and authorize a **tagged** host. A personal device signed in as a user can use the normal `./freshbos tailnet` command above.

```sh
./freshbos tailnet --service freshbos
```

Approve the host advertisement in the Tailscale admin console if required, grant the intended users access, then run `./freshbos status`. If the first health check timed out waiting for approval, rerun `./freshbos up`. Use a single host with the data volume. Multiple independent replicas would have different books.

## Commands

Run these from the checkout. Use the manager consistently so that the selected engine, volume and URL stay together.

| Command                                  | Action                                                                                                                                        |
| ---------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------- |
| `./freshbos init`                        | Generate private settings and local state without starting Docker. Set `FRESHBOS_PORT=8877` on this first invocation to change the host port. |
| `./freshbos up`                          | Build and start, retaining the saved mode. Also applies changes to `.freshbos/app.env`.                                                       |
| `./freshbos tailnet`                     | Start or switch to private HTTPS on the host.                                                                                                 |
| `./freshbos local`                       | Remove this installation's Serve listener and switch to localhost.                                                                            |
| `./freshbos token`                       | Print only the owner setup and recovery token.                                                                                                |
| `./freshbos status`                      | Show the container, volume, version, commit and active URL. Verify the endpoint.                                                              |
| `./freshbos logs`                        | Show the last 100 container log lines. Redact private details before sharing.                                                                 |
| `./freshbos backup`                      | Pause a running container, archive the data, validate the archive and restart the container.                                                  |
| `./freshbos restore backups/FILE.tar.gz` | Restore a trusted archive to a new volume and start from it. Preserve the old volume.                                                         |
| `./freshbos update`                      | Back up, fast-forward from this fork's main branch and rebuild.                                                                               |
| `./freshbos down`                        | Remove the managed Serve rule and stop the app. Keep the volume. Use `tailnet` to share again.                                                |
| `./freshbos test`                        | Run the Serve checks and disposable Docker integration tests.                                                                                 |

### Apple Silicon Mac

If Docker already works, use the quick start. With the Docker CLI and Compose/Buildx plugins installed but the engine unavailable, this optional helper provides a dedicated VM.

```sh
./docker/mac-engine.sh
./freshbos tailnet
```

The helper downloads pinned ARM64 releases of Colima and Lima, verifies their SHA-256 checksums and installs them under `.freshbos/tools`. It creates the `freshbos` profile with 4 CPUs, 6 GiB RAM, a 24 GiB data disk and no directory mounts. It leaves the default Docker context and SSH config alone. The manager remembers `colima-freshbos` via `.freshbos/use-colima`. For direct inspection use `docker --context colima-freshbos ps`.

After a reboot, run `./freshbos up` to bring the engine and saved service back. To start this VM automatically on future macOS logins, run `./docker/mac-login.py install`. This optional user LaunchAgent runs the engine helper from the current checkout. Keep the checkout in place. Set Tailscale to open at login as well. Docker restarts the container unless it was stopped. Run `./docker/mac-login.py remove` to disable the login item. Check `.freshbos/login.log` for startup errors.

To free VM resources, first run `./freshbos down`, then `PATH="$PWD/.freshbos/tools/bin:$PATH" .freshbos/tools/bin/colima stop --profile freshbos`. Keep the profile and its disk. A different Docker engine has its own volumes.

## Configuration and storage

The Dockerfile builds the production Worker with the upstream lockfile. The runtime loads the resulting Worker manifest, SQLite Durable Object exports and static assets. A small Node adapter passes requests to a loopback-only Miniflare process. The container runs as an unprivileged user and restarts with Docker unless explicitly stopped.

| Location                         | Contents                                                                                                                         |
| -------------------------------- | -------------------------------------------------------------------------------------------------------------------------------- |
| `.freshbos/app.env`              | Generated `SETUP_TOKEN`, `SETTINGS_ENCRYPTION_KEY` and optional app settings. File permissions are 0600.                         |
| `.freshbos/state.json`           | Selected port, URL, data volume and managed Serve rule.                                                                          |
| Docker volume mounted at `/data` | Sign-ins, business databases and local R2 storage for receipts, logos and attachments. Default volume is `freshbos-docker_data`. |
| `backups/`                       | Private volume archives. Store copies off the machine.                                                                           |

Use one checkout per engine. Avoid `docker compose down -v`, deleting the VM, or pruning volumes. These can destroy your books. Keep `.freshbos/` and backups out of Git. Both are excluded from Docker builds.

Configure integrations in Settings or add supported variables to `.freshbos/app.env`, then run `./freshbos up`. See [the runtime allowlist](docker/server.mjs) and [configuration guide](docs/configuration.md). The manager sets `APP_URL` and uses production mode. The upstream GitHub release banner is disabled by default via `UPDATE_CHECK=off` because the Docker fork has its own update process. Leave admin and backup API tokens unset unless needed.

Cloudflare-hosted Email Routing, Email Service, Workers AI and managed point-in-time recovery are unavailable locally. Use a supported external provider where appropriate. Optional providers can send information off the machine when configured. The container's local storage and alarm scheduling depend on the local runtime. Keep your own backups.

## Back up and restore

```sh
./freshbos backup
ls -lh backups/
./freshbos restore backups/FILE.tar.gz
./freshbos status
```

Replace `FILE.tar.gz` with the desired archive name. **The archive contains sensitive data and is unencrypted.** Store it in protected storage and save `.freshbos/app.env` separately. The full volume backup covers the directory database, every business and uploaded files. A database-only export can omit attachments. Schedule `./freshbos backup` with your host scheduler if desired. Allow brief downtime and avoid overlapping backups, restores and upgrades.

For another machine, clone this fork at the same revision, run `./freshbos init`, then replace the freshly generated `.freshbos/app.env` with the original private copy **before starting**. Copy the archive and run the restore command. Verify login, reports and attachments before switching traffic. Re-enable Tailscale there if needed.

Restore validates archive paths and file types, then extracts to a fresh volume. The previous volume name is printed. For rollback, stop the app with `./freshbos down`, set the `volume` field in `.freshbos/state.json` to that saved name, check out the matching code revision and run `./freshbos up` or `./freshbos tailnet`. Keep enough free space for both copies.

## Updating and testing

`./freshbos update` requires a clean checkout and pulls this fork's `origin/main`. It keeps the data volume and settings. Read the [upstream release notes](https://github.com/wesbos/freshbos/releases) for migrations before upgrading. Docker hosts must rebuild after merging changes on GitHub.

For maintainers, the upstream update script can merge a new release or track upstream main on a review branch. Resolve conflicts, review the runtime bindings and run checks before publishing.

```sh
git switch -c sync-freshbos
FRESHBOS_UPSTREAM_BRANCH=main bash scripts/update-freshbos.sh
./freshbos test
```

The test command creates its own Compose project, random local port, credentials and volumes. It exercises setup, sign-in, CSRF protection, reports, a client and an upload. It replaces the container, restores an archive to a separate volume, checks the session and receipt bytes, then removes the test containers and volumes. The Tailscale checks use fixtures and require no real account.

For upstream development, see [CONTRIBUTING.md](CONTRIBUTING.md). Run `pnpm install`, `pnpm run check`, `pnpm test` and `pnpm run build` using Node 24.22+ in the 24.x line and the package manager pinned in `package.json`. The original Cloudflare deployment remains available in [the upstream guide](docs/deploy-cloudflare.md).

## Troubleshooting

- **Docker unavailable** — Check `docker info` and `docker compose version`. On Apple Silicon the optional helper above uses a separate context.
- **Local port in use** — Run `./freshbos down`, change `port` in `.freshbos/state.json`, then start the desired mode again.
- **HTTPS unavailable** — Check `tailscale status`, `tailscale serve status`, HTTPS certificate support, DNS, access rules and host approval. On macOS the CLI may be `/Applications/Tailscale.app/Contents/MacOS/Tailscale`. Run `./freshbos status` after certificate issuance.
- **Handler conflict** — Inspect Serve and Funnel before changing anything. The manager refuses to overwrite or remove an unfamiliar handler. Avoid resetting all rules.
- **Login or blank page** — Use the exact URL printed by `./freshbos status`, check the logs and verify the original key is still present. Clear site data after switching origins if a cached page persists.
- **Missing books** — Stop before completing setup again. Verify the selected Docker context, volume and `.freshbos/state.json`. Restore a known-good backup if necessary.

## Freshbos tour

![The Freshbos dashboard: outstanding invoices and a profit and loss chart](docs/screenshots/dashboard.png)

In the short tour, create an invoice, share it, see what the client sees, then
check the profit and loss report ([MP4 version](docs/tour.mp4)).

![Tour: dashboard, new invoice, share link, client portal, reports](docs/tour.gif)

All screenshots use fictional demo data from `pnpm run seed:demo`.

## Features

- **Invoices and estimates:** taxes, discounts, deposits, partial payments, attachments, and a client portal where clients view, accept, comment and pay
- **Agreements** your clients e-sign, with templates, several signers, a countersignature and a signed PDF with an audit trail ([docs](docs/agreements.md))
- **Recurring invoices** issued and emailed on schedule, with automatic card charging ([docs](docs/recurring-invoices.md))
- **Reminders and late fees**, payment receipts and owner notifications
- **Payments** recorded by hand or through Stripe or PayPal, with refunds, AutoPay (cards and bank accounts) and Charge card
- **Expenses:** receipt scanning, emailed-in receipts, AI categorization and recurring expenses ([receipts](docs/receipts.md), [AI](docs/ai-categorization.md), [recurring](docs/recurring-expenses.md))
- **Time tracking, projects and retainers**
- **Reports, accounting and bank reconciliation**, with bank feeds through Plaid or SimpleFIN
- **Documents in 15 languages**, per client (all of FreshBooks' languages)
- **Team accounts** with roles and two-factor sign-in
- **[Several businesses](docs/multiple-businesses.md)** under one login, with a role in each (FreshBooks: the business menu)
- **[Connect your AI assistant](docs/mcp.md)** (Claude, ChatGPT, Codex, Cursor and more) over MCP to ask about your books, run reports and draft invoices
- **[Webhooks](docs/webhooks.md)** for Zapier, Make, n8n and your own apps
- **[Import from FreshBooks](docs/importing-from-freshbooks.md)**, including [your clients' saved cards from FreshBooks Payments](docs/moving-saved-cards-from-freshbooks.md), and [how Freshbos compares feature by feature](docs/freshbooks-parity.md)

Email, Stripe, PayPal and bank feeds stay off until you configure them.

## Screenshots

Click a thumbnail for the full-size image.

<table>
  <tr>
    <td align="center"><a href="docs/screenshots/onboarding.png"><img src="docs/screenshots/onboarding.png" width="260" alt="First-run setup"></a><br>First-run setup</td>
    <td align="center"><a href="docs/screenshots/dashboard.png"><img src="docs/screenshots/dashboard.png" width="260" alt="Dashboard"></a><br>Dashboard</td>
    <td align="center"><a href="docs/screenshots/invoices.png"><img src="docs/screenshots/invoices.png" width="260" alt="Invoices"></a><br>Invoices</td>
  </tr>
  <tr>
    <td align="center"><a href="docs/screenshots/invoice-detail.png"><img src="docs/screenshots/invoice-detail.png" width="260" alt="Invoice"></a><br>Invoice</td>
    <td align="center"><a href="docs/screenshots/client-portal.png"><img src="docs/screenshots/client-portal.png" width="260" alt="Client portal (what your client sees)"></a><br>Client portal (what your client sees)</td>
    <td align="center"><a href="docs/screenshots/estimates.png"><img src="docs/screenshots/estimates.png" width="260" alt="Estimates"></a><br>Estimates</td>
  </tr>
  <tr>
    <td align="center"><a href="docs/screenshots/expenses.png"><img src="docs/screenshots/expenses.png" width="260" alt="Expenses"></a><br>Expenses</td>
    <td align="center"><a href="docs/screenshots/time-tracking.png"><img src="docs/screenshots/time-tracking.png" width="260" alt="Time tracking"></a><br>Time tracking</td>
    <td align="center"><a href="docs/screenshots/project.png"><img src="docs/screenshots/project.png" width="260" alt="Projects"></a><br>Projects</td>
  </tr>
  <tr>
    <td align="center"><a href="docs/screenshots/report-profit-loss.png"><img src="docs/screenshots/report-profit-loss.png" width="260" alt="Profit and loss report"></a><br>Profit and loss report</td>
    <td align="center"><a href="docs/screenshots/settings.png"><img src="docs/screenshots/settings.png" width="260" alt="Settings"></a><br>Settings</td>
  </tr>
</table>

## Docs

- [Deploying to Cloudflare](docs/deploy-cloudflare.md): free accounts, custom domains, backups
- [Configuration](docs/configuration.md): environment variables, email, Stripe, PayPal
- [Error tracking with Sentry](docs/configuration.md#error-tracking-sentry): optional, off unless you set your own `SENTRY_DSN`
- [Updating](docs/updating.md)
- [Importing from FreshBooks](docs/importing-from-freshbooks.md) and [FreshBooks feature parity](docs/freshbooks-parity.md)
- [Multiple businesses](docs/multiple-businesses.md): creating, switching, inviting existing logins
- [Connecting AI assistants (MCP)](docs/mcp.md)
- [Agreements](docs/agreements.md) · [Recurring invoices](docs/recurring-invoices.md) · [Recurring expenses](docs/recurring-expenses.md) · [Receipts](docs/receipts.md) · [AI categorization](docs/ai-categorization.md)
- [API architecture](docs/api-architecture.md) and [Contributing](CONTRIBUTING.md)

Built with TanStack Start, Vite, Drizzle and SQLite on the Workers runtime.

## License

[MIT](LICENSE)
