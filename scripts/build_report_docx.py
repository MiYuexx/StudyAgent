"""把 docs/report.md 转成排版后的 Word 报告。"""
from __future__ import annotations

import re
import sys
from pathlib import Path

from docx import Document
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Cm, Pt, RGBColor

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "docs" / "report.md"
DST = ROOT / "docs" / "215_刘福强实验三报告.docx"

BODY_FONT = "宋体"
HEAD_FONT = "黑体"
MONO_FONT = "Consolas"
INK = RGBColor(0x1A, 0x1A, 0x1A)
MUTED = RGBColor(0x55, 0x5F, 0x5B)
ACCENT = RGBColor(0x0E, 0x7A, 0x6C)


def set_font(run, name=BODY_FONT, size=10.5, bold=None, color=None):
    run.font.name = name
    run._element.rPr.rFonts.set(qn("w:eastAsia"), name)
    run.font.size = Pt(size)
    if bold is not None:
        run.bold = bold
    if color is not None:
        run.font.color.rgb = color


def shade(paragraph, color="F3F4F1"):
    pPr = paragraph._p.get_or_add_pPr()
    shd = OxmlElement("w:shd")
    shd.set(qn("w:val"), "clear")
    shd.set(qn("w:fill"), color)
    pPr.append(shd)


def add_page_number(section):
    footer = section.footer
    paragraph = footer.paragraphs[0]
    paragraph.alignment = WD_ALIGN_PARAGRAPH.CENTER
    run = paragraph.add_run()
    set_font(run, BODY_FONT, 9, color=MUTED)
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = "PAGE"
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    run._r.append(fld_begin)
    run._r.append(instr)
    run._r.append(fld_end)


def add_title_page(doc):
    for _ in range(4):
        doc.add_paragraph()

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("《软件工程》课程实验报告")
    set_font(r, HEAD_FONT, 26, bold=True, color=INK)
    p.paragraph_format.space_after = Pt(10)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("实验三")
    set_font(r, HEAD_FONT, 18, bold=False, color=ACCENT)
    p.paragraph_format.space_after = Pt(4)

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("基于大语言模型与工具调用的\n智能学习助理 Agent")
    set_font(r, HEAD_FONT, 22, bold=True, color=INK)
    p.paragraph_format.line_spacing = 1.4

    for _ in range(3):
        doc.add_paragraph()

    info = [
        ("项目代号", "StudyAgent"),
        ("班    级", "2024级计算机科学与技术"),
        ("学    号", "242806010215"),
        ("姓    名", "刘福强"),
        ("指导教师", "林卫中、赵丽萍"),
        ("提交日期", "2026年12月3日"),
    ]
    table = doc.add_table(rows=len(info), cols=2)
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = True
    for row, (key, value) in zip(table.rows, info):
        row.cells[0].width = Cm(4.2)
        row.cells[1].width = Cm(7.8)
        p0 = row.cells[0].paragraphs[0]
        p0.alignment = WD_ALIGN_PARAGRAPH.RIGHT
        r0 = p0.add_run(key + "：")
        set_font(r0, BODY_FONT, 12, color=MUTED)
        p1 = row.cells[1].paragraphs[0]
        r1 = p1.add_run(value)
        set_font(r1, BODY_FONT, 12, bold=True, color=INK)

    for row in table.rows:
        for cell in row.cells:
            cell.paragraphs[0].paragraph_format.space_before = Pt(6)
            cell.paragraphs[0].paragraph_format.space_after = Pt(6)

    for _ in range(4):
        doc.add_paragraph()

    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run("景德镇陶瓷大学 · 信息工程学院")
    set_font(r, BODY_FONT, 12, color=MUTED)


def add_runs_with_bold(paragraph, text, size=10.5, color=INK):
    parts = re.split(r"(\*\*.*?\*\*|`.*?`)", text)
    for part in parts:
        if not part:
            continue
        if part.startswith("**") and part.endswith("**"):
            r = paragraph.add_run(part[2:-2])
            set_font(r, BODY_FONT, size, bold=True, color=color)
        elif part.startswith("`") and part.endswith("`") and len(part) > 1:
            r = paragraph.add_run(part[1:-1])
            set_font(r, MONO_FONT, size - 1, color=RGBColor(0x0E, 0x5A, 0x50))
        else:
            r = paragraph.add_run(part)
            set_font(r, BODY_FONT, size, color=color)


def add_table(doc, rows):
    cols = len(rows[0])
    table = doc.add_table(rows=len(rows), cols=cols)
    table.style = "Table Grid"
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    widths = {
        2: [6.2, 9.6],
        3: [4.2, 5.6, 6.0],
        4: [1.7, 7.1, 5.1, 2.1],
    }.get(cols, [16.0 / cols] * cols)
    for j, width in enumerate(widths):
        for cell in table.columns[j].cells:
            cell.width = Cm(width)
    for i, row in enumerate(rows):
        for j, value in enumerate(row):
            cell = table.cell(i, j)
            cell.text = ""
            p = cell.paragraphs[0]
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            p.paragraph_format.line_spacing = 1.0
            size = 8.5 if (cols == 4 or len(rows) > 8) else 9
            add_runs_with_bold(p, value.strip(), size=size, color=INK)
            if i == 0:
                for r in p.runs:
                    r.bold = True
                shade(p, "E8F3EF")
    doc.add_paragraph().paragraph_format.space_after = Pt(2)


