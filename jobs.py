"""Canadian job runner. Python 3.11+. See README.md. Default is offline inspection."""
import argparse, copy, csv, datetime as dt, fcntl, hashlib, html, io, json, os
import re, shutil, sys, tempfile, time, urllib.request, urllib.parse
from pathlib import Path
from dataclasses import dataclass
from openpyxl import load_workbook
from pypdf import PdfReader
from reportlab.pdfgen.canvas import Canvas
from reportlab.lib.utils import simpleSplit
from docx import Document
from docx.shared import Pt, Inches, RGBColor

ROOT = Path(os.getenv('JOBPILOT_ROOT', Path.home()/'Documents/Codex/2026-12-18/can/outputs/Job-Search')).expanduser().resolve()
RESUME = 'Panth_Thakkar_DEC_2026_Resume_Updated.pdf'
POLICY = 'e7b671c5-24b3-4a8b-8798-b4203e413b85'
BOARDS = {
 'lever': 'policyme veeva pointclickcare shyftlabs chargelab-inc cents waveapps lwolf servicerocket'.split(),
 'greenhouse': 'canonicaljobs capco affirm stripe'.split(),
 'ashby': 'ashby medsender amplitude quora'.split()
}
FEEDS = {
 'lever':'https://api.lever.co/v0/postings/{}?mode=json',
 'greenhouse':'https://boards-api.greenhouse.io/v1/boards/{}/jobs?content=true&pay_transparency=true',
 'ashby':'https://api.ashbyhq.com/posting-api/job-board/{}?includeCompensation=true'
}
def need(condition, msg):
    if not condition: raise ValueError(msg)
def clean(s):
    return ' '.join(str(s or '').split())
def digest(p):
    return hashlib.sha256(p.read_bytes()).hexdigest()
def slug(s):
    return re.sub('[^a-zA-Z0-9_-]+','-',s).strip('-')[:90]
def today():
    return dt.date.today().isoformat()
def match(p,s):
    return re.search(p,s,re.I)
def plain(s):
    return clean(html.unescape(re.sub('<[^>]*>', ' ', html.unescape(s or ''))))
def get(url):
    req=urllib.request.Request(url,headers={'User-Agent':'PersonalJobRunner/1.0','Accept':'application/json'})
    with urllib.request.urlopen(req,timeout=25) as r:
        need(r.url.split('?')[0]==url.split('?')[0], 'Unexpected feed redirect')
        return json.load(r)
@dataclass
class Job:
    site:str
    board:str
    company:str
    id:str
    role:str
    location:str
    mode:str
    url:str
    text:str
    pay:str='Undisclosed'
    @property
    def key(self): return f'{self.site}-{self.board}-{self.id}'
    @property
    def folder(self): return f'{slug(self.company)} - {slug(self.role)} - {slug(self.id)}'

def postings(site,b,company,data):
    for j in (data if site=='lever' else data['jobs']):
        if j.get('isListed') is False: continue
        if site=='lever':
            cat=j.get('categories') or {}
            loc=', '.join(cat.get('allLocations') or [cat.get('location') or ''])
            title,url=j['text'],j['hostedUrl']
            mode=j.get('workplaceType')
            text=' '.join([j.get('descriptionPlain') or plain(j.get('description'))]+
                 [plain(x.get('content')) for x in j.get('lists',[])]+[j.get('additionalPlain') or ''])
            pay=clean(j.get('salaryDescriptionPlain'))
            a=j.get('salaryRange') or {}
            if a and all(k in a for k in ('currency','min','max','interval')):
                pay="{currency} {min}–{max} per {interval}".format(**a)
        elif site=='greenhouse':
            title,url=j['title'],j['absolute_url']
            loc=(j.get('location') or {}).get('name','')
            text=plain(j.get('content'))
            mode=''
            pay=' / '.join(f"{a.get('currency_type','')} {a['min_cents']/100:g}–{a['max_cents']/100:g} (check period)" for a in j.get('pay_input_ranges') or [] if a.get('min_cents') and a.get('max_cents'))
        else:
            title,url=j['title'],j['jobUrl']
            loc=', '.join(filter(None,[j.get('location'),(j.get('address') or {}).get('postalAddress',{}).get('addressCountry')]+[x.get('location') for x in j.get('secondaryLocations',[])]))
            mode=j.get('workplaceType') or ('Remote' if j.get('isRemote') else '')
            text=j.get('descriptionPlain') or plain(j.get('descriptionHtml'))
            pay=(j.get('compensation') or {}).get('compensationTierSummary')
        ident=str(j.get('id') or urllib.parse.urlsplit(url).path.rstrip('/').split('/')[-1])
        need(re.fullmatch('[a-zA-Z0-9_-]+',ident),'Unexpected posting ID')
        if not mode:
            mode=next((m for m in ['Hybrid','Remote','On-site'] if match(m,loc+' '+title)),'Verify')
        if not pay:
            found=match(r'(?:CAD|USD|CA\$|\$)\s*[\d,]+(?:\.\d+)?\s*(?:-|–|to)\s*(?:(?:CAD|USD|CA\$|\$)\s*)?[\d,]+(?:\.\d+)?(?:\s*(?:CAD|USD|annually|per year|per hour|/year|/hour))*',text)
            pay=found[0]+' (verify currency and period)' if found else 'Undisclosed'
        yield Job(site,b,company,ident,clean(title),clean(loc),clean(mode),url,clean(text),clean(pay))

