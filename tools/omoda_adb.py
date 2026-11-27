"""Omoda app preparation and ADB installation. Python standard library only.

Examples (replace SERIAL with the actual head unit, never a previous TV address):
  python omoda_adb.py inspect --serial SERIAL --out session
  python omoda_adb.py install --snapshot session/identity.json --apk app.apk --plan
  python omoda_adb.py install --snapshot session/identity.json --apk app.apk

For TCP/IP use --connect with inspect. USB uses the serial from adb devices -l.
Inspect first, review the identity, then select APKs matching Android and ABI.
This helper installs ordinary apps only; launcher setup is documented separately.
"""
import argparse
import datetime
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
import omoda_journal as journal

PROPS = ['ro.product.manufacturer', 'ro.product.brand', 'ro.product.model',
         'ro.product.device', 'ro.product.name', 'ro.serialno',
         'ro.build.version.release', 'ro.build.version.sdk',
         'ro.product.cpu.abilist', 'ro.product.cpu.abi',
         'ro.build.fingerprint', 'ro.build.characteristics']
SETTINGS = [('global', key) for key in ['enable_freeform_support',
    'force_resizable_activities', 'hidden_api_policy',
    'hidden_api_policy_pre_p_apps', 'hidden_api_policy_p_apps']]
SETTINGS += [('secure', 'enabled_accessibility_services'), ('secure', 'accessibility_enabled')]

def run(command, timeout=60, check=True):
    p = subprocess.run(command, capture_output=True, text=True, encoding='utf-8',
                       errors='replace', timeout=timeout, shell=False)
    result = (p.stdout + p.stderr).strip()
    if check and p.returncode:
        raise RuntimeError(f'Command failed ({p.returncode}): {command[0]}\n{result}')
    return result

def executable(given, name, fallback):
    path = given or shutil.which(name) or (fallback if Path(fallback).is_file() else None)
    if not path:
        raise RuntimeError(f'{name} not found; provide --{name}.')
    return str(Path(path).resolve())

def save(path, value):
    journal.save(path,value)

def identity(adb, serial):
    if not serial or serial.startswith('-') or any(c.isspace() for c in serial):
        raise ValueError('Invalid explicit device serial.')
    base = [adb, '-s', serial]
    if run(base + ['get-state']).strip() != 'device':
        raise RuntimeError('The chosen device is not authorized and online.')
    props = {key: run(base + ['shell', 'getprop', key]) for key in PROPS}
    if not props['ro.build.fingerprint'] or not props['ro.build.version.sdk'].isdigit():
        raise RuntimeError('Incomplete device identity; stopping.')
    active=run(base+['shell','am','get-current-user']).strip()
    if not active.isdigit():raise ValueError('Cannot identify the active Android user.')
    users=sorted(set(int(x) for x in re.findall(r'UserInfo\{(\d+):',run(base+['shell','pm','list','users']))))
    if int(active) not in users:raise ValueError('Cannot identify Android profiles.')
    return {'serial': serial, 'properties': props, 'user_id':int(active), 'user_ids':users}

def checked_identity(adb,expected):
    if expected.get('schema_version')!=2:raise ValueError('Take a new inspect snapshot with this tool version.')
    actual=identity(adb,expected['serial'])
    for key in ('properties','user_id','user_ids'):
        if actual[key]!=expected[key]:raise ValueError(f'Device identity changed: {key}. Inspect the intended head unit again.')
    return actual

def packages(adb,serial,user,include_uninstalled=False):
    command=[adb,'-s',serial,'shell','pm','list','packages','--user',str(user)]
    if include_uninstalled:command.append('-u')
    result=run(command)
    names=set()
    for line in result.splitlines():
        if not re.fullmatch(r'package:[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)*',line):
            raise ValueError('Cannot reliably read installed packages: '+line)
        names.add(line.removeprefix('package:'))
    return names

def known_packages(adb,current):
    known={str(user):sorted(packages(adb,current['serial'],user,True)) for user in current['user_ids']}
    if not any('android' in names for names in known.values()):raise ValueError('Incomplete package inventory.')
    return known

def get_setting(adb,serial,user,namespace,key):
    return run([adb,'-s',serial,'shell','settings','--user',str(user),'get',namespace,key])

def put_setting(adb,serial,user,key,value):
    import shlex
    prefix='settings --user '+str(int(user))
    cmd=prefix+' delete secure '+key if value=='null' else prefix+' put secure '+key+' '+shlex.quote(value)
    return run([adb,'-s',serial,'shell',cmd])

