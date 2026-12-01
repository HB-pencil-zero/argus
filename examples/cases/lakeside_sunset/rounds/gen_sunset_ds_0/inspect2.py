import bpy, glob, os
A='__ARGUS_ASSETS__/sky/models/'
def summ(d, maxobj=8):
    fs=glob.glob(A+d+'/*.blend')
    if not fs: print(d,'NO BLEND'); return
    bpy.ops.wm.open_mainfile(filepath=fs[0])
    print('=====',d, os.path.basename(fs[0]))
    for c in bpy.data.collections:
        print('  coll',c.name,'nobj',len(c.objects))
    tot=0
    for o in bpy.data.objects:
        if o.type=='MESH': tot+=len(o.data.polygons)
    print('  nobjects',len(bpy.data.objects),'total polys',tot)
    for o in list(bpy.data.objects)[:maxobj]:
        print('   ',o.type,o.name, tuple(round(x,2) for x in o.dimensions), len(o.data.polygons) if o.type=='MESH' else '')
    print('  images',[(i.name,i.size[:]) for i in bpy.data.images][:6])
summ('grass_medium_01')
summ('pine_tree_01')
summ('fir_tree_01')
summ('fir_sapling_medium')
summ('rock_moss_set_01')
