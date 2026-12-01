# numeric checks on out/scene.blend (CPU depsgraph only): grass bend along the wind, water wave stats
import bpy, numpy as np, math
sc=bpy.context.scene
WIND=np.array([math.cos(math.radians(12)), math.sin(math.radians(12))])
g=bpy.data.objects["grass_field"]; gg=bpy.data.node_groups["grass_wind"]
setp=[n for n in gg.nodes if n.bl_idname=="GeometryNodeSetPosition"][0]
def coords(o):
    dg=bpy.context.evaluated_depsgraph_get(); e=o.evaluated_get(dg); me=e.to_mesh()
    n=len(me.vertices); co=np.zeros(n*3,np.float32); me.vertices.foreach_get("co",co); e.to_mesh_clear(); return co.reshape(-1,3)
sc.frame_set(1); setp.mute=True; bpy.context.view_layer.update(); rest=coords(g); setp.mute=False
top=rest[:,2]>np.percentile(rest[:,2],90)
print("grass verts",len(rest),"top verts",top.sum())
lake=bpy.data.objects["lake"]
rows=[]
for f in range(1,241,6):
    sc.frame_set(f)
    c=coords(g); d=(c-rest)[top][:,:2]
    along=d@WIND; across=d@np.array([-WIND[1],WIND[0]])
    w=coords(lake); r=np.linalg.norm(w[:,:2],axis=1); m=(r>8)&(r<30)
    rows.append((f,along.mean(),along.std(),np.abs(across).mean(),w[m,2].std()))
    print("F %3d grass_tip_along_wind mean %.3f std %.3f  across |%.3f|  water_z_std(8-30m) %.3f"%rows[-1])
a=np.array(rows)
print("SUMMARY along-wind mean over time %.3f (min %.3f max %.3f); water Hs~4*std %.2f m"%(a[:,1].mean(),a[:,1].min(),a[:,1].max(),4*a[:,4].mean()))
