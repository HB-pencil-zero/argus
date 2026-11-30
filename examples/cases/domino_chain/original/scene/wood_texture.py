"""Meter-scale walnut from one smooth 3D deformation and its Jacobian.
The generated top-face maps sample table-local p=(x,y,0.0275) metres.
The longitudinal fibers are normalize(inverse(J_W) @ (1,0,0)).
All channel maps share W, growth radius, board cuts and growth phase.
"""
import numpy as np
import cv2
import os
import json

WIDTH, HEIGHT = 12288, 10240
ROOT = os.path.dirname(os.path.abspath(__file__)) if '__file__' in globals() else os.getcwd()
OUT = ROOT + '/out'
os.makedirs(OUT, exist_ok=True)
x = np.linspace(-1.175, 1.175, WIDTH, dtype=np.float32)[None, :]
ys = np.linspace(-.95, .95, HEIGHT, dtype=np.float32)
# Unequal-width boards are different cuts through the same virtual log.
edges = np.array([-.95, -.628, -.286, .021, .349, .648, .95], np.float32)
centers = (edges[:-1] + edges[1:]) / 2
cut_y = np.array([.024, -.015, .037, -.041, .013, -.027], np.float32)
cut_z = np.array([.169, .213, .192, .236, .181, .204], np.float32)
board_tone = np.array([.96, 1.025, .985, 1.04, .955, 1.01], np.float32)
albedo = np.empty((HEIGHT, WIDTH, 3), np.uint8)
fibers = np.empty((HEIGHT, WIDTH, 3), np.uint16)
height = np.empty((HEIGHT, WIDTH), np.uint16)
roughness = np.empty((HEIGHT, WIDTH), np.uint8)
angle_min, angle_max = 100., -100.
k1, k2, k3 = [2 * np.pi / wavelength for wavelength in [.78, .31, .137]]
for start in range(0, HEIGHT, 192):
    y = ys[start:start+192, None]
    a = k1*x + 1.15*np.sin(2*np.pi*y/.61)
    b = k2*x - .72*np.cos(2*np.pi*y/.43)
    c = k3*x + .55*np.sin(2*np.pi*y/.29)
    # W=(x, Wy, Wz). Smooth, nonseparable, metre-valued wood distortion.
    wy = y + .013*np.sin(a) + .005*np.sin(b) + .002*np.sin(c)
    zphase = 2*np.pi*x/.71 + 2*np.pi*y/.79
    zfine = 2*np.pi*x/.293 - 2*np.pi*y/.47
    wz = .0275 + .0028*np.sin(zphase) + .0013*np.sin(zfine)
    # Analytic spatial Jacobian, rows dWy/dp and dWz/dp.
    wy_x = .013*k1*np.cos(a) + .005*k2*np.cos(b) + .002*k3*np.cos(c)
    wy_y = 1 + .013*np.cos(a)*1.15*(2*np.pi/.61)*np.cos(2*np.pi*y/.61)
    wy_y += .005*np.cos(b)*.72*(2*np.pi/.43)*np.sin(2*np.pi*y/.43)
    wy_y += .002*np.cos(c)*.55*(2*np.pi/.29)*np.cos(2*np.pi*y/.29)
    wz_x = .0028*(2*np.pi/.71)*np.cos(zphase) + .0013*(2*np.pi/.293)*np.cos(zfine)
    wz_y = .0028*(2*np.pi/.79)*np.cos(zphase) - .0013*(2*np.pi/.47)*np.cos(zfine)
    # Localized log distortion gently deflects grain around restrained knots.
    for knot_x, knot_y, amplitude in [(-.88,-.43,.008),(.46,.31,.009),(-.23,.71,.006)]:
        u = (x-knot_x)/.21
        v = (y-knot_y)/.074
        envelope = np.exp(-.8*u*u-.5*v*v)
        wy += amplitude*v*envelope
        wy_x += amplitude*v*envelope*(-1.6*u/.21)
        wy_y += amplitude*envelope*(1-v*v)/.074
    # First inverse-Jacobian column is cross(Jrow_y,Jrow_z)/det(J).
    # det(J)=wy_y stays positive, so normalization removes that scale.
    tangent = np.stack(np.broadcast_arrays(wy_y, -wy_x, wy_x*wz_y-wy_y*wz_x), axis=-1)
    tangent /= np.linalg.norm(tangent, axis=-1, keepdims=True)
    fibers[start:start+len(y)] = np.round(np.clip(tangent*.5+.5, 0, 1)*65535).astype(np.uint16)
    angle = np.degrees(np.arctan2(tangent[...,1], tangent[...,0]))
    angle_min = min(angle_min, float(angle.min()));angle_max = max(angle_max, float(angle.max()))
    board = np.clip(np.searchsorted(edges, y, side='right')-1, 0, 5)
    radial_y = wy - centers[board] + cut_y[board]
    radial_z = wz + cut_z[board]
    radius = np.sqrt(radial_y**2 + radial_z**2)
    # Uneven annual growth spacing, sampled from the deformed virtual log.
    growth = radius/.0044 + .32*np.sin(radius*2*np.pi/.031) + .19*np.sin(radius*2*np.pi/.0137)
    phase = np.mod(growth, 1)
    latewood = np.exp(-((phase-.79)/.19)**2)
    figure = .5*np.sin(radius*2*np.pi/.079) + .3*np.sin(radius*2*np.pi/.143+.7)
    long_variation = np.sin(x*2*np.pi/.71+radius*41)*np.sin(x*2*np.pi/.213-radius*93)
    # Sparse, longitudinally elongated pores, distributed by growth phase.
    cell = np.floor(x/.0019 + .32*np.sin(radius*112))
    ring = np.floor(growth)
    seed = np.mod(np.sin(cell*127.1+ring*311.7+board*19.3)*43758.5453,1)
    pore_x = np.mod(x/.0019 + .32*np.sin(radius*112),1)
    pores = np.exp(-((phase-.34)/.043)**2)*np.exp(-((pore_x-.5)/.32)**4)*(seed>.68)
    # Grain colors remain restrained chocolate brown, with coordinated finish.
    fine_fiber = .025*np.sin(growth*2*np.pi*7.73 + .24*np.sin(x*2*np.pi/.17+radius*59))
    fine_fiber += .014*np.sin(growth*2*np.pi*13.17 + .19*np.sin(x*2*np.pi/.37-radius*87))
    tone = (1 + fine_fiber + .095*figure + .032*long_variation - .090*latewood - .055*pores)*board_tone[board]
    boundary = np.minimum(y-edges[board], edges[board+1]-y)
    seam = np.exp(-(boundary/.00032)**2)
    tone *= 1-.07*seam
    rgb = np.array([86., 55., 35.],np.float32)*tone[...,None]
    rgb[...,0] += figure*1.5;rgb[...,2] += figure*.9
    albedo[start:start+len(y)] = np.clip(rgb,0,255).astype(np.uint8)
    relief = .56 - .065*pores - .012*latewood + .012*long_variation
    height[start:start+len(y)] = np.round(np.clip(relief,0,1)*65535).astype(np.uint16)
    finish = .365 + .018*figure + .015*latewood + .012*pores + (board_tone[board]-1)*.18
    roughness[start:start+len(y)] = np.round(np.clip(finish,0,1)*255).astype(np.uint8)
    print('wood rows',start+len(y), '/',HEIGHT,flush=True)
