from __future__ import annotations

import re
import uuid
from dataclasses import dataclass
from typing import Optional

from config.font_sizes import CHINESE_SIZE_TO_PT
from core.models import ComponentType, FormatSpec
FONT_ALIASES: dict[str, str] = {
    "宋体": "宋体",
    "仿宋": "仿宋",
    "仿宋_gb2312": "仿宋_GB2312",
    "仿宋gb2312": "仿宋_GB2312",
    "黑体": "黑体",
    "楷体": "楷体",
    "微软雅黑": "微软雅黑",
    "times": "Times New Roman",
    "times new roman": "Times New Roman",
    "tnr": "Times New Roman",
}

ALIGNMENT_KEYWORDS: dict[str, str] = {
    "居中": "center",
    "居中对齐": "center",
    "左对齐": "left",
    "右对齐": "right",
    "两端对齐": "justify",
    "分散对齐": "distribute",
}

# 按长度从长到短排序，避免短别名抢先匹配
SORTED_SIZE_NAMES: list[str] = sorted(
    CHINESE_SIZE_TO_PT.keys(),
    key=len,
    reverse=True,
)


def parse_format_description(text: str, base: Optional[FormatSpec] = None) -> FormatSpec:
    """Parse natural-language format description into FormatSpec."""
    spec = FormatSpec(**(base.to_dict() if base else FormatSpec().to_dict()))
    normalized = text.strip().lower()
    if not normalized:
        return spec

    for alias, font in FONT_ALIASES.items():
        if alias in normalized:
            if font == "Times New Roman":
                spec.font_name_ascii = font
            else:
                spec.font_name = font

    for size_name in SORTED_SIZE_NAMES:
        if size_name in text:
            spec.font_size_pt = CHINESE_SIZE_TO_PT[size_name]
            break

    # PT 数值字号 — 排除段前/段后/固定值中的数字
    pt_match = re.search(
        r"(?<!段前)(?<!段后)(?<!固定值)(?<!\d)(\d+(?:\.\d+)?)\s*(?:pt|磅)(?!\w)",
        normalized, re.I,
    )
    if pt_match:
        spec.font_size_pt = float(pt_match.group(1))

    spacing_match = re.search(
        r"(\d+(?:\.\d+)?)\s*(?:倍行距|倍行|行距|倍)",
        text,
    )
    if spacing_match:
        spec.line_spacing = float(spacing_match.group(1))
        spec.line_spacing_rule = "multiple"

    fixed_spacing = re.search(r"固定值\s*(\d+(?:\.\d+)?)\s*(?:磅|pt)?", text, re.I)
    if fixed_spacing:
        spec.line_spacing = float(fixed_spacing.group(1))
        spec.line_spacing_rule = "exact"

    if "加粗" in text or "bold" in normalized:
        spec.bold = True
    if "不加粗" in text or "取消加粗" in text:
        spec.bold = False
    if "斜体" in text or "italic" in normalized:
        spec.italic = True

    for keyword, alignment in ALIGNMENT_KEYWORDS.items():
        if keyword in text:
            spec.alignment = alignment
            break

    indent_match = re.search(r"首行缩进\s*(\d+(?:\.\d+)?)\s*字符", text)
    if indent_match:
        spec.first_line_indent_chars = float(indent_match.group(1))
    elif "首行缩进" in text and "不" not in text.replace("首行缩进", "", 1):
        spec.first_line_indent_chars = 2.0
    if "无缩进" in text or "取消缩进" in text:
        spec.first_line_indent_chars = 0.0

    before_match = re.search(r"段前\s*(\d+(?:\.\d+)?)\s*(?:磅|pt|行)?", text)
    if before_match:
        spec.space_before_pt = float(before_match.group(1))
    after_match = re.search(r"段后\s*(\d+(?:\.\d+)?)\s*(?:磅|pt|行)?", text)
    if after_match:
        spec.space_after_pt = float(after_match.group(1))

    header_match = re.search(r"页眉[：:]\s*(.+)", text)
    if header_match:
        spec.header_text = header_match.group(1).strip()

    return spec


