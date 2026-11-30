import bpy,os,sys
sys.path.insert(0,os.getcwd());import make_scene as m
m.BLEND=os.path.join(m.OUT,'fresh_sim.blend')
mode=sys.argv[-1]
if mode=='main':m.bake()
else:m.reservoir_bake()
