"""List Lua functions called in the ported MP block that are defined nowhere.

Looks at plain calls `name(` in the block (Lua sections and menu scripts) and checks
for a definition in the built UI.menu, M_COOP.lua, and PST's own Lua files.
Engine-provided globals (Infinity_*, object:method calls) are skipped.

Usage: python -I tools/checkfuncs.py <built UI.menu> <built M_COOP.lua> <pst lua dir> [bg2 lua dir]
If a BG2 lua dir is given, also says where BG2 defines each missing function.
"""
import glob, os, re, sys

ui = open(sys.argv[1], encoding='latin1').read()
coop = open(sys.argv[2], encoding='latin1').read()
pst_lua = ''.join(open(p, encoding='latin1').read() for p in glob.glob(os.path.join(sys.argv[3], '*.lua')))
bg2_dir = sys.argv[4] if len(sys.argv) > 4 else None

defined = set(re.findall(r'\bfunction\s+([\w.:]+)\s*\(', ui + coop + pst_lua))
defined |= set(re.findall(r'\b(\w+)\s*=\s*function\b', ui + coop + pst_lua))
defined = {d.split('.')[-1].split(':')[-1] for d in defined} | defined

block = ui[ui.index('--Multiplayer start.'):]
# strip strings inside Lua? keep it simple: find identifiers followed by '(' not preceded by ':' or '.'
calls = set(re.findall(r'(?<![\w.:])([A-Za-z_]\w*)\s*\(', block))
builtin = {'if', 'elseif', 'while', 'for', 'function', 'return', 'and', 'or', 'not', 'pairs', 'ipairs',
           'tostring', 'tonumber', 'type', 'print', 'next', 'unpack', 'select', 'error', 'pcall',
           'assert', 'rawget', 'rawset', 'setmetatable', 'getmetatable', 'length', 'until', 'in'}
missing = sorted(c for c in calls if c not in defined and c not in builtin and not c.startswith('Infinity_'))

bg2 = {}
if bg2_dir:
    for p in glob.glob(os.path.join(bg2_dir, '*.lua')) + glob.glob(os.path.join(bg2_dir, '*.menu')):
        for i, line in enumerate(open(p, encoding='latin1'), 1):
            m = re.match(r'\s*function\s+([\w.:]+)\s*\(', line)
            if m:
                bg2.setdefault(m.group(1).split('.')[-1], '%s:%d' % (os.path.basename(p), i))
for c in missing:
    print('%-36s %s' % (c, ('BG2 ' + bg2[c]) if c in bg2 else '(not in BG2 either: engine global?)'))
print('%d missing' % len(missing))
