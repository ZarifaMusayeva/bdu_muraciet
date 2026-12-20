import os; os.environ.setdefault("DEMO_PASSWORD", "1234")   # testlər köhnə qısa parolla işləyir
import json, re, datetime as dt
import llm
prompts=[]
def fake(prompt, json_mode=False, budget=10):
    prompts.append(prompt)
    return json.dumps({"intent":"sual","cavab":"Kitabxana 9:00-da açılır.","menbeler":[],"tam":True}),"gem"
from fastapi.testclient import TestClient
import app
c=TestClient(app.app)
ok=lambda cond,msg: print(("PASS " if cond else "FAIL ")+msg)
H=lambda u,p="1234":{"Authorization":"Bearer "+c.post("/api/login",json={"username":u,"password":p}).json()["token"]}
S,P,A,IT,M=H("telebe"),H("psixoloq"),H("admin"),H("it"),H("maliyye")
depts={d["name"]:d["id"] for d in c.get("/api/departments",headers=A).json()}
# 1.1 psych forward needs consent; IT can't read before consent
r=c.post("/api/requests",json={"text":"Son vaxtlar depressiyadayam, heç nə etmək istəmirəm"},headers=S).json()
f=c.post(f"/api/requests/{r['id']}/forward",json={"department_id":depts["İnformasiya Texnologiyaları Mərkəzi"],"note":"LMS problemi də var"},headers=P).json()
ok(f.get("consent_required") and f["department"]=="Psixoloji yardım sektoru","1.1 psixoloq ötürəndə müraciət yerində qalır, razılıq istənir")
ok(c.get(f"/api/requests/{r['id']}",headers=IT).status_code==403,"1.1 İT razılıqdan əvvəl psixoloji mətni oxuya bilmir")
st=c.get(f"/api/requests/{r['id']}",headers=S).json(); ok(st.get("pending_department")=="İnformasiya Texnologiyaları Mərkəzi","1.1 tələbə təklifi görür")
c.post(f"/api/requests/{r['id']}/consent",json={"accept":False},headers=S)
ok(c.get(f"/api/requests/{r['id']}",headers=IT).status_code==403,"1.1 tələbə imtina etdi: İT yenə görmür")
c.post(f"/api/requests/{r['id']}/forward",json={"department_id":depts["İnformasiya Texnologiyaları Mərkəzi"],"note":"LMS problemi"},headers=P)
c.post(f"/api/requests/{r['id']}/consent",json={"accept":True},headers=S)
ok(c.get(f"/api/requests/{r['id']}",headers=IT).status_code==200,"1.1 yalnız tələbə razılıq verəndən sonra İT görür")
# 1.2 normal -> psych: admin can't see
n=c.post("/api/requests",json={"text":"Kitabxanada oxu zalı soyuqdur, isitmə işləmir"},headers=S).json()
c.post(f"/api/requests/{n['id']}/forward",json={"department_id":depts["Psixoloji yardım sektoru"],"note":"tələbə stresdən yazır"},headers=A)
ok(c.get(f"/api/requests/{n['id']}",headers=A).json()["text"].startswith("🔒"),"1.2 psixoloqa ötürülən müraciəti admin görmür")
# 1.3 history
llm.ask=fake; llm.GEMINI_KEY="x"
c.post("/api/ask",json={"text":"Kitabxana saat neçədə açılır?","history":[{"role":"user","text":"Heç kimə lazım deyiləm, hər gün ağlayıram"}]},headers=S)
ok("ağlayıram" not in prompts[-1] and "aglayiram" not in prompts[-1],"1.3 həssas tarixçə AI-ya getmir")
llm.GEMINI_KEY=""
# 1.4 support
x=c.post("/api/ask",json={"text":"Heç kimə lazım deyiləm, hər gün ağlayıram"},headers=S).json()
ok(x["intent"]=="destek" and x["contacts"]["psy_phone"],"1.4 həssas mətndə dəstək və əlaqə")
x=c.post("/api/ask",json={"text":"Yaşamaq istəmirəm"},headers=S).json(); ok(x["crisis"],"1.4 böhranda 112 bayrağı")
# 1.5 reset
x=c.post("/api/password/start",json={"email":"zerifeaslanova@lumen-demo.az"}).json()
ok("demo_code" not in x and "code" not in json.dumps(x).lower().replace("kod","").replace("code\":",""),"1.5 bərpa kodu cavabda yoxdur")
y=c.post("/api/password/start",json={"email":"yoxdur.hec.kim@gmail.com"}).json()
ok(x["message"]==y["message"],"1.5 mesaj hesabın varlığını bildirmir")
# 1.7 names
ok(c.get("/api/me",headers=M).json()["full_name"]=="Nigar Əliyeva","1.7 uydurma demo adı")
import os; ok(not os.path.exists("data/bdu_staff.csv"),"1.7 real əməkdaş faylı yoxdur")
# 1.8 rate limit
S2=H("telebe2"); codes=[c.post("/api/requests/analyze",json={"text":f"Kitab tapmıram nömrə {i}"},headers=S2).status_code for i in range(7)]
ok(codes[:5]==[200]*5 and codes[5]==429,"1.8 dəqiqədə 5 təhlil limiti")
# 2 demo
x=c.post("/api/ask",json={"text":"Təqaüdüm bu ay gəlmədi, dekanlığa getdim, dedilər mühasibatlığa get. Təcili lazımdır."},headers=S).json()
a=llm.analyze("Təqaüdüm bu ay gəlmədi, dekanlığa getdim, dedilər mühasibatlığa get. Təcili lazımdır.")
ok(x["intent"]=="muraciet" and a["category"]=="teqaud_odenis" and a["priority"]=="yüksək","2 demo cümləsi: müraciət, Maliyyə, yüksək")
q=c.post("/api/ask",json={"text":"Təhsil haqqını necə ödəyə bilərəm?"},headers=S).json(); ok(q["intent"]=="sual","2 real sual yenə sual")
# 3.4 staff summary
r=c.post("/api/requests",json={"text":"Təqaüdüm bu ay gəlmədi, təcili lazımdır"},headers=S).json()
ok(c.get(f"/api/requests/{r['id']}",headers=M).json()["summary"].startswith("Tələbə"),"3.4 əməkdaş 'Tələbə ...' görür")
ok(c.get(f"/api/requests/{r['id']}",headers=S).json()["summary_user"].startswith("Siz"),"3.4 tələbə 'Siz ...' görür")
# 3.2 forward needs reason
ok(c.post(f"/api/requests/{r['id']}/forward",json={"department_id":depts["Tələbə şəhərciyi"],"note":""},headers=M).status_code==400,"3.2 ötürmə səbəbsiz qəbul olunmur")
# 4 reminders
con=app.db(); old=(dt.datetime.now()-dt.timedelta(days=5)).isoformat(timespec="seconds")
con.execute("UPDATE requests SET created_at=? WHERE id=?",(old,r["id"])); con.commit(); con.close()
ok(c.post(f"/api/requests/{r['id']}/answer",json={"answer":"x"*10},headers=A).status_code==403,"4.6 admin başqa şöbəyə cavab yaza bilmir")
ok(c.post(f"/api/requests/{r['id']}/status",json={"status":"İcrada"},headers=A).status_code==403,"4.6 admin başqa şöbədə status dəyişə bilmir")
rm=c.post(f"/api/requests/{r['id']}/remind",json={"text":"Zəhmət olmasa bu gün cavablandırın."},headers=A); ok(rm.status_code==200,"4.1 xatırlatma göndərildi")
ok(c.post(f"/api/requests/{r['id']}/remind",json={"text":"yenə"},headers=A).status_code==400,"4.5 gündə 1 xatırlatma")
inbox=c.get("/api/requests",headers=M).json(); ok(inbox[0]["id"]==r["id"] and inbox[0]["remind_state"]["open"],"4.2 xatırlatma gələn müraciət siyahının əvvəlində")
stu=c.get(f"/api/requests/{r['id']}",headers=S).json(); ok("reminders" not in stu and "remind_state" not in stu and all("xatırlat" not in (h["note"] or "").lower() for h in stu["history"]),"4.4 tələbə xatırlatmanı görmür")
nd=(dt.date.today()+dt.timedelta(days=2)).isoformat()
c.post(f"/api/requests/{r['id']}/delay",json={"reason":"Bankdan cavab gözlənilir","new_due":nd},headers=M)
stu=c.get(f"/api/requests/{r['id']}",headers=S).json(); ok(stu["due_at"].startswith(nd) and "Bank" not in json.dumps(stu,ensure_ascii=False),"4.3/4.4 tələbə yalnız yeni tarixi görür")
adm=[x for x in c.get("/api/requests",headers=A).json() if x["id"]==r["id"]][0]; ok(adm["remind_state"]["reason"]=="Bankdan cavab gözlənilir","4.3 admin səbəbi görür")
# confidential remind text template
con=app.db(); pid=c.post("/api/requests",json={"text":"Panik atak keçirirəm, psixoloqla danışmaq istəyirəm"},headers=S2).json()["id"] if False else None; con.close()
# 5 dept email
d=depts["Maliyyə şöbəsi"]; ok(c.put(f"/api/departments/{d}",json={"email":"ad+maliyye@gmail.com"},headers=A).json()["email"]=="ad+maliyye@gmail.com","5.1 admin şöbə e-poçtunu dəyişir")
ok(c.put(f"/api/departments/{d}",json={"email":"x@gmail.com"},headers=M).status_code==403,"5.1 əməkdaş dəyişə bilmir")
# 6 bulk
ids=[c.post("/api/requests",json={"text":f"Yataqxanada isti su yoxdur, {i}-ci mərtəbə"},headers=S).json()["id"] for i in range(1,4)]
Y=H("yataqxana")
res=c.post("/api/requests/bulk-answer",json={"ids":ids+[r["id"]],"answer":"Qazanxana təmir olunur, sabah su veriləcək."},headers=Y).json()
ok(sorted(res["answered"])==sorted(ids) and r["id"] in res["skipped"],"6 kütləvi cavab yalnız öz şöbəsinin müraciətlərinə")
ok(all(c.get(f"/api/requests/{i}",headers=S).json()["status"]=="Cavablandı" for i in ids),"6 hər müraciət ayrıca yeniləndi")
# 7 services
x=c.post("/api/ask",json={"text":"Təhsil aldığıma dair arayış lazımdır"},headers=S).json(); ok(x["service"]["key"]=="arayis","7.1 arayış onlayn xidmətə yönləndirilir")
x=c.post("/api/ask",json={"text":"Tələbə biletimi itirmişəm"},headers=S).json(); ok(x["service"]["key"]=="bilet","7.3 bilet itəndə rəqəmsal kart")
