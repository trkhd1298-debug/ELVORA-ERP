"""Khôi phục công cụ khi được gọi, không lập lịch và không truyền mã nguồn."""
import os, shutil, subprocess, sys, pathlib, platform, venv
root=pathlib.Path(__file__).resolve().parent
os.chdir(root)
env=os.environ.copy()
def call(*args):
    subprocess.run(list(map(str,args)),env=env,check=True)
win=os.name=='nt'
py=root/'.venv'/('Scripts/python.exe' if win else 'bin/python')
if not py.exists():
    venv.create(root/'.venv',with_pip=True)
npm=shutil.which('npm.cmd' if win else 'npm')
if not npm or not shutil.which('node'):
    sys.exit('Cần Node.js 24 và npm.')
call(py,'-m','pip','install','--disable-pip-version-check','-r','requirements-qa.txt')
call(py,'-m','pip','check')
call(npm,'install','--no-audit','--no-fund')
if not env.get('EV_CHROME'):
    if sys.platform=='linux' and platform.machine()=='x86_64':
        cmd="import('@sparticuz/chromium').then(async m=>console.log(await m.default.executablePath()))"
        env['EV_CHROME']=subprocess.check_output(['node','-e',cmd],text=True).strip().splitlines()[-1]
    else:
        call(py,'-m','playwright','install','chromium')
        cmd='from playwright.sync_api import sync_playwright\nwith sync_playwright() as p: print(p.chromium.executable_path)'
        env['EV_CHROME']=subprocess.check_output([str(py),'-c',cmd],text=True).strip()
env['CHROME_PATH']=env['EV_CHROME']
call(py,'-m','pytest','-q','--hypothesis-show-statistics','test_offline.py','test_history.py','test_integrity.py','test_du_lieu.py')
call(py,'-m','ruff','check','--select','F,E9','--exclude','archive','.')
call(py,'kiem_tra_web.py')
call(py,'do_giao_dien.py')
print('Hoàn tất kiểm thử tại chỗ. Quyền truy cập tài khoản cần kiểm tra riêng.')
