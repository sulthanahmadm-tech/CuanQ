#!/usr/bin/env python3
"""
CuanQ Deterministic Financial & Reality-Check Engine (scripts/finance_calc.py).

Supports Two-Stage Reality-Check:
  - stage1 (Modul 2 Pre-Check): Validates implied hourly rate, available hours,
    and liquid capital before spending time on market research.
  - stage2 (Modul 4 Full Validation): Validates Unit Economics (HPP, fees, net
    margin, BEP), Ramp-up Curve, Capacity Ceiling (production vs outreach hours),
    and Working Capital / Cashflow timing before locking a project.

Zero third-party dependencies (pure Python 3 stdlib).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any, Dict, List

# Ensure UTF-8 output on Windows consoles
if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


# Transparent deterministic hourly ceiling benchmarks (IDR / hour)
# Used ONLY in Stage 1 Pre-Check to prevent mathematically impossible targets early.
HOURLY_BENCHMARKS_IDR: Dict[str, Dict[str, int]] = {
    "local": {
        "beginner": 50_000,
        "intermediate": 125_000,
        "advanced": 275_000,
    },
    "hybrid": {
        "beginner": 75_000,
        "intermediate": 185_000,
        "advanced": 400_000,
    },
    "global": {
        "beginner": 100_000,
        "intermediate": 250_000,
        "advanced": 550_000,
    },
}

# Conservative 30-day net ROI factor for liquid capital leverage in Stage 1
STAGE1_CAPITAL_ROI_30D = 0.35
STAGE1_STRETCH_MULTIPLIER = 1.80


def format_idr(amount: float) -> str:
    """Format numeric IDR value with Indonesian thousand separators."""
    rounded = int(round(amount))
    sign = "-" if rounded < 0 else ""
    return f"{sign}Rp{abs(rounded):,}".replace(",", ".")


def run_stage1(args: argparse.Namespace) -> Dict[str, Any]:
    """Run Stage 1 Pre-Check (Modul 2) based on time, capital, skill, and market scope."""
    if args.target_idr <= 0:
        raise ValueError("--target-idr harus lebih besar dari 0.")
    if args.deadline_days <= 0:
        raise ValueError("--deadline-days harus lebih besar dari 0.")
    if args.daily_hours <= 0 or args.daily_hours > 24:
        raise ValueError("--daily-hours harus di antara > 0 dan 24.")
    if args.capital_idr < 0:
        raise ValueError("--capital-idr tidak boleh negatif.")

    total_available_hours = round(args.daily_hours * args.deadline_days, 2)
    flat_daily_target_idr = round(args.target_idr / args.deadline_days)
    implied_hourly_rate_idr = round(args.target_idr / total_available_hours)

    hourly_ceiling_idr = HOURLY_BENCHMARKS_IDR[args.market_scope][args.skill_level]
    time_scale = min(1.0, args.deadline_days / 30.0)
    capital_boost_idr = round(args.capital_idr * STAGE1_CAPITAL_ROI_30D * time_scale)

    realistic_projection_idr = round(
        (total_available_hours * hourly_ceiling_idr) + capital_boost_idr
    )
    stretch_ceiling_idr = round(realistic_projection_idr * STAGE1_STRETCH_MULTIPLIER)

    feasibility_ratio = (
        round(args.target_idr / realistic_projection_idr, 2)
        if realistic_projection_idr > 0
        else None
    )

    # Calculate recommended deadline days to reach target realistically at current daily hours
    daily_realistic_earning = args.daily_hours * hourly_ceiling_idr
    net_needed_from_labor = max(0.0, args.target_idr - capital_boost_idr)
    recommended_deadline_days = (
        math.ceil(net_needed_from_labor / daily_realistic_earning)
        if daily_realistic_earning > 0
        else args.deadline_days
    )

    warnings: List[str] = []
    if args.daily_hours < 1.5:
        warnings.append(
            "Waktu luang harian < 1,5 jam membatasi volume outreach & produksi secara signifikan."
        )
    if args.capital_idr == 0:
        warnings.append(
            "Modal tunai Rp0: prioritaskan model bisnis jasa berbasis skill/digital tanpa stok fisik."
        )

    if args.target_idr <= realistic_projection_idr:
        status = "REALISTIC"
        requires_disclaimer = False
        verdict_summary = (
            "Target masuk akal terhadap kapasitas waktu, modal, dan cakupan pasar. "
            "Lanjut ke Modul 3 (Trend Radar) dan kunci angka final di Stage 2 (Modul 4)."
        )
    elif args.target_idr <= stretch_ceiling_idr:
        status = "STRETCH_COMPATIBLE"
        requires_disclaimer = True
        warnings.append(
            f"Implied hourly rate ({format_idr(implied_hourly_rate_idr)}/jam) melebihi "
            f"baseline wajar ({format_idr(hourly_ceiling_idr)}/jam) — butuh penawaran high-ticket "
            "atau disiplin outreach & closing rate tinggi."
        )
        verdict_summary = (
            "Target bersifat agresif namun masih dalam jangkauan stretch jika memilih "
            "model high-margin/high-ticket. Wajib validasi ketat di Stage 2 dan tampilkan "
            "Disclaimer Risiko sebelum eksekusi."
        )
    else:
        status = "UNREALISTIC"
        requires_disclaimer = True
        warnings.append(
            f"Target ({format_idr(args.target_idr)}) melampaui batas stretch "
            f"({format_idr(stretch_ceiling_idr)}) untuk kapasitas {total_available_hours} jam "
            f"dan modal {format_idr(args.capital_idr)}."
        )
        verdict_summary = (
            f"Target belum realistis dalam {args.deadline_days} hari dengan kapasitas saat ini. "
            f"Proyeksi realistis: {format_idr(realistic_projection_idr)} dalam {args.deadline_days} hari, "
            f"atau perpanjang tenggat menjadi sekitar {recommended_deadline_days} hari."
        )

    return {
        "stage": "STAGE_1_PRECHECK",
        "status": status,
        "requires_risk_disclaimer": requires_disclaimer,
        "inputs": {
            "target_idr": round(args.target_idr),
            "deadline_days": args.deadline_days,
            "daily_hours": args.daily_hours,
            "capital_idr": round(args.capital_idr),
            "market_scope": args.market_scope,
            "skill_level": args.skill_level,
            "risk_tolerance": args.risk_tolerance,
        },
        "metrics": {
            "total_available_hours": total_available_hours,
            "flat_daily_target_idr": flat_daily_target_idr,
            "implied_hourly_rate_idr": implied_hourly_rate_idr,
            "benchmark_hourly_ceiling_idr": hourly_ceiling_idr,
            "capital_boost_idr": capital_boost_idr,
            "realistic_projection_idr": realistic_projection_idr,
            "stretch_ceiling_idr": stretch_ceiling_idr,
            "feasibility_ratio": feasibility_ratio,
            "recommended_deadline_days": recommended_deadline_days,
        },
        "warnings": warnings,
        "verdict_summary": verdict_summary,
        "next_step": (
            "Negosiasikan ulang target atau tenggat waktu bersama pengguna sebelum masuk Modul 3."
            if status == "UNREALISTIC"
            else "Lanjut ke Modul 3 (Trend Radar), lalu jalankan finance_calc.py stage2 setelah harga kompetitor tervalidasi."
        ),
    }


def run_stage2(args: argparse.Namespace) -> Dict[str, Any]:
    """Run Stage 2 Full Validation (Modul 4): Unit Economics, Capacity, Cashflow & Ramp-up."""
    if args.target_idr <= 0:
        raise ValueError("--target-idr harus lebih besar dari 0.")
    if args.deadline_days <= 0:
        raise ValueError("--deadline-days harus lebih besar dari 0.")
    if args.daily_hours <= 0 or args.daily_hours > 24:
        raise ValueError("--daily-hours harus di antara > 0 dan 24.")
    if args.capital_idr < 0:
        raise ValueError("--capital-idr tidak boleh negatif.")
    if args.price_idr <= 0:
        raise ValueError("--price-idr harus lebih besar dari 0.")
    if args.cogs_idr < 0 or args.fixed_fee_idr < 0 or args.fixed_setup_cost_idr < 0:
        raise ValueError("Biaya tidak boleh negatif.")
    if not (0.0 <= args.platform_fee_pct <= 100.0):
        raise ValueError("--platform-fee-pct harus di antara 0 dan 100.")
    if not (0.0 <= args.dp_pct <= 100.0):
        raise ValueError("--dp-pct harus di antara 0 dan 100.")
    if args.fulfillment_hours_per_unit < 0 or args.outreach_hours_per_day < 0:
        raise ValueError("Alokasi jam tidak boleh negatif.")
    if args.ramp_up_days < 0 or args.payout_delay_days < 0:
        raise ValueError("Jumlah hari tidak boleh negatif.")

    # 1. Unit Economics
    platform_fee_idr = round(args.price_idr * (args.platform_fee_pct / 100.0))
    net_margin_per_unit_idr = round(
        args.price_idr - args.cogs_idr - platform_fee_idr - args.fixed_fee_idr
    )
    margin_pct = round((net_margin_per_unit_idr / args.price_idr) * 100.0, 2)

    effective_target_with_setup_idr = round(args.target_idr + args.fixed_setup_cost_idr)

    blocking_issues: List[str] = []
    risk_warnings: List[str] = []
    recommendations: List[str] = []

    if net_margin_per_unit_idr <= 0:
        blocking_issues.append(
            f"Margin bersih per unit negatif/nol ({format_idr(net_margin_per_unit_idr)}). "
            "Harga jual tidak menutup HPP + fee platform + biaya tetap."
        )
        recommendations.append(
            "Naikkan harga jual atau pangkas HPP/fee platform agar margin bersih minimal 25%."
        )
        return {
            "stage": "STAGE_2_FULL_VALIDATION",
            "status": "UNREALISTIC",
            "requires_risk_disclaimer": True,
            "unit_economics": {
                "price_idr": round(args.price_idr),
                "cogs_idr": round(args.cogs_idr),
                "platform_fee_idr": platform_fee_idr,
                "fixed_fee_idr": round(args.fixed_fee_idr),
                "fixed_setup_cost_idr": round(args.fixed_setup_cost_idr),
                "net_margin_per_unit_idr": net_margin_per_unit_idr,
                "margin_pct": margin_pct,
                "bep_units": None,
                "required_units_total": None,
            },
            "blocking_issues": blocking_issues,
            "risk_warnings": risk_warnings,
            "realistic_projection_idr": 0,
            "recommendations": recommendations,
        }

    required_units_total = math.ceil(
        effective_target_with_setup_idr / net_margin_per_unit_idr
    )
    bep_units = (
        math.ceil(args.fixed_setup_cost_idr / net_margin_per_unit_idr)
        if args.fixed_setup_cost_idr > 0
        else 0
    )

    # 2. Ramp-up Curve & Active Selling Days
    active_selling_days = max(0, args.deadline_days - args.ramp_up_days)
    flat_daily_target_idr = round(args.target_idr / args.deadline_days)

    if active_selling_days <= 0:
        post_ramp_daily_target_idr = None
        required_units_per_active_day = None
        blocking_issues.append(
            f"Hari ramp-up ({args.ramp_up_days} hari) menghabiskan seluruh tenggat waktu "
            f"({args.deadline_days} hari) sehingga tersisa 0 hari jualan aktif."
        )
        recommendations.append(
            "Pangkas fase ramp-up menjadi 2-3 hari dengan strategi pre-sell / smoke test."
        )
    else:
        post_ramp_daily_target_idr = round(
            effective_target_with_setup_idr / active_selling_days
        )
        required_units_per_active_day = round(
            required_units_total / active_selling_days, 2
        )

    # 3. Capacity Ceiling (Production vs Outreach Hours)
    total_available_hours = round(args.daily_hours * args.deadline_days, 2)
    total_outreach_hours = round(
        min(total_available_hours, args.outreach_hours_per_day * args.deadline_days), 2
    )
    available_fulfillment_hours = round(
        max(0.0, total_available_hours - total_outreach_hours), 2
    )
    required_fulfillment_hours = round(
        required_units_total * args.fulfillment_hours_per_unit, 2
    )

    if args.fulfillment_hours_per_unit == 0:
        max_units_by_capacity = required_units_total
        capacity_utilization_pct = 0.0
        capacity_bottleneck = False
    elif available_fulfillment_hours <= 0:
        max_units_by_capacity = 0
        capacity_utilization_pct = None
        capacity_bottleneck = True
        blocking_issues.append(
            "Alokasi jam outreach per hari menghabiskan seluruh jam luang harian; "
            "tersisa 0 jam untuk produksi/fulfillment."
        )
        recommendations.append(
            "Kurangi alokasi jam outreach harian atau tambah jam luang agar ada jam produksi."
        )
    else:
        max_units_by_capacity = math.floor(
            available_fulfillment_hours / args.fulfillment_hours_per_unit
        )
        capacity_utilization_pct = round(
            (required_fulfillment_hours / available_fulfillment_hours) * 100.0, 2
        )
        capacity_bottleneck = required_units_total > max_units_by_capacity
        if capacity_utilization_pct > 115.0:
            blocking_issues.append(
                f"Terbentur Capacity Ceiling: butuh {required_fulfillment_hours} jam produksi "
                f"({required_units_total} unit), sedangkan kapasitas tersedia hanya "
                f"{available_fulfillment_hours} jam (maksimal {max_units_by_capacity} unit, "
                f"utilisasi {capacity_utilization_pct}%)."
            )
            recommendations.append(
                "Naikkan harga jual per paket (productized/high-ticket), otomasi/template-kan "
                "pengerjaan agar jam per unit turun, atau perpanjang tenggat waktu."
            )
        elif capacity_utilization_pct > 85.0:
            risk_warnings.append(
                f"Utilisasi kapasitas produksi tinggi ({capacity_utilization_pct}% dari "
                f"{available_fulfillment_hours} jam) — hampir tidak ada buffer untuk revisi klien."
            )

    # 4. Working Capital & Cashflow Timing Check
    upfront_cost_per_unit_idr = (
        round(args.cogs_idr)
        if args.upfront_cost_per_unit_idr < 0
        else round(args.upfront_cost_per_unit_idr)
    )
    dp_per_unit_idr = round(args.price_idr * (args.dp_pct / 100.0))
    working_capital_gap_per_unit_idr = max(0, upfront_cost_per_unit_idr - dp_per_unit_idr)
    initial_capital_required_idr = round(
        args.fixed_setup_cost_idr + working_capital_gap_per_unit_idr
    )
    cashflow_blocked = initial_capital_required_idr > args.capital_idr

    if cashflow_blocked:
        shortfall = round(initial_capital_required_idr - args.capital_idr)
        blocking_issues.append(
            f"Cashflow Blocked: butuh modal awal minimum {format_idr(initial_capital_required_idr)} "
            f"(setup + talangan unit pertama setelah DP {args.dp_pct}%), sedangkan modal tunai "
            f"hanya {format_idr(args.capital_idr)} (kurang {format_idr(shortfall)})."
        )
        recommendations.append(
            "Wajibkan skema DP minimal menutup 100% HPP (atau sistem Pre-Order lunas di muka), "
            "atau kurangi biaya setup awal menjadi Rp0."
        )

    cash_timing_blocked = (args.ramp_up_days + args.payout_delay_days) >= args.deadline_days
    if cash_timing_blocked:
        blocking_issues.append(
            f"Risiko Cash Timing: ramp-up ({args.ramp_up_days} hari) + jeda cair dana "
            f"({args.payout_delay_days} hari) >= tenggat waktu ({args.deadline_days} hari), "
            "sehingga dana pelunasan tidak sempat cair sebelum deadline."
        )
        recommendations.append(
            "Gunakan metode pembayaran transfer langsung/QRIS cair cepat dan kurangi hari ramp-up."
        )
    elif args.dp_pct < 100.0 and active_selling_days > 0 and args.payout_delay_days > max(
        2, active_selling_days // 3
    ):
        risk_warnings.append(
            f"Jeda pelunasan {args.payout_delay_days} hari cukup panjang dibanding jendela jualan "
            f"aktif ({active_selling_days} hari); transaksi di minggu terakhir berisiko baru cair "
            "setelah deadline."
        )

    # 5. Additional Volume & Margin Risk Signals
    if margin_pct < 20.0:
        risk_warnings.append(
            f"Margin bersih tipis ({margin_pct}%): rentan tergerus diskon, revisi, atau biaya tak terduga."
        )
    if required_units_per_active_day is not None and required_units_per_active_day > 5.0:
        risk_warnings.append(
            f"Volume penjualan tinggi ({required_units_per_active_day} unit/hari aktif) "
            "tanpa anggaran iklan berbayar — membutuhkan kanal distribusi/audiens yang sudah kuat."
        )
        recommendations.append(
            "Pertimbangkan bundling paket agar nilai transaksi naik dan jumlah unit harian turun."
        )

    # 6. Realistic Projection under This Exact Model
    if cashflow_blocked or active_selling_days <= 0:
        achievable_units = 0
    else:
        achievable_units = min(required_units_total, max_units_by_capacity)

    realistic_projection_idr = max(
        0, round((achievable_units * net_margin_per_unit_idr) - args.fixed_setup_cost_idr)
    )

    # 7. Final Deterministic Verdict
    if blocking_issues:
        status = "UNREALISTIC"
        requires_disclaimer = True
    elif risk_warnings:
        status = "STRETCH_COMPATIBLE"
        requires_disclaimer = True
    else:
        status = "REALISTIC"
        requires_disclaimer = False

    return {
        "stage": "STAGE_2_FULL_VALIDATION",
        "status": status,
        "requires_risk_disclaimer": requires_disclaimer,
        "unit_economics": {
            "price_idr": round(args.price_idr),
            "cogs_idr": round(args.cogs_idr),
            "platform_fee_pct": args.platform_fee_pct,
            "platform_fee_idr": platform_fee_idr,
            "fixed_fee_idr": round(args.fixed_fee_idr),
            "fixed_setup_cost_idr": round(args.fixed_setup_cost_idr),
            "net_margin_per_unit_idr": net_margin_per_unit_idr,
            "margin_pct": margin_pct,
            "bep_units": bep_units,
            "required_units_total": required_units_total,
        },
        "ramp_up_and_pace": {
            "deadline_days": args.deadline_days,
            "ramp_up_days": args.ramp_up_days,
            "active_selling_days": active_selling_days,
            "flat_daily_target_idr": flat_daily_target_idr,
            "post_ramp_daily_target_idr": post_ramp_daily_target_idr,
            "required_units_per_active_day": required_units_per_active_day,
        },
        "capacity_check": {
            "total_available_hours": total_available_hours,
            "total_outreach_hours": total_outreach_hours,
            "available_fulfillment_hours": available_fulfillment_hours,
            "required_fulfillment_hours": required_fulfillment_hours,
            "max_units_by_capacity": max_units_by_capacity,
            "capacity_utilization_pct": capacity_utilization_pct,
            "capacity_bottleneck": capacity_bottleneck,
        },
        "cashflow_check": {
            "liquid_capital_idr": round(args.capital_idr),
            "dp_pct": args.dp_pct,
            "dp_per_unit_idr": dp_per_unit_idr,
            "upfront_cost_per_unit_idr": upfront_cost_per_unit_idr,
            "working_capital_gap_per_unit_idr": working_capital_gap_per_unit_idr,
            "initial_capital_required_idr": initial_capital_required_idr,
            "payout_delay_days": args.payout_delay_days,
            "cashflow_blocked": cashflow_blocked,
            "cash_timing_blocked": cash_timing_blocked,
        },
        "realistic_projection_idr": realistic_projection_idr,
        "blocking_issues": blocking_issues,
        "risk_warnings": risk_warnings,
        "recommendations": recommendations,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="CuanQ Two-Stage Reality-Check & Grounded Unit Economics Calculator"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # Stage 1 subcommand
    p1 = subparsers.add_parser(
        "stage1", help="Modul 2 Pre-Check: validasi target terhadap jam, modal, & pasar"
    )
    p1.add_argument("--target-idr", type=float, required=True, help="Target cuan bersih (IDR)")
    p1.add_argument("--deadline-days", type=int, required=True, help="Tenggat waktu (hari)")
    p1.add_argument("--daily-hours", type=float, required=True, help="Jam luang bersih per hari")
    p1.add_argument("--capital-idr", type=float, default=0.0, help="Modal tunai siap pakai (IDR)")
    p1.add_argument(
        "--market-scope",
        choices=["local", "hybrid", "global"],
        default="hybrid",
        help="Cakupan pasar target",
    )
    p1.add_argument(
        "--skill-level",
        choices=["beginner", "intermediate", "advanced"],
        default="intermediate",
        help="Tingkat keahlian pengguna pada skill utama",
    )
    p1.add_argument(
        "--risk-tolerance",
        choices=["low", "medium", "high"],
        default="medium",
        help="Toleransi risiko pengguna",
    )

    # Stage 2 subcommand
    p2 = subparsers.add_parser(
        "stage2",
        help="Modul 4 Full Validation: Unit Economics, Capacity Ceiling, Cashflow & Ramp-up",
    )
    p2.add_argument("--target-idr", type=float, required=True, help="Target cuan bersih (IDR)")
    p2.add_argument("--deadline-days", type=int, required=True, help="Tenggat waktu (hari)")
    p2.add_argument("--daily-hours", type=float, required=True, help="Jam luang bersih per hari")
    p2.add_argument("--capital-idr", type=float, default=0.0, help="Modal tunai siap pakai (IDR)")
    p2.add_argument("--price-idr", type=float, required=True, help="Harga jual tervalidasi (IDR)")
    p2.add_argument("--cogs-idr", type=float, default=0.0, help="HPP / biaya langsung per unit (IDR)")
    p2.add_argument(
        "--platform-fee-pct",
        type=float,
        default=0.0,
        help="Persentase fee marketplace/payment gateway (0-100)",
    )
    p2.add_argument(
        "--fixed-fee-idr",
        type=float,
        default=0.0,
        help="Biaya tetap per unit/transaksi (IDR)",
    )
    p2.add_argument(
        "--fixed-setup-cost-idr",
        type=float,
        default=0.0,
        help="Biaya setup awal satu kali (IDR)",
    )
    p2.add_argument(
        "--fulfillment-hours-per-unit",
        type=float,
        required=True,
        help="Jam produksi/pengerjaan per 1 unit/klien",
    )
    p2.add_argument(
        "--outreach-hours-per-day",
        type=float,
        default=1.0,
        help="Alokasi jam outreach/marketing per hari",
    )
    p2.add_argument(
        "--ramp-up-days",
        type=int,
        default=5,
        help="Hari awal setup & validasi sebelum closing pertama",
    )
    p2.add_argument(
        "--upfront-cost-per-unit-idr",
        type=float,
        default=-1.0,
        help="Biaya talangan per unit sebelum dibayar klien (default = --cogs-idr)",
    )
    p2.add_argument(
        "--dp-pct",
        type=float,
        default=50.0,
        help="Persentase DP di muka dari klien/pembeli (0-100)",
    )
    p2.add_argument(
        "--payout-delay-days",
        type=int,
        default=3,
        help="Jeda hari pelunasan hingga kas cair di rekening",
    )

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        result = run_stage1(args) if args.command == "stage1" else run_stage2(args)
    except ValueError as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2))
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
