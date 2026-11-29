import json
import re
import threading
import unittest
import urllib.error
import urllib.request
from urllib.parse import urlencode

from src.server import create_server


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


class URLShortenerHTTPTests(unittest.TestCase):
    def setUp(self):
        self.server = create_server("127.0.0.1", 0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def request(self, method, path, body=None, headers=None, opener=None):
        request = urllib.request.Request(
            self.base_url + path,
            data=body,
            headers=headers or {},
            method=method,
        )
        return (opener or urllib.request.build_opener()).open(request, timeout=2)

    def assert_http_error(
        self,
        status,
        method,
        path,
        body=None,
        headers=None,
    ):
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request(method, path, body, headers)
        self.assertEqual(error.exception.code, status)
        error.exception.close()

    def test_home_and_table_pages_are_available(self):
        with self.request("GET", "/") as response:
            self.assertEqual(response.status, 200)
            self.assertIn(b'name="url"', response.read())

        with self.request("GET", "/table") as response:
            body = response.read().decode("utf-8")
            self.assertEqual(response.status, 200)
            self.assertIn("<h1>해시 테이블</h1>", body)
            self.assertIn("버킷 수: 8", body)
            self.assertIn("<th>칸</th><th>연결 리스트</th>", body)
            self.assertIn("비어 있음", body)
            self.assertIn("기본 홈", body)
            self.assertIn("선형 탐지 테이블", body)

    def test_form_shorten_displays_forwarded_short_link(self):
        url = "https://example.com/from-form"
        body = urlencode({"url": url}).encode()

        with self.request(
            "POST",
            "/",
            body,
            {
                "Content-Type": "application/x-www-form-urlencoded",
                "X-Forwarded-Host": "mobile.example.test",
                "X-Forwarded-Proto": "https",
            },
        ) as response:
            page = response.read().decode("utf-8")

        self.assertEqual(response.status, 200)
        self.assertIn("단축 결과", page)
        self.assertIn("원래 URL: <code>https://example.com/from-form</code>", page)
        self.assertIn(
            '짧은 링크: <a href="https://mobile.example.test/0">/0</a>',
            page,
        )

    def test_api_shorten_expand_and_redirect(self):
        url = "https://example.com/api?query=one#part"
        body = json.dumps({"url": url}).encode()
        headers = {
            "Content-Type": "application/json",
            "X-Forwarded-Host": "short.example.test",
            "X-Forwarded-Proto": "https",
        }

        with self.request("POST", "/api/shorten", body, headers) as response:
            self.assertEqual(response.status, 201)
            created = json.loads(response.read())
        self.assertEqual(created["short_url"], f"https://short.example.test/{created['code']}")

        with self.request("POST", "/api/shorten", body, headers) as response:
            self.assertEqual(response.status, 200)
            duplicate = json.loads(response.read())
        self.assertEqual(duplicate, created)

        with self.request("GET", f"/api/expand/{created['code']}") as response:
            self.assertEqual(response.status, 200)
            self.assertEqual(json.loads(response.read()), {"url": url})

        opener = urllib.request.build_opener(NoRedirectHandler)
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request("GET", f"/{created['code']}", opener=opener)
        self.assertEqual(error.exception.code, 302)
        self.assertEqual(error.exception.headers["Location"], url)
        error.exception.close()

    def test_table_shows_chains_links_and_matching_hash_trace(self):
        url = "https://example.com/table-node"
        with self.request(
            "POST",
            "/api/shorten",
            json.dumps({"url": url}).encode(),
            {"Content-Type": "application/json"},
        ) as response:
            code = json.loads(response.read())["code"]

        with self.request(
            "GET",
            "/table",
            headers={
                "X-Forwarded-Host": "table.example.test",
                "X-Forwarded-Proto": "https",
            },
        ) as response:
            page = response.read().decode("utf-8")

        self.assertIn(url, page)
        self.assertIn(f"<code>{code}</code>", page)
        self.assertIn(f'href="/{code}">/{code}</a>', page)
        self.assertIn("→ NULL", page)
        self.assertIn("호너 해시 계산 과정", page)
        matching_rows = [
            (int(bucket_index), contents)
            for bucket_index, contents in re.findall(
                r'<tr><th scope="row">(\d+)</th><td>(.*?)</td></tr>',
                page,
                re.DOTALL,
            )
            if url in contents
        ]
        self.assertEqual(len(matching_rows), 1)
        bucket_index, node_contents = matching_rows[0]
        result_match = re.search(
            r"초기값 0, 버킷 수 8, 결과 (\d+)",
            node_contents,
        )
        self.assertIsNotNone(result_match)
        self.assertEqual(int(result_match.group(1)), bucket_index)

    def test_invalid_requests_return_400_and_unknown_codes_return_404(self):
        headers = {"Content-Type": "application/json"}
        invalid_bodies = (
            b"{",
            b"{}",
            b'{"url":42}',
            b'{"url":"ftp://example.com"}',
        )
        for body in invalid_bodies:
            with self.subTest(body=body):
                self.assert_http_error(
                    400,
                    "POST",
                    "/api/shorten",
                    body,
                    headers,
                )

        self.assert_http_error(400, "GET", "/api/expand/invalid!")
        self.assert_http_error(404, "GET", "/api/expand/ZZZZ")
        self.assert_http_error(405, "GET", "/api/shorten")
        self.assert_http_error(405, "POST", "/api/expand/0", b"")
        self.assert_http_error(405, "DELETE", "/api/shorten", b"{}")
        self.assert_http_error(405, "BREW", "/")


if __name__ == "__main__":
    unittest.main()
