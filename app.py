"""ELVORA Offline | local-only SQLite application. Python 3.10+, standard library."""
import sqlite3, os, json, math, secrets, hashlib, datetime as dt, threading, webbrowser, argparse
from pathlib import Path
from contextlib import contextmanager, closing
from http.server import ThreadingHTTPServer, BaseHTTPRequestHandler
from urllib.parse import urlparse
ROOT=Path(__file__).resolve().parent
DATA=Path(os.environ['ELVORA_DATA']) if __name__!='__main__' and 'ELVORA_DATA' in os.environ else ROOT/'thu-nghiem-v3'
DB=DATA/'elvora.sqlite3'
TOKEN=secrets.token_urlsafe(32)
SCHEMA='''
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY,value TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS partners(id INTEGER PRIMARY KEY, name TEXT NOT NULL, kind TEXT NOT NULL, phone TEXT, address TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS products(id INTEGER PRIMARY KEY, name TEXT NOT NULL, category TEXT, price INTEGER, note TEXT);
CREATE TABLE IF NOT EXISTS machines(id INTEGER PRIMARY KEY, name TEXT NOT NULL UNIQUE, rate INTEGER NOT NULL CHECK(rate>=0), capacity REAL, bought INTEGER, status TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS materials(id INTEGER PRIMARY KEY, code TEXT NOT NULL UNIQUE, name TEXT NOT NULL, category TEXT NOT NULL, brand TEXT, color TEXT, unit TEXT NOT NULL, threshold REAL NOT NULL CHECK(threshold>=0));
CREATE TABLE IF NOT EXISTS orders(id INTEGER PRIMARY KEY, code TEXT UNIQUE, customer TEXT NOT NULL, product TEXT NOT NULL, qty INTEGER NOT NULL CHECK(qty>0), planned INTEGER NOT NULL CHECK(planned>0), price INTEGER NOT NULL CHECK(price>=0), discount INTEGER NOT NULL CHECK(discount>=0 AND discount<=price), ordered TEXT NOT NULL, due TEXT, channel TEXT, note TEXT, finished TEXT, delivered TEXT, closed TEXT, cancelled TEXT, locked_cost INTEGER, locked_revenue INTEGER);
CREATE TABLE IF NOT EXISTS jobs(id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id), detail TEXT NOT NULL, machine_id INTEGER NOT NULL REFERENCES machines(id), hours REAL NOT NULL CHECK(hours>=0), rate INTEGER NOT NULL, result TEXT NOT NULL CHECK(result IN ('Đạt','Lỗi')), date TEXT NOT NULL, machine_cost INTEGER NOT NULL, other_cost INTEGER NOT NULL, voided TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS movements(id INTEGER PRIMARY KEY, material_id INTEGER NOT NULL REFERENCES materials(id), qty REAL NOT NULL CHECK(qty<>0), value INTEGER NOT NULL, kind TEXT NOT NULL, date TEXT NOT NULL, order_id INTEGER REFERENCES orders(id), job_id INTEGER REFERENCES jobs(id), supplier TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS costs(id INTEGER PRIMARY KEY, order_id INTEGER NOT NULL REFERENCES orders(id), category TEXT NOT NULL, amount INTEGER NOT NULL, date TEXT NOT NULL, note TEXT, voided TEXT);
CREATE TABLE IF NOT EXISTS ledger(id INTEGER PRIMARY KEY, order_id INTEGER REFERENCES orders(id), movement_id INTEGER REFERENCES movements(id), date TEXT NOT NULL, kind TEXT NOT NULL, category TEXT NOT NULL, amount INTEGER NOT NULL CHECK(amount>0), method TEXT NOT NULL, note TEXT, token TEXT UNIQUE NOT NULL);
CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY, time TEXT NOT NULL, action TEXT NOT NULL, ref TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS requests(token TEXT PRIMARY KEY, action TEXT NOT NULL, payload TEXT NOT NULL, result TEXT NOT NULL);
CREATE INDEX IF NOT EXISTS ix_mov_mat ON movements(material_id);
CREATE INDEX IF NOT EXISTS ix_mov_order ON movements(order_id);
CREATE INDEX IF NOT EXISTS ix_jobs_order ON jobs(order_id);
CREATE INDEX IF NOT EXISTS ix_ledger_order ON ledger(order_id);
'''
DEFAULTS={'company':'ELVORA 3D','currency':'VND','default_rate':'4000','default_threshold':'200','target_margin':'30','selling_fee':'0','due_warning':'3','target_revenue':'0','target_profit':'0','opening_cash':'0','backup_days':'14','cost_policy':'Đơn giá bình quân di động; giá xuất được khóa tại giao dịch. Giờ máy theo định mức đã gồm khoản chi phí do người dùng xác định.'}
def today():return dt.date.today().isoformat()
def stamp():return dt.datetime.now().isoformat(timespec='seconds')
def conn():
    DATA.mkdir(parents=True,exist_ok=True)
    c=sqlite3.connect(DB,timeout=15);c.row_factory=sqlite3.Row;c.execute('PRAGMA foreign_keys=ON');c.execute('PRAGMA busy_timeout=15000');return c
