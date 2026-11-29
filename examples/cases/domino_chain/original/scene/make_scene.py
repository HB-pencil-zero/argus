"""Reproducible procedural cinema / Bullet rigid-body domino pipeline.
Full delivery: blender -b -t 8 -P make_scene.py -- --deliver
Build: blender -b -t 8 -P make_scene.py -- --build
Render: CUDA_VISIBLE_DEVICES=0 blender -b out/scene.blend -t 6 -P make_scene.py -- --render 1 60
Preview: ... -- --preview 1 80 160 240
All simulation caches reside in @ARGUS_TMP@/argus_v64_domino_r0_g0_g0.
"""
import bpy, math, os, sys, json, random, argparse, subprocess
from mathutils import Vector
ROOT=os.path.dirname(os.path.abspath(__file__))
TMP='@ARGUS_TMP@/argus_v64_domino_r0_g0_g0'
os.makedirs(TMP,exist_ok=True);os.environ['TMPDIR']=TMP
os.makedirs(ROOT+'/out/frames',exist_ok=True);os.makedirs(ROOT+'/out/preview',exist_ok=True)
random.seed(19)

WOOD_TEXTURE_SOURCE = '"""Meter-scale walnut from one smooth 3D deformation and its Jacobian.\nThe generated top-face maps sample table-local p=(x,y,0.0275) metres.\nThe longitudinal fibers are normalize(inverse(J_W) @ (1,0,0)).\nAll channel maps share W, growth radius, board cuts and growth phase.\n"""\nimport numpy as np\nimport cv2\nimport os\nimport json\n\nWIDTH, HEIGHT = 12288, 10240\nROOT = os.path.dirname(os.path.abspath(__file__)) if \'__file__\' in globals() else os.getcwd()\nOUT = ROOT + \'/out\'\nos.makedirs(OUT, exist_ok=True)\nx = np.linspace(-1.175, 1.175, WIDTH, dtype=np.float32)[None, :]\nys = np.linspace(-.95, .95, HEIGHT, dtype=np.float32)\n# Unequal-width boards are different cuts through the same virtual log.\nedges = np.array([-.95, -.628, -.286, .021, .349, .648, .95], np.float32)\ncenters = (edges[:-1] + edges[1:]) / 2\ncut_y = np.array([.024, -.015, .037, -.041, .013, -.027], np.float32)\ncut_z = np.array([.169, .213, .192, .236, .181, .204], np.float32)\nboard_tone = np.array([.96, 1.025, .985, 1.04, .955, 1.01], np.float32)\nalbedo = np.empty((HEIGHT, WIDTH, 3), np.uint8)\nfibers = np.empty((HEIGHT, WIDTH, 3), np.uint16)\nheight = np.empty((HEIGHT, WIDTH), np.uint16)\nroughness = np.empty((HEIGHT, WIDTH), np.uint8)\nangle_min, angle_max = 100., -100.\nk1, k2, k3 = [2 * np.pi / wavelength for wavelength in [.78, .31, .137]]\nfor start in range(0, HEIGHT, 192):\n    y = ys[start:start+192, None]\n    a = k1*x + 1.15*np.sin(2*np.pi*y/.61)\n    b = k2*x - .72*np.cos(2*np.pi*y/.43)\n    c = k3*x + .55*np.sin(2*np.pi*y/.29)\n    # W=(x, Wy, Wz). Smooth, nonseparable, metre-valued wood distortion.\n    wy = y + .013*np.sin(a) + .005*np.sin(b) + .002*np.sin(c)\n    zphase = 2*np.pi*x/.71 + 2*np.pi*y/.79\n    zfine = 2*np.pi*x/.293 - 2*np.pi*y/.47\n    wz = .0275 + .0028*np.sin(zphase) + .0013*np.sin(zfine)\n    # Analytic spatial Jacobian, rows dWy/dp and dWz/dp.\n    wy_x = .013*k1*np.cos(a) + .005*k2*np.cos(b) + .002*k3*np.cos(c)\n    wy_y = 1 + .013*np.cos(a)*1.15*(2*np.pi/.61)*np.cos(2*np.pi*y/.61)\n    wy_y += .005*np.cos(b)*.72*(2*np.pi/.43)*np.sin(2*np.pi*y/.43)\n    wy_y += .002*np.cos(c)*.55*(2*np.pi/.29)*np.cos(2*np.pi*y/.29)\n    wz_x = .0028*(2*np.pi/.71)*np.cos(zphase) + .0013*(2*np.pi/.293)*np.cos(zfine)\n    wz_y = .0028*(2*np.pi/.79)*np.cos(zphase) - .0013*(2*np.pi/.47)*np.cos(zfine)\n    # Localized log distortion gently deflects grain around restrained knots.\n    for knot_x, knot_y, amplitude in [(-.88,-.43,.008),(.46,.31,.009),(-.23,.71,.006)]:\n        u = (x-knot_x)/.21\n        v = (y-knot_y)/.074\n        envelope = np.exp(-.8*u*u-.5*v*v)\n        wy += amplitude*v*envelope\n        wy_x += amplitude*v*envelope*(-1.6*u/.21)\n        wy_y += amplitude*envelope*(1-v*v)/.074\n    # First inverse-Jacobian column is cross(Jrow_y,Jrow_z)/det(J).\n    # det(J)=wy_y stays positive, so normalization removes that scale.\n    tangent = np.stack(np.broadcast_arrays(wy_y, -wy_x, wy_x*wz_y-wy_y*wz_x), axis=-1)\n    tangent /= np.linalg.norm(tangent, axis=-1, keepdims=True)\n    fibers[start:start+len(y)] = np.round(np.clip(tangent*.5+.5, 0, 1)*65535).astype(np.uint16)\n    angle = np.degrees(np.arctan2(tangent[...,1], tangent[...,0]))\n    angle_min = min(angle_min, float(angle.min()));angle_max = max(angle_max, float(angle.max()))\n    board = np.clip(np.searchsorted(edges, y, side=\'right\')-1, 0, 5)\n    radial_y = wy - centers[board] + cut_y[board]\n    radial_z = wz + cut_z[board]\n    radius = np.sqrt(radial_y**2 + radial_z**2)\n    # Uneven annual growth spacing, sampled from the deformed virtual log.\n    growth = radius/.0044 + .32*np.sin(radius*2*np.pi/.031) + .19*np.sin(radius*2*np.pi/.0137)\n    phase = np.mod(growth, 1)\n    latewood = np.exp(-((phase-.79)/.19)**2)\n    figure = .5*np.sin(radius*2*np.pi/.079) + .3*np.sin(radius*2*np.pi/.143+.7)\n    long_variation = np.sin(x*2*np.pi/.71+radius*41)*np.sin(x*2*np.pi/.213-radius*93)\n    # Sparse, longitudinally elongated pores, distributed by growth phase.\n    cell = np.floor(x/.0019 + .32*np.sin(radius*112))\n    ring = np.floor(growth)\n    seed = np.mod(np.sin(cell*127.1+ring*311.7+board*19.3)*43758.5453,1)\n    pore_x = np.mod(x/.0019 + .32*np.sin(radius*112),1)\n    pores = np.exp(-((phase-.34)/.043)**2)*np.exp(-((pore_x-.5)/.32)**4)*(seed>.68)\n    # Grain colors remain restrained chocolate brown, with coordinated finish.\n    fine_fiber = .025*np.sin(growth*2*np.pi*7.73 + .24*np.sin(x*2*np.pi/.17+radius*59))\n    fine_fiber += .014*np.sin(growth*2*np.pi*13.17 + .19*np.sin(x*2*np.pi/.37-radius*87))\n    tone = (1 + fine_fiber + .095*figure + .032*long_variation - .090*latewood - .055*pores)*board_tone[board]\n    boundary = np.minimum(y-edges[board], edges[board+1]-y)\n    seam = np.exp(-(boundary/.00032)**2)\n    tone *= 1-.07*seam\n    rgb = np.array([86., 55., 35.],np.float32)*tone[...,None]\n    rgb[...,0] += figure*1.5;rgb[...,2] += figure*.9\n    albedo[start:start+len(y)] = np.clip(rgb,0,255).astype(np.uint8)\n    relief = .56 - .065*pores - .012*latewood + .012*long_variation\n    height[start:start+len(y)] = np.round(np.clip(relief,0,1)*65535).astype(np.uint16)\n    finish = .365 + .018*figure + .015*latewood + .012*pores + (board_tone[board]-1)*.18\n    roughness[start:start+len(y)] = np.round(np.clip(finish,0,1)*255).astype(np.uint8)\n    print(\'wood rows\',start+len(y), \'/\',HEIGHT,flush=True)\ncv2.imwrite(OUT+\'/walnut_albedo.png\',albedo[:,:,::-1])\ncv2.imwrite(OUT+\'/walnut_fiber.png\',fibers[:,:,::-1])\nheight = cv2.GaussianBlur(height,(5,5),.7)\ncv2.imwrite(OUT+\'/walnut_height.png\',height)\ncv2.imwrite(OUT+\'/walnut_roughness.png\',roughness)\ncv2.imwrite(OUT+\'/wood_audit.jpg\',cv2.resize(albedo[:,:,::-1],(1365,1024)))\njson.dump({\'resolution\':[WIDTH,HEIGHT], \'extent_m\':[2.35,1.90], \'texel_pitch_m\':[2.35/(WIDTH-1),1.9/(HEIGHT-1)], \'fiber_angle_degrees\':[angle_min,angle_max], \'field\':\'W=(x, y+multiscale smooth warp, z+multiscale smooth warp)\', \'jacobian\':\'analytic spatial derivatives; normalize(inverse(J_W) @ e_x)\', \'roughness_range\':[float(roughness.min()/255),float(roughness.max()/255)], \'height_range\':[float(height.min()/65535),float(height.max()/65535)], \'fiber_encoding\':\'signed object-space RGB16, Non-Color; decode 2*rgb-1\'},open(OUT+\'/wood_field_audit.json\',\'w\'),indent=2)\n'

