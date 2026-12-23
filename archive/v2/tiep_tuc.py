"""Thử quy tắc đã duyệt trên bản sao, không thay thế chương trình thật."""
import hashlib, pathlib, shutil, sys, subprocess, tempfile, unittest, os
from dieu_phoi import drive, ROOT, now
import test_integrity

BASE='d85b5ae7284247105d6e5ff8e849f41fc65af850faa66a3395df91b08f05f66f'
RULES={
'test_order_history':('Không cho ngày đặt muộn hơn lượt in còn hiệu lực',
"            if o['good']>planned:",
"""            first_job=one(c,'SELECT MIN(date) day FROM jobs WHERE order_id=? AND voided IS NULL',(id,))['day']
            if first_job and ordered>first_job:
                fail('Ngày đặt không được sau ngày in đầu tiên còn hiệu lực')
            if o['good']>planned:"""),
'test_integer':('Kiểm tra chính xác tiền và số lượng nguyên trước khi làm tròn',
'        n=float(v)',
"""        if integer:
            from decimal import Decimal, InvalidOperation
            try:
                value=Decimal(str(v))
            except InvalidOperation:
                raise ValueError() from None
            if not value.is_finite() or not minimum<=value<=maximum or value!=value.to_integral_value():
                raise ValueError()
            return int(value)
        n=float(v)"""),
'test_calendar':('Chặn ngày không đúng định dạng năm-tháng-ngày',
'    try:dt.date.fromisoformat(v)',
"""    try:
        if dt.date.fromisoformat(v).isoformat()!=v:
            raise ValueError()""")
}
def run():
    home=ROOT/'phien-moi'
    home.mkdir(exist_ok=True)
    if (home/'STOP').exists():return 'paused'
    stage=home/'ban-thu'
    def check(*names):
        p=subprocess.run([sys.executable,'-B','-m','unittest',*names],cwd=stage,capture_output=True,timeout=60)
        if p.returncode:raise RuntimeError(p.stderr.decode('utf8','replace')[-330:])
    def discover(_):
        subprocess.run([sys.executable,'dieu_phoi.py'],cwd=ROOT,check=True,timeout=180)
        if hashlib.sha256((ROOT/'app.py').read_bytes()).hexdigest()!=BASE:
            raise ValueError('Khác bản đã duyệt, giữ nguyên mã')
        stage.mkdir(exist_ok=False)
        for file in ('app.py','index.html','test_integrity.py','test_offline.py','test_dieu_phoi.py','dieu_phoi.py'):
            shutil.copy2(ROOT/file,stage/file)
        suite=unittest.defaultTestLoader.loadTestsFromTestCase(test_integrity.Integrity)
        result=unittest.TestResult()
        suite.run(result)
        if result.errors or result.skipped or not result.testsRun:raise RuntimeError('Kiểm tra chưa đầy đủ')
        failed={t.id().split('.')[-1] for t,_ in result.failures}
        if failed-set(RULES):raise ValueError('Cần xem xét lỗi ngoài phạm vi')
        (home/'ke-hoach.txt').write_text(''.join(k+'\n' for k in RULES if k in failed),encoding='utf8')
    state=drive(home/'kiem-tra',['Hoàn tất danh sách ban đầu và tìm lỗi bằng kiểm thử bổ sung'],discover)
    if state!='done':return state
    failed=(home/'ke-hoach.txt').read_text(encoding='utf8').splitlines()
    tasks={RULES[k][0]:k for k in failed}
    tasks['Kiểm tra toàn bộ bản thử và bộ điều phối']=None
    def execute(name):
        k=tasks[name]
        if not k:
            check('test_offline','test_integrity','test_dieu_phoi')
            subprocess.run([sys.executable,'dieu_phoi.py'],cwd=stage,check=True,timeout=180)
            return
        _,old,new=RULES[k]
        path=stage/'app.py'
        original=path.read_text(encoding='utf8')
        if original.count(old)!=1:raise ValueError('Điểm sửa không còn khớp')
        path.write_text(original.replace(old,new),encoding='utf8')
        try:check('test_integrity.Integrity.'+k,'test_offline')
        except BaseException:
            path.write_text(original,encoding='utf8')
            raise
    return drive(home,list(tasks),execute)
if __name__=='__main__':
    state=run()
    print(state)
    sys.exit(state!='done')
