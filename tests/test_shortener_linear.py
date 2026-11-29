import unittest

from src.hash_table import HashTable
from src.linear_table import LinearProbingTable
from src.shortener import URLShortener

if __package__:
    from . import test_shortener as shortener_tests
else:
    import test_shortener as shortener_tests


class LinearURLShortenerTests(shortener_tests.URLShortenerTests):
    def setUp(self):
        self.shortener = URLShortener(table="linear")


class URLShortenerTableSelectionTests(unittest.TestCase):
    def test_default_table_is_chaining(self):
        shortener = URLShortener()

        self.assertIsInstance(shortener._url_to_code, HashTable)

    def test_linear_table_can_be_selected(self):
        shortener = URLShortener(table="linear")

        self.assertIsInstance(shortener._url_to_code, LinearProbingTable)
        self.assertIsInstance(shortener._code_to_url, LinearProbingTable)

    def test_unknown_table_is_rejected(self):
        with self.assertRaises(ValueError):
            URLShortener(table="unknown")


if __name__ == "__main__":
    unittest.main()
