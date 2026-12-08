# qllabel

A native Linux label designer and printer for the **Brother QL-700**, built for **62 x 100 mm die-cut labels** (DK-11202 and compatibles). No Wine, no Brother driver, no CUPS: it talks to the printer directly over USB using Brother's published raster command protocol.

- Clean Qt (PySide6) designer: text, QR codes, barcodes (Code 128, Code 39, EAN-13/8, UPC-A, ITF), shapes, images
- WYSIWYG: the editor and the printer use the same renderer, and the Print dialog shows the 1-bit image that will be sent
- Batch printing from CSV with `{{field}}` placeholders (plus `{{date}}` and `{{n}}`)
- Undo/redo, snapping, resize handles, rotation, z-order, centering
- Prints standard **4 x 6 inch shipping labels** (PDF or image) split over two 62 x 100 mm labels
- Full command-line interface (`print`, `print-shipping`, `render`, `status`, `test-pattern`) for scripting
- Verifies the roll in the printer matches the label before printing, so you don't waste labels
- Printer's print-quality priority flag, plus an **experimental** 600 dpi feed mode (off by default; some QL-700s print it at half length)

> **Status:** the protocol layer, renderer, GUI and installer are covered by automated tests (including a byte-level encode/decode round trip and a simulated printer), but this has been developed without access to a physical QL-700. Please run the calibration print first (see below) and report anything odd.

## Showcase

`site/index.html` is an offline landing page with 2x screenshots of the complete
workflow: the designer, text inspector, CSV batch preview, printer settings,
shipping-label split and calibration label. Regenerate the images with
`python scripts/make_screenshots.py`; build the portable download with
`./scripts/make_appimage.sh` (the AppImage is copied to `site/download/`).

## Install

### Portable AppImage

The application can be built as a single-file x86_64 AppImage (Python, Qt and
qllabel in one file, no system install):

```bash
./scripts/make_appimage.sh
# -> dist/qllabel-<version>-x86_64.AppImage
chmod +x dist/qllabel-*-x86_64.AppImage
./dist/qllabel-*-x86_64.AppImage
```

An AppImage cannot install the USB permission rule itself, so run this once (it
is the same rule `install.sh` uses):

```bash
sudo tee /etc/udev/rules.d/70-brother-ql.rules >/dev/null <<'EOF'
SUBSYSTEM=="usb", ATTR{idVendor}=="04f9", ATTR{idProduct}=="2042", TAG+="uaccess", MODE="0660"
EOF
sudo udevadm control --reload-rules
sudo udevadm trigger --subsystem-match=usb
```

The AppImage lives at `dist/` (and is copied to `site/download/` for the
showcase page). It is intentionally not tracked in git because of its size.

### Installer

One-file installer (installs into `~/.local`, no root needed except for the udev rule):

```bash
chmod +x qllabel-0.2.4-installer.run
./qllabel-0.2.4-installer.run                 # add --install-deps on Debian/Ubuntu/Fedora/Arch to fetch system libs
```

Or from the source tree:

```bash
./install.sh            # options: --prefix DIR, --no-udev, --install-deps
```

What it does: creates a private virtualenv (`~/.local/share/qllabel/venv`), installs the app and dependencies, links `qllabel` into `~/.local/bin`, adds an application-menu entry and icon, and installs `/etc/udev/rules.d/70-brother-ql.rules` so your user can access the printer. Uninstall with `./uninstall.sh [--udev] [--purge]`.

Requirements: Python 3.9+, `libusb-1.0`, and (for Qt 6.5+ on X11) `libxcb-cursor0`. `--install-deps` handles these.

### Before first use: turn off Editor Lite

The QL-700 has an **Editor Lite** mode in which it presents itself as a USB flash drive instead of a printer. Make sure the green Editor Lite LED is **off** (hold the button until it goes out). Then replug the USB cable once after installing the udev rule.

## First print

```bash
qllabel devices          # should list 04f9:2042
qllabel status           # should say: Loaded media: 62 mm x 100 mm die-cut
qllabel test-pattern     # prints a calibration label
```

