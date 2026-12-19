"""AI hissəsi: müraciətin təhlili və cavab qaralaması.

Sıra: Gemini → OpenRouter (Gemma, pulsuz) → açar söz qaydaları (internet/API olmasa belə işləyir).
"""
import json
import os
import re

import requests

GEMINI_KEY = os.environ.get("GEMINI_API_KEY", "")
OPENROUTER_KEY = os.environ.get("OPENROUTER_API_KEY", "")
GEMINI_MODELS = ["gemini-3.1-flash-lite", "gemini-3.5-flash", "gemini-flash-latest"]  # ən sürətlisi birinci
OPENROUTER_MODELS = ["google/gemma-4-31b-it:free"]

# Kateqoriyalar (açar → təsvir). Şöbəyə bağlanma bazadakı "routing" cədvəlindədir.
CATEGORIES = {
    "teqaud_odenis": "Təqaüd (gecikmə, məbləğ/növ səhvi, kəsilmə), itmiş təqaüd kartı, kart dəyişəndən sonra köçməyən ay, təhsil haqqı, ödəniş edilib amma borc görünür, möhlət, hissə-hissə ödəniş, artıq ödənişin qaytarılması, güzəştlər",
    "arayis_sened": "Təhsil aldığına dair arayış (hərbi komissarlıq, səfirlik/viza, iş yeri, bank), tələbə biletinin itməsi və ya yenilənməsi, xasiyyətnamə, təcrübə məktubu",
    "ders_davamiyyet": "Davamiyyət və qaiblər: həkim arayışı ilə qaibin silinməsi, təhsillə bağlı xarici səfər/konfrans üçün öncədən xəbərdarlıq, tədbir və idman yarışına görə üzrlü buraxılış, ailə və fövqəladə hal, səhv yazılmış qaib, qaib limitinə yaxınlaşma; dərs cədvəli, müəllimlə bağlı məsələlər",
    "imtahan_qiymet": "İmtahandan kənarlaşdırılma, fəndən kəsilmə (akademik borc), 25% (təkrar) imtahanı, alt qrup, yay məktəbi, apellyasiya, üzrlü səbəbdən imtahana gəlməmə, kollokvium/seminar/sərbəst iş balı, fənn seçimi, kredit sayı, akademik məzuniyyət, ixtisas/qrup/dil dəyişikliyi, köçürülmə, bərpa, xaric olunma, tədris planı",
    "yataqxana": "Yataqxana, yerləşmə, otaq, yataqxana şəraiti",
    "kitabxana": "Kitabxana, kitab, elektron resurslar",
    "texniki": "Tələbə portalı (LMS) və elektron kabinet: giriş/şifrə, bloklanmış hesab, 2FA, cədvəldə fənn/qrup görünməməsi, şəxsi məlumatın yenilənməsi, fayl yükləmə xətası; e-poçt, Wi-Fi, Moodle, kompüter",
    "beynelxalq": "BDU tələbəsinin xaricə getməsi: mübadilə, Erasmus, akademik mobillik, ikili diplom, yay məktəbi, viza üçün dəstək məktubu",
    "psixoloji_yardim": "Stress, imtahan qorxusu, narahatlıq, psixoloji dəstək (məxfi)",
    "elm_innovasiya": "Elmi iş, konfrans və tezis, tələbə elmi cəmiyyəti, qrant, elmi məqalə, patent, startap, doktorantura",
    "xarici_telebe": "BDU-da oxuyan ƏCNƏBİ tələbə: yaşayış icazəsi, təhsil kartı, tibbi sığorta, nostrifikasiya, hökumətlərarası təqaüd, adaptasiya",
    "gencler_siyaseti": "Tələbə təşkilatları və klubları, könüllülük, tələbə tədbirləri, disput və müsabiqələr, sosial layihələr",
    "medeniyyet": "Rəqs, xor, ansambl, dram və rəsm dərnəkləri, festival, konsert, Tələbə baharı, sərgi",
    "idman": "İdman komandaları, məşq, idman zalı, hovuz, stadion, turnirlər, idman zədəsi",
    "tehsil_senedleri": "Diplom, diplom əlavəsi, rəsmi transkript, itmiş sənədin dublikatı",
    "karyera": "İş axtarışı, vakansiya, CV, karyera tədbirləri, şirkətlərdə təcrübə proqramı (staj), məzunlarla əlaqə",
    "hemkarlar": "Tələbə Həmkarlar İttifaqı: maddi yardım, sosial dəstək, endirim kartı, üzvlük",
    "diger": "Ərizə, şikayət, təklif, arxiv arayışı, və ya hansı şöbəyə aid olduğu aydın deyil",
}

# Ekranda göstərilən qısa adlar (CATEGORIES-dəki uzun təsvir AI üçündür)
CATEGORY_NAMES = {
    "teqaud_odenis": "Təqaüd və ödənişlər", "arayis_sened": "Arayış və tələbə bileti", "ders_davamiyyet": "Davamiyyət və qaiblər",
    "imtahan_qiymet": "İmtahan və akademik məsələlər", "yataqxana": "Yataqxana", "kitabxana": "Kitabxana",
    "texniki": "LMS və texniki dəstək", "beynelxalq": "Mübadilə və xaricdə təhsil", "psixoloji_yardim": "Psixoloji dəstək",
    "elm_innovasiya": "Elm və innovasiya", "xarici_telebe": "Əcnəbi tələbələr", "gencler_siyaseti": "Tələbə təşkilatları",
    "medeniyyet": "Mədəniyyət", "idman": "İdman", "tehsil_senedleri": "Diplom və transkript", "karyera": "Karyera",
    "hemkarlar": "Həmkarlar İttifaqı", "diger": "Digər",
}

