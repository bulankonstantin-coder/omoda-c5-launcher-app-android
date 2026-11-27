"""Durable write-ahead journal and narrowly scoped accessibility restoration."""
import datetime
import json
import os
from pathlib import Path
import re
import uuid

PACKAGE='local.omoda.apps'
SERVICE=PACKAGE+'/'+PACKAGE+'.AppButtonService'
LIST='enabled_accessibility_services'
FLAG='accessibility_enabled'

def now():
    return datetime.datetime.now(datetime.timezone(datetime.timedelta(hours=3))).isoformat(timespec='seconds')

def save(path,value):
    path=Path(path);path.parent.mkdir(parents=True,exist_ok=True)
    temporary=path.with_name(path.name+'.'+uuid.uuid4().hex+'.tmp')
    with temporary.open('x',encoding='utf-8',newline='\n') as f:
        json.dump(value,f,indent=2,ensure_ascii=False);f.write('\n');f.flush();os.fsync(f.fileno())
    os.replace(temporary,path)

def append(folder,event,**data):
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    record={'schema':1,'time':now(),'event':event,**data}
    with (folder/'journal.jsonl').open('a',encoding='utf-8',newline='\n') as f:
        f.write(json.dumps(record,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
    with (folder/'journal.txt').open('a',encoding='utf-8',newline='\n') as f:
        f.write(record['time']+' '+event+' '+json.dumps(data,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
    return record

def prepare(folder,kind,**data):
    step=uuid.uuid4().hex
    append(folder,'prepared',step=step,kind=kind,**data)
    return step

def read(folder):
    path=Path(folder)/'journal.jsonl'
    if not path.is_file():raise ValueError('Session journal is missing; automatic rollback is unavailable.')
    result=[]
    for number,line in enumerate(path.read_text(encoding='utf-8').splitlines(),1):
        if not line.strip():continue
        try:result.append(json.loads(line))
        except json.JSONDecodeError as e:
            raise ValueError(f'Journal line {number} is damaged. Preserve it for recovery; no automatic deletion.') from e
    return result

def normalized(value):
    package,cls=value.split('/',1)
    return package+'/'+(package+cls if cls.startswith('.') else cls)

def entries(raw):
    result=[] if raw in ('','null') else raw.split(':')
    if any(not re.fullmatch(r'[A-Za-z0-9_.$]+/[A-Za-z0-9_.$]+',item) for item in result):
        raise ValueError('Unexpected accessibility setting; no changes made.')
    return result

def merge_services(raw,enable):
    result=[item for item in entries(raw) if normalized(item)!=SERVICE]
    if enable:result.append(SERVICE)
    return ':'.join(result)

def restore_settings(before,expected,current):
    for state in (before,expected,current):
        entries(state[LIST])
        if state[FLAG] not in ('0','1','null'):raise ValueError('Unexpected accessibility flag.')
    if current==before:return dict(before),'already_restored'
    if current==expected:return dict(before),'exact'
    # Keep unrelated changes made after setup. Restore only our service membership.
    was_enabled=any(normalized(item)==SERVICE for item in entries(before[LIST]))
    merged=merge_services(current[LIST],was_enabled)
    target={LIST:merged or 'null',FLAG:current[FLAG]}
    if not merged:target[FLAG]=before[FLAG]
    elif was_enabled and before[FLAG]=='1':target[FLAG]='1'
    return target,'preserve_other_changes'
