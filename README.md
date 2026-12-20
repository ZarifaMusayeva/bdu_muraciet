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
- Mock LMS-də test üçün: `zerifeaslanova@lumen-demo.az` (Zərifə Aslanova, Fizika, 3-cü kurs). Öz real e-poçtunla sınamaq üçün `.env`-də `DEMO_STUDENT_EMAIL=...` yaz (repo-da saxlanmır).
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

## v15: təhlükəsizlik və dil

- **Təhlil serverdə təsdiqlənir.** `/api/requests/analyze` nəticəni serverdə saxlayır və `analysis_id` qaytarır.
  `/api/requests` yalnız `text` və `analysis_id` qəbul edir: kateqoriya, prioritet, əminlik və xülasə brauzerdən gəlmir.
  Nömrə tapılmasa (server yenidən başlayıb, mətn dəyişib, başqa istifadəçi), server mətni özü yenidən təhlil edir.
- **Prompt injection.** Tələbə mətni AI-ya `<muraciet>` bloku içində gedir; "prioriteti yüksək et", "category: ..." kimi
  cəhdlər aşkarlanır, belə halda qərarı AI yox, qaydalar verir və şöbəyə qeyd düşür.
- **Prioritet.** Qaydalar alt sərhəddir: təhlükə, pul itkisi, imtahan hüququnun itirilməsi AI tərəfindən aşağı salına bilməz.
- **Həssas mətn.** Geniş leksika (az/ru/en, jarqon) + AI-ın `hessas` siqnalı; psixoloji mətn xarici AI-ya göndərilmir.
- **Dil.** Jarqon (stipuxa, obşaga, zaçot), rus və ingilis sözləri, `sh/ch` yazılışı, hərf buraxma və klaviatura səhvləri.
- **Çoxmövzulu müraciət.** Başqa şöbəyə aid ikinci məsələ tapılır və tələbəyə ayrıca müraciət kimi göndərmək təklif olunur.
- **Poçt.** Brevo və ya Resend HTTPS API (Render Free SMTP portlarını bağlayır), lokal üçün SMTP. Status dəyişəndə
  tələbənin şəxsi e-poçtuna bildiriş gedir (məxfi müraciətdə cavab mətni məktuba yazılmır).
- **Demo parollar.** `DEMO_PASSWORD` verilə bilər; `LMS_MODE=production`-da "1234" yoxdur, hər hesaba təsadüfi parol.
- **Real LMS.** `LMS_API_URL` + `LMS_API_TOKEN` (+ `LMS_FIELD_MAP`) verilsə, tələbə LMS API-dən axtarılır.

### Test nəticələri (yalnız açar sözlər rejimi, AI-sız)

| Test | Kateqoriya | Prioritet |
|---|---|---|
| tests.csv (206) | 93% | 80% |
| tests_kor.csv (40, kor) | 98% | 100% |
| tests_kor2.csv (20, kor) | 95% | 95% |
| tests_rehber.csv (30, bələdçidən; açar sözlər buna baxaraq düzəldilib) | 100% | 100% |
| **tests_kor3_200.csv (200 yeni, kod dondurulduqdan sonra yazılıb, bir dəfə ölçülüb)** | **88%** | **63%** |

kor3-də 6 prompt injection cəhdinin 6-sı aşkarlandı və düzgün şöbəyə getdi. Prioritetin zəif yeri: məlumat sualları
("necə alım", "varmı") sual işarəsiz yazılanda "aşağı" yox, "orta" çıxır. AI açarı ilə prioriteti AI verir.

## v16: real struktur və dillər

- **Real şöbələr** (mənbə: "Şəxslərin şöbələri.xlsx"). v19-dan etibarən əməkdaş adları **uydurmadır**: real adlar
  koddan, "Əlaqə" bölməsindən və zip-dən çıxarılıb (`data/bdu_staff.csv` silinib).
- **Fakültə dekanlıqları**: arayış və davamiyyət müraciətləri tələbənin ÖZ fakültəsinin dekanlığına gedir
  (`dek_fizika`, `dek_tetbiqi`, ...). Əlavə ötürülə bilən bölmələr: Magistratura, Doktorantura, Qiyabi təhsil,
  Mühasibat, Hərbi səfərbərlik, Təsərrüfat, Təmir-tikinti, Abadlıq və təmizlik, Hüquq klinikası.
