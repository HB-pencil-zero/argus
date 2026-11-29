import os,sys
sys.path.insert(0,os.getcwd());import make_scene as m
m.BLEND=os.path.join(m.OUT,'fresh_sim.blend')
m.build(144)
