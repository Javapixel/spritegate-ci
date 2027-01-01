"""SpriteGate CI: deterministic grid-sprite preflight, not an image generator."""
from __future__ import annotations
import argparse
import hashlib
import json
import statistics
import sys
import warnings
from pathlib import Path
from xml.etree import ElementTree as ET
from PIL import Image, UnidentifiedImageError

VERSION = "0.1.0"
MAX_PIXELS = 16_000_000
MAX_FRAMES = 1000
FIELDS = {"cell_width","cell_height","columns","rows","padding","alpha_threshold",
          "min_coverage","max_coverage","max_baseline_shift","max_center_shift",
          "ignore_frames","clips","allow_duplicate_pairs"}

class ContractError(ValueError): pass

def _int(value, name, lo, hi):
    if type(value) is not int or not lo <= value <= hi:
        raise ContractError(f"{name} must be an integer in [{lo}, {hi}]")
    return value

def _ratio(value,name):
    if type(value) not in (float,int) or not 0 <= value <= 1:
        raise ContractError(f"{name} must be a number from 0 to 1")
    return float(value)

def parse_contract(raw):
    if not isinstance(raw, dict) or set(raw)-FIELDS:
        raise ContractError("Contract must be an object containing only documented fields")
    c = {key:_int(raw.get(key),key,1,4096) for key in ("cell_width","cell_height","columns","rows")}
    n=c["columns"]*c["rows"]
    if n>MAX_FRAMES or n*c["cell_width"]*c["cell_height"]>MAX_PIXELS:
        raise ContractError("Configured sheet exceeds frame or pixel limit")
    c["padding"]=_int(raw.get("padding",1),"padding",0,min(c["cell_width"],c["cell_height"])//2)
    c["alpha_threshold"]=_int(raw.get("alpha_threshold",1),"alpha_threshold",1,255)
    for key,default in (("min_coverage",0.001),("max_coverage",0.98)):
        c[key]=_ratio(raw.get(key,default),key)
    if c["min_coverage"]>c["max_coverage"]: raise ContractError("coverage range is reversed")
    for key,default in (("max_baseline_shift",2),("max_center_shift",4)):
        c[key]=_int(raw.get(key,default),key,0,4096)
    ignored=raw.get("ignore_frames",[])
    if not isinstance(ignored,list): raise ContractError("ignore_frames must be an array")
    c["ignore_frames"] = sorted({_int(i,"ignore_frames index",0,n-1) for i in ignored})
    active=set(range(n))-set(c["ignore_frames"])
    if not active: raise ContractError("At least one frame must be active")
    default_clips=[{"name":"row-"+str(row),"frames":[i for i in range(row*c["columns"],(row+1)*c["columns"]) if i in active]} for row in range(c["rows"])]
    clips=raw.get("clips",[item for item in default_clips if item["frames"]])
    if not isinstance(clips,list) or not clips: raise ContractError("clips must be a non-empty array")
    seen=set(); names=set(); c["clips"]=[]
    for clip in clips:
        if not isinstance(clip,dict) or set(clip)!={"name","frames"}: raise ContractError("clip needs name and frames")
        name,frames=clip["name"],clip["frames"]
        if not isinstance(name,str) or not name.strip() or len(name)>80 or name in names: raise ContractError("clip names must be nonempty and unique")
        if not isinstance(frames,list) or not frames: raise ContractError("clip frames must be a non-empty array")
        frames=[_int(i,"clip frame",0,n-1) for i in frames]
        if len(set(frames))!=len(frames) or set(frames)&seen or not set(frames)<=active:
            raise ContractError("Clips must be disjoint, unique, and contain only active frames")
        seen.update(frames); names.add(name); c["clips"].append({"name":name,"frames":frames})
    if seen!=active: raise ContractError("Every active frame must occur in exactly one clip")
    pairs=raw.get("allow_duplicate_pairs",[])
    if not isinstance(pairs,list): raise ContractError("allow_duplicate_pairs must be an array")
    c["allow_duplicate_pairs"]=[]
    for pair in pairs:
        if not isinstance(pair,list) or len(pair)!=2: raise ContractError("Duplicate allowance must be [frame,frame]")
        a,b=sorted(_int(i,"allowed duplicate index",0,n-1) for i in pair)
        if a==b or a not in active or b not in active: raise ContractError("Invalid duplicate pair")
        c["allow_duplicate_pairs"].append([a,b])
    return c

def _frame_data(tile,threshold):
    # Normalize RGB under below-threshold alpha to avoid meaningless differences.
    data=bytearray(tile.tobytes())
    alpha=tile.getchannel("A").point(lambda a:255 if a>=threshold else 0)
    bbox=alpha.getbbox(); visible=alpha.histogram()[255]
    for i in range(0,len(data),4):
        if data[i+3]<threshold: data[i:i+4]=b"\x00\x00\x00\x00"
    return bbox,visible,hashlib.sha256(data).hexdigest()

def check(image,raw):
    c=parse_contract(raw)
    w,h=c["cell_width"],c["cell_height"]
    expected=[w*c["columns"],h*c["rows"]]
    findings=[]; frames=[]
    def finding(code,frame,message,clip=None):
        findings.append({"code":code,"frame":frame,"clip":clip,"message":message})
    if list(image.size)!=expected:
        finding("SHEET_SIZE",None,f"Expected {expected[0]}×{expected[1]}, got {image.width}×{image.height}")
    else:
        image=image.convert("RGBA")
        for i in range(c["columns"]*c["rows"]):
            col,row=i%c["columns"],i//c["columns"]
            tile=image.crop((col*w,row*h,(col+1)*w,(row+1)*h))
            bbox,visible,digest=_frame_data(tile,c["alpha_threshold"])
            coverage=visible/(w*h)
            ignored=i in c["ignore_frames"]
            frames.append({"frame":i,"row":row,"column":col,"bbox":list(bbox) if bbox else None,
                           "coverage":round(coverage,6),"baseline":bbox[3]-1 if bbox else None,
                           "center_x2":bbox[0]+bbox[2]-1 if bbox else None,"pixel_hash":digest if bbox else None,"ignored":ignored})
            if ignored:
                if bbox: finding("IGNORED_NOT_EMPTY",i,"Unused frame has visible pixels")
                continue
            if not bbox:
                finding("EMPTY_FRAME",i,"Active frame has no visible pixels"); continue
            l,t,r,b=bbox
            if min(l,t,w-r,h-b)<c["padding"]: finding("MARGIN",i,"Visible pixels enter required transparent border")
            if not c["min_coverage"]<=coverage<=c["max_coverage"]:
                finding("COVERAGE",i,"Visible coverage is outside configured range")
        for clip in c["clips"]:
            seq=[frames[i] for i in clip["frames"] if frames[i]["bbox"] is not None]
            if not seq: continue
            median_b=statistics.median(f["baseline"] for f in seq)
            median_c=statistics.median(f["center_x2"] for f in seq)
            for f in seq:
                idx=f["frame"]
                if abs(f["baseline"]-median_b)>c["max_baseline_shift"]:
                    finding("BASELINE_DRIFT",idx,"Baseline differs from clip median",clip["name"])
                if abs(f["center_x2"]-median_c)>2*c["max_center_shift"]:
                    finding("CENTER_DRIFT",idx,"Horizontal center differs from clip median",clip["name"])
            previous={}
            allowed={tuple(pair) for pair in c["allow_duplicate_pairs"]}
            for f in seq:
                idx=f["frame"]; ph=f["pixel_hash"]
                if ph in previous:
                    for prev in previous[ph]:
                        if tuple(sorted((prev,idx))) not in allowed:
                            finding("DUPLICATE_FRAME",idx,f"Identical visible pixels to frame {prev}",clip["name"])
                    previous[ph].append(idx)
                else: previous[ph]=[idx]
    return {"schema":1,"tool_version":VERSION,"status":"fail" if findings else "pass",
            "sheet_size":list(image.size),"expected_size":expected,"frame_count":len(frames),
            "finding_count":len(findings),"findings":findings,"frames":frames}

def json_report(report):
    return json.dumps(report,indent=2,ensure_ascii=False,allow_nan=False)+"\n"

def junit_report(report):
    findings=report["findings"]
    suite=ET.Element("testsuite",name="SpriteGate CI",tests=str(max(1,len(findings))),failures=str(len(findings)))
    if not findings: ET.SubElement(suite,"testcase",name="sprite_sheet_contract")
    for f in findings:
        case=ET.SubElement(suite,"testcase",name=f"{f['code']} frame={f['frame']}")
        ET.SubElement(case,"failure",message=f["message"]).text=f["clip"] or ""
    return ET.tostring(suite,encoding="unicode")+"\n"

def _unique_pairs(pairs):
    result={}
    for k,v in pairs:
        if k in result: raise ContractError("Duplicate JSON contract key")
        result[k]=v
    return result

def main(argv=None):
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("sheet",type=Path)
    p.add_argument("contract",type=Path)
    p.add_argument("--format",choices=("json","junit"),default="json")
    p.add_argument("--output",type=Path,help="Write report to a new file (never overwrite)")
    p.add_argument("--version",action="version",version=VERSION)
    args=p.parse_args(argv)
    try:
        if args.contract.stat().st_size>1_000_000: raise ContractError("Contract too large")
        raw=json.loads(args.contract.read_text(encoding="utf-8"),object_pairs_hook=_unique_pairs)
        parse_contract(raw)
        with warnings.catch_warnings():
            warnings.simplefilter("error",Image.DecompressionBombWarning)
            with Image.open(args.sheet) as im:
                if im.format!="PNG" or getattr(im,"n_frames",1)!=1:
                    raise ContractError("Expected a single-frame PNG")
                if im.width*im.height>MAX_PIXELS: raise ContractError("Sheet exceeds pixel limit")
                report=check(im,raw)
        content=junit_report(report) if args.format=="junit" else json_report(report)
        if args.output:
            with args.output.open("x",encoding="utf-8") as file: file.write(content)
        else: sys.stdout.write(content)
        return 1 if report["status"]=="fail" else 0
    except (OSError,ValueError,UnidentifiedImageError,Image.DecompressionBombError,Image.DecompressionBombWarning) as ex:
        print("spritegate: "+str(ex),file=sys.stderr); return 2

if __name__=="__main__":
    raise SystemExit(main())
