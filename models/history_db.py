import os
import sqlite3
from typing import List, Dict, Any, Optional
from utils.constants import HISTORY_DB


def _get_connection() -> sqlite3.Connection:
    """Returns a connection to the history database, creating the table if needed."""
    os.makedirs(os.path.dirname(HISTORY_DB), exist_ok=True)
    conn = sqlite3.connect(HISTORY_DB)
    conn.execute("""
        CREATE TABLE IF NOT EXISTS history (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            website TEXT NOT NULL,
            output_directory TEXT NOT NULL,
            date_completed TEXT NOT NULL,
            pages_crawled INTEGER DEFAULT 0,
            products_found INTEGER DEFAULT 0,
            images_downloaded INTEGER DEFAULT 0,
            zip_path TEXT DEFAULT ''
        )
    """)
    conn.commit()
    return conn


def add_entry(
    website: str,
    output_directory: str,
    date_completed: str,
    pages_crawled: int = 0,
    products_found: int = 0,
    images_downloaded: int = 0,
    zip_path: str = ""
) -> None:
    """Inserts a new history record."""
    conn = _get_connection()
    try:
        conn.execute(
            "INSERT INTO history (website, output_directory, date_completed, pages_crawled, products_found, images_downloaded, zip_path) VALUES (?, ?, ?, ?, ?, ?, ?)",
            (website, output_directory, date_completed, pages_crawled, products_found, images_downloaded, zip_path)
        )
        conn.commit()
    finally:
        conn.close()


def get_all_entries() -> List[Dict[str, Any]]:
    """Returns all history entries, newest first."""
    conn = _get_connection()
    try:
        cursor = conn.execute("SELECT id, website, output_directory, date_completed, pages_crawled, products_found, images_downloaded, zip_path FROM history ORDER BY id DESC")
        rows = cursor.fetchall()
        return [
            {
                "id": r[0], "website": r[1], "output_directory": r[2],
                "date_completed": r[3], "pages_crawled": r[4],
                "products_found": r[5], "images_downloaded": r[6],
                "zip_path": r[7]
            }
            for r in rows
        ]
    finally:
        conn.close()


def delete_entry(entry_id: int) -> None:
    """Deletes a history entry by ID."""
    conn = _get_connection()
    try:
        conn.execute("DELETE FROM history WHERE id = ?", (entry_id,))
        conn.commit()
    finally:
        conn.close()
