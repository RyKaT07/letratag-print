"""LetraTag Print: text labels on a DYMO LetraTag LT-200B over Bluetooth."""

import argparse
import asyncio
import sys

from PIL import Image, ImageDraw, ImageFont
from dymo_bluetooth import Result, convert_image_to_canvas, discover_printers

VERSION = "1.2.0"
HEIGHT = 30  # full printable height in pixels
SIZES = {"s": 16, "m": 22, "l": 30}  # target text height in pixels
MARGIN = 8  # blank margin on both ends (px)
DPI = 200
SEPARATOR = ";"  # one per gap: "1S1;1S2" prints both with room to cut between
GAP_MM = 8  # blank tape per separator, wide enough for scissors
FONTS = {
    "darwin": [
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ],
    "win32": [
        "C:/Windows/Fonts/arialbd.ttf",
        "C:/Windows/Fonts/segoeuib.ttf",
        "C:/Windows/Fonts/calibrib.ttf",
    ],
    "linux": [
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
    ],
}

ERRORS = {
    Result.FAILED: "print failed, check that the lid is closed",
    Result.FAILED_CANCEL: "print cancelled",
    Result.FAILED_LOW_BATTERY: "batteries too weak",
    Result.FAILED_NO_CASETTE: "no tape cassette",
}


def font(px):
    for path in FONTS.get(sys.platform, FONTS["linux"]):
        try:
            return ImageFont.truetype(path, px)
        except OSError:
            continue
    raise RuntimeError("no usable system font found")


REF = 200  # reference font size, rendered big then scaled down for cheap antialiasing


def render(text, target_h, offset=0):
    """Text to a 1-bit image HEIGHT pixels tall, top aligned, shifted by offset rows.

    Top, not centred: the printable band sits low on the 12 mm tape, so anything shorter
    than the full band looks better pushed to the top of it. Measure yours with
    --calibrate and correct with offset if it differs.
    """
    lines = text.replace("\\n", "\n").split("\n")
    f = font(REF)
    spacing = REF // 8 if len(lines) > 1 else 0

    big = Image.new("L", (REF * 40, REF * 3), 0)
    ImageDraw.Draw(big).multiline_text((0, 0), "\n".join(lines), font=f, fill=255,
                                       spacing=spacing, align="center")
    ink = big.getbbox()  # white on black, so this crops to the drawn pixels
    if ink is None:
        raise ValueError("empty text")
    crop = big.crop(ink)

    w = max(1, round(crop.width * target_h / crop.height))
    crop = crop.resize((w, target_h), Image.LANCZOS)

    out = Image.new("L", (w + 2 * MARGIN, HEIGHT), 0)
    out.paste(crop, (MARGIN, max(0, min(HEIGHT - target_h, offset))))
    return out.point(lambda p: 0 if p > 96 else 255, mode="1")


