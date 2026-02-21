"""
Canteen PDF Report Generator
Generates downloadable profit prediction reports for:
  - College Administrator
  - Canteen Manager
  - Canteen Worker
"""

import io
from datetime import datetime
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import cm
from reportlab.lib import colors
from reportlab.platypus import (
    SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle,
    HRFlowable, KeepTogether
)
from reportlab.lib.enums import TA_CENTER, TA_LEFT, TA_RIGHT

# ── Brand colors ───────────────────────────────────────────────────────────────
PRIMARY    = colors.HexColor("#2E4057")
SECONDARY  = colors.HexColor("#048A81")
ACCENT     = colors.HexColor("#F18F01")
LIGHT_BG   = colors.HexColor("#F5F7FA")
SUCCESS    = colors.HexColor("#28A745")
DANGER     = colors.HexColor("#DC3545")
HEADER_BG  = colors.HexColor("#2E4057")
ROW_ALT    = colors.HexColor("#EBF5FB")
WHITE      = colors.white

SEASON_EMOJI = {"Summer": "☀️", "Monsoon": "🌧️", "Winter": "❄️"}


def _build_styles():
    styles = getSampleStyleSheet()
    custom = {
        "Title": ParagraphStyle("ReportTitle",
            parent=styles["Title"], fontSize=22, textColor=WHITE,
            alignment=TA_CENTER, spaceAfter=4, fontName="Helvetica-Bold"),
        "Subtitle": ParagraphStyle("Subtitle",
            parent=styles["Normal"], fontSize=12, textColor=colors.HexColor("#DDEEFF"),
            alignment=TA_CENTER, spaceAfter=2, fontName="Helvetica"),
        "SectionHead": ParagraphStyle("SectionHead",
            parent=styles["Heading2"], fontSize=13, textColor=PRIMARY,
            fontName="Helvetica-Bold", spaceBefore=14, spaceAfter=6),
        "Body": ParagraphStyle("Body",
            parent=styles["Normal"], fontSize=10, textColor=colors.HexColor("#333333"),
            leading=15, spaceAfter=4),
        "SmallBody": ParagraphStyle("SmallBody",
            parent=styles["Normal"], fontSize=8.5, textColor=colors.HexColor("#555555")),
        "Tip": ParagraphStyle("Tip",
            parent=styles["Normal"], fontSize=9.5, textColor=colors.HexColor("#1a5276"),
            leading=14, leftIndent=10, spaceAfter=3),
        "Footer": ParagraphStyle("Footer",
            parent=styles["Normal"], fontSize=8, textColor=colors.grey,
            alignment=TA_CENTER),
        "Metric": ParagraphStyle("Metric",
            parent=styles["Normal"], fontSize=11, fontName="Helvetica-Bold",
            textColor=SECONDARY, alignment=TA_CENTER),
    }
    return custom


def _header_table(title: str, subtitle: str, season: str) -> Table:
    emoji = SEASON_EMOJI.get(season, "📊")
    data = [
        [Paragraph(f"{emoji}  {title}", ParagraphStyle(
            "HT", fontSize=20, textColor=WHITE, fontName="Helvetica-Bold",
            alignment=TA_CENTER))],
        [Paragraph(subtitle, ParagraphStyle(
            "HS", fontSize=10, textColor=colors.HexColor("#CCE0FF"),
            alignment=TA_CENTER))],
    ]
    t = Table(data, colWidths=[17*cm])
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), HEADER_BG),
        ("TOPPADDING",    (0, 0), (-1, -1), 12),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 12),
        ("ROUNDEDCORNERS", [6]),
    ]))
    return t


def _kpi_table(metrics: list) -> Table:
    """metrics: list of (label, value, color) tuples, max 4 per row."""
    cells = []
    for label, value, col in metrics:
        cells.append([
            Paragraph(str(value), ParagraphStyle(
                "KV", fontSize=16, fontName="Helvetica-Bold",
                textColor=col, alignment=TA_CENTER)),
            Paragraph(label, ParagraphStyle(
                "KL", fontSize=8.5, textColor=colors.HexColor("#555"),
                alignment=TA_CENTER)),
        ])
    # Pack into columns
    n = len(cells)
    cols = min(n, 4)
    rows = (n + cols - 1) // cols
    tdata = []
    for r in range(rows):
        row_vals = []
        row_labs = []
        for c in range(cols):
            idx = r * cols + c
            if idx < n:
                row_vals.append(cells[idx][0])
                row_labs.append(cells[idx][1])
            else:
                row_vals.append("")
                row_labs.append("")
        tdata.append(row_vals)
        tdata.append(row_labs)

    col_w = [17*cm / cols] * cols
    t = Table(tdata, colWidths=col_w)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, -1), LIGHT_BG),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#DDDDDD")),
        ("TOPPADDING",    (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("ALIGN", (0, 0), (-1, -1), "CENTER"),
    ]))
    return t


