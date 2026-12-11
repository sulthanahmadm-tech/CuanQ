#!/usr/bin/env python3
"""
CuanQ Hybrid Signal Filter & Adaptive Portfolio Selector (scripts/signal_filter.py).

Processes raw market signals from:
  1. mvanhorn/last30days-skill (global/remote social signals), AND/OR
  2. Structured web-search fallback JSON (Indonesian local market & resilient fallback).

Key deterministic behaviors:
  - Scores age_days, velocity_per_day, buying_intent_score (ID + EN intent markers),
    and supply_gap_score.
  - Classifies each signal into:
      * EARLY_RISING_3_7D
      * EVERGREEN_DEMAND
      * SATURATED_OR_LAGGING (discarded)
      * WATCHLIST
  - Enforces Adaptive Priority + Portfolio Output Rule:
      * Never hides EARLY_RISING_3_7D even when deadline <= 30 days.
      * Default mix for short deadline (<=30d) or low risk:
        2 EVERGREEN_DEMAND (Buying Intent safe track) + 1 EARLY_RISING_3_7D (viral accelerator).

Zero third-party dependencies (pure Python 3 stdlib).
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


# Deterministic Buying-Intent phrases (Indonesian + English)
BUYING_INTENT_KEYWORDS: Tuple[str, ...] = (
    # Indonesian local buying intent
    "butuh jasa",
    "cari jasa",
    "cari vendor",
    "cari freelancer",
    "open order",
    "berapa harga",
    "harga berapa",
    "kisaran harga",
    "ada yang jual",
    "rekomen",
    "rekomendasi jasa",
    "mau beli",
    "lagi butuh",
    "siap bayar",
    "budget",
    "jasa pembuatan",
    "jasa edit",
    "jasa desain",
    "tolong buatkan",
    # Global / English buying intent
    "looking for",
    "willing to pay",
    "anyone recommend",
    "need a",
    "need someone",
    "hiring",
    "hire a",
    "paying for",
    "how much does it cost",
    "alternative to",
    "frustrated with",
    "shut up and take my money",
    "is there a tool",
    "where can i buy",
    "seeking freelancer",
)

SUPPLY_LEVEL_TO_GAP_SCORE: Dict[str, int] = {
    "low": 85,
    "medium": 55,
    "high": 20,
}

SAMPLE_SCHEMA: Dict[str, Any] = {
    "data_source_mode": "hybrid_combined",
    "signals": [
        {
            "topic": "Jasa Redesign Katalog & Foto Produk UMKM untuk Shopee/TikTok",
            "source": "web_search_local",
            "market": "local",
            "age_days": 18,
            "engagement": 120,
            "demand_mentions": 9,
            "competitor_count": 4,
            "supply_level": "medium",
            "is_recurring": True,
            "summary": "Banyak pemilik UMKM bertanya cari jasa foto & katalog produk serta kisaran harga untuk naikkan konversi Shopee.",
            "sample_quotes": [
                "Ada rekomendasi jasa desain katalog produk UMKM? Lagi butuh cepat, budget 1-2jt."
            ],
            "url": "https://example.com/local-thread",
        },
        {
            "topic": "Setup Automasi WhatsApp AI Order-Bot untuk Toko Online Lokal",
            "source": "last30days",
            "market": "hybrid",
            "age_days": 5,
            "engagement": 480,
            "demand_mentions": 14,
            "competitor_count": 3,
            "supply_level": "low",
            "is_recurring": False,
            "summary": "Lonjakan diskusi 5 hari terakhir pemilik bisnis kecil yang mencari jasa setup bot balas chat WA otomatis.",
            "sample_quotes": [
                "Looking for someone to set up automated WhatsApp order intake, willing to pay!"
            ],
            "url": "https://example.com/trending-thread",
        },
    ],
}


def parse_age_days(item: Dict[str, Any], ref_date: date) -> float:
    """Resolve signal age in days from explicit age_days or ISO published_at/created_at."""
    if item.get("age_days") is not None:
        return max(0.0, float(item["age_days"]))

    for key in ("published_at", "created_at", "date", "timestamp"):
        raw = item.get(key)
        if not raw:
            continue
        if isinstance(raw, (int, float)):
            dt = datetime.fromtimestamp(float(raw), tz=timezone.utc).date()
            return max(0.0, float((ref_date - dt).days))
        if isinstance(raw, str):
            cleaned = raw.strip().replace("Z", "+00:00")
            try:
                dt = datetime.fromisoformat(cleaned).date()
                return max(0.0, float((ref_date - dt).days))
            except ValueError:
                try:
                    dt = date.fromisoformat(cleaned[:10])
                    return max(0.0, float((ref_date - dt).days))
                except ValueError:
                    continue

    # Default conservative fallback if no date metadata is present
    return 15.0


def extract_engagement(item: Dict[str, Any]) -> float:
    """Extract normalized engagement count across last30days and web fallback fields."""
    if item.get("engagement") is not None:
        return max(0.0, float(item["engagement"]))

    total = 0.0
    for key in ("score", "upvotes", "likes", "comments", "replies", "reposts", "shares", "views_k"):
        val = item.get(key)
        if isinstance(val, (int, float)):
            total += max(0.0, float(val))
    return total


def compute_buying_intent_score(item: Dict[str, Any]) -> Tuple[int, List[str]]:
    """Deterministically score buying intent (0-100) and return matched intent phrases."""
    if item.get("buying_intent_score") is not None:
        score = max(0, min(100, int(round(float(item["buying_intent_score"])))))
        return score, list(item.get("buying_intent_matches", []))

    text_parts: List[str] = [
        str(item.get("topic") or item.get("title") or ""),
        str(item.get("summary") or item.get("description") or item.get("text") or ""),
    ]
    quotes = item.get("sample_quotes") or item.get("quotes") or []
    if isinstance(quotes, list):
        text_parts.extend(str(q) for q in quotes)

    combined_lower = " ".join(text_parts).lower()
    matched = [kw for kw in BUYING_INTENT_KEYWORDS if kw in combined_lower]

    explicit_hits = int(item.get("buying_intent_hits") or 0)
    demand_mentions = int(item.get("demand_mentions") or 0)

    # Deterministic weighted score
    score = (len(matched) * 22) + (explicit_hits * 18) + min(30, demand_mentions * 4)
    if item.get("has_price_inquiry"):
        score += 20
    score = max(0, min(100, score))
    return score, matched


def compute_supply_gap_score(item: Dict[str, Any]) -> int:
    """Compute supply gap score (0-100; higher means lower saturation / more opportunity)."""
    if item.get("supply_gap_score") is not None:
        return max(0, min(100, int(round(float(item["supply_gap_score"])))))

    supply_level = str(item.get("supply_level") or "").strip().lower()
    demand_mentions = item.get("demand_mentions")
    competitor_count = item.get("competitor_count")

    if demand_mentions is not None and competitor_count is not None:
        demand = max(0.0, float(demand_mentions))
        comp = max(0.0, float(competitor_count))
        ratio = demand / max(1.0, comp)
        # Map demand-to-supply ratio smoothly to 10-95
        ratio_score = int(round(min(95.0, max(10.0, ratio * 35.0))))
        if supply_level in SUPPLY_LEVEL_TO_GAP_SCORE:
            return int(round((ratio_score + SUPPLY_LEVEL_TO_GAP_SCORE[supply_level]) / 2.0))
        return ratio_score

    if supply_level in SUPPLY_LEVEL_TO_GAP_SCORE:
        return SUPPLY_LEVEL_TO_GAP_SCORE[supply_level]

    return 50


def classify_signal(
    item: Dict[str, Any],
    ref_date: date,
    min_early_velocity: float,
) -> Dict[str, Any]:
    """Normalize, score, and classify a single market signal."""
    topic = str(item.get("topic") or item.get("title") or "Untitled Signal").strip()
    source = str(item.get("source") or item.get("platform") or "unknown").strip()
    market = str(item.get("market") or "hybrid").strip().lower()
    if market not in ("local", "global", "hybrid"):
        market = "hybrid"

    age_days = round(parse_age_days(item, ref_date), 2)
    engagement = round(extract_engagement(item), 2)
    velocity_per_day = round(engagement / max(age_days, 1.0), 2)
    buying_intent_score, intent_matches = compute_buying_intent_score(item)
    supply_gap_score = compute_supply_gap_score(item)
    demand_mentions = int(item.get("demand_mentions") or 0)
    is_recurring = bool(item.get("is_recurring", False))

    warnings: List[str] = []

    # Classification Matrix (Anti-Lagging + Buying-Intent Guard)
    is_early_window = 0.0 <= age_days <= 7.0
    if is_early_window and velocity_per_day >= min_early_velocity and supply_gap_score >= 45:
        category = "EARLY_RISING_3_7D"
        if buying_intent_score < 30:
            warnings.append(
                "Hype tinggi namun bukti Buying Intent masih rendah (<30) — wajib validasi pre-sell 48 jam."
            )
    elif buying_intent_score >= 40 and supply_gap_score >= 35 and (
        is_recurring or demand_mentions >= 2 or age_days <= 30.0
    ):
        category = "EVERGREEN_DEMAND"
    elif age_days > 14.0 or supply_gap_score < 35:
        category = "SATURATED_OR_LAGGING"
    else:
        category = "WATCHLIST"

    # Composite opportunity score (0-100)
    velocity_norm = min(100.0, (velocity_per_day / max(min_early_velocity * 3.0, 1.0)) * 100.0)
    if category == "EARLY_RISING_3_7D":
        composite_score = round(
            (velocity_norm * 0.40) + (buying_intent_score * 0.35) + (supply_gap_score * 0.25), 2
        )
    else:
        composite_score = round(
            (buying_intent_score * 0.50) + (supply_gap_score * 0.30) + (velocity_norm * 0.20), 2
        )

    return {
        "topic": topic,
        "source": source,
        "market": market,
        "category": category,
        "metrics": {
            "age_days": age_days,
            "engagement": engagement,
            "velocity_per_day": velocity_per_day,
            "buying_intent_score": buying_intent_score,
            "supply_gap_score": supply_gap_score,
            "composite_score": composite_score,
        },
        "buying_intent_matches": intent_matches,
        "summary": str(item.get("summary") or item.get("description") or "").strip(),
        "url": str(item.get("url") or "").strip(),
        "warnings": warnings,
    }


def matches_market_scope(signal_market: str, requested_scope: str) -> bool:
    """Filter signals cleanly according to local / global / hybrid scope."""
    if requested_scope == "hybrid":
        return True
    return signal_market in (requested_scope, "hybrid")


def build_portfolio(
    classified: List[Dict[str, Any]],
    deadline_days: int,
    risk_tolerance: str,
    market_scope: str,
) -> Dict[str, Any]:
    """
    Build Adaptive Portfolio (default 3 options):
      - Short deadline (<= 30d) or low risk:
        2 EVERGREEN_DEMAND (safe track) + 1 EARLY_RISING_3_7D (viral accelerator).
      - Longer deadline (> 30d) & high risk:
        2 EARLY_RISING_3_7D + 1 EVERGREEN_DEMAND.
      - Never hides EARLY_RISING_3_7D when available.
    """
    in_scope = [s for s in classified if matches_market_scope(s["market"], market_scope)]

    evergreen = sorted(
        [s for s in in_scope if s["category"] == "EVERGREEN_DEMAND"],
        key=lambda x: (x["metrics"]["buying_intent_score"], x["metrics"]["composite_score"]),
        reverse=True,
    )
    early_rising = sorted(
        [s for s in in_scope if s["category"] == "EARLY_RISING_3_7D"],
        key=lambda x: (x["metrics"]["composite_score"], x["metrics"]["velocity_per_day"]),
        reverse=True,
    )
    watchlist = sorted(
        [s for s in in_scope if s["category"] == "WATCHLIST"],
        key=lambda x: x["metrics"]["composite_score"],
        reverse=True,
    )
    discarded = [s for s in classified if s["category"] == "SATURATED_OR_LAGGING"]

    if deadline_days <= 30 or risk_tolerance == "low":
        strategy = "SAFE_TRACK_FIRST_WITH_VIRAL_ACCELERATOR"
        target_evergreen = 2
        target_early = 1
    elif risk_tolerance == "high":
        strategy = "VIRAL_MOMENTUM_FIRST_WITH_EVERGREEN_ANCHOR"
        target_evergreen = 1
        target_early = 2
    else:
        strategy = "BALANCED_HYBRID_TRACK"
        target_evergreen = 2
        target_early = 1

    portfolio: List[Dict[str, Any]] = []

    picked_evergreen = evergreen[:target_evergreen]
    picked_early = early_rising[:target_early]

    for item in picked_evergreen:
        enriched = dict(item)
        enriched["portfolio_role"] = "SAFE_TRACK_EVERGREEN"
        portfolio.append(enriched)

    for item in picked_early:
        enriched = dict(item)
        enriched["portfolio_role"] = "VIRAL_ACCELERATOR_EARLY_RISING"
        portfolio.append(enriched)

    # Backfill up to 3 recommendations if one bucket had fewer available items
    used_topics = {item["topic"] for item in portfolio}
    if len(portfolio) < 3:
        for pool, role in (
            (evergreen[target_evergreen:], "SAFE_TRACK_EVERGREEN"),
            (early_rising[target_early:], "VIRAL_ACCELERATOR_EARLY_RISING"),
            (watchlist, "WATCHLIST_CANDIDATE"),
        ):
            for item in pool:
                if len(portfolio) >= 3:
                    break
                if item["topic"] not in used_topics:
                    enriched = dict(item)
                    enriched["portfolio_role"] = role
                    portfolio.append(enriched)
                    used_topics.add(item["topic"])

    coverage_notes: List[str] = []
    if not picked_early:
        coverage_notes.append(
            "Belum ditemukan kandidat EARLY_RISING_3_7D yang lolos ambang velocity & supply gap; "
            "perluas kata kunci riset 7 hari terakhir jika ingin menambah opsi akselerator viral."
        )
    if not picked_evergreen:
        coverage_notes.append(
            "Belum ditemukan kandidat EVERGREEN_DEMAND dengan Buying Intent >= 40; "
            "tambahkan query riset berbasis pain point/pencarian jasa."
        )

    return {
        "portfolio_strategy": strategy,
        "recommended_portfolio": portfolio,
        "all_valid_signals": {
            "evergreen_demand": evergreen,
            "early_rising_3_7d": early_rising,
            "watchlist": watchlist,
        },
        "discarded_lagging_count": len(discarded),
        "discarded_lagging": discarded,
        "coverage_notes": coverage_notes,
    }


def load_raw_payload(args: argparse.Namespace) -> Tuple[str, List[Dict[str, Any]]]:
    """Load JSON input from file or stdin and normalize list container."""
    if args.stdin:
        raw_text = sys.stdin.read().lstrip("\ufeff")
    elif args.input:
        raw_text = Path(args.input).read_text(encoding="utf-8-sig")
    else:
        raise ValueError("Berikan --input <path>, --stdin, atau --sample-schema.")

    payload = json.loads(raw_text)
    if isinstance(payload, list):
        return "unspecified", payload
    if isinstance(payload, dict):
        mode = str(payload.get("data_source_mode") or "hybrid_combined")
        for key in ("signals", "items", "results", "topics", "data"):
            if isinstance(payload.get(key), list):
                return mode, payload[key]
        raise ValueError(
            "JSON object harus berisi list pada key 'signals', 'items', 'results', 'topics', atau 'data'."
        )
    raise ValueError("Format JSON tidak valid: harus berupa object atau list.")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="CuanQ Hybrid Signal Filter (last30days + Web Search Fallback)"
    )
    parser.add_argument("--input", type=str, help="Path ke file JSON sinyal mentah")
    parser.add_argument("--stdin", action="store_true", help="Baca JSON sinyal dari stdin")
    parser.add_argument(
        "--sample-schema",
        action="store_true",
        help="Tampilkan contoh skema JSON input untuk fallback web search",
    )
    parser.add_argument(
        "--deadline-days",
        type=int,
        default=30,
        help="Tenggat waktu target pengguna (hari)",
    )
    parser.add_argument(
        "--risk-tolerance",
        choices=["low", "medium", "high"],
        default="low",
        help="Toleransi risiko pengguna",
    )
    parser.add_argument(
        "--market-scope",
        choices=["local", "global", "hybrid"],
        default="hybrid",
        help="Cakupan pasar target",
    )
    parser.add_argument(
        "--min-early-velocity",
        type=float,
        default=15.0,
        help="Ambang minimal velocity_per_day untuk kategori EARLY_RISING_3_7D",
    )
    parser.add_argument(
        "--reference-date",
        type=str,
        default=date.today().isoformat(),
        help="Tanggal referensi perhitungan age_days (YYYY-MM-DD)",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.sample_schema:
        print(json.dumps(SAMPLE_SCHEMA, ensure_ascii=False, indent=2))
        return 0

    try:
        ref_date = date.fromisoformat(args.reference_date)
        data_source_mode, raw_items = load_raw_payload(args)
        classified = [
            classify_signal(item, ref_date=ref_date, min_early_velocity=args.min_early_velocity)
            for item in raw_items
        ]
        portfolio_result = build_portfolio(
            classified=classified,
            deadline_days=args.deadline_days,
            risk_tolerance=args.risk_tolerance,
            market_scope=args.market_scope,
        )
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2))
        return 1

    output = {
        "data_source_mode": data_source_mode,
        "reference_date": ref_date.isoformat(),
        "filters": {
            "deadline_days": args.deadline_days,
            "risk_tolerance": args.risk_tolerance,
            "market_scope": args.market_scope,
            "min_early_velocity": args.min_early_velocity,
        },
        "total_input_signals": len(raw_items),
        **portfolio_result,
    }
    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
