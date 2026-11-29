"""A string-keyed hash table using linear probing."""

from __future__ import annotations

import math
from collections.abc import Iterator


class LinearProbingTable:
    def __init__(
        self,
        initial_capacity: int = 8,
        max_load: int | float | None = 0.5,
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
                raise TypeError("max_load must be a number between 0 and 1 or None")
            if not math.isfinite(max_load) or not 0 < max_load < 1:
                raise ValueError(
                    "max_load must be a positive finite number less than 1 or None"
                )

        self.capacity = initial_capacity
        self.max_load = max_load
        self._entries: list[tuple[str, str] | None] = [None] * self.capacity
        self._size = 0

    def _index(self, key: str) -> int:
        index = 0
        for character in key:
            index = (index * 31 + ord(character)) % self.capacity
        return index

    def _probe_indices(self, key: str) -> Iterator[int]:
        start = self._index(key)
        for offset in range(self.capacity):
            yield (start + offset) % self.capacity

    def put(self, key: str, value: str) -> None:
        if not isinstance(key, str):
            raise TypeError("key must be a string")
        if not isinstance(value, str):
            raise TypeError("value must be a string")

        while True:
            for index in self._probe_indices(key):
                entry = self._entries[index]
                if entry is None:
                    self._entries[index] = (key, value)
                    self._size += 1
                    if (
                        self.max_load is not None
                        and self._size / self.capacity > self.max_load
                    ):
                        self._resize()
                    return
                if entry[0] == key:
                    self._entries[index] = (key, value)
                    return

            if self.max_load is None:
                raise OverflowError("hash table is full")
            self._resize()

    def get(self, key: str) -> str | None:
        value, _ = self.get_with_probes(key)
        return value

    def get_with_probes(self, key: str) -> tuple[str | None, int]:
        if not isinstance(key, str):
            raise TypeError("key must be a string")

        probes = 0
        for index in self._probe_indices(key):
            probes += 1
            entry = self._entries[index]
            if entry is None:
                return None, probes
            if entry[0] == key:
                return entry[1], probes
        return None, probes

    def probe_path(self, key: str) -> tuple[int, ...]:
        if not isinstance(key, str):
            raise TypeError("key must be a string")

        path: list[int] = []
        for index in self._probe_indices(key):
            path.append(index)
            entry = self._entries[index]
            if entry is None or entry[0] == key:
                break
        return tuple(path)

    def iter_slots(
        self,
    ) -> Iterator[tuple[int, tuple[str, str] | None]]:
        for index, entry in enumerate(self._entries):
            yield index, entry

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
        old_entries = self._entries
        self.capacity *= 2
        self._entries = [None] * self.capacity

        for entry in old_entries:
            if entry is None:
                continue
            key, value = entry
            for index in self._probe_indices(key):
                if self._entries[index] is None:
                    self._entries[index] = (key, value)
                    break
