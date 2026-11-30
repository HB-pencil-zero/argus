import cv2,numpy as np,sys
from pathlib import Path
O=Path(__file__).resolve().parent/'out';i=int(sys.argv[1]);base=cv2.imread(str(O/f'retained_background/{i:04d}.png'));roi=cv2.imread(str(O/f'roi/{i:04d}.png'));assert roi is not None
h,w=roi.shape[:2];x=240;y=720-460
mask=np.ones((h,w),np.float32);feather=12
for j in range(feather):
 a=(j+1)/(feather+1);mask[j,:]*=a;mask[-1-j,:]*=a;mask[:,j]*=a;mask[:,-1-j]*=a
base[y:y+h,x:x+w]=(roi.astype(np.float32)*mask[:,:,None]+base[y:y+h,x:x+w]*(1-mask[:,:,None])).astype(np.uint8)
cv2.imwrite(str(O/f'frames/{i:04d}.png'),base)
