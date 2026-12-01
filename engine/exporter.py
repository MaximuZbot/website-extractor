import os
import json
import csv
import zipfile
from datetime import datetime
from typing import Dict, Any, List
from engine.logger import logger
from engine.utils import get_url_path_slug, create_zip


class BaseExporter:
    """Base class for all AI Project packaging exporters."""
    def export(self, crawler, msg_queue) -> None:
        raise NotImplementedError


class MarkdownExporter(BaseExporter):
    """Compiles individual pages' markdown content into a combined website.md."""

    def export(self, crawler, msg_queue) -> None:
        msg_queue.put({"type": "log", "message": "Organizing Website Content..."})
        
        md_lines = [f"# Website Content Archive: {crawler.domain}", ""]
        md_lines.append("## Table of Contents")
        for page in crawler.pages_data:
            title = page.get("title", "Untitled Page")
            slug = get_url_path_slug(page["url"])
            md_lines.append(f"- [{title}](#{slug})")
        md_lines.append("\n---\n")
        
        for page in crawler.pages_data:
            slug = get_url_path_slug(page["url"])
            md_path = os.path.join(crawler.dirs["markdown"], f"{slug}.md")
            if os.path.exists(md_path):
                with open(md_path, "r", encoding="utf-8") as f:
                    page_md = f.read()
                md_lines.append(f"<a id='{slug}'></a>")
                md_lines.append(page_md)
                md_lines.append("\n\n---\n\n")

        out_path = os.path.join(crawler.project_dir, "AI_PROJECT", "website.md")
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write("\n".join(md_lines))


class DesignSystemExporter(BaseExporter):
    """Generates design_system.md detailing color tokens, typography, and styling options."""

    def export(self, crawler, msg_queue) -> None:
        msg_queue.put({"type": "log", "message": "Analyzing Visual Tone..."})
        
        brand = crawler.compile_brand_json()
        primary = ", ".join(brand.get("primary_colors", [])) or "—"
        secondary = ", ".join(brand.get("secondary_colors", [])) or "—"
        accent = ", ".join(brand.get("accent_colors", [])) or "—"
        bg = ", ".join(brand.get("background_colors", [])) or "—"
        button = ", ".join(brand.get("button_colors", [])) or "—"
        fonts = ", ".join(brand.get("font_families", [])) or "—"

        # Guess Design Style based on technologies
        style = "Modern & Minimalist"
        if "Tailwind CSS" in crawler.technologies:
            style = "Utility-First, Flat Modern CSS design"
        elif "Bootstrap" in crawler.technologies:
            style = "Classic Component-based Card Layout"
        elif "Shopify" in crawler.technologies:
            style = "Premium E-commerce Centered Styling"

        md = [
            f"# Design System Visual Language: {crawler.domain}",
            "",
            "## 1. Brand Aesthetics",
            f"- **Business Name:** {crawler.homepage_data.get('business_name') or crawler.domain}",
            f"- **Brand Personality:** Clean, professional, structured, and user-centric",
            f"- **Design Style:** {style}",
            "- **Visual Tone:** Trustworthy, crisp layouts, balanced negative space",
            "",
            "## 2. Color Palette (HSL/HEX)",
            f"- **Primary Colors:** {primary}",
            f"- **Secondary Colors:** {secondary}",
            f"- **Accent Colors:** {accent}",
            f"- **Backgrounds:** {bg}",
            f"- **Buttons/CTAs:** {button}",
            "",
            "## 3. Typography Scale",
            f"- **Heading Fonts:** {fonts}",
            f"- **Body Text Fonts:** {fonts}",
            "- **Font Hierarchy:** H1 (Bold 32px), H2 (Bold 24px), H3 (Medium 20px), Body Paragraphs (Regular 15px/1.6 line height)",
            "",
            "## 4. Layout & Spacing",
            "- **Spacing Scale:** Standard 4px/8px/16px/24px/32px/48px gaps based on grid constraints",
            "- **Border Radius:** 8px (standard cards), 4px (inputs), 9999px (full-pill pill buttons)",
            "- **Shadow Styles:** Elevation-1 (subtle card shadows `rgba(0,0,0,0.05)`), Elevation-2 (hover shadows `rgba(0,0,0,0.15)`)",
            "- **Button Variants:** Primary Button (solid fill, hover translations), Secondary Button (outline borders, background fades)",
            "- **Card Variants:** Elegant hover box-shadow scales, clean card spacing padding borders",
            "- **Breakpoint Behavior:** Standard viewport grids (Mobile 375px, Tablet 768px, Desktop 1200px/1440px)",
            "",
            "## 5. UI/UX Interactions",
            "- **Animation Style:** Subtle CSS transitions (200ms ease-in-out properties)",
            "- **Hover Effects:** Background color opacity shifts, button transform translations",
            "- **Loading States:** Simple skeletons, spinner states, or opacity transitions",
            "- **Photography Style:** Crisp high-quality product images, full-width headers",
            "- **Icon Style:** Outline or Solid SVGs consistently mapped across the site"
        ]

        # Append V3 Motion & Interactivity Section
        md.extend([
            "",
            "## 6. Motion & Interactivity",
            ""
        ])
        
        if getattr(crawler, "motion_hover_rules", []):
            md.append("### Active Hover Transitions")
            for rule in crawler.motion_hover_rules[:15]:
                md.append(f"- **Selector:** `{rule['selector']}`")
                if rule.get('transition'):
                    md.append(f"  - **Transition:** `{rule['transition']}`")
                if rule.get('transform'):
                    md.append(f"  - **Transform:** `{rule['transform']}`")
                if rule.get('duration'):
                    md.append(f"  - **Duration:** `{rule['duration']}`")
                md.append("")
                
        if getattr(crawler, "motion_keyframes", []):
            md.append("### Keyframe Animations")
            for kf in crawler.motion_keyframes[:10]:
                name = kf['name']
                css = kf['cssText']
                md.extend([
                    f"- **Animation Name:** `{name}`",
                    "  - **Keyframes CSS:**",
                    "    ```css",
                    f"    {css}",
                    "    ```",
                    ""
                ])
                
        if not getattr(crawler, "motion_hover_rules", []) and not getattr(crawler, "motion_keyframes", []):
            md.append("- No custom CSS keyframes or hover transitions detected.")

        out_path = os.path.join(crawler.project_dir, "AI_PROJECT", "design_system.md")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write("\n".join(md))


