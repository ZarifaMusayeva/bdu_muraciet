# BDU · Tələbə müraciətlərinin AI ilə yönləndirilməsi və izlənməsi (prototip)

Tələbə problemini öz sözləri ilə yazır → AI başa düşdüyünü xülasə edir və təsdiq istəyir
(lazım olsa əlavə sual verir) → müraciət doğru şöbəyə düşür → şöbə işçisi cavab verir →
tələbə hər addımı görür → rəhbərlik statistikanı və gecikən müraciətləri izləyir.

## İşə salmaq (5 dəqiqə)
```bash
pip install -r requirements.txt
cp .env.example .env        # açarları yazın (məcburi deyil)
uvicorn app:app --reload
```
Brauzerdə: http://127.0.0.1:8000

Demo hesablar (parol hamısında `1234`):

| İstifadəçi | Rol |
|---|---|
| `telebe`, `telebe2` | Tələbə |
| `maliyye`, `dekanliq`, `tedris` və s. | Şöbə əməkdaşı (yalnız öz şöbəsini görür) |
| `admin` | Sənədlər və Müraciətlərlə iş şöbəsi: statistika, bütün müraciətlər, yönləndirilməli müraciətlər |

Bazanı sıfırlamaq üçün `bdu.db` faylını silin. Demo data yenidən yaranacaq.

## AI necə işləyir (`llm.py`)
- Sıra: **Gemini → OpenRouter (Gemma 4 31B, pulsuz) → açar söz qaydaları**. Açar yoxdursa və ya internet kəsilsə, sistem dayanmır.
- AI yalnız **kateqoriyanı** seçir. Şöbəni `routing` cədvəli təyin edir, ona görə AI şöbə adı uydura bilməz.
- AI əminliyi 60%-dən aşağıdırsa, müraciət **Sənədlər və Müraciətlərlə iş şöbəsi**nə düşür və orada insan yönləndirir.
- Şöbə işçisi üçün **AI cavab qaralaması**: bilinməyən fakt yerinə `[...]` qoyulur.

## Struktur
```
app.py          backend: FastAPI + SQLite, rollar, API, statistika
llm.py          AI: təhlil, əlavə sual, cavab qaralaması, ehtiyat qaydalar
static/         frontend: index.html, app.js, style.css (framework-süz)
```

## Əsas API
| Metod | Yol | Kim |
|---|---|---|
| POST | `/api/login` | hamı |
| POST | `/api/requests/analyze` | tələbə: AI təhlili (hələ saxlamır) |
| POST | `/api/requests` | tələbə: təsdiqlənmiş müraciət |
| GET | `/api/requests` | rola görə: öz / şöbənin / hamısı |
| POST | `/api/requests/{id}/status`, `/answer`, `/forward`, `/draft` | şöbə, admin |
| GET | `/api/stats` | admin |

## Hakatonda inkişaf ideyaları
- Telegram bot ilə bildiriş (status dəyişəndə tələbəyə mesaj)
- Təkrar müraciətlərin aşkarlanması (eyni problem bir neçə tələbədən)
- Tez-tez verilən suallara (FAQ) avtomatik cavab, müraciət yaratmadan
- AI dəqiqliyinin test dataseti ilə ölçülməsi (slayd üçün %)
- Universitetin SSO sistemi ilə giriş, parollar üçün bcrypt

## Test nəticələri (açar söz rejimi, AI-sız)
- 18 kateqoriya, 17 şöbə.
- **Kor test 1** (`tests_kor.csv`, 40 nümunə): düzəlişdən əvvəl kateqoriya 75%, prioritet 50%.
- **Kor test 2** (`tests_kor2.csv`, 20 nümunə, başqa komanda üzvü yazıb): düzəlişdən əvvəl kateqoriya **90%**, prioritet **65%**.
  Hər iki testdən sonra səhvlər təhlil edilib qaydalar ümumiləşdirilib. Təqdimatda "düzəlişdən əvvəl" rəqəmləri göstərilir.
