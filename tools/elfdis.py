"""Find and disassemble functions in the Linux PST:EE binary (Torment64) by symbol name.

The Linux build keeps its C++ symbol names, which makes it the easiest way to read
engine logic. Needs pyelftools + capstone (pip install --target <dir>, then PYTHONPATH).

Usage:
    python tools/elfdis.py <Torment64> find <regex>          list matching symbols
    python tools/elfdis.py <Torment64> dis <exact-mangled> [maxinsns]
"""
import re, sys
from elftools.elf.elffile import ELFFile
from capstone import Cs, CS_ARCH_X86, CS_MODE_64

path, cmd, arg = sys.argv[1], sys.argv[2], sys.argv[3]
f = open(path, 'rb')
elf = ELFFile(f)
syms = {}
for secname in ('.symtab', '.dynsym'):
    sec = elf.get_section_by_name(secname)
    if sec is None:
        continue
    for s in sec.iter_symbols():
        if s.name and s['st_value']:
            syms[s.name] = (s['st_value'], s['st_size'])
by_addr = {}
for n, (a, _) in syms.items():
    by_addr.setdefault(a, n)

# PLT stubs: map PLT slot addresses to imported names for readable calls
plt_names = {}
rela = elf.get_section_by_name('.rela.plt')
plt = elf.get_section_by_name('.plt')
if rela is not None and plt is not None:
    dyn = elf.get_section_by_name('.dynsym')
    for i, r in enumerate(rela.iter_relocations()):
        name = dyn.get_symbol(r['r_info_sym']).name
        plt_names[plt['sh_addr'] + 16 * (i + 1)] = name + '@plt'


def read_va(va, size):
    for seg in elf.iter_segments():
        if seg['p_type'] == 'PT_LOAD' and seg['p_vaddr'] <= va < seg['p_vaddr'] + seg['p_filesz']:
            f.seek(seg['p_offset'] + va - seg['p_vaddr'])
            return f.read(size)
    return b''


if cmd == 'find':
    rx = re.compile(arg)
    for n, (a, sz) in sorted(syms.items(), key=lambda x: x[1][0]):
        if rx.search(n):
            print('%#x %5d %s' % (a, sz, n))
elif cmd == 'dis':
    a, sz = syms[arg]
    maxn = int(sys.argv[4]) if len(sys.argv) > 4 else 400
    md = Cs(CS_ARCH_X86, CS_MODE_64)
    code = read_va(a, sz or 0x400)
    for i, ins in enumerate(md.disasm(code, a)):
        if i >= maxn:
            break
        note = ''
        m = re.search(r'0x([0-9a-f]+)', ins.op_str)
        if m and ins.mnemonic in ('call', 'jmp'):
            t = int(m.group(1), 16)
            note = by_addr.get(t) or plt_names.get(t) or ''
        if m and 'rip' in ins.op_str:
            disp = re.search(r'rip ([+-]) 0x([0-9a-f]+)', ins.op_str)
            if disp:
                t = ins.address + ins.size + (1 if disp.group(1) == '+' else -1) * int(disp.group(2), 16)
                note = by_addr.get(t, '') or ''
                if not note:
                    s = read_va(t, 48).split(b'\0')[0]
                    if len(s) > 3 and all(32 <= c < 127 for c in s):
                        note = '"%s"' % s.decode()
        print('%#x: %-6s %-40s %s' % (ins.address, ins.mnemonic, ins.op_str, note))