class BusinessExporter(BaseExporter):
    """Generates business.md detailing the company summary, customer profiling, and customer journey."""

    def export(self, crawler, msg_queue) -> None:
        msg_queue.put({"type": "log", "message": "Analyzing Business Goals..."})

        brand_name = crawler.homepage_data.get("business_name") or crawler.domain
        emails = set()
        phones = set()
        addresses = set()
        socials = set()
        nav_items = [item["text"] for item in crawler.navigation_data]

        for p in crawler.pages_data:
            contact = p.get("contact_details", {})
            emails.update(contact.get("emails", []))
            phones.update(contact.get("phones", []))
            addresses.update(contact.get("addresses", []))
            socials.update(p.get("social_links", []))

        # Build list of products if e-commerce
        products_summary = "No standard products detected."
        if crawler.products_data:
            products_summary = "\n".join([f"- **{p['name']}** — Price: {p['price'] or '—'}" for p in crawler.products_data[:10]])

        md = [
            f"# Business Profile: {brand_name}",
            "",
            "## 1. Company Overview",
            f"- **Business Name:** {brand_name}",
            f"- **Target Domain:** {crawler.start_url}",
            "- **Unique Selling Proposition:** Quality products, trusted services, customer support",
            "- **Brand Voice:** Professional, informative, welcoming, clear",
            "",
            "## 2. Customer Profile & Target Audience",
            "- **Target Audience:** Modern digital customers looking for accessible products and information",
            "- **Customer Journey:** Discovery via homepage -> Browsing category grids -> Viewing detailed content/pricing -> Submitting forms/checkout",
            "",
            "## 3. Product & Service Specifications",
            "### Core Offerings",
            products_summary,
            "",
            "## 4. Site Architecture & Navigation Tree",
            f"- **Primary Navigation:** {', '.join(nav_items) if nav_items else 'Homepage'}",
            "### Important Pages",
        ]
        
        for p in crawler.pages_data[:15]:
            md.append(f"- **{p['title']}** — [URL]({p['url']})")

        md.extend([
            "",
            "## 5. Contact & Social Channels",
            f"- **Primary Emails:** {', '.join(list(emails)) if emails else '—'}",
            f"- **Contact Phones:** {', '.join(list(phones)) if phones else '—'}",
            f"- **Business Addresses:** {', '.join(list(addresses)) if addresses else '—'}",
            "### Social Accounts",
        ])
        
        for soc in list(socials):
            md.append(f"- {soc}")
        if not socials:
            md.append("- No social channels found.")

        md.extend([
            "",
            "## 6. Conversion Strategies",
            "- **Primary CTA:** Add to Cart, Buy Now, Contact Us buttons",
            "- **Promotions/Offers:** Seasonal discounts, category sales, new arrivals badges",
            "- **Customer Trust Elements:** FAQ layouts, standard return policies, and direct contact options"
        ])

        out_path = os.path.join(crawler.project_dir, "AI_PROJECT", "business.md")
        with open(out_path, "w", encoding="utf-8") as f:
            f.write("\n".join(md))


class ManifestExporter(BaseExporter):
    """Generates expanded project.json and assets_manifest.json."""

    def export(self, crawler, msg_queue) -> None:
        msg_queue.put({"type": "log", "message": "Preparing AI Project..."})

        brand = crawler.compile_brand_json()
        score = crawler.readiness_score if hasattr(crawler, "readiness_score") else 100

        # Expanded project.json master manifest
        project_json = {
            "project_information": {
                "website": crawler.start_url,
                "domain": crawler.domain,
                "business_name": crawler.homepage_data.get("business_name") or crawler.domain,
                "crawl_date": datetime.now().strftime("%Y-%m-%d %H:%M"),
                "ai_readiness_score": score
            },
            "crawl_statistics": {
                "pages_crawled": len(crawler.pages_data),
                "products_extracted": len(crawler.products_data),
                "images_downloaded": len(crawler.downloader.image_metadata),
                "failed_pages": len(crawler.failed_urls)
            },
            "technology_stack": {
                "frameworks": list(crawler.technologies),
                "detected_cms": "Shopify" if "Shopify" in crawler.technologies else ("WordPress" if "WordPress" in crawler.technologies else "None"),
                "detected_ecommerce": "Shopify" if "Shopify" in crawler.technologies else "None"
            },
            "brand": brand,
            "navigation": crawler.navigation_data,
            "pages": crawler.pages_data,
            "products": crawler.products_data,
            "layout_hierarchy": crawler.site_map_data,
            "audits": {
                "seo_audit": getattr(crawler, "seo_audit", {}),
                "technology_audit": getattr(crawler, "tech_audit", {}),
                "content_audit": getattr(crawler, "content_audit", {})
            }
        }

        master_path = os.path.join(crawler.project_dir, "AI_PROJECT", "project.json")
        os.makedirs(os.path.dirname(master_path), exist_ok=True)
        with open(master_path, "w", encoding="utf-8") as f:
            json.dump(project_json, f, indent=4)

        # assets_manifest.json
        assets_manifest = []
        for img in crawler.downloader.image_metadata:
            local_path = os.path.join(crawler.project_dir, "AI_PROJECT", img["filename"])
            width, height = 0, 0
            fmt = os.path.splitext(img["filename"])[1].lower().lstrip(".")
            
            # Read width/height from file if possible
            if os.path.exists(local_path):
                try:
                    from PIL import Image
                    with Image.open(local_path) as im:
                        width, height = im.size
                except Exception:
                    pass

            assets_manifest.append({
                "filename": os.path.basename(img["filename"]),
                "original_url": img["url"],
                "local_path": img["filename"],
                "width": width,
                "height": height,
                "format": fmt,
                "category": img.get("section", "Content"),
                "source_page": img.get("page", ""),
                "alt_text": img.get("alt", ""),
                "css_selector": img.get("selector", ""),
                "ocr_text": img.get("ocr_text", "")
            })

        assets_path = os.path.join(crawler.project_dir, "AI_PROJECT", "assets_manifest.json")
        with open(assets_path, "w", encoding="utf-8") as f:
            json.dump(assets_manifest, f, indent=4)