CANADA=r'\b(canada|canadian|ontario|qu[eé]bec|british columbia|alberta|manitoba|saskatchewan|nova scotia|new brunswick|newfoundland|prince edward island|yukon|nunavut|northwest territories|toronto|montr[eé]al|vancouver|ottawa|calgary|waterloo|edmonton|winnipeg|kitchener|mississauga|victoria, bc|burlington, on|halifax|regina|saskatoon|burnaby|markham|guelph|brampton|kelowna|fredericton|surrey, bc|laval|richmond, bc|oakville|cambridge, on|st. john.s)\b'
FIELD=r'\b(software|developer|programmer|full[ -]?stack|back[ -]?end|front[ -]?end|devops|sre|site reliability|infrastructure|systems? (?:engineer|administrator|analyst)|cloud|network|IT support|IT operations|cyber\s?security|security (?:analyst|engineer)|soc analyst|automation|qa|quality assurance|quality engineer|test engineer|technical (?:support|consultant)|(?:product|application|customer) support|machine learning|AI engineer|help desk|service desk|desktop support|platform engineer)\b'
ENTRY=r'\b(junior|jr|associate|graduate|new grad|early career|entry.level|intern|co.op|level 1|i|1)\b'
def classify(j):
    if not match(FIELD,j.role) or match(r'\b(senior|sr|staff|principal|lead|manager|director|head|architect|iii|iv|vp)\b',j.role): return ''
    if match(r'\b(united states|usa|us only|u.s. only|outside canada)\b',j.location) and not match(r'\bcanada\b',j.location):
        return ''
    if not match(CANADA,j.location+' '+j.role):
        if not (match('remote',j.mode+' '+j.location) and match('canada|north america|americas|worldwide',j.location+' '+j.text)): return ''
        return 'Check Canadian eligibility'
    if not j.text or len(j.text)<100:
        return 'Review short job description'
    if match(r'\b(must be based|must be located|must be eligible|must hold|must possess|mandatory|valid driver|requires a|fluent in|must have a|french required|active secret|students only)\b',j.text):
        return 'Verify mandatory conditions'
    if match(r'\b([3-9]|[1-9]\d+)\+? (?:years|yrs)\b|relocation required|must relocate|must be (?:enrolled|fluent)|bilingual|security clearance|us citizens only|must reside|must live|licensed professional',j.text+' '+j.role):
        return 'Check experience, language, location or clearance requirements'
    if not match(ENTRY,j.role) and not match(r'\b[012](?:\s*[-–]\s*[123])?\+? years|no (?:prior )?experience',j.text):
        return 'Check seniority'
    if not match(r'\b(python|javascript|java|sql|linux|windows|networking|testing|troubleshooting|selenium|jira|playwright|azure|cloud|firewall|technical support|html|automation)\b',j.text):
        return 'Check technical fit'
    return 'match'

