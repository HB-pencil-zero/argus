"""Decode every frame. All differences are in display-code values (0..255)."""
import argparse
import itertools
import re
from collections import deque
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

from argus.teacher.common import ART, DATA, HERE, ROUNDS, digest, frame_files, read_json, task_brief, write_json
from argus.teacher.probe_runner import probe

cv2.setNumThreads(1)
STILL = 0.050


def center(image):
    height,width=image.shape[:2]
    return image[height//4:height-height//4,width//4:width-width//4]


def read_frame(path):
    image = cv2.imread(str(path),cv2.IMREAD_COLOR)
    if image is None:
        raise ValueError(f'Undecodable image: {path}')
    return image


def color_measure(image, objects, roles, box_only=False):
    height,width=image.shape[:2]
    options=[]
    for name,obj in objects.items():
        role=roles[name]
        if role not in ('domain','liquid','vessel') or obj['screen_area'] < .001:
            continue
        samples=obj.get('samples',[])
        if not box_only and role=='domain' and obj.get('vertices',0)<=8:
            continue
        if not box_only and role=='vessel' and not re.search(r'tumbler|goblet|coupe|highball|beaker|tank|glass|cup|crystal|bordeaux|chalice|snifter|mug',name,re.I):
            continue
        if re.search('dew|handle|engraving|aperture|foil|label|dipper',name,re.I):
            continue
        options.append(((role=='domain' and (box_only or len(samples)>=5), role=='liquid' and len(samples)>=5,obj['screen_area']),name,obj))
    if not options:
        return None
    _,name,obj=max(options,key=lambda choice:choice[0]); samples=obj.get('samples',[])
    if not box_only and len(samples)>=5:
        coords=np.asarray(samples); pixels=image[np.clip((coords[:,1]*height).astype(int),0,height-1),np.clip((coords[:,0]*width).astype(int),0,width-1)]; method='projected vertices'
    else:
        box=np.clip(obj['box'],0,1); left,top,right,bottom=box; box=[(left+.25*(right-left))*width,(top+.4*(bottom-top))*height,(right-.25*(right-left))*width,(bottom-.18*(bottom-top))*height]; x0,y0,x1,y1=map(int,box)
        pixels=image[y0:y1:3,x0:x1:3].reshape(-1,3); method='unvalidated bbox context only' if box_only else 'interior region proxy'
    if not len(pixels):
        return None
    patch=pixels.reshape(-1,1,3).astype(np.float32)/255
    lab=cv2.cvtColor(patch,cv2.COLOR_BGR2LAB).reshape(-1,3); hsv=cv2.cvtColor(patch,cv2.COLOR_BGR2HSV).reshape(-1,3)
    return {'source':name,'method':method,'count':len(pixels),'Lab':np.median(lab,axis=0).round(2).tolist(),'HSV':np.median(hsv,axis=0).round(3).tolist()}


def activity(rows, fps, threshold):
    valid=[row['activity_diff'] for row in rows[1:]]
    available=[value for value in valid if value is not None]
    if not available:
        return {'still_fraction':None,'longest_still_s':0,'action_end_s':None,'longest_indices':[0,0],'still_runs':[]}
    runs=[]
    for still, group in itertools.groupby(enumerate(valid,1),lambda item:item[1] is not None and item[1] < threshold):
        if still:
            indices=[index for index,_ in group]; runs.append([indices[0]-1,indices[-1]])
    longest=max(runs,key=lambda pair:pair[1]-pair[0],default=[0,0]); tail=runs[-1] if runs and runs[-1][1]==len(rows)-1 else None
    return {'still_fraction':sum(value<threshold for value in available)/len(available),'longest_still_s':(longest[1]-longest[0])/fps,
            'action_end_s':(rows[tail[0]]['frame']-rows[0]['frame'])/fps if tail else (rows[-1]['frame']-rows[0]['frame']+1)/fps,
            'longest_indices':longest,'still_runs':[[rows[a]['frame'],rows[b]['frame']] for a,b in runs]}


def tile(image, width, height, caption):
    scale=min(width/image.shape[1],(height-20)/image.shape[0]); resized=cv2.resize(image,(max(1,round(image.shape[1]*scale)),max(1,round(image.shape[0]*scale))),interpolation=cv2.INTER_AREA)
    canvas=np.zeros((height,width,3),np.uint8); left=(width-resized.shape[1])//2; canvas[:resized.shape[0],left:left+resized.shape[1]]=resized
    cv2.putText(canvas,caption,(6,height-5),cv2.FONT_HERSHEY_SIMPLEX,.48,(245,245,245),1,cv2.LINE_AA)
    return canvas


def look_region(image,objects,roles):
    options=[]
    for name,obj in objects.items():
        if roles[name] in ('domain','liquid','vessel') and .006 < obj['screen_area'] < .95 and not re.search(r'handle|distant|dew|foil|engraving',name,re.I):
            options.append((bool(re.search('tumbler|highball|goblet|tank|coupe|hero',name,re.I)),obj['screen_area'],obj['box']))
    if not options:
        return center(image)
    box=np.clip(max(options)[-1],0,1); x0,y0,x1,y1=box; pad_x=(x1-x0)*.12; pad_y=(y1-y0)*.08; h,w=image.shape[:2]
    return image[max(0,int((y0-pad_y)*h)):min(h,int((y1+pad_y)*h)+1),max(0,int((x0-pad_x)*w)):min(w,int((x1+pad_x)*w)+1)]


def analyze(sequence, camera, out, threshold=STILL):
    out=Path(out); out.mkdir(parents=True,exist_ok=True); rows=[]; prev=small_prev=small_before=None
    slots=sorted(map(int,camera['samples'])); roles=camera['objects']; fps=camera.get('fps',24.0); energies=[]
    history=deque(maxlen=max(1,round(fps/2)))
    for index,(number,path) in enumerate(sequence):
        image=read_frame(path); h,w=image.shape[:2]; small=cv2.resize(image,(160,90),interpolation=cv2.INTER_AREA)
        slot=min(slots,key=lambda val:abs(number-val)) if slots else None; objects=camera['samples'].get(str(slot),{})
        row={'frame':number,'luma_mean':round(cv2.mean(cv2.cvtColor(image,cv2.COLOR_BGR2GRAY))[0],4),'mad_full':None,'mad_center':None,'activity_diff':None,'bridge_diff':None,
             'colour':color_measure(image,objects,roles),'projection_frame':slot,'pop_score':None}
        if row['colour'] is None:
            row['colour_region_proxy']=color_measure(image,objects,roles,box_only=True)
        coarse=cv2.resize(image,(96,54),interpolation=cv2.INTER_AREA); energy=None
        if prev is not None and number==sequence[index-1][0]+1:
            if prev.shape!=image.shape:
                raise ValueError('Resolution changed within sequence')
            raw=cv2.absdiff(prev,image); filtered=cv2.absdiff(small_prev,small)
            full=float(np.mean(cv2.mean(filtered)[:3])); roi=float(np.mean(cv2.mean(center(filtered))[:3])); energy=max(full,roi)
            long_diff=cv2.absdiff(coarse,history[0][1]).mean(axis=2); noise=cv2.absdiff(coarse,history[-1][1]).mean(axis=2)
            row.update(mad_full=round(float(np.mean(cv2.mean(raw)[:3])),4),mad_center=round(float(np.mean(cv2.mean(center(raw))[:3])),4),activity_diff=round(float((long_diff-noise>6).mean()),6) if len(history)==history.maxlen else None)
            if small_before is not None and sequence[index-2][0]+2==number:
                rows[-1]['bridge_diff']=round(float(cv2.absdiff(small,small_before).mean()),4)
        elif prev is not None:
            history.clear()
        history.append((number,coarse)); energies.append(energy); rows.append(row); prev=image; small_before,small_prev=small_prev,small
    for index,energy in enumerate(energies):
        local=[v for j,v in enumerate(energies[max(0,index-12):index+13],max(0,index-12)) if v is not None and abs(j-index)>1]
        if energy is not None and local:
            rows[index]['pop_score']=round(energy/max(.8,float(np.median(local))),4)
    pop_index=max(range(len(rows)),key=lambda idx:rows[idx]['pop_score'] or 0)
    act=activity(rows,fps,threshold); still=act['longest_indices']; temporal=list(np.linspace(0,len(rows)-1,6,dtype=int))
    def make(name,indices,cols,zoom=False):
        tiles=[]
        for index in indices:
            number,path=sequence[index]; img=read_frame(path)
            if zoom:
                img=look_region(img,camera['samples'].get(str(rows[index]['projection_frame']),{}),roles)
            tiles.append(tile(img,410,252,f"{'detail ' if zoom else ''}frame {number}"))
        mosaic=np.vstack([np.hstack(tiles[i:i+cols]) for i in range(0,len(tiles),cols)])
        if not cv2.imwrite(str(out/f'{name}.jpg'),mosaic,[cv2.IMWRITE_JPEG_QUALITY,86]):
            raise OSError(f'Could not save evidence: {name}')
    make('pop',[max(0,pop_index-1),pop_index,min(len(rows)-1,pop_index+1)],3); make('still',still,2); make('timeline',temporal,3); make('subject',temporal,3,True)
    peaks=[pop_index]
    for index in sorted(range(len(rows)),key=lambda idx:rows[idx]['pop_score'] or 0,reverse=True):
        if len(peaks)==3: break
        if rows[index]['pop_score'] is not None and all(abs(index-other)>2 for other in peaks):
            peaks.append(index);make(f'pop_{len(peaks)}',[max(0,index-1),index,min(len(rows)-1,index+1)],3)
    return {'version':'6.3','fps':fps,'frame_count':len(rows),'missing_intervals':[[a[0],b[0]] for a,b in zip(sequence,sequence[1:]) if b[0]!=a[0]+1],
            'rows':rows,**act,'still_threshold':threshold,'pop_peak':rows[pop_index]['pop_score'],'pop_frame':rows[pop_index]['frame'],
            'ranked_pop_evidence':[{'frame':rows[index]['frame'],'score':rows[index]['pop_score'],'image':'pop.jpg' if rank==1 else f'pop_{rank}.jpg'} for rank,index in enumerate(peaks,1)],
            'camera_status':camera.get('error','ok'),'camera_file':'camera.json' if slots else None,'evidence':{key:f'{key}.jpg' for key in ('pop','still','timeline','subject')}}


def measure(folder, out=None, brief=None):
    folder=Path(folder); out=Path(out or ART/folder.name); seq=frame_files(folder); brief=task_brief(folder) if brief is None else brief
    cam=probe(folder,[number for number,_ in seq],brief,out)
    key=digest([str(folder.resolve()),[(number,path.stat().st_size,path.stat().st_mtime_ns) for number,path in seq],cam.get('signature'),Path(__file__).read_text()]); dest=out/'telemetry.json'
    if dest.exists():
        data=read_json(dest)
        if data.get('signature')==key and all((out/file).is_file() for file in data['evidence'].values()):
            return data
    data=analyze(seq,cam,out); data['signature']=key; write_json(dest,data); return data


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('round',nargs='*'); args=parser.parse_args()
    names=args.round or [key for key in read_json(DATA/'labels.json') if not key.startswith('_')]
    def run(name):
        data=measure(ROUNDS/name); print(name,data['frame_count'],flush=True)
    with ThreadPoolExecutor(max_workers=5) as pool:
        list(pool.map(run,names))
