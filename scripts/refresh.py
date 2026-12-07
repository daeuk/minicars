"""Build a fresh snapshot from publicly listed Korean retailer offers."""
import html
import json
import re
import subprocess
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import quote, urljoin, urlsplit

ROOT = Path(__file__).resolve().parents[1] / "public"
SOURCES = [
    ("MINI GT", "다캐64", "https://dacae64.shop", "미니지티", r"미니\s*(지티|gt)|mini\s*gt"),
    ("MINI GT", "카라운드몰", "https://caroundmall.co.kr", "미니지티", r"미니\s*(지티|gt)|mini\s*gt"),
    ("MINI GT", "오토모듬", "https://automodeum.com", "미니지티", r"미니\s*(지티|gt)|mini\s*gt"),
    ("POP RACE", "카자몰", "https://cazamall.co.kr", "팝레이스", r"팝\s*레이스|pop\s*race"),
    ("Hot Wheels", "디디토이", "https://ddtoy.co.kr", "핫휠", r"핫\s*휠|hot\s*wheels"),
]
# Retailer product numbers for collector editions shared by the user.
WATCH = {
    "카라운드몰": ["11860", "11861"],
    "오토모듬": ["77144", "77140"],
}
RULES = [
    ("RLC", r"\bRLC\b|레드\s*라인\s*클럽"),
    ("프리미엄", r"프리미엄|premium|카\s*컬[처쳐]|블러바드"),
    ("실버", r"실버\s*시리즈|silver series"),
    ("메인라인", r"메인라인|베이직"),
    ("Kaido House", r"kaido\s*house|카이도\s*하우스"),
]
RARE = [("STH", r"슈퍼\s*(트레[져저]|티)\s*헌트|\bSTH\b|슈티"),
        ("TH", r"트레[져저]\s*헌트|티헌트|\bTH\b"),
        ("체이스", r"체이스|\bchase\b")]


def fetch(url):
    parts = urlsplit(url)
    if parts.scheme != "https":
        raise ValueError("HTTPS required")
    escaped = parts._replace(path=quote(parts.path, safe="/%:@")).geturl()
    return subprocess.check_output(["curl", "-fsSL", "--proto", "=https", "--proto-redir", "=https",
                                    "--max-time", "22", "--max-filesize", "10000000", escaped])


def tag(name, rules):
    return next((label for label, pattern in rules if re.search(pattern, name, re.I)), None)


def product(raw):
    for block in re.findall(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', raw, re.S | re.I):
        try:
            obj = json.loads(block)
        except ValueError:
            continue
        for node in obj if isinstance(obj, list) else [obj]:
            if isinstance(node, dict) and node.get("@type") == "Product":
                return node
    return {}


def collect(source, result):
    brand, shop, base, keyword, pattern = source
    seen = set()
    for page in range(1, 4):
        listing = fetch(f"{base}/product/search.html?keyword={quote(keyword)}&page={page}").decode("utf8", "replace")
        ids = list(dict.fromkeys(re.findall(r'anchorBoxId_(\d+)', listing)))
        if page == 1 and not ids and brand == "POP RACE":
            # The retailer also publishes stable detail pages for these models.
            ids = ["152761", "152760", "153034", "91432"]
        if page == 1:
            ids = list(dict.fromkeys(WATCH.get(shop, []) + ids))
        fresh = [i for i in ids if i not in seen]
        if not fresh:
            if page == 1 and not re.search("검색결과가 없습니다|검색 결과가 없습니다", listing):
                raise ValueError("상품 목록 확인 실패")
            break
        seen.update(fresh)
        for item in fresh:
            time.sleep(.35)
            url = f"{base}/product/detail.html?product_no={item}"
            raw = fetch(url).decode("utf8", "replace")
            node = product(raw)
            name = html.unescape(node.get("name", "")).strip()
            if not name:
                raise ValueError("상품 정보 확인 실패")
            offer = node.get("offers", {})
            if not re.search(pattern, name, re.I) or re.search(r"예약|입고\s*예정|pre.?order|구매대행|랜덤\s*박스", name, re.I):
                continue
            if not isinstance(offer, dict) or offer.get("availability", "").split("/")[-1] != "InStock":
                continue
            if offer.get("priceCurrency") != "KRW" or not str(offer.get("price", "")).isdigit() or int(offer["price"]) <= 0:
                continue
            photo = node.get("image")
            if isinstance(photo, list):
                photo = next(iter(photo), "")
            if not isinstance(photo, str) or not photo:
                continue
            data = fetch(urljoin(base, photo))
            ext = "jpg" if data.startswith(b"\xff\xd8\xff") else "png" if data.startswith(b"\x89PNG") else "webp" if data[8:12] == b"WEBP" else None
            if not ext:
                continue
            path = f"photos/{urlsplit(base).hostname.split('.')[0]}-{item}.{ext}"
            (ROOT / path).write_bytes(data)
            result.append(dict(brand=brand, shop=shop, name=name, price=int(offer["price"]), image=path,
                               url=url, line=tag(name, RULES) or "라인 미표기", rare=tag(name, RARE),
                               checked=datetime.now(timezone.utc).isoformat()))


def main():
    (ROOT / "photos").mkdir(exist_ok=True, parents=True)
    items, issues = [], []
    for source in SOURCES:
        try:
            collect(source, items)
        except (subprocess.CalledProcessError, ValueError) as error:
            print(source[1], str(error), flush=True)
            issues.append(source[1])
    payload = dict(updated=datetime.now(timezone.utc).isoformat(), shops=[s[1] for s in SOURCES], issues=issues, items=items)
    target = ROOT / "inventory.json"
    temp = target.with_suffix(".tmp")
    temp.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf8")
    temp.replace(target)
    paths = {item["image"] for item in items}
    for path in (ROOT / "photos").glob("*"):
        if str(path.relative_to(ROOT)) not in paths:
            path.unlink()
    print("Verified", {s[0]: sum(i["brand"] == s[0] for i in items) for s in SOURCES}, flush=True)


if __name__ == "__main__":
    main()