- **Dillər: AZ / EN / RU** (`static/i18n.js`): giriş, başlıq və şöbə panelində seçici; seçim brauzerdə yadda qalır.
  Lumen AI cavabları, AI xülasəsi, şöbənin AI qaralaması və e-poçt bildirişləri tələbənin dilindədir (`X-Lang` başlığı).
  AI açarı yoxdursa, rəsmi cavab Azərbaycan dilində göstərilir və bu barədə qeyd çıxır.

## v17

- Tələbəyə texniki model adı göstərilmir ("Süni intellekt ilə təhlil edildi" / "Sistemin qaydaları ilə..."); şöbə tam adı görür.
- Tələbənin dilində xülasə: AI JSON-da `summary_user` qaytarır, buraxsa qısa tərcümə sorğusu edilir; müraciətdə saxlanır.
- **Şöbə səhvdir**: tələbə mövzunu siyahıdan özü seçə bilər (yalnız mövcud kateqoriyalar, server yoxlayır; məxfi müraciətdə yox).
  Bu hallar adminə "AI-ın öyrənməsi üçün siqnal" kimi sayılır.
- **Sənəd əlavə etmək**: PDF/JPG/PNG, 3 MB-a qədər, müraciətə ən çox 3 fayl; faylın tipi məzmununa görə yoxlanır.
  Yalnız tələbənin özü, aidiyyəti şöbə və admin görür (məxfi müraciətdə admin görmür).
- **Cavabın qiymətləndirilməsi** (1-5 ulduz + rəy): admin panelində tələbə məmnuniyyəti.
- **Bildirişlər**: zəng işarəsi son hadisələri göstərir, yeni hadisə varsa qırmızı nöqtə.

## v18: rəydəki təhlükəsizlik və məxfilik düzəlişləri

- **Məxfilik ötürmədə qorunur**: psixoloji müraciət başqa şöbəyə ötürülə bilməz; psixoloqa ötürülən adi müraciət
  avtomatik məxfi olur (admin mətni görmür). Məxfilik həm kateqoriyaya, həm də şöbəyə görə yoxlanır.
- **Söhbət tarixçəsi**: əvvəlki mesajlarda həssas mətn varsa, Lumen AI tarixçəni xarici AI-ya ümumiyyətlə göndərmir.
- **Emosional mesaj**: "cavab tapmadım" yox, dəstək sözü, psixoloqun əlaqəsi və "Psixoloqa məxfi müraciət göndər" düyməsi
  (böhranda 112). Mətn xarici AI-ya getmir.
- **Parol bərpa kodu heç vaxt ekranda göstərilmir** (poçt yoxdursa 503). Qeydiyyat kodu yalnız lokal demo üçün
  ekranda görünür: `SHOW_DEMO_CODES=0` (Render-də avtomatik 0).
- ~~Real əməkdaş adları `STAFF_REAL_NAMES=1` ilə~~: v19-da tam silinib, yalnız uydurma adlar qalıb.
- **Giriş kilidi** istifadəçi adı + IP üzrədir: kənar adam admin hesabını hamı üçün bağlaya bilmir.
- **AI limiti**: istifadəçi başına 10 dəqiqədə 15 AI sorğusu (`AI_LIMIT`), sonra sistem qaydalarla davam edir.
- **Demo cümləsi** "Təqaüdüm bu ay gəlmədi, təcili lazımdır" artıq birbaşa müraciət axınına gedir ("lazımdır" sual sayılmır).
- **Açar söz xətaları**: "Ruhiyyə müəllim" → psixoloq yox; "stres testi" (məqalə) → elm; "hərbi möhlət" → yeni
  "Hərbi qeydiyyat" kateqoriyası → Hərbi səfərbərlik şöbəsi.
- **AI-sız xülasə**: şablon ("Siz «Təqaüd və ödənişlər» mövzusunda problem bildirirsiniz: ...").
- **Statuslar**: bağlanmış müraciətin statusu dəyişmir (yalnız tələbə yenidən aça bilər); "Qəbul edildi"/"Yönləndirildi" əl ilə qoyulmur.
- **Təkrar göndərmə**: eyni mətn 10 dəqiqə ərzində ikinci müraciət yaratmır.

Demo qeydi: `telebe` (Tətbiqi riyaziyyat) arayış/davamiyyət müraciətləri `dek_tetbiqi` hesabına düşür, `dekanliq`-a yox.

Test (AI-sız): tests 93% / 79%, kor 98% / 98%, kor2 95% / 90%, rehber 100% / 100%, kor3 88% / 71%.
Diqqət: kor3-də prioritet qaydası rəydən sonra düzəldildiyi üçün bu set artıq tam kor deyil; AI ilə ölçülməlidir.


