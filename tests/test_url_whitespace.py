import unittest

from src.shortener import URLShortener


class URLWhitespaceTests(unittest.TestCase):
    def test_unencoded_whitespace_is_rejected_by_both_tables(self):
        invalid_urls = (
            " https://naver.com",
            "https://naver.com ",
            "https://a.com/\tpath",
            "https://a.com/a b",
        )

        for table in ("chain", "linear"):
            shortener = URLShortener(table=table)
            for url in invalid_urls:
                with self.subTest(table=table, url=url):
                    with self.assertRaises(ValueError):
                        shortener.shorten(url)

    def test_percent_encoded_space_is_accepted_by_both_tables(self):
        url = "https://a.com/a%20b"

        for table in ("chain", "linear"):
            with self.subTest(table=table):
                shortener = URLShortener(table=table)
                code = shortener.shorten(url)

                self.assertEqual(shortener.expand(code), url)


if __name__ == "__main__":
    unittest.main()
