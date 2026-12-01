"""Validate a storyboard and render silent or narrated H.264 video."""
from __future__ import annotations
import argparse
import json
import math
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
from decimal import Decimal, InvalidOperation, ROUND_HALF_UP
from PIL import Image, ImageDraw, ImageFont, ImageOps

COLOR = re.compile(r"#[0-9a-fA-F]{6}\Z")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def asset(root: Path, value: str) -> Path:
    require(isinstance(value, str) and bool(value), "asset path must be a non-empty string")
    p = (root / value).resolve()
    require(p.is_relative_to(root.resolve()), f"asset outside storyboard directory: {value}")
    require(p.is_file(), f"missing asset: {value}")
    return p


def load(path: Path) -> dict:
    data = json.loads(path.read_text(encoding="utf-8"))
    require(isinstance(data, dict), "storyboard must be an object")
    require(set(data) <= {"version", "width", "height", "fps", "font", "audio", "scenes"}, "unknown storyboard field")
    require(type(data.get("version")) is int and data["version"] == 1, "version must be 1")
    for k, default, minimum, maximum in [("width",1280,320,3840),("height",720,240,2160),("fps",30,12,60)]:
        v = data.setdefault(k, default)
        require(type(v) is int and minimum <= v <= maximum, f"invalid {k}")
        if k != "fps":
            require(v % 2 == 0, f"{k} must be even")
    root = path.resolve().parent
    for field in ("audio", "font"):
        if field in data:
            data[field] = str(asset(root, data[field]))
    scenes = data.get("scenes")
    require(isinstance(scenes, list) and 1 <= len(scenes) <= 500, "expected 1–500 scenes")
    total = 0
    for i, s in enumerate(scenes,1):
        require(isinstance(s, dict), f"scene {i}: expected object")
        require(set(s) <= {"duration", "title", "body", "caption", "background", "foreground", "image"}, f"scene {i}: unknown field")
        d = s.get("duration")
        require(type(d) in (int,float) and math.isfinite(d) and 0.25 <= d <= 600, f"scene {i}: invalid duration")
        frames = int((Decimal(str(d))*data["fps"]).quantize(Decimal("1"), rounding=ROUND_HALF_UP))
        s["frames"] = frames
        total += frames
        for k, max_len in [("title",180),("body",1000),("caption",1000)]:
            v=s.setdefault(k, "")
            require(isinstance(v,str) and len(v)<=max_len and "\x00" not in v, f"scene {i}: invalid {k}")
        for k, default in [("background","#152437"),("foreground","#FFFFFF")]:
            v=s.setdefault(k,default)
            require(isinstance(v,str) and COLOR.fullmatch(v), f"scene {i}: invalid {k}")
        if "image" in s:
            s["image"] = str(asset(root,s["image"]))
    require(total <= data["fps"]*7200, "maximum total duration is 2 hours")
    return data


