import customtkinter as ctk
from ui import theme


class LogPanel(ctk.CTkFrame):
    """Scrollable live log text widget displaying real-time extraction messages."""

    def __init__(self, master, **kwargs):
        super().__init__(master, fg_color=theme.BG_SECONDARY, corner_radius=theme.CORNER_RADIUS, **kwargs)

        header = ctk.CTkLabel(
            self, text="Live Log", font=theme.FONT_SUBHEADING,
            text_color=theme.TEXT_SECONDARY, anchor="w"
        )
        header.pack(fill="x", padx=theme.PAD_X, pady=(theme.PAD_Y, 0))

        self.textbox = ctk.CTkTextbox(
            self,
            font=theme.FONT_MONO,
            fg_color=theme.BG_PRIMARY,
            text_color=theme.TEXT_PRIMARY,
            corner_radius=theme.CORNER_RADIUS,
            height=180,
            wrap="word",
            state="disabled",
            border_width=1,
            border_color=theme.BORDER_COLOR,
        )
        self.textbox.pack(fill="both", expand=True, padx=theme.PAD_X, pady=theme.PAD_Y)

    def append(self, message: str) -> None:
        """Appends a log line and auto-scrolls to the bottom."""
        self.textbox.configure(state="normal")
        self.textbox.insert("end", message + "\n")
        self.textbox.see("end")
        self.textbox.configure(state="disabled")

    def clear(self) -> None:
        """Clears all log content."""
        self.textbox.configure(state="normal")
        self.textbox.delete("1.0", "end")
        self.textbox.configure(state="disabled")
