import datetime as dt
import unittest
import test_offline as fixture
from test_offline import app

class Integrity(unittest.TestCase):
    def test_order_history(self):
        t=fixture.Tests()
        t.setUp()
        d=dict(id=t.oid,customer='Thử',product='Test',qty=1,planned=3,price=200000,discount=0,ordered='2025-01-01')
        t.do('save_order',**d)
        first=t.job(date='2025-01-02')
        t.job(date='2025-01-04')
        d['ordered']='2025-01-03'
        with self.assertRaises(ValueError): t.do('save_order',**d)
        self.assertEqual(t.o()['ordered'],'2025-01-01')
        d['ordered']='2025-01-02'
        t.do('save_order',**d)
        t.do('void_job',id=first['id'],note='Nhập nhầm')
        d['ordered']='2025-01-04'
        t.do('save_order',**d)
        self.assertEqual(t.o()['ordered'],'2025-01-04')

    def test_calendar(self):
        self.assertEqual(app.date({'date':'2024-02-29'}),'2024-02-29')
        self.assertIsNone(app.date({},optional=True))
        for v in ['20251231','2025-W01-1','2025-02-29']:
            with self.assertRaises(ValueError):app.date({'date':v})

    def test_integer(self):
        for v in ['999999999999.00001','1.0000000000000001','1e-1000',True,'NaN','Infinity']:
            with self.assertRaises(ValueError):app.cash({'price':v},'price')
        for v in ['0','1000000000000','123.00']:
            self.assertEqual(app.cash({'price':v},'price'),int(float(v)))
        self.assertEqual(app.num({'qty':'0.025'},'qty'),0.025)
