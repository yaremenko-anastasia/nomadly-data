"""Cloud daily refresh. Only validated numbers and timestamps enter the page."""
import datetime, html, json, os, re, subprocess, tempfile
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
urls = ['https://www.mobifone.vn/dich-vu-di-dong/chi-tiet-goi-data/pt90-PT90', 'https://hub.vietteltelecom.vn/vx/lan-toa?type=4', 'https://www.vietcombank.com.vn/KHCN/SPDV/The/Debit_VCB-Connect24', 'https://www.vietcombank.com.vn/-/media/Project/VCB-Sites/VCB/KHCN/Bieu-mau-Bieu-phi-KHCN/Bieu-mau-2025/092025_DNPT-THE-C24_-VIE.pdf?ts=20260106094409#page=2', 'https://www.hsbc.com.vn/en-vn/debit-cards/', 'https://www.hsbc.com.vn/en-vn/accounts/products/current/']
def url(prefix):
    return next(x for x in urls if x.startswith('https://'+prefix))
def fetch(address, mode='html'):
    with tempfile.TemporaryDirectory() as tmp:
        if mode=='browser':
            args=['google-chrome','--headless','--disable-background-networking','--user-data-dir='+tmp,'--virtual-time-budget=14000','--dump-dom',address]
        else:
            args=['/usr/bin/curl','-fsSL','--proto','=https','--retry','1','--max-time','25',address]
        data=subprocess.check_output(args,timeout=65,stderr=subprocess.DEVNULL)
        if mode=='pdf':
            file=Path(tmp)/'form.pdf'
            file.write_bytes(data)
            data=subprocess.check_output(['pdftotext',str(file),'-'],timeout=20)
        s=re.sub(r'(?is)<(script|style)\b.*?</\1>', ' ', data.decode())
        return ' '.join(html.unescape(re.sub('<[^>]+>',' ',s)).split())
def number(s,pattern):
    values=set(re.findall(pattern,s,re.I))
    if len(values)!=1: raise ValueError(pattern)
    return values.pop()
def plan(price,gb):
    cost=int(price.replace('.',''))
    quota=float(gb.replace(',','.'))
    if not (10000<=cost<=999999 and 0.1<=quota<=100): raise ValueError('plan')
    return [cost,quota]
def read(k):
    if k=='m':
        s=fetch(url('www.mobifone.vn/'))
        return plan(*number(s,r'Tên gói cước PT90 Giá gói (\d{2,3}\.\d{3}) ?đ Thời hạn 30 ngày.{0,250}?Data (\d+(?:[.,]\d+)?) ?GB/ngày'))
    if k=='v':
        s=fetch(url('hub.vietteltelecom.vn/'),'browser')
        out=[]
        for code in ['5G135N','5G150N']:
            gb,cost=number(s,code+r' (\d+(?:[.,]\d+)?) ?GB ?\| ?ngày (\d{2,3}\.\d{3}) ?đ 30 ngày')
            out+=plan(cost,gb)
        return out
    if k=='c':
        s=fetch(url('www.vietcombank.com.vn/KHCN/'))
        m=int(number(s,r'Người nước ngoài cư trú tại Việt Nam từ (\d+) tháng trở lên'))
        form=fetch(url('www.vietcombank.com.vn/-/'),'pdf')
        months,days=number(form,r'thời hạn cư trú tại Việt Nam từ (\d+) tháng \((\d+) ngày\) trở lên kể từ thời điểm đề nghị phát hành thẻ')
        if not (m==int(months) and 1<=m<=36 and 28*m<=int(days)<=31*m): raise ValueError('VCB')
        return [int(days)]
    s=fetch(url('www.hsbc.com.vn/en-vn/debit-cards/'))
    a,b=number(s,r'at least (\d+) months of current residency validity, proven by visa, visa equivalent documents, or a work permit; and,? at least (\d+) months of remaining residency validity, proven by visa or visa equivalent documents \(a work permit is not accepted for this requirement\)')
    account=fetch(url('www.hsbc.com.vn/en-vn/accounts/'))
    d=number(account,r'all documents submitted must have at least \d+ months \((\d+) days\) remaining validity')
    if not (1<=int(b)<=int(a)<=36 and 1<=int(d)<=365 and 'free issuance of your first card' in s and 'at least 18 years old' in s): raise ValueError('HSBC')
    return [int(a),int(b),int(d)]
def refresh():
    file=Path('rates.json')
    rates=json.loads(file.read_text() if file.exists() else '{"dates":{}}')
    rates['failed']=[]
    for k in 'mvhc':
        try:
            rates[k]=read(k)
            rates['dates'][k]=int(datetime.datetime.now().timestamp()*1000)
        except Exception as exc:
            print(k,exc,flush=True)
            rates['failed'].append(k)
    value=json.dumps(rates,indent=2)+'\n'
    with tempfile.NamedTemporaryFile(mode='w',dir='.',delete=False) as tmp:
        tmp.write(value)
    os.replace(tmp.name,file)
    print(value)
    if rates["failed"]: print("::warning::Unverified sources: "+str(rates["failed"]))
if __name__=='__main__': refresh()
