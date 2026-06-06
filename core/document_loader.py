from __future__ import annotations

import io
import os
import re
import tempfile
from pathlib import Path
from typing import BinaryIO, Tuple

from docx import Document


def load_document(
    file_bytes: bytes,
    filename: str,
) -> Tuple[Document, str, list[str]]:
    """
    Load uploaded file as python-docx Document.

    Returns:
        document, source_type ('docx'|'pdf'), warnings
    """
    suffix = Path(filename).suffix.lower()
    warnings: list[str] = []

    if suffix == ".docx":
        doc = Document(io.BytesIO(file_bytes))
        return doc, "docx", warnings

    if suffix == ".pdf":
        try:
            from pdf2docx import Converter
        except ImportError as exc:
            raise RuntimeError("PDF 处理需要安装 pdf2docx 库") from exc

        warnings.append(
            "PDF 已转换为 Word 格式处理，复杂排版（公式、表格、特殊符号）可能需要手动二次调整。"
        )
        with tempfile.NamedTemporaryFile(suffix=".pdf", delete=False) as pdf_tmp:
            pdf_tmp.write(file_bytes)
            pdf_path = pdf_tmp.name

        docx_path = pdf_path.replace(".pdf", ".docx")
        try:
            cv = Converter(pdf_path)
            cv.convert(docx_path)
            cv.close()
            doc = Document(docx_path)
        finally:
            for path in (pdf_path, docx_path):
                if os.path.exists(path):
                    os.remove(path)
        return doc, "pdf", warnings

    raise ValueError(f"不支持的文件格式: {suffix}，请上传 .docx 或 .pdf 文件")


def save_document_to_bytes(doc: Document) -> bytes:
    buffer = io.BytesIO()
    doc.save(buffer)
    buffer.seek(0)
    return buffer.read()
