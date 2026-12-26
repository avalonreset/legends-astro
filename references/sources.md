# Primary sources and version ledger

Observed and verified on **2026-12-26**.

## 1. Upstream package versions (npm registry)

| Package | Latest Version (2026-12-26) | Canary / Scaffold Baseline | Node Engines / Peer | License |
|---|---|---|---|---|
| `astro` | `7.5.3` | `7.5.3` | `>=22.23.4` | MIT (Fred K. Schott 2021) |
| `create-astro` | `5.3.3` | `5.3.3` | `>=22.23.4` | MIT |
| `@astrojs/check` | `0.9.12` | `0.9.12` | Peer `typescript ^5 \|\| ^6` | MIT |
| `@astrojs/mdx` | `8.2.1` | `8.2.x` | `>=22.23.4`, peer `astro ^7.5.0` | MIT |
| `@astrojs/sitemap` | `3.7.8` | `^3.7.8` | Astro v7 peer | MIT |
| `@astrojs/rss` | `4.0.20` | `4.0.x` | Astro v7 peer | MIT |
| `@astrojs/node` | `11.2.2` | `11.2.x` | Peer `astro ^7.5.0` | MIT |
| `@astrojs/cloudflare` | `15.0.0` | `15.0.x` | Peer `astro ^7.5.0`; uses `cf` + `cloudflare.config.ts` | MIT |
| `cf` (Cloudflare CLI) | `1.4.0` | `1.4.x` | `>=22.19.0` (replaces `wrangler` in `@astrojs/cloudflare@15+`) | MIT / Apache-2.0 |
| `@cloudflare/vite-plugin` | `2.2.3` | `2.2.x` | Peer `vite ^7 \|\| ^8` | MIT / Apache-2.0 |
| `@astrojs/upgrade` | `0.8.1` | `0.8.1` | `>=22.23.4` | MIT |
| `sharp` (override) | `0.35.5` | `^0.35.5` | `>=20.9.0` | Apache-2.0 |
| `undici` (override) | `8.13.1` | `^8.13.1` | `>=22.19.0` | MIT |

## 2. Vendored official documentation snapshot

- **Repository:** `https://github.com/withastro/docs`
- **Commit:** `ebc639ee5894122ce5c7e9ea96daed64a48e5f29` (`2026-12-23T12:37:23Z`)
- **Prior snapshot commit:** `7f32508fbe63450b15ff4503a7062c847e1cd0e5` (`2026-11-25T13:19:10Z`)
- **License:** MIT (`Copyright (c) 2022 withastro`), preserved in `vendor/astro-docs/LICENSE` and `vendor/astro-docs/NOTICE`.
- **Integrity manifest:** `vendor/astro-docs/manifest.json` (53 upstream MDX files including all official `migrate-to-astro/` guides + `LICENSE`, `NOTICE`, `README.md` = 56 files verified via `node scripts/verify-sources.mjs`).
- **Key refreshed guides (2026-12-26):** `src/content/docs/en/guides/integrations-guide/cloudflare.mdx` and `src/content/docs/en/guides/deploy/cloudflare.mdx` (updated for `@astrojs/cloudflare@15.0.0`, `cf` CLI, `cloudflare.config.ts`, removed `wrangler` / `configPath`), plus `from-wordpress.mdx`, `troubleshooting.mdx`, and Astro 7.5 reference updates.

## 3. Verified upstream live endpoints and negative probes (2026-12-26)

- `https://registry.npmjs.org/astro/latest` -> HTTP 200 (`version: "7.5.3"`, `engines.node: ">=22.23.4"`).
- `https://registry.npmjs.org/@astrojs/cloudflare/latest` -> HTTP 200 (`version: "15.0.0"`, `peerDependencies.astro: "^7.5.0"`).
- `https://api.github.com/repos/withastro/docs/commits/main` -> HTTP 200 (`ebc639ee5894122ce5c7e9ea96daed64a48e5f29`).
- `https://mcp.docs.astro.build/mcp` -> Streamable HTTP MCP server (HTTP 405 on HEAD, `allow: POST`, exposes `search_astro_docs`).
- `https://docs.astro.build/llms.txt` and `https://docs.astro.build/llms-full.txt` -> HTTP 404 NotFound (verified `2026-12-26`; do not use in agent instructions).
