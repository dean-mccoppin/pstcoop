"""List Linux (Torment64) functions that reference given strings, to match stripped
Windows functions by the strings they use. Handles both absolute (mov esi, imm32) and
rip-relative references, and strings shared as the tail of longer strings.

Usage: python tools/strrefs.py <Torment64> STRING [STRING...]
"""
import bisect, struct, sys
from elftools.elf.elffile import ELFFile

f = open(sys.argv[1], 'rb'); e = ELFFile(f)
syms = sorted((s['st_value'], s['st_size'], s.name) for s in e.get_section_by_name('.dynsym').iter_symbols()
              if s['st_info']['type'] == 'STT_FUNC' and s['st_value'])
starts = [s[0] for s in syms]
text = e.get_section_by_name('.text'); td = text.data(); tb = text['sh_addr']
ro = e.get_section_by_name('.rodata'); rod = ro.data(); rob = ro['sh_addr']


def fn(a):
    k = bisect.bisect_right(starts, a) - 1
    return syms[k][2] if k >= 0 else '?'


for want in sys.argv[2:]:
    key = want.encode() + b'\0'
    addrs, j = [], rod.find(key)
    while j >= 0:
        addrs.append(rob + j)
        j = rod.find(key, j + 1)
    found = set()
    for t in addrs:
        pat = struct.pack('<I', t); i = td.find(pat)
        while i >= 0:
            found.add(fn(tb + i)); i = td.find(pat, i + 1)
    # rip-relative lea/mov (48/4c 8d/8b /r with disp32)
    for i in range(len(td) - 7):
        if td[i] in (0x48, 0x4c) and td[i + 1] in (0x8d, 0x8b) and (td[i + 2] & 0xC7) == 0x05:
            d = struct.unpack_from('<i', td, i + 3)[0]
            if tb + i + 7 + d in addrs:
                found.add(fn(tb + i))
    print('%-14s %s' % (want, sorted(found)))
