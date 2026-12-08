"""For return addresses in the 32-bit exe, find the enclosing function (nearest
preceding direct-call target) and list strings + callees it references.
Usage: python winfuncs.py <exe> <rva hex>...
"""
import bisect, re, struct, sys
import pefile
from capstone import Cs, CS_ARCH_X86, CS_MODE_32

pe = pefile.PE(sys.argv[1], fast_load=True)
img = pe.get_memory_mapped_image(); base = pe.OPTIONAL_HEADER.ImageBase
text = pe.sections[0]; t0 = text.VirtualAddress; t1 = t0 + text.Misc_VirtualSize
targets = set()
for i in range(t0, t1 - 5):
    if img[i] == 0xE8:
        d = struct.unpack_from('<i', img, i + 1)[0]
        tgt = i + 5 + d
        if t0 <= tgt < t1:
            targets.add(tgt)
targets = sorted(targets)
md = Cs(CS_ARCH_X86, CS_MODE_32)


def s_at(rva):
    if 0 <= rva < len(img):
        t = img[rva:rva + 64].split(b'\0')[0]
        if len(t) >= 3 and all(32 <= c < 127 for c in t):
            return t.decode()


for a in sys.argv[2:]:
    rva = int(a, 16)
    k = bisect.bisect_right(targets, rva) - 1
    start, end = targets[k], targets[k + 1] if k + 1 < len(targets) else rva + 0x1000
    strs, calls = [], []
    for ins in md.disasm(img[start:end], base + start):
        for m in re.finditer(r'0x([0-9a-f]{6,8})', ins.op_str):
            s = s_at(int(m.group(1), 16) - base)
            if s and s not in strs:
                strs.append(s)
        if ins.mnemonic == 'call' and ins.op_str.startswith('0x'):
            calls.append(int(ins.op_str, 16) - base)
    print('frame exe+%#x: function exe+%#x .. %#x (%d bytes), %d calls' % (rva, start, end, end - start, len(calls)))
    print('   strings:', strs[:25])
