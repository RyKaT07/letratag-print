# LetraTag Print

Print text labels on a **DYMO LetraTag LT-200B** from a computer, without the LT Connect
phone app. macOS and Windows.

DYMO ships this printer as Bluetooth only, paired with a mobile app, and its desktop
software (DYMO Connect) does not support the model at all. The BLE protocol is documented,
so a desktop app is possible anyway.

## Install

Grab the build for your system from [Releases](../../releases).

**macOS**: the app is not notarised by Apple, so Gatekeeper blocks the first launch with
*"Apple could not verify LetraTag Print.app is free of malware"*. Right clicking and
picking *Open* no longer helps, Apple removed that path in macOS 15. Two ways through:

*From the terminal, one line, installs and unblocks:*

```sh
cd ~/Downloads && unzip -q -o LetraTag-Print-macos.zip -d /Applications \
  && xattr -dr com.apple.quarantine "/Applications/LetraTag Print.app"
```

*Without the terminal:* unzip, drag the app into Applications, double click it, dismiss the
warning, then open **System Settings > Privacy & Security**, scroll to the bottom and click
**Open Anyway** next to the message about the blocked app.

Either way macOS then asks once for Bluetooth access. Notarisation would remove this step
entirely but needs a paid Apple developer account.

**Windows**: run `LetraTag-Print.exe`. SmartScreen shows a warning, click *More info*, then
*Run anyway*. Needs Windows 10 build 16299 or newer for the Bluetooth stack.

## Use

Switch the printer on, type the text, pick a size, click **Print** (or press Enter).
The `≈ 42 mm of tape` line tells you how much tape a label will eat before any of it
comes out.

### When nothing comes out

| What you see | Cause |
|---|---|
| `no printer found` | printer off, out of range, or still held by the phone app |
| `no tape cassette` | no cassette |
| gears turn, tape stays blank | lid is open, the printer does not report this as an error |
| faint print | weak batteries, one flat cell out of four is enough |

## Hardware limits

The printable area is 30 pixels out of the full 12 mm tape, about 3.8 mm of character
height at 200 DPI. The `large` size fills all of it, there is no more to be had, and the
official app is bound by exactly the same limit. The blank margins above and below the
text cannot be removed.

## Command line

The same binary works as a CLI when given arguments:

```
letratag "NW2.2/+1/VEL01/N"      # print, large size
letratag -s s -n 3 "CO2 room 4"  # small, three copies
letratag -p "test"               # draw it in the terminal, print nothing
letratag                         # open the window
```

`\n` in the text starts a second line, both lines share the same 30 px.

## Build

```
uv sync --group build
uv run python letratag.py --autotest
uv run pyinstaller --noconfirm letratag.spec
```

Output lands in `dist/`. CI builds both systems on a tag push (`v*`); there is no cross
compiling, each system builds on its own runner.

## How it works

The printer exposes a GATT service `be3dd650-2b3d-42f1-99c1-f0f749dd0678`. The wire format,
directives, 500 byte chunking and the 1-bit image layout, was reverse engineered and
documented in [ysfchn/dymo-bluetooth](https://github.com/ysfchn/dymo-bluetooth), which this
app uses as its transport library. What lives here is the text to 30 px bitmap rendering
and the UI.
