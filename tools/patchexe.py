"""Create TormentCoop.exe: a copy of PST:EE v3.1.4's Torment.exe with co-op engine fixes.

The original Torment.exe is never modified. Every patch checks the original bytes
first, so a different game build is refused instead of corrupted.

Usage: python -I tools/patchexe.py <game dir> [--out NAME]   (default TormentCoop.exe)
"""
import argparse, os, struct, sys

IMAGE_BASE = 0x400000


def rel32(src_rva, dst_rva, insn_len=5):
    return struct.pack('<i', dst_rva - (src_rva + insn_len))


def call_cave_patch(site, original, cave, slot_load, callee, ret_bytes):
    """Replace `mov ecx,[ecx+reg*4]; call callee` (8 bytes) at `site` with a call to a
    cave that does the load, skips the call when the item pointer is NULL (popping the
    pushed args like the callee would), and otherwise tail-jumps to the callee."""
    site_new = b'\xe8' + rel32(site, cave) + b'\x90\x90\x90'
    body = slot_load + b'\x85\xc9' + b'\x74\x05'          # test ecx,ecx ; jz +5
    jmp_at = cave + len(body)
    body += b'\xe9' + rel32(jmp_at, callee)               # jmp callee
    body += b'\xc2' + struct.pack('<H', ret_bytes)        # ret N (NULL item: skip)
    return [(site, original, site_new), (cave, b'\xcc' * len(body), body)]


def jmp(src, dst):
    return b'\xe9' + rel32(src, dst)


def call(src, dst):
    return b'\xe8' + rel32(src, dst)


# Spare space at the end of .text (raw section is 0xF4 bytes larger than its virtual
# size). main() grows the virtual size so the loader maps it; see TEXT_SLACK.
TEXT_SLACK = 0x514710


def nameless_disguise_patch():
    """CInfGame::SetNamelessDisguise (exe+0x2754c0), called from CGameArea::OnActivation
    on every machine, re-equips the Nameless One's selected weapon slot:
        mov esi,[eax+edi*4] ; mov ecx,esi ; push ebx ; call CItem::Unequip ; ... Equip
    On a joining client that slot is empty -> NULL CItem -> crash reading [0x8].
    Skip both calls when the slot is empty (3 args already pushed: pop them)."""
    site, cave = 0x275549, TEXT_SLACK
    original = bytes.fromhex('8b34b88bce53e8ecdcf4ff')        # 11 bytes, call Unequip at +6
    unequip, resume, done = 0x1c3240, 0x275554, 0x27555f
    body = bytes.fromhex('8b34b8')                            # mov esi,[eax+edi*4]
    body += bytes.fromhex('85f6')                             # test esi,esi
    skip_jz_at = len(body); body += b'\x74\x00'               # jz .skip (fixed below)
    body += bytes.fromhex('8bce53')                           # mov ecx,esi ; push ebx
    body += call(cave + len(body), unequip)
    body += jmp(cave + len(body), resume)                     # continue with Equip
    skip = len(body)
    body += bytes.fromhex('83c40c')                           # .skip: add esp,0xc
    body += jmp(cave + len(body), done)                       # -> pop edi/esi/ebx; ret
    body = body[:skip_jz_at + 1] + bytes([skip - (skip_jz_at + 2)]) + body[skip_jz_at + 2:]
    site_new = jmp(site, cave) + b'\x90' * (len(original) - 5)
    return [(site, original, site_new), (cave, b'\x00' * len(body), body)]


def palette_clamp_patch():
    """CInfPaletteLibrary::GetBitmap(index, mode) (exe+0x260fa0) returns table[index-12]
    with no bounds check; valid indexes are 12..64 (53 entries per mode). On a joining
    client the Nameless One's color data can arrive as 0 when a character is rebuilt on
    an area change -> garbage pointer -> crash (dump.3.1.4.0.0002, exe+0x3d1fd7).
    Clamp out-of-range indexes to 12: worst case wrong colors instead of a crash."""
    site, cave = 0x260fa0, TEXT_SLACK + 0x30          # after the disguise cave (0x1c bytes)
    original = bytes.fromhex('558bec837d0c018b4508750b8b8481a80000005dc208008b4481d45dc20800')
    body = bytes.fromhex(
        '55'                # push ebp
        '8bec'              # mov ebp,esp
        '8b4508'            # mov eax,[ebp+8]        index
        '8d50f4'            # lea edx,[eax-12]
        '83fa34'            # cmp edx,52
        '7605'              # jbe +5
        'b80c000000'        # mov eax,12
        '837d0c01'          # cmp dword [ebp+0xc],1  mode
        '750b'              # jne +11
        '8b8481a8000000'    # mov eax,[ecx+eax*4+0xa8]
        '5d'                # pop ebp
        'c20800'            # ret 8
        '8b4481d4'          # mov eax,[ecx+eax*4-0x2c]
        '5d'                # pop ebp
        'c20800')           # ret 8
    site_new = jmp(site, cave) + b'\xcc' * (len(original) - 5)
    return [(site, original, site_new), (cave, b'\x00' * len(body), body)]


def null_this_guard(func, prologue, ret_bytes, cave):
    """Make a thiscall function return 0 immediately when called with this == NULL.
    `prologue` = the function's first whole instructions (>= 5 bytes); they are moved to
    the cave and execution resumes right after them. The exe has no ASLR (fixed base,
    relocations stripped), so absolute addresses copied into the cave stay valid."""
    body = bytes.fromhex('85c9')                          # test ecx,ecx
    ret = bytes.fromhex('33c0') + (bytes.fromhex('c3') if ret_bytes == 0
                                   else b'\xc2' + struct.pack('<H', ret_bytes))
    body += b'\x75' + bytes([len(ret)])                    # jnz .cont
    body += ret                                            # xor eax,eax ; ret [N]
    body += prologue                                       # .cont: original prologue
    body += jmp(cave + len(body), func + len(prologue))
    site_new = jmp(func, cave) + b'\x90' * (len(prologue) - 5)
    return [(func, prologue, site_new), (cave, b'\x00' * len(body), body)]


# Joining clients receive the Nameless One with an empty selected-weapon slot, and
# PST's engine assumes it is always filled. Every joiner crash so far (disguise on area
# load, item check on area load) came from a NULL CItem reaching these functions, so
# guard the functions themselves rather than each caller.
ITEM_GUARDS = {
    # CItem "is valid/loaded" check (84 callers): returns 0 for an empty slot
    'null-item-check': (0x1bdac0, bytes.fromhex('568bf1684d7f9900'), 0x00, TEXT_SLACK + 0x60),
    # CItem::Equip / CItem::Unequip: do nothing for an empty slot
    'null-item-equip': (0x1bdaf0, bytes.fromhex('558bec83ec30'), 0x0c, TEXT_SLACK + 0x80),
    'null-item-unequip': (0x1c3240, bytes.fromhex('558bec83ec3c'), 0x10, TEXT_SLACK + 0xa0),
}


# More CItem methods reached with the empty selected-weapon slot (dump 0004: the
# character record's weapon readout calls exe+0x1bdea0 on it during an area change).
# Root cause: the save keeps the Nameless One's FIST in the SPECIAL slot (34), which
# becomes the selected weapon; the joiner's copy gets the selection but not the item.
# The .text slack is full, so these guards live in the 15-byte int3 runs between
# functions: piece 1 tests `this` and jumps to piece 2 (the moved prologue).
RET0_STUBS = 0x26a11      # xor eax,eax ; ret / ret 4 / ret 8
PAD_RUNS = [0x2a511, 0x2ab81, 0x2ce21, 0x2cfb1, 0x32981, 0x347d1, 0x34c11, 0x3d181,
            0x3eff1, 0x45571, 0x4b591, 0x4c891, 0x4e8d1, 0x50081, 0x507e1, 0x50f21,
            0x50fd1, 0x59e61]
RET0_OFFSET = {0: 0, 4: 3, 8: 8}


def ret0_stubs():
    body = bytes.fromhex('33c0c3' '33c0c20400' '33c0c20800')
    return [(RET0_STUBS, b'\xcc' * len(body), body)]


def split_null_guard(func, prologue, ret_bytes, cave1, cave2):
    """Like null_this_guard, but split over two small int3 runs."""
    stub = RET0_STUBS + RET0_OFFSET[ret_bytes]
    body1 = bytes.fromhex('85c9') + b'\x0f\x84' + rel32(cave1 + 2, stub, 6)  # test ecx,ecx ; jz stub
    body1 += jmp(cave1 + len(body1), cave2)
    body2 = prologue + jmp(cave2 + len(prologue), func + len(prologue))
    assert len(body1) <= 15 and len(body2) <= 15
    site_new = jmp(func, cave1) + b'\x90' * (len(prologue) - 5)
    return [(func, prologue, site_new), (cave1, b'\xcc' * len(body1), body1),
            (cave2, b'\xcc' * len(body2), body2)]


# (function, original prologue, ret imm) -- all start `mov esi,ecx ... lea ecx,[esi+8]`
# (CItem resref compare) except 0x1c2dc0, which forwards ecx+4 to another CItem method.
MORE_ITEM_GUARDS = [
    (0x1bdea0, '558bec568bf1', 4),
    (0x1be1c0, '568bf1684d7f9900', 0),
    (0x1be5a0, '568bf157684d7f9900', 0),
    (0x1c1ea0, '558bec568bf1', 4),
    (0x1be610, '568bf157684d7f9900', 0),
    (0x1c2dc0, '558bec6a01', 8),
    (0x1c2de0, '558bec5356', 8),
    (0x1bdef0, '568bf1684d7f9900', 0),
    (0x1be1f0, '568bf1684d7f9900', 0),
]


def more_item_guards():
    out = {'null-item-ret0-stubs': ret0_stubs()}
    for k, (func, pro, ret) in enumerate(MORE_ITEM_GUARDS):
        out['null-item-%x' % func] = split_null_guard(
            func, bytes.fromhex(pro), ret, PAD_RUNS[2 * k], PAD_RUNS[2 * k + 1])
    return out


