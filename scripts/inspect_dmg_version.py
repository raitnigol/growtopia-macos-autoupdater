#!/usr/bin/env python3
"""Read Growtopia bundle metadata from a DMG with 7-Zip; never run game code."""
import json
from pathlib import Path
import plistlib
import shutil
import subprocess
import sys
import tempfile

sevenzip = shutil.which('7zz') or shutil.which('7z')
if not sevenzip:
    raise SystemExit('7-Zip is required for read-only DMG inspection')
image = Path(sys.argv[1]).resolve()


def bundle_info(archive):
    listing = subprocess.check_output([sevenzip, 'l', '-slt', str(archive)], stderr=subprocess.DEVNULL, text=True)
    matches = [line[7:] for line in listing.splitlines() if line.startswith('Path = ') and
               (line[7:] == 'Growtopia.app/Contents/Info.plist' or
                line[7:].endswith('/Growtopia.app/Contents/Info.plist'))]
    if not matches:
        return None
    if len(matches) != 1:
        raise RuntimeError('Multiple Growtopia bundle plists found')
    content = subprocess.check_output([sevenzip, 'x', '-so', str(archive), matches[0]], stderr=subprocess.DEVNULL)
    # HFS archive extraction can append fork/padding data after the XML
    # document. Read the complete plist document, not any following bytes.
    closing = content.find(b'</plist>')
    if b'<?xml' in content[:64] and closing >= 0:
        end = closing + len(b'</plist>')
        print('Info.plist XML document bytes: '+str(end)+'; trailing archive bytes: '+str(len(content)-end))
        content = content[:end]
    return plistlib.loads(content)


info = bundle_info(image)
if info is None:
    with tempfile.TemporaryDirectory(prefix='gt-dmg-read-') as temporary:
        # DMGs commonly contain an HFS filesystem rather than direct bundle entries.
        subprocess.run([sevenzip, 'x', '-y', '-o'+temporary, str(image)], check=True, stdout=subprocess.DEVNULL)
        for filesystem in Path(temporary).rglob('*'):
            if not filesystem.is_file() or filesystem.suffix.lower() not in ('.hfs', '.apfs', '.img'):
                continue
            try:
                info = bundle_info(filesystem)
            except subprocess.CalledProcessError:
                continue
            if info is not None:
                break
if info is None:
    raise SystemExit('Growtopia.app/Contents/Info.plist was not found in the image')
print('LIVE WEBSITE BUNDLE METADATA: '+json.dumps({key: info.get(key) for key in
      ('CFBundleIdentifier', 'CFBundleShortVersionString', 'CFBundleVersion')}, sort_keys=True))
print('LIVE WEBSITE BUNDLE VERSION: '+str(info.get('CFBundleShortVersionString') or info.get('CFBundleVersion') or 'not provided'))
print('Inspection only: the game was not installed or launched.')
