from pathlib import Path
p=Path('make_scene.py');s=p.read_text();s=s.replace("else:ns['patch'](iteration)","else:\n  ns['patch'](iteration)\n  exec(compile((ROOT/'f3_refine.py').read_text(),str(ROOT/'f3_refine.py'),'exec'),{'__file__':str(ROOT/'f3_refine.py')})")
p.write_text(s)
