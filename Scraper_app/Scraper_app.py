"""
🕷️ Universal Web Scraper — Flask Backend
চালু করুন: python scraper_app.py
তারপর ব্রাউজারে যান: http://localhost:5000
"""

from flask import Flask, request, jsonify, send_from_directory
import requests
from bs4 import BeautifulSoup
import pandas as pd
import json, time, re, socket, os
from urllib.parse import urljoin, urlparse
from concurrent.futures import ThreadPoolExecutor, as_completed

app = Flask(__name__, static_folder=".", static_url_path="")

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
}

# ── helpers ────────────────────────────────────────────────────────────────────

def normalize_url(raw: str) -> str:
    raw = raw.strip()
    if not raw.startswith(("http://", "https://")):
        raw = "https://" + raw
    return raw


def fetch_soup(url: str, timeout: int = 12):
    try:
        r = requests.get(url, headers=HEADERS, timeout=timeout, allow_redirects=True)
        r.raise_for_status()
        return BeautifulSoup(r.text, "lxml"), r
    except requests.RequestException as e:
        return None, str(e)


def rating_word_to_num(word: str) -> int:
    return {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5}.get(word.lower(), 0)


# ── port scanner ───────────────────────────────────────────────────────────────

COMMON_PORTS = {
    21: "FTP", 22: "SSH", 23: "Telnet", 25: "SMTP", 53: "DNS",
    80: "HTTP", 110: "POP3", 143: "IMAP", 443: "HTTPS", 465: "SMTPS",
    587: "SMTP/TLS", 993: "IMAPS", 995: "POP3S", 3306: "MySQL",
    3389: "RDP", 5432: "PostgreSQL", 6379: "Redis", 8080: "HTTP-Alt",
    8443: "HTTPS-Alt", 27017: "MongoDB",
}


def scan_port(host: str, port: int, timeout: float = 1.0) -> dict:
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return {"port": port, "service": COMMON_PORTS.get(port, "Unknown"), "status": "open"}
    except (socket.timeout, ConnectionRefusedError, OSError):
        return {"port": port, "service": COMMON_PORTS.get(port, "Unknown"), "status": "closed"}


# ══════════════════════════════════════════════════════════════════════════════
# API ROUTES
# ══════════════════════════════════════════════════════════════════════════════

@app.after_request
def add_cors(response):
    response.headers["Access-Control-Allow-Origin"] = "*"
    response.headers["Access-Control-Allow-Headers"] = "Content-Type"
    response.headers["Access-Control-Allow-Methods"] = "GET,POST,OPTIONS"
    return response

@app.route("/")
def index():
    return send_from_directory(".", "scraper_ui.html")


# ── 1. সাধারণ পেজ তথ্য ─────────────────────────────────────────────────────
@app.route("/api/page-info", methods=["POST"])
def page_info():
    data = request.get_json()
    url = normalize_url(data.get("url", ""))
    soup, resp = fetch_soup(url)
    if soup is None:
        return jsonify({"error": str(resp)}), 400

    # মেটা
    meta = {}
    meta["title"] = soup.title.string.strip() if soup.title else ""
    for tag in soup.find_all("meta"):
        name = tag.get("name") or tag.get("property")
        content = tag.get("content")
        if name and content:
            meta[name] = content

    # h ট্যাগ
    headings = {}
    for level in range(1, 7):
        items = [h.get_text(strip=True) for h in soup.find_all(f"h{level}")]
        if items:
            headings[f"h{level}"] = items

    # স্ট্যাটাস
    status_code = resp.status_code if hasattr(resp, "status_code") else "N/A"
    content_type = resp.headers.get("Content-Type", "") if hasattr(resp, "headers") else ""

    return jsonify({
        "url": url,
        "status_code": status_code,
        "content_type": content_type,
        "meta": meta,
        "headings": headings,
        "word_count": len(soup.get_text().split()),
        "tag_count": len(soup.find_all()),
    })


