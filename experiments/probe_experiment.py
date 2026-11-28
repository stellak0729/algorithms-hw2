"""Compare separate-chaining probe counts with the topic 08 estimates."""

import csv
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.hash_table import HashTable


CAPACITY = 4093
LOAD_FACTORS = tuple(step / 4 for step in range(1, 17))
RANDOM_SEED = 20261128
FAILURE_QUERY_COUNT = CAPACITY
OUTPUT_DIR = Path(__file__).resolve().parent


def _make_svg(rows: list[dict[str, float]]) -> str:
    width = 900
    height = 520
    left = 78
    right = 28
    top = 36
    bottom = 68
    plot_width = width - left - right
    plot_height = height - top - bottom

    def x_position(load_factor: float) -> float:
        return left + (load_factor - LOAD_FACTORS[0]) / (
            LOAD_FACTORS[-1] - LOAD_FACTORS[0]
        ) * plot_width

    values = [
        row[key]
        for row in rows
        for key in (
            "success_average_nodes",
            "success_theory",
            "failure_average_nodes",
            "failure_theory",
        )
    ]
    y_max = math.ceil(max(values))

    def y_position(value: float) -> float:
        return top + plot_height - value / y_max * plot_height

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
        f'viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<text x="450" y="24" text-anchor="middle" font-family="sans-serif" '
        'font-size="18">Separate-chaining probe counts</text>',
    ]

    for tick in range(y_max + 1):
        y = y_position(float(tick))
        parts.extend(
            [
                f'<line x1="{left}" y1="{y:.1f}" x2="{width - right}" '
                f'y2="{y:.1f}" stroke="#dddddd"/>',
                f'<text x="{left - 12}" y="{y + 4:.1f}" text-anchor="end" '
                f'font-family="sans-serif" font-size="12">{tick}</text>',
            ]
        )

    parts.extend(
        [
            f'<line x1="{left}" y1="{top}" x2="{left}" y2="{height - bottom}" '
            'stroke="#333333"/>',
            f'<line x1="{left}" y1="{height - bottom}" x2="{width - right}" '
            f'y2="{height - bottom}" stroke="#333333"/>',
        ]
    )

    for tick in (0.25, 1.0, 2.0, 3.0, 4.0):
        x = x_position(tick)
        parts.append(
            f'<text x="{x:.1f}" y="{height - bottom + 22}" text-anchor="middle" '
            f'font-family="sans-serif" font-size="12">{tick:g}</text>'
        )

    parts.extend(
        [
            f'<text x="{left + plot_width / 2:.1f}" y="{height - 16}" '
            'text-anchor="middle" font-family="sans-serif" font-size="14">'
            'Load factor (alpha)</text>',
            f'<text x="20" y="{top + plot_height / 2:.1f}" '
            'text-anchor="middle" font-family="sans-serif" font-size="14" '
            f'transform="rotate(-90 20 {top + plot_height / 2:.1f})">'
            'Average nodes compared</text>',
        ]
    )

    series = (
        ("success_average_nodes", "#1769aa", "Success measured"),
        ("success_theory", "#73a9d8", "Success theory: 1 + alpha/2"),
        ("failure_average_nodes", "#c62828", "Failure measured"),
        ("failure_theory", "#ef8a8a", "Failure theory: alpha"),
    )
    for key, color, label in series:
        points = " ".join(
            f'{x_position(row["load_factor"]):.1f},'
            f'{y_position(row[key]):.1f}'
            for row in rows
        )
        parts.append(
            f'<polyline points="{points}" fill="none" stroke="{color}" '
            'stroke-width="2"/>'
        )
        for row in rows:
            parts.append(
                f'<circle cx="{x_position(row["load_factor"]):.1f}" '
                f'cy="{y_position(row[key]):.1f}" r="2.5" fill="{color}"/>'
            )

    legend_x = left + 8
    legend_y = top + 12
    for index, (key, color, label) in enumerate(series):
        column = index % 2
        line = index // 2
        x = legend_x + column * 340
        y = legend_y + line * 20
        parts.extend(
            [
                f'<line x1="{x}" y1="{y}" x2="{x + 24}" y2="{y}" '
                f'stroke="{color}" stroke-width="3"/>',
                f'<text x="{x + 31}" y="{y + 4}" font-family="sans-serif" '
                f'font-size="12">{label}</text>',
            ]
        )

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def run_experiment() -> list[dict[str, float]]:
    rng = random.Random(RANDOM_SEED)
    maximum_entries = int(CAPACITY * LOAD_FACTORS[-1])
    urls = [
        f"https://example.com/items/{index}/{rng.getrandbits(64):016x}"
        for index in range(maximum_entries)
    ]
    failures = [
        f"https://example.com/missing/{rng.getrandbits(128):032x}"
        for _ in range(FAILURE_QUERY_COUNT)
    ]

    table = HashTable(initial_capacity=CAPACITY, max_load=None)
    rows: list[dict[str, float]] = []
    inserted = 0

    for target_load in LOAD_FACTORS:
        target_entries = int(target_load * CAPACITY + 0.5)
        while inserted < target_entries:
            table.put(urls[inserted], "stored")
            inserted += 1

        successful_probes = 0
        for url in urls[:inserted]:
            value, probes = table.get_with_probes(url)
            if value != "stored":
                raise RuntimeError(f"inserted URL could not be found: {url}")
            successful_probes += probes

        failed_probes = 0
        for url in failures:
            value, probes = table.get_with_probes(url)
            if value is not None:
                raise RuntimeError(f"failure query unexpectedly matched: {url}")
            failed_probes += probes

        load_factor = inserted / CAPACITY
        rows.append(
            {
                "load_factor": load_factor,
                "success_average_nodes": successful_probes / inserted,
                "success_theory": 1 + load_factor / 2,
                "failure_average_nodes": failed_probes / len(failures),
                "failure_theory": load_factor,
            }
        )

    if table.capacity != CAPACITY:
        raise RuntimeError("hash table capacity changed during the experiment")
    return rows


def main() -> None:
    rows = run_experiment()
    csv_path = OUTPUT_DIR / "results.csv"
    svg_path = OUTPUT_DIR / "results.svg"

    fieldnames = (
        "load_factor",
        "success_average_nodes",
        "success_theory",
        "failure_average_nodes",
        "failure_theory",
    )
    with csv_path.open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(
            csv_file,
            fieldnames=fieldnames,
            lineterminator="\n",
        )
        writer.writeheader()
        writer.writerows(
            {
                key: f"{row[key]:.6f}"
                for key in fieldnames
            }
            for row in rows
        )

    svg_path.write_text(_make_svg(rows), encoding="utf-8")

    print(
        " load α | success mean | success theory | "
        "failure mean | failure theory"
    )
    print("-" * 75)
    for row in rows:
        print(
            f'{row["load_factor"]:7.3f} | '
            f'{row["success_average_nodes"]:12.4f} | '
            f'{row["success_theory"]:14.4f} | '
            f'{row["failure_average_nodes"]:12.4f} | '
            f'{row["failure_theory"]:14.4f}'
        )
    print(f"\nCSV: {csv_path}")
    print(f"SVG: {svg_path}")


if __name__ == "__main__":
    main()