KEYWORDS = {
    "teqaud_odenis": ["tehsil hag", "ödəmək", "odemek", "keçməyib", "kecmeyib", "təqaüd", "teqaud", "ödəniş", "odenis", "pulum", "pulu ", "məbləğ", "mebleg", "geri ödəniş", "borc", "təhsil haqqı", "maaş", "kart", "tehsil haqqi", "qəbz", "təhsil krediti", "tələbə krediti", "kredit ödə", "ttk", "stipendiya", "стипендия", "taksit", "hesab nömrəsi", "köçürmə", "kartımı itir", "kartimi itir", "kart itib", "kartım oğurlan", "yeni kart", "zərbəçi", "zerbeci", "əlaçı", "elaci", "möhlət", "mohlet", "hissə-hissə", "artıq ödəni", "geri qaytar", "güzəşt", "guzest", "borc görünür", "borc gorunur"],
    "arayis_sened": ["arayış", "arayis", "sened", "bilet", "spravka", "справка", "tələbə bileti", "telebe bileti", "vəsiqə", "surət", "hərbi qeydiyyat", "xasiyyətnamə", "xasiyyetname", "təcrübə məktubu", "səfirlik", "sefirlik", "hərbi komissarlıq", "herbi komissarliq"],
    "ders_davamiyyet": ["cədvəl", "cedvel", "qayıb", "qayib", "davamiyyət", "müəllim", "muellim", "dərs cədvəli", "davamiyyet", "qrup dəyişmək", "xəstəlik arayışı", "buraxılmamışam", "расписание", "пропуски", "qaib", "qaiblər", "qaibler", "üzrlü", "uzrlu", "qaib limit", "jurnal", "ezamiyyə", "ezamiyye", "dəvət məktubu", "qaib sil", "qayıb sil", "vəfat", "vefat", "dərsə gələ bilməyəcəm", "derse gele bilmeyecem", "icazə lazımdır"],
    "imtahan_qiymet": ["fənn seçimi", "fənn seç", "kredit say", "neçə kredit", "tyutor", "akademik borc", "imtahan bal", "buraxılış siyahısı", "buraxilis siyahisi", "imtahan", "qiymət", "qiymet", "kəsr", "kesr", "apellyasiya", "sessiya", "apelyasiya", "kollekvium", "imtahan cədvəli", "neticeler", "ekzamen", "экзамен", "serbest iş", "yay semestri", "dövlət attestasiyası", "akademik məzuniyyət", "köçürülmə", "bərpa", "xaric olunma", "kəsilmə", "kesilme", "kəsilməmək", "kesilmemek", "təcrübə", "tədris planı", "kənarlaşdır", "kenarlasdir", "imtahandan çıxar", "imtahandan cixar", "25%", "25 faiz", "alt qrup", "kollokvium", "seminar bal", "sərbəst iş bal", "giriş bal", "giris bal", "ixtisas dəyiş", "tədris dili", "təkrar imtahan", "25% imtahan", "25 faiz imtahan"],
    "yataqxana": ["общежит", "yataqxanada", "yataqxana", "otaq", "yerləşmə", "obşejitie", "yataxana", "ordər", "order", "komendant", "otaq yoldaşı", "isti su", "общежитие", "комната", "qonaq", "yataqxana haqqı", "çıxış"],
    "kitabxana": ["библиотек", "каталог", "книг", "oxu zal", "oxucu kart", "oxucu kartı", "kitabxana", "kitab", "dərslik", "derslik", "oxucu bileti", "elektron kitabxana", "cərimə", "qaytarmaq", "oxu zalı", "jurnal", "məqalə", "pdf", "книга", "библиотека"],
    "texniki": ["почт", "зайти", "hesabıma", "hesabima", "hesabımdan çıxdı", "daxil ola bilmirəm", "profil", "portal", "sms", "parol", "şifrə", "sifre", "wifi", "wi-fi", "e-poçt", "пароль", "email", "moodle", "kod gəlmir", "sıfırlama", "sayt açılmır", "office", "2fa", "kabinet", "bloklan", "elektron kabinet", "fayl yüklə", "fayl yukle", "lms", "fənnim görünmür", "fennim gorunmur", "fənn görünmür"],
    "beynelxalq": ["xaricdə", "xaricde", "yay təcrübə", "yay tecrube", "tanınmayıb", "taninmayib", "xaricdə oxuduğum", "xaricde oxudugum", "приглашение", "kreditlərin tanınması", "kreditler taninacaq", "bir semestr", "1 semestr", "erasmus", "mübadilə", "mubadile", "xaricdə təhsil", "viza", "виза", "ikili diplom", "dəstək məktubu", "akademik mobillik", "birgə diplom", "xarici universitet", "tərəfdaş universitet", "yay məktəbi", "ingilis dili sertifikatı", "kreditlərin tanınması", "обмен"],
    "psixoloji_yardim": ["psixolog", "randevu", "intihar", "özümü öldür", "ozumu oldur", "yaşamaq istəmirəm", "yasamaq istemirem", "özümə zərər", "ozume zerer", "stress", "stres", "imtahan qorxusu", "narahatlıq", "psixoloq", "psixoloji", "yata bilmirəm", "motivasiya", "tək hiss", "həyəcan", "konsentrasiya", "məxfi", "психолог"],
    "elm_innovasiya": ["elmi iş", "elmi konfrans", "konfrans", "tezis", "tələbə elmi cəmiyyəti", "elmi dərnək", "qrant", "elmi məqalə", "scopus", "web of science", "patent", "doktorantura", "inkubasiya", "gənc alimlər şurası", "innovasiya", "startap", "tədqiqat", "tedqiqat", "elmi rəhbər"],
    "xarici_telebe": ["nostrifikasiya", "tibbi sığorta", "tibbi sigorta", "təhsil kartı", "tehsil kart", "azərbaycan dilini bilmirəm", "azerbaycan dilini bilmirem", "xarici tələbə", "əcnəbi tələbə", "yaşayış icazəsi", "müvəqqəti yaşayış icazəsi", "təhsil kartı", "nostrifikasiya", "tibbi sığorta", "hökumətlərarası təqaüd", "məlumat günü", "adaptasiya", "иностранный студент", "foreign student", "residence permit", "əcnəbi magistrant", "əcnəbi doktorant", "international student", "əcnəbi", "ecnebi", "xarici telebe", "xarici tələbə", "yasayis icazesi"],
    "gencler_siyaseti": ["tədbir keçir", "tedbir kecir", "layihə", "layihe", "дебат", "debat", "dəyirmi masa", "dayirmi masa", "tələbə təşkilatı", "telebe teskilati", "tələbə klubu", "könüllü", "konullu", "gənclər siyasəti", "müsabiqə", "disput", "dəyirmi masa", "sosial layihə", "vətənpərvərlik", "sağlam həyat tərzi", "волонтер"],
    "medeniyyet": ["dernay", "dərnəy", "dernek", "videocarx", "bdu tv", "ansambl", "xor", "rəqs", "reqs", "dram dərnəyi", "rəsm dərnəyi", "instrumental", "özfəaliyyət", "festival", "tələbə baharı", "konsert", "tamaşa", "ədəbi-bədii gecə", "yaradıcılıq", "istedad", "sərgi", "sergi", "выставк", "рису"],
    "idman": ["плаван", "бассейн", "turnir", "üzgüçü", "uzguc", "idman", "məşq", "futbol", "voleybol", "basketbol", "həndbol", "şahmat", "badminton", "tennis", "üzgüçülük", "hovuz", "stadion", "turnir", "idman zalı", "idman zal", "zədə", "zede"],
    "tehsil_senedleri": ["birinci kurs", "1-ci kurs", "1 kurs", "qəbul olandan", "qebul olandan", "qeydiyyat üçün", "qeydiyyat ucun", "qeydiyyatdan keçərkən", "qeydiyyatdan kecerken", "diplom", "diplomun", "diplom əlavəsi", "transkript", "rəsmi transkript", "dublikat", "диплом", "транскрипт"],
    "karyera": ["internship", "интерн", "müsahib", "musahib", "muhsahib", "ваканс", "iş axtarışı", "məzunlar şəbəkəsi", "mezunlar sebekesi", "məzun portal", "alumni", "karyera", "vakansiya", "cv", "rezüme", "iş axtar", "iş tap", "staj", "təcrübə proqram", "işəgötürən", "вакансия", "резюме"],
    "hemkarlar": ["həmkarlar", "maddi yardım", "sosial yardım", "sosial dəstək", "endirim kart", "материальн"],
    "diger": ["sağlamlıq arayış", "saglamliq arayis", "həkim", "hekim", "poliklinika", "huşunu itir", "husunu itir", "özünə gəlmir", "arxiv arayış", "arxiv sənəd", "şikayət", "sikayet", "təklif", "teklif", "arxiv", "жалоба", "vətəndaş qəbulu"],
}

