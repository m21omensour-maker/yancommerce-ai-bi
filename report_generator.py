"""
=============================================================================
YanCommerce BI — Générateur de Rapports PDF + Excel
=============================================================================
"""
import os
import sqlite3
from datetime import datetime

try:
    from reportlab.lib.pagesizes import A4
    from reportlab.lib import colors
    from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
    from reportlab.lib.units import cm
    from reportlab.platypus import (SimpleDocTemplate, Table, TableStyle,
                                    Paragraph, Spacer, HRFlowable)
    from reportlab.lib.enums import TA_CENTER
    PDF_OK = True
except ImportError:
    PDF_OK = False

try:
    import openpyxl
    from openpyxl.styles import Font, PatternFill, Alignment, Border, Side
    from openpyxl.utils import get_column_letter
    XL_OK = True
except ImportError:
    XL_OK = False


EXPORTS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'exports')


def _ensure_exports():
    os.makedirs(EXPORTS_DIR, exist_ok=True)


# ─────────────────────────────────────────────────────────────────────────────
# PDF
# ─────────────────────────────────────────────────────────────────────────────

def generate_pdf_report(question: str, results: list, language: str = 'french') -> str:
    _ensure_exports()
    ts   = datetime.now().strftime('%Y%m%d_%H%M%S')
    path = os.path.join(EXPORTS_DIR, f'rapport_{ts}.pdf')

    if not PDF_OK:
        txt = path.replace('.pdf', '.txt')
        with open(txt, 'w', encoding='utf-8') as f:
            f.write(f"YanCommerce BI\n{'='*50}\n")
            f.write(f"Date: {datetime.now().strftime('%d/%m/%Y %H:%M')}\n")
            f.write(f"Question: {question}\n\n")
            for r in results:
                f.write(str(r) + '\n')
        return txt

    GREEN      = colors.HexColor('#059669')
    GREEN_DARK = colors.HexColor('#047857')
    GREEN_BG   = colors.HexColor('#ecfdf5')
    SLATE      = colors.HexColor('#0f172a')
    SLATE_MED  = colors.HexColor('#475569')
    SLATE_LIGHT= colors.HexColor('#f1f5f9')
    BORDER_C   = colors.HexColor('#e2e8f0')

    doc = SimpleDocTemplate(path, pagesize=A4,
        leftMargin=2*cm, rightMargin=2*cm, topMargin=2*cm, bottomMargin=2*cm)
    styles = getSampleStyleSheet()
    story  = []

    story.append(Paragraph('YanCommerce BI', ParagraphStyle('T',
        fontSize=18, textColor=SLATE, fontName='Helvetica-Bold', alignment=TA_CENTER, spaceAfter=2)))
    story.append(Paragraph("Rapport d'analyse automatique", ParagraphStyle('S',
        fontSize=10, textColor=SLATE_MED, alignment=TA_CENTER, spaceAfter=4)))
    story.append(HRFlowable(width="100%", thickness=2, color=GREEN, spaceAfter=10))

    story.append(Paragraph(
        f"<b>Date :</b> {datetime.now().strftime('%d/%m/%Y à %H:%M')}",
        ParagraphStyle('M', fontSize=10, textColor=SLATE_MED, spaceAfter=4)))
    story.append(Paragraph(
        f"<b>Question :</b> {question}",
        ParagraphStyle('Q', fontSize=11, textColor=SLATE, fontName='Helvetica-Bold',
            backColor=GREEN_BG, leftIndent=6, spaceAfter=10, leading=16)))
    story.append(Spacer(1, 0.3*cm))
    story.append(Paragraph(f"Résultats — {len(results)} ligne(s)",
        ParagraphStyle('Sec', fontSize=13, textColor=GREEN_DARK,
            fontName='Helvetica-Bold', spaceAfter=8)))

    if results:
        cols = [k for k in results[0].keys() if k != 'id']
        header = [Paragraph(f"<b>{c.replace('_',' ').upper()}</b>",
            ParagraphStyle('TH', fontSize=8, textColor=colors.white,
                alignment=TA_CENTER, fontName='Helvetica-Bold')) for c in cols]
        data = [header]
        for row in results:
            data.append([
                Paragraph(
                    f"{round(v,2)}" if isinstance(v, float) else str(row.get(c,'')),
                    ParagraphStyle('TD', fontSize=9, textColor=SLATE)
                ) for c in cols for v in [row.get(c,'')]
            ])
        w = (A4[0]-4*cm)/len(cols)
        tbl = Table(data, colWidths=[w]*len(cols), repeatRows=1)
        tbl.setStyle(TableStyle([
            ('BACKGROUND',    (0,0),(-1,0), GREEN),
            ('TEXTCOLOR',     (0,0),(-1,0), colors.white),
            ('ALIGN',         (0,0),(-1,-1),'CENTER'),
            ('VALIGN',        (0,0),(-1,-1),'MIDDLE'),
            ('TOPPADDING',    (0,0),(-1,-1), 7),
            ('BOTTOMPADDING', (0,0),(-1,-1), 7),
            ('ROWBACKGROUNDS',(0,1),(-1,-1), [colors.white, SLATE_LIGHT]),
            ('GRID',          (0,0),(-1,-1), 0.5, BORDER_C),
        ]))
        story.append(tbl)
    else:
        story.append(Paragraph("Aucune donnée.", styles['Normal']))

    story.append(Spacer(1, 0.8*cm))
    story.append(HRFlowable(width="100%", thickness=1, color=BORDER_C))
    story.append(Paragraph("YanCommerce BI Assistant — yancommerce.ma",
        ParagraphStyle('F', fontSize=8, textColor=SLATE_MED,
            alignment=TA_CENTER, spaceBefore=4)))
    doc.build(story)
    return path


