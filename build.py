"""Offline APK build with Android SDK 34 and JDK 17. No Gradle or remote dependencies."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import zipfile

sys.stdout.reconfigure(encoding='utf-8')

ROOT=Path(__file__).resolve().parent

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk',type=Path,default=os.environ.get('ANDROID_HOME') or os.environ.get('ANDROID_SDK_ROOT'))
    parser.add_argument('--jdk',type=Path,default=os.environ.get('JAVA_HOME'))
    parser.add_argument('--out',type=Path,default=ROOT/'dist'/'Omoda-Apps-1.0.0.apk')
    parser.add_argument('--signing-dir',type=Path,default=ROOT.parent/'omoda-apps-signing')
    args=parser.parse_args()
    if args.sdk is None:parser.error('Provide --sdk or set ANDROID_HOME.')
    if args.jdk is None:
        javac=shutil.which('javac')
        if javac:args.jdk=Path(javac).resolve().parent.parent
        else:parser.error('Provide --jdk or set JAVA_HOME to JDK 17.')
    sdk=args.sdk.resolve();jdk=args.jdk.resolve();bt=sdk/'build-tools'/'34.0.0';platform=sdk/'platforms'/'android-34'/'android.jar'
    suffix='.exe' if os.name=='nt' else ''
    def jtool(name):return jdk/'bin'/(name+suffix)
    def atool(name):return bt/(name+suffix)
    for required in (platform,atool('aapt'),atool('zipalign'),jtool('java'),jtool('javac'),jtool('keytool'),bt/'lib'/'d8.jar',bt/'lib'/'apksigner.jar'):
        if not required.is_file():parser.error('Required tool not found: '+str(required))
    build=ROOT/'build';build.mkdir(exist_ok=True)
    # New isolated output directories prevent stale classes from entering a later APK.
    import tempfile
    attempt=Path(tempfile.mkdtemp(prefix='build-',dir=build))
    generated=attempt/'generated';classes=attempt/'classes';dex=attempt/'dex'
    for p in [generated,classes,dex]:p.mkdir()
    env=os.environ.copy();env['JAVA_HOME']=str(jdk)
    java=str(jtool('java'))
    def run(argv):
        p=subprocess.run([str(v) for v in argv],env=env,capture_output=True,text=True,encoding='utf-8',errors='replace')
        if p.returncode:raise RuntimeError(p.stdout+'\n'+p.stderr)
        if p.stdout.strip():print(p.stdout.strip())
        if p.stderr.strip():print(p.stderr.strip())
    resources=attempt/'resources.apk'
    run([atool('aapt'),'package','-f','-m','-J',generated,'-M',ROOT/'AndroidManifest.xml','-S',ROOT/'res','-I',platform,'-F',resources])
    sources=list((ROOT/'src').rglob('*.java'))+list(generated.rglob('*.java'))
    run([jtool('javac'),'-encoding','UTF-8','--release','8','-classpath',platform,'-d',classes,*sources])
    run([java,'-cp',bt/'lib'/'d8.jar','com.android.tools.r8.D8','--min-api','23','--lib',platform,'--output',dex,*classes.rglob('*.class')])
    unsigned=attempt/'unsigned.apk'
    with zipfile.ZipFile(resources) as src,zipfile.ZipFile(unsigned,'w') as dest:
        for info in src.infolist():dest.writestr(info,src.read(info.filename))
        for file in dex.glob('*.dex'):dest.write(file,file.name,compress_type=zipfile.ZIP_DEFLATED)
    aligned=attempt/'aligned.apk';run([atool('zipalign'),'-p','-f','4',unsigned,aligned])
    signing=args.signing_dir.resolve();signing.mkdir(parents=True,exist_ok=True)
    secretfile=signing/'local-signing.json';keystore=signing/'omoda-apps.p12'
    if not secretfile.exists():
        if keystore.exists():raise RuntimeError('Keystore exists but its local password file is missing.')
        secretfile.write_text(json.dumps({'password':secrets.token_urlsafe(32)}),encoding='utf-8')
    env['OMODA_APPS_KEYPASS']=json.loads(secretfile.read_text(encoding='utf-8'))['password']
    if not keystore.exists():
        run([jtool('keytool'),'-genkeypair','-keystore',keystore,'-storetype','PKCS12','-storepass:env','OMODA_APPS_KEYPASS',
             '-keypass:env','OMODA_APPS_KEYPASS','-alias','omoda-apps','-keyalg','RSA','-keysize','3072','-validity','10000',
             '-dname','CN=Omoda Apps Personal Build, OU=Local Development'])
    args.out=args.out.resolve();args.out.parent.mkdir(parents=True,exist_ok=True)
    run([java,'-jar',bt/'lib'/'apksigner.jar','sign','--ks',keystore,'--ks-key-alias','omoda-apps','--ks-pass','env:OMODA_APPS_KEYPASS',
         '--key-pass','env:OMODA_APPS_KEYPASS','--min-sdk-version','23','--out',args.out,aligned])
    run([java,'-jar',bt/'lib'/'apksigner.jar','verify','--verbose','--print-certs',args.out])
    print('APK:',args.out)
    print('SHA256:',hashlib.sha256(args.out.read_bytes()).hexdigest())

if __name__=='__main__':main()
