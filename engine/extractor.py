import re
import copy
import json
from urllib.parse import urljoin, urlparse
from typing import Dict, Any, List, Set, Tuple, Optional
from bs4 import BeautifulSoup, Tag
from engine.logger import logger
from engine.utils import clean_url, get_css_selector

class ContentExtractor:
    """Extracts semantic headings, layouts (site_map.json), and product data from HTML."""
    
    def __init__(self, html: str, url: str) -> None:
        self.html = html
        self.url = clean_url(url)
        self.soup = BeautifulSoup(html, "lxml")
        
    def extract_business_name(self) -> str:
        """Extracts business name using metadata, title parsing, or logo alt attributes."""
        # 1. og:site_name
        og_site = self.soup.find("meta", property="og:site_name")
        if og_site and og_site.get("content"):
            return og_site.get("content").strip()
            
        # 2. application-name
        app_name = self.soup.find("meta", attrs={"name": "application-name"})
        if app_name and app_name.get("content"):
            return app_name.get("content").strip()
            
        # 3. Logo alt tag
        logo_elems = self.soup.find_all("img", class_=re.compile(r'logo', re.IGNORECASE))
        for el in logo_elems:
            alt = el.get("alt", "").strip()
            if alt and len(alt) < 45 and not any(x in alt.lower() for x in ["logo", "brand"]):
                return alt
                
        # 4. Title tag splitting
        title = self.soup.title.string if self.soup.title else ""
        if title:
            for sep in [" - ", " | ", " – ", " : "]:
                if sep in title:
                    parts = title.split(sep)
                    brand = parts[0].strip() if len(parts[0]) < len(parts[-1]) else parts[-1].strip()
                    if len(brand) < 30:
                        return brand
            return title.strip()
            
        return urlparse(self.url).netloc.replace("www.", "")

    def extract_logos(self) -> List[Dict[str, Any]]:
        """Harvests logo image URLs alongside their CSS selectors."""
        logos = []
        logo_elems = []
        selectors = [
            "img[class*='logo']", "img[id*='logo']", "img[alt*='logo']",
            "img[src*='logo']", "img[class*='brand']", "img[id*='brand']"
        ]
        for sel in selectors:
            try:
                logo_elems.extend(self.soup.select(sel))
            except Exception:
                continue
                
        logo_elems.extend(self.soup.find_all("img", alt=re.compile(r'logo|brand', re.IGNORECASE)))
        
        for img in logo_elems:
            src = img.get("src") or img.get("data-src")
            if src:
                abs_src = urljoin(self.url, src)
                selector = get_css_selector(img)
                entry = {"url": abs_src, "selector": selector, "alt": img.get("alt", "").strip()}
                if entry not in logos:
                    logos.append(entry)
        return logos

    def extract_hero_images(self) -> List[Dict[str, Any]]:
        """Extracts large showcase hero images."""
        hero_imgs = []
        hero_elems = self.soup.find_all(class_=re.compile(r'hero|banner|slideshow|carousel|jumbotron', re.IGNORECASE))
        for wrapper in hero_elems:
            for img in wrapper.find_all("img"):
                src = img.get("src") or img.get("data-src")
                if src:
                    abs_src = urljoin(self.url, src)
                    entry = {"url": abs_src, "selector": get_css_selector(img), "alt": img.get("alt", "").strip()}
                    if entry not in hero_imgs:
                        hero_imgs.append(entry)
                        
        for img in self.soup.find_all("img"):
            w = img.get("width")
            h = img.get("height")
            try:
                if w and h and int(w) > 800 and int(h) > 400:
                    src = img.get("src") or img.get("data-src")
                    if src:
                        abs_src = urljoin(self.url, src)
                        entry = {"url": abs_src, "selector": get_css_selector(img), "alt": img.get("alt", "").strip()}
                        if entry not in hero_imgs:
                            hero_imgs.append(entry)
            except ValueError:
                continue
                
        return hero_imgs[:5]

    def extract_navigation(self) -> List[Dict[str, str]]:
        """Extracts top nav items."""
        nav_items = []
        navs = self.soup.find_all(["nav", "header"])
        if not navs:
            navs = self.soup.find_all(class_=re.compile(r'nav|menu|header|navbar', re.IGNORECASE))
            
        for nav in navs:
            for link in nav.find_all("a", href=True):
                text = self._clean_text(link.get_text(strip=True))
                href = link.get("href")
                if text and href and not href.startswith("#") and not href.startswith("javascript:"):
                    abs_href = urljoin(self.url, href)
                    item = {"text": text, "url": abs_href, "selector": get_css_selector(link)}
                    if item not in nav_items:
                        nav_items.append(item)
        return nav_items

    def extract_headings_paragraphs(self) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]]]:
        """Gathers text elements with their respective CSS selectors."""
        headings = []
        paragraphs = []
        
        body = self.soup.find("body") or self.soup
        for tag in body.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "p"]):
            if tag.find_parent(["nav", "footer", "header"]):
                continue
                
            text = self._clean_text(tag.get_text(strip=True))
            if not text:
                continue
                
            selector = get_css_selector(tag)
            if tag.name.startswith("h"):
                headings.append({
                    "level": int(tag.name[1]),
                    "text": text,
                    "selector": selector
                })
            elif tag.name == "p":
                if len(text) > 10:
                    paragraphs.append({
                        "text": text,
                        "selector": selector
                    })
                    
        return headings, paragraphs

    def extract_buttons(self) -> List[Dict[str, str]]:
        """Extracts call to actions and buttons."""
        buttons = []
        btn_elems = self.soup.find_all(["button", "input"])
        btn_elems.extend(self.soup.find_all("a", class_=re.compile(r'\bbtn\b|button|cta|action', re.IGNORECASE)))
        
        for el in btn_elems:
            text = ""
            href = ""
            if el.name == "button":
                text = self._clean_text(el.get_text(strip=True))
            elif el.name == "input" and el.get("type") in ["button", "submit", "value"]:
                text = self._clean_text(el.get("value", ""))
            elif el.name == "a":
                text = self._clean_text(el.get_text(strip=True))
                href = urljoin(self.url, el.get("href", ""))
                
            if text and len(text) < 40:
                item = {"text": text, "url": href, "selector": get_css_selector(el)}
                if item not in buttons:
                    buttons.append(item)
        return buttons

    def extract_contact_details(self) -> Dict[str, Any]:
        """Extracts emails, phone numbers, and addresses."""
        text_content = self.soup.get_text(" ")
        
        # Emails
        emails = set(re.findall(r'\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Z|a-z]{2,}\b', text_content))
        for mailto in self.soup.find_all("a", href=re.compile(r'^mailto:', re.IGNORECASE)):
            email = mailto.get("href").replace("mailto:", "").split("?")[0].strip()
            if email:
                emails.add(email)
                
        # Phones
        phones = set(re.findall(r'\b(?:\+?\d{1,3}[-.\s]?)?\(?\d{2,4}\)?[-.\s]?\d{3,4}[-.\s]?\d{3,4}\b', text_content))
        for tel in self.soup.find_all("a", href=re.compile(r'^tel:', re.IGNORECASE)):
            phone = tel.get("href").replace("tel:", "").split("?")[0].strip()
            if phone:
                phones.add(phone)
                
        clean_phones = []
        for p in phones:
            digits = re.sub(r'\D', '', p)
            if 7 <= len(digits) <= 15:
                clean_phones.append(p.strip())
                
        # Address
        addresses = []
        addr_tag = self.soup.find("address")
        if addr_tag:
            addresses.append(self._clean_text(addr_tag.get_text(strip=True)))
        else:
            footer = self.soup.find(["footer", "div", "section"], class_=re.compile(r'footer|contact|address', re.IGNORECASE))
            if footer:
                for p in footer.find_all(["p", "div"]):
                    txt = p.get_text(strip=True)
                    if len(txt) < 150 and any(kw in txt.lower() for kw in ["street", "avenue", "suite", " rd.", " road", " drive", " blvd", "highway", "floor", "building"]):
                        addresses.append(self._clean_text(txt))
                        
        return {
            "emails": list(emails),
            "phones": list(clean_phones),
            "addresses": list(set(addresses))
        }

    def extract_social_links(self) -> List[str]:
        """Detects links pointing to social profiles."""
        socials = []
        patterns = [
            r'facebook\.com', r'twitter\.com', r'x\.com', r'instagram\.com',
            r'linkedin\.com', r'youtube\.com', r'pinterest\.com', r'tiktok\.com'
        ]
        for link in self.soup.find_all("a", href=True):
            href = link.get("href")
            if any(re.search(pat, href, re.IGNORECASE) for pat in patterns):
                abs_href = urljoin(self.url, href)
                if abs_href not in socials:
                    socials.append(abs_href)
        return socials

    def extract_all_images(self) -> List[Dict[str, Any]]:
        """Harvests image metadata and unique CSS selectors."""
        images = []
        for img in self.soup.find_all("img"):
            src = img.get("src") or img.get("data-src")
            if not src or src.startswith("data:"):
                continue
            abs_src = urljoin(self.url, src)
            
            # Find closest parent container to guess layout section
            parent = img.parent
            section = "Content"
            while parent and parent.name != '[document]':
                p_class = " ".join(parent.get("class", [])) if parent.get("class") else ""
                p_id = parent.get("id", "")
                name = (p_id or p_class).lower()
                if any(x in name for x in ["hero", "banner", "slider"]):
                    section = "Hero Banner"
                    break
                elif any(x in name for x in ["header", "nav", "brand"]):
                    section = "Header"
                    break
                elif any(x in name for x in ["footer"]):
                    section = "Footer"
                    break
                elif any(x in name for x in ["product", "gallery", "item"]):
                    section = "Products"
                    break
                parent = parent.parent

            images.append({
                "url": abs_src,
                "alt": img.get("alt", "").strip(),
                "selector": get_css_selector(img),
                "section": section,
                "class": " ".join(img.get("class", [])) if img.get("class") else "",
                "width": img.get("width"),
                "height": img.get("height")
            })
        return images

    def extract_videos(self) -> List[str]:
        """Detects HTML5 videos, direct video assets, and iframe players."""
        videos = []
        for vid in self.soup.find_all("video"):
            src = vid.get("src")
            if src:
                videos.append(urljoin(self.url, src))
            for src_tag in vid.find_all("source"):
                src = src_tag.get("src")
                if src:
                    videos.append(urljoin(self.url, src))
                    
        for iframe in self.soup.find_all("iframe"):
            src = iframe.get("src")
            if src and any(d in src for d in ["youtube.com", "youtu.be", "vimeo.com"]):
                videos.append(urljoin(self.url, src))
        return list(set(videos))

    def extract_background_images(self) -> List[str]:
        """Detects CSS inline background-image declarations."""
        bg_imgs = []
        styled = self.soup.find_all(style=re.compile(r'background-image', re.IGNORECASE))
        for el in styled:
            style = el.get("style", "")
            m = re.search(r'url\([\'"]?(.*?)[\'"]?\)', style)
            if m:
                url = m.group(1)
                if url and not url.startswith("data:"):
                    bg_imgs.append(urljoin(self.url, url))
        return list(set(bg_imgs))

    def clean_html(self) -> str:
        """Strips scripts and styling blocks."""
        soup_clone = copy.copy(self.soup)
        for s in soup_clone.find_all(["script", "style", "iframe", "noscript"]):
            s.decompose()
        return soup_clone.prettify()

    def html_to_markdown(self) -> str:
        """Converts HTML structure to Markdown text."""
        body = self.soup.find("body") or self.soup
        return self._process_node(body).strip()

    def is_product_page(self) -> bool:
        """Scrapes deeply nested properties (OG schema, Next.js props, JSON-LD) to detect products."""
        # 1. OpenGraph metadata check
        og_type = self.soup.find("meta", property="og:type")
        if og_type and og_type.get("content", "").lower() == "product":
            return True
            
        # 2. Next.js __NEXT_DATA__ prop check
        next_script = self.soup.find("script", id="__NEXT_DATA__")
        if next_script:
            try:
                nd = json.loads(next_script.string)
                if self._find_key_in_dict(nd, "product") or self._find_key_in_dict(nd, "productProps"):
                    return True
            except Exception:
                pass
                
        # 3. Shopify global window parameters check
        html_lower = self.html.lower()
        if "shopify.theme" in html_lower and ("meta.product" in html_lower or "productinfo" in html_lower):
            return True

        # 4. Standard Schema.org JSON-LD
        for script in self.soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string)
                if self._check_json_ld_for_product(data):
                    return True
            except Exception:
                continue

        # 5. Microdata check
        if self.soup.find(itemtype=re.compile(r'schema\.org/Product', re.IGNORECASE)):
            return True

        # 6. DOM fallback elements check
        url_path = urlparse(self.url).path.lower()
        has_prod_slug = any(s in url_path for s in ["/product/", "/products/", "/item/", "/p/"])
        has_cart = bool(self.soup.find_all(["button", "input", "a"], text=re.compile(r'add to cart|add to bag|buy now|purchase', re.IGNORECASE)))
        has_price = bool(self.soup.find_all(text=re.compile(r'\$\s*\d+(?:\.\d{2})?|£\s*\d+(?:\.\d{2})?|€\s*\d+(?:\.\d{2})?', re.IGNORECASE)))
        
        if has_prod_slug and (has_price or has_cart):
            return True
        if has_cart and has_price:
            return True

        return False

    def extract_product_data(self) -> Dict[str, Any]:
        """Deep scrapes product properties, variants, and pricing across all layers."""
        product = {
            "name": "",
            "price": "",
            "old_price": "",
            "discount": "",
            "description": "",
            "weight": "",
            "variants": [],
            "shipping_information": "",
            "support_information": "",
            "availability": "In Stock",
            "product_images": [],
            "product_url": self.url
        }

        # Check Next.jsProps state
        next_script = self.soup.find("script", id="__NEXT_DATA__")
        if next_script:
            try:
                nd = json.loads(next_script.string)
                prod_data = self._find_key_in_dict(nd, "product") or self._find_key_in_dict(nd, "productProps")
                if isinstance(prod_data, dict):
                    product["name"] = prod_data.get("name") or prod_data.get("title") or ""
                    product["description"] = prod_data.get("description") or ""
                    if prod_data.get("price"):
                        product["price"] = str(prod_data.get("price"))
                    if prod_data.get("images") and isinstance(prod_data["images"], list):
                        product["product_images"] = [urljoin(self.url, str(i)) for i in prod_data["images"]]
            except Exception:
                pass

        # Check OpenGraph fallback
        if not product["name"]:
            og_title = self.soup.find("meta", property="og:title")
            if og_title:
                product["name"] = og_title.get("content", "").strip()

        if not product["price"]:
            og_price = self.soup.find("meta", property="product:price:amount")
            og_curr = self.soup.find("meta", property="product:price:currency")
            if og_price:
                curr = og_curr.get("content", "$") if og_curr else "$"
                product["price"] = f"{curr} {og_price.get('content')}"

        if not product["description"]:
            og_desc = self.soup.find("meta", property="og:description")
            if og_desc:
                product["description"] = og_desc.get("content", "").strip()

        # Check JSON-LD schema
        json_ld_prod = None
        for script in self.soup.find_all("script", type="application/ld+json"):
            try:
                data = json.loads(script.string)
                found = self._find_product_in_json_ld(data)
                if found:
                    json_ld_prod = found
                    break
            except Exception:
                continue

        if json_ld_prod:
            if not product["name"] and json_ld_prod.get("name"):
                product["name"] = json_ld_prod["name"]
            if not product["description"] and json_ld_prod.get("description"):
                product["description"] = json_ld_prod["description"]
            if not product["price"] and "offers" in json_ld_prod:
                offers = json_ld_prod["offers"]
                offer = offers[0] if isinstance(offers, list) and offers else offers
                if isinstance(offer, dict):
                    price_val = offer.get("price")
                    currency = offer.get("priceCurrency", "$")
                    if price_val:
                        product["price"] = f"{currency} {price_val}"
                    avail = offer.get("availability", "")
                    if "OutOfStock" in avail or "SoldOut" in avail:
                        product["availability"] = "Out of Stock"
                        
        # DOM Tag Fallbacks
        if not product["name"]:
            h1 = self.soup.find("h1")
            product["name"] = h1.get_text(strip=True) if h1 else ""

        if not product["price"]:
            price_el = self.soup.find(class_=re.compile(r'price-current|current-price|price-amount|\bprice\b', re.IGNORECASE))
            if price_el:
                product["price"] = price_el.get_text(strip=True)
            else:
                prices = self.soup.find_all(text=re.compile(r'\$\s*\d+(?:\.\d{2})?|£\s*\d+(?:\.\d{2})?|€\s*\d+(?:\.\d{2})?', re.IGNORECASE))
                if prices:
                    product["price"] = prices[0].strip()

        # Compare at / Old price
        old_price_el = self.soup.find(["del", "s", "strike"])
        if not old_price_el:
            old_price_el = self.soup.find(class_=re.compile(r'price-compare|compare-price|old-price|was-price', re.IGNORECASE))
        if old_price_el:
            product["old_price"] = old_price_el.get_text(strip=True)

        # Discount calc
        if product["price"] and product["old_price"]:
            def parse_num(t):
                m = re.search(r'\d+(?:\.\d+)?', t.replace(",", ""))
                return float(m.group(0)) if m else None
            p_val = parse_num(product["price"])
            op_val = parse_num(product["old_price"])
            if p_val and op_val and op_val > p_val:
                pct = int(((op_val - p_val) / op_val) * 100)
                product["discount"] = f"{pct}% Off"

        if not product["discount"]:
            disc_el = self.soup.find(class_=re.compile(r'discount|savings|sale-badge', re.IGNORECASE))
            if disc_el:
                product["discount"] = disc_el.get_text(strip=True)

        # Weight
        weight_matches = re.findall(r'(?:weight|wt\.?)\s*:\s*(\d+(?:\.\d+)?\s*(?:kg|g|lbs|oz|ounces))', self.html, re.IGNORECASE)
        if weight_matches:
            product["weight"] = weight_matches[0]

        # Product Variants (swatches/drop-downs)
        selects = self.soup.find_all("select", id=re.compile(r'variant|size|color|option', re.IGNORECASE))
        for select in selects:
            options = [opt.get_text(strip=True) for opt in select.find_all("option") if opt.get_text(strip=True)]
            if len(options) > 1:
                name_attr = select.get("name") or select.get("id") or "option"
                product["variants"].append({"name": name_attr, "options": options})

        # Shipping and Returns Info
        shipping_el = self.soup.find(text=re.compile(r'shipping|delivery|dispatch|ships in', re.IGNORECASE))
        if shipping_el:
            product["shipping_information"] = self._clean_text(shipping_el.parent.get_text(strip=True))[:200]

        support_el = self.soup.find(text=re.compile(r'support|warranty|returns|refund|guarantee', re.IGNORECASE))
        if support_el:
            product["support_information"] = self._clean_text(support_el.parent.get_text(strip=True))[:200]

        # Collect product gallery images
        img_urls = []
        if json_ld_prod and json_ld_prod.get("image"):
            img = json_ld_prod["image"]
            if isinstance(img, list): img_urls.extend(img)
            elif isinstance(img, str): img_urls.append(img)
            
        prod_images_elems = self.soup.find_all("img", class_=re.compile(r'product-image|prod-img|gallery|zoom', re.IGNORECASE))
        for el in prod_images_elems:
            src = el.get("src") or el.get("data-src")
            if src: img_urls.append(src)
            
        if not img_urls:
            # Fallback to images matching product-like names
            for img in self.soup.find_all("img"):
                w = img.get("width")
                h = img.get("height")
                try:
                    if w and h and int(w) > 300 and int(h) > 300:
                        src = img.get("src") or img.get("data-src")
                        if src: img_urls.append(src)
                except ValueError:
                    continue

        resolved_imgs = []
        for url in img_urls:
            abs_url = urljoin(self.url, url)
            if abs_url not in resolved_imgs and not abs_url.startswith("data:"):
                resolved_imgs.append(abs_url)
                
        product["product_images"] = resolved_imgs[:10]
        return product

    def extract_site_map(self) -> Dict[str, Any]:
        """Constructs layout hierarchy of the page divided by block regions."""
        body = self.soup.find("body") or self.soup
        sections = []

        # Header block
        header_el = body.find(["header", "nav"]) or body.find(class_=re.compile(r'header|nav|navbar', re.IGNORECASE))
        if header_el:
            sections.append(self._parse_section("Header/Navigation", header_el))

        # Hero block
        hero_el = body.find(class_=re.compile(r'hero|banner|slider|carousel', re.IGNORECASE))
        if hero_el and hero_el != header_el:
            sections.append(self._parse_section("Hero Banner", hero_el))

        # Sections content blocks
        content_sections = body.find_all(["section", "article"])
        if not content_sections:
            content_sections = body.find_all("div", class_=re.compile(r'section|container|block|row|wrapper', re.IGNORECASE))

        for idx, sec in enumerate(content_sections):
            if sec in [header_el, hero_el]:
                continue
            # Filter nested layouts
            if any(parent in content_sections for parent in sec.parents):
                continue
                
            name = sec.get("id") or sec.get("class")
            if isinstance(name, list) and name:
                name = name[0]
            name = name or f"Block {idx+1}"
            sections.append(self._parse_section(f"Layout: {name}", sec))

        # Footer block
        footer_el = body.find("footer") or body.find(class_=re.compile(r'footer', re.IGNORECASE))
        if footer_el and footer_el != header_el:
            sections.append(self._parse_section("Footer", footer_el))

        return {
            "page_slug": urlparse(self.url).path.strip("/") or "index",
            "url": self.url,
            "title": self.soup.title.string if self.soup.title else "",
            "sections": sections
        }

    # Private helpers
    def _parse_section(self, name: str, element) -> Dict[str, Any]:
        headings = []
        images = []
        links = []
        paragraphs = []

        for tag in element.find_all(["h1", "h2", "h3", "h4", "h5", "h6", "img", "a", "p"]):
            text = tag.get_text(strip=True)
            if tag.name.startswith("h"):
                if text:
                    headings.append({
                        "level": int(tag.name[1]),
                        "text": text,
                        "selector": get_css_selector(tag)
                    })
            elif tag.name == "img":
                src = tag.get("src") or tag.get("data-src")
                if src:
                    images.append({
                        "url": urljoin(self.url, src),
                        "alt": tag.get("alt", "").strip(),
                        "selector": get_css_selector(tag)
                    })
            elif tag.name == "a":
                href = tag.get("href")
                if text and href and not href.startswith("javascript:") and not href.startswith("#"):
                    links.append({
                        "text": text,
                        "href": urljoin(self.url, href),
                        "selector": get_css_selector(tag)
                    })
            elif tag.name == "p":
                if text and len(text) > 15:
                    paragraphs.append({
                        "text": text,
                        "selector": get_css_selector(tag)
                    })

        return {
            "name": name,
            "selector": get_css_selector(element),
            "headings": headings,
            "images": images,
            "links": links,
            "paragraphs": paragraphs
        }

    def _clean_text(self, text: str) -> str:
        return re.sub(r'\s+', ' ', text).strip()

    def _process_node(self, node: Any) -> str:
        if isinstance(node, str):
            return node
        name = node.name
        if not name or name in ["script", "style", "nav", "footer", "header", "iframe", "noscript"]:
            return ""

        children = "".join(self._process_node(c) for c in node.children)
        if name in ["h1", "h2", "h3", "h4", "h5", "h6"]:
            return f"\n\n{'#' * int(name[1])} {self._clean_text(children)}\n\n"
        elif name == "p":
            return f"\n\n{self._clean_text(children)}\n\n"
        elif name in ["b", "strong"]:
            return f" **{self._clean_text(children)}** "
        elif name in ["i", "em"]:
            return f" *{self._clean_text(children)}* "
        elif name == "a":
            href = node.get("href", "")
            if children and href and not href.startswith("javascript:") and not href.startswith("#"):
                return f" [{self._clean_text(children)}]({urljoin(self.url, href)}) "
            return children
        elif name == "li":
            return f"\n* {self._clean_text(children)}"
        elif name in ["ul", "ol"]:
            return f"\n{children}\n"
        elif name == "br":
            return "\n"
        elif name == "hr":
            return "\n\n---\n\n"
        return children

    def _find_key_in_dict(self, obj: Any, key: str) -> Optional[Any]:
        """Recursively walks nested dictionaries to find prop keys."""
        if isinstance(obj, dict):
            if key in obj:
                return obj[key]
            for v in obj.values():
                res = self._find_key_in_dict(v, key)
                if res is not None:
                    return res
        elif isinstance(obj, list):
            for item in obj:
                res = self._find_key_in_dict(item, key)
                if res is not None:
                    return res
        return None

    def _check_json_ld_for_product(self, data: Any) -> bool:
        if isinstance(data, dict):
            t = data.get("@type")
            if t == "Product" or (isinstance(t, list) and "Product" in t):
                return True
            if "@graph" in data:
                return self._check_json_ld_for_product(data["@graph"])
        elif isinstance(data, list):
            return any(self._check_json_ld_for_product(item) for item in data)
        return False

    def _find_product_in_json_ld(self, data: Any) -> Optional[Dict[str, Any]]:
        if isinstance(data, dict):
            t = data.get("@type")
            if t == "Product" or (isinstance(t, list) and "Product" in t):
                return data
            if "@graph" in data:
                return self._find_product_in_json_ld(data["@graph"])
        elif isinstance(data, list):
            for item in data:
                found = self._find_product_in_json_ld(item)
                if found:
                    return found
        return None

    def extract_seo_details(self) -> Dict[str, Any]:
        """Harvests SEO title, descriptions, canonicals, Open Graph, Twitter Cards, and computes a page SEO score."""
        soup = self.soup
        
        # Title
        title = soup.title.string.strip() if soup.title and soup.title.string else ""
        
        # Meta Description
        desc_meta = soup.find("meta", attrs={"name": "description"}) or soup.find("meta", property="og:description")
        description = desc_meta.get("content", "").strip() if desc_meta else ""
        
        # Canonical URL
        canonical_tag = soup.find("link", rel="canonical")
        canonical = canonical_tag.get("href", "").strip() if canonical_tag else ""
        
        # Open Graph
        og = {}
        for prop in ["og:title", "og:type", "og:image", "og:url", "og:site_name", "og:description"]:
            meta = soup.find("meta", property=prop)
            if meta:
                og[prop] = meta.get("content", "").strip()
                
        # Twitter Cards
        twitter = {}
        for name in ["twitter:card", "twitter:title", "twitter:image", "twitter:description", "twitter:site"]:
            meta = soup.find("meta", attrs={"name": name}) or soup.find("meta", property=name)
            if meta:
                twitter[name] = meta.get("content", "").strip()
                
        # Structured Data Check
        ld_json_scripts = soup.find_all("script", type="application/ld+json")
        has_schema = len(ld_json_scripts) > 0
        schemas = []
        for s in ld_json_scripts:
            try:
                data = json.loads(s.string)
                if isinstance(data, dict):
                    schemas.append(data.get("@type") or "UnknownSchema")
                elif isinstance(data, list):
                    for item in data:
                        if isinstance(item, dict):
                            schemas.append(item.get("@type") or "UnknownSchema")
            except Exception:
                pass
                
        # Missing Alt Text Count
        images = soup.find_all("img")
        total_images = len(images)
        missing_alts = 0
        for img in images:
            src = img.get("src") or img.get("data-src")
            if not src or src.startswith("data:"):
                continue
            alt = img.get("alt", "").strip()
            if not alt:
                missing_alts += 1
                
        # Calculate SEO Score (out of 100)
        score = 100
        reasons = []
        if not title:
            score -= 15
            reasons.append("Missing <title> tag")
        elif len(title) < 30 or len(title) > 60:
            score -= 5
            reasons.append("Title length is suboptimal (should be 30-60 chars)")
            
        if not description:
            score -= 20
            reasons.append("Missing meta description")
        elif len(description) < 120 or len(description) > 160:
            score -= 5
            reasons.append("Meta description length is suboptimal (should be 120-160 chars)")
            
        if not canonical:
            score -= 10
            reasons.append("Missing canonical link")
            
        if not og:
            score -= 10
            reasons.append("Missing Open Graph metadata")
            
        if not twitter:
            score -= 5
            reasons.append("Missing Twitter Cards metadata")
            
        if not has_schema:
            score -= 10
            reasons.append("Missing structured JSON-LD data")
            
        if total_images > 0 and missing_alts > 0:
            pct_missing = (missing_alts / total_images) * 100
            if pct_missing > 20:
                score -= 15
                reasons.append(f"High percentage of missing image alt texts ({missing_alts} of {total_images} missing)")
            else:
                score -= 5
                reasons.append(f"Some image alt texts are missing ({missing_alts} missing)")
                
        score = max(10, score)
        
        return {
            "title": title,
            "description": description,
            "canonical": canonical,
            "open_graph": og,
            "twitter_cards": twitter,
            "has_structured_data": has_schema,
            "structured_data_schemas": list(set(schemas)),
            "total_images": total_images,
            "missing_alt_count": missing_alts,
            "seo_score": score,
            "issues": reasons
        }
