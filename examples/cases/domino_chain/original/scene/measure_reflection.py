"""Conservative flat-body masks and declared display-space teal/glare metrics."""
import argparse
import json
import os
import sys
import cv2
import numpy as np

TMP = '@ARGUS_TMP@/argus_v64_domino_r0_g0'
sys.path.insert(0, TMP + '/python_tools')
import OpenEXR

parser = argparse.ArgumentParser()
parser.add_argument('passes')
parser.add_argument('beauty')
parser.add_argument('output')
args = parser.parse_args()
os.makedirs(args.output, exist_ok=True)
metadata = json.load(open(args.passes + '/face_metadata.json'))
measurements = []
for frame, objects in metadata.items():
    def read(name):
        image = OpenEXR.File(args.passes + '/%s%04d.exr' % (name, int(frame)))
        channels = image.channels()
        if name == 'Normal':
            return np.stack([channels[axis].pixels for axis in ['X', 'Y', 'Z']], axis=-1)
        return next(iter(channels.values())).pixels[:, :, :3]
    diffuse = read('DiffCol')
    normal = read('Normal')
    index = read('IndexOB')[:, :, 0]
    rounded = np.rint(index).astype(int)
    count = max(int(value) for value in objects) + 1
    normals = np.zeros((count, 3), dtype=np.float32)
    teal_ids = np.zeros(count, dtype=bool)
    for value, obj in objects.items():
        normals[int(value)] = obj['normal']
        teal_ids[int(value)] = obj['teal']
    safe_index = np.clip(rounded, 0, count - 1)
    alignment = np.abs(np.einsum('ijk,ijk->ij', normal, normals[safe_index]))
    green = np.maximum(diffuse[:, :, 1], 1e-8)
    red_ratio = diffuse[:, :, 0] / green
    blue_ratio = diffuse[:, :, 2] / green
    pigment = (np.abs(red_ratio - .008 / .045) < .014) & (np.abs(blue_ratio - .052 / .045) < .046) & (green > .001)
    mask = teal_ids[safe_index] & (np.abs(index - rounded) < .02) & (alignment > .98) & pigment
    mask = cv2.erode(mask.astype(np.uint8), np.ones((3, 3), dtype=np.uint8)).astype(bool)
    beauty = cv2.imread(args.beauty + '/%04d.png' % int(frame))
    hsv = cv2.cvtColor(beauty, cv2.COLOR_BGR2HSV)
    luma = cv2.cvtColor(beauty, cv2.COLOR_BGR2GRAY)
    recognizable = (hsv[:, :, 0] >= 70) & (hsv[:, :, 0] <= 115) & (hsv[:, :, 1] >= 45) & (luma > 10)
    pale = (hsv[:, :, 1] < 45) & (luma > 120)
    glossy = read('GlossDir')
    record = {
        'frame': int(frame), 'flat_body_pixels': int(mask.sum()),
        'teal_pct': float(recognizable[mask].mean() * 100),
        'bright_low_chroma_pct': float(pale[mask].mean() * 100),
        'diffuse_median_RGB': np.median(diffuse[mask], axis=0).tolist(),
        'glossy_direct_p95_RGB': np.percentile(glossy[mask], 95, axis=0).tolist(),
    }
    measurements.append(record)
    cv2.imwrite(args.output + '/mask_%04d.png' % int(frame), mask.astype(np.uint8) * 255)
    marked = beauty.copy()
    marked[mask & pale] = (20, 30, 255)
    marked[mask & recognizable] = (220, 220, 0)
    cv2.imwrite(args.output + '/classification_%04d.jpg' % int(frame), marked)
report = {
    'definition': 'Flat normals align within acos(.98), exact object IDs, known fixed-teal DiffCol channel ratios and 3-pixel erosion exclude bevels/pips/edges and pip halos. Teal is OpenCV HSV H70..115/S>=45/luma>10. Pale glare is S<45/luma>120. Conservative sampled visible pixels, not a perceptual ground truth.',
    'frames': measurements,
}
json.dump(report, open(args.output + '/measurements.json', 'w'), indent=2)
print(json.dumps(report, indent=2))
