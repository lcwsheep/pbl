from __future__ import annotations

import re
from typing import Optional

from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.text.paragraph import Paragraph

from core.models import ComponentType, ParagraphInfo, StructureBlock

CHAPTER_PATTERN = re.compile(r"^第 [0-9 一二三四五六七八九十百千]+章")
# Common chapter titles without numbering (e.g., 引言，绪论，etc.)
CHAPTER_TITLE_KEYWORDS = ("引言", "绪论", "概述", "前言", "导论", "结论", "总结", "展望")
SECTION_L1_PATTERN = re.compile(r"^\d+\.\d+(?:\s|$|[\u4e00-\u9fff])")
SECTION_L2_PATTERN = re.compile(r"^\d+\.\d+\.\d+(?:\s|$|[\u4e00-\u9fff])")
# TOC entry pattern: text ending with whitespace and page number
TOC_ENTRY_PATTERN = re.compile(r".+\s+\d+$")
TABLE_CAPTION_PATTERN = re.compile(r"^(?:表|Table)\s*[\d\-]+", re.I)
FIGURE_CAPTION_PATTERN = re.compile(r"^(?:图|Figure|Fig\.?)\s*[\d\-]+", re.I)

HEADING_STYLE_MAP = {
    "title": ComponentType.TITLE,
    "标题": ComponentType.TITLE,
    "heading 1": ComponentType.CHAPTER,
    "heading1": ComponentType.CHAPTER,
    "标题 1": ComponentType.CHAPTER,
    "标题1": ComponentType.CHAPTER,
    "heading 2": ComponentType.SECTION_L1,
    "heading2": ComponentType.SECTION_L1,
    "标题 2": ComponentType.SECTION_L1,
    "标题2": ComponentType.SECTION_L1,
    "heading 3": ComponentType.SECTION_L2,
    "heading3": ComponentType.SECTION_L2,
    "标题 3": ComponentType.SECTION_L2,
    "标题3": ComponentType.SECTION_L2,
}

ABSTRACT_KEYWORDS = ("摘要", "abstract", "内容摘要")
KEYWORDS_KEYWORDS = ("关键词", "关键字", "keywords", "key words")
TOC_KEYWORDS = ("目录", "contents", "table of contents")
INSTITUTION_PATTERN = re.compile(r"大学|学院|学校|系别|专业")
METADATA_PATTERN = re.compile(r"学号|姓名|指导教师|导师|日期|届|班级")


def _paragraph_text(paragraph: Paragraph, exclude_math: bool = False) -> str:
    if not exclude_math:
        return (paragraph.text or "").strip()
    nsmap = {
        "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
        "w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main",
    }
    text_parts = []
    for run_elem in paragraph._element.findall(".//w:r", nsmap):
        parent_is_math = False
        parent = run_elem.getparent() if hasattr(run_elem, "getparent") else None
        while parent is not None:
            tag = parent.tag.split("}")[-1] if "}" in parent.tag else parent.tag
            if tag in ("oMath", "oMathPara"):
                parent_is_math = True
                break
            parent = parent.getparent() if hasattr(parent, "getparent") else None
        if parent_is_math:
            continue
        for t_elem in run_elem.findall("w:t", nsmap):
            if t_elem.text:
                text_parts.append(t_elem.text)
    return "".join(text_parts).strip()


def _alignment_name(paragraph: Paragraph) -> Optional[str]:
    mapping = {
        WD_ALIGN_PARAGRAPH.LEFT: "left",
        WD_ALIGN_PARAGRAPH.CENTER: "center",
        WD_ALIGN_PARAGRAPH.RIGHT: "right",
        WD_ALIGN_PARAGRAPH.JUSTIFY: "justify",
        WD_ALIGN_PARAGRAPH.DISTRIBUTE: "distribute",
    }
    if paragraph.alignment is None:
        return None
    return mapping.get(paragraph.alignment)