def mat(name,color,rough=.3,metal=0):
 m=bpy.data.materials.new(name);m.diffuse_color=(*color,1);m.use_nodes=True;p=m.node_tree.nodes.get('Principled BSDF');p.inputs['Base Color'].default_value=(*color,1);p.inputs['Roughness'].default_value=rough;p.inputs['Metallic'].default_value=metal;return m

def assign(o,m):o.data.materials.append(m);return o

def cube(name,loc,dim,m=None,bevel=0):
 bpy.ops.mesh.primitive_cube_add(size=1,location=loc);o=bpy.context.object;o.name=name;o.dimensions=dim;bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
 if m:assign(o,m)
 if bevel:
  mo=o.modifiers.new('Crafted eased edges','BEVEL');mo.width=bevel;mo.segments=4
  mo=o.modifiers.new('Weighted surface normals','WEIGHTED_NORMAL')
 return o

def cylinder(name,loc,r,depth,m=None,vertices=64):
 bpy.ops.mesh.primitive_cylinder_add(vertices=vertices,radius=r,depth=depth,location=loc);o=bpy.context.object;o.name=name
 if m:assign(o,m)
 mo=o.modifiers.new('Edge glints','BEVEL');mo.width=min(r*.07,.001);mo.segments=3
 o.modifiers.new('Normals','WEIGHTED_NORMAL')
 return o

def sphere(name,loc,r,m):
 bpy.ops.mesh.primitive_uv_sphere_add(segments=48,ring_count=24,radius=r,location=loc);o=bpy.context.object;o.name=name;assign(o,m)
 for p in o.data.polygons:p.use_smooth=True
 return o

def rb(o,typ='ACTIVE',shape='BOX',mass=.012):
 bpy.context.view_layer.objects.active=o;bpy.ops.rigidbody.object_add();r=o.rigid_body;r.type=typ;r.collision_shape=shape;r.use_margin=True;r.collision_margin=.0002;r.friction=.48;r.restitution=.02;r.mass=mass;r.use_deactivation=False;return r