- `python eval.py tests.csv`: bütün nümunələr, 92% / 80% (bu dəstə baxılaraq düzəldilib, ona görə optimistdir).
- Təhlükəsizlik halları (qaz, yanğın, elektrik, huşunu itirmə, özünə zərər) AI nə desə də həmişə **yüksək** prioritet alır.

## Real istifadədə ölçülən göstəricilər (rəhbərlik paneli)
- **AI ötürülmədən düzgün yönləndirib (%)**: AI-ın özü yönləndirdiyi müraciətlərdən heç ötürülməyənlərin payı.
- **Əməkdaşların düzəltdiyi yönləndirmələr**: ən çox hansı şöbədən hansına ötürülür (AI-ı yaxşılaşdırmaq üçün).
- **FAQ**: `faq.json`-dan cavab neçə dəfə göstərilib və neçə tələbənin məsələsi müraciətsiz həll olunub.

## FAQ API
- `GET /api/faq?q=<mətn>` → `{"matches": [{"id", "question", "answer", "category", "verified"}]}`; yalnız eyni kateqoriyadan, maksimum 2 cavab. Təhlükəsizlik hallarında boş qaytarır.
- `POST /api/faq/feedback` `{"faq_id": 1, "helped": true}`

## Giriş və qeydiyyat (LMS ilə)
- **Tələbə** e-poçtunu yazır → sistem onu LMS-də (hələlik `data/lms_students.csv`, mock) axtarır → tapılsa, e-poçta 6 rəqəmli kod gedir → kod və parol ilə hesab yaranır.
- Ad, fakültə, ixtisas, kurs, təhsil forması və ödəniş forması **LMS-dən avtomatik gəlir**, tələbə heç nə doldurmur. Bir tələbə = bir hesab.
- `LMS_MODE=mock` (indiki): şəxsi və ya BSU e-poçtu qəbul olunur. Poçt serveri qurulmayıbsa, kod ekranda "Demo" kimi göstərilir.
  `LMS_MODE=production`: yalnız `@bsu.edu.az`, kod heç vaxt ekranda göstərilmir.
- LMS-dən **yalnız 12 sahə** götürülür (`tools/lms_import.py`). FİN, şəxsiyyət vəsiqəsi, ünvan, telefon, qan qrupu, hərbi və sosial status sistemə ümumiyyətlə düşmür. Ödəniş formasını yalnız Maliyyə şöbəsi və admin görür.
- Şöbə əməkdaşları və admin qeydiyyatdan keçmir, hesabları hazır verilir.
- Kod 10 dəqiqə etibarlıdır, bir koda 5 cəhd, eyni e-poçta 60 saniyədə 1 və saatda 5 kod.
- **Parolu unutmuşam:** tələbə e-poçtunu yazır, ora kod gedir, kodla yeni parol təyin edir (`/api/password/start`, `/api/password/reset`). Cavab hesabın olub-olmamasından asılı deyil, parol dəyişəndə köhnə girişlər bağlanır. Şöbə əməkdaşlarının parolunu admin yeniləyir.
- E-poçt Azərbaycan hərfləri ilə yazılsa da tanınır (ə→e, ü→u, ö→o, ğ→g, ı→i, ş→sh, ç→ch). Tələbə həm şəxsi, həm BSU e-poçtu ilə daxil ola bilər.
- Mock LMS-də test üçün: `zrfmsyv@gmail.com` (Zərifə Aslanova, Fizika, 3-cü kurs).
- **Real LMS-ə keçid:** yalnız `lms.py`-dakı `find_student()` LMS API-si ilə əvəz olunur.

## Tələbə interfeysi
- **Ana səhifə:** salam, LMS-dən gələn profil, böyük yazı sahəsi (FAQ → AI təhlili → təsdiq), son 3 müraciət.
- **Müraciətlərim (izləmə):** 5 mərhələ (Qəbul edildi → Yönləndirildi → İcrada → Cavablandı → Bağlandı), hər mərhələnin tarixi və qeydi, ümumi irəliləyiş, gözlənilən tamamlanma tarixi (SLA, backend `due_at`), gecikmə xəbərdarlığı, cavab, "Problem həll olunmadı", cavabdeh əməkdaş və şöbə.
- **Kömək:** rəsmi FAQ-lar mövzular üzrə, mənbə ilə.

