import os; os.environ.setdefault("DEMO_PASSWORD", "1234")
import datetime as dt, json
from fastapi.testclient import TestClient
import app, llm
c=TestClient(app.app)
ok=lambda cond,msg: print(("PASS " if cond else "FAIL ")+msg)
H=lambda u,p="1234":{"Authorization":"Bearer "+c.post("/api/login",json={"username":u,"password":p}).json()["token"]}
S,A,M,P,IT,E,Y=H("telebe"),H("admin"),H("maliyye"),H("psixoloq"),H("it"),H("etika"),H("yataqxana")
dep={d["name"]:d["id"] for d in c.get("/api/departments",headers=A).json()}
mk=lambda t,h=S: c.post("/api/requests",json={"text":t},headers=h).json()

# 1. Canlı söhbətdə böhran
r=mk("Təqaüdüm bu ay gəlmədi, təcili lazımdır, kartıma köçürülməyib")
res=c.post(f"/api/requests/{r['id']}/chat",json={"text":"Artıq intihar etmək istəyirəm"},headers=S).json()
ok(res.get("crisis") and res["contacts"]["emergency"]=="112","1 söhbətdə böhran: tələbəyə 112 və psixoloq əlaqəsi")
alert=res.get("psy_alert"); a2=c.get(f"/api/requests/{alert}",headers=P).json() if alert else {}
ok(alert and a2["department"]=="Psixoloji yardım sektoru" and a2["priority"]=="yüksək","1 psixoloqa avtomatik təcili məxfi müraciət (№%s)"%alert)
ok(c.get(f"/api/requests/{alert}",headers=A).json()["text"].startswith("🔒"),"1 siqnal müraciətini admin oxumur")
g=c.get(f"/api/requests/{r['id']}/chat",headers=M).json()["messages"]
ok(g and g[-1].get("hidden") and "intihar" not in g[-1]["text"],"1 Maliyyə əməkdaşı böhran mesajını görmür")
c.post(f"/api/requests/{r['id']}/chat",json={"text":"Təqaüdünüz sabah köçürüləcək"},headers=M)
sent=[]; llm.GEMINI_KEY="x"; old_ask=llm.ask; llm.ask=lambda p,**k:(sent.append(p),('Canlı söhbətdə cavablandırıldı: ok',"g"))[1]
d=c.post(f"/api/requests/{r['id']}/chat/summary",headers=M).json()
ok(not sent and d["engine"]=="qaydalar" and "intihar" not in d["draft"],"1 'Söhbəti bitir': həssas mesaj varsa Gemini-yə heç nə getmir")
llm.ask=old_ask; llm.GEMINI_KEY=""
# 2. Yanğın / qaz → 112
for t in ["Yataqxanada yanğın var, tüstü dəhlizə dolur","3-cü mərtəbədə qaz iyi gəlir"]:
    x=c.post("/api/ask",json={"text":t},headers=S).json()
    ok(x.get("emergency") and x["emergency"]["phone"]=="112","2 /api/ask 112 göstərir: "+t[:28])
an=c.post("/api/requests/analyze",json={"text":"Yataqxanada yanğın var, tüstü dəhlizə dolur"},headers=H("telebe2")).json()
ok(an.get("emergency") and an["priority"]=="yüksək","2 təhlil kartında da 112 + yüksək prioritet")
ok(c.post("/api/ask",json={"text":"Qaz pulu nə vaxt ödənilir?"},headers=S).json().get("emergency") is None,"2 'qaz pulu' yalançı həyəcan vermir")
# 3. Psixoloji ifadələr
for t in ["Dərsə getməyə gücüm yoxdur, hər şey mənasızdır","Yoldaşım özünə zərər vurur"]:
    ok(llm.is_sensitive(t) and llm.analyze(t)["category"]=="psixoloji_yardim","3 həssas sayılır, AI-ya getmir: "+t[:30])
# 4. IP başlığı ilə kilidi aşmaq
os.environ["RENDER"]="1"
codes=[c.post("/api/login",json={"username":"abadliq","password":"yanlis"},headers={"X-Forwarded-For":f"10.0.0.{i}, 1.2.3.4"}).status_code for i in range(8)]
ok(codes[5]==429,"4 saxta X-Forwarded-For ilə də 5 səhvdən sonra kilid (real IP = sonuncu)")
for i in range(16): c.post("/api/login",json={"username":"qiyabi","password":"yanlis"},headers={"X-Forwarded-For":f"9.9.9.{i}"})
ok(c.post("/api/login",json={"username":"qiyabi","password":"yanlis"},headers={"X-Forwarded-For":"9.9.9.3"}).status_code==429,
   "4 hesab limiti dolandan sonra səhv etmiş IP bağlanır (hər IP-yə 1 cəhd)")
