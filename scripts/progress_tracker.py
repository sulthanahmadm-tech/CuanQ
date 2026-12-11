#!/usr/bin/env python3
"""
CuanQ Single Source of Truth Progress Tracker, Adaptive Re-Planner & Playbook Engine
(scripts/progress_tracker.py — v1.2).

Manages:
  - memory/project_state.json    (SSoT active project, smoke-test state, daily funnel logs, archive)
  - memory/active_projects.md    (Auto-rendered human-readable dashboard)
  - memory/playbook_library.json (SSoT Post-Mortem history & personal conversion benchmarks)
  - memory/playbook_library.md   (Auto-rendered permanent playbook & lessons library)

CLI Commands:
  - init       : Initialize a new active project from Modul 4 (includes 24-48h Pre-Sell / Smoke-Test config).
  - smoke-test : Record 24-48h Pre-Sell / Smoke-Test validation verdict (PASSED / FAILED).
  - log        : Record daily execution, recompute remaining target, Adaptive Daily Re-Plan
                 (pace status, recommended daily outreach, today's top mission), & Smart Pivot Loop flags.
  - pivot      : Archive current project, write Post-Mortem to Playbook Library, and start pivoted project.
  - complete   : Close a finished project, archive it, and write Post-Mortem to Playbook Library.
  - status     : Inspect computed metrics, adaptive replan, & pivot alerts as JSON.
  - render     : Re-render memory/active_projects.md and memory/playbook_library.md from JSON SSoT.

Zero third-party dependencies (pure Python 3 stdlib).
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from datetime import date, datetime, timedelta
from pathlib import Path
from typing import Any, Dict, List, Optional

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_STATE_FILE = WORKSPACE_ROOT / "memory" / "project_state.json"
DEFAULT_MARKDOWN_FILE = WORKSPACE_ROOT / "memory" / "active_projects.md"
DEFAULT_PLAYBOOK_JSON = WORKSPACE_ROOT / "memory" / "playbook_library.json"
DEFAULT_PLAYBOOK_MD = WORKSPACE_ROOT / "memory" / "playbook_library.md"


def format_idr(amount: float) -> str:
    """Format Rupiah consistently (e.g., Rp13.000.000)."""
    rounded = int(round(amount))
    sign = "-" if rounded < 0 else ""
    return f"{sign}Rp{abs(rounded):,}".replace(",", ".")


def default_empty_state() -> Dict[str, Any]:
    return {
        "schema_version": "1.2",
        "last_updated": "",
        "active_project": None,
        "archived_projects": [],
    }


def default_empty_playbook() -> Dict[str, Any]:
    return {
        "schema_version": "1.2",
        "last_updated": "",
        "personal_benchmarks": {
            "total_projects_recorded": 0,
            "completed_projects": 0,
            "pivoted_projects": 0,
            "cumulative_net_income_idr": 0,
            "cumulative_outreach": 0,
            "cumulative_leads": 0,
            "cumulative_closings": 0,
            "avg_outreach_to_lead_pct": 0.0,
            "avg_lead_to_close_pct": 0.0,
            "avg_outreach_to_close_pct": 0.0,
            "avg_net_income_per_outreach_idr": 0,
        },
        "entries": [],
    }


def load_json_file(path: Path, default_factory) -> Dict[str, Any]:
    if not path.exists():
        return default_factory()
    return json.loads(path.read_text(encoding="utf-8-sig"))


def load_state(state_path: Path) -> Dict[str, Any]:
    data = load_json_file(state_path, default_empty_state)
    data.setdefault("schema_version", "1.2")
    data.setdefault("archived_projects", [])
    return data


def save_json_file(path: Path, payload: Dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload["last_updated"] = datetime.now().isoformat(timespec="seconds")
    path.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def recompute_playbook_benchmarks(playbook: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministically compute personal historical conversion benchmarks across all recorded projects."""
    entries = playbook.get("entries", [])
    total_projects = len(entries)
    completed = sum(1 for e in entries if e.get("outcome") == "COMPLETED")
    pivoted = sum(1 for e in entries if e.get("outcome") == "PIVOTED")
    cum_income = sum(int(round(e.get("total_net_income_idr", 0))) for e in entries)
    cum_outreach = sum(int(e.get("total_outreach", 0)) for e in entries)
    cum_leads = sum(int(e.get("total_leads", 0)) for e in entries)
    cum_closings = sum(int(e.get("total_closings", 0)) for e in entries)

    avg_o2l = round((cum_leads / cum_outreach) * 100.0, 2) if cum_outreach > 0 else 0.0
    avg_l2c = round((cum_closings / cum_leads) * 100.0, 2) if cum_leads > 0 else 0.0
    avg_o2c = round((cum_closings / cum_outreach) * 100.0, 2) if cum_outreach > 0 else 0.0
    avg_inc_per_outreach = round(cum_income / cum_outreach) if cum_outreach > 0 else 0

    playbook["personal_benchmarks"] = {
        "total_projects_recorded": total_projects,
        "completed_projects": completed,
        "pivoted_projects": pivoted,
        "cumulative_net_income_idr": cum_income,
        "cumulative_outreach": cum_outreach,
        "cumulative_leads": cum_leads,
        "cumulative_closings": cum_closings,
        "avg_outreach_to_lead_pct": avg_o2l,
        "avg_lead_to_close_pct": avg_l2c,
        "avg_outreach_to_close_pct": avg_o2c,
        "avg_net_income_per_outreach_idr": avg_inc_per_outreach,
    }
    return playbook


