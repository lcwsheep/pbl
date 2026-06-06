from __future__ import annotations

# 与 Word 字号下拉框一致的选项顺序
FONT_SIZE_OPTIONS: tuple[str, ...] = (
    "初号",
    "小初",
    "一号",
    "小一",
    "二号",
    "小二",
    "三号",
    "小三",
    "四号",
    "小四",
    "五号",
    "小五",
    "六号",
    "小六",
    "七号",
    "八号",
    "5",
    "5.5",
    "6.5",
    "7.5",
    "8",
    "9",
    "10",
    "10.5",
    "11",
    "12",
    "14",
    "16",
    "18",
    "20",
    "22",
    "26",
    "28",
    "36",
    "48",
    "56",
    "72",
)

CHINESE_SIZE_TO_PT: dict[str, float] = {
    "初号": 42.0,
    "小初": 36.0,
    "一号": 26.0,
    "小一": 24.0,
    "二号": 22.0,
    "小二": 18.0,
    "三号": 16.0,
    "小三": 15.0,
    "四号": 14.0,
    "小四": 12.0,
    "五号": 10.5,
    "小五": 9.0,
    "六号": 7.5,
    "小六": 6.5,
    "七号": 5.5,
    "八号": 5.0,
}

DEFAULT_FONT_SIZE_LABEL = "小四"


def size_label_to_pt(label: str) -> float:
    if not label:
        return 0.0
    if label in CHINESE_SIZE_TO_PT:
        return CHINESE_SIZE_TO_PT[label]
    return float(label)


def pt_to_size_label(pt: float) -> str:
    if pt <= 0:
        return ""
    rounded = round(float(pt), 1)
    for label in FONT_SIZE_OPTIONS:
        if label in CHINESE_SIZE_TO_PT and CHINESE_SIZE_TO_PT[label] == rounded:
            return label
    for label in FONT_SIZE_OPTIONS:
        if label not in CHINESE_SIZE_TO_PT and float(label) == rounded:
            return label
    return min(
        FONT_SIZE_OPTIONS,
        key=lambda item: abs(size_label_to_pt(item) - rounded),
    )


def normalize_size_widget_state(value: object) -> str:
    if isinstance(value, str) and value in FONT_SIZE_OPTIONS:
        return value
    if isinstance(value, str) and value == "":
        return ""
    if isinstance(value, (int, float)):
        if float(value) <= 0:
            return ""
        return pt_to_size_label(float(value))
    return ""
