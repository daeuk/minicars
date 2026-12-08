"""Build dated observations from approved listings, keeping the latest 12 weeks."""
import hashlib
import json
import re
import unicodedata
from datetime import datetime, timedelta


def model_key(row):
    brand = row.get("brand", "")
    name = unicodedata.normalize("NFKC", row["name"]).casefold()
    name = name.removeprefix(row["shop"].casefold()).strip()
    # Keep the complete model, colour and packaging text alongside its identifier.
    code = re.search(r"미니지티\s*\(\s*\d+|\b(?:khmg|mgt|pr64)[- ]?\d+", name)
    identity = brand + "|" + re.sub(r"\s+", "", name) if code else row["url"]
    return hashlib.sha256(identity.encode()).hexdigest()[:32]


def update_history(site, inventory, previous):
    stamp = inventory["updated"]
    now = datetime.fromisoformat(stamp)
    previous = json.loads(previous.read_text()) if previous.exists() else []
    if previous and datetime.fromisoformat(previous[-1]["updated"]) > now:
        raise ValueError("조사 데이터가 공개 이력보다 오래되었습니다.")
    active = set(inventory["shops"])
    history = []
    for frame in previous:
        if frame["updated"] == stamp or datetime.fromisoformat(frame["updated"]) < now - timedelta(weeks=12):
            continue
        frame["offers"] = [o for o in frame["offers"] if o[1] in active]
        frame["sold"] = {url: shop for url, shop in frame["sold"].items() if shop in active}
        history.append(frame)
    offers = []
    for row in inventory["items"]:
        row["model"] = model_key(row)
        offers.append([row["model"], row["shop"], row["price"], row["url"]])
    history.append(dict(updated=stamp, offers=offers, issues=inventory["issues"],
                        sold={u:s for u,s in inventory.pop("sold_out", {}).items() if s in active}))
    (site / "history.json").write_text(json.dumps(history, ensure_ascii=False, separators=(",", ":")))
