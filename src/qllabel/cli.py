"""Command line interface: qllabel [gui|print|render|status|test-pattern|devices]."""
from __future__ import annotations

import argparse
import os
import sys
from typing import List, Optional

from . import __version__


def _qt_app():
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication(sys.argv[:1])


def _progress(frac: float, msg: str) -> None:
    print(f"[{int(frac * 100):3d}%] {msg}")


def cmd_gui(args) -> int:
    from .gui.app import run
    return run(getattr(args, "file", None))


def cmd_render(args) -> int:
    _qt_app()
    from .model import Document
    from .render import bits_to_qimage, feed_scale, render_document, to_print_bits
    from .settings import Settings
    doc = Document.load(args.file)
    s = Settings.load()
    row = {} if args.fill else None
    if args.raster:
        fs = feed_scale(s)
        sx, sy = (fs, 1) if doc.orientation == "landscape" else (1, fs)
        img = render_document(doc, row, scale_x=sx, scale_y=sy)
        out = bits_to_qimage(to_print_bits(img, doc, s))
    else:
        out = render_document(doc, row)
    if not out.save(args.output):
        print(f"cannot write {args.output}", file=sys.stderr)
        return 1
    print(f"wrote {args.output} ({out.width()}x{out.height()})")
    return 0


def _print_doc(doc, rows_data, args) -> int:
    from .printer import PrinterError, print_pages
    from .raster import build_job
    from .render import render_rows
    from .settings import Settings
    s = Settings.load()
    if args.no_cut:
        s.auto_cut = False
    if args.rotate_180:
        s.rotate_180 = True
    if args.no_mirror:
        s.mirror_design = False
    if args.high_resolution:
        s.high_resolution = True
    pages = []
    for idx, row in enumerate(rows_data, start=1):
        rows = render_rows(doc, s, row, idx)
        pages.extend([rows] * args.copies)
    if args.dry_run:
        job = build_job(pages, doc.media_spec, auto_cut=s.auto_cut, compress=s.use_compression,
                        high_resolution=s.high_resolution)
        with open(args.dry_run, "wb") as f:
            f.write(job)
        print(f"dry run: {len(pages)} page(s), {len(job)} bytes written to {args.dry_run}")
        return 0
    try:
        res = print_pages(pages, doc.media_spec, s, _progress)
    except PrinterError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if res.pages_confirmed < res.pages_sent:
        print("warning: job sent but the printer did not confirm completion", file=sys.stderr)
    return 0


def cmd_print(args) -> int:
    _qt_app()
    from .gui.dialogs import read_csv_rows
    from .model import Document
    doc = Document.load(args.file)
    rows = read_csv_rows(args.csv) if args.csv else [{}]
    return _print_doc(doc, rows, args)


