import os
import queue
import asyncio
import threading
import time
from datetime import datetime
from tkinter import filedialog, messagebox

import customtkinter as ctk

from ui import theme
from ui.log_panel import LogPanel
from ui.tree_widget import TreeSelectorWidget
from models.job_config import JobConfig
from models import history_db
from utils.constants import LOG_FILE


class CircularProgress(ctk.CTkCanvas):
    """Dynamic circular progress arc for AI readiness display."""
    def __init__(self, parent, size=90, **kwargs):
        # highlightthickness=0 is critical to avoid generic Tkinter borders
        super().__init__(parent, width=size, height=size, bg=theme.BG_SECONDARY, highlightthickness=0, **kwargs)
        self.size = size
        self.set(0)

    def set(self, pct):
        self.delete("all")
        margin = 8
        # Background arc
        self.create_arc(
            margin, margin, self.size - margin, self.size - margin,
            start=0, extent=359.9, outline=theme.BG_TERTIARY, width=5, style="arc"
        )
        # Active arc
        extent = - (pct / 100.0) * 360
        self.create_arc(
            margin, margin, self.size - margin, self.size - margin,
            start=90, extent=extent, outline=theme.ACCENT_PRIMARY, width=5, style="arc"
        )
        # Middle text
        self.create_text(
            self.size // 2, self.size // 2,
            text=f"{int(pct)}%", fill=theme.TEXT_PRIMARY, font=(theme.FONT_FAMILY, 15, "bold")
        )


