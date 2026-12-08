import sys, struct, ntpath
from minidump.minidumpfile import MinidumpFile
md = MinidumpFile.parse(sys.argv[1]); r = md.get_reader()
exc = md.exception.exception_records[0]
f = md.file_handle; f.seek(exc.ThreadContext.Rva); c = f.read(exc.ThreadContext.DataSize)
names = ['edi','esi','ebx','edx','ecx','eax','ebp','eip','cs','eflags','esp']
vals = struct.unpack_from('<11I', c, 0x9c)
regs = dict(zip(names, vals)); print({k: hex(v) for k, v in regs.items() if k not in ('cs','eflags')})
mods = [(m.baseaddress, m.baseaddress + m.size, ntpath.basename(m.name)) for m in md.modules.modules]
print([n for _,_,n in mods if 'orment' in n])
def where(v):
    for lo, hi, n in mods:
        if lo <= v < hi: return '%s+%#x' % (n, v - lo)
# EBP chain
ebp = regs['ebp']
print('EBP frames:')
for i in range(25):
    try: nxt, ret = struct.unpack('<II', r.read(ebp, 8))
    except Exception as e: print(' stop', e); break
    print('  ', where(ret) or hex(ret)); 
    if nxt <= ebp: break
    ebp = nxt
