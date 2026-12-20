import os; os.environ.setdefault("DEMO_PASSWORD", "1234")
os.environ["DEMO_STUDENT_EMAIL"]="team1@example.com,team2@example.com"
import datetime as dt, json
from fastapi.testclient import TestClient
import app, llm, lms
c=TestClient(app.app)
ok=lambda cond,msg: print(("PASS " if cond else "FAIL ")+msg)
H=lambda u,p="1234":{"Authorization":"Bearer "+c.post("/api/login",json={"username":u,"password":p}).json()["token"]}
S,A,M=H("telebe"),H("admin"),H("maliyye")
# 1 yalançı 112
for t in ["Kamalov müəllim qiymətimi səhv yazıb","Camalov müəllim dərsə gəlmir","Wi-Fi firewall işləmir","Partladıcı maddələr haqqında tezis yazıram"]:
    ok(c.post("/api/ask",json={"text":t},headers=S).json().get("emergency") is None,"1 yalançı 112 yoxdur: "+t[:30])
ok(llm.emergency("Otaqda alov var") and llm.emergency("Evdə atam məni döyür"),"1/12 'alov var' və 'atam məni döyür' → 112")
# 2 maliyyə / fənn
ok(llm.analyze("Təhsil haqqını ödəməyə gücüm yoxdur",use_ai=False)["category"]=="teqaud_odenis","2 'ödəməyə gücüm yoxdur' → Maliyyə")
ok(llm.analyze("Riyaziyyat fənni ilə başa çıxa bilmirəm",use_ai=False)["category"]!="psixoloji_yardim","2 'fənlə başa çıxa bilmirəm' psixoloqa getmir")
# 12 ağır ifadələr
ok(llm.is_sensitive("Artıq dözə bilmirəm") and llm.is_sensitive("Hər şeydən bezmişəm"),"12 'dözə bilmirəm', 'hər şeydən bezmişəm' həssasdır")
# 3 söhbətdə stres mesajı itmir
r=c.post("/api/requests",json={"text":"Təqaüdüm bu ay gəlmədi, təcili lazımdır"},headers=S).json()
res=c.post(f"/api/requests/{r['id']}/chat",json={"text":"Çox stres keçirirəm, təqaüd nə vaxt gələcək?"},headers=S).json()
ok(res.get("withheld",{}).get("target")=="psy","3 tələbəyə deyilir ki, mesaj şöbəyə göstərilmədi + psixoloq təklifi")
e=c.post(f"/api/chat/{res['id']}/escalate",json={"target":"psy"},headers=S).json()
ok(e.get("department")=="Psixoloji yardım sektoru","3 tələbə təsdiqləyəndə psixoloqa məxfi müraciət")
# 4 söhbətdə rüşvət
res=c.post(f"/api/requests/{r['id']}/chat",json={"text":"Müəllim imtahan üçün pul istəyir"},headers=S).json()
ok(res.get("withheld",{}).get("target")=="ethics","4 rüşvət mesajı: Etika komissiyasına göndərmə təklifi")
e=c.post(f"/api/chat/{res['id']}/escalate",json={"target":"ethics"},headers=S).json()
ok(e.get("department","").startswith("Etika"),"4 təsdiqləyəndə Etika komissiyasına çatır")
ok(c.post(f"/api/chat/{res['id']}/escalate",json={"target":"ethics"},headers=H("telebe2")).status_code==404,"4 başqası bu mesajı göndərə bilmir")
# 5 internetdə hesab siyahısı gizli
os.environ["RENDER"]="1"; app.DEMO_PASSWORD=""
ok(c.get("/api/register-info").json()["demo_password"] is None,"5 Render-də parol və hesab siyahısı göstərilmir")
del os.environ["RENDER"]; app.DEMO_PASSWORD="1234"
# 6 admin psixoloq/etika parolunu sıfırlaya bilmir
st=c.get("/api/admin/staff",headers=A).json()
psy=[u for u in st if u["username"]=="psixoloq"][0]
ok(psy["locked"] and c.post(f"/api/admin/staff/{psy['id']}/reset",headers=A).status_code==403,"6 admin psixoloqun parolunu sıfırlaya bilmir")
eth=[u for u in st if u["username"]=="etika"][0]
ok(c.post(f"/api/admin/staff/{eth['id']}/reset",headers=A).status_code==403,"6 etika hesabı da")
# 7 siyahıda tam mətn yoxdur
long="Təqaüdüm bu ay gəlmədi, bankla danışdım, dedilər universitetdən köçürülməyib, nə edim, çox lazımdır"
c.post("/api/requests",json={"text":long},headers=H("telebe2"))
lst=c.get("/api/requests",headers=M).json()
ok(all(len(x["text"])<=61 for x in lst),"7 siyahıda yalnız qısa hissə; tam mətn açılanda (və jurnala yazılır)")
# 8 kilid: kənar IP-dən 15 səhv, admin öz IP-sindən girir
os.environ["RENDER"]="1"
for i in range(16): c.post("/api/login",json={"username":"admin","password":"yanlis"},headers={"X-Forwarded-For":f"5.5.5.{i}"})
ok(c.post("/api/login",json={"username":"admin","password":"1234"},headers={"X-Forwarded-For":"7.7.7.7"}).status_code==200,"8 kənar cəhdlərdən sonra admin öz IP-sindən daxil olur")
del os.environ["RENDER"]
# 9 PII
m=llm.mask_pii("FIN 5abc12d, vəsiqə AZE1234567")
ok("5abc12d" not in m and "AZE1234567" not in m,"9 kiçik hərfli FİN və sənəd nömrəsi maskalanır")
# 10 dəyişdirilmiş parol restartda qayıtmır
Y=H("yataqxana"); c.post("/api/me/password",json={"old":"1234","new":"MeninParol2026"},headers=Y)
con=app.db(); app.sync_structure(con); con.commit(); con.close()
ok(c.post("/api/login",json={"username":"yataqxana","password":"MeninParol2026"}).status_code==200,"10 DEMO_PASSWORD olsa da dəyişdirilmiş parol qalır")
# 11 gecikmə günü
due=(dt.datetime.combine(dt.date.today()-dt.timedelta(days=2), dt.time(18,0))).isoformat(timespec="minutes")
ok(app.overdue_days({"due_override":due,"status":"İcrada"})==2,"11 müddət 2 gün əvvəl idisə: '2 gün gecikir'")
# komanda hesabları
ok(lms.find_student("team1@example.com")["soyad"]=="Aslanova" and lms.find_student("team2@example.com")["soyad"]=="Nəbiyeva","komanda e-poçtları .env-dən (iki ayrı tələbə)")
ok(app.mail_allowed("team2@example.com"),"komanda ünvanlarına məktub icazəlidir")
# bilet kartı yalnız tələbə biletində
for t in ["Hərbi biletim itib","İmtahan biletləri hələ yoxdur","Metro biletim yoxdur","Konsert bileti itib"]:
    ok(app.online_service(t) is None,"bilet kartı çıxmır: "+t)
ok(app.online_service("Tələbə biletimi itirmişəm")["key"]=="bilet","bilet kartı tələbə biletində çıxır")
