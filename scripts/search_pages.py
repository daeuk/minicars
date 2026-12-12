"""Generate linked inventory snapshots from the publication-approved rows."""
from datetime import datetime, timedelta, timezone
from html import escape
from xml.etree import ElementTree as ET

BASE = "https://daeuk.github.io/minicars/"
BRANDS = {
    "MINI GT": ("mini-gt", "미니지티"),
    "POP RACE": ("pop-race", "팝레이스"),
    "Hot Wheels": ("hot-wheels", "핫휠"),
}


def publish(site, rows):
    sitemap = ET.Element("urlset", xmlns="http://www.sitemaps.org/schemas/sitemap/0.9")
    links = []
    for brand, (slug, label) in BRANDS.items():
        filename = slug + ".html"
        url = BASE + filename
        title = f"{label} ({brand}) 국내 미니카 재고와 가격"
        items = sorted((r for r in rows if r.get("brand") == brand), key=lambda r: (r["shop"], r["name"]))
        offers = []
        for item in items:
            checked = datetime.fromisoformat(item["checked"]).astimezone(timezone(timedelta(hours=9))).date()
            photo = (f'<img loading="lazy" width="72" height="54" alt="" src="{escape(item["image"], quote=True)}"> '
                     if item.get("image") else "")
            offers.append(f'<li><a href="{escape(item["url"], quote=True)}">{photo}{escape(item["name"])}</a>'
                          f' · {escape(item["shop"])} · {item["price"]:,}원 · {checked} 확인</li>')
        description = f"{label} 다이캐스트 모델의 국내 판매처, 판매 가격과 재고 확인일을 비교합니다."
        content = "<ul>" + "".join(offers) + "</ul>" if offers else "<p>최근 조사에서 확인된 상품이 없습니다.</p>"
        (site / filename).write_text(f'''<!doctype html><html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>{title} | 미니카 재고 도감</title>
<meta name="description" content="{description}"><link rel="canonical" href="{url}">
<link rel="stylesheet" href="style.css?v=7"></head><body><main class="catalog"><a href="./">미니카 재고 도감 · 전체 검색</a>
<h1>{title}</h1><p>{len(items)}건 · 표시된 가격과 재고는 각 판매처의 확인일 기준입니다. 상품명을 누르면 판매 원문으로 이동합니다.</p>
{content}</main></body></html>''', encoding="utf8")
        links.append(f'<a href="{filename}">{label} 재고 {len(items)}건</a>')
    for loc in [BASE, *(BASE + slug + ".html" for slug, label in BRANDS.values())]:
        ET.SubElement(ET.SubElement(sitemap, "url"), "loc").text = loc
    ET.ElementTree(sitemap).write(site / "sitemap.xml", encoding="utf-8", xml_declaration=True)
    home = site / "index.html"
    home.write_text(home.read_text().replace("<!-- brand-catalogs -->", '<p>' + ' · '.join(links) + '</p>'))
