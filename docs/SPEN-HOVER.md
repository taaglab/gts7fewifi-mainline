# S Pen hover that stays behind (GNOME 48)

## Symptom

Hover the S Pen over a taskbar icon, take the pen away and use the mouse or the touchscreen: the icon
still counts as hovered, and its window preview keeps opening.

## Cause

The pen driver does report that the pen left range. Mutter 48.7 does not clear the tablet tool's
focus on `PROXIMITY_OUT` (`clutter/clutter-main.c`), and it keeps the tool's last position, which
later screen updates pick again. This was seen with Dash to Panel; other shells were not tried.

## Workaround

`gts7fe-penpark` waits until the pen has been away for 0.3 s, then writes one short hover at the
middle of the screen into the pen's own input device. GNOME's remembered position moves there. It
never reports a touch or pressure.

A first attempt, a GNOME Shell extension that released the hovered item, was not enough: a touch
brought the hover back.

## Tested

One SM-T733: the owner confirmed the hover clears and stays cleared after using the touchscreen.
Offline tests: `tests/test_penpark.py` (copy it next to the script to run it). Not tested: across a
reboot, the eraser end, drawing applications, or a menu open at mid-screen, which the hover could
highlight.