def aim(o,target):o.rotation_euler=(Vector(target)-o.location).to_track_quat('-Z','Y').to_euler()
def area(name,loc,target,power,color,size,shape='DISK',size_y=None):
 d=bpy.data.lights.new(name,'AREA');d.energy=power;d.color=color;d.shape=shape;d.size=size
 if size_y is not None:d.size_y=size_y
 o=bpy.data.objects.new(name,d);bpy.context.collection.objects.link(o);o.location=loc;aim(o,target);return o

def noise_finish(m,scale,rough,amp):
 n=m.node_tree.nodes;l=m.node_tree.links;p=n.get('Principled BSDF');t=n.new('ShaderNodeTexNoise');t.inputs['Scale'].default_value=scale;t.inputs['Detail'].default_value=2
 r=n.new('ShaderNodeMapRange');r.inputs['From Min'].default_value=0;r.inputs['From Max'].default_value=1;r.inputs['To Min'].default_value=rough*.8;r.inputs['To Max'].default_value=rough*1.2;l.new(t.outputs['Fac'],r.inputs['Value']);l.new(r.outputs[0],p.inputs['Roughness'])
 b=n.new('ShaderNodeBump');b.inputs['Strength'].default_value=.18;b.inputs['Distance'].default_value=amp;l.new(t.outputs['Fac'],b.inputs['Height']);l.new(b.outputs[0],p.inputs['Normal'])

def repair_look():
 """Reshape the diagnosed reflection source without touching Bullet objects."""
 s=bpy.context.scene
 offending=bpy.data.objects.get('Narrow golden edge')
 if offending:bpy.data.objects.remove(offending,do_unlink=True)
 old_strip=bpy.data.objects.get('Soft neutral reflection strip')
 if old_strip:bpy.data.objects.remove(old_strip,do_unlink=True)
 source_location=Vector((-.35,1.0,1.2));contact=Vector((0,0,.02))
 distance=(source_location-contact).length
 width=2*distance*math.tan(math.radians(5)/2)
 bpy.ops.mesh.primitive_plane_add(size=1,location=source_location)
 strip=bpy.context.object;strip.name='Soft neutral reflection strip'
 strip.dimensions=(width,.8,1);aim(strip,contact)
 bpy.ops.object.transform_apply(location=False,rotation=False,scale=True)
 strip.visible_camera=False
 material=bpy.data.materials.get('Feathered white strip | neutral dielectric reflections')
 if not material:material=bpy.data.materials.new('Feathered white strip | neutral dielectric reflections')
 material.use_nodes=True;n=material.node_tree.nodes;l=material.node_tree.links;n.clear()
 uv=n.new('ShaderNodeTexCoord');separate=n.new('ShaderNodeSeparateXYZ')
 ramp=n.new('ShaderNodeValToRGB');ramp.color_ramp.interpolation='EASE'
 ramp.color_ramp.elements[0].position=0;ramp.color_ramp.elements[0].color=(0,0,0,1)
 ramp.color_ramp.elements[1].position=1;ramp.color_ramp.elements[1].color=(0,0,0,1)
 for position in [.2,.8]:ramp.color_ramp.elements.new(position).color=(1,1,1,1)
 emission=n.new('ShaderNodeEmission');emission.inputs['Strength'].default_value=4
 output=n.new('ShaderNodeOutputMaterial')
 l.new(uv.outputs['UV'],separate.inputs['Vector']);l.new(separate.outputs['X'],ramp.inputs['Fac'])
 l.new(ramp.outputs['Color'],emission.inputs['Color']);l.new(emission.outputs['Emission'],output.inputs['Surface'])
 assign(strip,material)
 strip['angular_width_degrees']=5;strip['width_m']=width
 key=bpy.data.objects['Large warm window'];key.data.color=(1,.72,.46)
 key.location=(1.23,-1.03,1.4);aim(key,contact)
 key.data.shape='RECTANGLE';key.data.size=.26;key.data.size_y=.7;key.data.energy=150
 fill=bpy.data.objects['Cool sky return'];fill.data.color=(.38,.64,1)
 fill.data.shape='RECTANGLE';fill.data.size=.35;fill.data.size_y=.9;fill.data.energy=85
 receivers=bpy.data.collections.get('Background lighting receivers')
 if not receivers:
  receivers=bpy.data.collections.new('Background lighting receivers');s.collection.children.link(receivers)
 for obj in s.objects:
  if obj.name.startswith(('Distant plaster wall','Far console','Console legs','Library book')) and obj.name not in receivers.objects:
   receivers.objects.link(obj)
 background=bpy.data.objects.get('Cool background depth panel')
 if not background:background=area('Cool background depth panel',(0,1.2,1.8),(0,2.8,.55),250,(.55,.72,1),2.8,'RECTANGLE',.8)
 background.data.energy=250
 background.light_linking.receiver_collection=receivers
 set_receivers=bpy.data.collections.get('Set surface lighting receivers')
 if not set_receivers:
  set_receivers=bpy.data.collections.new('Set surface lighting receivers');s.collection.children.link(set_receivers)
 for obj in s.objects:
  if obj.type in {'MESH','FONT','CURVE'} and not obj.name.startswith(('Domino_','Branch','Soft neutral reflection','Room air volume')) and not (obj.rigid_body and obj.rigid_body.type=='ACTIVE') and obj.name not in set_receivers.objects:
   set_receivers.objects.link(obj)
 set_light=bpy.data.objects.get('Warm set bounce panel')
 if not set_light:set_light=area('Warm set bounce panel',(-1.1,-.7,1.8),contact,125,(1,.79,.59),1.35,'RECTANGLE',.75)
 set_light.light_linking.receiver_collection=set_receivers
 lacquer=bpy.data.materials['Deep petrol lacquer'];nodes=lacquer.node_tree.nodes;links=lacquer.node_tree.links
 principled=nodes.get('Principled BSDF');principled.inputs['Roughness'].default_value=.30
 principled.inputs['Coat Roughness'].default_value=.20
 noise=next(node for node in nodes if node.type=='TEX_NOISE')
 base_range=next(link.from_node for link in principled.inputs['Roughness'].links)
 base_range.inputs['To Min'].default_value=.285;base_range.inputs['To Max'].default_value=.315
 coat_range=nodes.get('Independent coating roughness')
 if not coat_range:coat_range=nodes.new('ShaderNodeMapRange');coat_range.name='Independent coating roughness'
 coat_range.inputs['To Min'].default_value=.19;coat_range.inputs['To Max'].default_value=.21
 links.new(noise.outputs['Fac'],coat_range.inputs['Value']);links.new(coat_range.outputs[0],principled.inputs['Coat Roughness'])
 s['physics_cache_location']=TMP
 s['repair']='Neutral UV-feathered 5-degree strip and mirror-family-positioned narrow warm key. Fixed teal dielectric pigment. Independent 5% base/coating roughness variation. Rectangular cool fill. Linked warm set bounce and cool background depth panels.'