ANALYZE_PROMPT = """Sən Bakı Dövlət Universitetinin tələbə müraciətləri sisteminin köməkçisisən.
Tələbənin müraciətini oxu və YALNIZ JSON qaytar:
{{
  "category": "<bunlardan biri: {cats}>",
  "priority": "<aşağı | orta | yüksək>",
  "summary": "<tələbəyə müraciət edərək 1-2 cümləlik xülasə, 'Siz ...' ilə başlasın>",
  "missing_info": "<şöbənin işləməsi üçün MÜTLƏQ lazım olan, amma yazılmayan məlumat üçün bir qısa sual; yoxdursa boş sətir>",
  "confidence": <0 ilə 1 arasında ədəd: kateqoriyadan nə qədər əminsən>,
  "bendler": [<müraciətdə BİR NEÇƏ ayrı məsələ varsa, hər biri üçün qısa yoxlama bəndi (ən çox 3); tək məsələdirsə boş siyahı>],
  "sened": "<şöbənin istəyəcəyi sənəd (məs. həkim arayışı, ödəniş qəbzi); lazım deyilsə boş sətir>"
}}
Kateqoriyaların təsviri:
{desc}
Qaydalar: müraciət bir neçə dildə və ya səhvlərlə yazıla bilər. "yüksək" prioritet: təhlükəsizlik (qaz iyi, yanğın, elektrik, zorakılıq, özünə zərər), son tarix (sabah, bu gün), pul itkisi (təqaüd gəlməyib, ödəniş görünmür), imtahan/xaric olunma riski. "aşağı": sadəcə məlumat sualı (necə alınır, varmı, saat neçədə).
Tipik hallar (kateqoriya, prioritet, sənəd):
- Həkim arayışı ilə qaibin silinməsi, təhsillə bağlı xarici səfər/konfrans üçün öncədən xəbərdarlıq (dəvət məktubu, bilet, ezamiyyə),
  tədbir/idman yarışına görə üzrlü buraxılış, ailə və ya fövqəladə hal, səhv yazılmış qaib, qaib limitinə yaxınlaşma → ders_davamiyyet.
- İmtahandan kənarlaşdırılma (yüksək), fəndən kəsilmə və alt qrup, 25% təkrar imtahanı, apellyasiya (yüksək: müddət məhduddur),
  üzrlü səbəbdən imtahana gəlməmə (arayış), kollokvium/seminar balı səhvi, akademik məzuniyyət, ixtisas/qrup/dil dəyişikliyi, köçürülmə → imtahan_qiymet.
- İtmiş və ya oğurlanmış təqaüd kartı (yüksək), kart dəyişəndən sonra köçməyən ay (bank arayışı / yeni kart rekvizitləri), təqaüdün gecikməsi,
  məbləğ/növ səhvi (adi, zərbəçi, əlaçı), təqaüdün kəsilməsi, "ödəmişəm amma borc görünür" (ödəniş qəbzi), möhlət, artıq ödənişin qaytarılması, güzəşt → teqaud_odenis.
- Tələbə olma arayışı (hərbi komissarlıq, səfirlik, bank), tələbə biletinin itməsi, xasiyyətnamə, təcrübə məktubu → arayis_sened (adi arayış: aşağı).
  Diplom, diplom əlavəsi, akademik transkript → tehsil_senedleri.
- Kabinetə/LMS-ə giriş, bloklanmış hesab, 2FA, cədvəldə fənn/qrup görünməməsi, şəxsi məlumatın yenilənməsi, fayl yükləmə xətası → texniki.
Məsələn, "Kartımı itirdim, bir də fevralın təqaüdü oturmayıb": teqaud_odenis, yüksək, bendler: ["Kartın bloklanması və yeni kart", "Fevral təqaüdünün yeni karta köçürülməsi"].
missing_info-nu yalnız həqiqətən vacib olanda soruş (məsələn: hansı ayın təqaüdü, hansı fənnin imtahanı).
Tələbə sistemə daxil olub: onun adı, fakültəsi, kursu, tələbə bileti və əlaqə məlumatları artıq məlumdur.
Bunları və heç bir şəxsi məlumatı (FIN, telefon, kart, tələbə bileti nömrəsi) HEÇ VAXT soruşma.
Yalnız problemin özü haqqında soruş. Bir sual ver, iki məsələni birləşdirmə.
Müraciətdə bir neçə məsələ varsa, kateqoriyanı ƏSAS (tələbənin həll olunmasını istədiyi) məsələyə görə seç.

Müraciət:
\"\"\"{text}\"\"\""""

