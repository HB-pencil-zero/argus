import bpy, time, os, sys
dmul=float(os.environ.get('DMUL','0.5')); alb=float(os.environ.get('ALB','0.5')); ani=float(os.environ.get('ANI','0.3'))
for m in bpy.data.materials:
    if not m.name.startswith('cloud') or not m.use_nodes: continue
    nt=m.node_tree
    for n in nt.nodes:
        if n.type=='MATH' and n.operation=='MULTIPLY' and abs(n.inputs[1].default_value-0.30)<1e-6:
            n.inputs[1].default_value=dmul
        if n.type=='VOLUME_PRINCIPLED':
            n.inputs['Color'].default_value=(alb,alb*1.03,alb*1.1,1)
            n.inputs['Anisotropy'].default_value=ani
sc=bpy.context.scene
sc.render.resolution_x,sc.render.resolution_y=640,360
sc.cycles.samples=14
sc.render.use_overwrite=True; sc.render.use_placeholder=False
sc.frame_set(40)
tag=os.environ.get('TAG','c')
sc.render.filepath='__ROUND_DIR__/tmp/cloud_%s.png'%tag
t=time.time(); bpy.ops.render.render(write_still=True); print('T',tag,round(time.time()-t,2))
