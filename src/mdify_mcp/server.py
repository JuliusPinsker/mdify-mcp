"""mdify-mcp — MCP server exposing PDF→Markdown conversion to LLMs.

This server wraps the ``mdify`` library so that any MCP-compatible client
(Claude Desktop, Cursor, VS Code Copilot, etc.) can convert PDFs to
Markdown on the fly using local Ollama vision models.
"""

from __future__ import annotations

import os
from pathlib import Path

from fastmcp import FastMCP

from mdify.converter import convert_pdf
from mdify.ollama import find_ollama, pull_model

# ── Server setup ────────────────────────────────────────────────────────
DEFAULT_MODEL = os.getenv("MDIFY_MODEL", "qwen2.5vl:3b")
DEFAULT_DPI = int(os.getenv("MDIFY_DPI", "200"))
DEFAULT_OLLAMA_URL = os.getenv(
    "MDIFY_OLLAMA_URL", "http://localhost:11434/v1/chat/completions"
)

mcp = FastMCP(
    name="mdify",
    instructions=(
        "This server converts PDF documents to Markdown using a local "
        "Ollama vision-language model (Qwen2.5-VL). Use the provided tools "
        "to convert single files, batch-convert directories, or check "
        "whether the Ollama backend is ready."
    ),
)


# ── Tools ───────────────────────────────────────────────────────────────


@mcp.tool
def convert(
    input_path: str,
    output_dir: str | None = None,
    model: str = DEFAULT_MODEL,
    dpi: int = DEFAULT_DPI,
    ollama_url: str = DEFAULT_OLLAMA_URL,
    overwrite: bool = False,
) -> str:
    """Convert a PDF file to Markdown using a local Ollama vision model.

    The PDF is rendered page-by-page, each page image is sent to the
    vision model for OCR, and the resulting Markdown is written to disk.

    Args:
        input_path: Absolute path to a PDF file.
        output_dir: Directory for the output .md file. Defaults to the
                    same directory as the input PDF.
        model: Ollama model tag (default: qwen2.5vl:3b).
        dpi: Render resolution in DPI (default: 200).
        ollama_url: Ollama OpenAI-compatible chat/completions endpoint.
        overwrite: If True, overwrite existing markdown files.

    Returns:
        A status message with the output path and conversion details.
    """
    pdf = Path(input_path).resolve()
    if not pdf.exists():
        return f"Error: file not found: {pdf}"
    if not pdf.suffix.lower() == ".pdf":
        return f"Error: not a PDF file: {pdf}"

    out = Path(output_dir).resolve() if output_dir else pdf.parent
    out.mkdir(parents=True, exist_ok=True)

    out_path, ok, msg = convert_pdf(
        pdf,
        out,
        ollama_url=ollama_url,
        model=model,
        dpi=dpi,
        overwrite=overwrite,
    )

    if ok:
        return f"OK: {out_path} ({msg})"
    return f"FAIL: {out_path} — {msg}"


@mcp.tool
def batch_convert(
    input_dir: str,
    output_dir: str | None = None,
    model: str = DEFAULT_MODEL,
    dpi: int = DEFAULT_DPI,
    ollama_url: str = DEFAULT_OLLAMA_URL,
    overwrite: bool = False,
) -> str:
    """Convert all PDF files in a directory to Markdown.

    Each PDF is converted independently. Results are returned as a
    summary of successes and failures.

    Args:
        input_dir: Directory containing PDF files.
        output_dir: Directory for output .md files. Defaults to the
                    same as input_dir.
        model: Ollama model tag (default: qwen2.5vl:3b).
        dpi: Render resolution in DPI (default: 200).
        ollama_url: Ollama OpenAI-compatible chat/completions endpoint.
        overwrite: If True, overwrite existing markdown files.

    Returns:
        Summary of conversion results for all PDFs found.
    """
    src = Path(input_dir).resolve()
    if not src.is_dir():
        return f"Error: not a directory: {src}"

    pdfs = sorted(src.glob("**/*.pdf"))
    if not pdfs:
        return f"No PDF files found in {src}"

    out = Path(output_dir).resolve() if output_dir else src
    out.mkdir(parents=True, exist_ok=True)

    results: list[str] = []
    succeeded = 0
    failed = 0

    for pdf in pdfs:
        out_path, ok, msg = convert_pdf(
            pdf,
            out,
            ollama_url=ollama_url,
            model=model,
            dpi=dpi,
            overwrite=overwrite,
        )
        if ok:
            succeeded += 1
            results.append(f"  OK   {out_path.name}: {msg}")
        else:
            failed += 1
            results.append(f"  FAIL {out_path.name}: {msg}")

    summary = (
        f"Converted {succeeded}/{len(pdfs)} PDFs "
        f"({failed} failed)\n" + "\n".join(results)
    )
    return summary


