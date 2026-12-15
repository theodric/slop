#!/usr/bin/env python3
"""Animated ASCII Christmas tree for the terminal.

Usage:
    python3 christmas_tree.py            # animate until Ctrl-C
    python3 christmas_tree.py --frames 10 # render a fixed number of frames
    python3 christmas_tree.py --fps 24   # change the frame rate
"""

import argparse
import random
import shutil
import sys
import time

RESET = "\033[0m"

# --- palette ---------------------------------------------------------------
GREEN_DARK = "\033[38;5;22m"
GREEN = "\033[38;5;28m"
EDGE = "\033[38;5;34m"
TRUNK = "\033[38;5;130m"
SNOW = "\033[38;5;250m"
GROUND = "\033[38;5;252m"
TEXT = "\033[97m"

STAR_COLORS = ["\033[93m", "\033[97m", "\033[38;5;220m", "\033[38;5;255m"]
LIGHT_PALETTE = [196, 220, 33, 39, 231, 201, 208]  # 256-colour indexes
GIFT_PALETTE = [196, 34, 220, 205]

TREE_WIDTH = 31
TREE_ROWS = 13
GREETING = "MERRY CHRISTMAS"
SUB_GREETING = "Christ is born!"


def color(index):
    return "\033[38;5;%dm" % index


def build_tree(width, rows):
    """Build the tree silhouette.

    Returns (chars, kinds) where chars[y][x] is the glyph and kinds[y][x]
    tells how to colour that cell ("leaf", "edge" or " ").
    """
    half = width // 2
    chars = [[" "] * width for _ in range(rows)]
    kinds = [[" "] * width for _ in range(rows)]

    for y in range(rows):
        radius = int(round(y * half / (rows - 1)))
        for x in range(half - radius, half + radius + 1):
            chars[y][x] = "#"
            kinds[y][x] = "leaf"

        if y == 0:  # tip of the tree
            chars[y][half] = "#"
        elif y == rows - 1:  # base of the tree
            for x in range(half - radius, half + radius + 1):
                chars[y][x] = "_"
                kinds[y][x] = "edge"
        else:
            chars[y][half - radius] = "/"
            kinds[y][half - radius] = "edge"
            chars[y][half + radius] = "\\"
            kinds[y][half + radius] = "edge"

    return chars, kinds


def pick_lights(chars, kinds, count, rng):
    """Choose random spots on the tree that can hold a bulb."""
    spots = [
        (y, x)
        for y in range(len(chars))
        for x in range(len(chars[y]))
        if kinds[y][x] == "leaf" and chars[y][x] == "#"
    ]
    if not spots:
        return []
    count = min(count, len(spots))
    return rng.sample(spots, count)


def make_canvas(width, height):
    return [[(" ", None)] * width for _ in range(height)]


def put(canvas, y, x, ch, colour=None):
    if 0 <= y < len(canvas) and 0 <= x < len(canvas[0]):
        canvas[y][x] = (ch, colour)


def render(canvas):
    lines = []
    for row in canvas:
        parts = []
        active = None
        for ch, colour in row:
            if colour != active:
                if active:
                    parts.append(RESET)
                if colour:
                    parts.append(colour)
                active = colour
            parts.append(ch)
        if active:
            parts.append(RESET)
        lines.append("".join(parts).rstrip())
    return lines


