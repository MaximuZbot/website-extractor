# Website Content Extractor

A desktop application and modular Python + Playwright extraction engine that archives publicly visible content, media, structured product schemas, typography, and color palettes from JavaScript-rendered websites into AI-ready deliverables.

> **Not a mirror copier:** Designed to archive structured site assets, Markdown copy, CSS selectors, and rebuild prompts for legitimate redesigns and migrations.

---

## How It Works (Architecture)

```mermaid
flowchart LR
    A[CustomTkinter GUI / JobConfig] --> B[engine/crawler.py\nBFS Crawl + Checkpoint Resume]
    B --> C[engine/browser.py\nPlaywright Chromium + Auto-Scroll + Network Intercept]
    C --> D[engine/extractor.py\nDOM + JSON-LD/Shopify/Next.js + CSS Palette]
    C --> E[engine/downloader.py\nFallback Chain + MD5 Dedup + Optional Tesseract OCR]
    D --> F[engine/exporter.py & reporter.py\nHTML / Markdown / JSON / rebuild_prompt.md / ZIP]
    B --> G[models/history_db.py\nSQLite Job History]
```

### Key Features
- **Playwright Chromium Rendering (`engine/browser.py`):** Renders SPAs and lazy-loaded sections via automated scrolling and intercepts media responses from network traffic.
- **Multi-Stage Asset & Image Fallback (`engine/downloader.py`):** Resolves media across network interception -> JS DOM evaluation -> BeautifulSoup parsing -> element screenshot capture, with optional Tesseract OCR (`pytesseract`).
- **E-Commerce & Structured Data Detection (`engine/extractor.py`):** Extracts Next.js payloads, Shopify JSON, OpenGraph tags, tables, navigation trees, fonts, and palette tokens.
- **AI-Ready Outputs (`engine/exporter.py`, `engine/reporter.py`):** Generates `markdown/`, `json/`, `html/`, `screenshots/`, `project.json`, `ai_summary.md`, `rebuild_prompt.md`, and `project.zip`.
- **Natural-Language Job Overrides (`models/job_config.py`):** Parses extra instructions like `"depth 5, max pages 20, download pdf, ignore blog"`.
- **Checkpointing & Robots.txt:** Respects `robots.txt` by default and persists crawl state in SQLite (`models/history_db.py`) for resumable runs.

---

## Quick Start

### Prerequisites
- Python 3.10+ (Windows 10/11 recommended for packaged GUI)
- Optional: Tesseract OCR binary installed on PATH for image text extraction

### Install & Launch
```bash
pip install -r requirements.txt
playwright install chromium
python main.py
```

### Run Unit Tests
```bash
python -m unittest discover -s tests
```

### Package Standalone Executable
```bash
pip install pyinstaller
pyinstaller WebsiteExtractor.spec
```

---

## License
Released under the [MIT License](LICENSE).
