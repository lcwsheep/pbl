"""
论文格式自动修改工具 — Streamlit 原型
"""

from __future__ import annotations

import copy
import importlib
import sys
from io import BytesIO
from typing import Optional

import streamlit as st
from docx import Document


def _reload_project_modules() -> None:
    """Streamlit 会缓存子模块；代码更新后强制重载以避免 AttributeError。"""
    for name in (
        "core.models",
        "config.font_sizes",
        "config.presets",
        "core.format_parser",
        "core.structure_parser",
        "core.format_applier",
        "core.document_loader",
        "core.ai_parser",
        "config.font_sizes",
    ):
        if name in sys.modules:
            importlib.reload(sys.modules[name])


_reload_project_modules()

from config.presets import (
    DEFAULT_PRESETS,
    PRESET_LABELS,
    PRESET_SPECS,
    get_preset_spec,
)
from config.font_sizes import (
    DEFAULT_FONT_SIZE_LABEL,
    FONT_SIZE_OPTIONS,
    normalize_size_widget_state,
    pt_to_size_label,
    size_label_to_pt,
)
from core.document_loader import load_document, save_document_to_bytes
from core.format_applier import apply_formats, build_format_map_from_ui
from core.format_parser import (
    BULK_FORMAT_EXAMPLE,
    FormatRuleFragment,
    apply_mapped_fragments,
    extract_format_fragments,
    format_spec_summary,
    parse_format_description,
)
from core.ai_parser import parse_bulk_with_ai, parse_single_with_ai
from core.models import ComponentType, FormatSpec
from core.structure_parser import (
    extract_paragraph_infos,
    parse_document_structure,
    rebuild_blocks_from_assignments,
)

st.set_page_config(
    page_title="论文格式自动修改工具",
    page_icon="📄",
    layout="wide",
)

COMPONENT_GROUPS: list[tuple[str, list[ComponentType]]] = [
    (
        "前置部分",
        [
            ComponentType.TITLE,
            ComponentType.ABSTRACT,
            ComponentType.ABSTRACT_CONTENT,
            ComponentType.KEYWORDS,
        ],
    ),
    (
        "正文",
        [ComponentType.BODY],
    ),
    (
        "章节标题",
        [
            ComponentType.CHAPTER,
            ComponentType.SECTION_L1,
            ComponentType.SECTION_L2,
        ],
    ),
    (
        "图表与公式",
        [
            ComponentType.TABLE_CAPTION,
            ComponentType.FIGURE_CAPTION,
            ComponentType.FORMULA,
        ],
    ),
    (
        "页眉页脚",
        [ComponentType.HEADER, ComponentType.PAGE_NUMBER],
    ),
]

COMPONENT_ORDER = [comp for _, comps in COMPONENT_GROUPS for comp in comps]

FONT_OPTIONS = ["宋体", "黑体", "楷体", "仿宋", "仿宋_GB2312", "微软雅黑", "Times New Roman"]
ALIGN_OPTIONS = ["left", "center", "right", "justify"]
ALIGN_LABELS = {
    "left": "左对齐",
    "center": "居中",
    "right": "右对齐",
    "justify": "两端对齐",
}


