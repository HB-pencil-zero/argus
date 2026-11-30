import bpy, json, os
ROOT=os.path.dirname(os.path.abspath(__file__))
material=bpy.data.materials['Honed graphite limestone | calcite veins and polish']
p=next(n for n in material.node_tree.nodes if n.type=='BSDF_PRINCIPLED')
r=p.inputs['Roughness'].links[0].from_node
b=p.inputs['Normal'].links[0].from_node
report={'roughness_range':[r.inputs['To Min'].default_value,r.inputs['To Max'].default_value],'bump_strength':b.inputs['Strength'].default_value,'bump_distance_m':b.inputs['Distance'].default_value,'metallic':p.inputs['Metallic'].default_value,'ior':p.inputs['IOR'].default_value,'specular_ior_level':p.inputs['Specular IOR Level'].default_value,'coat_weight':p.inputs['Coat Weight'].default_value,'surface_displacement_connected':bool(next(n for n in material.node_tree.nodes if n.type=='OUTPUT_MATERIAL').inputs['Displacement'].links),'uv_layers':list(bpy.data.objects['Polished limestone floor | collision slab'].data.uv_layers.keys()),'material_properties':{k:list(v) if hasattr(v,'__len__') and not isinstance(v,str) else v for k,v in material.items()}}
name='final' if 'StonePlanar' in report['uv_layers'] else 'baseline'
json.dump(report,open(ROOT+'/out/floor_measurements_'+name+'.json','w'),indent=2)
print(name,report,flush=True)
