"""Tests for mdify_mcp.server — tool functions (no live Ollama needed)."""

from __future__ import annotations

import pytest
from pathlib import Path
from unittest.mock import patch, MagicMock

from mdify_mcp.server import (
    convert,
    batch_convert,
    read_markdown,
    check_ollama,
    pull_ollama_model,
    list_pdfs,
    list_markdowns,
)


# ── convert ─────────────────────────────────────────────────────────────


class TestConvert:
    def test_missing_file(self, tmp_path: Path):
        result = convert(str(tmp_path / "nope.pdf"))
        assert "not found" in result.lower() or "error" in result.lower()

    def test_non_pdf_file(self, tmp_path: Path):
        txt = tmp_path / "doc.txt"
        txt.touch()
        result = convert(str(txt))
        assert "not a pdf" in result.lower() or "error" in result.lower()

    def test_successful_conversion(self, tmp_path: Path):
        pdf = tmp_path / "test.pdf"
        pdf.touch()
        out_dir = tmp_path / "out"

        with patch("mdify_mcp.server.convert_pdf") as mock_convert:
            mock_convert.return_value = (
                out_dir / "test.md",
                True,
                "1,234 chars, 2/2 pages",
            )
            result = convert(str(pdf), str(out_dir))
            assert "OK" in result
            assert "1,234 chars" in result

    def test_failed_conversion(self, tmp_path: Path):
        pdf = tmp_path / "test.pdf"
        pdf.touch()
        out_dir = tmp_path / "out"

        with patch("mdify_mcp.server.convert_pdf") as mock_convert:
            mock_convert.return_value = (
                out_dir / "test.md",
                False,
                "no pages extracted",
            )
            result = convert(str(pdf), str(out_dir))
            assert "FAIL" in result


# ── batch_convert ───────────────────────────────────────────────────────


class TestBatchConvert:
    def test_not_a_directory(self, tmp_path: Path):
        result = batch_convert(str(tmp_path / "nope"))
        assert "not a directory" in result.lower() or "error" in result.lower()

    def test_no_pdfs(self, tmp_path: Path):
        result = batch_convert(str(tmp_path))
        assert "no pdf" in result.lower()

    def test_batch_success(self, tmp_path: Path):
        (tmp_path / "a.pdf").touch()
        (tmp_path / "b.pdf").touch()
        out_dir = tmp_path / "out"

        with patch("mdify_mcp.server.convert_pdf") as mock_convert:
            mock_convert.side_effect = [
                (out_dir / "a.md", True, "100 chars, 1/1 pages"),
                (out_dir / "b.md", True, "200 chars, 2/2 pages"),
            ]
            result = batch_convert(str(tmp_path), str(out_dir))
            assert "2/2" in result
            assert "0 failed" in result


# ── read_markdown ───────────────────────────────────────────────────────


class TestReadMarkdown:
    def test_read_existing(self, tmp_path: Path):
        md = tmp_path / "doc.md"
        md.write_text("# Hello\nWorld", encoding="utf-8")
        result = read_markdown(str(md))
        assert result == "# Hello\nWorld"

    def test_missing_file(self, tmp_path: Path):
        result = read_markdown(str(tmp_path / "nope.md"))
        assert "not found" in result.lower() or "error" in result.lower()

    def test_non_md_file(self, tmp_path: Path):
        txt = tmp_path / "doc.txt"
        txt.touch()
        result = read_markdown(str(txt))
        assert "not a markdown" in result.lower() or "error" in result.lower()


# ── check_ollama ────────────────────────────────────────────────────────


class TestCheckOllama:
    def test_not_installed(self):
        with patch("mdify_mcp.server.find_ollama", return_value=None):
            result = check_ollama()
            assert "not installed" in result.lower()

    def test_installed_model_available(self):
        with patch("mdify_mcp.server.find_ollama", return_value="/usr/bin/ollama"):
            with patch("subprocess.run") as mock_run:
                mock_run.return_value = MagicMock(
                    returncode=0, stdout="qwen2.5vl:3b\tother stuff"
                )
                result = check_ollama("qwen2.5vl:3b")
                assert "available" in result.lower()

    def test_installed_model_missing(self):
        with patch("mdify_mcp.server.find_ollama", return_value="/usr/bin/ollama"):
            with patch("subprocess.run") as mock_run:
                mock_run.return_value = MagicMock(
                    returncode=0, stdout="some-other-model"
                )
                result = check_ollama("qwen2.5vl:7b")
                assert "not pulled" in result.lower() or "not" in result.lower()


# ── pull_ollama_model ───────────────────────────────────────────────────


class TestPullOllamaModel:
    def test_not_installed(self):
        with patch("mdify_mcp.server.find_ollama", return_value=None):
            result = pull_ollama_model()
            assert "not installed" in result.lower()

    def test_successful_pull(self):
        with patch("mdify_mcp.server.find_ollama", return_value="/usr/bin/ollama"):
            with patch("mdify_mcp.server.pull_model") as mock_pull:
                result = pull_ollama_model("qwen2.5vl:3b")
                assert "ready" in result.lower()
                mock_pull.assert_called_once_with("/usr/bin/ollama", "qwen2.5vl:3b")


# ── list_pdfs / list_markdowns ──────────────────────────────────────────


class TestListPdfs:
    def test_lists_pdfs(self, tmp_path: Path):
        (tmp_path / "a.pdf").touch()
        (tmp_path / "b.pdf").touch()
        (tmp_path / "c.txt").touch()
        result = list_pdfs(str(tmp_path))
        assert "a.pdf" in result
        assert "b.pdf" in result
        assert "c.txt" not in result

    def test_no_pdfs(self, tmp_path: Path):
        result = list_pdfs(str(tmp_path))
        assert "no pdf" in result.lower()

    def test_not_a_dir(self, tmp_path: Path):
        result = list_pdfs(str(tmp_path / "nope"))
        assert "not a directory" in result.lower() or "error" in result.lower()


class TestListMarkdowns:
    def test_lists_markdowns(self, tmp_path: Path):
        (tmp_path / "a.md").touch()
        (tmp_path / "b.md").touch()
        (tmp_path / "c.txt").touch()
        result = list_markdowns(str(tmp_path))
        assert "a.md" in result
        assert "b.md" in result
        assert "c.txt" not in result

    def test_no_markdowns(self, tmp_path: Path):
        result = list_markdowns(str(tmp_path))
        assert "no markdown" in result.lower()
