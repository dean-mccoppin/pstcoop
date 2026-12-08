"""Rebirth for extra Nameless Ones (co-op player 2+).

The engine only runs the Nameless One's death/rebirth sequence for the protagonist
(party slot 1, the host). A second Nameless One just dies like a companion. This adds
a rule to the global script BALDUR.BCS: for party slots 2-6, if the member's script
name is "Nameless" (every Nameless One; companions have their own names) and he is
dead, wait 3 seconds and cast COOPREZ on him: resurrect + full heal (based on PST's
own Raise Dead, SPPR502). In single player slots 2-6 are companions, so nothing
changes there.

Used by build.py: make_files(game) -> {'BALDUR.BCS': bytes, 'COOPREZ.SPL': bytes}
"""
import struct

SPELL = 'COOPREZ'
OBJ_NONE = '0 0 0 0 0 0 0 0 0 0 0 0 ""'


def obj(identifier):
    """PST object: 12 ints + name; identifiers (OBJECT.IDS) start at field 8."""
    return '0 0 0 0 0 0 0 %d 0 0 0 0 ""' % identifier


def trigger(tid, obj_s, i1=0, s1='', negate=False):
    return 'TR\n%d %d %d 0 0 "%s" "" OB\n%sOB\nTR\n' % (tid, i1, 1 if negate else 0, s1, obj_s)


def action(aid, target=OBJ_NONE, i1=0, s1='', actor=OBJ_NONE):
    """`actor` is the first object slot: compiled form of ActionOverride(actor, ...)."""
    return ('%dOB\n%sOB\nOB\n%sOB\nOB\n%sOB\n%d 0 0 0 0"%s" "" AC\n'
            % (aid, actor, target, OBJ_NONE, i1, s1))


def rebirth_blocks():
    STATE_DEAD = 0x800
    T_NAME, T_STATECHECK = 0x40a5, 0x4037
    A_WAIT, A_FORCESPELLDEAD_RES = 63, 240
    out = ''
    for slot in range(2, 7):                       # Player2..Player6 = OBJECT 22..26
        who = obj(20 + slot)
        out += 'CR\nCO\n'
        out += trigger(T_NAME, who, s1='Nameless')
        out += trigger(T_STATECHECK, who, i1=STATE_DEAD)
        out += 'CO\nRS\nRE\n100AC\n'
        out += action(A_WAIT, i1=3) + 'AC\n'
        out += action(A_FORCESPELLDEAD_RES, target=who, s1=SPELL)
        out += 'RE\nRS\nCR\n'
    return out


def debug_blocks():
    """Debug only: set globals COOPDBG_TICK / _DEAD / _NAME when the global script runs,
    sees Player2 dead, and sees Player2 named "Nameless" (read via Lua)."""
    # Visible version: floating text over Player1 every round each condition holds:
    # "Done" = script runs, "Cancel" = Player2 dead, "Load Game" = Player2 named Nameless.
    # Each response ends with Continue() so later blocks are still evaluated.
    T_TRUE, T_NAME, T_STATECHECK = 0x4023, 0x40a5, 0x4037
    A_DISPLAYSTRINGHEAD, A_CONTINUE = 269, 36
    p1, p2 = obj(21), obj(22)
    out = ''
    for strref, trig in ((1403, trigger(T_TRUE, OBJ_NONE)),
                         (4196, trigger(T_STATECHECK, p2, i1=0x800)),
                         (2592, trigger(T_NAME, p2, s1='Nameless'))):
        out += 'CR\nCO\n' + trig + 'CO\nRS\nRE\n100AC\n'
        out += action(A_DISPLAYSTRINGHEAD, target=p1, i1=strref) + 'AC\n' + action(A_CONTINUE)
        out += 'RE\nRS\nCR\n'
    return out


AREA_SCRIPT = 'COOPAREA'


