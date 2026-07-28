# -*- mode: python ; coding: utf-8 -*-
import sys

a = Analysis(["letratag.py"], hiddenimports=["dymo_bluetooth"], noarchive=False)
pyz = PYZ(a.pure)

if sys.platform == "darwin":
    # onedir + BUNDLE: macOS ties the Bluetooth grant to the bundle ID, and a onefile
    # build unpacks to a fresh directory on every launch, losing that grant.
    exe = EXE(pyz, a.scripts, exclude_binaries=True, name="LetraTag Print", console=False)
    coll = COLLECT(exe, a.binaries, a.datas, name="LetraTag Print")
    app = BUNDLE(
        coll,
        name="LetraTag Print.app",
        bundle_identifier="com.github.rykat07.letratag",
        info_plist={
            "CFBundleShortVersionString": "1.0.0",
            "LSMinimumSystemVersion": "11.0",
            "NSHighResolutionCapable": True,
            # Without these macOS kills Bluetooth access with no visible error.
            "NSBluetoothAlwaysUsageDescription": "Connects to the DYMO LetraTag label printer.",
            "NSBluetoothPeripheralUsageDescription": "Connects to the DYMO LetraTag label printer.",
        },
    )
else:
    # Windows: a single .exe to download and run, no folder next to it.
    # No space in the name, GitHub turns spaces into dots in release asset names.
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [], name="LetraTag-Print", console=False)
