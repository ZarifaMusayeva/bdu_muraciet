"""LMS ixracından (CSV) müraciət sistemi üçün YALNIZ lazım olan sahələri götürür.

İstifadə:  python tools/lms_import.py <lms_ixrac.csv> data/lms_students.csv

FİN, şəxsiyyət vəsiqəsi, ünvan, telefon, qan qrupu, hərbi və sosial status kimi sahələr
yeni fayla YAZILMIR: müraciətləri yönləndirmək üçün onlar lazım deyil.
"""
import csv
import sys

ACADEMIC_YEAR = 2026  # 2026/2027 tədris ili (sentyabrdan başlayır)

KEEP = {  # yeni sütun ← LMS sütunu
    "ad": "Ad", "soyad": "Soyad", "fakulte": "Fakültə", "ixtisas": "İxtisasın adı",
    "tehsil_seviyyesi": "Təhsil səviyyəsi", "tehsil_formasi": "Təhsil forması", "tedris_dili": "Tədris dili",
    "odenis_formasi": "Ödəniş forması", "bsu_email": "Elektron poçt", "sexsi_email": "Şəxsi elektron poçt",
}


def estimate_course(row):
    """LMS ixracında kurs yoxdur: bakalavr üçün məktəbi bitirmə ilindən təxmini hesablanır."""
    if row.get("Təhsil səviyyəsi") != "Bakalavriat":
        return ""
    try:
        year = int(row.get("Təhsil müəssisəsini bitirdiyi il", ""))
    except ValueError:
        return ""
    return str(min(4, max(1, ACADEMIC_YEAR - year)))


def main(src, dst):
    with open(src, encoding="utf-8-sig") as f:
        rows = list(csv.DictReader(f))
    out, seen = [], set()
    for i, r in enumerate(rows, 1):
        emails = (r["Elektron poçt"].strip().lower(), r["Şəxsi elektron poçt"].strip().lower())
        if any(e in seen for e in emails if e):
            continue  # eyni e-poçt iki tələbədə olmasın
        seen.update(e for e in emails if e)
        rec = {"lms_id": f"S{i:05d}"}  # FİN əvəzinə daxili identifikator
        rec.update({k: r[v].strip() for k, v in KEEP.items()})
        rec["bsu_email"], rec["sexsi_email"] = emails
        rec["kurs_texmini"] = estimate_course(r)
        out.append(rec)
    with open(dst, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=list(out[0].keys()))
        w.writeheader()
        w.writerows(out)
    print(f"{len(out)} tələbə yazıldı: {dst} ({len(out[0])} sahə, orijinalda {len(rows[0])} sahə idi)")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
