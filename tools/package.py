"""Build the mod and zip it for another PC.

Usage: python -I tools/package.py [build.py options]
Output: dist/pstcoop-<version>.zip, which unzips to a 'pstcoop' folder:
    pstcoop/install.bat, uninstall.bat, README.txt, files/UI.menu, files/M_COOP.lua
"""
import os, re, subprocess, sys, zipfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def main():
    build_dir = os.path.join(HERE, 'build')
    subprocess.check_call([sys.executable, '-I', os.path.join(HERE, 'tools', 'build.py'),
                           '--out', build_dir] + sys.argv[1:])
    # regenerate the exe patch list the installer applies (also refreshes TormentCoop.exe)
    subprocess.check_call([sys.executable, '-I', os.path.join(HERE, 'tools', 'patchexe.py'),
                           os.path.dirname(HERE), '--emit', os.path.join(HERE, 'package', 'exepatch.txt')])
    lua = open(os.path.join(HERE, 'lua', 'M_COOP.lua'), encoding='utf-8-sig').read()
    version = re.search(r'coopVersion\s*=\s*"([^"]+)"', lua).group(1)

    os.makedirs(os.path.join(HERE, 'dist'), exist_ok=True)
    out = os.path.join(HERE, 'dist', 'pstcoop-%s.zip' % version)
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for name in ('install.bat', 'uninstall.bat', 'Play Co-op.bat', 'README.txt',
                     'apply_exe_patch.ps1', 'exepatch.txt'):
            text = open(os.path.join(HERE, 'package', name), encoding='utf-8-sig').read()
            text = text.replace('\r\n', '\n').replace('\n', '\r\n')  # .bat files need CRLF
            z.writestr('pstcoop/' + name, text.encode('ascii'))
        for name in sorted(os.listdir(build_dir)):
            z.write(os.path.join(build_dir, name), 'pstcoop/files/' + name)
    print('wrote', out, '(%d KB)' % (os.path.getsize(out) // 1024))


if __name__ == '__main__':
    main()