# Curated alternatives are tied to the exact source document by its checksum.
PROOFS=[
 ('python|playwright|automation|selenium|qa|test',8,'At Acumen, I used Python, Playwright and Splinter to automate patch research and speed up data collection by 20%.','Accelerated patch data collection by 20% at Acumen by automating research with Python, Playwright and Splinter.'),
 ('cloud|infrastructure|devops|gcp|pulumi|deployment|reliability',4,'At TELUS, I automated Google Cloud workflows with Pulumi and documented deployment steps for colleagues.','Used Pulumi to automate Google Cloud infrastructure workflows and documented reusable deployment steps for colleagues.'),
 ('support|troubleshoot|customer|ticket|jira|healthcare|application',23,'At VitalHub, I resolved more than 100 reported healthcare application issues, including form logic defects.','Resolved 100+ issues in an enterprise healthcare records system, including form logic defects assigned by a Business Analyst.'),
 ('network|firewall|security|soc|cyber|data cent',12,'At IESO, I led a DMZ firewall cleanup using Check Point and FireMon.','Led a DMZ firewall cleanup, reviewing and updating network security configurations with Check Point and FireMon.'),
 ('web|developer|software|full.stack|front.end|javascript|engineer',2,'At TELUS, I developed web applications for technician and contractor workflows, quality assurance and budget assessments.','Built web applications that improved processing time and efficiency for technician and contractor workflows, QA and budget assessments.'),
 ('machine learning|android|appium|mobile|ai engineer|data capture',18,'At Sheridan College, I automated Android data capture using Python, Selenium and Appium.','Used Python, Selenium and Appium to automate data capture on Samsung Knox-enabled devices.'),
 ('report|analysis|efficien|process',9,'At Acumen, I automated reporting with Namicsoft and reduced reporting time by 25%.','Reduced reporting time by 25% by automating report generation with Namicsoft.'),
 ('java|sql|mysql|html|backend|back.end',25,'At VitalHub, I developed customer-facing web tools using Java, MySQL, HTML and JSP.','Applied object-oriented design patterns and principles to build customer-facing tools with Java, MySQL, HTML and JSP.')
]
HEAD=['PROFESSIONAL SUMMARY','TECHNICAL SKILLS & LANGUAGES','PROFESSIONAL EXPERIENCE','PERSONAL PROJECTS & TECHNICAL LABS','EDUCATION','CERTIFICATIONS & AFFILIATION']
def lines(path):
    return [clean(l) for p in PdfReader(path).pages for l in p.extract_text().splitlines() if clean(l)]
def structure(ls):
    groups=[]
    for l in ls[ls.index(HEAD[2])+1:ls.index(HEAD[4])]:
        if l==HEAD[3]:continue
        if l.startswith('- '): groups[-1][1].append(l)
        elif ' | ' in l:groups.append([l,[]])
        elif not groups[-1][1]:groups[-1][0]+=" "+l
        else:groups[-1][1][-1]+=' '+l
    need([len(x[1]) for x in groups]==[5,5,6,6,4,3,4,2,3,1,2],'Unexpected résumé structure')
    return groups
def source(root):
    p=root/RESUME
    need(digest(p)=='465efba9e8477efa5dd6ad8eb68c21a01aa53b061515614e4a8e43f92ba2335a','Original résumé changed. Review template mapping.')
    ls=lines(p)
    structure(ls)
    profile=(root/'CANDIDATE-PROFILE.txt').read_text()
    need('Not currently employed' in profile and 'Canadian citizen' in profile,'Review candidate profile')
    return ls
def evidence(j):
    def score(p):
        return 20*len(re.findall(p[0],j.role,re.I))+len(re.findall(p[0],j.text,re.I))
    return getattr(j,'_facts',None) or [p for p in sorted(PROOFS,key=score,reverse=True) if score(p)][:2]
