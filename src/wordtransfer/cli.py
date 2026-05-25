from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from typing import Sequence

from wordtransfer.converter import DocxConversionError, convert_docx_to_markdown
from wordtransfer.tokens import count_all_tokens


DEFAULT_INPUT_DIR = Path("input")
DEFAULT_OUTPUT_DIR = Path("output")
DEFAULT_MERGE_NAME = "merged.md"
TOKEN_REPORT_NAME = "token_report.json"


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    input_dir = Path(args.input_dir)
    output_dir = Path(args.output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    docx_files = _find_docx_files(input_dir, recursive=args.recursive)
    if args.merge:
        _convert_merge(docx_files, input_dir, output_dir, args.merge_name, recursive=args.recursive)
    else:
        _convert_single(docx_files, input_dir, output_dir, recursive=args.recursive)

    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Batch convert DOCX files to Markdown.")
    parser.add_argument("--input-dir", default=str(DEFAULT_INPUT_DIR), help="Directory containing .docx files.")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR), help="Directory for Markdown output.")
    parser.add_argument("--merge", action="store_true", help="Merge all DOCX files into one Markdown file.")
    parser.add_argument("--merge-name", default=DEFAULT_MERGE_NAME, help="Merged Markdown file name.")
    parser.add_argument("--recursive", action="store_true", help="Recursively convert DOCX files under input-dir.")
    return parser


def _find_docx_files(input_dir: Path, recursive: bool = False) -> list[Path]:
    if not input_dir.exists():
        return []
    pattern = "**/*.docx" if recursive else "*.docx"
    return sorted(
        (path for path in input_dir.glob(pattern) if path.is_file() and not path.name.startswith("~$")),
        key=lambda path: _relative_markdown_path(path, input_dir).lower(),
    )


def _convert_single(docx_files: list[Path], input_dir: Path, output_dir: Path, recursive: bool = False) -> None:
    report: dict[str, object] = {"mode": "single", "recursive": recursive, "files": []}
    file_reports: list[dict[str, object]] = []
    errors: list[dict[str, str]] = []

    for docx_file in docx_files:
        try:
            markdown = convert_docx_to_markdown(docx_file)
        except DocxConversionError as exc:
            _record_conversion_error(errors, docx_file, exc)
            continue

        output_path = _single_output_path(docx_file, input_dir, output_dir, preserve_dirs=recursive)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        output_path.write_text(markdown, encoding="utf-8")
        file_reports.append(
            {
                "source": str(docx_file),
                "output": str(output_path),
                "tokens": count_all_tokens(markdown),
            }
        )

    report["files"] = file_reports
    report["errors"] = errors
    _write_token_report(output_dir, report)


def _convert_merge(
    docx_files: list[Path], input_dir: Path, output_dir: Path, merge_name: str, recursive: bool = False
) -> None:
    sections: list[str] = []
    converted_files: list[Path] = []
    errors: list[dict[str, str]] = []
    for docx_file in docx_files:
        try:
            markdown = convert_docx_to_markdown(docx_file, heading_shift=1).strip()
        except DocxConversionError as exc:
            _record_conversion_error(errors, docx_file, exc)
            continue

        converted_files.append(docx_file)
        title = _relative_markdown_path(docx_file, input_dir) if recursive else docx_file.name
        section = f"# {title}"
        if markdown:
            section = f"{section}\n\n{markdown}"
        sections.append(section)

    merged_markdown = "\n\n".join(sections).rstrip() + ("\n" if sections else "")
    output_path = output_dir / merge_name
    output_path.write_text(merged_markdown, encoding="utf-8")
    _write_token_report(
        output_dir,
        {
            "mode": "merge",
            "recursive": recursive,
            "files": [str(path) for path in converted_files],
            "errors": errors,
            "output": str(output_path),
            "tokens": count_all_tokens(merged_markdown),
        },
    )


def _write_token_report(output_dir: Path, report: dict[str, object]) -> None:
    report_path = output_dir / TOKEN_REPORT_NAME
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def _record_conversion_error(errors: list[dict[str, str]], docx_file: Path, exc: DocxConversionError) -> None:
    message = str(exc)
    errors.append({"source": str(docx_file), "error": message})
    print(f"Warning: {message}", file=sys.stderr)


def _single_output_path(docx_file: Path, input_dir: Path, output_dir: Path, preserve_dirs: bool) -> Path:
    if preserve_dirs:
        return output_dir / docx_file.relative_to(input_dir).with_suffix(".md")
    return output_dir / f"{docx_file.stem}.md"


def _relative_markdown_path(path: Path, input_dir: Path) -> str:
    return path.relative_to(input_dir).as_posix()


if __name__ == "__main__":
    raise SystemExit(main())
