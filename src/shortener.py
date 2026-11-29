"""In-memory URL shortening and expansion."""

from urllib.parse import urlsplit
from collections.abc import Iterator

from src.base62 import decode, encode
from src.hash_table import HashTable
from src.linear_table import LinearProbingTable


class URLShortener:
    def __init__(self, table: str = "chain"):
        if table not in ("chain", "linear"):
            raise ValueError("table must be 'chain' or 'linear'")
        table_type = HashTable if table == "chain" else LinearProbingTable
        self._url_to_code = table_type()
        self._code_to_url = table_type()
        self._next_id = 0

    def shorten(self, url: str) -> str:
        code, _ = self.shorten_with_status(url)
        return code

    def shorten_with_status(self, url: str) -> tuple[str, bool]:
        self._validate_url(url)

        existing_code = self._url_to_code.get(url)
        if existing_code is not None:
            return existing_code, False

        code = encode(self._next_id)
        self._url_to_code.put(url, code)
        self._code_to_url.put(code, url)
        self._next_id += 1
        return code, True

    def expand(self, code: str) -> str | None:
        decode(code)
        return self._code_to_url.get(code)

    @property
    def url_table_capacity(self) -> int:
        return self._url_to_code.capacity

    def iter_url_buckets(
        self,
    ) -> Iterator[tuple[int, tuple[tuple[str, str], ...]]]:
        return self._url_to_code.iter_buckets()

    def iter_linear_slots(
        self,
    ) -> Iterator[tuple[int, tuple[str, str] | None]]:
        if not isinstance(self._url_to_code, LinearProbingTable):
            raise TypeError("linear slots are only available for linear tables")
        return self._url_to_code.iter_slots()

    def url_probe_path(self, url: str) -> tuple[int, ...]:
        if not isinstance(self._url_to_code, LinearProbingTable):
            raise TypeError("probe paths are only available for linear tables")
        return self._url_to_code.probe_path(url)

    def url_hash_trace(
        self,
        url: str,
    ) -> tuple[tuple[tuple[int, str, int, int], ...], int]:
        return self._url_to_code.hash_trace(url)

    @staticmethod
    def _validate_url(url: str) -> None:
        if not isinstance(url, str):
            raise TypeError("url must be a string")
        if not url or not url.strip():
            raise ValueError("url must not be empty")
        if any(character.isspace() for character in url):
            raise ValueError("url must not contain whitespace")
        if len(url) > 2048:
            raise ValueError("url must not exceed 2048 characters")

        try:
            parsed = urlsplit(url)
            hostname = parsed.hostname
            _ = parsed.port
        except ValueError as error:
            raise ValueError("url must be an absolute HTTP or HTTPS URL") from error

        if parsed.scheme.lower() not in ("http", "https") or not hostname:
            raise ValueError("url must be an absolute HTTP or HTTPS URL with a host")
        if any(character.isspace() for character in hostname):
            raise ValueError("url must contain a valid host")