## BDU rəsmi məlumatları (bilik bazası)
- Təşkilatçıların verdiyi rəsmi sənədlərdən (yataqxana, kitabxana, maliyyə, diplom, psixoloji dəstək, poliklinika, karyera, mübadilə, tələbə həyatı, qəbul) `data/bilgi.json` qurulub (65 parça, `tools/build_knowledge.py`). Orijinal sənədlər repoda saxlanmır.
- **FAQ** (`faq.json`, 31 cavab): 21-i rəsmi sənədlərə əsaslanır və hər kartda mənbə göstərilir. Təcili və ya şəxsi problemlərdə (təqaüd gəlməyib, təhlükəsizlik) FAQ göstərilmir, birbaşa müraciətə keçilir.
- **AI qaralaması** rəsmi məlumata bağlanır: əməkdaş "AI qaralama" basanda uyğun rəsmi parçalar AI-ya verilir, AI yalnız onlardakı faktları işlədir, qalanına `[...]` qoyur. Cavabla birlikdə mənbələr də qaytarılır. AI yoxdursa, rəsmi FAQ cavabından şablon qurulur.
- Böhran halında API psixoloji yardımın rəsmi əlaqələrini də qaytarır (`crisis_contacts`).
- FAQ yalnız **rəsmi sənədə əsaslanan** cavabları göstərir. Mənbəsi yoxlanmamış köhnə cavablar `faq.json`-da qalır, amma göstərilmir. Tələbə şəxsi problem bildirəndə ("isti su yoxdur", "arayış hazır deyil") FAQ çıxmır.
- FAQ testi: `python eval_faq.py tests_faq.csv` (50 sual, başqa komanda üzvü yazıb). **Düzəlişdən əvvəl (kor):** dəqiqlik 86%, əhatə 75%, yalançı cavab 5/10. Düzəlişdən sonra 100% / 98% / 0/10 (artıq kor deyil).

## Demo hesablar (parol hamısı üçün `1234`)
- Tələbə: `telebe`, `telebe2`
- Şöbələr: `maliyye`, `dekanliq`, `tedris`, `psixoloq`, `it`, `yataqxana`, `kitabxana`, `beynelxalq`, `xarici`, `elm`, `gencler`, `medeniyyet`, `idman`, `senedler` (Təhsil sənədləri), `karyera`, `hemkarlar`
- Admin: `admin` = **Sənədlər və Müraciətlərlə iş şöbəsi**. Bütün statistikanı görür və AI-ın əmin olmadığı müraciətləri "Yönləndirilməli müraciətlər" bölməsindən doğru şöbəyə ötürür (məxfi psixoloji müraciətlər bura heç vaxt düşmür).

Şöbə və ya istifadəçi siyahısını dəyişəndən sonra `bdu.db` faylını silin, baza yenidən yaranacaq.

## Təhlükəsizlik qaydaları
- Psixoloji və özünə zərər mətnləri xarici AI xidmətinə **göndərilmir**, AI qaralaması da işləmir.
- Bu müraciətlər AI-ın əminliyindən asılı olmayaraq birbaşa Psixoloji yardım sektoruna gedir. Rəhbərlik mətni görmür, ötürə və cavablaya bilmir.
- "İntihar", "yaşamaq istəmirəm" kimi ifadələrdə tələbəyə dərhal 112 nömrəsi göstərilir.
- Təhlükəsizlik prioritetini server özü qoyur, brauzerdən aşağı salınmır.
- Bütün AI zənciri ən çox 10 saniyə gözləyir, sonra açar söz rejiminə keçir.

## Açıq sual (dekanlıqdan soruşulmalıdır)
Apelyasiya, akademik məzuniyyət, köçürülmə və bərpa indi Tədris Mərkəzinə gedir. İlkin ərizə Dekanlığa verilirsə,
bu sözlər `imtahan_qiymet`-dən çıxarılıb yeni `akademik_erize` kateqoriyasına (ROUTING → "Dekanlıq") köçürülməlidir.