def timestamp(frame: int, fps: int) -> str:
    ms = (frame*1000 + fps//2)//fps
    hours,ms=divmod(ms,3600000); minutes,ms=divmod(ms,60000); seconds,ms=divmod(ms,1000)
    return f"{hours:02}:{minutes:02}:{seconds:02},{ms:03}"


def subtitles(data: dict) -> str:
    cursor=0; blocks=[]
    for s in data["scenes"]:
        end=cursor+s["frames"]
        if s["caption"].strip():
            caption="\n".join(line for line in s["caption"].splitlines() if line.strip())
            blocks.append(f"{len(blocks)+1}\n{timestamp(cursor,data['fps'])} --> {timestamp(end,data['fps'])}\n{caption}\n")
        cursor=end
    return "\n".join(blocks)


def wrapped(text, font, draw, width):
    result=[]
    for paragraph in text.splitlines():
        line=""
        for word in paragraph.split():
            trial=(line+" "+word).strip()
            if draw.textlength(trial,font=font)<=width:
                line=trial
                continue
            if line: result.append(line)
            line=""
            for ch in word:
                if line and draw.textlength(line+ch,font=font)>width:
                    result.append(line); line=""
                line+=ch
        result.append(line)
    return "\n".join(result)


def fitted(draw, text, font_path, width, height, size):
    for n in range(size,11,-2):
        try:
            font=ImageFont.truetype(font_path or "DejaVuSans.ttf",n)
        except OSError:
            if font_path: raise
            font=ImageFont.load_default(size=n)
        lines=wrapped(text,font,draw,width)
        box=draw.multiline_textbbox((0,0),lines,font=font,spacing=max(4,n//4))
        if box[2]-box[0]<=width and box[3]-box[1]<=height:
            return lines,font,box
    raise ValueError("text cannot fit; shorten text or increase resolution")


def card(data, scene, output):
    w,h=data["width"],data["height"]
    if "image" in scene:
        with Image.open(scene["image"]) as original:
            im=ImageOps.fit(ImageOps.exif_transpose(original).convert("RGB"),(w,h))
        if scene["title"] or scene["body"]:
            im=Image.blend(im,Image.new("RGB",(w,h),scene["background"]),0.72)
    else:
        im=Image.new("RGB",(w,h),scene["background"])
    draw=ImageDraw.Draw(im); pad=max(16,round(min(w,h)*0.075)); fg=scene["foreground"]
    texts=[]
    if scene["title"]: texts.append((scene["title"],round(h*0.095)))
    if scene["body"]: texts.append((scene["body"],round(h*0.055)))
    gap=pad//2; available=h-2*pad-gap*max(0,len(texts)-1)
    layout=[]
    for t,size in texts:
        lines,font,box=fitted(draw,t,data.get("font"),w-2*pad,available//len(texts),size)
        layout.append((lines,font,box))
    y=(h-sum(b[3]-b[1] for _,_,b in layout)-gap*max(0,len(layout)-1))//2
    for lines,font,b in layout:
        draw.multiline_text((pad-b[0],y-b[1]),lines,font=font,fill=fg,spacing=max(4,font.size//4))
        y+=b[3]-b[1]+gap
    im.save(output)


def run(args):
    subprocess.run(args,check=True,stdout=subprocess.DEVNULL,stderr=subprocess.PIPE)


def render(data, output):
    ffmpeg=shutil.which("ffmpeg")
    require(ffmpeg is not None,"FFmpeg must be on PATH")
    output=output.resolve(); require(output.suffix.lower()==".mp4","output must end in .mp4")
    require(not output.exists() and not output.with_suffix(".srt").exists(),"output MP4 or SRT exists; choose a new filename")
    output.parent.mkdir(parents=True,exist_ok=True)
    fps=data["fps"]
    with tempfile.TemporaryDirectory(prefix="openmotion-",dir=output.parent) as temp:
        work=Path(temp); names=[]
        base=[ffmpeg,"-hide_banner","-loglevel","error","-nostdin","-y"]
        for i,s in enumerate(data["scenes"]):
            image=work/f"scene{i:04}.png"; segment=work/f"scene{i:04}.mp4"
            card(data,s,image)
            run(base+["-loop","1","-framerate",str(fps),"-i",str(image),"-frames:v",str(s["frames"]),"-an","-c:v","libx264","-pix_fmt","yuv420p","-preset","veryfast","-threads","2",str(segment)])
            names.append(f"file '{segment.name}'\n")
        listing=work/"concat.txt"; listing.write_text("".join(names),encoding="utf-8")
        cmd=base+["-f","concat","-safe","1","-i",str(listing)]
        if data.get("audio"):
            duration=sum(s["frames"] for s in data["scenes"])/fps
            cmd += ["-i",data["audio"],"-map","0:v:0","-map","1:a:0","-af","apad","-t",f"{duration:.9f}","-c:a","aac","-b:a","160k"]
        else:
            cmd += ["-map","0:v:0","-an"]
        final=work/"final.mp4"
        run(cmd+["-c:v","copy","-movflags","+faststart",str(final)])
        srt=work/"final.srt"; srt.write_text(subtitles(data),encoding="utf-8")
        final.replace(output); srt.replace(output.with_suffix(".srt"))


def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    sub=p.add_subparsers(dest="command",required=True)
    for name in ("validate","render"):
        c=sub.add_parser(name); c.add_argument("storyboard",type=Path)
        if name=="render": c.add_argument("-o","--output",type=Path,required=True)
    args=p.parse_args(argv)
    try:
        data=load(args.storyboard)
        if args.command=="render": render(data,args.output)
        print(f"OK: {len(data['scenes'])} scenes, {sum(s['frames'] for s in data['scenes'])/data['fps']:.2f}s")
        return 0
    except (ValueError,OSError,subprocess.CalledProcessError) as exc:
        detail=exc.stderr.decode(errors="replace").strip() if isinstance(exc,subprocess.CalledProcessError) and exc.stderr else str(exc)
        print(f"Error: {detail}",file=sys.stderr); return 1
