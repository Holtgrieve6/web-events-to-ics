"""Use real SDK HTTP I/O against original local response fixtures, never a cloud key."""
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
import json
from pathlib import Path
import tempfile
import threading
import unittest
from collect import collect,DEFAULT_FORMAT
from observations import load
try:
    from nstdata_ai_crawl import NstDataClient
except ImportError:
    NstDataClient=None


@unittest.skipUnless(NstDataClient,'Install requirements.txt for installed SDK contract tests')
class CaptureTests(unittest.TestCase):
    def run_capture(self,truncated=False,status=200,success=True,inline=False):
        requests=[]
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass
            def do_POST(self):
                requests.append((self.path,json.loads(self.rfile.read(int(self.headers['Content-Length']))),self.headers.get('x-api-key')))
                data={'metadata':{'statusCode':status},'truncated':truncated}
                if inline:data[DEFAULT_FORMAT]='# Fictional Inline\n\nOriginal sample.'
                else:data[DEFAULT_FORMAT+'Ref']='fictional-reference'
                value={'code':200,'err':False,'data':{'id':'fictional-task','status':'completed','success':success,'data':data}}
                self.send_response(200);self.end_headers();self.wfile.write(json.dumps(value).encode())
            def do_GET(self):
                requests.append((self.path,None,self.headers.get('x-api-key')))
                self.send_response(200);self.end_headers();self.wfile.write(b'# Fictional Source\n\nOnly original local test content.\n')
        with ThreadingHTTPServer(('127.0.0.1',0),Handler) as server:
            thread=threading.Thread(target=server.serve_forever,daemon=True);thread.start()
            try:
                with tempfile.TemporaryDirectory() as folder:
                    out=Path(folder)/'capture'
                    with NstDataClient('fictional-test-token',base_url=f'http://127.0.0.1:{server.server_port}') as client:
                        rows=collect(['https://docs.example.test/guide'],out,client)
                    accepted=load(out/'pages.json',DEFAULT_FORMAT)
                    return requests,rows,accepted
            finally:server.shutdown();thread.join()

    def test_reference_http_contract(self):
        requests,rows,(_,accepted,gaps)=self.run_capture()
        self.assertEqual(requests[0][0],'/api/v1/crawl/scrape')
        self.assertEqual(requests[0][1]['formats'],[DEFAULT_FORMAT])
        self.assertTrue(all(item[2]=='fictional-test-token' for item in requests))
        self.assertIn('st=fictional-reference',requests[1][0])
        self.assertEqual(len(accepted),1);self.assertFalse(gaps)

    def test_inline_does_not_download_reference(self):
        requests,_,_=self.run_capture(inline=True)
        self.assertEqual(len(requests),1)

    def test_unknown_truncation_stays_gap(self):
        _,_,(_,accepted,gaps)=self.run_capture(truncated=None)
        self.assertFalse(accepted);self.assertEqual(gaps[0]['reason'],'unaccepted_observation')

    def test_http_404_is_not_accepted_content(self):
        _,_,(_,accepted,gaps)=self.run_capture(status=404)
        self.assertFalse(accepted);self.assertTrue(gaps)

    def test_failed_task_has_no_page_body(self):
        _,rows,(_,accepted,gaps)=self.run_capture(success=False)
        self.assertNotIn('path',rows[0]);self.assertFalse(accepted);self.assertTrue(gaps)


if __name__=='__main__':unittest.main()
