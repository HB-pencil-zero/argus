import bpy, sys, glob, os
A='__ARGUS_ASSETS__/sky/models/'
names=sys.argv[sys.argv.index('--')+1:]
for n in names:
    f=glob.glob(A+n+'/*.blend')[0]
    with bpy.data.libraries.load(f) as (src,dst):
        dst.objects=src.objects
    print('==',n, f)
    for o in dst.objects:
        if o is None: continue
        s=f'  {o.name} type={o.type} loc={tuple(round(v,2) for v in o.location)} dims={tuple(round(v,2) for v in o.dimensions)} parent={o.parent.name if o.parent else None}'
        if o.type=='MESH':
            s+=f' verts={len(o.data.vertices)} polys={len(o.data.polygons)} mats={[m.name for m in o.data.materials if m]}'
        print(s)
