from __future__ import annotations

import re
from copy import deepcopy
from typing import Optional

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH, WD_LINE_SPACING
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt
from docx.text.paragraph import Paragraph

from core.models import ComponentType, FormatSpec, StructureBlock


ALIGNMENT_MAP = {
    "left": WD_ALIGN_PARAGRAPH.LEFT,
    "center": WD_ALIGN_PARAGRAPH.CENTER,
    "right": WD_ALIGN_PARAGRAPH.RIGHT,
    "justify": WD_ALIGN_PARAGRAPH.JUSTIFY,
    "distribute": WD_ALIGN_PARAGRAPH.DISTRIBUTE,
}

CHAPTER_PATTERN = re.compile(r"^第[0-9一二三四五六七八九十百千]+章")
SECTION_L1_PATTERN = re.compile(r"^\d+\.\d+(?:\s|$|[\u4e00-\u9fff])")
SECTION_L2_PATTERN = re.compile(r"^\d+\.\d+\.\d+(?:\s|$|[\u4e00-\u9fff])")
TOC_HEADING = ("目录", "contents", "table of contents")


def _set_run_font(run, spec: FormatSpec) -> None:
    if spec.font_name_ascii:
        run.font.name = spec.font_name_ascii
    if spec.font_size_pt > 0:
        run.font.size = Pt(spec.font_size_pt)
    run.font.bold = spec.bold
    run.font.italic = spec.italic

    r_pr = run._element.get_or_add_rPr()
    r_fonts = r_pr.find(qn("w:rFonts"))
    if r_fonts is None:
        r_fonts = OxmlElement("w:rFonts")
        r_pr.insert(0, r_fonts)
    if spec.font_name_ascii:
        r_fonts.set(qn("w:ascii"), spec.font_name_ascii)
        r_fonts.set(qn("w:hAnsi"), spec.font_name_ascii)
    if spec.font_name:
        r_fonts.set(qn("w:eastAsia"), spec.font_name)
    if spec.font_name_ascii:
        r_fonts.set(qn("w:cs"), spec.font_name_ascii)


def _apply_paragraph_format(paragraph: Paragraph, spec: FormatSpec) -> None:
    pf = paragraph.paragraph_format
    pf.space_before = Pt(spec.space_before_pt)
    pf.space_after = Pt(spec.space_after_pt)

    if spec.line_spacing_rule and spec.line_spacing > 0:
        if spec.line_spacing_rule == "exact":
            pf.line_spacing_rule = WD_LINE_SPACING.EXACTLY
            pf.line_spacing = Pt(spec.line_spacing)
        else:
            pf.line_spacing_rule = WD_LINE_SPACING.MULTIPLE
            pf.line_spacing = spec.line_spacing

    if spec.alignment in ALIGNMENT_MAP:
        paragraph.alignment = ALIGNMENT_MAP[spec.alignment]

    if spec.first_line_indent_chars > 0:
        pf.first_line_indent = Pt(spec.font_size_pt * spec.first_line_indent_chars)
    else:
        pf.first_line_indent = Pt(0)


def apply_format_to_paragraph(paragraph: Paragraph, spec: FormatSpec) -> None:
    _apply_paragraph_format(paragraph, spec)
    if not paragraph.runs:
        paragraph.add_run("")
    for run in paragraph.runs:
        _set_run_font(run, spec)


def _add_page_number_field(paragraph: Paragraph) -> None:
    paragraph.clear()
    run = paragraph.add_run()
    fld_char_begin = OxmlElement("w:fldChar")
    fld_char_begin.set(qn("w:fldCharType"), "begin")
    run._r.append(fld_char_begin)

    run2 = paragraph.add_run()
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = " PAGE "
    run2._r.append(instr)

    run3 = paragraph.add_run()
    fld_char_sep = OxmlElement("w:fldChar")
    fld_char_sep.set(qn("w:fldCharType"), "separate")
    run3._r.append(fld_char_sep)

    run4 = paragraph.add_run("1")

    run5 = paragraph.add_run()
    fld_char_end = OxmlElement("w:fldChar")
    fld_char_end.set(qn("w:fldCharType"), "end")
    run5._r.append(fld_char_end)


def apply_header_footer(
    doc: Document,
    header_spec: Optional[FormatSpec],
    page_number_spec: Optional[FormatSpec],
) -> None:
    for section in doc.sections:
        if header_spec and header_spec.header_text:
            header = section.header
            if not header.paragraphs:
                header.add_paragraph()
            hp = header.paragraphs[0]
            hp.text = header_spec.header_text
            apply_format_to_paragraph(hp, header_spec)

        if page_number_spec:
            footer = section.footer
            if not footer.paragraphs:
                footer.add_paragraph()
            fp = footer.paragraphs[0]
            fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
            _add_page_number_field(fp)
            apply_format_to_paragraph(fp, page_number_spec)


def _is_toc_title(text: str) -> bool:
    """Return True if text looks like a TOC heading."""
    lower = text.strip().lower()
    return any(k in lower for k in TOC_HEADING) and len(text.strip()) < 20


def _delete_paragraph(para: Paragraph) -> None:
    """Remove a paragraph from the document."""
    p = para._element
    parent = p.getparent()
    if parent is not None:
        parent.remove(p)


def _determine_heading_level(text: str) -> int:
    """Return heading level: 0=chapter, 1=section_l1, 2=section_l2, -1=none."""
    if CHAPTER_PATTERN.match(text):
        return 0
    if SECTION_L2_PATTERN.match(text):
        return 2
    if SECTION_L1_PATTERN.match(text):
        return 1
    return -1


