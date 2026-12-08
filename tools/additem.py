"""Give items to a party member in a PST:EE save (e.g. quest items lost to a co-op bug).

Writes a NEW save folder next to the original ("Co-op fixed - ..."); the original is
untouched. Items go into free backpack slots of the chosen party member.

Usage: additem.py <save folder> <party index 0-5> ITEM[:charges] [ITEM[:charges] ...]
                  [--global NAME=VALUE ...]
  Party index 0 is the host's Nameless One. ITEM is the .ITM resref (e.g. DRMCAGE).
  --global sets an existing GLOBAL variable (it must already be in the save).

PST BALDUR.GAM (GAMEV2.0): party structs at [0x20] (count [0x24]), party CREs, NPC
structs at [0x30] (count [0x34]), NPC CREs, then globals [0x38], journal [0x50], maze
[0x68], kill variables [0x6c] and [0x78]. Structs are 0x160 bytes; +4/+8 = CRE
offset/size. CRE V1.0: [0x2b8] slot table (55 slots + selected weapon/ability),
[0x2bc]/[0x2c0] items (20 bytes each), [0x2c4] effects. Backpack = slots 21..36.
"""
import os, shutil, struct, sys

STRUCT = 0x160
BACKPACK = range(21, 37)
TAIL_FIELDS = (0x30, 0x38, 0x50, 0x68, 0x6c, 0x78)


def add_to_cre(c, items):
    c = bytearray(c)
    assert c[:8] == b'CRE V1.0', 'not a CRE V1.0'
    slots, io, ic = struct.unpack_from('<3I', c, 0x2b8)
    free = [s for s in BACKPACK if struct.unpack_from('<h', c, slots + 2 * s)[0] == -1]
    if len(free) < len(items):
        raise SystemExit('not enough free backpack slots (%d free)' % len(free))
    at = io + ic * 20
    blob = bytearray()
    for k, (res, ch) in enumerate(items):
        e = bytearray(20)
        e[:8] = res.upper().encode().ljust(8, b'\0')
        struct.pack_into('<H', e, 10, ch)
        struct.pack_into('<I', e, 16, 1)              # identified
        blob += e
        struct.pack_into('<h', c, slots + 2 * free[k], ic + k)
    c[at:at] = blob
    struct.pack_into('<I', c, 0x2c0, ic + len(items))
    for off in (0x2a0, 0x2a8, 0x2b0, 0x2b8, 0x2bc, 0x2c4):
        v = struct.unpack_from('<I', c, off)[0]
        if v >= at and not (off == 0x2bc):
            struct.pack_into('<I', c, off, v + len(blob))
    return bytes(c), free[:len(items)]


def edit_gam(g, who, items, globs):
    g = bytearray(g)
    assert g[:8] == b'GAMEV2.0', 'not a PST save'
    po, pc = struct.unpack_from('<2I', g, 0x20)
    no, nc = struct.unpack_from('<2I', g, 0x30)
    if not 0 <= who < pc:
        raise SystemExit('party index %d out of range (party has %d)' % (who, pc))

    def entries(off, cnt):
        out = []
        for k in range(cnt):
            s = bytearray(g[off + k * STRUCT: off + (k + 1) * STRUCT])
            co, cs = struct.unpack_from('<II', s, 4)
            out.append([s, bytearray(g[co:co + cs])])
        return out

    party, npcs = entries(po, pc), entries(no, nc)
    start = po
    end = max([po + pc * STRUCT, no + nc * STRUCT] +
              [struct.unpack_from('<I', s, 4)[0] + len(c) for s, c in party + npcs])
    newc, used = add_to_cre(party[who][1], items)
    party[who][1] = bytearray(newc)

    blob = bytearray()
    cur = start + len(party) * STRUCT
    for s, c in party:
        struct.pack_into('<II', s, 4, cur, len(c)); cur += len(c)
    new_no = cur
    cur = new_no + len(npcs) * STRUCT
    for s, c in npcs:
        struct.pack_into('<II', s, 4, cur, len(c)); cur += len(c)
    for s, c in party: blob += s
    for s, c in party: blob += c
    for s, c in npcs: blob += s
    for s, c in npcs: blob += c
    delta = start + len(blob) - end
    for off in TAIL_FIELDS:
        v = struct.unpack_from('<I', g, off)[0]
        if end <= v <= len(g):
            struct.pack_into('<I', g, off, v + delta)
    g[start:end] = blob
    struct.pack_into('<I', g, 0x30, new_no)

    go, gc = struct.unpack_from('<2I', g, 0x38)
    for name, val in globs:
        for k in range(gc):
            b = go + k * 84
            if bytes(g[b:b + 32]).split(b'\0')[0].upper() == name.upper().encode():
                struct.pack_into('<i', g, b + 0x28, val)
                break
        else:
            raise SystemExit('global %s is not in this save' % name)
    return bytes(g), used


def main(argv):
    if len(argv) < 3:
        raise SystemExit(__doc__)
    folder = os.path.abspath(argv[0].rstrip('\\/'))
    who = int(argv[1])
    items, globs, mode = [], [], 'item'
    for a in argv[2:]:
        if a == '--global':
            mode = 'global'; continue
        if mode == 'global':
            n, v = a.split('='); globs.append((n, int(v)))
        else:
            r, _, ch = a.partition(':'); items.append((r, int(ch or 0)))
    gam = next(os.path.join(folder, f) for f in os.listdir(folder) if f.lower() == 'baldur.gam')
    new, used = edit_gam(open(gam, 'rb').read(), who, items, globs)
    parent = os.path.dirname(folder)
    nums = [int(d[:9]) for d in os.listdir(parent) if d[:9].isdigit()]
    label = os.path.basename(folder).split('-', 1)[-1]
    if label.startswith('Co-op fixed - '):
        label = label[len('Co-op fixed - '):]
    dest = os.path.join(parent, '%09d-Co-op fixed - %s' % (max(nums) + 1, label))
    shutil.copytree(folder, dest)
    open(os.path.join(dest, os.path.basename(gam)), 'wb').write(new)
    print('%s -> %s: gave %s (slots %s)%s' % (
        os.path.basename(folder), os.path.basename(dest), ', '.join(r for r, _ in items), used,
        ''.join('; %s=%d' % gv for gv in globs)))
    return dest


if __name__ == '__main__':
    main(sys.argv[1:])