cv2.imwrite(OUT+'/walnut_albedo.png',albedo[:,:,::-1])
cv2.imwrite(OUT+'/walnut_fiber.png',fibers[:,:,::-1])
height = cv2.GaussianBlur(height,(5,5),.7)
cv2.imwrite(OUT+'/walnut_height.png',height)
cv2.imwrite(OUT+'/walnut_roughness.png',roughness)
cv2.imwrite(OUT+'/wood_audit.jpg',cv2.resize(albedo[:,:,::-1],(1365,1024)))
json.dump({'resolution':[WIDTH,HEIGHT], 'extent_m':[2.35,1.90], 'texel_pitch_m':[2.35/(WIDTH-1),1.9/(HEIGHT-1)], 'fiber_angle_degrees':[angle_min,angle_max], 'field':'W=(x, y+multiscale smooth warp, z+multiscale smooth warp)', 'jacobian':'analytic spatial derivatives; normalize(inverse(J_W) @ e_x)', 'roughness_range':[float(roughness.min()/255),float(roughness.max()/255)], 'height_range':[float(height.min()/65535),float(height.max()/65535)], 'fiber_encoding':'signed object-space RGB16, Non-Color; decode 2*rgb-1'},open(OUT+'/wood_field_audit.json','w'),indent=2)
