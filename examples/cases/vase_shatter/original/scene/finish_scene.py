import bpy,json,os,sys,math
sys.path.insert(0,os.path.dirname(os.path.abspath(__file__)))
import make_scene as pipeline
from mathutils import Matrix
context=dict(vars(pipeline));sc=bpy.context.scene
shards=sorted([o for o in sc.objects if o.name.startswith('Porcelain shard')],key=lambda o:o.name)
trajectory=json.load(open(pipeline.TMP+'/intact_trajectory.json'))
records=[Matrix(m) for m in trajectory['matrices']]
context.update(sc=sc,rw=sc.rigidbody_world,shards=shards,cells=pipeline.cell_polys(),records=records,impact=trajectory['impact_frame'],release=trajectory['impact_frame']-6,baseline_steps=35,alpha=.4,total_volume=sc['ceramic_volume_m3'],density=sc['density_kg_m3'])
for name,material in [('porcelain','Porcelain | hand-painted cobalt under a clear fired glaze'),('inner','Interior | warm white translucent glaze'),('raw','Fracture faces | unglazed chalk-white ceramic')]:context[name]=bpy.data.materials[material]
source=open(pipeline.__file__).read();body=source[source.index(' def simulate('):source.index('\n\n# Final look-development edits')]
body='\n'.join(line[1:] if line.startswith(' ') else line for line in body.splitlines())
# The pre-bake contact-free control already passed in the fresh source scene.
a=body.index('import subprocess\nenv=os.environ.copy()');b=body.index('# Cache transforms in RAM',a)
body=body[:a]+body[b:]
exec(compile(body,'finish validated physics source','exec'),context)
pipeline.refine(1);pipeline.refine(2);pipeline.polish_final();pipeline.optimize_delivery();pipeline.cinema_refine(1);pipeline.cinema_refine(2)
