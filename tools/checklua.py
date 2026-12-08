"""Syntax-check the Lua in a built UI.menu and M_COOP.lua.

Checks every backtick Lua section, and every action/onOpen/onClose script and
'lua "expr"' expression inside the ported multiplayer block.
Needs luaparser:  pip install --target <dir> luaparser,  then set PYTHONPATH=<dir>.

Usage: python tools/checklua.py build/UI.menu build/M_COOP.lua
"""
import re, sys
from luaparser import ast


def check(code, label, errors):
    try:
        ast.parse(code)
    except Exception as ex:  # luaparser raises several error types
        errors.append('%s: %s' % (label, str(ex).splitlines()[0][:200]))


def main():
    ui_path, lua_path = sys.argv[1], sys.argv[2]
    errors = []
    check(open(lua_path, encoding='latin1').read(), 'M_COOP.lua', errors)

    ui = open(ui_path, encoding='latin1').read()
    parts = ui.split('`')
    n_sections = 0
    for i in range(1, len(parts), 2):  # odd parts sit between backticks = Lua
        line = ui.count('\n', 0, ui.find(parts[i])) + 1
        check(parts[i], 'UI.menu lua section at line %d' % line, errors)
        n_sections += 1

    start = ui.index('--Multiplayer start.')
    block = ui[start:]
    n_scripts = 0
    for m in re.finditer(r'\b(action|onOpen|onClose|onopen|onclose)\s*"([^"]*)"', block):
        line = ui.count('\n', 0, start + m.start()) + 1
        check(m.group(2), 'UI.menu %s at line %d' % (m.group(1), line), errors)
        n_scripts += 1
    for m in re.finditer(r'\blua\s+"([^"]*)"', block):
        line = ui.count('\n', 0, start + m.start()) + 1
        check('return ' + m.group(1), 'UI.menu lua expr at line %d' % line, errors)
        n_scripts += 1

    print('checked M_COOP.lua, %d Lua sections, %d MP-block scripts/expressions' % (n_sections, n_scripts))
    for e in errors:
        print('ERROR', e)
    print('OK' if not errors else '%d errors' % len(errors))


if __name__ == '__main__':
    main()
