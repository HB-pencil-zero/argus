import cv2,json,os,numpy as np
ROOT=os.path.dirname(os.path.abspath(__file__))
base=json.load(open(ROOT+'/out/camera_projection_baseline.json'))
final=json.load(open(ROOT+'/out/camera_projection_final.json'))
delta=[]
for before,after in zip(base,final):
    delta.append({'frame':before['frame'],'baseline_bounds':before['bounds'],'final_bounds':after['bounds'],'baseline_height_px':before['height_fraction']*720,'final_height_px':after['height_fraction']*720,'height_ratio':after['height_fraction']/before['height_fraction']})
json.dump(delta,open(ROOT+'/out/camera_measured_delta.json','w'),indent=2)
# Export full-size grids and true pixel-preserving detail comparisons.
for label in ['iteration_1','iteration_2','iteration_3']:
    folder=ROOT+'/out/preview/'+label
    panels=[cv2.imread(folder+'/%04d.png'%f) for f in [1,80,159,240]]
    cv2.imwrite(folder+'/full_size_contact_sheet.jpg',np.vstack([np.hstack(panels[:2]),np.hstack(panels[2:])]),[cv2.IMWRITE_JPEG_QUALITY,95])
measurements={}
rois=[('lip',1,490,130,140,90),('decoration',1,410,250,200,180),('principal_fracture',159,410,260,200,190),('settled_faces',240,460,370,240,130)]
for name,frame,x,y,w,h in rois:
    panels=[];measurements[name]={}
    for label in ['aperture_wide','iteration_2','aperture_deep']:
        image=cv2.imread(ROOT+'/out/preview/'+label+'/%04d.png'%frame)
        crop=image[y:y+h,x:x+w]
        gray=cv2.cvtColor(crop,cv2.COLOR_BGR2GRAY)
        measurements[name][label]=float(cv2.Laplacian(gray,cv2.CV_32F).var())
        cv2.putText(crop,label,(5,15),cv2.FONT_HERSHEY_SIMPLEX,.4,(25,25,25),1,cv2.LINE_AA)
        panels.append(crop)
    cv2.imwrite(ROOT+'/out/preview/aperture_'+name+'_1to1.jpg',np.hstack(panels),[cv2.IMWRITE_JPEG_QUALITY,97])
json.dump(measurements,open(ROOT+'/out/camera_aperture_measurements.json','w'),indent=2)
