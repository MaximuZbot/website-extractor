import os
import re
import hashlib
import zipfile
from urllib.parse import urlparse, urljoin
from typing import Set, Dict, Any, List

def clean_filename(name: str) -> str:
    """Removes invalid characters to make a string safe for file naming."""
    name = re.sub(r'[\\/*?:"<>|]', "_", name)
    name = re.sub(r'\s+', "_", name)
    return name.strip("_")

def get_domain(url: str) -> str:
    """Extracts the domain (netloc) from a URL."""
    parsed = urlparse(url)
    return parsed.netloc

def get_base_url(url: str) -> str:
    """Gets the base URL (scheme://netloc) of the site."""
    parsed = urlparse(url)
    return f"{parsed.scheme}://{parsed.netloc}"

def is_internal_url(url: str, base_url: str) -> bool:
    """Checks if a URL belongs to the same domain as the base URL."""
    try:
        base_domain = get_domain(base_url).replace("www.", "").lower()
        url_domain = get_domain(url).replace("www.", "").lower()
        if not url_domain:
            return True # Relative URL is internal
        return url_domain == base_domain or url_domain.endswith("." + base_domain)
    except Exception:
        return False

def clean_url(url: str) -> str:
    """Normalizes a URL by removing fragment and trailing slash."""
    try:
        parsed = urlparse(url)
        cleaned = parsed._replace(fragment="").geturl()
        if cleaned.endswith("/") and len(urlparse(cleaned).path) > 1:
            cleaned = cleaned.rstrip("/")
        return cleaned
    except Exception:
        return url

def get_url_path_slug(url: str) -> str:
    """Returns a slug representation of the URL path."""
    parsed = urlparse(url)
    path = parsed.path.strip("/")
    if not path:
        return "index"
    return clean_filename(path)

def get_md5_hash(data: bytes) -> str:
    """Computes the MD5 hash of raw bytes."""
    return hashlib.md5(data).hexdigest()

def get_css_selector(element) -> str:
    """Generates a clean, unique CSS selector path for a BeautifulSoup element."""
    path = []
    parent = element
    while parent and parent.name != '[document]':
        # Utilize ID if available, as it is uniquely identifying in standard HTML
        tag_id = parent.get("id")
        if tag_id:
            path.append(f"{parent.name}#{tag_id}")
            break
            
        siblings = parent.parent.find_all(parent.name, recursive=False) if parent.parent else []
        if len(siblings) > 1:
            index = siblings.index(parent) + 1
            path.append(f"{parent.name}:nth-of-type({index})")
        else:
            path.append(parent.name)
        parent = parent.parent
    path.reverse()
    return " > ".join(path)

