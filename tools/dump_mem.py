import sys, struct
from minidump.minidumpfile import MinidumpFile
md = MinidumpFile.parse(sys.argv[1]); r = md.get_reader()
def rd(a, n):
    try: return r.read(a, n)
    except Exception as e: return None
edi = 0x1f3ef528
for off in (0x1690, 0x1698, 0x169c, 0x16a0, 0x16a4, 0x16c0):
    b = rd(edi + off, 4); print('edi+%#x =' % off, b.hex() if b else None, struct.unpack('<i', b)[0] if b else '')
# walk frame of SetNewAnimation: first EBP frame
ebp = 0x1af78c
nxt, ret = struct.unpack('<II', rd(ebp, 8)); print('frame0 ret %#x next ebp %#x' % (ret, nxt))
f1 = nxt
for off in (-0x1c, -0x24, -0x2c):
    b = rd(f1 + off, 4); print('[SetNewAnimation ebp%+#x] = %#x' % (off, struct.unpack('<I', b)[0]))
lib = struct.unpack('<I', rd(f1 - 0x1c, 4))[0] + 0x736c
print('palette lib @ %#x; first entries:' % lib, [hex(x) for x in struct.unpack('<8I', rd(lib, 32))])