def tailor(ls,j,out):
    proofs=evidence(j)
    need(proofs,'No relevant supported résumé evidence')
    out.mkdir(parents=True,exist_ok=True)
    summary='MS in Information Technology with experience in application development, automation and IT infrastructure. '+' '.join(p[2] for p in proofs)
    changes={p[1]:p[3] for p in proofs}
    rows=[('name',ls[0])]+[('center',x) for x in ls[1:4]]+[('head',HEAD[0]),('text',summary),('head',HEAD[1])]
    for x in ls[ls.index(HEAD[1])+1:ls.index(HEAD[2])]:
        if ' | ' in x: rows.append(('text',x))
        else:rows[-1]=('text',rows[-1][1]+' '+x)
    n=0
    for i,(title,bullets) in enumerate(structure(ls)):
        if i in (0,5):rows.append(('head',HEAD[2 if i==0 else 3]))
        rows.append(('job',title))
        for x in bullets:
            n+=1
            rows.append(('bullet','- '+changes.get(n,x[2:])))
    rows.extend(('head' if x in HEAD else 'text',x) for x in ls[ls.index(HEAD[4]):])
    pdf=out/f'Panth_Thakkar_{slug(j.company)}_{slug(j.id)}.pdf'
    doc=Document()
    sec=doc.sections[0]
    sec.left_margin=sec.right_margin=Inches(.55)
    sec.top_margin=sec.bottom_margin=Inches(.45)
    c=Canvas(str(pdf),pagesize=(612,792))
    c.setTitle('Panth Thakkar | '+j.role+' | '+j.company)
    y=756
    for kind,x in rows:
        bold=kind in ('job','name','head')
        color='164665' if kind in ('name','head') else '172737'
        size={'name':18,'head':11,'job':10,'center':9}.get(kind,9.1)
        font='Helvetica-Bold' if bold else 'Helvetica'
        pad={'head':9,'job':5,'name':0}.get(kind,1)
        p=doc.add_paragraph()
        fmt=p.paragraph_format
        fmt.space_before=Pt(pad)
        fmt.space_after=Pt(0)
        fmt.line_spacing=1.05
        fmt.keep_with_next=bold
        fmt.keep_together=True
        if kind in ('name','center'):p.alignment=1
        if kind=='bullet':fmt.left_indent=Pt(10);fmt.first_line_indent=Pt(-10)
        r=p.add_run(x)
        r.bold=bold
        r.font.name='Arial'
        r.font.size=Pt(size)
        r.font.color.rgb=RGBColor.from_string(color)
        wrapped=simpleSplit(x,font,size,520)
        if x.startswith("Research Assistant -") or y-pad-len(wrapped)*(size+1.6)<(84 if bold else 30):
            c.showPage()
            y=756
            p.paragraph_format.page_break_before=True
        y-=pad
        c.setFont(font,size)
        c.setFillColor('#'+color)
        for k,t in enumerate(wrapped):
            y-=size+1.6
            need(c.stringWidth(t,font,size)<=532,'Line overflow')
            if kind in ('center','name'):c.drawCentredString(306,y,t)
            else:c.drawString(40+(10 if k and kind=='bullet' else 0),y,t)
    c.save()
    doc.save(pdf.with_suffix('.docx'))
    actual=lines(pdf)
    structure(actual)
    need(clean(' '.join(actual))==clean(' '.join(x for _,x in rows)),'PDF text mismatch')
    need([p.text for p in Document(pdf.with_suffix('.docx')).paragraphs]==[x for _,x in rows],'DOCX mismatch')
    letter=f"Dear {j.company} hiring team,\n\nI’m applying for the {j.role} position. "+' '.join(p[2] for p in proofs)+"\n\nI would welcome the opportunity to discuss how this experience could support your team. Thank you for considering my application.\n\nPanth Thakkar\n"
    (out/'cover-letter.txt').write_text(letter)
    (out/'posting.json').write_text(json.dumps({k:v for k,v in vars(j).items() if not k.startswith("_")},indent=2,ensure_ascii=False))
    return pdf

# Workbook columns in terms of the tab-separated log.
ORDER=[1,2,6,8,0,9,10,11,12,3,4,13,5,7]
def canon(url):
    u=urllib.parse.urlsplit(url)
    return (u.netloc+re.sub('/(apply|application)/?$','',u.path.rstrip('/'))).lower()
