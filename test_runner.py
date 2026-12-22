"""No network, employer accounts or real tracker writes."""
from jobs import *
from types import SimpleNamespace
from unittest.mock import MagicMock,patch

def test():
    live=Ledger(ROOT)
    ls=source(ROOT)
    with tempfile.TemporaryDirectory() as tmp:
        d=Path(tmp)
        for f in [live.xls,live.txt]:shutil.copy2(f,d/f.name)
        base='https://jobs.lever.co/example/abc'
        role='Junior QA Engineer'
        lever=[dict(id='abc',text=role,hostedUrl=base,categories={'location':'Toronto, Canada'},descriptionPlain='Python and Playwright automation '*5,workplaceType='remote')]
        j=next(postings('lever','example','Example',lever))
        assert classify(j)=='match' and target(j)==base+'/apply'
        for board,record in [('greenhouse',dict(id=123,title=role,absolute_url='https://job-boards.greenhouse.io/example/jobs/123',location={'name':'Toronto, Canada'},content='Python automation '*7)),('ashby',dict(title=role,location='Canada',jobUrl='https://jobs.ashbyhq.com/example/xyz',descriptionPlain='Python automation '*7))]:
            x=next(postings(board,'example','Example',{'jobs':[record]}))
            assert classify(x)=='match' and target(x).startswith('https://')
        assert not classify(Job('lever','x','X','xyz','Senior QA Engineer','Canada','Remote',base,'Python'))
        assert not classify(Job('lever','x','X','xyz',role,'Austin, USA','Remote',base,'Python'))
        assert answer('Full name ✱',ls,{})==ls[0]
        assert answer('Consent',ls,{'consent':'Yes'}) is None
        assert answer('Salary expectation',ls,{}) is None
        for k,proof in enumerate(PROOFS):
            sample=copy.copy(j)
            sample.role=proof[0].split('|')[0]
            pdf=tailor(ls,sample,d/'sample')
            assert len(PdfReader(pdf).pages)==2
        ledger=Ledger(d)
        args=SimpleNamespace(mode='prepare')
        def feeds(url):return lever if '/example?' in url else []
        with patch('jobs.get',side_effect=feeds),patch('jobs.json.loads',return_value={'boards':{'lever':['example']}}):
            run(args,d,ledger,ls)
        assert Ledger(d).find(j)[6]=='Runner draft'
        page=MagicMock()
        page.url=target(j)
        page.locator.return_value.inner_text.return_value='Submit application'
        upload=MagicMock()
        upload.get_attribute.return_value="resume"
        upload.evaluate.side_effect=lambda script: ['Resume','file',True,'',''] if 'el.labels' in script else pdf.name
        page.locator.return_value.all.side_effect=[[upload],[],[],[]]
        page.locator.return_value.count.return_value=0
        page.get_by_text.return_value.count.return_value=0
        page.get_by_role.return_value.count.return_value=1
        button=form(page,j,ls,pdf,{})
        upload.set_input_files.assert_called_once()
        def click(**kwargs):
            assert Ledger(d).find(j)[6]=='Submission pending'
            page.url=base+'/thanks'
        button.click.side_effect=click
        send(page,button,ledger,j)
        assert Ledger(d).find(j)[6]=='Submitted (confirmed)'
        try:ledger.save(j,'Submission pending','retry')
        except ValueError:pass
        else:raise AssertionError('Duplicate protection failed')
        j.id='def'
        j.url=base[:-3]+j.id
        button.click.side_effect=TimeoutError()
        send(page,button,ledger,j)
        assert Ledger(d).find(j)[6]=='Attempted (unconfirmed)'
        try:ledger.save(j,'Submission pending','retry')
        except ValueError:pass
        else:raise AssertionError('Uncertain attempt retried')
        assert Ledger(d).rows[1:len(live.rows)]==live.rows[1:]
        assert live.hashes()==live.state
        print('All offline tests passed.')
if __name__=='__main__':test()