del os.environ["RENDER"]
# 5. Gecikməni gizlətmək
q=mk("Təqaüd ödənişim gecikir, səbəbini öyrənmək istəyirəm")
con=app.db(); con.execute("UPDATE requests SET created_at=? WHERE id=?",((dt.datetime.now()-dt.timedelta(days=6)).isoformat(timespec="seconds"),q["id"])); con.commit(); con.close()
far=(dt.date.today()+dt.timedelta(days=29)).isoformat()
ok(c.post(f"/api/requests/{q['id']}/delay",json={"reason":"Bankdan cavab gözlənilir","new_due":far},headers=M).status_code==400,"5 29 gün irəli çəkmək olmur (ilkin müddət + 14 gün)")
nd=(dt.date.today()+dt.timedelta(days=3)).isoformat()
st=[c.post(f"/api/requests/{q['id']}/delay",json={"reason":"Bankdan cavab gözlənilir","new_due":nd},headers=M).status_code for _ in range(3)]
ok(st==[200,200,400],"5 ən çox 2 uzatma, üçüncüsü rədd")
# 6. Ötürmə qeydi
f=mk("Kitabxanada kitab sifarişim itib, yoxlayın")
fdept=c.get(f"/api/requests/{f['id']}",headers=S).json()["department"]
con=app.db(); fu=con.execute("SELECT username FROM users u JOIN departments d ON d.id=u.department_id WHERE d.name=? AND role='staff'",(fdept,)).fetchone()[0]; con.close()
c.post(f"/api/requests/{f['id']}/forward",json={"department_id":dep["İnformasiya Texnologiyaları Mərkəzi"],"note":"Bu tələbə həmişə şikayət edir"},headers=H(fu))
sv=c.get(f"/api/requests/{f['id']}",headers=S).json()
ok("şikayət edir" not in json.dumps(sv,ensure_ascii=False),"6 ötürmə səbəbini tələbə görmür")
ok(any(h.get("staff_note")=="Bu tələbə həmişə şikayət edir" for h in c.get(f"/api/requests/{f['id']}",headers=IT).json()["history"]),"6 şöbə daxili qeydi görür")
# 9. Kateqoriya ötürməyə uyğunlaşır
ok(sv["category"]=="texniki","9 İT-yə ötürüləndə mövzu 'texniki' olur (indi: %s)"%sv["category"])
# 7. Bağlanmış müraciətə cavab
c.post(f"/api/requests/{f['id']}/answer",json={"answer":"Problemi yoxladıq və düzəltdik."},headers=IT)
c.post(f"/api/requests/{f['id']}/status",json={"status":"Bağlandı"},headers=IT)
ok(c.post(f"/api/requests/{f['id']}/answer",json={"answer":"Yeni cavab yazıram, köhnəni silirəm."},headers=IT).status_code==400,"7 bağlanmış müraciətə cavab yazılmır")
# 8. Yenidən açılanda tarix
c.post(f"/api/requests/{f['id']}/reopen",json={"note":"Hələ də işləmir"},headers=S)
ro=c.get(f"/api/requests/{f['id']}",headers=S).json()
ok(ro["due_at"][:10]==(dt.date.today()+dt.timedelta(days=3)).isoformat(),"8 yenidən açılanda 3 gün sıfırdan başlayır")
# 10. Müəllimdən şikayət
e=mk("Riyaziyyat müəllimi imtahandan keçmək üçün pul istəyir")
ok(e["department"].startswith("Etika") and e["priority"]=="yüksək","10 rüşvət → məxfi Etika komissiyası, yüksək")
ok(c.get(f"/api/requests/{e['id']}",headers=A).json()["text"].startswith("🔒"),"10 admin etik şikayətin mətnini görmür")
ok(c.get(f"/api/requests/{e['id']}",headers=H("dekanliq")).status_code==403,"10 dekanlıq görmür")
ok(llm.analyze("Müəllim mənə əl atır, qorxuram")["engine"].startswith("açar"),"10 təcavüz şikayəti xarici AI-ya getmir")
# 13. Sadə müraciətlər AI-sız
ok(llm.keyword_analyze("Auditoriyada kondisioner işləmir")["category"]=="bina_temir","13 kondisioner → bina təmiri")
ok(llm.keyword_analyze("Qrupumu dəyişmək istəyirəm")["category"]=="ders_davamiyyet","13 qrup dəyişmə → dekanlıq")
# 14. Parol
ok(c.post("/api/me/password",json={"old":"1234","new":"qisa"},headers=Y).status_code==422,"14 zəif parol qəbul olunmur")
ok(c.post("/api/me/password",json={"old":"1234","new":"YeniParol2026"},headers=Y).status_code==200,"14 əməkdaş öz parolunu dəyişir")
ok(c.post("/api/login",json={"username":"yataqxana","password":"YeniParol2026"}).status_code==200,"14 yeni parol işləyir")
staff=c.get("/api/admin/staff",headers=A).json(); uid=[u for u in staff if u["username"]=="yataqxana"][0]["id"]
tp=c.post(f"/api/admin/staff/{uid}/reset",headers=A).json()["temp_password"]
ok(c.post("/api/login",json={"username":"yataqxana","password":tp}).status_code==200,"14 admin sıfırlayır, müvəqqəti parol işləyir")
ok(c.post(f"/api/admin/staff/{uid}/reset",headers=M).status_code==403,"14 əməkdaş başqasını sıfırlaya bilmir")
# 15. MAIL_ALLOWLIST
app.MAIL_ALLOWLIST={"team@example.com"}
ok(app.mail_allowed("team+dept3@example.com") and not app.mail_allowed("yusifrehimov575@gmail.com"),"15 demo rejimində məktub yalnız icazəli ünvanlara")
# 17. Baxış jurnalı
v=c.get(f"/api/requests/{alert}",headers=P).json()
ok(any(x["who"]=="Günay Rəhimova" for x in v.get("views",[])),"17 kim baxıb: qeydə alınır")
ok("views" not in c.get(f"/api/requests/{alert}",headers=S).json(),"17 tələbə baxış jurnalını görmür")
# 12. arayış
x=c.post("/api/ask",json={"text":"Təhsil aldığıma dair arayış lazımdır, necə ala bilərəm?"},headers=H("telebe2")).json()
ok(x.get("service") and x["service"]["url"].startswith("https://my.gov.az") and "dekanlığa" in x["service"]["fallback_button"],"12 arayış: myGov, alınmasa dekanlıq")
