from hypothesis import given, settings, strategies as st
import test_offline as fixture
from app import cash
import pytest

@settings(max_examples=100,derandomize=True,deadline=None)
@given(st.integers(0,10**12-1),st.integers(1,999999))
def test_dong_nguyen(n,phan_le):
    assert cash({'p':str(n)},'p')==n
    with pytest.raises(ValueError):
        cash({'p':f'{n}.{phan_le:06d}'},'p')

@settings(max_examples=50,derandomize=True,deadline=None)
@given(st.integers(1,99999),st.integers(1,99999),st.integers(1,200000))
def test_hoan_tien(early,late,refund):
    t=fixture.Tests()
    t.setUp()
    t.do('save_order',id=t.oid,customer='Mẫu',product='In thử',qty=1,planned=1,price=200000,ordered='2025-01-01')
    def pay(n,day,kind='Thu khách'):
        t.do('payment',id=t.oid,kind=kind,amount=n,method='Tiền mặt',date='2025-01-0'+str(day),note='Thử')
    pay(early,2)
    pay(late,4)
    if refund>early:
        with pytest.raises(ValueError):pay(refund,3,'Hoàn khách')
        assert t.o()['paid']==early+late
    else:
        pay(refund,3,'Hoàn khách')
        assert t.o()['paid']==early+late-refund
