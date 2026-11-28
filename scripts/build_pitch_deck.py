"""Render a text-readable, 16:9 pitch deck. Run with reportlab installed."""
from pathlib import Path

from reportlab.lib.colors import HexColor, white
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.styles import ParagraphStyle
from reportlab.platypus import Paragraph

PAGES = [
    ("01  /  PROBLEM & SOLUTION", "A sale should take one instruction.",
     "VoiceLedger helps kirana owners record stock, sales and credit without switching between notebooks.",
     [("01 / Say it", "“Ramesh-ku 2 kilo sugar, oru tea packet, credit-la podu.”"),
      ("02 / Review it", "Confirm the ₹98 sale, the two stock changes, and Ramesh’s new balance."),
      ("03 / See it everywhere", "Inventory, Khata and sales reports update together. A ₹50 collection later leaves ₹48 due.")]),
    ("02  /  AUDIENCE & MARKET", "Start with neighbourhood shops.",
     "Initial users: family-operated kiranas and small grocers who already use paper Khata and prefer speaking to typing.",
     [("Starting segment", "Owner-operated shops in one local retail cluster. Prioritise shops with credit sales and a shared Android phone."),
      ("Market sizing to validate", "Potential users = verified eligible shops × Android access × observed adoption. Use ASUSE or a current retail census plus local interviews."),
      ("What we will not claim", "No verified addressable-market count or paid-conversion data yet. Validate the segment before extrapolating.")]),
    ("03  /  TECHNOLOGY & COST", "Voice is optional. Trust is not.",
     "Expo, FastAPI and SQLite power the self-hosted core. The app starts without credentials or paid services.",
     [("Dependency and cost", "Groq Whisper and structured intent extraction are optional. Track audio seconds and model tokens against current provider rates before a pilot."),
      ("Failure risk", "Misheard quantities or names could produce a wrong draft. Show an editable transcript, checked totals and an explicit confirmation step."),
      ("Fallback", "Typed commands, manual forms and offline draft review still work without cloud AI. Provider adapters keep replacement possible.")]),
    ("04  /  LAUNCH & ACQUISITION", "Earn trust shop by shop.",
     "Pilot through a local trader association and in-person shop visits before broader distribution.",
     [("Pilot", "Recruit five shops with consent. Observe weekly use, task time, correction rates and successful first transactions."),
      ("Acquire", "Run short vernacular demos, train one owner in each shop and use peer referrals. Test onboarding through local retail networks."),
      ("Decide", "Expand only if owners return voluntarily and the pilot shows reliable stock and ledger reconciliation. Measure support effort and provider cost per active shop.")]),
]

FONT_ROOT = Path("/usr/share/fonts")
regular = next(FONT_ROOT.rglob("DejaVuSans.ttf"), None)
bold = next(FONT_ROOT.rglob("DejaVuSans-Bold.ttf"), None)
if regular and bold:
    from reportlab.pdfbase import pdfmetrics
    from reportlab.pdfbase.ttfonts import TTFont

    pdfmetrics.registerFont(TTFont("Deck", str(regular)))
    pdfmetrics.registerFont(TTFont("DeckBold", str(bold)))
    FONTS = ("Deck", "DeckBold")
else:
    FONTS = ("Helvetica", "Helvetica-Bold")


def paragraph(canvas, text, x, y, width, *, size, leading, color, bold=False):
    style = ParagraphStyle("deck", fontName=FONTS[bool(bold)], fontSize=size, leading=leading, textColor=color)
    if not regular:
        text = text.replace("₹", "INR ")
    p = Paragraph(text, style)
    _, height = p.wrap(width, 400)
    p.drawOn(canvas, x, y - height)


def main():
    path = Path(__file__).resolve().parents[1] / "docs" / "VOICELEDGER_PITCH.pdf"
    c = Canvas(str(path), pagesize=(960, 540), invariant=True)
    c.setTitle("VoiceLedger | Speak. Track. Grow.")
    c.setAuthor("VoiceLedger team")
    deep, purple, ink = map(HexColor, ("#4C1D95", "#6D28D9", "#111827"))
    for n, (eyebrow, title, desc, cards) in enumerate(PAGES, 1):
        c.setFillColor(HexColor("#F8F9FC"))
        c.rect(0, 0, 960, 540, fill=1, stroke=0)
        c.setFillColor(deep)
        c.rect(0, 302, 960, 238, fill=1, stroke=0)
        paragraph(c, eyebrow, 48, 495, 864, size=12, leading=15, color=HexColor("#EDE9FE"), bold=True)
        paragraph(c, title, 48, 450, 864, size=37, leading=44, color=white, bold=True)
        paragraph(c, desc, 48, 382, 850, size=17, leading=24, color=white)
        for index, (label, body) in enumerate(cards):
            x = 48 + index * 294
            c.setFillColor(white)
            c.roundRect(x, 86, 276, 175, 13, fill=1, stroke=0)
            paragraph(c, label, x+17, 237, 242, size=16, leading=20, color=purple, bold=True)
            paragraph(c, body.replace("&", "&amp;"), x+17, 201, 242, size=13, leading=19, color=ink)
        paragraph(c, f"VoiceLedger  /  Speak. Track. Grow.                                      Round 2 · Build for Bharat     {n:02d} / 04",
                  48, 46, 864, size=11, leading=15, color=deep)
        c.showPage()
    c.save()


if __name__ == "__main__":
    main()
