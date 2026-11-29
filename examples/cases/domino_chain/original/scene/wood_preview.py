import bpy, os, importlib.util
ROOT=os.path.dirname(os.path.abspath(__file__))
spec=importlib.util.spec_from_file_location('pipeline',ROOT+'/make_scene.py');p=importlib.util.module_from_spec(spec);spec.loader.exec_module(p)
p.render([1,80,120,160,240],True)
