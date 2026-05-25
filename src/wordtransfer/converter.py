from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Literal
from zipfile import BadZipFile

from docx import Document
from docx.opc.exceptions import PackageNotFoundError
from docx.oxml.ns import qn
from docx.text.paragraph import Paragraph


ListKind = Literal["bullet", "number"]


@dataclass(frozen=True)
class ListInfo:
    kind: ListKind
    level: int


@dataclass(frozen=True)
class MarkdownBlock:
    text: str
    is_list_item: bool = False


class DocxConversionError(Exception):
    """Raised when a DOCX file cannot be opened as a valid Word package."""


HEADING_STYLE_RE = re.compile(r"^(?:heading|标题)\s*(\d+)$", re.IGNORECASE)
HEADING_ID_RE = re.compile(r"^Heading(\d+)$", re.IGNORECASE)
LIST_LEVEL_RE = re.compile(r"(\d+)\s*$")


def convert_docx_to_markdown(path: Path | str, heading_shift: int = 0) -> str:
    """Convert a DOCX file into Markdown text."""
    docx_path = Path(path)
    try:
        document = Document(str(docx_path.resolve(strict=False)))
    except (PackageNotFoundError, BadZipFile, OSError) as exc:
        raise DocxConversionError(_read_error_message(docx_path, exc)) from exc

    blocks: list[MarkdownBlock] = []

    for paragraph in document.paragraphs:
        block = _convert_paragraph(paragraph, heading_shift)
        if block is not None:
            blocks.append(block)

    return _assemble_blocks(blocks)


def _read_error_message(path: Path, exc: BaseException) -> str:
    if not path.exists():
        reason = "file does not exist"
    elif path.stat().st_size == 0:
        reason = "file is empty"
    else:
        reason = f"file is not a readable DOCX package ({exc})"
    return f"Cannot read DOCX '{path}': {reason}"


def _convert_paragraph(paragraph: Paragraph, heading_shift: int) -> MarkdownBlock | None:
    inline_text = _paragraph_inline_markdown(paragraph).strip()
    plain_text = paragraph.text.strip()
    if not plain_text:
        return None

    heading_level = _heading_level(paragraph)
    if heading_level is not None:
        shifted_level = heading_level + heading_shift
        if shifted_level <= 4:
            return MarkdownBlock(f"{'#' * shifted_level} {plain_text}")
        return MarkdownBlock(f"**{plain_text}**")

    list_info = _list_info(paragraph)
    if list_info is not None:
        marker = "-" if list_info.kind == "bullet" else "1."
        indent = "  " * list_info.level
        return MarkdownBlock(f"{indent}{marker} {inline_text}", is_list_item=True)

    return MarkdownBlock(inline_text)


def _paragraph_inline_markdown(paragraph: Paragraph) -> str:
    if not paragraph.runs:
        return paragraph.text

    return "".join(_format_run(run.text, run.bold, run.italic, run.font.strike) for run in paragraph.runs)


def _format_run(text: str, bold: bool | None, italic: bool | None, strike: bool | None) -> str:
    if not text:
        return ""

    if not (bold or italic or strike):
        return text

    leading_match = re.match(r"^\s*", text)
    trailing_match = re.search(r"\s*$", text)
    leading = leading_match.group(0) if leading_match else ""
    trailing = trailing_match.group(0) if trailing_match else ""
    body = text[len(leading) : len(text) - len(trailing) if trailing else len(text)]
    if not body:
        return text

    if bold and italic:
        body = f"***{body}***"
    elif bold:
        body = f"**{body}**"
    elif italic:
        body = f"*{body}*"

    if strike:
        body = f"~~{body}~~"

    return f"{leading}{body}{trailing}"


def _heading_level(paragraph: Paragraph) -> int | None:
    style = paragraph.style
    if style is None:
        return None

    style_name = style.name or ""
    style_id = style.style_id or ""

    name_match = HEADING_STYLE_RE.match(style_name.strip())
    if name_match:
        return int(name_match.group(1))

    id_match = HEADING_ID_RE.match(style_id.strip())
    if id_match:
        return int(id_match.group(1))

    return None