def append_playbook_postmortem(
    playbook_json_path: Path,
    playbook_md_path: Path,
    project: Dict[str, Any],
    outcome: str,
    what_worked: str,
    what_failed: str,
    playbook_rule: str,
) -> Dict[str, Any]:
    """Record a permanent Post-Mortem entry into playbook_library.json and auto-render Markdown."""
    playbook = load_json_file(playbook_json_path, default_empty_playbook)
    m = project["metrics"]

    income_per_outreach = (
        round(m["total_net_income_idr"] / m["total_outreach"])
        if m["total_outreach"] > 0
        else 0
    )

    entry = {
        "project_id": project["project_id"],
        "recorded_at": date.today().isoformat(),
        "outcome": outcome,
        "business_model": project["business_model"],
        "market_scope": project.get("market_scope", "hybrid"),
        "target_idr": project["target_idr"],
        "total_net_income_idr": m["total_net_income_idr"],
        "achievement_pct": m["progress_pct"],
        "days_executed": m["days_logged"],
        "total_outreach": m["total_outreach"],
        "total_leads": m["total_leads"],
        "total_closings": m["total_closings"],
        "actual_outreach_to_lead_pct": m["outreach_to_lead_pct"],
        "actual_lead_to_close_pct": m["lead_to_close_pct"],
        "effective_income_per_outreach_idr": income_per_outreach,
        "smoke_test_status": project.get("smoke_test", {}).get("status", "N/A"),
        "what_worked": what_worked.strip() or "-",
        "what_failed": what_failed.strip() or "-",
        "reusable_playbook_rule": playbook_rule.strip() or "-",
    }

    playbook.setdefault("entries", []).append(entry)
    recompute_playbook_benchmarks(playbook)
    save_json_file(playbook_json_path, playbook)
    render_playbook_markdown(playbook, playbook_md_path)
    return entry


def render_playbook_markdown(playbook: Dict[str, Any], playbook_md_path: Path) -> None:
    """Auto-render memory/playbook_library.md from memory/playbook_library.json."""
    b = playbook.get("personal_benchmarks", {})
    lines: List[str] = [
        "# CuanQ Post-Mortem & Playbook Library",
        "",
        "> **AUTO-GENERATED VIEW:** File ini di-render otomatis oleh `scripts/progress_tracker.py` dari `memory/playbook_library.json` setiap kali proyek selesai (`complete`) atau mengalami `pivot`.",
        "",
        "## Personal Conversion Benchmarks (Data Asli Pengguna)",
        f"- **Total Proyek Tercatat:** {b.get('total_projects_recorded', 0)} ({b.get('completed_projects', 0)} Selesai | {b.get('pivoted_projects', 0)} Pivot)",
        f"- **Total Cuan Bersih Kumulatif:** {format_idr(b.get('cumulative_net_income_idr', 0))}",
        f"- **Total Funnel Historis:** {b.get('cumulative_outreach', 0)} Outreach → {b.get('cumulative_leads', 0)} Leads ({b.get('avg_outreach_to_lead_pct', 0.0)}%) → {b.get('cumulative_closings', 0)} Closing ({b.get('avg_lead_to_close_pct', 0.0)}%)",
        f"- **Rata-Rata Nilai per 1 Outreach:** {format_idr(b.get('avg_net_income_per_outreach_idr', 0))} / outreach",
        "",
        "## Riwayat Post-Mortem & Aturan Main Terbukti",
    ]

    entries = playbook.get("entries", [])
    if not entries:
        lines.append(
            "- Belum ada catatan Post-Mortem. Jalankan `progress_tracker.py complete` atau `progress_tracker.py pivot` untuk mengisi Playbook Library secara otomatis."
        )
    else:
        lines.extend(
            [
                "| Tanggal | ID | Outcome | Model Bisnis | Capaian Cuan | O→L / L→C | Yang Berhasil | Yang Gagal / Hambatan | Aturan Playbook Permanen |",
                "| :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
            ]
        )
        for e in entries:
            worked = str(e.get("what_worked", "-")).replace("|", "/")
            failed = str(e.get("what_failed", "-")).replace("|", "/")
            rule = str(e.get("reusable_playbook_rule", "-")).replace("|", "/")
            lines.append(
                f"| {e.get('recorded_at', '-')} | `{e.get('project_id', '-')}` | **{e.get('outcome', '-')}** | "
                f"{e.get('business_model', '-')} | {format_idr(e.get('total_net_income_idr', 0))} ({e.get('achievement_pct', 0)}%) | "
                f"{e.get('actual_outreach_to_lead_pct', 0)}% / {e.get('actual_lead_to_close_pct', 0)}% | "
                f"{worked} | {failed} | {rule} |"
            )

    lines.append("")
    playbook_md_path.parent.mkdir(parents=True, exist_ok=True)
    playbook_md_path.write_text("\n".join(lines), encoding="utf-8")


def evaluate_pivot_alert(
    logs: List[Dict[str, Any]],
    min_daily_outreach: int,
    total_leads: int,
    sales_cycle_days: int = 3,
) -> Dict[str, Any]:
    """
    Evaluate 3-5 consecutive days of 0 leads or 0 closing (Pivot Loop trigger)
    and diagnose whether the root cause is Volume, Offer/Audience, or Closing.

    Respects `sales_cycle_days` for closing warnings so high-ticket offers with longer
    natural closing windows (e.g., 7 days) don't false-trigger on Day 3 while leads flow.
    """
    if not logs:
        return {
            "triggered": False,
            "trigger_level": "NONE",
            "consecutive_zero_leads_days": 0,
            "consecutive_zero_closing_days": 0,
            "closing_alert_threshold_days": max(3, sales_cycle_days),
            "trailing_avg_outreach": 0.0,
            "bottleneck_diagnosis": "NONE",
            "message": "Belum ada log eksekusi harian.",
        }

    ordered = sorted(logs, key=lambda x: x["day"])

    zero_leads_streak = 0
    for entry in reversed(ordered):
        if int(entry.get("leads", 0)) == 0:
            zero_leads_streak += 1
        else:
            break

    zero_closing_streak = 0
    for entry in reversed(ordered):
        if int(entry.get("closing", 0)) == 0:
            zero_closing_streak += 1
        else:
            break

    closing_warn_threshold = max(3, int(sales_cycle_days))
    closing_crit_threshold = max(5, closing_warn_threshold + 2)

    leads_triggered = zero_leads_streak >= 3
    closing_triggered = zero_closing_streak >= closing_warn_threshold

    if zero_leads_streak >= 5 or zero_closing_streak >= closing_crit_threshold:
        trigger_level = "CRITICAL_PIVOT_5D"
        triggered = True
    elif leads_triggered or closing_triggered:
        trigger_level = "WARNING_3D"
        triggered = True
    else:
        trigger_level = "NONE"
        triggered = False

    window_size = max(1, zero_leads_streak if zero_leads_streak >= 3 else min(3, len(ordered)))
    trailing_window = ordered[-window_size:]
    trailing_avg_outreach = round(
        sum(int(e.get("outreach", 0)) for e in trailing_window) / len(trailing_window), 2
    )

    diagnosis = "NONE"
    message = "Eksekusi berjalan normal; belum ada sinyal bottleneck kritis."

    if triggered:
        if leads_triggered:
            if trailing_avg_outreach < min_daily_outreach:
                diagnosis = "VOLUME_BOTTLENECK"
                message = (
                    f"[{trigger_level}] {zero_leads_streak} hari berturut-turut 0 leads, "
                    f"tetapi rata-rata outreach hanya {trailing_avg_outreach}/hari "
                    f"(di bawah target minimum {min_daily_outreach}/hari). "
                    "Perbaiki disiplin volume outreach terlebih dahulu sebelum mengganti ide bisnis."
                )
            else:
                diagnosis = "OFFER_OR_AUDIENCE_BOTTLENECK"
                message = (
                    f"[{trigger_level}] {zero_leads_streak} hari berturut-turut 0 leads meski "
                    f"rata-rata outreach {trailing_avg_outreach}/hari sudah memenuhi target. "
                    "PICU PIVOT LOOP: evaluasi target audiens, hook pesan outreach, atau struktur penawaran."
                )
        elif closing_triggered:
            if total_leads > 0:
                diagnosis = "CLOSING_BOTTLENECK"
                message = (
                    f"[{trigger_level}] {zero_closing_streak} hari berturut-turut 0 closing "
                    f"(melewati ambang sales cycle {closing_warn_threshold} hari) padahal sudah ada "
                    f"{total_leads} total leads. PICU PIVOT LOOP: audit harga, bukti portofolio/trust, "
                    "skema DP, atau skrip follow-up."
                )
            else:
                diagnosis = "VOLUME_BOTTLENECK"
                message = (
                    f"[{trigger_level}] {zero_closing_streak} hari berturut-turut 0 closing tanpa leads. "
                    "Tingkatkan volume outreach tertarget dan evaluasi penawaran awal."
                )

    return {
        "triggered": triggered,
        "trigger_level": trigger_level,
        "consecutive_zero_leads_days": zero_leads_streak,
        "consecutive_zero_closing_days": zero_closing_streak,
        "closing_alert_threshold_days": closing_warn_threshold,
        "trailing_avg_outreach": trailing_avg_outreach,
        "bottleneck_diagnosis": diagnosis,
        "message": message,
    }


