import os
import json
from typing import Dict, Any
from utils.constants import SETTINGS_FILE


def load_settings() -> Dict[str, Any]:
    """Loads saved settings from disk. Returns empty dict if file missing or corrupt."""
    if not os.path.exists(SETTINGS_FILE):
        return {}
    try:
        with open(SETTINGS_FILE, "r", encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


def save_settings(data: Dict[str, Any]) -> None:
    """Persists settings dictionary to disk."""
    os.makedirs(os.path.dirname(SETTINGS_FILE), exist_ok=True)
    try:
        with open(SETTINGS_FILE, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=4)
    except Exception:
        pass
