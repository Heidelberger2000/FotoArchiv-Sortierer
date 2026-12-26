"""Deterministic metadata-based planning and cautious file operations."""
from __future__ import annotations
import hashlib
import os
import re
import stat
import tempfile
import unicodedata
import warnings
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageFilter, ImageStat

# Permit e.g. 108 MP headers without permitting unbounded decoded images.
Image.MAX_IMAGE_PIXELS = 150_000_000
DECODE_LIMIT = 20_000_000
EXTENSIONS = {'.jpg','.jpeg','.png','.webp','.tif','.tiff','.bmp','.gif','.heic','.heif','.avif','.dng','.cr2','.cr3','.nef','.nrw','.arw','.raf','.rw2','.orf','.pef','.srw','.raw'}
CRITERIA = {'year':'Jahr', 'month':'Monat', 'day':'Tag', 'camera':'Kamera', 'format':'Dateiformat', 'resolution':'Auflösung', 'quality':'Schärfe (Heuristik)', 'gps':'GPS-Raster (0,1°)', 'duplicate':'Duplikatstatus'}
DEFAULT = {'sources':['inbox'], 'destination':'sorted', 'criteria':['year','month'], 'action':'copy','date_fallback':True,'sharpness_threshold':80.0}

class SortError(Exception): pass

# DSM creates previews and recycle/snapshot directories inside shared folders.
# Block these paths even when explicitly supplied via the API.
DSM_EXCLUDED = {'@eadir', '#recycle', '#snapshot', '@synorecycle', '@tmp', '@synodrive', '@synologydrive', '.snapshot', '.synologydrive', '$recycle.bin', 'system volume information'}
def ignored_name(name):
    return name.startswith('.') or name.casefold() in DSM_EXCLUDED


def clean(value, maxlen=100):
    value = unicodedata.normalize('NFC', str(value)).strip()
    value = re.sub(r'[<>:"/\\|?*\x00-\x1f\x7f]', '_', value).strip(' .')[:maxlen].strip(' .')
    if not value or value in {'.','..'}: value = 'Unbekannt'
    if ignored_name(value): value = 'Foto-'+value
    if value.split('.')[0].upper() in {'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}: value = '_' + value
    while len(value.encode('utf-8')) > 180: value = value[:-1]
    return value

def relative_path(value):
    if not isinstance(value,str) or not value.strip() or '\\' in value or '\x00' in value: raise SortError('Pfad muss relativ zum Foto-Stammverzeichnis sein.')
    p = Path(value.strip())
    if p.is_absolute() or not p.parts or '..' in p.parts: raise SortError('Absolute Pfade, Stammverzeichnis und .. sind nicht erlaubt.')
    if any(ignored_name(part) for part in p.parts): raise SortError('Versteckte oder NAS-interne Verzeichnisse/Dateien sind ausgeschlossen.')
    return p.as_posix()

def located(root, rel, *, exists=False):
    rel = relative_path(rel)
    p = root
    for part in Path(rel).parts:
        p = p / part
        if p.is_symlink(): raise SortError(f'Symbolischer Link nicht erlaubt: {rel}')
    if not p.resolve().is_relative_to(root): raise SortError('Pfad außerhalb des Foto-Stammverzeichnisses.')
    if exists and not p.exists(): raise SortError(f'Pfad fehlt: {rel}')
    return p

def validate_config(root, data):
    if not isinstance(data, dict): raise SortError('Ungültige Konfiguration.')
    src = data.get('sources')
    if not isinstance(src,list) or not 1 <= len(src) <= 32: raise SortError('1 bis 32 Scanordner angeben.')
    sources = [relative_path(s) for s in src]
    dest = relative_path(data.get('destination'))
    paths = [located(root,s,exists=True) for s in sources]
    if any(not p.is_dir() for p in paths): raise SortError('Alle Scanpfade müssen Verzeichnisse sein.')
    out = located(root,dest)
    if out.exists() and not out.is_dir(): raise SortError('Ziel muss ein Verzeichnis sein.')
    for parent in out.parents:
        if parent == root: break
        if parent.exists() and not parent.is_dir(): raise SortError('Übergeordneter Zielpfad ist kein Verzeichnis.')
    for i, p in enumerate(paths):
        for q in paths[i+1:]+[out]:
            if p.is_relative_to(q) or q.is_relative_to(p): raise SortError('Quell- und Zielordner dürfen sich nicht überschneiden; auch Quellen nicht ineinander verschachteln.')
    criteria = data.get('criteria')
    if not isinstance(criteria,list) or not criteria or any(not isinstance(x,str) or x not in CRITERIA for x in criteria) or len(set(criteria)) != len(criteria): raise SortError('Mindestens ein eindeutiges Sortierkriterium wählen.')
    action = data.get('action')
    if action not in ('copy','move'): raise SortError('Ungültige Dateioperation.')
    try: threshold = float(data.get('sharpness_threshold',80))
    except (ValueError,TypeError): raise SortError('Ungültiger Schärfe-Grenzwert.')
    if not 0 <= threshold <= 10000: raise SortError('Schärfe-Grenzwert muss zwischen 0 und 10000 liegen.')
    return {'sources':sources,'destination':dest,'criteria':criteria,'action':action,'date_fallback':data.get('date_fallback',True) is True,'sharpness_threshold':threshold}

def signature(st): return [st.st_dev,st.st_ino,st.st_size,st.st_mtime_ns,st.st_ctime_ns]

def open_regular(path):
    fd = os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK)
    f = os.fdopen(fd,'rb')
    st = os.fstat(f.fileno())
    if not stat.S_ISREG(st.st_mode):
        f.close(); raise SortError('Keine reguläre Datei.')
    return f,st