def add_code(doc, code):
    p = doc.add_paragraph()
    p.paragraph_format.left_indent = Cm(0.4)
    p.paragraph_format.space_before = Pt(4)
    p.paragraph_format.space_after = Pt(6)
    r = p.add_run(code)
    set_font(r, MONO_FONT, 8.5, color=RGBColor(0x33, 0x3D, 0x39))
    shade(p, "F4F5F1")


def build():
    text = SRC.read_text(encoding="utf-8")
    lines = text.splitlines()

    doc = Document()
    section = doc.sections[0]
    section.page_height = Cm(29.7)
    section.page_width = Cm(21.0)
    section.top_margin = Cm(2.4)
    section.bottom_margin = Cm(2.2)
    section.left_margin = Cm(2.5)
    section.right_margin = Cm(2.5)

    normal = doc.styles["Normal"]
    normal.font.name = BODY_FONT
    normal.font.size = Pt(10.5)
    normal.element.rPr.rFonts.set(qn("w:eastAsia"), BODY_FONT)

    add_title_page(doc)
    doc.add_page_break()
    add_page_number(section)

    # 跳过 md 的标题与作者信息，从“一、实验目标”开始
    start = next(i for i, line in enumerate(lines) if line.startswith("## 一、"))
    lines = lines[start:]

    i = 0
    while i < len(lines):
        line = lines[i].rstrip()
        if not line.strip():
            i += 1
            continue

        if line.startswith("```"):
            i += 1
            code_lines = []
            while i < len(lines) and not lines[i].startswith("```"):
                code_lines.append(lines[i])
                i += 1
            add_code(doc, "\n".join(code_lines))
            i += 1
            continue

        image = re.match(r"!\[(.*?)\]\((.*?)\)", line)
        if image:
            alt, path = image.group(1), image.group(2)
            image_path = (SRC.parent / path).resolve()
            p = doc.add_paragraph()
            p.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p.paragraph_format.keep_with_next = True
            p.paragraph_format.space_after = Pt(2)
            run = p.add_run()
            run.add_picture(str(image_path), width=Cm(14.4))
            cap = doc.add_paragraph()
            cap.alignment = WD_ALIGN_PARAGRAPH.CENTER
            cap.paragraph_format.space_after = Pt(8)
            r = cap.add_run(alt)
            set_font(r, BODY_FONT, 9, color=MUTED)
            i += 1
            continue

        if line.startswith("|") and i + 1 < len(lines) and re.match(r"\|\s*-+", lines[i + 1]):
            rows = []
            header = [c.strip() for c in line.strip("|").split("|")]
            rows.append(header)
            i += 2
            while i < len(lines) and lines[i].startswith("|"):
                rows.append([c.strip() for c in lines[i].strip("|").split("|")])
                i += 1
            add_table(doc, rows)
            continue

        if line.startswith("## "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(14)
            p.paragraph_format.space_after = Pt(6)
            p.paragraph_format.keep_with_next = True
            r = p.add_run(line[3:].strip())
            set_font(r, HEAD_FONT, 15, bold=True, color=INK)
            i += 1
            continue

        if line.startswith("### "):
            p = doc.add_paragraph()
            p.paragraph_format.space_before = Pt(9)
            p.paragraph_format.space_after = Pt(4)
            p.paragraph_format.keep_with_next = True
            r = p.add_run(line[4:].strip())
            set_font(r, HEAD_FONT, 12, bold=True, color=ACCENT)
            i += 1
            continue

        if line.startswith("- "):
            p = doc.add_paragraph(style="List Bullet")
            p.paragraph_format.space_after = Pt(2)
            add_runs_with_bold(p, line[2:].strip())
            i += 1
            continue

        if re.match(r"\d+\. ", line):
            p = doc.add_paragraph()
            p.paragraph_format.left_indent = Cm(0.6)
            p.paragraph_format.first_line_indent = Cm(-0.4)
            p.paragraph_format.space_after = Pt(3)
            add_runs_with_bold(p, line.strip())
            i += 1
            continue

        p = doc.add_paragraph()
        p.paragraph_format.first_line_indent = Cm(0.74)
        p.paragraph_format.line_spacing = 1.45
        p.paragraph_format.space_after = Pt(4)
        add_runs_with_bold(p, line.strip())
        i += 1

    doc.core_properties.title = "《软件工程》实验三报告：StudyAgent"
    doc.core_properties.author = "刘福强"
    doc.core_properties.subject = "基于大语言模型与工具调用的智能学习助理 Agent"
    DST.parent.mkdir(parents=True, exist_ok=True)
    doc.save(DST)
    print(f"written {DST}")


if __name__ == "__main__":
    sys.exit(build())