DRAFT_PROMPT = """Sən BDU-nun "{dept}" əməkdaşı adından tələbəyə cavab qaralaması yazırsan. Cavabı bu şöbə özü göndərir.
Qaydalar:
1. Konkret ol: tələbənin konkret sualına (ay, fənn, sənəd və s.) adı ilə cavab ver, ümumi sözlərlə doldurma.
2. Faktlar (məbləğ, müddət, iş saatı, ünvan, telefon, sənəd siyahısı) üçün YALNIZ aşağıdakı rəsmi məlumatdan istifadə et.
   Rəsmi məlumat bu suala aid deyilsə, ona heç istinad etmə.
3. HEÇ VAXT "[...]" və ya boş yer qoyma. Faktı bilmirsənsə, həmin cümləni yazma: onun yerinə şöbənin nə edəcəyini
   və nə vaxt xəbər verəcəyini yaz (aşağıdakı "cavab müddəti" tarixindən istifadə et).
4. Tələbəni bu şöbənin özünə ("yaxınlaşın", "zəng edin") yönləndirmə: o artıq bizə yazıb.
   Başqa şöbə lazımdırsa, adını çək.
5. Problem bildirişidirsə (gecikmə, xəta, sınıq): üzr istə, nəyi yoxladığımızı və müddəti yaz.
   Tələbədən konkret məlumat lazımdırsa (məs. bank kartının son 4 rəqəmi), onu bir cümlədə istə.
6. 3-5 cümlə. "Hörmətli {name}," ilə başla, "Hörmətlə, {dept}." ilə bitir. Rəsmi, isti, sadə dil.
7. "Tələbə portalı" BDU-nun LMS sistemidir; portal.edu.az isə yalnız 1-ci kursun dövlət qeydiyyatıdır. Qarışdırma.
Yalnız JSON qaytar: {{"cavab": "...", "resmi_melumatdan_istifade": true}} (rəsmi məlumatdan istifadə etmədinsə false).

Tələbə: {student}
Müraciət №{no}, cavab müddəti: {due}
Bu tip müraciətdə adətən lazım olan sənəd: {doc} (lazımdırsa, tələbədən onu təqdim etməsini bir cümlə ilə istə)

Rəsmi BDU məlumatı:
{facts}

Müraciət: {text}
Xülasə: {summary}"""



# ---------------- LLM çağırışları ----------------
import time  # noqa: E402

LLM_BUDGET = 10  # saniyə: bütün AI zənciri üçün ümumi limit, sonra açar sözlərə keçirik


def _left(deadline):
    return deadline - time.monotonic()


def _gemini(prompt, json_mode, deadline):
    for model in GEMINI_MODELS:
        if _left(deadline) < 1:
            break
        try:
            cfg = {"temperature": 0.1}
            if json_mode:
                cfg["responseMimeType"] = "application/json"
            r = requests.post(
                f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent",
                headers={"x-goog-api-key": GEMINI_KEY, "Content-Type": "application/json"},
                json={"contents": [{"parts": [{"text": prompt}]}], "generationConfig": cfg},
                timeout=min(8, _left(deadline)),
            )
            if r.status_code != 200:
                print(f"[AI] {model}: {r.status_code} {r.text[:150]}")
                continue
            parts = r.json()["candidates"][0]["content"]["parts"]
            return "".join(p.get("text", "") for p in parts).strip(), model
        except Exception as e:
            print(f"[AI] {model}: {e}")
            continue
    return None, None


def _openrouter(prompt, json_mode, deadline):
    for model in OPENROUTER_MODELS:
        if _left(deadline) < 1:
            break
        try:
            r = requests.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {OPENROUTER_KEY}", "Content-Type": "application/json"},
                json={"model": model, "temperature": 0.1, "messages": [{"role": "user", "content": prompt}]},
                timeout=min(10, _left(deadline)),
            )
            if r.status_code != 200:
                print(f"[AI] {model}: {r.status_code} {r.text[:150]}")
                continue
            return (r.json()["choices"][0]["message"]["content"] or "").strip(), model
        except Exception as e:
            print(f"[AI] {model}: {e}")
            continue
    return None, None


# ---------------- Şəxsi məlumatların maskalanması ----------------
# AI-a göndərilməzdən əvvəl FIN, telefon, e-poçt və kart nömrəsi gizlədilir. Bazada orijinal mətn qalır.
_PII = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.]+"), "[E-POÇT]"),
    (re.compile(r"\b(?:\d[ -]?){15}\d\b"), "[KART]"),
    (re.compile(r"(?:\+?994|\b0)[\s-]?\(?\d{2}\)?[\s-]?\d{3}[\s-]?\d{2}[\s-]?\d{2}\b"), "[TELEFON]"),
    (re.compile(r"\b(?=[A-Z0-9]*\d)(?=[A-Z0-9]*[A-Z])[A-Z0-9]{7}\b"), "[FIN]"),
]


