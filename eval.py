"""AI dəqiqliyinin ölçülməsi.

İstifadə:  python eval.py tests.csv            (bütün sətirlər)
           python eval.py tests.csv --limit 20  (ilk 20 sətir, tez yoxlama üçün)

tests.csv sütunları: text,category  (istəyə görə: alt_category, priority)
Nəticə ekrana çıxır və eval_result.csv faylına yazılır (slayd üçün).
"""
import csv
import sys
import time
from collections import Counter, defaultdict


def _load_env(path=".env"):
    import os
    try:
        for line in open(path, encoding="utf-8"):
            if "=" in line and not line.strip().startswith("#"):
                k, v = line.strip().split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip('"').strip("'"))
    except FileNotFoundError:
        pass


_load_env()
import llm  # noqa: E402  (açarlar oxunandan sonra)

path = sys.argv[1] if len(sys.argv) > 1 else "tests.csv"
limit = int(sys.argv[sys.argv.index("--limit") + 1]) if "--limit" in sys.argv else None
delay = 0 if not (llm.GEMINI_KEY or llm.OPENROUTER_KEY) else 4   # API limitinə düşməmək üçün

rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))[:limit]
print(f"{len(rows)} test müraciəti, AI: {'Gemini' if llm.GEMINI_KEY else ''} {'OpenRouter' if llm.OPENROUTER_KEY else ''} "
      f"{'(açar yoxdur: yalnız açar sözlər)' if not delay else ''}\n")

results, per_cat, confusions, engines = [], defaultdict(lambda: [0, 0]), Counter(), Counter()
for i, r in enumerate(rows, 1):
    truth = (r.get("category") or r.get("department") or "").strip()
    alt = (r.get("alt_category") or r.get("alt_department") or "").strip()
    a = llm.analyze(r["text"])
    ok = bool(a["category"] == truth or (alt and a["category"] == alt))   # çətin nümunədə ikinci düzgün cavab da qəbul olunur
    per_cat[truth][0] += ok
    per_cat[truth][1] += 1
    engines[a.get("engine") or "?"] += 1
    if not ok:
        confusions[(truth, a["category"])] += 1
    p_true = (r.get("priority") or "").strip()
    results.append({"text": r["text"], "true": truth, "predicted": a["category"], "ok": ok,
                    "priority_true": p_true, "priority_pred": a["priority"],
                    "priority_ok": (a["priority"] == p_true) if p_true else "",
                    "confidence": a["confidence"], "engine": a.get("engine")})
    print(f"{i:3}/{len(rows)} {'✓' if ok else '✗'} {truth:16} → {a['category']:16} ({a['confidence']:.2f})")
    time.sleep(delay)

total_ok = sum(x["ok"] for x in results)
print(f"\nÜMUMİ DƏQİQLİK: {total_ok}/{len(results)} = {total_ok / max(1, len(results)):.0%}")
print("\nKateqoriyalar üzrə:")
for cat, (ok, n) in sorted(per_cat.items(), key=lambda x: x[1][0] / x[1][1]):
    print(f"  {cat:16} {ok}/{n} = {ok / n:.0%}")
if confusions:
    print("\nƏn çox qarışdırılanlar (düzgün → AI-ın cavabı):")
    for (t, p), n in confusions.most_common(5):
        print(f"  {t} → {p}: {n} dəfə")
pr = [x for x in results if x["priority_true"]]
if pr:
    print(f"\nPRİORİTET DƏQİQLİYİ: {sum(x['priority_ok'] for x in pr)}/{len(pr)} = {sum(x['priority_ok'] for x in pr) / len(pr):.0%}")
    for lvl in ("yüksək", "orta", "aşağı"):
        g = [x for x in pr if x["priority_true"] == lvl]
        if g:
            print(f"  {lvl:7} {sum(x['priority_ok'] for x in g)}/{len(g)}")
print("\nHansı model cavab verdi:", dict(engines))

with open("eval_result.csv", "w", newline="", encoding="utf-8-sig") as f:
    w = csv.DictWriter(f, fieldnames=list(results[0].keys()))
    w.writeheader()
    w.writerows(results)
print("\nƏtraflı nəticə: eval_result.csv")
