"""Test dashboard routes in memory without opening network sockets."""
import io,json,tempfile,shutil
from pathlib import Path
from unittest.mock import patch,MagicMock
from types import SimpleNamespace
import app, jobs, local_ai
def request(path,method='GET',token=app.TOKEN,origin='http://'+app.HOST):
    sock=MagicMock()
    sock.makefile.return_value=io.BytesIO((f'{method} {path} HTTP/1.0\r\nHost: {app.HOST}\r\nOrigin: {origin}\r\nX-JobPilot: {token}\r\nContent-Length: 2\r\n\r\n'+'{}').encode())
    app.Handler(sock,('127.0.0.1',1010),None)
    return b''.join(c.args[0] for c in sock.sendall.call_args_list)
assert b'JobPilot' in request('/')
assert b'403 Forbidden' in request('/state',token='bad')
assert b'403 Forbidden' in request('/start','POST',origin='http://other.invalid')
assert b'200 OK' in request('/state')
assert app.snapshot()['rows']
assert app.state['next']==0 and not app.state['running']
with patch('app.tags',return_value=['qwen2.5:7b']):
    assert b'qwen2.5:7b' in request('/models')
try:app.start('apply','',False,False)
except ValueError:pass
else:raise AssertionError('Missing live confirmation')
facts={x[1]:x for x in jobs.PROOFS}
for bad in ['{}','{"rank":[8,8],"review":false}','{"rank":[1,72],"review":false}','{"rank":[8,9],"review":"no"}']:
    try:local_ai.validate(bad,facts)
    except ValueError:continue
    raise AssertionError(bad)
ls=jobs.source(jobs.ROOT)
bullets=[b for _,bs in jobs.structure(ls) for b in bs]
for i,word in [(2,'web applications'),(4,'Pulumi'),(8,'Playwright'),(9,'Namicsoft'),(12,'DMZ'),(18,'Appium'),(23,'100'),(25,'Java')]:
    assert word in bullets[i-1],bullets[i-1]
j=jobs.Job('lever','demo','Demo','abc','Junior QA Engineer','Toronto','Remote','','QA automation with Python')
with patch('local_ai.client') as mock, tempfile.TemporaryDirectory() as d:
    invoke=mock.return_value.invoke
    valid=SimpleNamespace(content='{"rank":[8,12],"review":false}')
    invoke.side_effect=[SimpleNamespace(content=''),valid]
    j._facts,review=local_ai.rank('custom',j,facts)
    assert not review and invoke.call_count==2
    assert invoke.call_args.kwargs['reasoning'] is False
    assert invoke.call_args.kwargs['format']['properties']['rank']['items']['enum']==list(facts)
    invoke.side_effect=[SimpleNamespace(content='{"rank":[8,8],"review":false}')]*2
    try:local_ai.rank('custom',j,facts)
    except ValueError as error:assert 'Rules only' in str(error)
    else:raise AssertionError('Accepted duplicate selections')
    pdf=jobs.tailor(ls,j,Path(d))
    result=[b for _,bs in jobs.structure(jobs.lines(pdf)) for b in bs]
    assert len(result)==41 and 'OpenGear' in result[12] and 'Namicsoft' in result[8]
    assert [k+1 for k,(a,b) in enumerate(zip(bullets,result)) if jobs.clean(a)!=jobs.clean(b)]==[8,12]
print('Dashboard, access controls, model response validation and 41-bullet alignment passed.')
