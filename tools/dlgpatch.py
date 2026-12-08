"""Retarget PST:EE dialogue scripts from the Nameless One in party slot 1 to whoever
is actually talking, so a second Nameless One gets his own stat checks, XP and
stat changes.

In every DLG's state triggers, transition triggers and actions, the object
`Protagonist` (always the host's Nameless One in co-op) becomes `LastTalkedToBy`
(the party member talking to this NPC). Text inside quotes is left alone. In single
player the talker is always the Nameless One, so behaviour there does not change.

Dialogues that belong to a "use" spot or a door in an area (DDBIRDS, DFORGE, ...)
are left alone: those objects don't track who is talking, so LastTalkedToBy found
nobody there and e.g. GiveItemCreate("DwfMug2",LastTalkedToBy) lost the filled Frost-Ale
Mug. They keep Protagonist (player 1's Nameless One), as in the original game.

Also fixes a base-game bug: Dak'kon's dialogue gives the Sixth, Seventh and Eighth
Circles of Zerthimon twice in one reply (two identical GiveItemCreate actions), so the
second copy is dropped.

Writes only the changed DLGs to <out dir>; the game's own files are not modified.

Usage: python -I tools/dlgpatch.py <game dir> <out dir> [--report]
"""
import collections, os, re, struct, sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import iekey  # noqa: E402

TOKEN = re.compile(r'(?<![A-Za-z0-9_])Protagonist(?![A-Za-z0-9_])')
DUP_CIRCLE = re.compile(r'GiveItemCreate\("Circle\d\d"', re.I)
FUNC = re.compile(r'([A-Za-z_]\w*)\(\s*Protagonist\b')


def retarget(script):
    """Replace the Protagonist object outside quoted strings. Returns (text, count)."""
    parts = script.split('"')
    n = 0
    for i in range(0, len(parts), 2):          # even parts are outside quotes
        parts[i], k = TOKEN.subn('LastTalkedToBy', parts[i])
        n += k
    return '"'.join(parts), n


def drop_duplicate_circles(script):
    """Drop a repeated identical GiveItemCreate("CircleNN",...) line. Returns (text, count)."""
    lines = re.split(r'(\r?\n)', script)
    seen, out, n = set(), [], 0
    for i in range(0, len(lines), 2):
        line, sep = lines[i], (lines[i + 1] if i + 1 < len(lines) else '')
        key = line.strip()
        if DUP_CIRCLE.match(key):
            if key in seen:
                n += 1
                continue
            seen.add(key)
        out.append(line + sep)
    return ''.join(out), n


def object_dialogs(game, bifs, res):
    """Names of DLGs used by area info points (dialog resref at +0xbc of each 0xc4-byte
    region) or doors (+0xb8 of each 0xc8-byte door) and by no creature."""
    def read(loc):
        f, ent = iekey.bif_entries(os.path.join(game, bifs[loc >> 20]))
        off, size = ent[loc & 0x3fff]
        f.seek(off)
        return f.read(size)

    def ref(d, o):
        return d[o:o + 8].split(b'\0')[0].decode('latin1').upper()

    objs, creatures = set(), set()
    for name, typ, loc in res:
        t = iekey.TYPES.get(typ)
        if t == 'are':
            d = read(loc)
            rc, ro = struct.unpack_from('<HI', d, 0x5a)
            ao, ac = struct.unpack_from('<IH', d, 0x54)
            objs.update(ref(d, ro + i * 0xc4 + 0xbc) for i in range(rc))
            do_, dn = struct.unpack_from('<II', d, 0xa8)
            objs.update(ref(d, do_ + i * 0xc8 + 0xb8) for i in range(dn))
            creatures.update(ref(d, ao + i * 0x110 + 0x48) for i in range(ac))
        elif t == 'cre':
            creatures.add(ref(read(loc), 0x2cc))
    return (objs - creatures - {''}) | SCRIPT_STARTED


# Conversations a cutscene starts with Dialogue(Player1) (1203CUT1/2: the three
# incarnations in the Fortress). The NPC opens the talk, so its LastTalkedToBy may point
# at nobody; the INT > 16 question in DINCAR3 that sets Absorb_Real_Incarnation (the
# Bronze Sphere's condition) was then never offered. The script picks Player1 anyway,
# so these keep Protagonist.
SCRIPT_STARTED = {'DINCAR1', 'DINCAR2', 'DINCAR3'}


def patch_dlg(data, stats, retarget_on=True):
    """Return patched DLG bytes, or None if nothing changed."""
    if data[:8] != b'DLG V1.0':
        raise ValueError('not a DLG V1.0')
    # header after signature: nStates, oStates, nTrans, oTrans, oStTrig, nStTrig,
    # oTrTrig, nTrTrig, oActions, nActions, flags
    hdr = struct.unpack_from('<11I', data, 8)
    tables = [(hdr[4], hdr[5]), (hdr[6], hdr[7]), (hdr[8], hdr[9])]
    out = bytearray(data)
    changed = 0
    for t, (off_tab, count) in enumerate(tables):
        for i in range(count):
            eo = off_tab + i * 8
            so, sl = struct.unpack_from('<II', data, eo)
            text = data[so:so + sl].decode('latin1')
            for f in FUNC.findall(text):
                stats[f] += 1
            new, n = retarget(text) if retarget_on else (text, 0)
            if t == 2:
                new, d = drop_duplicate_circles(new)
                stats['dropped duplicate Circle'] += d
                n += d
            if n:
                changed += n
                blob = new.encode('latin1')
                struct.pack_into('<II', out, eo, len(out), len(blob))
                out += blob
    return bytes(out) if changed else None, changed


def main():
    game, out_dir = sys.argv[1], sys.argv[2]
    report = '--report' in sys.argv
    bifs, res = iekey.load_key(game)
    os.makedirs(out_dir, exist_ok=True)
    stats = collections.Counter()
    files = refs = 0
    skip = object_dialogs(game, bifs, res)
    for name, typ, loc in res:
        if iekey.TYPES.get(typ) != 'dlg':
            continue
        f, ent = iekey.bif_entries(os.path.join(game, bifs[loc >> 20]))
        off, size = ent[loc & 0x3fff]
        f.seek(off)
        data = f.read(size)
        new, n = patch_dlg(data, stats, name.upper() not in skip)
        if new:
            open(os.path.join(out_dir, name + '.DLG'), 'wb').write(new)
            files += 1
            refs += n
    print('patched %d dialogue files, %d Protagonist references -> LastTalkedToBy '
          '(%d area-object dialogues kept as they are)' % (files, refs, len(skip)))
    if report:
        for fn, c in stats.most_common():
            print('  %5d  %s(Protagonist' % (c, fn))


if __name__ == '__main__':
    main()
