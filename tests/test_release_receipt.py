import hashlib, os, pathlib, subprocess, tempfile, zipfile, json, sys
script = pathlib.Path(__file__).resolve().parents[1] / 'tools' / 'release_receipt.py'
with tempfile.TemporaryDirectory() as tmp:
 root=pathlib.Path(tmp)
 for mode in ("good", "wrong-hash", "unlisted", "traversal", "scope", "label"):
  inner=root/"inner.zip"
  fixed={"index.html":b'FICTIONAL DEMO x' if mode!="label" else b"live demo",
     "evidence-index.json":json.dumps({"fixtureOnly":mode!="scope","upstreamExecuted":False}).encode(),
     "path/asset.json":b'{"synthetic":true}'}
  checksums={k:hashlib.sha256(v).hexdigest() for k,v in fixed.items()}
  if mode=="wrong-hash": checksums["index.html"]="a"*64
  with zipfile.ZipFile(inner,"w") as z:
   for key,value in fixed.items(): z.writestr(key,value)
   if mode=="unlisted": z.writestr("unexpected.txt",b"not authorized")
   if mode=="traversal": z.writestr("../unexpected.txt",b"not authorized")
   z.writestr("checksums.json",json.dumps(checksums))
  outer=root/"outer.zip"
  with zipfile.ZipFile(outer,"w") as z:
   z.write(inner,"presentation.zip")
   for name in ["workspaces/workspace-tour.mp4","workspaces/verification.json","gallery-verification.json","gallery-verified.png"]:
    z.writestr(name,b"synthetic fixture")
   z.writestr("nonpublishable.txt",b"negative control")
  env=dict(os.environ,ARTIFACT_DIGEST=hashlib.sha256(outer.read_bytes()).hexdigest())
  r=subprocess.run([sys.executable,str(script),"archive",str(outer),str(root/mode)],env=env,capture_output=True,text=True)
  assert (r.returncode==0)==(mode=="good"),(mode,r.stdout,r.stderr)
  if mode=="good":
   assert len(r.stdout.splitlines())==6
   assert not (root/mode/"nonpublishable.txt").exists()
  print("PASS",mode)