def special_slot_selection_patch():
    """Root cause of the joiner's empty weapon slot. CGameSpriteEquipment::Unmarshal
    (PST mode) first picks the selected weapon -- a saved 'none' selection picks the
    SPECIAL slot (34) when it holds an item -- and only then moves the Nameless One's
    FIST from SPECIAL back to the FIST slot (10) and empties SPECIAL, without updating
    the selection. Result: selected slot 34 = NULL. The host loads the save once; a
    joiner re-unmarshals the party on every area change, so it crashes there.
    Fix: after the move, if the selection is the SPECIAL slot, select the FIST slot.
    At the site: eax = slot array, edx = SPECIAL*4, edi = item, esi = equipment
    (+0 slot array, +4 selected slot byte, +6 ability word), [ebp-0x48] = FIST index."""
    site, resume = 0x354d94, 0x354da3
    original = bytes.fromhex('8b4db8' '893c88' '8b06' 'c7040200000000')
    a, b, c, d = 0x5c541, 0x64221, 0x64691, 0x68e11            # 15-byte int3 runs
    ca = bytes.fromhex('8b4db8' '893c88' '8b06')                 # mov ecx,[ebp-48]; mov [eax+ecx*4],edi; mov eax,[esi]
    ca += jmp(a + len(ca), b)
    cb = bytes.fromhex('c7040200000000' 'c1ea02')               # mov [edx+eax],0; shr edx,2
    cb += jmp(b + len(cb), c)
    cc = bytes.fromhex('385604' '7505')                         # cmp [esi+4],dl; jne +5
    cc += jmp(c + len(cc), d)                                   # selected == SPECIAL -> fix
    cc += jmp(c + len(cc), resume)
    cd = bytes.fromhex('884e04' '66c746060000')                 # mov [esi+4],cl; mov word [esi+6],0
    cd += jmp(d + len(cd), resume)
    assert all(len(x) <= 15 for x in (ca, cb, cc, cd))
    site_new = jmp(site, a) + b'\x90' * (len(original) - 5)
    return [(site, original, site_new)] + [(addr, b'\xcc' * len(body), body)
                                           for addr, body in ((a, ca), (b, cb), (c, cc), (d, cd))]


def anim_color_default_patch():
    """Root cause of the joiner's palette index 0 (crash, later blue-tinted Nameless
    Ones). CMessageAnimationChange::Run (host -> client) rebuilds the animation with
    AnimColorData == NULL; AnimColorData::AnimColorData(NULL) (exe+0x3f7160) zeroes
    everything, including the two palette indexes that the normal load path
    (CGameSprite::Unmarshal / ExtractColorData) sets to 0x20. Use 0x20 there too."""
    site, resume = 0x3f719d, 0x3f71a5
    original = bytes.fromhex('894608' '894604' '8906')   # mov [esi+8],eax; [esi+4],eax; [esi],eax
    a, b = 0x6ac41, 0x6eae1                              # 15-byte int3 runs
    ca = bytes.fromhex('894608' 'c7460420000000')        # mov [esi+8],eax; mov dword [esi+4],0x20
    ca += jmp(a + len(ca), b)
    cb = bytes.fromhex('c70620000000')                   # mov dword [esi],0x20
    cb += jmp(b + len(cb), resume)
    site_new = jmp(site, a) + b'\x90' * (len(original) - 5)
    return [(site, original, site_new), (a, b'\xcc' * len(ca), ca), (b, b'\xcc' * len(cb), cb)]


G_PCHITIN = 0x9bc634   # CChitin* global; +0x235 = multiplayer flag (Linux +0x329)


def container_time_patch(site, original, resume, cave):
    """CScreenWorld::StartContainer / StopContainer stop / restart the world clock and
    set / clear the world screen's paused flag directly (no network pause message), so
    in multiplayer only the looter's game froze. Skip both when multiplayer."""
    body = bytes.fromhex('a1') + struct.pack('<I', G_PCHITIN)   # mov eax,[g_pChitin]
    body += bytes.fromhex('80b83502000000')                     # cmp byte [eax+0x235],0
    body += b'\x75' + bytes([len(original)])                    # jne .skip (multiplayer)
    call_rel = struct.unpack_from('<i', original, 1)[0]
    callee = site + 5 + call_rel
    body += call(cave + len(body), callee)                      # original call (ecx set)
    body += original[5:]                                        # original flag write
    body += jmp(cave + len(body), resume)                       # .skip: continue
    assert len(original) == 12 and original[0] == 0xe8
    site_new = jmp(site, cave) + b'\x90' * (len(original) - 5)
    return [(site, original, site_new), (cave, b'\x00' * len(body), body)]


def reform_party_null_area_patch():
    """CScreenCharacter::IsReformPartyButtonClickable (exe+0x28dbe0, Lua binding) reads
    the visible area's flags without checking the area exists. A joiner right after
    connecting has no area yet -> NULL -> crash at exe+0x28dc00 (dump 0005). The function
    loads the same area pointer twice to test flag bits 2 and 1; rewrite that in place
    as one load + NULL check + one test of both bits. NULL area -> not clickable."""
    site = 0x28dbf2
    original = bytes.fromhex('0fb68748760000'        # movzx eax, byte [edi+0x7648]
                             '8b84874c760000'        # mov eax, [edi+eax*4+0x764c]
                             'f6400c02' '757d'           # test byte [eax+0xc],2; jne 0x28dc83
                             '0fb68748760000' '8b84874c760000'
                             'f6400c01' '7569')          # test byte [eax+0xc],1; jne 0x28dc83
    new = bytes.fromhex('0fb68748760000' '8b84874c760000'
                        '85c0' '747f'                 # test eax,eax; jz 0x28dc83 (return 0)
                        'f6400c03' '7579')            # test byte [eax+0xc],3; jne 0x28dc83
    new += bytes([0x90]) * (len(original) - len(new))
    return [(site, original, new)]


def joiner_own_dialog_patch():
    """PST's CAIGroup::GroupAction (exe+0xec7e0) gives every PlayerDialog (talk click)
    to the protagonist (CInfGame::GetProtagonist, exe+0x263640) and only walks the
    selected characters over. In co-op the protagonist is player 1's Nameless One on
    every machine, so player 2's talk clicks became player 1's conversations (the host
    picked the replies). On a joining client (multiplayer, not hosting) skip that and
    take the normal path (exe+0xec89c), where the selected character talks himself,
    as in BG multiplayer. Host / single player: unchanged.
    Hooks the GetProtagonist call; ecx = CInfGame is kept, eax is free."""
    site, after, joiner = 0xec81b, 0xec820, 0xec89c
    original = call(site, 0x263640)
    r1, r2, r3, r4 = 0x72551, 0x850e1, 0x86cd1, 0x875a1        # 15-byte int3 runs
    c1 = bytes.fromhex('a1') + struct.pack('<I', G_PCHITIN) + jmp(r1 + 5, r2)  # mov eax,[g_pChitin]
    # multiplayer flag +0x235 == 1 and hosting flag +0x236 == 0  <=>  word == 0x0001
    c2 = bytes.fromhex('6683b8350200' '0001') + jmp(r2 + 8, r3)  # cmp word [eax+0x235],1
    c3 = bytes.fromhex('0f84') + rel32(r3, joiner, 6) + jmp(r3 + 6, r4)     # jz joiner path
    c4 = call(r4, 0x263640) + jmp(r4 + 5, after)                  # original call, back
    return [(site, original, jmp(site, r1))] + [
        (a, bytes([0xcc]) * len(c), c) for a, c in ((r1, c1), (r2, c2), (r3, c3), (r4, c4))]


def keep_players_in_party_patches():
    """CPlanescape::PlanescapeLeaveAreaName (Linux 0xa9cf20) removes every party member
    except the protagonist when he enters the Nameless One's tomb (AR1800 from FR1700),
    AR3017, the Lady's Maze (AR1900) and the Fortress of Regrets (loops at exe+0x1f0ec1,
    0x1f1810, 0x1f0ad5, 0x1f11c0: GetShare -> ClearActions -> LeaveParty). In
    multiplayer skip that step for player 2's Nameless One only (creature Specific
    NAMELESS_ONE, byte [sprite+0x31] == 2), so both Nameless Ones go on while every
    companion leaves as in the original game, whoever controls him. (Up to v0.28 the
    skip was for any character player 2 controlled, so e.g. his Dak'kon was mazed too.)
    Every loop has the party member's object id in esi at the patch site.
    Single player: unchanged."""
    runs = [0xb5471, 0xb5b01, 0xb5dc1, 0x902f1, 0x90931, 0x96f41, 0x971a1]
    # 'nl': ZF=1 if multiplayer and object esi is a Nameless One; clobbers eax, ecx, edx
    blocks = [
        ('nl', [bytes.fromhex('a1') + struct.pack('<I', G_PCHITIN), ('jmp', 'nl1')]),
        ('nl1', [bytes.fromhex('80b83502000001'), ('jmp', 'nl2')]),    # cmp byte [eax+0x235],1
        ('nl2', [('jcc', bytes.fromhex('0f84'), 'nl3'), bytes.fromhex('c3')]),     # single player: ZF=0
        ('nl3', [bytes.fromhex('83ec04' '54' '56'), ('call', GET_SHARE), ('jmp', 'nl4')]),
        ('nl4', [bytes.fromhex('83c408' '59' '84c0'), ('jmp', 'nl5')]),  # ecx = sprite
        ('nl5', [('jcc', bytes.fromhex('0f85'), 'nlr'), bytes.fromhex('80793102' 'c3')]),  # Specific 2?
        ('nlr', [bytes.fromhex('c3')]),                                 # not found: ZF=0
    ]
    out, where = cave_chain(blocks, runs)
    nl = where['nl']
    original = bytes.fromhex('8b4de4' '6a00' '8b01')   # mov ecx,[ebp-0x1c]; push 0; mov eax,[ecx]
    for site, skip, (p1, p2, p3) in ((0x1f0f03, 0x1f0f22, (0x9a711, 0x9ecc1, 0xa20e1)),   # tomb
                                    (0x1f1846, 0x1f1865, (0xa70a1, 0xa7791, 0xac7a1)),   # AR3017
                                    (0x1f0b20, 0x1f0b3f, (0xacd31, 0xb25f1, 0xb65d1))):  # maze
        pieces = [(p1, call(p1, nl) + jmp(p1 + 5, p2)),
                  (p2, bytes.fromhex('0f84') + rel32(p2, skip, 6) + jmp(p2 + 6, p3)),  # je skip
                  (p3, original + jmp(p3 + 7, site + 7))]
        out.append((site, original, jmp(site, p1) + bytes([0x90, 0x90])))
        out += [(a, bytes([0xcc]) * len(c), c) for a, c in pieces]
    # Fortress of Regrets (loop at exe+0x1f11c0): for each non-protagonist it counts
    # Fortress_Party*, saves the creature and calls LeaveParty. For player 2's Nameless
    # One skip the whole step (next slot at 0x1f164f), so he stays in the party and
    # isn't counted as a companion.
    site, nxt = 0x1f1269, 0x1f164f
    f_orig = bytes.fromhex('8d45e0' '50' '56')        # lea eax,[ebp-0x20]; push eax; push esi
    q1, q2, q3 = 0xb6651, 0xb7131, 0xb7d71
    pieces = [(q1, call(q1, nl) + jmp(q1 + 5, q2)),
              (q2, bytes.fromhex('0f84') + rel32(q2, nxt, 6) + jmp(q2 + 6, q3)),   # je next
              (q3, f_orig + jmp(q3 + 5, site + 5))]
    out.append((site, f_orig, jmp(site, q1)))
    out += [(a, bytes([0xcc]) * len(c), c) for a, c in pieces]
    return out


