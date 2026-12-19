"""Lumen problem radarı. Python 3.10+, yalnız standart kitabxana."""
from collections import Counter, defaultdict
from datetime import datetime, timedelta, timezone
from difflib import SequenceMatcher
import re

THRESHOLD = 0.72


def _normalize(text):
    text = text.replace("İ", "i").lower()
    text = text.translate(str.maketrans("əğıöşüç", "egiosuc"))
    words = re.findall(r"\w+", text)
    return " ".join(w for w in words if w not in {"salam", "zehmet", "olmasa", "men"})


def find_clusters(requests, hours=24, min_size=3):
    """Eyni kateqoriyada mümkün insidentləri qaytarır. Bazaya yazmır."""
    if hours <= 0 or min_size < 1:
        raise ValueError("hours və min_size müsbət olmalıdır")
    now = datetime.now(timezone.utc)
    start = now - timedelta(hours=hours)
    buckets = defaultdict(list)
    seen = set()
    for row in requests:
        date = row.get("created_at")
        try:
            if isinstance(date, str):
                date = datetime.fromisoformat(date.replace("Z", "+00:00"))
            # app.py saat qurşağı yazmır. Belə vaxtlar serverin yerli vaxtıdır.
            date = date.astimezone(timezone.utc)
        except (AttributeError, ValueError, OverflowError, OSError):
            continue
        rid = row.get("id")
        text = _normalize(row.get("text") or "")
        category = row.get("category")
        if not (start <= date <= now and text and category):
            continue
        if rid is None or rid in seen:
            continue
        seen.add(rid)
        buckets[category].append((text, row))

    result = []
    for items in buckets.values():
        groups = []
        # Qısa mətnləri əvvəl götürürük. Hər qrupun ilk mətni müqayisə nümunəsidir.
        for text, row in sorted(items, key=lambda x: (len(x[0]), x[0], str(x[1]["id"]))):
            best, score = None, 0
            for anchor, members in groups:
                similarity = SequenceMatcher(None, anchor, text, autojunk=False).ratio()
                if similarity > score:
                    best, score = members, similarity
            if score >= THRESHOLD:
                best.append(row)
            else:
                groups.append((text, [row]))
        for _, members in groups:
            if len(members) < min_size:
                continue
            summaries = [(r.get("summary") or "").strip() for r in members]
            title = min(filter(None, summaries), key=len, default=members[0]["text"].strip())
            departments = Counter(r.get("department") for r in members if r.get("department"))
            result.append(dict(title=title, count=len(members),
                department=departments.most_common(1)[0][0] if departments else "",
                request_ids=[r["id"] for r in members]))
    return sorted(result, key=lambda g: (-g["count"], g["title"]))
