"""Prepare a reviewed Pages release and operational work queues."""
import csv
import hashlib
import json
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
    for name in ("index.html", "style.css", "app.js"):
        shutil.copy(public / name, site / name)
    partners = read(root / "ops/partners.json")
    proposals = []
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
        if allowed:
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
        if counts[shop] and state != "paused" and shop not in {"중고나라", "헬로마켓", "번개장터", "후루츠패밀리"}:
            lead = partners.get(shop, {})
            stage = lead.get("stage", "후보")
            if stage not in {"후보", "제안 준비", "협의 중", "시험 운영", "계약", "종료"}:
                raise ValueError(f"영업 단계 확인 필요 {shop}")
            action = lead.get("next_action", "담당 창구 확인 및 상품 정보·사진 제공 범위 협의")
            task(TEAMS[5], shop, stage, action, evidence)
            if stage in {"후보", "제안 준비"}:
                proposals.append(f"## {shop}\n\n안녕하세요. 국내 미니카 판매 정보를 정리하는 미니카 재고 도감을 운영하고 있습니다. "
                                 f"이번 조사에서 귀사의 판매 상품 {counts[shop]}건을 확인했습니다. "
                                 "상품명·가격·재고 확인일을 표시하고 구매 고객을 귀사의 상품 페이지로 안내하는 제휴를 제안드립니다. "
                                 "주간 재고 피드 제공 가능 여부와 공개 도감에서 사용할 수 있는 이미지 범위를 알려주실 수 있을까요? "
                                 "시험 기간과 유입 측정 방식, 수수료 유무는 협의 후 문서로 정하고 싶습니다.\n")
    (report / "partner-drafts.md").write_text("# 판매점 제휴 제안 초안\n\n" + "\n".join(proposals))
    inventory["items"] = rows
    inventory["shops"] = [s for s in inventory["shops"] if controls["sources"].get(s, {}).get("status") != "paused"]
    (site / "inventory.json").write_text(json.dumps(inventory, ensure_ascii=False))
    task(TEAMS[4], "Pages", "빌드 완료", f"게시 {len(rows)}건 / 승인 사진 {sum(bool(r['image']) for r in rows)}건")
    with (report / "teams.csv").open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(("팀", "대상", "상태", "작업 또는 결과", "근거"))
        for row in tasks:
            writer.writerow(["'" + x if str(x).startswith(("=", "+", "-", "@")) else x for x in row])
    model = read(root / "ops/business.json")
    for key, value in model.items():
        if type(value) not in (int, float) or value < 0:
            raise ValueError(f"사업 가정 확인 필요 {key}")
    if model["conversion"] > 1 or model["commission"] > 1:
        raise ValueError("전환율과 수수료율은 0에서 1 사이")
    referral = model["clicks"] * model["conversion"] * model["order_value"] * model["commission"]
    summary = dict(generated=now.isoformat(), shops=len(inventory["shops"]), offers=len(rows),
                   photos=sum(bool(r["image"]) for r in rows), shared_image_hashes=sum(n > 1 for k,n in hashes.items() if k),
                   issues=inventory["issues"], monthly_scenario_krw=dict(referral=referral,
                   partner_fees=model["partners"]*model["monthly_fee"],
                   contribution=referral+model["partners"]*model["monthly_fee"]-model["monthly_cost"]))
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