@contextmanager
def session():
    with closing(conn()) as c:
        with c:yield c
def init():
    with session() as c:
        c.execute('PRAGMA journal_mode=WAL');c.executescript(SCHEMA);c.executemany('INSERT OR IGNORE INTO settings VALUES (?,?)',DEFAULTS.items());c.execute('INSERT OR IGNORE INTO settings VALUES (?,?)',('data_mode','demo' if os.environ.get('ELVORA_DEMO')=='1' else 'main'))
        mode=one(c,"SELECT value FROM settings WHERE key='data_mode'")['value']
        if mode!=('demo' if os.environ.get('ELVORA_DEMO')=='1' else 'main'):fail('Không dùng chung dữ liệu chạy thử và dữ liệu chính')
def rows(c,sql,p=()):return [dict(r) for r in c.execute(sql,p)]
def one(c,sql,p=()):
    r=c.execute(sql,p).fetchone();return dict(r) if r else None
def fail(msg):raise ValueError(msg)
def txt(d,k,required=True,limit=500):
    v=str(d.get(k,'') or '').strip()
    if required and not v:fail('Thiếu '+k)
    if len(v)>limit:fail(k+' quá dài')
    return v
def num(d,k,minimum=0,maximum=1e12,integer=False,default=None):
    v=d.get(k,default)
    try:
        if isinstance(v,bool) or v=='' or v is None:raise ValueError()
        if integer:
            from decimal import Decimal, InvalidOperation
            try:
                value=Decimal(str(v))
            except InvalidOperation:
                raise ValueError() from None
            if not value.is_finite() or not minimum<=value<=maximum or value!=value.to_integral_value():
                raise ValueError()
            return int(value)
        n=float(v)
        if not math.isfinite(n) or not minimum<=n<=maximum or (integer and not n.is_integer()):raise ValueError()
        return int(n) if integer else round(n,6)
    except (ValueError,TypeError,OverflowError):fail(k+' không hợp lệ')
def cash(d,k,minimum=0,default=None):return num(d,k,minimum,10**12,True,default)
def ident(d,k='id'):return num(d,k,1,10**12,True)
def date(d,k='date',future=False,optional=False):
    v=txt(d,k,not optional,10)
    if not v and optional:return None
    try:
        if dt.date.fromisoformat(v).isoformat()!=v:
            raise ValueError()
    except ValueError:fail('Ngày không hợp lệ: '+k)
    if not future and v>today():fail('Ngày thực tế không được ở tương lai')
    return v
def choose(d,k,allowed):
    v=txt(d,k)
    if v not in allowed:fail('Giá trị không hợp lệ: '+k)
    return v
def audit(c,a,ref,n=''):c.execute('INSERT INTO audit(time,action,ref,note) VALUES(?,?,?,?)',(stamp(),a,str(ref),n))
def stock(c,id):
    r=one(c,'''SELECT m.*,COALESCE(SUM(x.qty),0) qty,COALESCE(SUM(x.value),0) value FROM materials m LEFT JOIN movements x ON x.material_id=m.id WHERE m.id=? GROUP BY m.id''',(id,))
    if not r:fail('Không tìm thấy vật tư')
    return r
def issue(c,mid,qty,oid=None,jid=None,note='',day=None,kind='Xuất sản xuất'):
    m=stock(c,mid);available=m['qty']
    if qty<=0 or qty>available+1e-7:fail(f"{m['name']} ({m['color'] or m['code']}): tồn {available:g} {m['unit']}, không đủ xuất {qty:g}")
    value=m['value'] if abs(qty-available)<1e-7 else round(qty*m['value']/available)
    c.execute('INSERT INTO movements(material_id,qty,value,kind,date,order_id,job_id,note) VALUES(?,?,?,?,?,?,?,?)',(mid,-qty,-value,kind,day or today(),oid,jid,note));return value
