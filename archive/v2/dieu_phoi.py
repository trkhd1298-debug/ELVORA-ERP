"""Điều phối kiểm thử ELVORA trên dữ liệu tạm. Không lập lịch."""
import datetime as dt, json, os, pathlib, sqlite3, subprocess, sys, html, tempfile, unittest, uuid
from contextlib import closing
ROOT=pathlib.Path(__file__).resolve().parent
def now():
    return dt.datetime.now(dt.timezone(dt.timedelta(hours=7))).isoformat(timespec='microseconds')

def report(db,home):
    rows=list(db.execute('select name,status,start,finish,reason from jobs order by id'))
    label={'ready':'Chờ','running':'Đã bắt đầu, chưa có kết quả','done':'Đạt','blocked':'Bị chặn'}
    n=sum(x[1]=='done' for x in rows)
    state='Hoàn tất phiên kiểm thử' if n==len(rows) else 'Bị chặn' if any(x[1]=='blocked' for x in rows) else 'Chưa hoàn tất'
    body=''.join('<tr>'+''.join('<td>'+html.escape(v or '—')+'</td>' for v in (str(i),name,label[s],a[11:23],b[11:23],err))+'</tr>' for i,(name,s,a,b,err) in enumerate(rows,1))
    page=f"""<!doctype html><html lang="vi"><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1">
    <title>ELVORA · Nhật ký chuyển việc</title><style>body{{font:16px/1.5 system-ui;color:#163952;background:#f3f7fa;margin:5% auto;padding:0 4%;max-width:1100px}}div{{overflow:auto}}table{{width:100%;background:white;border-collapse:collapse;text-align:left;font-variant-numeric:tabular-nums}}th,td{{padding:12px;border-bottom:1px solid #dde5ef}}th{{background:#174559;color:white}}h1{{color:#00695d}}</style>
    ELVORA · BẢN NGHIỆM THU 02/12 · DỮ LIỆU THỬ<h1>{state} · {n}/{len(rows)} bước đạt</h1>
    <p>Ghi nhận {now()[:10]} theo giờ Việt Nam. Mỗi bước chỉ bắt đầu sau khi bước trước đạt. Bảng ghi lại một phiên, không phản ánh máy Windows chính.</p>
    <div><table><tr><th>STT</th><th>Công việc</th><th>Kết quả</th><th>Bắt đầu</th><th>Kết thúc</th><th>Lý do dừng</th></tr>{body}</table></div></html>"""
    tmp=home/(uuid.uuid4().hex+'.tmp')
    tmp.write_text(page,encoding='utf8')
    tmp.replace(home/'ELVORA-Chuyen-viec.html')

def drive(home,plan,execute):
    home.mkdir(exist_ok=True,parents=True)
    with closing(sqlite3.connect(home/'queue.sqlite')) as db:
        db.execute("create table if not exists jobs(id integer primary key,name text unique,status text,start text default '',finish text default '',reason text default '')")
        with db:
            db.execute('begin immediate')
            previous=[r[0] for r in db.execute('select name from jobs order by id')]
            if previous and previous!=plan: raise ValueError('Kế hoạch đã thay đổi')
            if not previous:db.executemany("insert into jobs(name,status) values(?,'ready')",[(n,) for n in plan])
        while True:
            with db:
                db.execute('begin immediate')
                row=db.execute("select id,name,status from jobs where status!='done' order by id limit 1").fetchone()
                if not row:return 'done'
                if row[2]!='ready':return row[2]
                if (home/'STOP').exists():return 'paused'
                idx,name,_=row
                db.execute("update jobs set status='running',start=? where id=?",(now(),idx))
            report(db,home)
            reason=''
            try:execute(name)
            except Exception as exc:reason=type(exc).__name__+' '+str(exc)[:400]
            with db:
                db.execute('update jobs set status=?,finish=?,reason=? where id=?',('blocked' if reason else 'done',now(),reason,idx))
            report(db,home)
            if reason:return 'blocked'

if __name__=='__main__':
    import test_offline
    titles=dict(atomic_stock_rollback='Hoàn tác xuất kho',cancel_keeps_cost='Giữ chi phí đơn hủy',costs_and_master='Chi phí và danh mục',db_reopen_backup='Mở lại và sao lưu',lifecycle_and_snapshot='Vòng đời đơn hàng',overpay_and_invalid='Chặn thu vượt mức',paint_validation='Kiểm tra sơn',purchase_payable='Công nợ mua hàng',replay='Chống ghi trùng thanh toán',restore='Phục hồi dữ liệu',weighted_average_and_void='Giá bình quân và hủy giao dịch')
    jobs={titles[n[5:]]:n for n in unittest.defaultTestLoader.getTestCaseNames(test_offline.Tests)}
    jobs['Gửi đồng thời 8 yêu cầu thu tiền giống nhau']='parallel'
    def execute(name):
        target=jobs[name]
        if target=='parallel':
            from concurrent.futures import ThreadPoolExecutor
            t=test_offline.Tests('test_replay')
            t.setUp()
            d=dict(id=t.oid,amount=50000,kind='Thu khách',method='Tiền mặt',date=t.day,note='')
            token=uuid.uuid4().hex
            with ThreadPoolExecutor(8) as pool:
                out=list(pool.map(lambda _:test_offline.app.run('payment',d,token),range(8)))
            t.assertEqual(t.o()['paid'],50000)
            t.assertTrue(all(x==out[0] for x in out))
        else:
            p=subprocess.run([sys.executable,'-m','unittest','test_offline.Tests.'+target],cwd=ROOT,capture_output=True,timeout=60)
            if p.returncode:raise RuntimeError(p.stderr.decode('utf8','replace')[-350:])
    home=ROOT/'ket-qua'
    status=drive(home,list(jobs),execute)
    print(status,home)
    sys.exit(0 if status=='done' else 1)
