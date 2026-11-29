import bpy,os,sys
sys.path.insert(0,os.getcwd());import make_scene as m
bpy.ops.wm.open_mainfile(filepath=m.BLEND);s=bpy.context.scene
for n in ['WINE • MANTAFLOW LIQUID DOMAIN','DECANTER WINE • MANTAFLOW RESERVOIR']:
 ob=bpy.data.objects[n]
 for p in ob.data.polygons:p.use_smooth=True
 # Geometry-node normal interpolation is applied after Mantaflow's generated mesh.
 ng=bpy.data.node_groups.new('Fluid • continuous optical normals','GeometryNodeTree');ng.interface.new_socket(name='Geometry',in_out='INPUT',socket_type='NodeSocketGeometry');ng.interface.new_socket(name='Geometry',in_out='OUTPUT',socket_type='NodeSocketGeometry');a=ng.nodes.new('NodeGroupInput');b=ng.nodes.new('GeometryNodeSetShadeSmooth');b.domain='FACE';b.inputs['Shade Smooth'].default_value=True;c=ng.nodes.new('NodeGroupOutput');ng.links.new(a.outputs['Geometry'],b.inputs['Geometry']);ng.links.new(b.outputs['Geometry'],c.inputs['Geometry']);md=ob.modifiers.new('Continuous optical surface normals','NODES');md.node_group=ng
s.frame_set(160);m.gpu();s.cycles.samples=96;s.render.filepath=os.path.join(m.OUT,'preview','smooth_0160.png');bpy.ops.render.render(write_still=True)
bpy.ops.wm.save_as_mainfile(filepath=m.BLEND,relative_remap=False)