def draw_frame(frame, layout, snow):
    """Paint one frame of the animation and return it as a string."""
    canvas = make_canvas(layout["width"], layout["height"])

    tree_chars, tree_kinds = layout["tree"]
    left, top = layout["left"], layout["top"]

    # --- tree ---------------------------------------------------------------
    for y, row in enumerate(tree_chars):
        shade = GREEN_DARK if y % 2 else GREEN
        for x, ch in enumerate(row):
            if ch == " ":
                continue
            if tree_kinds[y][x] == "edge":
                put(canvas, top + y, left + x, ch, EDGE)
            else:
                put(canvas, top + y, left + x, ch, shade)

    # --- twinkling bulbs ----------------------------------------------------
    for i, (y, x) in enumerate(layout["lights"]):
        phase = (frame * 2 + i * 3) % 7
        if phase == 0:
            continue  # bulb momentarily off
        bulb = LIGHT_PALETTE[(i + frame // 2) % len(LIGHT_PALETTE)]
        put(canvas, top + y, left + x, "*", color(bulb))

    # --- star ----------------------------------------------------------------
    star = STAR_COLORS[(frame // 3) % len(STAR_COLORS)]
    put(canvas, top - 1, left + layout["tree_width"] // 2, "*", star)

    # --- trunk, gifts and ground -------------------------------------------
    trunk_y = top + layout["tree_rows"]
    put(canvas, trunk_y, left + layout["tree_width"] // 2 - 1, "|", TRUNK)
    put(canvas, trunk_y, left + layout["tree_width"] // 2, "|", TRUNK)
    put(canvas, trunk_y, left + layout["tree_width"] // 2 + 1, "|", TRUNK)

    ground_y = trunk_y + 3
    for x in range(layout["width"]):
        put(canvas, ground_y, x, "_", GROUND)

    # gift boxes resting on the snowy ground
    for i in range(4):
        gx = left + layout["tree_width"] // 2 - 8 + i * 5
        gcol = color(GIFT_PALETTE[i % len(GIFT_PALETTE)])
        for dx in range(3):
            put(canvas, ground_y - 2, gx + dx, "_", gcol)
        put(canvas, ground_y - 1, gx, "|", gcol)
        put(canvas, ground_y - 1, gx + 1, "_", gcol)
        put(canvas, ground_y - 1, gx + 2, "|", gcol)

    # --- greeting ------------------------------------------------------------
    greet_y = ground_y + 2
    gx = (layout["width"] - len(GREETING)) // 2
    for i, ch in enumerate(GREETING):
        put(canvas, greet_y, gx + i, ch, TEXT)
    sx = (layout["width"] - len(SUB_GREETING)) // 2
    for i, ch in enumerate(SUB_GREETING):
        put(canvas, greet_y + 1, sx + i, ch, TEXT)

    # --- falling snow (drawn last, over everything) --------------------------
    for x, row in snow.items():
        put(canvas, row, x, "*", SNOW)

    return render(canvas)


def update_snow(snow, width, height, rng):
    for x in list(snow):
        y = snow[x] + rng.randint(1, 2)
        if y >= height:
            y = 0
        snow[x] = y
    while len(snow) < max(10, width // 4):
        x = rng.randrange(width)
        snow.setdefault(x, rng.randrange(height))
    return snow


def make_layout(width, height, rng):
    """Work out the geometry for the current terminal size."""
    # Shrink the tree when the terminal is short so everything still fits.
    tree_rows = TREE_ROWS
    while tree_rows > 6 and 1 + tree_rows + 8 > height:
        tree_rows -= 1

    tree_width = max(11, min(TREE_WIDTH, width - 2, 2 * tree_rows + 5))
    tree_chars, tree_kinds = build_tree(tree_width, tree_rows)

    content_height = 1 + tree_rows + 8  # star + tree + trunk + ground + gifts + greeting
    top = (height - content_height) // 2
    if top < 1:
        top = 1

    left = (width - tree_width) // 2

    return {
        "width": width,
        "height": height,
        "left": left,
        "top": top,
        "tree": (tree_chars, tree_kinds),
        "tree_width": tree_width,
        "tree_rows": tree_rows,
        "lights": pick_lights(tree_chars, tree_kinds, 26, rng),
    }


def main():
    parser = argparse.ArgumentParser(description="Animated ASCII Christmas tree")
    parser.add_argument("--fps", type=float, default=15.0, help="frames per second")
    parser.add_argument("--frames", type=int, default=0, help="stop after N frames (0 = forever)")
    parser.add_argument("--seed", type=int, default=None, help="random seed")
    args = parser.parse_args()

    rng = random.Random(args.seed)

    columns, lines = shutil.get_terminal_size((80, 24))
    width = max(40, columns)
    height = max(16, lines)

    layout = make_layout(width, height, rng)
    snow = {x: rng.randrange(height) for x in range(width // 5)}

    hide_cursor = "\033[?25l"
    show_cursor = "\033[?25h"
    sys.stdout.write(hide_cursor)
    sys.stdout.flush()

    frames = 0
    delay = 1.0 / max(1.0, args.fps)
    try:
        while True:
            grid = shutil.get_terminal_size((width, height))
            new_width = max(40, grid.columns)
            new_height = max(16, grid.lines)
            if (new_width, new_height) != (width, height):
                width, height = new_width, new_height
                layout = make_layout(width, height, rng)
                snow = {x: rng.randrange(height) for x in range(width // 5)}

            snow = update_snow(snow, width, height, rng)
            frame = draw_frame(frames, layout, snow)
            # Home the cursor, paint each row and clear the rest of it, so
            # leftover characters from a taller previous frame disappear.
            sys.stdout.write("\033[H" + "\r\n".join(l + "\033[K" for l in frame))
            sys.stdout.flush()

            frames += 1
            if args.frames and frames >= args.frames:
                break
            time.sleep(delay)
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write(show_cursor + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
