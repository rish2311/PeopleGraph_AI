"""Spreadsheet-injection-safe Excel (.xlsx) and CSV export (Day 3 Task 5)."""

from __future__ import annotations

import csv
import io
from typing import Any

_FORMULA_PREFIXES = ("=", "+", "-", "@", "\t", "\r")


def sanitize_cell(value: Any) -> Any:
    """Prevent spreadsheet formula injection in Excel and CSV cells."""
    if not isinstance(value, str):
        return value
    if value and value[0] in _FORMULA_PREFIXES:
        return "'" + value
    return value


def build_leads_csv(leads: list[dict[str, Any]]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "company_name",
            "domain",
            "address",
            "sub_segment",
            "contact_name",
            "title",
            "contact_type",
            "role_score",
            "email",
            "email_type",
            "mx_ok",
            "phone",
            "phone_type",
            "confidence",
            "source_kind",
            "source_url",
            "evidence_snippet",
            "fetched_at",
            "review_status",
        ]
    )
    for row in leads:
        comp = row.get("company") or {}
        ct = row.get("contact") or {}
        writer.writerow(
            [
                sanitize_cell(comp.get("name") or ""),
                sanitize_cell(comp.get("domain") or ""),
                sanitize_cell(comp.get("address") or ""),
                sanitize_cell(comp.get("sub_segment") or ""),
                sanitize_cell(ct.get("name") or "Company contact only"),
                sanitize_cell(ct.get("title") or ""),
                sanitize_cell(ct.get("contact_type") or ""),
                "" if ct.get("role_score") is None else f"{float(ct['role_score']):.2f}",
                sanitize_cell(ct.get("email") or ""),
                sanitize_cell(ct.get("email_type") or ""),
                "" if ct.get("email_mx_ok") is None else str(ct["email_mx_ok"]),
                sanitize_cell(ct.get("phone") or ""),
                sanitize_cell(ct.get("phone_type") or ""),
                "" if row.get("confidence") is None else f"{float(row['confidence']):.2f}",
                sanitize_cell(row.get("source_kind") or ""),
                sanitize_cell(row.get("source_url") or ""),
                sanitize_cell(row.get("evidence_snippet") or ""),
                sanitize_cell(str(row.get("fetched_at") or "")),
                sanitize_cell(row.get("review_status") or "new"),
            ]
        )
    return buf.getvalue()


