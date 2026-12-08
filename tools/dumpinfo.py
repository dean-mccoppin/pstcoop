"""Summarize a Windows crash dump from PST:EE: exception, faulting address, and return
addresses on the crashing thread's stack that fall inside Torment.exe.

Usage: python tools/dumpinfo.py <dump.dmp>
"""
import ntpath, struct, sys
from minidump.minidumpfile import MinidumpFile

md = MinidumpFile.parse(sys.argv[1])
rd = md.get_reader()
exe = None
for m in md.modules.modules:
    if ntpath.basename(m.name).lower() in ('torment.exe', 'tormentcoop.exe'):
        exe = m
print('Torment.exe base %#x size %#x' % (exe.baseaddress, exe.size))
exc = md.exception.exception_records[0]
rec = exc.ExceptionRecord
print('exception code %#x at %#x (exe+%#x), thread %d' % (
    int(getattr(rec.ExceptionCode, 'value', rec.ExceptionCode)), rec.ExceptionAddress, rec.ExceptionAddress - exe.baseaddress, exc.ThreadId))
for i in range(rec.NumberParameters):
    print('  param %d = %#x' % (i, rec.ExceptionInformation[i]))

# 32-bit context: ESP sits at offset 0xC4 in the x86 CONTEXT record
th = [t for t in md.threads.threads if t.ThreadId == exc.ThreadId][0]
ctx = md.file_handle
ctx.seek(exc.ThreadContext.Rva); c = ctx.read(exc.ThreadContext.DataSize)
eip, = struct.unpack_from('<I', c, 0xB8); esp, = struct.unpack_from('<I', c, 0xC4)
print('eip %#x (exe+%#x) esp %#x' % (eip, eip - exe.baseaddress, esp))
stack = th.Stack
ml = getattr(stack, 'MemoryLocation', None) or stack.Memory; ctx.seek(ml.Rva); data = ctx.read(ml.DataSize)
start = stack.StartOfMemoryRange
lo, hi = exe.baseaddress, exe.baseaddress + exe.size
print('exe return addresses on stack (from esp):')
n = 0
for off in range(max(0, esp - start), len(data) - 4, 4):
    v, = struct.unpack_from('<I', data, off)
    if lo <= v < hi:
        print('  [esp+%#05x] exe+%#x' % (start + off - esp, v - lo))
        n += 1
        if n >= 40:
            break
