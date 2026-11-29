"""Compare separate chaining and linear probing search costs."""

import csv
import math
import random
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from src.hash_table import HashTable
from src.linear_table import LinearProbingTable


CAPACITY = 4093
LOAD_FACTORS = tuple(step / 10 for step in range(1, 10))
RANDOM_SEED = 20261129
REPETITIONS = 10
FAILURE_QUERY_COUNT = CAPACITY
OUTPUT_DIR = Path(__file__).resolve().parent


def _make_svg(rows: list[dict[str, float]]) -> str:
    width = 1120
    height = 570
    plot_top = 112
    plot_bottom = 484
    plot_height = plot_bottom - plot_top
    panels = (
        ("success", "Successful search", "Average probes"),
        ("failure", "Unsuccessful search", "Average probes"),
    )
    panel_lefts = (86, 618)
    panel_width = 438

    def x_position(load_factor: float, left: int) -> float:
        return left + (load_factor - 0.1) / 0.8 * panel_width

    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
        f'height="{height}" viewBox="0 0 {width} {height}">',
        '<rect width="100%" height="100%" fill="white"/>',
        '<text x="560" y="30" text-anchor="middle" font-family="sans-serif" '
        'font-size="20">Hash table search cost vs. load factor</text>',
    ]

    for panel_index, (kind, title, y_label) in enumerate(panels):
        left = panel_lefts[panel_index]
        measured_keys = (
            f"chain_{kind}_average_probes",
            f"linear_{kind}_average_probes",
        )
        theory_keys = (
            f"chain_{kind}_theory",
            f"linear_{kind}_theory",
        )
        y_max = math.ceil(
            max(row[key] for row in rows for key in measured_keys + theory_keys)
        )
        tick_step = max(1, math.ceil(y_max / 8))
        y_limit = math.ceil(y_max / tick_step) * tick_step

        parts.append(
            f'<text x="{left + panel_width / 2:.1f}" y="82" '
            'text-anchor="middle" font-family="sans-serif" font-size="16">'
            f"{title}</text>"
        )

        for tick in range(0, y_limit + 1, tick_step):
            y = plot_bottom - tick / y_limit * plot_height
            parts.extend(
                [
                    f'<line x1="{left}" y1="{y:.1f}" '
                    f'x2="{left + panel_width}" y2="{y:.1f}" '
                    'stroke="#dddddd"/>',
                    f'<text x="{left - 10}" y="{y + 4:.1f}" '
                    'text-anchor="end" font-family="sans-serif" '
                    f'font-size="11">{tick}</text>',
                ]
            )

        parts.extend(
            [
                f'<line x1="{left}" y1="{plot_top}" x2="{left}" '
                f'y2="{plot_bottom}" stroke="#333333"/>',
                f'<line x1="{left}" y1="{plot_bottom}" '
                f'x2="{left + panel_width}" y2="{plot_bottom}" '
                'stroke="#333333"/>',
            ]
        )

        for row in rows:
            load_factor = row["target_load_factor"]
            x = x_position(load_factor, left)
            parts.append(
                f'<text x="{x:.1f}" y="{plot_bottom + 20}" '
                'text-anchor="middle" font-family="sans-serif" '
                f'font-size="10">{load_factor:.1f}</text>'
            )

        parts.append(
            f'<text x="{left + panel_width / 2:.1f}" y="{plot_bottom + 48}" '
            'text-anchor="middle" font-family="sans-serif" font-size="13">'
            'Target load factor</text>'
        )
        parts.append(
            f'<text x="{left - 50}" y="{plot_top + plot_height / 2:.1f}" '
            'text-anchor="middle" font-family="sans-serif" font-size="12" '
            f'transform="rotate(-90 {left - 50} '
            f'{plot_top + plot_height / 2:.1f})">{y_label}</text>'
        )

        for key, color, label in (
            (f"chain_{kind}_average_probes", "#1769aa", "Chaining measured"),
            (f"chain_{kind}_theory", "#73a9d8", "Chaining theory"),
            (f"linear_{kind}_average_probes", "#c62828", "Linear measured"),
            (f"linear_{kind}_theory", "#ef8a8a", "Linear theory"),
        ):
            points = " ".join(
                f'{x_position(row["target_load_factor"], left):.1f},'
                f'{plot_bottom - row[key] / y_limit * plot_height:.1f}'
                for row in rows
            )
            dash = ' stroke-dasharray="6 4"' if key.endswith("_theory") else ""
            parts.append(
                f'<polyline points="{points}" fill="none" stroke="{color}"'
                f'{dash} stroke-width="2"/>'
            )
            if not key.endswith("_theory"):
                for row in rows:
                    parts.append(
                        f'<circle cx="{x_position(row["target_load_factor"], left):.1f}" '
                        f'cy="{plot_bottom - row[key] / y_limit * plot_height:.1f}" '
                        f'r="2.5" fill="{color}"/>'
                    )

    legend = (
        ("#1769aa", "Measured: chaining"),
        ("#73a9d8", "Theory: chaining"),
        ("#c62828", "Measured: linear probing"),
        ("#ef8a8a", "Theory: linear probing"),
    )
    for index, (color, label) in enumerate(legend):
        x = 170 + index * 235
        dash = ' stroke-dasharray="6 4"' if label.startswith("Theory") else ""
        parts.extend(
            [
                f'<line x1="{x}" y1="54" x2="{x + 22}" y2="54" '
                f'stroke="{color}"{dash} stroke-width="3"/>',
                f'<text x="{x + 29}" y="58" font-family="sans-serif" '
                f'font-size="11">{label}</text>',
            ]
        )

    parts.append("</svg>")
    return "\n".join(parts) + "\n"