# ── 2. লিঙ্ক স্ক্র্যাপ ─────────────────────────────────────────────────────
@app.route("/api/links", methods=["POST"])
def scrape_links():
    data = request.get_json()
    url = normalize_url(data.get("url", ""))
    filter_domain = data.get("filter_domain", True)
    soup, resp = fetch_soup(url)
    if soup is None:
        return jsonify({"error": str(resp)}), 400

    base_domain = urlparse(url).netloc
    links = []
    seen = set()
    for a in soup.find_all("a", href=True):
        full = urljoin(url, a["href"])
        if full in seen:
            continue
        seen.add(full)
        if filter_domain and urlparse(full).netloc != base_domain:
            continue
        links.append({"text": a.get_text(strip=True)[:80], "url": full})

    return jsonify({"count": len(links), "links": links})


# ── 3. ইমেজ স্ক্র্যাপ ──────────────────────────────────────────────────────
@app.route("/api/images", methods=["POST"])
def scrape_images():
    data = request.get_json()
    url = normalize_url(data.get("url", ""))
    soup, resp = fetch_soup(url)
    if soup is None:
        return jsonify({"error": str(resp)}), 400

    images = []
    for img in soup.find_all("img"):
        src = img.get("src") or img.get("data-src") or img.get("data-lazy-src")
        if src:
            images.append({
                "src": urljoin(url, src),
                "alt": img.get("alt", ""),
                "width": img.get("width", ""),
                "height": img.get("height", ""),
            })

    return jsonify({"count": len(images), "images": images})


# ── 4. কাস্টম CSS সিলেক্টর ─────────────────────────────────────────────────
@app.route("/api/custom", methods=["POST"])
def scrape_custom():
    data = request.get_json()
    url = normalize_url(data.get("url", ""))
    rules = data.get("rules", {})   # {"key": "css_selector"}
    soup, resp = fetch_soup(url)
    if soup is None:
        return jsonify({"error": str(resp)}), 400

    result = {}
    for key, selector in rules.items():
        try:
            result[key] = [el.get_text(strip=True) for el in soup.select(selector)]
        except Exception as e:
            result[key] = [f"ERROR: {e}"]

    return jsonify(result)


# ── 5. HTML টেবিল স্ক্র্যাপ ─────────────────────────────────────────────────
@app.route("/api/tables", methods=["POST"])
def scrape_tables():
    data = request.get_json()
    url = normalize_url(data.get("url", ""))
    soup, resp = fetch_soup(url)
    if soup is None:
        return jsonify({"error": str(resp)}), 400

    tables_out = []
    for idx, table in enumerate(soup.find_all("table")):
        headers = [th.get_text(strip=True) for th in table.find_all("th")]
        rows = []
        for tr in table.find_all("tr"):
            cells = [td.get_text(strip=True) for td in tr.find_all("td")]
            if cells:
                rows.append(cells)
        tables_out.append({"index": idx, "headers": headers, "rows": rows[:50]})

    return jsonify({"count": len(tables_out), "tables": tables_out})


# ── 6. পোর্ট স্ক্যান ────────────────────────────────────────────────────────
@app.route("/api/port-scan", methods=["POST"])
def port_scan():
    data = request.get_json()
    raw = data.get("url", "")
    host = urlparse(normalize_url(raw)).netloc.split(":")[0]
    ports_req = data.get("ports", list(COMMON_PORTS.keys()))

    results = []
    with ThreadPoolExecutor(max_workers=50) as ex:
        futures = {ex.submit(scan_port, host, p): p for p in ports_req}
        for fut in as_completed(futures):
            results.append(fut.result())

    results.sort(key=lambda x: x["port"])
    open_ports = [r for r in results if r["status"] == "open"]
    return jsonify({"host": host, "open_count": len(open_ports),
                    "open_ports": open_ports, "all_results": results})