def mask_pii(text):
    for rx, tag in _PII:
        text = rx.sub(tag, text)
    return text


def ask(prompt, json_mode=False, budget=LLM_BUDGET):
    """Sırayla Gemini → OpenRouter, cəmi `budget` saniyə ərzində. Alınmasa (None, None)."""
    deadline = time.monotonic() + budget
    if GEMINI_KEY:
        out, model = _gemini(prompt, json_mode, deadline)
        if out:
            return out, model
    if OPENROUTER_KEY and _left(deadline) >= 1:
        out, model = _openrouter(prompt, json_mode, deadline)
        if out:
            return out, model
    return None, None


def _parse_json(text):
    m = re.search(r"\{.*\}", text or "", flags=re.S)
    if not m:
        return None
    try:
        return json.loads(m.group(0))
    except json.JSONDecodeError:
        return None


# ---------------- Prioritet qaydaları ----------------
_FOLD = str.maketrans("əışçğöüİ", "eiscgoui")

def _fold(s):
    # Python-da "İ".lower() = "i" + nöqtə işarəsi verir, ona görə əvvəlcə əl ilə əvəz edirik
    return s.replace("İ", "i").replace("I", "ı").lower().translate(_FOLD)

# Təhlükəsizlik: AI nə desə də həmişə "yüksək"
SAFETY = ["qaz iyi", "qaz gelir", "yangin", "tustu", "elektrik vurur", "naqil", "su basib", "su otaga dolur",
          "partla", "qigilcim", "yaniq iyi", "husunu itir", "ozune gelmir", "yaralan", "tehluke", "doyul",
          "zorak", "olmek isteyirem", "olmek istiyirem", "хочу умереть", "покончить", "doyur", "doydu", "doyurler", "doyuler", "doyme", "hedele", "hede gel", "tehdid",
          "meni vurdu", "meni vurur", "избил", "бьет", "бьют", "угрожа", "ozume zerer", "ozumu oldur", "intihar", "yasamaq istemirem", "intihar", "запах газа", "пожар", "дым",
          "basqasi daxil olub", "hesabima basqasi", "hesabim ogur", "взлом"]
# Vaxt təzyiqi: "sabah" tək başına təcili deyil, problemlə birlikdə olanda təcilidir
TIME = ["tecili", "son tarix", "son gun", "sabah", "bu gun", "bugun", "qalib", "qalir", "bitmesine",
        "baglanir", "vaxt gedir", "son iki saat", "gunortaya qeder", "sonuna qeder", "itirecem",
        "сегодня", "завтра", "срочно", "заканчивается"]
PROBLEM = ["yoxdur", "islemir", "xeta", "acilmir", "qebul elemir", "gelmeyib", "gondermeyib", "sehv",
           "silindi", "dondu", "cixdi", "daxil ola bilmirem", "buraxilmayacam", "verilmeyib", "itirecem",
           "не отправили", "не работает", "не могу", "olmur", "kilidlenmir", "itib", "ogurlan",
           "hazir deyil", "hele hazir", "gozleyirem", "kecmeyib", "qosulmur", "gelmir", "sikayet", "itirmisem",
           "sinib", "sinmis", "xarab", "qirilib", "sizir", "su axir", "soyuqdur", "isitmir", "dusmur", "gorunmur",
           "sehv yazilib", "silinib", "bloklanib", "сломал", "не пришл"]
# Tələbənin pulu və ya imtahanı itirmək üzrədirsə, vaxt sözü olmasa da təcilidir
SERIOUS = ["kesil", "kesr", "buraxilmamis", "xaric olun", "xaric edil", "borc", "odemisem",
           "kocurulmeyib", "odenilmeyib", "uc defe cixildi", "iki defe cixildi", "gec qalmis",
           "teqaudum gelmeyib", "teqaud gelmeyib", "teqaudu gelmeyib", "yasayis icaze", "не пришла",
           "apelyasiya", "apellyasiya", "kenarlasdir", "imtahandan cixar", "kart itib", "kartimi itir",
           "kart ogurlan", "kartim ogurlan", "qaib limit", "cavablarim silindi", "sistem dondu", "residence permit", "вид на жительство"]
QUESTION = ["nece", "ne vaxt", "hardan", "harada", "harda", "haradan", "hansi", "mumkundur", "olar",
            "var mi", "varmi", "lazimdir?", "pulsuzdu", "minimum", "maksimum", "saat",
            "где", "как ", "когда", "можно", "сколько"]
LOW = ["nece alinir", "varmi", "var mi", "olarmi", "mumkundur", "ne qeder", "nece vaxta", "uzv olmaq",
       "melumat", "nece muraciet edilir", "nece yukleyim", "pulsuz", "minimum", "maksimum", "saat nece",
       "hansi sehife", "hardan baxa", "qosulmaq isteyirem", "olmaq isteyirem", "yazilmaq isteyirem",
       "secim ne vaxt", "bir sualim var", "где посмотреть", "transkript lazimdir", "sertleri nedir", "sertleri nelerdir"]


# Özünə zərər: tələbəyə dərhal təcili yardım nömrəsi göstərilir
CRISIS = ["intihar", "ozumu oldur", "ozume zerer", "yasamaq istemirem", "olmek isteyirem", "olmek istiyirem",
          "хочу умереть", "покончить с собой"]


# Bu sözlər varsa, müraciət başqa mövzuya oxşasa da məxfi sayılır və psixoloqa gedir
PSYCH_STRONG = ["stres", "psixoloq", "psixoloji", "depressiya", "imtahan qorxusu", "стресс"]