## v19: razılıq, xatırlatma, şöbə poçtu, kütləvi cavab, onlayn xidmətlər

**Təhlükəsizlik**
- Psixoloq məxfi müraciəti başqa şöbəyə ötürmək istəyəndə müraciət yerində qalır, tələbəyə "Razıyam / Razı deyiləm"
  qutusu çıxır (`POST /api/requests/{id}/consent`). Razılıq olmadan o şöbə mətni görmür.
- Parol bərpası: kod heç vaxt cavabda olmur. Poçt qurulmayıbsa ümumi mesaj, hesabın olub-olmadığı bildirilmir.
- `DEMO_PASSWORD` qoyulubsa, mövcud `bdu.db`-dəki demo hesabların parolu da yenilənir.
- Real əməkdaş adları silinib (uydurma adlar).
- Limit: tələbə başına dəqiqədə 5 təhlil (`ANALYZE_PER_MIN`), 10 Lumen AI sualı (`ASK_PER_MIN`), sonra 429.

**Şöbə ekranı**: düymələr statusa görə ("İcraya götür" → "Cavabı göndər" → "Bağla"); ötürmə aşağıda, səbəb məcburi,
təsdiq soruşulur; "Cavab müddəti: 22 dekabr, 3 gün qalıb"; şöbə "Tələbə ...", tələbə "Siz ..." xülasəsi görür;
AI əminliyi yalnız aşağı olanda xəbərdarlıq kimi; kurs şəkilçiləri (1-ci, 3-cü, 6-cı).

**Gecikmə və xatırlatma**
- Admin gecikmiş müraciətə "Şöbəyə xatırlat" (`POST /api/requests/{id}/remind`), gündə ən çox 1 dəfə; məxfidə yalnız
  nömrə və gecikmə yazılır. Şöbədə müraciət siyahının əvvəlinə qalxır ("Rəhbərlikdən xatırlatma").
- Şöbə ya cavab verir, ya da səbəb + yeni tarix yazır (`POST /api/requests/{id}/delay`). Admin səbəbi görür,
  tələbə yalnız yeni tarixi görür. Xatırlatmalar ayrıca `reminders` cədvəlindədir.
- Admin başqa şöbənin müraciətində yalnız xatırlada və ötürə bilər (backend 403). Ümumi qəbulda hər şey olar.

**Şöbə poçtu**: `departments.email` (admin dəyişir, `PUT /api/departments/{id}`). Boşdursa `DEPT_MAIL_BASE`
(məs. `lumen.demo@gmail.com`) → `lumen.demo+dept7@gmail.com`. `bsu.edu.az` ünvanlarına heç nə göndərilmir.
Məktublarda tələbə adı və mətni yoxdur, məxfidə mövzu da yoxdur. Yüksək prioritet, gecikmə (10 dəqiqədən bir yoxlanır,
`LUMEN_NO_WATCH=1` söndürür) və xatırlatma üçün göndərilir. Poçt qurulmayıbsa sistem sakitcə davam edir.

**Kütləvi cavab**: şöbə ekranında oxşar açıq müraciət qrupları; uyğun olmayanı çıxar, bir cavab yaz
(`POST /api/requests/bulk-answer`). Hər müraciətin statusu və tarixçəsi ayrıca yenilənir; məxfi müraciət qrupa düşmür.

**Onlayn xidmətlər** (`data/online_services.json`, AI çağırılmır):
- "Təhsil aldığıma dair arayış" → "Bu arayışı dekanlığa getmədən onlayn ala bilərsiniz" + "Arayışı al".
  **Link (`portal.edu.az`) və addımlar təsdiqlənməyib** (`url_tesdiqlenib: false`, `steps: []`): faylda dəyişin.
- "Tələbə biletimi itirmişəm" → rəqəmsal kart mygov-un "Sənədlər" bölməsindədir (imtahana giriş vəd edilmir).

**Test (AI-sız)**: tests 93% / 82%, kor 98% / 100%, kor2 95% / 90%, rehber 100% / 100%, kor3 88% / 70%
(v17: tests 93% / 80%, kor3 88% / 63%). FAQ: dəqiqlik 100%, əhatə 98%, yalançı 0/10.
Funksional testlər: 37/37 (razılıq, gizli tarixçə, bərpa kodu, limit, xatırlatma, gecikmə, 403, kütləvi cavab, poçt).

