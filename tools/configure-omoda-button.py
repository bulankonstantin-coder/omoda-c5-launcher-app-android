"""Enable/disable only the custom Omoda Apps floating button on an inspected device.

python configure-omoda-button.py --snapshot SESSION/identity.json
python configure-omoda-button.py --snapshot SESSION/identity.json --disable

Requires omoda_adb.py and omoda_journal.py beside this file.
Run after installing Omoda-Apps-1.0.0.apk.
"""
import argparse
import datetime
import json
from pathlib import Path
import sys
import omoda_adb as adbtools
import omoda_journal as journal

PACKAGE='local.omoda.apps'
SERVICE=PACKAGE+'/'+PACKAGE+'.AppButtonService'

def normalized(value):
    return journal.normalized(value)

def merge_services(raw,enable):
    return journal.merge_services(raw,enable)

def main():
    parser=argparse.ArgumentParser(description=__doc__,formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument('--snapshot',type=Path,required=True)
    parser.add_argument('--adb')
    parser.add_argument('--disable',action='store_true')
    args=parser.parse_args()
    adb=adbtools.executable(args.adb,'adb',r'C:\assistant\tools\platform-tools\adb.exe')
    snapshot=json.loads(args.snapshot.read_text(encoding='utf-8'))
    serial=snapshot['serial'];current=adbtools.checked_identity(adb,snapshot)
    user=current['user_id']
    base=[adb,'-s',serial,'shell']
    if PACKAGE not in adbtools.packages(adb,serial,user):
        raise ValueError('Install Omoda Apps first.')
    def get(key):return adbtools.get_setting(adb,serial,user,'secure',key)
    def put(key,value):
        return adbtools.put_setting(adb,serial,user,key,value)
    listkey='enabled_accessibility_services';flagkey='accessibility_enabled'
    before={listkey:get(listkey),flagkey:get(flagkey)}
    if before[flagkey] not in ('null','0','1'):raise ValueError('Cannot read accessibility state.')
    target=merge_services(before[listkey],not args.disable)
    backup=args.snapshot.parent/('button-before-'+datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')+'.json')
    adbtools.save(backup,{'serial':serial,'settings':before})
    desired='1' if target else '0'
    after_expected={listkey:target or 'null',flagkey:desired}
    step=journal.prepare(args.snapshot.parent,'button_settings',serial=serial,user_id=user,before=before,
        after=after_expected,undo='restore these values exactly, or preserve unrelated later service changes')
    try:
        journal.append(args.snapshot.parent,'started',step=step)
        put(listkey,target if target else 'null')
        # Do not disable accessibility while any other service is configured.
        put(flagkey,desired)
        after={listkey:get(listkey),flagkey:get(flagkey)}
        actual='' if after[listkey]=='null' else after[listkey]
        if actual!=target or after[flagkey]!=desired:
            raise RuntimeError('Head unit did not accept the accessibility settings.')
        journal.append(args.snapshot.parent,'committed',step=step,after=after)
    except Exception as exc:
        restored=False
        try:
            for key,value in before.items():put(key,value)
            restored=all(get(key)==value for key,value in before.items())
        except Exception as restore_error:
            print('Automatic restoration could not be verified:',restore_error,file=sys.stderr)
        journal.append(args.snapshot.parent,'failed',step=step,error=str(exc),restored=restored,state_uncertain=not restored)
        raise
    print('Button configuration:', 'disabled' if args.disable else 'enabled')
    print('Previous settings saved to:',backup.resolve())
    if not args.disable:
        journal.append(args.snapshot.parent,'panel_open_requested',package=PACKAGE,user_id=user)
        print(adbtools.run(base+['am','start','--user',str(user),'-W','-n',PACKAGE+'/.MainActivity']))
        print('Check the floating button and the vehicle camera on the parked head unit.')

if __name__=='__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    try:main()
    except Exception as exc:
        print('STOP:',exc,file=sys.stderr)
        sys.exit(1)
