import os
import io
import re
import asyncio
import json
import requests
from PIL import Image
from typing import Set, Dict, List, Tuple, Optional, Any
from urllib.parse import urlparse
from engine.logger import logger
from engine.utils import get_md5_hash, clean_filename

class AssetDownloader:
    """Asynchronously processes and downloads media queue using asyncio workers, executing OCR and metadata indexing."""
    
    def __init__(self, output_dir: str, ocr_images: bool = True, user_agent: Optional[str] = None) -> None:
        self.output_dir = output_dir
        self.ocr_images = ocr_images
        self.scan_only = False
        
        # Async Task Worker Queue
        self.download_queue: asyncio.Queue = asyncio.Queue()
        self.workers: List[asyncio.Task] = []
        
        self.downloaded_urls: Set[str] = set()
        self.downloaded_hashes: Set[str] = set()
        self.failed_urls: Set[str] = set()
        self.image_metadata: List[Dict[str, Any]] = []
        ua = user_agent or "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
        self.headers = {"User-Agent": ua}

    def start_workers(self, count: int = 3) -> None:
        """Launches asyncio background consumer worker tasks."""
        self.workers = [
            asyncio.create_task(self._queue_worker()) 
            for _ in range(count)
        ]
        logger.debug(f"Started {count} download queue workers.")

    async def stop_workers(self) -> None:
        """Awaits download queue completion and cleanly cancels worker tasks, compiling image_metadata.json."""
        logger.debug("Awaiting download queue completion...")
        await self.download_queue.join()
        
        # Cancel all running workers
        for worker in self.workers:
            worker.cancel()
        await asyncio.gather(*self.workers, return_exceptions=True)
        
        if self.scan_only:
            return
            
        # Write unified image metadata JSON file
        meta_path = os.path.join(self.output_dir, "AI_PROJECT", "image_metadata.json")
        os.makedirs(os.path.dirname(meta_path), exist_ok=True)
        try:
            with open(meta_path, "w", encoding="utf-8") as f:
                json.dump(self.image_metadata, f, indent=4)
            logger.debug(f"Saved image metadata manifest to {meta_path}")
        except Exception as e:
            logger.debug(f"Could not save image metadata: {e}")

    async def queue_download(
        self, 
        url: str, 
        category: str, 
        page_url: str, 
        alt: str = "", 
        css_class: str = "", 
        selector: str = ""
    ) -> None:
        """Pushes a download job to the background queue."""
        if self.scan_only:
            return
        await self.download_queue.put((url, category, page_url, alt, css_class, selector))

    async def _queue_worker(self) -> None:
        """Pulls and executes jobs from the queue."""
        while True:
            try:
                job = await self.download_queue.get()
                url, category, page_url, alt, css_class, selector = job
                await self.download_and_process(url, category, page_url, alt, css_class, selector)
            except asyncio.CancelledError:
                break
            except Exception as e:
                logger.debug(f"Queue worker exception: {e}")
            finally:
                self.download_queue.task_done()

    async def download_and_process(
        self, 
        url: str, 
        category: str, 
        page_url: str, 
        alt: str = "", 
        css_class: str = "", 
        selector: str = ""
    ) -> Optional[str]:
        """Downloads image, runs OCR, and logs metadata."""
        if not url or url.startswith("data:") or url in self.downloaded_urls:
            return None
            
        self.downloaded_urls.add(url)
        parsed_url = urlparse(url)
        path = parsed_url.path
        ext = os.path.splitext(path)[1].lower().lstrip(".")
        supported_exts = {"jpg", "jpeg", "png", "webp", "svg", "gif", "ico"}
        
        try:
            # Fallback HTTP request to pull bytes
            response = await asyncio.to_thread(
                requests.get, url, headers=self.headers, timeout=12, stream=True
            )
            if response.status_code != 200:
                self.failed_urls.add(url)
                return None
                
            content = response.content
            if not content:
                self.failed_urls.add(url)
                return None
                
            # Parse extension from headers if missing
            if not ext:
                content_type = response.headers.get("Content-Type", "")
                if "image/svg+xml" in content_type: ext = "svg"
                elif "image/jpeg" in content_type: ext = "jpeg"
                elif "image/png" in content_type: ext = "png"
                elif "image/webp" in content_type: ext = "webp"
                elif "image/gif" in content_type: ext = "gif"
                
            if ext not in supported_exts:
                if "image" in response.headers.get("Content-Type", ""):
                    ext = "png"
                else:
                    return None
                    
            # MD5 verification
            img_hash = get_md5_hash(content)
            if img_hash in self.downloaded_hashes:
                return None
            self.downloaded_hashes.add(img_hash)
            
            # Custom folder classification deferred to dest_dir setup
                        
            filename_base = ""
            if alt:
                clean_alt = re.sub(r'[^a-zA-Z0-9\s_-]', '', alt).strip()
                clean_alt = re.sub(r'[\s_]+', '-', clean_alt).lower()
                filename_base = clean_alt[:35].strip("-")
                
            if not filename_base:
                raw_filename = os.path.basename(path)
                if "?" in raw_filename:
                    raw_filename = raw_filename.split("?")[0]
                filename_base = clean_filename(os.path.splitext(raw_filename)[0])
                
            if not filename_base or filename_base.lower() in ["image", "img", "photo", "pic"]:
                filename_base = f"img_{img_hash[:8]}"
                
            filename = f"{filename_base}.{ext}"
            
            # Directory classification using page_slug
            from engine.utils import get_url_path_slug
            page_slug = get_url_path_slug(page_url) if page_url else "general"
            if page_slug == "index":
                page_slug = "homepage"
                
            # If it's a global asset (logo/icon/bg), keep it in global folders, otherwise put it in page subfolders
            if category == "logo" or any(x in url.lower() or x in alt.lower() for x in ["logo", "brand"]):
                folder = os.path.join("images", "logos")
            elif ext == "svg":
                folder = os.path.join("images", "icons")
            elif category == "background" or "background" in url.lower() or "bg" in url.lower():
                folder = os.path.join("images", "backgrounds")
            else:
                if ext != "svg":
                    try:
                        img = Image.open(io.BytesIO(content))
                        w, h = img.width, img.height
                        if w <= 48 and h <= 48:
                            folder = os.path.join("images", "icons")
                        elif (w >= 1000 or h >= 600) and ("banner" in url.lower() or "hero" in url.lower()):
                            folder = os.path.join("images", "backgrounds")
                        else:
                            folder = os.path.join("images", page_slug)
                    except Exception:
                        folder = os.path.join("images", page_slug)
                else:
                    folder = os.path.join("images", page_slug)
            
            dest_dir = os.path.join(self.output_dir, "AI_PROJECT", folder)
            os.makedirs(dest_dir, exist_ok=True)
            
            file_path = os.path.join(dest_dir, filename)
            counter = 1
            base, ext_name = os.path.splitext(filename)
            while os.path.exists(file_path):
                file_path = os.path.join(dest_dir, f"{base}_{counter}{ext_name}")
                counter += 1
                
            await asyncio.to_thread(self._save_file, file_path, content)
            
            # Execute OCR on local file
            ocr_text = ""
            if ext != "svg" and ext != "ico" and self.ocr_images:
                ocr_text = await asyncio.to_thread(self.perform_ocr, file_path)
                
            # Log contextual metadata
            rel_name = os.path.relpath(file_path, os.path.join(self.output_dir, "AI_PROJECT")).replace("\\", "/")
            self.image_metadata.append({
                "filename": rel_name,
                "url": url,
                "page": page_url,
                "section": category or "Content",
                "alt": alt,
                "selector": selector,
                "ocr_text": ocr_text
            })
            
            return file_path
            
        except Exception as e:
            logger.debug(f"Download processing failed for {url}: {e}")
            self.failed_urls.add(url)
            return None

    def perform_ocr(self, file_path: str) -> str:
        """Runs PyTesseract OCR on image to harvest embedded text."""
        try:
            import pytesseract
            # Perform OCR on image
            text = pytesseract.image_to_string(Image.open(file_path))
            return text.strip()
        except Exception:
            # Silent fallback if Tesseract is not installed
            return ""

    async def process_intercepted_assets(self, network_assets: List[Dict[str, Any]], page_images: List[Dict[str, Any]]) -> None:
        """Performs OCR and compiles metadata details for images intercepted by the browser."""
        if self.scan_only:
            return
        # Cross reference with page image data to pull alt texts and selectors
        url_map = {img["url"]: img for img in page_images}
        
        for asset in network_assets:
            url = asset["url"]
            local_filename = asset["local_filename"]
            if not local_filename or not local_filename.lower().startswith("images"):
                continue
                
            full_path = os.path.join(self.output_dir, "AI_PROJECT", local_filename)
            if not os.path.exists(full_path) or url in self.downloaded_urls:
                continue
                
            self.downloaded_urls.add(url)
            
            # Run OCR
            ocr_text = ""
            ext = os.path.splitext(local_filename)[1].lower().lstrip(".")
            if ext not in ["svg", "ico"] and self.ocr_images:
                ocr_text = await asyncio.to_thread(self.perform_ocr, full_path)
                
            # Check context
            ref = url_map.get(url, {})
            self.image_metadata.append({
                "filename": local_filename,
                "url": url,
                "page": asset["page_discovered"],
                "section": ref.get("section") or "Content",
                "alt": ref.get("alt") or "",
                "selector": ref.get("selector") or "",
                "ocr_text": ocr_text
            })

    def _save_file(self, path: str, data: bytes) -> None:
        """Writes binary bytes to disk."""
        with open(path, "wb") as f:
            f.write(data)
