"""Fake-device integration tests: no Android connection or SDK is used."""
import contextlib
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import shlex
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'tools'))
import omoda_adb as adb
import omoda_journal as journal

def load(name,file):
    spec=importlib.util.spec_from_file_location(name,ROOT/'tools'/file)
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);return mod
button=load('button','configure-omoda-button.py')
rollback=load('rollback','rollback-omoda.py')

class Device:
    def __init__(self,folder):
        self.folder=folder;self.mutations=[];self.lose_install=False;self.race_install=False;self.fail_setting=False
        self.props={key:'fixture' for key in adb.PROPS}
        self.props.update({'ro.build.version.sdk':'29','ro.product.cpu.abilist':'armeabi-v7a',
                           'ro.product.cpu.abi':'armeabi-v7a','ro.serialno':'fixture-hu'})
        self.apps={0:{'android':b'system','other.profile.app':b'keep'},10:{'android':b'system','existing.app':b'old-data'}}
        self.settings={journal.LIST:'screen.reader/.Service',journal.FLAG:'1'}
    def run(self,cmd,**kwargs):
        assert cmd[:3]==['adb','-s','fixture:5555'],cmd
        args=cmd[3:]
        if args==['get-state']:return 'device'
        if args[0]=='install':
            assert '-r' not in args and args[1:3]==['--user','10']
            events=journal.read(self.folder)
            assert events[-1]['event']=='started' and any(e['event']=='prepared' for e in events)
            payload=Path(args[-1]).read_bytes();pkg=payload.decode().split()[1]
            if self.race_install:
                self.apps[10][pkg]=payload
                raise RuntimeError('INSTALL_FAILED_ALREADY_EXISTS')
            self.apps[10][pkg]=payload;self.mutations.append(('install',pkg))
            if self.lose_install:raise subprocess.TimeoutExpired(cmd,1)
            return 'Success'
        if args[0]=='uninstall':
            assert args[1:3]==['--user','10']
            self.apps[10].pop(args[-1]);self.mutations.append(('uninstall',args[-1]));return 'Success'
        if args[0]=='pull':
            pkg=args[1].split('/')[3];Path(args[2]).write_bytes(self.apps[10][pkg]);return '1 file pulled'
        assert args[0]=='shell',cmd
        args=args[1:]
        if len(args)==1:args=shlex.split(args[0])
        if args[0]=='getprop':return self.props[args[1]]
        if args==['am','get-current-user']:return '10'
        if args==['pm','list','users']:return 'Users:\n UserInfo{0:System:13}\n UserInfo{10:Driver:10}'
        if args[:3]==['pm','list','packages']:
            user=int(args[args.index('--user')+1])
            values=set().union(*(set(v) for v in self.apps.values())) if '-u' in args else set(self.apps[user])
            return '\n'.join('package:'+p for p in sorted(values))
        if args[:2]==['pm','path']:return 'package:/data/app/'+args[-1]+'/base.apk'
        if args[0]=='settings':
            assert args[1:3]==['--user','10'];action=args[3];key=args[5]
            if action=='get':return self.settings.get(key,'null')
            if self.fail_setting and key==journal.FLAG:
                self.fail_setting=False;raise RuntimeError('settings denied')
            self.mutations.append(('setting',key))
            self.settings[key]=args[6] if action=='put' else 'null';return ''
        if args[:2]==['am','force-stop']:
            assert args[2:4]==['--user','10'] and args[-1]==journal.PACKAGE
            self.mutations.append(('stop',args[-1]));return ''
        return 'Status: ok'

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        parent=ROOT/'.test-work';parent.mkdir(exist_ok=True)
        self.folder=Path(tempfile.mkdtemp(dir=parent)).resolve()
        self.device=Device(self.folder)
        self.runpatch=patch.object(adb,'run',self.device.run);self.runpatch.start()
        self.exepatch=patch.object(adb,'executable',side_effect=lambda given,name,fallback:name);self.exepatch.start()
        self.identity=adb.identity('adb','fixture:5555');self.identity['schema_version']=2
        self.snapshot=self.folder/'identity.json';journal.save(self.snapshot,self.identity)
        journal.append(self.folder,'snapshot_saved',vehicle_changed=False)
    def tearDown(self):
        self.runpatch.stop();self.exepatch.stop()
        # Validate containment before recursively removing only generated fixtures.
        assert self.folder.is_relative_to((ROOT/'.test-work').resolve())
        shutil.rmtree(self.folder)
    def call(self,mod,args):
        with patch.object(sys,'argv',['tool',*args]),contextlib.redirect_stdout(io.StringIO()):mod.main()
    def install(self,pkg='new.app',plan=False):
        path=self.folder/(pkg+'.apk');payload=('APK '+pkg).encode();path.write_bytes(payload)
        info={'file':str(path),'package':pkg,'min_sdk':23,'abis':[],'sha256':hashlib.sha256(payload).hexdigest()}
        with patch.object(adb,'apk_info',return_value=info):
            self.call(adb,['install','--snapshot',str(self.snapshot),'--apk',str(path)]+(['--plan'] if plan else []))
    def undo(self,*extra):self.call(rollback,['--snapshot',str(self.snapshot),*extra])
    def configure(self,*extra):self.call(button,['--snapshot',str(self.snapshot),*extra])
    def test_new_only_undo_and_idempotence(self):
        self.install();self.undo('--apply');self.undo('--apply')
        self.assertNotIn('new.app',self.device.apps[10]);self.assertEqual(self.device.apps[10]['existing.app'],b'old-data')
        self.assertEqual(self.device.apps[0]['other.profile.app'],b'keep')
        self.assertEqual(self.device.mutations.count(('uninstall','new.app')),1)
    def test_existing_and_other_profile_apps_are_not_updated(self):
        self.install('existing.app');self.install('other.profile.app');self.assertFalse(self.device.mutations)
    def test_plan_never_changes_device(self):
        self.install(plan=True);self.assertFalse(self.device.mutations)
        self.install();self.device.mutations.clear();self.undo();self.assertFalse(self.device.mutations)
    def test_connection_loss_after_install_is_recoverable(self):
        self.device.lose_install=True
        with self.assertRaises(subprocess.TimeoutExpired):self.install()
        self.undo('--apply');self.assertNotIn('new.app',self.device.apps[10])
    def test_install_race_failure_does_not_claim_others_install(self):
        self.device.race_install=True
        with self.assertRaises(RuntimeError):self.install()
        self.undo('--apply');self.assertIn('new.app',self.device.apps[10])
    def test_changed_apk_is_not_removed(self):
        self.install();self.device.apps[10]['new.app']=b'changed independently'
        with self.assertRaises(RuntimeError):self.undo('--apply')
        self.assertIn('new.app',self.device.apps[10]);self.assertNotIn(('uninstall','new.app'),self.device.mutations)
    def test_wrong_device_stops_before_install(self):
        self.device.props['ro.serialno']='another device'
        with self.assertRaises(ValueError):self.install()
        self.assertFalse(self.device.mutations)
    def test_button_and_apps_restore_with_later_unrelated_service(self):
        self.install(journal.PACKAGE);self.configure()
        self.device.settings[journal.LIST]+=':new.reader/.LaterService'
        self.undo('--apply')
        self.assertEqual(self.device.settings[journal.LIST],'screen.reader/.Service:new.reader/.LaterService')
        self.assertEqual(self.device.settings[journal.FLAG],'1')
        self.assertNotIn(journal.PACKAGE,self.device.apps[10])
    def test_rescue_keeps_apps_and_stops_only_panel(self):
        self.install(journal.PACKAGE);self.configure();self.undo('--rescue','--apply')
        self.assertIn(journal.PACKAGE,self.device.apps[10])
        self.assertEqual(self.device.settings[journal.LIST],'screen.reader/.Service')
        self.assertIn(('stop',journal.PACKAGE),self.device.mutations)
    def test_failed_button_setup_restores_exact_settings(self):
        self.install(journal.PACKAGE);self.device.fail_setting=True
        with self.assertRaises(RuntimeError):self.configure()
        self.assertEqual(self.device.settings,{journal.LIST:'screen.reader/.Service',journal.FLAG:'1'})
        self.assertTrue(any(e.get('restored') is True for e in journal.read(self.folder)))
    def test_rescue_attempts_stop_even_if_settings_restore_fails(self):
        self.install(journal.PACKAGE);self.configure();self.device.fail_setting=True
        with self.assertRaises(RuntimeError):self.undo('--rescue','--apply')
        self.assertIn(('stop',journal.PACKAGE),self.device.mutations)
        self.assertIn(journal.PACKAGE,self.device.apps[10])
    def test_corrupt_journal_prevents_deletion(self):
        self.install()
        with (self.folder/'journal.jsonl').open('a',encoding='utf-8') as f:f.write('{broken')
        with self.assertRaises(ValueError):self.undo('--apply')
        self.assertIn('new.app',self.device.apps[10])
    def test_exact_button_state_can_restore_null_and_zero(self):
        before={journal.LIST:'null',journal.FLAG:'null'}
        after={journal.LIST:journal.SERVICE,journal.FLAG:'1'}
        target,mode=journal.restore_settings(before,after,after)
        self.assertEqual(target,before);self.assertEqual(mode,'exact')

if __name__=='__main__':unittest.main()