def _items_table(predictions: list, title: str = "", max_rows: int = 20) -> Table:
    headers = ["#", "Item Name", "Category", "Units/Day", "Revenue (₹)", "Profit (₹)", "Margin %"]
    data = [headers]
    for i, p in enumerate(predictions[:max_rows], 1):
        data.append([
            str(i),
            p["item_name"][:32],
            p["category"],
            str(p["predicted_units"]),
            f"₹{p['predicted_revenue']:,.0f}",
            f"₹{p['predicted_profit']:,.0f}",
            f"{p['profit_margin_pct']}%",
        ])
    col_w = [1*cm, 5.5*cm, 2.8*cm, 1.8*cm, 2.2*cm, 2.2*cm, 1.7*cm]
    t = Table(data, colWidths=col_w, repeatRows=1)
    style = [
        ("BACKGROUND", (0, 0), (-1, 0), PRIMARY),
        ("TEXTCOLOR",  (0, 0), (-1, 0), WHITE),
        ("FONTNAME",   (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE",   (0, 0), (-1, 0), 9),
        ("FONTSIZE",   (0, 1), (-1, -1), 8.5),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, ROW_ALT]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CCCCCC")),
        ("ALIGN", (0, 0), (0, -1), "CENTER"),
        ("ALIGN", (3, 0), (-1, -1), "RIGHT"),
        ("TOPPADDING",    (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING",   (0, 0), (-1, -1), 5),
    ]
    # Highlight top 3
    for row in range(1, min(4, len(data))):
        style.append(("FONTNAME", (0, row), (-1, row), "Helvetica-Bold"))
        style.append(("TEXTCOLOR", (5, row), (5, row), SUCCESS))
    t.setStyle(TableStyle(style))
    return t


def _category_table(cat_summary: dict) -> Table:
    headers = ["Category", "Items", "Revenue (₹)", "Profit (₹)", "Margin %", "Trend"]
    data = [headers]
    sorted_cats = sorted(cat_summary.items(), key=lambda x: x[1]["profit"], reverse=True)
    for cat, stats in sorted_cats:
        trend = "🔥 High" if stats["margin_pct"] > 44 else ("✅ Good" if stats["margin_pct"] > 40 else "⚠️ Low")
        data.append([
            cat,
            str(stats["items"]),
            f"₹{stats['revenue']:,.0f}",
            f"₹{stats['profit']:,.0f}",
            f"{stats['margin_pct']}%",
            trend,
        ])
    col_w = [3.5*cm, 1.5*cm, 3.5*cm, 3.5*cm, 2*cm, 3*cm]
    t = Table(data, colWidths=col_w, repeatRows=1)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), SECONDARY),
        ("TEXTCOLOR",  (0, 0), (-1, 0), WHITE),
        ("FONTNAME",   (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE",   (0, 0), (-1, -1), 9),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, ROW_ALT]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CCCCCC")),
        ("ALIGN", (1, 0), (-1, -1), "CENTER"),
        ("TOPPADDING",    (0, 0), (-1, -1), 5),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
    ]))
    return t


