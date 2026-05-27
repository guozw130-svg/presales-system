import re
from pathlib import Path


def extract_text(file_path: str) -> str:
    ext = Path(file_path).suffix.lower()
    if ext in {'.txt', '.md'}:
        return Path(file_path).read_text(encoding='utf-8', errors='ignore')
    if ext == '.pdf':
        try:
            from pypdf import PdfReader
            reader = PdfReader(file_path)
            parts = []
            for page in reader.pages:
                parts.append(page.extract_text() or '')
            return '\n'.join(parts)
        except Exception:
            return ''
    if ext == '.docx':
        try:
            from docx import Document
            doc = Document(file_path)
            return '\n'.join(p.text for p in doc.paragraphs if p.text)
        except Exception:
            return ''
    return ''


RULES = [
    {'req_type': 'business_license', 'req_name': '营业执照', 'category': '资质类', 'patterns': [r'营业执照', r'统一社会信用代码'], 'required_level': 'required'},
    {'req_type': 'tax_proof', 'req_name': '纳税证明', 'category': '财务税务类', 'patterns': [r'依法缴纳税收', r'纳税证明', r'完税证明'], 'required_level': 'required'},
    {'req_type': 'social_security', 'req_name': '社保证明', 'category': '财务税务类', 'patterns': [r'社会保障资金', r'社保缴纳', r'社保证明'], 'required_level': 'required'},
    {'req_type': 'financial_statement', 'req_name': '财务状况证明', 'category': '财务税务类', 'patterns': [r'财务状况报告', r'审计报告', r'财务会计制度', r'资信证明'], 'required_level': 'required'},
    {'req_type': 'authorization_letter', 'req_name': '法定代表人授权委托书', 'category': '授权承诺类', 'patterns': [r'法定代表人授权书', r'授权委托书', r'法定代表人身份证明'], 'required_level': 'required'},
    {'req_type': 'performance_contract', 'req_name': '类似项目业绩合同', 'category': '业绩类', 'patterns': [r'类似项目业绩', r'业绩证明', r'合同复印件'], 'required_level': 'conditional'},
    {'req_type': 'qualification_cert', 'req_name': '资质证书', 'category': '资质类', 'patterns': [r'资质证书', r'许可证', r'特定资格要求'], 'required_level': 'conditional'},
    {'req_type': 'no_violation_statement', 'req_name': '无重大违法记录声明', 'category': '授权承诺类', 'patterns': [r'无重大违法记录', r'重大违法记录声明'], 'required_level': 'required'},
    {'req_type': 'sme_statement', 'req_name': '中小企业声明函', 'category': '授权承诺类', 'patterns': [r'中小企业声明函'], 'required_level': 'conditional'},
    {'req_type': 'bid_letter', 'req_name': '投标函', 'category': '授权承诺类', 'patterns': [r'投标函'], 'required_level': 'required'},
]

TIME_PATTERNS = [r'近三个月', r'近6个月', r'近六个月', r'近一年', r'近三年', r'有效期内']
FORMAT_PATTERNS = [r'加盖公章', r'扫描件', r'复印件', r'原件备查']


def split_sentences(text: str):
    chunks = re.split(r'[\n\r。！！？；;]+', text)
    return [c.strip() for c in chunks if c and c.strip()]


def parse_requirements(text: str):
    sentences = split_sentences(text)
    found = []
    seen = set()
    for idx, rule in enumerate(RULES, start=1):
        matched_sentence = None
        for sent in sentences:
            if any(re.search(p, sent, re.I) for p in rule['patterns']):
                matched_sentence = sent
                break
        if not matched_sentence:
            continue
        if rule['req_type'] in seen:
            continue
        seen.add(rule['req_type'])
        time_scope = next((p for p in TIME_PATTERNS if p in matched_sentence), '')
        format_rule = '；'.join([p for p in FORMAT_PATTERNS if p in matched_sentence])
        found.append({
            'sort_order': idx,
            'req_type': rule['req_type'],
            'req_name': rule['req_name'],
            'category': rule['category'],
            'source_quote': matched_sentence[:500],
            'required_level': rule['required_level'],
            'time_scope': time_scope,
            'format_rule': format_rule,
        })
    return found
