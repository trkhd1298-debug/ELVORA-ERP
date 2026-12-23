"""Chạy trên bản sao tạm, không dùng dữ liệu đang có."""
import os, pathlib, tempfile, subprocess, sys, shutil
from playwright.sync_api import sync_playwright
root=pathlib.Path(__file__).resolve().parent
def run():
    with tempfile.TemporaryDirectory() as d:
        for f in ['index.html','app.py']:shutil.copy(root/f,d)
        p=subprocess.Popen([sys.executable,'-u','app.py','--port','0','--no-browser'],cwd=d,stdout=subprocess.PIPE,text=True)
        try:
            url=p.stdout.readline().strip().split()[-1]
            with sync_playwright() as pw:
                browser=pw.chromium.launch(executable_path=os.getenv('EV_CHROME'),args=['--disable-gpu'])
                errors=[]
                for width in (1440,390):
                    page=browser.new_page(viewport={'width':width,'height':900})
                    page.set_default_timeout(4000)
                    page.on('pageerror',lambda e:errors.append(str(e)))
                    page.goto(url)
                    def audit(name):
                        page.add_script_tag(path=os.getenv('EV_AXE','node_modules/axe-core/axe.min.js')) if not page.evaluate('!!window.axe') else None
                        result=page.evaluate("""async()=> (await axe.run(document,{runOnly:['wcag2a','wcag2aa','wcag21aa']})).violations.map(x=>[x.id,x.nodes.length,x.nodes.map(n=>[n.target,n.failureSummary.slice(-115)])])""")
                        print(width,name, page.evaluate('document.documentElement.scrollWidth'),result,flush=True)
                        assert not result, result
                        assert page.evaluate('document.documentElement.scrollWidth <= innerWidth')
                    def click(label):
                        page.get_by_role('button',name=label,exact=True).first.click()
                    def fill(k,v):page.locator('#f_'+k).fill(str(v))
                    page.locator('h1').first.wait_for()
                    audit('Tổng quan')
                    click('+ Tạo đơn')
                    fill('customer','Khách thử '+str(width));fill('product','Chậu cây');fill('price',200000)
                    audit('Tạo đơn')
                    page.locator('#save').click()
                    page.get_by_role('button',name='Sửa đơn',exact=True).wait_for()
                    click('Sửa đơn');fill('price',250000);fill('note','Sửa lần 1')
                    page.locator('#save').click()
                    page.get_by_role('button',name='Sửa đơn',exact=True).wait_for()
                    click('Sửa đơn')
                    assert page.locator('#f_price').input_value()=='250000'
                    assert page.locator('#f_note').input_value()=='Sửa lần 1'
                    fill('price',300000);page.locator('#editform').get_by_text('Quay lại',exact=True).click()
                    page.reload();page.locator('h1').first.wait_for()
                    orders=page.evaluate('S.orders')
                    assert [o['price'] for o in orders if o['customer']=='Khách thử '+str(width)]==[250000]
                    print(width,'OK');page.close()
                browser.close()
                assert not errors,errors
        finally:
            p.terminate();p.wait(timeout=5)
if __name__=='__main__':run()