def _seasonal_comparison_table(all_seasons: dict) -> Table:
    """Compare all 3 seasons side by side."""
    headers = ["Season", "Revenue (₹)", "Profit (₹)", "Margin %", "Top Category"]
    data = [headers]
    for season, result in all_seasons.items():
        top_cat = max(result["category_summary"].items(),
                      key=lambda x: x[1]["profit"])[0] if result["category_summary"] else "N/A"
        emoji = SEASON_EMOJI.get(season, "")
        data.append([
            f"{emoji} {season}",
            f"₹{result['total_predicted_revenue']:,.0f}",
            f"₹{result['total_predicted_profit']:,.0f}",
            f"{result['overall_margin_pct']}%",
            top_cat,
        ])
    col_w = [3.5*cm, 3.5*cm, 3.5*cm, 2.5*cm, 4*cm]
    t = Table(data, colWidths=col_w)
    t.setStyle(TableStyle([
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("TEXTCOLOR",  (0, 0), (-1, 0), WHITE),
        ("FONTNAME",   (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE",   (0, 0), (-1, -1), 10),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [WHITE, ROW_ALT]),
        ("GRID", (0, 0), (-1, -1), 0.5, colors.HexColor("#CCCCCC")),
        ("ALIGN", (1, 0), (-1, -1), "CENTER"),
        ("TOPPADDING",    (0, 0), (-1, -1), 6),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
    ]))
    return t


# ══════════════════════════════════════════════════════════════════════════════
# PUBLIC API
# ══════════════════════════════════════════════════════════════════════════════

def generate_college_admin_report(
    all_seasons_by_canteen: dict,   # {canteen_name: {season: result}}
    current_season: str,
    generated_by: str = "System",
) -> bytes:
    """Full multi-canteen, multi-season report for the College Administrator."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
        leftMargin=1.5*cm, rightMargin=1.5*cm,
        topMargin=1.5*cm, bottomMargin=1.5*cm)
    styles = _build_styles()
    story = []

    # ── Cover header ─────────────────────────────────────────────────────────
    story.append(_header_table(
        "Canteen Profit Prediction Report",
        f"AI/ML Seasonal Analysis  •  Generated: {datetime.now().strftime('%d %b %Y, %I:%M %p')}  •  By: {generated_by}",
        current_season,
    ))
    story.append(Spacer(1, 0.4*cm))

    # ── Executive summary across all canteens ────────────────────────────────
    story.append(Paragraph("Executive Summary", styles["SectionHead"]))
    total_rev = total_prf = 0
    for cname, seasons in all_seasons_by_canteen.items():
        if current_season in seasons:
            total_rev += seasons[current_season]["total_predicted_revenue"]
            total_prf += seasons[current_season]["total_predicted_profit"]
    overall_margin = round((total_prf / total_rev * 100) if total_rev > 0 else 0, 1)

    kpis = [
        ("Total Predicted Revenue", f"₹{total_rev:,.0f}", SECONDARY),
        ("Total Predicted Profit",  f"₹{total_prf:,.0f}", SUCCESS),
        ("Overall Profit Margin",   f"{overall_margin}%", PRIMARY),
        ("Current Season",          f"{SEASON_EMOJI.get(current_season,'')} {current_season}", ACCENT),
    ]
    story.append(_kpi_table(kpis))
    story.append(Spacer(1, 0.3*cm))

    # ── Decision Tree Model Info ──────────────────────────────────────────────
    # Pull metrics from first available result
    mm = None
    for seasons in all_seasons_by_canteen.values():
        if current_season in seasons:
            mm = seasons[current_season].get("model_metrics")
            break
    if mm:
        story.append(Paragraph("🌳 ML Model Information", styles["SectionHead"]))
        dt_data = [
            ["Algorithm", "Decision Tree Regressor (scikit-learn)"],
            ["Criterion", "squared_error (MSE minimization)"],
            ["Max Depth / Min Samples Leaf", f"{mm.get('tree_depth','8')} / 5"],
            ["Training Samples", str(mm.get('train_samples','—'))],
            ["R² Score", str(mm.get('r2_score','—'))],
            ["Mean Absolute Error (MAE)", f"{mm.get('mae','—')} units/day"],
            ["Model Accuracy", f"{mm.get('accuracy_pct','—')}%"],
            ["Leaf Nodes", str(mm.get('n_leaves','—'))],
        ]
        dt_table = Table(dt_data, colWidths=[7*cm, 10*cm])
        dt_table.setStyle(TableStyle([
            ("BACKGROUND", (0, 0), (0, -1), colors.HexColor("#EBF5FB")),
            ("FONTNAME",   (0, 0), (0, -1), "Helvetica-Bold"),
            ("FONTSIZE",   (0, 0), (-1, -1), 9),
            ("GRID",       (0, 0), (-1, -1), 0.4, colors.HexColor("#CCCCCC")),
            ("TOPPADDING",    (0, 0), (-1, -1), 5),
            ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ("LEFTPADDING",   (0, 0), (-1, -1), 8),
        ]))
        story.append(dt_table)
        story.append(Spacer(1, 0.3*cm))
    for cname, seasons in all_seasons_by_canteen.items():
        story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#DDDDDD")))
        story.append(Paragraph(f"📍 {cname}", styles["SectionHead"]))

        # Seasonal comparison
        if len(seasons) >= 2:
            story.append(Paragraph("Seasonal Profit Comparison", ParagraphStyle(
                "SubSec", fontSize=10, textColor=PRIMARY, fontName="Helvetica-Bold",
                spaceBefore=4, spaceAfter=4)))
            story.append(_seasonal_comparison_table(seasons))
            story.append(Spacer(1, 0.3*cm))

        # Current season details
        if current_season in seasons:
            result = seasons[current_season]
            story.append(Paragraph(f"Top 10 Items – {current_season}", ParagraphStyle(
                "SubSec2", fontSize=10, textColor=PRIMARY, fontName="Helvetica-Bold",
                spaceBefore=4, spaceAfter=4)))
            story.append(_items_table(result["predictions"], max_rows=10))
            story.append(Spacer(1, 0.3*cm))

            # Category breakdown
            story.append(Paragraph("Category Breakdown", ParagraphStyle(
                "SubSec3", fontSize=10, textColor=PRIMARY, fontName="Helvetica-Bold",
                spaceBefore=4, spaceAfter=4)))
            story.append(_category_table(result["category_summary"]))
            story.append(Spacer(1, 0.3*cm))

    # ── Seasonal recommendations ─────────────────────────────────────────────
    story.append(HRFlowable(width="100%", thickness=1, color=colors.HexColor("#DDDDDD")))
    story.append(Paragraph(f"Seasonal Recommendations – {current_season}", styles["SectionHead"]))
    # Get advice from any canteen
    advice = []
    for seasons in all_seasons_by_canteen.values():
        if current_season in seasons:
            advice = seasons[current_season].get("seasonal_advice", [])
            break
    for tip in advice:
        story.append(Paragraph(f"• {tip}", styles["Tip"]))

    story.append(Spacer(1, 0.5*cm))
    story.append(Paragraph(
        "This report was generated by the Canteen AI Profit Prediction Engine. "
        "Projections are based on seasonal demand modeling and historical category trends. "
        "Actual results may vary based on real-time market conditions.",
        styles["Footer"]
    ))

    doc.build(story)
    return buf.getvalue()


def generate_manager_report(
    result: dict,
    canteen_name: str,
    all_seasons: dict = None,
) -> bytes:
    """Profit prediction report for Canteen Manager."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
        leftMargin=1.5*cm, rightMargin=1.5*cm,
        topMargin=1.5*cm, bottomMargin=1.5*cm)
    styles = _build_styles()
    story = []

    season = result["season"]
    story.append(_header_table(
        f"Profit Prediction – {canteen_name}",
        f"{SEASON_EMOJI.get(season,'')} {season} Season  •  {result['prediction_date']}",
        season,
    ))
    story.append(Spacer(1, 0.4*cm))

    # KPIs
    story.append(Paragraph("Forecast Summary", styles["SectionHead"]))
    kpis = [
        ("Predicted Revenue",       f"₹{result['total_predicted_revenue']:,.0f}", SECONDARY),
        ("Predicted Profit",        f"₹{result['total_predicted_profit']:,.0f}", SUCCESS),
        ("Profit Margin",           f"{result['overall_margin_pct']}%", PRIMARY),
        ("Items Analyzed",          str(result["total_items_analyzed"]), ACCENT),
    ]
    story.append(_kpi_table(kpis))
    story.append(Spacer(1, 0.3*cm))

    # ── Decision Tree Model Info ──────────────────────────────────────────────
    mm = result.get("model_metrics", {})
    fi = result.get("feature_importances", {})
    story.append(Paragraph("🌳 Decision Tree Model Summary", styles["SectionHead"]))
    dt_rows = [
        ["Metric", "Value", "Feature", "Importance"],
        ["Algorithm", "DecisionTreeRegressor", list(fi.keys())[0] if fi else "—",
         f"{list(fi.values())[0]*100:.1f}%" if fi else "—"],
        ["R² Score",  str(mm.get("r2_score","—")),
         list(fi.keys())[1] if len(fi)>1 else "—",
         f"{list(fi.values())[1]*100:.1f}%" if len(fi)>1 else "—"],
        ["MAE",       f"{mm.get('mae','—')} units",
         list(fi.keys())[2] if len(fi)>2 else "—",
         f"{list(fi.values())[2]*100:.1f}%" if len(fi)>2 else "—"],
        ["Accuracy",  f"{mm.get('accuracy_pct','—')}%",
         list(fi.keys())[3] if len(fi)>3 else "—",
         f"{list(fi.values())[3]*100:.1f}%" if len(fi)>3 else "—"],
        ["Tree Depth / Leaves", f"{mm.get('tree_depth','—')} / {mm.get('n_leaves','—')}",
         list(fi.keys())[4] if len(fi)>4 else "—",
         f"{list(fi.values())[4]*100:.1f}%" if len(fi)>4 else "—"],
        ["Training Rows", str(mm.get("train_samples","—")), "", ""],
    ]
    dt_t = Table(dt_rows, colWidths=[4*cm, 4*cm, 5*cm, 4*cm])
    dt_t.setStyle(TableStyle([
        ("BACKGROUND", (0,0), (-1,0), PRIMARY),
        ("TEXTCOLOR",  (0,0), (-1,0), WHITE),
        ("FONTNAME",   (0,0), (-1,0), "Helvetica-Bold"),
        ("BACKGROUND", (0,1), (1,-1), colors.HexColor("#EBF5FB")),
        ("BACKGROUND", (2,1), (3,-1), colors.HexColor("#F0FFF4")),
        ("FONTSIZE",   (0,0), (-1,-1), 9),
        ("GRID",       (0,0), (-1,-1), 0.4, colors.HexColor("#CCCCCC")),
        ("TOPPADDING",    (0,0), (-1,-1), 5),
        ("BOTTOMPADDING", (0,0), (-1,-1), 5),
        ("LEFTPADDING",   (0,0), (-1,-1), 6),
    ]))
    story.append(dt_t)
    story.append(Spacer(1, 0.3*cm))
    if all_seasons:
        story.append(Paragraph("Season-over-Season Comparison", styles["SectionHead"]))
        story.append(_seasonal_comparison_table(all_seasons))
        story.append(Spacer(1, 0.3*cm))

    # Top 20 items
    story.append(Paragraph(f"Top 20 Most Profitable Items ({season})", styles["SectionHead"]))
    story.append(_items_table(result["predictions"], max_rows=20))
    story.append(Spacer(1, 0.3*cm))

    # Category breakdown
    story.append(Paragraph("Category Performance", styles["SectionHead"]))
    story.append(_category_table(result["category_summary"]))
    story.append(Spacer(1, 0.3*cm))

    # Items to watch out (low profit)
    story.append(Paragraph("⚠️  Low-Profit Items (Consider Review)", styles["SectionHead"]))
    story.append(_items_table(result["avoid_items"], max_rows=5))
    story.append(Spacer(1, 0.3*cm))

    # Recommendations
    story.append(Paragraph(f"Recommendations for {season}", styles["SectionHead"]))
    for tip in result.get("seasonal_advice", []):
        story.append(Paragraph(f"• {tip}", styles["Tip"]))

    story.append(Spacer(1, 0.5*cm))
    story.append(Paragraph(
        "Generated by AI Profit Prediction Engine | Canteen Management System",
        styles["Footer"]
    ))
    doc.build(story)
    return buf.getvalue()


def generate_worker_report(
    result: dict,
    canteen_name: str,
    worker_name: str,
) -> bytes:
    """Simplified profit prediction report for Canteen Worker."""
    buf = io.BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4,
        leftMargin=1.5*cm, rightMargin=1.5*cm,
        topMargin=1.5*cm, bottomMargin=1.5*cm)
    styles = _build_styles()
    story = []

    season = result["season"]
    story.append(_header_table(
        f"Season Forecast – {canteen_name}",
        f"For: {worker_name}  •  {SEASON_EMOJI.get(season,'')} {season}  •  {result['prediction_date']}",
        season,
    ))
    story.append(Spacer(1, 0.4*cm))

    story.append(Paragraph("What to Focus On This Season", styles["SectionHead"]))
    story.append(Paragraph(
        f"Based on AI analysis, here are the <b>Top 10 items</b> your canteen should prioritize "
        f"during <b>{season}</b> to maximize profit:",
        styles["Body"]
    ))
    story.append(Spacer(1, 0.2*cm))
    story.append(_items_table(result["top_picks"], max_rows=10))
    story.append(Spacer(1, 0.3*cm))

    story.append(Paragraph("Category Overview", styles["SectionHead"]))
    story.append(_category_table(result["category_summary"]))
    story.append(Spacer(1, 0.3*cm))

    story.append(Paragraph(f"Tips for {season}", styles["SectionHead"]))
    for tip in result.get("seasonal_advice", []):
        story.append(Paragraph(f"• {tip}", styles["Tip"]))

    story.append(Spacer(1, 0.5*cm))
    story.append(Paragraph(
        "This report was auto-generated by the Canteen AI System and sent to College Admin.",
        styles["Footer"]
    ))
    doc.build(story)
    return buf.getvalue()
