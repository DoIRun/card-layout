"""One US Letter sheet for trying a token pass before printing the puck."""
from reportlab.lib.colors import HexColor, black
from reportlab.lib.pagesizes import letter
from reportlab.lib.units import mm
from reportlab.pdfgen.canvas import Canvas
from make_tiles import OUTPUT, white

out = OUTPUT / "pdf"
out.mkdir(parents=True, exist_ok=True)
c = Canvas(str(out / "turn-token.pdf"), pagesize=letter, invariant=True)
c.setTitle("Card Layout | Player token and two landing spots")
c.setAuthor("DoIRun")
ink, muted, green, pale, stroke = map(HexColor, ["#132d36", "#425b61", "#006858", "#e4f3ed", "#8a9c9e"])
H = letter[1]


def text(x, y, message, size=10, color=ink, bold=False, center=False):
    c.setFont("Helvetica-Bold" if bold else "Helvetica", size)
    c.setFillColor(color)
    draw = c.drawCentredString if center else c.drawString
    draw(x*mm, H-y*mm, message)


def circle(x, y, radius, color=stroke, cut=False):
    c.setLineWidth(.7)
    c.setStrokeColor(color)
    c.setDash([3, 2] if cut else [])
    c.circle(x*mm, H-y*mm, radius*mm, fill=0)
    c.setDash()


text(14, 15, "CARD LAYOUT     /     TABLE TEST", 9, green, True)
text(14, 28, "Pass the turn", 24, ink, True)
text(14, 36, "Print at 100% on US Letter. Cut along the dashed lines. Keep the white rim on the round token.", 10, muted)
cx, cy = 57, 85
circle(cx, cy, 42.5, cut=True)
c.setFillColor(black)
for row in range(8):
    for col in range(8):
        if not white(42, col, row):
            c.rect((cx-32+8*col)*mm, H-(cy-32+8*(row+1))*mm, 8*mm, 8*mm, stroke=0, fill=1)

text(110, 51, "ONE TOKEN   /   ID 42", 9, green, True)
text(110, 62, "1    Set up both seats", 12, ink, True)
text(110, 69, "Put one landing spot by each player.", 10, muted)
text(110, 75, "Keep both spots in the frame.", 10, muted)
text(110, 86, "2    Start at the first seat", 12, ink, True)
text(110, 93, "Place the token face up. Check that", 10, muted)
text(110, 99, "the marker overlay shows ID 42.", 10, muted)
text(110, 110, "3    Pass when finished", 12, ink, True)
text(110, 117, "Move the token to the other spot and", 10, muted)
text(110, 123, "check its coordinates in a new image.", 10, muted)

for x, name, subtitle in [(14, "Player 1", "LANDING SPOT"), (112, "Player 2", "LANDING SPOT")]:
    c.setStrokeColor(stroke)
    c.setDash(3, 2)
    c.roundRect(x*mm, H-250*mm, 90*mm, 114*mm, 4*mm, stroke=1, fill=0)
    c.setDash()
    c.setFillColor(pale)
    c.roundRect((x+3)*mm, H-157*mm, 84*mm, 18*mm, 2*mm, stroke=0, fill=1)
    text(x+45, 146, subtitle, 8, green, True, True)
    text(x+45, 153, name, 14, ink, True, True)
    circle(x+45, 204, 43, green)
    text(x+45, 205, "Set the token here", 10, muted, False, True)

c.setStrokeColor(ink)
c.setLineWidth(1.1)
c.line(14*mm, H-263*mm, 64*mm, H-263*mm)
for x in range(14, 65, 10):
    c.line(x*mm, H-263*mm, x*mm, H-260*mm)
text(68, 264, "50 mm", 9, ink, True)
text(111, 264, "85 mm token     /     48 mm ArUco square", 9.5, muted)
c.showPage()
c.save()
