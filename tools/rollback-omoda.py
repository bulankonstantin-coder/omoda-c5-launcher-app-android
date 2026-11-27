"""Plan or undo only changes recorded in this Omoda session.

python rollback-omoda.py --snapshot session/identity.json
python rollback-omoda.py --snapshot session/identity.json --apply
python rollback-omoda.py --snapshot session/identity.json --rescue --apply

The default prints a plan. --rescue restores the button settings and stops only
our panel; it keeps installed apps. --apply actually performs the described undo.
"""
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
import uuid
import omoda_adb as adbtools
import omoda_journal as journal

def candidates(records):
    started={r['step'] for r in records if r['event'] in ('started','committed') and 'step' in r}
    committed={r['step'] for r in records if r['event']=='committed' and 'step' in r}
    untouched={r['step'] for r in records if r['event']=='failed' and not r.get('state_uncertain',True)}-committed
    undone={r['original_step'] for r in records if r['event']=='package_undone'}
    return [r for r in reversed(records) if r['event']=='prepared' and r.get('kind')=='install_new'
        and r.get('before_present') is False and r['step'] in started and r['step'] not in untouched|undone]

def pending_button(records):
    last=max([i for i,r in enumerate(records) if r['event']=='button_undone'] or [-1])
    started={r['step'] for r in records if r['event']=='started'}
    steps=[r for r in records[last+1:] if r['event']=='prepared' and r.get('kind')=='button_settings' and r['step'] in started]
    return (steps[0]['before'],steps[-1]['after']) if steps else None

def verify_package(adb,current,operation,folder):
    package=operation['package'];serial=current['serial'];user=current['user_id']
    if not re.fullmatch(r'[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+',package):raise ValueError('Invalid package in journal.')
    if operation.get('serial')!=serial or operation.get('user_id')!=user:raise ValueError('Journal identity mismatch.')
    if package not in adbtools.packages(adb,serial,user):return 'already_absent'
    paths=adbtools.package_paths(adb,serial,user,package)
    if len(paths)!=1 or not paths[0].startswith('/data/app/'):
        raise ValueError('Current package layout differs from our standalone install; inspect before removal.')
    directory=Path(folder)/'verification'/uuid.uuid4().hex;directory.mkdir(parents=True)
    local=directory/'base.apk'
    adbtools.run([adb,'-s',serial,'pull',paths[0],str(local.resolve())],timeout=180)
    if not local.is_file() or hashlib.sha256(local.read_bytes()).hexdigest()!=operation['sha256']:
        raise ValueError('APK has changed since our installation; no automatic removal.')
    return 'matching_new_package'

def undo_button(adb,current,records,folder,apply,rescue=False):
    serial=current['serial'];user=current['user_id'];saved=pending_button(records)
    if not saved and not rescue:return
    for record in records:
        if record['event']=='prepared' and record.get('kind')=='button_settings':
            if record.get('serial')!=serial or record.get('user_id')!=user:
                raise ValueError('Button journal identity mismatch.')
    def get():return {key:adbtools.get_setting(adb,serial,user,'secure',key) for key in (journal.LIST,journal.FLAG)}
    now=get()
    if saved:target,mode=journal.restore_settings(saved[0],saved[1],now)
    else:
        value=journal.merge_services(now[journal.LIST],False)
        target={journal.LIST:value or 'null',journal.FLAG:now[journal.FLAG] if value else '0'}
        mode='rescue_remove_our_button_only'
    print('Button:',mode)
    if apply:
        step=journal.prepare(folder,'rollback_button',before=now,after=target,user_id=user,serial=serial)
        try:
            journal.append(folder,'started',step=step)
            for key,value in target.items():adbtools.put_setting(adb,serial,user,key,value)
            if get()!=target:raise RuntimeError('Button settings were not restored.')
            journal.append(folder,'button_undone',step=step,after=target,mode=mode)
        except Exception as exc:
            journal.append(folder,'failed',step=step,error=str(exc),state_uncertain=True)
            raise

def stop_panel(adb,current,folder,apply):
    print('Rescue: stop only',journal.PACKAGE)
    if apply:
        step=journal.prepare(folder,'rescue_stop_panel',package=journal.PACKAGE,
            user_id=current['user_id'],serial=current['serial'])
        journal.append(folder,'started',step=step)
        try:
            output=adbtools.run([adb,'-s',current['serial'],'shell','am','force-stop',
                '--user',str(current['user_id']),journal.PACKAGE])
            journal.append(folder,'committed',step=step,result=output)
        except Exception as exc:
            journal.append(folder,'failed',step=step,error=str(exc),state_uncertain=True)
            raise

def main():
    parser=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--snapshot',type=Path,required=True)
    parser.add_argument('--apply',action='store_true')
    parser.add_argument('--rescue',action='store_true')
    parser.add_argument('--adb')
    args=parser.parse_args()
    expected=json.loads(args.snapshot.read_text(encoding='utf-8'))
    adb=adbtools.executable(args.adb,'adb',r'C:\assistant\tools\platform-tools\adb.exe')
    current=adbtools.checked_identity(adb,expected)
    folder=args.snapshot.parent;records=journal.read(folder)
    errors=[]
    try:undo_button(adb,current,records,folder,args.apply,args.rescue)
    except Exception as exc:
        errors.append('Button: '+str(exc));print(errors[-1])
    if args.rescue:
        # Still try to stop our panel if OEM settings restrictions prevented restoration.
        try:stop_panel(adb,current,folder,args.apply)
        except Exception as exc:
            errors.append('Stop panel: '+str(exc));print(errors[-1])
    if not args.rescue:
        for operation in candidates(records):
            package=operation['package']
            try:
                status=verify_package(adb,current,operation,folder)
                print(package+': '+status+(' -> uninstall for user '+str(current['user_id']) if status!='already_absent' else ''))
                if not args.apply:continue
                if status!='already_absent':
                    step=journal.prepare(folder,'rollback_package',original_step=operation['step'],package=package,
                        serial=current['serial'],user_id=current['user_id'])
                    journal.append(folder,'started',step=step)
                    output=adbtools.run([adb,'-s',current['serial'],'uninstall','--user',str(current['user_id']),package],timeout=180)
                    if not re.search(r'^Success\s*$',output,re.M):raise RuntimeError(output)
                    if package in adbtools.packages(adb,current['serial'],current['user_id']):raise RuntimeError('Package is still present.')
                journal.append(folder,'package_undone',original_step=operation['step'],package=package,user_id=current['user_id'],result=status)
            except Exception as exc:
                errors.append(package+': '+str(exc));print(errors[-1])
                if args.apply:journal.append(folder,'rollback_conflict',original_step=operation['step'],package=package,error=str(exc))
    if args.apply:journal.append(folder,'rollback_finished',rescue=args.rescue,complete=not errors,errors=errors)
    else:print('Plan only. No device settings or applications changed. Use --apply to execute.')
    if errors:raise RuntimeError('Some items require inspection; their conflicting state was not removed.')

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    try:main()
    except Exception as exc:
        print('STOP:',exc,file=sys.stderr);sys.exit(1)
