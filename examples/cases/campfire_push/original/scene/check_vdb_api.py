for name in ['openvdb','pyopenvdb','manta']:
 try:
  m=__import__(name);print(name,'OK', [x for x in dir(m) if any(y in x.lower() for y in ['grid','blur','smooth','filter'])])
 except Exception as e:print(name,type(e).__name__,str(e))