# Longer aliases first to avoid partial matches (e.g. 二级节标题 before 节标题).
COMPONENT_LINE_ALIASES: list[tuple[ComponentType, tuple[str, ...]]] = [
    (ComponentType.TITLE, ("标题", "论文标题", "题目", "title")),
    (ComponentType.ABSTRACT, ("摘要", "abstract")),
    (ComponentType.ABSTRACT_CONTENT, ("摘要内容", "摘要正文", "abstract content")),
    (ComponentType.KEYWORDS, ("关键词", "关键字", "keywords", "key words")),
    (ComponentType.TOC, ("目录", "contents", "table of contents")),
    (ComponentType.BODY, ("正文", "正文内容", "body")),
    (ComponentType.CHAPTER, ("大标题", "章标题", "章节标题", "第x章", "chapter")),
    (
        ComponentType.SECTION_L1,
        ("一级节标题", "一级标题", "节标题（1.1）", "节标题1.1", "section 1"),
    ),
    (
        ComponentType.SECTION_L2,
        ("二级节标题", "二级标题", "节标题（1.1.1）", "节标题1.1.1", "section 2"),
    ),
    (ComponentType.TABLE_CAPTION, ("表题", "表格标题", "table caption")),
    (ComponentType.FIGURE_CAPTION, ("图题", "图片标题", "figure caption")),
    (ComponentType.FORMULA, ("公式", "formula", "equation")),
    (ComponentType.HEADER, ("页眉", "页眉设置", "header")),
    (ComponentType.PAGE_NUMBER, ("页码", "页码设置", "页脚", "page number")),
]

# 标签关键词 → 组件（用于「页眉设置」类非标准行）
LABEL_HINTS: list[tuple[ComponentType, tuple[str, ...]]] = [
    (ComponentType.HEADER, ("页眉设置", "页眉", "header")),
    (ComponentType.PAGE_NUMBER, ("页码设置", "页码", "页脚页码", "page number")),
    (ComponentType.TITLE, ("论文标题", "题目", "标题")),
    (ComponentType.ABSTRACT, ("摘要标题", "摘要")),
    (ComponentType.ABSTRACT_CONTENT, ("摘要内容", "摘要正文")),
    (ComponentType.KEYWORDS, ("关键词", "关键字")),
    (ComponentType.TOC, ("目录", "contents")),
    (ComponentType.BODY, ("字体规范", "正文格式", "正文", "正文内容")),
    (ComponentType.CHAPTER, ("章标题", "大标题", "章节标题")),
    (ComponentType.SECTION_L1, ("一级节标题", "一级标题", "节标题")),
    (ComponentType.SECTION_L2, ("二级节标题", "二级标题")),
    (ComponentType.TABLE_CAPTION, ("表题", "表格标题")),
    (ComponentType.FIGURE_CAPTION, ("图题", "图片标题")),
    (ComponentType.FORMULA, ("公式",)),
]

SKIP_LINE_PATTERN = re.compile(
    r"^(?:#{1,6}\s|[一二三四五六七八九十百千]+[、.]|\d+[、.])"
)


@dataclass
class FormatRuleFragment:
    """一条从粘贴文本中提取的格式规则。"""

    id: str
    raw_line: str
    label: str
    description: str
    suggested_component: Optional[ComponentType] = None
    confidence: float = 0.0

    def to_dict(self) -> dict:
        return {
            "id": self.id,
            "raw_line": self.raw_line,
            "label": self.label,
            "description": self.description,
            "suggested_component": (
                self.suggested_component.value if self.suggested_component else None
            ),
            "confidence": self.confidence,
        }

    @classmethod
    def from_dict(cls, data: dict) -> FormatRuleFragment:
        comp_val = data.get("suggested_component")
        return cls(
            id=data["id"],
            raw_line=data.get("raw_line", ""),
            label=data.get("label", ""),
            description=data.get("description", ""),
            suggested_component=ComponentType(comp_val) if comp_val else None,
            confidence=float(data.get("confidence", 0)),
        )


def _clean_paste_line(line: str) -> str:
    text = line.strip()
    text = re.sub(r"^[-*+]\s+", "", text)
    text = re.sub(r"\*\*(.+?)\*\*", r"\1", text)
    text = re.sub(r"__(.+?)__", r"\1", text)
    text = re.sub(r"`(.+?)`", r"\1", text)
    text = re.sub(r"^[【\[]\s*", "", text)
    text = re.sub(r"\s*[】\]]\s*", " ", text)
    text = re.sub(r"^#{1,6}\s*", "", text)
    text = re.sub(r"\s+", " ", text).strip()
    return text


