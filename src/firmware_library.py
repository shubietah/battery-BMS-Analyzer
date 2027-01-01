"""Private offline image store and public reference index. No hardware or executables invoked."""
import hashlib
import json
import os
import sqlite3
import sys
import io
import urllib.request
import zipfile
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(sys._MEIPASS) if getattr(sys, 'frozen', False) else Path(__file__).resolve().parents[1]
CATALOG = json.loads((ROOT/'data'/'firmware_sources.json').read_text(encoding='utf8'))


def known_files(manifest=ROOT/'firmware'/'dyson'/'manifest.json'):
    """Files recognised by SHA-256 but never shipped (Dyson stock reads and images), from the Dyson manifest."""
    try:
        data=json.loads(Path(manifest).read_text(encoding='utf8'))
    except (OSError,ValueError):
        return []
    out=[]
    for e in data.get('stock_eeprom',()):
        full='full device read' in e.get('model','')
        out.append({'kind':'Donor' if full else 'Data flash / EEPROM','model':'Dyson '+e['model']+' (PCB '+e['pcb']+')',
                    'chip':'PIC16LF1847','version':e.get('tag',''),'name':e['name'],'sha256':e['sha256'],
                    'note':('Program memory is protected, so this is not firmware. ' if full else 'Known-good stock read. Use only for the same PCB. ')
                    +'Dyson data: never bundled.'})
    for e in data.get('other_images',()):
        out.append({'kind':'Controller image','model':'Dyson V10 (SAMD20)','chip':e.get('chip','ATSAMD20'),'version':'stock',
                    'name':e['name'],'sha256':e['sha256'],'note':e.get('note','')+' Dyson code: never bundled.'})
    return [x for x in out if len(x['sha256'])==64]


KNOWN = known_files()
LISTENERS = []   # callbacks(data, info) after a file is added (global-library contribution queue)
CAP = 32 * 1024 * 1024
FIELDS = ('model','chip','board','chemistry','series','version')
LABELS = ('Battery part / model','Controller','PCB revision','Chemistry','Series count','Firmware version')
KINDS = ('Original backup','Donor','Controller image','Community image','OEM package','Data flash / EEPROM')
OUTCOMES = ('Pending','Stopped','Failed','Successful','Verified on this unit')
EXTENSIONS = ('.elf','.bin','.rom','.hex','.mot','.srec','.s19','.s28','.s37','.sxx','.df','.dfi','.senc','.fs','.eep','.gg','.csv','.bqfs','.dffs','.zip','.exe')


def now():
    return datetime.now(timezone.utc).isoformat(timespec='seconds')


def digest(data):
    return hashlib.sha256(data).hexdigest()


def read(path):
    path=Path(path)
    if not path.is_file():
        raise ValueError('Choose a regular file.')
    with path.open('rb') as file:
        data=file.read(CAP+1)
    if not 0<len(data)<=CAP:
        raise ValueError('Expected a nonempty file up to 32 MiB.')
    return data


def validate_records(data, intel):
    end=False
    count=0
    for n,line in enumerate(data.decode('ascii').splitlines(),1):
        line=line.strip()
        if not line:
            continue
        try:
            if end or len(line)>525:
                raise ValueError
            if intel:
                b=bytes.fromhex(line[1:])
                if (line[0]!=':' or len(b)<5 or len(b)!=b[0]+5 or sum(b)%256 or b[3]>5
                        or (b[3] and (b[0]!=(0,0,2,4,2,4)[b[3]] or b[1:3]!=bytes(2)))):
                    raise ValueError
                count+=b[0] if b[3]==0 else 0
                end=b[3]==1
            else:
                b=bytes.fromhex(line[2:])
                addr={'0':2,'1':2,'2':3,'3':4,'5':2,'6':3,'7':4,'8':3,'9':2}[line[1]]
                if (line[0]!='S' or len(b)<addr+2 or len(b)!=b[0]+1 or sum(b)%256!=255
                        or (line[1] in '56789' and len(b)!=addr+2)):
                    raise ValueError
                count+=len(b)-addr-2 if line[1] in '123' else 0
                end=line[1] in '789'
        except (ValueError,KeyError,IndexError):
            raise ValueError(f'Invalid record or checksum at line {n}') from None
    if not end or not count:
        raise ValueError('Missing payload or end record.')
    return ('Intel HEX' if intel else 'S-record')+f' • record checksums OK • {count} data bytes'