def _generate_toc_content(
    doc: Document,
    toc_title_spec: FormatSpec,
    toc_page_spec: FormatSpec,
) -> list[Paragraph]:
    """Generate TOC paragraphs and return them as a list (not yet inserted)."""
    # Collect headings from the full document
    entries: list[tuple[int, str]] = []
    for para in doc.paragraphs:
        text = para.text.strip()
        level = _determine_heading_level(text)
        if level >= 0:
            entries.append((level, text))

    if not entries:
        return []

    # Build TOC title
    toc_paras: list[Paragraph] = []

    # "目录" 标题
    title_para = OxmlElement("w:p")
    title_run = OxmlElement("w:r")
    title_t = OxmlElement("w:t")
    title_t.text = "目录"
    title_run.append(title_t)
    title_para.append(title_run)
    toc_title = Paragraph(title_para, doc)
    apply_format_to_paragraph(toc_title, toc_title_spec)
    toc_paras.append(toc_title)

    # TOC entries
    for level, text in entries:
        indent = "    " * level
        entry_para = OxmlElement("w:p")
        entry_run = OxmlElement("w:r")
        entry_t = OxmlElement("w:t")
        entry_t.text = f"{indent}{text}"
        entry_run.append(entry_t)
        entry_para.append(entry_run)
        entry_point = Paragraph(entry_para, doc)
        apply_format_to_paragraph(entry_point, toc_page_spec)
        toc_paras.append(entry_point)

    return toc_paras


def _handle_toc(
    doc: Document,
    format_map: dict[ComponentType, FormatSpec],
    toc_page_block: Optional[StructureBlock],
) -> list[str]:
    """Handle TOC: delete existing TOC page, generate new, insert at correct position."""
    notices: list[str] = []

    toc_title_spec = format_map.get(ComponentType.TOC, FormatSpec())
    toc_page_spec = format_map.get(ComponentType.TOC_PAGE, FormatSpec())

    paragraphs = doc.paragraphs

    # Find first chapter (for insertion point)
    chapter_idx = None
    for i, para in enumerate(paragraphs):
        if CHAPTER_PATTERN.match(para.text.strip()):
            chapter_idx = i
            break

    # Generate TOC paragraphs
    toc_paras = _generate_toc_content(doc, toc_title_spec, toc_page_spec)
    if not toc_paras:
        notices.append("未找到任何章节标题，无法生成目录。")
        return notices

    if toc_page_block is not None:
        # TOC exists → delete old TOC page region
        for i in range(toc_page_block.end_idx, toc_page_block.start_idx - 1, -1):
            if i < len(doc.paragraphs):
                _delete_paragraph(doc.paragraphs[i])
        notices.append("已删除原有目录页内容，并生成新目录。")
        if chapter_idx is not None and chapter_idx < len(paragraphs):
            chapter_para = doc.paragraphs[chapter_idx]
            insert_pos = chapter_para._element
        else:
            insert_pos = None
    else:
        # No TOC → insert before first chapter
        if chapter_idx is not None:
            chapter_para = doc.paragraphs[chapter_idx]
            chapter_para.paragraph_format.page_break_before = True
            insert_pos = chapter_para._element
        else:
            insert_pos = None
            notices.append("未找到章节标题；新目录已生成，请手动调整位置。")

    # Insert TOC paragraphs
    if insert_pos is not None:
        for tp in reversed(toc_paras):
            insert_pos.addprevious(tp._element)
    else:
        body = doc.element.body
        for tp in toc_paras:
            body.append(tp._element)

    if toc_page_block is None:
        notices.append("已在第一章前插入新目录页。")

    return notices


def apply_formats(
    doc: Document,
    blocks: list[StructureBlock],
    format_map: dict[ComponentType, FormatSpec],
    generate_toc: bool = False,
    infos: list = None,
) -> list[str]:
    """
    Apply user format settings to document paragraphs.

    Returns list of user-facing notices.
    """
    notices: list[str] = []
    paragraphs = doc.paragraphs
    
    # Build mapping from info index to para_index
    idx_to_para: dict[int, int] = {}
    if infos:
        for info in infos:
            if info.para_index >= 0:
                idx_to_para[info.index] = info.para_index

    # Find TOC page block
    toc_page_block = None
    for block in blocks:
        if block.component_type == ComponentType.TOC_PAGE:
            toc_page_block = block
            break

    for block in blocks:
        spec = format_map.get(block.component_type)
        if spec is None:
            continue
        if block.component_type in (ComponentType.HEADER, ComponentType.PAGE_NUMBER):
            continue
        # 跳过目录页块 — 由 _handle_toc 统一处理
        if block.component_type in (ComponentType.TOC, ComponentType.TOC_PAGE):
            continue
        for info_idx in block.paragraph_indices:
            para_idx = idx_to_para.get(info_idx)
            if para_idx is not None and 0 <= para_idx < len(paragraphs):
                apply_format_to_paragraph(paragraphs[para_idx], spec)

    # 生成目录（在所有段落格式应用之后，确保目录能反映最新标题格式）
    if generate_toc:
        notices.extend(_handle_toc(doc, format_map, toc_page_block))

    header_spec = format_map.get(ComponentType.HEADER)
    page_spec = format_map.get(ComponentType.PAGE_NUMBER)
    if header_spec or page_spec:
        apply_header_footer(doc, header_spec, page_spec)
        notices.append("页眉/页码已写入；打开 Word 后若未显示页码，请按 Ctrl+A 全选后按 F9 更新域。")

    notices.append(
        "复杂排版（公式、特殊符号、嵌套表格）可能需要手动二次调整。"
    )
    return notices


def build_format_map_from_ui(
    component_specs: dict[ComponentType, FormatSpec],
) -> dict[ComponentType, FormatSpec]:
    return {k: deepcopy(v) for k, v in component_specs.items()}