def any_player_uses_dialog_trigger_patch():
    """CGameTrigger::OnActionButton (Linux 0x7398c0): clicking an info spot that has a
    dialog (the "use" cursor: puzzles, machines, ...) does nothing unless party slot 0
    (player 1's Nameless One) is among the selected characters (exe+0x1b9d2b: dialog
    resref set -> CAIGroup::InList(party[0]) -> je return). Player 2 can't select player
    1's character, so his clicks were ignored. In multiplayer skip that check; the
    click then goes on to GroupAction like a talk click (joiners talk themselves since
    joiner-own-dialog). Single player: unchanged."""
    site, cont, ret = 0x1b9d58, 0x1b9d66, 0x1b9a92
    original = bytes.fromhex('0f8434fdffff')          # je return (not in group)
    c1, c2, c3, c4 = 0xb7e31, 0xb8111, 0xb8591, 0xb86e1   # 15-byte int3 runs
    pieces = [(c1, bytes.fromhex('0f85') + rel32(c1, cont, 6) + jmp(c1 + 6, c2)),  # in group
              (c2, bytes.fromhex('a1') + struct.pack('<I', G_PCHITIN) + jmp(c2 + 5, c3)),
              (c3, bytes.fromhex('80b83502000000') + jmp(c3 + 7, c4)),  # multiplayer?
              (c4, bytes.fromhex('0f85') + rel32(c4, cont, 6) + jmp(c4 + 6, ret))]
    return [(site, original, jmp(site, c1) + b'\x90')] + [
        (a, bytes([0xcc]) * len(c), c) for a, c in pieces]


def nameless_never_leaves_party_patch():
    """CGameSprite::LeaveParty (Linux 0x9c0320, exe+0x37b2f0) is the one function every
    party removal goes through: script LeaveParty, the area strips in
    CPlanescape::PlanescapeLeaveAreaName (tomb, maze, fortress, AR3017, ...), EscapeArea,
    CheckHappiness, petrify/imprison/destroy-self effects. It set player 2's Nameless One
    to NEUTRAL and dropped him from the party. In multiplayer, return at once for any
    Nameless One (creature type Specific = NAMELESS_ONE, 2: byte at sprite+0x31, the
    sprite's CAIObjectType is at +0x20 and Specific at +0x11 in it). Only the player
    template CHARBASE.CRE has Specific 2; the endgame incarnations don't, and companions
    still leave as normal. Single player: unchanged."""
    site, resume = 0x37b2f0, 0x37b2f6
    original = bytes.fromhex('55' '8bec' '83ec68')            # push ebp; mov ebp,esp; sub esp,0x68
    g1, g2, g3, g4, g5, g6 = 0x8a571, 0x8ec51, 0x8fee1, 0xb9171, 0xc0761, 0xcdce1   # int3 runs
    pieces = [(g1, bytes.fromhex('a1') + struct.pack('<I', G_PCHITIN) + jmp(g1 + 5, g2)),
              (g2, bytes.fromhex('80b83502000000') + jmp(g2 + 7, g3)),   # multiplayer?
              (g3, bytes.fromhex('0f84') + rel32(g3, g6, 6) + jmp(g3 + 6, g4)),   # no: original
              (g4, bytes.fromhex('80793102') + bytes.fromhex('0f85') + rel32(g4 + 4, g6, 6)
               + jmp(g4 + 10, g5)),                             # cmp byte [ecx+0x31],2; jne
              (g5, bytes.fromhex('c3')),                        # Nameless One: stay
              (g6, original + jmp(g6 + 6, resume))]
    return [(site, original, jmp(site, g1) + b'\x90')] + [
        (a, bytes([0xcc]) * len(c), c) for a, c in pieces]


def any_player_starts_trigger_dialog_patch():
    """CGameTrigger::Dialogue (Linux 0x73d420, exe+0x1b8c10) runs when a character
    reaches a "use" spot (TriggerWalkTo) and opens the spot's conversation, but only if
    that character is party slot 0 (exe+0x1b8c75: cmp [sprite+0x34], party[0]; jne
    error). Player 2 walked there and nothing happened. In multiplayer skip the slot-0
    check (any-player-uses-dialog-trigger already lets him click the spot).
    Single player: unchanged."""
    site, cont, err = 0x1b8c75, 0x1b8c7e, 0x1b8dd0
    original = bytes.fromhex('394734' '0f8552010000')    # cmp [edi+0x34],eax; jne error
    h1, h2, h3, h4 = 0xcf1c1, 0xd4511, 0xd5671, 0xd9c31   # int3 runs
    pieces = [(h1, bytes.fromhex('394734') + bytes.fromhex('0f84') + rel32(h1 + 3, cont, 6)
               + jmp(h1 + 9, h2)),                                    # slot 0: go on
              (h2, bytes.fromhex('a1') + struct.pack('<I', G_PCHITIN) + jmp(h2 + 5, h3)),
              (h3, bytes.fromhex('80b83502000000') + jmp(h3 + 7, h4)),   # multiplayer?
              (h4, bytes.fromhex('0f85') + rel32(h4, cont, 6) + jmp(h4 + 6, err))]
    return [(site, original, jmp(site, h1) + b'\x90' * 4)] + [
        (a, bytes([0xcc]) * len(c), c) for a, c in pieces]


def cave_chain(blocks, runs):
    """Place small code blocks in 15-byte int3 runs, one block per run. Each block is
    (label, items); an item is raw bytes, ('jmp', target), ('call', target) or
    ('jcc', two-byte 0f xx opcode, target). A target is a block label or an exe rva.
    Every block must end in a jmp or ret (no fall-through between runs).
    Returns (edits, {label: rva})."""
    assert len(runs) >= len(blocks)
    where = {label: runs[i] for i, (label, _) in enumerate(blocks)}
    out = []
    for label, items in blocks:
        at = where[label]
        code = b''
        for it in items:
            if isinstance(it, bytes):
                code += it
                continue
            kind, *rest = it
            tgt = rest[-1]
            tgt = where[tgt] if isinstance(tgt, str) else tgt
            here = at + len(code)
            if kind == 'jmp':
                code += b'\xe9' + rel32(here, tgt)
            elif kind == 'call':
                code += b'\xe8' + rel32(here, tgt)
            else:
                code += rest[0] + rel32(here, tgt, 6)
        assert len(code) <= 16, 'block %s is %d bytes' % (label, len(code))
        out.append((at, bytes([0xcc]) * len(code), code))
    return out, where


# Free 15-byte int3 runs for the local-Nameless-One lookup and the two patches using it.
LOCAL_TNO_RUNS = [0x12f281, 0x12f6f1, 0x130d71, 0x1346d1, 0x13c6c1, 0x13d4c1, 0x142231,
                  0x142281, 0x1423c1, 0x142711, 0x144e11, 0x149861, 0x14db31, 0x1554d1,
                  0x155ff1, 0x157251, 0x1574f1, 0x159191, 0x15a1e1, 0x15b0b1, 0x15ba11,
                  0x15d351, 0x15e4c1, 0x15fc21, 0x15fd01, 0x160a31, 0x1617a1, 0x167d61,
                  0x1683f1, 0x168601, 0x1686a1, 0x16cc11, 0x16cc61, 0x16d691, 0x16e731,
                  0x16f2f1, 0x16fbf1, 0x1721a1, 0x177351, 0x178eb1]
GET_SHARE = 0x263ed0        # cdecl (object id, &out sprite) -> al == 0 on success


def find_local_tno_blocks():
    """Subroutine 'tno': returns in eax the party member that is a Nameless One
    (Specific 2, byte [sprite+0x31]) controlled by this machine (sprite+0x3c == local
    player id [g_pChitin+0x29c]), or 0. Party ids: CInfGame+0x7698 (6 slots).
    Keeps ecx and ebx; clobbers eax, edx."""
    G_PBALDURCHITIN = 0x9bc638
    pchitin = struct.pack('<I', G_PCHITIN)
    return [
        ('tno', [bytes.fromhex('51' '53' '6a00' '31db'), ('jmp', 'tno_loop')]),  # push ecx/ebx; out=0; ebx=0
        ('tno_loop', [b'\xa1' + struct.pack('<I', G_PBALDURCHITIN), ('jmp', 'tno_l2')]),
        ('tno_l2', [bytes.fromhex('8b804c0d0000'), ('jmp', 'tno_l3')]),          # mov eax,[eax+0xd4c]
        ('tno_l3', [bytes.fromhex('54' 'ffb498' '98760000'), ('jmp', 'tno_l4')]),  # push esp; push [eax+ebx*4+0x7698]
        ('tno_l4', [('call', GET_SHARE), bytes.fromhex('83c408'), ('jmp', 'tno_l5')]),
        ('tno_l5', [bytes.fromhex('84c0'), ('jcc', b'\x0f\x85', 'tno_next'), ('jmp', 'tno_l6')]),
        ('tno_l6', [bytes.fromhex('8b0424' '80783102'), ('jmp', 'tno_l7')]),       # eax=[esp]; cmp byte [eax+0x31],2
        ('tno_l7', [('jcc', b'\x0f\x85', 'tno_next'), ('jmp', 'tno_l8')]),
        ('tno_l8', [b'\x8b\x15' + pchitin, ('jmp', 'tno_l9')]),                   # mov edx,[g_pChitin]
        ('tno_l9', [bytes.fromhex('8b929c020000'), ('jmp', 'tno_l10')]),           # mov edx,[edx+0x29c]
        ('tno_l10', [bytes.fromhex('3b503c'), ('jcc', b'\x0f\x84', 'tno_done'), ('jmp', 'tno_next')]),
        ('tno_next', [bytes.fromhex('43' '83fb06'), ('jcc', b'\x0f\x8c', 'tno_loop'), ('jmp', 'tno_none')]),
        ('tno_none', [bytes.fromhex('31c0'), ('jmp', 'tno_done')]),
        ('tno_done', [bytes.fromhex('83c404' '5b' '59' 'c3')]),                    # drop out; pop ebx/ecx; ret
    ]