def _paragraph_has_image(paragraph: Paragraph) -> bool:
    """Check if paragraph contains an image (drawing element)."""
    # Images in docx are wrapped in w:drawing elements
    WML_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    DRAWING_NS = "http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
    return (
        len(paragraph._element.findall(f"{{{WML_NS}}}drawing")) > 0
        or len(paragraph._element.findall(f".//{{{DRAWING_NS}}}inline")) > 0
        or len(paragraph._element.findall(f".//{{{DRAWING_NS}}}anchor")) > 0
    )


def _paragraph_is_display_math(paragraph: Paragraph) -> bool:
    """Check if paragraph contains standalone (display) math, not inline."""
    nsmap = {
        "m": "http://schemas.openxmlformats.org/officeDocument/2006/math",
    }
    math_elements = paragraph._element.findall(".//m:oMath", nsmap)
    math_para_elements = paragraph._element.findall(".//m:oMathPara", nsmap)
    if not math_elements and not math_para_elements:
        return False
    # Check if there's non-math content in the paragraph
    non_math_text = _paragraph_text(paragraph, exclude_math=True)
    if not non_math_text.strip():
        return True  # Pure display math
    # If remaining text is only a number reference like (1), (1-2), it's display math
    if re.match(r"^\([\d\-.]+\)$", non_math_text.strip()):
        return True
    return False


def _run_is_bold(paragraph: Paragraph) -> bool:
    for run in paragraph.runs:
        if run.bold:
            return True
    return False


def _run_font_size_pt(paragraph: Paragraph) -> Optional[float]:
    for run in paragraph.runs:
        if run.font.size is not None:
            return run.font.size.pt
    return None


def extract_paragraph_infos(doc: Document) -> list[ParagraphInfo]:
    """Extract paragraph/table info from document body in order."""
    infos: list[ParagraphInfo] = []
    nsmap = {"w": "http://schemas.openxmlformats.org/wordprocessingml/2006/main"}
    para_idx = 0  # Index in doc.paragraphs
    
    for child in doc.element.body:
        tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
        
        if tag == "p":
            para = Paragraph(child, doc)
            text = _paragraph_text(para)
            style_name = para.style.name if para.style else ""
            infos.append(
                ParagraphInfo(
                    index=len(infos),
                    text=text,
                    style_name=style_name,
                    is_bold=_run_is_bold(para),
                    font_size_pt=_run_font_size_pt(para),
                    alignment=_alignment_name(para),
                    has_image=_paragraph_has_image(para),
                    has_math=_paragraph_is_display_math(para),
                    is_table=False,
                    para_index=para_idx,
                )
            )
            para_idx += 1
        elif tag == "tbl":
            preview = _table_preview_text(child, nsmap)
            infos.append(
                ParagraphInfo(
                    index=len(infos),
                    text=preview,
                    style_name="Table",
                    is_bold=False,
                    font_size_pt=None,
                    alignment=None,
                    has_image=False,
                    has_math=False,
                    is_table=True,
                    para_index=-1,
                )
            )
    
    # Detect TOC page region and set component_type
    toc_overrides = _detect_toc_page_region(infos)
    for info in infos:
        if info.index in toc_overrides:
            info.component_type = toc_overrides[info.index]
        else:
            ht = _heuristic_type(info)
            info.component_type = ht if ht is not None else ComponentType.BODY
    
    return infos


def _table_preview_text(tbl_element, nsmap: dict) -> str:
    """Extract first row text from a table as preview."""
    rows = tbl_element.findall("w:tr", nsmap)
    if not rows:
        return "[表格]"
    first_row = rows[0]
    cells = first_row.findall("w:tc", nsmap)
    cell_texts = []
    for cell in cells:
        text_parts = []
        for t_elem in cell.findall(".//w:t", nsmap):
            if t_elem.text:
                text_parts.append(t_elem.text)
        cell_texts.append("".join(text_parts).strip())
    return "[表格] " + " | ".join(cell_texts[:4])  # Max 4 columns preview


def _match_heading_style(style_name: str) -> Optional[ComponentType]:
    key = style_name.strip().lower()
    return HEADING_STYLE_MAP.get(key)


