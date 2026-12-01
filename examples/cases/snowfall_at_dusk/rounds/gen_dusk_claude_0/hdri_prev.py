import cv2, numpy as np
H='__ARGUS_ASSETS__/sky/hdri/'
rows=[]
for n in ['winter_evening_2k','snowy_forest_2k','snowy_park_01_2k']:
    im=cv2.imread(H+n+'.hdr',cv2.IMREAD_UNCHANGED)
    print(n, im.shape, im.mean(axis=(0,1)), im.max())
    im=cv2.resize(im,(1024,512))
    t=im/(im.mean()*2.5); t=t/(1+t); t=(np.clip(t,0,1)**(1/2.2)*255).astype(np.uint8)
    cv2.putText(t,n,(10,30),0,1,(0,0,255),2); rows.append(t)
cv2.imwrite('hdri_prev.jpg',np.vstack(rows),[cv2.IMWRITE_JPEG_QUALITY,70])
