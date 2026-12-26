"""Hermetic fixture-based tests for WordPress -> Astro migration paths that lose client data when wrong.

Fixtures live in tests/fixtures/wordpress/ and are small synthetic exports (no real client sites, no network).
Covers: WXR/REST import of posts, pages and media; redirect maps; unicode slugs; shortcodes; SEO meta
carry-over; sitemap/robots output; Astro v7 config generation.

The KnownDataLossBugTests / "BL-047 Bn" tests are regression locks for data-loss bugs fixed in 0.4.1.
"""

from __future__ import annotations

import json
import re
import tempfile
import unittest
from pathlib import Path

from legends_astro.auditor import audit_source, ingest_source_to_astro, verify_build
from legends_astro.scaffold import scaffold_astro_project

FIXTURES = Path(__file__).resolve().parent / "fixtures" / "wordpress"
WXR_SITE = FIXTURES / "wxr-1.2-site.xml"
WXR_LEGACY = FIXTURES / "wxr-1.1-legacy.xml"
WXR_PLAIN = FIXTURES / "wxr-plain-permalinks.xml"
WXR_SEO_VARS = FIXTURES / "wxr-seo-template-vars.xml"
REST_JSON = FIXTURES / "wp-rest-posts.json"
WXR_PLAIN_EDGE = FIXTURES / "wxr-plain-permalinks-edge.xml"


def _pages_by_slug(contract: dict) -> dict[str, dict]:
    return {p["slug"]: p for p in contract["pages"]}


def _ingest_apply(src: Path, out: Path) -> dict:
    preview = ingest_source_to_astro(src, out, apply=False)
    return ingest_source_to_astro(src, out, apply=True, confirm_plan=preview["planSha256"])


def _scaffold_apply(src: Path, out: Path, **kwargs) -> dict:
    preview = scaffold_astro_project(source_path=src, output_dir=out, apply=False, **kwargs)
    return scaffold_astro_project(
        source_path=src, output_dir=out, apply=True, confirm_plan=preview["planSha256"], **kwargs
    )


def _frontmatter(md_text: str) -> dict[str, object]:
    m = re.match(r"^---\n(.*?)\n---\n", md_text, re.DOTALL)
    assert m, "missing frontmatter"
    out: dict[str, object] = {}
    for line in m.group(1).splitlines():
        key, _, raw = line.partition(": ")
        out[key] = json.loads(raw) if raw[:1] in ('"', "[", "{", "n", "t", "f") else raw
    return out