def _run_seed(seed: int) -> list[dict[str, float]]:
    rng = random.Random(seed)
    maximum_entries = round(CAPACITY * LOAD_FACTORS[-1])
    urls = [
        f"https://example.com/items/{index}/{rng.getrandbits(64):016x}"
        for index in range(maximum_entries)
    ]
    failures = [
        f"https://example.com/missing/{rng.getrandbits(128):032x}"
        for _ in range(FAILURE_QUERY_COUNT)
    ]

    chain_table = HashTable(initial_capacity=CAPACITY, max_load=None)
    linear_table = LinearProbingTable(initial_capacity=CAPACITY, max_load=None)
    rows: list[dict[str, float]] = []
    inserted = 0

    for target_load in LOAD_FACTORS:
        target_entries = round(target_load * CAPACITY)
        while inserted < target_entries:
            url = urls[inserted]
            chain_table.put(url, "stored")
            linear_table.put(url, "stored")
            inserted += 1

        chain_success_probes = 0
        linear_success_probes = 0
        for url in urls[:inserted]:
            chain_value, chain_probes = chain_table.get_with_probes(url)
            linear_value, linear_probes = linear_table.get_with_probes(url)
            if chain_value != "stored" or linear_value != "stored":
                raise RuntimeError(f"inserted URL could not be found: {url}")
            chain_success_probes += chain_probes
            linear_success_probes += linear_probes

        chain_failure_probes = 0
        linear_failure_probes = 0
        for url in failures:
            chain_value, chain_probes = chain_table.get_with_probes(url)
            linear_value, linear_probes = linear_table.get_with_probes(url)
            if chain_value is not None or linear_value is not None:
                raise RuntimeError(f"failure query unexpectedly matched: {url}")
            chain_failure_probes += chain_probes
            linear_failure_probes += linear_probes

        load_factor = inserted / CAPACITY
        rows.append(
            {
                "target_load_factor": target_load,
                "load_factor": load_factor,
                "chain_success_average_probes": chain_success_probes / inserted,
                "chain_success_theory": 1 + load_factor / 2,
                "chain_failure_average_probes": (
                    chain_failure_probes / len(failures)
                ),
                "chain_failure_theory": load_factor,
                "linear_success_average_probes": linear_success_probes / inserted,
                "linear_success_theory": (
                    1 + 1 / (1 - load_factor)
                ) / 2,
                "linear_failure_average_probes": (
                    linear_failure_probes / len(failures)
                ),
                "linear_failure_theory": (
                    1 + 1 / (1 - load_factor) ** 2
                ) / 2,
            }
        )

    if chain_table.capacity != CAPACITY or linear_table.capacity != CAPACITY:
        raise RuntimeError("hash table capacity changed during the experiment")
    return rows


def run_experiment() -> list[dict[str, float]]:
    samples = [
        _run_seed(RANDOM_SEED + repetition)
        for repetition in range(REPETITIONS)
    ]
    averaged_rows: list[dict[str, float]] = []
    for row_index, sample_row in enumerate(samples[0]):
        averaged_rows.append(
            {
                key: sum(sample[row_index][key] for sample in samples) / REPETITIONS
                for key in sample_row
            }
        )
    return averaged_rows


def main() -> None:
    rows = run_experiment()
    csv_path = OUTPUT_DIR / "compare_results.csv"
    svg_path = OUTPUT_DIR / "compare_results.svg"
    fieldnames = (
        "target_load_factor",
        "load_factor",
        "chain_success_average_probes",
        "chain_success_theory",
        "chain_failure_average_probes",
        "chain_failure_theory",
        "linear_success_average_probes",
        "linear_success_theory",
        "linear_failure_average_probes",
        "linear_failure_theory",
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
                key: (
                    f"{row[key]:.12f}"
                    if key == "load_factor"
                    else f"{row[key]:.6f}"
                )
                for key in fieldnames
            }
            for row in rows
        )

    svg_path.write_text(_make_svg(rows), encoding="utf-8")

    print(
        "target α | actual α | chain success | theory | chain failure | theory | "
        "linear success | theory | linear failure | theory"
    )
    print("-" * 112)
    for row in rows:
        print(
            f'{row["target_load_factor"]:8.1f} | '
            f'{row["load_factor"]:8.4f} | '
            f'{row["chain_success_average_probes"]:13.4f} | '
            f'{row["chain_success_theory"]:6.4f} | '
            f'{row["chain_failure_average_probes"]:13.4f} | '
            f'{row["chain_failure_theory"]:6.4f} | '
            f'{row["linear_success_average_probes"]:14.4f} | '
            f'{row["linear_success_theory"]:6.4f} | '
            f'{row["linear_failure_average_probes"]:14.4f} | '
            f'{row["linear_failure_theory"]:6.4f}'
        )
    print(f"\nCSV: {csv_path}")
    print(f"SVG: {svg_path}")


if __name__ == "__main__":
    main()