def repair_saved_scene():
 """Save an audited shading-only revision of the existing embedded bake."""
 configure();repair_look();bpy.context.scene.frame_set(1)
 assert bpy.context.scene.rigidbody_world.point_cache.is_baked
 bpy.context.preferences.filepaths.save_version=0
 bpy.ops.wm.save_as_mainfile(filepath=ROOT+'/out/scene.blend')

def wood_material(existing=None):
 """Shared distorted fibers beneath a smooth dielectric walnut finish."""
 material = existing or mat('Quarter-sawn American walnut | continuous meter-scale grain', (.12,.05,.023), .365)
 nodes = material.node_tree.nodes
 links = material.node_tree.links
 nodes.clear()
 principal = nodes.new('ShaderNodeBsdfPrincipled')
 output = nodes.new('ShaderNodeOutputMaterial')
 links.new(principal.outputs['BSDF'], output.inputs['Surface'])
 principal.inputs['Anisotropic'].default_value = .55
 principal.inputs['Coat Weight'].default_value = .36
 principal.inputs['Coat Roughness'].default_value = .23
 principal.inputs['Metallic'].default_value = 0
 coordinates = nodes.new('ShaderNodeTexCoord')
 scale = nodes.new('ShaderNodeVectorMath')
 scale.operation = 'MULTIPLY'
 scale.inputs[1].default_value = (1/2.35, 1/1.9, 0)
 offset = nodes.new('ShaderNodeVectorMath')
 offset.operation = 'ADD'
 offset.inputs[1].default_value = (.5, .5, 0)
 links.new(coordinates.outputs['Object'], scale.inputs[0])
 links.new(scale.outputs['Vector'], offset.inputs[0])
 maps = {}
 for channel in ['albedo', 'fiber', 'height', 'roughness']:
  filename = 'walnut_' + channel + '.png'
  for old_image in list(bpy.data.images):
   if old_image.name.startswith(filename) and old_image.users == 0:
    bpy.data.images.remove(old_image)
  texture = nodes.new('ShaderNodeTexImage')
  texture.name = 'Shared W field | ' + channel
  texture.label = texture.name
  texture.image = bpy.data.images.load(ROOT+'/out/'+filename, check_existing=False)
  texture.image.colorspace_settings.name = 'sRGB' if channel == 'albedo' else 'Non-Color'
  texture.image.pack()
  texture.extension = 'EXTEND'
  texture.interpolation = 'Linear'
  links.new(offset.outputs['Vector'], texture.inputs['Vector'])
  maps[channel] = texture
 links.new(maps['albedo'].outputs['Color'], principal.inputs['Base Color'])
 links.new(maps['roughness'].outputs['Color'], principal.inputs['Roughness'])
 decode_scale = nodes.new('ShaderNodeVectorMath')
 decode_scale.operation = 'SCALE'
 decode_scale.inputs['Scale'].default_value = 2
 decode_offset = nodes.new('ShaderNodeVectorMath')
 decode_offset.operation = 'ADD'
 decode_offset.inputs[1].default_value = (-1,-1,-1)
 transform = nodes.new('ShaderNodeVectorTransform')
 transform.vector_type = 'VECTOR'
 transform.convert_from = 'OBJECT'
 transform.convert_to = 'WORLD'
 links.new(maps['fiber'].outputs['Color'], decode_scale.inputs[0])
 links.new(decode_scale.outputs['Vector'], decode_offset.inputs[0])
 links.new(decode_offset.outputs['Vector'], transform.inputs['Vector'])
 links.new(transform.outputs['Vector'], principal.inputs['Tangent'])
 bump = nodes.new('ShaderNodeBump')
 bump.name = 'Growth-phase pores beneath smooth finish'
 bump.inputs['Distance'].default_value = .00006
 bump.inputs['Strength'].default_value = .30
 links.new(maps['height'].outputs['Color'], bump.inputs['Height'])
 links.new(bump.outputs['Normal'], principal.inputs['Normal'])
 material['wood_field'] = 'Table-local metres, analytic inverse-Jacobian fibers, common distorted growth radius.'
 material['structural_map_texel_pitch_m'] = (2.35/12287,1.9/10239)
 material['finish_model'] = 'Principled surface anisotropy approximation with independent smooth coat normal.'
 return material

def upgrade_saved_wood():
 """Revise only the walnut node tree, preserving the embedded Bullet cache."""
 scene = bpy.context.scene
 scene.cycles.samples = 512
 scene.cycles.adaptive_threshold = .004
 assert scene.rigidbody_world.point_cache.is_baked
 subprocess.run(['@ARGUS_PYTHON@','-c',WOOD_TEXTURE_SOURCE],cwd=ROOT,check=True)
 table = bpy.data.objects['Walnut tabletop | 2.35 x 1.90 meters']
 wood_material(table.data.materials[0])
 scene['physics_cache_location'] = TMP
 scene['wood_repair'] = 'Correlated distorted-growth walnut with signed fiber tangent, growth-phase pores and smooth dielectric coat.'
 scene.frame_set(1)
 bpy.context.preferences.filepaths.save_version = 0
 bpy.ops.wm.save_as_mainfile(filepath=ROOT+'/out/scene.blend')


