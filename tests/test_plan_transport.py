"""Subscription gates and protocol using synthetic replies only."""
import io
import json
import tempfile
import os
import threading
import time
import gzip
import zlib
import http.client
from urllib.request import urlopen
import unittest
from pathlib import Path
from unittest.mock import patch
from tools import plan_host as host
from tools import plan_wire as wire
from plan_response import payload, InvalidTurn

MODEL="offline-fixture"


class ClientPrefix(unittest.TestCase):
    def test_metrics_do_not_record_content(self):
        with tempfile.TemporaryDirectory() as folder:
            app=host.Host(Path(folder),"/unused",[],context_study=True)
            row=app.state["runs"][0]
            for header,items in (("a",["first"]), ("a",["first","second"]),
                                 ("a",["first","changed"]), ("b",["first","changed","third"])):
                app.observe_prefix(dict(tools=[header],input=items),row)
            self.assertEqual(row["prefix_checks"],3)
            self.assertEqual(row["header_changes"],1)
            self.assertEqual(row["prefix_matches"],1)
            self.assertNotIn("second",json.dumps(app.state))
            self.assertNotIn("changed",repr(app.prefix))


def fixture_http(body,media=None,encoding=None):
    """Real stdlib header processing on a local in-memory HTTP response."""
    head=b"HTTP/1.1 200 OK\r\n"
    if media:
        head+=b"Content-Type: "+media.encode()+b"\r\n"
    if encoding:
        head+=b"Content-Encoding: "+encoding.encode()+b"\r\n"
    head+=b"Content-Length: "+str(len(body)).encode()+b"\r\n\r\n"
    class Input:
        def makefile(self,*args):
            return io.BytesIO(head+body)
    response=http.client.HTTPResponse(Input())
    response.begin()
    return response

def synthetic(body):
    usage=dict(input_tokens=20,output_tokens=10,total_tokens=30)
    if body.get("tool_choice")=="required":
        item=dict(type="function_call",name="read_sample",call_id="call_test",arguments="{}")
    else:
        item=dict(type="message",content=[dict(type="output_text",text=body["input"][-1].get("output","OK"))])
    return dict(output=[item],status="completed",model=MODEL,usage=usage)


class Protocol(unittest.TestCase):
    def setUp(self):
        self.body=payload(MODEL,[{"role":"system","content":"Test."}],[])
        self.path="/v1/responses"

    def test_supported(self):
        data=wire.convert(self.path,self.body,MODEL)
        self.assertEqual(data["input"][0]["role"],"developer")
        mime,raw=wire.encode_result(self.path,self.body,synthetic(data))
        self.assertEqual(mime,"text/event-stream")
        self.assertEqual(wire.read_events(io.BytesIO(raw)),synthetic(data))

    def test_event_payload_not_label(self):
        done=synthetic(self.body)
        _,raw=wire.encode_result(self.path,self.body,done)
        for media in [None,"application/octet-stream","text/plain","text/event-stream; charset=utf-8","application/json"]:
            with self.subTest(media=media):
                reply=fixture_http(b"\xef\xbb\xbf: hello\r\n\r\n"+raw.replace(b"\n",b"\r\n"),media)
                meta={}
                self.assertEqual(wire.read_reply(reply,meta),done)
                self.assertEqual(meta["framing"],"SSE")

    def test_encoded_and_multiline(self):
        done=synthetic(self.body)
        json_data=json.dumps(dict(type="response.completed",response=done),indent=2).encode()
        sse=b"event: response.completed\ndata: "+json_data.replace(b"\n",b"\ndata: ")+b"\n\n"
        for enc,compress in [("gzip",gzip.compress),("deflate",zlib.compress)]:
            reply=fixture_http(compress(sse),"application/octet-stream",enc)
            self.assertEqual(wire.read_reply(reply,{}),done)
        for body in [json_data,b'{"type":"response.created"}\n'+json_data]:
            self.assertEqual(wire.read_reply(fixture_http(body,"application/json"),{}),done)

    def test_reject_wrong_bodies(self):
        for bad in [b"",b'{"object":"response","status":"completed","output":[]}',
                    b'{"type":"response.completed","response":{"status":"incomplete"}}',
                    b'data: {"type":"response.function_call_arguments.delta"}\n\n',
                    b'data: {"type":"response.failed"}\n\n',b'<html>secret-fixture</html>',
                    b'{"error":{"code":"secret-fixture","message":"secret-fixture"}}',
                    b'{"type":"response.completed","response": null}',b'data: {bad\n\n']:
            with self.subTest(size=len(bad)),self.assertRaises(wire.ReplyFormat) as ctx:
                wire.read_reply(fixture_http(bad,"application/json"),{})
            self.assertNotIn("secret-fixture",str(ctx.exception))

    def test_wrong_media_quota_at_end(self):
        data=b'data: {"type":"response.created"}\n\ndata: {"type":"response.failed","response":{"error":{"code":"subscription_sharing_usage_limit_exceeded"}}}\n\n'
        with self.assertRaisesRegex(wire.Halt,"usage limit"):
            wire.read_reply(fixture_http(data,"application/octet-stream"),{})

    def test_refuse_unavailable(self):
        for changes in (dict(model="other"),dict(stream=False),dict(store=True),dict(temperature=0),
                        dict(max_output_tokens=4096),dict(tools=[{"type":"web_search"}])):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                wire.convert(self.path,{**self.body,**changes},MODEL)
        with self.assertRaises(ValueError):
            wire.convert("/v1/completions",self.body,MODEL)

    def test_pinned_probe(self):
        path="/v1/chat/completions"
        msg=dict(model=MODEL,messages=[dict(role="user",content="Reply with the word OK.")])
        result=wire.convert(path,msg,MODEL)
        media,data=wire.encode_result(path,msg,synthetic(result))
        self.assertEqual(json.loads(data)["choices"][0]["message"]["content"],"OK")
        msg["messages"][0]["content"]="other"
        with self.assertRaises(ValueError):
            wire.convert(path,msg,MODEL)

    def test_usage_exhausted_or_truncated(self):
        first=b'data: {"type":"response.function_call_arguments.delta","delta":"partial"}\n\n'
        for tail in [b"",b"data: [DONE]\n",b'data: {"type":"error","code":"subscription_sharing_usage_limit_exceeded"}\n',
                     b'data: {"type":"response.incomplete"}\n']:
            with self.assertRaises(wire.Halt):
                wire.read_events(io.BytesIO(first+tail))


