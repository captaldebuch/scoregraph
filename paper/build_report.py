"""Render the repository technical report to a compact, three-page PDF."""
from pathlib import Path
from html import escape
import re
from reportlab.lib import colors
from reportlab.lib.enums import TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import getSampleStyleSheet, ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import SimpleDocTemplate, Paragraph, Spacer, Table, TableStyle, PageBreak

HERE = Path(__file__).resolve().parent
styles = getSampleStyleSheet()
styles.add(ParagraphStyle(name='BodyReport', fontName='Helvetica', fontSize=9.6, leading=12.4, spaceAfter=6))
styles.add(ParagraphStyle(name='TitleReport', fontName='Helvetica-Bold', fontSize=19, leading=23, textColor=colors.HexColor('#16384b'), spaceAfter=15))
styles.add(ParagraphStyle(name='HeadingReport', fontName='Helvetica-Bold', fontSize=12, leading=15, textColor=colors.HexColor('#16384b'), spaceBefore=7, spaceAfter=6))
styles.add(ParagraphStyle(name='CellReport', fontName='Helvetica', fontSize=9, leading=12))
styles.add(ParagraphStyle(name='RefReport', fontName='Helvetica', fontSize=8.5, leading=10.6, spaceAfter=5))

def markup(text):
    text = escape(text)
    text = re.sub(r'\*\*(.*?)\*\*', r'<b>\1</b>', text)
    text = re.sub(r'`(.*?)`', r'<font name="Courier" size="9">\1</font>', text)
    return text

story = []
lines = (HERE / 'technical-report.md').read_text().splitlines()
i = 0
while i < len(lines):
    line = lines[i]
    if not line.strip():
        i += 1
        continue
    if line == '<!-- pagebreak -->':
        story.append(PageBreak()); i += 1; continue
    if line.startswith('|'):
        rows = []
        while i < len(lines) and lines[i].startswith('|'):
            if not re.match(r'^\|[\s:|\-]+$', lines[i]):
                rows.append([Paragraph(markup(c.strip()), styles['CellReport']) for c in lines[i].strip('|').split('|')])
            i += 1
        table = Table(rows, colWidths=[43*mm, 24*mm, 43*mm, 52*mm], hAlign='LEFT')
        table.setStyle(TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#e5eef3')),('LINEBELOW',(0,0),(-1,0),.7,colors.HexColor('#728998')),('LINEBELOW',(0,-1),(-1,-1),.7,colors.HexColor('#728998')),('TOPPADDING',(0,0),(-1,-1),7),('BOTTOMPADDING',(0,0),(-1,-1),7),('VALIGN',(0,0),(-1,-1),'TOP')]))
        story.extend([table,Spacer(1,8)]); continue
    if line.startswith('# '):
        story.append(Paragraph(markup(line[2:]),styles['TitleReport']));i+=1;continue
    if line.startswith('## '):
        story.append(Paragraph(markup(line[3:]),styles['HeadingReport']));i+=1;continue
    paragraph = [line]
    i += 1
    while i < len(lines) and lines[i].strip() and not lines[i].startswith(('#','|','<!--')):
        paragraph.append(lines[i]);i += 1
    content = '<br/>'.join(markup(p.rstrip()) for p in paragraph) if any(p.endswith('  ') for p in paragraph) else markup(' '.join(paragraph))
    style = styles['RefReport'] if line.startswith('[') else styles['BodyReport']
    story.append(Paragraph(content,style))

def footer(canvas, doc):
    canvas.setStrokeColor(colors.HexColor('#c1cdd4'));canvas.line(24*mm,18*mm,186*mm,18*mm)
    canvas.setFont('Helvetica',8);canvas.setFillColor(colors.HexColor('#526675'))
    canvas.drawString(24*mm,13*mm,'ANR MELODY | ScoreGraph 0.2.0 | Technical report')
    canvas.drawRightString(186*mm,13*mm,str(doc.page))

SimpleDocTemplate(str(HERE/'ScoreGraph_MELODY_Technical_Report.pdf'),pagesize=A4,
                  rightMargin=24*mm,leftMargin=24*mm,topMargin=20*mm,bottomMargin=24*mm,
                  title='ScoreGraph: preservation-aware MusicXML score graphs for MELODY',
                  author='Xavier Fresquet').build(story,onFirstPage=footer,onLaterPages=footer)
