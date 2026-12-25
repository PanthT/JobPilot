"""Local browser smoke test. All browser requests are intercepted."""
from jobs import *
from playwright.sync_api import sync_playwright

HTML="""<h1>Junior QA Engineer</h1>
<form onsubmit="event.preventDefault();history.pushState({},'', '/sample/demo/thanks'); document.body.innerHTML='<h2>Application submitted!</h2>'">
<label>Resume <input name="resume" type="file" required onchange="document.getElementById('ok').innerText='Success!'"></label><span id="ok"></span>
<label>Full name ✱<input required></label><label>Email ✱<input type="email" required></label>
<button>Submit application</button></form>"""

with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
    d=Path(tmp)
    ledger=Ledger(ROOT)
    for path in (ledger.xls,ledger.txt):shutil.copy2(path,d/path.name)
    test=Ledger(d)
    ls=source(ROOT)
    j=Job('lever','sample','Example','demo','Junior QA Engineer','Toronto','Remote','https://jobs.lever.co/sample/demo','Python automation')
    # Use a reserved domain instead of an employer for the browser test.
    import jobs
    j.url='https://example.invalid/sample/demo'
    jobs.target=lambda job: job.url+'/apply'
    pdf=tailor(ls,j,d/'sample')
    browser=pw.chromium.launch()
    ctx=browser.new_context(service_workers='block')
    ctx.route('**/*',lambda route:route.fulfill(status=200,content_type='text/html; charset=utf-8',body=HTML) if route.request.url==jobs.target(j) else route.abort())
    page=ctx.new_page()
    button=form(page,j,ls,pdf,{})
    send(page,button,test,j)
    assert Ledger(d).find(j)[6]=='Submitted (confirmed)'
    browser.close()
    print('Local browser test passed. No employer contacted.')
