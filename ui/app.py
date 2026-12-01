import sys
import customtkinter as ctk

from ui import theme
from ui.extraction_tab import ExtractionTab
from ui.history_tab import HistoryTab
from ui.settings_tab import SettingsTab
from models.settings import load_settings, save_settings
from utils.constants import APP_TITLE, APP_VERSION


class SplashScreen(ctk.CTkToplevel):
    """Borderless centered loading splash screen for a premium startup experience."""

    def __init__(self, parent, on_ready):
        super().__init__(parent)
        self.parent = parent
        self.on_ready = on_ready

        # Hide window decorations
        self.overrideredirect(True)
        self.configure(fg_color=theme.BG_SECONDARY)

        # Centered geometry: 480x300
        width = 480
        height = 300
        screen_width = self.winfo_screenwidth()
        screen_height = self.winfo_screenheight()
        x = (screen_width - width) // 2
        y = (screen_height - height) // 2
        self.geometry(f"{width}x{height}+{x}+{y}")

        # Set transparent/topmost properties
        self.attributes("-alpha", 1.0)
        self.attributes("-topmost", True)

        # Visual elements
        # Dynamic visual icon
        logo_label = ctk.CTkLabel(
            self, text="⚡", font=(theme.FONT_FAMILY, 52), text_color=theme.ACCENT_PRIMARY
        )
        logo_label.pack(pady=(40, 8))

        title_label = ctk.CTkLabel(
            self, text="WEBSITE INTELLIGENCE PLATFORM",
            font=(theme.FONT_FAMILY, 14, "bold"), text_color=theme.TEXT_PRIMARY
        )
        title_label.pack(pady=2)

        subtitle_label = ctk.CTkLabel(
            self, text="AI Website Reconstruction Crawler & Indexer",
            font=theme.FONT_SMALL, text_color=theme.TEXT_SECONDARY
        )
        subtitle_label.pack(pady=(0, 20))

        # Thin progress bar
        self.progress = ctk.CTkProgressBar(
            self, width=320, height=4, progress_color=theme.ACCENT_PRIMARY, fg_color=theme.PROGRESS_BG
        )
        self.progress.pack(pady=5)
        self.progress.set(0)

        # Status text
        self.status_lbl = ctk.CTkLabel(
            self, text="Initializing...", font=theme.FONT_SMALL, text_color=theme.TEXT_SECONDARY
        )
        self.status_lbl.pack(pady=(5, 5))

        version_lbl = ctk.CTkLabel(
            self, text=f"Version {APP_VERSION}", font=theme.FONT_SMALL, text_color=theme.TEXT_DISABLED
        )
        version_lbl.pack(side="bottom", pady=15)

        # Loading stages loop
        self.after(50, lambda: self._set_step("Initializing UI modules...", 0.15))
        self.after(250, lambda: self._set_step("Verifying engine dependencies...", 0.40))
        self.after(550, lambda: self._set_step("Loading stored configuration...", 0.65))
        self.after(750, lambda: self._set_step("Preparing headless web scraper...", 0.85))
        self.after(1000, lambda: self._set_step("Ready.", 1.0))
        self.after(1150, self._start_fade_out)

    def _set_step(self, text, val):
        self.status_lbl.configure(text=text)
        self.progress.set(val)

    def _start_fade_out(self):
        self.alpha = 1.0
        self._fade_out()

    def _fade_out(self):
        if self.alpha > 0.05:
            self.alpha -= 0.1
            self.attributes("-alpha", self.alpha)
            self.after(15, self._fade_out)
        else:
            self.destroy()
            self.on_ready()


