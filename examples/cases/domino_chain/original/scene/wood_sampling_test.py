import bpy,os,importlib.util
ROOT=os.path.dirname(os.path.abspath(__file__))
spec=importlib.util.spec_from_file_location('pipeline',ROOT+'/make_scene.py');p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)
s=p.configure();s.cycles.samples=512;s.cycles.adaptive_threshold=.004;s.frame_set(240)
s.render.filepath=ROOT+'/out/preview/surface_test/samples512.png';bpy.ops.render.render(write_still=True)
