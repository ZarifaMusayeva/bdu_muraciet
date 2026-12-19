"""BDU rəsmi sənədlərindən (docx) AI üçün bilik bazası qurur: data/bilgi.json

İstifadə:  python tools/build_knowledge.py <docx_qovluğu> data/bilgi.json
Orijinal sənədlər repoya qoyulmur, yalnız bu fayl istifadə olunur.
"""
import json
import os
import re
import sys

import docx  # pip install python-docx

TITLES = {
    "yataqxana": "Yataqxana", "kitabxana": "Elmi Kitabxana", "maliyye_ve_odenisler": "Maliyyə və ödənişlər",
    "diplom_ve_senedler": "Diplom və rəsmi sənədlər", "psixoloji_destek": "Psixoloji Yardım Sektoru",
    "poliklinika": "Tələbə poliklinikası", "karyera_ve_mezunlar": "Karyera və məzunlarla iş Mərkəzi",
    "beynelxalq_emekdasliq_mubadile_tecrube": "Beynəlxalq əməkdaşlıq, mübadilə və təcrübə",
    "telebe_heyati": "Tələbə həyatı: təşkilatlar, idman, Tələbə evi, mədəniyyət",
    "qebul_ve_qeydiyyat": "Qəbul və qeydiyyat",
}
MAX = 700  # bir parçanın təxmini uzunluğu (simvol)


def paragraphs(path):
    d = docx.Document(path)
    out = [re.sub(r"\s+", " ", p.text).strip(" *●•\t") for p in d.paragraphs]
    for tb in d.tables:
        for row in tb.rows:
            out.append(" | ".join(c.text.strip() for c in row.cells))
    return [p for p in out if p]


def is_heading(p):
    return p.endswith("?") or p.lower().startswith("sual") or (len(p) < 70 and not p.endswith("."))


def chunks(paras):
    cur, size = [], 0
    for p in paras:
        if cur and (is_heading(p) and size > 150 or size + len(p) > MAX):
            yield cur
            cur, size = [], 0
        cur.append(p)
        size += len(p)
    if cur:
        yield cur


def xlsx_chunks(src):
    """Cədvəllər: fakültə başına bir parça (bakalavriat ixtisasları və 2026-2027 magistratura ixtisaslaşmaları)."""
    import openpyxl  # pip install openpyxl
    out = []
    p = os.path.join(src, "fakulteler_ve_ixtisaslar.xlsx")
    if os.path.exists(p):
        fac = {}
        for row in list(openpyxl.load_workbook(p, read_only=True).active.iter_rows(values_only=True))[1:]:
            if row[0] and row[1]:
                fac.setdefault(str(row[0]).strip(), []).append(str(row[1]).strip())
        for i, (f, items) in enumerate(fac.items(), 1):
            out.append({"id": f"fakulteler_ve_ixtisaslar#{i}", "source": "fakulteler_ve_ixtisaslar",
                        "title": "Fakültələr və bakalavriat ixtisasları",
                        "text": f"{f} fakültəsinin bakalavriat ixtisasları: " + ", ".join(items) + "."})
    p = os.path.join(src, "magistratura_ixtisaslasmalari_2026_2027.xlsx")
    if os.path.exists(p):
        fac, spec = {}, None
        for row in openpyxl.load_workbook(p, read_only=True).active.iter_rows(values_only=True):
            no, code, name, f = (list(row) + [None] * 4)[:4]
            if code and name:
                spec = f"{str(name).strip()} ({code})"
            elif name and f and spec:
                fac.setdefault(str(f).strip(), {}).setdefault(spec, []).append(str(name).strip())
        for i, (f, specs) in enumerate(fac.items(), 1):
            out.append({"id": f"magistratura#{i}", "source": "magistratura_ixtisaslasmalari_2026_2027",
                        "title": "Magistratura ixtisaslaşmaları (2026-2027)",
                        "text": f"{f} fakültəsi üzrə 2026-2027-ci tədris ili magistratura ixtisaslaşmaları: "
                                + "; ".join(f"{s}: {', '.join(v)}" for s, v in specs.items()) + "."})
    return out


def main(src, dst):
    out = xlsx_chunks(src)
    for fn in sorted(os.listdir(src)):
        if not fn.endswith(".docx"):
            continue
        key = fn[:-5]
        for i, ch in enumerate(chunks(paragraphs(os.path.join(src, fn))), 1):
            out.append({"id": f"{key}#{i}", "source": key, "title": TITLES.get(key, key), "text": "\n".join(ch)})
    with open(dst, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"{len(out)} parça yazıldı: {dst}")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
