import ast
import unittest
from pathlib import Path

from src.linear_table import LinearProbingTable


class LinearProbingTableTests(unittest.TestCase):
    @staticmethod
    def bucket_index(key, capacity):
        index = 0
        for character in key:
            index = (index * 31 + ord(character)) % capacity
        return index

    def test_missing_key_and_value_update(self):
        table = LinearProbingTable()

        self.assertIsNone(table.get("missing"))
        table.put("url", "first")
        table.put("url", "updated")

        self.assertEqual(table.get("url"), "updated")

    def test_updating_existing_key_does_not_increase_entry_count(self):
        table = LinearProbingTable()
        table.put("url", "first")
        original_size = table._size

        table.put("url", "updated")

        self.assertEqual(table._size, original_size)
        self.assertEqual(table.get("url"), "updated")

    def test_max_load_none_disables_automatic_resize(self):
        table = LinearProbingTable(initial_capacity=4, max_load=None)

        for index in range(4):
            table.put(f"key-{index}", f"value-{index}")

        self.assertEqual(table.capacity, 4)
        for index in range(4):
            with self.subTest(index=index):
                self.assertEqual(table.get(f"key-{index}"), f"value-{index}")

    def test_max_load_must_be_less_than_one(self):
        for max_load in (1.0, 2):
            with self.subTest(max_load=max_load):
                with self.assertRaises(ValueError):
                    LinearProbingTable(max_load=max_load)

    def test_default_max_load_is_one_half(self):
        self.assertEqual(LinearProbingTable().max_load, 0.5)

    def test_colliding_keys_remain_retrievable(self):
        table = LinearProbingTable(initial_capacity=4)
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

    def test_get_with_probes_counts_occupied_and_empty_slots(self):
        table = LinearProbingTable(initial_capacity=4, max_load=None)
        table.put("c", "one")
        table.put("g", "two")

        self.assertEqual(table.get_with_probes("g"), ("two", 2))
        self.assertEqual(table.get_with_probes("c"), ("one", 1))
        self.assertEqual(table.get_with_probes("k"), (None, 3))

    def test_resize_preserves_existing_entries(self):
        table = LinearProbingTable(initial_capacity=4)
        for index in range(2):
            table.put(f"key-{index}", f"value-{index}")

        original_capacity = table.capacity
        table.put("key-2", "value-2")

        self.assertGreater(table.capacity, original_capacity)
        table.put("key-3", "value-3")
        for index in range(4):
            with self.subTest(index=index):
                self.assertEqual(table.get(f"key-{index}"), f"value-{index}")

    def test_hash_trace_uses_horner_hash(self):
        table = LinearProbingTable(initial_capacity=7)

        trace, index = table.hash_trace("ab")

        self.assertEqual(trace, ((0, "a", 97, 6), (6, "b", 98, 4)))
        self.assertEqual(index, 4)

    def test_probe_path_wraps_from_last_slot_to_zero(self):
        table = LinearProbingTable(initial_capacity=4, max_load=None)
        table.put("c", "one")
        table.put("g", "two")

        self.assertEqual(table.probe_path("g"), (3, 0))

    def test_full_table_lookup_and_insert(self):
        table = LinearProbingTable(initial_capacity=4, max_load=None)
        for index, key in enumerate(("c", "g", "k", "o")):
            table.put(key, f"value-{index}")

        self.assertEqual(table.get_with_probes("s"), (None, 4))
        self.assertEqual(len(table.probe_path("s")), table.capacity)
        with self.assertRaises(OverflowError):
            table.put("w", "overflow")

    def test_linear_table_does_not_call_builtin_dict_set_or_hash(self):
        source_path = Path(__file__).resolve().parents[1] / "src" / "linear_table.py"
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
