from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum
from typing import Optional


class ComponentType(str, Enum):
    TITLE = "title"
    ABSTRACT = "abstract"
    ABSTRACT_CONTENT = "abstract_content"
    KEYWORDS = "keywords"
    TOC = "toc"
    TOC_PAGE = "toc_page"
    BODY = "body"
    CHAPTER = "chapter"
    SECTION_L1 = "section_l1"
    SECTION_L2 = "section_l2"
    TABLE_CAPTION = "table_caption"
    FIGURE_CAPTION = "figure_caption"
    FORMULA = "formula"
    HEADER = "header"
    PAGE_NUMBER = "page_number"

    @property
    def label(self) -> str:
        labels = {
            ComponentType.TITLE: "标题",
            ComponentType.ABSTRACT: "摘要",
            ComponentType.ABSTRACT_CONTENT: "摘要内容",
            ComponentType.KEYWORDS: "关键词",
            ComponentType.TOC: "目录",
            ComponentType.TOC_PAGE: "目录页内容",
            ComponentType.BODY: "正文",
            ComponentType.CHAPTER: "大标题（第X章）",
            ComponentType.SECTION_L1: "一级节标题（1.1）",
            ComponentType.SECTION_L2: "二级节标题（1.1.1）",
            ComponentType.TABLE_CAPTION: "表题",
            ComponentType.FIGURE_CAPTION: "图题",
            ComponentType.FORMULA: "公式",
            ComponentType.HEADER: "页眉",
            ComponentType.PAGE_NUMBER: "页码",
        }
        return labels[self]


@dataclass
class StructureBlock:
    """Unified structure segment for a document."""

    component_type: ComponentType
    start_idx: int
    end_idx: int
    text_preview: str = ""
    confidence: float = 1.0
    source: str = "auto"

    @property
    def paragraph_indices(self) -> list[int]:
        return list(range(self.start_idx, self.end_idx + 1))


@dataclass
class FormatSpec:
    font_name: str = ""
    font_name_ascii: str = ""
    font_size_pt: float = 0.0
    line_spacing: float = 0.0
    line_spacing_rule: str = ""
    bold: bool = False
    italic: bool = False
    alignment: str = "left"
    space_before_pt: float = 0.0
    space_after_pt: float = 0.0
    first_line_indent_chars: float = 0.0
    header_text: str = ""
    page_number_format: str = "arabic"

    def to_dict(self) -> dict:
        return {
            "font_name": self.font_name,
            "font_name_ascii": self.font_name_ascii,
            "font_size_pt": self.font_size_pt,
            "line_spacing": self.line_spacing,
            "line_spacing_rule": self.line_spacing_rule,
            "bold": self.bold,
            "italic": self.italic,
            "alignment": self.alignment,
            "space_before_pt": self.space_before_pt,
            "space_after_pt": self.space_after_pt,
            "first_line_indent_chars": self.first_line_indent_chars,
            "header_text": self.header_text,
            "page_number_format": self.page_number_format,
        }

    @classmethod
    def from_dict(cls, data: dict) -> FormatSpec:
        return cls(**{k: v for k, v in data.items() if k in cls.__dataclass_fields__})


@dataclass
class ParagraphInfo:
    index: int
    text: str
    style_name: str
    is_bold: bool
    font_size_pt: Optional[float]
    alignment: Optional[str]
    has_image: bool = False
    has_math: bool = False
    is_table: bool = False
    component_type: ComponentType = ComponentType.BODY
    para_index: int = -1  # Index in doc.paragraphs (-1 for non-paragraph elements)
