from core.models import ComponentType, FormatSpec

PRESET_LABELS: dict[str, str] = {
    "song_xiao_1.5": "宋体小四 1.5倍行距",
    "song_xiao_1.5_indent": "宋体小四 1.5倍行距 首行缩进2字符",
    "hei_san_bold_center": "黑体三号 加粗 居中",
    "hei_xiao_bold": "黑体小三 加粗",
    "hei_si_bold": "黑体四号 加粗",
    "song_wu_center": "宋体五号 居中",
    "hei_xiao_bold_center": "黑体小二 加粗 居中",
    "times_12_1.5": "Times New Roman 12pt 1.5倍行距",
    "song_xiao_1.5_left": "宋体小四 1.5倍行距 左对齐",
    "page_number_default": "页码默认",
    "custom": "自定义（手动微调）",
}

DEFAULT_PRESETS: dict[ComponentType, str] = {
    comp: "custom" for comp in ComponentType
}
DEFAULT_PRESETS[ComponentType.TOC] = "hei_san_bold_center"
DEFAULT_PRESETS[ComponentType.TOC_PAGE] = "song_xiao_1.5_left"
DEFAULT_PRESETS[ComponentType.PAGE_NUMBER] = "page_number_default"

PRESET_SPECS: dict[str, FormatSpec] = {
    "song_xiao_1.5": FormatSpec(
        font_name="宋体",
        font_size_pt=12,
        line_spacing=1.5,
        bold=False,
        alignment="left",
        first_line_indent_chars=0,
    ),
    "song_xiao_1.5_indent": FormatSpec(
        font_name="宋体",
        font_size_pt=12,
        line_spacing=1.5,
        bold=False,
        alignment="left",
        first_line_indent_chars=2,
    ),
    "hei_san_bold_center": FormatSpec(
        font_name="黑体",
        font_size_pt=16,
        line_spacing=1.5,
        bold=True,
        alignment="center",
        space_before_pt=12,
        space_after_pt=12,
        first_line_indent_chars=0,
    ),
    "hei_xiao_bold": FormatSpec(
        font_name="黑体",
        font_size_pt=15,
        line_spacing=1.5,
        bold=True,
        alignment="left",
        space_before_pt=6,
        space_after_pt=6,
        first_line_indent_chars=0,
    ),
    "hei_si_bold": FormatSpec(
        font_name="黑体",
        font_size_pt=14,
        line_spacing=1.5,
        bold=True,
        alignment="left",
        space_before_pt=3,
        space_after_pt=3,
        first_line_indent_chars=0,
    ),
    "hei_xiao_bold_center": FormatSpec(
        font_name="黑体",
        font_size_pt=18,
        line_spacing=1.5,
        bold=True,
        alignment="center",
        space_before_pt=12,
        space_after_pt=12,
        first_line_indent_chars=0,
    ),
    "song_wu_center": FormatSpec(
        font_name="宋体",
        font_size_pt=10.5,
        line_spacing=1.5,
        bold=False,
        alignment="center",
        first_line_indent_chars=0,
    ),
    "times_12_1.5": FormatSpec(
        font_name="宋体",
        font_name_ascii="Times New Roman",
        font_size_pt=12,
        line_spacing=1.5,
        bold=False,
        alignment="center",
        first_line_indent_chars=0,
    ),
    "page_number_default": FormatSpec(
        font_name="宋体",
        font_size_pt=9.0,           # 小五
        line_spacing=20.0,
        line_spacing_rule="exact",  # 固定值(磅)
        bold=False,
        alignment="center",
        first_line_indent_chars=0,
    ),
    "custom": FormatSpec(),
    "song_xiao_1.5_left": FormatSpec(
        font_name="宋体",
        font_size_pt=12,
        line_spacing=1.5,
        bold=False,
        alignment="left",
        first_line_indent_chars=0,
    ),
}


def get_preset_spec(component: ComponentType, preset_key: str) -> FormatSpec:
    base = PRESET_SPECS.get(preset_key, PRESET_SPECS["custom"])
    spec = FormatSpec(**base.to_dict())
    if component == ComponentType.HEADER:
        spec.header_text = spec.header_text or ""
    return spec
