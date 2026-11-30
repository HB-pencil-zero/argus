import bpy,sys,json,os,numpy as np
sc=bpy.context.scene
variant=sys.argv[sys.argv.index('--')+1]
shards=[o for o in sc.objects if o.name.startswith('Porcelain shard')]
for o in list(sc.objects):
 if o.rigid_body and o.rigid_body.type=='PASSIVE':
  bpy.context.view_layer.objects.active=o;bpy.ops.rigidbody.object_remove()
if variant=='no_collisions':
 for o in shards:o.rigid_body.collision_collections=[False]*20
if variant=='no_bonds':
 for o in list(sc.objects):
  if o.rigid_body_constraint:bpy.data.objects.remove(o,do_unlink=True)
sc.rigidbody_world.point_cache.frame_end=70
mass=np.array([o.rigid_body.mass for o in shards]);mass/=mass.sum();p=[]
for f in range(1,59):
 sc.frame_set(f);bpy.context.view_layer.update();p.append(np.array([tuple(o.matrix_world.translation) for o in shards]))
p=np.asarray(p);v=np.diff(p,axis=0)/(sc.rigidbody_world.time_scale/24)
e=(mass*(v*v).sum(axis=2)).sum(axis=1)/2
report={'variant':variant,'energy_53_to_58':e[51:].tolist(),'position_54_vs53_rms':float(np.sqrt(((p[53]-p[52])**2).sum(axis=1).mean()))}
json.dump(report,open('out/control_'+variant+'.json','w'),indent=2);print(report)
