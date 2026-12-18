#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""刷新 AI 会员比价数据：抓取 10 个比价来源的公开报价，清洗去重后重写 data/listings.json。

只用 Python 标准库。单源抓取失败或结果太少时，保留该源在旧 listings.json 里的数据。
用法：
    python3 scripts/refresh.py              # 全量刷新并写回 data/listings.json
    python3 scripts/refresh.py --dry-run    # 只抓取并报告，不写默认文件
    python3 scripts/refresh.py --source AI价网 --limit-pages 20
"""
import argparse, concurrent.futures, gzip, html as htmlmod, http.client, json, os, re, shutil, subprocess, sys, time, urllib.request
from datetime import datetime, timezone
from urllib.parse import urljoin, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_OUT = os.path.join(ROOT, "data", "listings.json")
UA = {"User-Agent": "Mozilla/5.0 (compatible; ai-price-website-refresh/1.0)", "Accept-Encoding": "gzip"}

SOURCES = [
    {"name": "AI价网", "base": "https://aiprice.club", "index": ["/"], "link": r"^/market/category/[\w-]+$"},
    {"name": "卡网大全", "base": "https://cardnav.xyz", "index": ["/"], "link": r"^/market/category/[\w-]+$"},
    {"name": "别买贵", "base": "https://aiapiprice.com", "index": ["/channels", "/"], "link": r"^/(?!channels|platforms|official|api|guides|wholesale|anti-fraud|assets)[a-z0-9][a-z0-9-]{2,}$"},
    {"name": "PriceAI", "base": "https://priceai.cc", "index": ["/channels"], "link": r"^/products/[\w-]+$"},
    {"name": "BiWu.Ai", "base": "https://biwu.ai", "index": ["/channels?stock=available"], "link": r"^/products/[\w-]+$"},
    {"name": "AIFeeRadar", "base": "https://aifeeradar.com", "index": ["/channels?stock=available"], "link": r"^/products/[\w-]+$"},
    {"name": "AI Price Memory", "base": "https://ai.pricememo.cn", "index": ["/products", "/"], "link": r"^/products/[\w-]+$"},
    {"name": "全渠搜", "base": "https://quanqusou.com", "index": ["/?view=channels", "/"], "link": r"^/\?view=[\w-]+$"},
    {"name": "AIradar", "base": "https://airadar.vip", "index": ["/"], "link": r"^/prices/[\w-]+$", "internal_buy": r"^/product\?"},
    {"name": "知途拾价", "base": "https://price.yufu.pub", "index": ["/"], "link": r"^/products/\d+/features/[\w-]+$"},
]
SKIP_HOSTS = ("t.me", "github.com", "x.com", "twitter.com", "help.openai.com", "youtube.com", "discord.gg")
PLATFORM_BY_HOST = [("wzyp.cn", "链动小铺"), ("16688", "16688"), ("catfk.com", "云猫寄售"), ("ldxp", "链动小铺")]

# (关键词正则, category, categoryLabel) —— 按顺序匹配标题+页面 slug
CLASSIFY = [
    (r"学生|sheerid", "student-verification", "学生认证"),
    (r"gemini.*ultra|ultra.*gemini|谷歌.*ultra", "gemini-ultra", "Gemini Ultra"),
    (r"gemini.*pro|谷歌.*pro|google ai pro", "gemini-pro", "Gemini Pro"),
    (r"gemini.*plus|google ai plus", "gemini-plus", "Gemini Plus"),
    (r"gemini|谷歌|google ai|antigravity|反重力", "gemini-other", "Gemini 其他"),
    (r"claude.*max.*20|opus.*20x", "claude-max-20x", "Claude Max 20x"),
    (r"claude.*max.*5", "claude-max-5x", "Claude Max 5x"),
    (r"claude.*max", "claude-max", "Claude Max"),
    (r"claude.*pro|克劳德.*pro", "claude-pro", "Claude Pro"),
    (r"claude|克劳德", "claude-other", "Claude 其他"),
    (r"codex", "codex", "Codex"),
    (r"chatgpt.*pro|gpt.*pro", "gpt-pro", "GPT Pro"),
    (r"chatgpt.*plus|gpt.*plus|plus.*直充|plus.*代充", "gpt-plus", "GPT Plus"),
    (r"chatgpt.*team|gpt.*team|team.*母号", "gpt-team", "GPT Team"),
    (r"chatgpt.*go|gpt.*go", "gpt-go", "GPT Go"),
    (r"chatgpt|gpt|openai", "gpt-free", "GPT Free"),
    (r"grok.*ultra|supergrok.*heavy", "grok-ultra", "Grok Ultra"),
    (r"grok.*super|supergrok", "grok-super", "Grok Super"),
    (r"grok.*premium|x premium", "grok-premium", "Grok Premium"),
    (r"grok", "grok-plus", "Grok Plus"),
    (r"cursor", "cursor", "Cursor"),
    (r"接码|短信验证|手机验证|kyc", "phone-verification", "接码"),
    (r"虚拟卡|vcc|visa|mastercard|万事达", "vcc", "虚拟卡"),
    (r"中转|api.*额度|relay", "api-gateway", "中转站"),
    (r"gmail|谷歌邮箱", "gmail", "Gmail"),
    (r"outlook|hotmail|微软邮箱", "outlook", "Outlook"),
    (r"icloud", "icloud", "iCloud 邮箱"),
    (r"邮箱|mail", "email-other", "其他邮箱"),
]
PAID_LABELS = ("Plus", "Pro", "Max", "Ultra", "Premium", "Super", "Team")

def fetch(url, timeout=30):
    """优先 urllib；失败或疑似截断且系统有 curl 时用 curl 兜底（均为标准环境工具）。"""
    try:
        req = urllib.request.Request(url, headers=UA)
        with urllib.request.urlopen(req, timeout=timeout) as r:
            try:
                body = r.read()
            except http.client.IncompleteRead as e:
                body = e.partial
            if r.headers.get("Content-Encoding") == "gzip" and body[:2] == b"\x1f\x8b":
                body = gzip.decompress(body)
        text = body.decode("utf-8", "ignore")
        if len(text) > 3000:
            return text
        raise IOError(f"response too short ({len(text)} chars)")
    except Exception:
        if not shutil.which("curl"):
            raise
        out = subprocess.run(["curl", "-sL", "-m", str(timeout), "-A", UA["User-Agent"], url],
                             capture_output=True, timeout=timeout + 10)
        text = out.stdout.decode("utf-8", "ignore")
        if len(text) <= 3000:
            raise IOError(f"curl response too short ({len(text)} chars)")
        return text

def strip_tags(s):
    s = re.sub(r"<script[\s\S]*?</script>|<style[\s\S]*?</style>", " ", s)
    s = re.sub(r"<[^>]+>", " ", s)
    return re.sub(r"\s+", " ", htmlmod.unescape(s)).strip()

def classify(text):
    t = text.lower()
    for pat, cat, label in CLASSIFY:
        if re.search(pat, t):
            return cat, label
    return "other-product", "其他商品"

PRICE_RE = re.compile(r"(?:[¥￥]\s*([\d,]+(?:\.\d+)?)|([\d,]+(?:\.\d+)?)\s*CNY)")

def _clean_text(t):
    t = re.sub(r'[^\s]*="[^"]*"', " ", t)          # 去掉残留的 HTML 属性片段
    t = re.sub(r"<[^>]*>?", " ", t)
    return re.sub(r"\s+", " ", t).strip(" ·|\"'")

def _row_to_listing(chunk, page_url, source_name, own_host, internal_buy=None):
    hrefs = [htmlmod.unescape(h) for h in re.findall(r'href="([^"]+)"', chunk)]
    url = None
    for h in hrefs:
        if h.startswith("http"):
            host = urlparse(h).netloc.lower()
            if host and own_host not in host and not any(x in host for x in SKIP_HOSTS):
                url = h; break
        elif internal_buy and re.match(internal_buy, h):
            url = urljoin(page_url, h); break
    if not url:
        return None
    text = _clean_text(strip_tags(chunk))
    prices = [float((a or b).replace(",", "")) for a, b in PRICE_RE.findall(text)]
    if not prices:
        return None
    price = prices[0]
    anchor = re.search(r'href="' + re.escape(url.replace("&", "&amp;")) + r'"[^>]*>([\s\S]{0,2500}?)</a>', chunk) \
        or re.search(r'href="[^"]+"[^>]*>([\s\S]{0,2500}?)</a>', chunk)
    title = _clean_text(strip_tags(anchor.group(1))) if anchor else ""
    if len(title) < 8 or re.search(r"购买|查看|详情|前往|去店", title):
        segs = [seg.strip(" ·|") for seg in PRICE_RE.split(text)[0].split("·")]
        segs = [seg for seg in segs if len(seg) >= 10]
        title = max(segs, key=len)[:140] if segs else title
    title = _clean_text(title)[:140]
    if len(title) < 4:
        return None
    stock_m = re.search(r"库存\s*[:：]?\s*(\d+)", text)
    stock = int(stock_m.group(1)) if stock_m else None
    in_stock = not re.search(r"缺货|售罄|已售完", text) and stock != 0
    shop_m = re.search(r"店铺\s*[:：]\s*([^\s·|]{2,24})", text)
    host = urlparse(url).netloc.lower()
    shop = shop_m.group(1) if shop_m else host
    platform = next((p for h, p in PLATFORM_BY_HOST if h in host), "自建站")
    terms = next((t for t in ("成品号", "代充", "卡密", "车位", "拼车") if t in title), "")
    cat, label = classify(title + " " + urlparse(page_url).path.replace("-", " "))
    return {
        "buyUrl": url, "category": cat, "categoryLabel": label, "inStock": in_stock,
        "observedAt": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "platform": platform, "price": price, "shop": shop, "source": source_name,
        "sourceCount": 1, "stock": stock, "terms": terms, "title": title,
    }

def extract(page_html, page_url, source_name, own_host, internal_buy=None):
    """按表格行 / 列表项切分商品卡片，提取带购买外链的报价；切不到时退回窗口法。"""
    rows, seen = [], set()
    chunks = re.split(r"<tr[ >]|<li[ >]", page_html)
    if len(chunks) < 5:
        chunks = [page_html[max(0, m.start() - 2600): m.end() + 900]
                  for m in re.finditer(r'href="https?://[^"]+"', page_html)]
    for chunk in chunks:
        r = _row_to_listing(chunk, page_url, source_name, own_host, internal_buy)
        if r and r["buyUrl"] not in seen:
            seen.add(r["buyUrl"]); rows.append(r)
    return rows

def scrape_source(cfg, limit_pages):
    own_host = urlparse(cfg["base"]).netloc
    pages, rows = [], []
    for path in cfg["index"]:
        url = cfg["base"] + path
        page = fetch(url)
        rows += extract(page, url, cfg["name"], own_host, cfg.get("internal_buy"))
        for href in re.findall(r'href="([^"#]+)"', page):
            href = htmlmod.unescape(href)
            if re.match(cfg["link"], href) and href not in pages:
                pages.append(href)
    pages = pages[:limit_pages]
    def one(path):
        url = urljoin(cfg["base"], path)
        try:
            return extract(fetch(url), url, cfg["name"], own_host, cfg.get("internal_buy"))
        except Exception:
            return []
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for got in ex.map(one, pages):
            rows += got
    # 同源按购买链接去重，保留最低价
    best = {}
    for r in rows:
        if r["buyUrl"] not in best or r["price"] < best[r["buyUrl"]]["price"]:
            best[r["buyUrl"]] = r
    return list(best.values()), len(pages)

def clean(rows):
    out = []
    for r in rows:
        if r["price"] <= 0.01:
            continue  # ¥0.01 类诱饵价
        if r["price"] < 1 and any(p in r["categoryLabel"] for p in PAID_LABELS):
            continue  # 付费套餐低于 ¥1 基本是引流价
        if re.search(r"乞讨|赞助|图片兑换码", r["title"]):
            continue
        out.append(r)
    return out

def main():
    ap = argparse.ArgumentParser(description="刷新 AI 会员比价数据")
    ap.add_argument("--out", default=DEFAULT_OUT, help="输出 listings.json 路径")
    ap.add_argument("--source", help="只刷新指定来源（名称）")
    ap.add_argument("--limit-pages", type=int, default=50, help="每源最多抓取的商品页数")
    ap.add_argument("--dry-run", action="store_true", help="只报告结果，不写默认文件（给了 --out 仍会写到该路径）")
    args = ap.parse_args()

    old = {"sources": [], "listings": []}
    if os.path.exists(DEFAULT_OUT):
        with open(DEFAULT_OUT, encoding="utf-8") as f:
            old = json.load(f)
    old_by_source = {}
    for r in old.get("listings", []):
        old_by_source.setdefault(r["source"], []).append(r)

    now = datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")
    all_rows, source_meta, report = [], [], []
    for cfg in SOURCES:
        name = cfg["name"]
        if args.source and name != args.source:
            rows = old_by_source.get(name, [])
            all_rows += rows
            meta = next((s for s in old.get("sources", []) if s["name"] == name), None)
            if meta:
                source_meta.append(meta)
            continue
        t0 = time.time()
        try:
            rows, npages = scrape_source(cfg, args.limit_pages)
            rows = clean(rows)
            if len(rows) < 20:
                raise IOError(f"only {len(rows)} listings extracted")
            status = f"OK {len(rows)} 条（抓 {npages} 个商品页，{time.time()-t0:.0f}s）"
            fetched_at = now
        except Exception as e:
            rows = old_by_source.get(name, [])
            status = f"FAIL {e}；保留旧数据 {len(rows)} 条"
            meta = next((s for s in old.get("sources", []) if s["name"] == name), None)
            fetched_at = meta["fetchedAt"] if meta else now
        report.append(f"{name}: {status}")
        all_rows += rows
        source_meta.append({"name": name, "url": cfg["base"], "count": len(rows),
                            "shops": len({r['shop'] for r in rows}), "fetchedAt": fetched_at, "error": None})

    # 跨源去重：同一购买链接只保留最低价，并统计同款来源数
    best = {}
    for r in all_rows:
        k = r["buyUrl"]
        if k not in best or r["price"] < best[k]["price"]:
            best[k] = r
    listings = list(best.values())
    groups = {}
    for r in all_rows:
        groups.setdefault((r["shop"], r["title"], r["price"]), set()).add(r["source"])
    for r in listings:
        r["sourceCount"] = len(groups.get((r["shop"], r["title"], r["price"]), {r["source"]}))
    listings.sort(key=lambda r: r["price"])
    for meta in source_meta:
        meta["count"] = sum(1 for r in listings if r["source"] == meta["name"])
        meta["shops"] = len({r["shop"] for r in listings if r["source"] == meta["name"]})

    print("\n".join(report))
    print(f"合计：去重后 {len(listings)} 条，{len(source_meta)} 个来源，更新时间 {now}")
    if args.dry_run and args.out == DEFAULT_OUT:
        print("dry-run：未写入", DEFAULT_OUT)
        return
    os.makedirs(os.path.dirname(os.path.abspath(args.out)), exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump({"updatedAt": now, "sources": source_meta, "listings": listings}, f,
                  ensure_ascii=False, separators=(",", ":"))
    print("已写入", args.out)

if __name__ == "__main__":
    main()
