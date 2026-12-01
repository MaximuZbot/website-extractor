import customtkinter as ctk
from ui import theme


class SettingsTab(ctk.CTkFrame):
    """Configuration settings form for advanced crawler parameters."""

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        # Container
        container = ctk.CTkFrame(self, fg_color=theme.BG_SECONDARY, corner_radius=theme.CORNER_RADIUS)
        container.pack(fill="both", expand=True, padx=theme.PAD_X, pady=theme.PAD_Y)

        # Header
        header = ctk.CTkLabel(
            container, text="Crawler Configuration", font=theme.FONT_HEADING,
            text_color=theme.ACCENT_PRIMARY, anchor="w")
        header.pack(fill="x", padx=theme.PAD_X, pady=(theme.PAD_Y * 2, theme.PAD_Y))

        # Checkboxes Frame
        checks_frame = ctk.CTkFrame(container, fg_color="transparent")
        checks_frame.pack(fill="x", padx=theme.PAD_X, pady=theme.PAD_Y)

        self.chk_images = ctk.CTkCheckBox(checks_frame, text="Download Images", font=theme.FONT_LABEL)
        self.chk_images.grid(row=0, column=0, padx=(0, 20), pady=8, sticky="w")
        self.chk_images.select()

        self.chk_videos = ctk.CTkCheckBox(checks_frame, text="Download Videos", font=theme.FONT_LABEL)
        self.chk_videos.grid(row=0, column=1, padx=(0, 20), pady=8, sticky="w")
        self.chk_videos.select()

        self.chk_screenshots = ctk.CTkCheckBox(checks_frame, text="Screenshots & Element Crops", font=theme.FONT_LABEL)
        self.chk_screenshots.grid(row=0, column=2, padx=(0, 20), pady=8, sticky="w")
        self.chk_screenshots.select()

        self.chk_ocr = ctk.CTkCheckBox(checks_frame, text="OCR Images (Text Extraction)", font=theme.FONT_LABEL)
        self.chk_ocr.grid(row=1, column=0, padx=(0, 20), pady=8, sticky="w")
        self.chk_ocr.select()

        self.chk_robots = ctk.CTkCheckBox(checks_frame, text="Respect robots.txt Rules", font=theme.FONT_LABEL)
        self.chk_robots.grid(row=1, column=1, padx=(0, 20), pady=8, sticky="w")
        self.chk_robots.select()

        self.chk_resume = ctk.CTkCheckBox(checks_frame, text="Resume Previous Session", font=theme.FONT_LABEL)
        self.chk_resume.grid(row=1, column=2, padx=(0, 20), pady=8, sticky="w")

        # Numeric Settings Frame
        nums_frame = ctk.CTkFrame(container, fg_color="transparent")
        nums_frame.pack(fill="x", padx=theme.PAD_X, pady=(theme.PAD_Y * 2, theme.PAD_Y))

        # Helper to create label + entry
        def _create_num_entry(parent, row, col, label_text, default_val):
            lbl = ctk.CTkLabel(parent, text=label_text, font=theme.FONT_LABEL, text_color=theme.TEXT_SECONDARY)
            lbl.grid(row=row, column=col * 2, sticky="w", pady=6, padx=(0, 8))
            entry = ctk.CTkEntry(
                parent, width=100, height=theme.ENTRY_HEIGHT, font=theme.FONT_BODY,
                fg_color=theme.BG_INPUT, border_color=theme.BORDER_COLOR)
            entry.grid(row=row, column=col * 2 + 1, padx=(0, 32), pady=6)
            entry.insert(0, default_val)
            return entry

        self.max_pages_entry = _create_num_entry(nums_frame, 0, 0, "Max Pages Limit:", "50")
        self.max_depth_entry = _create_num_entry(nums_frame, 0, 1, "Max Link Depth:", "3")
        self.throttle_entry = _create_num_entry(nums_frame, 0, 2, "Request Throttle (ms):", "1000")

    def get_settings(self) -> dict:
        """Returns values for persistence."""
        return {
            "download_media": bool(self.chk_images.get()),
            "download_videos": bool(self.chk_videos.get()),
            "take_screenshots": bool(self.chk_screenshots.get()),
            "ocr_images": bool(self.chk_ocr.get()),
            "respect_robots_txt": bool(self.chk_robots.get()),
            "resume_crawl": bool(self.chk_resume.get()),
            "max_pages": self._safe_int(self.max_pages_entry.get(), 50),
            "max_depth": self._safe_int(self.max_depth_entry.get(), 3),
            "request_throttling_ms": self._safe_int(self.throttle_entry.get(), 1000),
        }

    def restore_settings(self, data: dict) -> None:
        """Restores values from saved settings."""
        self._set_check(self.chk_images, data.get("download_media", True))
        self._set_check(self.chk_videos, data.get("download_videos", True))
        self._set_check(self.chk_screenshots, data.get("take_screenshots", True))
        self._set_check(self.chk_ocr, data.get("ocr_images", True))
        self._set_check(self.chk_robots, data.get("respect_robots_txt", True))
        self._set_check(self.chk_resume, data.get("resume_crawl", False))

        self._set_entry(self.max_pages_entry, str(data.get("max_pages", 50)))
        self._set_entry(self.max_depth_entry, str(data.get("max_depth", 3)))
        self._set_entry(self.throttle_entry, str(data.get("request_throttling_ms", 1000)))

    @staticmethod
    def _set_entry(entry, value):
        entry.delete(0, "end")
        entry.insert(0, value)

    @staticmethod
    def _set_check(checkbox, value):
        if value:
            checkbox.select()
        else:
            checkbox.deselect()

    @staticmethod
    def _safe_int(val, default):
        try:
            return int(val)
        except (ValueError, TypeError):
            return default
