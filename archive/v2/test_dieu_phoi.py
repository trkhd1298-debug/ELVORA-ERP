from dieu_phoi import drive
import unittest,tempfile,pathlib,sqlite3
class Tests(unittest.TestCase):
 def setUp(self):
    t=tempfile.TemporaryDirectory(); self.addCleanup(t.cleanup)
    self.home=pathlib.Path(t.name);self.events=[]
 def runq(self,f=None):return drive(self.home,['A','B','C'],f or self.events.append)
 def test_order_no_replay(self):
    self.assertEqual(self.runq(),'done');self.runq();self.assertEqual(self.events,list('ABC'))
 def test_failure(self):
    def job(n):
        self.events.append(n)
        if n=='B':raise ValueError('Lỗi thử')
    self.assertEqual(self.runq(job),'blocked');self.assertEqual(self.runq(),'blocked');self.assertEqual(self.events,list('AB'))
 def test_pause_resume(self):
    stop=self.home/'STOP'
    def job(n):self.events.append(n);stop.touch()
    self.assertEqual(self.runq(job),'paused');stop.unlink();self.runq();self.assertEqual(self.events,list('ABC'))
 def test_double_start(self):
    results=[]
    def job(n):self.events.append(n);results.append(self.runq())
    self.runq(job);self.assertEqual(results,['running']*3);self.assertEqual(self.events,list('ABC'))
 def test_crash(self):
    def job(n):raise KeyboardInterrupt()
    with self.assertRaises(KeyboardInterrupt):self.runq(job)
    self.assertEqual(self.runq(),'running');self.assertEqual(self.events,[])