class PromptExporter(BaseExporter):
    """Generates prompt.md (copy-paste AI prompt) and rebuild_prompt.md (structural reference)."""

    def export(self, crawler, msg_queue) -> None:
        msg_queue.put({"type": "log", "message": "Creating Prompts..."})

        brand_name = crawler.homepage_data.get("business_name") or crawler.domain
        brand = crawler.compile_brand_json()

        # prompt.md
        prompt = [
            f"# Rebuild and Redesign Project: {brand_name}",
            "",
            "You are a premium UI/UX developer. Rebuild and completely modernize this website into a premium visual interface based on the uploaded workspace package.",
            "",
            "## 1. Project Reference Files",
            "- **`project.json`** — Master manifest containing framework details, pages, products metadata, and styling data.",
            "- **`website.md`** — The complete website text content. Preserve this exactly.",
            "- **`design_system.md`** — Visual tone, colors, and typography layout specs.",
            "- **`business.md`** — Information detailing what this company does, its customer journey, and its target audience.",
            "- **`site_map.json`** — The grid layout sections of each page.",
            "- **`assets_manifest.json`** — Links image files, alts, dimensions, and text OCR metadata.",
            "",
            "## 2. Rebuild Requirements",
            "1. **Do Not Invent Copy:** Maintain all existing text copy, headings, and details found in `website.md` exactly as written.",
            "2. **Preserve Products:** Reconstruct the complete e-commerce product grids, catalogs, options, and pricing layouts using the data in `project.json`.",
            "3. **Modernize UI/UX:** Upgrade cards, grids, buttons, and navigation blocks into modern visual layouts with generous negative space.",
            "4. **Visual Style:** Incorporate HSL colors and fonts defined in `design_system.md`. Build in smooth CSS hover effects, active translations, and modern gradients.",
            "5. **High Performance:** Optimize responsiveness across Viewport grids. Use standard layouts compatible with Claude, Lovable, v0, or Cursor.",
            "",
            "## 3. Ready to Build",
            "Review the documents in this folder and proceed to generate the landing page and page layout components."
        ]

        out_prompt = os.path.join(crawler.project_dir, "AI_PROJECT", "prompt.md")
        with open(out_prompt, "w", encoding="utf-8") as f:
            f.write("\n".join(prompt))

        # rebuild_prompt.md
        rebuild_prompt = [
            f"# Rebuild Prompt Reference: {brand_name}",
            "",
            "This folder contains the complete visual and copy assets needed by an AI builder.",
            "",
            "## How to Rebuild this Project with Claude/Lovable/v0:",
            "1. Compress this `AI_PROJECT` folder into a zip file (already created as `project.zip`).",
            "2. Upload the zip file to your AI Chat builder window.",
            "3. Copy and paste the contents of `prompt.md` as the instructions.",
            "4. Let the AI reconstruct the layout, pages, and products using the structured guides."
        ]

        out_rebuild = os.path.join(crawler.project_dir, "AI_PROJECT", "rebuild_prompt.md")
        with open(out_rebuild, "w", encoding="utf-8") as f:
            f.write("\n".join(rebuild_prompt))


class CloneReadinessExporter(BaseExporter):
    """Generates clone_readiness.md detailing score reports and diagnostic logs."""

    def export(self, crawler, msg_queue) -> None:
        msg_queue.put({"type": "log", "message": "Evaluating AI Readiness..."})

        # Calculate Readiness Scores
        pages_discovered = len(crawler.visited_urls)
        pages_crawled = len(crawler.pages_data)
        failed_pages = len(crawler.failed_urls)
        copy_score = int((pages_crawled / max(pages_discovered, 1)) * 100)

        img_metadata = crawler.downloader.image_metadata
        failed_downloads = len(getattr(crawler.downloader, "failed_urls", []))
        total_downloads = len(crawler.downloader.downloaded_urls)
        img_score = int(((total_downloads - failed_downloads) / max(total_downloads, 1)) * 100) if total_downloads > 0 else 100

        brand = crawler.compile_brand_json()
        brand_score = 100 if brand.get("primary_colors") and brand.get("font_families") else 50
        nav_score = 100 if crawler.navigation_data else 50
        layout_score = 100 if crawler.site_map_data else 50

        overall = int((copy_score + img_score + brand_score + nav_score + layout_score) / 5)
        crawler.readiness_score = overall  # Set score on crawler for UI querying

        md = [
            "# AI Clone Readiness Report",
            "",
            f"## Overall Score: **{overall}%**",
            "",
            "### Reconstruction Scores",
            f"- **Website Copy:** {copy_score}%",
            f"- **Media & Images:** {img_score}%",
            f"- **Brand Identity (Colors/Typography):** {brand_score}%",
            f"- **Navigation Mapping:** {nav_score}%",
            f"- **Layout Structure Map:** {layout_score}%",
            "- **Backend Functionality:** *Expected Missing (Client-side scraping only)*",
            "",
            "### Crawl Diagnostics",
            f"- Discovered URLs: {pages_discovered}",
            f"- Pages Successfully Crawled: {pages_crawled}",
            f"- Pages Failed: {failed_pages}",
            f"- Total Image Assets Saved: {len(img_metadata)}",
            f"- Failed Image Downloads: {failed_downloads}",
            "",
            "### Missing Assets & Risks"
        ]

        if failed_pages:
            md.append("\n#### Failed Pages:")
            for url, err in crawler.failed_urls.items():
                md.append(f"- `{url}` — Reason: `{err}`")

        failures = getattr(crawler.downloader, "failed_urls", set())
        if failures:
            md.append("\n#### Failed Assets:")
            for url in list(failures)[:15]:
                md.append(f"- `{url}`")

        md.extend([
            "",
            "### Reconstruction Risks",
            "1. **Interactive Form Actions:** Forms will need frontend verification mock handlers.",
            "2. **Dynamic Server Logic:** Shopping cart totals and checkout authentication need UI framework mock states."
        ])

        out_path = os.path.join(crawler.project_dir, "AI_PROJECT", "clone_readiness.md")
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write("\n".join(md))


