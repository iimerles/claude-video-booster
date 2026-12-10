from math import ceil
from pathlib import Path

from PIL import Image, ImageDraw

W, H = 1120, 980
LABEL = 22


def clock(t):
    ms = round(t*1000)
    return f"{ms//3600000:02}:{ms//60000%60:02}:{ms//1000%60:02}.{ms%1000:03}"


def patches(w, h):
    # Every image produced here fits the standard Claude native tier before padding.
    return ceil(w/28) * ceil(h/28)


def layout(items, size, style):
    sw, sh = size
    portrait = sh > sw
    units = 6 if portrait else 4
    pages, cells = [], []
    x = y = row_height = right = 0

    def flush():
        if cells:
            pages.append((list(cells), (right, y+row_height)))
            cells.clear()

    for i, (_, _, important) in enumerate(items, 1):
        slots = (2 if important else 1) if style == "adaptive" else 1
        col = min(sw, W*slots//units)
        height = min(H-LABEL, max(1, round(col*sh/sw)))
        col = max(1, round(height*sw/sh))
        if x+col > W:
            x, y, row_height = 0, y+row_height, 0
        if y+max(row_height, height+LABEL) > H:
            # Finish the preceding page. Its last row may already be closed.
            flush()
            x = y = row_height = right = 0
        cells.append((i, x, y, col, height))
        right = max(right, x+col)
        row_height = max(row_height, height+LABEL)
        x += col
    flush()
    return pages


def render(out, entries, pages):
    info = []
    for k, (cells, size) in enumerate(pages, 1):
        board = Image.new("RGB", size, "#17212c")
        pen = ImageDraw.Draw(board)
        name = f"boards/board_{k:03}.jpg"
        for n, x, y, w, h in cells:
            e = entries[n-1]
            with Image.open(out/e["frame"]) as im:
                im.thumbnail((w,h), Image.Resampling.LANCZOS)
                board.paste(im, (x+(w-im.width)//2, y+(h-im.height)//2))
            pen.text((x+3,y+h+3), f'#{n:03} {clock(e["time"])}', fill="white")
            e.update(board=name, box=[x,y,w,h])
        board.save(out/name, quality=90, subsampling=0)
        info.append(dict(file=name, size=list(size), visual_tokens_est=patches(*size)))
    return info