def _split_label_description(text: str) -> tuple[str, str]:
    match = re.match(r"^(.+?)[：:]\s*(.+)$", text)
    if match:
        return match.group(1).strip(), match.group(2).strip()
    return "", text


def _should_skip_line(text: str) -> bool:
    if not text or len(text) < 2:
        return True
    if SKIP_LINE_PATTERN.match(text):
        return True
    if text.startswith("#"):
        return True
    return False


def suggest_component(label: str, description: str) -> tuple[Optional[ComponentType], float]:
    combined = f"{label}：{description}" if label else description

    comp, desc = _match_component_line(combined)
    if comp is not None:
        return comp, 0.95

    if label:
        for component, hints in LABEL_HINTS:
            for hint in sorted(hints, key=len, reverse=True):
                if hint in label:
                    return component, 0.85

    content = label + description
    content_rules: list[tuple[ComponentType, tuple[str, ...], float]] = [
        (ComponentType.BODY, ("正文", "全文", "中文"), 0.65),
        (ComponentType.ABSTRACT_CONTENT, ("摘要内容", "摘要正文"), 0.8),
        (ComponentType.ABSTRACT, ("摘要",), 0.7),
        (ComponentType.KEYWORDS, ("关键词", "关键字"), 0.75),
        (ComponentType.CHAPTER, ("第", "章标题", "章节"), 0.6),
        (ComponentType.HEADER, ("页眉",), 0.7),
        (ComponentType.PAGE_NUMBER, ("页码", "页脚"), 0.7),
    ]
    for component, keywords, conf in content_rules:
        if any(kw in content for kw in keywords):
            if component == ComponentType.CHAPTER and "页" in content and "页眉" not in content:
                if "页码" in content or "页脚" in content:
                    continue
            return component, conf

    if "行间距" in content or "行距" in content or "字体" in content:
        if "全文" in content or "统一" in content:
            return ComponentType.BODY, 0.55

    return None, 0.0


def extract_format_fragments(text: str) -> list[FormatRuleFragment]:
    """从粘贴文本中提取格式规则片段，供预览与手动映射。"""
    fragments: list[FormatRuleFragment] = []
    seen: set[str] = set()

    for raw_line in text.splitlines():
        cleaned = _clean_paste_line(raw_line)
        if _should_skip_line(cleaned):
            continue

        label, description = _split_label_description(cleaned)
        if not description and not label:
            continue

        dedupe_key = f"{label}|{description}"
        if dedupe_key in seen:
            continue
        seen.add(dedupe_key)

        suggested, confidence = suggest_component(label, description)
        fragments.append(
            FormatRuleFragment(
                id=str(uuid.uuid4())[:8],
                raw_line=raw_line.strip(),
                label=label,
                description=description if description else label,
                suggested_component=suggested,
                confidence=confidence,
            )
        )

    return fragments


def apply_mapped_fragments(
    fragments: list[FormatRuleFragment],
    mappings: dict[str, Optional[ComponentType]],
    base_specs: Optional[dict[ComponentType, FormatSpec]] = None,
) -> tuple[dict[ComponentType, FormatSpec], list[ComponentType]]:
    """根据用户映射，将规则片段合并为各组件 FormatSpec。"""
    specs = {
        comp: FormatSpec(
            **(
                base_specs[comp].to_dict()
                if base_specs and comp in base_specs
                else FormatSpec().to_dict()
            )
        )
        for comp in ComponentType
    }
    matched: list[ComponentType] = []

    for fragment in fragments:
        component = mappings.get(fragment.id)
        if component is None:
            continue
        desc = fragment.description
        if fragment.label and fragment.label not in desc:
            desc = f"{fragment.label} {desc}"
        specs[component] = parse_format_description(desc, specs[component])
        if component not in matched:
            matched.append(component)

    return specs, matched


