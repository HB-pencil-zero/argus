import runpy
ns=runpy.run_path('make_scene_pre_upgrade.py')
ns['bake_physics']()
