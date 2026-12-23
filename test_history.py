import unittest
import test_offline as fixture
class History(unittest.TestCase):
    def setUp(self):
        self.t=fixture.Tests()
        self.t.setUp()
        self.change()
    def change(self,day='2025-01-01',planned=1):
        t=self.t
        t.do('save_order',id=t.oid,customer='Khách thử',product='Figure',qty=1,planned=planned,price=200000,discount=0,ordered=day,note='Đổi ghi chú')
    def pay(self,amount,day,refund=False):
        t=self.t
        t.do('payment',id=t.oid,kind='Hoàn khách' if refund else 'Thu khách',amount=amount,method='Tiền mặt',date=day,note='Thử')
    def test_refund_balance(self):
        self.pay(10000,'2025-01-02')
        self.pay(50000,'2025-01-05')
        self.pay(5000,'2025-01-04',True)
        with self.assertRaises(ValueError):self.pay(6000,'2025-01-03',True)
        self.assertEqual(self.t.o()['paid'],55000)
        self.pay(5000,'2025-01-03',True)
        self.assertEqual(self.t.o()['paid'],50000)
    def test_same_day(self):
        self.pay(10000,'2025-01-03')
        self.pay(10000,'2025-01-03',True)
        self.assertEqual(self.t.o()['paid'],0)
    def test_order_payment(self):
        self.pay(10000,'2025-01-03')
        with self.assertRaises(ValueError):self.change('2025-01-04')
        self.assertEqual(self.t.o()['paid'],10000)
        self.change('2025-01-03')
    def test_order_material(self):
        t=self.t
        t.do('order_material',order_id=t.oid,material_id=t.mat,qty=8,date='2025-01-03')
        with self.assertRaises(ValueError):self.change('2025-01-04')
        self.assertEqual(t.material(t.mat)['qty'],992)
    def test_before_order(self):
        self.change('2025-01-05')
        t=self.t
        with self.assertRaises(ValueError):self.pay(10000,'2025-01-04')
        with self.assertRaises(ValueError):t.do('order_material',order_id=t.oid,material_id=t.mat,qty=8,date='2025-01-04')
        self.assertEqual(t.material(t.mat)['qty'],1000)
        self.assertEqual(t.o()['paid'],0)

class CostEdit(unittest.TestCase):
    def test_replace(self):
        t=fixture.Tests()
        t.setUp()
        d=dict(order_id=t.oid,date=t.day,amount=12000,category='Thiết kế',note='A')
        old=t.do('order_cost',**d)['id']
        d.update(id=old,amount=0)
        with self.assertRaises(ValueError):t.do('edit_cost',**d)
        d.update(amount=8000,note='B',category='Nhân công')
        t.do('edit_cost',**d)
        with self.assertRaises(ValueError):t.do('edit_cost',**d)
        rows=fixture.app.state()['costs']
        self.assertEqual(len(rows),2)
        self.assertEqual([x['amount'] for x in rows if not x['voided']],[8000])