def order(c,id):
    o=one(c,'SELECT * FROM orders WHERE id=?',(id,))
    if not o:fail('Không tìm thấy đơn')
    j=one(c,"SELECT COUNT(*) total,COALESCE(SUM(result='Đạt'),0) good,COALESCE(SUM(result='Lỗi'),0) failed,COALESCE(SUM(machine_cost+other_cost),0) cost,COALESCE(SUM(hours),0) hours FROM jobs WHERE order_id=? AND voided IS NULL",(id,));m=one(c,'SELECT COALESCE(-SUM(value),0) cost FROM movements WHERE order_id=?',(id,));extra=one(c,'SELECT COALESCE(SUM(amount),0) cost FROM costs WHERE order_id=? AND voided IS NULL',(id,));p=one(c,"SELECT COALESCE(SUM(CASE WHEN kind='Thu khách' THEN amount WHEN kind='Hoàn khách' THEN -amount ELSE 0 END),0) paid FROM ledger WHERE order_id=?",(id,));
    o.update(jobs=j['total'],good=j['good'],failed=j['failed'],hours=j['hours'],machine_other=j['cost'],material_cost=m['cost'],extra_cost=extra['cost'],paid=p['paid'])
    o['live_cost']=j['cost']+m['cost']+extra['cost'];o['cost']=o['locked_cost'] if o['closed'] else o['live_cost'];o['revenue']=o['locked_revenue'] if o['closed'] else o['price']-o['discount'];o['profit']=o['revenue']-o['cost'];o['remaining']=max(0,o['revenue']-o['paid']);o['overpaid']=max(0,o['paid']-o['revenue']);o['progress']=min(1,o['good']/o['planned']);o['status']='Hủy' if o['cancelled'] else 'Hoàn tất' if o['closed'] else 'Chờ in' if not o['jobs'] else 'Sản xuất' if o['good']<o['planned'] else 'Chờ hoàn thiện' if not o['finished'] else 'Chờ giao' if not o['delivered'] else 'Chờ thanh toán' if o['paid']!=o['revenue'] else 'Chờ chốt chi phí';return o
def editable(o):
    if o['closed'] or o['cancelled']:fail('Đơn đã khóa hoặc đã hủy. Cần mở lại đúng nghiệp vụ.')
def order_mutable(o):
    editable(o)
    if o['delivered']:fail('Đã giao: cần hủy xác nhận giao trước khi sửa sản xuất.')
def ledger(c,oid,mid,day,kind,category,amount,method,note,token):
    return c.execute('INSERT INTO ledger(order_id,movement_id,date,kind,category,amount,method,note,token) VALUES(?,?,?,?,?,?,?,?,?)',(oid,mid,day,kind,category,amount,method,note,token)).lastrowid
def backup():
    DATA.mkdir(parents=True,exist_ok=True);dest=DATA/'backups';dest.mkdir(exist_ok=True);p=dest/f'ELVORA-{dt.datetime.now():%Y%m%d-%H%M%S-%f}.sqlite3'
    with session() as c,closing(sqlite3.connect(p)) as b:
        c.backup(b)
        if b.execute('PRAGMA integrity_check').fetchone()[0]!='ok':fail('Sao lưu không đạt kiểm tra toàn vẹn')
    return p