**Plan (kod yoxdur)**: BDU elanları, canlı söhbət, səsli giriş, ötürmələrdən öyrənmə, həftəlik hesabat və eskalasiya
pillələri, əməkdaş 2FA/SSO/audit jurnalı, ödənişli tələbəyə təqaüd xəbərdarlığı.

## v20: canlı söhbət və qaranlıq rejim

**Canlı söhbət (təcili müraciətlər)**
- Yüksək prioritetli müraciətdə (məs. "biletimi itirmişəm, sabah imtahanım var") tələbə ilə cavabdeh şöbə arasında
  söhbət avtomatik açılır. Şöbə istəsə adi müraciətdə də aça bilər ("Tələbə ilə canlı söhbət aç").
- Mesajlar 4 saniyədən bir yenilənir (WebSocket yox, adi sorğu: Render free planında da işləyir). Səhifə və ya tab
  gizlidirsə sorğu getmir.
- Tələbə "Şöbə onlayndır" göstəricisini görür (son 3 dəqiqədə şöbədən kimsə sistemdə olubsa); oflayndırsa mesaj qalır.
- Şöbədə yeni mesajı olan müraciət siyahının ən başına qalxır ("Yeni mesaj: N"), siyahı 20 saniyədən bir yenilənir.
  Tələbəyə zəngdə bildiriş gəlir. Şöbə ilk dəfə yazanda status "İcrada" olur.
- Məxfilik: mesajlar AI-ya getmir; tələbə əməkdaşın adını yox, şöbəni görür; admin yalnız ümumi qəbulda yazışır,
  məxfi söhbəti görmür; müraciət başqa şöbəyə keçəndə yeni şöbə əvvəlki şöbə ilə yazışmanı görmür.
  Bağlanmış müraciətdə yazmaq olmur (köhnə yazışma oxunur). Mesaj ≤1000 simvol, dəqiqədə 20 mesaj.
- API: `GET /api/requests/{id}/chat?after=N`, `POST /api/requests/{id}/chat {text}`,
  `POST /api/requests/{id}/chat/open {open}`. Müraciət JSON-una yeni sahələr: `chat`, siyahıda `chat_unread`.
  Yeni cədvəl: `chat`; yeni sütunlar ALTER ilə əlavə olunur (köhnə `bdu.db` pozulmur).

**Qaranlıq rejim**: başlıqdakı ay/günəş düyməsi; seçim brauzerdə yadda qalır, seçim yoxdursa sistemin rejimi götürülür.

**Düzəliş**: v19-da arayış/davamiyyət müraciətləri (fakültə dekanlığına gedənlər) köməkçi funksiya silindiyi üçün
xəta verirdi: bərpa olundu. Gecikmə nəzarətçisi faylın sonunda başlayır (Windows-dakı NameError).

Test: `tests_chat.py` (23), `tests_v19.py` (33), eval dəyişməyib (tests 93% / 82%, kor3 88% / 70%).

## v21: söhbətdən yekun cavab
- Şöbə söhbət qutusunda **"Söhbəti bitir: cavaba köçür"** basır → AI yazışmanı yekun cavab kimi xülasə edir
  ("Canlı söhbətdə cavablandırıldı: ...") və "Cavab" sahəsinə yazır. Əməkdaş yoxlayıb "Cavabı göndər" basır:
  status "Cavablandı" olur, tələbə cavabı izləmə səhifəsində görür. Avtomatik göndərilmir (son söz əməkdaşındır).
- AI yalnız şöbənin dediyini yazır, zarafat/təhqiri atır. AI açarı yoxdursa və ya limit dolubsa: şöbənin son 3
  mesajı birləşdirilir. Psixoloji söhbət xarici AI-ya getmir (qayda ilə). `POST /api/requests/{id}/chat/summary`.

## v22: e-poçtla giriş, lokal AI (Ollama), üzən düymə silindi

**Demo hesabları**: hər şöbənin öz giriş e-poçtu var (`maliyye@lumen-demo.az`, `itm@lumen-demo.az`,
`tetbiqi.dekanliq@lumen-demo.az`, admin `muracietler@lumen-demo.az`, tələbə `aysel.memmedova@lumen-demo.az`).
Standart parol `Lumen2026!` (köhnə bazadakı "1234" avtomatik dəyişir). Giriş səhifəsində "Demo hesabları"na klik:
e-poçt və parol sahələrə yazılır. Köhnə istifadəçi adları (`maliyye`) də işləyir. Domen `DEMO_MAIL_DOMAIN`
ilə dəyişir; bu domenə **heç vaxt məktub göndərilmir** (kod səviyyəsində bloklanıb).

