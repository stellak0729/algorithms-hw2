import threading
import unittest
import urllib.error
import urllib.request
from urllib.parse import urlencode

from src.server import create_server


class NoRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, new_url):
        return None


class LinearURLShortenerHTTPTests(unittest.TestCase):
    def setUp(self):
        self.server = create_server("127.0.0.1", 0)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base_url = f"http://127.0.0.1:{self.server.server_address[1]}"

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join(timeout=2)

    def request(self, method, path, body=None, opener=None):
        request = urllib.request.Request(
            self.base_url + path,
            data=body,
            headers=(
                {"Content-Type": "application/x-www-form-urlencoded"}
                if body is not None
                else {}
            ),
            method=method,
        )
        return (opener or urllib.request.build_opener()).open(request, timeout=2)

    def submit_url(self, path, url):
        return self.request(
            "POST",
            path,
            urlencode({"url": url}).encode(),
        )

    def test_both_home_pages_show_navigation_and_korean_forms(self):
        for path, title, action in (
            ("/", "URL 단축기", "/"),
            ("/linear", "선형 탐지 URL 단축기", "/linear"),
        ):
            with self.subTest(path=path):
                with self.request("GET", path) as response:
                    page = response.read().decode("utf-8")

                self.assertEqual(response.status, 200)
                self.assertIn(f"<h1>{title}</h1>", page)
                self.assertIn("기본 홈", page)
                self.assertIn("기본 해시 테이블", page)
                self.assertIn("선형 탐지 홈", page)
                self.assertIn("선형 탐지 테이블", page)
                self.assertIn(f'<form action="{action}" method="post">', page)
                self.assertIn("원래 URL", page)
                self.assertIn("줄이기", page)

    def test_tables_render_separate_shortener_data_in_korean(self):
        url = "https://example.com/separate"
        with self.submit_url("/", url) as response:
            chain_result = response.read().decode("utf-8")
        with self.submit_url("/linear", url) as response:
            linear_result = response.read().decode("utf-8")

        _, linear_home_slot = self.server.linear_shortener.url_hash_trace(url)
        colliding_url = None
        for index in range(1000):
            candidate = f"https://example.com/candidate/{index}"
            if (
                self.server.linear_shortener.url_hash_trace(candidate)[1]
                == linear_home_slot
            ):
                colliding_url = candidate
                break
        if colliding_url is None:
            self.fail("could not find a URL with the same home slot")
        with self.submit_url("/linear", colliding_url):
            pass

        self.assertIn("단축 결과", chain_result)
        self.assertIn(f"원래 URL: <code>{url}</code>", chain_result)
        self.assertIn(
            f'짧은 링크: <a href="{self.base_url}/0">/0</a>',
            chain_result,
        )
        self.assertIn("다른 URL 줄이기", chain_result)
        self.assertIn("단축 결과", linear_result)
        self.assertIn(f"원래 URL: <code>{url}</code>", linear_result)
        self.assertIn(
            f'짧은 링크: <a href="{self.base_url}/linear/s/0">'
            "/linear/s/0</a>",
            linear_result,
        )
        self.assertIn("다른 URL 줄이기", linear_result)
        self.assertEqual(self.server.shortener.expand("0"), url)
        self.assertEqual(self.server.linear_shortener.expand("0"), url)

        with self.request("GET", "/table") as response:
            chain_table = response.read().decode("utf-8")
        with self.request("GET", "/linear/table") as response:
            linear_table = response.read().decode("utf-8")

        self.assertIn("<h1>해시 테이블</h1>", chain_table)
        self.assertIn("버킷 수: 8", chain_table)
        self.assertIn("<th>칸</th><th>연결 리스트</th>", chain_table)
        self.assertIn(f"URL: <code>{url}</code>", chain_table)
        self.assertIn("코드: <code>0</code>", chain_table)
        self.assertIn("짧은 링크: <a href=\"/0\">/0</a>", chain_table)
        self.assertIn("호너 해시 계산 과정", chain_table)
        self.assertIn("초기값 0, 버킷 수 8, 결과", chain_table)
        self.assertIn("비어 있음", chain_table)
        self.assertIn("→ NULL", chain_table)
        for navigation_label in (
            "기본 홈",
            "기본 해시 테이블",
            "선형 탐지 홈",
            "선형 탐지 테이블",
        ):
            self.assertIn(navigation_label, chain_table)

        self.assertIn("<h1>선형 탐지 해시 테이블</h1>", linear_table)
        self.assertIn("버킷 수: 8", linear_table)
        self.assertIn("<th>칸</th><th>선형 탐지</th>", linear_table)
        self.assertIn("URL: ", linear_table)
        self.assertIn("코드: <code>0</code>", linear_table)
        self.assertIn("짧은 링크: <a href=\"/linear/s/0\">/linear/s/0</a>", linear_table)
        self.assertIn("홈 칸: ", linear_table)
        self.assertIn(
            f"들른 칸: {linear_home_slot} → {(linear_home_slot + 1) % 8}",
            linear_table,
        )
        self.assertIn("호너 해시 계산 과정", linear_table)
        self.assertIn("초기값 0, 버킷 수 8, 결과", linear_table)
        self.assertIn("비어 있음", linear_table)
        for navigation_label in (
            "기본 홈",
            "기본 해시 테이블",
            "선형 탐지 홈",
            "선형 탐지 테이블",
        ):
            self.assertIn(navigation_label, linear_table)

    def test_linear_short_link_redirects_to_original_url(self):
        url = "https://example.com/linear-redirect"
        with self.submit_url("/linear", url):
            pass

        opener = urllib.request.build_opener(NoRedirectHandler)
        with self.assertRaises(urllib.error.HTTPError) as error:
            self.request("GET", "/linear/s/0", opener=opener)

        self.assertEqual(error.exception.code, 302)
        self.assertEqual(error.exception.headers["Location"], url)
        error.exception.close()


if __name__ == "__main__":
    unittest.main()