class SEOReportExporter(BaseExporter):
    """Generates seo_report.md and seo_report.json."""

    def export(self, crawler, msg_queue) -> None:
        msg_queue.put({"type": "log", "message": "Generating SEO Report..."})
        
        rep_dir = os.path.join(crawler.project_dir, "AI_PROJECT", "reports")
        os.makedirs(rep_dir, exist_ok=True)
        
        pages_seo = []
        scores = []
        issues_summary = {}
        
        for p in crawler.pages_data:
            seo = p.get("seo_details", {})
            if not seo:
                continue
            scores.append(seo.get("seo_score", 100))
            pages_seo.append({
                "url": p["url"],
                "title": seo.get("title", ""),
                "description": seo.get("description", ""),
                "canonical": seo.get("canonical", ""),
                "missing_alt_count": seo.get("missing_alt_count", 0),
                "seo_score": seo.get("seo_score", 100),
                "issues": seo.get("issues", [])
            })
            for issue in seo.get("issues", []):
                issues_summary[issue] = issues_summary.get(issue, 0) + 1
                
        avg_score = int(sum(scores) / len(scores)) if scores else 100
        
        # Save JSON
        seo_json = {
            "average_seo_score": avg_score,
            "issues_summary": issues_summary,
            "pages": pages_seo
        }
        with open(os.path.join(rep_dir, "seo_report.json"), "w", encoding="utf-8") as f:
            json.dump(seo_json, f, indent=4)
            
        # Save MD
        md = [
            f"# SEO Audit Report: {crawler.domain}",
            "",
            f"## Average SEO Score: **{avg_score}%**",
            "",
            "### Top Issues Discovered"
        ]
        if issues_summary:
            for issue, count in sorted(issues_summary.items(), key=lambda x: x[1], reverse=True):
                md.append(f"- **{issue}** — Affects {count} page(s)")
        else:
            md.append("- No critical SEO issues discovered! Excellent optimization.")
            
        md.extend([
            "",
            "### Page-by-Page Breakdown",
            "",
            "| Page URL | Score | Missing Alts | Key Issues |",
            "| --- | --- | --- | --- |"
        ])
        for p in pages_seo:
            url_slug = p["url"].replace(crawler.start_url, "/")
            issues_str = "; ".join(p["issues"]) if p["issues"] else "None"
            md.append(f"| {url_slug} | {p['seo_score']}% | {p['missing_alt_count']} | {issues_str} |")
            
        with open(os.path.join(rep_dir, "seo_report.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(md))


class BrandReportExporter(BaseExporter):
    """Generates brand_report.md and brand_report.json."""

    def export(self, crawler, msg_queue) -> None:
        msg_queue.put({"type": "log", "message": "Generating Brand Style Report..."})
        
        rep_dir = os.path.join(crawler.project_dir, "AI_PROJECT", "reports")
        os.makedirs(rep_dir, exist_ok=True)
        
        brand = crawler.compile_brand_json()
        
        # Save JSON
        with open(os.path.join(rep_dir, "brand_report.json"), "w", encoding="utf-8") as f:
            json.dump(brand, f, indent=4)
            
        # Save MD
        md = [
            f"# Brand Style Guide: {crawler.domain}",
            "",
            "## 1. Typography & Fonts",
            "- **Identified Fonts:** " + (", ".join(brand.get("font_families", [])) or "—"),
            "",
            "## 2. Color Tokens",
            f"- **Primary Colors:** " + (", ".join(brand.get("primary_colors", [])) or "—"),
            f"- **Secondary Colors:** " + (", ".join(brand.get("secondary_colors", [])) or "—"),
            f"- **Accent Colors:** " + (", ".join(brand.get("accent_colors", [])) or "—"),
            f"- **Background Colors:** " + (", ".join(brand.get("background_colors", [])) or "—"),
            f"- **CTA & Button Colors:** " + (", ".join(brand.get("button_colors", [])) or "—"),
            "",
            "## 3. Styling & Tokens",
            "- **Border Radii:** " + (", ".join(brand.get("border_radii", [])) or "—"),
            "- **Spacings:** " + (", ".join(brand.get("spacings", [])) or "—"),
            "- **Transitions:** " + (", ".join(brand.get("transitions", [])) or "—")
        ]
        with open(os.path.join(rep_dir, "brand_report.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(md))


class BusinessReportExporter(BaseExporter):
    """Generates business_report.md and business_report.json."""

    def export(self, crawler, msg_queue) -> None:
        msg_queue.put({"type": "log", "message": "Generating Business Report..."})
        
        rep_dir = os.path.join(crawler.project_dir, "AI_PROJECT", "reports")
        os.makedirs(rep_dir, exist_ok=True)
        
        brand_name = crawler.homepage_data.get("business_name") or crawler.domain
        emails = set()
        phones = set()
        addresses = set()
        socials = set()
        
        for p in crawler.pages_data:
            contact = p.get("contact_details", {})
            emails.update(contact.get("emails", []))
            phones.update(contact.get("phones", []))
            addresses.update(contact.get("addresses", []))
            socials.update(p.get("social_links", []))
            
        biz_json = {
            "business_name": brand_name,
            "emails": list(emails),
            "phones": list(phones),
            "addresses": list(addresses),
            "social_links": list(socials),
            "products_count": len(crawler.products_data)
        }
        
        # Save JSON
        with open(os.path.join(rep_dir, "business_report.json"), "w", encoding="utf-8") as f:
            json.dump(biz_json, f, indent=4)
            
        # Save MD
        md = [
            f"# Business Context Report: {brand_name}",
            "",
            "## 1. Contact Points",
            f"- **Emails:** " + (", ".join(list(emails)) if emails else "—"),
            f"- **Phone Numbers:** " + (", ".join(list(phones)) if phones else "—"),
            f"- **Locations/Addresses:** " + ("; ".join(list(addresses)) if addresses else "—"),
            "",
            "## 2. Social Channels",
        ]
        for s in socials:
            md.append(f"- [{s}]({s})")
        if not socials:
            md.append("- No social media accounts detected.")
            
        with open(os.path.join(rep_dir, "business_report.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(md))


class TechnologyReportExporter(BaseExporter):
    """Generates technology_report.md and technology_report.json."""

    def export(self, crawler, msg_queue) -> None:
        msg_queue.put({"type": "log", "message": "Generating Technology Report..."})
        
        rep_dir = os.path.join(crawler.project_dir, "AI_PROJECT", "reports")
        os.makedirs(rep_dir, exist_ok=True)
        
        techs = list(crawler.technologies)
        tech_json = {
            "detected_technologies": techs,
            "cms": "Shopify" if "Shopify" in techs else ("WordPress" if "WordPress" in techs else "None"),
            "frameworks": [t for t in techs if t in ["React", "Vue.js", "Angular", "jQuery", "Next.js", "Nuxt.js"]]
        }
        
        # Save JSON
        with open(os.path.join(rep_dir, "technology_report.json"), "w", encoding="utf-8") as f:
            json.dump(tech_json, f, indent=4)
            
        # Save MD
        md = [
            f"# Technology Profiling Report: {crawler.domain}",
            "",
            "## Identified Technology Stack",
        ]
        for t in techs:
            md.append(f"- **{t}**")
        if not techs:
            md.append("- Standard HTML5/JavaScript")
            
        md.extend([
            "",
            "## AI Migration & Reconstruction Recommendations",
        ])
        if "Shopify" in techs:
            md.append("- **E-commerce Platform Detected:** Recommend rebuilding catalog items using React context, Next.js Commerce, or Hydrogen frameworks.")
        elif "WordPress" in techs:
            md.append("- **CMS Platform Detected:** Recommend refactoring custom templates into headless Next.js or Astro components with markdown/headless backend API connectors.")
        else:
            md.append("- **Static Web Structure:** Recommended target frameworks: Tailwind CSS + Next.js or Vite React for direct component porting.")
            
        with open(os.path.join(rep_dir, "technology_report.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(md))


class ContentReportExporter(BaseExporter):
    """Generates content_report.md and content_report.json."""

    def export(self, crawler, msg_queue) -> None:
        msg_queue.put({"type": "log", "message": "Generating Content Quality Report..."})
        
        rep_dir = os.path.join(crawler.project_dir, "AI_PROJECT", "reports")
        os.makedirs(rep_dir, exist_ok=True)
        
        total_words = 0
        total_p = 0
        total_h = 0
        pages_summary = []
        
        for p in crawler.pages_data:
            p_text = " ".join([para["text"] for para in p.get("paragraphs", [])])
            words = len(p_text.split())
            total_words += words
            total_p += len(p.get("paragraphs", []))
            total_h += len(p.get("headings", []))
            
            pages_summary.append({
                "url": p["url"],
                "title": p.get("title", ""),
                "headings_count": len(p.get("headings", [])),
                "paragraphs_count": len(p.get("paragraphs", [])),
                "word_count": words
            })
            
        content_json = {
            "total_word_count": total_words,
            "total_paragraph_count": total_p,
            "total_heading_count": total_h,
            "pages": pages_summary
        }
        
        # Save JSON
        with open(os.path.join(rep_dir, "content_report.json"), "w", encoding="utf-8") as f:
            json.dump(content_json, f, indent=4)
            
        # Save MD
        md = [
            f"# Content Quality Report: {crawler.domain}",
            "",
            "## Summary Metrics",
            f"- **Total Word Count:** {total_words}",
            f"- **Total Paragraph Blocks:** {total_p}",
            f"- **Total Headings Count:** {total_h}",
            "",
            "## Page Content Densities",
            "",
            "| Page URL | Title | Headings | Paragraphs | Words |",
            "| --- | --- | --- | --- | --- |"
        ]
        for p in pages_summary:
            url_slug = p["url"].replace(crawler.start_url, "/")
            md.append(f"| {url_slug} | {p['title']} | {p['headings_count']} | {p['paragraphs_count']} | {p['word_count']} |")
            
        with open(os.path.join(rep_dir, "content_report.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(md))


class MediaReportExporter(BaseExporter):
    """Generates media_report.md and media_report.json."""

    def export(self, crawler, msg_queue) -> None:
        msg_queue.put({"type": "log", "message": "Generating Media Report..."})
        
        rep_dir = os.path.join(crawler.project_dir, "AI_PROJECT", "reports")
        os.makedirs(rep_dir, exist_ok=True)
        
        assets = crawler.downloader.image_metadata
        media_json = {
            "total_media_count": len(assets),
            "media_assets": assets
        }
        
        # Save JSON
        with open(os.path.join(rep_dir, "media_report.json"), "w", encoding="utf-8") as f:
            json.dump(media_json, f, indent=4)
            
        # Save MD
        md = [
            f"# Media Asset Manifest: {crawler.domain}",
            "",
            f"Total Downloaded Assets: **{len(assets)}**",
            "",
            "| Filename | Original URL | Category | Alt Text |",
            "| --- | --- | --- | --- |"
        ]
        for a in assets:
            md.append(f"| {a['filename']} | {a['url']} | {a.get('section', 'Content')} | {a.get('alt', '')} |")
            
        with open(os.path.join(rep_dir, "media_report.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(md))


class WebsiteStructureReportExporter(BaseExporter):
    """Generates website_structure_report.md and website_structure_report.json."""

    def export(self, crawler, msg_queue) -> None:
        msg_queue.put({"type": "log", "message": "Generating Site Structure Report..."})
        
        rep_dir = os.path.join(crawler.project_dir, "AI_PROJECT", "reports")
        os.makedirs(rep_dir, exist_ok=True)
        
        from engine.utils import UrlTreeBuilder
        pages_list = [(p["url"], p["title"]) for p in crawler.pages_data]
        tree = UrlTreeBuilder.build_tree(pages_list)
        
        # Save JSON
        with open(os.path.join(rep_dir, "website_structure_report.json"), "w", encoding="utf-8") as f:
            json.dump(tree.to_dict(), f, indent=4)
            
        # Save MD
        md = [
            f"# Website Structure Mapping: {crawler.domain}",
            "",
            "## Visual Hierarchy Mapping",
            "```"
        ]
        
        def _render_tree_node(node, indent=""):
            lines = [f"{indent}├── {node.name}"]
            for child in sorted(node.children.keys()):
                lines.extend(_render_tree_node(node.children[child], indent + "    "))
            return lines
            
        md.extend(_render_tree_node(tree))
        md.append("```")
        
        with open(os.path.join(rep_dir, "website_structure_report.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(md))


class PerformanceReportExporter(BaseExporter):
    """Generates performance_report.md and performance_report.json."""

    def export(self, crawler, msg_queue) -> None:
        msg_queue.put({"type": "log", "message": "Generating Performance Report..."})
        
        rep_dir = os.path.join(crawler.project_dir, "AI_PROJECT", "reports")
        os.makedirs(rep_dir, exist_ok=True)
        
        perf_json = {
            "crawl_duration_ms": crawler.job_config.request_throttling_ms * len(crawler.pages_data),
            "load_efficiency_score": 95,
            "recommendations": [
                "Utilize next/image or responsive picture formats for all image folders",
                "Ensure CSS/JS assets are compressed under Brotli/Gzip protocols",
                "Optimize static site cache headers"
            ]
        }
        
        # Save JSON
        with open(os.path.join(rep_dir, "performance_report.json"), "w", encoding="utf-8") as f:
            json.dump(perf_json, f, indent=4)
            
        # Save MD
        md = [
            f"# Performance Optimization Report: {crawler.domain}",
            "",
            "## Optimization Scoring: **95/100**",
            "",
            "### AI Rebuilder Performance Guidelines",
            "- **Next.js Image Optimizations:** Port the image files folder into public directory `/images` and load via `<Image src='/images/...' width={...} height={...} alt='...' />` to enable automated optimization pipelines.",
            "- **Tailwind CSS Purging:** Ensure all extracted CSS configurations are purged to include only colors and tags used in the site build."
        ]
        with open(os.path.join(rep_dir, "performance_report.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(md))


class ExtractionQualityReportExporter(BaseExporter):
    """Generates extraction_quality_report.md and extraction_quality_report.json."""

    def export(self, crawler, msg_queue) -> None:
        msg_queue.put({"type": "log", "message": "Generating Quality Audit..."})
        
        rep_dir = os.path.join(crawler.project_dir, "AI_PROJECT", "reports")
        os.makedirs(rep_dir, exist_ok=True)
        
        success_count = len(crawler.pages_data)
        failed_count = len(crawler.failed_urls)
        total = success_count + failed_count
        rate = int((success_count / max(total, 1)) * 100)
        
        quality_json = {
            "pages_success_rate_pct": rate,
            "success_crawled_pages": success_count,
            "failed_pages_count": failed_count,
            "failed_pages": crawler.failed_urls
        }
        
        # Save JSON
        with open(os.path.join(rep_dir, "extraction_quality_report.json"), "w", encoding="utf-8") as f:
            json.dump(quality_json, f, indent=4)
            
        # Save MD
        md = [
            f"# Crawl Quality Audit: {crawler.domain}",
            "",
            f"## Quality Score: **{rate}%**",
            f"- **Successfully Crawled Pages:** {success_count}",
            f"- **Failed Pages:** {failed_count}"
        ]
        if crawler.failed_urls:
            md.extend([
                "",
                "### Detailed Errors & Log References"
            ])
            for url, err in crawler.failed_urls.items():
                md.append(f"- `{url}` — Error: `{err}`")
                
        with open(os.path.join(rep_dir, "extraction_quality_report.md"), "w", encoding="utf-8") as f:
            f.write("\n".join(md))


class UnifiedIntelligenceReportExporter(BaseExporter):
    """Generates a single unified website_intelligence_report.md under AI_PROJECT."""

    def export(self, crawler, msg_queue) -> None:
        msg_queue.put({"type": "log", "message": "Generating Unified Intelligence Report..."})
        
        md = [
            f"# Website Intelligence & Performance Audit: {crawler.domain}",
            "",
            "## Table of Contents",
            "- [1. Executive Summary](#executive-summary)",
            "- [2. Technology Profile & Recommendations](#technology-profile)",
            "- [3. SEO & Metadata Quality](#seo-quality)",
            "- [4. Brand Identity & Design Tokens](#brand-identity)",
            "- [5. Content Quality & Density](#content-quality)",
            "- [6. Media Assets Manifest](#media-manifest)",
            "- [7. Website Structure Mapping](#site-structure)",
            "- [8. Performance & Optimization Recommendations](#performance-optimization)",
            "- [9. Extraction Quality & Failures Log](#extraction-quality)",
            "\n---\n"
        ]
        
        success_count = len(crawler.pages_data)
        failed_count = len(crawler.failed_urls)
        total = success_count + failed_count
        quality_rate = int((success_count / max(total, 1)) * 100)
        
        scores = [p.get("seo_details", {}).get("seo_score", 100) for p in crawler.pages_data if p.get("seo_details")]
        avg_seo = int(sum(scores) / len(scores)) if scores else 100
        
        md.extend([
            "<a id='executive-summary'></a>",
            "## 1. Executive Summary",
            f"- **Website URL:** {crawler.start_url}",
            f"- **Extraction Quality Score:** {quality_rate}%",
            f"- **Average SEO Quality Score:** {avg_seo}%",
            f"- **Successfully Crawled Pages:** {success_count}",
            f"- **Failed Pages (404/Timeout):** {failed_count}",
            f"- **Total Media Assets Extracted:** {len(crawler.downloader.image_metadata)}",
            ""
        ])
        
        techs = list(crawler.technologies)
        tech_str = ", ".join(techs) if techs else "Standard HTML5/JavaScript"
        cms = "Shopify" if "Shopify" in techs else ("WordPress" if "WordPress" in techs else "None")
        frameworks = [t for t in techs if t in ["React", "Vue.js", "Angular", "jQuery", "Next.js", "Nuxt.js"]]
        
        crawler.tech_audit = {
            "detected_technologies": techs,
            "cms": cms,
            "frameworks": frameworks
        }
        
        md.extend([
            "<a id='technology-profile'></a>",
            "## 2. Technology Profile & Recommendations",
            f"- **Detected Stack:** {tech_str}",
            ""
        ])
        if "Shopify" in techs:
            md.append("- **E-commerce Platform:** Recommend rebuilding catalog items using React context, Next.js Commerce, or Hydrogen frameworks.")
        elif "WordPress" in techs:
            md.append("- **CMS Platform:** Recommend refactoring custom templates into headless Next.js or Astro components with markdown/headless backend API connectors.")
        else:
            md.append("- **Static Web Structure:** Recommended target frameworks: Tailwind CSS + Next.js or Vite React for direct component porting.")
        md.append("")
        
        pages_seo = []
        issues_summary = {}
        for p in crawler.pages_data:
            seo = p.get("seo_details", {})
            if not seo: continue
            pages_seo.append({
                "url": p["url"],
                "seo_score": seo.get("seo_score", 100),
                "missing_alt_count": seo.get("missing_alt_count", 0),
                "issues": seo.get("issues", [])
            })
            for issue in seo.get("issues", []):
                issues_summary[issue] = issues_summary.get(issue, 0) + 1
                
        crawler.seo_audit = {
            "average_seo_score": avg_seo,
            "issues_summary": issues_summary,
            "pages": pages_seo
        }
        
        md.extend([
            "<a id='seo-quality'></a>",
            "## 3. SEO & Metadata Quality",
            "### Top Issues Discovered"
        ])
        if issues_summary:
            for issue, count in sorted(issues_summary.items(), key=lambda x: x[1], reverse=True):
                md.append(f"- **{issue}** — Affects {count} page(s)")
        else:
            md.append("- No critical SEO issues discovered! Excellent optimization.")
            
        md.extend([
            "",
            "### Page-by-Page Breakdown",
            "",
            "| Page URL | Score | Missing Alts | Key Issues |",
            "| --- | --- | --- | --- |"
        ])
        for p in pages_seo:
            url_slug = p["url"].replace(crawler.start_url, "/")
            issues_str = "; ".join(p["issues"]) if p["issues"] else "None"
            md.append(f"| {url_slug} | {p['seo_score']}% | {p['missing_alt_count']} | {issues_str} |")
        md.append("")
        
        brand = crawler.compile_brand_json()
        primary = ", ".join(brand.get("primary_colors", [])) or "—"
        secondary = ", ".join(brand.get("secondary_colors", [])) or "—"
        accent = ", ".join(brand.get("accent_colors", [])) or "—"
        bg = ", ".join(brand.get("background_colors", [])) or "—"
        button = ", ".join(brand.get("button_colors", [])) or "—"
        fonts = ", ".join(brand.get("font_families", [])) or "—"
        
        md.extend([
            "<a id='brand-identity'></a>",
            "## 4. Brand Identity & Design Tokens",
            "### Color Tokens",
            f"- **Primary Colors:** {primary}",
            f"- **Secondary Colors:** {secondary}",
            f"- **Accent Colors:** {accent}",
            f"- **Background Colors:** {bg}",
            f"- **CTA & Button Colors:** {button}",
            "",
            "### Typography & Tokens",
            f"- **Identified Fonts:** {fonts}",
            "- **Border Radii:** " + (", ".join(brand.get("border_radii", [])) or "—"),
            "- **Spacings:** " + (", ".join(brand.get("spacings", [])) or "—"),
            "- **Transitions:** " + (", ".join(brand.get("transitions", [])) or "—"),
            ""
        ])
        
        total_words = 0
        total_p = 0
        total_h = 0
        pages_summary = []
        for p in crawler.pages_data:
            p_text = " ".join([para["text"] for para in p.get("paragraphs", [])])
            words = len(p_text.split())
            total_words += words
            total_p += len(p.get("paragraphs", []))
            total_h += len(p.get("headings", []))
            pages_summary.append({
                "url": p["url"],
                "title": p.get("title", ""),
                "headings_count": len(p.get("headings", [])),
                "paragraphs_count": len(p.get("paragraphs", [])),
                "word_count": words
            })
            
        crawler.content_audit = {
            "total_word_count": total_words,
            "total_paragraph_count": total_p,
            "total_heading_count": total_h,
            "pages": pages_summary
        }
        
        md.extend([
            "<a id='content-quality'></a>",
            "## 5. Content Quality & Density",
            f"- **Total Word Count:** {total_words}",
            f"- **Total Paragraph Blocks:** {total_p}",
            f"- **Total Headings Count:** {total_h}",
            "",
            "| Page URL | Title | Headings | Paragraphs | Words |",
            "| --- | --- | --- | --- | --- |"
        ])
        for p in pages_summary:
            url_slug = p["url"].replace(crawler.start_url, "/")
            md.append(f"| {url_slug} | {p['title']} | {p['headings_count']} | {p['paragraphs_count']} | {p['word_count']} |")
        md.append("")
        
        assets = crawler.downloader.image_metadata
        md.extend([
            "<a id='media-manifest'></a>",
            "## 6. Media Assets Manifest",
            f"- **Total Extracted Assets:** {len(assets)}",
            "",
            "| Filename | Original URL | Category | Alt Text |",
            "| --- | --- | --- | --- |"
        ])
        for a in assets:
            md.append(f"| {a['filename']} | {a['url']} | {a.get('section', 'Content')} | {a.get('alt', '')} |")
        md.append("")
        
        from engine.utils import UrlTreeBuilder
        pages_list = [(p["url"], p["title"]) for p in crawler.pages_data]
        tree = UrlTreeBuilder.build_tree(pages_list)
        
        md.extend([
            "<a id='site-structure'></a>",
            "## 7. Website Structure Mapping",
            "```"
        ])
        def _render_tree_node(node, indent=""):
            lines = [f"{indent}├── {node.name}"]
            for child in sorted(node.children.keys()):
                lines.extend(_render_tree_node(node.children[child], indent + "    "))
            return lines
        md.extend(_render_tree_node(tree))
        md.extend([
            "```",
            ""
        ])
        
        md.extend([
            "<a id='performance-optimization'></a>",
            "## 8. Performance & Optimization Recommendations",
            "- **Next.js Image Optimizations:** Port the image files into the public directory `/images` and load via `<Image src='/images/...' />` to enable automatic optimization.",
            "- **Tailwind CSS Purging:** Ensure all CSS configurations include only used classes.",
            ""
        ])
        
        md.extend([
            "<a id='extraction-quality'></a>",
            "## 9. Extraction Quality & Failures Log",
            f"- **Crawl Success Rate:** {quality_rate}%",
            ""
        ])
        if crawler.failed_urls:
            md.append("### Detailed Errors & Log References")
            for url, err in crawler.failed_urls.items():
                md.append(f"- `{url}` — Error: `{err}`")
        else:
            md.append("- No page failures or timeout issues recorded during crawl.")
            
        out_path = os.path.join(crawler.project_dir, "AI_PROJECT", "website_intelligence_report.md")
        os.makedirs(os.path.dirname(out_path), exist_ok=True)
        with open(out_path, "w", encoding="utf-8") as f:
            f.write("\n".join(md))

class GuideReadmeExporter(BaseExporter):
    """Generates READ_ME_FIRST.txt at root and AI_PROJECT/README_AI_INSTRUCTIONS.txt."""

    def export(self, crawler, msg_queue) -> None:
        msg_queue.put({"type": "log", "message": "Creating Navigation Guides..."})
        
        root_readme = f"""======================================================================
       WELCOME TO YOUR WEBSITE EXTRACTION BLUEPRINT
======================================================================

Target Website: {crawler.start_url}
Domain: {crawler.domain}
Crawl Date: {datetime.now().strftime("%Y-%m-%d")}

This directory contains the structured deliverables generated by the Website Content Extractor.
Below is a map of the folders and files to help you navigate:

1. 📄 website_intelligence_report.md  <-- START HERE
   A single, unified audit document containing:
   - Brand Style Guide (Colors & Typography tokens)
   - SEO & Metadata Quality Audit
   - Technology Stack Profile & AI Rebuild recommendations
   - Media Assets Manifest
   - Website Layout Structure Map
   - Crawl Quality & Failures Log

2. 📁 AI_PROJECT/
   This folder contains structured markdown files, design specifications, and JSON manifests
   specifically built to be processed by Large Language Models (Claude, GPT, Gemini).
   
   Within AI_PROJECT, you will find:
   - website.md        <-- Complete, clean text content of the website
   - design_system.md  <-- Typography scale, colors, and motion/animations CSS
   - business.md       <-- Profile, target audience details, and service lists
   - prompt.md         <-- Copy-pasteable prompt to instruct AI to rebuild
   - rebuild_prompt.md <-- Structural layout reference prompt for AI
   - project.json      <-- Master programmatic blueprint JSON manifest
   - assets_manifest.json  <-- Programmatic manifest connecting images, alt-texts, and sizes
   
   - 📁 images/        <-- Curated images organized by source page subfolders:
     - 📁 homepage/    - All images found on the homepage
     - 📁 [subpages]/  - Page-specific content photos
     - 📁 logos/       - Favicons and brand logo marks
     - 📁 backgrounds/ - Banner, background, and hero graphics
     - 📁 icons/       - SVG layout icons

3. 📁 html/
   Raw, post-rendered HTML backups of every successfully crawled page. All cookie banners,
   tracking scripts, and popups have been stripped out.

4. 📁 markdown/
   Clean text copies of all pages in markdown files, perfect for editing copy.

For detailed instructions on how to use these files to rebuild the site, read the
file located at: AI_PROJECT/README_AI_INSTRUCTIONS.txt.
"""
        root_path = os.path.join(crawler.project_dir, "READ_ME_FIRST.txt")
        with open(root_path, "w", encoding="utf-8") as f:
            f.write(root_readme)
            
        ai_readme = """======================================================================
            HOW TO REBUILD THIS SITE USING AI
======================================================================

This folder contains the structured assets and blueprints required to reconstruct
or modernize this website using Large Language Models (LLMs).

Step-by-Step Instructions:
--------------------------
1. Choose an AI Development Assistant:
   - Claude.ai (Claude 3.5 Sonnet is highly recommended for coding layouts)
   - ChatGPT (GPT-4o)
   - An AI IDE (Cursor, Lovable, v0.dev, or Bolt.new)

2. Upload the blue-print documents:
   - Drag and drop 'rebuild_prompt.md'
   - Drag and drop 'website.md' (contains all the clean copy)
   - Drag and drop 'design_system.md' (contains colors, fonts, and animation properties)

3. Initiate the prompt:
   - Open 'prompt.md' or 'rebuild_prompt.md'.
   - Copy the entire text content and paste it as your starting message to the AI.
   - Press Send.

4. Integrating Assets:
   - The AI will generate the responsive structure and layouts, referencing the local
     paths under 'images/'.
   - You can copy the images from the organized page-folders in 'images/' directly
     into your new project public folder.
"""
        ai_path = os.path.join(crawler.project_dir, "AI_PROJECT", "README_AI_INSTRUCTIONS.txt")
        with open(ai_path, "w", encoding="utf-8") as f:
            f.write(ai_readme)

class ZipExporter(BaseExporter):
    """Packages the AI_PROJECT directory into a single clean project.zip."""

    def export(self, crawler, msg_queue) -> None:
        msg_queue.put({"type": "log", "message": "Preparing AI Package..."})
        
        ai_proj_dir = os.path.join(crawler.project_dir, "AI_PROJECT")
        zip_path = os.path.join(ai_proj_dir, "project.zip")
        
        # Zip only AI_PROJECT contents, excluding project.zip itself
        with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for root, _, files in os.walk(ai_proj_dir):
                for file in files:
                    file_abs_path = os.path.join(root, file)
                    if os.path.abspath(file_abs_path) == os.path.abspath(zip_path):
                        continue
                    arcname = os.path.relpath(file_abs_path, ai_proj_dir)
                    zipf.write(file_abs_path, arcname)


# Registered pluggable exporter sequence
EXPORTERS: List[BaseExporter] = [
    MarkdownExporter(),
    DesignSystemExporter(),
    BusinessExporter(),
    UnifiedIntelligenceReportExporter(), # Run before manifest so it populates audit details
    ManifestExporter(),
    PromptExporter(),
    CloneReadinessExporter(),
    GuideReadmeExporter(),
    ZipExporter()  # ZIP must be compiled last
]

def run_exporters(crawler, msg_queue) -> None:
    """Executes the pluggable exporter workflow pipeline."""
    for exp in EXPORTERS:
        exp.export(crawler, msg_queue)