def _is_toc_entry(text: str) -> bool:
    """Check if text is a TOC entry (heading + page number)."""
    return bool(TOC_ENTRY_PATTERN.match(text))


def _is_real_heading(text: str) -> bool:
    """Check if text is a real chapter/section heading (not a TOC entry)."""
    # Numbered chapters/sections
    if CHAPTER_PATTERN.match(text) or SECTION_L1_PATTERN.match(text) or SECTION_L2_PATTERN.match(text):
        return True
    # Unnumbered chapter titles (short text, typically centered in actual document)
    if text in CHAPTER_TITLE_KEYWORDS:
        return True
    # Check if text ends with common chapter title suffixes
    if any(text.endswith(k) for k in CHAPTER_TITLE_KEYWORDS):
        if len(text) < 20:  # Keep it short to avoid false positives
            return True
    return False


def _detect_toc_page_region(infos: list[ParagraphInfo]) -> dict[int, ComponentType]:
    """Detect TOC page region: from '目录' heading to first non-TOC content."""
    overrides: dict[int, ComponentType] = {}
    n = len(infos)
    
    toc_start = None
    for i, info in enumerate(infos):
        lower = info.text.lower()
        if any(k in lower for k in TOC_KEYWORDS) and len(info.text) < 20:
            toc_start = i
            break
    
    if toc_start is None:
        return overrides
    
    # Mark from TOC heading to first real heading or body content
    for j in range(toc_start, n):
        info = infos[j]
        text = info.text
        
        # Empty paragraph might indicate section break
        if not text.strip():
            # Check if next non-empty para is a real heading
            found_heading = False
            for k in range(j + 1, min(j + 5, n)):
                nxt = infos[k].text
                if not nxt.strip():
                    continue
                if _is_real_heading(nxt) and not _is_toc_entry(nxt):
                    found_heading = True
                break
            if found_heading:
                break
            # Otherwise continue marking
        
        # TOC entries (text + page number) → mark
        if _is_toc_entry(text):
            overrides[j] = ComponentType.TOC_PAGE
            continue
        
        # Short text without page number might be TOC subheading
        if len(text) < 30 and not _is_toc_entry(text):
            if any(k in text for k in ("篇", "部分", "Part", "Section")):
                overrides[j] = ComponentType.TOC_PAGE
                continue
        
        # Real chapter/section heading without page number → stop
        if _is_real_heading(text):
            break
        
        # Long text without page number → likely body content, stop
        if len(text) >= 30:
            break
        
        # Otherwise mark as TOC (short text like "摘要"、"参考文献" in TOC)
        overrides[j] = ComponentType.TOC_PAGE
    
    return overrides


def _heuristic_type(info: ParagraphInfo) -> Optional[ComponentType]:
    text = info.text
    if not text and not info.is_table and not info.has_image and not info.has_math:
        return None
    
    if info.is_table:
        return ComponentType.TABLE_CAPTION
    if info.has_image:
        return ComponentType.FIGURE_CAPTION
    if info.has_math:
        return ComponentType.FORMULA

    lower = text.lower()
    if any(k.lower() in lower for k in ABSTRACT_KEYWORDS) and len(text) < 20:
        return ComponentType.ABSTRACT
    if any(k.lower() in lower for k in KEYWORDS_KEYWORDS) and len(text) < 30:
        return ComponentType.KEYWORDS

    # Check for TOC entry pattern first (heading + page number)
    if TOC_ENTRY_PATTERN.match(text):
        return None  # Treat as body text, not a real heading

    # Check for real headings (numbered or unnumbered)
    if _is_real_heading(text):
        # Determine level
        if CHAPTER_PATTERN.match(text) or text in CHAPTER_TITLE_KEYWORDS or any(text.endswith(k) for k in CHAPTER_TITLE_KEYWORDS):
            return ComponentType.CHAPTER
        if SECTION_L2_PATTERN.match(text):
            return ComponentType.SECTION_L2
        if SECTION_L1_PATTERN.match(text):
            return ComponentType.SECTION_L1
    if TABLE_CAPTION_PATTERN.match(text):
        return ComponentType.TABLE_CAPTION
    if FIGURE_CAPTION_PATTERN.match(text):
        return ComponentType.FIGURE_CAPTION

    if info.is_bold and info.font_size_pt and info.font_size_pt >= 15:
        if CHAPTER_PATTERN.search(text):
            return ComponentType.CHAPTER
        if SECTION_L2_PATTERN.match(text):
            return ComponentType.SECTION_L2
        if SECTION_L1_PATTERN.match(text):
            return ComponentType.SECTION_L1

    if info.alignment == "center" and len(text) < 80:
        if TABLE_CAPTION_PATTERN.match(text):
            return ComponentType.TABLE_CAPTION
        if FIGURE_CAPTION_PATTERN.match(text):
            return ComponentType.FIGURE_CAPTION
        if re.search(r"^\(\d+\)|^\（\d+\）", text):
            return ComponentType.FORMULA

    return None


