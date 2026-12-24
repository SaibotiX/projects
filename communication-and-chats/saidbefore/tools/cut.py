"""Turn a Project Gutenberg text into paragraphs and small pieces: sentences, cut also where speech
begins and ends, so that a spoken line can be found without the "said Alice" around it."""
import re

ABBR = r'(?:Mr|Mrs|Ms|Dr|St|Hr|Hrn|Fr|Sr|Sra|Srta|D|Da|Sig|Cap|MM|M|Mme|Mlle|etc|usw|z|B|d|h|u|a|Prof|V|Vd|Vds|Ud|Uds|Esq|Co|vol|ecc)'
OPEN, CLOSE = '“«', '”»'
# "said he", where it stands inside the speech and no quotation mark parts them
TAG = {
    'es': r"(?:(?:le|les|me|nos|se) )?(?:dij[eo]|dijeron|respond\w+|pregunt\w+|exclam\w+|grit\w+|contest\w+|replic\w+|repus\w+|añad\w+|murmur\w+|prosigui\w+|continu\w+|dec[ií]a|interrumpi\w+|observ\w+)",
    'it': r"(?:(?:gli|le|mi|ci) )?(?:disse\w*|diss’\w+|diss'\w+|rispos\w+|domand\w+|esclam\w+|grid\w+|chies\w+|replic\w+|soggiuns\w+|aggiuns\w+|mormor\w+|ripres\w+|continu\w+|dicev\w+|interruppe|osserv\w+)",
    'fr': r"(?:(?:lui|me|leur) )?(?:dit|dis-je|dirent|cri[ae]\w*|s['’]écri\w+|répond\w+|demand\w+|repri\w+|répliqu\w+|murmur\w+|ajout\w+|fit|continu\w+|observ\w+|disait|interrompit|exclam\w+)",
}
KEEP, CUT = '\x01', '\x02'  # a full stop that ends nothing; a place where speech starts


def body(raw):
    text = raw.decode('utf-8-sig', 'replace').replace('\r', '')
    text = re.split(r'\*\*\* ?START OF TH.*?\*\*\*', text, maxsplit=1, flags=re.S)[-1]
    return re.split(r'\*\*\* ?END OF TH', text, maxsplit=1)[0]


def tidy(p, lang):
    p = re.sub(r'\[(?:Illustration|Ilustraci|Footnote|Note|Nota|Fu|Transcriber)[^\]]*\]?', ' ', p, flags=re.I)
    p = re.sub(r'[\[{(]\d+[\]})]|\[[A-Z*]\]', '', p)
    p = re.sub(r'[_=~*|+#^]', '', p)
    p = re.sub(r'\s+', ' ', p).strip()
    if lang == 'de':  # German marks: „so“ or »so«, and w i d e letters for emphasis
        p = re.sub(r'(?<!\S)(?:[^\W\d_] ){2,}[^\W\d_](?!\w)', lambda m: m[0].replace(' ', ''), p)
        p = p.replace('“', '”').replace('„', '“').replace('«', '”').replace('»', '“')
    single = r"(^|[\s—-])[‘'](?=[A-Z])"
    if lang == 'en' and '"' not in p and '“' not in p and re.search(single, p):
        p = re.sub(r"(^|[\s—-])[‘'](?=\w)", lambda m: m[1] + '“', p)
        p = re.sub(r"(?<=[.,!?;:—-])[’'](?=\s|$|—|-)", '”', p)
    if '"' in p:
        half = p.split('"')
        p = ''.join(s + ('“' if i % 2 == 0 else '”') for i, s in enumerate(half[:-1])) + half[-1]
    return p.replace('--', '—')


def pieces(raw, lang):
    """[(paragraph number, inside quotation marks?, text)] in reading order."""
    out = []
    for n, para in enumerate(re.split(r'\n\s*\n', body(raw))):
        para = tidy(para, lang)
        if len(para) < 2 or not re.search(r'[a-z]', para):
            continue
        spoken = False
        for part in re.split(f'([{OPEN}{CLOSE}])', para):
            if part and part in OPEN + CLOSE:
                spoken = part in OPEN
                continue
            out += [(n, spoken, s) for s in sentences(part, lang)]
    return out


def sentences(part, lang):
    part = re.sub(rf'\b({ABBR})\. ', lambda m: m[1] + '.' + KEEP, part)
    if lang != 'en':  # Spanish, French and Italian books open speech with a dash
        part = re.sub(r'(^|[.!?…:] ?)\s*[—–-] ?(?=[\w¡¿])', lambda m: m[1] + CUT, part)
    if lang in TAG:
        part = re.sub(rf'([,;!?.…]*)(\s*[—–]\s*|\s+)({TAG[lang]}\b[^,.;:!?—–]{{0,60}})(?:[,.;:—–\s]+(?=\S)|[.:]?\s*$)',
                      lambda m: (m[1] or ',') + CUT + m[3] + '.' + CUT if m[1] or re.search('[—–]', m[2]) else m[0], part)
    for s in re.split(r'(?<=[.!?…])\s+(?=[\w¡¿—-])|' + CUT, part):
        s = re.sub(r'\s*[—–-]+\s*$', '—', s.replace('.' + KEEP, '. ')).lstrip(' —–-,;:').rstrip(' ,;:')
        if re.search(r'\w', s):
            yield s
