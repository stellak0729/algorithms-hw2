"""HTTP server for the in-memory URL shortener."""

from __future__ import annotations

import argparse
import json
from collections.abc import Iterator, Mapping
from html import escape
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
import sys
from urllib.parse import parse_qsl, urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.shortener import URLShortener


MAX_REQUEST_BODY = 16_384


class _JSONObject(Mapping[str, object]):
    def __init__(self, pairs: list[tuple[str, object]]):
        self._pairs = tuple(pairs)

    def __getitem__(self, key: str) -> object:
        for name, value in reversed(self._pairs):
            if name == key:
                return value
        raise KeyError(key)

    def __iter__(self) -> Iterator[str]:
        seen: list[str] = []
        for name, _ in self._pairs:
            if name not in seen:
                seen.append(name)
                yield name

    def __len__(self) -> int:
        return sum(1 for _ in self)


class URLShortenerHTTPServer(ThreadingHTTPServer):
    allow_reuse_address = True
    daemon_threads = True

    def __init__(self, server_address: tuple[str, int]):
        self.shortener = URLShortener()
        self.linear_shortener = URLShortener(table="linear")
        super().__init__(server_address, URLShortenerRequestHandler)


class URLShortenerRequestHandler(BaseHTTPRequestHandler):
    server: URLShortenerHTTPServer

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/":
            self._send_html(HTTPStatus.OK, self._home_page())
            return
        if path == "/linear":
            self._send_html(
                HTTPStatus.OK,
                self._home_page(linear=True),
            )
            return
        if path == "/table":
            self._send_html(HTTPStatus.OK, self._table_page())
            return
        if path == "/linear/table":
            self._send_html(
                HTTPStatus.OK,
                self._table_page(linear=True),
            )
            return
        if path.startswith("/linear/s/"):
            self._handle_linear_redirect(path[len("/linear/s/") :])
            return
        if path == "/api/shorten":
            self._send_json_error(
                HTTPStatus.METHOD_NOT_ALLOWED,
                "Method not allowed",
            )
            return
        if path.startswith("/api/expand/"):
            self._handle_expand(path[len("/api/expand/") :])
            return
        if path.startswith("/api/"):
            self._send_json_error(HTTPStatus.NOT_FOUND, "Not found")
            return
        if path.startswith("/") and path.count("/") == 1:
            self._handle_redirect(path[1:])
            return
        self._send_html(
            HTTPStatus.NOT_FOUND,
            self._error_page("페이지를 찾을 수 없습니다"),
        )

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if path == "/api/shorten":
            self._handle_api_shorten()
            return
        if path == "/":
            self._handle_form_shorten()
            return
        if path == "/linear":
            self._handle_form_shorten(linear=True)
            return
        if path.startswith("/api/expand/"):
            self._send_json_error(
                HTTPStatus.METHOD_NOT_ALLOWED,
                "Method not allowed",
            )
            return
        if path.startswith("/api/"):
            self._send_json_error(HTTPStatus.NOT_FOUND, "Not found")
            return
        self._send_html(HTTPStatus.NOT_FOUND, self._error_page("Not found"))

    def do_DELETE(self) -> None:
        self._method_not_allowed()

    def do_HEAD(self) -> None:
        self._method_not_allowed()

    def do_OPTIONS(self) -> None:
        self._method_not_allowed()

    def do_PATCH(self) -> None:
        self._method_not_allowed()

    def do_PUT(self) -> None:
        self._method_not_allowed()

    def do_TRACE(self) -> None:
        self._method_not_allowed()

    def send_error(
        self,
        code: int,
        message: str | None = None,
        explain: str | None = None,
    ) -> None:
        if code == HTTPStatus.NOT_IMPLEMENTED:
            self._method_not_allowed()
            return
        super().send_error(code, message, explain)

    def _handle_api_shorten(self) -> None:
        body = self._read_body()
        if body is None:
            self._send_json_error(HTTPStatus.BAD_REQUEST, "Invalid request body")
            return

        try:
            payload = json.loads(body, object_pairs_hook=_JSONObject)
        except (UnicodeDecodeError, json.JSONDecodeError):
            self._send_json_error(HTTPStatus.BAD_REQUEST, "Invalid JSON")
            return
        if not isinstance(payload, Mapping):
            self._send_json_error(HTTPStatus.BAD_REQUEST, "JSON body must be an object")
            return

        url = payload.get("url")
        if not isinstance(url, str):
            self._send_json_error(
                HTTPStatus.BAD_REQUEST,
                "The 'url' field must be a string",
            )
            return

        try:
            code, created = self.server.shortener.shorten_with_status(url)
        except (TypeError, ValueError) as error:
            self._send_json_error(HTTPStatus.BAD_REQUEST, str(error))
            return

        short_url = f"{self._public_origin()}/{code}"
        status = HTTPStatus.CREATED if created else HTTPStatus.OK
        self._send_json(
            status,
            (
                ("code", code),
                ("short_url", short_url),
            ),
        )

    def _handle_form_shorten(self, linear: bool = False) -> None:
        body = self._read_body()
        if body is None:
            self._send_html(
                HTTPStatus.BAD_REQUEST,
                self._error_page("요청 본문이 올바르지 않습니다", linear=linear),
            )
            return

        try:
            fields = parse_qsl(
                body.decode("utf-8"),
                keep_blank_values=True,
                max_num_fields=20,
            )
        except (UnicodeDecodeError, ValueError):
            self._send_html(
                HTTPStatus.BAD_REQUEST,
                self._error_page("입력 형식이 올바르지 않습니다", linear=linear),
            )
            return

        url: str | None = None
        for name, value in fields:
            if name == "url":
                url = value
                break
        if url is None:
            self._send_html(
                HTTPStatus.BAD_REQUEST,
                self._error_page("원래 URL을 입력해 주세요", linear=linear),
            )
            return

        shortener = (
            self.server.linear_shortener if linear else self.server.shortener
        )
        try:
            code, _ = shortener.shorten_with_status(url)
        except (TypeError, ValueError) as error:
            self._send_html(
                HTTPStatus.BAD_REQUEST,
                self._error_page(str(error), url, linear=linear),
            )
            return

        short_path = f"/linear/s/{code}" if linear else f"/{code}"
        short_url = f"{self._public_origin()}{short_path}"
        self._send_html(
            HTTPStatus.OK,
            self._home_page(
                url=url,
                code=code,
                short_url=short_url,
                short_url_display=short_path,
                linear=linear,
            ),
        )

    def _handle_expand(self, code: str) -> None:
        if not code or "/" in code:
            self._send_json_error(HTTPStatus.BAD_REQUEST, "Invalid code")
            return
        try:
            url = self.server.shortener.expand(code)
        except (TypeError, ValueError):
            self._send_json_error(HTTPStatus.BAD_REQUEST, "Invalid code")
            return
        if url is None:
            self._send_json_error(HTTPStatus.NOT_FOUND, "Short link not found")
            return
        self._send_json(HTTPStatus.OK, (("url", url),))

    def _handle_redirect(self, code: str) -> None:
        self._handle_shortener_redirect(self.server.shortener, code)

    def _handle_linear_redirect(self, code: str) -> None:
        self._handle_shortener_redirect(self.server.linear_shortener, code)

    def _handle_shortener_redirect(self, shortener: URLShortener, code: str) -> None:
        if not code:
            self._send_html(
                HTTPStatus.NOT_FOUND,
                self._error_page("페이지를 찾을 수 없습니다"),
            )
            return
        try:
            url = shortener.expand(code)
        except (TypeError, ValueError):
            self._send_html(
                HTTPStatus.BAD_REQUEST,
                self._error_page("코드가 올바르지 않습니다"),
            )
            return
        if url is None:
            self._send_html(
                HTTPStatus.NOT_FOUND,
                self._error_page("단축 링크를 찾을 수 없습니다"),
            )
            return

        self.send_response(HTTPStatus.FOUND)
        self.send_header("Location", url)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def _read_body(self) -> bytes | None:
        try:
            content_length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return None
        if content_length < 0 or content_length > MAX_REQUEST_BODY:
            return None
        body = self.rfile.read(content_length)
        if len(body) != content_length:
            return None
        return body

    def _public_origin(self) -> str:
        forwarded_host = self.headers.get("X-Forwarded-Host", "")
        host = forwarded_host.split(",", 1)[0].strip()
        if not self._valid_host(host):
            host = self.headers.get("Host", "").split(",", 1)[0].strip()
        if not self._valid_host(host):
            host = "localhost:8000"

        forwarded_proto = self.headers.get("X-Forwarded-Proto", "")
        scheme = forwarded_proto.split(",", 1)[0].strip().lower()
        if scheme not in ("http", "https"):
            scheme = "http"
        return f"{scheme}://{host}"

    @staticmethod
    def _valid_host(host: str) -> bool:
        if not host or any(character.isspace() for character in host):
            return False
        if any(character in host for character in "/?#\\\r\n"):
            return False
        try:
            parsed = urlsplit(f"//{host}")
            parsed.port
        except ValueError:
            return False
        return (
            parsed.hostname is not None
            and parsed.username is None
            and parsed.password is None
            and not parsed.path
            and not parsed.query
            and not parsed.fragment
        )

    def _home_page(
        self,
        url: str = "",
        message: str = "",
        code: str = "",
        short_url: str = "",
        short_url_display: str = "",
        linear: bool = False,
    ) -> str:
        title = "선형 탐지 URL 단축기" if linear else "URL 단축기"
        action = "/linear" if linear else "/"
        content = self._page_header(title)
        content.extend(
            [
                "<main>",
                f"<h1>{title}</h1>",
                f'<form action="{action}" method="post">',
                '<label for="url">원래 URL</label>',
                f'<input id="url" name="url" type="url" maxlength="2048" required '
                f'value="{self._escape(url, quote=True)}">',
                '<button type="submit">줄이기</button></form>',
            ]
        )
        if message:
            content.append(
                f'<p class="error">{self._escape(message)}</p>'
            )
        if code:
            content.extend(
                [
                    '<section class="result">',
                    "<h2>단축 결과</h2>",
                    f'<p>원래 URL: <code>{self._escape(url)}</code></p>',
                    f'<p>짧은 링크: <a href="{self._escape(short_url, quote=True)}">'
                    f'{self._escape(short_url_display or short_url)}</a></p>',
                    f'<p><a href="{action}">다른 URL 줄이기</a></p>',
                    "</section>",
                ]
            )
        content.extend(["</main>", "</body></html>"])
        return "".join(content)

    def _page_header(self, title: str) -> list[str]:
        return [
            "<!doctype html><html lang=\"ko\"><head><meta charset=\"utf-8\">",
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">",
            f"<title>{self._escape(title)}</title>",
            "<style>",
            "body{font:16px system-ui,sans-serif;max-width:1100px;margin:2rem auto;",
            "padding:0 1rem;color:#172033}nav{padding:.8rem 0 1.4rem;",
            "border-bottom:1px solid #ccd4df}nav a{margin:0 .2rem;color:#174f7a}",
            "main{margin:2rem 0}label,input,button{display:block}",
            "input{box-sizing:border-box;width:100%;padding:.75rem;margin:.5rem 0 1rem}",
            "button{padding:.7rem 1.2rem;background:#1769aa;color:white;border:0;",
            "border-radius:.3rem;font-size:1rem;cursor:pointer}",
            ".result{margin-top:2rem;padding:1rem;background:#eef6fc;",
            "overflow-wrap:anywhere}.error{color:#a11}",
            "table{width:100%;border-collapse:collapse;margin-top:1rem}",
            "th,td{border:1px solid #ccd4df;padding:.7rem;text-align:left;",
            "vertical-align:top}th{background:#f4f8fc}.chain{display:flex;",
            "align-items:flex-start;gap:.45rem;overflow-x:auto}.node{min-width:250px;",
            "border:1px solid #7e9ab8;border-radius:.3rem;padding:.7rem;",
            "background:#f4f8fc;overflow-wrap:anywhere}.node p{margin:.35rem 0}",
            ".arrow{padding:.5rem 0;color:#1769aa;font-weight:bold}",
            "details{margin-top:.7rem}summary{cursor:pointer;color:#174f7a}",
            "code{overflow-wrap:anywhere}",
            "</style></head><body>",
            '<nav aria-label="주 메뉴">'
            '<a href="/">기본 홈</a> | '
            '<a href="/table">기본 해시 테이블</a> | '
            '<a href="/linear">선형 탐지 홈</a> | '
            '<a href="/linear/table">선형 탐지 테이블</a>'
            "</nav>",
        ]

    def _table_page(self, linear: bool = False) -> str:
        shortener = (
            self.server.linear_shortener if linear else self.server.shortener
        )
        capacity = shortener.url_table_capacity
        title = "선형 탐지 해시 테이블" if linear else "해시 테이블"
        column_title = "선형 탐지" if linear else "연결 리스트"
        content = self._page_header(title)
        content.extend(
            [
                "<main>",
                f"<h1>{title}</h1>",
                f"<p>버킷 수: {capacity}</p>",
                "<table><thead><tr><th>칸</th>"
                f"<th>{column_title}</th></tr></thead><tbody>",
            ]
        )

        if linear:
            for slot_index, entry in shortener.iter_linear_slots():
                if entry is None:
                    slot_content = "비어 있음"
                else:
                    url, code = entry
                    steps, home_slot = shortener.url_hash_trace(url)
                    slot_content = self._table_node(
                        url,
                        code,
                        capacity,
                        f"/linear/s/{code}",
                        steps,
                        home_slot=home_slot,
                        probe_path=shortener.url_probe_path(url),
                    )
                content.append(
                    f"<tr><th scope=\"row\">{slot_index}</th>"
                    f"<td>{slot_content}</td></tr>"
                )
        else:
            for bucket_index, entries in shortener.iter_url_buckets():
                if not entries:
                    cell_content = "비어 있음"
                else:
                    nodes = []
                    for url, code in entries:
                        steps, calculated_index = shortener.url_hash_trace(url)
                        if calculated_index != bucket_index:
                            raise RuntimeError(
                                "hash trace does not match the stored bucket index"
                            )
                        nodes.append(
                            self._table_node(
                                url,
                                code,
                                capacity,
                                f"/{code}",
                                steps,
                            )
                        )
                    chain_items = nodes + ["NULL"]
                    cell_content = (
                        '<div class="chain">'
                        + " → ".join(chain_items)
                        + "</div>"
                    )
                content.append(
                    f"<tr><th scope=\"row\">{bucket_index}</th>"
                    f"<td>{cell_content}</td></tr>"
                )

        content.extend(["</tbody></table>", "</main>", "</body></html>"])
        return "".join(content)

    def _table_node(
        self,
        url: str,
        code: str,
        capacity: int,
        short_link: str,
        steps: tuple[tuple[int, str, int, int], ...],
        home_slot: int | None = None,
        probe_path: tuple[int, ...] | None = None,
    ) -> str:
        fields = [
            '<article class="node">',
            f'<p>URL: <code>{self._escape(url)}</code></p>',
            f'<p>코드: <code>{self._escape(code)}</code></p>',
            f'<p>짧은 링크: <a href="{self._escape(short_link, quote=True)}">'
            f'{self._escape(short_link)}</a></p>',
        ]
        if home_slot is not None and probe_path is not None:
            visited_slots = " → ".join(str(slot) for slot in probe_path)
            fields.extend(
                [
                    f"<p>홈 칸: {home_slot}</p>",
                    f"<p>들른 칸: {visited_slots}</p>",
                ]
            )

        result = steps[-1][3] if steps else 0
        fields.extend(
            [
                '<details><summary>호너 해시 계산 과정</summary>',
                f"<p>초기값 0, 버킷 수 {capacity}, 결과 {result}</p><ol>",
            ]
        )
        for previous, character, character_code, step_result in steps:
            fields.append(
                f"<li>&#39;{self._escape(character)}&#39;: "
                f"({previous} * 31 + {character_code}) % {capacity} "
                f"= {step_result}</li>"
            )
        fields.extend(["</ol></details>", "</article>"])
        return "".join(fields)

    def _error_page(
        self,
        message: str,
        url: str = "",
        linear: bool = False,
    ) -> str:
        return self._home_page(message=message, url=url, linear=linear)

    def _send_html(self, status: HTTPStatus, body: str) -> None:
        encoded = body.encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Length", str(len(encoded)))
        self.end_headers()
        self.wfile.write(encoded)

    def _send_json(
        self,
        status: HTTPStatus,
        fields: tuple[tuple[str, str], ...],
    ) -> None:
        encoded_fields = (
            f"{json.dumps(key, ensure_ascii=False)}:"
            f"{json.dumps(value, ensure_ascii=False)}"
            for key, value in fields
        )
        body = ("{" + ",".join(encoded_fields) + "}").encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_json_error(self, status: HTTPStatus, message: str) -> None:
        self._send_json(status, (("error", message),))

    def _method_not_allowed(self) -> None:
        self.send_response(HTTPStatus.METHOD_NOT_ALLOWED)
        self.send_header("Allow", "GET, POST")
        self.send_header("Content-Length", "0")
        self.end_headers()

    @staticmethod
    def _escape(value: str, quote: bool = False) -> str:
        return escape(value, quote=quote)


def create_server(host: str = "0.0.0.0", port: int = 8000) -> URLShortenerHTTPServer:
    return URLShortenerHTTPServer((host, port))


def main() -> None:
    parser = argparse.ArgumentParser(description="Run the URL shortener web server")
    parser.add_argument("--host", default="0.0.0.0")
    parser.add_argument("--port", type=int, default=8000)
    args = parser.parse_args()

    server = create_server(args.host, args.port)
    print(f"Serving URL shortener on http://{args.host}:{args.port}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()


if __name__ == "__main__":
    main()