def _first_structural_marker_index(infos: list[ParagraphInfo]) -> int:
    for i, info in enumerate(infos):
        text = info.text
        lower = text.lower()
        if text in ABSTRACT_KEYWORDS or lower == "abstract":
            return i
        if any(k in text for k in KEYWORDS_KEYWORDS) or lower.startswith("keywords"):
            return i
        if CHAPTER_PATTERN.match(text):
            return i
    return len(infos)


def _detect_title_region(infos: list[ParagraphInfo]) -> dict[int, ComponentType]:
    overrides: dict[int, ComponentType] = {}
    marker_idx = _first_structural_marker_index(infos)
    if marker_idx == 0:
        return overrides

    candidates: list[tuple[float, int]] = []
    for i in range(marker_idx):
        info = infos[i]
        if not info.text or len(info.text) < 4:
            continue
        if INSTITUTION_PATTERN.search(info.text):
            continue
        if METADATA_PATTERN.search(info.text):
            continue

        score = 0.0
        if info.alignment == "center":
            score += 3.0
        if info.font_size_pt and info.font_size_pt >= 16:
            score += 2.0
        if info.is_bold:
            score += 1.0
        score += min(len(info.text) / 40.0, 2.0)
        candidates.append((score, i))

    if candidates:
        best_idx = max(candidates, key=lambda item: item[0])[1]
        overrides[best_idx] = ComponentType.TITLE
    return overrides


def _classify_paragraph(info: ParagraphInfo) -> tuple[ComponentType, str, float]:
    style_type = _match_heading_style(info.style_name)
    if style_type:
        return style_type, "style", 0.95

    heuristic = _heuristic_type(info)
    if heuristic:
        return heuristic, "heuristic", 0.75

    return ComponentType.BODY, "default", 0.5


def _extend_region(
    blocks: list[StructureBlock],
    component_type: ComponentType,
    start: int,
    end: int,
    preview: str,
    source: str,
    confidence: float,
) -> None:
    if start > end:
        return
    blocks.append(
        StructureBlock(
            component_type=component_type,
            start_idx=start,
            end_idx=end,
            text_preview=preview[:120],
            confidence=confidence,
            source=source,
        )
    )


def _detect_abstract_keywords_regions(
    infos: list[ParagraphInfo],
) -> dict[int, ComponentType]:
    overrides: dict[int, ComponentType] = {}
    n = len(infos)

    for i, info in enumerate(infos):
        text = info.text
        lower = text.lower()

        if text in ABSTRACT_KEYWORDS or lower in ("abstract",):
            overrides[i] = ComponentType.ABSTRACT
            content_start = i + 1
            content_end = content_start
            while content_end < n:
                nxt = infos[content_end]
                nxt_lower = nxt.text.lower()
                if not nxt.text:
                    content_end += 1
                    continue
                if any(k in nxt.text for k in KEYWORDS_KEYWORDS) or nxt_lower.startswith("keywords"):
                    break
                if _heuristic_type(nxt) in (
                    ComponentType.CHAPTER,
                    ComponentType.SECTION_L1,
                ):
                    break
                content_end += 1
            for j in range(content_start, content_end):
                if j not in overrides:
                    overrides[j] = ComponentType.ABSTRACT_CONTENT

        if any(k in text for k in KEYWORDS_KEYWORDS) or lower.startswith("keywords"):
            overrides[i] = ComponentType.KEYWORDS
            # 若关键词与内容分行，仅延伸直到遇到章节/目录标题
            if ":" not in text and "：" not in text:
                j = i + 1
                while j < n:
                    nxt = infos[j]
                    if not nxt.text:
                        j += 1
                        continue
                    if _heuristic_type(nxt) in (
                        ComponentType.CHAPTER,
                        ComponentType.SECTION_L1,
                        ComponentType.SECTION_L2,
                    ):
                        break
                    overrides[j] = ComponentType.KEYWORDS
                    j += 1

    return overrides


