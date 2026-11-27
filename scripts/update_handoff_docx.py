"""Generate the DOCX session handoff from its maintained Markdown source."""
from pathlib import Path
import re
from docx import Document
from docx.shared import Inches, Pt, RGBColor

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / "docs" / "VOICELEDGER_SESSION_HANDOFF.md"
OUTPUT = ROOT / "docs" / "VOICELEDGER_SESSION_HANDOFF.docx"

def add_inline_text(paragraph, source: str) -> None:
    """Render a small useful subset of Markdown emphasis and inline code."""
    tokens = re.split(r"(`[^`]+`|\*\*[^*]+\*\*)", source)
    for token in tokens:
        if not token:
            continue
        if token.startswith("`") and token.endswith("`"):
            run = paragraph.add_run(token[1:-1])
            run.font.name = "Consolas"
            run.font.size = Pt(9)
        elif token.startswith("**") and token.endswith("**"):
            paragraph.add_run(token[2:-2]).bold = True
        else:
            paragraph.add_run(token)

def main() -> None:
    document = Document()
    section = document.sections[0]
    section.top_margin = Inches(0.65)
    section.bottom_margin = Inches(0.65)
    section.left_margin = Inches(0.8)
    section.right_margin = Inches(0.8)
    normal = document.styles["Normal"]
    normal.font.name = "Aptos"
    normal.font.size = Pt(10)
    normal.font.color.rgb = RGBColor(35, 39, 52)

    in_code = False
    code_lines: list[str] = []
    for raw in SOURCE.read_text(encoding="utf-8").splitlines():
        line = raw.rstrip()
        if line.startswith("```"):
            if in_code:
                paragraph = document.add_paragraph()
                paragraph.paragraph_format.left_indent = Inches(0.2)
                run = paragraph.add_run("\n".join(code_lines))
                run.font.name = "Consolas"
                run.font.size = Pt(9)
                code_lines.clear()
                in_code = False
            else:
                in_code = True
            continue
        if in_code:
            code_lines.append(line)
            continue
        if not line:
            continue
        if line == "---":
            document.add_paragraph()
            continue
        if line.startswith("### "):
            paragraph = document.add_heading(level=3)
            add_inline_text(paragraph, line[4:])
        elif line.startswith("## "):
            paragraph = document.add_heading(level=2)
            add_inline_text(paragraph, line[3:])
        elif line.startswith("# "):
            paragraph = document.add_heading(level=0)
            add_inline_text(paragraph, line[2:])
        elif line.startswith("- "):
            paragraph = document.add_paragraph(style="List Bullet")
            text = line[2:]
            text = text.replace("[x]", "[DONE]").replace("[ ]", "[TODO]")
            add_inline_text(paragraph, text)
        elif re.match(r"^\d+\.\s", line):
            paragraph = document.add_paragraph(style="List Number")
            add_inline_text(paragraph, re.sub(r"^\d+\.\s", "", line))
        else:
            paragraph = document.add_paragraph()
            add_inline_text(paragraph, line.replace("  ", " "))

    document.core_properties.title = "VoiceLedger Session Handoff"
    document.core_properties.subject = "Implementation status, verification results, and next steps"
    document.core_properties.author = "VoiceLedger development team"
    document.save(OUTPUT)
    print(f"Updated {OUTPUT}")

if __name__ == "__main__":
    main()