def calibration():
    """Three bars: top, middle and bottom of the printable band.

    Tells apart a rendering bug from the printer dropping rows. If all three come out
    evenly spaced, the 30 px map onto the head correctly and OFFSET should stay 0.
    """
    img = Image.new("L", (200, HEIGHT), 0)
    d = ImageDraw.Draw(img)
    for y in (0, (HEIGHT - 3) // 2, HEIGHT - 3):
        d.rectangle([0, y, 199, y + 2], fill=255)
    return convert_image_to_canvas(img.point(lambda p: 0 if p > 96 else 255, mode="1")).stretch(2)


def height_px(size):
    """Size name or an explicit pixel height, clamped to what the print head can do."""
    if size in SIZES:
        return SIZES[size]
    return max(6, min(HEIGHT, int(size)))


def mm_to_px(value):
    """Millimetres of tape to image columns. Halved, the canvas gets stretched 2x later."""
    return round(value * DPI / 25.4 / 2)


def strip(text, target_h, offset=0, gap_mm=GAP_MM):
    """One continuous tape holding every label in the text, blank gaps between them."""
    parts = [render(p, target_h, offset) if p.strip() else None
             for p in text.split(SEPARATOR)]
    if all(p is None for p in parts):
        raise ValueError("empty text")

    gap = mm_to_px(gap_mm)
    out = Image.new("1", (sum(p.width for p in parts if p) + gap * (len(parts) - 1),
                          HEIGHT), 1)
    x = 0
    for i, part in enumerate(parts):
        if part:
            out.paste(part, (x, 0))
            x += part.width
        if i < len(parts) - 1:
            x += gap
    return out


def build(text, size, offset=0, gap_mm=GAP_MM):
    """Text to a printable Canvas. The 2x stretch is required by the printer."""
    return convert_image_to_canvas(strip(text, height_px(size), offset, gap_mm)).stretch(2)


def mm(canvas):
    return canvas.width / DPI * 25.4


async def send(canvas):
    printers = await discover_printers(max_timeout=15)
    if not printers:
        raise RuntimeError("no printer found, is it switched on and in range?")
    printer = printers[0]
    await printer.connect()
    try:
        res = await printer.print(canvas)
    finally:
        await printer.disconnect()
    if res not in (Result.SUCCESS, Result.SUCCESS_LOW_BATTERY):
        raise RuntimeError(ERRORS.get(res, res.name))
    return res


def ink_rows(img):
    """Row indices that carry ink, used to check where the text sits vertically."""
    px = img.convert("L").load()
    return [y for y in range(img.height)
            if any(px[x, y] == 0 for x in range(img.width))]


def autotest():
    one, ten = render("A", 30).width, render("A" * 10, 30).width
    # Width must follow the text, not the scratch buffer.
    assert one < ten < one * 12, (one, ten)
    assert ten < 40 * 10 + 2 * MARGIN, ten  # roughly a glyph per 30x30 px, no empty tail
    assert render("Aa", 16).width < render("Aa", 30).width
    assert mm(build("A" * 10, "s")) < mm(build("A" * 10, "l"))

    # Short text hugs the top of the band, the printable band already sits low on the tape.
    rows = ink_rows(render("HH", 16))
    assert rows[0] == 0, rows

    # The offset knob pushes it down and stays inside the band.
    assert ink_rows(render("HH", 16, offset=4))[0] == 4
    assert ink_rows(render("HH", 16, offset=99))[-1] == HEIGHT - 1

    # Two lines are centred against each other: the short line sits mid width, not hard left.
    img = render("MMMMMM\\nI", 30)
    px = img.convert("L").load()
    cols = [x for x in range(img.width)
            if any(px[x, y] == 0 for y in range(img.height // 2, img.height))]
    assert abs(cols[0] - (img.width - 1 - cols[-1])) <= 2, (cols[0], cols[-1], img.width)

    # Explicit pixel heights are honoured and clamped to the print head.
    assert height_px(12) == 12 and height_px(99) == HEIGHT and height_px("l") == 30

    # A separator adds one gap, two separators add two, and neither loses a label.
    gap = mm_to_px(GAP_MM)
    solo, pair = strip("1S1", 30).width, strip("1S1;1S1", 30).width
    assert pair == solo * 2 + gap, (solo, pair, gap)
    assert strip("1S1;;1S1", 30).width == solo * 2 + gap * 2
    assert strip(";1S1", 30).width == solo + gap  # leading gap is allowed on purpose
    print("ok")


def ui():
    import threading
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("LetraTag Print")
    frm = ttk.Frame(root, padding=16)
    frm.grid(sticky="nsew")

    text, size, custom = tk.StringVar(), tk.StringVar(value="l"), tk.IntVar(value=30)
    info, status = tk.StringVar(value="\u2014"), tk.StringVar(value="ready")

    def chosen():
        return custom.get() if size.get() == "custom" else size.get()

    def refresh(*_):
        spin.state(["!disabled"] if size.get() == "custom" else ["disabled"])
        try:
            length = mm(build(text.get(), chosen()))
            n = len([p for p in text.get().split(SEPARATOR) if p.strip()])
            info.set(f"\u2248 {length:.0f} mm of tape" + (f", {n} labels" if n > 1 else ""))
        except (ValueError, RuntimeError, tk.TclError):
            info.set("\u2014")

    def done(msg, ok):
        status.set(msg)
        btn.state(["!disabled"])
        if ok:
            entry.selection_range(0, "end")
        entry.focus_set()

    def do_print(*_):
        if not text.get().strip():
            return
        btn.state(["disabled"])
        status.set("looking for printer\u2026")
        canvas = build(text.get(), chosen())

        def work():
            try:
                res = asyncio.run(send(canvas))
                low = res is Result.SUCCESS_LOW_BATTERY
                root.after(0, done, "printed" + (", batteries almost flat" if low else ""), True)
            except Exception as e:  # BLE throws all sorts
                root.after(0, done, str(e) or type(e).__name__, False)

        threading.Thread(target=work, daemon=True).start()

    entry = ttk.Entry(frm, textvariable=text, width=30, font=("Helvetica", 18))
    entry.grid(row=0, column=0, columnspan=4, sticky="ew", pady=(0, 2))
    entry.bind("<Return>", do_print)
    text.trace_add("write", refresh)
    ttk.Label(frm, text=f"1S1{SEPARATOR}1S2 prints both with a gap to cut, "
                        f"{SEPARATOR}{SEPARATOR} makes it wider",
              foreground="gray").grid(row=1, column=0, columnspan=4, sticky="w",
                                      pady=(0, 10))

    for i, (key, label) in enumerate([("s", "small"), ("m", "medium"), ("l", "large")]):
        ttk.Radiobutton(frm, text=label, value=key, variable=size,
                        command=refresh).grid(row=2, column=i, sticky="w")
    ttk.Radiobutton(frm, text="exact", value="custom", variable=size,
                    command=refresh).grid(row=3, column=0, sticky="w", pady=(4, 0))
    spin = ttk.Spinbox(frm, from_=6, to=HEIGHT, width=4, textvariable=custom,
                       justify="center", command=refresh)
    spin.grid(row=3, column=1, sticky="w", pady=(4, 0))
    spin.bind("<KeyRelease>", refresh)
    ttk.Label(frm, text=f"px of {HEIGHT}", foreground="gray").grid(row=3, column=2,
                                                                  columnspan=2, sticky="w")

    ttk.Label(frm, textvariable=info).grid(row=4, column=0, columnspan=4, sticky="w", pady=(12, 0))
    btn = ttk.Button(frm, text="Print", command=do_print, default="active")
    btn.grid(row=5, column=0, columnspan=4, sticky="ew", pady=(12, 8))
    ttk.Label(frm, textvariable=status, foreground="gray").grid(row=6, column=0, columnspan=4, sticky="w")

    for c in range(4):
        frm.columnconfigure(c, weight=1)
    refresh()
    root.resizable(False, False)
    entry.focus_set()
    root.mainloop()
    return 0


def main():
    ap = argparse.ArgumentParser(
        prog="letratag",
        description="Print a text label on a DYMO LetraTag LT-200B.",
        epilog=r"example: letratag 1S1 1S2 1S3   (one strip, gaps to cut between)",
    )
    ap.add_argument("text", nargs="*",
                    help=f"label text, omit to open the window. Several labels print on one "
                         f"strip with a gap between, either as separate arguments or "
                         f"separated by '{SEPARATOR}'")
    ap.add_argument("-s", "--size", default="l", metavar="SIZE",
                    help=f"s=small, m=medium, l=large (default), or a height in pixels up to {HEIGHT}")
    ap.add_argument("-p", "--preview", action="store_true",
                    help="draw the label in the terminal instead of printing it")
    ap.add_argument("-y", "--offset", type=int, default=0, metavar="ROWS",
                    help="push the text down inside the printable band, in rows")
    ap.add_argument("-g", "--gap", type=float, default=GAP_MM, metavar="MM",
                    help=f"blank tape per separator, in millimetres (default {GAP_MM})")
    ap.add_argument("--calibrate", action="store_true",
                    help="print a bar at the top, middle and bottom of the printable band")
    ap.add_argument("--autotest", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("-V", "--version", action="version", version=VERSION)
    a = ap.parse_args()

    if a.autotest:
        return autotest()
    if a.calibrate:
        canvas = calibration()
    elif not a.text:
        return ui()
    else:
        try:
            canvas = build(SEPARATOR.join(a.text), a.size, a.offset, a.gap)
        except ValueError as e:
            ap.error(str(e))
    print(f"label: {mm(canvas):.0f} mm")
    if a.preview:
        print(canvas.text())
        return 0
    try:
        print(asyncio.run(send(canvas)).name)
        return 0
    except RuntimeError as e:
        print(e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    # A frozen build is launched from Finder/Explorer with no arguments, go straight to the UI.
    sys.exit(ui() if getattr(sys, "frozen", False) and len(sys.argv) == 1 else main())