def compute_adaptive_replan(
    project: Dict[str, Any],
    playbook_benchmarks: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Dreamer Idea #4: Adaptive Daily Re-Planning.
    Recalculates pace status, required daily outreach from actual conversion rates
    (or personal historical benchmarks), and outputs the single highest-impact mission for today.
    """
    m = project["metrics"]
    alert = project["pivot_alert"]
    smoke = project.get("smoke_test", {"status": "PENDING"})

    target_idr = int(project["target_idr"])
    ramp_up_days = int(project.get("ramp_up_days", 5))
    min_daily_outreach = int(project.get("min_daily_outreach", 10))
    days_logged = int(m["days_logged"])
    days_remaining = int(m["days_remaining"])
    post_ramp_daily = int(m["post_ramp_daily_target_idr"])
    req_daily_pace = int(m["required_daily_pace_idr"])

    # Ramp-up-aware expected income by today
    active_days_elapsed = max(0, days_logged - ramp_up_days)
    expected_income_by_today_idr = min(target_idr, active_days_elapsed * post_ramp_daily)
    actual_income = int(m["total_net_income_idr"])

    if m["remaining_target_idr"] == 0:
        pace_status = "COMPLETED"
    elif days_logged <= ramp_up_days and actual_income == 0:
        pace_status = "ON_TRACK"
    elif actual_income > expected_income_by_today_idr and (
        req_daily_pace <= post_ramp_daily
    ):
        pace_status = "AHEAD"
    elif req_daily_pace > round(post_ramp_daily * 1.5):
        pace_status = "CRITICAL_BEHIND"
    elif actual_income < expected_income_by_today_idr or req_daily_pace > post_ramp_daily:
        pace_status = "BEHIND"
    else:
        pace_status = "ON_TRACK"

    pace_delta_vs_plan_idr = req_daily_pace - post_ramp_daily

    # Estimate required daily outreach based on real conversion data (or personal benchmark)
    outreach_to_close_rate = 0.0
    rate_source = "minimum_baseline"
    if m["total_outreach"] >= 20 and m["total_closings"] >= 1:
        outreach_to_close_rate = m["total_closings"] / m["total_outreach"]
        rate_source = "current_project_actual"
    elif (
        playbook_benchmarks
        and playbook_benchmarks.get("cumulative_outreach", 0) >= 20
        and playbook_benchmarks.get("avg_outreach_to_close_pct", 0.0) > 0
    ):
        outreach_to_close_rate = playbook_benchmarks["avg_outreach_to_close_pct"] / 100.0
        rate_source = "personal_playbook_benchmark"

    if m["remaining_target_idr"] == 0:
        recommended_daily_outreach_now = 0
    elif outreach_to_close_rate > 0 and m["required_units_remaining"] > 0 and days_remaining > 0:
        total_outreach_needed = math.ceil(m["required_units_remaining"] / outreach_to_close_rate)
        recommended_daily_outreach_now = max(
            min_daily_outreach, math.ceil(total_outreach_needed / days_remaining)
        )
    elif pace_status in ("BEHIND", "CRITICAL_BEHIND"):
        recommended_daily_outreach_now = math.ceil(min_daily_outreach * 1.5)
    else:
        recommended_daily_outreach_now = min_daily_outreach

    # Deterministic Highest-Impact Mission for Today
    if pace_status == "COMPLETED":
        top_mission = (
            "TARGET TERCAPAI! Amankan testimoni klien, minta 2 referral dari klien puas, "
            "dan jalankan `progress_tracker.py complete` untuk menyimpan Playbook permanen."
        )
    elif smoke.get("status") == "PENDING":
        top_mission = (
            f"FASE PRE-SELL / SMOKE-TEST ({smoke.get('window_hours', 48)} jam): "
            f"Validasi minat bayar ({smoke.get('goal', '3 balasan tertarik / 1 DP')}) lewat warm network "
            "SEBELUM membangun produk/portofolio penuh. Setelah selesai, catat via `progress_tracker.py smoke-test`."
        )
    elif smoke.get("status") == "FAILED":
        top_mission = (
            "SMOKE-TEST GAGAL: Jangan lanjutkan produksi. Ubah sudut penawaran/harga untuk tes ulang cepat "
            "atau langsung jalankan `progress_tracker.py pivot` ke opsi berikutnya dari Modul 3."
        )
    elif alert.get("triggered"):
        diag = alert["bottleneck_diagnosis"]
        if diag == "VOLUME_BOTTLENECK":
            top_mission = (
                f"PERBAIKI VOLUME AKSI: Kirim minimal {recommended_daily_outreach_now} outreach tertarget "
                "hari ini (prioritaskan warm network + komunitas) tanpa mengganti ide bisnis dulu."
            )
        elif diag == "OFFER_OR_AUDIENCE_BOTTLENECK":
            top_mission = (
                "BEDAH PENAWARAN & AUDIENS: Ubah hook 2 kalimat pertama & perjelas hasil spesifik/garansi, "
                f"lalu A/B test ke {recommended_daily_outreach_now} prospek baru hari ini atau eksekusi pivot."
            )
        else:
            top_mission = (
                "FOKUS CLOSING LEADS AKTIF: Follow-up seluruh leads yang sudah masuk, gali keberatan harga, "
                "tawarkan paket entry/DP 50% rendah risiko, dan kirim 1 bukti hasil mini."
            )
    elif pace_status in ("BEHIND", "CRITICAL_BEHIND"):
        top_mission = (
            f"KEJAR PACE ({format_idr(req_daily_pace)}/hari): Prioritaskan follow-up seluruh leads hangat "
            f"dan kirim {recommended_daily_outreach_now} outreach via jalur warm network/referral untuk closing tercepat."
        )
    elif pace_status == "AHEAD":
        top_mission = (
            "PACE LEBIH CEPAT DARI RENCANA: Jaga kualitas delivery klien aktif agar tepat waktu, "
            "tawarkan upsell/paket lanjutan, dan kunci slot minggu depan."
        )
    else:
        top_mission = (
            f"JAGA RITME HARIAN: Eksekusi minimal {recommended_daily_outreach_now} outreach tertarget "
            "(utamakan warm network) + follow-up prospek yang membalas kemarin."
        )

    return {
        "pace_status": pace_status,
        "expected_income_by_today_idr": expected_income_by_today_idr,
        "pace_delta_vs_plan_idr": pace_delta_vs_plan_idr,
        "recommended_daily_outreach_now": recommended_daily_outreach_now,
        "outreach_estimate_source": rate_source,
        "todays_top_mission": top_mission,
    }


def recompute_project_metrics(
    project: Dict[str, Any],
    playbook_benchmarks: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Deterministically recompute all financial, pace, funnel, pivot, and adaptive replan metrics."""
    logs = sorted(project.get("daily_logs", []), key=lambda x: x["day"])
    project["daily_logs"] = logs
    project.setdefault(
        "smoke_test",
        {
            "status": "PENDING",
            "window_hours": 48,
            "goal": "Minimal 3 balasan tertarik atau 1 komitmen DP sebelum produksi penuh",
            "completed_at": "",
            "evidence": "",
        },
    )

    target_idr = int(round(project["target_idr"]))
    deadline_days = int(project["deadline_days"])
    ramp_up_days = int(project.get("ramp_up_days", 5))
    unit_margin_idr = int(round(project.get("unit_margin_idr", 0)))
    min_daily_outreach = int(project.get("min_daily_outreach", 10))
    sales_cycle_days = int(project.get("sales_cycle_days", 3))

    total_net_income_idr = sum(int(round(e.get("net_income_idr", 0))) for e in logs)
    total_outreach = sum(int(e.get("outreach", 0)) for e in logs)
    total_replies = sum(int(e.get("replies", 0)) for e in logs)
    total_leads = sum(int(e.get("leads", 0)) for e in logs)
    total_closings = sum(int(e.get("closing", 0)) for e in logs)

    remaining_target_idr = max(0, target_idr - total_net_income_idr)
    surplus_idr = max(0, total_net_income_idr - target_idr)
    progress_pct = (
        round(min(100.0, (total_net_income_idr / target_idr) * 100.0), 2)
        if target_idr > 0
        else 0.0
    )

    days_logged = max((int(e["day"]) for e in logs), default=0)
    days_remaining = max(0, deadline_days - days_logged)

    flat_daily_target_idr = round(target_idr / deadline_days) if deadline_days > 0 else target_idr
    active_selling_days = max(1, deadline_days - ramp_up_days)
    post_ramp_daily_target_idr = round(target_idr / active_selling_days)

    if remaining_target_idr == 0:
        required_daily_pace_idr = 0
    elif days_remaining > 0:
        required_daily_pace_idr = math.ceil(remaining_target_idr / days_remaining)
    else:
        required_daily_pace_idr = remaining_target_idr

    required_units_remaining = (
        math.ceil(remaining_target_idr / unit_margin_idr)
        if unit_margin_idr > 0 and remaining_target_idr > 0
        else 0
    )

    reply_rate_pct = round((total_replies / total_outreach) * 100.0, 2) if total_outreach > 0 else 0.0
    outreach_to_lead_pct = round((total_leads / total_outreach) * 100.0, 2) if total_outreach > 0 else 0.0
    lead_to_close_pct = round((total_closings / total_leads) * 100.0, 2) if total_leads > 0 else 0.0

    pivot_alert = evaluate_pivot_alert(
        logs=logs,
        min_daily_outreach=min_daily_outreach,
        total_leads=total_leads,
        sales_cycle_days=sales_cycle_days,
    )

    running_income = 0
    for entry in logs:
        running_income += int(round(entry.get("net_income_idr", 0)))
        entry["cumulative_income_idr"] = running_income
        entry["remaining_target_after_day_idr"] = max(0, target_idr - running_income)

    project["metrics"] = {
        "total_net_income_idr": total_net_income_idr,
        "remaining_target_idr": remaining_target_idr,
        "surplus_idr": surplus_idr,
        "progress_pct": progress_pct,
        "days_logged": days_logged,
        "days_remaining": days_remaining,
        "flat_daily_target_idr": flat_daily_target_idr,
        "post_ramp_daily_target_idr": post_ramp_daily_target_idr,
        "required_daily_pace_idr": required_daily_pace_idr,
        "required_units_remaining": required_units_remaining,
        "total_outreach": total_outreach,
        "total_replies": total_replies,
        "total_leads": total_leads,
        "total_closings": total_closings,
        "reply_rate_pct": reply_rate_pct,
        "outreach_to_lead_pct": outreach_to_lead_pct,
        "lead_to_close_pct": lead_to_close_pct,
    }
    project["pivot_alert"] = pivot_alert
    project["adaptive_replan"] = compute_adaptive_replan(project, playbook_benchmarks)
    return project


def render_markdown(state: Dict[str, Any], markdown_path: Path) -> None:
    """Auto-render memory/active_projects.md from memory/project_state.json."""
    lines: List[str] = [
        "# Active CuanQ Project Log",
        "",
        "> **AUTO-GENERATED VIEW:** File ini di-render otomatis oleh `scripts/progress_tracker.py` dari `memory/project_state.json`. Jangan mengedit angka secara manual.",
        "",
    ]

    active = state.get("active_project")
    if not active:
        lines.extend(
            [
                "## Target Aktif",
                "- **Status:** Belum ada proyek aktif. Selesaikan Modul 0–4 lalu jalankan `uv run python scripts/progress_tracker.py init ...`.",
                "",
            ]
        )
    else:
        m = active["metrics"]
        alert = active["pivot_alert"]
        replan = active.get("adaptive_replan", {})
        smoke = active.get("smoke_test", {})

        reality_line = active["reality_check_status"]
        if active.get("disclaimer_accepted_date"):
            reality_line += f" (Disclaimer disetujui user pada {active['disclaimer_accepted_date']})"

        smoke_line = f"**{smoke.get('status', 'PENDING')}** (Target {smoke.get('window_hours', 48)} jam: {smoke.get('goal', '-')})"
        if smoke.get("evidence"):
            smoke_line += f" — Bukti: {smoke['evidence']}"

        lines.extend(
            [
                "## Target Aktif",
                f"- **ID Proyek:** `{active['project_id']}`",
                f"- **Tujuan:** {active['goal']}",
                f"- **Target Bersih:** {format_idr(active['target_idr'])}",
                f"- **Tenggat Waktu:** {active['deadline_days']} Hari (Mulai: {active['start_date']} | Deadline: {active['deadline_date']})",
                f"- **Status Reality-Check:** {reality_line}",
                f"- **Model Bisnis Terpilih:** {active['business_model']} (`{active.get('market_scope', 'hybrid')}`)",
                f"- **Margin Bersih per Unit:** {format_idr(active.get('unit_margin_idr', 0))}",
                f"- **Status Pre-Sell / Smoke-Test:** {smoke_line}",
                f"- **Target Harian (Flat / Pasca Ramp-up {active.get('ramp_up_days', 5)} Hari):** {format_idr(m['flat_daily_target_idr'])} / {format_idr(m['post_ramp_daily_target_idr'])}",
                "",
                "## Ringkasan Progres, Funnel & Adaptive Re-Plan",
                f"- **Total Cuan Bersih Masuk:** {format_idr(m['total_net_income_idr'])} ({m['progress_pct']}%)",
                f"- **Sisa Target:** {format_idr(m['remaining_target_idr'])}"
                + (f" (Surplus: {format_idr(m['surplus_idr'])})" if m["surplus_idr"] > 0 else ""),
                f"- **Status Pace:** `{replan.get('pace_status', 'ON_TRACK')}` | {m['days_remaining']} hari tersisa → **{format_idr(m['required_daily_pace_idr'])} / hari**"
                + (
                    f" (±{m['required_units_remaining']} unit/klien lagi)"
                    if m["required_units_remaining"] > 0
                    else ""
                ),
                f"- **Rekomendasi Outreach Harian Saat Ini:** {replan.get('recommended_daily_outreach_now', active.get('min_daily_outreach', 10))} outreach/hari *(sumber: `{replan.get('outreach_estimate_source', 'minimum_baseline')}`)*",
                f"- **Funnel Kumulatif:** {m['total_outreach']} Outreach → {m['total_replies']} Replies ({m['reply_rate_pct']}%) → {m['total_leads']} Leads ({m['outreach_to_lead_pct']}%) → {m['total_closings']} Closing ({m['lead_to_close_pct']}%)",
                f"- **Misi Paling Berdampak Hari Ini:** {replan.get('todays_top_mission', '-')}",
                "",
            ]
        )

        if alert.get("triggered"):
            lines.extend(
                [
                    f"> ⚠️ **PIVOT LOOP ALERT ({alert['trigger_level']} — `{alert['bottleneck_diagnosis']}`):**",
                    f"> {alert['message']}",
                    "",
                ]
            )

        lines.extend(
            [
                "## Jurnal Eksekusi Harian",
                "| Hari | Tanggal | Aksi yang Dilakukan | Outreach / Replies / Leads / Closing | Cuan Bersih Masuk | Sisa Target | Catatan |",
                "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
            ]
        )

        logs = active.get("daily_logs", [])
        if not logs:
            lines.append(
                f"| 0 | {active['start_date']} | Proyek diinisialisasi — mulai Pre-Sell / Smoke-Test {smoke.get('window_hours', 48)} jam | 0 / 0 / 0 / 0 | Rp0 | {format_idr(active['target_idr'])} | Belum ada log harian |"
            )
        else:
            for e in logs:
                action_clean = str(e.get("action", "")).replace("|", "/")
                notes_clean = str(e.get("notes", "")).replace("|", "/") or "-"
                funnel_cell = (
                    f"{e.get('outreach', 0)} / {e.get('replies', 0)} / "
                    f"{e.get('leads', 0)} / {e.get('closing', 0)}"
                )
                lines.append(
                    f"| {e['day']} | {e['date']} | {action_clean} | {funnel_cell} | "
                    f"{format_idr(e.get('net_income_idr', 0))} | "
                    f"{format_idr(e.get('remaining_target_after_day_idr', 0))} | {notes_clean} |"
                )
        lines.append("")

    archived = state.get("archived_projects", [])
    if archived:
        lines.extend(
            [
                "## Arsip Proyek & Riwayat Pivot",
                "| ID | Outcome | Model Bisnis | Periode | Cuan Tercapai | Alasan / Ringkasan | Pelajaran Utama |",
                "| :--- | :--- | :--- | :--- | :--- | :--- | :--- |",
            ]
        )
        for arc in archived:
            arc_m = arc.get("metrics", {})
            reason = str(arc.get("archive_reason", "-")).replace("|", "/")
            lessons = str(arc.get("lessons_learned", "-")).replace("|", "/")
            lines.append(
                f"| `{arc.get('project_id', '-')}` | {arc.get('outcome', 'ARCHIVED')} | {arc.get('business_model', '-')} | "
                f"{arc.get('start_date', '-')} s/d {arc.get('archived_at', '-')} | "
                f"{format_idr(arc_m.get('total_net_income_idr', 0))} / {format_idr(arc.get('target_idr', 0))} | "
                f"{reason} | {lessons} |"
            )
        lines.append("")

    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.write_text("\n".join(lines), encoding="utf-8")


def cmd_init(
    args: argparse.Namespace,
    state_path: Path,
    markdown_path: Path,
    playbook_json_path: Path,
) -> Dict[str, Any]:
    if args.target_idr <= 0:
        raise ValueError("--target-idr harus lebih besar dari 0.")
    if args.deadline_days <= 0:
        raise ValueError("--deadline-days harus lebih besar dari 0.")
    if args.reality_status == "STRETCH_COMPATIBLE" and not args.disclaimer_date:
        raise ValueError(
            "Proyek dengan status STRETCH_COMPATIBLE wajib menyertakan --disclaimer-date "
            "(tanggal persetujuan disclaimer risiko oleh user)."
        )

    state = load_state(state_path)
    playbook = load_json_file(playbook_json_path, default_empty_playbook)
    benchmarks = playbook.get("personal_benchmarks")

    if state.get("active_project") and not args.archive_existing:
        raise ValueError(
            "Sudah ada proyek aktif. Gunakan --archive-existing, 'pivot', atau 'complete' agar histori lama tidak tertimpa."
        )

    if state.get("active_project") and args.archive_existing:
        old = state["active_project"]
        old["outcome"] = "ARCHIVED"
        old["archived_at"] = date.today().isoformat()
        old["archive_reason"] = "Diganti proyek baru via init --archive-existing"
        old["lessons_learned"] = "-"
        state["archived_projects"].append(old)

    start_dt = date.fromisoformat(args.start_date)
    deadline_dt = start_dt + timedelta(days=args.deadline_days)
    project_id = f"proj-{start_dt.strftime('%Y%m%d')}-{len(state['archived_projects']) + 1:02d}"

    project: Dict[str, Any] = {
        "project_id": project_id,
        "goal": args.goal,
        "target_idr": round(args.target_idr),
        "deadline_days": args.deadline_days,
        "start_date": start_dt.isoformat(),
        "deadline_date": deadline_dt.isoformat(),
        "reality_check_status": args.reality_status,
        "disclaimer_accepted_date": args.disclaimer_date or "",
        "business_model": args.business_model,
        "market_scope": args.market_scope,
        "unit_margin_idr": round(args.unit_margin_idr),
        "ramp_up_days": args.ramp_up_days,
        "min_daily_outreach": args.min_daily_outreach,
        "sales_cycle_days": args.sales_cycle_days,
        "smoke_test": {
            "status": "SKIPPED" if args.smoke_test_hours == 0 else "PENDING",
            "window_hours": args.smoke_test_hours,
            "goal": args.smoke_test_goal,
            "completed_at": "",
            "evidence": "",
        },
        "daily_logs": [],
    }
    recompute_project_metrics(project, benchmarks)
    state["active_project"] = project

    save_json_file(state_path, state)
    render_markdown(state, markdown_path)
    return {
        "action": "INIT_SUCCESS",
        "state_file": str(state_path),
        "markdown_file": str(markdown_path),
        "active_project": project,
    }


def cmd_smoke_test(
    args: argparse.Namespace,
    state_path: Path,
    markdown_path: Path,
    playbook_json_path: Path,
) -> Dict[str, Any]:
    state = load_state(state_path)
    project = state.get("active_project")
    if not project:
        raise ValueError("Tidak ada proyek aktif. Jalankan 'progress_tracker.py init' terlebih dahulu.")

    playbook = load_json_file(playbook_json_path, default_empty_playbook)
    project["smoke_test"] = {
        "status": args.status,
        "window_hours": project.get("smoke_test", {}).get("window_hours", 48),
        "goal": project.get("smoke_test", {}).get("goal", ""),
        "completed_at": date.today().isoformat(),
        "evidence": args.evidence.strip(),
    }
    recompute_project_metrics(project, playbook.get("personal_benchmarks"))
    save_json_file(state_path, state)
    render_markdown(state, markdown_path)
    return {
        "action": "SMOKE_TEST_RECORDED",
        "project_id": project["project_id"],
        "smoke_test": project["smoke_test"],
        "adaptive_replan": project["adaptive_replan"],
        "markdown_file": str(markdown_path),
    }


def cmd_log(
    args: argparse.Namespace,
    state_path: Path,
    markdown_path: Path,
    playbook_json_path: Path,
) -> Dict[str, Any]:
    state = load_state(state_path)
    project = state.get("active_project")
    if not project:
        raise ValueError("Tidak ada proyek aktif. Jalankan 'progress_tracker.py init' terlebih dahulu.")

    if args.day <= 0:
        raise ValueError("--day harus >= 1.")
    for field_name, val in (
        ("--outreach", args.outreach),
        ("--replies", args.replies),
        ("--leads", args.leads),
        ("--closing", args.closing),
    ):
        if val < 0:
            raise ValueError(f"{field_name} tidak boleh negatif.")

    log_date = args.date or date.today().isoformat()
    date.fromisoformat(log_date)

    entry: Dict[str, Any] = {
        "day": args.day,
        "date": log_date,
        "action": args.action.strip(),
        "outreach": args.outreach,
        "replies": args.replies,
        "leads": args.leads,
        "closing": args.closing,
        "net_income_idr": round(args.net_income),
        "notes": args.notes.strip(),
    }

    logs = project.get("daily_logs", [])
    replaced = False
    for idx, existing in enumerate(logs):
        if int(existing["day"]) == args.day:
            logs[idx] = entry
            replaced = True
            break
    if not replaced:
        logs.append(entry)

    playbook = load_json_file(playbook_json_path, default_empty_playbook)
    recompute_project_metrics(project, playbook.get("personal_benchmarks"))
    save_json_file(state_path, state)
    render_markdown(state, markdown_path)

    return {
        "action": "LOG_UPDATED" if replaced else "LOG_RECORDED",
        "project_id": project["project_id"],
        "logged_entry": entry,
        "metrics": project["metrics"],
        "adaptive_replan": project["adaptive_replan"],
        "pivot_alert": project["pivot_alert"],
        "markdown_file": str(markdown_path),
    }


def cmd_pivot(
    args: argparse.Namespace,
    state_path: Path,
    markdown_path: Path,
    playbook_json_path: Path,
    playbook_md_path: Path,
) -> Dict[str, Any]:
    state = load_state(state_path)
    old = state.get("active_project")
    if not old:
        raise ValueError("Tidak ada proyek aktif untuk di-pivot.")

    if args.reality_status == "STRETCH_COMPATIBLE" and not args.disclaimer_date:
        raise ValueError(
            "Pivot ke status STRETCH_COMPATIBLE wajib menyertakan --disclaimer-date."
        )

    recompute_project_metrics(old)
    today_dt = date.today()
    old["outcome"] = "PIVOTED"
    old["archived_at"] = today_dt.isoformat()
    old["archive_reason"] = args.reason.strip()
    old["lessons_learned"] = args.lessons.strip()
    state["archived_projects"].append(old)

    playbook_entry = append_playbook_postmortem(
        playbook_json_path=playbook_json_path,
        playbook_md_path=playbook_md_path,
        project=old,
        outcome="PIVOTED",
        what_worked=args.what_worked,
        what_failed=args.reason,
        playbook_rule=args.playbook_rule or args.lessons,
    )
    updated_playbook = load_json_file(playbook_json_path, default_empty_playbook)

    new_target = (
        round(args.target_idr)
        if args.target_idr is not None
        else max(1, int(old["metrics"]["remaining_target_idr"]))
    )
    new_deadline_days = (
        args.deadline_days
        if args.deadline_days is not None
        else max(1, int(old["metrics"]["days_remaining"]))
    )

    deadline_dt = today_dt + timedelta(days=new_deadline_days)
    project_id = f"proj-{today_dt.strftime('%Y%m%d')}-{len(state['archived_projects']) + 1:02d}"

    new_project: Dict[str, Any] = {
        "project_id": project_id,
        "goal": args.goal or f"{old['goal']} (Pivot)",
        "target_idr": new_target,
        "deadline_days": new_deadline_days,
        "start_date": today_dt.isoformat(),
        "deadline_date": deadline_dt.isoformat(),
        "reality_check_status": args.reality_status,
        "disclaimer_accepted_date": args.disclaimer_date or "",
        "business_model": args.new_business_model,
        "market_scope": args.market_scope,
        "unit_margin_idr": round(args.unit_margin_idr),
        "ramp_up_days": args.ramp_up_days,
        "min_daily_outreach": args.min_daily_outreach,
        "sales_cycle_days": args.sales_cycle_days,
        "smoke_test": {
            "status": "SKIPPED" if args.smoke_test_hours == 0 else "PENDING",
            "window_hours": args.smoke_test_hours,
            "goal": args.smoke_test_goal,
            "completed_at": "",
            "evidence": "",
        },
        "pivoted_from": old["project_id"],
        "daily_logs": [],
    }
    recompute_project_metrics(new_project, updated_playbook.get("personal_benchmarks"))
    state["active_project"] = new_project

    save_json_file(state_path, state)
    render_markdown(state, markdown_path)
    return {
        "action": "PIVOT_SUCCESS",
        "archived_project_id": old["project_id"],
        "playbook_postmortem": playbook_entry,
        "new_active_project": new_project,
        "markdown_file": str(markdown_path),
        "playbook_file": str(playbook_md_path),
    }


def cmd_complete(
    args: argparse.Namespace,
    state_path: Path,
    markdown_path: Path,
    playbook_json_path: Path,
    playbook_md_path: Path,
) -> Dict[str, Any]:
    state = load_state(state_path)
    active = state.get("active_project")
    if not active:
        raise ValueError("Tidak ada proyek aktif untuk diselesaikan.")

    recompute_project_metrics(active)
    today_dt = date.today()
    active["outcome"] = "COMPLETED"
    active["archived_at"] = today_dt.isoformat()
    active["archive_reason"] = args.summary.strip() or "Proyek selesai"
    active["lessons_learned"] = args.playbook_rule.strip() or args.what_worked.strip()
    state["archived_projects"].append(active)
    state["active_project"] = None

    playbook_entry = append_playbook_postmortem(
        playbook_json_path=playbook_json_path,
        playbook_md_path=playbook_md_path,
        project=active,
        outcome="COMPLETED",
        what_worked=args.what_worked,
        what_failed=args.what_failed,
        playbook_rule=args.playbook_rule,
    )

    save_json_file(state_path, state)
    render_markdown(state, markdown_path)
    return {
        "action": "PROJECT_COMPLETED",
        "completed_project_id": active["project_id"],
        "playbook_postmortem": playbook_entry,
        "markdown_file": str(markdown_path),
        "playbook_file": str(playbook_md_path),
    }


def cmd_status(state_path: Path, playbook_json_path: Path) -> Dict[str, Any]:
    state = load_state(state_path)
    playbook = load_json_file(playbook_json_path, default_empty_playbook)
    active = state.get("active_project")
    if active:
        recompute_project_metrics(active, playbook.get("personal_benchmarks"))
    return {
        "has_active_project": active is not None,
        "active_project": active,
        "archived_count": len(state.get("archived_projects", [])),
        "personal_benchmarks": playbook.get("personal_benchmarks", {}),
    }


def cmd_render(
    state_path: Path,
    markdown_path: Path,
    playbook_json_path: Path,
    playbook_md_path: Path,
) -> Dict[str, Any]:
    state = load_state(state_path)
    playbook = load_json_file(playbook_json_path, default_empty_playbook)
    recompute_playbook_benchmarks(playbook)
    if state.get("active_project"):
        recompute_project_metrics(state["active_project"], playbook.get("personal_benchmarks"))
        save_json_file(state_path, state)
    render_markdown(state, markdown_path)
    render_playbook_markdown(playbook, playbook_md_path)
    return {
        "action": "RENDER_SUCCESS",
        "state_file": str(state_path),
        "markdown_file": str(markdown_path),
        "playbook_file": str(playbook_md_path),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="CuanQ SSoT Progress Tracker, Adaptive Re-Planner & Playbook Engine"
    )
    parser.add_argument("--state-file", type=Path, default=DEFAULT_STATE_FILE)
    parser.add_argument("--markdown-file", type=Path, default=DEFAULT_MARKDOWN_FILE)
    parser.add_argument("--playbook-json", type=Path, default=DEFAULT_PLAYBOOK_JSON)
    parser.add_argument("--playbook-md", type=Path, default=DEFAULT_PLAYBOOK_MD)

    subparsers = parser.add_subparsers(dest="command", required=True)

    # init
    p_init = subparsers.add_parser("init", help="Inisialisasi proyek aktif baru dari Modul 4")
    p_init.add_argument("--goal", type=str, required=True)
    p_init.add_argument("--target-idr", type=float, required=True)
    p_init.add_argument("--deadline-days", type=int, required=True)
    p_init.add_argument("--start-date", type=str, default=date.today().isoformat())
    p_init.add_argument(
        "--reality-status", choices=["REALISTIC", "STRETCH_COMPATIBLE"], required=True
    )
    p_init.add_argument("--disclaimer-date", type=str, default="")
    p_init.add_argument("--business-model", type=str, required=True)
    p_init.add_argument("--market-scope", choices=["local", "global", "hybrid"], default="hybrid")
    p_init.add_argument("--unit-margin-idr", type=float, required=True)
    p_init.add_argument("--ramp-up-days", type=int, default=5)
    p_init.add_argument("--min-daily-outreach", type=int, default=10)
    p_init.add_argument(
        "--sales-cycle-days",
        type=int,
        default=3,
        help="Estimasi siklus closing alami (hari) untuk mencegah false positive high-ticket",
    )
    p_init.add_argument(
        "--smoke-test-hours",
        type=int,
        default=48,
        help="Durasi Pre-Sell / Smoke-Test awal (jam; 0 untuk skip)",
    )
    p_init.add_argument(
        "--smoke-test-goal",
        type=str,
        default="Minimal 3 balasan tertarik atau 1 komitmen DP sebelum produksi penuh",
    )
    p_init.add_argument("--archive-existing", action="store_true")

    # smoke-test
    p_smoke = subparsers.add_parser(
        "smoke-test", help="Catat hasil validasi Pre-Sell / Smoke-Test 24-48 jam"
    )
    p_smoke.add_argument("--status", choices=["PASSED", "FAILED"], required=True)
    p_smoke.add_argument("--evidence", type=str, required=True, help="Bukti validasi minat bayar")

    # log
    p_log = subparsers.add_parser("log", help="Catat progres harian, Adaptive Re-Plan & Pivot Loop")
    p_log.add_argument("--day", type=int, required=True)
    p_log.add_argument("--date", type=str, default="")
    p_log.add_argument("--action", type=str, required=True)
    p_log.add_argument("--outreach", type=int, default=0)
    p_log.add_argument("--replies", type=int, default=0)
    p_log.add_argument("--leads", type=int, default=0)
    p_log.add_argument("--closing", type=int, default=0)
    p_log.add_argument("--net-income", type=float, default=0.0)
    p_log.add_argument("--notes", type=str, default="")

    # pivot
    p_pivot = subparsers.add_parser(
        "pivot", help="Arsipkan proyek aktif, tulis Post-Mortem ke Playbook Library, & mulai pivot"
    )
    p_pivot.add_argument("--reason", type=str, required=True)
    p_pivot.add_argument("--lessons", type=str, default="-")
    p_pivot.add_argument("--what-worked", type=str, default="-")
    p_pivot.add_argument("--playbook-rule", type=str, default="")
    p_pivot.add_argument("--new-business-model", type=str, required=True)
    p_pivot.add_argument("--unit-margin-idr", type=float, required=True)
    p_pivot.add_argument(
        "--reality-status", choices=["REALISTIC", "STRETCH_COMPATIBLE"], required=True
    )
    p_pivot.add_argument("--disclaimer-date", type=str, default="")
    p_pivot.add_argument("--goal", type=str, default="")
    p_pivot.add_argument("--target-idr", type=float, default=None)
    p_pivot.add_argument("--deadline-days", type=int, default=None)
    p_pivot.add_argument("--market-scope", choices=["local", "global", "hybrid"], default="hybrid")
    p_pivot.add_argument("--ramp-up-days", type=int, default=3)
    p_pivot.add_argument("--min-daily-outreach", type=int, default=10)
    p_pivot.add_argument("--sales-cycle-days", type=int, default=3)
    p_pivot.add_argument("--smoke-test-hours", type=int, default=24)
    p_pivot.add_argument(
        "--smoke-test-goal",
        type=str,
        default="Minimal 3 balasan tertarik atau 1 DP dalam 24 jam",
    )

    # complete
    p_comp = subparsers.add_parser(
        "complete", help="Tutup proyek selesai & simpan Post-Mortem permanen ke Playbook Library"
    )
    p_comp.add_argument("--summary", type=str, default="Target tercapai / tenggat berakhir")
    p_comp.add_argument("--what-worked", type=str, required=True)
    p_comp.add_argument("--what-failed", type=str, default="-")
    p_comp.add_argument("--playbook-rule", type=str, required=True)

    # status & render
    subparsers.add_parser("status", help="Tampilkan ringkasan state, adaptive replan & benchmarks")
    subparsers.add_parser("render", help="Render ulang active_projects.md & playbook_library.md")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.command == "init":
            result = cmd_init(args, args.state_file, args.markdown_file, args.playbook_json)
        elif args.command == "smoke-test":
            result = cmd_smoke_test(args, args.state_file, args.markdown_file, args.playbook_json)
        elif args.command == "log":
            result = cmd_log(args, args.state_file, args.markdown_file, args.playbook_json)
        elif args.command == "pivot":
            result = cmd_pivot(
                args, args.state_file, args.markdown_file, args.playbook_json, args.playbook_md
            )
        elif args.command == "complete":
            result = cmd_complete(
                args, args.state_file, args.markdown_file, args.playbook_json, args.playbook_md
            )
        elif args.command == "status":
            result = cmd_status(args.state_file, args.playbook_json)
        elif args.command == "render":
            result = cmd_render(
                args.state_file, args.markdown_file, args.playbook_json, args.playbook_md
            )
        else:
            raise ValueError(f"Perintah tidak dikenal: {args.command}")
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2))
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
