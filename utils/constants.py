import os
import sys

APP_NAME = "WebsiteExtractor"
APP_VERSION = "2.0.0"
APP_TITLE = "Website Content Extractor"

def get_app_data_dir() -> str:
    """Returns the platform-specific app data directory, creating it if needed."""
    if sys.platform == "win32":
        base = os.environ.get("APPDATA", os.path.expanduser("~"))
    else:
        base = os.path.expanduser("~/.config")
    path = os.path.join(base, APP_NAME)
    os.makedirs(path, exist_ok=True)
    return path

SETTINGS_FILE = os.path.join(get_app_data_dir(), "settings.json")
HISTORY_DB = os.path.join(get_app_data_dir(), "history.db")
LOG_FILE = os.path.join(get_app_data_dir(), "extraction.log")

DEFAULT_USER_AGENT = "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
