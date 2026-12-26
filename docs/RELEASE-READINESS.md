# Release readiness

Release: `legends-astro` 0.4.2. Release date: 2026-12-26.

Status: `0.4.2` refresh release upgrading the Astro baseline and canary lock to `astro@7.5.3` (`@astrojs/sitemap@^3.7.8`), refreshing the vendored `withastro/docs` snapshot to commit `ebc639ee5894122ce5c7e9ea96daed64a48e5f29` (`2026-12-23T12:37:23Z`), adding read-only `@astrojs/cloudflare@15.0.0` (`cloudflare.config.ts`, `cf` CLI, `astro ^7.5.0` peer floor, removed `configPath`, `.cloudflare/output/v1/`) diagnostics in `doctor` and `source-audit`, and wiring `--site` sitemap + `public/robots.txt` support across `clone` and `editorial` scaffolds. Verified across offline Python unit tests, Node doctor and source-manifest negative tests, canary `astro@7.5.3` build and parity verification, and scaffold build verification.

| Gate | State |
|---|---|
| Complete agency lifecycle: Day-1 starter (`init`, `scaffold --mode starter`), multi-framework / WordPress / Webflow / HTML migration (`capture`, `vendor-assets`, `scaffold`, `source-audit`, `ingest`), Day-2 publishing (`post`), regression manifest gate and Visual Digital Twin (`verify-build --baseline`, `twin`, `twin-diff`) | Completed with zero mandatory pip/npm dependencies |
| Shared security & EDR guardrails (`net_safety.py`: CWE-918 SSRF/DNS-rebinding pinning, CWE-59 symlink refusal, CWE-22 containment, CWE-776 XXE refusal, Windows CFA refusal) | Completed and verified in hermetic unit tests |
| Official-source knowledge vault (`vendor/astro-docs/` commit `ebc639ee5894122ce5c7e9ea96daed64a48e5f29`, 53 MDX guides / 56 manifest files including all official `migrate-to-astro/` guides plus RSS, MDX, CMS, and updated Cloudflare `cf` / `cloudflare.config.ts` Deploy guides), `legends.knowledge-pack/v1` pack (12 files), agency starter and publishing runbooks, and migration receipt template | Completed and verified through `scripts/verify-sources.mjs` and `knowledge-pack --check` |
| Attribution and MIT license | Completed (`LICENSE`, `NOTICE`, `THIRD_PARTY_NOTICES.md`, `vendor/astro-docs/LICENSE`) |
| House banner, social image, and 7 `r1` SVG architecture cards | Rendered and verified by `scripts/check_release.py` |
| Offline behavior tests | Passed Python `unittest` suite (`tests/`), Node `verify-sources.mjs` (4 negative tamper/escape self-tests), and Node `test-doctor.mjs` |
| Canary Astro v7.5.3 build and handler parity | Passed `astro@7.5.3` build (4 static routes), `test-canary-static.mjs`, `test-handler-parity.mjs`, and `legends-astro verify-build` |
| Clean wheel and source installation | Passed isolated wheel resource smoke check (`smoke_installed_resources.py`) |
| Router recipe and catalog candidate | `skills/cto-legends/SKILL.md` matches canonical `cto-legends` `SKILL.md` SHA-256 (`843ecc65238478541ff0a965814c772e1073d8e7631858bd4146dce67a9a81a1`); candidate catalog entry updated in `docs/catalog-entry.candidate.json` |
| Linux/macOS/Windows hosted CI | Configured in `.github/workflows/checks.yml` across `ubuntu-latest`, `windows-latest`, and `macos-latest` |
