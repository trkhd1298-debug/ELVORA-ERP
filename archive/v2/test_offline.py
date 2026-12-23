import os,tempfile,unittest,uuid,sys,subprocess,time,urllib.request,sqlite3
from pathlib import Path
os.environ['ELVORA_DATA']=tempfile.mkdtemp(prefix='elvora-test-')
import app
class Tests(unittest.TestCase):
    def setUp(self):
        app.DATA=Path(tempfile.mkdtemp(prefix='ev-test-'));app.DB=app.DATA/'elvora.sqlite3';app.init();self.day=app.today()
        self.machine=self.do('save_master',table='machines',name='A1',rate=4000,capacity=16,bought=11000000,status='Hoạt động')['id']
        self.mat=self.do('save_master',table='materials',code='PLA-W',name='PLA',category='Nhựa',unit='g',threshold=100)['id']
        self.paint=self.do('save_master',table='materials',code='PAINT',name='Sơn',category='Sơn',unit='ml',threshold=1)['id']
        self.do('stock_move',material_id=self.mat,kind='Nhập mua',date=self.day,qty=1000,value=300000,paid=100000,method='Tiền mặt')
        self.do('stock_move',material_id=self.paint,kind='Tồn đầu kỳ',date=self.day,qty=18,value=126000,paid=0)
        self.oid=self.do('save_order',customer='Khách thử',product='Figure',qty=1,planned=1,price=200000,discount=0,ordered=self.day)['id']
    def do(self,a,**d):return app.run(a,d,uuid.uuid4().hex)
    def o(self):return app.state()['orders'][0]
    def material(self,id):return next(x for x in app.state()['materials'] if x['id']==id)
    def job(self,qty=20,**k):return self.do('job',**dict({'order_id':self.oid,'machine_id':self.machine,'detail':'Thân','hours':2,'result':'Đạt','date':self.day,'materials':[{'material_id':self.mat,'qty':qty}],'use_paint':False,'other_cost':0},**k))
    def paid(self,amount,kind='Thu khách'):return self.do('payment',id=self.oid,amount=amount,kind=kind,method='Tiền mặt',date=self.day,note='Thử giao dịch')
    def finish(self):self.do('finish',id=self.oid,date=self.day,confirm=True);self.do('deliver',id=self.oid,date=self.day)
    def test_lifecycle_and_snapshot(self):
        with self.assertRaises(ValueError):self.do('close',id=self.oid,confirm=True)
        self.job(result='Lỗi');self.assertEqual(self.o()['good'],0);self.job();self.assertEqual(self.o()['cost'],28000)
        self.finish();self.paid(75000);self.assertEqual(self.o()['remaining'],125000)
        with self.assertRaises(ValueError):self.do('close',id=self.oid,confirm=True)
        self.paid(125000);self.do('close',id=self.oid,confirm=True);self.assertEqual(self.o()['profit'],172000)
        self.do('save_master',table='machines',id=self.machine,name='A1',rate=9000,capacity=16,bought=11000000,status='Hoạt động')
        self.do('stock_move',material_id=self.mat,kind='Nhập mua',qty=500,value=300000,date=self.day,paid=0)
        self.assertEqual(self.o()['cost'],28000);self.assertTrue(self.o()['closed']);self.paid(25000,'Hoàn khách');self.assertFalse(self.o()['closed']);self.assertEqual(self.o()['remaining'],25000)
    def test_atomic_stock_rollback(self):
        with self.assertRaises(ValueError):self.job(materials=[{'material_id':self.mat,'qty':30},{'material_id':self.mat,'qty':2000}])
        self.assertEqual(self.material(self.mat)['qty'],1000);self.assertEqual(len(app.state()['jobs']),0)
    def test_paint_validation(self):
        with self.assertRaises(ValueError):self.job(use_paint=True)
        self.job(use_paint=True,materials=[{'material_id':self.mat,'qty':20},{'material_id':self.paint,'qty':.5}]);self.assertEqual(self.o()['cost'],17500);self.assertEqual(self.material(self.paint)['qty'],17.5)
    def test_weighted_average_and_void(self):
        self.do('stock_move',material_id=self.mat,kind='Nhập mua',qty=1000,value=500000,date=self.day,paid=0)
        j=self.job(qty=100)['id'];self.assertEqual(self.o()['material_cost'],40000);self.assertEqual(self.material(self.mat)['qty'],1900)
        self.do('void_job',id=j,note='Nhập sai');self.assertEqual(self.material(self.mat)['qty'],2000);self.assertEqual(self.material(self.mat)['value'],800000);self.assertEqual(self.o()['cost'],0)
    def test_replay(self):
        token=uuid.uuid4().hex;d=dict(id=self.oid,amount=50000,kind='Thu khách',method='Tiền mặt',date=self.day,note='')
        self.assertEqual(app.run('payment',d,token),app.run('payment',d,token));self.assertEqual(self.o()['paid'],50000)
        with self.assertRaises(ValueError):app.run('payment',dict(d,amount=10000),token)
    def test_purchase_payable(self):
        m=next(x for x in app.state()['movements'] if x['kind']=='Nhập mua');self.do('finance',kind='Chi',category='Trả tiền vật tư',movement_id=m['id'],amount=200000,method='Tiền mặt',date=self.day,note='Trả đủ')
        with self.assertRaises(ValueError):self.do('finance',kind='Chi',category='Trả tiền vật tư',movement_id=m['id'],amount=1,method='Tiền mặt',date=self.day,note='Vượt')
        self.assertEqual(sum(x['amount'] for x in app.state()['ledger']),300000)
    def test_cancel_keeps_cost(self):
        self.job(result='Lỗi');self.paid(25000);self.do('cancel',id=self.oid,note='Khách hủy');self.assertEqual(self.o()['cost'],14000);self.assertEqual(self.o()['paid'],25000);self.paid(25000,'Hoàn khách');self.assertEqual(self.o()['paid'],0)
    def test_db_reopen_backup(self):
        self.job();self.paid(10000);p=app.backup();app.init();self.assertEqual(self.o()['paid'],10000)
        with app.closing(sqlite3.connect(p)) as c:self.assertEqual(c.execute('PRAGMA integrity_check').fetchone()[0],'ok');self.assertEqual(c.execute("SELECT SUM(amount) FROM ledger WHERE kind='Thu khách'").fetchone()[0],10000)
    def test_restore(self):
        self.paid(10000);p=app.backup();self.paid(15000);self.assertEqual(self.o()['paid'],25000)
        app.restore(p);self.assertEqual(self.o()['paid'],10000)
    def test_costs_and_master(self):
        self.do('save_master',table='partners',name='Khách',kind='Cả hai');self.do('save_master',table='products',name='Đèn',price=150000)
        c=self.do('order_cost',order_id=self.oid,category='Nhân công',amount=15000,date=self.day,note='Sơn tay')['id'];self.assertEqual(self.o()['cost'],15000);self.do('void_cost',id=c,note='Nhập sai');self.assertEqual(self.o()['cost'],0)
    def test_overpay_and_invalid(self):
        with self.assertRaises(ValueError):self.paid(200001)
        with self.assertRaises(ValueError):self.paid(1,'Hoàn khách')
        self.assertEqual(self.o()['paid'],0)
if __name__=='__main__':unittest.main(verbosity=2)