# ─────────────────────────────────────────────────────────────────────────────
# EXCEL
# ─────────────────────────────────────────────────────────────────────────────

def generate_excel_report(question: str, results: list, language: str = 'french') -> str:
    _ensure_exports()
    ts   = datetime.now().strftime('%Y%m%d_%H%M%S')
    path = os.path.join(EXPORTS_DIR, f'rapport_{ts}.xlsx')

    if not XL_OK:
        raise ImportError("openpyxl non installé : python -m pip install openpyxl")

    wb = openpyxl.Workbook()
    ws = wb.active
    ws.title = "Données"

    thin  = Side(style='thin', color='e2e8f0')
    bdr   = Border(left=thin, right=thin, top=thin, bottom=thin)

    def sc(row, col, val, bold=False, bg=None, fg='0f172a', align='center', size=10):
        c = ws.cell(row=row, column=col, value=val)
        c.font      = Font(name='Calibri', bold=bold, color=fg, size=size)
        c.alignment = Alignment(horizontal=align, vertical='center', wrap_text=True)
        c.border    = bdr
        if bg: c.fill = PatternFill('solid', fgColor=bg)
        return c

    # Titre
    n_cols = max(len([k for k in results[0].keys() if k!='id']) if results else 1, 5)
    last_col = get_column_letter(n_cols)
    ws.merge_cells(f'A1:{last_col}1')
    c = ws['A1']
    c.value     = '⚡  YanCommerce BI — Rapport d\'analyse'
    c.font      = Font(name='Calibri', bold=True, size=14, color='FFFFFF')
    c.fill      = PatternFill('solid', fgColor='059669')
    c.alignment = Alignment(horizontal='center', vertical='center')
    ws.row_dimensions[1].height = 36

    ws.merge_cells(f'A2:{last_col}2')
    ws['A2'].value     = f"Date : {datetime.now().strftime('%d/%m/%Y %H:%M')}   |   {question}"
    ws['A2'].font      = Font(name='Calibri', size=10, color='475569')
    ws['A2'].fill      = PatternFill('solid', fgColor='ecfdf5')
    ws['A2'].alignment = Alignment(horizontal='left', vertical='center', wrap_text=True)
    ws.row_dimensions[2].height = 26

    if not results:
        ws['A4'] = "Aucune donnée."
        wb.save(path)
        return path

    cols = [k for k in results[0].keys() if k != 'id']

    # En-têtes
    for ci, col in enumerate(cols, 1):
        sc(4, ci, col.replace('_',' ').upper(), bold=True, bg='047857', fg='FFFFFF', size=10)
    ws.row_dimensions[4].height = 22

    # Données
    for ri, row in enumerate(results, 5):
        bg = 'FFFFFF' if ri % 2 == 1 else 'f8fafc'
        for ci, col in enumerate(cols, 1):
            v = row.get(col, '')
            if isinstance(v, float): v = round(v, 2)
            sc(ri, ci, v, bg=bg, size=10)
        ws.row_dimensions[ri].height = 20

    # Largeurs colonnes
    for ci, col in enumerate(cols, 1):
        mx = max(len(col)+2, max((len(str(r.get(col,''))) for r in results), default=0)+2)
        ws.column_dimensions[get_column_letter(ci)].width = min(mx+2, 32)

    # Feuille Résumé
    ws2 = wb.create_sheet("Résumé")
    ws2['A1'] = "Résumé"
    ws2['A1'].font = Font(bold=True, size=12, color='059669')
    for i,(k,v) in enumerate([
        ("Total lignes", len(results)),
        ("Question",     question),
        ("Date",         datetime.now().strftime('%d/%m/%Y %H:%M')),
        ("Source",       "YanCommerce BI"),
    ], 3):
        ws2.cell(row=i,column=1,value=k).font = Font(bold=True, color='475569', size=10)
        ws2.cell(row=i,column=2,value=v).font = Font(color='0f172a', size=10)
    ws2.column_dimensions['A'].width = 20
    ws2.column_dimensions['B'].width = 55

    wb.save(path)
    return path