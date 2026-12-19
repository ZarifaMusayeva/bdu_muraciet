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
| `maliyye`, `dekanliq`, `tedris`, `qebul` | Şöbə əməkdaşı (yalnız öz şöbəsini görür) |
| `admin` | Rəhbərlik: statistika, bütün müraciətlər |

Bazanı sıfırlamaq üçün `bdu.db` faylını silin. Demo data yenidən yaranacaq.

## AI necə işləyir (`llm.py`)
- Sıra: **Gemini → OpenRouter (Gemma 4 31B, pulsuz) → açar söz qaydaları**. Açar yoxdursa və ya internet kəsilsə, sistem dayanmır.
- AI yalnız **kateqoriyanı** seçir. Şöbəni `routing` cədvəli təyin edir, ona görə AI şöbə adı uydura bilməz.
- AI əminliyi 60%-dən aşağıdırsa, müraciət **Ümumi qəbul**a düşür və orada insan yönləndirir.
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