class Access(unittest.TestCase):
    def setUp(self):
        folder=tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.app=host.Host(Path(folder.name),"/unused",[])
        self.app.models={MODEL:"Test"}
        self.app.setup={}
        self.app.state["model"]=MODEL
        self.body=payload(MODEL,[dict(role="user",content="probe")],[])

    def unlock(self):
        self.app.connected=self.app.started=True
        self.app.state["billing"]="Included only · confirmed"

    def test_login_alone_insufficient(self):
        with patch.object(host,"api") as call:
            for connected in (False,True):
                self.app.connected=connected
                with self.assertRaises(wire.Halt):
                    self.app.invoke(self.body)
            for missing in ("background","included","model"):
                form=dict(action="start",background="yes",included="yes",model=MODEL)
                del form[missing]
                with self.assertRaises(ValueError):
                    self.app.submit(form)
            self.unlock()
            self.app.stop.set()
            with self.assertRaises(wire.Halt):
                self.app.invoke(self.body)
            call.assert_not_called()

    def test_qualification(self):
        self.unlock()
        with patch.object(host,"api",side_effect=lambda s,b: synthetic(b)):
            host.qualify(self.app.invoke,MODEL)
        self.assertEqual(self.app.actual,MODEL)
        self.assertEqual(self.app.setup["requests"],2)
        self.assertEqual(self.app.setup["inputs"],40)
        self.assertEqual(self.app.setup["outputs"],20)
        self.assertTrue(all("outputs" not in r for r in self.app.state["runs"]))

    def test_live_http_reader_through_qualification(self):
        self.unlock()
        self.app.session.headers=lambda:{"Authorization":"Bearer synthetic-fixture"}
        with patch.object(host.http.client,"HTTPSConnection") as ctor:
            conn=ctor.return_value
            def respond():
                body=json.loads(conn.request.call_args.args[2])
                self.assertTrue(body["stream"])
                self.assertFalse(body["store"])
                _,raw=wire.encode_result("/v1/responses",body,synthetic(body))
                return fixture_http(raw,"application/octet-stream")
            conn.getresponse.side_effect=respond
            host.qualify(self.app.invoke,MODEL)
            self.assertEqual(conn.request.call_count,2)
        self.assertEqual(self.app.setup["outputs"],20)
        self.assertIn("SSE",self.app.last_transport)

    def test_rejected_format_stays_signed_in(self):
        self.unlock()
        self.app.session.headers=lambda:{"Authorization":"Bearer synthetic-fixture"}
        with patch.object(host.http.client,"HTTPSConnection") as ctor:
            conn=ctor.return_value
            conn.getresponse.return_value=fixture_http(b"<html>secret-fixture</html>","text/html")
            self.app.handle(self.app.run)
            conn.request.assert_called_once()
        self.assertEqual(self.app.state["phase"],"Paused")
        self.assertTrue(self.app.connected)
        self.assertFalse(self.app.started)
        self.assertIn("text/html",self.app.state["message"])
        self.assertNotIn(b"secret-fixture",self.app.snapshot[0])
        self.assertNotIn(b"Bearer",self.app.snapshot[0])
        self.assertIn(b"Start qualification and trials",host.access_page(self.app))
        with self.assertRaises(wire.Halt):
            self.app.invoke(self.body)

    @unittest.skipUnless(os.name=="nt","Windows file sharing semantics")
    def test_locked_snapshots_do_not_interrupt_qualification(self):
        self.unlock()
        a=self.app
        folder=a.folder/"public"
        a.state["setup"]=a.setup
        with host.ThreadingHTTPServer(("127.0.0.1",0),host.Handler) as server:
            server.app=a
            server.authority=f"127.0.0.1:{server.server_port}"
            threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                with (folder/"status.json").open("rb"),(folder/"index.html").open("rb"),patch.object(
                        host,"api",side_effect=lambda s,b: synthetic(b)) as call:
                    a.update("Synthetic only",phase="Qualification")
                    host.qualify(a.invoke,MODEL)
                    self.assertTrue(a.disk_stale)
                    self.assertEqual(call.call_count,2)
                    base="http://"+server.authority
                    with urlopen(base+"/status.json",timeout=3) as data:
                        self.assertEqual(json.load(data)["setup"]["requests"],2)
                    with urlopen(base+"/",timeout=3) as page:
                        self.assertIn(b"Synthetic only",page.read())
                a.update("Latest snapshot",phase="Ready")
                until=time.monotonic()+5
                while a.disk_stale and time.monotonic()<until:
                    time.sleep(.05)
                self.assertFalse(a.disk_stale)
                self.assertEqual(json.loads((folder/"status.json").read_text())["phase"],"Ready")
                self.assertIn("Latest snapshot",(folder/"index.html").read_text(encoding="utf8"))
                self.assertEqual(call.call_count,2)
            finally:
                server.shutdown()

    def test_local_error_before_dispatch_keeps_session(self):
        self.unlock()
        with patch.object(host,"qualify",side_effect=PermissionError(13,"private contents")):
            self.app.handle(self.app.run)
        self.assertFalse(self.app.started)
        self.assertTrue(self.app.connected)
        self.assertNotIn("private contents",self.app.state["message"])
        self.assertIn("code 13",self.app.state["message"])

    def test_picker_fallback_stays_off_monitor(self):
        self.app.busy=True
        def login(open_url,cancel,on_stage):
            self.assertTrue(open_url("http://127.0.0.1:10000/start/fixture-private"))
            on_stage("picker")
            self.assertIn(b"fixture-private",host.access_page(self.app))
            self.assertNotIn("fixture-private",(self.app.folder/"public/status.json").read_text("utf8"))
            on_stage("provider")
            self.assertNotIn(b"fixture-private",host.access_page(self.app))
            cancel.set()
        with patch.object(self.app.session,"login",side_effect=login),patch.object(host.webbrowser,"open",return_value=False):
            with self.assertRaises(wire.Halt):
                self.app.connect()
        self.assertIsNone(self.app.picker)
        self.assertFalse(self.app.started)

    def test_stop_after_partial(self):
        self.unlock()
        for change,exc in [(dict(usage=None),InvalidTurn),(dict(model="other"),wire.Halt)]:
            self.app.setup={}
            self.app.actual=MODEL
            with patch.object(host,"api",return_value={**synthetic(self.body),**change}):
                with self.assertRaises(exc):
                    self.app.invoke(self.body)
            self.assertIsNone(self.app.setup["outputs"])

    def test_no_automatic_retry(self):
        self.unlock()
        with patch.object(host,"api",side_effect=TimeoutError) as call:
            with self.assertRaises(TimeoutError):
                self.app.invoke(self.body)
            call.assert_called_once()
        self.assertIsNone(self.app.setup["outputs"])

    def test_quota_pauses_and_disconnects(self):
        self.unlock()
        with patch.object(host,"api",side_effect=wire.Halt("Usage or rate limit reached")) as call:
            self.app.handle(self.app.run)
            call.assert_called_once()
        self.assertFalse(self.app.connected)
        self.assertEqual(self.app.state["phase"],"Paused")
        self.assertTrue(all(r["status"] in ("queued","conditional") for r in self.app.state["runs"]))
