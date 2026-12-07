#!/usr/bin/env python3
"""Save and restore the Dactyl Manuform's Vial key layout from a file.

  dactyl.py save [file]   keyboard -> file
  dactyl.py diff [file]   show keys where the keyboard differs from the file
  dactyl.py load [file]   file -> keyboard (backs the keyboard up first)
  dactyl.py draw [file]   file -> images/layerN.svg (keyboard not needed)

The file defaults to layout.json next to this script. It covers the key
layers only, not macros, tap dance or combos.
"""
import glob
import html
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
NAMES.update({0x5CC2 + i: f'RGB_{n}' for i, n in enumerate(
    'TOG MOD RMOD HUI HUD SAI SAD VAI VAD'.split())})
CODES = {name: code for code, name in NAMES.items()}
MODS = {'LCTL': 0x0100, 'LSFT': 0x0200, 'LALT': 0x0400, 'LGUI': 0x0800}
MOD_NAMES = {bits: name for name, bits in MODS.items()}

# What draw prints on a key. Names missing here fall back to the name itself.
LABELS = {
    'KC_ENT': 'Enter', 'KC_ESC': 'Esc', 'KC_BSPC': 'Bksp', 'KC_TAB': 'Tab',
    'KC_SPC': 'Space', 'KC_MINS': '-', 'KC_EQL': '=', 'KC_LBRC': '[',
    'KC_RBRC': ']', 'KC_BSLS': '\\', 'KC_SCLN': ';', 'KC_QUOT': "'",
    'KC_GRV': '`', 'KC_COMM': ',', 'KC_DOT': '.', 'KC_SLSH': '/',
    'KC_CAPS': 'Caps Lock', 'KC_PSCR': 'Print Screen', 'KC_SLCK': 'Scroll Lock',
    'KC_PAUS': 'Pause', 'KC_INS': 'Insert', 'KC_HOME': 'Home',
    'KC_PGUP': 'Page Up', 'KC_DEL': 'Del', 'KC_END': 'End',
    'KC_PGDN': 'Page Down', 'KC_RGHT': '→', 'KC_LEFT': '←', 'KC_DOWN': '↓',
    'KC_UP': '↑', 'KC_UNDO': 'Undo', 'KC_CUT': 'Cut', 'KC_COPY': 'Copy',
    'KC_PSTE': 'Paste', 'KC_MUTE': 'Mute', 'KC_VOLU': 'Vol +',
    'KC_VOLD': 'Vol -', 'KC_MNXT': 'Next', 'KC_MPRV': 'Prev',
    'KC_MSTP': 'Stop', 'KC_MPLY': 'Play', 'KC_LCTL': 'Ctrl',
    'KC_LSFT': 'Shift', 'KC_LALT': 'Alt', 'KC_LGUI': 'Super',
    'KC_RCTL': 'Ctrl', 'KC_RSFT': 'Shift', 'KC_RALT': 'Alt',
    'KC_RGUI': 'Super', 'RESET': 'Reset', 'RGB_TOG': 'Light On/Off',
    'RGB_MOD': 'Light Mode', 'RGB_RMOD': 'Light Mode-', 'RGB_HUI': 'Hue +',
    'RGB_HUD': 'Hue -', 'RGB_SAI': 'Sat +', 'RGB_SAD': 'Sat -',
    'RGB_VAI': 'Bright +', 'RGB_VAD': 'Bright -',
}
SHIFTED = dict(zip(
    'KC_1 KC_2 KC_3 KC_4 KC_5 KC_6 KC_7 KC_8 KC_9 KC_0 KC_MINS KC_EQL '
    'KC_LBRC KC_RBRC KC_BSLS KC_SCLN KC_QUOT KC_GRV KC_COMM KC_DOT '
    'KC_SLSH'.split(),
    '!@#$%^&*()_+{}|:"~<>?'))

# Where each matrix position sits, in key widths. Both thumb clusters are
# drawn rotated around an anchor, so their keys are relative to it.
UNIT, KEY, PAD, TOP = 58, 52, 20, 48
LEFT_STAGGER = [0.45, 0.3, 0.15, 0, 0.15, 0.3]
RIGHT_STAGGER = [0.3, 0.15, 0, 0.15, 0.3, 0.45]
RIGHT_X = 10.65
FLAT_KEYS = {(4, 2): (2, 4.15), (4, 3): (3, 4),
             (10, 2): (RIGHT_X + 2, 4), (10, 3): (RIGHT_X + 3, 4.15)}
for _r in range(4):
    for _c in range(6):
        FLAT_KEYS[_r, _c] = (_c, _r + LEFT_STAGGER[_c])
        FLAT_KEYS[_r + 6, _c] = (RIGHT_X + _c, _r + RIGHT_STAGGER[_c])
