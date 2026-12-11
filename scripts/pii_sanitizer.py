#!/usr/bin/env python3
"""
CuanQ Deterministic PII Sanitizer & Profile Audit Gate (scripts/pii_sanitizer.py).

Closes the privacy gap in Modul 0 (Cold Start Onboarding & context_drop/):
  - scan-dir       : Scans context_drop/ (.md, .txt, .csv, .json, .docx), redacts
                     sensitive Indonesian & international PII before LLM extraction,
                     and flags binary .pdf files for read-then-sanitize piping.
  - sanitize       : Sanitizes raw text from --input or --stdin.
  - verify-profile : Hard deterministic audit gate on memory/user_profile.json
                     (exits 0 if clean, exits 2 with masked findings if PII leaked).

Zero third-party dependencies (pure Python 3 stdlib).
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Tuple

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8")


WORKSPACE_ROOT = Path(__file__).resolve().parent.parent
DEFAULT_DROP_DIR = WORKSPACE_ROOT / "context_drop"
DEFAULT_PROFILE_FILE = WORKSPACE_ROOT / "memory" / "user_profile.json"

TEXT_EXTENSIONS = {".txt", ".md", ".csv", ".json", ".yaml", ".yml", ".log"}

# Ordered deterministic redaction rules (most specific first to avoid partial collisions)
PII_RULES: List[Tuple[str, re.Pattern[str], str]] = [
    (
        "NPWP",
        re.compile(
            r"(?:\bNPWP\s*[:#-]?\s*\d[\d.\-\s]{13,22}\d\b|\b\d{2}\.\d{3}\.\d{3}\.\d-\d{3}\.\d{3}\b)",
            re.IGNORECASE,
        ),
        "[REDACTED_NPWP]",
    ),
    (
        "BANK_ACCOUNT",
        re.compile(
            r"\b(?:no\.?\s*rek(?:ening)?|rekening|bank\s+(?:bca|mandiri|bni|bri|bsi|cimb|permata|danamon|jago|seabank|blu)|bca|mandiri|bni|bri|bsi|iban)\s*[:#-]?\s*(?:\d[\d\-\s]{7,20}\d|[A-Z]{2}\d{2}[A-Z0-9]{10,30})\b",
            re.IGNORECASE,
        ),
        "[REDACTED_BANK_ACCOUNT]",
    ),
    (
        "NIK_KTP",
        re.compile(
            r"(?:\b(?:NIK|No\.?\s*KTP|KTP)\s*[:#-]?\s*\d{16}\b|(?<!Rp)(?<!\d)\b(?:1[1-9]|21|3[1-6]|5[1-3]|6[1-5]|7[1-6]|8[1-2]|9[1-4])\d{14}\b(?!\d))",
            re.IGNORECASE,
        ),
        "[REDACTED_NIK]",
    ),
    (
        "EMAIL",
        re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"),
        "[REDACTED_EMAIL]",
    ),
    (
        "PHONE_WA",
        re.compile(
            r"(?<!\d)(?:\+62|62|0)[\s\-]?(?:8\d{1,3}|2[1-9]|3[1-9]|6[1-9])[\s\-]?\d{3,4}[\s\-]?\d{3,5}(?!\d)|\+\d{1,3}[\s\-]\(?\d{2,4}\)?[\s\-]\d{3,4}[\s\-]\d{3,5}\b"
        ),
        "[REDACTED_PHONE]",
    ),
    (
        "HOME_ADDRESS",
        re.compile(
            r"(?im)^.*?\b(?:jl\.?|jalan|gg\.?|gang|perum(?:ahan)?|komplek|cluster)\s+[A-Za-z0-9.\s,'/-]{3,}(?:\b(?:no\.?|rt\.?|rw\.?|blok|kel\.?|kec\.?)\b[^\n]*|\b\d{5}\b[^\n]*).*$"
        ),
        "[REDACTED_HOME_ADDRESS]",
    ),
]


def redact_text(text: str) -> Tuple[str, Dict[str, int]]:
    """Apply deterministic regex redaction rules and return (sanitized_text, counts_by_type)."""
    sanitized = text
    counts: Dict[str, int] = {}
    for label, pattern, replacement in PII_RULES:
        sanitized, n = pattern.subn(replacement, sanitized)
        if n > 0:
            counts[label] = counts.get(label, 0) + n
    return sanitized, counts


def extract_docx_text(docx_path: Path) -> str:
    """Extract plain text from .docx using pure Python stdlib zipfile + XML parser."""
    with zipfile.ZipFile(docx_path, "r") as zf:
        xml_bytes = zf.read("word/document.xml")
    root = ET.fromstring(xml_bytes)
    paragraphs: List[str] = []
    for p in root.iter():
        if p.tag.endswith("}p"):
            texts = [node.text for node in p.iter() if node.tag.endswith("}t") and node.text]
            if texts:
                paragraphs.append("".join(texts))
    return "\n".join(paragraphs)


def cmd_scan_dir(args: argparse.Namespace) -> Dict[str, Any]:
    drop_dir = Path(args.dir)
    if not drop_dir.exists():
        raise ValueError(f"Direktori tidak ditemukan: {drop_dir}")

    out_dir = Path(args.out_dir) if args.out_dir else None
    if out_dir:
        out_dir.mkdir(parents=True, exist_ok=True)

    results: List[Dict[str, Any]] = []
    totals_by_type: Dict[str, int] = {}
    total_redactions = 0

    for entry in sorted(drop_dir.iterdir()):
        if not entry.is_file() or entry.name.lower() == "readme.md":
            continue

        ext = entry.suffix.lower()
        if ext in TEXT_EXTENSIONS:
            raw = entry.read_text(encoding="utf-8-sig", errors="replace")
            sanitized, counts = redact_text(raw)
            status = "SANITIZED"
        elif ext == ".docx":
            try:
                raw = extract_docx_text(entry)
                sanitized, counts = redact_text(raw)
                status = "SANITIZED_DOCX"
            except (zipfile.BadZipFile, KeyError, ET.ParseError) as exc:
                results.append(
                    {
                        "file": entry.name,
                        "status": "READ_ERROR",
                        "error": str(exc),
                        "redactions_count": 0,
                    }
                )
                continue
        elif ext == ".pdf":
            results.append(
                {
                    "file": entry.name,
                    "status": "NEEDS_AGENT_READ_THEN_SANITIZE",
                    "instruction": (
                        "Baca PDF dengan tool read_file lalu pipe teks ringkasannya melalui "
                        "`uv run python scripts/pii_sanitizer.py sanitize --stdin` sebelum menyimpan ke profil."
                    ),
                    "redactions_count": 0,
                }
            )
            continue
        else:
            results.append(
                {
                    "file": entry.name,
                    "status": "SKIPPED_UNSUPPORTED_BINARY",
                    "redactions_count": 0,
                }
            )
            continue

        file_redactions = sum(counts.values())
        total_redactions += file_redactions
        for k, v in counts.items():
            totals_by_type[k] = totals_by_type.get(k, 0) + v

        saved_path = None
        if out_dir:
            target = out_dir / f"{entry.stem}.sanitized.txt"
            target.write_text(sanitized, encoding="utf-8")
            saved_path = str(target)

        item: Dict[str, Any] = {
            "file": entry.name,
            "status": status,
            "redactions_count": file_redactions,
            "redactions_by_type": counts,
            "sanitized_text": sanitized,
        }
        if saved_path:
            item["saved_sanitized_path"] = saved_path
        results.append(item)

    return {
        "action": "SCAN_DIR_COMPLETE",
        "directory": str(drop_dir),
        "files_found": len(results),
        "total_redactions": total_redactions,
        "redactions_by_type": totals_by_type,
        "safe_for_profile_extraction": True,
        "files": results,
    }


def cmd_sanitize(args: argparse.Namespace) -> Dict[str, Any]:
    if args.stdin:
        raw = sys.stdin.read().lstrip("\ufeff")
    elif args.input:
        raw = Path(args.input).read_text(encoding="utf-8-sig", errors="replace")
    else:
        raise ValueError("Berikan --input <path> atau --stdin.")

    sanitized, counts = redact_text(raw)
    return {
        "action": "SANITIZE_COMPLETE",
        "total_redactions": sum(counts.values()),
        "redactions_by_type": counts,
        "safe_for_profile_extraction": True,
        "sanitized_text": sanitized,
    }


def _scan_json_node(node: Any, path: str, findings: List[Dict[str, Any]]) -> None:
    if isinstance(node, dict):
        for k, v in node.items():
            next_path = f"{path}.{k}" if path else str(k)
            _scan_json_node(v, next_path, findings)
    elif isinstance(node, list):
        for idx, item in enumerate(node):
            _scan_json_node(item, f"{path}[{idx}]", findings)
    elif isinstance(node, str) and node.strip():
        _, counts = redact_text(node)
        if counts:
            findings.append(
                {
                    "field_path": path,
                    "detected_pii_types": list(counts.keys()),
                    "occurrences": sum(counts.values()),
                }
            )


def cmd_verify_profile(args: argparse.Namespace) -> Tuple[int, Dict[str, Any]]:
    profile_path = Path(args.profile)
    if not profile_path.exists():
        raise ValueError(f"File profil tidak ditemukan: {profile_path}")

    data = json.loads(profile_path.read_text(encoding="utf-8-sig"))
    findings: List[Dict[str, Any]] = []
    _scan_json_node(data, "", findings)

    is_clean = len(findings) == 0
    payload = {
        "action": "VERIFY_PROFILE",
        "profile_file": str(profile_path),
        "clean": is_clean,
        "violations_count": len(findings),
        "violations": findings,
        "verdict": (
            "PASS: Tidak ditemukan kebocoran PII sensitif pada user_profile.json."
            if is_clean
            else "BLOCKED: Ditemukan potensi PII sensitif di user_profile.json! Hapus field terkait segera."
        ),
    }
    return (0 if is_clean else 2), payload


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="CuanQ Deterministic PII Sanitizer & Profile Audit Gate"
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    p_scan = subparsers.add_parser(
        "scan-dir", help="Pindai & redaksi PII seluruh dokumen di context_drop/"
    )
    p_scan.add_argument("--dir", type=str, default=str(DEFAULT_DROP_DIR))
    p_scan.add_argument(
        "--out-dir",
        type=str,
        default="",
        help="Opsional: simpan versi tersanitasi ke folder sementara (mis. .tmp/sanitized)",
    )

    p_san = subparsers.add_parser("sanitize", help="Redaksi PII dari satu file teks atau stdin")
    p_san.add_argument("--input", type=str, default="")
    p_san.add_argument("--stdin", action="store_true")

    p_ver = subparsers.add_parser(
        "verify-profile",
        help="Audit deterministik memory/user_profile.json (exit 0 jika bersih, exit 2 jika bocor PII)",
    )
    p_ver.add_argument("--profile", type=str, default=str(DEFAULT_PROFILE_FILE))

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        if args.command == "scan-dir":
            result = cmd_scan_dir(args)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        if args.command == "sanitize":
            result = cmd_sanitize(args)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return 0
        if args.command == "verify-profile":
            code, result = cmd_verify_profile(args)
            print(json.dumps(result, ensure_ascii=False, indent=2))
            return code
        raise ValueError(f"Perintah tidak dikenal: {args.command}")
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        print(json.dumps({"error": str(exc)}, ensure_ascii=False, indent=2))
        return 1


if __name__ == "__main__":
    sys.exit(main())
