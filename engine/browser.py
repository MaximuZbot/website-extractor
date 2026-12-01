import os
import json
import asyncio
from urllib.parse import urlparse
from playwright.async_api import async_playwright, Browser, BrowserContext, Page
from typing import Dict, Any, Tuple, Optional, List, Set
from engine.logger import logger

class BrowserManager:
    """Manages the Playwright Chromium browser session, network interception, and HAR logging."""
    
    def __init__(self, job_config) -> None:
        self.job_config = job_config
        self.playwright = None
        self.browser: Optional[Browser] = None
        self.context: Optional[BrowserContext] = None
        
        # Intercepted asset tracking
        self.network_assets: List[Dict[str, Any]] = []
        self.saved_urls: Set[str] = set()

    async def start(self) -> None:
        """Launches Chromium browser, records HAR file, and restores session state."""
        logger.info("Opening browser...")
        self.playwright = await async_playwright().start()
        
        # Ensure output directory exists before launching Playwright (needed for HAR recording)
        os.makedirs(self.job_config.output_directory, exist_ok=True)
        
        self.browser = await self.playwright.chromium.launch(
            headless=True
        )
        
        # Set up HAR and session state paths
        har_path = os.path.join(self.job_config.output_directory, "network.har")
        session_path = os.path.join(self.job_config.output_directory, "session.json")
        
        # Restore storage state if session file exists
        storage_state = session_path if os.path.exists(session_path) else None
        if storage_state:
            logger.info("Restoring active session state from session.json...")
            
        context_args = {
            "viewport": {"width": 1920, "height": 1080},
            "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
            "storage_state": storage_state
        }
        if not getattr(self.job_config, "scan_only", False):
            context_args["record_har_path"] = har_path

        self.context = await self.browser.new_context(**context_args)
        self.context.set_default_timeout(30000)

    async def close(self) -> None:
        """Saves storage states, writes network assets log, and closes browser instances."""
        if self.context:
            await self.save_session_and_assets()
            await self.context.close()
        if self.browser:
            await self.browser.close()
        if self.playwright:
            await self.playwright.stop()
        logger.debug("Browser closed.")

    async def fetch_page(
        self, 
        url: str, 
        screenshot_path: Optional[str] = None
    ) -> Tuple[str, Dict[str, str], Dict[str, Any]]:
        """Navigates to URL, intercepts background requests, captures styling details, and takes screenshots."""
        if not self.context:
            raise RuntimeError("Browser not started. Call start() first.")

        page = await self.context.new_page()
        
        # Register response interceptor for this page instance
        page.on("response", lambda res: asyncio.create_task(self._intercept_response(res, url)))
        
        try:
            logger.debug(f"Navigating to {url}...")
            try:
                response = await page.goto(url, wait_until="domcontentloaded", timeout=15000)
                if response:
                    headers = dict(response.headers)
                    status = response.status
                    if status >= 400:
                        raise Exception(f"HTTP navigation error status: {status}")
                else:
                    headers = {}
                    status = 200
            except Exception as nav_err:
                if "status: 404" in str(nav_err) or "404" in str(nav_err):
                    raise nav_err
                logger.warning(f"Navigation to {url} timed out or failed: {nav_err}. Grabbing partial DOM.")
                headers = {}
                status = 200

            # Wait for content rendering
            try:
                await page.wait_for_load_state("domcontentloaded", timeout=10000)
            except Exception:
                pass

            # Close cookie banners
            await self.dismiss_cookie_popup(page)

            # Auto-scroll to load dynamic lazy content
            await self.auto_scroll(page)

            # Let network go idle briefly to capture lazy scripts
            try:
                await page.wait_for_load_state("networkidle", timeout=5000)
            except Exception:
                pass

            # Extract styling details
            design_tokens = await self.extract_styles(page)

            # Capture screenshots (full page and crops)
            if self.job_config.take_screenshots and not getattr(self.job_config, "scan_only", False):
                try:
                    from engine.utils import get_url_path_slug
                    slug = get_url_path_slug(url)
                    
                    # Full page screenshot
                    if screenshot_path:
                        os.makedirs(os.path.dirname(screenshot_path), exist_ok=True)
                        logger.debug(f"Saving full-page screenshot: {screenshot_path}")
                        await page.screenshot(path=screenshot_path, full_page=True, timeout=15000)
                    
                    # Crops elements screenshots
                    await self.capture_crops(page, slug)
                except Exception as e:
                    logger.warning(f"Screenshot capture failed: {e}")

            # Capture final HTML
            html = await page.content()
            return html, headers, design_tokens

        finally:
            await page.close()

    async def capture_crops(self, page: Page, slug: str) -> None:
        """Finds prominent elements and saves cropped screenshots of them."""
        # Target selectors for components
        selectors = {
            "navbar": ["nav", "header", ".header", ".navbar", "#header", "#nav"],
            "hero": [".hero", "#hero", ".banner", "#banner", "section[class*='hero']", ".hero-section"],
            "footer": ["footer", ".footer", "#footer"]
        }

        crops_dir = os.path.join(self.job_config.output_directory, "AI_PROJECT", "screenshots", "cropped")
        os.makedirs(crops_dir, exist_ok=True)

        for name, queries in selectors.items():
            for query in queries:
                try:
                    locator = page.locator(query).first
                    if await locator.is_visible(timeout=200):
                        box = await locator.bounding_box()
                        if box and box["width"] > 50 and box["height"] > 50:
                            crop_path = os.path.join(crops_dir, f"{slug}_{name}.png")
                            await locator.screenshot(path=crop_path, timeout=5000)
                            logger.debug(f"Saved cropped component: {crop_path}")
                            break
                except Exception:
                    continue

    async def auto_scroll(self, page: Page) -> None:
        """Performs incremental vertical scroll to trigger lazy loading."""
        scroll_script = """
        async () => {
            let lastHeight = document.body.scrollHeight;
            let currentPosition = 0;
            const scrollStep = 800;
            const delay = 200;
            
            while (currentPosition < lastHeight) {
                window.scrollTo(0, currentPosition);
                currentPosition += scrollStep;
                await new Promise(resolve => setTimeout(resolve, delay));
                lastHeight = document.body.scrollHeight;
            }
            window.scrollTo(0, document.body.scrollHeight);
            await new Promise(resolve => setTimeout(resolve, 300));
        }
        """
        try:
            await page.evaluate(scroll_script)
        except Exception as e:
            logger.debug(f"Scroll scripting error: {e}")

    async def dismiss_cookie_popup(self, page: Page) -> None:
        """Dismisses common cookie popups and consent banners."""
        selectors = [
            "button:has-text('Accept')", "button:has-text('Accept All')",
            "button:has-text('Allow All')", "button:has-text('Agree')",
            "button:has-text('Consent')", "button:has-text('I accept')",
            "button:has-text('Dismiss')", "button:has-text('OK')",
            "#cookie-accept", ".cookie-accept", "[id*='accept']", "[class*='accept']"
        ]
        for sel in selectors:
            try:
                locator = page.locator(sel).first
                if await locator.is_visible(timeout=150):
                    await locator.click(timeout=500)
                    logger.debug(f"Clicked cookie element matching '{sel}'")
                    await asyncio.sleep(0.2)
                    return
            except Exception:
                continue

    async def extract_styles(self, page: Page) -> Dict[str, Any]:
        """Harvests computed stylesheets and fonts."""
        style_script = """
        () => {
            const colors = { backgrounds: {}, texts: {}, buttons: {}, borders: {} };
            const fonts = new Set();
            const borderRadii = {};
            const spacings = {};
            const transitions = {};
            
            function rgbToHex(rgb) {
                if (!rgb || rgb === 'transparent' || rgb === 'rgba(0, 0, 0, 0)') return null;
                const match = rgb.match(/^rgba?\\((\\d+),\\s*(\\d+),\\s*(\\d+)(?:,\\s*(\\d+(?:\\.\\d+)?))?\\)$/);
                if (!match) return null;
                const r = parseInt(match[1]).toString(16).padStart(2, '0');
                const g = parseInt(match[2]).toString(16).padStart(2, '0');
                const b = parseInt(match[3]).toString(16).padStart(2, '0');
                return `#${r}${g}${b}`.toLowerCase();
            }
            
            const elements = document.querySelectorAll('body, body *');
            elements.forEach(el => {
                const style = window.getComputedStyle(el);
                const fontFamily = style.fontFamily;
                if (fontFamily) {
                    fontFamily.split(',').forEach(f => {
                        const cleaned = f.replace(/['"]/g, '').trim();
                        if (cleaned) fonts.add(cleaned);
                    });
                }
                
                const bgColor = rgbToHex(style.backgroundColor);
                if (bgColor && bgColor !== '#ffffff' && bgColor !== '#000000') {
                    colors.backgrounds[bgColor] = (colors.backgrounds[bgColor] || 0) + 1;
                }
                
                const textColor = rgbToHex(style.color);
                if (textColor && textColor !== '#ffffff' && textColor !== '#000000') {
                    colors.texts[textColor] = (colors.texts[textColor] || 0) + 1;
                }
                
                const tagName = el.tagName.toLowerCase();
                const role = el.getAttribute('role');
                const isBtn = tagName === 'button' || role === 'button' || 
                              (tagName === 'a' && (el.classList.contains('btn') || el.classList.contains('button')));
                
                if (isBtn) {
                    const btnBg = rgbToHex(style.backgroundColor);
                    if (btnBg) {
                        colors.buttons[btnBg] = (colors.buttons[btnBg] || 0) + 1;
                    }
                }

                const br = style.borderRadius;
                if (br && br !== '0px' && br !== '0') {
                    borderRadii[br] = (borderRadii[br] || 0) + 1;
                }

                const pad = style.padding;
                if (pad && pad !== '0px' && pad !== '0' && pad !== '0px 0px 0px 0px') {
                    spacings[pad] = (spacings[pad] || 0) + 1;
                }

                const trans = style.transition;
                if (trans && trans !== 'none' && trans !== 'all 0s ease 0s' && trans !== '0s') {
                    transitions[trans] = (transitions[trans] || 0) + 1;
                }
            });
            
            const getTop = (map) => {
                return Object.entries(map)
                    .sort((a, b) => b[1] - a[1])
                    .slice(0, 5)
                    .map(e => e[0]);
            };

            const motionRules = [];
            try {
                for (const sheet of document.styleSheets) {
                    try {
                        const rules = sheet.cssRules || sheet.rules;
                        if (!rules) continue;
                        for (const rule of rules) {
                            if (rule.type === 1 && rule.selectorText && rule.selectorText.includes(':hover')) {
                                const style = rule.style;
                                const transform = style.transform || style.getPropertyValue('transform');
                                const transition = style.transition || style.getPropertyValue('transition');
                                const transitionDuration = style.transitionDuration || style.getPropertyValue('transition-duration');
                                if (transform || transition || transitionDuration) {
                                    motionRules.push({
                                        selector: rule.selectorText,
                                        transform: transform || '',
                                        transition: transition || '',
                                        duration: transitionDuration || ''
                                    });
                                }
                            }
                        }
                    } catch (e) {}
                }
            } catch (e) {}

            const keyframeAnimations = [];
            try {
                for (const sheet of document.styleSheets) {
                    try {
                        const rules = sheet.cssRules || sheet.rules;
                        if (!rules) continue;
                        for (const rule of rules) {
                            if (rule.type === 7) {
                                keyframeAnimations.push({
                                    name: rule.name,
                                    cssText: rule.cssText
                                });
                            }
                        }
                    } catch (e) {}
                }
            } catch (e) {}
            
            return {
                fonts: Array.from(fonts).slice(0, 10),
                backgrounds: getTop(colors.backgrounds),
                texts: getTop(colors.texts),
                buttons: getTop(colors.buttons),
                border_radii: getTop(borderRadii),
                spacings: getTop(spacings),
                transitions: getTop(transitions),
                motion: {
                    hover_rules: motionRules.slice(0, 15),
                    keyframes: keyframeAnimations.slice(0, 10)
                }
            };
        }
        """
        try:
            return await page.evaluate(style_script)
        except Exception as e:
            logger.debug(f"Error computing styles: {e}")
            return {"fonts": [], "backgrounds": [], "texts": [], "buttons": []}

    async def _intercept_response(self, response, discovering_page_url: str) -> None:
        """Intercepts background requests and saves successful media/PDF assets directly."""
        if getattr(self.job_config, "scan_only", False):
            return
        try:
            url = response.url
            if not url or url.startswith("data:") or url.startswith("blob:") or url in self.saved_urls:
                return
                
            status = response.status
            if status != 200:
                return
                
            headers = response.headers
            content_type = headers.get("content-type", "").lower()
            
            # Match media types
            asset_type = None
            ext = None
            
            if "image/jpeg" in content_type or "image/jpg" in content_type:
                asset_type, ext = "image", "jpg"
            elif "image/png" in content_type:
                asset_type, ext = "image", "png"
            elif "image/webp" in content_type:
                asset_type, ext = "image", "webp"
            elif "image/avif" in content_type:
                asset_type, ext = "image", "avif"
            elif "image/svg" in content_type or "image/svg+xml" in content_type:
                asset_type, ext = "image", "svg"
            elif "image/gif" in content_type:
                asset_type, ext = "image", "gif"
            elif "video/mp4" in content_type:
                asset_type, ext = "video", "mp4"
            elif "video/webm" in content_type:
                asset_type, ext = "video", "webm"
            elif "application/pdf" in content_type:
                asset_type, ext = "pdf", "pdf"
            elif "image/x-icon" in content_type or "image/vnd.microsoft.icon" in content_type:
                asset_type, ext = "image", "ico"
            elif "application/json" in content_type and ("lottie" in url.lower() or "animation" in url.lower()):
                asset_type, ext = "lottie", "json"

            if asset_type and ext:
                body = await response.body()
                size = len(body)
                if size == 0:
                    return
                    
                self.saved_urls.add(url)
                
                # Derive clean filename
                from engine.utils import clean_filename
                raw_name = os.path.basename(urlparse(url).path)
                if "?" in raw_name:
                    raw_name = raw_name.split("?")[0]
                filename = clean_filename(os.path.splitext(raw_name)[0])
                if not filename:
                    import hashlib
                    filename = f"asset_{hashlib.md5(url.encode()).hexdigest()[:8]}"
                filename = f"{filename}.{ext}"
                
                # Folder structure mapping inside AI_PROJECT using page_slug
                from engine.utils import get_url_path_slug
                page_slug = get_url_path_slug(discovering_page_url) if discovering_page_url else "general"
                if page_slug == "index":
                    page_slug = "homepage"
                    
                folder = os.path.join("images", page_slug)
                if asset_type == "video":
                    folder = "videos"
                elif asset_type == "pdf":
                    folder = "documents"
                elif asset_type == "lottie":
                    folder = os.path.join("images", "icons")
                    
                # Classify image subdirectories
                if asset_type == "image":
                    url_lower = url.lower()
                    if "logo" in url_lower or "brand" in url_lower:
                        folder = os.path.join("images", "logos")
                    elif ext == "svg":
                        folder = os.path.join("images", "icons")
                    elif "background" in url_lower or "bg" in url_lower:
                        folder = os.path.join("images", "backgrounds")
                
                dest_dir = os.path.join(self.job_config.output_directory, "AI_PROJECT", folder)
                os.makedirs(dest_dir, exist_ok=True)
                
                file_path = os.path.join(dest_dir, filename)
                counter = 1
                base, ext_name = os.path.splitext(filename)
                while os.path.exists(file_path):
                    file_path = os.path.join(dest_dir, f"{base}_{counter}{ext_name}")
                    counter += 1
                    
                # Save immediately
                if self.job_config.download_media:
                    await asyncio.to_thread(self._save_file, file_path, body)
                    rel_local_name = os.path.relpath(file_path, self.job_config.output_directory)
                else:
                    rel_local_name = ""
                    
                # Record asset details
                self.network_assets.append({
                    "url": url,
                    "status": status,
                    "content_type": content_type,
                    "size": size,
                    "page_discovered": discovering_page_url,
                    "local_filename": rel_local_name.replace("\\", "/") if rel_local_name else ""
                })
        except Exception:
            pass

    def _save_file(self, path: str, data: bytes) -> None:
        """Writes binary bytes to disk."""
        with open(path, "wb") as f:
            f.write(data)

    async def recycle_context(self) -> None:
        """Closes the current browser context and creates a fresh one to reclaim memory."""
        if self.context:
            try:
                await self.save_session_and_assets()
                await self.context.close()
            except Exception:
                pass
        context_args = {
            "viewport": {"width": 1280, "height": 1000},
            "user_agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        }
        self.context = await self.browser.new_context(**context_args)
        self.context.set_default_timeout(30000)

    async def fetch_page_via_click(
        self, 
        start_url: str, 
        click_selector: str, 
        target_url: str,
        screenshot_path: Optional[str] = None
    ) -> Tuple[str, Dict[str, str], Dict[str, Any]]:
        """Loads starting URL, clicks selector, waits for URL change to target, and scrapes page."""
        if not self.context:
            raise RuntimeError("Browser not started. Call start() first.")
            
        page = await self.context.new_page()
        page.on("response", lambda res: asyncio.create_task(self._intercept_response(res, target_url)))
        
        try:
            logger.debug(f"Plan C: Navigating to {start_url} first...")
            response = await page.goto(start_url, wait_until="domcontentloaded", timeout=15000)
            if not response:
                raise Exception("No response received from starting URL.")
                
            await page.wait_for_load_state("domcontentloaded", timeout=10000)
            await self.dismiss_cookie_popup(page)
            
            logger.debug(f"Plan C: Clicking selector {click_selector}...")
            await page.click(click_selector)
            
            logger.debug(f"Plan C: Waiting for URL to change to {target_url}...")
            from urllib.parse import urlparse
            try:
                await page.wait_for_function(
                    f"() => window.location.href.includes('{urlparse(target_url).path}')", 
                    timeout=10000
                )
            except Exception as e:
                logger.debug(f"Plan C URL change wait timed out or failed: {e}")
                
            await asyncio.sleep(1.5)
            await self.auto_scroll(page)
            try:
                await page.wait_for_load_state("networkidle", timeout=5000)
            except Exception:
                pass
                
            design_tokens = await self.extract_styles(page)
            
            if self.job_config.take_screenshots and not getattr(self.job_config, "scan_only", False):
                try:
                    from engine.utils import get_url_path_slug
                    slug = get_url_path_slug(target_url)
                    if screenshot_path:
                        os.makedirs(os.path.dirname(screenshot_path), exist_ok=True)
                        await page.screenshot(path=screenshot_path, full_page=True, timeout=15000)
                    await self.capture_crops(page, slug)
                except Exception as e:
                    logger.warning(f"Plan C screenshot failed: {e}")
                    
            html = await page.content()
            headers = {"content-type": "text/html; charset=utf-8"}
            
            return html, headers, design_tokens
            
        finally:
            await page.close()

    async def save_session_and_assets(self) -> None:
        """Saves standard session cookies/local storage state and writes network_assets.json."""
        if getattr(self.job_config, "scan_only", False):
            return
        session_path = os.path.join(self.job_config.output_directory, "session.json")
        try:
            await self.context.storage_state(path=session_path)
            logger.debug(f"Saved session context to session.json")
        except Exception as e:
            logger.debug(f"Could not save cookies/storage state: {e}")
            
        assets_path = os.path.join(self.job_config.output_directory, "json", "network_assets.json")
        os.makedirs(os.path.dirname(assets_path), exist_ok=True)
        try:
            with open(assets_path, "w", encoding="utf-8") as f:
                json.dump(self.network_assets, f, indent=4)
            logger.debug("Saved network_assets.json")
        except Exception as e:
            logger.debug(f"Could not save network assets log: {e}")