# Təhlükə sözü olsa da təhlükə olmayan kontekstlər (yalançı həyəcan olmasın)
SAFE_CONTEXT = ["yangin tehlukesizliyi", "tehlukesizlik kurs", "tehlukesizliyi kurs", "qaz pulu", "qaz haqqi",
                "tustu detektor", "yangin sondurme kurs", "yangin telimi"]


def has_problem(text):
    """Mətndə şəxsi problem/şikayət əlaməti varmı (yoxdur, işləmir, hazır deyil...)."""
    t = _fold(text)
    return any(w in t for w in PROBLEM)


def is_safety(text):
    t = _fold(text)
    for c in SAFE_CONTEXT:
        t = t.replace(c, " ")
    return any(k in t for k in SAFETY)


def rule_priority(text):
    t = _fold(text)
    has = lambda ws: any(w in t for w in ws)
    if is_safety(text) or has(SERIOUS):
        return "yüksək"
    # Pul gəlməyib: sözlər arasında başqa söz olsa da ("təqaüdüm bu ay gəlməyib")
    if has(["teqaud", "стипенд", "maas"]) and has(["gelmeyib", "gelmedi", "kocurulmeyib", "kocurulmedi", "не приш"]):
        return "yüksək"
    problem = has(PROBLEM)
    if has(TIME) and problem:
        return "yüksək"
    # Sadə məlumat sualı ("sabah kitabxana saat neçədə açılır?") — vaxt sözü olsa belə aşağı
    if not problem and (has(LOW) or ("?" in t and has(QUESTION))):
        return "aşağı"
    if has(TIME) and not t.rstrip().endswith("?"):
        return "yüksək"
    if len(t.split()) <= 1:
        return "aşağı"
    return "orta"


# Şöbənin çox güman istəyəcəyi sənəd: tələbə əvvəlcədən hazırlasın
DOC_HINTS = [
    ("ders_davamiyyet", ["qaib sil", "qayib sil", "hekim arayis", "xeste", "xestelen"], "möhürlü həkim arayışı"),
    ("ders_davamiyyet", ["konfrans", "xarici sefer", "xarice ged", "xaricde", "ezamiyye", "devet mektub", "mubadile", "telime ged"],
     "dəvət məktubu, bilet və ya ezamiyyə təsdiqi"),
    ("ders_davamiyyet", ["yaris", "olimpiada", "tedbir"], "tədbirdə iştirakı təsdiq edən məktub"),
    ("ders_davamiyyet", ["vefat", "cagiris", "mehkeme"], "hadisəni təsdiq edən sənəd (məs. çağırış vərəqəsi)"),
    ("imtahan_qiymet", ["xestelen", "xeste", "uzrlu", "arayis"], "səbəbi təsdiq edən arayış"),
    ("teqaud_odenis", ["kart"], "bank arayışı və ya yeni kartın rekvizitləri"),
    ("teqaud_odenis", ["odemisem", "qebz", "borc gorunur", "odenis etmisem"], "ödəniş qəbzi"),
    ("teqaud_odenis", ["guzest", "sehid", "elillik", "elil"], "güzəşti təsdiq edən sənəd"),
]
_KART_EVENT = ["itir", "ogurlan", "yeni kart", "deyis", "deyisdi"]


def doc_hint(text, category):
    t = _fold(text)
    for cat, words, hint in DOC_HINTS:
        if cat != category or not any(w in t for w in words):
            continue
        if words == ["kart"] and not any(w in t for w in _KART_EVENT):
            continue
        return hint
    return ""


_SPLIT = re.compile(r"\s*(?:[;]|\bbir d[əe]\b|\bh[əe]m[çc]inin\b|\bhab[əe]l[əe]\b|\bayr[ıi]ca\b|\b[əe]lav[əe] olaraq\b)\s*", re.I)


def split_parts(text):
    """"Kartımı itirdim, bir də fevralın təqaüdü oturmayıb" → iki ayrı yoxlama bəndi."""
    parts = [p.strip(" ,.-") for p in _SPLIT.split(text) if p and len(p.strip(" ,.-")) >= 8]
    return [p[:1].upper() + p[1:] for p in parts[:3]] if len(parts) >= 2 else []


# ə/ı/ş olmadan yazılan mətnlər də tutulsun; uzun ifadə (məs. "ikili diplom") tək sözdən güclüdür
_KW = {c: [(_fold(k), len(k.split())) for k in kws] for c, kws in KEYWORDS.items()}
FOREIGN_MARKERS = ["xarici telebe", "ecnebi", "иностран", "international student", "foreign student",
                   "вид на жительство", "residence permit"]


def keyword_analyze(text):
    t = _fold(text)
    scores = {c: sum(t.count(k) * w for k, w in kws) for c, kws in _KW.items()}
    # Əcnəbi tələbə özünü belə təqdim edirsə, onun bütün məsələləri xarici tələbələr şöbəsinə gedir
    if any(m in t for m in FOREIGN_MARKERS):
        scores["xarici_telebe"] += 5
    ranked = sorted(scores.values(), reverse=True)
    best = max(scores, key=scores.get)
    found = ranked[0] > 0
    conf = 0.7 if found else 0.3
    # İki kateqoriya demək olar bərabərdirsə, AI əmin deyil: müraciəti insan yönləndirsin
    if found and ranked[1] >= 0.8 * ranked[0]:
        conf = 0.5
    cat = best if found else "diger"
    # Böhran ifadəsi varsa, mətndə başqa mövzular olsa da müraciət həmişə psixoloqa gedir
    if any(k in t for k in CRISIS + PSYCH_STRONG):
        cat, conf = "psixoloji_yardim", 0.9
    return {
        "category": cat,
        "priority": rule_priority(text),
        "summary": text.strip()[:160] + ("..." if len(text.strip()) > 160 else ""),   # AI yoxdursa: tələbənin öz sözləri
        "missing_info": "" if rule_priority(text) == "aşağı" else _missing_question(cat, t),
        "crisis": any(k in t for k in CRISIS),
        "confidence": conf,
        "parts": split_parts(text),
        "doc_hint": doc_hint(text, cat),
        "engine": "açar sözlər",
    }


_MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avqust", "sentyabr", "oktyabr",
           "noyabr", "dekabr", "bu ay", "kecen ay", "keçən ay", "aydir", "aydır"]


def _missing_question(cat, t):
    """AI olmayanda da şöbənin işləməsi üçün vacib olan bir sualı ver (şəxsi məlumat soruşulmur)."""
    if cat == "teqaud_odenis" and "teqaud" in t and not any(_fold(m) in t for m in _MONTHS):
        return "Hansı ayın təqaüdü köçürülməyib?"
    if cat == "imtahan_qiymet" and len(t.split()) < 12 and not any(w in t for w in ("fenn", "fənn", "kollekvium", "riyazi", "fizika", "tarix")):
        return "Hansı fənn və hansı imtahan (kollekvium, sessiya, kəsr) barədədir?"
    if cat == "arayis_sened" and "arayis" in t and not any(w in t for w in ("bank", "herbi", "is yeri", "ish yeri", "viza", "sefirlik", "ucun", "üçün")):
        return "Arayış hara təqdim olunacaq (bank, iş yeri, hərbi komissarlıq və s.)?"
    return ""


# ---------------- İctimai funksiyalar ----------------
CONFIDENTIAL_CATS = {"psixoloji_yardim"}


def analyze(text):
    kw = keyword_analyze(text)
    # Psixoloji və təhlükəli (özünə zərər) mətnlər xarici AI xidmətinə göndərilmir
    if kw["category"] in CONFIDENTIAL_CATS or is_safety(text):
        kw["engine"] = "açar sözlər (həssas mətn AI-ya göndərilmədi)"
        return kw
    prompt = ANALYZE_PROMPT.format(
        cats=", ".join(CATEGORIES), desc="\n".join(f"- {k}: {v}" for k, v in CATEGORIES.items()), text=mask_pii(text)
    )
    out, model = ask(prompt, json_mode=True)
    data = _parse_json(out) if out else None
    if not isinstance(data, dict):
        return kw
    c, p = data.get("category"), data.get("priority")
    cat = c if isinstance(c, str) and c in CATEGORIES else "diger"
    prio = p if isinstance(p, str) and p in ("aşağı", "orta", "yüksək") else rule_priority(text)
    if is_safety(text):  # təhlükəsizlik halında AI-ya etibar etmirik
        prio = "yüksək"
    try:
        conf = max(0.0, min(1.0, float(data.get("confidence", 0.5))))
    except (TypeError, ValueError):
        conf = 0.5
    return {
        "category": cat,
        "priority": prio,
        "summary": (data.get("summary").strip()[:500] if isinstance(data.get("summary"), str) else "") or kw["summary"],
        "crisis": kw["crisis"],
        "missing_info": data.get("missing_info").strip()[:300] if isinstance(data.get("missing_info"), str) else "",
        "confidence": conf,
        "parts": [str(b).strip()[:120] for b in data.get("bendler", []) if str(b).strip()][:3]
                 if isinstance(data.get("bendler"), list) and len(data.get("bendler")) >= 2 else kw["parts"],
        "doc_hint": doc_hint(text, cat) or (data.get("sened").strip()[:120] if isinstance(data.get("sened"), str) else ""),
        "engine": model,
    }


AZ_MONTHS = ["yanvar", "fevral", "mart", "aprel", "may", "iyun", "iyul", "avqust", "sentyabr", "oktyabr", "noyabr", "dekabr"]


def nice_date(iso):
    try:
        y, m, d = iso[:10].split("-")
        return f"{int(d)} {AZ_MONTHS[int(m) - 1]} {y}"
    except Exception:
        return "3 iş günü ərzində"


def _no_blanks(t):
    """AI yenə də "[...]" qoyubsa, həmin cümlələri atırıq: tələbəyə boşluqlu cavab getməsin."""
    parts = re.split(r"(?<=[.!?])\s+", t.strip())
    return " ".join(p for p in parts if "[" not in p).strip()


def draft_fallback(dept, ctx):
    return (f"Hörmətli {ctx.get('name') or 'tələbə'}, müraciətiniz (№{ctx.get('no', '')}) {dept} tərəfindən qəbul edilib "
            f"və araşdırılır. Nəticəni ən gec {nice_date(ctx.get('due') or '')} tarixinədək bu müraciətin cavabı kimi "
            f"sizə bildirəcəyik. Hörmətlə, {dept}.")


def draft_answer(text, summary, dept, facts=None, ctx=None):
    """facts: knowledge.search() nəticəsi. ctx: ad, №, cavab müddəti, kurs.
    Qaytarır: (mətn, rəsmi_məlumat_istifadə_olundu) və ya (None, False)."""
    ctx = ctx or {}
    fact_txt = "\n\n".join(f"[{f['title']}]\n{f['text']}" for f in (facts or [])) or "(bu müraciətə aid rəsmi məlumat tapılmadı)"
    prompt = DRAFT_PROMPT.format(dept=dept, text=mask_pii(text), summary=mask_pii(summary or ""), facts=fact_txt,
                                 name=ctx.get("name") or "tələbə", student=ctx.get("student") or "-",
                                 no=ctx.get("no", ""), due=nice_date(ctx.get("due") or ""), doc=ctx.get("doc") or "yoxdur")
    out, _ = ask(prompt, json_mode=True)
    data = _parse_json(out) if out else None
    if isinstance(data, dict) and isinstance(data.get("cavab"), str):
        t = _no_blanks(data["cavab"])
        if len(t) > 40:
            return t, bool(data.get("resmi_melumatdan_istifade")) and bool(facts)
    return None, False


