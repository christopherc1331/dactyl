#!/usr/bin/env python3
"""Save and restore the Dactyl Manuform's Vial key layout from a file.

  dactyl.py save [file]   keyboard -> file
  dactyl.py diff [file]   show keys where the keyboard differs from the file
  dactyl.py load [file]   file -> keyboard (backs the keyboard up first)

The file defaults to layout.json next to this script. It covers the key
layers only, not macros, tap dance or combos.
"""
import glob
import json
import lzma
import os
import re
import select
import struct
import sys
from datetime import datetime

VID, PID = 0x444D, 0x3536
MSG = 32
HERE = os.path.dirname(os.path.abspath(__file__))
DEFAULT_FILE = os.path.join(HERE, 'layout.json')

# Keycode numbering used by Vial protocol < 6 (what this firmware speaks).
NAMES = {0x00: 'KC_NO', 0x01: 'KC_TRNS'}
NAMES.update({0x04 + i: f'KC_{c}' for i, c in enumerate('ABCDEFGHIJKLMNOPQRSTUVWXYZ')})
NAMES.update({0x1E + i: f'KC_{c}' for i, c in enumerate('1234567890')})
NAMES.update({0x28 + i: f'KC_{n}' for i, n in enumerate(
    'ENT ESC BSPC TAB SPC MINS EQL LBRC RBRC BSLS NUHS SCLN QUOT GRV COMM '
    'DOT SLSH CAPS F1 F2 F3 F4 F5 F6 F7 F8 F9 F10 F11 F12 PSCR SLCK PAUS '
    'INS HOME PGUP DEL END PGDN RGHT LEFT DOWN UP NLCK PSLS PAST PMNS PPLS '
    'PENT P1 P2 P3 P4 P5 P6 P7 P8 P9 P0 PDOT NUBS APP'.split())})
NAMES.update({0x7A + i: f'KC_{n}' for i, n in enumerate('UNDO CUT COPY PSTE'.split())})
NAMES.update({0xA8 + i: f'KC_{n}' for i, n in enumerate(
    'MUTE VOLU VOLD MNXT MPRV MSTP MPLY'.split())})
NAMES.update({0xE0 + i: f'KC_{n}' for i, n in enumerate(
    'LCTL LSFT LALT LGUI RCTL RSFT RALT RGUI'.split())})
NAMES[0x5C00] = 'RESET'
CODES = {name: code for code, name in NAMES.items()}
MODS = {'LCTL': 0x0100, 'LSFT': 0x0200, 'LALT': 0x0400, 'LGUI': 0x0800}
MOD_NAMES = {bits: name for name, bits in MODS.items()}


def name_of(code):
    if code in NAMES:
        return NAMES[code]
    if 0x5100 <= code <= 0x511F:
        return f'MO({code & 0x1F})'
    if code & 0xFF00 in MOD_NAMES and code & 0xFF in NAMES and code & 0xFF > 1:
        return f'{MOD_NAMES[code & 0xFF00]}({NAMES[code & 0xFF]})'
    return f'0x{code:04x}'


def code_of(name):
    if name in CODES:
        return CODES[name]
    m = re.fullmatch(r'MO\((\d+)\)', name)
    if m:
        return 0x5100 | int(m[1])
    m = re.fullmatch(r'(LCTL|LSFT|LALT|LGUI)\((\w+)\)', name)
    if m and m[2] in CODES:
        return MODS[m[1]] | CODES[m[2]]
    if re.fullmatch(r'0x[0-9a-fA-F]{1,4}', name):
        return int(name, 16)
    sys.exit(f'unknown key name: {name}')


def find_raw_hid():
    for path in sorted(glob.glob('/sys/class/hidraw/hidraw*')):
        try:
            uevent = open(f'{path}/device/uevent').read()
            rdesc = open(f'{path}/device/report_descriptor', 'rb').read()
        except OSError:
            continue
        if f'{VID:08X}:{PID:08X}' not in uevent:
            continue
        # usage page 0xFF60, usage 0x61 is the VIA/Vial raw channel
        if rdesc.startswith(bytes([0x06, 0x60, 0xFF, 0x09, 0x61])):
            return '/dev/' + os.path.basename(path)
    sys.exit('keyboard not found, is it plugged in?')