class WxrImportTests(unittest.TestCase):
    """WXR 1.2 import of posts, pages, media, taxonomies and statuses."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.contract = audit_source(WXR_SITE, base_url="https://fixture-bakery.example")
        cls.pages = _pages_by_slug(cls.contract)

    def test_source_kind_and_counts(self) -> None:
        self.assertEqual(self.contract["sourceKind"], "wordpress-xml")
        s = self.contract["summary"]
        # 8 content items; attachment + nav_menu_item are excluded from pages.
        self.assertEqual(s["pageCount"], 8)
        self.assertEqual(s["publishedCount"], 5)
        self.assertEqual(s["draftCount"], 3)
        self.assertEqual(s["attachmentCount"], 1)
        self.assertEqual(s["postTypes"], ["page", "post"])
        self.assertNotIn("menu", self.pages)
        self.assertNotIn("hero-croissant", self.pages)
        self.assertEqual(self.contract["triage"]["detectedPlatform"], "wordpress")

    def test_non_publish_statuses_become_drafts(self) -> None:
        self.assertEqual(self.pages["summer-menu-teaser"]["status"], "draft")  # future
        self.assertEqual(self.pages["staff-handbook"]["status"], "draft")  # private
        never_published = [p for p in self.contract["pages"] if p["title"] == "Unreleased Wholesale Pricing"]
        self.assertEqual(len(never_published), 1)
        self.assertEqual(never_published[0]["status"], "draft")  # never-published draft (empty post_name)
        for slug in ("home", "about-us", "spring-menu-launch"):
            self.assertEqual(self.pages[slug]["status"], "publish")

    def test_post_fields_carry_over(self) -> None:
        post = self.pages["spring-menu-launch"]
        self.assertEqual(post["route"], "/2024/03/spring-menu-launch/")
        self.assertEqual(post["alternateRoutes"], ["/2024/03/spring-menu-launch"])
        self.assertEqual(post["postType"], "post")
        self.assertEqual(post["author"], "baker")
        self.assertEqual(post["pubDate"], "2024-03-01T10:00:00")
        self.assertEqual(post["categories"], ["News"])
        self.assertEqual(post["tags"], ["Pastry", "Seasonal"])
        self.assertEqual(post["taxonomies"], {"product_cat": ["Croissants"]})
        self.assertEqual(post["canonical"], "https://fixture-bakery.example/2024/03/spring-menu-launch/")

    def test_featured_image_resolves_through_attachment_id(self) -> None:
        self.assertEqual(
            self.pages["spring-menu-launch"]["featuredImage"],
            "https://fixture-bakery.example/wp-content/uploads/2024/03/hero-croissant.jpg",
        )

    def test_seo_meta_precedence(self) -> None:
        about = self.pages["about-us"]
        # Yoast title beats raw title; Yoast metadesc beats excerpt.
        self.assertEqual(about["title"], "About Fixture Bakery | Family Bakers")
        self.assertEqual(about["rawTitle"], "About Us")
        self.assertEqual(about["metaDescription"], "Meet the family behind Fixture Bakery.")
        # Rank Math description is honoured too.
        self.assertEqual(
            self.pages["spring-menu-launch"]["metaDescription"],
            "Spring pastries, seasonal croissants and pre-orders.",
        )

    def test_gutenberg_comments_stripped_and_headings_kept(self) -> None:
        home_md = self.pages["home"]["markdownBody"]
        self.assertNotIn("wp:heading", home_md)
        self.assertNotIn("<!--", home_md)
        self.assertIn("# Welcome to Fixture Bakery", home_md)
        self.assertIn("Fresh bread daily.", home_md)

    def test_shortcodes_reported_and_caption_image_preserved(self) -> None:
        self.assertEqual(
            self.contract["triage"]["shortcodes"], ["[caption]", "[contact-form-7]", "[gallery]"]
        )
        md = self.pages["spring-menu-launch"]["markdownBody"]
        # The image inside [caption] must survive conversion (media loss is silent otherwise).
        self.assertIn(
            "![Hero croissant](https://fixture-bakery.example/wp-content/uploads/2024/03/hero-croissant.jpg)", md
        )
        self.assertIn("The hero croissant", md)
        self.assertIn("Order ahead below.", md)

    def test_unicode_slugs_keep_percent_encoded_routes(self) -> None:
        cafe = self.pages["caf%c3%a9-cr%c3%a8me"]
        self.assertEqual(cafe["route"], "/caf%c3%a9-cr%c3%a8me/")
        self.assertEqual(cafe["title"], "Café Crème Guide")
        jp = self.pages["%e3%83%91%e3%83%b3%e3%81%ae%e6%97%a5"]
        self.assertEqual(jp["route"], "/%e3%83%91%e3%83%b3%e3%81%ae%e6%97%a5/")
        self.assertIn("毎月12日", jp["markdownBody"])


class RestJsonImportTests(unittest.TestCase):
    """WP REST API (wp/v2 + _embed + yoast_head_json) import."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.contract = audit_source(REST_JSON)
        cls.pages = _pages_by_slug(cls.contract)

    def test_source_kind_and_counts(self) -> None:
        self.assertEqual(self.contract["sourceKind"], "wordpress-json")
        self.assertEqual(self.contract["summary"]["pageCount"], 4)
        self.assertEqual(self.contract["summary"]["publishedCount"], 3)
        self.assertEqual(self.contract["summary"]["draftCount"], 1)

    def test_embedded_fields_and_yoast_carry_over(self) -> None:
        post = self.pages["spring-menu-launch"]
        self.assertEqual(post["title"], "Spring Menu Launch | Fixture Bakery")
        self.assertEqual(post["rawTitle"], "Spring Menu – Launch")  # &#8211; decoded
        self.assertEqual(post["metaDescription"], "Spring pastries, seasonal croissants and pre-orders.")
        self.assertEqual(post["author"], "Fixture Baker")
        self.assertEqual(post["categories"], ["News"])
        self.assertEqual(post["tags"], ["Pastry", "Seasonal"])
        self.assertEqual(
            post["featuredImage"], "https://fixture-bakery.example/wp-content/uploads/2024/03/hero-croissant.jpg"
        )
        self.assertEqual(post["jsonLdCount"], 1)
        self.assertEqual(post["canonical"], "https://fixture-bakery.example/2024/03/spring-menu-launch/")
        self.assertIn("![Hero croissant](", post["markdownBody"])
        self.assertEqual(self.contract["triage"]["shortcodes"], ["[contact-form-7]"])

    def test_excerpt_fallback_strips_tags(self) -> None:
        self.assertEqual(self.pages["about-us"]["metaDescription"], "Family bakery since 1999.")

    def test_excerpt_fallback_decodes_html_entities(self) -> None:
        # REGRESSION (BL-047 B4): REST excerpt.rendered is HTML; entities leak into the meta description verbatim.
        self.assertEqual(
            self.pages["caf%c3%a9-cr%c3%a8me"]["metaDescription"], "It’s all about the crema …"
        )