def nameless_reads_dialog_items_patches():
    """Dak'kon's Unbroken Circle (and any other talking item): the item window's Use
    button (CScreenInventory::DrinkPotion, exe+0x2ac700) gives the item's owner the
    action StartDialogOverride (293). PST's CGameSprite::ExecuteAction (case at
    exe+0x36e667) hands that action to the protagonist (party slot 0, player 1's
    Nameless One) unless the actor is the protagonist. When player 2 controlled Dak'kon
    the action ran on player 2's machine, and the handoff to player 1's character (not
    controlled there) was lost: nothing happened. In multiplayer:
      - the Use button gives the action to the clicking player's own Nameless One;
      - a Nameless One reads it himself; any other actor hands it to the protagonist
        if this machine controls him, otherwise to this machine's Nameless One.
    Single player: unchanged (plus a null check before the handoff)."""
    pchitin = struct.pack('<I', G_PCHITIN)
    # ExecuteAction: cmp esi,ecx; je 0x36e727; mov eax,[ecx]; push edi; call [eax+0x74]
    a_site, a_self, a_back = 0x36e6b5, 0x36e727, 0x36e6bf
    a_orig = bytes.fromhex('3bf1746e' '8b01' '57' 'ff5074')
    # DrinkPotion: mov [ebx+8],edi; mov [ebx+4],edi (CMessageAddAction source/target id)
    b_site, b_back = 0x2ac906, 0x2ac90c
    b_orig = bytes.fromhex('897b08' '897b04')
    blocks = find_local_tno_blocks() + [
        ('a0', [bytes.fromhex('3bf1'), ('jcc', b'\x0f\x84', a_self), ('jmp', 'a1')]),  # actor is protagonist
        ('a1', [b'\xa1' + pchitin, ('jmp', 'a2')]),
        ('a2', [bytes.fromhex('80b83502000000'), ('jmp', 'a3')]),        # multiplayer?
        ('a3', [('jcc', b'\x0f\x84', 'a_hand'), ('jmp', 'a4')]),
        ('a4', [bytes.fromhex('807e3102'), ('jcc', b'\x0f\x84', 'a_self'), ('jmp', 'a5')]),  # Nameless One
        ('a5', [bytes.fromhex('85c9'), ('jcc', b'\x0f\x84', 'a_find'), ('jmp', 'a6')]),
        ('a6', [bytes.fromhex('8b909c020000'), ('jmp', 'a7')]),          # mov edx,[eax+0x29c]
        ('a7', [bytes.fromhex('3b513c'), ('jcc', b'\x0f\x84', 'a_hand'), ('jmp', 'a_find')]),  # protagonist local
        ('a_find', [('call', 'tno'), bytes.fromhex('85c0'), ('jmp', 'a_f2')]),
        ('a_f2', [('jcc', b'\x0f\x84', 'a_hand'), bytes.fromhex('8bc8'), ('jmp', 'a_hand')]),  # ecx = local TNO
        ('a_hand', [bytes.fromhex('85c9'), ('jcc', b'\x0f\x84', a_back), ('jmp', 'a_h2')]),
        ('a_h2', [bytes.fromhex('8b01' '57' 'ff5074'), ('jmp', a_back)]),  # ecx->AddAction(action)
        ('a_self', [bytes.fromhex('8bce'), ('jmp', a_self)]),            # StartDialog(self)
        ('b1', [b'\xa1' + pchitin, ('jmp', 'b2')]),
        ('b2', [bytes.fromhex('80b83502000000'), ('jmp', 'b3')]),        # multiplayer?
        ('b3', [('jcc', b'\x0f\x84', 'b_owner'), ('jmp', 'b4')]),
        ('b4', [('call', 'tno'), bytes.fromhex('85c0'), ('jmp', 'b5')]),
        ('b5', [('jcc', b'\x0f\x84', 'b_owner'), bytes.fromhex('8b4034'), ('jmp', 'b_set')]),  # eax = its id
        ('b_owner', [bytes.fromhex('8bc7'), ('jmp', 'b_set')]),          # eax = item owner (original)
        ('b_set', [bytes.fromhex('894308' '894304'), ('jmp', b_back)]),
    ]
    edits, where = cave_chain(blocks, LOCAL_TNO_RUNS)
    return [(a_site, a_orig, jmp(a_site, where['a0']) + b'\x90' * 5),
            (b_site, b_orig, jmp(b_site, where['b1']) + b'\x90')] + edits


def large_address_aware_patch(exe_path):
    """Torment.exe is 32-bit without IMAGE_FILE_LARGE_ADDRESS_AWARE, so it gets only
    2 GB of address space; long co-op sessions with many area loads can run out. Set the
    flag (FileHeader.Characteristics |= 0x20): up to 4 GB on 64-bit Windows."""
    head = open(exe_path, 'rb').read(0x400)
    off = struct.unpack_from('<I', head, 0x3c)[0] + 0x16
    ch = struct.unpack_from('<H', head, off)[0]
    assert ch == 0x103, 'unexpected PE characteristics %#x' % ch
    return [(off, struct.pack('<H', ch), struct.pack('<H', ch | 0x20))]


def maze_entrance_fallback_patch():
    """The Lady's Maze in multiplayer. Walking through a district door with LADY > 49
    makes CPlanescape::PlanescapeLeaveAreaName (exe+0x1f08a0) play the MAZE1 movie,
    strip the companions and send the protagonist to AR1900 entrance "mazeentr". In
    multiplayer the trip runs CInfGame::LeaveAreaNameMultiplayer (exe+0x266c80) on the
    host and, through the announcement, on every client. It only gets the area name and
    reads the entrance from the door (CGameTrigger+0x420), which AR1900 doesn't have:
    the trip failed and player 2's game hung. Wrap its CGameArea::GetEntryPoint call
    (exe+0x267122, thiscall, ret 0xc): if the entrance isn't found, retry with
    "mazeentr" (AR1900's only entrance; elsewhere the retry fails as before)."""
    runs = [0x8b4c1, 0x909e1, 0xb5d91, 0xb9401, 0xb9e91, 0xbaeb1, 0xbc9b1, 0xbcec1]
    site, get_entry, cstr_assign, maze = 0x267122, 0x147320, 0x3d7f10, 0x920354   # rvas; maze is a VA
    push_arg = bytes.fromhex('ff742410')                  # push [esp+0x10]
    blocks = [
        ('c0', [bytes.fromhex('51') + push_arg + push_arg, ('jmp', 'c1')]),  # keep area
        ('c1', [push_arg, ('call', get_entry), ('jmp', 'c2')]),
        ('c2', [bytes.fromhex('59' '84c0'), ('jcc', bytes.fromhex('0f85'), 'cr'), ('jmp', 'c3')]),
        ('c3', [bytes.fromhex('51' '8b4c2408' '68') + struct.pack('<I', maze), ('jmp', 'c4')]),
        ('c4', [('call', cstr_assign), bytes.fromhex('59'), ('jmp', 'c5')]),   # entrance = maze
        ('c5', [bytes.fromhex('ff74240c' 'ff74240c'), ('jmp', 'c6')]),
        ('c6', [bytes.fromhex('ff74240c'), ('call', get_entry), ('jmp', 'cr')]),
        ('cr', [bytes.fromhex('c20c00')]),                                    # ret 0xc
    ]
    out, where = cave_chain(blocks, runs)
    out.append((site, call(site, get_entry), call(site, where['c0'])))
    # It also loads the door's own area (lea eax,[esi+0x418] -> CString assign at
    # exe+0x266f3a) instead of the area it was given ([ebp+0x10], the CString's char*),
    # so the maze swap was lost and everyone went through the door as normal. Use the
    # given area; for every other door it is the same name.
    out.append((0x266f3a, bytes.fromhex('8d8618040000'), bytes.fromhex('8b4510') + bytes([0x90] * 3)))
    return out


def synced_position_is_exact_patch():
    """NPCs that stand inside scenery got shoved into walkways in multiplayer (Coax the
    giant in the Siege Tower, AR0501: his spot 857,574 is solid on the search map, so
    the walk map never lets him be placed there). CMessageSpriteUpdate::Run (exe+0x1d58fe
    ..0x1d72af, Linux 0x76cce9/0x76db18/0x76dc3f) snaps a creature to the position the
    other machine sent when it is more than a square away, via CGameSprite::JumpToPoint
    (exe+0x377170, ebp frame). JumpToPoint calls CSearchBitmap::GetNearestOpenSquare
    unless the derived stat +0xd0 is set (check at exe+0x37736f), so the receiving game
    moved the giant to the nearest open ground big enough for him: the only ramp to the
    exit. When the caller is that update handler (return address in the function; no
    other JumpToPoint call lies within 0x2000 after its start), take the no-search
    branch: the sender already placed the creature, so copy its position exactly.
    eax is free: both targets reload it first."""
    runs = [0x384651, 0x384f11, 0x386611, 0x393681]
    site, skip, resume = 0x37736f, 0x377420, 0x37737c
    update_fn_va = IMAGE_BASE + 0x1d58fe
    blocks = [
        ('s0', [bytes.fromhex('83b8d000000000'), ('jmp', 's1')]),         # cmp [eax+0xd0],0
        ('s1', [('jcc', bytes.fromhex('0f85'), skip), bytes.fromhex('8b4504'), ('jmp', 's2')]),
        ('s2', [b'\x2d' + struct.pack('<I', update_fn_va), bytes.fromhex('c1e80d'), ('jmp', 's3')]),
        ('s3', [('jcc', bytes.fromhex('0f84'), skip), ('jmp', resume)]),
    ]
    out, where = cave_chain(blocks, runs)
    out.append((site, bytes.fromhex('83b8d0000000000f85a4000000'),
                jmp(site, where['s0']) + b'\x90' * 8))
    return out