class App(ctk.CTk):
    """Main application window — tabbed layout with extraction form, settings, and history."""

    def __init__(self):
        super().__init__()

        # Hide main window initially for the splash experience
        self.withdraw()
        self.attributes("-alpha", 0.0)

        # ── Window Config ────────────────────────────────────────────────
        ctk.set_appearance_mode("dark")
        self.title(f"{APP_TITLE}  v{APP_VERSION}")
        self.geometry("850x840")
        self.minsize(750, 700)
        self.configure(fg_color=theme.BG_PRIMARY)

        # ── Menu Bar ─────────────────────────────────────────────────────
        self._build_menu()

        # ── Title Header ─────────────────────────────────────────────────
        header_frame = ctk.CTkFrame(self, fg_color="transparent")
        header_frame.pack(fill="x", padx=theme.PAD_X, pady=(theme.PAD_Y, 0))

        title_label = ctk.CTkLabel(
            header_frame, text="⚡  " + APP_TITLE, font=theme.FONT_HEADING,
            text_color=theme.ACCENT_PRIMARY, anchor="w")
        title_label.pack(side="left")

        version_label = ctk.CTkLabel(
            header_frame, text=f"v{APP_VERSION}", font=theme.FONT_SMALL,
            text_color=theme.TEXT_DISABLED, anchor="e")
        version_label.pack(side="right")

        # ── Tab View ─────────────────────────────────────────────────────
        self.tabview = ctk.CTkTabview(
            self,
            fg_color=theme.BG_PRIMARY,
            segmented_button_fg_color=theme.BG_SECONDARY,
            segmented_button_selected_color=theme.ACCENT_PRIMARY,
            segmented_button_selected_hover_color=theme.ACCENT_HOVER,
            segmented_button_unselected_color=theme.BG_TERTIARY,
            segmented_button_unselected_hover_color=theme.BG_TERTIARY,
        )
        self.tabview.pack(fill="both", expand=True, padx=theme.PAD_X, pady=theme.PAD_Y)

        self.tabview.add("New Project")
        self.tabview.add("History")
        self.tabview.add("Settings")
        self.tabview.set("New Project")

        # New Project (Extraction) tab
        self.extraction_tab = ExtractionTab(self.tabview.tab("New Project"))
        self.extraction_tab.pack(fill="both", expand=True)

        # History tab
        self.history_tab = HistoryTab(self.tabview.tab("History"))
        self.history_tab.pack(fill="both", expand=True)

        # Settings tab
        self.settings_tab = SettingsTab(self.tabview.tab("Settings"))
        self.settings_tab.pack(fill="both", expand=True)

        # ── Restore Saved Settings ───────────────────────────────────────
        saved = load_settings()
        if saved:
            self.extraction_tab.restore_form_values(saved)
            self.settings_tab.restore_settings(saved)

        # Spawn splash screen
        self.splash = SplashScreen(self, self._show_main_window)

        # ── Shutdown Handler ─────────────────────────────────────────────
        self.protocol("WM_DELETE_WINDOW", self._on_close)

    def _show_main_window(self):
        self.deiconify()
        self.alpha = 0.0
        self.attributes("-alpha", 0.0)
        self._fade_in()

    def _fade_in(self):
        if self.alpha < 0.95:
            self.alpha += 0.1
            self.attributes("-alpha", self.alpha)
            self.after(15, self._fade_in)
        else:
            self.attributes("-alpha", 1.0)

    def _build_menu(self):
        """Creates a traditional menu bar using tkinter (CustomTkinter doesn't wrap menus)."""
        import tkinter as tk
        menubar = tk.Menu(self, bg=theme.BG_SECONDARY, fg=theme.TEXT_PRIMARY,
                         activebackground=theme.ACCENT_PRIMARY, activeforeground=theme.BG_PRIMARY,
                         relief="flat", bd=0)

        file_menu = tk.Menu(menubar, tearoff=0, bg=theme.BG_SECONDARY, fg=theme.TEXT_PRIMARY,
                           activebackground=theme.ACCENT_PRIMARY, activeforeground=theme.BG_PRIMARY)
        file_menu.add_command(label="New Extraction", command=self._new_extraction)
        file_menu.add_separator()
        file_menu.add_command(label="Exit", command=self._on_close)
        menubar.add_cascade(label="File", menu=file_menu)

        help_menu = tk.Menu(menubar, tearoff=0, bg=theme.BG_SECONDARY, fg=theme.TEXT_PRIMARY,
                           activebackground=theme.ACCENT_PRIMARY, activeforeground=theme.BG_PRIMARY)
        help_menu.add_command(label="About", command=self._show_about)
        menubar.add_cascade(label="Help", menu=help_menu)

        self.configure(menu=menubar)

    def _new_extraction(self):
        """Clears the form for a new job."""
        self.extraction_tab.restore_form_values({})
        self.settings_tab.restore_settings({})
        self.extraction_tab.log_panel.clear()
        self.extraction_tab.progress_bar.set(0)
        self.extraction_tab.lbl_status.configure(text="—", text_color=theme.TEXT_PRIMARY)
        self.tabview.set("New Project")

    def _show_about(self):
        from tkinter import messagebox
        messagebox.showinfo(
            "About",
            f"{APP_TITLE}\nVersion {APP_VERSION}\n\n"
            "A professional-grade content extraction engine\n"
            "for archiving website content for AI website builders."
        )

    def _on_close(self):
        """Persists form settings and exits cleanly."""
        try:
            # Combine settings from both tabs
            data = {}
            data.update(self.extraction_tab.get_form_values())
            data.update(self.settings_tab.get_settings())
            save_settings(data)
        except Exception:
            pass

        # Request crawler cancel to release browser handles
        try:
            if hasattr(self.extraction_tab, "_crawler") and self.extraction_tab._crawler:
                self.extraction_tab._crawler.cancelled = True
        except Exception:
            pass

        try:
            self.destroy()
        except Exception:
            pass

        import os
        os._exit(0)
