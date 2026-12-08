"""Find direct callers (call/jmp rel32) of a function in the Linux Torment64 binary.

Usage: python tools/xref.py <Torment64> <symbol-or-hex-address>
Prints each call site and the symbol of the function containing it.
"""
import bisect, struct, sys
from elftools.elf.elffile import ELFFile

path, target = sys.argv[1], sys.argv[2]
f = open(path, 'rb'); elf = ELFFile(f)
syms = []
for secname in ('.symtab', '.dynsym'):
    sec = elf.get_section_by_name(secname)
    if sec is None:
        continue
    for s in sec.iter_symbols():
        if s.name and s['st_value'] and s['st_info']['type'] == 'STT_FUNC':
            syms.append((s['st_value'], s['st_size'], s.name))
syms.sort()
starts = [s[0] for s in syms]
by_name = {s[2]: s[0] for s in syms}
addr = int(target, 16) if target.startswith('0x') else by_name[target]

text = elf.get_section_by_name('.text')
base, data = text['sh_addr'], text.data()
hits = []
for i in range(len(data) - 5):
    op = data[i]
    if op in (0xE8, 0xE9):
        rel = struct.unpack_from('<i', data, i + 1)[0]
        if base + i + 5 + rel == addr:
            hits.append(base + i)
for h in hits:
    k = bisect.bisect_right(starts, h) - 1
    name = syms[k][2] if k >= 0 and h < syms[k][0] + max(syms[k][1], 1) else '?'
    print('%#x  in %s' % (h, name))
print('%d call sites' % len(hits))