def sha_file(f):
    h = hashlib.sha256()
    for b in iter(lambda: f.read(1024*1024),b''): h.update(b)
    return h.hexdigest()

def gps_coord(value, direction):
    v = float(value[0])+float(value[1])/60+float(value[2])/3600
    return -v if direction in ('S','W',b'S',b'W') else v

def inspect_file(f,st,ext,cfg):
    meta = {'date':None,'date_source':'Unbekannt','camera':'Unbekannte-Kamera','format':ext.lstrip('.').upper(),'resolution':'Unbekannte-Auflösung','quality':'Nicht-bewertet','gps':'Ohne-GPS','note':None,'sharpness':None}
    try:
        with warnings.catch_warnings():
            warnings.simplefilter('error',Image.DecompressionBombWarning)
            with Image.open(f) as im:
                w,h = im.size
                meta['resolution'] = f'{w}x{h}'
                exif = im.getexif()
                try: exif_sub = exif.get_ifd(34665)
                except Exception: exif_sub = {}
                for raw in (exif_sub.get(36867),exif.get(36867),exif_sub.get(36868),exif.get(306)):
                    if raw:
                        try:
                            meta['date'] = datetime.strptime(str(raw).strip()[:19],'%Y:%m:%d %H:%M:%S').isoformat(); meta['date_source']='EXIF'; break
                        except ValueError: pass
                make,model = str(exif.get(271,'')).strip(),str(exif.get(272,'')).strip()
                if make or model:
                    meta['camera'] = clean(model if make and model.casefold().startswith(make.casefold()) else ' '.join(x for x in (make,model) if x))
                try:
                    g=exif.get_ifd(34853)
                    lat,lon=gps_coord(g[2],g[1]),gps_coord(g[4],g[3])
                    if -90 <= lat <= 90 and -180 <= lon <= 180: meta['gps']=f'Lat_{round(lat,1):+.1f}_Lon_{round(lon,1):+.1f}'
                except (KeyError,ValueError,TypeError,IndexError,ZeroDivisionError): pass
                if 'quality' in cfg['criteria']:
                    if im.format == 'JPEG': im.draft('L',(1024,1024))
                    if im.width * im.height <= DECODE_LIMIT:
                        im.thumbnail((768,768))
                        gray=im.convert('L')
                        if gray.width>4 and gray.height>4:
                            edges=gray.filter(ImageFilter.FIND_EDGES).crop((1,1,gray.width-1,gray.height-1))
                            score=round(ImageStat.Stat(edges).var[0],1)
                            meta['sharpness']=score; meta['quality']='Scharf' if score >= cfg['sharpness_threshold'] else 'Möglicherweise-unscharf'
                    else: meta['note']='Schärfebewertung wegen Dekodierlimit übersprungen.'
    except (Image.DecompressionBombError,Image.DecompressionBombWarning): meta['note']='Bild überschreitet das Sicherheitslimit; nur Dateimetadaten ausgewertet.'
    except Exception as e: meta['note']=f'Bildmetadaten nicht vollständig lesbar ({type(e).__name__}).'
    if meta['date'] is None and cfg['date_fallback']:
        try: meta['date']=datetime.fromtimestamp(st.st_mtime).isoformat(); meta['date_source']='Dateiänderungszeit'
        except (ValueError,OverflowError,OSError): pass
    return meta

def folder_parts(meta, cfg, duplicate):
    date=meta['date'] or ''
    vals={**meta,'year':date[:4] or 'Unbekanntes-Jahr','month':date[5:7] or 'Unbekannter-Monat','day':date[8:10] or 'Unbekannter-Tag','duplicate':'Duplikat' if duplicate else 'Erstes-Exemplar'}
    return [clean(vals[c]) for c in cfg['criteria']]