class Ledger:
    def __init__(self,root):
        self.root=root
        self.xls=root/'Job-Applications.xlsx'
        self.txt=root/'application-log.txt'
        self.state=self.hashes()
        self.book=load_workbook(self.xls)
        self.sheet=self.book.active
        self.rows=list(csv.reader(io.StringIO(self.txt.read_text()),delimiter='\t'))
        self.index={}
        for n,r in enumerate(self.sheet.iter_rows(min_row=3,values_only=True),3):
            if not any(r):continue
            self.index[canon(r[10])]=n
        need(len(self.index)==len(self.rows)-1,'Tracker counts disagree. Reconcile both logs.')
        for r in self.rows[1:]:
            i=self.index.get(canon(r[4]))
            need(i and len(r)==14 and all(str(self.sheet.cell(i,k).value or '')==r[v] for k,v in enumerate(ORDER,1)),
                 'Reconcile Excel and text records for '+r[1])
    def hashes(self):return digest(self.xls),digest(self.txt)
    def find(self,j):
        for r in self.rows[1:]:
            if canon(r[4])==canon(j.url) or (r[3].lower()==j.id.lower() and
                (slug(r[1]).lower()==slug(j.company).lower() or j.board.lower() in r[4].lower().split('/') or len(j.id)>16)):
                return r
    def save(self,j,status,step,receipt=''):
        need(self.state==self.hashes(),'Trackers changed externally. Restart after reviewing changes.')
        need(j.id!=POLICY,'PolicyMe already submitted')
        r=self.find(j)
        if r is None:
            r=[today(),j.company,j.role,j.id,j.url,j.folder,status,'-',step,j.location,j.mode,j.pay,'',
               ' '.join(x[2] for x in evidence(j)) or 'Review match']
            self.rows.append(r)
            i=self.sheet.max_row+1
            self.index[canon(j.url)]=i
            for k in range(1,15):
                self.sheet.cell(i,k)._style=copy.copy(self.sheet.cell(5,k)._style)
            self.sheet.row_dimensions[i].height=110
            if self.sheet.auto_filter.ref:self.sheet.auto_filter.ref=f'A2:N{i}'
        else:
            need(r[6] in ['Runner draft','Runner blocked','Runner review','Submission pending','Attempted (unconfirmed)','Draft','Blocked'],'Protected prior attempt')
            if r[6]=='Attempted (unconfirmed)': need(status=='Submitted (confirmed)' and receipt,'Cannot retry')
            if r[6]=='Submission pending':need(status in ('Submitted (confirmed)','Attempted (unconfirmed)'),'Cannot retry')
            i=self.index[canon(r[4])]
            r[0],r[6],r[8]=today(),status,step
            if status=='Submission pending':r[5]=j.folder
        if receipt:r[7],r[12]=receipt,today()
        for k,v in enumerate(ORDER,1):
            r[v]=clean(r[v]) if v in (6,8) else r[v]
            cell=self.sheet.cell(i,k)
            if str(cell.value or '')!=r[v]:
                cell.value=r[v] or None
                if r[v]:cell.data_type='s'
        backup=self.root/'.jobrunner-backups'/dt.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
        backup.mkdir(parents=True)
        with tempfile.TemporaryDirectory(dir=self.root) as tmp:
            x,t=Path(tmp)/self.xls.name,Path(tmp)/self.txt.name
            self.book.save(x)
            with t.open('w',newline='') as f:csv.writer(f,delimiter='\t',lineterminator='\n').writerows(self.rows)
            Ledger(Path(tmp))
            for p in (self.xls,self.txt):shutil.copy2(p,backup/p.name)
            need(self.state==self.hashes(),'Concurrent edit detected. Stop and reconcile.')
            os.replace(x,self.xls)
            os.replace(t,self.txt)
        self.state=self.hashes()
        print(status,j.company,j.role,j.pay,j.url,step,flush=True)

def target(j):
    need(re.fullmatch('[A-Za-z0-9_-]+',j.board),'Invalid board')
    sites={'lever':['jobs.lever.co'],'greenhouse':['job-boards.greenhouse.io','boards.greenhouse.io'],'ashby':['jobs.ashbyhq.com']}
    u=urllib.parse.urlsplit(j.url)
    p=f'/{j.board}/'+('jobs/' if j.site=='greenhouse' else '')+j.id
    need(u.scheme=='https' and u.netloc in sites[j.site] and u.path.rstrip('/')==p,'Review custom application URL manually')
    return f'https://{u.netloc}{p}'+{'lever':'/apply','ashby':'/application','greenhouse':''}[j.site]

