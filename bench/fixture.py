"""Make a small reproducible tutorial with known events. No network access."""
from pathlib import Path
import sys

import av
from PIL import Image, ImageDraw, ImageFont


def font(px):
    for f in ("consola.ttf","DejaVuSansMono.ttf","/System/Library/Fonts/Menlo.ttc"):
        try:
            return ImageFont.truetype(f,px)
        except OSError:
            pass
    return ImageFont.load_default(size=px)


def make(folder):
    folder.mkdir(parents=True,exist_ok=True)
    out = folder/"tutorial.mp4"
    normal, heading, small = font(24),font(31),font(16)
    events = [(0,3,"idle","waiting"),(3,5,"edit","batch = 24"),(5,5.75,"error","E417"),
              (5.75,9,"retry","batch = 12"),(9,14,"build","profile = amber"),
              (14,17,"save","report.tsv"),(17,20,"done","rows = 86")]
    with av.open(str(out),"w") as container:
        stream = container.add_stream("mpeg4",rate=8)
        stream.width,stream.height,stream.pix_fmt = 960,540,"yuv420p"
        stream.bit_rate=1_500_000
        for start,end,state,value in events:
            im = Image.new("RGB",(960,540),"#151e2a")
            d = ImageDraw.Draw(im)
            d.rectangle((0,0,959,67),fill="#233449")
            d.text((28,16),"Build console",font=heading,fill="#f3f6fa")
            d.text((28,99),"WORKSPACE  /  SAMPLE REPORT",font=small,fill="#9baec5")
            d.text((28,148),"01    Load records",font=normal,fill="#ccd6e3")
            d.text((28,197),"02    Compile report",font=normal,fill="#ccd6e3")
            d.text((28,246),"03    Write output",font=normal,fill="#ccd6e3")
            d.rectangle((26,330,933,438),fill="#263749",outline="#45596a")
            color = "#ff927d" if state=="error" else "#97d6ba"
            d.text((47,341),state.upper(),font=small,fill=color)
            d.text((47,376),value,font=heading,fill="#f5f6f7")
            d.text((28,487),"local session",font=small,fill="#9baec5")
            for _ in range(round((end-start)*8)):
                for packet in stream.encode(av.VideoFrame.from_image(im)):
                    container.mux(packet)
        for packet in stream.encode():
            container.mux(packet)
    out.with_suffix(".srt").write_text("1\n00:00:01,000 --> 00:00:04,500\nBuild the sample report.\n\n"
                                      "2\n00:00:14,000 --> 00:00:18,000\nSave the output for review.\n",
                                      encoding="utf-8")
    return out,events


if __name__ == "__main__":
    print(make(Path(sys.argv[1] if len(sys.argv)>1 else "cvb-demo"))[0])

