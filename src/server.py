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
        super().__init__(server_address, URLShortenerRequestHandler)


class URLShortenerRequestHandler(BaseHTTPRequestHandler):
    server: URLShortenerHTTPServer

    def do_GET(self) -> None:
        path = urlsplit(self.path).path
        if path == "/":
            self._send_html(HTTPStatus.OK, self._home_page())
            return
        if path == "/table":
            self._send_html(HTTPStatus.OK, self._table_page())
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
        self._send_html(HTTPStatus.NOT_FOUND, self._error_page("Not found"))

    def do_POST(self) -> None:
        path = urlsplit(self.path).path
        if path == "/api/shorten":
            self._handle_api_shorten()
            return
        if path == "/":
            self._handle_form_shorten()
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

    def _handle_form_shorten(self) -> None:
        body = self._read_body()
        if body is None:
            self._send_html(
                HTTPStatus.BAD_REQUEST,
                self._error_page("Invalid request body"),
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
                self._error_page("Invalid form data"),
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
                self._error_page("Enter a URL to shorten"),
            )
            return

        try:
            code, created = self.server.shortener.shorten_with_status(url)
        except (TypeError, ValueError) as error:
            self._send_html(HTTPStatus.BAD_REQUEST, self._error_page(str(error), url))
            return

        short_url = f"{self._public_origin()}/{code}"
        result_message = "Short link created." if created else "Existing short link."
        self._send_html(
            HTTPStatus.OK,
            self._home_page(url, result_message, code, short_url),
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
        if not code:
            self._send_html(HTTPStatus.NOT_FOUND, self._error_page("Not found"))
            return
        try:
            url = self.server.shortener.expand(code)
        except (TypeError, ValueError):
            self._send_html(
                HTTPStatus.BAD_REQUEST,
                self._error_page("Invalid code"),
            )
            return
        if url is None:
            self._send_html(
                HTTPStatus.NOT_FOUND,
                self._error_page("Short link not found"),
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
    ) -> str:
        content = [
            "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">",
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">",
            "<title>URL Shortener</title>",
            "<style>",
            "body{font:16px system-ui,sans-serif;max-width:760px;margin:3rem auto;",
            "padding:0 1rem;color:#172033}label,input,button{display:block}",
            "input{box-sizing:border-box;width:100%;padding:.75rem;margin:.5rem 0 1rem}",
            "button{padding:.7rem 1.2rem;background:#1769aa;color:white;border:0;",
            "border-radius:.3rem;font-size:1rem}.result{margin-top:2rem;padding:1rem;",
            "background:#eef6fc;overflow-wrap:anywhere}.error{color:#a11}",
            "</style></head><body><h1>URL Shortener</h1>",
            "<form action=\"/\" method=\"post\">",
            "<label for=\"url\">URL to shorten</label>",
            f'<input id="url" name="url" type="url" maxlength="2048" required '
            f'value="{self._escape(url, quote=True)}">',
            '<button type="submit">Shorten</button></form>',
        ]
        if message:
            content.append(
                f'<section class="result"><p>{self._escape(message)}</p>'
                f'<p>Code: <code>{self._escape(code)}</code></p>'
                f'<p>Short link: <a href="{self._escape(short_url, quote=True)}">'
                f'{self._escape(short_url)}</a></p></section>'
            )
        content.append("</body></html>")
        return "".join(content)

    def _table_page(self) -> str:
        capacity = self.server.shortener.url_table_capacity
        content = [
            "<!doctype html><html lang=\"en\"><head><meta charset=\"utf-8\">",
            "<meta name=\"viewport\" content=\"width=device-width, initial-scale=1\">",
            "<title>Hash Table</title><style>",
            "body{font:15px system-ui,sans-serif;margin:2rem;color:#172033}",
            ".buckets{display:grid;grid-template-columns:repeat(auto-fill,",
            "minmax(320px,1fr));gap:1rem}.bucket{border:1px solid #ccd4df;",
            "border-radius:.4rem;padding:.8rem;min-width:0}.bucket h2{font-size:1rem;",
            "margin:0 0 .6rem}.node{border:1px solid #7e9ab8;border-radius:.3rem;",
            "padding:.7rem;background:#f4f8fc;overflow-wrap:anywhere}.node p{margin:.3rem 0}",
            ".arrow{text-align:center;padding:.3rem;color:#1769aa;font-weight:bold}",
            "details{margin-top:.6rem}summary{cursor:pointer;color:#174f7a}",
            "code{overflow-wrap:anywhere}</style></head><body>",
            f"<h1>Hash Table ({capacity} buckets)</h1><main class=\"buckets\">",
        ]
        origin = self._public_origin()
        for bucket_index, entries in self.server.shortener.iter_url_buckets():
            content.append(
                f'<section class="bucket"><h2>Bucket {bucket_index}</h2>'
            )
            if not entries:
                content.append('<div class="arrow">NULL</div>')
            else:
                for url, code in entries:
                    steps, calculated_index = (
                        self.server.shortener.url_hash_trace(url)
                    )
                    if calculated_index != bucket_index:
                        raise RuntimeError(
                            "hash trace does not match the stored bucket index"
                        )
                    short_url = f"{origin}/{code}"
                    content.append(
                        '<article class="node">'
                        f'<p>Original URL key: <code>{self._escape(url)}</code></p>'
                        f'<p>Short code: <code>{self._escape(code)}</code></p>'
                        f'<p>Short link: <a href="{self._escape(short_url, quote=True)}">'
                        f'{self._escape(short_url)}</a></p>'
                        f'<details><summary>Horner hash: final bucket '
                        f'{calculated_index} (actual bucket {bucket_index})</summary>'
                        f'<p>Capacity: {capacity}; h starts at 0.</p><ol>'
                    )
                    for previous, character, character_code, result in steps:
                        content.append(
                            f'<li>h = ({previous} × 31 + {character_code}) '
                            f'mod {capacity} = {result} '
                            f'(ord(&#39;{self._escape(character)}&#39;) = '
                            f'{character_code})</li>'
                        )
                    content.append("</ol></details></article>")
                    content.append('<div class="arrow">↓</div>')
                content[-1] = '<div class="arrow">↓ NULL</div>'
            content.append("</section>")
        content.append("</main></body></html>")
        return "".join(content)

    def _error_page(self, message: str, url: str = "") -> str:
        return self._home_page(url, message=f"Error: {message}")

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