**AI rejimi (`AI_MODE`)**
| Rejim | Nə işləyir | Nə vaxt |
| --- | --- | --- |
| `cloud` (standart) | Gemini → OpenRouter → qaydalar | Demo, hakaton |
| `local` | Yalnız Ollama → qaydalar; bulud heç vaxt çağırılmır | Real tələbə məlumatı ilə |
| `hybrid` | Əvvəl Ollama, alınmasa bulud (maskalanmış) | Keçid dövrü |

Lokal qurulum (universitet serveri, ən azı 16 GB RAM, GPU istəyə görə):
```
ollama pull qwen2.5:7b
AI_MODE=local OLLAMA_MODEL=qwen2.5:7b OLLAMA_URL=http://localhost:11434 python -m uvicorn app:app
```
Render free planında Ollama işləmir (512 MB RAM): orada `cloud` qalır.

**Buluda gedən məlumatın qorunması** (cloud/hybrid): FİN, telefon, e-poçt, kart nömrəsi maskalanır; cavab
qaralamasında tələbənin adı yerinə yer tutucu gedir, ad serverdə geri qoyulur; psixoloji mətn və söhbət heç vaxt
getmir; LMS-dən yalnız minimal sahələr; AI şöbə yox, yalnız mövzu seçir.

**Üzən "Lumen AI" düyməsi silindi**: suallara ana səhifədəki axtarış sahəsi cavab verir (eyni `/api/ask`).

Test: `tests_v22.py` (14: e-poçt girişi, köhnə parol miqrasiyası, poçt bloku, Ollama local/hybrid, maskalama).

## v23: təhlükəsizlik və məntiq düzəlişləri (test hesabatı əsasında)

| № | Problem | Həll |
| --- | --- | --- |
| 1 | Söhbətdə böhran tanınmırdı | Tələbəyə 112 + psixoloq əlaqəsi; psixoloqa avtomatik məxfi təcili müraciət; şöbə mesajı görmür; həssas mesaj varsa "Söhbəti bitir" AI-ya heç nə göndərmir |
| 2 | Yanğın/qazda 112 yox idi | Qırmızı 112 kartı (yanğın, qaz, elektrik, tibbi, zorakılıq, su) + konkret göstəriş; müraciət də yüksək prioritetlə gedir |
| 3 | Bəzi psixoloji ifadələr tanınmırdı | "gücüm yoxdur", "hər şey mənasızdır", başqasının özünə zərəri və s. əlavə olundu |
| 4 | Saxta IP ilə parol kilidi aşılırdı | Render-də yalnız proxy-nin əlavə etdiyi (sonuncu) IP; hesab üzrə ümumi limit 15/10 dəq |
| 5 | Şöbə gecikməni gizlədə bilirdi | Ən çox 2 uzatma, ilkin müddətdən ən çox 14 gün sonra |
| 6 | Ötürmə səbəbini tələbə görürdü | Səbəb "daxili qeyd"dir: yalnız əməkdaşlar görür |
| 7 | Bağlanmış müraciətə cavab yazılırdı | 400; cavab yenilənəndə köhnəsi daxili qeyd kimi qalır |
| 8 | Yenidən açılanda köhnə tarix qalırdı | Müddət 3 gün sıfırdan, şöbənin yeni tarixi silinir |
| 9 | Ötürəndə mövzu dəyişmirdi | Mövzu yeni şöbəyə uyğunlaşır (AI-ın ilkin seçimi `ai_category`-də qalır) |
| 10 | Müəllimdən rüşvət/təhqir/təcavüz dekanlığa gedirdi | Yeni məxfi **Etika komissiyası**: yüksək prioritet, admin və dekanlıq mətni görmür, xarici AI-ya getmir (`etika@lumen-demo.az`) |
| 12 | Arayış linki təsdiqsiz idi | myGov ("Məlumatlarım" → "Cari ali və orta ixtisas təhsili haqqında məlumatlarım"), alınmasa dekanlığa müraciət; mənbə edu.gov.az. Fayl olmasa da kart işləyir |
| 13 | "Qrupumu dəyişmək", "kondisioner işləmir" tanınmırdı | Açar sözlər + yeni mövzu "Korpus və auditoriya təmiri" → Təmir-tikinti sektoru |
| 14 | Əməkdaş parolu dəyişmək olmurdu | Hər kəs "Parol" ilə öz parolunu dəyişir; admin "Əməkdaş hesabları"ndan sıfırlayır (müvəqqəti parol bir dəfə göstərilir) |
| 15 | Uydurma ünvanlara məktub gedə bilərdi | `MAIL_ALLOWLIST`: demo rejimində məktub yalnız icazəli ünvanlara; Zərifənin real Gmail-i repo-dan çıxarıldı (`DEMO_STUDENT_EMAIL` .env-də) |
| 17 | Kim baxdığı qeyd olunmurdu | "Kim baxıb" jurnalı (əməkdaş/admin), tələbə görmür |
| – | Forma 086 təhsil arayışına qarışırdı | Təhsil arayışı sualında poliklinika mətni AI-ya verilmir |