def format_spec_summary(spec: FormatSpec) -> str:
    """生成格式摘要，供预览展示。"""
    from config.font_sizes import pt_to_size_label

    # 字体
    parts = []
    if spec.font_name:
        parts.append(spec.font_name)
    
    # 字号（只有当 font_size_pt 对应标准字号时才显示）
    if spec.font_size_pt > 0:
        size_label = pt_to_size_label(spec.font_size_pt)
        # 如果是标准中文字号则显示，否则不显示（避免显示"20"这样的数字）
        if size_label and size_label in ["初号", "小初", "一号", "小一", "二号", "小二", "三号", "小三", "四号", "小四", "五号", "小五", "六号", "小六", "七号", "八号"]:
            parts.append(size_label)
    
    # 行距
    if spec.line_spacing_rule == "exact" and spec.line_spacing > 0:
        parts.append(f"固定值{spec.line_spacing}磅")
    elif spec.line_spacing_rule == "multiple" and spec.line_spacing > 0:
        parts.append(f"{spec.line_spacing}倍行距")
    
    # 段前段后
    if spec.space_before_pt > 0:
        parts.append(f"段前{spec.space_before_pt}磅")
    if spec.space_after_pt > 0:
        parts.append(f"段后{spec.space_after_pt}磅")
    
    if spec.bold:
        parts.append("加粗")
    align_map = {"left": "左对齐", "center": "居中", "right": "右对齐", "justify": "两端对齐"}
    if spec.alignment != "left":
        parts.append(align_map.get(spec.alignment, spec.alignment))
    if spec.first_line_indent_chars > 0:
        parts.append(f"首行缩进{spec.first_line_indent_chars}字符")
    if spec.header_text:
        parts.append(f"页眉:{spec.header_text[:20]}")
    return " · ".join(parts)


_ALIAS_SORTED: list[tuple[ComponentType, str]] = sorted(
    (
        (comp, alias)
        for comp, aliases in COMPONENT_LINE_ALIASES
        for alias in aliases
    ),
    key=lambda item: len(item[1]),
    reverse=True,
)


def _normalize_bulk_line(line: str) -> str:
    text = line.strip()
    text = re.sub(r"^[【\[]\s*", "", text)
    text = re.sub(r"\s*[】\]]\s*", " ", text)
    text = re.sub(r"\s+", " ", text)
    return text.strip()


def _match_component_line(line: str) -> tuple[Optional[ComponentType], str]:
    normalized = _normalize_bulk_line(line)
    if not normalized:
        return None, ""

    for comp, alias in _ALIAS_SORTED:
        pattern = rf"^{re.escape(alias)}\s*[：:]\s*(.+)$"
        match = re.match(pattern, normalized, re.IGNORECASE)
        if match:
            return comp, match.group(1).strip()

        pattern_no_colon = rf"^{re.escape(alias)}\s+(.+)$"
        match = re.match(pattern_no_colon, normalized, re.IGNORECASE)
        if match and not re.match(r"^[：:]", match.group(1)):
            return comp, match.group(1).strip()

    return None, ""


def parse_bulk_format_description(
    text: str,
    base_specs: Optional[dict[ComponentType, FormatSpec]] = None,
) -> tuple[dict[ComponentType, FormatSpec], list[ComponentType], list[str]]:
    """
    Parse multi-line format description into per-component FormatSpec.

    Returns:
        updated_specs, matched_components, unmatched_lines
    """
    specs = {
        comp: FormatSpec(**(base_specs[comp].to_dict() if base_specs and comp in base_specs else FormatSpec().to_dict()))
        for comp in ComponentType
    }
    matched: list[ComponentType] = []
    unmatched: list[str] = []

    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#"):
            continue

        comp, desc = _match_component_line(line)
        if comp is None:
            unmatched.append(raw_line)
            continue

        specs[comp] = parse_format_description(desc, specs[comp])
        if comp not in matched:
            matched.append(comp)

    return specs, matched, unmatched


BULK_FORMAT_EXAMPLE = """标题：黑体小二 加粗 居中
摘要：黑体三号 加粗 居中
摘要内容：宋体小四 1.5倍行距 首行缩进2字符
关键词：宋体小四 1.5倍行距
目录：宋体小四 1.5倍行距
正文：宋体小四 1.5倍行距 首行缩进2字符
大标题：黑体三号 加粗 居中
一级节标题：黑体小三 加粗
二级节标题：黑体四号 加粗
表题：宋体五号 居中
图题：宋体五号 居中
公式：Times New Roman 12pt 居中
页眉：宋体小四 页眉：本科毕业论文
页码：宋体小五 居中"""

