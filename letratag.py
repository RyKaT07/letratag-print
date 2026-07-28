"""LetraTag Print: text labels on a DYMO LetraTag LT-200B over Bluetooth."""

import argparse
import asyncio
import sys

from PIL import Image, ImageDraw, ImageFont
from dymo_bluetooth import Result, convert_image_to_canvas, discover_printers

VERSION = "1.0.0"
HEIGHT = 30  # full printable height in pixels
SIZES = {"s": 16, "m": 22, "l": 30}  # target text height in pixels
MARGIN = 8  # blank margin on both ends (px)
DPI = 200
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


def render(text, target_h):
    """Text to a 1-bit image HEIGHT pixels tall, vertically centred."""
    lines = text.replace("\\n", "\n").split("\n")
    # ponytail: render 4x oversized and scale down, cheap antialiasing before thresholding.
    # White on black because getbbox() crops to NON-zero pixels; inverted at the end.
    f = font(target_h * 4 // len(lines))
    big = Image.new("L", (4000, target_h * 4 + 40), 0)
    ImageDraw.Draw(big).multiline_text((0, 0), "\n".join(lines), font=f, fill=255, spacing=2)
    box = big.getbbox()
    if box is None:
        raise ValueError("empty text")
    crop = big.crop(box)

    w = max(1, round(crop.width * target_h / crop.height))
    crop = crop.resize((w, target_h), Image.LANCZOS)

    out = Image.new("L", (w + 2 * MARGIN, HEIGHT), 0)
    out.paste(crop, (MARGIN, (HEIGHT - target_h) // 2))
    return out.point(lambda p: 0 if p > 96 else 255, mode="1")


def build(text, size):
    """Text to a printable Canvas. The 2x stretch is required by the printer."""
    return convert_image_to_canvas(render(text, SIZES[size])).stretch(2)


def mm(canvas):
    return canvas.width / DPI * 25.4


async def send(canvas, copies):
    printers = await discover_printers(max_timeout=15)
    if not printers:
        raise RuntimeError("no printer found, is it switched on and in range?")
    printer = printers[0]
    await printer.connect()
    try:
        for _ in range(copies):
            res = await printer.print(canvas)
            if res not in (Result.SUCCESS, Result.SUCCESS_LOW_BATTERY):
                raise RuntimeError(ERRORS.get(res, res.name))
    finally:
        await printer.disconnect()
    return res


def autotest():
    """Guards that label width comes from the text, not from the scratch buffer."""
    one, ten = render("A", 30).width, render("A" * 10, 30).width
    assert one < ten < one * 12, (one, ten)
    assert ten < 40 * 10 + 2 * MARGIN, ten  # roughly a glyph per 30x30 px, no empty tail
    assert render("Aa", 16).width < render("Aa", 30).width
    assert mm(build("A" * 10, "s")) < mm(build("A" * 10, "l"))
    print("ok")


def ui():
    import threading
    import tkinter as tk
    from tkinter import ttk

    root = tk.Tk()
    root.title("LetraTag Print")
    frm = ttk.Frame(root, padding=16)
    frm.grid(sticky="nsew")

    text, size, copies = tk.StringVar(), tk.StringVar(value="l"), tk.IntVar(value=1)
    info, status = tk.StringVar(value="\u2014"), tk.StringVar(value="ready")

    def refresh(*_):
        try:
            info.set(f"\u2248 {mm(build(text.get(), size.get())):.0f} mm of tape")
        except (ValueError, RuntimeError):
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
        canvas, n = build(text.get(), size.get()), copies.get()

        def work():
            try:
                res = asyncio.run(send(canvas, n))
                low = res is Result.SUCCESS_LOW_BATTERY
                root.after(0, done, "printed" + (", batteries almost flat" if low else ""), True)
            except Exception as e:  # BLE throws all sorts
                root.after(0, done, str(e) or type(e).__name__, False)

        threading.Thread(target=work, daemon=True).start()

    entry = ttk.Entry(frm, textvariable=text, width=30, font=("Helvetica", 18))
    entry.grid(row=0, column=0, columnspan=4, sticky="ew", pady=(0, 12))
    entry.bind("<Return>", do_print)
    text.trace_add("write", refresh)

    for i, (key, label) in enumerate([("s", "small"), ("m", "medium"), ("l", "large")]):
        ttk.Radiobutton(frm, text=label, value=key, variable=size,
                        command=refresh).grid(row=1, column=i, sticky="w")
    ttk.Spinbox(frm, from_=1, to=20, width=3, textvariable=copies,
                justify="center").grid(row=1, column=3, sticky="e")

    ttk.Label(frm, textvariable=info).grid(row=2, column=0, columnspan=4, sticky="w", pady=(12, 0))
    btn = ttk.Button(frm, text="Print", command=do_print, default="active")
    btn.grid(row=3, column=0, columnspan=4, sticky="ew", pady=(12, 8))
    ttk.Label(frm, textvariable=status, foreground="gray").grid(row=4, column=0, columnspan=4, sticky="w")

    for c in range(4):
        frm.columnconfigure(c, weight=1)
    root.resizable(False, False)
    entry.focus_set()
    root.mainloop()
    return 0


def main():
    ap = argparse.ArgumentParser(
        prog="letratag",
        description="Print a text label on a DYMO LetraTag LT-200B.",
        epilog=r"example: letratag -s l -n 3 'NW2.2/+1/VEL01/N'   (\n starts a second line)",
    )
    ap.add_argument("text", nargs="?", help="label text, omit to open the window")
    ap.add_argument("-s", "--size", choices=list(SIZES), default="l",
                    help="s=small, m=medium, l=large (default)")
    ap.add_argument("-n", "--copies", type=int, default=1)
    ap.add_argument("-p", "--preview", action="store_true",
                    help="draw the label in the terminal instead of printing it")
    ap.add_argument("--autotest", action="store_true", help=argparse.SUPPRESS)
    ap.add_argument("-V", "--version", action="version", version=VERSION)
    a = ap.parse_args()

    if a.autotest:
        return autotest()
    if not a.text:
        return ui()

    canvas = build(a.text, a.size)
    print(f"label: {mm(canvas):.0f} mm")
    if a.preview:
        print(canvas.text())
        return 0
    try:
        print(asyncio.run(send(canvas, a.copies)).name)
        return 0
    except RuntimeError as e:
        print(e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    # A frozen build is launched from Finder/Explorer with no arguments, go straight to the UI.
    sys.exit(ui() if getattr(sys, "frozen", False) and len(sys.argv) == 1 else main())