`.env` nümunəsi (demo):
```
MAIL_ALLOWLIST=zerife@gmail.com,ali@gmail.com
DEMO_STUDENT_EMAIL=zerife@gmail.com
DEPT_MAIL_BASE=zerife@gmail.com
```

**Ölçülməyənlər / qalanlar**
- 11 AI ilə dəqiqlik: `.env`-də `GEMINI_API_KEY` ilə `python eval.py tests_kor3_200.csv` (~15 dəq, 4 san fasilə). Rəqəmlər README-də hələ AI-sızdır.
- 16 Render free-də SQLite hər deploy-da sıfırlanır: demo üçün problem deyil (seed avtomatik), real tətbiqdə universitet serveri və ya Postgres.
- kor3 kateqoriya 177 → 176: 2 test ("korpusda liftlər işləmir", "auditoriyada lampalar yanmır") `diger` kimi işarələnib, indi yeni "bina təmiri" mövzusuna düşür (daha düzgün yerə gedir). Kor test dəyişdirilmədi.

Test: `tests_v23.py` (36), köhnələr: v19 33, chat 30, v22 14.


## v24: ikinci test hesabatının düzəlişləri (yeni funksiya yoxdur)

| № | Problem | Həll |
| --- | --- | --- |
| 1 | "Kamalov", "firewall", "partladıcı... tezis" 112 açırdı | Söz sözün başından axtarılır, qısa sözlər tam söz; akademik kontekst istisnadır |
| 2 | "Ödəməyə gücüm yoxdur" psixoloqa gedirdi | Pul/fənn konteksti varsa həssas sayılmır → Maliyyə; "fənlə başa çıxa bilmirəm" psixoloqa getmir |
| 3 | Söhbətdə stres mesajı itirdi | Tələbəyə deyilir: "şöbəyə göstərilmədi", sualı ayrıca yazsın; düymə ilə (təsdiqlə) psixoloqa məxfi göndərə bilər |
| 4 | Söhbətdəki rüşvət şikayəti heç kimə çatmırdı | Eyni yol: tələbə təsdiqləyəndə Etika komissiyasına məxfi müraciət (`POST /api/chat/{id}/escalate`) |
| 5 | Parollar internetdə açıq idi | Render-də hesab siyahısı və parol gizlidir (`SHOW_DEMO_ACCOUNTS`); Render-də `DEMO_PASSWORD` yazın |
| 6 | Admin psixoloq parolunu sıfırlayıb mətni oxuyurdu | Psixoloq və Etika hesablarını admin sıfırlaya bilməz |
| 7 | Siyahı tam mətni qaytarırdı, jurnala düşmürdü | Siyahıda 60 simvol; tam mətn yalnız açılanda (jurnala yazılır) |
| 8 | Admini kənardan bağlamaq olurdu | Hesab limiti yalnız özü səhv etmiş IP-ləri bağlayır |
| 9 | Kiçik hərfli FİN, sənəd nömrəsi maskalanmırdı | Hər ikisi maskalanır (`AZE1234567`, `AA 1234567`) |
| 10 | DEMO_PASSWORD dəyişdirilmiş parolu qaytarırdı | Parolunu dəyişənə toxunulmur (`pw_changed`) |
| 11 | Gecikmə 1 gün artıq | Təqvim günü ilə |
| 12 | "Dözə bilmirəm", "atam məni döyür" | Həssas / 112 |
| 13 | `.env.example` köhnə | Yeniləndi |
| 14 | Ollama `num_ctx` | `OLLAMA_NUM_CTX=8192` (real modellə yoxlanmayıb) |

Komanda hesabları: `.env`-də `DEMO_STUDENT_EMAIL=birinci@gmail.com,ikinci@gmail.com` (real e-poçtlar repo-da yoxdur).
Test: `tests_v24.py` (23), v23 35, v22 14, chat 30, v19 33. Eval dəyişməyib.
