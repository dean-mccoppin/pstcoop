import sys, struct, ntpath
from minidump.minidumpfile import MinidumpFile
md = MinidumpFile.parse(sys.argv[1]); r = md.get_reader()
esp = int(sys.argv[2], 16); top = int(sys.argv[3], 16); data = r.read(esp, top - esp - 4)
vals = struct.unpack('<%dI' % (len(data)//4), data)
mods = [(m.baseaddress, m.baseaddress + m.size, ntpath.basename(m.name)) for m in md.modules.modules]
def where(v):
    for lo, hi, n in mods:
        if lo <= v < hi: return '%s+%#x' % (n, v - lo)
for i, v in enumerate(vals):
    w = where(v)
    if w: print('esp+%#05x  %s' % (i*4, w))
