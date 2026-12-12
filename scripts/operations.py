"""Prepare a reviewed Pages release and operational work queues."""
from search_pages import publish
from watch_history import update_history

import csv
import hashlib
import json
import math
import shutil
import tempfile
from collections import Counter
from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
TEAMS = ("조사팀", "사진 분석팀", "법적 검토팀", "사진 보완팀", "페이지 운영팀", "비즈니스모델 개발팀")


def read(path):
    return json.loads(path.read_text(encoding="utf8"))


def https(url):
    return isinstance(url, str) and urlsplit(url).scheme == "https" and bool(urlsplit(url).hostname)


def image_info(path):
    if not path or not path.is_file():
        return "", ""
    data = path.read_bytes()
    if data.startswith(b"\xff\xd8\xff") and data.endswith(b"\xff\xd9"):
        ext = "jpg"
    elif data.startswith(b"\x89PNG\r\n\x1a\n") and data[-8:-4] == b"IEND":
        ext = "png"
    elif data.startswith(b"RIFF") and data[8:12] == b"WEBP" and int.from_bytes(data[4:8], "little") + 8 == len(data):
        ext = "webp"
    else:
        ext = ""
    return ext, hashlib.sha256(data).hexdigest()


def asset(base, name):
    if not name:
        return None
    path = (base / name).resolve()
    if not path.is_relative_to(base.resolve()):
        raise ValueError("사진 경로가 허용 디렉터리를 벗어남")
    return path