def area_skips_orphans_patch():
    """Crash on player 2's machine entering the Dreambuilder's dream (AR3017, dump
    2026-11-14): CGameArea::AIUpdate (exe+0x1427a0) ran CGameSprite::AIUpdate on a party
    member whose area pointer (object+0x14) was NULL; ProcessEffectList ->
    CheckStatsChange -> SetVisualRange (exe+0x389d10) then read the area's visibility
    map at NULL+0x898. Entering AR3017 strips everyone but the Nameless Ones from the
    party (PlanescapeLeaveAreaName), and during that trip the client still had a sprite
    listed in an area it had already left. Both AIUpdate calls in the area's object loops
    (exe+0x1433d3, exe+0x1436ab: mov ecx,[ebp-8]; mov eax,[ecx]; call [eax+0xc]) now skip
    an object with no area; it gets updated again once it is placed in one."""
    out = []
    runs = [0x19a571, 0x1af221, 0x1bb6b1, 0x1c2121]
    orig = bytes.fromhex('8b4df8' '8b01' 'ff500c')
    for k, (site, back) in enumerate([(0x1433d3, 0x1433db), (0x1436ab, 0x1436b3)]):
        a, b = 'o%da' % k, 'o%db' % k
        blocks = [
            (a, [bytes.fromhex('8b4df8' '83791400'), ('jmp', b)]),      # cmp [obj+0x14],0
            (b, [bytes.fromhex('7405' '8b01' 'ff500c'), ('jmp', back)]),  # je skip; obj->AIUpdate()
        ]
        edits, where = cave_chain(blocks, runs[2 * k:2 * k + 2])
        out += edits + [(site, orig, jmp(site, where[a]) + b'\x90' * 3)]
    # SetVisualRange itself (also reached from the inventory screen etc.): with no area,
    # only store the new range, as it already does for creatures without a portrait
    # (exe+0x389d3c); the party branch at 0x389d50 would read the NULL area's map.
    site, short_path, back = 0x389d50, 0x389d3c, 0x389d57
    load = bytes.fromhex('0fb68390380000')                           # movzx eax,byte [ebx+0x3890]
    blocks = [
        ('v0', [bytes.fromhex('837b1400'), ('jcc', bytes.fromhex('0f84'), short_path), ('jmp', 'v1')]),
        ('v1', [load, ('jmp', back)]),
    ]
    edits, where = cave_chain(blocks, [0x1ca611, 0x1d0a41])
    return out + edits + [(site, load, jmp(site, where['v0']) + b'\x90' * 2)]


def companions_return_to_owner_patch():
    """After the Dreambuilder's dream (and the tomb, maze and fortress), player 2's
    companions came back under player 1's control. On the host, CGameSprite::LeaveParty
    (exe+0x37ba29) and JoinParty (exe+0x3769bd) both call
    CMultiplayerSettings::SetCharacterControlledByPlayer(slot, player 0), so a companion
    that the area strip removed and the area script re-added belonged to the host.
    LeaveParty now records (object id, controlling network id
    [CInfGame+0x5cc0+slot*4]) in an 8-entry table in the unused tail of the .data
    section's last page (zero at load). JoinParty looks the companion up, turns the
    network id back into a player number (CNetwork::GetPlayerID, exe+0x3e29b0, for
    players 0..5) and passes that player instead of 0; no entry, or that player has
    gone: player 0 as before. Only the host runs either call; single player: unchanged."""
    tbl = 0x400000 + 0x616bf80                      # VA; .data VirtualSize ends 0x616b501
    t0, t4 = struct.pack('<I', tbl), struct.pack('<I', tbl + 4)
    get_player_id = 0x3e29b0
    runs = [0x301631, 0x304661, 0x3046e1, 0x305311, 0x30bd01, 0x30f2c1, 0x30f951,
            0x310321, 0x310371, 0x310541, 0x3105f1, 0x310701, 0x3107b1, 0x310801,
            0x311601, 0x314cf1, 0x319751, 0x319f01, 0x31b641, 0x31cdb1, 0x31fd31,
            0x31fde1, 0x3254b1, 0x325681, 0x327ca1, 0x3292e1, 0x329f41, 0x32f071,
            0x32f641, 0x331301]
    blocks = [
        # LeaveParty, host path: eax = slot (ax), esi = g_pBaldurChitin, [ebp-0x5c] = id
        ('lv', [bytes.fromhex('8bbe4c0d0000' '0fbfc8'), ('jmp', 'lv1')]),  # edi=CInfGame; ecx=slot
        ('lv1', [bytes.fromhex('8b948fc05c0000'), ('jmp', 'lv2')]),        # edx = controller net id
        ('lv2', [bytes.fromhex('8b4da4' '50' '31c0'), ('jmp', 'lv_loop')]),  # ecx = id; save slot
        ('lv_loop', [bytes.fromhex('390cc5') + t0, ('jmp', 'lv_l2')]),     # same creature?
        ('lv_l2', [('jcc', b'\x0f\x84', 'lv_store'), ('jmp', 'lv_l3')]),
        ('lv_l3', [bytes.fromhex('833cc5') + t0 + b'\x00', ('jmp', 'lv_l4')]),  # free entry?
        ('lv_l4', [('jcc', b'\x0f\x84', 'lv_store'), ('jmp', 'lv_l5')]),
        ('lv_l5', [bytes.fromhex('40' '83f808'), ('jcc', b'\x0f\x8c', 'lv_loop'), ('jmp', 'lv_full')]),
        ('lv_full', [bytes.fromhex('31c0'), ('jmp', 'lv_store')]),        # table full: reuse 0
        ('lv_store', [bytes.fromhex('890cc5') + t0, ('jmp', 'lv_s2')]),
        ('lv_s2', [bytes.fromhex('8914c5') + t4, ('jmp', 'lv_s3')]),
        ('lv_s3', [bytes.fromhex('58'), ('jmp', 0x37ba17)]),               # restore slot, go on
        # JoinParty, host path: ebx = sprite, edi = slot; eax/ecx/edx/esi free here
        ('rj', [bytes.fromhex('8b4334' '31c9'), ('jmp', 'rj_loop')]),      # eax = id; ecx = 0
        ('rj_loop', [bytes.fromhex('3904cd') + t0, ('jmp', 'rj_l2')]),
        ('rj_l2', [('jcc', b'\x0f\x84', 'rj_hit'), ('jmp', 'rj_next')]),
        ('rj_next', [bytes.fromhex('41' '83f908'), ('jcc', b'\x0f\x8c', 'rj_loop'), ('jmp', 'rj_none')]),
        ('rj_hit', [bytes.fromhex('8b14cd') + t4, ('jmp', 'rj_h2')]),     # edx = saved net id
        ('rj_h2', [bytes.fromhex('31c0' '8904cd') + t0, ('jmp', 'rj_h3')]),  # free the entry
        ('rj_h3', [bytes.fromhex('85d2'), ('jcc', b'\x0f\x84', 'rj_none'), ('jmp', 'rj_c0')]),
        ('rj_c0', [bytes.fromhex('52' '31f6'), ('jmp', 'rj_c1')]),         # [esp] = net id; esi = 0
        ('rj_c1', [b'\x8b\x0d' + struct.pack('<I', G_PCHITIN), ('jmp', 'rj_c2')]),
        ('rj_c2', [bytes.fromhex('81c1c4010000' '56'), ('jmp', 'rj_c3')]),  # ecx = CNetwork; push n
        ('rj_c3', [('call', get_player_id), bytes.fromhex('3b0424'), ('jmp', 'rj_c4')]),
        ('rj_c4', [('jcc', b'\x0f\x84', 'rj_found'), ('jmp', 'rj_c5')]),
        ('rj_c5', [bytes.fromhex('46' '83fe06'), ('jcc', b'\x0f\x8c', 'rj_c1'), ('jmp', 'rj_gone')]),
        ('rj_found', [bytes.fromhex('5a' '89f2'), ('jmp', 'rj_push')]),    # edx = player number
        ('rj_gone', [bytes.fromhex('5a'), ('jmp', 'rj_none')]),
        ('rj_none', [bytes.fromhex('31d2'), ('jmp', 'rj_push')]),
        ('rj_push', [bytes.fromhex('6a00' '6a00' '52' 'a1') + struct.pack('<I', 0x9bc638),
                     ('jmp', 0x3769ae)]),
    ]
    assert len(runs) >= len(blocks)
    out, where = cave_chain(blocks, runs)
    out.append((0x37ba11, bytes.fromhex('8bbe4c0d0000'), jmp(0x37ba11, where['lv']) + b'\x90'))
    out.append((0x3769a3, bytes.fromhex('a1') + struct.pack('<I', 0x9bc638),
                jmp(0x3769a3, where['rj'])))
    return out