@mcp.tool
def read_markdown(file_path: str) -> str:
    """Read and return the contents of a Markdown file.

    Useful for inspecting the output of a previous conversion.

    Args:
        file_path: Absolute path to a .md file.

    Returns:
        The full text content of the Markdown file.
    """
    p = Path(file_path).resolve()
    if not p.exists():
        return f"Error: file not found: {p}"
    if not p.suffix.lower() == ".md":
        return f"Error: not a Markdown file: {p}"
    return p.read_text(encoding="utf-8")


@mcp.tool
def check_ollama(model: str = DEFAULT_MODEL) -> str:
    """Check whether Ollama is installed and the requested model is available.

    Args:
        model: Ollama model tag to check for (default: qwen2.5vl:3b).

    Returns:
        Status message about Ollama installation and model availability.
    """
    import subprocess

    ollama_bin = find_ollama()
    if ollama_bin is None:
        return (
            "Ollama is NOT installed. "
            "Install it from https://ollama.com before using mdify."
        )

    # Check if server is reachable
    try:
        result = subprocess.run(
            [ollama_bin, "list"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode != 0:
            return (
                f"Ollama is installed at {ollama_bin} but the server is not "
                "running. Start it with: ollama serve"
            )
        model_available = model in result.stdout
    except Exception as exc:
        return f"Ollama is installed at {ollama_bin} but check failed: {exc}"

    if model_available:
        return f"Ollama is running at {ollama_bin}. Model '{model}' is available."
    return (
        f"Ollama is running at {ollama_bin} but model '{model}' is not "
        f"pulled yet. Pull it with: ollama pull {model}"
    )


@mcp.tool
def pull_ollama_model(model: str = DEFAULT_MODEL) -> str:
    """Pull (download) an Ollama model so it is available for conversion.

    Args:
        model: Ollama model tag to pull (default: qwen2.5vl:3b).

    Returns:
        Status message about the pull result.
    """
    ollama_bin = find_ollama()
    if ollama_bin is None:
        return (
            "Ollama is NOT installed. "
            "Install it from https://ollama.com first."
        )

    try:
        pull_model(ollama_bin, model)
        return f"Model '{model}' is ready."
    except SystemExit:
        return f"Failed to pull model '{model}'. Check Ollama logs."
    except Exception as exc:
        return f"Error pulling model '{model}': {exc}"


@mcp.tool
def list_pdfs(directory: str) -> str:
    """List all PDF files in a directory (recursively).

    Args:
        directory: Directory to scan for PDF files.

    Returns:
        Newline-separated list of PDF file paths found, or an error message.
    """
    d = Path(directory).resolve()
    if not d.is_dir():
        return f"Error: not a directory: {d}"
    pdfs = sorted(d.glob("**/*.pdf"))
    if not pdfs:
        return f"No PDF files found in {d}"
    return "\n".join(str(p) for p in pdfs)


@mcp.tool
def list_markdowns(directory: str) -> str:
    """List all Markdown files in a directory (recursively).

    Args:
        directory: Directory to scan for Markdown files.

    Returns:
        Newline-separated list of Markdown file paths found, or an error message.
    """
    d = Path(directory).resolve()
    if not d.is_dir():
        return f"Error: not a directory: {d}"
    mds = sorted(d.glob("**/*.md"))
    if not mds:
        return f"No Markdown files found in {d}"
    return "\n".join(str(p) for p in mds)


# ── Entry point ─────────────────────────────────────────────────────────


def main() -> None:
    """Run the mdify MCP server (stdio transport)."""
    mcp.run()


if __name__ == "__main__":
    main()
