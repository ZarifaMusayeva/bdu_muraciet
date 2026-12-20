import os; os.environ.setdefault("DEMO_PASSWORD", "1234")   # testlər köhnə qısa parolla işləyir
from fastapi.testclient import TestClient
import app
c=TestClient(app.app)
ok=lambda cond,msg: print(("PASS " if cond else "FAIL ")+msg)
H=lambda u:{"Authorization":"Bearer "+c.post("/api/login",json={"username":u,"password":"1234"}).json()["token"]}
S,S2,A,P,IT,M,D=H("telebe"),H("telebe2"),H("admin"),H("psixoloq"),H("it"),H("maliyye"),H("dekanliq")
dep={d["name"]:d["id"] for d in c.get("/api/departments",headers=A).json()}
r=c.post("/api/requests",json={"text":"Tələbə biletimi itirmişəm, sabah imtahanım var, içəri buraxmırlar"},headers=S).json()
rid=r["id"]; dname=r["department"]
ok(r["priority"]=="yüksək","Bilet itib + sabah imtahan → yüksək ("+dname+")")
full=c.get(f"/api/requests/{rid}",headers=S).json(); ok(full["chat"]["enabled"],"təcili müraciətdə söhbət avtomatik açıqdır")
uname={v:k for k,v in [("dekanliq","Dekanlıq"),]}
# find a staff user of that dept
con=app.db(); su=con.execute("SELECT username FROM users u JOIN departments d ON d.id=u.department_id WHERE d.name=? AND role='staff' LIMIT 1",(dname,)).fetchone()[0]; con.close()
ST=H(su)
ok(c.post(f"/api/requests/{rid}/chat",json={"text":"Salam, sabah 10-da imtahanım var"},headers=S).status_code==200,"tələbə yazır")
inbox=c.get("/api/requests",headers=ST).json(); ok(inbox[0]["id"]==rid and inbox[0]["chat_unread"]==1,"şöbədə yeni mesaj siyahının başında, sayı 1")
g=c.get(f"/api/requests/{rid}/chat",headers=ST).json(); ok(len(g["messages"])==1,"şöbə mesajı oxuyur")
ok([x for x in c.get("/api/requests",headers=ST).json() if x["id"]==rid][0]["chat_unread"]==0,"oxunandan sonra sayı 0")
c.post(f"/api/requests/{rid}/chat",json={"text":"Dekanlığa yaxınlaşın, müvəqqəti arayış verəcəyik"},headers=ST)
st=c.get(f"/api/requests/{rid}",headers=S).json(); ok(st["status"]=="İcrada","şöbə yazanda status İcrada olur")
g=c.get(f"/api/requests/{rid}/chat",headers=S).json(); ok(g["messages"][-1]["author"]==dname,"tələbə əməkdaş adını yox, şöbəni görür")
ok(c.get(f"/api/requests/{rid}/chat?after={g['messages'][-1]['id']}",headers=S).json()["messages"]==[],"after= ilə yalnız yeni mesajlar")
ok(any(n["status"]=="Mesaj" for n in c.get("/api/notifications",headers=S).json()),"tələbəyə bildiriş gəlir")
ok(c.get(f"/api/requests/{rid}/chat",headers=S2).status_code==403,"başqa tələbə oxuya bilmir")
ok(c.get(f"/api/requests/{rid}/chat",headers=IT).status_code==403,"başqa şöbə oxuya bilmir")
ok(c.get(f"/api/requests/{rid}/chat",headers=A).status_code==403,"admin başqa şöbənin söhbətini oxumur")
# not urgent -> closed, staff can open
n=c.post("/api/requests",json={"text":"Kitabxanada oxu zalının iş saatını öyrənmək istəyirəm, cədvəl lazımdır"},headers=S).json()
ok(c.post(f"/api/requests/{n['id']}/chat",json={"text":"salam"},headers=S).status_code==400,"adi müraciətdə söhbət bağlıdır")
con=app.db(); su2=con.execute("SELECT username FROM users u JOIN departments d ON d.id=u.department_id WHERE d.name=? AND role='staff' LIMIT 1",(n["department"],)).fetchone()[0]; con.close()
ok(c.post(f"/api/requests/{n['id']}/chat/open",json={"open":True},headers=S).status_code==403,"tələbə söhbəti özü aça bilmir")
c.post(f"/api/requests/{n['id']}/chat/open",json={"open":True},headers=H(su2))
ok(c.post(f"/api/requests/{n['id']}/chat",json={"text":"salam"},headers=S).status_code==200,"şöbə açandan sonra adi müraciətdə də yazmaq olur")
# closed -> 400
c.post(f"/api/requests/{rid}/answer",json={"answer":"Müvəqqəti arayış hazırdır, dekanlıqdan götürün."},headers=ST)
c.post(f"/api/requests/{rid}/status",json={"status":"Bağlandı"},headers=ST)
ok(c.post(f"/api/requests/{rid}/chat",json={"text":"sağ olun"},headers=S).status_code==400,"bağlanmış müraciətdə yazmaq olmur")
ok(len(c.get(f"/api/requests/{rid}/chat",headers=S).json()["messages"])==2,"amma köhnə yazışma oxunur")
# psych chat stays private after consent forward
p=c.post("/api/requests",json={"text":"Özümə zərər vermək fikirləri gəlir, çox pis hiss edirəm"},headers=S).json()
ok(p["department"]=="Psixoloji yardım sektoru" and c.get(f"/api/requests/{p['id']}",headers=S).json()["chat"]["enabled"],"psixoloji təcili müraciətdə psixoloqla söhbət")
c.post(f"/api/requests/{p['id']}/chat",json={"text":"Gizli şəxsi məlumat"},headers=S)
ok(c.get(f"/api/requests/{p['id']}/chat",headers=A).status_code==403,"admin psixoloji söhbəti görmür")
c.post(f"/api/requests/{p['id']}/forward",json={"department_id":dep["İnformasiya Texnologiyaları Mərkəzi"],"note":"LMS parolu da itib"},headers=P)
c.post(f"/api/requests/{p['id']}/consent",json={"accept":True},headers=S)
c.post(f"/api/requests/{p['id']}/chat/open",json={"open":True},headers=IT)
g=c.get(f"/api/requests/{p['id']}/chat",headers=IT).json()
ok(all("Gizli" not in m["text"] for m in g["messages"]),"razılıqla ötürüləndə yeni şöbə psixoloqla yazışmanı görmür")
ok(len(c.get(f"/api/requests/{p['id']}/chat",headers=S).json()["messages"])==1,"tələbə öz yazışmasını görür")
ok(c.post(f"/api/requests/{rid}/chat",json={"text":"x"*1001},headers=S).status_code==422,"1000 simvoldan uzun mesaj qəbul olunmur")
# Sadə "biletimi itirmişəm" (orta prioritet) da təcili söhbət açır
b=c.post("/api/requests",json={"text":"Tələbə biletimi itirmişəm, yenisi lazımdır"},headers=S2).json()
ok(c.get(f"/api/requests/{b['id']}",headers=S2).json()["chat"]["enabled"],"itən bilet (prioritet "+b["priority"]+") → söhbət açıqdır")
o=c.post("/api/requests",json={"text":"Biletimi oğurlayıblar, nə etməliyəm"},headers=S2).json()
ok(c.get(f"/api/requests/{o['id']}",headers=S2).json()["chat"]["enabled"],"oğurlanan bilet → söhbət açıqdır")
# Söhbət → yekun cavab
import llm
q=c.post("/api/requests",json={"text":"Tələbə biletim itib, təcili lazımdır, nə edim"},headers=H("telebe3") if False else S2).json()
qid=q["id"]
con=app.db(); qsu=con.execute("SELECT username FROM users u JOIN departments d ON d.id=u.department_id WHERE d.name=? AND role='staff' LIMIT 1",(q["department"],)).fetchone()[0]; con.close()
QS=H(qsu)
ok(c.post(f"/api/requests/{qid}/chat/summary",headers=QS).status_code==400,"şöbə yazmayıbsa: 400")
c.post(f"/api/requests/{qid}/chat",json={"text":"Bileti itirmişəm, yeniləmək olar?"},headers=S2)
c.post(f"/api/requests/{qid}/chat",json={"text":"Sabah şəxsiyyət vəsiqəsi ilə gəlin, ödəniş edib qeydiyyatdan keçin"},headers=QS)
d=c.post(f"/api/requests/{qid}/chat/summary",headers=QS).json()
ok(d["draft"].startswith("Canlı söhbətdə cavablandırıldı") and "vəsiqəsi" in d["draft"] and d["engine"]=="qaydalar","AI-sız: şöbənin mesajından cavab")
seen=[]
llm.GEMINI_KEY="x"; llm.ask=lambda p, **k: (seen.append(p), ("Sabah şəxsiyyət vəsiqəsi ilə dekanlığa gəlin. Hörmətlə, dekanlıq.","g"))[1]
d=c.post(f"/api/requests/{qid}/chat/summary",headers=QS).json()
ok(d["engine"]=="ai" and d["draft"].startswith("Canlı söhbətdə cavablandırıldı: Sabah"),"AI ilə: prefiks əlavə olunur")
ok(c.post(f"/api/requests/{qid}/chat/summary",headers=S2).status_code==403,"tələbə bu əməliyyatı edə bilməz")
# psixoloji söhbət AI-ya getmir
ps=c.post("/api/requests",json={"text":"Çox pis hiss edirəm, özümə zərər vermək fikri gəlir, kömək edin"},headers=S2).json()
c.post(f"/api/requests/{ps['id']}/chat",json={"text":"Gizli dərdim var"},headers=S2)
c.post(f"/api/requests/{ps['id']}/chat",json={"text":"Sabah saat 11-də görüşək"},headers=P)
n0=len(seen); d=c.post(f"/api/requests/{ps['id']}/chat/summary",headers=P).json()
ok(len(seen)==n0 and d["engine"]=="qaydalar" and "Gizli" not in d["draft"],"psixoloji söhbət xarici AI-ya getmir, tələbənin sözləri cavaba düşmür")
llm.GEMINI_KEY=""