# ---------------- Lumen AI: sual, müraciət, yoxsa əlaqəsiz? ----------------
# Bunlar BDU-nun rəsmi faktı deyil, Lumen sisteminin öz qaydalarıdır (sistemin necə işlədiyini biz bilirik).
SYSTEM_FACTS = (
    "Şikayət, təklif və ya müraciəti bu sistemdə \"Yeni müraciət\" ilə öz sözlərinizlə yazırsınız. AI aidiyyəti şöbəni "
    "müəyyən edir; müəyyən edə bilmədikdə müraciət Sənədlər və Müraciətlərlə iş şöbəsinə gedir və o, düzgün şöbəyə ötürür. "
    "Gözlənilən cavab müddəti 3 gündür. Statusu \"Müraciətlərim\" bölməsində mərhələ-mərhələ izləyə bilərsiniz. "
    "Cavabdan razı deyilsinizsə, \"Problem həll olunmadı\" düyməsi ilə müraciəti yenidən açırsınız. "
    "Müraciətlər tələbə hesabından göndərilir (anonim deyil), amma yalnız aidiyyəti şöbə görür. "
    "Psixoloji yardım müraciətlərinin mətni məxfidir: onu yalnız psixoloq görür."
)

ASK_PROMPT = """Sən "Lumen AI"san: Bakı Dövlət Universitetinin (BDU) tələbələrinə kömək edən köməkçi.
Tələbənin son mesajını təsnif et:
- "muraciet": tələbə ŞƏXSİ problemini bildirir və ya universitetdən konkret iş tələb edir
  (nəsə işləmir/xarabdır, ödəniş və ya təqaüd gəlməyib, qiyməti səhvdir, ona arayış hazırlanmalıdır, kiməsə şikayət edir).
- "sual": ümumi məlumat sualıdır (necə, harada, nə vaxt, hansı sənəd, nə etməliyəm, olarmı).
- "elaqesiz": BDU və tələbə həyatı ilə əlaqəsi yoxdur (hava, futbol, kod yaz, şeir, ümumi söhbət).
"sual" üçün cavabı YALNIZ aşağıdakı nömrələnmiş məlumata əsaslanaraq yaz: 2-5 cümlə, sadə dil, "siz" müraciəti.
Məlumatda cavab ümumiyyətlə yoxdursa, "cavab" boş olsun; heç vaxt fakt (məbləğ, telefon, tarix, qayda) uydurma.
Cavab qismən varsa, olanı yaz və "tam": false qoy.
Yalnız JSON qaytar: {{"intent": "sual|muraciet|elaqesiz", "cavab": "...", "menbeler": [1, 2], "tam": true}}

Məlumat:
{facts}

Əvvəlki söhbət:
{history}

Tələbənin son mesajı: {text}"""

UNI_WORDS = ["bdu", "universitet", "fakult", "dekan", "muellim", "ders", "imtahan", "semestr", "kredit", "teqaud",
             "yataqxana", "kitabxana", "diplom", "arayis", "telebe", "ixtisas", "magistr", "qebul", "lms", "sessiya",
             "kesr", "borc", "odenis", "psixoloq", "sikayet", "muraciet", "rektor", "korpus"]
QUESTION_WORDS = ["nece", "nə", "ne ", "hara", "harada", "haradan", "kime", "kimə", "ne vaxt", "neçə", "nece gun",
                  "olarmi", "olar mi", "mumkundurmu", "varmi", "lazimdir", "neyneyim", "ne edim", "ne etmeli", "?"]


def ask_lumen(text, facts, history=None, use_ai=True):
    """Qaytarır: {"intent", "answer", "used": [fakt indeksləri], "complete", "engine"}"""
    t = _fold(text)
    kw = keyword_analyze(text)
    is_q = any(w in t or w in text.lower() for w in QUESTION_WORDS)
    # Təhlükə, böhran və şəxsi problem: həmişə müraciət yolu (orada böhran əlaqələri və prioritet var).
    # "Necə şikayət etmək olar?" isə prosedur sualıdır: "şikayət" sözü tək başına problem sayılmır.
    prob = has_problem(re.sub(r"[şs]ikay[əe]t\w*", " ", text, flags=re.I))
    if is_safety(text) or kw.get("crisis") or prob or (rule_priority(text) == "yüksək" and not is_q):
        return {"intent": "muraciet", "engine": "qaydalar"}
    sensitive = kw["category"] in CONFIDENTIAL_CATS
    if use_ai and not sensitive:
        hist = "\n".join(f"{'Tələbə' if h.get('role') == 'user' else 'Lumen'}: {mask_pii(str(h.get('text', '')))[:300]}"
                         for h in (history or [])[-6:]) or "(yoxdur)"
        fact_txt = "\n\n".join(f"[{i}] ({f['title']}) {f['text'][:1500]}" for i, f in enumerate(facts, 1))
        out, model = ask(ASK_PROMPT.format(facts=fact_txt or "(yoxdur)", history=hist, text=mask_pii(text)), json_mode=True)
        data = _parse_json(out) if out else None
        if isinstance(data, dict) and data.get("intent") in ("sual", "muraciet", "elaqesiz"):
            ans = data.get("cavab") if isinstance(data.get("cavab"), str) else ""
            used = [i - 1 for i in data.get("menbeler", []) if isinstance(i, int) and 1 <= i <= len(facts)]
            return {"intent": data["intent"], "answer": ans.strip(), "used": used,
                    "complete": data.get("tam") is not False, "engine": model}
    # AI yoxdursa və ya həssas mövzudursa: açar sözlər və yerli axtarış (mətn xaricə getmir)
    if not is_q:
        return {"intent": "muraciet", "engine": "açar sözlər"}
    strong = any(f.get("score", 0) >= 3 for f in facts)
    if kw["category"] == "diger" and not strong and not any(w in t for w in UNI_WORDS):
        return {"intent": "elaqesiz", "engine": "açar sözlər"}
    return {"intent": "sual", "answer": "", "used": [], "complete": False, "engine": "açar sözlər"}