The calibration label has "TOP-LEFT" / "BOTTOM-RIGHT" markers, a big **F**, a QR code and a barcode. Hold the printed label so the text reads normally:

| What you see | Fix |
|---|---|
| Everything correct | Nothing to do |
| Upside-down | Printer > Settings > *Rotate output 180 degrees* (or `--rotate-180`) |
| Mirrored (F backwards) | Printer > Settings > *Mirror output horizontally* |
| Content cut off at an edge, or the label feeds too far/short | Open an issue with a photo; the label geometry is in `src/qllabel/media.py` |

## Using the designer

Run `qllabel` (or launch it from the menu). Add objects from the toolbar, click one to edit it in the Properties panel, drag it to move, and drag the blue square at its corner to resize. Positions and sizes are in millimetres. `Ctrl+P` prints.

Labels are saved as `.qllabel` (plain JSON, see `examples/shipping.qllabel`).

### Batch printing and variables

Put placeholders in any text, QR or barcode content:

```
{{name}}
{{street}}, {{city}}
```

In the Print dialog choose a CSV file (header row = field names); one label is printed per row, times the number of copies. Built-ins: `{{date}}` (today, ISO format) and `{{n}}` (1-based label number in the batch).

From the command line:

```bash
qllabel print examples/shipping.qllabel --csv examples/addresses.csv --copies 2
qllabel print label.qllabel --dry-run job.bin     # write the raw printer stream instead of printing
qllabel render label.qllabel preview.png --raster # 1-bit image exactly as sent to the printer
```

## Print quality and resolution

The QL-700 has 720 pins across 62 mm (300 dpi) and supports **300 x 600 dpi**
in its high-resolution mode: 600 dpi along the feed direction, 300 dpi across
the tape. qllabel now:

- sets the printer's **"give priority to print quality"** flag on every job;
- has an optional **High resolution: 600 dpi along the feed** setting
  (Printer > Settings), or use `--high-resolution` on the command line.

> **High resolution is experimental.** Some QL-700 units print this mode at
> half length (the 100 mm side comes out about 50 mm). It is off by default,
> and upgrading from 0.2.1/0.2.2 turns it off once. Use native 300 dpi unless
> you have tested the mode on your printer.

If text looks too thin or too blotchy, adjust **Black threshold** in
Printer > Settings (try 100-160). Also clean the print head with the supplied
cleaning sheet and make sure you are using genuine/compatible direct-thermal
labels - the QL-700 cannot print noticeably sharper than 300 dpi across the
label.

## 4 x 6 shipping labels

A standard carrier label is 4 x 6 inches (101.6 x 152.4 mm), which is wider
than 62 mm tape. qllabel splits it into two pieces, scales each piece to fill
the printable area, and sends them as one two-label job:

- Label 1 = top (or left) half
- Label 2 = bottom (or right) half
- Join the two labels in order on the parcel.

By default the join is moved to the nearest blank band (within 20% of the
middle) so a barcode or line of text is not sliced in half. Use
`--no-safe-split` to force an exact 50/50 split.

From the GUI: **Printer > Print 4x6 shipping label...**, then choose the PDF,
PNG or JPG.

From the command line:

```bash
qllabel print-shipping label.pdf                        # two 62 x 100 labels
qllabel print-shipping label.pdf --overlap-mm 2         # overlap the join slightly
qllabel print-shipping label.pdf --high-resolution      # sharper, slower
qllabel print-shipping label.pdf --dry-run job.bin
qllabel print-shipping label.png --pdf-page 1 --copies 2
```

From Python:

```python
from qllabel.shipping import print_shipping_label, split_shipping_label

print_shipping_label("label.pdf")                 # split + print two labels

pages = split_shipping_label("label.pdf")         # two QImages you can preview/save
```

PDF input uses `pypdfium2` (installed with qllabel); images (PNG/JPG) use Qt.
Use `--overlap-mm` if you want duplicated content on both sides of the join to
make lining the labels up easier.

## How it works

```
 .qllabel (JSON) -> Qt scene (items.py) -> 300 dpi image -> 1-bit bitmap -> rotate/pad to 720 pins
                                                                   -> PackBits raster rows (raster.py)
                                                                   -> libusb bulk transfer (transport.py)
```