def enumerate_files(root,cfg,on_error):
    for relative in cfg['sources']:
        start=located(root,relative,exists=True)
        for base,dirs,files in os.walk(start,followlinks=False,onerror=on_error):
            dirs[:]=sorted(d for d in dirs if not ignored_name(d) and not (Path(base)/d).is_symlink())
            for name in sorted(files):
                p=Path(base)/name
                if not ignored_name(name) and p.suffix.lower() in EXTENSIONS:
                    yield p.relative_to(root).as_posix()

def planned_file(root, source, cfg, digest_seen, target_seen):
    p=located(root,source,exists=True)
    with open_regular(p)[0] as f:
        st=os.fstat(f.fileno()); before=signature(st)
        digest=sha_file(f); f.seek(0)
        meta=inspect_file(f,st,p.suffix.lower(),cfg)
        if signature(os.fstat(f.fileno())) != before or signature(p.stat(follow_symlinks=False)) != before: raise SortError('Datei während Scan geändert.')
    duplicate=digest_seen(digest)
    folder=Path(cfg['destination'], *folder_parts(meta,cfg,duplicate))
    name=clean(p.stem,80)+p.suffix.lower()
    # Never overwrite: reserve the proposal and suffix collisions deterministically.
    for i in range(1,100001):
        candidate=(folder/(name if i==1 else f'{clean(p.stem,70)}__{i}{p.suffix.lower()}')).as_posix()
        dest=located(root,candidate)
        if not dest.exists() and not target_seen(candidate): break
    else: raise SortError('Zu viele Namenskollisionen.')
    return {'source':source,'target':candidate,'signature':before,'digest':digest,'size':st.st_size,'meta':meta,'duplicate':duplicate}

def fsync_dir(path):
    fd=os.open(path,os.O_RDONLY|os.O_DIRECTORY|os.O_NOFOLLOW)
    try: os.fsync(fd)
    finally: os.close(fd)

def execute_file(root,entry,action):
    src=located(root,entry['source'],exists=True); dest=located(root,entry['target'])
    if dest.exists(): raise SortError('Ziel inzwischen vorhanden; keine Überschreibung.')
    if not dest.parent.exists():
        # Persist every newly created parent link before a possible source removal.
        for parent in reversed([p for p in dest.parents if p != root and not p.exists()]):
            located(root,parent.relative_to(root).as_posix()); parent.mkdir(exist_ok=True); fsync_dir(parent.parent)
    dest=located(root,entry['target'])
    tmp=None; committed=False
    try:
        f,st=open_regular(src)
        with f:
            if signature(st)!=entry['signature']: raise SortError('Quelle seit Vorschau geändert.')
            h=hashlib.sha256()
            with tempfile.NamedTemporaryFile(prefix='.foto-sort-',suffix='.tmp',dir=dest.parent,delete=False) as t:
                tmp=Path(t.name)
                for block in iter(lambda:f.read(1024*1024),b''):
                    t.write(block); h.update(block)
                t.flush(); os.fchmod(t.fileno(),0o640); os.utime(t.fileno(),ns=(st.st_atime_ns,st.st_mtime_ns)); os.fsync(t.fileno())
            if h.hexdigest()!=entry['digest'] or signature(os.fstat(f.fileno()))!=entry['signature']: raise SortError('Quelle weicht von Vorschau ab.')
            if signature(src.stat(follow_symlinks=False))!=entry['signature']: raise SortError('Quelle wurde ersetzt.')
            # Atomic publication without overwrite, even if the destination just appeared.
            os.link(tmp,dest,follow_symlinks=False); committed=True
            tmp.unlink(); tmp=None; fsync_dir(dest.parent)
            target_file,_=open_regular(dest)
            with target_file:
                if sha_file(target_file)!=entry['digest']: raise SortError('Zielprüfung fehlgeschlagen.')
            if action=='move':
                # Preserve both copies if uncertainty arose. Never delete on a failed verification.
                if signature(src.stat(follow_symlinks=False))!=entry['signature']: raise SortError('Quelle nach Kopieren geändert.')
                src.unlink()
                try: fsync_dir(src.parent)
                except OSError as e: return 'warning',f'Verschoben; Synchronisierung des Quellordners fehlgeschlagen: {e.strerror}'
                return 'done','Verschoben und Zielinhalt verifiziert.'
            return 'done','Kopiert und Zielinhalt verifiziert.'
    except Exception as e:
        if committed: return 'warning',f'Zieldatei angelegt; Vorgang unvollständig, Quelle/Ziel manuell prüfen: {e}'
        raise
    finally:
        if tmp is not None:
            try: tmp.unlink(missing_ok=True)
            except OSError: pass