def lathe(name,profile,m,loc=(0,0,0),segments=96):
 verts=[];faces=[]
 for r,z in profile:
  for j in range(segments):
   a=j*2*math.pi/segments;verts.append((r*math.cos(a),r*math.sin(a),z))
 for i in range(len(profile)-1):
  for j in range(segments):
   a=i*segments+j;b=i*segments+(j+1)%segments;faces.append((a,b,b+segments,a+segments))
 me=bpy.data.meshes.new(name);me.from_pydata(verts,[],faces);me.update();o=bpy.data.objects.new(name,me);bpy.context.collection.objects.link(o);o.location=loc;assign(o,m)
 for p in me.polygons:p.use_smooth=True
 return o

def text_obj(name,words,loc,size,m,rot=(0,0,0)):
 cu=bpy.data.curves.new(name,'FONT');cu.body=words;cu.size=size;cu.extrude=.0001;cu.align_x='CENTER';o=bpy.data.objects.new(name,cu);bpy.context.collection.objects.link(o);o.location=loc;o.rotation_euler=rot;assign(o,m);return o

def templates(lacquer,ivory,brass):
 patterns={1:[(0,0)],2:[(-1,-1),(1,1)],3:[(-1,-1),(0,0),(1,1)],4:[(-1,-1),(-1,1),(1,-1),(1,1)],5:[(-1,-1),(-1,1),(0,0),(1,-1),(1,1)],6:[(y,z) for y in (-1,1) for z in (-1,0,1)]}
 result=[]
 for k,(upper,lower) in enumerate([(6,4),(5,2),(3,1),(4,4),(2,6),(5,5),(3,6),(1,2)]):
  body=cube('master', (0,0,0),(.008,.025,.05),lacquer,.00105)
  bpy.context.view_layer.objects.active=body
  for mod in list(body.modifiers):bpy.ops.object.modifier_apply(modifier=mod.name)
  cutters=[];inlays=[]
  for side in [-1,1]:
   for number,offset in [(upper,.012),(lower,-.012)]:
    for y,z in patterns[number]:
     yy=y*.006;zz=offset+z*.0055
     bpy.ops.mesh.primitive_cylinder_add(vertices=24,radius=.00185,depth=.00135,location=(side*.004,yy,zz),rotation=(0,math.pi/2,0));cutters.append(bpy.context.object)
     bpy.ops.mesh.primitive_cylinder_add(vertices=24,radius=.00165,depth=.00012,location=(side*.0034,yy,zz),rotation=(0,math.pi/2,0));o=bpy.context.object;assign(o,ivory);inlays.append(o)
   cut=cube('Divider recess',(side*.004,0,0),(.00125,.020,.0008));cutters.append(cut)
   o=cube('Brass divider inlay',(side*.00345,0,0),(.0001,.019,.00042),brass);inlays.append(o)
  bpy.ops.object.select_all(action='DESELECT')
  for o in cutters:o.select_set(True)
  bpy.context.view_layer.objects.active=cutters[0];bpy.ops.object.join();c=bpy.context.object
  bpy.context.view_layer.objects.active=body;mod=body.modifiers.new('Genuinely engraved pip wells','BOOLEAN');mod.operation='DIFFERENCE';mod.object=c;bpy.ops.object.modifier_apply(modifier=mod.name);bpy.data.objects.remove(c,do_unlink=True)
  bpy.ops.object.select_all(action='DESELECT')
  for o in inlays:o.select_set(True)
  bpy.context.view_layer.objects.active=inlays[0];bpy.ops.object.join();ip=bpy.context.object
  # put inlay origin at domino origin before linking
  bpy.context.scene.cursor.location=(0,0,0);bpy.ops.object.origin_set(type='ORIGIN_CURSOR');bpy.ops.object.transform_apply(location=False,rotation=True,scale=True)
  result.append((body.data,ip.data))
  bpy.data.objects.remove(body,do_unlink=True);bpy.data.objects.remove(ip,do_unlink=True)
 return result

def configure():
 s=bpy.context.scene;s.render.engine='CYCLES';s.cycles.device='GPU'
 prefs=bpy.context.preferences.addons['cycles'].preferences;prefs.compute_device_type='OPTIX';prefs.get_devices()
 for dev in prefs.devices:dev.use=(dev.type=='OPTIX')
 s.cycles.samples=512;s.cycles.use_denoising=True;s.cycles.denoiser='OPTIX';s.cycles.adaptive_threshold=.004
 s.cycles.max_bounces=10;s.cycles.diffuse_bounces=4;s.cycles.glossy_bounces=6;s.cycles.transmission_bounces=8;s.cycles.volume_bounces=2;s.cycles.transparent_max_bounces=32
 s.cycles.volume_step_rate=.5;s.cycles.sample_clamp_indirect=4
 s.render.resolution_x=1280;s.render.resolution_y=720;s.render.resolution_percentage=100;s.render.fps=24;s.frame_start=1;s.frame_end=240
 s.render.image_settings.file_format='PNG';s.render.image_settings.color_mode='RGB';s.render.image_settings.color_depth='8';s.render.film_transparent=False
 s.view_settings.view_transform='AgX';s.view_settings.look='AgX - Medium High Contrast';s.view_settings.exposure=-.15
 s.render.use_motion_blur=True;s.render.motion_blur_shutter=.25
 s.render.use_persistent_data=True
 return s