def inspect(name,data):
    ext=Path(name).suffix.lower()
    if ext not in EXTENSIONS or not 0<len(data)<=CAP:
        raise ValueError('Unsupported extension or size.')
    if ext in ('.hex','.mot','.srec','.s19','.s28','.s37','.sxx'):
        return validate_records(data,ext=='.hex')
    if ext == '.elf':
        if len(data) < 52 or data[:4] != b'\x7fELF' or data[4:7] != bytes((1,1,1)) or int.from_bytes(data[18:20], 'little') != 40:
            raise ValueError('Expected a 32-bit little-endian ARM ELF image.')
        return 'ARM ELF • header checked, not executed; board compatibility unknown'
    if ext in ('.zip','.exe'):
        if not data.startswith(b'PK\x03\x04' if ext=='.zip' else b'MZ'):
            raise ValueError('Unexpected package header.')
        return 'Package • header only • never executed'
    if data.count(data[:1])==len(data):
        return 'Warning • uniform bytes • suspect read'
    return 'Opaque data • hash only'


def identify(sha):
    return [x for x in CATALOG if x.get('sha256')==sha]


def recognise(sha):
    """Known files that are never bundled (stock vendor images): metadata only."""
    return [x for x in KNOWN if x.get('sha256')==sha]


def suggest(name,data):
    """Import defaults from a published source or a known file. Empty when the file is unknown."""
    sha=digest(data)
    hit=identify(sha)
    if hit:
        return dict({k:hit[0][k] for k in ('model','chip','version')},kind='Community image',source=hit[0]['url'])
    hit=recognise(sha)
    if hit:
        return dict({k:hit[0][k] for k in ('kind','model','chip','version')},source='Known file • '+hit[0]['name'])
    ext=Path(name).suffix.lower()
    if ext in ('.zip','.exe'):
        return {'kind':'OEM package'}
    if ext in ('.df','.dfi','.eep','.gg','.csv','.dffs'):
        return {'kind':'Data flash / EEPROM'}
    return {}


def oem_matches(*texts):
    """Catalog updaters whose published pack list names one of these strings (FRU or ASM part numbers)."""
    text=' '.join(str(t or '') for t in texts).upper()
    out=[]
    for row in CATALOG:
        hits=[f for f in row.get('frus',()) if f in text]
        if hits:
            out.append((row,hits[0]))
    return out


def assess(record,target):
    """Exact declared metadata only. Missing fields never produce an exact match."""
    missing=[]
    mismatch=[]
    for field,label in zip(FIELDS,LABELS):
        a,b=(str(r.get(field,'')).strip().casefold() for r in (record,target))
        if any(v in ('','unknown','?','-','—','n/a','unspecified','check fru','confirm board') for v in (a,b)):
            missing.append(label)
        elif a!=b:
            mismatch.append(label)
    if mismatch:
        return 'Conflict • '+', '.join(mismatch)
    if missing:
        return 'Incomplete • '+', '.join(missing)
    return 'Metadata agrees • independent OEM verification required'


def compare(a,b):
    size=min(len(a),len(b))
    diff=abs(len(a)-len(b))
    first=None
    for i in range(0,size,65536):
        x,y=a[i:i+65536],b[i:i+65536]
        if x!=y:
            for idx,(u,v) in enumerate(zip(x,y)):
                if u!=v:
                    diff+=1
                    if first is None:
                        first=i+idx
    return 'Identical bytes' if not diff else f'{diff:,} differing bytes including length • first offset 0x{(size if first is None else first):X}'


def location():
    base=Path(os.getenv('LOCALAPPDATA') or Path.home()/'AppData'/'Local') if os.name=='nt' else Path(os.getenv('XDG_DATA_HOME') or Path.home()/'.local'/'share')
    return base/'Shubietah-BMS'/'firmware.sqlite3'


