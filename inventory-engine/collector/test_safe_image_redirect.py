import io
import unittest
from unittest.mock import patch
from safe_image_redirect import fetch_image, validate, public_addresses, ImageFetchError

class Response:
    def __init__(self,status,headers=None,data=b""):
        self.status=status;self.headers=headers or {};self.stream=io.BytesIO(data)
    def getheader(self,k,default=None):return self.headers.get(k,default)
    def read1(self,n):return self.stream.read(n)

class SecurityTests(unittest.TestCase):
    def run_chain(self,responses,url="https://images.example.com/a.jpg"):
        calls=[]
        def connection(host,addresses,timeout):
            calls.append(host)
            class Conn:
                sock=None
                def request(self,*args,**kwargs):pass
                def getresponse(self):return responses.pop(0)
                def close(self):pass
            return Conn()
        self.calls=calls
        return fetch_image(url,set(),connection=connection,resolver=lambda h:[])
    def test_same_host_redirect(self):
        self.assertEqual(self.run_chain([Response(302,{"Location":"/b.jpg"}),Response(200,{"Content-Type":"image/jpeg"},b"fixture")]),(b"fixture",1))
    def test_unknown_host_not_contacted(self):
        with self.assertRaisesRegex(ImageFetchError,"redirect_host_review"):
            self.run_chain([Response(302,{"Location":"https://other.example.com/a.jpg"})])
        self.assertEqual(self.calls,["images.example.com"])
    def test_invalid_urls(self):
        for url in ["http://images.example.com/a","https://127.0.0.1/a","https://user:pass@images.example.com/a","https://images.example.com:8443/a","https://images.example.com/a#x"]:
            with self.assertRaises(ImageFetchError):validate(url)
    def test_private_dns(self):
        with patch("safe_image_redirect.socket.getaddrinfo",return_value=[(2,1,6,"",("127.0.0.1",443))]):
            with self.assertRaisesRegex(ImageFetchError,"nonpublic_dns"):public_addresses("images.example.com")
    def test_loop(self):
        with self.assertRaisesRegex(ImageFetchError,"redirect_loop"):
            self.run_chain([Response(302,{"Location":"/a.jpg"})])
    def test_html_rejected(self):
        with self.assertRaisesRegex(ImageFetchError,"invalid_image_response"):
            self.run_chain([Response(200,{"Content-Type":"text/html"},b"not image")])
    def test_denial(self):
        with self.assertRaisesRegex(ImageFetchError,"403"):
            self.run_chain([Response(403)])
    def test_limit(self):
        with self.assertRaisesRegex(ImageFetchError,"redirect_limit"):
            self.run_chain([Response(302,{"Location":"/"+str(i)+".jpg"}) for i in range(4)])
if __name__=="__main__":unittest.main()
