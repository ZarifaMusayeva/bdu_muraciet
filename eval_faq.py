"""FAQ testi: tələbə sualına sistem düzgün rəsmi cavab göstərirmi, lazım olmayanda susurmu?

İstifadə:  python eval_faq.py tests_faq.csv
CSV sütunları: text, category, source (sənəd adı və ya "yoxdur"), faq ("beli" / "xeyr")

Ən vacib rəqəm DƏQİQLİKDİR (precision): göstərilən cavabların neçəsi doğrudur.
Yanlış cavab göstərmək heç göstərməməkdən pisdir.
"""
import csv
import sys

import llm

llm.GEMINI_KEY = llm.OPENROUTER_KEY = ""   # FAQ AI-sız işləyir
import app  # noqa: E402


def main(path):
    rows = list(csv.DictReader(open(path, encoding="utf-8-sig")))
    shown = correct = should = should_hit = false_pos = 0
    errors = []
    for r in rows:
        want = (r.get("faq") or "").strip().lower() in ("beli", "bəli", "yes", "1")
        src = (r.get("source") or "").strip().lower()
        m = app.match_faq(r["text"], limit=1)
        hit = bool(m) and want and src not in ("", "yoxdur") and src in m[0].get("source", "").lower()
        if want:
            should += 1
            should_hit += hit
        if m:
            shown += 1
            correct += hit
            if not want:
                false_pos += 1
        if (want and not hit) or (m and not want):
            errors.append((r["text"], src or "-", m[0]["question"] if m else "(göstərilmədi)"))
    no = len(rows) - should
    print(f"{len(rows)} sual: {should} sualın rəsmi cavabı var, {no} sualın yoxdur\n")
    print(f"DƏQİQLİK (göstərilən cavab doğrudur): {correct}/{shown} = {correct / shown:.0%}" if shown else "Heç bir FAQ göstərilmədi")
    print(f"ƏHATƏ (cavabı olan suallar üçün tapıldı): {should_hit}/{should} = {should_hit / should:.0%}" if should else "")
    print(f"YALANÇI CAVAB (cavabı olmayan suala FAQ göstərildi): {false_pos}/{no}" if no else "")
    if errors:
        print("\nSəhvlər (sual → gözlənilən mənbə → göstərilən):")
        for t, s, g in errors:
            print(f"  - {t[:60]} → {s} → {g[:50]}")


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "tests_faq.csv")