def download_source(item):
    """Download a pinned public firmware asset and verify publisher size/hash when available."""
    from urllib.parse import urlsplit
    url=item.get('download_url')
    if not url:
        raise ValueError('This publisher entry requires its official download page. Complete any vendor sign-in or terms, then import the downloaded file.')
    allowed={'github.com','raw.githubusercontent.com'}
    parsed=urlsplit(url)
    if parsed.scheme!='https' or parsed.hostname not in allowed:
        raise ValueError('Download blocked: source is not an approved HTTPS publisher URL.')
    expected_size=item.get('size')
    if not isinstance(expected_size,int) or not 0 < expected_size <= CAP:
        raise ValueError('No safe expected file size is recorded for this source.')
    request=urllib.request.Request(url,headers={'User-Agent':'Shubietah-BMS-Firmware-Library/1.0','Accept':'application/octet-stream'})
    with urllib.request.urlopen(request,timeout=30) as response:
        final=urlsplit(response.geturl())
        if final.scheme!='https' or final.hostname not in allowed | {'objects.githubusercontent.com','release-assets.githubusercontent.com'}:
            raise ValueError('Download blocked after redirect to an untrusted host.')
        payload=response.read(expected_size+1)
    if len(payload)!=expected_size:
        raise ValueError(f'Publisher size mismatch: expected {expected_size:,} bytes, received {len(payload):,}.')
    expected=(item.get('sha256') or '').strip().lower()
    if expected and digest(payload)!=expected:
        raise ValueError('Publisher SHA-256 mismatch. No local record was created.')
    return payload, bool(expected)



def download_starter():
    """Reconstruct the four allowed payloads from pinned upstream sources in memory."""
    out=io.BytesIO()
    with zipfile.ZipFile(out,'w') as z:
        for item in CATALOG:
            if not item.get('file','').startswith('VESC_'):
                continue
            prefix='https://github.com/vedderb/vesc_bms_fw/blob/'
            if not item['url'].startswith(prefix):
                raise ValueError('Unknown upstream')
            url='https://raw.githubusercontent.com/vedderb/vesc_bms_fw/'+item['url'][len(prefix):]
            with urllib.request.urlopen(url,timeout=15) as response:
                payload=response.read(item['size']+1)
            if len(payload)!=item['size'] or digest(payload)!=item['sha256']:
                raise ValueError('Unexpected upstream content. Use the offline ZIP.')
            z.writestr(item['file'],payload)
    out.seek(0)
    return out


