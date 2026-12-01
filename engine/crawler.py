import os
import json
import csv
import re
import asyncio
from urllib.parse import urlparse, urljoin
from urllib.robotparser import RobotFileParser
from typing import Dict, Any, List, Set, Tuple, Optional

from engine.logger import logger
from engine.browser import BrowserManager
from engine.extractor import ContentExtractor
from engine.downloader import AssetDownloader
from engine.utils import get_domain, is_internal_url, get_url_path_slug, clean_url, detect_technologies, create_zip
from utils.constants import DEFAULT_USER_AGENT

class Crawler:
    """Orchestrates asynchronous web crawling, throttling, compliance, state serialization, and final AI formats output."""
    
    def __init__(self, job_config, progress_callback=None) -> None:
        self.job_config = job_config
        self.start_url = clean_url(job_config.website)
        self.domain = get_domain(self.start_url)
        self.project_dir = job_config.output_directory
        self.progress_callback = progress_callback
        self.cancelled = False
        self.current_phase = "Phase 1 / 7: Scanning Pages"
        
        # Subdirectories layout (assets inside AI_PROJECT, raw backups/reports outside)
        self.dirs = {
            "screenshots": os.path.join(self.project_dir, "AI_PROJECT", "screenshots"),
            "images": os.path.join(self.project_dir, "AI_PROJECT", "images"),
            "html": os.path.join(self.project_dir, "html"),
            "markdown": os.path.join(self.project_dir, "markdown"),
            "json": os.path.join(self.project_dir, "AI_PROJECT", "json"),
            "reports": os.path.join(self.project_dir, "reports"),
        }
        
        # Ensure directories exist
        if not getattr(self.job_config, "scan_only", False):
            for path in self.dirs.values():
                os.makedirs(path, exist_ok=True)
                
            for cat in ["products", "logos", "icons", "backgrounds"]:
                os.makedirs(os.path.join(self.dirs["images"], cat), exist_ok=True)
            
        # In-memory datasets
        self.pages_data: List[Dict[str, Any]] = []
        self.products_data: List[Dict[str, Any]] = []
        self.navigation_data: List[Dict[str, str]] = []
        self.homepage_data: Dict[str, Any] = {}
        self.site_map_data: List[Dict[str, Any]] = []
        
        # Design token stats
        self.font_families: Set[str] = set()
        self.bg_colors: Dict[str, int] = {}
        self.btn_colors: Dict[str, int] = {}
        self.text_colors: Dict[str, int] = {}
        self.border_colors: Dict[str, int] = {}
        self.border_radii: Dict[str, int] = {}
        self.spacings: Dict[str, int] = {}
        self.transitions: Dict[str, int] = {}
        
        # Crawl logging
        self.motion_hover_rules: List[Dict[str, Any]] = []
        self.motion_keyframes: List[Dict[str, Any]] = []
        self.visited_urls: Set[str] = set()
        self.failed_urls: Dict[str, str] = {}
        self.warnings: List[str] = []
        self.technologies: Set[str] = set()
        
        # Helpers
        self.downloader = AssetDownloader(self.project_dir, job_config.ocr_images, user_agent=DEFAULT_USER_AGENT)
        self.downloader.scan_only = getattr(job_config, "scan_only", False)
        self.browser_manager = BrowserManager(job_config)

    def _emit_progress(self, message: str, **kwargs) -> None:
        if self.progress_callback:
            phase = kwargs.get("phase", self.current_phase)
            self.progress_callback({
                "type": kwargs.get("type", "status"),
                "phase": phase,
                "message": message,
                "pages_crawled": len(self.pages_data),
                "images_downloaded": len(self.downloader.downloaded_urls),
                "products_found": len(self.products_data),
                "current_url": kwargs.get("current_url", ""),
                "progress_pct": min(len(self.pages_data) / max(self.job_config.max_pages, 1), 1.0)
            })

    def check_robots_txt(self, url: str) -> bool:
        """Verifies if the URL is allowed to be crawled according to robots.txt rules."""
        if not self.job_config.respect_robots_txt:
            return True
        try:
            parsed = urlparse(url)
            robots_url = f"{parsed.scheme}://{parsed.netloc}/robots.txt"
            rp = RobotFileParser()
            rp.set_url(robots_url)
            rp.read()
            # Standard test for user-agent *
            return rp.can_fetch("*", url)
        except Exception:
            # Default to true if parse/read fails
            return True

    def save_state(self, queue: List[Tuple[str, int]]) -> None:
        """Serializes current crawler progress to disk for session resume."""
        if getattr(self.job_config, "scan_only", False):
            return
        state_path = os.path.join(self.project_dir, "crawl_state.json")
        state = {
            "visited_urls": list(self.visited_urls),
            "failed_urls": self.failed_urls,
            "queue": queue,
            "pages_data": self.pages_data,
            "products_data": self.products_data,
            "navigation_data": self.navigation_data,
            "homepage_data": self.homepage_data,
            "site_map_data": self.site_map_data,
            "technologies": list(self.technologies),
            "font_families": list(self.font_families),
            "bg_colors": self.bg_colors,
            "btn_colors": self.btn_colors,
            "text_colors": self.text_colors,
            "border_colors": self.border_colors,
        }
        try:
            with open(state_path, "w", encoding="utf-8") as f:
                json.dump(state, f, indent=4)
        except Exception as e:
            logger.debug(f"Failed to serialize crawl state: {e}")

    def load_state(self) -> Optional[List[Tuple[str, int]]]:
        """Restores crawl progress from crawl_state.json if it exists."""
        if getattr(self.job_config, "scan_only", False):
            return None
        state_path = os.path.join(self.project_dir, "crawl_state.json")
        if os.path.exists(state_path) and self.job_config.resume_crawl:
            try:
                with open(state_path, "r", encoding="utf-8") as f:
                    state = json.load(f)
                self.visited_urls = set(state.get("visited_urls", []))
                self.failed_urls = state.get("failed_urls", {})
                self.pages_data = state.get("pages_data", [])
                self.products_data = state.get("products_data", [])
                self.navigation_data = state.get("navigation_data", [])
                self.homepage_data = state.get("homepage_data", {})
                self.site_map_data = state.get("site_map_data", [])
                self.technologies = set(state.get("technologies", []))
                self.font_families = set(state.get("font_families", []))
                self.bg_colors = state.get("bg_colors", {})
                self.btn_colors = state.get("btn_colors", {})
                self.text_colors = state.get("text_colors", {})
                self.border_colors = state.get("border_colors", {})
                
                # Convert list entries back to tuple list
                return [tuple(item) for item in state.get("queue", [])]
            except Exception as e:
                logger.debug(f"Error loading crawl state: {e}")
        return None

    def delete_state_file(self) -> None:
        """Cleans up serialization files after successful crawls."""
        state_path = os.path.join(self.project_dir, "crawl_state.json")
        if os.path.exists(state_path):
            try:
                os.remove(state_path)
            except Exception:
                pass

    async def crawl(self) -> None:
        """Executes crawl, respecting throttling, robots rules, and managing state checkpoints."""
        self._emit_progress("Starting extraction...")
        await self.browser_manager.start()
        self.downloader.start_workers(count=3)
        
        # Look for state to resume
        resumed_queue = self.load_state()
        if resumed_queue is not None:
            logger.info("Resuming crawl session from saved checkpoint...")
            self._emit_progress("Resuming crawl session from checkpoint...")
            queue = resumed_queue
        else:
            selected = getattr(self.job_config, "selected_urls", None)
            if selected:
                queue = [(url, 0) for url in selected]
                self.visited_urls = set(selected)
            else:
                queue = [(self.start_url, 0)]
                self.visited_urls.add(self.start_url)
            
        page_count = len(self.pages_data)
        
        # Execution loop
        page_since_recycle = 0
        while queue and page_count < self.job_config.max_pages:
            if page_since_recycle >= 15:
                logger.info("Recycling browser context to prevent memory leaks...")
                await self.browser_manager.recycle_context()
                page_since_recycle = 0
            if self.cancelled:
                logger.info("Crawl cancellation requested.")
                self._emit_progress("Crawl cancelled by user.")
                break
                
            # Periodic serialization checkpoint
            self.save_state(queue)
            
            url, depth = queue.pop(0)
            
            # Check compliance rules
            if not self.check_robots_txt(url):
                logger.warning(f"Robots.txt constraint: Skipping {url}")
                self.failed_urls[url] = "Blocked by robots.txt"
                self._emit_progress(f"Blocked by robots.txt: {url}", current_url=url)
                continue
                
            # Throttling
            if self.job_config.request_throttling_ms > 0:
                await asyncio.sleep(self.job_config.request_throttling_ms / 1000.0)
                
            try:
                result = await self.process_page(url, depth)
                if result:
                    new_links, processed_depth = result
                    page_count += 1
                    page_since_recycle += 1
                    
                    # Add newly discovered links
                    for link in new_links:
                        selected = getattr(self.job_config, "selected_urls", None)
                        if selected and link not in selected:
                            continue
                        if link not in self.visited_urls and processed_depth + 1 <= self.job_config.max_depth:
                            self.visited_urls.add(link)
                            queue.append((link, processed_depth + 1))
            except Exception as e:
                logger.error(f"Error crawling {url}: {e}")
                self.failed_urls[url] = str(e)
                
        # Finalize and shut down
        self.save_state(queue) # save last checkpoint
        
        self.current_phase = "Phase 2 / 7: Downloading Images"
        self._emit_progress("Completing remaining image downloads...")
        await self.downloader.stop_workers()
        
        self.current_phase = "Phase 3 / 7: Analyzing Layout"
        self._emit_progress("Analyzing layout assets...")
        # Process intercepted files for metadata indexing
        await self.downloader.process_intercepted_assets(
            self.browser_manager.network_assets, 
            [img for p in self.pages_data for img in p.get("images_meta", [])]
        )
        
        # Exporters will be executed externally by extraction_tab thread
        if not self.cancelled:
            self.delete_state_file()
            
        await self.browser_manager.close()
        # The 'done' event will be emitted by the GUI wrapper after exporters complete.

    async def process_page(self, url: str, depth: int) -> Optional[Tuple[List[str], int]]:
        """Handles single page rendering, metadata extraction, and queuing downloads."""
        self._emit_progress(f"Crawling: {url}", current_url=url)
        slug = get_url_path_slug(url)
        is_homepage = (url == self.start_url)
        
        url_path = urlparse(url).path.lower()
        is_special = any(kw in url_path for kw in ["checkout", "cart", "contact", "about"])
        is_prod_like = any(kw in url_path for kw in ["/product/", "/products/", "/item/", "/p/"])
        
        take_screenshot = is_homepage or is_special or is_prod_like
        screenshot_name = f"{slug}.png"
        screenshot_path = os.path.join(self.dirs["screenshots"], screenshot_name) if take_screenshot else None
        
        # Navigate page
        html, headers, design_tokens = await self.fetch_page_with_retry(url, screenshot_path)
        if not html:
            return None
            
        extractor = ContentExtractor(html, url)
        is_product = extractor.is_product_page()
        
        scan_only = getattr(self.job_config, "scan_only", False)
        selected_types = getattr(self.job_config, "selected_content_types", None)

        # Export HTML backup
        if not scan_only:
            html_path = os.path.join(self.dirs["html"], f"{slug}.html")
            with open(html_path, "w", encoding="utf-8") as f:
                f.write(extractor.clean_html())
            
        # Export Markdown
        if not scan_only and (selected_types is None or "Text Content" in selected_types):
            md_content = extractor.html_to_markdown()
            md_path = os.path.join(self.dirs["markdown"], f"{slug}.md")
            with open(md_path, "w", encoding="utf-8") as f:
                f.write(f"# {extractor.soup.title.string or slug}\nURL: {url}\n\n{md_content}")
            
        # Technology signature profiling
        page_techs = detect_technologies(html, headers)
        self.technologies.update(page_techs)
        
        # Extract images, videos, and layouts
        page_images = extractor.extract_all_images()
        bg_images = extractor.extract_background_images()
        logos = extractor.extract_logos()
        hero_images = extractor.extract_hero_images()
        videos = extractor.extract_videos()
        
        # Save page structural map
        self.site_map_data.append(extractor.extract_site_map())
        
        # Queue non-blocking downloads for media assets
        download_allowed = self.job_config.download_media
        if selected_types is not None:
            download_allowed = "Images" in selected_types or "Logos" in selected_types or "Icons" in selected_types

        if not scan_only:
            # Favicon download helper
            if selected_types is None or "Logos" in selected_types:
                favicon_tag = extractor.soup.find("link", rel=re.compile(r'icon|shortcut icon', re.IGNORECASE))
                if favicon_tag and favicon_tag.get("href"):
                    fav_url = urljoin(url, favicon_tag.get("href"))
                    await self.downloader.queue_download(fav_url, "logo", url, "favicon", "favicon")

            if selected_types is None or "Logos" in selected_types:
                for logo in logos:
                    await self.downloader.queue_download(logo["url"], "logo", url, logo["alt"], "logo", logo["selector"])

            if selected_types is None or "Images" in selected_types:
                for hero in hero_images:
                    await self.downloader.queue_download(hero["url"], "hero", url, hero["alt"], "hero", hero["selector"])
                for bg in bg_images:
                    await self.downloader.queue_download(bg, "background", url)

            if selected_types is None or "Videos" in selected_types:
                for vid in videos:
                    await self.downloader.queue_download(vid, "video", url)
                    
            if is_product and (selected_types is None or "Product Information" in selected_types):
                prod_data = extractor.extract_product_data()
                for prod_img in prod_data.get("product_images", []):
                    await self.downloader.queue_download(prod_img, "product", url, prod_data.get("name", ""))
            
            # Queue general page images
            if selected_types is None or "Images" in selected_types:
                for img in page_images:
                    await self.downloader.queue_download(img["url"], img["section"], url, img["alt"], img["class"], img["selector"])
                
        # Scrape headings and text paragraphs
        headings, paragraphs = extractor.extract_headings_paragraphs()
        page_entry = {
            "title": extractor.soup.title.string or slug,
            "url": url,
            "headings": headings,
            "paragraphs": paragraphs,
            "contact_details": extractor.extract_contact_details(),
            "social_links": extractor.extract_social_links(),
            "images_meta": page_images,
            "seo_details": extractor.extract_seo_details(),
            "has_form": bool(extractor.soup.find("form")),
            "videos": videos
        }
        self.pages_data.append(page_entry)
        
        if is_homepage:
            logger.info("Scanning homepage...")
            self._emit_progress("Scanning homepage...", current_url=url)
            self.homepage_data = {
                "business_name": extractor.extract_business_name(),
                "logo": logos[0]["url"] if logos else "",
                "hero_images": [h["url"] for h in hero_images],
                "navigation_items": extractor.extract_navigation(),
                "headings": headings,
                "paragraphs": paragraphs,
                "buttons": extractor.extract_buttons(),
                "contact_details": extractor.extract_contact_details(),
                "social_links": extractor.extract_social_links(),
                "images": [img["url"] for img in page_images],
                "videos": videos,
                "background_images": bg_images,
                "fonts": design_tokens.get("fonts", []),
                "colors": {
                    "backgrounds": design_tokens.get("backgrounds", []),
                    "texts": design_tokens.get("texts", []),
                    "buttons": design_tokens.get("buttons", [])
                }
            }
            self.navigation_data = extractor.extract_navigation()
            
        self.aggregate_design_tokens(design_tokens)
        
        # Scrape e-commerce specifications
        if is_product:
            logger.info(f"Extracting product: {url}")
            self._emit_progress(f"Extracting product: {url}", current_url=url)
            prod_data = extractor.extract_product_data()
            prod_data["product_page_screenshot"] = f"screenshots/{screenshot_name}" if screenshot_path else ""
            self.products_data.append(prod_data)
            
        # Discover links
        discovered_links = []
        for link in extractor.soup.find_all("a", href=True):
            href = link.get("href")
            abs_href = urljoin(url, href)
            cleaned = clean_url(abs_href)
            
            # Blog pages skip check
            if self.job_config.ignore_blogs:
                if any(x in urlparse(cleaned).path.lower() for x in ["/blog", "/news", "/posts", "/post"]):
                    continue
                    
            if is_internal_url(cleaned, self.start_url):
                path_lower = urlparse(cleaned).path.lower()
                if not any(path_lower.endswith(ext) for ext in [".png", ".jpg", ".jpeg", ".gif", ".pdf", ".zip", ".webp", ".svg", ".docx", ".xlsx", ".ico"]):
                    discovered_links.append(cleaned)
                    
        # If product priority is set, sort product-like URLs to the front
        if self.job_config.prioritize_products:
            discovered_links.sort(key=lambda l: not any(p in urlparse(l).path.lower() for p in ["/product", "/item", "/p/"]))
            
        return list(set(discovered_links)), depth

    async def fetch_page_with_retry(
        self, 
        url: str, 
        screenshot_path: Optional[str] = None
    ) -> Tuple[Optional[str], Dict[str, str], Dict[str, Any]]:
        """Handles page rendering with navigation retries, static permutations, and interactive click fallbacks."""
        try:
            html, headers, design_tokens = await self.browser_manager.fetch_page(url, screenshot_path)
            return html, headers, design_tokens
        except Exception as direct_err:
            err_str = str(direct_err)
            logger.warning(f"Plan A (Direct Load) failed for {url}: {err_str}")
            is_404 = "404" in err_str or "status: 404" in err_str
            
            # Plan B: Path Permutations
            if is_404:
                parsed = urlparse(url)
                path = parsed.path
                if path and path != "/":
                    permutations = []
                    if not path.endswith(".html"):
                        permutations.append(urljoin(url, path.rstrip("/") + ".html"))
                        permutations.append(urljoin(url, path.rstrip("/") + "/index.html"))
                    if not path.endswith("/"):
                        permutations.append(urljoin(url, path + "/"))
                        
                    for alt_url in permutations:
                        logger.info(f"Plan B: Trying path permutation fallback: {alt_url}")
                        try:
                            html, headers, design_tokens = await self.browser_manager.fetch_page(alt_url, screenshot_path)
                            logger.info(f"Plan B SUCCESS: Loaded {alt_url} instead of {url}")
                            return html, headers, design_tokens
                        except Exception:
                            pass
            
            # Plan C: Interactive Click
            selected_selector = None
            for nav in self.navigation_data:
                if nav.get("url") == url and nav.get("selector"):
                    selected_selector = nav.get("selector")
                    break
            
            if not selected_selector and self.homepage_data:
                for nav in self.homepage_data.get("navigation_items", []):
                    if nav.get("url") == url and nav.get("selector"):
                        selected_selector = nav.get("selector")
                        break
                        
            if selected_selector:
                logger.info(f"Plan C: Trying interactive click fallback on selector: {selected_selector}")
                try:
                    html, headers, design_tokens = await self.browser_manager.fetch_page_via_click(
                        self.start_url, selected_selector, url, screenshot_path
                    )
                    logger.info(f"Plan C SUCCESS: Loaded {url} via click from homepage.")
                    return html, headers, design_tokens
                except Exception as click_err:
                    logger.warning(f"Plan C failed for {url}: {click_err}")
                    
            # Plan D: Direct Retry
            logger.warning(f"All standard fallbacks exhausted. Retrying direct load once...")
            try:
                await asyncio.sleep(1.5)
                html, headers, design_tokens = await self.browser_manager.fetch_page(url, screenshot_path)
                return html, headers, design_tokens
            except Exception as retry_err:
                logger.error(f"Final retry failed for {url}: {retry_err}")
                self.failed_urls[url] = str(retry_err)
                return None, {}, {}

    def aggregate_design_tokens(self, design_tokens: Dict[str, Any]) -> None:
        for font in design_tokens.get("fonts", []): self.font_families.add(font)
        for col in design_tokens.get("backgrounds", []): self.bg_colors[col] = self.bg_colors.get(col, 0) + 1
        for col in design_tokens.get("buttons", []): self.btn_colors[col] = self.btn_colors.get(col, 0) + 1
        for col in design_tokens.get("texts", []): self.text_colors[col] = self.text_colors.get(col, 0) + 1
        for val in design_tokens.get("border_radii", []): self.border_radii[val] = self.border_radii.get(val, 0) + 1
        for val in design_tokens.get("spacings", []): self.spacings[val] = self.spacings.get(val, 0) + 1
        for val in design_tokens.get("transitions", []): self.transitions[val] = self.transitions.get(val, 0) + 1
        
        motion = design_tokens.get("motion", {})
        for rule in motion.get("hover_rules", []):
            if rule not in self.motion_hover_rules:
                self.motion_hover_rules.append(rule)
        for keyframe in motion.get("keyframes", []):
            if keyframe not in self.motion_keyframes:
                self.motion_keyframes.append(keyframe)

    def compile_brand_json(self) -> Dict[str, Any]:
        def get_sorted(colors_dict: Dict[str, int]) -> List[str]:
            return [k for k, _ in sorted(colors_dict.items(), key=lambda item: item[1], reverse=True)]
        bg = get_sorted(self.bg_colors)
        btn = get_sorted(self.btn_colors)
        text = get_sorted(self.text_colors)
        
        primary = [btn[0]] if btn else []
        if text:
            for color in text:
                if color not in primary: primary.append(color); break
        secondary = []
        for color in text[1:] + bg:
            if color not in primary and color not in secondary:
                secondary.append(color)
                if len(secondary) >= 2: break
        accent = [btn[1]] if len(btn) > 1 else []
        
        return {
            "font_families": list(self.font_families)[:5],
            "primary_colors": primary[:2],
            "secondary_colors": secondary[:2],
            "accent_colors": accent[:2],
            "background_colors": bg[:3],
            "button_colors": btn[:3],
            "border_radii": get_sorted(self.border_radii)[:3],
            "spacings": get_sorted(self.spacings)[:3],
            "transitions": get_sorted(self.transitions)[:3]
        }

    async def save_aggregated_data(self) -> None:
        """Saves site_map, technologies, products CSV, master project JSON, website.md, and project.zip."""
        logger.info("Saving unified content packages...")
        self._emit_progress("Saving unified content packages...")
        
        # Save standard outputs
        brand = self.compile_brand_json()
        
        # 1. Save site_map.json
        sitemap_path = os.path.join(self.project_dir, "json", "site_map.json")
        with open(sitemap_path, "w", encoding="utf-8") as f:
            json.dump(self.site_map_data, f, indent=4)
            
        # 2. Save technology.json
        tech_path = os.path.join(self.project_dir, "json", "technology.json")
        with open(tech_path, "w", encoding="utf-8") as f:
            json.dump(list(self.technologies), f, indent=4)
            
        # 3. Save products.csv
        csv_path = os.path.join(self.project_dir, "products.csv")
        if self.products_data:
            keys = self.products_data[0].keys()
            with open(csv_path, "w", newline="", encoding="utf-8") as f:
                writer = csv.DictWriter(f, fieldnames=keys)
                writer.writeheader()
                for prod in self.products_data:
                    row = {k: (json.dumps(v) if isinstance(v, (list, dict)) else v) for k, v in prod.items()}
                    writer.writerow(row)
            logger.info(f"Products CSV exported: {csv_path}")
            
        # 4. Save project.json (Unified Master JSON)
        project_json = {
            "website": self.start_url,
            "brand": brand,
            "pages": self.pages_data,
            "products": self.products_data,
            "navigation": self.navigation_data,
            "site_map": self.site_map_data,
            "images": self.downloader.image_metadata,
            "fonts": brand.get("font_families", []),
            "colors": {
                "primary": brand.get("primary_colors", []),
                "secondary": brand.get("secondary_colors", []),
                "accent": brand.get("accent_colors", [])
            }
        }
        master_json_path = os.path.join(self.project_dir, "json", "project.json")
        with open(master_json_path, "w", encoding="utf-8") as f:
            json.dump(project_json, f, indent=4)
            
        # 5. Save website.md (Combined Markdown Document)
        md_lines = [f"# Website Content Archive: {self.domain}", ""]
        md_lines.append("## Table of Contents")
        for page in self.pages_data:
            title = page.get("title", "Untitled Page")
            slug = get_url_path_slug(page["url"])
            md_lines.append(f"- [{title}](#{slug})")
        md_lines.append("\n---\n")
        
        for page in self.pages_data:
            slug = get_url_path_slug(page["url"])
            md_path = os.path.join(self.dirs["markdown"], f"{slug}.md")
            if os.path.exists(md_path):
                with open(md_path, "r", encoding="utf-8") as f:
                    page_md = f.read()
                md_lines.append(f"<a id='{slug}'></a>")
                md_lines.append(page_md)
                md_lines.append("\n\n---\n\n")
                
        website_md_path = os.path.join(self.project_dir, "website.md")
        with open(website_md_path, "w", encoding="utf-8") as f:
            f.write("\n".join(md_lines))
            
        # Write individual files
        homepage_path = os.path.join(self.dirs["json"], "homepage.json")
        with open(homepage_path, "w", encoding="utf-8") as f:
            json.dump(self.homepage_data, f, indent=4)
            
        products_path = os.path.join(self.dirs["json"], "products.json")
        with open(products_path, "w", encoding="utf-8") as f:
            json.dump(self.products_data, f, indent=4)
            
        pages_path = os.path.join(self.dirs["json"], "pages.json")
        with open(pages_path, "w", encoding="utf-8") as f:
            json.dump(self.pages_data, f, indent=4)
            
        brand_path = os.path.join(self.dirs["json"], "brand.json")
        with open(brand_path, "w", encoding="utf-8") as f:
            json.dump(brand, f, indent=4)
            
        navigation_path = os.path.join(self.dirs["json"], "navigation.json")
        with open(navigation_path, "w", encoding="utf-8") as f:
            json.dump(self.navigation_data, f, indent=4)
