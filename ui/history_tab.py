import os
from tkinter import messagebox

import customtkinter as ctk

from ui import theme
from models import history_db


class HistoryTab(ctk.CTkFrame):
    """Displays past extraction jobs with action buttons."""

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color="transparent", **kwargs)

        header = ctk.CTkLabel(
            self, text="Extraction History", font=theme.FONT_HEADING,
            text_color=theme.TEXT_PRIMARY, anchor="w")
        header.pack(fill="x", padx=theme.PAD_X, pady=theme.PAD_Y)

        # Scrollable container
        self.scroll_frame = ctk.CTkScrollableFrame(
            self, fg_color=theme.BG_SECONDARY, corner_radius=theme.CORNER_RADIUS)
        self.scroll_frame.pack(fill="both", expand=True, padx=theme.PAD_X, pady=(0, theme.PAD_Y))

        self.refresh()

    def refresh(self):
        """Reloads history entries from the database."""
        # Clear existing rows
        for widget in self.scroll_frame.winfo_children():
            widget.destroy()

        entries = history_db.get_all_entries()

        if not entries:
            ctk.CTkLabel(
                self.scroll_frame, text="No extraction history yet.",
                font=theme.FONT_BODY, text_color=theme.TEXT_SECONDARY
            ).pack(pady=40)
            return

        # Column headers
        hdr = ctk.CTkFrame(self.scroll_frame, fg_color="transparent")
        hdr.pack(fill="x", padx=8, pady=(8, 4))
        for i, (text, w) in enumerate([("Website", 220), ("Date", 120), ("Pages", 50), ("Products", 60)]):
            ctk.CTkLabel(hdr, text=text, font=theme.FONT_SMALL, text_color=theme.TEXT_SECONDARY, width=w, anchor="w").grid(
                row=0, column=i, padx=4)

        # Data rows
        for entry in entries:
            row = ctk.CTkFrame(self.scroll_frame, fg_color=theme.BG_PRIMARY, corner_radius=6, height=40)
            row.pack(fill="x", padx=8, pady=2)
            row.pack_propagate(False)

            inner = ctk.CTkFrame(row, fg_color="transparent")
            inner.pack(fill="both", expand=True, padx=8, pady=4)

            ctk.CTkLabel(inner, text=self._truncate(entry["website"], 30), font=theme.FONT_SMALL,
                         text_color=theme.TEXT_PRIMARY, width=220, anchor="w").grid(row=0, column=0, padx=4)
            ctk.CTkLabel(inner, text=entry["date_completed"], font=theme.FONT_SMALL,
                         text_color=theme.TEXT_SECONDARY, width=120, anchor="w").grid(row=0, column=1, padx=4)
            ctk.CTkLabel(inner, text=str(entry["pages_crawled"]), font=theme.FONT_SMALL,
                         text_color=theme.TEXT_PRIMARY, width=50, anchor="w").grid(row=0, column=2, padx=4)
            ctk.CTkLabel(inner, text=str(entry["products_found"]), font=theme.FONT_SMALL,
                         text_color=theme.TEXT_PRIMARY, width=60, anchor="w").grid(row=0, column=3, padx=4)

            btns = ctk.CTkFrame(inner, fg_color="transparent")
            btns.grid(row=0, column=4, padx=4)

            eid = entry["id"]
            out_dir = entry["output_directory"]
            zip_path = entry.get("zip_path", "")

            ctk.CTkButton(
                btns, text="Open", width=50, height=24, font=theme.FONT_SMALL,
                fg_color=theme.BG_TERTIARY, hover_color=theme.ACCENT_HOVER,
                command=lambda p=out_dir: self._open_path(p)
            ).pack(side="left", padx=2)

            if zip_path:
                ctk.CTkButton(
                    btns, text="Zip", width=40, height=24, font=theme.FONT_SMALL,
                    fg_color=theme.BG_TERTIARY, hover_color=theme.ACCENT_HOVER,
                    command=lambda p=zip_path: self._open_path(p)
                ).pack(side="left", padx=2)

            ctk.CTkButton(
                btns, text="Delete", width=50, height=24, font=theme.FONT_SMALL,
                fg_color=theme.ACCENT_DANGER, hover_color="#c0392b",
                command=lambda rid=eid: self._delete_entry(rid)
            ).pack(side="left", padx=2)

    def _delete_entry(self, entry_id: int):
        if messagebox.askyesno("Confirm Delete", "Remove this history entry?"):
            history_db.delete_entry(entry_id)
            self.refresh()

    @staticmethod
    def _open_path(path: str):
        if os.path.exists(path):
            if os.path.isdir(path):
                os.startfile(path)
            else:
                os.startfile(os.path.dirname(path))

    @staticmethod
    def _truncate(text, max_len):
        return text if len(text) <= max_len else text[:max_len - 3] + "..."
