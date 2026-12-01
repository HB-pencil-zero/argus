import bpy, sys, os, glob
A='__ARGUS_ASSETS__/sky/models/'
for d in ['grass_medium_01','grass_bermuda_01','fir_tree_01','pine_tree_01','rock_moss_set_01','tree_stump_01']:
    fs=glob.glob(A+d+'/*.blend')
    if not fs: print(d,'NO BLEND'); continue
    bpy.ops.wm.open_mainfile(filepath=fs[0])
    print('=====',d, os.path.basename(fs[0]))
    for o in bpy.data.objects:
        info=''
        if o.type=='MESH':
            info='verts=%d polys=%d'%(len(o.data.vertices),len(o.data.polygons))
            mats=[m.name if m else None for m in o.data.materials]
            info+=' mats=%s'%(mats)
            info+=' dims='+str(tuple(round(x,3) for x in o.dimensions))
            info+=' colls=%s'%([c.name for c in o.users_collection])
        print('  ',o.type, o.name, o.parent.name if o.parent else '', info[:300])
    print('  collections:',[c.name for c in bpy.data.collections])
    print('  ngroups:',[g.name for g in bpy.data.node_groups])
    print('  images:',[(i.name,i.size[:]) for i in bpy.data.images][:10])