def _list_info(paragraph: Paragraph) -> ListInfo | None:
    num_pr = _paragraph_num_pr(paragraph)
    if num_pr is not None:
        ilvl = _num_pr_int(num_pr, "w:ilvl")
        num_id = _num_pr_int(num_pr, "w:numId")
        if num_id is not None:
            level = ilvl if ilvl is not None else _style_list_level(_style_name(paragraph))
            kind = _numbering_kind(paragraph, num_id, level)
            if kind is not None:
                return ListInfo(kind=kind, level=max(level, 0))

    return _list_info_from_style(paragraph)


def _paragraph_num_pr(paragraph: Paragraph):
    p_pr = paragraph._p.pPr
    if p_pr is not None:
        num_pr = p_pr.find(qn("w:numPr"))
        if num_pr is not None:
            return num_pr

    style = paragraph.style
    if style is not None and style.element.pPr is not None:
        return style.element.pPr.find(qn("w:numPr"))

    return None


def _num_pr_int(num_pr, tag_name: str) -> int | None:
    element = num_pr.find(qn(tag_name))
    if element is None:
        return None

    value = element.get(qn("w:val"))
    if value is None:
        return None

    try:
        return int(value)
    except ValueError:
        return None


def _numbering_kind(paragraph: Paragraph, num_id: int, ilvl: int) -> ListKind | None:
    numbering = paragraph.part.numbering_part.element
    abstract_num_id = None

    for num in numbering.findall(qn("w:num")):
        if num.get(qn("w:numId")) == str(num_id):
            abstract_num_id_el = num.find(qn("w:abstractNumId"))
            if abstract_num_id_el is not None:
                abstract_num_id = abstract_num_id_el.get(qn("w:val"))
            break

    if abstract_num_id is None:
        return None

    for abstract_num in numbering.findall(qn("w:abstractNum")):
        if abstract_num.get(qn("w:abstractNumId")) != abstract_num_id:
            continue

        level_elements = list(abstract_num.findall(qn("w:lvl")))
        selected_level = None
        for level_element in level_elements:
            if level_element.get(qn("w:ilvl")) == str(ilvl):
                selected_level = level_element
                break

        if selected_level is None and level_elements:
            selected_level = level_elements[0]

        if selected_level is None:
            return None

        num_fmt = selected_level.find(qn("w:numFmt"))
        if num_fmt is None:
            return None

        fmt = num_fmt.get(qn("w:val"))
        if fmt == "bullet":
            return "bullet"
        return "number"

    return None


def _list_info_from_style(paragraph: Paragraph) -> ListInfo | None:
    style = paragraph.style
    if style is None:
        return None

    style_name = (style.name or "").strip().lower()
    style_id = (style.style_id or "").strip().lower()
    style_text = f"{style_name} {style_id}"

    if "bullet" in style_text or "项目符号" in style_text:
        return ListInfo("bullet", _style_list_level(style_name or style_id))

    if "number" in style_text or "编号" in style_text:
        return ListInfo("number", _style_list_level(style_name or style_id))

    return None


def _style_list_level(style_name: str) -> int:
    match = LIST_LEVEL_RE.search(style_name)
    if match is None:
        return 0
    return max(int(match.group(1)) - 1, 0)


def _style_name(paragraph: Paragraph) -> str:
    style = paragraph.style
    if style is None:
        return ""
    return style.name or style.style_id or ""


def _assemble_blocks(blocks: list[MarkdownBlock]) -> str:
    lines: list[str] = []
    previous_was_list = False

    for block in blocks:
        if lines and not (previous_was_list and block.is_list_item):
            lines.append("")
        lines.append(block.text)
        previous_was_list = block.is_list_item

    return "\n".join(lines).rstrip() + ("\n" if lines else "")
