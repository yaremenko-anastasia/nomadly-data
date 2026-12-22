"""Cloud daily refresh. Only validated numbers and timestamps enter the page."""
import datetime, html, json, os, re, subprocess, tempfile
from pathlib import Path
os.chdir(Path(__file__).resolve().parent)
urls = ['https://www.mobifone.vn/dich-vu-di-dong/chi-tiet-goi-data/pt90-PT90', 'https://hub.vietteltelecom.vn/vx/lan-toa?type=4', 'https://www.vietcombank.com.vn/KHCN/SPDV/The/Debit_VCB-Connect24', 'https://www.vietcombank.com.vn/-/media/Project/VCB-Sites/VCB/KHCN/San-pham-Dich-vu/The/Tai-lieu-THE/Ghi-no/Thu-tuc-phat-hanh-the-GN.pdf?ts=00010101000000', 'https://www.hsbc.com.vn/en-vn/debit-cards/', 'https://www.hsbc.com.vn/en-vn/accounts/products/current/']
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
    return bank(k)
def bank(key):
    if key=='vc':
        s=fetch(url('www.vietcombank.com.vn/KHCN/'))
        age=int(number(s,r'Cá nhân từ (\d+) tuổi trở lên theo quy định'))
        months=int(number(s,r'Người nước ngoài cư trú tại Việt Nam từ (\d+) tháng trở lên'))
        fee=int(number(s,r'Phí phát hành Thẻ hình thức vật lý: ([\d.]+) VND/thẻ').replace('.',''))
        years=int(number(s,r'Hiệu lực thẻ (\d+) năm'))
        if 'Phí thường niên Miễn phí' not in s or 'Thẻ hình thức phi vật lý: Miễn phí' not in s:
            raise ValueError('Review fee schedule')
        doc=fetch(url('www.vietcombank.com.vn/-/'),'pdf')
        if not all(x in doc for x in ['Giấy đề nghị mở hồ sơ','Đề nghị phát hành thẻ ghi nợ kiêm hợp đồng','đã có tài khoản','chưa có tài khoản']) or doc.count('Hộ chiếu còn thời hạn')!=2:
            raise ValueError('Review forms')
        options=['Thị thực','Giấy chứng nhận tạm trú','Thẻ tạm trú','Thẻ thường trú','Hợp đồng lao động','Quyết định trúng tuyển']
        proofs=[]
        for part in doc.split('Hộ chiếu còn thời hạn')[1:]:
            block=part.split('hoặc các giấy tờ khác')[0]
            if 'hoặc các giấy tờ khác' not in part or not re.search(r'từ '+str(months)+r' tháng trở lên',part): raise ValueError('Residence period')
            evidence=block.split(')',1)[-1]
            flags=[]
            for idx,item in enumerate(options,1):
                if item in evidence:
                    flags.append(idx)
                    evidence=evidence.replace(item,'')
            if not flags or re.search(r'\w',evidence): raise ValueError('Review evidence '+repr(block[:280]))
            proofs.append(flags)
        if proofs[0]!=proofs[1]: raise ValueError('Different evidence by account')
        if not (1<=age<=100 and 1<=months<=60 and 0<=fee<=10000000 and 1<=years<=20): raise ValueError('VCB range')
        return [age,months,fee,years,*flags]
    s=fetch(url('www.hsbc.com.vn/en-vn/debit-cards/'))
    age=int(number(s,r'apply for an HSBC debit card, you must: be at least (\d+) years old'))
    a,b=number(s,r'at least (\d+) months of current residency validity, proven by visa, visa equivalent documents, or a work permit; and,? at least (\d+) months of remaining residency validity, proven by visa or visa equivalent documents \(a work permit is not accepted for this requirement\)')
    account=fetch(url('www.hsbc.com.vn/en-vn/accounts/'))
    d=number(account,r'all documents submitted must have at least \d+ months \((\d+) days\) remaining validity')
    segment=number(account,r'Documents required for application (.+?) Please note: All documents submitted')
    if not segment.startswith('1. A request form in any means accepted by the bank. 2. Identity document (mandatory):') or 'free issuance of your first card' not in s: raise ValueError('Review HSBC')
    foreign=segment.split('Foreign customers: ')[-1]
    required='Passport with valid entrance visa to Vietnam (or equivalent documents)'
    optional=['3. Biometric information (mandatory): You need to visit a branch or transaction office for this (or follow the guidance from the bank if available)','4. Others (if any): Employment contract and equivalent documents.']
    if not foreign.startswith(required): raise ValueError('Review passport')
    flags=[int(x in foreign) for x in optional]
    for x in optional: foreign=foreign.replace(x,'')
    if foreign.strip()!=required or not (1<=age<=100 and 1<=int(b)<=int(a)<=36 and 1<=int(d)<=365): raise ValueError('Review HSBC documents')
    return [age,int(a),int(b),int(d),*flags]
def refresh():
    file=Path('rates.json')
    rates=json.loads(file.read_text() if file.exists() else '{"dates":{}}')
    rates['failed']=[]
    for k in ['m','v','hs','vc']:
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
