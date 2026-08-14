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

Sizes are `small`, `medium` and `large`, or pick `exact` and set the height in pixels
yourself, anywhere from 6 up to the 30 the print head has.

### Several labels at once

A semicolon starts a new label. `1S1;1S2;1S3` comes out as one strip with a blank gap
between each, wide enough to cut with scissors. Two semicolons make a wider gap, so
`1S1;;1S2` if you want more room, and the readout shows the total tape and label count
before you commit to it.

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

That band also sits **low on the tape**, not in the middle of it, and no software can move
it: the head only covers those 30 rows. Text shorter than the full band is therefore pushed
to the top of the band rather than centred in it, which is as high up the tape as it goes.

Check where the band lands on your printer:

```
letratag --calibrate
```

That prints three bars, at the top, middle and bottom of the printable band. Evenly spaced
bars mean the 30 rows map onto the head correctly. If they are not, `-y N` pushes the text
down by N rows.

## Command line

The same binary works as a CLI when given arguments:

```
letratag "NW2.2/+1/VEL01/N"    # print, large size
letratag 1S1 1S2 1S3           # one strip, gaps to cut between
letratag -g 15 1S1 1S2         # wider gaps, in millimetres
letratag -s s "CO2 room 4"     # small
letratag -s 24 "CO2 room 4"    # exactly 24 px tall, out of 30
letratag -p "test"             # draw it in the terminal, print nothing
letratag                       # open the window
```

`\n` in the text starts a second line, both lines share the same 30 px and are centred
against each other.

There is no copies option on purpose. The tape gets cut by hand between labels, so a second
copy is one more click either way. Repeat the label instead: `letratag 1S1 1S1 1S1`.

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
