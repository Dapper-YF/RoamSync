"""Temporary local UI host for the isolated acceptance API; no production writes."""
from http.server import ThreadingHTTPServer,SimpleHTTPRequestHandler
import http.client
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
class Handler(SimpleHTTPRequestHandler):
    def __init__(self,*args,**kwargs):super().__init__(*args,directory=str(ROOT/'web/dist'),**kwargs)
    def do_GET(self):
        if self.path.startswith('/api/'):
            return self.proxy()
        if not (ROOT/'web/dist'/self.path.lstrip('/').split('?')[0]).is_file():self.path='/index.html'
        return super().do_GET()
    def do_POST(self):return self.proxy()
    def do_PATCH(self):return self.proxy()
    def proxy(self):
        headers={k:v for k,v in self.headers.items() if k.lower() not in {'host','connection','origin'}}
        headers['x-roamsync-access']='rich-content-local-acceptance'
        body=self.rfile.read(int(self.headers.get('Content-Length',0))) or None
        conn=http.client.HTTPConnection('127.0.0.1',17400,timeout=150)
        conn.request(self.command,self.path,body=body,headers=headers)
        response=conn.getresponse();self.send_response(response.status)
        data=response.read()
        for k,v in response.getheaders():
            if k.lower() not in {'transfer-encoding','content-length','connection'}:self.send_header(k,v)
        self.send_header('Content-Length',str(len(data)));self.end_headers();self.wfile.write(data);conn.close()
    def log_message(self,*args):pass
ThreadingHTTPServer(('127.0.0.1',17401),Handler).serve_forever()