def answer(label,ls,extra):
    key=clean(label.replace('✱','').replace('*','')).strip(': ').lower()
    if match(r'gender|ethnic|disability|race\b|veteran|consent|agree|acknowledge|privacy|marketing|subscribe|terms|password|verification code',key):return None
    first,last=ls[0].split(' ',1)
    city,phone,email=ls[2].split(' | ')
    linkedin,github,_=ls[3].split(' | ')
    values={'name':ls[0],'full name':ls[0],'first name':first,'last name':last,'email':email,
            'email address':email,'phone':phone,'phone number':phone,'current company':'Not currently employed',
            'linkedin url':'https://'+linkedin,'linkedin profile':'https://'+linkedin,'github url':'https://'+github,
            'current location':city,'location (city)':city.split(',')[0],'city':city.split(',')[0],
            'country':'Canada','province':'Ontario','province/territory':'Ontario','when can you start?':'Immediately',
            'are you legally authorized to work in canada?':'Yes','do you require sponsorship to work in canada?':'No'}
    return values.get(key,extra.get(key))

def form(page,j,ls,pdf,extra):
    url=target(j)
    response=page.goto(url,wait_until='domcontentloaded',timeout=35000)
    need(response and response.ok and page.url.split('?')[0].rstrip('/')==url,'Check destination or closed posting')
    page.get_by_text(j.role,exact=True).first.wait_for(timeout=12000)
    upload=page.locator('input[type=file]')
    upload.first.wait_for(state='attached',timeout=12000)
    def check():
        need(page.url.split('?')[0].rstrip('/')==url,'Unexpected destination')
        body=page.locator('body').inner_text()
        need(not match(r'no longer (?:accepting|available)|job (?:was )?not found|position has been filled|do not (?:use|submit).*automated|automated (?:applications|submissions) (?:are )?(?:prohibited|not allowed)',body),'Closed posting or automation restriction')
        need(not match(r'by (?:clicking|applying|submitting|continuing)[^.]{0,300}(?:agree|acknowledge|accept|consent)|i (?:have read|agree|consent|certify|acknowledge)|verify you are human|complete the captcha',body),'Review agreement or human verification manually')
        need(page.locator('form').evaluate_all("""fs=>fs.every(f=>!f.getAttribute('action')||new URL(f.action).origin===location.origin)"""),'Review external form action')
    check()
    describe="""el=>{let lab=Array.from(el.labels||[]).map(l=>l.innerText).join(' ')||el.getAttribute('aria-label')||
      el.getAttribute('aria-labelledby')?.split(' ').map(id=>document.getElementById(id)?.innerText).join(' ')||
      el.closest('li,fieldset,[class*="field" i]')?.querySelector('label,legend,[class*="label" i]')?.innerText||'';
      return [lab,el.type,el.required||el.getAttribute('aria-required')==='true'||/[*✱]/.test(lab),el.value,el.getAttribute('role')]}"""
    files=[el for el in upload.all() if match(r'resume|résumé|cv\b',el.evaluate(describe)[0]+' '+(el.get_attribute('name') or '')+' '+(el.get_attribute('id') or ''))]
    if not files and upload.count()==1 and match('resume|résumé',upload.first.evaluate("e=>e.parentElement.innerText")):files=[upload.first]
    need(len(files)==1,'Identify résumé upload manually')
    files[0].set_input_files(str(pdf.resolve()))
    if j.site=='lever':
        page.get_by_text('Success!',exact=True).first.wait_for(timeout=25000)
    else:page.get_by_text(pdf.name,exact=False).first.wait_for(timeout=20000)
    check()
    missing=[]
    for el in page.locator('input:visible,textarea:visible,select:visible').all():
        label,typ,required,val,role=el.evaluate(describe)
        if typ in ('file','hidden','button','submit') or el.is_disabled():continue
        label=clean(label)
        value=answer(label,ls,extra)
        if typ in ('checkbox','radio','password','date') or not value:
            if required:missing.append(label[:140] or typ)
            continue
        if not required and not match('phone|current company|location|full name|email|first name|last name',label):continue
        if typ=='select-one':
            el.select_option(label=value)
        elif role=='combobox' or 'location' in label.lower() or label.lower().strip(' *✱')=='country':
            el.fill('')
            el.press_sequentially(value.split(',')[0],delay=45)
            city=page.get_by_text('Burlington, ON, CAN',exact=True) if value.startswith('Burlington') else page.get_by_role('option',name=value,exact=True)
            city.first.click(timeout=4000)
        elif typ in ('text','email','tel','textarea','url','number'):
            el.fill(value)
            need(el.input_value().strip()==value or (typ=='tel' and re.sub(r'\D','',el.input_value())==re.sub(r'\D','',value)),'Check field '+label)
        elif required:missing.append(label)
    for field in page.locator('input[type=email]:visible').all():
        need(field.input_value().strip()==ls[2].split(' | ')[2],'Review email after résumé parsing')
    for el in page.locator('input[type=checkbox]:checked,input[type=radio]:checked').all():
        if el.is_visible():missing.append('Review preselected options')
    need(not missing,'Answer required fields manually: '+', '.join(missing))
    check()
    need(not page.locator('input:visible:invalid,textarea:visible:invalid,select:visible:invalid').count(),'Review invalid fields')
    need(files[0].evaluate('e=>e.files[0]?.name')==pdf.name or pdf.name in page.locator('body').inner_text(),'Verify attachment')
    submit=page.get_by_role('button',name=re.compile(r'^submit(?: (?:my )?application)?$',re.I))
    need(submit.count()==1 and submit.is_enabled(),'Review submit control')
    return submit

