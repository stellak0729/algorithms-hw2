import ast
import unittest
from pathlib import Path

from src.hash_table import HashTable


class HashTableTests(unittest.TestCase):
    @staticmethod
    def bucket_index(key, capacity):
        index = 0
        for character in key:
            index = (index * 31 + ord(character)) % capacity
        return index

    def test_missing_key_and_value_update(self):
        table = HashTable()

        self.assertIsNone(table.get("missing"))
        table.put("url", "first")
        table.put("url", "updated")

        self.assertEqual(table.get("url"), "updated")

    def test_updating_existing_key_does_not_increase_entry_count(self):
        table = HashTable()
        table.put("url", "first")
        original_size = table._size

        table.put("url", "updated")

        self.assertEqual(table._size, original_size)
        self.assertEqual(table.get("url"), "updated")

    def test_max_load_none_disables_automatic_resize(self):
        table = HashTable(initial_capacity=4, max_load=None)

        for index in range(12):
            table.put(f"key-{index}", f"value-{index}")

        self.assertEqual(table.capacity, 4)
        for index in range(12):
            with self.subTest(index=index):
                self.assertEqual(table.get(f"key-{index}"), f"value-{index}")

    def test_colliding_keys_remain_retrievable(self):
        table = HashTable(initial_capacity=4)
        expected = {"first": "one", "second": "two"}
        capacity = table.capacity

        self.assertEqual(
            self.bucket_index("first", capacity),
            self.bucket_index("second", capacity),
        )

        for key, value in expected.items():
            table.put(key, value)

        for key, value in expected.items():
            with self.subTest(key=key):
                self.assertEqual(table.get(key), value)

    def test_get_with_probes_counts_compared_nodes(self):
        table = HashTable(initial_capacity=1, max_load=None)
        table.put("first", "one")
        table.put("second", "two")

        self.assertEqual(table.get_with_probes("second"), ("two", 1))
        self.assertEqual(table.get_with_probes("first"), ("one", 2))
        self.assertEqual(table.get_with_probes("missing"), (None, 2))

    def test_resize_preserves_existing_entries(self):
        table = HashTable(initial_capacity=4)
        for index in range(3):
            table.put(f"key-{index}", f"value-{index}")

        original_capacity = table.capacity
        table.put("key-3", "value-3")

        self.assertGreater(table.capacity, original_capacity)
        for index in range(4):
            with self.subTest(index=index):
                self.assertEqual(table.get(f"key-{index}"), f"value-{index}")

    def test_hash_table_does_not_call_builtin_dict_set_or_hash(self):
        source_path = Path(__file__).resolve().parents[1] / "src" / "hash_table.py"
        tree = ast.parse(source_path.read_text(encoding="utf-8"))
        forbidden_calls = {
            node.func.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id in {"dict", "set", "hash"}
        }

        self.assertEqual(forbidden_calls, set())


if __name__ == "__main__":
    unittest.main()