THUMBS = [
    ((5.15, 4.5), 15, {(4, 4): (0, 0), (5, 5): (1, 0), (5, 3): (2, 0),
                       (5, 4): (1, 1), (5, 2): (2, 1)}),
    ((11.5, 4.5), -15, {(11, 2): (-3, 0), (11, 0): (-2, 0), (10, 1): (-1, 0),
                        (11, 3): (-3, 1), (11, 1): (-2, 1)}),
]
STYLE = '''
  text { font-family: system-ui, -apple-system, "Segoe UI", sans-serif; text-anchor: middle; fill: #1f2328; }
  .title { font-size: 18px; font-weight: 600; text-anchor: start; }
  .pos { font-size: 9px; text-anchor: start; fill: #8b949e; }
  .key { fill: #ffffff; stroke: #c4cad3; }
  .empty { fill: #eef0f3; stroke: #d5dae1; stroke-dasharray: 3 3; }
  .layer { fill: #dbe9ff; stroke: #5b8def; }
  .reset { fill: #ffe3e0; stroke: #e5534b; }
'''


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


def label_of(name):
    if name in ('KC_TRNS', 'KC_NO'):
        return ''
    m = re.fullmatch(r'MO\((\d+)\)', name)
    if m:
        return f'Layer {m[1]}'
    m = re.fullmatch(r'(LCTL|LSFT|LALT|LGUI)\((\w+)\)', name)
    if m:
        if m[1] == 'LSFT' and m[2] in SHIFTED:
            return SHIFTED[m[2]]
        return f'{LABELS["KC_" + m[1]]}+{label_of(m[2])}'
    if name in LABELS:
        return LABELS[name]
    return name[3:] if name.startswith('KC_') else name


def key_svg(name, row, col, x, y):
    label = label_of(name)
    kind = ('empty' if not label else 'layer' if name.startswith('MO(')
            else 'reset' if name == 'RESET' else 'key')
    out = [f'<rect class="{kind}" x="{x:.1f}" y="{y:.1f}" '
           f'width="{KEY}" height="{KEY}" rx="7"/>',
           f'<text class="pos" x="{x + 5:.1f}" y="{y + 12:.1f}">'
           f'{row},{col}</text>']
    lines = [label] if len(label) <= 6 or ' ' not in label else label.split(' ', 1)
    size = (18 if len(label) == 1 else 15 if len(label) <= 3
            else 12 if len(lines) == 1 else 11)
    first = y + (39 if size > 12 else 37 if len(lines) == 1 else 31)
    for i, line in enumerate(lines if label else []):
        out.append(f'<text x="{x + KEY / 2:.1f}" y="{first + i * 13:.1f}" '
                   f'font-size="{size}">{html.escape(line)}</text>')
    return '\n'.join(out)


def layer_svg(index, layer):
    width = round(16.65 * UNIT + 2 * PAD)
    height = round(TOP + 7.05 * UNIT + PAD)
    parts = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" '
        f'height="{height}" viewBox="0 0 {width} {height}">',
        f'<style>{STYLE}</style>',
        f'<rect width="{width}" height="{height}" rx="12" fill="#f6f7f9"/>',
        f'<text class="title" x="{PAD}" y="30">Layer {index}</text>',
    ]
    for (r, c), (x, y) in sorted(FLAT_KEYS.items()):
        parts.append(key_svg(layer[r][c], r, c, PAD + x * UNIT, TOP + y * UNIT))
    for (ax, ay), angle, cluster in THUMBS:
        parts.append(f'<g transform="translate({PAD + ax * UNIT:.1f} '
                     f'{TOP + ay * UNIT:.1f}) rotate({angle})">')
        for (r, c), (x, y) in cluster.items():
            parts.append(key_svg(layer[r][c], r, c, x * UNIT, y * UNIT))
        parts.append('</g>')
    parts.append('</svg>')
    return '\n'.join(parts) + '\n'


def draw(path):
    out_dir = os.path.join(HERE, 'images')
    os.makedirs(out_dir, exist_ok=True)
    for index, layer in enumerate(json.load(open(path))['layers']):
        target = os.path.join(out_dir, f'layer{index}.svg')
        with open(target, 'w') as f:
            f.write(layer_svg(index, layer))
        print(f'drew {target}')


def main():
    if len(sys.argv) < 2 or sys.argv[1] not in ('save', 'diff', 'load', 'draw'):
        sys.exit(__doc__)
    command = sys.argv[1]
    path = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_FILE
    if command == 'draw':
        draw(path)
        return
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
