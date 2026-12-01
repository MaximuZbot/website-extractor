import re
from urllib.parse import urlparse
from typing import Dict, Any


class JobConfig:
    """Strongly-typed extraction job configuration built from GUI form values."""

    def __init__(
        self,
        website: str = "",
        output_directory: str = "",
        extra_requirements: str = "",
        download_media: bool = True,
        take_screenshots: bool = True,
        ocr_images: bool = True,
        respect_robots_txt: bool = True,
        request_throttling_ms: int = 1000,
        max_pages: int = 50,
        max_depth: int = 3,
        resume_crawl: bool = False,
        generate_ai_summary: bool = True,
    ) -> None:
        self.website = website.strip()
        self.output_directory = output_directory.strip()
        self.extra_requirements = extra_requirements.strip()
        self.download_media = download_media
        self.take_screenshots = take_screenshots
        self.ocr_images = ocr_images
        self.respect_robots_txt = respect_robots_txt
        self.request_throttling_ms = max(request_throttling_ms, 0)
        self.max_pages = max(max_pages, 1)
        self.max_depth = max(max_depth, 1)
        self.resume_crawl = resume_crawl
        self.generate_ai_summary = generate_ai_summary

        # Parse natural-language extra requirements
        reqs = self.extra_requirements.lower()

        # Depth override from text (e.g. "depth 5")
        depth_match = re.search(r'depth\s*(\d+)', reqs)
        if depth_match:
            self.max_depth = int(depth_match.group(1))

        # Pages override from text (e.g. "20 pages" or "max pages 30")
        pages_match = re.search(r'(\d+)\s*pages|pages\s*limit\s*(\d+)|max\s*pages\s*(\d+)', reqs)
        if pages_match:
            val = next((g for g in pages_match.groups() if g is not None), None)
            if val:
                self.max_pages = int(val)

        # Dynamic boolean flags
        self.download_pdfs: bool = any(x in reqs for x in ["pdf", "document", "menu"])
        self.ignore_blogs: bool = any(x in reqs for x in ["ignore blog", "no blog", "skip blog"])
        self.prioritize_products: bool = any(x in reqs for x in ["prioritize product", "prioritize ecommerce"])
        self.download_backgrounds: bool = any(x in reqs for x in ["background image", "backgrounds"])
        self.download_svg_icons: bool = any(x in reqs for x in ["svg", "icon"])
        self.download_favicon: bool = any(x in reqs for x in ["favicon", "logo"])
        self.extract_testimonials: bool = "testimonial" in reqs
        self.extract_reviews: bool = "review" in reqs
        self.extract_pricing_tables: bool = any(x in reqs for x in ["pricing", "table"])
        self.save_hero_banners: bool = any(x in reqs for x in ["hero banner", "carousel", "slideshow"])

    def validate(self) -> None:
        """Raises ValueError if critical fields are invalid."""
        if not self.website:
            raise ValueError("Website URL is required.")
        parsed = urlparse(self.website)
        if not all([parsed.scheme, parsed.netloc]) or parsed.scheme not in ("http", "https"):
            raise ValueError(f"'{self.website}' is not a valid HTTP/HTTPS URL.")
        if not self.output_directory:
            raise ValueError("Output directory is required.")

    def to_dict(self) -> Dict[str, Any]:
        """Serializes all settings for persistence."""
        return {
            "website": self.website,
            "output_directory": self.output_directory,
            "extra_requirements": self.extra_requirements,
            "download_media": self.download_media,
            "take_screenshots": self.take_screenshots,
            "ocr_images": self.ocr_images,
            "respect_robots_txt": self.respect_robots_txt,
            "request_throttling_ms": self.request_throttling_ms,
            "max_pages": self.max_pages,
            "max_depth": self.max_depth,
            "resume_crawl": self.resume_crawl,
            "generate_ai_summary": self.generate_ai_summary,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "JobConfig":
        """Creates a JobConfig from a settings dictionary."""
        return cls(
            website=data.get("website", ""),
            output_directory=data.get("output_directory", ""),
            extra_requirements=data.get("extra_requirements", ""),
            download_media=bool(data.get("download_media", True)),
            take_screenshots=bool(data.get("take_screenshots", True)),
            ocr_images=bool(data.get("ocr_images", True)),
            respect_robots_txt=bool(data.get("respect_robots_txt", True)),
            request_throttling_ms=int(data.get("request_throttling_ms", 1000)),
            max_pages=int(data.get("max_pages", 50)),
            max_depth=int(data.get("max_depth", 3)),
            resume_crawl=bool(data.get("resume_crawl", False)),
            generate_ai_summary=bool(data.get("generate_ai_summary", True)),
        )