def action(c,a,d,token):
    # One transaction for each business command. Replayed requests return original result.
    payload=hashlib.sha256(json.dumps(d,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
    old=one(c,'SELECT * FROM requests WHERE token=?',(token,))
    if old:
        if old['action']!=a or old['payload']!=payload:fail('Mã yêu cầu đã dùng cho nội dung khác')
        return json.loads(old['result'])
    result={}
    if a=='save_order':
        customer=txt(d,'customer');product=txt(d,'product');qty=num(d,'qty',1,100000,True);planned=num(d,'planned',1,100000,True);price=cash(d,'price');discount=cash(d,'discount',default=0);ordered=date(d,'ordered');due=date(d,'due',True,True);channel=txt(d,'channel',False);note=txt(d,'note',False)
        if discount>price:fail('Giảm giá vượt giá bán')
        if due and due<ordered:fail('Hẹn giao trước ngày đặt')
        if d.get('id'):
            id=ident(d);o=order(c,id);order_mutable(o)
            if o['paid']>price-discount:fail('Giá trị mới thấp hơn tiền đã thu; hoàn phần thừa trước')
            first_job=one(c,'SELECT MIN(date) day FROM jobs WHERE order_id=? AND voided IS NULL',(id,))['day']
            if first_job and ordered>first_job:
                fail('Ngày đặt không được sau ngày in đầu tiên còn hiệu lực')
            if ordered>o['ordered']:
                first_payment=one(c,'SELECT MIN(date) day FROM ledger WHERE order_id=?',(id,))['day']
                if first_payment and ordered>first_payment:
                    fail('Ngày đặt không được sau giao dịch tiền đầu tiên '+first_payment)
                first_issue=one(c,'SELECT MIN(date) day FROM movements WHERE order_id=? AND job_id IS NULL',(id,))['day']
                if first_issue and ordered>first_issue:
                    fail('Ngày đặt không được sau lần xuất vật tư đầu tiên '+first_issue)
            if o['good']>planned:fail('Số lượt cần không thể thấp hơn số lượt đạt')
            c.execute('UPDATE orders SET customer=?,product=?,qty=?,planned=?,price=?,discount=?,ordered=?,due=?,channel=?,note=?,finished=NULL WHERE id=?',(customer,product,qty,planned,price,discount,ordered,due,channel,note,id))
        else:
            id=c.execute('INSERT INTO orders(customer,product,qty,planned,price,discount,ordered,due,channel,note) VALUES(?,?,?,?,?,?,?,?,?,?)',(customer,product,qty,planned,price,discount,ordered,due,channel,note)).lastrowid;c.execute('UPDATE orders SET code=? WHERE id=?',(f'DH{id:04d}',id))
        result={'id':id};audit(c,a,id)
    elif a=='save_master':
        table=choose(d,'table',['partners','products','machines','materials']);id=ident(d) if d.get('id') else None
        if table=='partners':fields={'name':txt(d,'name'),'kind':choose(d,'kind',['Khách hàng','Nhà cung cấp','Cả hai']),'phone':txt(d,'phone',False),'address':txt(d,'address',False),'note':txt(d,'note',False)}
        elif table=='products':fields={'name':txt(d,'name'),'category':txt(d,'category',False),'price':cash(d,'price',default=0),'note':txt(d,'note',False)}
        elif table=='machines':fields={'name':txt(d,'name'),'rate':cash(d,'rate'),'capacity':num(d,'capacity',0,24,default=0),'bought':cash(d,'bought',default=0),'status':choose(d,'status',['Hoạt động','Bảo trì','Dừng']),'note':txt(d,'note',False)}
        else:
            fields={'code':txt(d,'code',True,80),'name':txt(d,'name'),'category':choose(d,'category',['Nhựa','Resin','Sơn','Giấy nhám','Keo','Chất xử lý','Linh kiện','Đóng gói','Khác']),'brand':txt(d,'brand',False),'color':txt(d,'color',False),'unit':choose(d,'unit',['g','ml','cái','tờ','m','bộ']),'threshold':num(d,'threshold',default=0)}
            if id and one(c,'SELECT id FROM movements WHERE material_id=? LIMIT 1',(id,)):
                oldm=stock(c,id)
                if any(oldm[k]!=fields[k] for k in ('unit','category','code')):fail('Không đổi mã, nhóm hoặc đơn vị vật tư đã có giao dịch')
        keys=list(fields)
        if id:
            if not one(c,f'SELECT id FROM {table} WHERE id=?',(id,)):fail('Không tìm thấy bản ghi')
            c.execute(f'UPDATE {table} SET '+','.join(k+'=?' for k in keys)+' WHERE id=?',(*fields.values(),id))
        else:id=c.execute(f'INSERT INTO {table}('+','.join(keys)+') VALUES('+','.join('?' for _ in keys)+')',tuple(fields.values())).lastrowid
        result={'id':id};audit(c,a,f'{table}:{id}')
    elif a=='stock_move':
        mid=ident(d,'material_id');m=stock(c,mid);kind=choose(d,'kind',['Nhập mua','Tồn đầu kỳ','Điều chỉnh tăng','Xuất khác','Điều chỉnh giảm']);day=date(d);qty=num(d,'qty',0.000001);note=txt(d,'note',False);supplier=txt(d,'supplier',False)
        if kind in ('Xuất khác','Điều chỉnh giảm'):
            if not note:fail('Cần lý do xuất/điều chỉnh')
            issue(c,mid,qty,note=note,day=day,kind=kind)
        else:
            value=cash(d,'value');
            if kind=='Tồn đầu kỳ' and one(c,'SELECT id FROM movements WHERE material_id=? LIMIT 1',(mid,)):fail('Chỉ nhập tồn đầu kỳ khi chưa phát sinh giao dịch')
            if kind=='Điều chỉnh tăng' and not note:fail('Cần lý do điều chỉnh')
            move=c.execute('INSERT INTO movements(material_id,qty,value,kind,date,supplier,note) VALUES(?,?,?,?,?,?,?)',(mid,qty,value,kind,day,supplier,note)).lastrowid
            paid=cash(d,'paid',default=0)
            if paid:
                if kind!='Nhập mua' or paid>value:fail('Tiền trả ngay không hợp lệ')
                ledger(c,None,move,day,'Chi','Trả tiền vật tư',paid,choose(d,'method',['Tiền mặt','Chuyển khoản','Khác']),supplier,token+':cash')
        audit(c,a,mid,kind)
    elif a=='job':
        oid=ident(d,'order_id');o=order(c,oid);order_mutable(o);mid=ident(d,'machine_id');m=one(c,'SELECT * FROM machines WHERE id=?',(mid,))
        if not m or m['status']!='Hoạt động':fail('Máy không hoạt động')
        detail=txt(d,'detail');hours=num(d,'hours',0.000001);day=date(d);
        if day<o['ordered']:fail('Ngày in trước ngày đặt đơn')
        res=choose(d,'result',['Đạt','Lỗi']);other=cash(d,'other_cost',default=0)
        if res=='Đạt' and o['good']>=o['planned']:fail('Đã đủ lượt đạt. Điều chỉnh số lượt cần trước khi thêm.')
        inputs=d.get('materials',[])
        if not isinstance(inputs,list) or not inputs or len(inputs)>30:fail('Cần ít nhất một vật tư tiêu hao')
        parsed=[];paint=False;poly=False
        for x in inputs:
            mid2=ident(x,'material_id');mat=stock(c,mid2);q=num(x,'qty',0.000001);parsed.append((mid2,q));paint|=mat['category']=='Sơn';poly|=mat['category'] in ('Nhựa','Resin')
        if not poly:fail('Cần nhựa hoặc resin thực tế')
        if d.get('use_paint') is True and not paint:fail('Đã chọn dùng sơn: cần mã và lượng sơn')
        if paint and d.get('use_paint') is not True:fail('Có sơn trong danh sách: cần xác nhận dùng sơn')
        jid=c.execute('INSERT INTO jobs(order_id,detail,machine_id,hours,rate,result,date,machine_cost,other_cost,note) VALUES(?,?,?,?,?,?,?,?,?,?)',(oid,detail,mid,hours,m['rate'],res,day,round(hours*m['rate']),other,txt(d,'note',False))).lastrowid
        for mat,q in parsed:issue(c,mat,q,oid,jid,day=day)
        c.execute('UPDATE orders SET finished=NULL WHERE id=?',(oid,));result={'id':jid};audit(c,a,oid,detail)
    elif a=='void_job':
        jid=ident(d);j=one(c,'SELECT * FROM jobs WHERE id=?',(jid,))
        if not j or j['voided']:fail('Lượt in đã hủy hoặc không tồn tại')
        order_mutable(order(c,j['order_id']));note=txt(d,'note')
        for m in rows(c,'SELECT * FROM movements WHERE job_id=?',(jid,)):
            c.execute('INSERT INTO movements(material_id,qty,value,kind,date,order_id,job_id,note) VALUES(?,?,?,?,?,?,?,?)',(m['material_id'],-m['qty'],-m['value'],'Đảo giao dịch nhập sai',today(),j['order_id'],jid,note))
        c.execute('UPDATE jobs SET voided=? WHERE id=?',(stamp(),jid));c.execute('UPDATE orders SET finished=NULL WHERE id=?',(j['order_id'],));audit(c,a,jid,note)
    elif a=='order_material':
        oid=ident(d,'order_id')
        o=order(c,oid)
        order_mutable(o)
        day=date(d)
        if day<o['ordered']:fail('Ngày xuất vật tư trước ngày đặt đơn')
        issue(c,ident(d,'material_id'),num(d,'qty',0.000001),oid,note=txt(d,'note',False),day=day,kind='Vật tư chung');audit(c,a,oid)
    elif a in ('order_cost','edit_cost'):
        oid=ident(d,'order_id');editable(order(c,oid));cat=choose(d,'category',['Nhân công','Thiết kế','Hoàn thiện','Vận chuyển','Phí bán hàng','Chi phí khác']);amount=cash(d,'amount',1);day=date(d);note=txt(d,'note')
        if a=='edit_cost':
            old_id=ident(d)
            previous=one(c,'SELECT * FROM costs WHERE id=? AND order_id=? AND voided IS NULL',(old_id,oid))
            if not previous:fail('Chi phí đã thay đổi. Hãy tải lại đơn.')
            c.execute('UPDATE costs SET voided=? WHERE id=?',(stamp(),old_id))
        cid=c.execute('INSERT INTO costs(order_id,category,amount,date,note) VALUES(?,?,?,?,?)',(oid,cat,amount,day,note)).lastrowid
        audit(c,a,oid,f'Chi phí #{old_id} → #{cid}: {previous["amount"]} → {amount} đ' if a=='edit_cost' else '')
        result={'id':cid}
    elif a=='void_cost':
        id=ident(d);x=one(c,'SELECT * FROM costs WHERE id=?',(id,))
        if not x or x['voided']:fail('Chi phí không tồn tại hoặc đã hủy')
        editable(order(c,x['order_id']));note=txt(d,'note');c.execute('UPDATE costs SET voided=? WHERE id=?',(stamp(),id));audit(c,a,id,note)
    elif a in ('finish','deliver','undeliver','close','reopen','cancel','payment'):
        oid=ident(d,'id');o=order(c,oid)
        if a=='reopen':
            if not o['closed']:fail('Đơn chưa đóng')
            note=txt(d,'note');c.execute('UPDATE orders SET closed=NULL,locked_cost=NULL,locked_revenue=NULL WHERE id=?',(oid,));audit(c,a,oid,note+f" | khóa trước: {o['revenue']}/{o['cost']}")
        elif a=='payment':
            kind=choose(d,'kind',['Thu khách','Hoàn khách']);amount=cash(d,'amount',1);method=choose(d,'method',['Tiền mặt','Chuyển khoản','Khác']);day=date(d);note=txt(d,'note',False)
            if day<o['ordered']:fail('Ngày thanh toán trước ngày đặt đơn')
            if kind=='Thu khách' and (o['cancelled'] or o['closed'] or amount>o['remaining']):fail('Không thể thu vượt số còn phải thu hoặc thu vào đơn đã đóng/hủy')
            if kind=='Hoàn khách' and (amount>o['paid'] or not note):fail('Hoàn vượt tiền thực thu hoặc thiếu lý do')
            if kind=='Hoàn khách':
                # Backdated refunds reduce every subsequent daily closing balance.
                balance=0
                daily=c.execute("""SELECT date, SUM(CASE WHEN kind='Thu khách' THEN amount ELSE -amount END)
                                  FROM ledger WHERE order_id=? AND kind IN ('Thu khách','Hoàn khách')
                                  GROUP BY date ORDER BY date""",(oid,))
                for when,delta in daily:
                    if when>day and balance<amount:
                        fail('Số tiền hoàn vượt số đã thu còn lại theo ngày. Kiểm tra ngày và số tiền hoàn.')
                    balance+=delta
            if kind=='Hoàn khách' and o['closed']:
                c.execute('UPDATE orders SET closed=NULL,locked_cost=NULL,locked_revenue=NULL WHERE id=?',(oid,));audit(c,'reopen_refund',oid,f"khóa trước: {o['revenue']}/{o['cost']}")
            ledger(c,oid,None,day,kind,'Thanh toán đơn',amount,method,note,token+':cash');audit(c,a,oid,kind)
        else:
            editable(o)
            if a=='finish':
                if o['delivered']:fail('Đã giao, không sửa ngày hoàn thiện')
                if o['good']<o['planned']:fail('Chưa đủ lượt in đạt')
                if d.get('confirm') is not True:fail('Cần xác nhận kiểm tra chất lượng')
                day=date(d);last=one(c,'SELECT MAX(date) day FROM jobs WHERE order_id=? AND voided IS NULL',(oid,))['day']
                if day<o['ordered'] or (last and day<last):fail('Ngày hoàn thiện trước ngày đặt hoặc lượt in cuối')
                c.execute('UPDATE orders SET finished=? WHERE id=?',(day,oid))
            elif a=='deliver':
                if o['delivered']:fail('Đã xác nhận giao hàng')
                if not o['finished']:fail('Chưa hoàn thiện')
                day=date(d)
                if day<o['finished']:fail('Ngày giao trước ngày hoàn thiện')
                c.execute('UPDATE orders SET delivered=? WHERE id=?',(day,oid))
            elif a=='undeliver':
                if not o['delivered']:fail('Chưa ghi giao hàng')
                txt(d,'note');c.execute('UPDATE orders SET delivered=NULL WHERE id=?',(oid,))
            elif a=='close':
                if d.get('confirm') is not True:fail('Cần xác nhận đã khai đủ chi phí')
                if not(o['good']>=o['planned'] and o['finished'] and o['delivered'] and o['paid']==o['revenue']):fail('Chưa đủ điều kiện hoàn tất')
                c.execute('UPDATE orders SET closed=?,locked_cost=?,locked_revenue=? WHERE id=?',(stamp(),o['live_cost'],o['revenue'],oid))
            elif a=='cancel':
                if o['delivered']:fail('Đơn đã giao: cần nghiệp vụ trả hàng, không hủy trực tiếp')
                txt(d,'note');c.execute('UPDATE orders SET cancelled=? WHERE id=?',(stamp(),oid))
            audit(c,a,oid,txt(d,'note',False))
    elif a=='finance':
        kind=choose(d,'kind',['Thu','Chi']);cat=choose(d,'category',['Vốn góp','Rút vốn','Chi phí chung','Mua tài sản','Thu khác','Chi khác','Trả tiền vật tư']);amount=cash(d,'amount',1);day=date(d);method=choose(d,'method',['Tiền mặt','Chuyển khoản','Khác']);note=txt(d,'note');mid=None
        if (cat in ['Vốn góp','Thu khác'] and kind!='Thu') or (cat in ['Rút vốn','Chi phí chung','Mua tài sản','Chi khác','Trả tiền vật tư'] and kind!='Chi'):fail('Loại giao dịch không khớp danh mục')
        if cat=='Trả tiền vật tư':
            mid=ident(d,'movement_id');m=one(c,"SELECT * FROM movements WHERE id=? AND kind='Nhập mua'",(mid,))
            if not m:fail('Chưa chọn giao dịch nhập mua')
            paid=one(c,'SELECT COALESCE(SUM(amount),0) paid FROM ledger WHERE movement_id=?',(mid,))['paid']
            if amount>m['value']-paid:fail('Trả vượt công nợ vật tư')
        ledger(c,None,mid,day,kind,cat,amount,method,note,token+':cash');audit(c,a,cat)
    elif a=='settings':
        fields={'company':txt(d,'company'),'default_rate':cash(d,'default_rate'),'default_threshold':num(d,'default_threshold'),'target_margin':num(d,'target_margin',0,99.99),'selling_fee':num(d,'selling_fee',0,99.99),'due_warning':num(d,'due_warning',0,365,True),'target_revenue':cash(d,'target_revenue'),'target_profit':cash(d,'target_profit'),'opening_cash':num(d,'opening_cash',-10**12,10**12,True),'cost_policy':txt(d,'cost_policy',True,1000)}
        if fields['target_margin']+fields['selling_fee']>=100:fail('Tổng biên lãi và phí phải dưới 100%')
        if one(c,'SELECT id FROM ledger LIMIT 1') and str(fields['opening_cash'])!=one(c,"SELECT value FROM settings WHERE key='opening_cash'")['value']:fail('Đã có giao dịch; không đổi số dư đầu kỳ tùy tiện. Ghi giao dịch điều chỉnh phù hợp.')
        c.executemany('INSERT OR REPLACE INTO settings VALUES (?,?)',[(k,str(v)) for k,v in fields.items()]);audit(c,a,'settings')
    else:fail('Nghiệp vụ không hỗ trợ')
    c.execute('INSERT INTO requests VALUES (?,?,?,?)',(token,a,payload,json.dumps(result,ensure_ascii=False)));return result
def run(a,d,token):
    if not isinstance(d,dict) or not isinstance(token,str) or not (8<=len(token)<=150):fail('Yêu cầu không hợp lệ')
    with session() as c:
        c.execute('BEGIN IMMEDIATE');return action(c,a,d,token)
def state():
    with session() as c:
        c.execute('BEGIN');orders=[order(c,x['id']) for x in rows(c,'SELECT id FROM orders ORDER BY id DESC')];materials=[stock(c,x['id']) for x in rows(c,'SELECT id FROM materials ORDER BY category,name,color')];mov=rows(c,'SELECT x.*,m.name material,m.code,m.unit,m.color FROM movements x JOIN materials m ON m.id=x.material_id ORDER BY x.id DESC');led=rows(c,'SELECT * FROM ledger ORDER BY date DESC,id DESC');settings={r['key']:r['value'] for r in rows(c,'SELECT * FROM settings')};jobs=rows(c,'SELECT j.*,m.name machine,o.code order_code,COALESCE((SELECT -SUM(x.value) FROM movements x WHERE x.job_id=j.id),0) material_cost FROM jobs j JOIN machines m ON m.id=j.machine_id JOIN orders o ON o.id=j.order_id ORDER BY j.id DESC');costs=rows(c,'SELECT * FROM costs ORDER BY id DESC');return {'today':today(),'orders':orders,'materials':materials,'movements':mov,'ledger':led,'settings':settings,'jobs':jobs,'costs':costs,'partners':rows(c,'SELECT * FROM partners ORDER BY name'),'products':rows(c,'SELECT * FROM products ORDER BY name'),'machines':rows(c,'SELECT * FROM machines ORDER BY name'),'audit':rows(c,'SELECT * FROM audit ORDER BY id DESC LIMIT 200'),'db_path':str(DB),'demo':os.environ.get('ELVORA_DEMO')=='1'}
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def send(self,status,body,kind='application/json; charset=utf-8'):
        if not isinstance(body,bytes):body=json.dumps(body,ensure_ascii=False).encode()
        self.send_response(status);self.send_header('Content-Type',kind);self.send_header('Content-Length',str(len(body)));self.send_header('Cache-Control','no-store');self.send_header('X-Content-Type-Options','nosniff');self.send_header('Referrer-Policy','no-referrer');self.send_header('Content-Security-Policy',"default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; frame-ancestors 'none'");self.end_headers();self.wfile.write(body)
    def good_host(self):return self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}'
    def do_GET(self):
        if not self.good_host():return self.send(403,{'error':'Chỉ dùng localhost'})
        path=urlparse(self.path).path
        if path=='/':return self.send(200,(ROOT/'index.html').read_text().replace('__TOKEN__',TOKEN).encode(),'text/html; charset=utf-8')
        if path=='/api/state' and self.headers.get('X-Elvora-Token')==TOKEN:return self.send(200,state())
        if path=='/backup' and self.headers.get('X-Elvora-Token')==TOKEN:
            p=backup();return self.send(200,p.read_bytes(),'application/octet-stream')
        self.send(404,{'error':'Không tìm thấy'})
    def do_POST(self):
        if not self.good_host() or self.headers.get('X-Elvora-Token')!=TOKEN or self.headers.get('Origin')!=f'http://127.0.0.1:{self.server.server_port}':return self.send(403,{'error':'Yêu cầu không được phép'})
        try:
            if urlparse(self.path).path!='/api/action':fail('Đường dẫn không hợp lệ')
            n=int(self.headers.get('Content-Length',0));
            if n>200000 or n<=0:fail('Kích thước yêu cầu không hợp lệ')
            b=json.loads(self.rfile.read(n));r=run(b['action'],b.get('data',{}),b['token']);self.send(200,{'ok':True,'result':r})
        except (ValueError,KeyError,TypeError,sqlite3.IntegrityError) as e:self.send(400,{'error':str(e)})
        except Exception as e:self.send(500,{'error':'Lỗi xử lý; giao dịch chưa được xác nhận. '+str(e)})
@contextmanager
def instance_lock():
    DATA.mkdir(parents=True,exist_ok=True)
    with open(DATA/'elvora.lock','a+b') as f:
        f.seek(0,2)
        if f.tell()==0:f.write(b'0');f.flush()
        f.seek(0)
        if os.name=='nt':
            import msvcrt
            try:msvcrt.locking(f.fileno(),msvcrt.LK_NBLCK,1)
            except OSError:fail('ELVORA đang mở. Hãy đóng cửa sổ chương trình trước.')
            try:yield
            finally:f.seek(0);msvcrt.locking(f.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            try:fcntl.flock(f,fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError:fail('ELVORA đang mở. Hãy đóng cửa sổ chương trình trước.')
            try:yield
            finally:fcntl.flock(f,fcntl.LOCK_UN)
def restore(source):
    source=Path(source).resolve()
    if source==DB.resolve() or not source.is_file():fail('Chọn file sao lưu khác cơ sở dữ liệu hiện tại')
    with closing(sqlite3.connect(source.as_uri()+'?mode=ro',uri=True)) as src:
        if src.execute('PRAGMA integrity_check').fetchone()[0]!='ok' or src.execute('PRAGMA foreign_key_check').fetchone():fail('File sao lưu không toàn vẹn')
        required={'settings','partners','products','machines','materials','orders','jobs','movements','costs','ledger','audit','requests'}
        existing={r[0] for r in src.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        if not required<=existing or 'payload' not in {r[1] for r in src.execute('PRAGMA table_info(requests)')}:fail('File không phải cơ sở dữ liệu ELVORA Offline tương thích')
        mode=src.execute("SELECT value FROM settings WHERE key='data_mode'").fetchone()
        if not mode or mode[0]!=('demo' if os.environ.get('ELVORA_DEMO')=='1' else 'main'):fail('Bản sao lưu không cùng chế độ dữ liệu')
        if DB.exists():print('Đã lưu bản trước phục hồi:',backup(),flush=True)
        with session() as dst:src.backup(dst)
    print('Phục hồi thành công:',DB,flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument('--port',type=int,default=0);p.add_argument('--no-browser',action='store_true');p.add_argument('--restore');a=p.parse_args()
    with instance_lock():
        if a.restore:restore(a.restore);return
        init()
        folder=DATA/'backups';folder.mkdir(exist_ok=True)
        if not list(folder.glob(f'ELVORA-{dt.date.today():%Y%m%d}-*.sqlite3')):backup()
        srv=ThreadingHTTPServer(('127.0.0.1',a.port),Handler);url=f'http://127.0.0.1:{srv.server_port}/';print('ELVORA Offline:',url,flush=True);print('Dữ liệu:',DB,flush=True)
        if not a.no_browser:threading.Timer(.3,lambda:webbrowser.open(url)).start()
        try:srv.serve_forever()
        except KeyboardInterrupt:pass
        finally:srv.server_close()
if __name__=='__main__':
    try:main()
    except (ValueError,OSError,sqlite3.Error) as e:print('ELVORA:',e,flush=True);raise SystemExit(1)
