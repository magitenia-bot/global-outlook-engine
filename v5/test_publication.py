import hashlib,io,unittest
from publication import verify
class Reply(io.BytesIO):
    status=200
    def __init__(self,data,url):super().__init__(data);self.url=url
    def geturl(self):return self.url
class PublicationTest(unittest.TestCase):
    def test_exact_bytes_and_retry(self):
        raw=b"shadow report"
        manifest={"relative_path":"editions/test.html","sha256":hashlib.sha256(raw).hexdigest(),"size":len(raw)}
        calls=[]
        def opener(url,timeout):
            calls.append(url)
            return Reply(raw if len(calls)==2 else b"old edition",url)
        r=verify("https://example.com",manifest,opener,lambda _:None)
        self.assertEqual(r["status"],"verified")
        self.assertEqual(len(calls),2)
        r=verify("https://example.com",manifest,lambda url,timeout:Reply(b"old",url),lambda _:None)
        self.assertEqual(r["status"],"verification_failed")
