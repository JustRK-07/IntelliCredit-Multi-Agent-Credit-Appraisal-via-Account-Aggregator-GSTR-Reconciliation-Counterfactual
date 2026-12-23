"""Write the Credit Appraisal Memo as a Word document."""

from __future__ import annotations

import io

from docx import Document

from .schema import AgentReport, Application

TITLES = {"documents": "Documents", "financials": "Financial position", "gst": "GST reconciliation and buyers",
          "bank": "Bank conduct", "diligence": "Site visit", "risk": "Risk score"}


def _table(doc, header: list[str], rows: list[list[str]]) -> None:
    table = doc.add_table(rows=1, cols=len(header), style="Light Grid Accent 1")
    for cell, text in zip(table.rows[0].cells, header):
        cell.text = text
    for row in rows:
        for cell, text in zip(table.add_row().cells, row):
            cell.text = text


def build_memo(app: Application, reports: dict[str, AgentReport], changes: list[dict]) -> bytes:
    doc = Document()
    decision = reports["decision"].details
    doc.add_heading("Credit Appraisal Memo", 0)
    doc.add_paragraph(f"{app.company}, {app.industry}. ₹{app.loan.amount:,.0f} lakh over {app.loan.tenor_months} months "
                      f"at {app.loan.annual_rate:.2%} for {app.loan.purpose}.")
    doc.add_heading("Recommendation", 1)
    doc.add_paragraph(decision["outcome"].capitalize()).runs[0].bold = True
    for line in decision["reasons"]:
        doc.add_paragraph(line, style="List Bullet")
    if decision["conditions"]:
        doc.add_paragraph("Points to resolve before sanction:")
        for line in decision["conditions"]:
            doc.add_paragraph(line, style="List Bullet")
    if changes:
        doc.add_heading("What would change the recommendation", 1)
        for c in changes:
            doc.add_paragraph(f"{c['change']} Result: {c['outcome']}, score {c['score']:.1f}.", style="List Bullet")
    for name, title in TITLES.items():
        report = reports[name]
        doc.add_heading(title, 1)
        doc.add_paragraph(report.summary)
        for f in report.flags:
            doc.add_paragraph(f"{f.severity.capitalize()}: {f.message}", style="List Bullet")
        if name == "risk":
            _table(doc, ["Dimension", "Weight", "Score out of 10"],
                   [[c.capitalize(), f"{report.details['weights'][c]}%", f"{s:.1f}"] for c, s in report.details["five_cs"].items()])
    doc.add_heading("Evidence", 1)
    _table(doc, ["Figure", "Value", "Formula", "Source fields"],
           [[e.metric.replace("_", " "), f"{e.value:.3f}", e.formula, ", ".join(e.sources[:6]) + (" and more" if len(e.sources) > 6 else "")]
            for r in reports.values() for e in r.evidence])
    doc.add_paragraph("Prepared by an automated pipeline from the submitted data. A credit officer must review it.")
    out = io.BytesIO()
    doc.save(out)
    return out.getvalue()