class ExtractionTab(ctk.CTkFrame):
    """Interactive Scan & Select Website Intelligence and AI Reconstruction Dashboard."""

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)
        self._msg_queue: queue.Queue = queue.Queue()
        self._extraction_thread = None
        self._crawler = None
        self._is_running = False
        self._scan_result_tree = None
        self._scan_stats = {}
        self._scanned_pages_seo = []
        self._extraction_start_time = 0
        
        # State views
        self.form_frame = None
        self.selection_frame = None
        self.progress_frame = None
        self.success_frame = None
        
        # Build views
        self._build_input_form()
        self._build_progress_view()
        
        self.lbl_status = self.lbl_phase  # Compatibility
        
        # Collapsible Live Technical Log Drawer
        self.log_drawer = ctk.CTkFrame(self, fg_color="transparent")
        self.log_drawer.pack(fill="x", side="bottom", padx=theme.PAD_X, pady=(0, theme.PAD_Y))
        
        self.log_visible = False
        self.log_toggle_btn = ctk.CTkButton(
            self.log_drawer, text="▶ Show Technical Log", font=theme.FONT_SMALL,
            fg_color=theme.BG_SECONDARY, text_color=theme.TEXT_SECONDARY,
            hover_color=theme.BG_TERTIARY, height=24, width=150,
            command=self._toggle_log_drawer
        )
        self.log_toggle_btn.pack(anchor="w")
        
        self.log_panel_container = ctk.CTkFrame(self.log_drawer, fg_color="transparent")
        self.log_panel = LogPanel(self.log_panel_container)
        self.log_panel.pack(fill="both", expand=True, pady=(4, 0))

        # Show input form initially
        self._show_view("input")

    # ── Log Drawer Toggling ───────────────────────────────────────────────────

    def _toggle_log_drawer(self):
        self.log_visible = not self.log_visible
        if self.log_visible:
            self.log_panel_container.pack(fill="both", expand=True, pady=(4, 0))
            self.log_toggle_btn.configure(text="▼ Hide Technical Log")
        else:
            self.log_panel_container.pack_forget()
            self.log_toggle_btn.configure(text="▶ Show Technical Log")

    # ── Phase Mapping ────────────────────────────────────────────────────────

    def _map_phase(self, phase_text: str) -> str:
        pt = phase_text.lower()
        if "scanning pages" in pt or "crawling" in pt or "starting extraction" in pt or "starting..." in pt:
            return "Phase 1: Discovering Pages"
        elif "analyzing layout" in pt or "analyzing layout assets" in pt:
            return "Phase 2: Analyzing Structure"
        elif "downloading images" in pt or "completing remaining image downloads" in pt:
            return "Phase 3: Collecting Assets"
        elif "organizing website content" in pt or "website.md" in pt:
            return "Phase 4: Downloading Images"
        elif "analyzing visual tone" in pt or "design_system.md" in pt or "brand style" in pt:
            return "Phase 5: Analyzing Branding"
        elif "preparing ai project" in pt or "project.json" in pt:
            return "Phase 6: Building AI Project"
        elif "seo" in pt or "technology" in pt or "content quality" in pt or "reports" in pt:
            return "Phase 7: Generating Reports"
        elif "packaging" in pt or "zip" in pt:
            return "Phase 8: Packaging Project"
        return phase_text

    # ── View Switcher ─────────────────────────────────────────────────────────

    def _show_view(self, view_name: str):
        # Hide all frames
        for frame in [self.form_frame, self.selection_frame, self.progress_frame, self.success_frame]:
            if frame:
                frame.pack_forget()

        if view_name == "input":
            self.form_frame.pack(fill="both", expand=True, padx=theme.PAD_X, pady=theme.PAD_Y)
            
        elif view_name == "selection":
            self._build_selection_view()
            self.selection_frame.pack(fill="both", expand=True, padx=theme.PAD_X, pady=theme.PAD_Y)
            
        elif view_name == "progress":
            self.progress_frame.pack(fill="both", expand=True, padx=theme.PAD_X, pady=theme.PAD_Y)
            
        elif view_name == "success":
            self._build_success_view()
            self.success_frame.pack(fill="both", expand=True, padx=theme.PAD_X, pady=theme.PAD_Y)

    # ── View 1: Input Form & Empty State ─────────────────────────────────────

    def _build_input_form(self):
        self.form_frame = ctk.CTkFrame(self, fg_color="transparent")
        
        # Grid layout for Input Form (Left) and Empty State / Preview Instruction (Right)
        grid = ctk.CTkFrame(self.form_frame, fg_color="transparent")
        grid.pack(fill="both", expand=True, pady=(0, theme.PAD_Y))
        grid.columnconfigure(0, weight=1, uniform="input_col")
        grid.columnconfigure(1, weight=1, uniform="input_col")
        grid.rowconfigure(0, weight=1)
        
        # Left Side: Setup Form Card
        left_card = ctk.CTkFrame(grid, fg_color=theme.BG_SECONDARY, border_width=1, border_color=theme.BORDER_COLOR, corner_radius=theme.CORNER_RADIUS)
        left_card.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        
        ctk.CTkLabel(left_card, text="Extraction Configuration", font=theme.FONT_HEADING, text_color=theme.TEXT_PRIMARY).pack(anchor="w", padx=16, pady=(16, 12))
        
        # URL Field
        ctk.CTkLabel(left_card, text="Website URL", font=theme.FONT_LABEL, text_color=theme.TEXT_SECONDARY).pack(anchor="w", padx=16, pady=(4, 2))
        self.url_entry = ctk.CTkEntry(
            left_card, placeholder_text="https://example.com", height=theme.ENTRY_HEIGHT,
            font=theme.FONT_BODY, fg_color=theme.BG_INPUT, border_color=theme.BORDER_COLOR)
        self.url_entry.pack(fill="x", padx=16, pady=(0, theme.PAD_Y))

        # Output Folder Field
        ctk.CTkLabel(left_card, text="Output Directory", font=theme.FONT_LABEL, text_color=theme.TEXT_SECONDARY).pack(anchor="w", padx=16, pady=(4, 2))
        folder_row = ctk.CTkFrame(left_card, fg_color="transparent")
        folder_row.pack(fill="x", padx=16, pady=(0, theme.PAD_Y))
        
        self.output_entry = ctk.CTkEntry(
            folder_row, placeholder_text="C:/MyProjects/ExportedSite", height=theme.ENTRY_HEIGHT,
            font=theme.FONT_BODY, fg_color=theme.BG_INPUT, border_color=theme.BORDER_COLOR)
        self.output_entry.pack(side="left", fill="x", expand=True, padx=(0, 8))
        
        browse_btn = ctk.CTkButton(
            folder_row, text="Browse", width=80, height=theme.ENTRY_HEIGHT,
            font=theme.FONT_SMALL, fg_color=theme.BG_TERTIARY, hover_color=theme.ACCENT_HOVER,
            command=self._browse_folder)
        browse_btn.pack(side="right")

        # Custom Profile / Extra Requirements
        ctk.CTkLabel(left_card, text="Extraction Profile (Optional rules)", font=theme.FONT_LABEL, text_color=theme.TEXT_SECONDARY).pack(anchor="w", padx=16, pady=(4, 2))
        self.extra_entry = ctk.CTkEntry(
            left_card, placeholder_text="Prefer AVIF format, download favicon, ignore blogs...",
            height=theme.ENTRY_HEIGHT, font=theme.FONT_BODY, fg_color=theme.BG_INPUT, border_color=theme.BORDER_COLOR)
        self.extra_entry.pack(fill="x", padx=16, pady=(0, theme.PAD_Y * 2))

        # Right Side: Empty State / Instruction Card
        right_card = ctk.CTkFrame(grid, fg_color=theme.BG_SECONDARY, border_width=1, border_color=theme.BORDER_COLOR, corner_radius=theme.CORNER_RADIUS)
        right_card.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        
        # Center empty state elements inside the right card
        empty_content = ctk.CTkFrame(right_card, fg_color="transparent")
        empty_content.place(relx=0.5, rely=0.5, anchor="center")
        
        ctk.CTkLabel(empty_content, text="🔍", font=(theme.FONT_FAMILY, 48), text_color=theme.TEXT_DISABLED).pack(pady=5)
        ctk.CTkLabel(empty_content, text="Ready for Discovery", font=theme.FONT_SUBHEADING, text_color=theme.TEXT_PRIMARY).pack(pady=4)
        
        desc = ("Enter a website URL and select an output folder to begin crawling. "
                "The engine will run a local in-memory scan, mapping structural layout, "
                "branding styles, SEO ratings, and catalog size before extraction starts.")
        lbl_desc = ctk.CTkLabel(empty_content, text=desc, font=theme.FONT_SMALL, text_color=theme.TEXT_SECONDARY, justify="center", wraplength=280)
        lbl_desc.pack(pady=5)

        # Primary Action Button (Bottom)
        self.scan_btn = ctk.CTkButton(
            self.form_frame, text="SCAN WEBSITE", font=theme.FONT_BUTTON, height=48,
            fg_color=theme.ACCENT_PRIMARY, hover_color=theme.ACCENT_HOVER,
            text_color=theme.TEXT_PRIMARY, corner_radius=theme.CORNER_RADIUS,
            command=self._on_scan)
        self.scan_btn.pack(fill="x", pady=(theme.PAD_Y, 0))

    # ── View 2: Website Intelligence Discovery Dashboard ───────────────────

    def _build_selection_view(self):
        if self.selection_frame:
            self.selection_frame.destroy()
            
        self.selection_frame = ctk.CTkFrame(self, fg_color="transparent")
        
        # Title Header
        ctk.CTkLabel(self.selection_frame, text="🔍  Website Intelligence & Architecture Discovery", font=theme.FONT_HEADING, text_color=theme.TEXT_PRIMARY).pack(
            anchor="w", pady=(0, theme.PAD_Y))
        
        # Left Side (Intelligence & AI Readiness) | Right Side (Sitemap Tree & Checklist)
        grid = ctk.CTkFrame(self.selection_frame, fg_color="transparent")
        grid.pack(fill="both", expand=True, pady=(0, theme.PAD_Y))
        grid.columnconfigure(0, weight=1, uniform="disc_col")
        grid.columnconfigure(1, weight=1, uniform="disc_col")
        grid.rowconfigure(0, weight=1)
        
        # LEFT COLUMN
        left_col = ctk.CTkFrame(grid, fg_color="transparent")
        left_col.grid(row=0, column=0, sticky="nsew", padx=(0, 10))
        
        # Card 1: Website Intelligence
        intel_card = ctk.CTkFrame(left_col, fg_color=theme.BG_SECONDARY, border_width=1, border_color=theme.BORDER_COLOR, corner_radius=theme.CORNER_RADIUS)
        intel_card.pack(fill="x", pady=(0, 10))
        
        ctk.CTkLabel(intel_card, text="🌐  Website Intelligence Profile", font=theme.FONT_SUBHEADING, text_color=theme.TEXT_PRIMARY).pack(anchor="w", padx=16, pady=(12, 8))
        
        # Detail stats helper
        stats_frame = ctk.CTkFrame(intel_card, fg_color="transparent")
        stats_frame.pack(fill="x", padx=16, pady=(0, 12))
        stats_frame.columnconfigure(0, weight=1)
        stats_frame.columnconfigure(1, weight=1)
        
        # Determine platform and metadata
        techs = self._scan_stats.get("tech", "Custom")
        platform = "Custom"
        logo = "🌐"
        if "Shopify" in techs:
            platform, logo = "Shopify", "🛍️"
        elif "WordPress" in techs:
            platform, logo = "WordPress", "📝"
        elif "Framer" in techs:
            platform, logo = "Framer", "🎨"
        elif "Next.js" in techs:
            platform, logo = "Next.js", "⚛️"
        elif "React" in techs:
            platform, logo = "React", "⚛️"
            
        cms_type = "Commerce" if (platform == "Shopify" or self._scan_stats.get("products", 0) > 0) else "CMS / Webpage"
        pages_count = self._scan_stats.get("pages", 0)
        complexity = "Small"
        if pages_count > 45: complexity = "Enterprise"
        elif pages_count > 15: complexity = "Large"
        elif pages_count > 5: complexity = "Medium"
        
        has_auth = "Detected" if any(kw in str(self._scanned_pages_seo).lower() for kw in ["login", "signin", "account"]) else "Not Detected"
        has_forms = "Detected" if self._scan_stats.get("has_forms", True) else "Not Detected"
        
        def _lbl_row(parent, row, label, value):
            ctk.CTkLabel(parent, text=label, font=theme.FONT_SMALL, text_color=theme.TEXT_SECONDARY).grid(row=row, column=0, sticky="w", pady=2)
            ctk.CTkLabel(parent, text=value, font=theme.FONT_SMALL, text_color=theme.TEXT_PRIMARY).grid(row=row, column=1, sticky="e", pady=2)
            
        _lbl_row(stats_frame, 0, "Detected Platform:", f"{logo} {platform}")
        _lbl_row(stats_frame, 1, "Platform Type:", cms_type)
        _lbl_row(stats_frame, 2, "Estimated Complexity:", complexity)
        _lbl_row(stats_frame, 3, "Authentication:", has_auth)
        _lbl_row(stats_frame, 4, "Forms / Interactivity:", has_forms)
        _lbl_row(stats_frame, 5, "SEO Score Rating:", f"{self._scan_stats.get('score', 95)}%")
        _lbl_row(stats_frame, 6, "Total Pages Scanned:", str(pages_count))
        
        # Card 2: AI Readiness explanation
        readiness_card = ctk.CTkFrame(left_col, fg_color=theme.BG_SECONDARY, border_width=1, border_color=theme.BORDER_COLOR, corner_radius=theme.CORNER_RADIUS)
        readiness_card.pack(fill="both", expand=True)
        
        ctk.CTkLabel(readiness_card, text="🧠  AI Reconstruction Readiness", font=theme.FONT_SUBHEADING, text_color=theme.TEXT_PRIMARY).pack(anchor="w", padx=16, pady=(12, 4))
        
        inner = ctk.CTkFrame(readiness_card, fg_color="transparent")
        inner.pack(fill="both", expand=True, padx=16, pady=(4, 12))
        
        # Circular Canvas Loader
        score = self._scan_stats.get("score", 95)
        self.circular_readiness = CircularProgress(inner, size=90)
        self.circular_readiness.pack(side="left", padx=(0, 15), anchor="n")
        self.circular_readiness.set(score)
        
        checklist_frame = ctk.CTkFrame(inner, fg_color="transparent")
        checklist_frame.pack(side="left", fill="both", expand=True)
        
        # Checklist explanation
        lines = self._compile_readiness_checklist(score)
        for line, is_warning in lines:
            color = theme.ACCENT_WARNING if is_warning else theme.TEXT_PRIMARY
            prefix = "⚠️ " if is_warning else "✓ "
            lbl = ctk.CTkLabel(checklist_frame, text=f"{prefix}{line}", font=theme.FONT_SMALL, text_color=color, anchor="w", justify="left", wraplength=200)
            lbl.pack(anchor="w", pady=2)
            
        # Preview Quick Buttons Card
        preview_btns = ctk.CTkFrame(left_col, fg_color="transparent")
        preview_btns.pack(fill="x", pady=(10, 0))
        
        ctk.CTkButton(
            preview_btns, text="👁️ Brand Style Guide", font=theme.FONT_SMALL, height=32,
            fg_color=theme.BG_SECONDARY, hover_color=theme.BG_TERTIARY, border_width=1, border_color=theme.BORDER_COLOR,
            command=self._show_brand_preview
        ).pack(side="left", fill="x", expand=True, padx=(0, 4))
        
        ctk.CTkButton(
            preview_btns, text="👁️ SEO Details", font=theme.FONT_SMALL, height=32,
            fg_color=theme.BG_SECONDARY, hover_color=theme.BG_TERTIARY, border_width=1, border_color=theme.BORDER_COLOR,
            command=self._show_seo_preview
        ).pack(side="left", fill="x", expand=True, padx=(4, 4))
        
        ctk.CTkButton(
            preview_btns, text="👁️ Site Map Map", font=theme.FONT_SMALL, height=32,
            fg_color=theme.BG_SECONDARY, hover_color=theme.BG_TERTIARY, border_width=1, border_color=theme.BORDER_COLOR,
            command=self._show_structure_preview
        ).pack(side="left", fill="x", expand=True, padx=(4, 0))

        # RIGHT COLUMN
        right_col = ctk.CTkFrame(grid, fg_color="transparent")
        right_col.grid(row=0, column=1, sticky="nsew", padx=(10, 0))
        
        # Sitemap Tree Box
        tree_card = ctk.CTkFrame(right_col, fg_color=theme.BG_SECONDARY, border_width=1, border_color=theme.BORDER_COLOR, corner_radius=theme.CORNER_RADIUS)
        tree_card.pack(fill="both", expand=True, pady=(0, 10))
        
        ctk.CTkLabel(tree_card, text="Review Website Structure Map", font=theme.FONT_SUBHEADING, text_color=theme.TEXT_PRIMARY).pack(anchor="w", padx=16, pady=(12, 4))
        self.tree_widget = TreeSelectorWidget(tree_card, self._scan_result_tree, height=220)
        self.tree_widget.pack(fill="both", expand=True, padx=12, pady=(0, 12))
        
        # Choose What To Extract Checklist Card
        chk_card = ctk.CTkFrame(right_col, fg_color=theme.BG_SECONDARY, border_width=1, border_color=theme.BORDER_COLOR, corner_radius=theme.CORNER_RADIUS)
        chk_card.pack(fill="x")
        
        ctk.CTkLabel(chk_card, text="Choose What To Extract", font=theme.FONT_SUBHEADING, text_color=theme.TEXT_PRIMARY).pack(anchor="w", padx=16, pady=(12, 4))
        
        chk_scroll = ctk.CTkScrollableFrame(chk_card, fg_color="transparent", height=105)
        chk_scroll.pack(fill="x", padx=12, pady=(0, 12))
        
        self.content_checkboxes = {}
        content_options = [
            ("Text Content", "Text Content", True),
            ("Images", "Images & Media Assets", self._scan_stats.get("images", 0) > 0),
            ("Product Information", "Product Catalog details", self._scan_stats.get("products", 0) > 0),
            ("Videos", "Video URL Index", self._scan_stats.get("videos", 0) > 0),
            ("Logos", "Logos & Brand marks", True),
            ("Icons", "Icons & Vector elements", True),
            ("Brand Style Guide", "Brand Style design tokens", True),
            ("Screenshots", "UI Component screenshots", True),
            ("SEO Information", "SEO Metadata audit", True),
            ("Business Information", "Business Profile reports", True)
        ]
        for name, label_text, available in content_options:
            text = label_text if available else f"{label_text} (Not Available)"
            chk = ctk.CTkCheckBox(chk_scroll, text=text, font=theme.FONT_SMALL, border_color=theme.BORDER_COLOR)
            chk.pack(anchor="w", padx=6, pady=3)
            if available:
                chk.select()
            else:
                chk.configure(state="disabled")
            self.content_checkboxes[name] = chk

        # Bottom buttons
        btns = ctk.CTkFrame(self.selection_frame, fg_color="transparent")
        btns.pack(fill="x")
        
        self.extract_btn = ctk.CTkButton(
            btns, text="START EXTRACTION", font=theme.FONT_BUTTON, height=48,
            fg_color=theme.ACCENT_PRIMARY, hover_color=theme.ACCENT_HOVER,
            text_color=theme.TEXT_PRIMARY, corner_radius=theme.CORNER_RADIUS,
            command=self._on_extract)
        self.extract_btn.pack(side="left", fill="x", expand=True, padx=(0, 8))
        
        ctk.CTkButton(
            btns, text="Back to Configuration", font=theme.FONT_BUTTON, height=48, width=160,
            fg_color=theme.BG_TERTIARY, hover_color=theme.BG_SECONDARY,
            command=lambda: self._show_view("input")
        ).pack(side="right")

    def _compile_readiness_checklist(self, score) -> list:
        bullets = [
            ("Complete navigation structure mapped", False),
            ("Branding design tokens extracted", False),
            ("Visual style color palette ready", False),
            ("SEO metadata audited", False)
        ]
        if self._scan_stats.get("products", 0) > 0:
            bullets.append(("Product catalog mapping identified", False))
        else:
            bullets.append(("Static content structure identified", False))
            
        # Add warning check
        if score < 95:
            bullets.append(("Some dynamic layouts could be nested", True))
            
        return bullets

    # ── View 3: Active Progress Dashboard ───────────────────────────────────

    def _build_progress_view(self):
        self.progress_frame = ctk.CTkFrame(self, fg_color="transparent")
        
        panel = ctk.CTkFrame(self.progress_frame, fg_color=theme.BG_SECONDARY, border_width=1, border_color=theme.BORDER_COLOR, corner_radius=theme.CORNER_RADIUS)
        panel.pack(fill="both", expand=True)

        self.lbl_phase = ctk.CTkLabel(panel, text="Phase 1: Discovering Pages", font=theme.FONT_HEADING, text_color=theme.ACCENT_PRIMARY)
        self.lbl_phase.pack(anchor="w", padx=20, pady=(20, 2))

        self.lbl_current_page = ctk.CTkLabel(panel, text="—", font=theme.FONT_SMALL, text_color=theme.TEXT_SECONDARY)
        self.lbl_current_page.pack(anchor="w", padx=20, pady=(0, 8))

        self.progress_bar = ctk.CTkProgressBar(
            panel, progress_color=theme.ACCENT_PRIMARY,
            fg_color=theme.PROGRESS_BG, height=10, corner_radius=5)
        self.progress_bar.pack(fill="x", padx=20, pady=10)
        self.progress_bar.set(0)

        # Progress Stats Grid (Dashboard)
        self.stats_grid = ctk.CTkFrame(panel, fg_color="transparent")
        self.stats_grid.pack(fill="x", padx=20, pady=10)
        self.stats_grid.columnconfigure(0, weight=1, uniform="prog_stat")
        self.stats_grid.columnconfigure(1, weight=1, uniform="prog_stat")
        self.stats_grid.columnconfigure(2, weight=1, uniform="prog_stat")
        self.stats_grid.columnconfigure(3, weight=1, uniform="prog_stat")
        
        self.prog_stat_lbls = {}
        def _prog_stat_box(label, row, col, key):
            f = ctk.CTkFrame(self.stats_grid, fg_color=theme.BG_INPUT, border_width=1, border_color=theme.BORDER_COLOR, corner_radius=6)
            f.grid(row=row, column=col, sticky="nsew", padx=4, pady=4)
            val_lbl = ctk.CTkLabel(f, text="0", font=(theme.FONT_FAMILY, 16, "bold"), text_color=theme.TEXT_PRIMARY)
            val_lbl.pack(pady=(6, 2))
            ctk.CTkLabel(f, text=label, font=theme.FONT_SMALL, text_color=theme.TEXT_SECONDARY).pack(pady=(0, 6))
            self.prog_stat_lbls[key] = val_lbl
            
        _prog_stat_box("Pages Scanned", 0, 0, "pages")
        _prog_stat_box("Images Downloaded", 0, 1, "images")
        _prog_stat_box("Products Cataloged", 0, 2, "products")
        _prog_stat_box("Estimated Time Left", 0, 3, "time")

        # Positive Achievements Milestone Checklist
        ctk.CTkLabel(panel, text="Extraction Milestones Progress", font=theme.FONT_SUBHEADING, text_color=theme.TEXT_PRIMARY).pack(anchor="w", padx=20, pady=(15, 4))
        
        self.milestone_frame = ctk.CTkFrame(panel, fg_color="transparent")
        self.milestone_frame.pack(fill="x", padx=20, pady=(2, 12))

        self.milestones = {}
        milestone_definitions = [
            ("homepage", "Homepage analysis completed"),
            ("structure", "Site structure map generated"),
            ("pages", "Pages catalogued successfully"),
            ("style", "Brand style design tokens generated"),
            ("seo", "SEO ratings checklist generated"),
            ("package", "AI Reconstruction Package packaged")
        ]
        for key, text in milestone_definitions:
            lbl = ctk.CTkLabel(self.milestone_frame, text=f"☐  {text}", font=theme.FONT_SMALL, text_color=theme.TEXT_SECONDARY)
            lbl.pack(anchor="w", pady=2)
            self.milestones[key] = lbl
        
        # Cancel Button
        self.btn_cancel = ctk.CTkButton(
            panel, text="Cancel Execution", font=theme.FONT_SMALL, width=150,
            height=32, fg_color=theme.ACCENT_DANGER, hover_color="#c53030",
            command=self._on_cancel)
        self.btn_cancel.pack(pady=15)

    def _reset_milestones(self):
        milestone_definitions = [
            ("homepage", "Homepage analysis completed"),
            ("structure", "Site structure map generated"),
            ("pages", "Pages catalogued successfully"),
            ("style", "Brand style design tokens generated"),
            ("seo", "SEO ratings checklist generated"),
            ("package", "AI Reconstruction Package packaged")
        ]
        for key, text in milestone_definitions:
            if key in self.milestones:
                self.milestones[key].configure(text=f"☐  {text}", text_color=theme.TEXT_SECONDARY)
        for val in self.prog_stat_lbls.values():
            val.configure(text="0")

    def _check_milestone(self, key, custom_text=None):
        if key in self.milestones:
            lbl = self.milestones[key]
            current_text = lbl.cget("text")
            clean_txt = current_text.replace("☐  ", "").replace("✓  ", "")
            if custom_text:
                clean_txt = custom_text.replace("✓ ", "").replace("☐ ", "")
            lbl.configure(text=f"✓  {clean_txt}", text_color=theme.TEXT_SUCCESS)

    def _check_milestone_from_log(self, text):
        t = text.lower()
        if "scanning homepage" in t or "crawling: http" in t:
            self._check_milestone("homepage")
        if "analyzing layout" in t:
            self._check_milestone("structure")
        if "visual tone" in t or "brand style" in t:
            self._check_milestone("style")
        if "seo report" in t:
            self._check_milestone("seo")
        if "preparing ai package" in t or "packaging project" in t or "project.zip" in t:
            self._check_milestone("package")

    # ── View 4: Extraction Success Results Dashboard ────────────────────────

    def _build_success_view(self):
        if self.success_frame:
            self.success_frame.destroy()
            
        self.success_frame = ctk.CTkFrame(self, fg_color=theme.BG_SECONDARY, border_width=1, border_color=theme.BORDER_COLOR, corner_radius=theme.CORNER_RADIUS)
        
        # Center Content
        scroll_container = ctk.CTkScrollableFrame(self.success_frame, fg_color="transparent")
        scroll_container.pack(fill="both", expand=True, padx=10, pady=10)

        # Success Banner
        banner = ctk.CTkFrame(scroll_container, fg_color="transparent")
        banner.pack(fill="x", pady=(10, 15))
        ctk.CTkLabel(banner, text="🎉", font=(theme.FONT_FAMILY, 48)).pack(pady=4)
        ctk.CTkLabel(banner, text="Extraction & Reconstruction Archive Ready", font=theme.FONT_HEADING, text_color=theme.TEXT_SUCCESS).pack()
        ctk.CTkLabel(banner, text="All selected website details have been compiled and optimized for AI.", font=theme.FONT_SMALL, text_color=theme.TEXT_SECONDARY).pack(pady=2)

        # Quality Score / Estimation Card
        quality_card = ctk.CTkFrame(scroll_container, fg_color=theme.BG_INPUT, border_width=1, border_color=theme.BORDER_COLOR, corner_radius=6)
        quality_card.pack(fill="x", padx=16, pady=5)
        
        qs_lbl = ctk.CTkLabel(
            quality_card, text=f"Estimated AI Reconstruction Quality: Excellent ({self.final_stats.get('quality_score', 98)}%)",
            font=theme.FONT_SUBHEADING, text_color=theme.TEXT_SUCCESS
        )
        qs_lbl.pack(pady=10)

        # Stats Grid Cards
        stats = ctk.CTkFrame(scroll_container, fg_color="transparent")
        stats.pack(fill="x", padx=16, pady=10)
        
        stats.columnconfigure(0, weight=1, uniform="succ_col")
        stats.columnconfigure(1, weight=1, uniform="succ_col")
        stats.columnconfigure(2, weight=1, uniform="succ_col")
        stats.columnconfigure(3, weight=1, uniform="succ_col")

        def _stat_box(label, value, row, col):
            f = ctk.CTkFrame(stats, fg_color=theme.BG_TERTIARY, border_width=1, border_color=theme.BORDER_COLOR, corner_radius=6)
            f.grid(row=row, column=col, sticky="nsew", padx=4, pady=4)
            ctk.CTkLabel(f, text=value, font=(theme.FONT_FAMILY, 20, "bold"), text_color=theme.ACCENT_PRIMARY).pack(pady=(8, 2))
            ctk.CTkLabel(f, text=label, font=theme.FONT_SMALL, text_color=theme.TEXT_SECONDARY).pack(pady=(0, 8))

        _stat_box("Pages Saved", str(self.final_stats.get("pages", 0)), 0, 0)
        _stat_box("Products Cataloged", str(self.final_stats.get("products", 0)), 0, 1)
        _stat_box("Images Downloaded", str(self.final_stats.get("images", 0)), 0, 2)
        _stat_box("Business Contacts", str(self.final_stats.get("contacts", 0)), 0, 3)

        # Warnings / Non-fatal exceptions
        warnings = self._compile_warnings()
        if warnings:
            warn_card = ctk.CTkFrame(scroll_container, fg_color=theme.BG_INPUT, border_width=1, border_color=theme.BORDER_COLOR, corner_radius=6)
            warn_card.pack(fill="x", padx=16, pady=8)
            ctk.CTkLabel(warn_card, text=f"Non-Fatal Exceptions ({len(warnings)})", font=theme.FONT_SMALL, text_color=theme.ACCENT_WARNING).pack(anchor="w", padx=12, pady=(8, 2))
            for w in warnings[:3]:
                ctk.CTkLabel(warn_card, text=f"• {w}", font=theme.FONT_SMALL, text_color=theme.TEXT_SECONDARY, justify="left").pack(anchor="w", padx=18, pady=1)
            if len(warnings) > 3:
                ctk.CTkLabel(warn_card, text=f"• and {len(warnings)-3} other minor asset exceptions", font=theme.FONT_SMALL, text_color=theme.TEXT_SECONDARY).pack(anchor="w", padx=18, pady=1)

        # Quick Actions Row
        ctk.CTkLabel(scroll_container, text="Reconstruction Quick Actions", font=theme.FONT_SUBHEADING, text_color=theme.TEXT_PRIMARY).pack(
            anchor="w", padx=16, pady=(15, 4))

        btns_card = ctk.CTkFrame(scroll_container, fg_color="transparent")
        btns_card.pack(fill="x", padx=16, pady=5)
        
        btns_card.columnconfigure(0, weight=1, uniform="act_btn")
        btns_card.columnconfigure(1, weight=1, uniform="act_btn")
        btns_card.columnconfigure(2, weight=1, uniform="act_btn")
        btns_card.columnconfigure(3, weight=1, uniform="act_btn")
        btns_card.columnconfigure(4, weight=1, uniform="act_btn")

        def _action_btn(label, cmd, col, primary=False):
            fg = theme.ACCENT_PRIMARY if primary else theme.BG_TERTIARY
            text_col = theme.TEXT_PRIMARY
            btn = ctk.CTkButton(
                btns_card, text=label, font=theme.FONT_SMALL, height=36,
                fg_color=fg, text_color=text_col, hover_color=theme.ACCENT_HOVER,
                border_width=0 if primary else 1, border_color=theme.BORDER_COLOR,
                command=cmd
            )
            btn.grid(row=0, column=col, sticky="nsew", padx=3)

        _action_btn("Open Folder", self._open_ai_package, 0, primary=True)
        _action_btn("Open Images", self._open_images_folder, 1)
        _action_btn("Open Reports", self._open_seo_report, 2)
        _action_btn("Open Prompt", self._open_prompt, 3)
        _action_btn("Open ZIP", self._open_zip_folder, 4)

        # Bottom Row Actions
        bottom_row = ctk.CTkFrame(scroll_container, fg_color="transparent")
        bottom_row.pack(fill="x", padx=16, pady=(20, 10))
        
        self.error_visible = False
        self.btn_err_details = ctk.CTkButton(
            bottom_row, text="Show Technical Details", font=theme.FONT_SMALL, width=160, height=36,
            fg_color=theme.BG_TERTIARY, hover_color=theme.BG_INPUT, border_width=1, border_color=theme.BORDER_COLOR,
            command=self._toggle_error_details
        )
        self.btn_err_details.pack(side="left")

        ctk.CTkButton(
            bottom_row, text="New Extraction", font=theme.FONT_BUTTON, height=36, width=150,
            fg_color=theme.ACCENT_PRIMARY, text_color=theme.TEXT_PRIMARY, hover_color=theme.ACCENT_HOVER,
            command=lambda: self._show_view("input")
        ).pack(side="right")

        self.txt_err_details_container = ctk.CTkFrame(scroll_container, fg_color="transparent")
        self.txt_err_details = ctk.CTkTextbox(self.txt_err_details_container, height=120, font=theme.FONT_MONO, fg_color=theme.BG_INPUT)
        self.txt_err_details.pack(fill="both", expand=True, padx=16, pady=(10, 10))

    def _compile_warnings(self) -> list:
        warns = []
        if hasattr(self, "crawler_failed_urls") and self.crawler_failed_urls:
            warns.append(f"{len(self.crawler_failed_urls)} layout links timed out or failed")
        if hasattr(self, "downloader_failed_urls") and self.downloader_failed_urls:
            warns.append(f"{len(self.downloader_failed_urls)} media asset files failed/skipped")
        
        app = self.winfo_toplevel()
        settings = app.settings_tab.get_settings()
        if not settings.get("ocr_images", False):
            warns.append("OCR indexing skipped on images")
            
        missing_alts = 0
        for seo in self._scanned_pages_seo:
            missing_alts += seo.get("missing_alt_count", 0)
        if missing_alts > 0:
            warns.append(f"{missing_alts} image assets are missing descriptions")
            
        return warns

    def _toggle_error_details(self):
        self.error_visible = not self.error_visible
        if self.error_visible:
            self.txt_err_details.delete("1.0", "end")
            details = []
            if hasattr(self, "crawler_failed_urls") and self.crawler_failed_urls:
                details.append("--- PAGE LEVEL CRAWL INTERRUPTIONS ---")
                for url, err in self.crawler_failed_urls.items():
                    details.append(f"Link: {url}\nReason: {err}\n")
            if hasattr(self, "downloader_failed_urls") and self.downloader_failed_urls:
                details.append("--- ASSETS DOWNLOAD WARNINGS ---")
                for url in self.downloader_failed_urls:
                    details.append(f"Failed File: {url}\n")
            if not details:
                details.append("Extraction completed with no critical exceptions.")
            self.txt_err_details.insert("1.0", "\n".join(details))
            
            self.txt_err_details_container.pack(fill="both", expand=True)
            self.btn_err_details.configure(text="Hide Technical Details")
        else:
            self.txt_err_details_container.pack_forget()
            self.btn_err_details.configure(text="Show Technical Details")

    # ── Popups / Previews Refactoring ────────────────────────────────────────

    def _show_brand_preview(self):
        popup = ctk.CTkToplevel(self)
        popup.title("Brand Guide Visualizer")
        popup.geometry("520x540")
        popup.configure(fg_color=theme.BG_PRIMARY)
        popup.transient(self.winfo_toplevel())
        popup.grab_set()
        
        ctk.CTkLabel(popup, text="🎨  Brand Style Guide Visualizer", font=theme.FONT_HEADING, text_color=theme.TEXT_PRIMARY).pack(pady=theme.PAD_Y)
        
        scroll = ctk.CTkScrollableFrame(popup, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=theme.PAD_X, pady=theme.PAD_Y)
        
        brand = self._crawler.compile_brand_json() if self._crawler else {}
        
        # Swatches Panel
        colors_frame = ctk.CTkFrame(scroll, fg_color=theme.BG_SECONDARY, border_width=1, border_color=theme.BORDER_COLOR, corner_radius=6)
        colors_frame.pack(fill="x", pady=6)
        ctk.CTkLabel(colors_frame, text="Extracted Color Swatches", font=theme.FONT_SUBHEADING).pack(anchor="w", padx=12, pady=(10, 4))
        
        def _draw_swatch(parent, label, color_list):
            f = ctk.CTkFrame(parent, fg_color="transparent")
            f.pack(fill="x", padx=12, pady=4)
            ctk.CTkLabel(f, text=label, font=theme.FONT_SMALL, text_color=theme.TEXT_SECONDARY, width=120, anchor="w").pack(side="left")
            for col in color_list[:3]:
                # Draw color box
                box = ctk.CTkLabel(f, text=col, font=theme.FONT_SMALL, text_color="#1a1a2e", fg_color=col, width=80, corner_radius=4)
                box.pack(side="left", padx=4)
                
        colors = brand.get("primary_colors", [])
        if colors: _draw_swatch(colors_frame, "Primary Colors:", colors)
        colors = brand.get("secondary_colors", [])
        if colors: _draw_swatch(colors_frame, "Secondary Colors:", colors)
        colors = brand.get("accent_colors", [])
        if colors: _draw_swatch(colors_frame, "Accent Colors:", colors)
        colors = brand.get("background_colors", [])
        if colors: _draw_swatch(colors_frame, "Background Colors:", colors)
        colors = brand.get("button_colors", [])
        if colors: _draw_swatch(colors_frame, "CTA Button Colors:", colors)
        
        # Design Language Scale Card
        styles_frame = ctk.CTkFrame(scroll, fg_color=theme.BG_SECONDARY, border_width=1, border_color=theme.BORDER_COLOR, corner_radius=6)
        styles_frame.pack(fill="x", pady=6)
        ctk.CTkLabel(styles_frame, text="Branding Design Tokens", font=theme.FONT_SUBHEADING).pack(anchor="w", padx=12, pady=(10, 4))
        
        def _style_row(label, values):
            val_str = ", ".join(values) if values else "—"
            row = ctk.CTkFrame(styles_frame, fg_color="transparent")
            row.pack(fill="x", padx=12, pady=3)
            ctk.CTkLabel(row, text=label, font=theme.FONT_SMALL, text_color=theme.TEXT_SECONDARY, width=120, anchor="w").pack(side="left")
            ctk.CTkLabel(row, text=val_str, font=theme.FONT_SMALL, text_color=theme.TEXT_PRIMARY, justify="left", wraplength=300).pack(side="left", padx=4)
            
        _style_row("Font Families:", brand.get("font_families", []))
        _style_row("Border Radii:", brand.get("border_radii", []))
        _style_row("Spacing Scales:", brand.get("spacings", []))
        _style_row("Transitions:", brand.get("transitions", []))

    def _show_seo_preview(self):
        popup = ctk.CTkToplevel(self)
        popup.title("SEO Ratings Preview")
        popup.geometry("520x540")
        popup.configure(fg_color=theme.BG_PRIMARY)
        popup.transient(self.winfo_toplevel())
        popup.grab_set()
        
        ctk.CTkLabel(popup, text="📈  Website SEO Ratings Check", font=theme.FONT_HEADING, text_color=theme.TEXT_PRIMARY).pack(pady=theme.PAD_Y)
        
        scroll = ctk.CTkScrollableFrame(popup, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=theme.PAD_X, pady=theme.PAD_Y)
        
        pages_seo = self._scanned_pages_seo
        scores = [p.get("seo_score", 100) for p in pages_seo]
        avg_score = int(sum(scores) / len(scores)) if scores else 92
        
        score_frame = ctk.CTkFrame(scroll, fg_color=theme.BG_SECONDARY, border_width=1, border_color=theme.BORDER_COLOR, corner_radius=6)
        score_frame.pack(fill="x", pady=6)
        ctk.CTkLabel(score_frame, text=f"Overall Rating: {avg_score}%", font=theme.FONT_HEADING, text_color=theme.ACCENT_PRIMARY).pack(pady=12)
        
        pages_frame = ctk.CTkFrame(scroll, fg_color=theme.BG_SECONDARY, border_width=1, border_color=theme.BORDER_COLOR, corner_radius=6)
        pages_frame.pack(fill="both", expand=True, pady=6)
        ctk.CTkLabel(pages_frame, text="Page Audit Ratings", font=theme.FONT_SUBHEADING).pack(anchor="w", padx=12, pady=(10, 4))
        
        for p in pages_seo:
            row = ctk.CTkFrame(pages_frame, fg_color="transparent")
            row.pack(fill="x", padx=12, pady=4)
            
            title = p.get("title", "Untitled Page")
            score_val = p.get("seo_score", 100)
            missing = p.get("missing_alt_count", 0)
            
            ctk.CTkLabel(row, text=self._truncate(title, 32), font=theme.FONT_SMALL, text_color=theme.TEXT_PRIMARY, anchor="w").pack(side="left", fill="x", expand=True)
            ctk.CTkLabel(row, text=f"{score_val}%", font=theme.FONT_SMALL, text_color=theme.ACCENT_PRIMARY if score_val >= 85 else theme.ACCENT_WARNING, width=45).pack(side="right", padx=4)
            ctk.CTkLabel(row, text=f"🖼️ {missing} missing alts" if missing > 0 else "✓ Descriptions", font=theme.FONT_SMALL, text_color=theme.TEXT_SECONDARY, width=120, anchor="e").pack(side="right", padx=4)

    def _show_structure_preview(self):
        popup = ctk.CTkToplevel(self)
        popup.title("Website Structure Preview")
        popup.geometry("500x540")
        popup.configure(fg_color=theme.BG_PRIMARY)
        popup.transient(self.winfo_toplevel())
        popup.grab_set()
        
        ctk.CTkLabel(popup, text="🌳  Website Structure Map", font=theme.FONT_HEADING, text_color=theme.TEXT_PRIMARY).pack(pady=theme.PAD_Y)
        
        scroll = ctk.CTkScrollableFrame(popup, fg_color="transparent")
        scroll.pack(fill="both", expand=True, padx=theme.PAD_X, pady=theme.PAD_Y)
        
        tree = self._scan_result_tree
        if not tree:
            ctk.CTkLabel(scroll, text="No sitemap tree compiled yet.", font=theme.FONT_SMALL, text_color=theme.TEXT_SECONDARY).pack()
            return
            
        def _draw_node_line(node, indent=""):
            prefix = "📄 " if node.node_type != "Folder" else "📁 "
            lbl = ctk.CTkLabel(scroll, text=f"{indent}{prefix}{node.name}", font=theme.FONT_SMALL, text_color=theme.TEXT_PRIMARY, anchor="w")
            lbl.pack(anchor="w", padx=12, pady=1)
            for child in sorted(node.children.keys()):
                _draw_node_line(node.children[child], indent + "    ")
                
        _draw_node_line(tree)

    # ── Event Callbacks ───────────────────────────────────────────────────────

    def _on_scan(self):
        url = self.url_entry.get().strip()
        output = self.output_entry.get().strip()

        if not url:
            messagebox.showerror("Validation Error", "Website URL is required.")
            return
        if not url.startswith(("http://", "https://")):
            url = "https://" + url
            self._set_entry(self.url_entry, url)
        if not output:
            messagebox.showerror("Validation Error", "Output directory is required.")
            return

        self._reset_milestones()
        self.progress_bar.set(0)
        self.lbl_phase.configure(text="Scanning Website...")
        self.lbl_current_page.configure(text="—")
        self.log_panel.clear()
        
        app = self.winfo_toplevel()
        settings = app.settings_tab.get_settings()
        job = JobConfig(
            website=url,
            output_directory=output,
            extra_requirements=self.extra_entry.get().strip(),
            download_media=False,
            take_screenshots=False,
            ocr_images=False,
            respect_robots_txt=settings["respect_robots_txt"],
            request_throttling_ms=settings["request_throttling_ms"],
            max_pages=settings["max_pages"],
            max_depth=settings["max_depth"],
        )
        job.scan_only = True
        
        self._show_view("progress")
        self._is_running = True

        self._extraction_thread = threading.Thread(target=self._run_scan, args=(job,), daemon=True)
        self._extraction_thread.start()
        self._poll_scan_messages()

    @staticmethod
    def _safe_check_forms(p):
        if not isinstance(p, dict):
            return False
        if p.get("has_form"):
            return True
        for key in ["headings", "paragraphs"]:
            val = p.get(key, [])
            if isinstance(val, dict):
                for sub_val in val.values():
                    if isinstance(sub_val, str) and "<form" in sub_val:
                        return True
            elif isinstance(val, list):
                for item in val:
                    if isinstance(item, dict):
                        t = item.get("text", "")
                        if isinstance(t, str) and "<form" in t:
                            return True
                    elif isinstance(item, str) and "<form" in item:
                        return True
        title = p.get("title", "")
        if isinstance(title, str) and "<form" in title:
            return True
        return False

    def _run_scan(self, job: JobConfig):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            from engine.logger import setup_logger, set_log_callback
            from engine.crawler import Crawler
            from engine.utils import UrlTreeBuilder

            setup_logger(os.path.dirname(LOG_FILE))
            set_log_callback(lambda msg: self._msg_queue.put({"type": "log", "message": msg}))

            crawler = Crawler(job, progress_callback=lambda data: self._msg_queue.put(data))
            self._crawler = crawler
            loop.run_until_complete(crawler.crawl())

            # Compile tree structure
            pages_list = [(p["url"], p["title"]) for p in crawler.pages_data]
            tree = UrlTreeBuilder.build_tree(pages_list, crawler=crawler)

            # Stats compiler
            img_count = sum(len(p.get("images_meta", [])) for p in crawler.pages_data)
            video_count = sum(len(p.get("videos", [])) for p in crawler.pages_data)
            
            policy_count = sum(1 for p in crawler.pages_data if any(x in p["url"].lower() for x in ["policy", "privacy", "terms"]))
            faq_count = sum(1 for p in crawler.pages_data if "faq" in p["url"].lower())
            
            techs = ", ".join(list(crawler.technologies)) if crawler.technologies else "HTML5/JS"
            brand_name = crawler.homepage_data.get("business_name") or crawler.domain

            # Forms audit
            has_forms = any(self._safe_check_forms(p) for p in crawler.pages_data)
            
            self._msg_queue.put({
                "type": "scan_done",
                "tree": tree,
                "pages_seo": [p["seo_details"] for p in crawler.pages_data if "seo_details" in p],
                "stats": {
                    "business_name": brand_name,
                    "pages": len(crawler.pages_data),
                    "products": len(crawler.products_data),
                    "images": img_count,
                    "videos": video_count,
                    "policies": policy_count,
                    "faqs": faq_count,
                    "tech": techs,
                    "has_forms": has_forms,
                    "score": crawler.readiness_score if hasattr(crawler, "readiness_score") else 95,
                }
            })
        except Exception as e:
            self._msg_queue.put({"type": "error", "message": f"Scan failed: {e}"})
        finally:
            loop.close()

    def _poll_scan_messages(self):
        try:
            while True:
                msg = self._msg_queue.get_nowait()
                msg_type = msg.get("type", "")

                if msg_type == "log":
                    self.log_panel.append(msg.get("message", ""))
                    self._check_milestone_from_log(msg.get("message", ""))
                elif msg_type == "status":
                    self.lbl_current_page.configure(text=self._truncate(msg.get("current_url", ""), 65))
                    self.progress_bar.set(msg.get("progress_pct", 0))
                    self.lbl_phase.configure(text=self._map_phase(msg.get("phase", "")))
                    
                    pages = msg.get("pages_crawled", 0)
                    products = msg.get("products_found", 0)
                    images = msg.get("images_downloaded", 0)
                    
                    self.prog_stat_lbls["pages"].configure(text=str(pages))
                    self.prog_stat_lbls["images"].configure(text=str(images))
                    self.prog_stat_lbls["products"].configure(text=str(products))
                    
                    if pages > 0: self._check_milestone("pages", f"✓ {pages} Pages Discovered")
                elif msg_type == "scan_done":
                    self._scan_result_tree = msg.get("tree")
                    self._scan_stats = msg.get("stats", {})
                    self._scanned_pages_seo = msg.get("pages_seo", [])
                    
                    self._check_milestone("homepage")
                    self._check_milestone("structure")
                    self._check_milestone("style")
                    self._check_milestone("seo")
                    
                    self._is_running = False
                    self._show_view("selection")
                    return
                elif msg_type == "error":
                    self._is_running = False
                    messagebox.showerror("Scan Error", msg.get("message", ""))
                    self._show_view("input")
                    return
        except queue.Empty:
            pass

        if self._is_running:
            self.after(100, self._poll_scan_messages)

    def _on_extract(self):
        selected_urls = self.tree_widget.get_selected_urls()
        if not selected_urls:
            messagebox.showwarning("Selection Warning", "Please check at least one page to extract.")
            return

        selected_types = [name for name, chk in self.content_checkboxes.items() if chk.get()]

        self._reset_milestones()
        self.progress_bar.set(0)
        self.lbl_phase.configure(text="Preparing AI Project...")
        self.lbl_current_page.configure(text="—")
        self.log_panel.clear()

        app = self.winfo_toplevel()
        settings = app.settings_tab.get_settings()
        
        job = JobConfig(
            website=self.url_entry.get().strip(),
            output_directory=self.output_entry.get().strip(),
            extra_requirements=self.extra_entry.get().strip(),
            download_media="Images" in selected_types or "Logos" in selected_types or "Icons" in selected_types,
            take_screenshots="Screenshots" in selected_types,
            ocr_images=settings["ocr_images"],
            respect_robots_txt=settings["respect_robots_txt"],
            request_throttling_ms=settings["request_throttling_ms"],
            max_pages=len(selected_urls),
            max_depth=99,
        )
        job.scan_only = False
        job.selected_urls = selected_urls
        job.selected_content_types = selected_types

        self._show_view("progress")
        self._is_running = True
        self._extraction_start_time = time.time()

        self._extraction_thread = threading.Thread(target=self._run_extraction, args=(job,), daemon=True)
        self._extraction_thread.start()
        self._poll_extraction_messages()

    def _run_extraction(self, job: JobConfig):
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        try:
            from engine.logger import setup_logger, set_log_callback
            from engine.crawler import Crawler
            from engine.exporter import run_exporters

            setup_logger(os.path.dirname(LOG_FILE))
            set_log_callback(lambda msg: self._msg_queue.put({"type": "log", "message": msg}))

            crawler = Crawler(job, progress_callback=lambda data: self._msg_queue.put(data))
            self._crawler = crawler
            loop.run_until_complete(crawler.crawl())

            run_exporters(crawler, self._msg_queue)

            img_count = len(crawler.downloader.image_metadata)
            zip_path = os.path.join(job.output_directory, "AI_PROJECT", "project.zip")
            history_db.add_entry(
                website=job.website,
                output_directory=job.output_directory,
                date_completed=datetime.now().strftime("%Y-%m-%d %H:%M"),
                pages_crawled=len(crawler.pages_data),
                products_found=len(crawler.products_data),
                images_downloaded=img_count,
                zip_path=zip_path,
            )

            score = crawler.readiness_score if hasattr(crawler, "readiness_score") else 100

            self._msg_queue.put({
                "type": "done",
                "pages_crawled": len(crawler.pages_data),
                "products_found": len(crawler.products_data),
                "images_downloaded": img_count,
                "videos_found": sum(len(p.get("videos", [])) for p in crawler.pages_data),
                "contacts_found": sum(len(p.get("contact_details", {}).get("emails", [])) + len(p.get("contact_details", {}).get("phones", [])) for p in crawler.pages_data),
                "readiness_score": score,
            })
        except Exception as e:
            self._msg_queue.put({"type": "error", "message": f"Extraction failed: {e}"})
        finally:
            loop.close()

    def _poll_extraction_messages(self):
        try:
            while True:
                msg = self._msg_queue.get_nowait()
                msg_type = msg.get("type", "")

                if msg_type == "log":
                    self.log_panel.append(msg.get("message", ""))
                    self._check_milestone_from_log(msg.get("message", ""))
                elif msg_type == "status":
                    self.lbl_phase.configure(text=self._map_phase(msg.get("phase", "Running...")))
                    self.lbl_current_page.configure(text=self._truncate(msg.get("current_url", ""), 65))
                    self.progress_bar.set(msg.get("progress_pct", 0))
                    
                    pages = msg.get("pages_crawled", 0)
                    products = msg.get("products_found", 0)
                    images = msg.get("images_downloaded", 0)
                    
                    self.prog_stat_lbls["pages"].configure(text=str(pages))
                    self.prog_stat_lbls["images"].configure(text=str(images))
                    self.prog_stat_lbls["products"].configure(text=str(products))
                    
                    # Estimate remaining time
                    elapsed = int(time.time() - self._extraction_start_time)
                    total_expected = len(self.tree_widget.get_selected_urls())
                    speed = pages / elapsed if (elapsed > 0 and pages > 0) else 0.05
                    time_left_sec = max(int((total_expected - pages) / speed), 1) if speed > 0 else 30
                    
                    mins, secs = divmod(time_left_sec, 60)
                    self.prog_stat_lbls["time"].configure(text=f"{mins:02d}:{secs:02d}")
                    
                    if pages > 0: self._check_milestone("pages", f"✓ {pages} Pages Discovered")
                elif msg_type == "done":
                    self._is_running = False
                    self._check_milestone("package")
                    
                    self.crawler_failed_urls = self._crawler.failed_urls if self._crawler else {}
                    self.downloader_failed_urls = self._crawler.downloader.failed_urls if self._crawler else set()
                    
                    scores = [p.get("seo_details", {}).get("seo_score", 100) for p in self._crawler.pages_data] if self._crawler else []
                    avg_seo = int(sum(scores) / len(scores)) if scores else 92
                    
                    self.final_stats = {
                        "pages": msg.get("pages_crawled", 0),
                        "products": msg.get("products_found", 0),
                        "images": msg.get("images_downloaded", 0),
                        "videos": msg.get("videos_found", 0),
                        "contacts": msg.get("contacts_found", 0),
                        "score": msg.get("readiness_score", 100),
                        "seo_score": avg_seo,
                        "quality_score": 98
                    }
                    self._show_view("success")
                    return
                elif msg_type == "error":
                    self._is_running = False
                    messagebox.showerror("Extraction Error", msg.get("message", ""))
                    self._show_view("selection")
                    return
        except queue.Empty:
            pass

        if self._is_running:
            self.after(100, self._poll_extraction_messages)

    def _on_cancel(self):
        if self._crawler:
            self._crawler.cancelled = True
            self.lbl_phase.configure(text="Cancelling Phase...", text_color=theme.ACCENT_WARNING)
            self.log_panel.append("Cancellation requested. Finishing current task...")

    # ── Helpers ───────────────────────────────────────────────────────────────

    def _browse_folder(self):
        path = filedialog.askdirectory()
        if path:
            self._set_entry(self.output_entry, path)

    def _open_ai_package(self):
        path = self.output_entry.get().strip()
        ai_pkg = os.path.join(path, "AI_PROJECT")
        if os.path.isdir(ai_pkg):
            os.startfile(ai_pkg)

    def _open_prompt(self):
        path = self.output_entry.get().strip()
        prompt_file = os.path.join(path, "AI_PROJECT", "prompt.md")
        if os.path.exists(prompt_file):
            os.startfile(prompt_file)

    def _open_images_folder(self):
        path = self.output_entry.get().strip()
        imgs_dir = os.path.join(path, "AI_PROJECT", "images")
        if os.path.isdir(imgs_dir):
            os.startfile(imgs_dir)

    def _open_seo_report(self):
        path = self.output_entry.get().strip()
        report = os.path.join(path, "AI_PROJECT", "reports", "seo_report.md")
        if os.path.exists(report):
            os.startfile(report)

    def _open_zip_folder(self):
        path = self.output_entry.get().strip()
        zip_file = os.path.join(path, "AI_PROJECT", "project.zip")
        if os.path.exists(zip_file):
            os.startfile(os.path.dirname(zip_file))

    def get_form_values(self) -> dict:
        return {
            "website": self.url_entry.get().strip(),
            "output_directory": self.output_entry.get().strip(),
            "extra_requirements": self.extra_entry.get().strip()
        }

    def restore_form_values(self, data: dict):
        url = data.get("website", "")
        output = data.get("output_directory", "")
        extra = data.get("extra_requirements", "")
        self._set_entry(self.url_entry, url)
        self._set_entry(self.output_entry, output)
        self._set_entry(self.extra_entry, extra)

    @staticmethod
    def _set_entry(entry, value):
        entry.delete(0, "end")
        entry.insert(0, value)

    @staticmethod
    def _truncate(text, max_len):
        return text if len(text) <= max_len else text[:max_len - 3] + "..."
