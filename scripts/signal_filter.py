#!/usr/bin/env python3
"""
CuanQ Hybrid Signal Filter & Adaptive Portfolio Selector (scripts/signal_filter.py — v1.3).

Natively ingests and merges raw market signals from:
  1. Installed mvanhorn/last30days-skill v4.x (`--emit=json`):
       - Report schema (`ranked_candidates`, `items_by_source`, `clusters`, `source_status`)
       - DiscoveryReport schema (`topics` with `momentum`, `velocity_score`, `engagement_by_source`)
  2. Structured web-search fallback / Indonesian local market JSON (`signals` / `items` / list).
  3. Multiple `--input` files simultaneously for true Hybrid (Global + Local ID) scoring.

Key deterministic behaviors:
  - Auto-discovers installed `last30days.py` across workspace and global paths (`--locate-last30days`).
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


WORKSPACE_ROOT = Path(__file__).resolve().parent.parent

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
    "paid tool",
    "would pay",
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


def locate_last30days_engine() -> Dict[str, Any]:
    """Auto-discover installed last30days.py across workspace and global skill directories."""
    home = Path.home()
    candidates = [
        ("workspace", WORKSPACE_ROOT / ".agent" / "skills" / "last30days" / "scripts" / "last30days.py"),
        ("workspace_agents", WORKSPACE_ROOT / ".agents" / "skills" / "last30days" / "scripts" / "last30days.py"),
        ("global_gemini", home / ".gemini" / "config" / "skills" / "last30days" / "scripts" / "last30days.py"),
        ("global_claude", home / ".claude" / "skills" / "last30days" / "scripts" / "last30days.py"),
    ]
    found: List[Dict[str, str]] = []
    for scope, path in candidates:
        if path.exists():
            found.append(
                {
                    "scope": scope,
                    "script_path": str(path),
                    "skill_dir": str(path.parent.parent),
                }
            )
    return {
        "installed": bool(found),
        "preferred": found[0] if found else None,
        "all_detected": found,
    }


def _sum_engagement_dict(eng: Any) -> float:
    """Flatten last30days engagement dicts (int/float or nested dict[str, dict]) to scalar."""
    if isinstance(eng, (int, float)):
        return max(0.0, float(eng))
    if isinstance(eng, dict):
        total = 0.0
        for key, val in eng.items():
            if isinstance(val, dict):
                total += _sum_engagement_dict(val)
            elif isinstance(val, (int, float)):
                # Downscale raw view counts so comments/likes/upvotes remain comparable
                if "view" in str(key).lower():
                    total += max(0.0, float(val)) / 200.0
                else:
                    total += max(0.0, float(val))
        return total
    return 0.0


def normalize_last30days_report(payload: Dict[str, Any]) -> Tuple[str, List[Dict[str, Any]], Dict[str, Any]]:
    """
    Adapt native last30days v4.x `--emit=json` output (`Report` or `DiscoveryReport`)
    into normalized signal dicts ready for deterministic scoring.
    """
    source_health: Dict[str, Any] = {}
    if isinstance(payload.get("source_status"), dict):
        for src, status_obj in payload["source_status"].items():
            if isinstance(status_obj, dict):
                source_health[src] = {
                    "state": status_obj.get("state"),
                    "items_returned": status_obj.get("items_returned", 0),
                }

    # Case A: DiscoveryReport (`topics` list with `why_spiking` & `momentum`)
    if isinstance(payload.get("topics"), list) and payload["topics"] and (
        "why_spiking" in payload["topics"][0] or "momentum" in payload["topics"][0]
    ):
        normalized: List[Dict[str, Any]] = []
        for t in payload["topics"]:
            momentum = str(t.get("momentum") or "building").lower()
            # "new-this-week" maps deterministically inside the 3-7 day early window
            age_days = 4.0 if momentum == "new-this-week" else 12.0
            eng_total = _sum_engagement_dict(t.get("engagement_by_source"))
            if eng_total == 0.0 and isinstance(t.get("velocity_score"), (int, float)):
                eng_total = float(t["velocity_score"]) * age_days
            corroboration = int(t.get("corroboration_count") or len(t.get("sources") or []) or 1)
            quotes = [t["top_comment"]] if t.get("top_comment") else []
            urls = t.get("evidence_urls") or []
            normalized.append(
                {
                    "topic": t.get("name") or "Untitled Discovery Topic",
                    "source": "last30days:" + ",".join(t.get("sources") or ["discovery"]),
                    "market": "global",
                    "age_days": age_days,
                    "engagement": round(eng_total, 2),
                    "demand_mentions": max(2, corroboration * 3),
                    "supply_level": "low" if momentum == "new-this-week" else "medium",
                    "is_recurring": momentum == "building",
                    "summary": t.get("why_spiking") or "",
                    "sample_quotes": quotes,
                    "url": urls[0] if urls else "",
                }
            )
        return "last30days_discovery", normalized, source_health

    # Case B: Standard Report (`ranked_candidates` or `items_by_source`)
    normalized = []
    ranked = payload.get("ranked_candidates")
    if isinstance(ranked, list) and ranked:
        for c in ranked:
            source_items = c.get("source_items") or []
            published_at = None
            bodies: List[str] = []
            eng_sum = _sum_engagement_dict(c.get("engagement"))
            for si in source_items:
                if not published_at and si.get("published_at"):
                    published_at = si["published_at"]
                if si.get("body"):
                    bodies.append(str(si["body"])[:300])
                if eng_sum == 0.0:
                    eng_sum += _sum_engagement_dict(si.get("engagement"))

            # Map last30days freshness (0-100) to approximate age_days if published_at missing
            age_days = None
            if not published_at and isinstance(c.get("freshness"), (int, float)):
                freshness = max(0.0, min(100.0, float(c["freshness"])))
                age_days = round(max(1.0, (100.0 - freshness) * 0.30), 2)

            sources_list = c.get("sources") or ([c.get("source")] if c.get("source") else ["last30days"])
            normalized.append(
                {
                    "topic": c.get("title") or "Untitled Candidate",
                    "source": "last30days:" + ",".join(str(s) for s in sources_list),
                    "market": "global",
                    "published_at": published_at,
                    "age_days": age_days,
                    "engagement": round(eng_sum, 2),
                    "demand_mentions": max(1, len(source_items) or len(sources_list)),
                    "supply_level": "low" if len(sources_list) >= 2 else "medium",
                    "is_recurring": len(source_items) >= 2,
                    "summary": str(c.get("snippet") or c.get("explanation") or ""),
                    "sample_quotes": bodies[:3],
                    "url": c.get("url") or "",
                }
            )
        return "last30days_report", normalized, source_health

    items_by_source = payload.get("items_by_source")
    if isinstance(items_by_source, dict) and items_by_source:
        for src_name, items in items_by_source.items():
            if not isinstance(items, list):
                continue
            for si in items:
                eng_sum = _sum_engagement_dict(si.get("engagement"))
                normalized.append(
                    {
                        "topic": si.get("title") or "Untitled Item",
                        "source": f"last30days:{src_name}",
                        "market": "global",
                        "published_at": si.get("published_at"),
                        "engagement": round(eng_sum, 2),
                        "demand_mentions": 1,
                        "supply_level": "medium",
                        "summary": str(si.get("snippet") or si.get("body") or "")[:400],
                        "sample_quotes": [str(si.get("body"))[:280]] if si.get("body") else [],
                        "url": si.get("url") or "",
                    }
                )
        return "last30days_items_by_source", normalized, source_health

    return "unknown", [], source_health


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

    return 15.0


def extract_engagement(item: Dict[str, Any]) -> float:
    """Extract normalized engagement count across last30days and web fallback fields."""
    if item.get("engagement") is not None:
        return _sum_engagement_dict(item["engagement"])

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


def parse_single_payload(payload: Any) -> Tuple[str, List[Dict[str, Any]], Dict[str, Any]]:
    """Parse one JSON document (native last30days Report/DiscoveryReport OR generic signals JSON)."""
    if isinstance(payload, list):
        return "custom_list", payload, {}

    if isinstance(payload, dict):
        # Detect native last30days v4.x output first
        if any(k in payload for k in ("ranked_candidates", "items_by_source")) or (
            isinstance(payload.get("topics"), list)
            and payload["topics"]
            and ("why_spiking" in payload["topics"][0] or "momentum" in payload["topics"][0])
        ):
            return normalize_last30days_report(payload)

        mode = str(payload.get("data_source_mode") or "web_search_fallback")
        for key in ("signals", "items", "results", "topics", "data"):
            if isinstance(payload.get(key), list):
                return mode, payload[key], {}
        raise ValueError(
            "JSON object harus berisi format last30days (`ranked_candidates`/`items_by_source`/`topics`) "
            "atau list pada key 'signals', 'items', 'results', 'topics', atau 'data'."
        )

    raise ValueError("Format JSON tidak valid: harus berupa object atau list.")


def load_all_payloads(args: argparse.Namespace) -> Tuple[str, List[Dict[str, Any]], Dict[str, Any]]:
    """Load and merge one or more JSON inputs (supports Hybrid last30days + local web search)."""
    raw_texts: List[str] = []
    if args.stdin:
        raw_texts.append(sys.stdin.read().lstrip("\ufeff"))
    if args.input:
        for path_str in args.input:
            raw_texts.append(Path(path_str).read_text(encoding="utf-8-sig"))

    if not raw_texts:
        raise ValueError("Berikan minimal satu --input <path>, --stdin, --locate-last30days, atau --sample-schema.")

    modes: List[str] = []
    merged_items: List[Dict[str, Any]] = []
    merged_health: Dict[str, Any] = {}

    for text in raw_texts:
        payload = json.loads(text)
        mode, items, health = parse_single_payload(payload)
        modes.append(mode)
        merged_items.extend(items)
        merged_health.update(health)

    unique_modes = list(dict.fromkeys(modes))
    combined_mode = (
        "hybrid_combined"
        if len(unique_modes) > 1
        else unique_modes[0]
    )
    return combined_mode, merged_items, merged_health


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="CuanQ Hybrid Signal Filter (Native last30days v4.x + Web Search Fallback)"
    )
    parser.add_argument(
        "--input",
        action="append",
        help="Path ke file JSON sinyal mentah (bisa dipanggil lebih dari sekali untuk merge hybrid)",
    )
    parser.add_argument("--stdin", action="store_true", help="Baca JSON sinyal dari stdin")
    parser.add_argument(
        "--sample-schema",
        action="store_true",
        help="Tampilkan contoh skema JSON input untuk fallback web search",
    )
    parser.add_argument(
        "--locate-last30days",
        action="store_true",
        help="Deteksi lokasi instalasi last30days.py di workspace maupun global",
    )
    parser.add_argument("--deadline-days", type=int, default=30)
    parser.add_argument(
        "--risk-tolerance", choices=["low", "medium", "high"], default="low"
    )
    parser.add_argument(
        "--market-scope", choices=["local", "global", "hybrid"], default="hybrid"
    )
    parser.add_argument("--min-early-velocity", type=float, default=15.0)
    parser.add_argument(
        "--reference-date", type=str, default=date.today().isoformat()
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    if args.locate_last30days:
        print(json.dumps(locate_last30days_engine(), ensure_ascii=False, indent=2))
        return 0

    if args.sample_schema:
        print(json.dumps(SAMPLE_SCHEMA, ensure_ascii=False, indent=2))
        return 0

    try:
        ref_date = date.fromisoformat(args.reference_date)
        data_source_mode, raw_items, source_health = load_all_payloads(args)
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

    output: Dict[str, Any] = {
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
    if source_health:
        output["last30days_source_health"] = source_health

    print(json.dumps(output, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
