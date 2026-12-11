#!/usr/bin/env python3
"""
CuanQ Single Source of Truth Progress Tracker & Pivot Engine (scripts/progress_tracker.py).

Manages memory/project_state.json as the Single Source of Truth (SSoT) and
automatically renders memory/active_projects.md on every update.

CLI Commands:
  - init   : Initialize a new active project from validated Modul 4 parameters.
  - log    : Log daily execution (day, action, outreach, replies, leads, closing, net-income),
             recalculate remaining target, latest daily pace, funnel rates, and
             trigger automatic Pivot Loop warning flags (3-5 consecutive days 0 leads/0 closing).
  - pivot  : Archive current active project with lessons learned and launch a pivoted strategy.
  - status : Inspect computed metrics & pivot alerts as JSON without mutating state.
  - render : Re-render memory/active_projects.md from memory/project_state.json.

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


def format_idr(amount: float) -> str:
    """Format Rupiah consistently (e.g., Rp13.000.000)."""
    rounded = int(round(amount))
    sign = "-" if rounded < 0 else ""
    return f"{sign}Rp{abs(rounded):,}".replace(",", ".")


def default_empty_state() -> Dict[str, Any]:
    return {
        "schema_version": "1.1",
        "last_updated": "",
        "active_project": None,
        "archived_projects": [],
    }


def load_state(state_path: Path) -> Dict[str, Any]:
    if not state_path.exists():
        return default_empty_state()
    data = json.loads(state_path.read_text(encoding="utf-8-sig"))
    if "archived_projects" not in data:
        data["archived_projects"] = []
    return data


def save_state(state_path: Path, state: Dict[str, Any]) -> None:
    state_path.parent.mkdir(parents=True, exist_ok=True)
    state["last_updated"] = datetime.now().isoformat(timespec="seconds")
    state_path.write_text(
        json.dumps(state, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )


def evaluate_pivot_alert(
    logs: List[Dict[str, Any]],
    min_daily_outreach: int,
    total_leads: int,
) -> Dict[str, Any]:
    """
    Evaluate 3-5 consecutive days of 0 leads or 0 closing (Pivot Loop trigger)
    and diagnose whether the root cause is Volume, Offer/Audience, or Closing.
    """
    if not logs:
        return {
            "triggered": False,
            "trigger_level": "NONE",
            "consecutive_zero_leads_days": 0,
            "consecutive_zero_closing_days": 0,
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

    max_streak = max(zero_leads_streak, zero_closing_streak)
    if max_streak >= 5:
        trigger_level = "CRITICAL_PIVOT_5D"
        triggered = True
    elif max_streak >= 3:
        trigger_level = "WARNING_3D"
        triggered = True
    else:
        trigger_level = "NONE"
        triggered = False

    # Trailing outreach average over the zero-leads window (or last 3 days)
    window_size = max(1, zero_leads_streak if zero_leads_streak >= 3 else min(3, len(ordered)))
    trailing_window = ordered[-window_size:]
    trailing_avg_outreach = round(
        sum(int(e.get("outreach", 0)) for e in trailing_window) / len(trailing_window), 2
    )

    diagnosis = "NONE"
    message = "Eksekusi berjalan normal; belum ada sinyal bottleneck kritis."

    if triggered:
        if zero_leads_streak >= 3:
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
        elif zero_closing_streak >= 3:
            if total_leads > 0:
                diagnosis = "CLOSING_BOTTLENECK"
                message = (
                    f"[{trigger_level}] {zero_closing_streak} hari berturut-turut 0 closing "
                    f"padahal sudah ada {total_leads} total leads. "
                    "PICU PIVOT LOOP: audit keberatan harga, bukti portofolio/trust, skema DP, atau skrip follow-up."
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
        "trailing_avg_outreach": trailing_avg_outreach,
        "bottleneck_diagnosis": diagnosis,
        "message": message,
    }


def recompute_project_metrics(project: Dict[str, Any]) -> Dict[str, Any]:
    """Deterministically recompute all financial, pace, funnel, and pivot metrics."""
    logs = sorted(project.get("daily_logs", []), key=lambda x: x["day"])
    project["daily_logs"] = logs

    target_idr = int(round(project["target_idr"]))
    deadline_days = int(project["deadline_days"])
    ramp_up_days = int(project.get("ramp_up_days", 5))
    unit_margin_idr = int(round(project.get("unit_margin_idr", 0)))
    min_daily_outreach = int(project.get("min_daily_outreach", 10))

    total_net_income_idr = sum(int(round(e.get("net_income_idr", 0))) for e in logs)
    total_outreach = sum(int(e.get("outreach", 0)) for e in logs)
    total_replies = sum(int(e.get("replies", 0)) for e in logs)
    total_leads = sum(int(e.get("leads", 0)) for e in logs)
    total_closings = sum(int(e.get("closing", 0)) for e in logs)

    remaining_target_idr = max(0, target_idr - total_net_income_idr)
    surplus_idr = max(0, total_net_income_idr - target_idr)
    progress_pct = round(min(100.0, (total_net_income_idr / target_idr) * 100.0), 2) if target_idr > 0 else 0.0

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
    )

    # Update running cumulative remaining target per log row for exact auditability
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
                "- **Status:** Belum ada proyek aktif. Selesaikan Modul 0–4 lalu jalankan `python scripts/progress_tracker.py init ...`.",
                "",
            ]
        )
    else:
        m = active["metrics"]
        alert = active["pivot_alert"]

        reality_line = active["reality_check_status"]
        if active.get("disclaimer_accepted_date"):
            reality_line += f" (Disclaimer disetujui user pada {active['disclaimer_accepted_date']})"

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
                f"- **Target Harian (Flat / Pasca Ramp-up {active.get('ramp_up_days', 5)} Hari):** {format_idr(m['flat_daily_target_idr'])} / {format_idr(m['post_ramp_daily_target_idr'])}",
                "",
                "## Ringkasan Progres & Funnel Terkini",
                f"- **Total Cuan Bersih Masuk:** {format_idr(m['total_net_income_idr'])} ({m['progress_pct']}%)",
                f"- **Sisa Target:** {format_idr(m['remaining_target_idr'])}"
                + (f" (Surplus: {format_idr(m['surplus_idr'])})" if m["surplus_idr"] > 0 else ""),
                f"- **Sisa Hari / Pace Harian Dibutuhkan:** {m['days_remaining']} hari tersisa → **{format_idr(m['required_daily_pace_idr'])} / hari**"
                + (
                    f" (±{m['required_units_remaining']} unit/klien lagi)"
                    if m["required_units_remaining"] > 0
                    else ""
                ),
                f"- **Funnel Kumulatif:** {m['total_outreach']} Outreach → {m['total_replies']} Replies ({m['reply_rate_pct']}%) → {m['total_leads']} Leads ({m['outreach_to_lead_pct']}%) → {m['total_closings']} Closing ({m['lead_to_close_pct']}%)",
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
                f"| 0 | {active['start_date']} | Proyek diinisialisasi — siap eksekusi Hari 1 | 0 / 0 / 0 / 0 | Rp0 | {format_idr(active['target_idr'])} | Belum ada log harian |"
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
                "| ID | Model Bisnis | Periode | Cuan Tercapai | Alasan Arsip / Pivot | Pelajaran Utama |",
                "| :--- | :--- | :--- | :--- | :--- | :--- |",
            ]
        )
        for arc in archived:
            arc_m = arc.get("metrics", {})
            reason = str(arc.get("archive_reason", "-")).replace("|", "/")
            lessons = str(arc.get("lessons_learned", "-")).replace("|", "/")
            lines.append(
                f"| `{arc.get('project_id', '-')}` | {arc.get('business_model', '-')} | "
                f"{arc.get('start_date', '-')} s/d {arc.get('archived_at', '-')} | "
                f"{format_idr(arc_m.get('total_net_income_idr', 0))} / {format_idr(arc.get('target_idr', 0))} | "
                f"{reason} | {lessons} |"
            )
        lines.append("")

    markdown_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_path.write_text("\n".join(lines), encoding="utf-8")


def cmd_init(args: argparse.Namespace, state_path: Path, markdown_path: Path) -> Dict[str, Any]:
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
    if state.get("active_project") and not args.archive_existing:
        raise ValueError(
            "Sudah ada proyek aktif. Gunakan --archive-existing atau subcommand 'pivot' agar histori lama tidak tertimpa."
        )

    if state.get("active_project") and args.archive_existing:
        old = state["active_project"]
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
        "daily_logs": [],
    }
    recompute_project_metrics(project)
    state["active_project"] = project

    save_state(state_path, state)
    render_markdown(state, markdown_path)
    return {
        "action": "INIT_SUCCESS",
        "state_file": str(state_path),
        "markdown_file": str(markdown_path),
        "active_project": project,
    }


def cmd_log(args: argparse.Namespace, state_path: Path, markdown_path: Path) -> Dict[str, Any]:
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
    # Validate ISO date format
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

    recompute_project_metrics(project)
    save_state(state_path, state)
    render_markdown(state, markdown_path)

    return {
        "action": "LOG_UPDATED" if replaced else "LOG_RECORDED",
        "project_id": project["project_id"],
        "logged_entry": entry,
        "metrics": project["metrics"],
        "pivot_alert": project["pivot_alert"],
        "markdown_file": str(markdown_path),
    }


def cmd_pivot(args: argparse.Namespace, state_path: Path, markdown_path: Path) -> Dict[str, Any]:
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
    old["archived_at"] = today_dt.isoformat()
    old["archive_reason"] = args.reason.strip()
    old["lessons_learned"] = args.lessons.strip()
    state["archived_projects"].append(old)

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
        "pivoted_from": old["project_id"],
        "daily_logs": [],
    }
    recompute_project_metrics(new_project)
    state["active_project"] = new_project

    save_state(state_path, state)
    render_markdown(state, markdown_path)
    return {
        "action": "PIVOT_SUCCESS",
        "archived_project_id": old["project_id"],
        "new_active_project": new_project,
        "markdown_file": str(markdown_path),
    }


def cmd_status(state_path: Path) -> Dict[str, Any]:
    state = load_state(state_path)
    active = state.get("active_project")
    if active:
        recompute_project_metrics(active)
    return {
        "has_active_project": active is not None,
        "active_project": active,
        "archived_count": len(state.get("archived_projects", [])),
    }


def cmd_render(state_path: Path, markdown_path: Path) -> Dict[str, Any]:
    state = load_state(state_path)
    if state.get("active_project"):
        recompute_project_metrics(state["active_project"])
        save_state(state_path, state)
    render_markdown(state, markdown_path)
    return {
        "action": "RENDER_SUCCESS",
        "state_file": str(state_path),
        "markdown_file": str(markdown_path),
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="CuanQ Single Source of Truth Progress Tracker (JSON -> Markdown)"
    )
    parser.add_argument(
        "--state-file",
        type=Path,
        default=DEFAULT_STATE_FILE,
        help="Path ke memory/project_state.json",
    )
    parser.add_argument(
        "--markdown-file",
        type=Path,
        default=DEFAULT_MARKDOWN_FILE,
        help="Path ke memory/active_projects.md",
    )

    subparsers = parser.add_subparsers(dest="command", required=True)

    # init
    p_init = subparsers.add_parser("init", help="Inisialisasi proyek aktif baru dari Modul 4")
    p_init.add_argument("--goal", type=str, required=True, help="Tujuan target finansial")
    p_init.add_argument("--target-idr", type=float, required=True, help="Target cuan bersih (IDR)")
    p_init.add_argument("--deadline-days", type=int, required=True, help="Tenggat waktu (hari)")
    p_init.add_argument(
        "--start-date",
        type=str,
        default=date.today().isoformat(),
        help="Tanggal mulai proyek (YYYY-MM-DD)",
    )
    p_init.add_argument(
        "--reality-status",
        choices=["REALISTIC", "STRETCH_COMPATIBLE"],
        required=True,
        help="Status hasil Stage 2 Reality-Check",
    )
    p_init.add_argument(
        "--disclaimer-date",
        type=str,
        default="",
        help="Tanggal persetujuan disclaimer user (wajib untuk STRETCH_COMPATIBLE)",
    )
    p_init.add_argument("--business-model", type=str, required=True, help="Model bisnis terpilih")
    p_init.add_argument(
        "--market-scope",
        choices=["local", "global", "hybrid"],
        default="hybrid",
        help="Cakupan pasar",
    )
    p_init.add_argument(
        "--unit-margin-idr",
        type=float,
        required=True,
        help="Margin bersih per unit/klien dari finance_calc.py stage2",
    )
    p_init.add_argument("--ramp-up-days", type=int, default=5, help="Jumlah hari ramp-up")
    p_init.add_argument(
        "--min-daily-outreach",
        type=int,
        default=10,
        help="Batas minimum outreach harian untuk diagnosa bottleneck",
    )
    p_init.add_argument(
        "--archive-existing",
        action="store_true",
        help="Arsipkan proyek aktif yang ada jika ingin memulai baru",
    )

    # log
    p_log = subparsers.add_parser("log", help="Catat progres eksekusi harian & cek Pivot Loop")
    p_log.add_argument("--day", type=int, required=True, help="Hari ke-n (>= 1)")
    p_log.add_argument("--date", type=str, default="", help="Tanggal log (YYYY-MM-DD, default hari ini)")
    p_log.add_argument("--action", type=str, required=True, help="Ringkasan aksi yang dilakukan")
    p_log.add_argument("--outreach", type=int, default=0, help="Jumlah pesan/kontak outreach")
    p_log.add_argument("--replies", type=int, default=0, help="Jumlah balasan prospek")
    p_log.add_argument("--leads", type=int, default=0, help="Jumlah leads berminat/terkualifikasi")
    p_log.add_argument("--closing", type=int, default=0, help="Jumlah closing/penjualan sah")
    p_log.add_argument(
        "--net-income",
        type=float,
        default=0.0,
        help="Cuan bersih masuk hari ini (IDR)",
    )
    p_log.add_argument("--notes", type=str, default="", help="Catatan/kendala lapangan")

    # pivot
    p_pivot = subparsers.add_parser("pivot", help="Arsipkan proyek aktif & mulai strategi pivot")
    p_pivot.add_argument("--reason", type=str, required=True, help="Alasan pivot")
    p_pivot.add_argument("--lessons", type=str, default="-", help="Pelajaran utama dari eksperimen lama")
    p_pivot.add_argument("--new-business-model", type=str, required=True, help="Model bisnis baru")
    p_pivot.add_argument("--unit-margin-idr", type=float, required=True, help="Margin bersih per unit baru")
    p_pivot.add_argument(
        "--reality-status",
        choices=["REALISTIC", "STRETCH_COMPATIBLE"],
        required=True,
        help="Status Stage 2 untuk model baru",
    )
    p_pivot.add_argument("--disclaimer-date", type=str, default="", help="Tanggal disclaimer jika STRETCH")
    p_pivot.add_argument("--goal", type=str, default="", help="Override tujuan (opsional)")
    p_pivot.add_argument("--target-idr", type=float, default=None, help="Override sisa target (default otomatis carry-over)")
    p_pivot.add_argument("--deadline-days", type=int, default=None, help="Override sisa hari (default otomatis carry-over)")
    p_pivot.add_argument(
        "--market-scope",
        choices=["local", "global", "hybrid"],
        default="hybrid",
        help="Cakupan pasar baru",
    )
    p_pivot.add_argument("--ramp-up-days", type=int, default=3, help="Hari ramp-up strategi pivot")
    p_pivot.add_argument("--min-daily-outreach", type=int, default=10, help="Minimum outreach harian")

    # status & render
    subparsers.add_parser("status", help="Tampilkan ringkasan state & flag pivot sebagai JSON")
    subparsers.add_parser("render", help="Render ulang memory/active_projects.md dari JSON")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.command == "init":
            result = cmd_init(args, args.state_file, args.markdown_file)
        elif args.command == "log":
            result = cmd_log(args, args.state_file, args.markdown_file)
        elif args.command == "pivot":
            result = cmd_pivot(args, args.state_file, args.markdown_file)
        elif args.command == "status":
            result = cmd_status(args.state_file)
        elif args.command == "render":
            result = cmd_render(args.state_file, args.markdown_file)
        else:
            raise ValueError(f"Perintah tidak dikenal: {args.command}")
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2))
        return 1

    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
