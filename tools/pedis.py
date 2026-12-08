"""Disassemble around an address in the 32-bit Windows Torment.exe and show which
strings the enclosing function references (to match it to a named Linux function).

Usage: python tools/pedis.py <Torment.exe> <exe+offset hex> [--func]
  --func  find the function start (walks back to a 'push ebp; mov ebp, esp' or int3
          padding) and disassemble the whole function, listing referenced strings.
"""
import re, sys
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_32

pe = pefile.PE(sys.argv[1], fast_load=True)
base = pe.OPTIONAL_HEADER.ImageBase
img = pe.get_memory_mapped_image()
off = int(sys.argv[2], 16)
md = Cs(CS_ARCH_X86, CS_MODE_32)


def string_at(rva):
    if not (0 <= rva < len(img)):
        return None
    s = img[rva:rva + 80].split(b'\0')[0]
    if len(s) >= 4 and all(32 <= c < 127 for c in s):
        return s.decode()
    return None


def func_start(rva):
    # walk back to just after 0xCC padding preceding a function
    i = rva
    while i > 0 and rva - i < 0x4000:
        if img[i - 1] == 0xCC and img[i] != 0xCC:
            return i
        i -= 1
    return rva - 0x80


start = func_start(off) if '--func' in sys.argv else max(0, off - 0x40)
end = off + (0x2000 if '--func' in sys.argv else 0x40)
strings = []
for ins in md.disasm(img[start:end], base + start):
    rva = ins.address - base
    note = ''
    for m in re.finditer(r'0x([0-9a-f]{6,8})', ins.op_str):
        s = string_at(int(m.group(1), 16) - base)
        if s:
            note = '"%s"' % s
            strings.append(s)
    mark = '>>' if rva == off else '  '
    if '--func' not in sys.argv or note or rva == off or ins.mnemonic in ('call',):
        print('%s exe+%#x: %-6s %-40s %s' % (mark, rva, ins.mnemonic, ins.op_str, note))
    if '--func' in sys.argv and ins.mnemonic == 'ret' and rva > off:
        break
print('function start: exe+%#x' % start)
print('strings:', sorted(set(strings)))