def package_paths(adb,serial,user,package):
    raw=run([adb,'-s',serial,'shell','pm','path','--user',str(user),package])
    paths=[line.removeprefix('package:') for line in raw.splitlines() if line.startswith('package:')]
    if not paths or len(paths)!=len(raw.splitlines()):raise ValueError('Cannot read APK paths for '+package)
    return paths

def apk_info(aapt, path):
    path = path.resolve(strict=True)
    if path.suffix.lower() != '.apk':
        raise ValueError('Use a standalone .apk; split bundles need separate handling.')
    badging = run([aapt, 'dump', 'badging', str(path)])
    package_match = re.search(r"^package: name='([^']+)'", badging, re.M)
    sdk_match = re.search(r"^sdkVersion:'(\d+)'", badging, re.M)
    if not package_match or not sdk_match:
        raise ValueError(f'Cannot determine package and minimum SDK: {path.name}')
    package = package_match[1]
    if not re.fullmatch(r'[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+', package):
        raise ValueError('Unexpected package name.')
    if re.search(r"^package:.*\bsplit='", badging, re.M):
        raise ValueError('Split APK detected; use the complete distribution.')
    manifest = run([aapt, 'dump', 'xmltree', str(path), 'AndroidManifest.xml'])
    if 'android.uid.system' in manifest or package == 'com.omoda.launcher':
        raise ValueError('System-UID/launcher APK needs a separate firmware and signer check.')
    abi_match = re.search(r'^native-code:(.*)$', badging, re.M)
    return {'file': str(path), 'package': package, 'min_sdk': int(sdk_match[1]),
            'abis': re.findall(r"'([^']+)'", abi_match[1]) if abi_match else [],
            'sha256': hashlib.sha256(path.read_bytes()).hexdigest()}

