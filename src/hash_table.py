"""A string-keyed hash table using separate chaining."""

from __future__ import annotations

import math
from collections.abc import Iterator


class _Node:
    __slots__ = ("key", "value", "next")

    def __init__(self, key: str, value: str, next_node: _Node | None = None):
        self.key = key
        self.value = value
        self.next = next_node


class HashTable:
    def __init__(
        self,
        initial_capacity: int = 8,
        max_load: int | float | None = 0.75,
    ):
        if (
            not isinstance(initial_capacity, int)
            or isinstance(initial_capacity, bool)
        ):
            raise TypeError("initial_capacity must be an integer")
        if initial_capacity < 1:
            raise ValueError("initial_capacity must be positive")
        if max_load is not None:
            if (
                not isinstance(max_load, (int, float))
                or isinstance(max_load, bool)
            ):
                raise TypeError("max_load must be a positive number or None")
            if not math.isfinite(max_load) or max_load <= 0:
                raise ValueError("max_load must be a positive finite number or None")

        self.capacity = initial_capacity
        self.max_load = max_load
        self._buckets: list[_Node | None] = [None] * self.capacity
        self._size = 0

    def _index(self, key: str) -> int:
        index = 0
        for character in key:
            index = (index * 31 + ord(character)) % self.capacity
        return index

    def put(self, key: str, value: str) -> None:
        if not isinstance(key, str):
            raise TypeError("key must be a string")
        if not isinstance(value, str):
            raise TypeError("value must be a string")

        index = self._index(key)
        node = self._buckets[index]
        while node is not None:
            if node.key == key:
                node.value = value
                return
            node = node.next

        self._buckets[index] = _Node(key, value, self._buckets[index])
        self._size += 1
        if self.max_load is not None and self._size / self.capacity > self.max_load:
            self._resize()

    def get(self, key: str) -> str | None:
        value, _ = self.get_with_probes(key)
        return value

    def get_with_probes(self, key: str) -> tuple[str | None, int]:
        if not isinstance(key, str):
            raise TypeError("key must be a string")

        node = self._buckets[self._index(key)]
        probes = 0
        while node is not None:
            probes += 1
            if node.key == key:
                return node.value, probes
            node = node.next
        return None, probes

    def iter_buckets(
        self,
    ) -> Iterator[tuple[int, tuple[tuple[str, str], ...]]]:
        for bucket_index, bucket in enumerate(self._buckets):
            entries: list[tuple[str, str]] = []
            node = bucket
            while node is not None:
                entries.append((node.key, node.value))
                node = node.next
            yield bucket_index, tuple(entries)

    def hash_trace(
        self,
        key: str,
    ) -> tuple[tuple[tuple[int, str, int, int], ...], int]:
        if not isinstance(key, str):
            raise TypeError("key must be a string")

        steps: list[tuple[int, str, int, int]] = []
        index = 0
        for character in key:
            previous_index = index
            character_code = ord(character)
            index = (index * 31 + character_code) % self.capacity
            steps.append((previous_index, character, character_code, index))
        return tuple(steps), index

    def _resize(self) -> None:
        old_buckets = self._buckets
        self.capacity *= 2
        self._buckets = [None] * self.capacity

        for bucket in old_buckets:
            node = bucket
            while node is not None:
                index = self._index(node.key)
                self._buckets[index] = _Node(
                    node.key,
                    node.value,
                    self._buckets[index],
                )
                node = node.next
