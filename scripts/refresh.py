"""Build a fresh snapshot from publicly listed Korean retailer offers."""
import more_shops
import html
import json
import re
import shutil
import tempfile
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
    ("POP RACE", "손오공몰", "https://50mall.co.kr", "팝레이스", r"팝\s*레이스|pop\s*race"),
    ("POP RACE", "카자몰", "https://cazamall.co.kr", "팝레이스", r"팝\s*레이스|pop\s*race"),
    ("Hot Wheels", "디디토이", "https://ddtoy.co.kr", "핫휠", r"핫\s*휠|hot\s*wheels"),
    ("Hot Wheels", "토이멀티샵", "https://toymshop.com", "핫휠", r"핫\s*휠|hot\s*wheels"),
    ("Hot Wheels", "토이마루", "https://toymaru.com", "핫휠", r"핫\s*휠|hot\s*wheels"),
]
# Retailer product numbers for collector editions shared by the user.
WATCH = {
    "카라운드몰": ["11860", "11861"],
    "오토모듬": ["77144", "77140"],
}
RULES = [
    ("RLC", r"\bRLC\b|레드\s*라인\s*클럽"),
    ("프리미엄", r"프리미엄|premium|카\s*컬[처쳐]|블러바드|boulevard"),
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


def collect(source, result, sold_out):
    brand, shop, base, keyword, pattern = source
    seen = set()
    for page in range(1, 4):
        url = (f"{base}/product/list.html?cate_no=958&page={page}" if shop == "손오공몰"
               else f"{base}/product/search.html?keyword={quote(keyword)}&page={page}")
        listing = fetch(url).decode("utf8", "replace")
        ids = list(dict.fromkeys(re.findall(r'anchorBoxId_(\d+)', listing)))
        if page == 1 and shop == "카자몰":
            # The retailer also publishes stable detail pages for these models.
            ids = list(dict.fromkeys(ids + ["152761", "152760", "153034", "91432"]))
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
            name = re.sub(r"<br\s*/?>", " ", html.unescape(node.get("name", "")), flags=re.I).strip()
            if not name:
                raise ValueError("상품 정보 확인 실패")
            offer = node.get("offers", {})
            if not re.search(pattern, name, re.I) or re.search(r"예약|입고\s*예정|pre.?order|구매대행|랜덤\s*박스", name, re.I):
                continue
            if isinstance(offer, dict) and offer.get("availability", "").endswith("/OutOfStock"):
                sold_out[url] = shop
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



def hot_wheels_line(name):
    if re.search(r"실버", name):
        return "실버"
    if re.search(r"프리미엄|카\s*컬[처쳐]|블[러루]바드|팀\s*트랜스포트|불러바드", name):
        return "프리미엄"
    if re.search("메인라인|원카", name):
        return "메인라인"
    return None


def confirmed_offer(shop, code, url, name, line, price, image, delivery, brand="Hot Wheels"):
    if not price or not image.startswith("https://") or not line:
        return None
    data = fetch(image)
    if data.startswith(b"\xff\xd8\xff"):
        ext = "jpg"
    elif data.startswith(b"\x89PNG"):
        ext = "png"
    elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        ext = "webp"
    else:
        return None
    path = f"photos/{urlsplit(url).hostname.split('.')[1]}-{code}.{ext}"
    (ROOT / path).write_bytes(data)
    return dict(brand=brand, shop=shop, name=name, price=int(price), image=path,
                url=url, line=line, rare=tag(name, RARE), delivery=delivery,
                checked=datetime.now(timezone.utc).isoformat())


def kbg_offers():
    base = "https://www.koreaboardgames.com"
    seen = set()
    for category in ("SC00331119", "SC00331122", "SC00331120"):
        listing = fetch(f"{base}/product/1depth/list?dspCateFirst=FC00331118&dspCateSecond={category}").decode()
        cards = re.findall(r'<a href="(/product/detail\?prdCd=(PD\w+))">(.*?)</a>', listing, re.S)
        if not cards:
            raise ValueError("상품 목록 확인 실패")
        for href, code, card in cards:
            if code in seen or 'class="btn_bag"' not in card:
                continue
            seen.add(code)
            time.sleep(.35)
            url = base + href
            raw = fetch(url).decode()
            if not re.search(r'let prdState\s*=\s*"01"', raw) or not re.search(r'let viewState\s*=\s*"01"', raw):
                continue
            title = re.search(r'<div class="prd_title">([^<]+)', raw)
            photo = re.search(r'<img src\s*=\s*"([^"]+)" alt="메인이미지"', raw)
            price = re.search(r'ENP_VAR.collect.dcPrice\s*=\s*(\d+)', raw)
            if not price or not int(price[1]):
                price = re.search(r'ENP_VAR.collect.price\s*=\s*(\d+)', raw)
            if not (title and photo and price):
                continue
            name = html.unescape(title[1]).strip()
            if "핫휠" not in name or re.search("예약|직구|구매대행", name):
                continue
            mode = "박스 세트" if "박스 세트" in name else "랜덤 발송" if re.search(r'<p>[^<]*랜덤[^<]*</p>', raw) or "랜덤" in name else "구성은 판매처 참고"
            yield confirmed_offer("코리아보드게임즈", code, url, name, hot_wheels_line(name),
                                  int(price[1]), html.unescape(photo[1]), mode)


def yes24_offers():
    base = "https://www.yes24.com"
    ids = {"150026894", "155150428"}
    query = quote("핫휠")
    for page in range(1, 4):
        listing = fetch(f"{base}/product/search?domain=ALL&query={query}&page={page}").decode("utf8", "replace")
        links = re.findall(r'<a class="gd_name" href="/product/goods/(\d+)"[^>]*>(.*?)</a>', listing, re.S)
        if not links:
            break
        for code, title in links:
            if "예스24배송" in title and hot_wheels_line(title):
                ids.add(code)
    for code in sorted(ids):
        time.sleep(.35)
        url = f"{base}/product/goods/{code}"
        raw = fetch(url).decode("utf8", "replace")
        item = product(raw)
        name = html.unescape(item.get("name", ""))
        offer = item.get("offers", {})
        if not ("[예스24배송]" in name and "핫휠" in name and "국내배송만 가능" in raw and
                offer.get("availability", "").endswith("/InStock") and offer.get("priceCurrency") == "KRW"):
            continue
        photo = item.get("image", {})
        photo = photo.get("url", "") if isinstance(photo, dict) else photo
        mode = "박스 세트" if "박스 세트" in name else "랜덤 발송" if "랜덤" in name else "구성은 판매처 참고"
        yield confirmed_offer("예스24", code, url, name, hot_wheels_line(name),
                              offer.get("price"), photo, mode)



def rendered_page(chrome, url):
    with tempfile.TemporaryDirectory() as profile:
        return subprocess.check_output(
            [chrome, "--headless", "--disable-gpu", "--no-first-run", "--lang=ko-KR",
             "--user-data-dir=" + profile, "--virtual-time-budget=12500", "--dump-dom", url],
            stderr=subprocess.DEVNULL, timeout=50).decode("utf8", "replace")


def single_pop_model(name):
    if re.search(r"삽니다|구합니다|구매합니다|구매글|일괄|택포문의", name):
        return False
    return not re.search(r"타막웍스|미니지티|카이도하우스|핫휠|토미카", name, re.I)


def bunjang_offers():
    chrome = shutil.which("google-chrome") or "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
    if not Path(chrome).is_file():
        raise ValueError("상품 화면 확인용 Chrome 없음")
    # Only domestic listings. Match the primary product image and its own purchase control.
    listings = {"457077628": "Elite 64", "451844241": "Elite 64", "432551213": "Elite 64",
                "407254741": "메인라인", "431538634": "프리미엄", "448335852": "메인라인"}
    pop_ids = {"431628627", "438142674", "447521322", "445920293", "455574198"}
    listing = rendered_page(chrome, "https://m.bunjang.co.kr/keywords/" + quote("팝레이스"))
    links = re.findall(r'<a[^>]+href="/products/(\d+)[^"]*"[^>]*>(.*?)</a>', listing, re.S)
    for code, card in links:
        title = re.sub(r"<[^>]+>", " ", card)
        if re.search(r"(?:원\s+)(?:미개봉\s*)?[\[(]?\s*(?:팝\s*레이스|pop\s*race)", title, re.I):
            pop_ids.add(code)
        if len(pop_ids) >= 18:
            break
    listings.update({code: "라인 미표기" for code in sorted(pop_ids)})
    for code, line in listings.items():
        url = f"https://m.bunjang.co.kr/products/{code}"
        raw = rendered_page(chrome, url)
        buy = next((b for b in re.findall(r'<button\b[^>]*>', raw) if 'aria-label="구매하기"' in b), "")
        if 'aria-disabled="false"' not in buy or "택배" not in raw or "해외구매대행" in raw.split("이 상품과 비슷해요")[0]:
            continue
        image = next((img for img in re.findall(r'<img\b[^>]+>', raw)
                      if f"media.bunjang.co.kr/product/{code}_1_" in img and "1번째 이미지" in img), "")
        photo = re.search(r' src="([^"]+)"', image)
        name = re.search(r'alt="([^"]+) - 1번째 이미지"', image)
        price = re.search(r'<span[^>]*>([\d,]+)원</span>', raw.partition(image)[2]) if image else None
        brand = "POP RACE" if code in pop_ids else "Hot Wheels"
        identity = r"팝\s*레이스|pop\s*race" if code in pop_ids else "핫휠"
        if not (photo and name and price and re.search(identity, name[1], re.I)):
            continue
        if brand == "POP RACE" and not single_pop_model(name[1]):
            continue
        yield confirmed_offer("번개장터", code, url, html.unescape(name[1]), line,
                              int(price[1].replace(",", "")), html.unescape(photo[1]), "국내 개인 매물", brand)


def main():
    (ROOT / "photos").mkdir(exist_ok=True, parents=True)
    reviews = json.loads((ROOT.parent / "ops/reviews.json").read_text())
    paused = {shop for shop, decision in reviews["sources"].items() if decision.get("status") == "paused"}
    items, issues, sold_out = [], [], {}
    for source in SOURCES:
        if source[1] in paused:
            continue
        try:
            collect(source, items, sold_out)
        except (subprocess.SubprocessError, ValueError) as error:
            print(source[1], str(error), flush=True)
            issues.append(source[1])
    extra = {"코리아보드게임즈": kbg_offers, "예스24": yes24_offers, "번개장터": bunjang_offers}
    for shop in more_shops.NAMES:
        extra[shop] = lambda shop=shop: more_shops.scan(shop, fetch, confirmed_offer, lambda n: tag(n, RULES) or "라인 미표기")
    for shop, offers in extra.items():
        if shop in paused:
            continue
        try:
            items.extend(row for row in offers() if row)
        except (subprocess.SubprocessError, ValueError) as error:
            issues.append(shop)
            print(shop, str(error), flush=True)
    payload = dict(updated=datetime.now(timezone.utc).isoformat(), shops=list(dict.fromkeys([s[1] for s in SOURCES] + list(extra))), issues=issues, items=items, sold_out=sold_out)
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