class Keyboard:
    def __init__(self):
        self.fd = os.open(find_raw_hid(), os.O_RDWR)
        ident = self.send(0xFE, 0x00)
        self.vial_protocol = struct.unpack('<I', ident[0:4])[0]
        self.uid = struct.unpack('<Q', ident[4:12])[0]
        if self.vial_protocol >= 6:
            sys.exit('firmware uses the newer keycode numbering, '
                     'the name table in this script needs updating first')
        self.layers = self.send(0x11)[1]
        definition = self.definition()
        self.name = definition['name']
        self.rows = definition['matrix']['rows']
        self.cols = definition['matrix']['cols']

    def send(self, *data):
        msg = bytes(data).ljust(MSG, b'\x00')
        os.write(self.fd, b'\x00' + msg)
        ready, _, _ = select.select([self.fd], [], [], 2)
        if not ready:
            raise TimeoutError(f'no reply to {msg[:4].hex()}')
        return os.read(self.fd, MSG)

    def definition(self):
        size = struct.unpack('<I', self.send(0xFE, 0x01)[0:4])[0]
        blob = b''
        block = 0
        while len(blob) < size:
            blob += self.send(0xFE, 0x02, *struct.pack('<I', block))
            block += 1
        return json.loads(lzma.decompress(blob[:size]))

    def read_keymap(self):
        total = self.layers * self.rows * self.cols * 2
        buf = b''
        while len(buf) < total:
            n = min(28, total - len(buf))
            buf += self.send(0x12, *struct.pack('>H', len(buf)), n)[4:4 + n]
        codes = struct.unpack(f'>{total // 2}H', buf)
        per_layer = self.rows * self.cols
        return [
            [list(codes[l * per_layer + r * self.cols:
                        l * per_layer + (r + 1) * self.cols])
             for r in range(self.rows)]
            for l in range(self.layers)
        ]

    def set_key(self, layer, row, col, code):
        self.send(0x05, layer, row, col, code >> 8, code & 0xFF)


def write_file(path, kb, keymap):
    lines = [
        '{',
        f' "keyboard": {json.dumps(kb.name)},',
        f' "uid": "{kb.uid:#x}",',
        ' "layers": [',
    ]
    for l, layer in enumerate(keymap):
        names = [[name_of(code) for code in row] for row in layer]
        width = max(len(n) for row in names for n in row) + 3
        lines.append('  [')
        for r, row in enumerate(names):
            cells = ''.join((json.dumps(n) + ',').ljust(width) for n in row)
            lines.append(f'   [{cells.rstrip().rstrip(",")}]'
                         + (',' if r < len(names) - 1 else ''))
        lines.append('  ]' + (',' if l < len(keymap) - 1 else ''))
    lines += [' ]', '}', '']
    with open(path, 'w') as f:
        f.write('\n'.join(lines))


def read_file(path, kb):
    data = json.load(open(path))
    if int(data['uid'], 16) != kb.uid:
        sys.exit(f'{path} was saved from a different keyboard')
    layers = data['layers']
    if (len(layers) != kb.layers
            or any(len(layer) != kb.rows for layer in layers)
            or any(len(row) != kb.cols for layer in layers for row in layer)):
        sys.exit(f'{path} does not match the keyboard: expected '
                 f'{kb.layers} layers of {kb.rows}x{kb.cols}')
    return [[[code_of(n) for n in row] for row in layer] for layer in layers]


def differences(current, wanted):
    return [
        (l, r, c, current[l][r][c], wanted[l][r][c])
        for l in range(len(wanted))
        for r in range(len(wanted[l]))
        for c in range(len(wanted[l][r]))
        if current[l][r][c] != wanted[l][r][c]
    ]


def show(diffs):
    for l, r, c, have, want in diffs:
        print(f'  layer {l} key {r},{c}: {name_of(have)} -> {name_of(want)}')


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ('save', 'diff', 'load'):
        sys.exit(__doc__)
    command = sys.argv[1]
    path = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_FILE
    kb = Keyboard()
    current = kb.read_keymap()

    if command == 'save':
        write_file(path, kb, current)
        print(f'saved {kb.name} to {path}')
        return

    diffs = differences(current, read_file(path, kb))
    if not diffs:
        print('keyboard already matches the file')
        return
    if command == 'diff':
        print(f'{len(diffs)} keys differ (keyboard -> file):')
        show(diffs)
        return

    backup_dir = os.path.join(HERE, 'backups')
    os.makedirs(backup_dir, exist_ok=True)
    backup = os.path.join(
        backup_dir, datetime.now().strftime('%Y-%m-%d_%H%M%S') + '.json')
    write_file(backup, kb, current)
    print(f'backed up the keyboard to {backup}')
    print(f'writing {len(diffs)} keys:')
    show(diffs)
    for l, r, c, _, want in diffs:
        kb.set_key(l, r, c, want)
    failed = differences(kb.read_keymap(), read_file(path, kb))
    if failed:
        print(f'{len(failed)} keys did not take (keyboard -> file):')
        show(failed)
        sys.exit(1)
    print('done, keyboard matches the file')


if __name__ == '__main__':
    main()