def send(page,button,ledger,j):
    need(not page.get_by_text(re.compile(r'application submitted!|thank you for applying|we have received your application',re.I)).count(),'Existing receipt detected. Inspect before continuing.')
    ledger.save(j,'Submission pending','Check receipt before any retry.')
    try:
        button.click(timeout=8000)
        page.get_by_text(re.compile(r'application (?:has been |was )?(?:successfully )?submitted|thank you for applying|we (?:have )?received your application',re.I)).first.wait_for(timeout=25000)
        u=urllib.parse.urlsplit(page.url)
        need(u.netloc==urllib.parse.urlsplit(j.url).netloc and j.id in u.path,'Verify receipt URL')
        receipt=u.scheme+'://'+u.netloc+u.path
    except Exception:
        ledger.save(j,'Attempted (unconfirmed)','Check email and employer portal for receipt. Do not retry automatically.')
        return
    ledger.save(j,'Submitted (confirmed)','Await response. Do not resubmit.',receipt)


def run(a,root,ledger,ls,browser=None):
    settings=Path(__file__).with_name('settings.json')
    config=json.loads(settings.read_text()) if settings.exists() else {}
    seen=set()
    model=os.getenv("JOBPILOT_MODEL","")
    if model:
        from local_ai import rank,client
        client(model)
    if not any(config.get('boards',BOARDS).values()):raise ValueError("No boards configured")
    successful=0
    for site,boards in config.get('boards',BOARDS).items():
        for b in boards:
            need(site in FEEDS and re.fullmatch('[A-Za-z0-9_-]+',b),'Check board configuration')
            company=next((r[1] for r in ledger.rows[1:] if b in r[4].split('/')[3:4]),b)
            company=config.get('employers',{}).get(b,company)
            try:
                jobs=list(postings(site,b,company,get(FEEDS[site].format(b))))
                successful+=1
            except Exception as exc:
                print('Feed unavailable:',site,b,str(exc)[:140],file=sys.stderr)
                continue
            for j in jobs:
                if j.id==POLICY or j.key in seen:continue
                seen.add(j.key)
                if os.getenv('JOBPILOT_STOP') and Path(os.environ['JOBPILOT_STOP']).exists(): return
                old=ledger.find(j)
                if old and (old[6] not in ('Draft','Blocked','Runner draft','Runner review','Runner blocked') or old[12] or old[7] not in ('','-')):continue
                result=classify(j)
                if not result and j.key not in config.get('reviewed_matches',[]):continue
                if model and result=='match':
                    choices={p[1]:p for p in PROOFS if match(p[0],j.role+' '+j.text)}
                    if not choices:result='Review résumé fit'
                    else:
                        j._facts,review=rank(model,j,choices)
                        if review:result='Model flagged eligibility for review'
                        print('Selected résumé bullets:',[p[1] for p in j._facts],flush=True)
                print(j.key,result,j.role,j.location,j.pay,j.url,flush=True)
                if a.mode=='search':continue
                if old and old[6]=='Runner blocked' and j.key not in config.get('resume_drafts',[]):continue
                if result!='match' and (result=='Model flagged eligibility for review' or j.key not in config.get('reviewed_matches',[])):
                    if not old:ledger.save(j,'Runner review',result+'. Verify posting and fit before adding to reviewed_matches.')
                    continue
                if old and old[6] in ('Draft','Blocked') and j.key not in config.get('resume_drafts',[]):
                    print('Existing draft. Check prior form before enabling resume_drafts.')
                    continue
                try:
                    target(j)
                    pdf=tailor(ls,j,root/j.folder)
                except Exception as e:
                    ledger.save(j,'Runner blocked',str(e)[:220]+'. Review posting and package manually.')
                    continue
                if a.mode=='prepare':
                    if not old or old[6] in ('Runner review','Runner draft'):
                        ledger.save(j,'Runner draft','Prepared locally. No form opened.')
                    continue
                ctx=browser.new_context(accept_downloads=False)
                try:
                    page=ctx.new_page()
                    page.set_default_timeout(7000)
                    try:button=form(page,j,ls,pdf,config.get('answers',{}).get(j.key,{}))
                    except Exception as e:
                        reason=str(e)[:260] if isinstance(e,ValueError) else 'Review form, upload, verification and required questions in browser ('+type(e).__name__+').'
                        ledger.save(j,'Runner blocked',reason+' No submit click. Review before adding to resume_drafts.')
                        if a.interactive:
                            print('Use this page for inspection only. Do not submit manually while runner is active.')
                            input('Press Return to close the form and continue. ')
                        continue
                    if os.getenv('JOBPILOT_STOP') and Path(os.environ['JOBPILOT_STOP']).exists(): return
                    send(page,button,ledger,j)
                    if a.interactive and ledger.find(j)[6]=='Attempted (unconfirmed)':
                        input('Check for CAPTCHA or receipt now. Do not resubmit. Press Return when done. ')
                        if j.id in page.url and urllib.parse.urlsplit(page.url).netloc==urllib.parse.urlsplit(j.url).netloc and match('application submitted!|we have received your application',page.locator('body').inner_text()):
                            ledger.save(j,'Submitted (confirmed)','Await response. Do not resubmit.',page.url.split('?')[0].split('#')[0])
                finally:ctx.close()
    need(successful,'All feeds unavailable. Check internet access and board IDs.')
    print('Checked',len(seen),'listings. Review any feed errors above.')
    for r in ledger.rows[1:]:
        if not os.getenv('JOBPILOT_WEB') and match('blocked|draft|review|pending|unconfirmed',r[6]):print(r[1],r[2],r[6],r[8],r[11],r[4])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('mode',choices=['check','search','prepare','apply'],nargs='?',default='check')
    p.add_argument('--root',type=Path,default=ROOT)
    p.add_argument('--live',action='store_true',help='Enable real uploads and submission')
    p.add_argument('--repeat',action='store_true')
    p.add_argument('--interactive',action='store_true')
    a=p.parse_args()
    root=a.root.expanduser().resolve()
    if a.mode=='apply' and not a.live:p.error('Real submissions require apply --live')
    if a.mode!='apply' and a.live:p.error('Use --live only with apply')
    if a.mode=='check' and a.repeat:p.error('Choose search, prepare or apply for six-hour runs')
    os.umask(0o077)
    lock=(root/'.jobrunner.lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    while True:
        start=time.monotonic()
        ledger=Ledger(root)
        ls=source(root)
        print(today(),len(ledger.rows)-1,'records agree. Original résumé verified. 41 bullets.')
        if a.mode=='check':
            with tempfile.TemporaryDirectory() as d:
                tailor(ls,Job('lever','example','Example','sample','Junior QA Engineer','Toronto','Remote','','Python automation'),Path(d))
            print('PDF and DOCX self-check passed. No applications sent.')
            return
        if a.mode=='apply':
            from playwright.sync_api import sync_playwright
            with sync_playwright() as driver:
                browser=driver.chromium.launch(headless=not a.interactive)
                try:run(a,root,ledger,ls,browser)
                finally:browser.close()
        else:run(a,root,ledger,ls)
        if not a.repeat:return
        time.sleep(max(1,21600-(time.monotonic()-start)))

if __name__=='__main__':main()