def build(root, out, now):
    public = root / "public"
    inventory = read(public / "inventory.json")
    controls = read(root / "ops/reviews.json")
    site, report = out / "site", out / "reports"
    (site / "photos").mkdir(parents=True)
    report.mkdir()
    for name in ("index.html", "style.css", "app.js", "watch.js"):
        shutil.copy(public / name, site / name)

    tasks = []
    def task(team, subject, state, action, evidence=""):
        tasks.append((team, subject, state, action, evidence))

    rows = []
    seen = set()
    counts = Counter()
    hashes = Counter()
    for item in inventory["items"]:
        url, shop = item["url"], item["shop"]
        if not https(url) or url in seen or shop not in inventory["shops"] or type(item["price"]) != int or item["price"] <= 0:
            raise ValueError(f"재고 레코드 확인 필요 {url}")
        seen.add(url)
        age = now - datetime.fromisoformat(item["checked"])
        if not timedelta(0) <= age <= timedelta(days=8):
            task(TEAMS[0], shop, "재확인", "확인 날짜 갱신 후 재게시", url)
            continue
        if controls["sources"].get(shop, {}).get("status") == "paused":
            continue
        result = dict(item)
        decision = controls["photos"].get(url, {})
        candidate = asset(public, item.get("image"))
        if decision.get("replacement"):
            candidate = asset(root / "ops/replacements", decision["replacement"])
        ext, digest = image_info(candidate)
        hashes[digest] += 1
        task(TEAMS[1], item["name"], ext or "파일 점검 필요", digest, url)
        allowed = (ext and decision.get("sha256") == digest and decision.get("status") == "approved"
                   and decision.get("reviewer") and decision.get("evidence") and decision.get("scope") == "public-thumbnail"
                   and (not decision.get("expires") or date.fromisoformat(decision["expires"]) >= now.date()))
        restored = (url not in controls["photos"] and ext and
                    controls.get("restored_photos", {}).get(url) == digest)
        if restored:
            task(TEAMS[2], item["name"], "복원 사진", "재게시 이용 근거 확인", url)
        if allowed or restored:
            result["image"] = f"photos/{digest}.{ext}"
            shutil.copyfile(candidate, site / result["image"])
        else:
            result["image"] = None
            task(TEAMS[3], item["name"], "대기", "동일 모델·색상의 직접 촬영본 또는 사용 허락된 사진 확보", url)
        rows.append(result)
        counts[shop] += 1

    for shop in inventory["shops"]:
        record = controls["sources"].get(shop, {})
        state = record.get("status", "pending")
        if state not in {"pending", "reviewed", "paused"} or (state == "reviewed" and not (record.get("reviewer") and record.get("evidence"))):
            raise ValueError(f"판매처 검토 근거 확인 필요 {shop}")
        evidence = next((r["url"] for r in rows if r["shop"] == shop), "")
        task(TEAMS[0], shop, "중지" if state == "paused" else "조회 실패" if shop in inventory["issues"] else f"{counts[shop]}건", "판매 원문·가격·확인일 대조", evidence)
        task(TEAMS[2], shop, state, "자동 수집·사실정보 재표시 조건 검토 및 사진 이용 범위 별도 확인", record.get("evidence") or evidence)
    task(TEAMS[5], "광고 수익", "조사", "광고 게재 가능 여부, 월 페이지뷰, 실측 페이지 RPM을 검증", "https://support.google.com/adsense/answer/112030?hl=ko")
    task(TEAMS[5], "서버 운영비", "조사", "서버·도메인·전송량·백업·재고 수집·운영 인건비의 월 견적을 갱신", "https://aws.amazon.com/lightsail/pricing/")
    publish(site, rows)
    inventory["items"] = rows
    inventory["shops"] = [s for s in inventory["shops"] if controls["sources"].get(s, {}).get("status") != "paused"]
    prior = root / "prior-history.json"
    update_history(site, inventory, prior if prior.exists() else root / "build/site/history.json")
    (site / "inventory.json").write_text(json.dumps(inventory, ensure_ascii=False))
    task(TEAMS[4], "Pages", "빌드 완료", f"게시 {len(rows)}건 / 게시 사진 {sum(bool(r['image']) for r in rows)}건")
    with (report / "teams.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("팀", "대상", "상태", "작업 또는 결과", "근거"))
        for row in tasks:
            writer.writerow(["'" + x if str(x).startswith(("=", "+", "-", "@")) else x for x in row])
    model = read(root / "ops/business.json")
    for key, value in model.items():
        if type(value) not in (int, float) or value < 0:
            raise ValueError(f"사업 가정 확인 필요 {key}")
    views = model.get("pageviews", 0)
    rpm = model.get("page_rpm", 0)
    ads = views * rpm / 1000
    cost = model["monthly_cost"] + sum(model.get(k, 0) for k in ("server", "traffic_backup", "domain", "collection", "labor"))
    profit = ads - cost
    roi = 100 * profit / cost if cost else None
    threshold = math.ceil(cost * 1000 / rpm) if cost and rpm else (None if cost else 0)
    roi_text = f"{roi:.1f}%" if roi is not None else "산출 불가"
    notes = (root / "ops/business-research.md")
    research = notes.read_text() if notes.exists() else ""
    result = (f"\n\n## 월간 가정 계산\n\n월 {views:,} PV에서 광고 {ads:,.0f}원, "
              f"운영비 {cost:,.0f}원, 예상 손익 {profit:,.0f}원. "
              f"운영비 대비 수익률 {roi_text}. 손익분기 월 PV는 {threshold if threshold is not None else '산출 불가'}.\n")
    (report / "business-model.md").write_text(research + result)
    summary = dict(generated=now.isoformat(), shops=len(inventory["shops"]), offers=len(rows),
                   photos=sum(bool(r["image"]) for r in rows), shared_image_hashes=sum(n > 1 for k,n in hashes.items() if k),
                   issues=inventory["issues"], monthly_scenario_krw=dict(ads=ads, operating_cost=cost,
                   breakeven_pageviews=threshold, roi_percent=roi, contribution=profit))
    (report / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2))
    return summary


def main():
    dest = ROOT / "build"
    with tempfile.TemporaryDirectory(dir=ROOT) as tmp:
        output = Path(tmp)
        summary = build(ROOT, output, datetime.now(timezone.utc))
        dest.mkdir(exist_ok=True)
        for name in ("site", "reports"):
            if (dest / name).exists():
                shutil.rmtree(dest / name)
            shutil.move(str(output / name), dest / name)
        print(json.dumps(summary, ensure_ascii=False))


if __name__ == "__main__":
    main()
