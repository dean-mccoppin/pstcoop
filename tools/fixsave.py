"""Put a dropped Nameless One (co-op player 2+) back into the party of a save.

Before v0.22 the engine removed every other party member when the Nameless One
entered the tomb (AR1800), AR3017, the Lady's Maze or the Fortress of Regrets, player 2
included: he became a NEUTRAL non-party NPC. The exe patch stops that now, but saves
made after it happened still have him outside the party.

This edits BALDUR.GAM: each non-party NPC whose script name is "Nameless" is moved
into the party list (next party order, allegiance PC). Companions are left alone. The
result is written as a NEW save folder next to the original; the original is untouched.

PST BALDUR.GAM (GAMEV2.0): party structs at [0x20] (count [0x24]), then the party CREs,
then NPC structs at [0x30] (count [0x34]), then the NPC CREs, then the globals. Each
struct is 0x160 bytes and points at its CRE by file offset. We rebuild only that block;
its total size is unchanged, so every other offset in the file stays valid.

Usage: fixsave.py <save folder> [<save folder> ...]
"""
import os, shutil, struct, sys

STRUCT = 0x160
EA_PC, EA_NEUTRAL = 2, 128
CRE_EA, CRE_DEATHVAR = 0x270, 0x280


def fix_gam(g):
    g = bytearray(g)
    assert g[:8] == b'GAMEV2.0', 'not a PST save'
    po, pc = struct.unpack_from('<2I', g, 0x20)
    no, nc = struct.unpack_from('<2I', g, 0x30)

    def entries(off, cnt):
        out = []
        for k in range(cnt):
            s = bytearray(g[off + k * STRUCT: off + (k + 1) * STRUCT])
            co, cs = struct.unpack_from('<II', s, 4)
            out.append([s, bytearray(g[co:co + cs])])
        return out

    party, npcs = entries(po, pc), entries(no, nc)
    # the block this rewrites: from the party structs to the end of the last CRE
    start = po
    end = max([po + pc * STRUCT, no + nc * STRUCT] +
              [struct.unpack_from('<I', s, 4)[0] + len(c) for s, c in party + npcs])
    assert po < no, 'unexpected layout'

    moved = []
    for e in list(npcs):
        s, c = e
        name = bytes(c[CRE_DEATHVAR:CRE_DEATHVAR + 32]).split(b'\0')[0]
        if name.lower() != b'nameless' or c[:8] != b'CRE V1.0':
            continue
        if len(party) >= 6:
            break
        npcs.remove(e)
        struct.pack_into('<H', s, 0, 0)                 # not selected
        struct.pack_into('<H', s, 2, len(party))        # next party order
        x, y = struct.unpack_from('<HH', s, 0x20)
        struct.pack_into('<HH', s, 0x24, max(0, x - 640), max(0, y - 360))   # viewport
        c[CRE_EA] = EA_PC
        party.append(e)
        moved.append(bytes(s[0x18:0x20]).split(b'\0')[0].decode())
    if not moved:
        return None, []

    # rebuild: party structs, party CREs, NPC structs, NPC CREs
    blob = bytearray()
    new_po = start
    cur = new_po + len(party) * STRUCT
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
    assert start + len(blob) == end, 'size changed'
    g[start:end] = blob
    struct.pack_into('<2I', g, 0x20, new_po, len(party))
    struct.pack_into('<2I', g, 0x30, new_no, len(npcs))
    return bytes(g), moved


def find_gam(folder):
    for f in os.listdir(folder):
        if f.lower() == 'baldur.gam':
            return os.path.join(folder, f)
    raise SystemExit('no BALDUR.GAM in ' + folder)


def fix_save(folder):
    folder = os.path.abspath(folder.rstrip('\\/'))
    gam = find_gam(folder)
    new, moved = fix_gam(open(gam, 'rb').read())
    if not new:
        print('%s: no dropped Nameless One, nothing to do' % os.path.basename(folder))
        return None
    parent = os.path.dirname(folder)
    nums = [int(d[:9]) for d in os.listdir(parent) if d[:9].isdigit()]
    label = os.path.basename(folder).split('-', 1)[-1]
    dest = os.path.join(parent, '%09d-Co-op fixed - %s' % (max(nums) + 1, label))
    shutil.copytree(folder, dest)
    open(os.path.join(dest, os.path.basename(gam)), 'wb').write(new)
    print('%s -> %s (rejoined: Nameless One in %s)'
          % (os.path.basename(folder), os.path.basename(dest), ', '.join(moved)))
    return dest


if __name__ == '__main__':
    if len(sys.argv) < 2:
        raise SystemExit(__doc__)
    for f in sys.argv[1:]:
        fix_save(f)