def init_session_state() -> None:
    defaults = {
        "doc": None,
        "filename": "",
        "source_type": "",
        "warnings": [],
        "blocks": [],
        "paragraph_infos": [],
        "format_specs": {},
        "preset_keys": {},
        "notices": [],
        "output_bytes": None,
        "bulk_format_fragments": [],
        "ai_api_key": "",
        "generate_toc": False,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value

    if not st.session_state.format_specs:
        for comp in COMPONENT_ORDER:
            preset = DEFAULT_PRESETS[comp]
            st.session_state.preset_keys[comp] = preset
            st.session_state.format_specs[comp] = get_preset_spec(comp, preset)
    else:
        for comp in COMPONENT_ORDER:
            if comp not in st.session_state.format_specs:
                preset = DEFAULT_PRESETS[comp]
                st.session_state.preset_keys[comp] = preset
                st.session_state.format_specs[comp] = get_preset_spec(comp, preset)
    # 目录组件不在分组中，单独初始化
    for comp in (ComponentType.TOC, ComponentType.TOC_PAGE):
        if comp not in st.session_state.format_specs:
            preset = DEFAULT_PRESETS[comp]
            st.session_state.preset_keys[comp] = preset
            st.session_state.format_specs[comp] = get_preset_spec(comp, preset)


def sync_spec_to_widget_state(comp: ComponentType, spec: FormatSpec) -> None:
    """Sync parsed FormatSpec into session state and widget keys."""
    st.session_state.preset_keys[comp] = "custom"
    st.session_state.format_specs[comp] = copy.deepcopy(spec)
    st.session_state[f"preset_{comp.value}"] = "custom"
    st.session_state[f"font_{comp.value}"] = (
        spec.font_name if spec.font_name in FONT_OPTIONS else ""
    )
    st.session_state[f"size_{comp.value}"] = (
        pt_to_size_label(spec.font_size_pt) if spec.font_size_pt > 0 else ""
    )
    st.session_state[f"font_ascii_{comp.value}"] = (
        spec.font_name_ascii
        if spec.font_name_ascii in FONT_OPTIONS
        else FONT_OPTIONS[6]
    )
    st.session_state[f"spacing_{comp.value}"] = (
        float(spec.line_spacing) if spec.line_spacing > 0 else 0.0
    )
    st.session_state[f"align_{comp.value}"] = (
        spec.alignment if spec.alignment in ALIGN_OPTIONS else "left"
    )
    st.session_state[f"spacing_rule_{comp.value}"] = (
        spec.line_spacing_rule if spec.line_spacing_rule in ("multiple", "exact") else ""
    )
    st.session_state[f"bold_{comp.value}"] = spec.bold
    st.session_state[f"italic_{comp.value}"] = spec.italic
    st.session_state[f"before_{comp.value}"] = float(spec.space_before_pt)
    st.session_state[f"after_{comp.value}"] = float(spec.space_after_pt)
    st.session_state[f"indent_{comp.value}"] = float(spec.first_line_indent_chars)
    if comp == ComponentType.HEADER:
        st.session_state[f"header_text_{comp.value}"] = spec.header_text


def render_bulk_format_parser() -> None:
    st.markdown("**一键粘贴格式描述**")
    st.caption(
        "粘贴格式说明后点击「AI 智能识别」，在预览区核对并手动映射到各组件，"
        "确认后再填入下方输入框。"
    )
    bulk_text = st.text_area(
        "总格式描述",
        height=180,
        key="bulk_format_text",
        placeholder=BULK_FORMAT_EXAMPLE,
    )
    c1, c2 = st.columns([1, 4])
    with c1:
        if st.button("AI 智能识别", type="primary", key="ai_identify_bulk"):
            api_key = _get_api_key()
            if not api_key:
                st.warning("请设置环境变量 DEEPSEEK_API_KEY")
            elif not bulk_text.strip():
                st.warning("请先粘贴格式描述文本。")
            else:
                with st.spinner("AI 正在解析格式描述..."):
                    try:
                        items = parse_bulk_with_ai(api_key, bulk_text)
                        fragments = _ai_items_to_fragments(items)
                        st.session_state.bulk_format_fragments = [f.to_dict() for f in fragments]
                        st.success(f"AI 已识别 {len(fragments)} 条规则")
                    except Exception as exc:
                        st.error(f"AI 解析失败: {exc}")
    with c2:
        if st.button("清空识别结果", key="clear_bulk_fragments"):
            st.session_state.bulk_format_fragments = []
            st.rerun()

    fragments = [
        FormatRuleFragment.from_dict(item)
        for item in st.session_state.get("bulk_format_fragments", [])
    ]
    if fragments:
        render_bulk_format_preview(fragments)


def render_bulk_format_preview(fragments: list[FormatRuleFragment]) -> None:
    st.divider()
    st.markdown("**识别预览与手动映射**")
    st.caption("为每条规则选择要应用的组件；选「不应用」则跳过该条。可修改后再点「确认填入」。")

    skip_value = "__skip__"
    component_options = [skip_value] + [c.value for c in ComponentType]
    component_labels = {skip_value: "不应用"}
    component_labels.update({c.value: c.label for c in ComponentType})

    mappings: dict[str, Optional[ComponentType]] = {}

    for fragment in fragments:
        default_comp = (
            fragment.suggested_component.value
            if fragment.suggested_component
            else skip_value
        )
        preview_text = fragment.description
        if fragment.label:
            preview_text = f"**{fragment.label}**：{fragment.description}"

        with st.container(border=True):
            col_text, col_map, col_preview = st.columns([3, 1.2, 2])
            with col_text:
                st.markdown(preview_text)
                if fragment.confidence > 0:
                    st.caption(
                        f"自动建议：{fragment.suggested_component.label if fragment.suggested_component else '无'}"
                        f"（置信度 {fragment.confidence:.0%}）"
                    )
            with col_map:
                selected = st.selectbox(
                    "应用到",
                    component_options,
                    index=component_options.index(default_comp)
                    if default_comp in component_options
                    else 0,
                    format_func=lambda v: component_labels[v],
                    key=f"bulk_map_{fragment.id}",
                    label_visibility="collapsed",
                )
                component = None if selected == skip_value else ComponentType(selected)
                mappings[fragment.id] = component
            with col_preview:
                if component:
                    preview_spec = parse_format_description(
                        fragment.description,
                        st.session_state.format_specs.get(component, FormatSpec()),
                    )
                    st.caption("解析预览：" + format_spec_summary(preview_spec))
                else:
                    st.caption("解析预览：—")

    if st.button("确认填入已映射规则", type="primary", key="apply_bulk_mappings"):
        active = {fid: comp for fid, comp in mappings.items() if comp is not None}
        if not active:
            st.warning("请至少为一条规则选择目标组件。")
            return

        specs, matched = apply_mapped_fragments(
            fragments,
            mappings,
            st.session_state.format_specs,
        )
        for comp in matched:
            sync_spec_to_widget_state(comp, specs[comp])

        labels = "、".join(comp.label for comp in matched)
        st.success(f"已填入 {len(matched)} 个组件：{labels}")
        st.session_state.bulk_format_fragments = []


def render_format_controls(comp: ComponentType) -> FormatSpec:
    st.markdown(f"**{comp.label}**")
    preset_key = st.selectbox(
        "预设格式",
        options=list(PRESET_LABELS.keys()),
        format_func=lambda k: PRESET_LABELS[k],
        key=f"preset_{comp.value}",
        index=list(PRESET_LABELS.keys()).index(
            st.session_state.preset_keys.get(comp, DEFAULT_PRESETS[comp])
        ),
    )
    st.session_state.preset_keys[comp] = preset_key

    if preset_key != "custom":
        spec = get_preset_spec(comp, preset_key)
    else:
        spec = copy.deepcopy(st.session_state.format_specs.get(comp, FormatSpec()))

    with st.expander("高级微调", expanded=preset_key == "custom"):
        c1, c2, c3 = st.columns(3)
        with c1:
            font_options = [""] + FONT_OPTIONS
            spec.font_name = st.selectbox(
                "中文字体",
                font_options,
                index=font_options.index(spec.font_name)
                if spec.font_name in font_options
                else 0,
                key=f"font_{comp.value}",
            )
            size_key = f"size_{comp.value}"
            if size_key in st.session_state:
                st.session_state[size_key] = normalize_size_widget_state(
                    st.session_state[size_key]
                )
            current_size = pt_to_size_label(spec.font_size_pt) if spec.font_size_pt > 0 else ""
            size_options = [""] + list(FONT_SIZE_OPTIONS)
            size_label = st.selectbox(
                "字号",
                size_options,
                index=size_options.index(current_size)
                if current_size in size_options
                else 0,
                key=size_key,
            )
            spec.font_size_pt = size_label_to_pt(size_label) if size_label else 0.0
        with c2:
            spec.font_name_ascii = st.selectbox(
                "西文字体",
                FONT_OPTIONS,
                index=FONT_OPTIONS.index(spec.font_name_ascii)
                if spec.font_name_ascii in FONT_OPTIONS
                else 6,
                key=f"font_ascii_{comp.value}",
            )
            spec.line_spacing = st.number_input(
                "行距 (倍数或固定磅值)",
                min_value=0.0,
                max_value=72.0,
                value=float(spec.line_spacing),
                step=0.1,
                key=f"spacing_{comp.value}",
            )
        with c3:
            spec.alignment = st.selectbox(
                "对齐",
                ALIGN_OPTIONS,
                format_func=lambda x: ALIGN_LABELS[x],
                index=ALIGN_OPTIONS.index(spec.alignment)
                if spec.alignment in ALIGN_OPTIONS
                else 0,
                key=f"align_{comp.value}",
            )
            spacing_rule_options = ["", "multiple", "exact"]
            spacing_rule_labels = {"": "不设置", "multiple": "倍数", "exact": "固定值(磅)"}
            spec.line_spacing_rule = st.selectbox(
                "行距规则",
                spacing_rule_options,
                format_func=lambda x: spacing_rule_labels[x],
                index=spacing_rule_options.index(spec.line_spacing_rule)
                if spec.line_spacing_rule in spacing_rule_options
                else 0,
                key=f"spacing_rule_{comp.value}",
            )

        c4, c5, c6 = st.columns(3)
        with c4:
            spec.bold = st.checkbox("加粗", value=spec.bold, key=f"bold_{comp.value}")
            spec.italic = st.checkbox("斜体", value=spec.italic, key=f"italic_{comp.value}")
        with c5:
            spec.space_before_pt = st.number_input(
                "段前 (pt)",
                min_value=0.0,
                max_value=72.0,
                value=float(spec.space_before_pt),
                key=f"before_{comp.value}",
            )
            spec.space_after_pt = st.number_input(
                "段后 (pt)",
                min_value=0.0,
                max_value=72.0,
                value=float(spec.space_after_pt),
                key=f"after_{comp.value}",
            )
        with c6:
            if comp in (ComponentType.ABSTRACT_CONTENT, ComponentType.BODY):
                spec.first_line_indent_chars = st.number_input(
                    "首行缩进 (字符)",
                    min_value=0.0,
                    max_value=10.0,
                    value=float(spec.first_line_indent_chars),
                    key=f"indent_{comp.value}",
                )
            else:
                spec.first_line_indent_chars = 0.0

        if comp == ComponentType.HEADER:
            spec.header_text = st.text_input(
                "页眉文字",
                value=spec.header_text,
                key=f"header_text_{comp.value}",
            )
        if comp == ComponentType.PAGE_NUMBER:
            st.caption("页码将写入页脚居中，打开 Word 后可能需要 F9 更新域。")

    st.session_state.format_specs[comp] = spec
    return spec


def render_toc_generation() -> None:
    """渲染生成目录模块：含开关、目录标题格式和目录页内容格式。"""
    st.markdown("#### 生成目录")
    toc_on = st.checkbox(
        "自动生成目录",
        value=st.session_state.generate_toc,
        key="generate_toc_checkbox",
        help="启用后，修改格式时会自动删除旧目录页并生成新目录。"
    )
    st.session_state.generate_toc = toc_on

    if toc_on:
        col1, col2 = st.columns(2)
        with col1:
            render_format_controls(ComponentType.TOC)
        with col2:
            render_format_controls(ComponentType.TOC_PAGE)
        st.caption(
            '目录标题格式用于控制「目录」二字；目录页内容格式用于控制目录条目行。'
        )


def render_format_group(group_name: str, components: list[ComponentType]) -> None:
    st.markdown(f"#### {group_name}")
    cols = st.columns(2)
    for i, comp in enumerate(components):
        with cols[i % 2]:
            render_format_controls(comp)
    st.markdown("")


def _get_api_key() -> str:
    import os
    return os.environ.get("DEEPSEEK_API_KEY", "")


def _ai_items_to_fragments(items: list[dict]) -> list[FormatRuleFragment]:
    import uuid
    from config.font_sizes import CHINESE_SIZE_TO_PT
    
    STANDARD_PTS = set(CHINESE_SIZE_TO_PT.values())
    
    # 按组件类型合并多条规则
    merged: dict[ComponentType, dict] = {}
    for item in items:
        comp_value = item.get("component", "")
        fmt = item.get("format", {})
        try:
            comp = ComponentType(comp_value)
        except ValueError:
            continue
        if comp not in merged:
            merged[comp] = {}
        merged[comp].update({k: v for k, v in fmt.items() if k in FormatSpec.__dataclass_fields__})

    # 后处理：修正 AI 可能的错误（把行距固定值误赋值给 font_size_pt）
    for comp, fmt in merged.items():
        font_size_pt = fmt.get("font_size_pt", 0)
        line_spacing = fmt.get("line_spacing", 0)
        line_spacing_rule = fmt.get("line_spacing_rule", "")
        
        # 如果 font_size_pt 是非标准值（如 20），且 line_spacing_rule 是 exact 且 line_spacing 等于 font_size_pt
        # 则说明 AI 把行距固定值误当成了字号，清空 font_size_pt
        if font_size_pt and font_size_pt not in STANDARD_PTS:
            if line_spacing_rule == "exact" and line_spacing == font_size_pt:
                fmt["font_size_pt"] = 0.0

    fragments = []
    for comp, fmt in merged.items():
        summary = format_spec_summary(FormatSpec(**fmt))
        fragments.append(
            FormatRuleFragment(
                id=str(uuid.uuid4())[:8],
                raw_line=comp.label,
                label=comp.label,
                description=summary,
                suggested_component=comp,
                confidence=0.95,
            )
        )
    return fragments


def render_structure_review() -> None:
    st.subheader("文档结构识别与校对")
    if not st.session_state.paragraph_infos:
        st.info("上传文档后将显示识别结果。")
        return

    infos = st.session_state.paragraph_infos
    type_options = [c.value for c in ComponentType]
    type_labels = {c.value: c.label for c in ComponentType}

    assignments: dict[int, str] = {}
    non_empty_infos = [
        info for info in infos
        if (info.text.strip() or info.has_image or info.has_math or info.is_table)
        and info.component_type != ComponentType.TOC_PAGE
    ]
    with st.expander("逐段校对（可修改识别类型）", expanded=True):
        table_count = sum(1 for i in infos if i.is_table)
        image_count = sum(1 for i in infos if i.has_image)
        extra = []
        if table_count:
            extra.append(f"{table_count} 个表格")
        if image_count:
            extra.append(f"{image_count} 个图片")
        extra_str = f"（{', '.join(extra)}）" if extra else ""
        st.caption(f"共 {len(non_empty_infos)} 个段落{extra_str}（总计 {len(infos)} 段）")
        show_limit = min(len(non_empty_infos), 80)
        for info in non_empty_infos[:show_limit]:
            cols = st.columns([1, 4, 2])
            default_type = ComponentType.BODY.value
            for block in st.session_state.blocks:
                if block.start_idx <= info.index <= block.end_idx:
                    default_type = block.component_type.value
                    break
            with cols[0]:
                st.text(f"#{info.index}")
            with cols[1]:
                prefix = ""
                if info.has_image:
                    prefix = "[图片] "
                elif info.has_math:
                    prefix = "[公式] "
                elif info.is_table:
                    prefix = "[表格] "
                preview = prefix + info.text[:76] + ("…" if len(info.text) > 76 else "")
                st.text(preview)
            with cols[2]:
                selected = st.selectbox(
                    "类型",
                    type_options,
                    index=type_options.index(default_type),
                    format_func=lambda v: type_labels[v],
                    key=f"para_type_{info.index}",
                    label_visibility="collapsed",
                )
                assignments[info.index] = selected
        if len(non_empty_infos) > show_limit:
            st.warning(f"仅显示前 {show_limit} 段；其余段落保持自动识别结果。")
            for info in non_empty_infos[show_limit:]:
                for block in st.session_state.blocks:
                    if block.start_idx <= info.index <= block.end_idx:
                        assignments[info.index] = block.component_type.value
                        break
                else:
                    assignments[info.index] = ComponentType.BODY.value
        # 空段保持原有识别类型
        for info in infos:
            if not info.text.strip() and info.index not in assignments:
                for block in st.session_state.blocks:
                    if block.start_idx <= info.index <= block.end_idx:
                        assignments[info.index] = block.component_type.value
                        break
                else:
                    assignments[info.index] = ComponentType.BODY.value

    if st.button("应用校对结果，更新结构"):
        st.session_state.blocks = rebuild_blocks_from_assignments(
            assignments, len(infos)
        )
        st.success("结构已更新")

    st.markdown("**当前结构区块**")
    for i, block in enumerate(st.session_state.blocks):
        st.write(
            f"{i + 1}. **{block.component_type.label}** "
            f"段 {block.start_idx}–{block.end_idx} "
            f"（来源: {block.source}，置信度: {block.confidence:.0%}）"
        )
        if block.text_preview:
            st.caption(block.text_preview)


def main() -> None:
    init_session_state()

    st.title("📄 论文格式自动修改工具")
    st.markdown(
        "上传 Word 论文，为各内容组件设定格式，系统自动识别结构并批量修改，"
        "生成可下载的新 `.docx` 文件。"
    )

    uploaded = st.file_uploader(
        "上传论文（.docx）",
        type=["docx"],
    )

    if uploaded is not None:
        file_key = f"{uploaded.name}_{uploaded.size}"
        if st.session_state.get("uploaded_file_key") != file_key:
            try:
                doc, source_type, warnings = load_document(
                    uploaded.getvalue(), uploaded.name
                )
                st.session_state.doc = doc
                st.session_state.filename = uploaded.name
                st.session_state.source_type = source_type
                st.session_state.warnings = warnings
                st.session_state.paragraph_infos = extract_paragraph_infos(doc)
                st.session_state.blocks = parse_document_structure(doc)
                st.session_state.output_bytes = None
                st.session_state.notices = []
                st.session_state.uploaded_file_key = file_key
            except Exception as exc:
                st.error(f"文档加载失败: {exc}")

    for warning in st.session_state.warnings:
        st.warning(warning)

    tab_structure, tab_format, tab_export = st.tabs(
        ["结构识别", "格式设置", "生成与下载"]
    )

    with tab_structure:
        render_structure_review()

    with tab_format:
        st.subheader("各组件格式设置")
        st.caption("选择预设格式，或展开高级面板微调 / 粘贴格式描述自动解析。")
        render_bulk_format_parser()
        st.divider()
        render_toc_generation()
        st.divider()
        for group_name, components in COMPONENT_GROUPS:
            render_format_group(group_name, components)

    with tab_export:
        st.subheader("生成修改后的文档")
        if st.session_state.doc is None:
            st.info("请先上传文档。")
        else:
            if st.button("应用格式并生成文档", type="primary"):
                try:
                    doc_copy = Document(BytesIO(save_document_to_bytes(st.session_state.doc)))
                    format_map = build_format_map_from_ui(st.session_state.format_specs)
                    notices = apply_formats(
                        doc_copy,
                        st.session_state.blocks,
                        format_map,
                        infos=st.session_state.paragraph_infos,
                        generate_toc=st.session_state.generate_toc,
                    )
                    st.session_state.output_bytes = save_document_to_bytes(doc_copy)
                    st.session_state.notices = notices
                    st.success("文档已生成，可点击下方按钮下载。")
                except Exception as exc:
                    st.error(f"格式应用失败: {exc}")

            for notice in st.session_state.notices:
                st.info(notice)

            if st.session_state.output_bytes:
                base_name = st.session_state.filename.rsplit(".", 1)[0]
                st.download_button(
                    label="下载修改后的 Word 文档",
                    data=st.session_state.output_bytes,
                    file_name=f"{base_name}_formatted.docx",
                    mime="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                )


if __name__ == "__main__":
    main()