def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = parser.add_subparsers(dest='mode', required=True)
    inspect = sub.add_parser('inspect', help='Read identity and installation-related settings')
    inspect.add_argument('--serial', required=True)
    inspect.add_argument('--connect', action='store_true', help='Connect to this explicit TCP serial')
    inspect.add_argument('--out', type=Path, required=True)
    inspect.add_argument('--adb')
    install = sub.add_parser('install', help='Validate and install ordinary APKs into this inspected device')
    install.add_argument('--snapshot', type=Path, required=True)
    install.add_argument('--apk', type=Path, action='append', required=True)
    install.add_argument('--plan', action='store_true', help='Validate all APKs and identity without installation')
    install.add_argument('--adb')
    install.add_argument('--aapt')
    args = parser.parse_args()
    adb = executable(args.adb, 'adb', r'C:\assistant\tools\platform-tools\adb.exe')
    if args.mode == 'inspect':
        if (args.out/'identity.json').exists():raise ValueError('Snapshot already exists; use a new output directory.')
        if args.connect:
            if not re.fullmatch(r'[A-Za-z0-9.-]+:\d{1,5}', args.serial):
                raise ValueError('--connect requires a specific HOST:PORT.')
            print(run([adb, 'connect', args.serial]))
        data = identity(adb, args.serial)
        data['schema_version']=2
        data['created_at']=journal.now()
        data['known_packages']=known_packages(adb,data)
        base = [adb, '-s', args.serial, 'shell']
        data['settings'] = {f'{ns}.{key}': get_setting(adb,args.serial,data['user_id'],ns,key)
                            for ns, key in SETTINGS}
        args.out.mkdir(parents=True, exist_ok=True)
        if (args.out / 'identity.json').exists():
            raise ValueError('Snapshot already exists; use a new output directory.')
        save(args.out / 'identity.json', data)
        journal.append(args.out,'snapshot_saved',serial=args.serial,user_id=data['user_id'],vehicle_changed=False)
        for filename, command in {
            'packages.txt': ['pm', 'list', 'packages', '-f','--user',str(data['user_id'])],
            'launcher.txt': ['dumpsys', 'package', 'com.omoda.launcher'],
            'storage.txt': ['df', '/data'],
            'home.txt': ['cmd', 'package', 'resolve-activity', '--brief', '--user', str(data['user_id']), '-a',
                         'android.intent.action.MAIN', '-c', 'android.intent.category.HOME'],
        }.items():
            (args.out / filename).write_text(run(base + command, check=False), encoding='utf-8')
        print(json.dumps(data, indent=2, ensure_ascii=False))
        print(f'Saved snapshot: {args.out.resolve()}. Review identity before installing.')
        return
    expected = json.loads(args.snapshot.read_text(encoding='utf-8'))
    serial = expected['serial']
    current = checked_identity(adb,expected)
    user=current['user_id']
    aapt = executable(args.aapt, 'aapt', r'C:\assistant\tools\android-sdk\build-tools\34.0.0\aapt.exe')
    sdk = int(current['properties']['ro.build.version.sdk'])
    abis = set((current['properties']['ro.product.cpu.abilist'] or
                current['properties']['ro.product.cpu.abi']).split(','))
    apps = [apk_info(aapt, path) for path in args.apk]
    if len({app['package'] for app in apps})!=len(apps):raise ValueError('Select only one APK per package.')
    known=known_packages(adb,current)
    existing=set().union(*(set(names) for names in known.values()))
    for app in apps:
        app['action']='skip_existing' if app['package'] in existing else 'install_new'
        if app['action']=='skip_existing':continue
        if app['min_sdk'] > sdk:
            raise ValueError(f"{app['package']} needs SDK {app['min_sdk']}; device has {sdk}.")
        if app['abis'] and not abis.intersection(app['abis']):
            raise ValueError(f"ABI mismatch for {app['package']}: {app['abis']} versus {sorted(abis)}")
    print(json.dumps(apps, indent=2, ensure_ascii=False))
    if args.plan:
        print('Plan validated. No APKs installed; launch behavior still requires device verification.')
        return
    stamp = datetime.datetime.now().strftime('%Y%m%d-%H%M%S-%f')
    log = args.snapshot.parent / f'install-{stamp}.json'
    results = []
    for app in apps:
        record = dict(app)
        results.append(record)
        if app['action']=='skip_existing':
            record['status']='skipped_existing'
            journal.append(args.snapshot.parent,'skipped_existing',package=app['package'],vehicle_changed=False)
            save(log,results)
            print('Kept existing package unchanged:',app['package'])
            continue
        # Stage immutable input before recording a write-ahead operation.
        staged=args.snapshot.parent/'apks'/(app['sha256']+'.apk')
        staged.parent.mkdir(exist_ok=True)
        if not staged.exists():
            import uuid
            temporary=staged.with_name(uuid.uuid4().hex+'.apk')
            shutil.copyfile(app['file'],temporary)
            if hashlib.sha256(temporary.read_bytes()).hexdigest()!=app['sha256']:
                raise ValueError('APK changed since validation; no installation started.')
            temporary.replace(staged)
        if hashlib.sha256(staged.read_bytes()).hexdigest()!=app['sha256']:
            raise ValueError('APK changed since validation; no installation started.')
        if any(app['package'] in names for names in known_packages(adb,current).values()):
            raise ValueError('Package appeared after planning; do not overwrite it.')
        step=journal.prepare(args.snapshot.parent,'install_new',package=app['package'],user_id=user,
            serial=serial,before_present=False,sha256=app['sha256'],source=str(staged.resolve()),
            undo='uninstall only this newly added package for this Android user after checking its APK hash')
        record['step']=step
        save(log, results)
        try:
            journal.append(args.snapshot.parent,'started',step=step)
            result = run([adb, '-s', serial, 'install','--user',str(user),str(staged.resolve())], timeout=300)
            record['result'] = result
            if not re.search(r'^Success\s*$', result, re.M):
                raise RuntimeError(result)
            record['installed_path'] = package_paths(adb,serial,user,app['package'])
            journal.append(args.snapshot.parent,'committed',step=step,package=app['package'],result=result,paths=record['installed_path'])
            for label, category in [('launcher', 'LAUNCHER'), ('tv_launcher', 'LEANBACK_LAUNCHER')]:
                record[label] = run([adb, '-s', serial, 'shell', 'cmd', 'package',
                    'query-activities', '--brief', '-a', 'android.intent.action.MAIN',
                    '-c', f'android.intent.category.{category}', '-p', app['package'],'--user',str(user)], check=False)
            print(f"Installed: {app['package']}; verify its icon and launch on the head unit.")
        except Exception as exc:
            record['error'] = str(exc)
            journal.append(args.snapshot.parent,'failed',step=step,error=str(exc),
                state_uncertain='INSTALL_FAILED_' not in str(exc))
            raise
        finally:
            save(log, results)
    print(f'Installation log: {log.resolve()}')

if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(f'STOP: {exc}', file=sys.stderr)
        sys.exit(1)
