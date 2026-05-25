from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Sequence

from wordtransfer.converter import convert_docx_to_markdown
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

    docx_files = _find_docx_files(input_dir)
    if args.merge:
        _convert_merge(docx_files, output_dir, args.merge_name)
    else:
        _convert_single(docx_files, output_dir)

    return 0


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Batch convert DOCX files to Markdown.")
    parser.add_argument("--input-dir", default=str(DEFAULT_INPUT_DIR), help="Directory containing .docx files.")
    parser.add_argument("--output-dir", default=str(DEFAULT_OUTPUT_DIR), help="Directory for Markdown output.")
    parser.add_argument("--merge", action="store_true", help="Merge all DOCX files into one Markdown file.")
    parser.add_argument("--merge-name", default=DEFAULT_MERGE_NAME, help="Merged Markdown file name.")
    return parser


def _find_docx_files(input_dir: Path) -> list[Path]:
    if not input_dir.exists():
        return []
    return sorted(path for path in input_dir.glob("*.docx") if path.is_file() and not path.name.startswith("~$"))


def _convert_single(docx_files: list[Path], output_dir: Path) -> None:
    report: dict[str, object] = {"mode": "single", "files": []}
    file_reports: list[dict[str, object]] = []

    for docx_file in docx_files:
        markdown = convert_docx_to_markdown(docx_file)
        output_path = output_dir / f"{docx_file.stem}.md"
        output_path.write_text(markdown, encoding="utf-8")
        file_reports.append(
            {
                "source": str(docx_file),
                "output": str(output_path),
                "tokens": count_all_tokens(markdown),
            }
        )

    report["files"] = file_reports
    _write_token_report(output_dir, report)


def _convert_merge(docx_files: list[Path], output_dir: Path, merge_name: str) -> None:
    sections: list[str] = []
    for docx_file in docx_files:
        markdown = convert_docx_to_markdown(docx_file, heading_shift=1).strip()
        section = f"# {docx_file.name}"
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
            "files": [str(path) for path in docx_files],
            "output": str(output_path),
            "tokens": count_all_tokens(merged_markdown),
        },
    )


def _write_token_report(output_dir: Path, report: dict[str, object]) -> None:
    report_path = output_dir / TOKEN_REPORT_NAME
    report_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    raise SystemExit(main())