def build():
 bpy.ops.object.select_all(action='SELECT');bpy.ops.object.delete(use_global=False);s=configure()
 s.world.use_nodes=True;n=s.world.node_tree.nodes;l=s.world.node_tree.links;n.clear();e=n.new('ShaderNodeTexEnvironment');e.image=bpy.data.images.load('@ARGUS_ASSETS@/sink/blinds_4k.hdr');e.image.pack();bg=n.new('ShaderNodeBackground');bg.inputs[1].default_value=.16;o=n.new('ShaderNodeOutputWorld');l.new(e.outputs[0],bg.inputs[0]);l.new(bg.outputs[0],o.inputs[0])
 subprocess.run(['@ARGUS_PYTHON@','-c',WOOD_TEXTURE_SOURCE],cwd=ROOT,check=True)
 walnut=wood_material()
 lacquer=mat('Deep petrol lacquer',(.008,.045,.052),.22);p=lacquer.node_tree.nodes.get('Principled BSDF');p.inputs['Coat Weight'].default_value=.38;p.inputs['Coat Roughness'].default_value=.16;noise_finish(lacquer,180,.23,.000018)
 red=mat('Oxblood lacquer | chapter markers',(.23,.025,.012),.24);p=red.node_tree.nodes.get('Principled BSDF');p.inputs['Coat Weight'].default_value=.35;noise_finish(red,180,.23,.000018)
 ivory=mat('Warm porcelain inlaid pips',(.86,.82,.69),.28);brass=mat('Aged satin brass',(.42,.24,.075),.27,.8);noise_finish(brass,110,.28,.000015)
 black=mat('Blackened steel',(.012,.016,.018),.28,.65);paper=mat('Ivory book paper',(.56,.49,.35),.72);linen=mat('Amber woven lampshade',(.55,.36,.17),.7);noise_finish(linen,380,.7,.00025)
 table=cube('Walnut tabletop | 2.35 x 1.90 meters',(0,0,-.0275),(2.35,1.9,.055),walnut,.016);rb(table,'PASSIVE')
 # Routed tabletop lip and legs, all at real-world scale.
 cube('Under-table apron',(0,0,-.10),(2.18,1.74,.10),walnut,.008)
 for x in [-.96,.96]:
  for y in [-.73,.73]:cube('Tapered dark table leg',(x,y,-.41),(.065,.065,.65),black,.008)
 floor=mat('Warm oak room floor',(.13,.092,.06),.5);noise_finish(floor,20,.5,.0003);cube('Room floor',(0,0,-.78),(12,12,.04),floor)
 wall=mat('Olive plaster',(.085,.10,.085),.85);noise_finish(wall,40,.8,.001);cube('Distant plaster wall',(0,3,1.4),(12,.15,4.5),wall,.02)
 # Real books: layered paper blocks, cloth boards, spines, gold stamped titles.
 for j,(pos,dim,col,title) in enumerate([((-.73,.64,.032),(.34,.23,.06),(.09,.12,.10),'THE ART OF PLAY'),((-.70,.65,.088),(.30,.21,.048),(.22,.055,.025),'MOTION / FORM'),((-.72,.65,.13),(.28,.20,.034),(.09,.12,.15),'COLLECTED OBJECTS')]):
  x,y,z=pos;w,d,h=dim;cover=mat('Bookcloth '+str(j),col,.67);noise_finish(cover,260,.67,.00012)
  cube('Book pages '+str(j),(x,y,z),(w-.012,d-.012,h-.008),paper,.003)
  for zz in [z-h/2,z+h/2]:cube('Book cloth board',(x,y,zz),(w,d,.004),cover,.002)
  cube('Rounded book spine',(x,y-d/2,z),(w,.008,h),cover,.004)
  text_obj('Gold foil title',title,(x,y-d/2-.0042,z-.003),.008,brass,(math.pi/2,0,0))
  for line in range(12):cube('Fine page edge',(x,y-d/2-.0002,z-h*.35+line*h*.06),(w-.025,.00025,.0002),paper)
 # Table lamp, asymmetric background practical.
 lx,ly=.77,.65
 lathe('Weighted brass lamp foot',[(0,0),(.105,0),(.11,.009),(.1,.021),(.05,.03),(0,.03)],brass,(lx,ly,0))
 cylinder('Lamp stem',(lx,ly,.23),.009,.43,brass)
 lathe('Pleated linen shade',[(.15,.32),(.15,.325),(.092,.53),(.088,.533),(.087,.529),(.146,.324),(.15,.32)],linen,(lx,ly,0))
 for j in range(80):
  a=j*2*math.pi/80
  # hairline weave ribs on shade in tapered form
  cu=bpy.data.curves.new('Shade woven rib','CURVE');cu.dimensions='3D';cu.bevel_depth=.00038;cu.bevel_resolution=1;sp=cu.splines.new('POLY');sp.points.add(1);sp.points[0].co=(lx+.1502*math.cos(a),ly+.1502*math.sin(a),.324,1);sp.points[1].co=(lx+.0922*math.cos(a),ly+.0922*math.sin(a),.53,1);ob=bpy.data.objects.new('Linen pleat',cu);bpy.context.collection.objects.link(ob);assign(ob,linen)
 bulbmat=mat('2700K glowing bulb',(1,.56,.22),.2);p=bulbmat.node_tree.nodes.get('Principled BSDF');p.inputs['Emission Color'].default_value=(1,.48,.13,1);p.inputs['Emission Strength'].default_value=4;sphere('Warm lamp bulb',(lx,ly,.38),.023,bulbmat)
 d=bpy.data.lights.new('Lamp practical 2700K','POINT');d.energy=18;d.color=(1,.49,.19);d.shadow_soft_size=.045;o=bpy.data.objects.new(d.name,d);bpy.context.collection.objects.link(o);o.location=(lx,ly,.37)
 # A dim console far behind the table preserves a receding room vista.
 cube('Far console',(0,2.75,-.04),(2.8,.4,.08),walnut,.008)
 for x in [-1.2,1.2]:cube('Console legs',(x,2.75,-.4),(.04,.04,.7),black,.004)
 for j in range(12):
  h=random.uniform(.20,.32);m=mat('Distant book '+str(j),random.choice([(.12,.07,.04),(.06,.1,.1),(.2,.13,.07)]),.7);cube('Library book',(j*.045-.4,2.72,h/2),(.035,.15,h),m,.002)
 # Daylight key and cool room return, with long soft specular gradients.
 area('Large warm window',(-1.1,-.7,1.8),(0,0,0),175,(1,.79,.59),1.35,'RECTANGLE',.75)
 area('Cool sky return',(1.0,.15,1.5),(0,0,0),70,(.48,.69,1),1.1)
 area('Narrow golden edge',(-.35,1.0,1.2),(0,0,.02),65,(1,.65,.32),.8,'RECTANGLE',.14)
 # Very thin physically volumetric interior air; no opaque fog slabs.
 air=bpy.data.materials.new('Subtle nonuniform room atmosphere');air.use_nodes=True;nn=air.node_tree.nodes;ll=air.node_tree.links;nn.clear();out=nn.new('ShaderNodeOutputMaterial');vol=nn.new('ShaderNodeVolumePrincipled');vol.inputs['Color'].default_value=(.63,.7,.8,1);vol.inputs['Anisotropy'].default_value=.22;noise=nn.new('ShaderNodeTexNoise');noise.inputs['Scale'].default_value=.55;noise.inputs['Detail'].default_value=3;mult=nn.new('ShaderNodeMath');mult.operation='MULTIPLY';mult.inputs[1].default_value=.012;ll.new(noise.outputs[0],mult.inputs[0]);ll.new(mult.outputs[0],vol.inputs['Density']);ll.new(vol.outputs['Volume'],out.inputs['Volume']);cube('Room air volume',(0,1,1.4),(9,10,5),air)
 masters=templates(lacquer,ivory,brass)
 pts=[];th=0.;turns=3.5;a=.08;b=.62/(turns*2*math.pi);step=.028
 while th<turns*2*math.pi:
  r=a+b*th;p=Vector((r*math.cos(th),r*math.sin(th),0));tan=Vector((b*math.cos(th)-r*math.sin(th),b*math.sin(th)+r*math.cos(th),0)).normalized();pts.append((p,math.atan2(tan.y,tan.x)));th+=step/math.sqrt(r*r+b*b)
 dominos=[];records=[]
 def domino(name,p,ang,i,track='main',wide=False):
  bodymesh,pipmesh=masters[i%len(masters)];o=bpy.data.objects.new(name,bodymesh);bpy.context.collection.objects.link(o);o.location=(p.x,p.y,.0253);o.rotation_euler.z=ang
  if wide:o.scale.y=2.4
  if i%36 in (0,1) or wide:
   o.data=bodymesh.copy();o.data.materials[0]=red
  rb(o);dominos.append(o)
  child=bpy.data.objects.new(name+' | recessed ivory pips',pipmesh);bpy.context.collection.objects.link(child);child.parent=o;child.location=(0,0,0)
  o['simulation']='Active Bullet rigid body; no keyed transforms';o['track']=track
  records.append({'name':name,'track':track,'index':i,'position':list(p),'angle':ang})
  return o
 for i,(p,ang) in enumerate(pts):
  o=domino('Domino_%03d'%i,p,ang,i,wide=i in (120,210))
  if i==0:o.rotation_euler.y=.38;o.location.z=.025*math.cos(.38)+.004*math.sin(.38)+.0003
 for branch,idx,side in [(0,120,1),(1,210,-1)]:
  for j in range(25):
   q0,an=pts[idx+j+1];normal=Vector((-math.sin(an),math.cos(an),0));q=q0+normal*side*(.034+.026*(1-math.exp(-j/4)));domino('Branch%d_%02d'%(branch,j),q,an,j,'branch%d'%branch)
 # Finish: last tile strikes a steel marble into an open, shallow brass cup.
 end,ang=pts[-1];direction=Vector((math.cos(ang),math.sin(ang),0));normal=Vector((-direction.y,direction.x,0))
 ballpos=end+direction*.041;steel=mat('Polished steel marble',(.52,.56,.59),.14,1);ball=sphere('FINISH | simulated steel marble',(ballpos.x,ballpos.y,.0102),.010,steel);r=rb(ball,shape='SPHERE',mass=.025);r.friction=.22;r.linear_damping=.12;r.angular_damping=.08
 # Cup laid on its side: a genuine concave collision mesh with rolled rim.
 cupcenter=end+direction*.120
 cup=lathe('FINISH | brass catching cup',[(.033,0),(.034,.002),(.033,.006),(.029,.055),(.025,.065),(0,.067),(0,.064),(.023,.062),(.026,.054),(.030,.006),(.031,.002),(.033,0)],brass)
 cup.rotation_euler=Vector((direction.x,direction.y,0)).to_track_quat('Z','Y').to_euler();cup.location=(cupcenter.x,cupcenter.y,.0285);rb(cup,'PASSIVE','MESH')
 # Keep the marble centered in an extremely shallow, physically sloped walnut runway.
 for side in [-1,1]:
  q=end+direction*.10+normal*side*.029;rail=cube('Finish guide | brass',(q.x,q.y,.0015),(.14,.002,.003),brass,.0006);rail.rotation_euler.z=ang;rb(rail,'PASSIVE')
 # Foreground notebook and a pencil bring a distinct third depth plane.
 note=mat('Soft black sketchbook',(.018,.022,.019),.6);cube('Foreground notebook',(-.88,-.69,.018),(.24,.17,.036),note,.006)
 pencil=cylinder('Hexagonal cedar pencil',(-.69,-.70,.008),.004,.19,brass,6);pencil.rotation_euler=(0,math.pi/2,.35)
 w=s.rigidbody_world;w.substeps_per_frame=12;w.solver_iterations=30;w.point_cache.frame_start=1;w.point_cache.frame_end=240
 s.frame_set(1)
 # Bake Bullet, retain cache in blend. External cache directory is always RAM disk.
 w.point_cache.use_disk_cache=False
 print('BAKE START',flush=True)
 with bpy.context.temp_override(scene=s,point_cache=w.point_cache):bpy.ops.ptcache.bake(bake=True)
 print('BAKE COMPLETE',flush=True)
 events={};balltrack=[]
 for f in range(1,241):
  s.frame_set(f)
  for o in dominos:
   if (o.matrix_world.to_quaternion()@Vector((0,0,1))).z<.8 and o.name not in events:events[o.name]=f
  balltrack.append(list(ball.matrix_world.translation))
 json.dump({'domino_count':len(dominos),'main_count':len(pts),'events':events,'dominoes':records,'marble_positions':balltrack,'cup_mouth':list(cup.location),'bake_is_baked':w.point_cache.is_baked},open(ROOT+'/out/physics_report.json','w'),indent=2)
 # Low tracking camera driven by measured wave arrival, with gentle temporal smoothing.
 camera_data=bpy.data.cameras.new('Cinema macro 48mm');cam=bpy.data.objects.new('Wave-following camera',camera_data);bpy.context.collection.objects.link(cam);s.camera=cam;camera_data.lens=44;camera_data.sensor_width=36;camera_data.clip_start=.01;camera_data.clip_end=60;camera_data.dof.use_dof=True;camera_data.dof.aperture_fstop=5.6;camera_data.dof.aperture_blades=9
 focus=bpy.data.objects.new('Focus | wave contact',None);bpy.context.collection.objects.link(focus);camera_data.dof.focus_object=focus
 arrivals=[events.get('Domino_%03d'%i,240) for i in range(len(pts))]
 def wavepoint(frame):
  if frame>=arrivals[-1]:
   t=min(1,(frame-arrivals[-1])/14);return end.lerp(Vector(balltrack[min(239,max(0,int(frame)-1))]),t)
  for i in range(1,len(pts)):
   if arrivals[i]>=frame:
    t=max(0,min(1,(frame-arrivals[i-1])/max(1,arrivals[i]-arrivals[i-1])));return pts[i-1][0].lerp(pts[i][0],t)
  return pts[0][0]
 for f in range(1,241):
  target=sum((wavepoint(max(1,min(240,f+d))) for d in range(-8,9)),Vector())/17;target.z=.021
  # Asymmetrical frame: hero below center, background table arc remains legible.
  focus.location=target;focus.keyframe_insert(data_path='location',frame=f)
  orbit=max(0,min(1,(f-155)/85));orbit=orbit*orbit*(3-2*orbit);az=-1.06+1.80*orbit
  cam.location=target+Vector((.654*math.cos(az),.654*math.sin(az),.275));look=target+Vector((0,.05,.075));aim(cam,look);cam.keyframe_insert(data_path='location',frame=f);cam.keyframe_insert(data_path='rotation_euler',frame=f)
 for ob in [cam,focus]:
  for fc in ob.animation_data.action.fcurves:
   for kp in fc.keyframe_points:kp.interpolation='LINEAR'
 s['README']='357 real Bullet dominoes. Engraved pips. 50x25x8 mm. 24fps. Camera follows measured physical wave. Only first tile initially leans; no domino transform keyframes.'
 s['physics_cache_location']=TMP;repair_look();s.frame_set(1)
 bpy.ops.wm.save_as_mainfile(filepath=ROOT+'/out/scene.blend')
 print('SCENE SAVED. Toppled:',len(events),'of',len(dominos),'last main:',arrivals[-1],'ball displacement:',(Vector(balltrack[-1])-Vector(balltrack[0])).length,flush=True)