def fortress_deaths_host_only_patch():
    """Fortress of Regrets: player 2's deaths ended the run. The death effect handler
    (exe+0x174b80, esi = dying sprite) picks its Nameless One path by script name, and
    player 2 is also "Nameless". That path adds 1 to Death_Fortress in AR1200/AR1201
    (Game_Over = 4 past Fortress_Death_Counter) and sets Game_Over = 4 outright in
    AR1203/AR1204. In multiplayer, only the protagonist (CInfGame::GetProtagonistId,
    exe+0x263640) now reaches that block (exe+0x174dde); everyone else jumps past it
    to exe+0x174f08. Single player: unchanged."""
    site, back, skip = 0x174dde, 0x174de3, 0x174f08
    load = b'\xa1' + struct.pack('<I', 0x9b356c)                  # mov eax,[0x9b356c]
    a = [0x14c03, 0x2b603, 0x2b982, 0x2bb43, 0x2bb74, 0x2bca4, 0x2bd14, 0x2bdd2, 0x2be03]
    pieces = [
        (a[0], b'\x8b\x15' + struct.pack('<I', G_PCHITIN) + jmp(a[0] + 6, a[1])),
        (a[1], bytes.fromhex('80ba3502000000') + jmp(a[1] + 7, a[2])),   # multiplayer?
        (a[2], b'\x0f\x84' + rel32(a[2], a[8], 6) + jmp(a[2] + 6, a[3])),
        (a[3], b'\x8b\x15' + struct.pack('<I', 0x9bc638) + jmp(a[3] + 6, a[4])),
        (a[4], bytes.fromhex('8b8a4c0d0000') + jmp(a[4] + 6, a[5])),     # ecx = CInfGame
        (a[5], call(a[5], 0x263640) + jmp(a[5] + 5, a[6])),
        (a[6], bytes.fromhex('3b4634') + jmp(a[6] + 3, a[7])),           # protagonist?
        (a[7], b'\x0f\x85' + rel32(a[7], skip, 6) + jmp(a[7] + 6, a[8])),
        (a[8], load + jmp(a[8] + 5, back)),
    ]
    return [(site, load, jmp(site, a[0]))] + [(p, b'\xcc' * len(c), c) for p, c in pieces]


def object_add_missing_creature_patch():
    """CBaldurMessage::OnObjectAdd (exe+0x10b650) on a joining client: when the creature
    file the host announced doesn't exist, the engine substitutes "DIALOGMO", a Baldur's
    Gate file PST doesn't ship, and builds a sprite from a NULL resource (crash at
    exe+0x35316c, dump 2026-11-27 in AR1204). Happens for characters that only live in
    the host's save ('*' names: companions outside the party). Ignore the message
    instead: restore this (edi), clear the busy flag, leave through the cleanup exit.
    Before dropping it, print the resref with OutputDebugStringA (import thunk
    exe+0x5151fc, visible in DbgView) so field reports name the missing creature."""
    site = 0x10b955
    old = bytes.fromhex('68608691008d8d10ffffffe8abc52c00')
    iat = 0x5151fc                       # OutputDebugStringA thunk (RVA)
    str_run = 0x30e21                   # 'COOPMISS \0\n\0' lives here (never executed)
    blocks = [
        ('r0', [b'\xb8' + struct.pack('<I', str_run), ('call', 'subb'), ('jmp', 'r1')]),
        ('r1', [b'\x8b\x85' + struct.pack('<i', -0xf0), ('call', 'suba'), ('jmp', 'r2')]),
        ('r2', [b'\xb8' + struct.pack('<I', str_run + 11), ('call', 'subb'), ('jmp', 'r3')]),
        ('r3', [bytes.fromhex('8b7dc0c60700'), ('jmp', 0x10bd0d)]),           # the drop
        ('suba', [bytes.fromhex('8b0050') + b'\xff\x15' + struct.pack('<I', iat) + b'\xc3']),
        ('subb', [b'\x50' + b'\xff\x15' + struct.pack('<I', iat) + b'\xc3']),
    ]
    runs = [0x2c171, 0x36e40, 0x2ce81, 0x2e201, 0x2e2d1, 0x2e3f1]
    edits, _ = cave_chain(blocks, runs)
    edits.append((str_run, b'\xcc' * 13, b'COOPMISS \0\n\0' + b'\xcc' * 2))
    return [(site, old, jmp(site, runs[0]) + b'\x90' * (len(old) - 5))] + edits


# Spare space at the end of .rdata (raw section is 0x1a2 bytes larger than its virtual
# size, all zero). main() grows the virtual size and marks the section executable so
# larger code caves fit there; see grow_rdata_section.
RDATA_SLACK = 0x5b0660


def pst_spells_fire_message_patch():
    """PST casts go through its own CGameSprite::SpellPST / SpellPointPST and
    CGameAIBase::ForceSpellPST / ForceSpellPointPST (exe+0x38c150, 0x38f120, 0x137d10,
    0x139820). Unlike the Baldur's Gate versions they never send CMessageFireProjectile,
    so in multiplayer the other players got the damage but no projectile: no animation,
    no sound, caster and targets standing still. Each of the four ends in
    `push [esi+0x14]; call <projectile>->Fire` (vtable+0x68); route those through a
    thunk that, in multiplayer, first queues the message exactly like CGameSprite::Spell
    does (new 0x20; CMessageFireProjectile(type, target, &point, height, caster, caster)
    at exe+0x1c5e90; CMessageHandler::AddMessage exe+0x1c6ba0), then fires as before.
    The receiving side (CMessageFireProjectile::Run, exe+0x1d2640) already exists and
    ignores the message on the caster's own machine. Single player: unchanged."""
    cave = RDATA_SLACK
    c = bytearray()
    def rel(target):                      # rel32 for a 5-byte call/jmp ending at len(c)+4
        return struct.pack('<i', target - (cave + len(c) + 4))
    c += bytes.fromhex('5a' 'ff7614' '52')                 # pop edx; push [esi+0x14]; push edx
    c += b'\xa1' + struct.pack('<I', G_PCHITIN)            # mov eax,[g_pChitin]
    c += bytes.fromhex('80b83502000001')                   # cmp byte [eax+0x235],1
    c += b'\x75\x00'; jne_at = len(c) - 1                  # jne fire
    c += bytes.fromhex('51' '6a20') + b'\xe8'; c += rel(0x4bcdb7)   # push ecx; new(0x20)
    c += bytes.fromhex('83c404' '85c0') + b'\x74\x00'; jz_at = len(c) - 1
    c += bytes.fromhex('8b0c24' '0fb75148')                # ecx = projectile; edx = its type
    c += bytes.fromhex('ff74240c' 'ff742410' 'ff742424')   # caster, caster, height
    c += bytes.fromhex('8d4c2420' '51' 'ff742420' '52')    # &point, target, type
    c += bytes.fromhex('8bc8') + b'\xe8'; c += rel(0x1c5e90)        # message constructor
    c += bytes.fromhex('6a00' '50') + b'\x8b\x0d' + struct.pack('<I', 0x9bc638)
    c += bytes.fromhex('81c1a0110000') + b'\xe8'; c += rel(0x1c6ba0)  # AddMessage(msg, 0)
    c[jz_at] = len(c) - (jz_at + 1)
    c += b'\x59'                                           # pop ecx
    c[jne_at] = len(c) - (jne_at + 1)
    c += bytes.fromhex('8b01' 'ff6068')                    # mov eax,[ecx]; jmp [eax+0x68]
    edits = [(cave, b'\x00' * len(c), bytes(c))]
    for site, old in ((0x1386c2, 'ff7614ff5068'), (0x13a0f4, 'ff7614ff5068'),
                      (0x38d396, 'ff7614ff10'), (0x390016, 'ff7614ff5368')):
        old = bytes.fromhex(old)
        edits.append((site, old, call(site, cave) + b'\x90' * (len(old) - 5)))
    return edits


def any_nameless_opens_trigger_dialog_patch():
    """The third slot-0 check on "use" spots with a dialog (after
    any-player-uses-dialog-trigger and any-player-starts-trigger-dialog): the
    TriggerWalkTo action (329, CGameAIBase::ExecuteAction case at exe+0x126c17) only
    calls CGameTrigger::Dialogue when the character who walked there is party slot 0
    (exe+0x126ce9: cmp eax,[esi+0x34]; jne skip). Player 2 clicked a Fortress relic,
    walked up to it and nothing happened. In multiplayer let any Nameless One (sprite
    +0x31 == 2) through. Single player: unchanged."""
    site, go, skip = 0x126ce9, 0x126cee, 0x126cfa
    old = bytes.fromhex('3b4634' '750c')
    cave = RDATA_SLACK + 0x100
    c = bytearray()
    def jcc(op, target):
        return op + struct.pack('<i', target - (cave + len(c) + len(op) + 4))
    c += bytes.fromhex('3b4634'); c += jcc(b'\x0f\x84', go)        # slot 0: as before
    c += b'\xa1' + struct.pack('<I', G_PCHITIN) + bytes.fromhex('80b83502000000')
    c += jcc(b'\x0f\x84', skip)                                    # single player
    c += bytes.fromhex('807e3102'); c += jcc(b'\x0f\x84', go)      # a Nameless One
    c += jcc(b'\xe9', skip)
    return [(site, old, jmp(site, cave)), (cave, b'\x00' * len(c), bytes(c))]