- **Geometry (QL-700, 300 dpi):** the head has 720 pins (90 bytes per row). A 62 mm label prints 696 dots across, centred with 12 blank pins each side. The 62 x 100 mm die-cut label is 1109 rows long at 300 dpi (2218 rows in 600 dpi high-resolution mode). Landscape designs (1109 x 696) are rotated 90 degrees clockwise before sending.
- **Command stream** (per Brother's QL-700 raster command reference): 200 x `0x00` to flush, `ESC @` initialise, `ESC i S` status request (32-byte reply), then per page `ESC i z` (media type/size/row count), `ESC i M` (auto cut), `ESC i A` (cut every label), `ESC i d` (margin 0 for die-cut), one `g` line per raster row, and `0x0C` / `0x1A` to print. The QL-700 uses uncompressed rows by default; PackBits compression and the expanded-mode `ESC i K` command can be enabled in Settings for newer models.
- **Safety checks:** before sending, the app reads the printer status and refuses to print if the loaded roll is not 62 mm x 100 mm die-cut (disable in Settings if you use a compatible roll that reports differently), and surfaces printer errors (cover open, no media, jam).
- **Connection backends:** direct USB via libusb (default), or the kernel `usblp` device file (`/dev/usb/lp0`) - choose in Printer > Settings.

### Project layout

```
src/qllabel/
  media.py      label sizes and head geometry
  raster.py     command encoder + PackBits
  status.py     32-byte status parser
  transport.py  libusb and /dev/usb/lpN transports
  printer.py    status check, send, wait for completion
  model.py      document format and {{variable}} substitution
  items.py      label objects and their drawing code (shared by editor and renderer)
  render.py     document -> 1-bit rows; calibration label
  shipping.py   4 x 6 shipping label -> two label-sized rasters
  cli.py        command line
  gui/          main window, properties panel, dialogs, theme, icons, worker thread
tests/          pytest suite (encoder, simulated printer, renderer, GUI smoke tests)
site/           offline showcase page with generated screenshots and AppImage download
packaging/      udev rule, desktop entry
scripts/make_installer.sh   builds dist/qllabel-<ver>-installer.run
scripts/make_appimage.sh    builds a portable dist/qllabel-<ver>-x86_64.AppImage
scripts/make_screenshots.py regenerates the 2x screenshots used by site/index.html
```

Development:

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -e '.[dev]'
pytest                       # runs headless (QT_QPA_PLATFORM=offscreen)
make installer
python scripts/make_screenshots.py   # regenerate site/images/*.png
```

## Troubleshooting

- **"Printer 04f9:2042 not found"** - power, cable, and the Editor Lite LED (must be off). `lsusb | grep 04f9` should show the printer.
- **"Permission denied opening the USB device"** - the udev rule is not active: re-run `install.sh`, replug the printer, and make sure you are logged in on a local desktop session. As a fallback use the *Kernel device file* backend and add yourself to the `lp` group.
- **"No status reply"** - the printer is off, asleep, or in Editor Lite mode. Power-cycle it.
- **"The printer has ... loaded"** - the roll doesn't match the label. Load 62 x 100 mm die-cut labels, or switch the label type in the toolbar.
- **Fonts look different from the screen** - labels print what the editor renders; install the fonts you want via your distro (`fc-list` shows what Qt can use).

## Limitations / roadmap

- Only the QL-700 and two 62 mm die-cut sizes (62 x 100, 62 x 29) are defined. Other QL media are a few lines in `media.py`, but continuous rolls need extra handling (media type `0x0A`, margins).
- Importing Brother's `.lbx` / `.lbl` files is not implemented. `.lbx` is a zip of XML plus bitmaps and is a reasonable future addition.
- Two-colour (red/black) printing is not supported.

## Legal

qllabel is an independent project, not affiliated with or endorsed by Brother Industries, Ltd. "Brother", "P-touch" and "QL-700" are trademarks of their owner. It contains no Brother software, fonts or artwork; printing uses the raster command protocol Brother documents for developers. Licensed under the MIT License.
