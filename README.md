# dactyl

My Dactyl Manuform 5x6 key layout, saved as a file, plus a script that writes it
back to the keyboard. The keyboard runs Vial firmware and sometimes forgets its
layout. This puts it back without opening Vial.

## The keyboard lost its layout

1. Plug the keyboard in.
2. Run:

   ```
   python3 dactyl.py load
   ```

3. It prints the keys it changed and ends with `done, keyboard matches the file`.

That's it. Nothing to install, it only needs Python 3 on Linux.

If it keeps happening, plug the USB cable into the other half and run the same
command once. Each half of a split keyboard stores its own copy of the layout
and the half that's plugged into the computer is the one that gets used, so a
half that was never set up shows the stock layout.

## Commands

| Command | What it does |
| --- | --- |
| `python3 dactyl.py load` | Writes `layout.json` to the keyboard. Backs up what was on the keyboard first, into `backups/` |
| `python3 dactyl.py diff` | Shows the keys where the keyboard differs from `layout.json`. Changes nothing |
| `python3 dactyl.py save` | Reads the keyboard and overwrites `layout.json` with it |
| `python3 dactyl.py draw` | Redraws the pictures in `images/` from `layout.json`. The keyboard doesn't need to be plugged in |

Each one takes an optional file path, for example
`python3 dactyl.py load backups/2026-12-07_095021.json` to go back to an old
backup.

## The layout

These pictures are drawn from `layout.json`, so they show what `load` puts on
the keyboard.

- A white key does what its label says.
- A grey dashed key is empty on that layer, so it does whatever the same key
  does on layer 0.
- A blue key switches layers while it's held.
- The red key puts the keyboard into firmware flashing mode.

Layer 0 is normal typing.

![Layer 0](images/layer0.svg)

Layer 1 is on while the blue `Layer 1` key is held.

![Layer 1](images/layer1.svg)

Layer 3 is on while the blue `Layer 3` key on layer 1 is also held.

![Layer 3](images/layer3.svg)

Layer 2 is still stored on the keyboard but no key switches to it.

![Layer 2](images/layer2.svg)

## Changing a key

Either way works:

- Edit `layout.json`, then run `load`.
- Change it in Vial, then run `save` so the file matches the keyboard.

Then run `draw` to update the pictures, and commit so the repo always has the
layout I want.

## Reading layout.json

The small grey number in the corner of every key in the pictures above is that
key's address in `layout.json`. `4,3` means line 4, position 3 of a layer,
counting both from 0.

There are 4 layers in the file, in order. Each layer is 12 lines and each line
has 6 keys. So to change the key marked `7,2` on layer 1, go to the second
layer, find its line 7 (the eighth line) and change position 2 (the third key).

Positions that don't appear in the pictures (like `4,0` or `10,5`) have no
physical key. Leave them alone.

Key names are the QMK ones:

| Name | Meaning |
| --- | --- |
| `KC_A`, `KC_1`, `KC_F9`, `KC_ENT` ... | A plain key |
| `KC_TRNS` | Transparent, uses the key from the layer below (the triangle in Vial) |
| `KC_NO` | Does nothing |
| `MO(1)` | Hold to switch to layer 1 |
| `LSFT(KC_1)` | Shift + 1. `LCTL`, `LALT` and `LGUI` work the same way |
| `RESET` | Puts the keyboard into firmware flashing mode |
| `RGB_TOG`, `RGB_HUI` ... | The lighting keys on layer 3 |
| `0x1234` | A key the script has no name for. Leave as is |

The layers:

- Layer 0: normal typing.
- Layer 1: hold `MO(1)` (`4,3`). Symbols, F1 to F12, copy and paste, home and end.
- Layer 2: nothing switches to it.
- Layer 3: hold `MO(3)` (`5,5`) while on layer 1. Media and lighting keys.

## If something goes wrong

- `keyboard not found, is it plugged in?` Check the cable. On a new computer the
  keyboard also needs the Vial udev rule before the script is allowed to talk to
  it. Run this once, then unplug and replug the keyboard:

  ```
  export USER_GID=`id -g`; sudo --preserve-env=USER_GID sh -c 'echo "KERNEL==\"hidraw*\", SUBSYSTEM==\"hidraw\", ATTRS{serial}==\"*vial:f64c2b3c*\", MODE=\"0660\", GROUP=\"$USER_GID\", TAG+=\"uaccess\", TAG+=\"udev-acl\"" > /etc/udev/rules.d/59-vial.rules && udevadm control --reload && udevadm trigger'
  ```

- `keys did not take` The keyboard refused some keys. It lists which ones. Set
  those in Vial (it may ask to unlock the keyboard first), then run `diff` to
  check.
- `firmware uses the newer keycode numbering` The firmware was updated and the
  key numbers changed. The name table at the top of `dactyl.py` needs updating
  before `load` is safe to use.
- `was saved from a different keyboard` The file came from another keyboard, so
  the script won't write it.
- A `load` made things worse. Every `load` saves the previous state in
  `backups/` first. Load the newest file from there.

## What it doesn't cover

Only the keys on each layer. Macros, tap dance and combos are not saved. The
layout doesn't use any today.
