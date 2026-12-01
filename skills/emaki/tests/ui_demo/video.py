"""UI-kit demo (test fixture, brief type demo): Menu, Tooltip.open / close, swap_views inside a
Window card; Toast.open (default hold: long enough to read it), Modal and Drawer inside a Phone;
Cursor.click(target=) pressing buttons on the same frame; spring(bounce=0) (no overshoot: an
interface never bounces by default); an eased stagger from design.yaml (motion.stagger: [0.04,
out_cubic]). Every timing is the component default (real-product values). Overlays enter with
open(t) and leave with close(t); Layer.show(start, end) stays the visibility window. Not a style
example.
Run: mv.py still tests/ui_demo 1.2 --scale 0.5"""
from engine import *


def build():
    P = Project("design.yaml")
    W, H = P.W, P.H
    s = P.scene("app", 8.5, energy=0.5)

    # ---- desktop window: toolbar, a card whose view swaps, a dropdown and a tooltip
    win = s.add(Window(1080, 700, url="reports.example.com", pos=(150, 190), name="App window"))
    win.fade_in(0.0, 0.25, "out_quint")
    body = win.body
    body.add(Text("Q3 reports", style="title", pos=(40, 34), src="invented"))
    btn = Button("Export", src="invented", name="Export button")
    btn.position.set((1040 - btn.w / 2, 56))
    body.add(btn)
    icon_x = 1040 - btn.w - 44
    spark = body.add(Icon("sparkle", 40, "muted", pos=(icon_x, 56)))

    card = Card(1000, 300, pos=(40, 120), shadow="soft", name="Report card")
    body.add(card)
    rows = Group(name="List view")
    for i, (k, v) in enumerate((("Revenue", "$1.28M"), ("New customers", "4,210"), ("Churn", "2.1 %"))):
        y = 60 + i * 90
        rows.add(Text(k, style="body", anchor="cl", pos=(40, y), src="invented"))
        rows.add(Text(v, style="body", weight=700, anchor="cr", pos=(960, y), src="invented"))
        if i < 2:
            rows.add(Line((40, y + 45), (960, y + 45), stroke="muted@0.25", stroke_width=1.5))
    card.add(rows)
    chart = Group(name="Chart view")
    for i, v in enumerate((0.45, 0.62, 0.55, 0.8, 0.72, 0.95)):
        bh = 260 * v
        chart.add(Rect(110, bh, radius=10, fill="accent" if i == 5 else "accent@0.35", pos=(110 + i * 156, 330 - bh / 2)))
    chart.add(Text("Revenue by month", style="small", color="muted", pos=(40, 370), src="invented"))
    card.add(chart)

    menu = Menu([("chart", "Export as PNG"), ("mail", "Send by email"), "-", ("lock", "Copy share link")],
                pos=(1040, 56 + btn.h / 2 + 8), origin="tr", style="body", src="invented", name="Export menu")
    body.add(menu)
    tip = Tooltip("Smart summary", pos=(icon_x - 24, 56), side="left", src="invented", name="Summary tip")
    body.add(tip)

    # ---- phone: list, toast from the top, a modal, a bottom sheet
    ph = s.add(Phone(400, 820, pos=(1560, 540), name="Phone"))
    ph.fade_in(0.0, 0.25, "out_quint")
    sw, sh = ph.sw, ph.sh
    ph.screen.add(Text("Drafts", style="title", pos=(24, 72), src="invented"))
    del_icon = ph.screen.add(Icon("close", 34, "muted", pos=(sw - 36, 86)))
    share_icon = ph.screen.add(Icon("arrow_up", 34, "accent", pos=(sw - 86, 86)))
    for i, lab in enumerate(("Weekly sync notes", "Q3 revenue memo", "Hiring plan")):
        c = Card(sw - 48, 92, pos=(24, 140 + i * 108), shadow="soft", name=f"Draft {i + 1}")
        c.add(Text(lab, style="small", weight=700, anchor="cl", pos=(22, 46), src="invented"))
        ph.screen.add(c)
    toast = Toast("Report exported", "q3-revenue.png is ready", w=340, icon="check",
                  src="invented", name="Export toast")
    toast.position.set((16, sh - toast.h - 28))       # bottom of the screen: the top icons stay free
    ph.screen.add(toast)
    modal = Modal(title="Delete draft?", body="This draft will be gone for good.", actions=("Cancel", "Delete"),
                  area=(0, 0, sw, sh), body_style="small", button_style="small", src="invented", name="Delete modal")
    ph.screen.add(modal)
    drawer = Drawer(380, area=(0, 0, sw, sh), name="Share sheet")
    drawer.body.add(Text("Share report", style="title", pos=(24, 8), src="invented"))
    for i, (ic, lab) in enumerate((("globe", "Copy link"), ("chat", "Send to team"))):
        drawer.body.add(Icon(ic, 34, "muted", pos=(44, 110 + i * 70)))
        drawer.body.add(Text(lab, style="small", anchor="cl", pos=(80, 110 + i * 70), src="invented"))
    chip = Chip("Link copied", fill="accent_2@0.15", text_color="#166534", style="small", src="invented",
                pos=(sw / 2, 270), name="Copied chip")
    drawer.body.add(chip)
    ph.screen.add(drawer)

    # ---- the cursor drives everything (drawn last: above the window and the phone)
    cur = s.add(Cursor(pos=(980, 960), name="Cursor"))
    cur.fade_in(0.3, 0.15)
    body0 = locate(s, body, 0.0)                                       # body origin in scene px

    def at(layer, t, point=(0.0, 0.0)):
        return locate(s, layer, t, point)

    cur.move(0.35, at(btn, 1.0), 0.6, "ui_in_out")
    cur.click(1.0, target=btn)                       # the button press lands on the click frame
    menu.open(1.07)                                  # 0.2 s from 0.95 at the button's corner
    row = menu.item_pos(0)                           # "Export as PNG"
    cur.move(1.3, (body0[0] + row[0], body0[1] + row[1]), 0.32, "ui_in_out")
    menu.hover(1.6, 0)
    cur.click(1.8)
    menu.close(1.88)                                 # 0.14 s, ease-out
    toast.open(1.95)                                 # 0.4 s from the bottom edge; stays max(2, 1 + 0.4 s/word)
                                                     # = 3.0 s for 5 words, leaves the same way in 0.28 s

    cur.move(2.0, at(spark, 2.3), 0.3, "ui_in_out")
    tip.open(2.38, hold=None)                        # 0.125 s from 0.97; stays while the cursor is over it
    swap_views(2.9, rows, chart, h_from=300, h_to=420, container=card)   # 0.24 s, 2 px blur

    tip.close(3.4)                                   # the pointer leaves: 70 % of the entrance, ease-out
    cur.move(3.4, at(del_icon, 4.0), 0.65, "in_out_sine")             # a long trip: gentle peak speed
    cur.click(4.1)
    modal.open(4.17)                                 # card 0.96 -> 1 and the backdrop, 0.25 s
    cur.move(4.45, at(modal.buttons[-1], 4.8), 0.35, "ui_in_out")
    cur.click(4.9, target=modal.buttons[-1])
    modal.close(5.05)

    cur.move(5.25, at(share_icon, 5.6), 0.35, "ui_in_out")
    cur.click(5.7)
    drawer.open(5.77)                                # 0.5 s on the `drawer` curve
    chip.scale_from(6.15, 0.9, 0.3, "spring(bounce=0)")   # interface: no bounce (bounce > 0: playful viral reels only)
    chip.fade_in(6.15, 0.15)
    drawer.close(7.1)
    cur.move(7.3, (980, 960), 0.6, "in_out_sine")
    cur.fade_out(7.9, 0.2)

    P.keyframes = [(1.2, "menu open"), (2.5, "tooltip"), (3.05, "view swap mid-way"), (3.6, "toast"),
                   (4.5, "modal"), (6.4, "drawer + chip")]
    return P
