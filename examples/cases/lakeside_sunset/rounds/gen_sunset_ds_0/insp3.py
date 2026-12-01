import bpy
A='__ARGUS_ASSETS__/sky/models/'
bpy.ops.wm.open_mainfile(filepath=A+'grass_medium_01/grass_medium_01_2k.blend')
m=bpy.data.materials['grass_medium_01']
for n in m.node_tree.nodes:
    print(n.type, n.name, [ (i.name, getattr(i,'default_value',None) if not hasattr(getattr(i,'default_value',None),'__len__') else tuple(i.default_value)) for i in n.inputs][:6])
    if n.type=='TEX_IMAGE': print('   img', n.image.name if n.image else None, n.image.filepath if n.image else '')
for i in bpy.data.images:
    print('IMG', i.name, repr(i.filepath), i.packed_file is not None)
