"""Shot-level camera and display-colour evidence derived without ground truth."""
import colorsys
import re
from statistics import median


def drink_deviation(rows, brief, references):
    matches = [swatches for family, swatches in references.items() if re.search(r'\b'+re.escape(family)+r'\b', brief, re.I)]
    if not matches:
        return 0.0, 'not a named reference beverage'
    def hsv(hex_code):
        return colorsys.rgb_to_hsv(*(int(hex_code[offset:offset+2],16)/255 for offset in (1,3,5)))
    refs=[hsv(code) for swatches in matches for code in swatches.values()]
    def distance(angle,ref):
        return abs((angle-360*ref[0]+180)%360-180)
    values=[]
    for row in rows:
        sample=row['colour']
        if sample is None: continue
        hue,sat,level=sample['HSV']
        if sat<.12 or level<.12:
            values.append(False); continue
        values.append(all(distance(hue,ref)>20 for ref in refs))
    return (sum(values)/len(values), 'fraction >20° hue from every retrieved family swatch (low-chroma/dark samples are not hue mismatches)') if values else (None,'no projected colour sample')


def vessel_crop(camera):
    fractions=[]
    for name,role in camera.get('objects',{}).items():
        if role!='vessel' or re.search('reservoir|neck|engraving|label|handle|condensation|bokeh|distant|defocused|aperture',name,re.I):
            continue
        measures=[frame[name] for frame in camera['samples'].values() if name in frame and not frame[name].get('unavailable')]
        if measures and max(obj['screen_area'] for obj in measures)>.015:
            fractions.append((sum(obj['visible_fraction']<.5 for obj in measures)/len(measures),name))
    return max(fractions,default=(0.0,'no identified hero vessel'))
