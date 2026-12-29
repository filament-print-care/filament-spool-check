#!/usr/bin/env python3
"""Zero-dependency CLI to estimate remaining FDM filament and whole copies per spool.

Uses exact Decimal arithmetic so small margins (such as a 2 g difference when spool
tare is uncertain) are never obscured by binary floating-point rounding.
"""

from __future__ import annotations

import argparse
import csv
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation, ROUND_DOWN
import json
from pathlib import Path
import sys
from typing import Iterable


DEFAULT_TARE_CAUTION_G = Decimal("5")


@dataclass(frozen=True)
class SpoolCopyResult:
    gross_g: Decimal
    tare_g: Decimal
    reserve_g: Decimal
    per_print_g: Decimal
    net_remaining_g: Decimal
    usable_g: Decimal
    whole_copies: int
    leftover_after_copies_g: Decimal
    tight_margin_warning: bool


@dataclass(frozen=True)
class MulticolorRowResult:
    color: str
    net_remaining_g: Decimal
    usable_g: Decimal
    required_g: Decimal
    margin_g: Decimal
    fits: bool
    tight_margin_warning: bool


def parse_decimal(raw: str, field_name: str, *, allow_zero: bool = False) -> Decimal:
    cleaned = raw.strip().replace(",", ".")
    if not cleaned:
        raise ValueError(f"{field_name} is required.")
    try:
        value = Decimal(cleaned)
    except InvalidOperation as exc:
        raise ValueError(f"{field_name} must be a valid decimal number: {raw!r}") from exc
    if not value.is_finite():
        raise ValueError(f"{field_name} must be finite.")
    if allow_zero:
        if value < 0:
            raise ValueError(f"{field_name} must be 0 or greater.")
    else:
        if value <= 0:
            raise ValueError(f"{field_name} must be greater than 0.")
    return value


def estimate_whole_copies(
    gross_g: Decimal,
    tare_g: Decimal,
    per_print_g: Decimal,
    reserve_g: Decimal = Decimal("0"),
    caution_margin_g: Decimal = DEFAULT_TARE_CAUTION_G,
) -> SpoolCopyResult:
    """Estimate how many identical single-material prints fit on a partial spool."""
    if gross_g < 0 or tare_g < 0 or reserve_g < 0:
        raise ValueError("gross_g, tare_g, and reserve_g must be non-negative.")
    if per_print_g <= 0:
        raise ValueError("per_print_g must be greater than 0.")
    if caution_margin_g < 0:
        raise ValueError("caution_margin_g must be non-negative.")

    net_remaining = gross_g - tare_g
    usable = net_remaining - reserve_g
    if usable <= 0:
        return SpoolCopyResult(
            gross_g=gross_g,
            tare_g=tare_g,
            reserve_g=reserve_g,
            per_print_g=per_print_g,
            net_remaining_g=net_remaining,
            usable_g=usable,
            whole_copies=0,
            leftover_after_copies_g=usable,
            tight_margin_warning=True,
        )

    copies = int((usable / per_print_g).to_integral_value(rounding=ROUND_DOWN))
    leftover = usable - (per_print_g * copies)
    # Warn if even 1 copy fits with a narrow margin or if 0 copies fit.
    tight = copies == 0 or leftover <= caution_margin_g
    return SpoolCopyResult(
        gross_g=gross_g,
        tare_g=tare_g,
        reserve_g=reserve_g,
        per_print_g=per_print_g,
        net_remaining_g=net_remaining,
        usable_g=usable,
        whole_copies=copies,
        leftover_after_copies_g=leftover,
        tight_margin_warning=tight,
    )


def check_multicolor_rows(
    rows: Iterable[dict[str, str]],
    caution_margin_g: Decimal = DEFAULT_TARE_CAUTION_G,
) -> list[MulticolorRowResult]:
    """Check each color spool independently against its own slicer requirement."""
    results: list[MulticolorRowResult] = []
    for index, row in enumerate(rows, start=1):
        color = (row.get("color") or f"Color {index}").strip()
        gross = parse_decimal(row["gross_g"], f"{color}.gross_g", allow_zero=True)
        tare = parse_decimal(row["tare_g"], f"{color}.tare_g", allow_zero=True)
        reserve = parse_decimal(row.get("reserve_g", "0") or "0", f"{color}.reserve_g", allow_zero=True)
        required = parse_decimal(row["required_g"], f"{color}.required_g", allow_zero=False)
        net = gross - tare
        usable = net - reserve
        margin = usable - required
        fits = margin >= 0
        tight = (not fits) or margin <= caution_margin_g
        results.append(
            MulticolorRowResult(
                color=color,
                net_remaining_g=net,
                usable_g=usable,
                required_g=required,
                margin_g=margin,
                fits=fits,
                tight_margin_warning=tight,
            )
        )
    return results


