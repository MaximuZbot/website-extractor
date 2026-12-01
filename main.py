"""
Website Content Extractor — Desktop Application Entry Point.

Launch with:
    python main.py

When packaged with PyInstaller, the application launches without a console window.
"""
import sys
import os

# Ensure project root is on the path so all packages resolve
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from ui.app import App


def main():
    app = App()
    app.mainloop()


if __name__ == "__main__":
    main()