def build_campaign_xlsx(
    *,
    campaign: dict[str, Any],
    leads: list[dict[str, Any]],
    companies: list[dict[str, Any]],
    all_contacts: list[dict[str, Any]],
) -> bytes:
    """Build formatted multi-sheet Excel workbook (Leads, Companies, Contacts, Summary)."""
    from openpyxl import Workbook
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    wb = Workbook()
    header_font = Font(bold=True, color="FFFFFF")
    header_fill = PatternFill(start_color="1F2937", end_color="1F2937", fill_type="solid")
    inferred_font = Font(italic=True, color="6B7280")
    wrap_align = Alignment(wrap_text=True, vertical="top")

    def _style_sheet(ws: Any, headers: list[str], widths: list[int]) -> None:
        ws.append(headers)
        for idx in range(1, len(headers) + 1):
            cell = ws.cell(row=1, column=idx)
            cell.font = header_font
            cell.fill = header_fill
            cell.alignment = Alignment(vertical="center")
            ws.column_dimensions[get_column_letter(idx)].width = widths[idx - 1]
        ws.freeze_panes = "A2"
        ws.auto_filter.ref = f"A1:{get_column_letter(len(headers))}1"

    # Sheet 1: Leads
    ws_leads = wb.active
    ws_leads.title = "Leads"
    _style_sheet(
        ws_leads,
        [
            "Company",
            "Domain",
            "Contact",
            "Title",
            "Email",
            "Email Type",
            "MX OK",
            "Phone",
            "Confidence",
            "Source",
            "Source URL",
            "Evidence",
            "Fetched At",
            "Review",
        ],
        [26, 22, 22, 24, 28, 12, 8, 18, 11, 15, 36, 48, 22, 12],
    )
    for r_idx, row in enumerate(leads, start=2):
        comp = row.get("company") or {}
        ct = row.get("contact") or {}
        src_url = str(row.get("source_url") or "")
        values = [
            sanitize_cell(comp.get("name") or ""),
            sanitize_cell(comp.get("domain") or ""),
            sanitize_cell(ct.get("name") or "Company contact only"),
            sanitize_cell(ct.get("title") or ""),
            sanitize_cell(ct.get("email") or ""),
            sanitize_cell(ct.get("email_type") or ""),
            "" if ct.get("email_mx_ok") is None else str(ct["email_mx_ok"]),
            sanitize_cell(ct.get("phone") or ""),
            round(float(row.get("confidence") or 0.0), 2),
            sanitize_cell(row.get("source_kind") or ""),
            sanitize_cell(src_url),
            sanitize_cell(row.get("evidence_snippet") or ""),
            sanitize_cell(str(row.get("fetched_at") or "")),
            sanitize_cell(row.get("review_status") or "new"),
        ]
        ws_leads.append(values)
        if ct.get("email_type") == "inferred":
            ws_leads.cell(row=r_idx, column=5).font = inferred_font
        ws_leads.cell(row=r_idx, column=12).alignment = wrap_align
        if src_url.startswith(("http://", "https://")):
            url_cell = ws_leads.cell(row=r_idx, column=11)
            url_cell.hyperlink = src_url
            url_cell.font = Font(color="2563EB", underline="single")

    # Sheet 2: Companies
    ws_comp = wb.create_sheet("Companies")
    _style_sheet(
        ws_comp,
        ["Name", "Domain", "Phone", "Address", "Sub-segment", "Status", "Summary"],
        [28, 22, 18, 38, 22, 12, 48],
    )
    for comp in companies:
        ws_comp.append(
            [
                sanitize_cell(comp.get("name") or ""),
                sanitize_cell(comp.get("domain") or ""),
                sanitize_cell(comp.get("phone") or ""),
                sanitize_cell(comp.get("address") or ""),
                sanitize_cell(comp.get("sub_segment") or ""),
                sanitize_cell(comp.get("status") or ""),
                sanitize_cell(comp.get("summary") or ""),
            ]
        )

    # Sheet 3: Contacts
    ws_ct = wb.create_sheet("Contacts")
    _style_sheet(
        ws_ct,
        ["Company", "Name", "Title", "Type", "Email", "Email Type", "Phone", "Confidence", "Selected", "Review"],
        [26, 22, 24, 12, 28, 12, 18, 11, 10, 12],
    )
    for ct in all_contacts:
        ws_ct.append(
            [
                sanitize_cell(ct.get("company_name") or ""),
                sanitize_cell(ct.get("name") or "Company contact only"),
                sanitize_cell(ct.get("title") or ""),
                sanitize_cell(ct.get("contact_type") or ""),
                sanitize_cell(ct.get("email") or ""),
                sanitize_cell(ct.get("email_type") or ""),
                sanitize_cell(ct.get("phone") or ""),
                round(float(ct.get("confidence") or 0.0), 2),
                "yes" if ct.get("status") == "selected" else "no",
                sanitize_cell(ct.get("review_status") or "new"),
            ]
        )

    # Sheet 4: Summary
    ws_sum = wb.create_sheet("Summary")
    _style_sheet(ws_sum, ["Field", "Value"], [28, 64])
    summary = campaign.get("summary") or {}
    pairs = [
        ("Campaign ID", campaign.get("id")),
        ("Prompt", campaign.get("prompt") or ""),
        ("Industry", campaign.get("industry") or ""),
        ("Location", campaign.get("location") or ""),
        ("Role", campaign.get("role") or ""),
        ("Status", campaign.get("status") or ""),
        ("Created At", str(campaign.get("created_at") or "")),
        ("Total Leads Exported", len(leads)),
        ("Companies Found", summary.get("unique_companies", len(companies))),
        ("Accepted Companies", summary.get("accepted", 0)),
        ("Stop Reason", summary.get("stop_reason") or ""),
        ("LLM Input Tokens", summary.get("llm_input_tokens", 0)),
        ("LLM Output Tokens", summary.get("llm_output_tokens", 0)),
    ]
    for k, v in pairs:
        ws_sum.append([sanitize_cell(k), sanitize_cell(str(v) if not isinstance(v, (int, float)) else v)])

    out = io.BytesIO()
    wb.save(out)
    return out.getvalue()
