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
            self.assertIn("Bucket 0", body)
            self.assertIn("NULL", body)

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
        self.assertIn("Short link created.", page)
        self.assertIn("https://mobile.example.test/0", page)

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
        self.assertIn(f"https://table.example.test/{code}", page)
        self.assertIn("↓ NULL", page)
        match = re.search(
            r"final bucket (\d+) \(actual bucket (\d+)\)",
            page,
        )
        self.assertIsNotNone(match)
        self.assertEqual(match.group(1), match.group(2))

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