class Library:
    def __init__(self,path=None):
        self.path=Path(path or location())
        self.path.parent.mkdir(mode=0o700,parents=True,exist_ok=True)
        self.db=sqlite3.connect(self.path)
        if os.name!='nt':
            self.path.chmod(0o600)
        self.db.executescript("""
            CREATE TABLE IF NOT EXISTS images(sha TEXT PRIMARY KEY, data BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS records(id INTEGER PRIMARY KEY, sha TEXT NOT NULL, info TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, record INTEGER, stamp TEXT, outcome TEXT, note TEXT);
        """)

    def rows(self):
        return [dict(json.loads(info),id=i,sha256=sha) for i,sha,info in
                self.db.execute('SELECT id,sha,info FROM records ORDER BY id DESC')]

    def _add(self,name,data,meta,twice=False):
        info={k:str(meta.get(k,'')).strip() for k in (*FIELDS,'kind','source')}
        if info['kind'] not in KINDS or not info['model'] or not info['source']:
            raise ValueError('Choose a category and enter the battery part or model and source / job.')
        if info['series'] and (not info['series'].isascii() or not info['series'].isdigit() or not 1<=int(info['series'])<=999):
            raise ValueError('Use a positive series count or leave it blank.')
        sha=digest(data)
        known=identify(sha)
        if known and info['kind']!='Community image':
            raise ValueError('Recognized community firmware. Use Community image to preserve its provenance.')
        info.update(file=Path(name).name,size=len(data),stamp=now(),checks=inspect(name,data),paired=twice, publisher_sha256_verified=bool(meta.get('publisher_sha256_verified',False)))
        if Path(name).suffix.lower() in ('.zip','.exe') and info['kind']!='OEM package':
            raise ValueError('Select OEM package for an archive or installer.')
        self.db.execute('INSERT OR IGNORE INTO images VALUES (?,?)',(sha,data))
        if self.fetch(sha)!=data:
            raise ValueError('Stored data differs.')
        rowid=self.db.execute('INSERT INTO records(sha,info) VALUES (?,?)',(sha,json.dumps(info))).lastrowid
        for listener in list(LISTENERS):
            try:
                listener(data,dict(info))   # never lets a cloud problem undo a local save
            except Exception:
                pass
        return rowid

    def add_data(self,name,data,meta,twice=False):
        """Save bytes captured by the app (EEPROM read, recovery vote) without a temporary file."""
        if not 0<len(data)<=CAP:
            raise ValueError('Expected nonempty data up to 32 MiB.')
        with self.db:
            return self._add(name,bytes(data),meta,twice)

    def import_folder(self,folder,limit=200):
        """Add every recognised file in one folder (no subfolders). Unknown files are listed, never guessed."""
        folder=Path(folder)
        if not folder.is_dir():
            raise ValueError('Choose a folder.')
        present={r['sha256'] for r in self.rows()}
        added,known,unknown=0,0,[]
        files=sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in EXTENSIONS)
        if len(files)>limit:
            raise ValueError(f'More than {limit} candidate files. Choose a smaller folder.')
        for path in files:
            try:
                data=read(path)
            except ValueError:
                unknown.append(path.name)
                continue
            meta=suggest(path.name,data)
            if 'model' not in meta:
                unknown.append(path.name)
                continue
            if digest(data) in present:
                known+=1
                continue
            try:
                with self.db:
                    self._add(path.name,data,meta)
            except ValueError as exc:
                unknown.append(f'{path.name} ({exc})')
                continue
            present.add(digest(data))
            added+=1
        return added,known,unknown

    def add(self,path,meta,second=None,expected='',observed=''):
        data=read(path)
        if observed and observed!=digest(data):
            raise ValueError('Source changed. Reopen the file.')
        if expected.strip() and expected.strip().lower()!=digest(data):
            raise ValueError('SHA-256 mismatch. No record added.')
        if second and (os.path.samefile(path,second) or data!=read(second)):
            raise ValueError('Choose two separate matching reads. No record added.')
        with self.db:
            return self._add(path,data,meta,bool(second))

    def starter(self,path):
        # Only fixed payload names with known sizes and digests. Never extract paths.
        items=[item for item in CATALOG if item.get('file','').startswith('VESC_')]
        if not isinstance(path,io.BytesIO) and Path(path).stat().st_size>2000000:
            raise ValueError('Unexpected starter archive size.')
        added=0
        with self.db,zipfile.ZipFile(path) as z:
            names=z.namelist()
            present={r['sha256'] for r in self.rows()}
            for item in items:
                name=item['file']
                if names.count(name)!=1 or z.getinfo(name).file_size!=item['size']:
                    raise ValueError('Starter archive missing or wrong size • '+name)
                data=z.read(name)
                if digest(data)!=item['sha256']:
                    raise ValueError('Starter digest mismatch • '+name)
                if item['sha256'] not in present:
                    self._add(name,data,dict(item,source=item['url']))
                    added+=1
        return added

    def fetch(self,sha):
        row=self.db.execute('SELECT data FROM images WHERE sha=?',(sha,)).fetchone()
        if not row or digest(row[0])!=sha:
            raise ValueError('Missing or damaged local copy. Retrieve an independent backup.')
        return row[0]

    def export(self,sha,path):
        data=self.fetch(sha)
        with Path(path).open('xb') as f:
            f.write(data)

    def log(self,i,outcome,note):
        if outcome not in OUTCOMES or not note.strip():
            raise ValueError('Select a result and enter observations.')
        with self.db:
            if not self.db.execute('SELECT 1 FROM records WHERE id=?',(i,)).fetchone():
                raise ValueError('Unknown record')
            self.db.execute('INSERT INTO events(record,stamp,outcome,note) VALUES(?,?,?,?)',(i,now(),outcome,note.strip()))

    def history(self,i):
        return list(self.db.execute('SELECT stamp,outcome,note FROM events WHERE record=? ORDER BY id DESC',(i,)))

    def backup(self,path):
        with Path(path).open('xb'):
            pass
        if os.name!='nt':
            Path(path).chmod(0o600)
        dest=sqlite3.connect(path)
        try:
            self.db.backup(dest)
        finally:
            dest.close()