# ── 7. টেক্সট / কীওয়ার্ড বিশ্লেষণ ─────────────────────────────────────────
@app.route("/api/text-analysis", methods=["POST"])
def text_analysis():
    data = request.get_json()
    url = normalize_url(data.get("url", ""))
    soup, resp = fetch_soup(url)
    if soup is None:
        return jsonify({"error": str(resp)}), 400

    # স্ক্রিপ্ট ও স্টাইল সরাও
    for tag in soup(["script", "style", "nav", "footer"]):
        tag.decompose()

    raw_text = soup.get_text(separator=" ")
    words = re.findall(r"\b[a-zA-Z]{3,}\b", raw_text.lower())
    stop = {"the","and","for","are","but","not","you","all","any","can","her",
            "was","one","our","out","day","get","has","him","his","how","its",
            "may","new","now","old","see","two","who","boy","did","its","let",
            "put","say","she","too","use","with","that","this","from","have",
            "been","they","will","what","when","which","your","more","also"}
    freq = {}
    for w in words:
        if w not in stop:
            freq[w] = freq.get(w, 0) + 1
    top_keywords = sorted(freq.items(), key=lambda x: x[1], reverse=True)[:20]

    return jsonify({
        "word_count": len(words),
        "unique_words": len(freq),
        "top_keywords": [{"word": w, "count": c} for w, c in top_keywords],
        "text_preview": raw_text[:500].strip(),
    })


# ── 8. সকল ফিচার একসাথে (Full Audit) ───────────────────────────────────────
@app.route("/api/full-audit", methods=["POST"])
def full_audit():
    data = request.get_json()
    url = normalize_url(data.get("url", ""))
    soup, resp = fetch_soup(url)
    if soup is None:
        return jsonify({"error": str(resp)}), 400

    # মেটা
    meta = {}
    if soup.title:
        meta["title"] = soup.title.string.strip()
    for tag in soup.find_all("meta"):
        name = tag.get("name") or tag.get("property")
        content = tag.get("content")
        if name and content:
            meta[name] = content

    # লিঙ্ক গণনা
    all_links = soup.find_all("a", href=True)
    internal = sum(1 for a in all_links
                   if urlparse(urljoin(url, a["href"])).netloc == urlparse(url).netloc)

    # ইমেজ
    images = soup.find_all("img")
    img_no_alt = sum(1 for i in images if not i.get("alt"))

    # টেক্সট
    for tag in soup(["script","style"]):
        tag.decompose()
    text = soup.get_text()

    # স্ক্রিপ্ট/স্টাইল
    scripts = len(soup.find_all("script"))
    stylesheets = len(soup.find_all("link", rel=lambda r: r and "stylesheet" in r))

    return jsonify({
        "url": url,
        "status_code": resp.status_code if hasattr(resp,"status_code") else "N/A",
        "meta": meta,
        "links": {"total": len(all_links), "internal": internal,
                  "external": len(all_links) - internal},
        "images": {"total": len(images), "missing_alt": img_no_alt},
        "text": {"word_count": len(text.split()), "char_count": len(text)},
        "assets": {"scripts": scripts, "stylesheets": stylesheets},
        "headings": {f"h{i}": len(soup.find_all(f"h{i}")) for i in range(1, 7)},
        "forms": len(soup.find_all("form")),
        "tables": len(soup.find_all("table")),
        "iframes": len(soup.find_all("iframe")),
    })


# ── 9. Robots.txt ও Sitemap ─────────────────────────────────────────────────
@app.route("/api/robots", methods=["POST"])
def check_robots():
    data = request.get_json()
    url = normalize_url(data.get("url", ""))
    base = f"{urlparse(url).scheme}://{urlparse(url).netloc}"

    out = {}
    for path in ["/robots.txt", "/sitemap.xml", "/sitemap_index.xml"]:
        try:
            r = requests.get(base + path, headers=HEADERS, timeout=8)
            out[path] = {"status": r.status_code,
                         "content": r.text[:800] if r.ok else "Not found"}
        except Exception as e:
            out[path] = {"status": "error", "content": str(e)}

    return jsonify(out)


if __name__ == "__main__":
    print("=" * 55)
    print("🕷️  Web Scraper API চালু হচ্ছে...")
    print("   ব্রাউজারে যান → http://localhost:5000")
    print("=" * 55)
    app.run(host="0.0.0.0", port=5000, debug=False)