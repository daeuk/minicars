"""Additional domestic model shops and individually listed marketplace offers."""
import html
import json
import re
import time
from urllib.parse import quote, urljoin, urlsplit

# Each shop has a public search page or individual product page as evidence.
CAFES = {
    "레어스토리": ("https://rarestory.co.kr", "미니지티", [6066]),
    "말자동차": ("https://horsecar.co.kr", "핫휠", [3557]),
    "49몰": ("https://49mall.net", "핫휠", [2831, 2835]),
    "카자몰": ("https://cazamall.co.kr", "미니지티", [152600, 152792, 153347]),
    "피클": ("https://www.piccle.kr", "핫휠", [2438]),
}
MARKETS = {
    "후루츠패밀리": ("https://fruitsfamily.com/product/48fax/" + quote("미개봉-핫휠-미니카"),),
    "헬로마켓": ("https://www.hellomarket.com/item/183179660",),
}
NAMES = [*CAFES, *MARKETS, "중고나라", "홈플러스", "메가마트몰"]


def nodes(raw):
    for block in re.findall(r'<script[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', raw, re.S | re.I):
        try:
            data = json.loads(block)
        except ValueError:
            continue
        queue = data if isinstance(data, list) else [data]
        for obj in queue:
            if not isinstance(obj, dict):
                continue
            queue.extend(obj.get("@graph", []))
            queue.extend(obj.get("hasVariant", []))
            if obj.get("@type") == "Product":
                yield obj


def scan(shop, fetch, save, classify):
    def read(url):
        return fetch(url).decode("utf8", "replace")

    if shop == "홈플러스":
        url = "https://mfront.homeplus.co.kr/item?itemNo=058292152&storeType=HYPER"
        raw = read(url)
        detail = re.search(r'<script id="/item/getItemDetail.json"[^>]*>(.*?)</script>', raw, re.S)
        if not detail:
            raise ValueError("홈플러스 상품 확인 실패")
        item = json.loads(detail[1]).get("data", {}).get("item", {})
        sale = item.get("sale", {})
        if sale.get("itemSoldOutYn") == "Y" or sale.get("itemCloseYn") == "Y":
            return
        photo = re.search(r'<meta property="og:image" content="([^"]+)"', raw)
        price = sale.get("dcPrice") or sale.get("salePrice")
        name = item.get("basic", {}).get("itemNm", "")
        if not (sale.get("itemSoldOutYn") == sale.get("itemCloseYn") == "N"
                and sale.get("stockQty", 0) > 0 and price and photo and "핫휠" in name):
            raise ValueError("홈플러스 주문 상태 확인 실패")
        yield save(shop, "058292152", url, name, classify(name), price, photo[1], "점포별 재고", "Hot Wheels")
        return

    if shop == "메가마트몰":
        url = "https://www.megamart.com/product/11968917"
        raw = re.sub(r"<script\b[^>]*>.*?</script>", "", read(url), flags=re.I | re.S)
        if "핫휠 베이직카 5팩" not in raw:
            raise ValueError("메가마트 상품 확인 실패")
        if re.search(r'>\s*품\s*절\s*<', raw):
            return
        price = re.search(r'class="[^"]*buying-price[^"]*"[^>]*>\s*([\d,]+)\s*<', raw)
        photo = re.search(r'<meta property="og:image" content="([^"]+)"', raw)
        if not (price and photo and re.search(r'>\s*바로\s*구매\s*<', raw)):
            raise ValueError("메가마트 주문 상태 확인 실패")
        yield save(shop, "11968917", url, "핫휠 베이직카 5팩", "메인라인",
                   int(price[1].replace(",", "")), photo[1], "매장배송", "Hot Wheels")
        return

    used = shop in MARKETS or shop == "중고나라"
    brand = "Hot Wheels"
    if shop in CAFES:
        base, keyword, seeds = CAFES[shop]
        listing = read(f"{base}/product/search.html?keyword={quote(keyword)}")
        ids = dict.fromkeys([*map(str, seeds), *re.findall(r'anchorBoxId_(\d+)', listing)])
        urls = [f"{base}/product/detail.html?product_no={code}" for code in ids]
        if keyword == "미니지티":
            brand = "MINI GT"
    elif shop == "중고나라":
        brand = "POP RACE"
        base = "https://web.joongna.com"
        listing = read(base + "/search/" + quote("팝레이스"))
        cards = re.findall(r'href="/product/(\d+)"[^>]*>.*?<img\b[^>]*\balt="([^"]*)"', listing, re.S)
        if not cards:
            raise ValueError("중고나라 검색 결과 확인 실패")
        urls = [base + "/product/" + code for code, title in cards
                if re.match(r"(?:팝\s*레이스|pop\s*race)", title, re.I)][:15]
    else:
        urls = MARKETS[shop]

    for url in dict.fromkeys(urls):
        time.sleep(.35)
        raw = read(url)
        products = list(nodes(raw))
        if not products:
            if "삭제된 상품" in raw or "판매완료" in raw:
                continue
            raise ValueError("상품 상세 정보 확인 실패")
        for node in products:
            name = html.unescape(re.sub(r"<[^>]+>", " ", node.get("name", ""))).strip()
            pattern = {"Hot Wheels": r"핫\s*휠|hot\s*wheels", "MINI GT": r"미니\s*지티|mini\s*gt",
                       "POP RACE": r"^(팝\s*레이스|pop\s*race)"}[brand]
            if not re.search(pattern, name, re.I) or re.search(
                    r"텐트.*디오라마|케이스|디스플레이|프로텍터|예약|구매대행|해외직구|구합니다|삽니다|구매희망|구매합니다|키링|스티커", name):
                continue
            if shop == "중고나라" and not re.search(r'"productStatus\\?":0\b', raw):
                continue
            offer = node.get("offers", {})
            if not isinstance(offer, dict) or not offer.get("availability", "").endswith("/InStock"):
                continue
            price = str(offer.get("price", ""))
            if offer.get("priceCurrency") != "KRW" or not price.isdigit() or int(price) <= 0:
                continue
            photo = node.get("image")
            if isinstance(photo, list):
                photo = next(iter(photo), "")
            if not isinstance(photo, str) or not photo.startswith("https://"):
                continue
            target = offer.get("url", "")
            target = urljoin(url, target) if "item_code=" in target else url
            code = re.sub(r"[^a-zA-Z0-9_-]", "-", str(node.get("sku") or urlsplit(url).path.split("/")[2]))
            yield save(shop, code, target, name, classify(name), int(price), photo,
                       "국내 개인 매물" if used else "국내 판매점", brand)