def parse_document_structure(doc: Document) -> list[StructureBlock]:
    infos = extract_paragraph_infos(doc)
    if not infos:
        return []

    region_overrides = _detect_abstract_keywords_regions(infos)
    region_overrides.update(_detect_title_region(infos))
    region_overrides.update(_detect_toc_page_region(infos))
    classified: list[tuple[ComponentType, str, float]] = []

    for info in infos:
        if info.index in region_overrides:
            comp_type = region_overrides[info.index]
            info.component_type = comp_type  # Sync with ParagraphInfo
            classified.append((comp_type, "keyword", 0.9))
        else:
            comp_type, source, conf = _classify_paragraph(info)
            info.component_type = comp_type  # Sync with ParagraphInfo
            classified.append((comp_type, source, conf))

    blocks: list[StructureBlock] = []
    current_type = classified[0][0]
    current_source = classified[0][1]
    current_conf = classified[0][2]
    start = 0

    for i in range(1, len(classified)):
        comp_type, source, conf = classified[i]
        if comp_type != current_type:
            preview = infos[start].text or infos[i - 1].text
            _extend_region(blocks, current_type, start, i - 1, preview, current_source, current_conf)
            current_type = comp_type
            current_source = source
            current_conf = conf
            start = i

    preview = infos[start].text
    _extend_region(
        blocks,
        current_type,
        start,
        len(infos) - 1,
        preview,
        current_source,
        current_conf,
    )

    return merge_adjacent_blocks(blocks)


def merge_adjacent_blocks(blocks: list[StructureBlock]) -> list[StructureBlock]:
    if not blocks:
        return []
    merged = [blocks[0]]
    for block in blocks[1:]:
        last = merged[-1]
        if (
            block.component_type == last.component_type
            and block.start_idx == last.end_idx + 1
        ):
            merged[-1] = StructureBlock(
                component_type=last.component_type,
                start_idx=last.start_idx,
                end_idx=block.end_idx,
                text_preview=last.text_preview,
                confidence=min(last.confidence, block.confidence),
                source=last.source,
            )
        else:
            merged.append(block)
    return merged


def rebuild_blocks_from_assignments(
    assignments: dict[int, str],
    total_paragraphs: int,
) -> list[StructureBlock]:
    if total_paragraphs == 0:
        return []

    ordered: list[tuple[int, ComponentType]] = []
    for idx in range(total_paragraphs):
        type_key = assignments.get(idx, ComponentType.BODY.value)
        ordered.append((idx, ComponentType(type_key)))

    blocks: list[StructureBlock] = []
    current_type = ordered[0][1]
    start = 0
    for i in range(1, len(ordered)):
        if ordered[i][1] != current_type:
            blocks.append(
                StructureBlock(
                    component_type=current_type,
                    start_idx=start,
                    end_idx=i - 1,
                    text_preview="",
                    confidence=1.0,
                    source="manual",
                )
            )
            current_type = ordered[i][1]
            start = i
    blocks.append(
        StructureBlock(
            component_type=current_type,
            start_idx=start,
            end_idx=total_paragraphs - 1,
            text_preview="",
            confidence=1.0,
            source="manual",
        )
    )
    return blocks