class IngestOutputTests(unittest.TestCase):
    """ingest --apply output: Content Layer entries, frontmatter, redirect map."""

    def test_wxr_ingest_entries_frontmatter_and_redirects(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            res = _ingest_apply(WXR_SITE, out)
            self.assertTrue(res["applied"])
            pages_dir = out / "src" / "content" / "pages"
            names = sorted(p.name for p in pages_dir.glob("*.md"))
            # One file per content item; unicode slugs get ASCII-safe, unique filenames.
            self.assertEqual(len(names), 8)
            self.assertIn("caf-c3-a9-cr-c3-a8me.md", names)
            self.assertIn("e3-83-91-e3-83-b3-e3-81-ae-e6-97-a5.md", names)

            about = _frontmatter((pages_dir / "about-us.md").read_text(encoding="utf-8"))
            self.assertEqual(about["title"], "About Fixture Bakery | Family Bakers")
            self.assertEqual(about["description"], "Meet the family behind Fixture Bakery.")
            self.assertEqual(about["legacyRoute"], "/about-us/")
            self.assertEqual(about["canonicalUrl"], "https://fixture-bakery.example/about-us/")

            post = _frontmatter((pages_dir / "spring-menu-launch.md").read_text(encoding="utf-8"))
            self.assertEqual(post["categories"], ["News"])
            self.assertEqual(post["tags"], ["Pastry", "Seasonal"])
            self.assertEqual(
                post["featuredImage"], "https://fixture-bakery.example/wp-content/uploads/2024/03/hero-croissant.jpg"
            )

            jp_text = (pages_dir / "e3-83-91-e3-83-b3-e3-81-ae-e6-97-a5.md").read_text(encoding="utf-8")
            self.assertEqual(_frontmatter(jp_text)["title"], "パンの日")
            self.assertEqual(_frontmatter(jp_text)["legacyRoute"], "/%e3%83%91%e3%83%b3%e3%81%ae%e6%97%a5/")

            for draft_file in ("summer-menu-teaser.md", "staff-handbook.md"):
                self.assertIn("draft: true", (pages_dir / draft_file).read_text(encoding="utf-8"))

            redirects_path = out / "public" / "_redirects"
            redirects = redirects_path.read_text(encoding="utf-8").splitlines() if redirects_path.is_file() else []
            # REGRESSION (BL-047 battle): slash-only rules (/about-us -> /about-us/) are self-loops on
            # Cloudflare Pages and failed verify-build's redirect_loop check on every WordPress import.
            for slash_only in ("/about-us /about-us/ 301", "/2024/03/spring-menu-launch /2024/03/spring-menu-launch/ 301"):
                self.assertNotIn(slash_only, redirects)
            # Drafts, scheduled and private content must never get public redirect rules.
            joined = "\n".join(redirects)
            for hidden in ("summer-menu-teaser", "staff-handbook", "?p=13"):
                self.assertNotIn(hidden, joined)
            for line in redirects:
                src, dst, code = line.split(" ")
                self.assertEqual(code, "301")
                self.assertNotEqual(src.rstrip("/"), dst.rstrip("/"))

            contract = json.loads((out / "migration-contract.json").read_text(encoding="utf-8"))
            self.assertEqual(contract["sourceKind"], "wordpress-xml")
            self.assertEqual(len(contract["pages"]), 8)

    def test_ingest_plan_is_deterministic(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            a = ingest_source_to_astro(WXR_SITE, Path(tmp) / "site", apply=False)
            b = ingest_source_to_astro(WXR_SITE, Path(tmp) / "site", apply=False)
            self.assertEqual(a["planSha256"], b["planSha256"])

    def test_ingest_refuses_overwrite_without_flag(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            _ingest_apply(WXR_SITE, out)
            preview = ingest_source_to_astro(WXR_SITE, out, apply=False)
            with self.assertRaises(FileExistsError):
                ingest_source_to_astro(WXR_SITE, out, apply=True, confirm_plan=preview["planSha256"])

    def test_ingest_preserves_pub_date(self) -> None:
        # REGRESSION (BL-047 B5): the ingest Content Layer schema declares pubDate, but ingest never writes it,
        # so every migrated post loses its publish date (and isPublished() cannot hold back future posts).
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            _ingest_apply(WXR_SITE, out)
            fm = _frontmatter(
                (out / "src" / "content" / "pages" / "spring-menu-launch.md").read_text(encoding="utf-8")
            )
            self.assertIn("pubDate", fm)


class EditorialScaffoldTests(unittest.TestCase):
    """scaffold --mode editorial from WXR: Astro v7 config, slugParam for unicode, staging robots."""

    def test_astro_v7_config_and_unicode_slug_params(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            _scaffold_apply(WXR_SITE, out, mode="editorial", site_url="https://fixture-bakery.example/")
            cfg = (out / "astro.config.mjs").read_text(encoding="utf-8")
            self.assertIn('import { defineConfig } from "astro/config";', cfg)
            self.assertIn('site: "https://fixture-bakery.example",', cfg)  # trailing slash trimmed
            self.assertIn('output: "static",', cfg)
            self.assertIn('trailingSlash: "always",', cfg)
            self.assertIn('format: "directory",', cfg)

            content_cfg = (out / "src" / "content.config.ts").read_text(encoding="utf-8")
            self.assertIn('from "astro/loaders"', content_cfg)
            self.assertIn("pubDate: z.coerce.date().optional()", content_cfg)

            pages_dir = out / "src" / "content" / "pages"
            jp = _frontmatter((pages_dir / "e3-83-91-e3-83-b3-e3-81-ae-e6-97-a5.md").read_text(encoding="utf-8"))
            self.assertEqual(jp["slugParam"], "パンの日")  # decoded for Astro routing
            self.assertEqual(jp["legacyRoute"], "/%e3%83%91%e3%83%b3%e3%81%ae%e6%97%a5/")
            cafe = _frontmatter((pages_dir / "caf-c3-a9-cr-c3-a8me.md").read_text(encoding="utf-8"))
            self.assertEqual(cafe["slugParam"], "café-crème")
            home = _frontmatter((pages_dir / "home.md").read_text(encoding="utf-8"))
            self.assertIsNone(home["slugParam"])
            post = _frontmatter((pages_dir / "spring-menu-launch.md").read_text(encoding="utf-8"))
            self.assertEqual(post["slugParam"], "2024/03/spring-menu-launch")
            self.assertEqual(post["pubDate"], "2024-03-01T10:00:00")
            # Root exists in the export, so no synthetic index page is generated.
            self.assertFalse((out / "src" / "pages" / "index.astro").exists())
            # Production scaffold with --site: no staging lock files; robots.txt points at the sitemap (BL-061).
            self.assertFalse((out / "public" / "_headers").exists())
            self.assertEqual(
                (out / "public" / "robots.txt").read_text(encoding="utf-8"),
                "User-agent: *\nAllow: /\nSitemap: https://fixture-bakery.example/sitemap-index.xml\n",
            )

    def test_staging_lock_robots_headers_and_noindex(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            _scaffold_apply(WXR_SITE, out, mode="editorial", staging_lock=True)
            self.assertEqual((out / "public" / "robots.txt").read_text(encoding="utf-8"), "User-agent: *\nDisallow: /\n")
            self.assertIn("X-Robots-Tag: noindex", (out / "public" / "_headers").read_text(encoding="utf-8"))
            layout = (out / "src" / "layouts" / "BaseLayout.astro").read_text(encoding="utf-8")
            self.assertIn('<meta name="robots" content="noindex, nofollow, noarchive, nosnippet" />', layout)


class StarterSitemapRobotsTests(unittest.TestCase):
    """Sitemap/robots generation: starter, plus clone and editorial (BL-061) through the same code path."""

    SITE = "https://fixture-bakery.example"
    PROD_ROBOTS = "User-agent: *\nAllow: /\nSitemap: https://fixture-bakery.example/sitemap-index.xml\n"

    def _migration_scaffold(self, out: Path, mode: str, **kwargs) -> dict:
        return _scaffold_apply(WXR_SITE, out, mode=mode, **kwargs)

    def test_clone_and_editorial_with_site_wire_sitemap_and_robots(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            starter = Path(tmp) / "starter"
            preview = scaffold_astro_project(output_dir=starter, mode="starter", site_url=self.SITE)
            scaffold_astro_project(
                output_dir=starter, mode="starter", site_url=self.SITE, apply=True, confirm_plan=preview["planSha256"]
            )
            starter_robots = (starter / "public" / "robots.txt").read_text(encoding="utf-8")
            starter_pkg = json.loads((starter / "package.json").read_text(encoding="utf-8"))
            for mode in ("clone", "editorial"):
                with self.subTest(mode=mode):
                    out = Path(tmp) / mode
                    res = self._migration_scaffold(out, mode, site_url=self.SITE)
                    self.assertTrue(res["withSitemap"])
                    self.assertIn("public/robots.txt", {f["path"] for f in res["plannedFiles"]})
                    cfg = (out / "astro.config.mjs").read_text(encoding="utf-8")
                    self.assertIn('import sitemap from "@astrojs/sitemap";', cfg)
                    self.assertIn("integrations: [sitemap()],", cfg)
                    self.assertIn(f'site: "{self.SITE}",', cfg)
                    self.assertNotIn("@astrojs/sitemap can be added here", cfg)
                    pkg = json.loads((out / "package.json").read_text(encoding="utf-8"))
                    self.assertEqual(
                        pkg["dependencies"]["@astrojs/sitemap"], starter_pkg["dependencies"]["@astrojs/sitemap"]
                    )
                    robots = (out / "public" / "robots.txt").read_text(encoding="utf-8")
                    self.assertEqual(robots, self.PROD_ROBOTS)
                    self.assertEqual(robots, starter_robots)
                    # Drafts stay out of the sitemap: the integration lists built pages only, and the
                    # catch-all route builds getCollection("pages", isPublished), the same helper as starter.
                    published = (out / "src" / "lib" / "published.ts").read_text(encoding="utf-8")
                    self.assertEqual(
                        published, (starter / "src" / "lib" / "published.ts").read_text(encoding="utf-8")
                    )
                    self.assertIn("if (entry.data.draft === true) return false;", published)
                    catch_all = (out / "src" / "pages" / "[...slug].astro").read_text(encoding="utf-8")
                    self.assertIn('await getCollection("pages", isPublished)', catch_all)
                    drafts = [f for f in res["plannedFiles"] if f.get("draft")]
                    self.assertTrue(drafts)
                    for item in drafts:
                        self.assertIn("draft: true", (out / item["path"]).read_text(encoding="utf-8"))

    def test_clone_and_editorial_without_site_ship_no_sitemap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for mode in ("clone", "editorial"):
                with self.subTest(mode=mode):
                    out = Path(tmp) / mode
                    res = self._migration_scaffold(out, mode)
                    # The contract baseUrl is the legacy origin, so it alone does not turn the sitemap on.
                    self.assertFalse(res["withSitemap"])
                    self.assertFalse((out / "public" / "robots.txt").exists())
                    self.assertNotIn("@astrojs/sitemap", json.loads((out / "package.json").read_text(encoding="utf-8"))["dependencies"])
                    self.assertNotIn("integrations", (out / "astro.config.mjs").read_text(encoding="utf-8"))

    def test_clone_and_editorial_no_sitemap_flag_and_staging_disable_sitemap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            for mode in ("clone", "editorial"):
                with self.subTest(mode=mode, case="no-sitemap"):
                    out = Path(tmp) / f"{mode}-nosm"
                    res = self._migration_scaffold(out, mode, site_url=self.SITE, with_sitemap=False)
                    self.assertFalse(res["withSitemap"])
                    self.assertFalse((out / "public" / "robots.txt").exists())
                    self.assertNotIn("integrations", (out / "astro.config.mjs").read_text(encoding="utf-8"))
                with self.subTest(mode=mode, case="staging"):
                    out = Path(tmp) / f"{mode}-staging"
                    res = self._migration_scaffold(out, mode, site_url=self.SITE, staging_lock=True)
                    self.assertFalse(res["withSitemap"])
                    self.assertNotIn("integrations", (out / "astro.config.mjs").read_text(encoding="utf-8"))
                    self.assertEqual(
                        (out / "public" / "robots.txt").read_text(encoding="utf-8"), "User-agent: *\nDisallow: /\n"
                    )

    def test_with_sitemap_flag_changes_clone_plan_sha(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "clone"
            on = scaffold_astro_project(source_path=WXR_SITE, output_dir=out, mode="clone", site_url=self.SITE)
            off = scaffold_astro_project(
                source_path=WXR_SITE, output_dir=out, mode="clone", site_url=self.SITE, with_sitemap=False
            )
            self.assertNotEqual(on["planSha256"], off["planSha256"])
            with self.assertRaises(ValueError):
                scaffold_astro_project(
                    source_path=WXR_SITE,
                    output_dir=out,
                    mode="clone",
                    site_url=self.SITE,
                    with_sitemap=False,
                    apply=True,
                    confirm_plan=on["planSha256"],
                )

    def test_sitemap_integration_and_robots_sitemap_line(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "starter"
            res = scaffold_astro_project(
                output_dir=out, mode="starter", site_url="https://fixture-bakery.example", apply=False
            )
            files = {f["path"] for f in res["plannedFiles"]}
            self.assertIn("public/robots.txt", files)
            preview = res
            scaffold_astro_project(
                output_dir=out,
                mode="starter",
                site_url="https://fixture-bakery.example",
                apply=True,
                confirm_plan=preview["planSha256"],
            )
            cfg = (out / "astro.config.mjs").read_text(encoding="utf-8")
            self.assertIn('import sitemap from "@astrojs/sitemap";', cfg)
            self.assertIn("integrations: [sitemap()],", cfg)
            pkg = json.loads((out / "package.json").read_text(encoding="utf-8"))
            self.assertIn("@astrojs/sitemap", pkg["dependencies"])
            self.assertEqual(
                (out / "public" / "robots.txt").read_text(encoding="utf-8"),
                "User-agent: *\nAllow: /\nSitemap: https://fixture-bakery.example/sitemap-index.xml\n",
            )

    def test_staging_starter_disables_sitemap(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "starter"
            preview = scaffold_astro_project(
                output_dir=out, mode="starter", site_url="https://fixture-bakery.example", staging_lock=True
            )
            scaffold_astro_project(
                output_dir=out,
                mode="starter",
                site_url="https://fixture-bakery.example",
                staging_lock=True,
                apply=True,
                confirm_plan=preview["planSha256"],
            )
            cfg = (out / "astro.config.mjs").read_text(encoding="utf-8")
            self.assertNotIn("sitemap", cfg)
            self.assertEqual((out / "public" / "robots.txt").read_text(encoding="utf-8"), "User-agent: *\nDisallow: /\n")


class SitemapVerifyTests(unittest.TestCase):
    """verify-build sitemap checks against an ingested WXR project (draft leaks, unicode routes)."""

    def _build_dist(self, root: Path, sitemap_paths: list[str]) -> Path:
        dist = root / "dist"
        for rel in ("", "about-us", "2024/03/spring-menu-launch", "café-crème"):
            d = dist / rel if rel else dist
            d.mkdir(parents=True, exist_ok=True)
            (d / "index.html").write_text(
                "<!doctype html><html><head><title>t</title></head><body><h1>t</h1></body></html>",
                encoding="utf-8",
            )
        urls = "".join(f"<url><loc>https://fixture-bakery.example{p}</loc></url>" for p in sitemap_paths)
        (dist / "sitemap-0.xml").write_text(
            f'<?xml version="1.0" encoding="UTF-8"?><urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">{urls}</urlset>',
            encoding="utf-8",
        )
        return dist

    def test_private_page_in_sitemap_is_flagged(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "site"
            _ingest_apply(WXR_SITE, project)
            dist = self._build_dist(root, ["/about-us/", "/staff-handbook/"])
            res = verify_build(dist, project)
            codes = {(f["code"], f.get("route")) for f in res["failures"]}
            self.assertIn(("sitemap_draft_leaked", "/staff-handbook/"), codes)
            self.assertIn(("sitemap_broken_route", "/staff-handbook/"), codes)

    def test_unicode_route_in_sitemap_resolves_to_decoded_dist_dir(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "site"
            _ingest_apply(WXR_SITE, project)
            # Astro writes decoded directory names; sitemaps carry upper-case percent-encoding.
            dist = self._build_dist(root, ["/about-us/", "/caf%C3%A9-cr%C3%A8me/"])
            res = verify_build(dist, project)
            broken = [f for f in res["failures"] if f["code"] == "sitemap_broken_route"]
            self.assertEqual(broken, [])

    def test_homepage_in_sitemap_not_flagged_as_draft_leak(self) -> None:
        # REGRESSION (BL-047 B2): a never-published draft exports link https://site/?p=13 -> route "/",
        # so the draft claims the homepage route and verify-build flags the real homepage as a draft leak.
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            project = root / "site"
            _ingest_apply(WXR_SITE, project)
            dist = self._build_dist(root, ["/", "/about-us/"])
            res = verify_build(dist, project)
            leaks = [f for f in res["failures"] if f["code"] == "sitemap_draft_leaked"]
            self.assertEqual(leaks, [])


class KnownDataLossBugTests(unittest.TestCase):
    """Regression locks for the BL-047 data-loss bugs B1-B3 (fixed in 0.4.1)."""

    def test_wxr_1_1_namespace_keeps_drafts_and_attachments(self) -> None:
        # REGRESSION (BL-047 B1): the wp: namespace is hard-coded to export/1.2/. A WXR 1.1 export reads every
        # wp:status / wp:post_type as missing, so drafts are PUBLISHED and attachments become posts.
        contract = audit_source(WXR_LEGACY)
        pages = _pages_by_slug(contract)
        self.assertEqual(pages["legacy-secret-draft"]["status"], "draft")
        self.assertNotIn("legacy-logo", pages)
        self.assertEqual(contract["summary"]["attachmentCount"], 1)

    def test_plain_permalink_pages_get_distinct_routes(self) -> None:
        # REGRESSION (BL-047 B2): with the "Plain" permalink setting every link is /?page_id=N or /?p=N, so every
        # page and post collapses onto route "/" and they overwrite each other in the Astro build.
        contract = audit_source(WXR_PLAIN)
        routes = [p["route"] for p in contract["pages"]]
        self.assertEqual(len(routes), len(set(routes)), routes)

    def test_seo_title_templates_are_not_copied_literally(self) -> None:
        # REGRESSION (BL-047 B3): Yoast/Rank Math titles are often templates (%%title%% %%sep%% %%sitename%%);
        # they are copied verbatim into <title> and the page H1.
        pages = _pages_by_slug(audit_source(WXR_SEO_VARS))
        for slug in ("sourdough-basics", "rye-explained"):
            self.assertNotIn("%", pages[slug]["title"] or "")


class PlainPermalinkHardeningTests(unittest.TestCase):
    """0.4.1 hardening around the BL-047 fixes: subdirectory installs, nested pages, shared slugs,
    custom post type query links, canonical rewriting, templated SEO meta and publish dates."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.contract = audit_source(WXR_PLAIN_EDGE)
        cls.by_title = {p["rawTitle"]: p for p in cls.contract["pages"]}

    def test_wxr_1_1_statuses_are_read(self) -> None:
        self.assertEqual(self.by_title["Secret Glaze Recipe"]["status"], "draft")
        self.assertEqual(self.contract["summary"]["draftCount"], 2)
        self.assertIn("portfolio", self.contract["summary"]["postTypes"])

    def test_every_route_is_distinct_and_nested_under_the_install_path(self) -> None:
        routes = {t: p["route"] for t, p in self.by_title.items()}
        self.assertEqual(len(set(routes.values())), len(routes), routes)
        self.assertEqual(routes["Home"], "/blog/")
        self.assertEqual(routes["About"], "/blog/about/")
        self.assertEqual(routes["Our Team"], "/blog/about/team/")
        self.assertEqual(routes["Hiring Team"], "/blog/careers/team/")
        self.assertEqual(routes["Kiln Build"], "/blog/kiln-build/")
        self.assertEqual(routes["Secret Glaze Recipe"], "/_wp-unpublished/50/")

    def test_shared_slug_collision_keeps_first_published_and_records_the_move(self) -> None:
        self.assertEqual(self.by_title["About Our Glazes"]["route"], "/blog/about-30/")
        self.assertEqual(self.contract["summary"]["routeCollisionCount"], 1)
        self.assertEqual(
            self.contract["routeCollisions"],
            [{"route": "/blog/about/", "keptSlug": "about", "slug": "about", "movedTo": "/blog/about-30/"}],
        )

    def test_plain_canonicals_point_at_the_new_route(self) -> None:
        for page in self.contract["pages"]:
            self.assertNotIn("?", page["canonical"] or "", page["rawTitle"])
        self.assertEqual(self.by_title["About"]["canonical"], "https://edge-fixture.example/blog/about/")
        self.assertEqual(self.by_title["About Our Glazes"]["canonical"], "https://edge-fixture.example/blog/about-30/")
        self.assertIsNone(self.by_title["Secret Glaze Recipe"]["canonical"])

    def test_seo_templates_expand_or_fall_back(self) -> None:
        glazes = self.by_title["About Our Glazes"]
        self.assertEqual(glazes["title"], "About Our Glazes - Kiln & Clay Studio")
        self.assertEqual(glazes["metaDescription"], "Glazes & firing…")
        # %currentyear% cannot be resolved offline: fall back to the raw post title, never a literal template.
        self.assertEqual(self.by_title["Kiln Build"]["title"], "Kiln Build")

    def test_ingest_pub_dates_are_iso_and_zero_dates_are_dropped(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            _ingest_apply(WXR_PLAIN_EDGE, out)
            pages_dir = out / "src" / "content" / "pages"
            fm = {}
            for md in pages_dir.glob("*.md"):
                data = _frontmatter(md.read_text(encoding="utf-8"))
                fm[data["title"]] = data
            self.assertEqual(fm["Kiln Build"]["pubDate"], "2024-06-02T08:15:00")
            self.assertEqual(fm["Secret Glaze Recipe"]["pubDate"], "2024-07-01T12:00:00")
            self.assertTrue(fm["Secret Glaze Recipe"]["draft"])
            self.assertNotIn("pubDate", fm["Zero Date Draft"])
            redirects_path = out / "public" / "_redirects"
            redirects = redirects_path.read_text(encoding="utf-8") if redirects_path.is_file() else ""
            self.assertNotIn("_wp-unpublished", redirects)
            self.assertNotIn("zero-date-draft", redirects)


class WpHelperUnitTests(unittest.TestCase):
    def test_seo_template_detection_is_narrow(self) -> None:
        from legends_astro.auditor import _expand_wp_seo_template

        ctx = {"title": "T", "sep": "-", "sitename": "S", "page": ""}
        self.assertEqual(_expand_wp_seo_template("50% off 100% wool", ctx), "50% off 100% wool")
        self.assertEqual(_expand_wp_seo_template("%%sep%% %%title%% %%sep%% %%page%% %%sep%% %%sitename%%", ctx), "T - S")
        self.assertIsNone(_expand_wp_seo_template("%customfield(price)% %title%", ctx))

    def test_pub_date_normalization(self) -> None:
        from legends_astro.auditor import _normalize_wp_pub_date

        self.assertEqual(_normalize_wp_pub_date("2024-03-01 09:30:00"), "2024-03-01T09:30:00")
        self.assertEqual(_normalize_wp_pub_date("2024-03-01T09:30:00Z"), "2024-03-01T09:30:00Z")
        self.assertEqual(_normalize_wp_pub_date("2024-03-01"), "2024-03-01")
        for bad in ("", None, "0000-00-00 00:00:00", "2024-02-30 00:00:00", "yesterday", "2024-03-01 25:00:00"):
            self.assertIsNone(_normalize_wp_pub_date(bad), bad)

    def test_slug_segments_cannot_escape_the_route(self) -> None:
        from legends_astro.auditor import _wp_raw_route

        self.assertEqual(_wp_raw_route("https://x.example/?p=1", "..", "1", published=False)[0], "/_wp-unpublished/1/")
        self.assertEqual(_wp_raw_route("https://x.example/?p=2", "a/../b", "2", published=True)[0], "/a-..-b/")
        self.assertEqual(_wp_raw_route("", "", "", published=True), ("/", False))


    def test_seo_meta_and_titles_are_entity_decoded(self) -> None:
        # REGRESSION (BL-047 battle): Yoast/Rank Math meta values in WXR are stored HTML-escaped.
        wxr = (
            '<?xml version="1.0" encoding="UTF-8"?>\n'
            '<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/" '
            'xmlns:wp="http://wordpress.org/export/1.1/">\n'
            "<channel><title>Caf&amp;eacute; Co</title><link>https://cafe.example</link>"
            "<description>Fresh</description><wp:wxr_version>1.1</wp:wxr_version>"
            "<item><title>Our Caf&amp;eacute; &amp;#8211; Story</title>"
            "<link>https://cafe.example/our-story/</link>"
            "<content:encoded><![CDATA[<p>Body</p>]]></content:encoded>"
            "<wp:post_id>3</wp:post_id><wp:post_name>our-story</wp:post_name>"
            "<wp:status>publish</wp:status><wp:post_type>page</wp:post_type>"
            "<wp:postmeta><wp:meta_key>_yoast_wpseo_metadesc</wp:meta_key>"
            "<wp:meta_value><![CDATA[A waterfront caf&eacute; &amp; roaster.]]></wp:meta_value></wp:postmeta>"
            "<wp:postmeta><wp:meta_key>_yoast_wpseo_title</wp:meta_key>"
            "<wp:meta_value><![CDATA[Caf&eacute; Story %%sep%% %%sitename%%]]></wp:meta_value></wp:postmeta>"
            "</item></channel></rss>\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "entities.xml"
            src.write_text(wxr, encoding="utf-8")
            page = _pages_by_slug(audit_source(src))["our-story"]
        self.assertEqual(page["metaDescription"], "A waterfront caf\u00e9 & roaster.")
        self.assertEqual(page["title"], "Caf\u00e9 Story - Caf\u00e9 Co")
        self.assertNotIn("&", page["title"])


    def test_ingested_wordpress_redirects_never_trip_redirect_loop(self) -> None:
        # REGRESSION (BL-047 battle): every pretty-permalink import failed verify-build with redirect_loop.
        for fixture in (WXR_SITE, WXR_PLAIN_EDGE):
            with self.subTest(fixture=fixture.name), tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp) / "site"
                _ingest_apply(fixture, out)
                dist = out / "dist"
                dist.mkdir()
                redirects = out / "public" / "_redirects"
                if redirects.is_file():
                    (dist / "_redirects").write_text(redirects.read_text(encoding="utf-8"), encoding="utf-8")
                report = verify_build(dist, out)
                loops = [f for f in report.get("failures", []) if f.get("code") == "redirect_loop"]
                self.assertEqual(loops, [])


    def test_redirect_rules_refuse_slash_only_self_loops(self) -> None:
        from legends_astro.net_safety import format_safe_redirect_rule

        self.assertIsNone(format_safe_redirect_rule("/about-us", "/about-us/"))
        self.assertIsNone(format_safe_redirect_rule("/caf%C3%A9/", "/caf\u00e9"))
        self.assertEqual(format_safe_redirect_rule("/old.html", "/old/"), "/old.html /old/ 301")
        self.assertEqual(format_safe_redirect_rule("/", "/home/"), "/ /home/ 301")
        self.assertEqual(format_safe_redirect_rule("/old-post", "/new-post/"), "/old-post /new-post/ 301")


def _wxr(items: str, *, home: str = "https://x.example") -> str:
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/" '
        'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:wp="http://wordpress.org/export/1.2/">\n'
        f"<channel><title>X</title><link>{home}</link><description>D</description>{items}</channel></rss>\n"
    )


def _wxr_item(post_id: str, slug: str, status: str, link: str, *, title: str | None = None) -> str:
    return (
        f"<item><title>{title or slug + ' ' + status}</title><link>{link}</link>"
        "<content:encoded><![CDATA[<p>Body of " + (title or slug) + " " + status + " item.</p>]]></content:encoded>"
        f"<wp:post_id>{post_id}</wp:post_id><wp:post_name>{slug}</wp:post_name>"
        f"<wp:status>{status}</wp:status><wp:post_type>page</wp:post_type>"
        "<wp:post_date>2024-05-01 10:00:00</wp:post_date></item>"
    )


def _audit_text(text: str, name: str = "site.xml") -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / name
        src.write_text(text, encoding="utf-8")
        return audit_source(src)


class CarbonGateRegressionTests(unittest.TestCase):
    """0.4.1 Carbon gate fixes (H1, M1, M2, L1, L2)."""

    def test_h1_editorial_scaffold_normalizes_and_drops_bad_pub_dates(self) -> None:
        contract = audit_source(WXR_PLAIN_EDGE)
        by_title = {p["rawTitle"]: p for p in contract["pages"]}
        self.assertIsNone(by_title["Zero Date Draft"]["pubDate"])
        self.assertEqual(by_title["Kiln Build"]["pubDate"], "2024-06-02T08:15:00")
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / "site"
            _scaffold_apply(WXR_PLAIN_EDGE, out, mode="editorial")
            fm = {}
            for md in (out / "src" / "content" / "pages").glob("*.md"):
                data = _frontmatter(md.read_text(encoding="utf-8"))
                fm[data["title"]] = data
            self.assertNotIn("pubDate", fm["Zero Date Draft"])
            self.assertEqual(fm["Kiln Build"]["pubDate"], "2024-06-02T08:15:00")
            for data in fm.values():
                if "pubDate" in data:
                    self.assertRegex(str(data["pubDate"]), r"^\d{4}-\d{2}-\d{2}(T\d{2}:\d{2}:\d{2})?")

    def test_m1_moved_draft_gets_its_own_slug_and_no_false_draft_leak(self) -> None:
        text = _wxr(
            _wxr_item("10", "about", "draft", "https://x.example/?p=10")
            + _wxr_item("20", "about", "publish", "https://x.example/?page_id=20")
        )
        contract = _audit_text(text)
        draft, pub = contract["pages"]
        self.assertEqual(pub["route"], "/about/")
        self.assertEqual(draft["route"], "/about-10/")
        self.assertEqual(draft["slug"], "about-10")
        self.assertEqual(contract["routeCollisions"][0]["slug"], "about")
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "site.xml"
            src.write_text(text, encoding="utf-8")
            out = Path(tmp) / "site"
            _ingest_apply(src, out)
            pages_dir = out / "src" / "content" / "pages"
            about = _frontmatter((pages_dir / "about.md").read_text(encoding="utf-8"))
            self.assertEqual(about["legacyRoute"], "/about/")
            self.assertNotIn("draft", about)
            moved = _frontmatter((pages_dir / "about-10.md").read_text(encoding="utf-8"))
            self.assertTrue(moved["draft"])
            dist = out / "dist"
            (dist / "about").mkdir(parents=True)
            (dist / "about" / "index.html").write_text(
                "<html><body><p>Body of about publish item.</p></body></html>", encoding="utf-8"
            )
            report = verify_build(dist, out)
            leaks = [f for f in report.get("failures", []) if f.get("code") == "draft_route_leaked"]
            self.assertEqual(leaks, [])

    def test_m1_slashless_pretty_permalink_collides_with_plain_draft(self) -> None:
        contract = _audit_text(
            _wxr(
                _wxr_item("5", "about", "publish", "https://x.example/about")
                + _wxr_item("10", "about", "pending", "https://x.example/?p=10")
            )
        )
        pub, draft = contract["pages"]
        self.assertEqual(pub["route"], "/about")
        self.assertEqual(draft["route"], "/about-10/")
        self.assertEqual(contract["summary"]["routeCollisionCount"], 1)

    def test_m2_encoded_separators_dot_segments_and_ids_cannot_escape(self) -> None:
        from urllib.parse import unquote

        from legends_astro.auditor import _wp_safe_id, _wp_slug_segment

        self.assertEqual(_wp_slug_segment("..%5c..%5cescaped"), "..-..-escaped")
        self.assertEqual(_wp_slug_segment("..%2F..%2fescaped"), "..-..-escaped")
        for bad in ("%2e%2e", "%2E", ".%2e", "%20", "%0a", "a%00", "/"):
            self.assertEqual(_wp_slug_segment(bad), "", bad)
        self.assertEqual(_wp_slug_segment("caf%c3%a9-cr%c3%a8me"), "caf%c3%a9-cr%c3%a8me")
        self.assertEqual(_wp_safe_id("3/../../../x"), "3-x")
        self.assertEqual(_wp_safe_id(" 12\n"), "12")
        contract = _audit_text(
            _wxr(
                _wxr_item("1", "..%5c..%5cescaped", "publish", "https://x.example/?p=1", title="Esc")
                + _wxr_item("2", "%2e%2e", "draft", "https://x.example/?p=2", title="Dots")
                + _wxr_item("4", "team", "publish", "https://x.example/?page_id=4", title="Team")
                + _wxr_item("3/../../../x", "team", "publish", "https://x.example/?page_id=3", title="Team2")
            )
        )
        for page in contract["pages"]:
            decoded = unquote(page["route"])
            self.assertNotIn("\\", decoded, page)
            self.assertNotIn("/../", decoded, page)
            self.assertNotIn("/./", decoded, page)
            self.assertNotRegex(page["route"], r"\s")
        routes = {p["rawTitle"]: p["route"] for p in contract["pages"]}
        self.assertEqual(routes["Dots"], "/_wp-unpublished/2/")
        self.assertEqual(routes["Team2"], "/team-3-x/")

    def test_l1_duplicate_post_id_collisions_resolve_in_linear_time(self) -> None:
        from unittest import mock

        import legends_astro.auditor as auditor

        n = 2000
        pages = [{"route": "/about/", "slug": "about", "status": "publish"} for _ in range(n)]
        real = auditor._redirect_loop_key
        with mock.patch.object(auditor, "_redirect_loop_key", side_effect=real) as probe:
            moved = auditor._wp_resolve_route_collisions(pages, ["1"] * n)
        routes = [p["route"] for p in pages]
        self.assertEqual(len(moved), n - 1)
        self.assertEqual(len(set(routes)), n)
        self.assertEqual(routes[1], "/about-1/")
        self.assertEqual(routes[2], "/about-1-2/")
        # Grouping plus ~2 key lookups per moved item (was n*(n+1)/2 probes before the per-stem counter).
        self.assertLessEqual(probe.call_count, 4 * n)

    def test_rest_json_ids_are_sanitized(self) -> None:
        items = [
            {"id": 1, "slug": "about", "status": "publish", "title": {"rendered": "A"}},
            {"id": "9 /../x", "slug": "about", "status": "draft", "title": {"rendered": "B"}},
        ]
        contract = _audit_text(json.dumps(items), name="posts.json")
        self.assertEqual([p["route"] for p in contract["pages"]], ["/about/", "/about-9-x/"])

    def test_l2_unicode_line_separators_are_collapsed_in_titles(self) -> None:
        contract = _audit_text(
            _wxr(_wxr_item("7", "post", "publish", "https://x.example/post/", title="Post&#x2028;draft: true&#x85;x"))
            .replace("<title>X</title>", "<title>Site&#x2029;Name</title>")
        )
        page = contract["pages"][0]
        self.assertEqual(page["rawTitle"], "Post draft: true x")
        for ch in ("\u2028", "\u2029", "\x85"):
            self.assertNotIn(ch, page["title"])


if __name__ == "__main__":
    unittest.main()
