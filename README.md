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

Each one takes an optional file path, for example
`python3 dactyl.py load backups/2026-12-07_095021.json` to go back to an old
backup.

## Changing a key

Either way works:

- Edit `layout.json`, then run `load`.
- Change it in Vial, then run `save` so the file matches the keyboard.

Commit `layout.json` afterwards so the repo always has the layout I want.

## Reading layout.json

There are 4 layers. Each layer is 12 lines and each line has 6 keys. The line
number and the position in the line say which physical key it is. Here is where
each `line,position` sits on the keyboard, counting both from 0:

```
left half                              right half

0,0  0,1  0,2  0,3  0,4  0,5           6,0  6,1  6,2  6,3  6,4  6,5
1,0  1,1  1,2  1,3  1,4  1,5           7,0  7,1  7,2  7,3  7,4  7,5
2,0  2,1  2,2  2,3  2,4  2,5           8,0  8,1  8,2  8,3  8,4  8,5
3,0  3,1  3,2  3,3  3,4  3,5           9,0  9,1  9,2  9,3  9,4  9,5
          4,2  4,3                               10,2 10,3

thumbs                4,4  5,5  5,3    11,2 11,0 10,1
                           5,4  5,2    11,3 11,1
```

Positions that are not on this map (like `4,0` or `10,5`) have no physical key.
Leave them alone.

Key names are the QMK ones:

| Name | Meaning |
| --- | --- |
| `KC_A`, `KC_1`, `KC_F9`, `KC_ENT` ... | A plain key |
| `KC_TRNS` | Transparent, uses the key from the layer below (the triangle in Vial) |
| `KC_NO` | Does nothing |
| `MO(1)` | Hold to switch to layer 1 |
| `LSFT(KC_1)` | Shift + 1. `LCTL`, `LALT` and `LGUI` work the same way |
| `RESET` | Puts the keyboard into firmware flashing mode |
| `0x5cc2` | A key the script has no name for (the lighting keys on layer 3). Leave as is |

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