def ending_requests_client_signal_patch():
    """The ending never started in multiplayer. The last script runs QuitGame, which
    sets Game_Over = 6; CPlanescape::HandleGameOverConditions (exe+0x1ee690, polled by
    the world screen) answers by setting the world screen's end-credits flag (+0xa80,
    exe+0x1ee7af). CScreenWorld::AsynchronousUpdate then waits for every client to
    send SIGNAL_END_GAME before it plays the movies, but only
    CScreenWorld::ReadyEndCredits (exe+0x2d7010, the BG EndCredits() action) asks the
    clients for that signal, so the host waited forever. On a multiplayer host, the
    first time the flag would be set, call ReadyEndCredits(0) instead: it sends the
    request and sets the flag. Single player and joined clients: unchanged."""
    site, back = 0x1ee7af, 0x1ee7b5
    old = bytes.fromhex('8b828c0d0000')                    # mov eax,[edx+0xd8c]
    cave = RDATA_SLACK + 0x130
    c = bytearray()
    def jne_back():
        return b'\x0f\x85' + struct.pack('<i', back - (cave + len(c) + 6))
    c += old
    c += b'\x8b\x0d' + struct.pack('<I', G_PCHITIN)
    c += bytes.fromhex('80b93502000001'); c += jne_back()          # multiplayer
    c += bytes.fromhex('80b93602000001'); c += jne_back()          # and hosting
    c += bytes.fromhex('80b8800a000000'); c += jne_back()          # not asked yet
    c += bytes.fromhex('6a00' '8bc8') + b'\xe8'
    c += struct.pack('<i', 0x2d7010 - (cave + len(c) + 4))         # ReadyEndCredits(0)
    c += b'\xa1' + struct.pack('<I', 0x9bc638) + bytes.fromhex('8b808c0d0000')
    c += b'\xe9' + struct.pack('<i', back - (cave + len(c) + 5))
    # Once the signals are in, CScreenWorld::AsynchronousUpdate (exe+0x2ca649) selects
    # the start screen for the credits and queues the ending movies
    # (CPlanescape::PlayEndCredits, exe+0x1f18d0). In multiplayer it then logged out,
    # switched to the connection screen with "session terminated" and closed the
    # session, so nothing played; and a machine that is still hosting skips the movies.
    # Rewrite exe+0x2ca6ae..0x2ca747: in multiplayer log out and close the session
    # first (no screen switch), then queue the movies as in single player.
    site2, end2 = 0x2ca6ae, 0x2ca747
    b = bytearray()
    def rel(target, n):                 # rel32 for an n-byte insn ending at len(b)+n
        return struct.pack('<i', target - (site2 + len(b) + n))
    b += b'\xa1' + struct.pack('<I', G_PCHITIN) + bytes.fromhex('80b83502000001')
    b += b'\x75\x00'; j_play = len(b) - 1
    b += b'\x8b\x0d' + struct.pack('<I', 0x9bc638) + bytes.fromhex('8b89940d0000')
    b += b'\xe8' + rel(0x2b7a70, 5)                         # CScreenMultiPlayer::Logout
    b += b'\xa1' + struct.pack('<I', 0x9bc638) + bytes.fromhex('8b88940d0000')
    b += bytes.fromhex('c781dc06000000000000')
    b += b'\x8b\x0d' + struct.pack('<I', G_PCHITIN) + bytes.fromhex('6a01' '8d89c4010000')
    b += b'\xe8' + rel(0x3e2310, 5)                         # CNetwork::CloseSession(1)
    b += b'\xa1' + struct.pack('<I', 0x9bc638) + bytes.fromhex('c680ab10000000')
    b[j_play] = len(b) - (j_play + 1)
    b += bytes.fromhex('833d9477a10003') + b'\x75\x00'; j1 = len(b) - 1
    b += b'\x8b\x0d' + struct.pack('<I', 0x9bcbe0) + bytes.fromhex('85c9') + b'\x74\x00'; j2 = len(b) - 1
    b += b'\xe8' + rel(0x1f18d0, 5)                         # PlayEndCredits
    b[j1] = len(b) - (j1 + 1); b[j2] = len(b) - (j2 + 1)
    b += b'\xe9' + rel(end2, 5)
    assert len(b) <= end2 - site2
    old2 = bytes.fromhex(
        '833d9477a10003750f8b0de0cb9b0085c97405e80a72f2ffa134c69b0080b835020000017573'
        '8b0d38c69b008b89940d0000e88bd3feffa138c69b006a008b88940d0000c781dc0600000000'
        '0000e8eff7feffa138c69b008b88bc010000ffb0980d00008b11ff52288b0d38c69b008b8998'
        '0d0000e82895fcff8b0d34c69b006a018d89c4010000e8d57b1100a138c69b00c680ab100000'
        '00')
    assert len(old2) == end2 - site2
    new2 = bytes(b) + b'\xcc' * (len(old2) - len(b))
    return [(site, old, jmp(site, cave) + b'\x90'), (cave, b'\x00' * len(c), bytes(c)),
            (site2, old2, new2)]


def cutscene_scroll_explores_patch():
    """Cutscenes that play somewhere the party hasn't been (Ravel and the Transcendent
    One in AR0610, the companion scenes in the Fortress) reveal the spot with the script
    action ExploreMapChunk, which only runs on the host (exe+0x12a341 ->
    CVisibilityMap::SetRegionExplored exe+0x246bf0). The camera move that follows is
    networked (CMessageStartScroll), so the other players looked at the right place but
    saw only fog: sound, no actors. In CMessageStartScroll::Run (exe+0x1d6d90), while
    cutscene mode is on (CInfGame+0x823c), also mark a 1000-pixel region around the
    camera's destination (message +0x18/+0x1c) explored and switch off fog and sprite
    dithering (CInfGame+0x96cc / +0x96d0: the script's DisableFogDither and
    DisableSpriteDither, also host-only, without which the actors stay hidden). Both
    go back on when cutscene mode ends (CMessageCutSceneModeStatus::Run clearing the
    flag at exe+0x1d12b2). Outside cutscenes: unchanged."""
    site, back = 0x1d6ec9, 0x1d6ecf
    old = bytes.fromhex('8b8ef4040000')                    # mov ecx,[esi+0x4f4]
    cave = RDATA_SLACK + 0x70
    c = bytearray()
    c += b'\xa1' + struct.pack('<I', 0x9bc638) + bytes.fromhex('8b804c0d0000')   # eax = CInfGame
    c += bytes.fromhex('83b83c82000000') + b'\x74\x00'; j1 = len(c) - 1   # not in a cutscene
    c += bytes.fromhex('c780cc96000000000000' 'c780d096000000000000')     # dither off, like the host
    c += bytes.fromhex('80bee301000000') + b'\x74\x00'; j2 = len(c) - 1   # area has no fog map
    c += bytes.fromhex('6a00' '68e8030000' 'ff771c' 'ff7718')             # mode 0, radius 1000, y, x
    c += bytes.fromhex('8d8e98080000') + b'\xe8'
    c += struct.pack('<i', 0x246bf0 - (cave + len(c) + 4))
    c[j1] = len(c) - (j1 + 1); c[j2] = len(c) - (j2 + 1)
    c += old + b'\xe9'
    c += struct.pack('<i', back - (cave + len(c) + 4))
    site2, back2 = 0x1d12b2, 0x1d12bc
    old2 = bytes.fromhex('c7803c82000000000000')           # mov dword [eax+0x823c],0
    cave2 = RDATA_SLACK + 0xd0
    c2 = old2 + bytes.fromhex('c780cc96000001000000' 'c780d096000001000000')
    c2 += b'\xe9' + struct.pack('<i', back2 - (cave2 + len(c2) + 5))
    return [(site, old, jmp(site, cave) + b'\x90'), (cave, b'\x00' * len(c), bytes(c)),
            (site2, old2, jmp(site2, cave2) + b'\x90' * 5), (cave2, b'\x00' * len(c2), c2)]


def any_nameless_death_rebirth_patch():
    """Any Nameless One's death runs PST's death-and-wake-up sequence, not only the
    protagonist's. Player 2 used to die like a companion (the mod raised him on the spot).

    1. Gate. The death effect handler (exe+0x174b80, esi = dying sprite) calls
       CInfGame::ReadyCharacterTerminationSequence (exe+0x26e620) in multiplayer only if
       the dying sprite is the protagonist ([CInfGame+0x7680]) and this is the host
       ([g_pBaldurChitin+0x236]). Now also for any other Nameless One (sprite class byte
       +0x31 == 2) on the host: his object id goes to DEAD_ID first.
    2. CScreenWorld::StartDeath (exe+0x2d8e60) takes CInfGame::GetProtagonistId
       (exe+0x263640) as the one to wake up; that call now returns DEAD_ID if set (and
       clears it), so CGameArea::HandleNamelessDeath (exe+0x14a4b0) moves the whole
       party to the wake-up spot for that Nameless One, as it does for player 1. Its own
       revive does not reach player 2's character (controlled on the joiner's PC); the
       area-script rule from rebirth.py (COOPREZ) revives him under the fade.
    3. Ready... sends CMessageCutSceneModeStatus(on) to every player, but nothing sent
       "off" after the wake-up: the joiner stayed in cutscene mode without an interface
       (seen after every host death since 0.2x). After HandleNamelessDeath succeeds in
       multiplayer, the host now sends CMessageCutSceneModeStatus(off) (vtable 0x919020,
       new 0x10, CMessageHandler::AddMessage exe+0x1c6ba0), like EndCutSceneMode does.
    Single player: unchanged (the gate edit is in the multiplayer branch; DEAD_ID stays 0)."""
    dead_id = 0x400000 + 0x616bff0     # .data tail (zero at load), after the companion table
    d = struct.pack('<I', dead_id)
    ff1 = 0x174ff1                     # after the Ready call
    ready, get_prot, hnd = 0x26e620, 0x263640, 0x14a4b0
    new, add_message = 0x4bcdb7, 0x1c6ba0
    s_piece, h_pop = 0x5b07e0, 0x5b07f8   # last free bytes of the .rdata slack
    runs = [0x385d1, 0x40841, 0x4d651, 0x5a721, 0x67761, 0xbde71, 0xbf301, 0xc2351,
            0xc6751, 0xc6991, 0xc8c51, 0xd3581, 0xd6701, 0xda401, 0xda781, 0xdb261,
            0xddb41, 0xe01b1, 0xe1f71, 0xe4f41, 0xe5a61, 0x32b091, 0x401561]
    blocks = [
        # gate (replaces the multiplayer branch at exe+0x174fb6)
        ('g1', [bytes.fromhex('8b1538c69b00' '8b4634'), ('jmp', 'g2')]),  # edx=BaldurChitin; eax=id
        ('g2', [bytes.fromhex('8b8a4c0d0000'), ('jmp', 'g3')]),          # ecx = CInfGame
        ('g3', [bytes.fromhex('80ba3602000001'), ('jmp', 'g4')]),        # host?
        ('g4', [('jcc', b'\x0f\x85', ff1), ('jmp', 'g5')]),
        ('g5', [bytes.fromhex('3b8180760000'), ('jmp', 'g6')]),          # protagonist?
        ('g6', [('jcc', b'\x0f\x84', 'g_prot'), ('jmp', 'g7')]),
        ('g7', [bytes.fromhex('807e3102'), ('jcc', b'\x0f\x85', ff1), ('jmp', 'g8')]),  # Nameless?
        ('g8', [b'\xa3' + d, ('jmp', 'g_call')]),                        # DEAD_ID = id
        ('g_prot', [b'\xc7\x05' + d + b'\x00' * 4, ('jmp', 'g_call')]),  # protagonist: DEAD_ID = 0
        ('g_call', [('call', ready), ('jmp', ff1)]),
        # HandleNamelessDeath wrapper (stack: ret, sprite)
        ('h1', [bytes.fromhex('ff742404'), ('call', hnd), ('jmp', 'h2')]),
        ('h2', [bytes.fromhex('50' '85c0'), ('jcc', b'\x0f\x84', h_pop), ('jmp', 'h3')]),
        ('h3', [b'\x8b\x15' + struct.pack('<I', G_PCHITIN), ('jmp', 'h4')]),
        ('h4', [bytes.fromhex('80ba3502000001'), ('jmp', 'h5')]),        # multiplayer?
        ('h5', [('jcc', b'\x0f\x85', h_pop), b'\x6a\x10', ('jmp', 'h6')]),
        ('h6', [('call', new), bytes.fromhex('83c404'), ('jmp', 'h7')]),
        ('h7', [bytes.fromhex('85c0'), ('jcc', b'\x0f\x84', h_pop), ('jmp', 'h8')]),
        ('h8', [bytes.fromhex('c70020909100'), ('jmp', 'h9')]),          # CMessageCutSceneModeStatus
        ('h9', [bytes.fromhex('8b4c2408' '8b4934'), ('jmp', 'h10')]),    # ecx = sprite id
        ('h10', [bytes.fromhex('894804' '894808' 'c6400c00'), ('jmp', 'h11')]),  # ids; off
        ('h11', [bytes.fromhex('8b0d38c69b00' '6a00' '50'), ('jmp', 'h12')]),
        ('h12', [bytes.fromhex('81c1a0110000'), ('jmp', 'h13')]),        # ecx = message handler
        ('h13', [('call', add_message), ('jmp', h_pop)]),
    ]
    edits, where = cave_chain(blocks, runs)
    s = b'\xa1' + d + b'\x85\xc0' + b'\x0f\x84' + rel32(s_piece + 7, get_prot, 6)
    s += b'\xc7\x05' + d + b'\x00' * 4 + b'\xc3'       # DEAD_ID = 0; return it
    assert s_piece + len(s) <= h_pop
    pop = bytes.fromhex('58' 'c20400')                 # pop eax; ret 4
    return edits + [
        (0x174fb6, bytes.fromhex('8b1538c69b00'), jmp(0x174fb6, where['g1']) + b'\x90'),
        (0x2d8ee4, bytes.fromhex('e857a7f8ff'), call(0x2d8ee4, s_piece)),
        (0x2d8f02, bytes.fromhex('e8a915e7ff'), call(0x2d8f02, where['h1'])),
        (s_piece, b'\x00' * len(s), s),
        (h_pop, b'\x00' * len(pop), pop),
    ]


