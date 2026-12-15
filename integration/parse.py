"""One disposable process. The parent owns cleanup and deadline."""
import sys,json,zipfile,logging
from pathlib import Path
logging.disable(logging.CRITICAL)
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'models/CareerMatch_WP2/vendor'))
from careermatch_wp1.resume_parser import process_resume_file

def parse(p):
    b=p.read_bytes()
    if p.suffix=='.docx':
        with zipfile.ZipFile(p) as z:
            names=z.namelist()
            if not b.startswith(b'PK\x03\x04') or len(names)>500 or len(set(names))!=len(names) or sum(i.file_size for i in z.infolist())>16000000:
                raise ValueError()
            if not {'[Content_Types].xml','word/document.xml','_rels/.rels'}<=set(names):
                raise ValueError()
            for n in names:
                if '..' in n or ':' in n or '\\' in n or n.startswith('/') or n.lower().endswith('.bin') or b'<!DOCTYPE' in z.read(n).upper():
                    raise ValueError()
    elif p.suffix=='.pdf':
        from pypdf import PdfReader
        if not b.startswith(b'%PDF-') or b'%%EOF' not in b[-1024:] or len(PdfReader(p).pages)>30:
            raise ValueError()
    elif b.startswith((b'%PDF',b'PK\x03\x04')) or any(ord(c)<32 and c not in '\r\n\t' for c in b.decode('utf8')):
        raise ValueError()
    result=process_resume_file(p,as_of='2026-12-14')
    result.pop('source_file',None)
    if result['processing_status']!='success' or len(result['resume_text'])>30000 or not result['processed_text'].strip():
        raise ValueError()
    return result

if __name__=='__main__':
    sys.stdout.buffer.write(json.dumps(parse(Path(sys.argv[1]))).encode())