def render(frames,preview=False):
 s=configure()
 for f in frames:
  folder=os.environ.get('ARGUS_PREVIEW_DIR',ROOT+'/out/preview') if preview else ROOT+'/out/frames'
  os.makedirs(folder,exist_ok=True)
  s.frame_set(f);s.render.filepath=folder+'/'+('%04d.png'%f)
  bpy.ops.render.render(write_still=True)

def deliver(rebuild=True):
 """Build, bake, render four OPTIX frame ranges, encode and inspect."""
 if rebuild:build()
 jobs=[]
 for gpu,start,end in [(0,1,78),(1,235,240),(2,79,156),(3,157,234)]:
  env=os.environ.copy();env['CUDA_VISIBLE_DEVICES']=str(gpu);env['TMPDIR']=TMP
  log=open(ROOT+'/out/render_gpu%d.log'%gpu,'w')
  jobs.append((subprocess.Popen([bpy.app.binary_path,'-b',ROOT+'/out/scene.blend','-t','6','-P',__file__,'--','--render',str(start),str(end)],env=env,stdout=log,stderr=subprocess.STDOUT,cwd=ROOT),log))
 for job,log in jobs:
  status=job.wait();log.close()
  if status:raise RuntimeError('GPU worker failed: '+str(status))
 subprocess.run(['ffmpeg','-y','-framerate','24','-start_number','1','-i',ROOT+'/out/frames/%04d.png','-frames:v','240','-c:v','libx264','-preset','slow','-crf','17','-pix_fmt','yuv420p','-movflags','+faststart',ROOT+'/out/video.mp4'],check=True)
 subprocess.run(['@ARGUS_PYTHON@',ROOT+'/lookdev_inspect.py',ROOT+'/out/frames','--out',ROOT+'/out/preview'],check=True)

if __name__=='__main__':
 argv=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else []
 ap=argparse.ArgumentParser();ap.add_argument('--build',action='store_true');ap.add_argument('--deliver',action='store_true');ap.add_argument('--deliver-saved',action='store_true');ap.add_argument('--repair',action='store_true');ap.add_argument('--wood-upgrade',action='store_true');ap.add_argument('--render',nargs=2,type=int);ap.add_argument('--preview',nargs='+',type=int);args=ap.parse_args(argv)
 if args.deliver:deliver()
 if args.deliver_saved:deliver(False)
 if args.build:build()
 if args.repair:repair_saved_scene()
 if args.wood_upgrade:upgrade_saved_wood()
 if args.render:render(range(args.render[0],args.render[1]+1))
 if args.preview:render(args.preview,True)
