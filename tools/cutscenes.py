"""Fortress of Regrets cutscenes: move every Nameless One, not only Player1.

The companion scenes started from the relics in AR1201 (1201CS*.BCS) run with
CutSceneId(Player1) and JumpToPoint(...): the protagonist is put aside for the scene and
dropped somewhere else when it ends. A second Nameless One (co-op player 2+) stayed
where he was. For every JumpToPoint that Player1 runs in those scripts, add the same
jump for Player2..Player6 (compiled ActionOverride). Inside the Fortress the party holds
only Nameless Ones (companions are stripped on entry), so in single player the added
actions find nobody and do nothing.

Used by build.py: make_files(read) -> {filename: bytes}; read(name) returns the vanilla
compiled script or None.
"""
import re

SCRIPTS = ['1201CS%s%s' % (who, n) for who in 'ADGINV' for n in '0123456789A']
A_CUTSCENEID, A_JUMPTOPOINT = 127, 48
EMPTY = '0 0 0 0 0 0 0 0 0 0 0 0 ""'
PLAYER1 = '0 0 0 0 0 0 0 21 0 0 0 0 ""'
ACTION = re.compile(r'(\d+)OB\n(.*?)OB\nOB\n(.*?)OB\nOB\n(.*?)OB\n(.*?) AC\n', re.S)


def patch(bcs):
    """Return (new bytes, number of jumps added)."""
    text = bcs.decode('latin1').replace('\r\n', '\n')
    added = 0

    def response(m):
        nonlocal added
        body = m.group(0)
        acts = list(ACTION.finditer(body))
        if not acts or int(acts[0].group(1)) != A_CUTSCENEID or acts[0].group(3) != PLAYER1:
            return body
        out, pos = '', 0
        for a in acts:
            out += body[pos:a.end()]
            pos = a.end()
            if int(a.group(1)) == A_JUMPTOPOINT and a.group(2) == EMPTY:
                for slot in range(2, 7):
                    actor = '0 0 0 0 0 0 0 %d 0 0 0 0 ""' % (20 + slot)
                    out += 'AC\n%dOB\n%sOB\nOB\n%sOB\nOB\n%sOB\n%s AC\n' % (
                        A_JUMPTOPOINT, actor, a.group(3), a.group(4), a.group(5))
                    added += 1
        return out + body[pos:]

    # one response = "RE\n<weight>AC\n ... RE\n"
    text = re.sub(r'RE\n\d+AC\n.*?RE\n', response, text, flags=re.S)
    return text.encode('latin1'), added


def make_files(read):
    out = {}
    for name in SCRIPTS:
        bcs = read(name)
        if bcs is None:
            continue
        new, n = patch(bcs)
        if n:
            out[name + '.BCS'] = new
    return out


A_SETGLOBAL, A_QUITGAME = 30, 434
QUIT = re.compile(r'AC\n434OB\n(.*?)OB\nOB\n(.*?)OB\nOB\n(.*?)OB\n(\d+) -?\d+ -?\d+ (\d+) (\d+)"')


def patch_ending(bcs):
    """AR1204.BCS ends the game with QuitGame(a,b,c), which sets Game_Over = 6 and
    End_Movie_1..3 on the host only, so the other players never started their ending.
    Put the same values in ordinary SetGlobal actions (those are sent to every player)
    in front of each QuitGame. Returns (new bytes, number of QuitGame actions)."""
    text = bcs.decode('latin1').replace('\r\n', '\n')

    def setglobal(name, value):
        return 'AC\n%dOB\n%sOB\nOB\n%sOB\nOB\n%sOB\n%d 0 0 0 0"GLOBAL%s" "" AC\n' % (
            A_SETGLOBAL, EMPTY, EMPTY, EMPTY, value, name)

    def repl(m):
        a, b, c = int(m.group(4)), int(m.group(5)), int(m.group(6))
        return (setglobal('End_Movie_1', a) + setglobal('End_Movie_2', b)
                + setglobal('End_Movie_3', c) + setglobal('Game_Over', 6) + m.group(0))

    text, n = QUIT.subn(repl, text)
    return text.encode('latin1'), n