def create_zip(dir_path: str, zip_path: str) -> None:
    """Compresses output directory into a single zip file, avoiding infinite recursion."""
    with zipfile.ZipFile(zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
        for root, _, files in os.walk(dir_path):
            for file in files:
                file_abs_path = os.path.join(root, file)
                # Ensure we do not add the target zip file inside itself
                if os.path.abspath(file_abs_path) == os.path.abspath(zip_path):
                    continue
                arcname = os.path.relpath(file_abs_path, dir_path)
                zipf.write(file_abs_path, arcname)

def detect_technologies(html_content: str, headers: Dict[str, str]) -> Set[str]:
    """Rule-based technology detection from headers and HTML markup."""
    techs = set()
    
    # Analyze headers
    server = headers.get("server", "").lower() if headers else ""
    powered_by = headers.get("x-powered-by", "").lower() if headers else ""
    
    if "nginx" in server:
        techs.add("Nginx")
    elif "apache" in server:
        techs.add("Apache")
    elif "cloudflare" in server:
        techs.add("Cloudflare")
    elif "litespeed" in server:
        techs.add("LiteSpeed")
        
    if "php" in powered_by:
        techs.add("PHP")
    elif "asp.net" in powered_by:
        techs.add("ASP.NET")
    elif "express" in powered_by:
        techs.add("Express.js")
        
    # Analyze HTML content
    html_lower = html_content.lower()
    
    # CMS Platforms
    if "wp-content" in html_lower or "wp-includes" in html_lower:
        techs.add("WordPress")
    if "cdn.shopify.com" in html_lower or "shopify.theme" in html_lower or "shopify-checkout" in html_lower:
        techs.add("Shopify")
    if "w-page" in html_lower or "webflow.css" in html_lower:
        techs.add("Webflow")
    if "static1.squarespace.com" in html_lower or "squarespace" in html_lower:
        techs.add("Squarespace")
    if "wix.com" in html_lower or "wix-code" in html_lower:
        techs.add("Wix")
        
    # JavaScript Frameworks
    if "_next/static" in html_lower or "id=\"__next\"" in html_lower:
        techs.add("Next.js")
    if "__nuxt" in html_lower:
        techs.add("Nuxt.js")
    if "react-dom" in html_lower or "data-reactroot" in html_lower:
        techs.add("React")
    if "vue.js" in html_lower or "v-initial" in html_lower or "data-v-" in html_lower:
        techs.add("Vue.js")
    if "ng-version" in html_lower or "ng-app" in html_lower:
        techs.add("Angular")
    if "jquery.min.js" in html_lower or "jquery-" in html_lower:
        techs.add("jQuery")
        
    # CSS Libraries
    if "tailwindcss" in html_lower or "tailwind" in html_lower or "tw-" in html_lower:
        techs.add("Tailwind CSS")
    if "bootstrap.min.css" in html_lower or "bootstrap.bundle" in html_lower:
        techs.add("Bootstrap")
    if "font-awesome" in html_lower or "fontawesome" in html_lower:
        techs.add("Font Awesome")
        
    # Analytics / Marketing
    if "google-analytics.com" in html_lower or "googletagmanager.com" in html_lower or "gtag(" in html_lower:
        techs.add("Google Analytics")
    if "facebook.com/tr" in html_lower or "fbevents.js" in html_lower:
        techs.add("Facebook Pixel")

    return techs


class TreeNode:
    """Represents a hierarchical node inside the website directory tree."""
    def __init__(self, name: str, url: str = "", title: str = ""):
        self.name = name
        self.url = url
        self.title = title
        self.children = {} # name_slug -> TreeNode
        
        # Aggregated stats
        self.node_type = "Folder" # "Folder", "Page", "Product"
        self.image_count = 0
        self.product_count = 0
        self.page_count = 0
        self.est_size_kb = 0

    def to_dict(self) -> dict:
        """Serializes the tree node structure for debug/GUI serialization."""
        return {
            "name": self.name,
            "url": self.url,
            "title": self.title,
            "node_type": self.node_type,
            "image_count": self.image_count,
            "product_count": self.product_count,
            "page_count": self.page_count,
            "est_size_kb": self.est_size_kb,
            "children": {k: v.to_dict() for k, v in self.children.items()}
        }


class UrlTreeBuilder:
    """Infers folder structure dynamically by parsing crawled URL paths."""
    @staticmethod
    def build_tree(urls_with_titles: list, crawler=None) -> TreeNode:
        root = TreeNode("Website")
        
        # Prepare helper lookups if crawler is provided
        pages_map = {}
        products_urls = set()
        if crawler:
            pages_map = {p["url"]: p for p in crawler.pages_data}
            products_urls = {p["product_url"] for p in crawler.products_data if "product_url" in p}
            
        for url, title in urls_with_titles:
            parsed = urlparse(url)
            path_parts = [p for p in parsed.path.split("/") if p]
            
            # Root page fallback
            if not path_parts:
                path_parts = ["index"]
                
            curr = root
            for idx, part in enumerate(path_parts):
                # Make part name look friendly
                name = part.replace("_", " ").replace("-", " ")
                # Strip file extensions
                if idx == len(path_parts) - 1:
                    name = os.path.splitext(name)[0]
                    # Title override if available
                    if title:
                        name = f"{name} ({title})"
                        
                if part not in curr.children:
                    is_last = (idx == len(path_parts) - 1)
                    node = TreeNode(
                        name=name,
                        url=url if is_last else "",
                        title=title if is_last else ""
                    )
                    
                    if is_last:
                        # Leaf URL properties
                        is_prod = url in products_urls or any(x in url.lower() for x in ["/product/", "/item/", "/p/"])
                        node.node_type = "Product" if is_prod else "Page"
                        node.page_count = 1
                        
                        # Populate counts from crawler data if found
                        p_data = pages_map.get(url)
                        if p_data:
                            node.image_count = len(p_data.get("images_meta", []))
                            node.product_count = 1 if is_prod else 0
                            node.est_size_kb = 50 + node.image_count * 500
                        else:
                            node.image_count = 0
                            node.product_count = 1 if is_prod else 0
                            node.est_size_kb = 50
                            
                    curr.children[part] = node
                curr = curr.children[part]
                
        # Perform post-order aggregation traversal to summarize folder metrics
        def _aggregate(node):
            if not node.children:
                return
                
            # Aggregate children first
            for child in node.children.values():
                _aggregate(child)
                
            # Summarize stats
            node.node_type = "Folder"
            node.image_count = sum(c.image_count for c in node.children.values())
            node.product_count = sum(c.product_count for c in node.children.values())
            node.page_count = sum(c.page_count for c in node.children.values())
            node.est_size_kb = sum(c.est_size_kb for c in node.children.values())
            
        _aggregate(root)
        return root