def area_blocks(debug=False):
    """Area-script rules: area scripts reliably run (PST's world script BALDUR.BCS did
    not fire in tests). Areas have no body to cast from, so use ApplySpellRES (160),
    which applies a spell without a caster."""
    T_NAME, T_STATECHECK = 0x40a5, 0x4037
    A_APPLYSPELLRES = 160
    out = debug_blocks() if debug else ''
    # Since 0.37 the exe also runs PST's own death-and-wake-up sequence for these deaths
    # (patchexe.py any-nameless-death-rebirth): the screen fades and the whole party is
    # moved to the wake-up spot, as when player 1 dies. That sequence's own revive does
    # not reach player 2's character (it is controlled on the other PC), so this rule
    # still does the reviving; it runs under the fade, before the move.
    for slot in range(2, 7):
        who = obj(20 + slot)
        out += 'CR\nCO\n'
        out += trigger(T_NAME, who, s1='Nameless')
        out += trigger(T_STATECHECK, who, i1=0x800)
        out += 'CO\nRS\nRE\n100AC\n'
        # The area itself has no body; an area running ApplySpellRES never finished and
        # jammed its action queue (the Mortuary intro never started). Have the host's
        # Nameless One (Player1) apply it instead: ActionOverride(Player1, ...).
        out += action(A_APPLYSPELLRES, target=who, s1=SPELL, actor=obj(21))
        # Continue() so the area's own rules still run this round (otherwise e.g. the
        # Mortuary intro cutscene, rule 11 of AR0202, never starts)
        out += 'AC\n' + action(36)
        out += 'RE\nRS\nCR\n'
    # (0.23-0.26 also had an area-script rule re-adding a dropped Nameless One; it never
    # fired in game. Since 0.27 the exe keeps every Nameless One in the party
    # (patchexe.py nameless-never-leaves-party); old saves: tools/fixsave.py.)
    return out


def prepend(bcs, blocks):
    text = bcs.decode('latin1').replace('\r\n', '\n')
    assert text.startswith('SC\n'), 'unexpected BCS'
    # compiled PST scripts use LF line endings; CRLF makes the engine reject the file
    return ('SC\n' + blocks + text[3:]).encode('latin1')


def make_area_files(game, debug=False):
    """Return {filename: bytes} for every area: patched area scripts, scripts created
    for areas that name a missing script, and AREs without a script pointed at
    COOPAREA."""
    import os, iekey
    bifs, res = iekey.load_key(game)

    def read(loc):
        f, ent = iekey.bif_entries(os.path.join(game, bifs[loc >> 20]))
        off, size = ent[loc & 0x3fff]
        f.seek(off)
        return f.read(size)

    scripts = {n: loc for n, t, loc in res if iekey.TYPES.get(t) == 'bcs'}
    blocks = area_blocks(debug)
    out = {}
    for name, typ, loc in res:
        if iekey.TYPES.get(typ) != 'are':
            continue
        are = read(loc)
        if are[:8] != b'AREAV1.0':
            continue
        script = are[0x94:0x9c].split(b'\0')[0].decode('latin1').upper()
        if not script:
            new = bytearray(are)
            new[0x94:0x9c] = AREA_SCRIPT.encode().ljust(8, b'\0')
            out[name + '.ARE'] = bytes(new)
            script = AREA_SCRIPT
        fname = script + '.BCS'
        if fname in out:
            continue
        if script in scripts:
            out[fname] = prepend(read(scripts[script]), blocks)
        else:
            out[fname] = ('SC\n' + blocks + 'SC\n').encode('latin1')
    return out


def patch_baldur(bcs, debug=False):
    """Insert the rebirth rules at the TOP: each script round only the first rule whose
    triggers are true runs, so rules appended after an always-true block never fire.
    Ours are only true while a slot 2-6 Nameless One is dead."""
    text = bcs.decode('latin1').replace('\r\n', '\n')
    assert text.startswith('SC\n') and text.rstrip().endswith('SC'), 'unexpected BALDUR.BCS'
    head = (debug_blocks() if debug else '') + rebirth_blocks()
    return ('SC\n' + head + text[3:]).encode('latin1')


def make_spell(sppr502):
    """COOPREZ = SPPR502 (Raise Dead: op 32 resurrect + op 17 heal 50%) with a 100% heal."""
    d = bytearray(sppr502)
    assert d[:8] == b'SPL V1  '
    o_fx = struct.unpack_from('<I', d, 0x6a)[0]
    healed = 0
    for i in range((len(d) - o_fx) // 48):
        e = o_fx + i * 48
        if struct.unpack_from('<H', d, e)[0] == 17:        # HP: current
            p1, p2 = struct.unpack_from('<II', d, e + 4)
            assert (p1, p2) == (50, 2), 'unexpected heal effect in SPPR502'
            struct.pack_into('<I', d, e + 4, 100)          # 100 percent
            healed += 1
    assert healed, 'no heal effect found in SPPR502'
    return bytes(d)
