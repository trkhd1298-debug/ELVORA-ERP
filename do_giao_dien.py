import tempfile, pathlib, subprocess, sys, shutil, json, os
root=pathlib.Path(__file__).resolve().parent
with tempfile.TemporaryDirectory() as d:
    for f in ['index.html','app.py']:shutil.copy(root/f,d)
    p=subprocess.Popen([sys.executable,'-u','app.py','--port','0','--no-browser'],cwd=d,stdout=subprocess.PIPE,text=True)
    try:
        url=p.stdout.readline().split()[-1]
        out=pathlib.Path(d)/'lh.json'
        subprocess.run(['node',os.getenv('EV_LH','node_modules/lighthouse/cli/index.js'),url,'--only-categories=accessibility,performance','--output=json','--output-path='+str(out),'--quiet','--chrome-flags=--headless --disable-gpu --disable-dev-shm-usage'],check=True,timeout=90)
        r=json.loads(out.read_text(encoding='utf8'))
        print({k:v['score'] for k,v in r['categories'].items()})
        print([k for k,v in r['audits'].items() if v.get('score')==0][:15])
    finally:
        p.terminate();p.wait(timeout=5)
