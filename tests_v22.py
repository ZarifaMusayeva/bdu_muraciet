import os, json, threading, http.server, sqlite3, shutil
ok=lambda cond,msg: print(("PASS " if cond else "FAIL ")+msg)
# --- fake Ollama ---
calls=[]
class H(http.server.BaseHTTPRequestHandler):
    def do_POST(self):
        body=json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        calls.append(body)
        p=body["prompt"]
        if body.get("format")=="json":
            out=json.dumps({"category":"teqaud_odenis","priority":"yüksək","confidence":0.9,"summary":"Siz təqaüdün gəlmədiyini bildirirsiniz.","summary_user":"Siz təqaüdün gəlmədiyini bildirirsiniz.","summary_staff":"Tələbə təqaüdün gəlmədiyini bildirir."})
        if '"cavab"' in p:
            out=json.dumps({"cavab":("Hörmətli TELEBE_ADI" if "TELEBE_ADI" in p else "Hörmətli Aysel")+", təqaüdünüzün köçürülməsi yoxlanılır, 3 gün ərzində cavab veriləcək. Hörmətlə, Maliyyə şöbəsi.","resmi_melumatdan_istifade":False})
        data=json.dumps({"response":out}).encode()
        self.send_response(200); self.send_header("Content-Type","application/json"); self.end_headers(); self.wfile.write(data)
    def log_message(self,*a): pass
srv=http.server.HTTPServer(("127.0.0.1",11999),H); threading.Thread(target=srv.serve_forever,daemon=True).start()
os.environ.update(AI_MODE="local", OLLAMA_URL="http://127.0.0.1:11999", OLLAMA_MODEL="qwen2.5:7b", GEMINI_API_KEY="fake-should-not-be-used")
# --- old DB with 1234 ---
import app, llm
from fastapi.testclient import TestClient
c=TestClient(app.app)
cloud=[]
llm._gemini=lambda *a,**k: (cloud.append(1), (None,None))[1]
llm._openrouter=lambda *a,**k: (cloud.append(1), (None,None))[1]
lg=lambda u,p: c.post("/api/login",json={"username":u,"password":p})
ok(lg("maliyye@lumen-demo.az","Lumen2026!").status_code==200,"şöbə öz e-poçtu ilə daxil olur")
ok(lg("tetbiqi.dekanliq@lumen-demo.az","Lumen2026!").status_code==200,"fakültə dekanlığı e-poçtla")
ok(lg("muracietler@lumen-demo.az","Lumen2026!").status_code==200,"admin e-poçtla")
ok(lg("aysel.memmedova@lumen-demo.az","Lumen2026!").status_code==200,"demo tələbə e-poçtla")
ok(lg("maliyye","1234").status_code==401,"köhnə '1234' parolu artıq işləmir")
ok(lg("maliyye","Lumen2026!").status_code==200,"köhnə istifadəçi adı da işləyir (geri uyğunluq)")
info=c.get("/api/register-info").json(); ok(info["demo_domain"]=="lumen-demo.az" and info["demo_password"]=="Lumen2026!","giriş səhifəsində demo hesabları göstərilir")
ok(app.send_email("maliyye@lumen-demo.az","x","y") is False,"demo domeninə məktub göndərilmir")
# --- Ollama local ---
st=c.get("/api/ai-status").json(); ok(st["mode"]=="local" and st["gemini"] is False and st["ollama"]=="qwen2.5:7b","ai-status: local rejim, bulud söndürülüb")
S={"Authorization":"Bearer "+lg("aysel.memmedova@lumen-demo.az","Lumen2026!").json()["token"]}
a=c.post("/api/requests/analyze",json={"text":"Təqaüdüm bu ay gəlmədi, FİN kodum 5ABC12D, telefon 050 123 45 67"},headers=S).json()
ok(a.get("engine","").startswith("ollama") or "ollama" in json.dumps(a),"təhlil Ollama ilə edildi ("+str(a.get("engine"))+")")
ok(cloud==[],"local rejimdə bulud AI heç vaxt çağırılmır")
M={"Authorization":"Bearer "+lg("maliyye@lumen-demo.az","Lumen2026!").json()["token"]}
rid=c.post("/api/requests",json={"text":"Təqaüdüm bu ay gəlmədi, FİN kodum 5ABC12D","analysis_id":a.get("analysis_id")},headers=S).json()["id"]
d=c.post(f"/api/requests/{rid}/draft",headers=M).json()
ok(d["draft"].startswith("Hörmətli Aysel, təqaüdünüzün"),"cavab qaralaması Ollama ilə; lokal rejimdə ad modelə gedə bilər (server çıxmır)")
# --- hybrid: Ollama down → cloud with masked text, name placeholder ---
llm.AI_MODE="hybrid"; llm.OLLAMA_URL="http://127.0.0.1:1"
sent=[]
llm._gemini=lambda prompt,json_mode,deadline: (sent.append(prompt), (json.dumps({"cavab":"Hörmətli TELEBE_ADI, təqaüdünüz yoxlanılır, nəticəni 3 gün ərzində bildirəcəyik. Hörmətlə, Maliyyə şöbəsi."}),"gem"))[1]
d=c.post(f"/api/requests/{rid}/draft",headers=M).json()
ok(sent and "Aysel" not in sent[-1] and "5ABC12D" not in sent[-1],"buluda ad və FİN getmir (yer tutucu, maska)")
ok(d["draft"].startswith("Hörmətli Aysel"),"ad cavaba serverdə geri qoyulur")
llm.AI_MODE="cloud"
