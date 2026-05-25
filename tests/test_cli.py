from __future__ import annotations

import json
import shutil
from pathlib import Path

from wordtransfer.cli import main


ROOT = Path(__file__).resolve().parents[1]
TEST_INPUT = ROOT / "test_input"
TEST_OUTPUT = ROOT / "test_output"


def test_single_conversion_outputs_markdown_and_token_report() -> None:
    _clean_test_output()

    assert main(["--input-dir", str(TEST_INPUT), "--output-dir", str(TEST_OUTPUT)]) == 0

    markdown = (TEST_OUTPUT / "rules_a.md").read_text(encoding="utf-8")
    assert "# 一级标题" in markdown
    assert "## 二级标题" in markdown
    assert "### 三级标题" in markdown
    assert "#### 四级标题" in markdown
    assert "**五级标题**" in markdown
    assert "**六级标题**" in markdown
    assert "普通段落含 **加粗** 和 *斜体* 以及 ***粗斜体*** 还有 ~~删除线~~ 与 颜色字体忽略" in markdown
    assert "- 无序一级\n  - 无序二级\n1. 有序一级\n  1. 有序二级" in markdown

    report = json.loads((TEST_OUTPUT / "token_report.json").read_text(encoding="utf-8"))
    assert report["mode"] == "single"
    assert len(report["files"]) == 2
    _assert_token_payload(report["files"][0]["tokens"])


def test_merge_conversion_shifts_headings_and_counts_total_tokens() -> None:
    _clean_test_output()

    assert (
        main(
            [
                "--input-dir",
                str(TEST_INPUT),
                "--output-dir",
                str(TEST_OUTPUT),
                "--merge",
                "--merge-name",
                "combined.md",
            ]
        )
        == 0
    )

    markdown = (TEST_OUTPUT / "combined.md").read_text(encoding="utf-8")
    assert "# rules_a.docx" in markdown
    assert "## 一级标题" in markdown
    assert "### 二级标题" in markdown
    assert "#### 三级标题" in markdown
    assert "**四级标题**" in markdown
    assert "# rules_b.docx" in markdown
    assert "## 第二文件一级" in markdown

    report = json.loads((TEST_OUTPUT / "token_report.json").read_text(encoding="utf-8"))
    assert report["mode"] == "merge"
    assert report["output"].endswith("combined.md")
    _assert_token_payload(report["tokens"])


def _assert_token_payload(tokens: dict[str, dict[str, object]]) -> None:
    assert set(tokens) == {"openai", "anthropic", "gemini", "deepseek"}
    assert tokens["openai"]["estimated"] is False
    assert tokens["deepseek"]["estimated"] is False
    assert tokens["anthropic"]["estimated"] is True
    assert tokens["gemini"]["estimated"] is True
    for payload in tokens.values():
        assert isinstance(payload["tokens"], int)
        assert payload["tokens"] > 0
        assert isinstance(payload["model"], str)
        assert isinstance(payload["encoding"], str)


def _clean_test_output() -> None:
    TEST_OUTPUT.mkdir(exist_ok=True)
    for path in TEST_OUTPUT.iterdir():
        if path.name == ".gitkeep":
            continue
        if path.is_dir():
            shutil.rmtree(path)
        else:
            path.unlink()
