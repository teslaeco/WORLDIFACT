"""Owner-verified WORLDIFACT Epic desktop, isolated from Jupyter APIs."""
import asyncio
import base64
import os
import re
import time
from pathlib import Path

from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
from cryptography.exceptions import InvalidSignature
from tornado import ioloop, web, websocket
from tornado.httpclient import HTTPRequest

ROOT = Path("/workspace/worldifact-private-ui/noVNC-1.6.0")
PREFIX = "/worldifact-edge/"
PUBLIC = "9cgJElL9uIaG8D--Zk9BDdqqCL4vuhzt7rMqGhMk8ok"
KEY = Ed25519PublicKey.from_public_bytes(base64.urlsafe_b64decode(PUBLIC+"="))
MAX_SECONDS = 300
nonces = {}
next_gc = 0
SAFE_NAME = re.compile(r"[a-zA-Z0-9_./-]{1,250}")
SUFFIXES = {".js",".css",".svg",".png",".ico",".json",".ttf",".woff",".mp3",".oga",".jpg",".glb"}
def allowed(path):
    if path in {"worldifact-vnc.html","defaults.json","mandatory.json","websockify","ready"}:
        return True
    chunks=path.split("/")
    return bool(SAFE_NAME.fullmatch(path) and len(chunks)>1 and
                chunks[0] in {"core","app","vendor","worldifact-input"} and
                all(c and not c.startswith(".") for c in chunks) and Path(path).suffix in SUFFIXES)
def authorize(handler):
    global next_gc
    req=handler.request
    def reject():raise web.HTTPError(403)
    path=req.path
    if req.method not in {"GET","HEAD"} or req.query or not path.startswith(PREFIX) or not allowed(path[len(PREFIX):]):reject()
    now=time.time()
    ts=req.headers.get("X-WF-Time","")
    nonce=req.headers.get("X-WF-Nonce","")
    sig=req.headers.get("X-WF-Signature","")
    if not re.fullmatch(r"[0-9]{10}",ts) or abs(now-int(ts))>30 or not re.fullmatch(r"[0-9a-f]{24}",nonce) or not re.fullmatch(r"[A-Za-z0-9_-]{86}",sig): reject()
    if nonce in nonces:reject()
    try:
        KEY.verify(base64.urlsafe_b64decode(sig+"=="), "\n".join(("WF-EPIC-1",ts,nonce,req.method,path)).encode("utf-8"))
    except (ValueError,InvalidSignature):reject()
    if now>=next_gc:
        for old in [key for key,until in nonces.items() if until<now]:nonces.pop(old,None)
        next_gc=now+3
    if len(nonces)>=4096:reject()
    nonces[nonce]=int(ts)+31

class Ready(web.RequestHandler):
    last_probe = 0
    ok = False
    lock = asyncio.Lock()
    def prepare(self):authorize(self)
    @staticmethod
    async def probe():
        ws=await websocket.websocket_connect(HTTPRequest("ws://127.0.0.1:6080/websockify",connect_timeout=2),subprotocols=["binary"])
        pending=bytearray()
        async def take(count):
            while len(pending)<count:
                data=await ws.read_message()
                if not isinstance(data,bytes) or not data or len(data)>4096:raise ValueError("Invalid RFB handshake")
                pending.extend(data)
            value=bytes(pending[:count]);del pending[:count];return value
        try:
            if await take(12)!=b"RFB 003.008\n":return False
            await ws.write_message(b"RFB 003.008\n",binary=True)
            types=await take((await take(1))[0])
            if 1 not in types:return False
            await ws.write_message(b"\x01",binary=True)
            if await take(4)!=bytes(4):return False
            await ws.write_message(b"\x01",binary=True)  # shared ClientInit
            size=await take(4)
            return all(int.from_bytes(size[n:n+2],"big")>0 for n in (0,2))
        finally:ws.close()
    async def get(self):
        cls=type(self)
        async with cls.lock:
            if time.monotonic()-cls.last_probe>2:
                try:cls.ok=await asyncio.wait_for(self.probe(),3.0)
                except Exception:cls.ok=False
                cls.last_probe=time.monotonic()
        self.set_header("Cache-Control","no-store")
        self.set_status(200 if cls.ok else 503)
        self.write({"ready":cls.ok})
    async def head(self):await self.get()

class Files(web.StaticFileHandler):
    def prepare(self):authorize(self)
    def set_extra_headers(self, path):
        self.set_header("Cache-Control","private, no-store")
        self.set_header("X-Content-Type-Options","nosniff")
        self.set_header("Referrer-Policy","no-referrer")

class Config(web.RequestHandler):
    def prepare(self):authorize(self)
    def get(self,which):
        self.set_header("Cache-Control","no-store")
        if which=="defaults":self.write({"resize":"scale","autoconnect":True,"reconnect":True,"reconnect_delay":1200})
        else:self.write({"host":"","path":"websockify","shared":True})
    def head(self,which):self.get(which)

class DesktopSocket(websocket.WebSocketHandler):
    peer=None
    limit=None
    task=None
    def prepare(self):
        if self.request.method!="GET":raise web.HTTPError(405)
        authorize(self)
    def check_origin(self,origin):return origin=="https://worldifact.com"
    def select_subprotocol(self,offered):return "binary" if "binary" in offered else None
    async def open(self):
        self.limit=ioloop.IOLoop.current().call_later(MAX_SECONDS,self.close,1001,"Reconnect to renew access")
        try:
            self.peer=await websocket.websocket_connect(HTTPRequest("ws://127.0.0.1:6080/websockify",connect_timeout=4,request_timeout=6),subprotocols=["binary"],max_message_size=16*1024*1024)
        except Exception:
            self.close(1011,"Desktop unavailable")
            return
        if not self.ws_connection or self.ws_connection.is_closing():
            self.peer.close()
            return
        self.task=asyncio.create_task(self.downstream())
    async def downstream(self):
        try:
            while self.ws_connection and self.peer:
                msg=await self.peer.read_message()
                if not isinstance(msg,bytes):break
                await self.write_message(msg,binary=True)
        except (websocket.WebSocketClosedError, OSError):pass
        finally:
            self.close()
    async def on_message(self,msg):
        if not self.peer or not isinstance(msg,bytes) or len(msg)>1048576:
            self.close(1003,"Binary input required")
            return
        try:await self.peer.write_message(msg,binary=True)
        except (websocket.WebSocketClosedError,OSError):self.close(1011)
    def on_close(self):
        if self.limit:ioloop.IOLoop.current().remove_timeout(self.limit)
        if self.peer:self.peer.close()
        if self.task and not self.task.done():self.task.cancel()

def _jupyter_server_extension_points():return [{"module":"wf_epic_edge"}]
def _load_jupyter_server_extension(server):
    server.web_app.add_handlers(".*", [
        (PREFIX+"websockify",DesktopSocket),
        (PREFIX+"ready",Ready),
        (PREFIX+r"(defaults|mandatory)\.json",Config),
        (PREFIX+"(.*)",Files,{"path":str(ROOT)}),
    ])