def cmd_print_shipping(args) -> int:
    _qt_app()
    from .media import MEDIA
    from .printer import PrinterError, print_pages
    from .raster import build_job
    from .settings import Settings
    from .shipping import ShippingLabelError, shipping_label_pages

    if args.pdf_page < 1 or args.pieces < 1 or args.copies < 1:
        print("error: --pdf-page, --pieces and --copies must be at least 1", file=sys.stderr)
        return 2
    s = Settings.load()
    if args.no_cut:
        s.auto_cut = False
    if args.rotate_180:
        s.rotate_180 = True
    if args.no_mirror:
        s.mirror_design = False
    if args.high_resolution:
        s.high_resolution = True
    media = MEDIA[args.media]
    _progress(0.0, "Splitting 4x6 shipping label...")
    try:
        pages = shipping_label_pages(args.file, s, media, pieces=args.pieces,
                                     overlap_mm=args.overlap_mm, copies=args.copies,
                                     page_index=args.pdf_page - 1,
                                     safe_split=not args.no_safe_split)
    except (ShippingLabelError, OSError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if args.dry_run:
        job = build_job(pages, media, auto_cut=s.auto_cut, compress=s.use_compression,
                        high_resolution=s.high_resolution)
        with open(args.dry_run, "wb") as f:
            f.write(job)
        print(f"dry run: {len(pages)} page(s), {len(job)} bytes written to {args.dry_run}")
        return 0
    try:
        res = print_pages(pages, media, s, _progress)
    except PrinterError as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    except Exception as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    if res.pages_confirmed < res.pages_sent:
        print("warning: job sent but the printer did not confirm completion", file=sys.stderr)
    return 0


def cmd_test(args) -> int:
    _qt_app()
    from .render import calibration_doc
    args.copies = 1
    return _print_doc(calibration_doc(), [{}], args)


def cmd_status(args) -> int:
    from .printer import query_status
    from .settings import Settings
    try:
        st = query_status(Settings.load())
    except Exception as e:
        print(f"error: {e}", file=sys.stderr)
        return 1
    print(f"Loaded media: {st.media_text}")
    print(f"Raw status:   {st.raw_hex}")
    print("Errors: " + (", ".join(st.errors) if st.errors else "none"))
    return 0


def cmd_devices(args) -> int:
    from .transport import list_usb_devices
    devs = list_usb_devices()
    print("\n".join(devs) if devs else "No Brother USB devices found (is it on, and is Editor Lite off?)")
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(prog="qllabel", description="Brother QL-700 label designer and printer")
    p.add_argument("--version", action="version", version=f"qllabel {__version__}")
    sub = p.add_subparsers(dest="cmd")

    g = sub.add_parser("gui", help="open the designer (default)")
    g.add_argument("file", nargs="?")
    g.set_defaults(func=cmd_gui)

    def print_opts(sp):
        sp.add_argument("--dry-run", metavar="FILE", help="write the raw printer job to FILE instead of printing")
        sp.add_argument("--no-cut", action="store_true")
        sp.add_argument("--rotate-180", action="store_true", help="rotate output 180 degrees for this run")
        sp.add_argument("--no-mirror", action="store_true", help="do not mirror the design for this run")
        sp.add_argument("--high-resolution", action="store_true",
                        help="experimental 600 dpi feed mode (some QL-700s print it at half length)")

    pr = sub.add_parser("print", help="print a .qllabel file")
    pr.add_argument("file")
    pr.add_argument("--csv", help="CSV file; one label per row, {{column}} placeholders")
    pr.add_argument("--copies", type=int, default=1)
    print_opts(pr)
    pr.set_defaults(func=cmd_print)

    sh = sub.add_parser("print-shipping",
                        help="split a 4 x 6 shipping label (PDF/image) over 62 x 100 labels")
    sh.add_argument("file", help="shipping label PDF, PNG or JPG")
    sh.add_argument("--media", default="62x100", choices=("62x100", "62x29"),
                    help="media loaded in the printer (default: 62x100)")
    sh.add_argument("--pieces", type=int, default=2, help="number of labels to split across (default: 2)")
    sh.add_argument("--overlap-mm", type=float, default=0.0,
                    help="duplicate this much content either side of the join (default: 0)")
    sh.add_argument("--no-safe-split", action="store_true",
                    help="split exactly in half instead of moving the join to whitespace")
    sh.add_argument("--copies", type=int, default=1, help="complete copies of the split label")
    sh.add_argument("--pdf-page", type=int, default=1, help="PDF page to print (default: 1)")
    print_opts(sh)
    sh.set_defaults(func=cmd_print_shipping)

    rd = sub.add_parser("render", help="render a .qllabel file to a PNG")
    rd.add_argument("file")
    rd.add_argument("output")
    rd.add_argument("--raster", action="store_true", help="output the 1-bit image exactly as sent to the printer")
    rd.add_argument("--fill", action="store_true", help="substitute {{placeholders}} with empty values")
    rd.set_defaults(func=cmd_render)

    t = sub.add_parser("test-pattern", help="print the calibration label")
    print_opts(t)
    t.set_defaults(func=cmd_test)

    sub.add_parser("status", help="query the printer and loaded media").set_defaults(func=cmd_status)
    sub.add_parser("devices", help="list Brother USB devices").set_defaults(func=cmd_devices)
    return p


def main(argv: Optional[List[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.cmd:
        args.func, args.file = cmd_gui, None
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
