"""Generate a US Letter sheet at true scale. Requires reportlab."""
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import mm
from reportlab.lib.colors import HexColor, black, white as paper
from make_tiles import PLATE, OUTPUT, white

out = OUTPUT / "pdf"
out.mkdir(parents=True, exist_ok=True)
page = Canvas(str(out / "board-markers.pdf"), pagesize=letter, invariant=True)
page.setTitle("Card Layout | Four calibration markers")
page.setAuthor("DoIRun")
W, H = letter
ink = HexColor("#132d36")
slate = HexColor("#374e58")
accent = HexColor("#006858")
pale = HexColor("#e2f2ed")


def text(x, y, string, size=10, fill=ink, bold=False):
    page.setFillColor(fill)
    page.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    page.drawString(x*mm, H-y*mm, string)


def rule(x1, y1, x2, y2, color, weight=.55):
    page.setStrokeColor(color)
    page.setLineWidth(weight)
    page.line(x1*mm, H-y1*mm, x2*mm, H-y2*mm)


text(16, 15, "CARD LAYOUT     /     CALIBRATION KIT", 9, accent, True)
text(16, 28.5, "Table calibration markers", 24, ink, True)
text(16, 37, "Print at 100% on Letter paper. Measure the scale below before cutting along the dashed lines.", 10.5, slate)
rule(16, 43, 200, 43, accent, 1)
for tag, dx, dy in PLATE:
    x = 30 if dx == 0 else 122
    y = 58 if dy else 141
    text(x, y-5, f"MARKER {tag}", 10, ink, True)
    page.setDash(3, 2)
    page.setLineWidth(.5)
    page.setStrokeColor(HexColor("#9cadae"))
    page.setFillColor(paper)
    page.rect(x*mm, H-(y+64)*mm, 64*mm, 64*mm, fill=1)
    page.setDash()
    page.setFillColor(black)
    # Paint contiguous black runs. All boundary coordinates are exact multiples of 8 mm.
    for row in range(8):
        left = None
        for col in range(8):
            if not white(tag, col, row):
                if left is None:
                    left = col
            elif left is not None:
                page.rect((x+left*8)*mm, H-(y+row*8+8)*mm, (col-left)*8*mm, 8*mm,
                          stroke=0, fill=1)
                left = None
page.setFillColor(pale)
page.roundRect(16*mm, H-246*mm, 184*mm, 32*mm, 4*mm, fill=1, stroke=0)
text(22, 223, "Use one or more tiles in any order.", 11.5, accent, True)
text(22, 230, "Lay them flat, face up. Keep each white margin in view. Rotate the tiles however you like.", 10, ink)
text(22, 237, "Spread them across the playing area and keep them visible in each photo.", 10, ink)
text(16, 256, "50 mm scale", 9, ink, True)
rule(16, 263, 66, 263, ink, 1.3)
for i in range(6):
    rule(16+10*i, 263, 16+10*i, 259 if i in (0, 5) else 261, ink, 1)
text(86, 256, "64 mm tile     /     48 mm code     /     8 mm margin", 10, ink, True)
text(86, 263, "ArUco 4x4_50     /     IDs 21, 22, 23, 24", 9.5, slate)
page.showPage()
page.save()
