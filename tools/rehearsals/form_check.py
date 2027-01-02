"""Browser regression check using fake identities. No provider or account access."""
import os,threading,sys,tempfile,subprocess,shutil,time
from pathlib import Path
from types import SimpleNamespace
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from tools import plan_host as ui,plan_login as ident
EDGE=Path("C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
executable=str(EDGE)
def simulate(server,route,kind,policy):
    origins=[]
    base="http://127.0.0.1:"+str(server.server_port)
    class Form(ui.Handler if kind=="access" else ident._Callback):
        def send_header(self,k,v):
            if k=="Content-Security-Policy": v+="; script-src 'unsafe-inline'"
            if k=="Referrer-Policy" and policy=="old": v="no-referrer"
            super().send_header(k,v)
        def do_POST(self):
            origins.append(self.headers.get("Origin"))
            super().do_POST()
        def wfile_edit(self,doc):
            return doc.replace(b'<form method="post"',b'<form id="test" method="post"',1).replace(b'</form>',b'</form><script>document.querySelector("button").click()</script>',1)
        def respond(self,body=b"",code=200,media="text/html; charset=utf-8",location=None):
            if not origins and self.path=="/access":
                body=self.wfile_edit(body)
            super().respond(body,code,media,location)
        def _page(self,body,status=200,location=None):
            if not origins and status==200:
                body=self.wfile_edit(body.encode()).decode()
            super()._page(body,status,location)
    server.RequestHandlerClass=Form
    folder=tempfile.mkdtemp(prefix='browser-test-',dir=os.environ['PLE_TEST_DIR'])
    threading.Thread(target=server.serve_forever,daemon=True).start()
    try:
        proc=subprocess.run([executable,'--headless=new','--no-first-run','--no-default-browser-check','--disable-sync','--disable-background-networking','--disable-extensions','--disable-gpu','--user-data-dir='+folder,'--dump-dom',base+route],timeout=25,capture_output=True,creationflags=getattr(subprocess,"CREATE_NO_WINDOW",0))
        print(kind,policy,'exit',proc.returncode,'same origin',origins==[base],'opaque origin',origins==['null'],flush=True)
        assert origins==(['null'] if policy=='old' else [base]),origins
    finally:
        server.shutdown()
        server.server_close()
        shutil.rmtree(folder,ignore_errors=True)
for policy in ('old','fixed'):
    with tempfile.TemporaryDirectory() as folder:
        host=ui.Host(Path(folder),'/unused',[])
        actions=[]
        host.submit=lambda f: actions.append(f.get('action'))
        main=ThreadingHTTPServer(('127.0.0.1',0),ui.Handler)
        main.app,main.authority=host,'127.0.0.1:'+str(main.server_port)
        simulate(main,"/access","access",policy)
        assert actions==([] if policy=="old" else ["connect"])
        host.session._load()
        server=ident._LoginServer(host.session,None,False)
        with patch.object(ident,'_Attempt',return_value=SimpleNamespace(url='/complete')):
            simulate(server,server.start,"picker",policy)
            assert bool(server.attempt)==(policy=='fixed')
