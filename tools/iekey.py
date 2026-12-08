"""Extract resources from an Infinity Engine game via chitin.key + BIFF V1.

Usage: python -I iekey.py <game_dir> <out_dir> <ext>[,<ext>...] [--list]
Exts: menu, lua, 2da, ids, bcs, dlg, ... (see TYPES). Override folder wins if present.
"""
import os, struct, sys

TYPES = {0x0001: 'bmp', 0x0002: 'mve', 0x0004: 'wav', 0x03e8: 'bam', 0x03e9: 'wed',
         0x03ea: 'chu', 0x03eb: 'tis', 0x03ec: 'mos', 0x03ed: 'itm', 0x03ee: 'spl',
         0x03ef: 'bcs', 0x03f0: 'ids', 0x03f1: 'cre', 0x03f2: 'are', 0x03f3: 'dlg',
         0x03f4: '2da', 0x03f5: 'gam', 0x03f6: 'sto', 0x03f7: 'wmp', 0x03f8: 'eff',
         0x03f9: 'bs', 0x03fa: 'chr', 0x03fb: 'vvc', 0x03fc: 'vef', 0x03fd: 'pro',
         0x03fe: 'bio', 0x03ff: 'wbm', 0x0400: 'fnt', 0x0402: 'gui', 0x0403: 'sql',
         0x0404: 'pvrz', 0x0405: 'glsl', 0x0406: 'tot', 0x0407: 'toh', 0x0408: 'menu',
         0x0409: 'lua', 0x040a: 'ttf', 0x040b: 'png', 0x044c: 'bah', 0x0802: 'ini',
         0x0803: 'src'}


def load_key(game):
    data = open(os.path.join(game, 'chitin.key'), 'rb').read()
    sig, ver, nbif, nres, obif, ores = struct.unpack_from('<4s4s4I', data, 0)
    assert sig == b'KEY ', sig
    bifs = []
    for i in range(nbif):
        flen, noff, nlen, loc = struct.unpack_from('<IIHH', data, obif + i * 12)
        name = data[noff:noff + nlen].rstrip(b'\0').decode('latin1').replace('\\', os.sep)
        bifs.append(name)
    res = []
    for i in range(nres):
        rr, typ, loc = struct.unpack_from('<8sHI', data, ores + i * 14)
        res.append((rr.rstrip(b'\0').decode('latin1').upper(), typ, loc))
    return bifs, res


_bifcache = {}


def bif_entries(path):
    if path not in _bifcache:
        f = open(path, 'rb')
        sig, ver, nfile, ntile, ofile = struct.unpack('<4s4sIII', f.read(20))
        assert sig == b'BIFF', (path, sig)
        f.seek(ofile)
        raw = f.read(nfile * 16)
        ent = {}
        for i in range(nfile):
            loc, off, size, typ, _ = struct.unpack_from('<IIIHH', raw, i * 16)
            ent[loc & 0x3fff] = (off, size)
        _bifcache[path] = (f, ent)
    return _bifcache[path]


def main():
    game, out, exts = sys.argv[1], sys.argv[2], sys.argv[3].lower().split(',')
    listing = '--list' in sys.argv
    bifs, res = load_key(game)
    os.makedirs(out, exist_ok=True)
    n = 0
    for name, typ, loc in res:
        ext = TYPES.get(typ, '%04x' % typ)
        if ext not in exts:
            continue
        fname = '%s.%s' % (name, ext)
        if listing:
            print(fname, bifs[loc >> 20])
            continue
        ov = os.path.join(game, 'override', fname)
        if os.path.exists(ov):
            blob = open(ov, 'rb').read()
        else:
            f, ent = bif_entries(os.path.join(game, bifs[loc >> 20]))
            off, size = ent[loc & 0x3fff]
            f.seek(off)
            blob = f.read(size)
        open(os.path.join(out, fname), 'wb').write(blob)
        n += 1
    print('extracted', n, 'files to', out)


if __name__ == '__main__':
    main()
