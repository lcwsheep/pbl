from __future__ import annotations

import json
from typing import Optional

from openai import OpenAI

from core.models import ComponentType, FormatSpec

BULK_SYSTEM_PROMPT = """你是一个论文格式解析器。用户会用自然语言描述论文各部分的格式要求。
请将输入解析为 JSON 数组，每个元素包含 component 和 format 两个字段。

支持的 component 类型（必须是以下之一）：
title(标题), abstract(摘要), abstract_content(摘要内容), keywords(关键词),
toc(目录), body(正文), chapter(大标题/第 X 章), section_l1(一级节标题),
section_l2(二级节标题), table_caption(表题), figure_caption(图题),
formula(公式), header(页眉), page_number(页码)

format 对象支持以下字段（只返回用户提及的）：
- font_name: 中文字体名（宋体、黑体、楷体、仿宋、微软雅黑）
- font_name_ascii: 西文字体名（Times New Roman 等）
- font_size_pt: 字号磅值（小二=18, 三号=16, 小三=15, 四号=14, 小四=12, 五号=10.5, 小五=9）
- line_spacing: 行距数值
- line_spacing_rule: "multiple"(倍数行距) 或 "exact"(固定值)
- bold: true/false
- italic: true/false
- alignment: "left"/"center"/"right"/"justify"
- space_before_pt: 段前间距 (磅) — 如"段前 12 磅"
- space_after_pt: 段后间距 (磅) — 如"段后 6 磅"
- first_line_indent_chars: 首行缩进字符数
- header_text: 页眉文字

规则：
1. 只返回 JSON 数组，不要任何其他文字
2. 只返回用户明确提到的字段，未提及的字段不要返回
3. 如果某行描述包含多个组件的格式，请正确拆分
4. 中文描述中的"1.5 倍行距"→line_spacing=1.5, line_spacing_rule="multiple"
5. "单倍行距"→line_spacing=1.0, line_spacing_rule="multiple"
6. "固定值 20 磅"→line_spacing=20, line_spacing_rule="exact"（注意：这不是字号！）
7. 如果无法确定 component，请猜测最可能的那个
8. 重要：字号（font_size_pt）和行距（line_spacing）是两个不同的概念！
   - "小四"→font_size_pt=12
   - "固定值 20 磅"→line_spacing=20, line_spacing_rule="exact"
   - 不要把行距的 20 赋值给 font_size_pt
9. 段前段后：识别"段前 X 磅"和"段后 X 磅"，直接赋值给 space_before_pt 和 space_after_pt

示例输入：
标题：黑体小二 加粗 居中
正文：宋体小四 1.5 倍行距 首行缩进 2 字符
正文：宋体小四 固定值 20 磅
大标题：黑体三号 居中 段前 24 磅 段后 12 磅

示例输出：
[{"component":"title","format":{"font_name":"黑体","font_size_pt":18,"bold":true,"alignment":"center"}},{"component":"body","format":{"font_name":"宋体","font_size_pt":12,"line_spacing":1.5,"line_spacing_rule":"multiple","first_line_indent_chars":2}},{"component":"body","format":{"font_name":"宋体","font_size_pt":12,"line_spacing":20,"line_spacing_rule":"exact"}},{"component":"chapter","format":{"font_name":"黑体","font_size_pt":16,"alignment":"center","space_before_pt":24,"space_after_pt":12}}]"""

SINGLE_SYSTEM_PROMPT = """你是一个论文格式解析器。用户会用自然语言描述某一部分的格式要求。
请将输入解析为 JSON 对象。

支持的字段（只返回用户提及的）：
- font_name: 中文字体名（宋体、黑体、楷体、仿宋、微软雅黑）
- font_name_ascii: 西文字体名（Times New Roman 等）
- font_size_pt: 字号磅值（小二=18, 三号=16, 小三=15, 四号=14, 小四=12, 五号=10.5, 小五=9）
- line_spacing: 行距数值
- line_spacing_rule: "multiple"(倍数行距) 或 "exact"(固定值)
- bold: true/false
- italic: true/false
- alignment: "left"/"center"/"right"/"justify"
- space_before_pt: 段前间距 (磅) — 如"段前 12 磅"
- space_after_pt: 段后间距 (磅) — 如"段后 6 磅"
- first_line_indent_chars: 首行缩进字符数
- header_text: 页眉文字

规则：
1. 只返回 JSON 对象，不要任何其他文字
2. 只返回用户明确提到的字段
3. "单倍行距"→line_spacing=1.0, line_spacing_rule="multiple"
4. "固定值 20 磅"→line_spacing=20, line_spacing_rule="exact"（注意：这不是字号！）
5. 重要：字号（font_size_pt）和行距（line_spacing）是两个不同的概念！
   - "小四"→font_size_pt=12
   - "固定值 20 磅"→line_spacing=20, line_spacing_rule="exact"
   - 不要把行距的 20 赋值给 font_size_pt
6. 段前段后：识别"段前 X 磅"和"段后 X 磅"，直接赋值给 space_before_pt 和 space_after_pt

示例输入：黑体三号 加粗 居中 段前 12 磅 段后 12 磅
示例输入：宋体小四 固定值 20 磅
示例输入：一级标题：黑体四号 段前 18 磅 段后 6 磅
示例输出：{"font_name":"黑体","font_size_pt":16,"bold":true,"alignment":"center","space_before_pt":12,"space_after_pt":12}
示例输出：{"font_name":"宋体","font_size_pt":12,"line_spacing":20,"line_spacing_rule":"exact"}
示例输出：{"font_name":"黑体","font_size_pt":14,"space_before_pt":18,"space_after_pt":6}"""


def _create_client(api_key: str) -> OpenAI:
    return OpenAI(
        api_key=api_key,
        base_url="https://api.deepseek.com",
    )


def parse_single_with_ai(api_key: str, text: str) -> FormatSpec:
    """用 AI 解析单条格式描述，返回 FormatSpec。"""
    client = _create_client(api_key)
    response = client.chat.completions.create(
        model="deepseek-chat",
        messages=[
            {"role": "system", "content": SINGLE_SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
        temperature=0.1,
        max_tokens=500,
    )
    raw = response.choices[0].message.content.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1].rsplit("\n", 1)[0]
    data = json.loads(raw)
    return _dict_to_spec(data)


def parse_bulk_with_ai(api_key: str, text: str) -> list[dict]:
    """用 AI 解析批量格式描述，返回 [{component, format}, ...]。"""
    client = _create_client(api_key)
    response = client.chat.completions.create(
        model="deepseek-chat",
        messages=[
            {"role": "system", "content": BULK_SYSTEM_PROMPT},
            {"role": "user", "content": text},
        ],
        temperature=0.1,
        max_tokens=2000,
    )
    raw = response.choices[0].message.content.strip()
    if raw.startswith("```"):
        raw = raw.split("\n", 1)[1].rsplit("\n", 1)[0]
    items = json.loads(raw)
    return items


def _dict_to_spec(data: dict) -> FormatSpec:
    valid_fields = set(FormatSpec.__dataclass_fields__)
    filtered = {k: v for k, v in data.items() if k in valid_fields}
    return FormatSpec(**filtered)