PATCHES = {
    # (the old 'nameless-disguise-null-slot' cave is replaced by the null-item guards
    # below, which cover the same empty slot inside CItem::Unequip/Equip themselves)
    'mp-container-no-stoptime': container_time_patch(
        0x2d8ca0, bytes.fromhex('e83b95f6ffc6839c00000001'), 0x2d8cac, TEXT_SLACK),
    'mp-container-no-starttime': container_time_patch(
        0x2db30a, bytes.fromhex('e8816ef6ffc6869c00000000'), 0x2db316, TEXT_SLACK + 0xc4),
    **{name: null_this_guard(*args) for name, args in ITEM_GUARDS.items()},
    **more_item_guards(),
    'special-slot-selection': special_slot_selection_patch(),
    'anim-color-default': anim_color_default_patch(),
    'palette-index-clamp': palette_clamp_patch(),
    'reform-party-null-area': reform_party_null_area_patch(),
    'joiner-own-dialog': joiner_own_dialog_patch(),
    'keep-players-in-party': keep_players_in_party_patches(),
    'any-player-uses-dialog-trigger': any_player_uses_dialog_trigger_patch(),
    'nameless-never-leaves-party': nameless_never_leaves_party_patch(),
    'any-player-starts-trigger-dialog': any_player_starts_trigger_dialog_patch(),
    'nameless-reads-dialog-items': nameless_reads_dialog_items_patches(),
    'maze-entrance-fallback': maze_entrance_fallback_patch(),
    # Marker so the mod's Lua can tell TormentCoop.exe from plain Torment.exe (which
    # crashes in multiplayer): CScreenConnection::ClearSessions / InitializeSessionData
    # run this Lua string when the multiplayer screens open. mp_sessions_jid is only
    # used by the dead online lobby. M_COOP.lua checks mp_sessions_jid[1] == 1.
    'synced-position-is-exact': synced_position_is_exact_patch(),
    'area-skips-orphans': area_skips_orphans_patch(),
    'companions-return-to-owner': companions_return_to_owner_patch(),
    'fortress-deaths-host-only': fortress_deaths_host_only_patch(),
    'object-add-missing-creature': object_add_missing_creature_patch(),
    'pst-spells-fire-message': pst_spells_fire_message_patch(),
    'cutscene-scroll-explores': cutscene_scroll_explores_patch(),
    'any-nameless-opens-trigger-dialog': any_nameless_opens_trigger_dialog_patch(),
    'ending-requests-client-signal': ending_requests_client_signal_patch(),
    'any-nameless-death-rebirth': any_nameless_death_rebirth_patch(),
    'coop-exe-marker': [(0x52a7b4, b'mp_sessions_jid = {}', b'mp_sessions_jid={1} ')],
    # Nameless One disguise (CGameAnimationTypePlanescapeCharacter::SetDisguise, run
    # from CGameArea::OnActivation) unequips/equips the selected weapon slot without
    # checking for an empty slot. On a joining client that slot is empty -> NULL
    # CItem -> crash reading [0x8]. Skip Unequip/Equip when the slot is empty.
    'disguise-null-unequip': call_cave_patch(
        site=0x3109f7, original=bytes.fromhex('8b0c81e84128ebff'),
        cave=0x2df30, slot_load=bytes.fromhex('8b0c81'), callee=0x1c3240, ret_bytes=0x10),
    'disguise-null-equip': call_cave_patch(
        site=0x310a18, original=bytes.fromhex('8b0c99e8d0d0eaff'),
        cave=0x2f070, slot_load=bytes.fromhex('8b0c99'), callee=0x1bdaf0, ret_bytes=0x0c),
}


def rva_to_offset(data, rva):
    pe = struct.unpack_from('<I', data, 0x3c)[0]
    nsec = struct.unpack_from('<H', data, pe + 6)[0]
    opt = struct.unpack_from('<H', data, pe + 20)[0]
    sec = pe + 24 + opt
    if rva < struct.unpack_from('<I', data, sec + 12)[0]:   # PE headers: rva == file offset
        return rva
    for i in range(nsec):
        vsize, va, raw_size, raw_ptr = struct.unpack_from('<IIII', data, sec + i * 40 + 8)
        if va <= rva < va + max(vsize, raw_size):
            return raw_ptr + rva - va
    raise ValueError('rva %#x not in any section' % rva)


def grow_text_section(data):
    """Set .text VirtualSize = SizeOfRawData so the spare raw bytes (our code caves at
    TEXT_SLACK) are mapped. Refuses if the header is not the expected v3.1.4 one."""
    pe = struct.unpack_from('<I', data, 0x3c)[0]
    opt = struct.unpack_from('<H', data, pe + 20)[0]
    sec = pe + 24 + opt
    assert data[sec:sec + 5] == b'.text', 'first section is not .text'
    vsize, va, raw_size = struct.unpack_from('<III', data, sec + 8)
    if (vsize, va, raw_size) != (0x51370c, 0x1000, 0x513800):
        sys.exit('unexpected .text header (%#x %#x %#x); is this PST:EE v3.1.4?' % (vsize, va, raw_size))
    struct.pack_into('<I', data, sec + 8, raw_size)


def grow_rdata_section(data):
    """Set .rdata VirtualSize = SizeOfRawData and make it executable so the zero bytes
    at its end (RDATA_SLACK) can hold code. Refuses on an unexpected header."""
    pe = struct.unpack_from('<I', data, 0x3c)[0]
    opt = struct.unpack_from('<H', data, pe + 20)[0]
    sec = pe + 24 + opt + 40
    assert data[sec:sec + 6] == b'.rdata', 'second section is not .rdata'
    vsize, va, raw_size = struct.unpack_from('<III', data, sec + 8)
    flags = struct.unpack_from('<I', data, sec + 36)[0]
    if (vsize, va, raw_size, flags) != (0x9b65e, 0x515000, 0x9b800, 0x40000040):
        sys.exit('unexpected .rdata header; is this PST:EE v3.1.4?')
    struct.pack_into('<I', data, sec + 8, raw_size)
    struct.pack_into('<I', data, sec + 36, flags | 0x20000000)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('game')
    ap.add_argument('--out', default='TormentCoop.exe')
    ap.add_argument('--emit', help='also write the byte diff (for the installer) to this file')
    a = ap.parse_args()
    orig = open(os.path.join(a.game, 'Torment.exe'), 'rb').read()
    data = bytearray(orig)
    grow_text_section(data)
    grow_rdata_section(data)
    PATCHES['large-address-aware'] = large_address_aware_patch(os.path.join(a.game, 'Torment.exe'))
    for name, edits in PATCHES.items():
        for rva, old, new in edits:
            off = rva_to_offset(data, rva)
            have = bytes(data[off:off + len(old)])
            if have != old:
                sys.exit('patch %s: unexpected bytes at exe+%#x (%s); is this PST:EE v3.1.4?'
                         % (name, rva, have.hex()))
            data[off:off + len(new)] = new
        print('applied', name)
    out = os.path.join(a.game, a.out)
    open(out, 'wb').write(data)
    print('wrote', out)
    if a.emit:
        write_diff(orig, bytes(data), a.emit)


def write_diff(orig, new, path):
    """Write changed byte runs as lines '<file offset hex> <old hex> <new hex>'. The
    installer's apply_exe_patch.ps1 checks every old byte before writing."""
    assert len(orig) == len(new)
    lines, i = [], 0
    while i < len(orig):
        if orig[i] != new[i]:
            j = i
            while j < len(orig) and (orig[j] != new[j] or (j + 1 < len(orig) and orig[j + 1] != new[j + 1])):
                j += 1
            lines.append('%x %s %s' % (i, orig[i:j].hex(), new[i:j].hex()))
            i = j
        else:
            i += 1
    with open(path, 'w', newline='\r\n') as f:
        f.write('# PST:EE v3.1.4 Torment.exe -> TormentCoop.exe (generated by tools/patchexe.py)\n')
        f.write('size %d\n' % len(orig))
        f.write('\n'.join(lines) + '\n')
    print('wrote %s (%d changed runs, %d bytes)' % (path, len(lines), sum(len(l.split()[1]) // 2 for l in lines)))


if __name__ == '__main__':
    main()