def meters_to_grams(
    full_roll_net_g: Decimal,
    full_roll_length_m: Decimal,
    estimated_m: Decimal,
) -> Decimal:
    """Convert slicer meters to grams using the manufacturer's full-roll specs."""
    if full_roll_net_g <= 0 or full_roll_length_m <= 0:
        raise ValueError("Full-roll net weight and length must be greater than 0.")
    if estimated_m < 0:
        raise ValueError("Estimated meters must be 0 or greater.")
    grams_per_meter = full_roll_net_g / full_roll_length_m
    return (grams_per_meter * estimated_m).quantize(Decimal("0.01"))


def _fmt(d: Decimal) -> str:
    norm = d.normalize()
    s = format(norm, "f")
    return s if s != "-0" else "0"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="filament-spool-check",
        description="Check whether partial 3D printer spools have enough filament for single- or multi-color jobs.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_copies = sub.add_parser("copies", help="Estimate whole identical single-color copies on one partial spool.")
    p_copies.add_argument("--gross", required=True, help="Weighed partial spool total in grams (scale reading).")
    p_copies.add_argument("--tare", required=True, help="Empty spool weight in grams (use heavier spool if unsure).")
    p_copies.add_argument("--per-print", required=True, help="Slicer total per copy in grams including supports and waste.")
    p_copies.add_argument("--reserve", default="0", help="One-time manual purge or safety reserve in grams (default: 0).")
    p_copies.add_argument("--json", action="store_true", help="Output JSON.")

    p_multi = sub.add_parser("multicolor", help="Check a CSV of per-color spools independently.")
    p_multi.add_argument("--csv", required=True, type=Path, help="Path to CSV with columns: color,gross_g,tare_g,reserve_g,required_g")
    p_multi.add_argument("--json", action="store_true", help="Output JSON.")

    p_m2g = sub.add_parser("meters", help="Convert slicer meters to grams using manufacturer full-roll net weight and length.")
    p_m2g.add_argument("--full-net-g", required=True, help="Full-roll net filament weight in grams (e.g. 1000).")
    p_m2g.add_argument("--full-length-m", required=True, help="Manufacturer published full-roll length in meters (e.g. 330).")
    p_m2g.add_argument("--used-m", required=True, help="Slicer estimated filament length in meters.")
    p_m2g.add_argument("--json", action="store_true", help="Output JSON.")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)

    if args.command == "copies":
        res = estimate_whole_copies(
            gross_g=parse_decimal(args.gross, "--gross", allow_zero=True),
            tare_g=parse_decimal(args.tare, "--tare", allow_zero=True),
            per_print_g=parse_decimal(args.per_print, "--per-print", allow_zero=False),
            reserve_g=parse_decimal(args.reserve, "--reserve", allow_zero=True),
        )
        payload = {
            "net_remaining_g": _fmt(res.net_remaining_g),
            "usable_g": _fmt(res.usable_g),
            "per_print_g": _fmt(res.per_print_g),
            "whole_copies": res.whole_copies,
            "leftover_after_copies_g": _fmt(res.leftover_after_copies_g),
            "tight_margin_warning": res.tight_margin_warning,
        }
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print(f"Net filament remaining : {payload['net_remaining_g']} g")
            print(f"Usable after reserve   : {payload['usable_g']} g")
            print(f"Whole copies           : {payload['whole_copies']}")
            print(f"Leftover after copies  : {payload['leftover_after_copies_g']} g")
            if res.tight_margin_warning:
                print("Warning: Margin is 5 g or less (or zero copies fit). Uncertain spool tare can reverse a close result.")
        return 0

    if args.command == "multicolor":
        with args.csv.open("r", encoding="utf-8", newline="") as handle:
            reader = csv.DictReader(handle)
            rows = check_multicolor_rows(reader)
        all_fit = all(r.fits for r in rows)
        payload = {
            "all_colors_fit": all_fit,
            "colors": [
                {
                    "color": r.color,
                    "net_remaining_g": _fmt(r.net_remaining_g),
                    "usable_g": _fmt(r.usable_g),
                    "required_g": _fmt(r.required_g),
                    "margin_g": _fmt(r.margin_g),
                    "fits": r.fits,
                    "tight_margin_warning": r.tight_margin_warning,
                }
                for r in rows
            ],
        }
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            for item in payload["colors"]:
                status = "OK" if item["fits"] else "SHORT"
                note = " [TIGHT]" if item["fits"] and item["tight_margin_warning"] else ""
                print(
                    f"{item['color']:12s} | usable={item['usable_g']:>6s} g | req={item['required_g']:>6s} g | "
                    f"margin={item['margin_g']:>6s} g | {status}{note}"
                )
            print("Overall plate status:", "READY" if all_fit else "SHORTAGE ON AT LEAST ONE SPOOL")
        return 0 if all_fit else 2

    if args.command == "meters":
        grams = meters_to_grams(
            full_roll_net_g=parse_decimal(args.full_net_g, "--full-net-g"),
            full_roll_length_m=parse_decimal(args.full_length_m, "--full-length-m"),
            estimated_m=parse_decimal(args.used_m, "--used-m", allow_zero=True),
        )
        payload = {"estimated_g": _fmt(grams)}
        if args.json:
            print(json.dumps(payload, indent=2))
        else:
            print(f"Estimated filament mass: {payload['estimated_g']} g")
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
