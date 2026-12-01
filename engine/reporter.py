import os
import json
from typing import Dict, Any, List

class AuditReporter:
    """Generates report.md, ai_summary.md, and rebuild_prompt.md for design reference."""
    
    @staticmethod
    def build(crawler) -> None:
        dest_dir = crawler.project_dir
        business_name = crawler.homepage_data.get("business_name") or crawler.domain
        
        # 1. Compile report.md
        report_path = os.path.join(dest_dir, "reports", "report.md")
        AuditReporter._build_report(crawler, report_path, business_name)
        
        # 2. Compile ai_summary.md
        summary_path = os.path.join(dest_dir, "ai_summary.md")
        AuditReporter._build_ai_summary(crawler, summary_path, business_name)
        
        # 3. Compile rebuild_prompt.md
        prompt_path = os.path.join(dest_dir, "rebuild_prompt.md")
        AuditReporter._build_rebuild_prompt(crawler, prompt_path, business_name)

    @staticmethod
    def _build_report(crawler, path: str, business_name: str) -> None:
        pages_count = len(crawler.pages_data)
        products_count = len(crawler.products_data)
        
        images_count = 0
        img_root = os.path.join(crawler.project_dir, "images")
        if os.path.exists(img_root):
            for _, _, files in os.walk(img_root):
                for f in files:
                    if f.lower().endswith(('.png', '.jpg', '.jpeg', '.webp', '.svg', '.gif', '.ico')):
                        images_count += 1
                        
        brand = crawler.compile_brand_json()
        fonts = brand.get("font_families", [])
        primary_colors = brand.get("primary_colors", [])
        
        social_links = set()
        for page in crawler.pages_data:
            social_links.update(page.get("social_links", []))
            
        techs = sorted(list(crawler.technologies))
        failed_downloads = getattr(crawler.downloader, "failed_urls", set())
        
        md = [
            f"# Content Extraction Audit Report: {business_name}",
            f"Target URL: **{crawler.start_url}**  ",
            f"Domain: `{crawler.domain}`\n",
            "## 1. Summary Statistics",
            f"* **Business Name:** {business_name}",
            f"* **Total Pages Crawled:** {pages_count}",
            f"* **Total Products Extracted:** {products_count}",
            f"* **Total Image Assets Saved:** {images_count}",
            "",
            "## 2. Brand Identity & Styles",
            "### Fonts Discovered"
        ]
        
        for f in fonts: md.append(f"* `{f}`")
        if not fonts: md.append("*No fonts detected.*")
        md.append("\n### Brand Colors")
        for c in primary_colors: md.append(f"* `{c}`")
        if not primary_colors: md.append("*No primary brand colors detected.*")
        
        md.append("\n## 3. Technology Stack")
        for t in techs: md.append(f"* {t}")
        if not techs: md.append("*No technologies detected.*")
        
        md.append("\n## 4. Navigation & Social Footprint")
        md.append("### Social Profiles")
        for link in sorted(list(social_links)): md.append(f"* [{link}]({link})")
        if not social_links: md.append("*No social links detected.*")
        
        md.append("\n## 5. Health & Crawler Summary")
        md.append("### Broken Pages / Crawl Failures")
        if crawler.failed_urls:
            md.append("| URL | Failure Reason |")
            md.append("| --- | --- |")
            for url, err in crawler.failed_urls.items():
                md.append(f"| {url} | `{err}` |")
        else:
            md.append("*No page failures recorded.*")
            
        md.append("\n### Failed / Missing Image Assets")
        for url in sorted(list(failed_downloads)): md.append(f"* `{url}`")
        if not failed_downloads: md.append("*No image download failures recorded.*")
        
        md.append("\n### Extraction Warnings")
        if crawler.warnings:
            for warning in crawler.warnings: md.append(f"* {warning}")
        else:
            md.append("*No extraction warnings.*")
            
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(md))

    @staticmethod
    def _build_ai_summary(crawler, path: str, business_name: str) -> None:
        pages_count = len(crawler.pages_data)
        products_count = len(crawler.products_data)
        brand = crawler.compile_brand_json()
        techs = ", ".join(crawler.technologies) if crawler.technologies else "HTML, CSS, JS"
        
        md = [
            f"# AI Redesign Summary: {business_name}",
            f"Crawl Site: `{crawler.start_url}`  ",
            f"Technology Base: `{techs}`\n",
            "## 1. Business Overview",
            f"The extracted project is a digital snapshot of **{business_name}**.",
            f"It contains **{pages_count} pages** and **{products_count} distinct products**.",
            "This structured layout provides content and data assets ready for a site migration or an advanced redesign.",
            "",
            "## 2. Branding & Style Guidelines",
            "### Color Theme",
            f"- **Primary Colors:** {', '.join(brand.get('primary_colors', []))}",
            f"- **Secondary Colors:** {', '.join(brand.get('secondary_colors', []))}",
            f"- **Accent Colors:** {', '.join(brand.get('accent_colors', []))}",
            f"- **Background Colors:** {', '.join(brand.get('background_colors', []))}",
            "",
            "### Typography",
            f"- **Fonts Used:** {', '.join(brand.get('font_families', []))}",
            "",
            "## 3. Site Architecture & Navigation Structure",
            "### Pages Map"
        ]
        
        for p in crawler.pages_data:
            md.append(f"- **{p['title']}** - [Link]({p['url']})")
            
        md.append("\n## 4. UX/UI Observations & Redesign Opportunities")
        md.append("1. **Modern Layout**: Elevate the design using grid spacing, card styles, and rounded borders.")
        md.append("2. **Visual Hierarchy**: Refine typography by adjusting size ratios and line heights for Outfit, Inter, or Outfit fonts.")
        md.append("3. **Interactivity**: Add micro-interactions (hover translations, button animations, image zoom on product gallery).")
        md.append("4. **Responsive Flex**: Ensure standard mobile responsiveness across device viewports.")
        md.append("5. **Speed & Compression**: Convert downloaded jpeg/png files to webp and SVG shapes to optimize load times.")
        
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(md))

    @staticmethod
    def _build_rebuild_prompt(crawler, path: str, business_name: str) -> None:
        brand = crawler.compile_brand_json()
        
        md = [
            f"# Rebuild Prompt: {business_name}",
            "",
            "You are a premium frontend developer and UI/UX expert. Your task is to rebuild and completely redesign this website into a modern, state-of-the-art digital experience.",
            "",
            "## Rebuild Objectives",
            "1. **Modern Layout Architecture**: Use CSS Grid and Flexbox to build a visually striking structure. Avoid rigid blocks; prioritize breathing room, elegant spacing, and smooth typography.",
            "2. **State-of-the-Art Typography**: Utilize premium web fonts like Inter, Outfit, or Playfair Display to structure headings and copy.",
            "3. **Curated HSL Palette**: Expand the extracted brand colors into a clean, harmonious light/dark theme.",
            "4. **Product Mapping**: Reference products inside `products.csv` or `json/products.json` to populate products grids, category layouts, details pages, cart logic, and pricing tables.",
            "5. **Micro-Animations**: Add CSS hover animations, header scroll transitions, card offsets, and button glow states to create a premium, reactive interface.",
            "",
            "## Collected Design Assets",
            "- **Master Schema:** [project.json](file:///json/project.json) - Contains all pages copy, metadata, navigation structure, and brand details.",
            "- **Layout Sections Tree:** [site_map.json](file:///json/site_map.json) - Details the exact structure of page blocks.",
            "- **Visual Assets Mapping:** [image_metadata.json](file:///json/image_metadata.json) - Connects image files to their pages, selector paths, and OCR texts.",
            "- **Combined Page Text:** [website.md](file:///website.md) - Compiled markdown containing all pages text.",
            "- **Color Palettes:**",
            f"  - Primary: `{', '.join(brand.get('primary_colors', []))}`",
            f"  - Secondary: `{', '.join(brand.get('secondary_colors', []))}`",
            f"  - Accents: `{', '.join(brand.get('accent_colors', []))}`",
            "",
            "## Redesign Prompt for Claude or Lovable",
            "```text",
            f"Reconstruct the website for {business_name} using the data in the project zip. ",
            "Ensure you maintain the original text copy and product data, but design a premium, modern experience. ",
            "Use subtle animations, responsive flex grids, elegant cards, and clear typography. ",
            "```"
        ]
        
        with open(path, "w", encoding="utf-8") as f:
            f.write("\n".join(md))
