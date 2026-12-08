"""Decompile-lite for compiled IE scripts (.BCS): prints each block as
IF triggers THEN actions, using TRIGGER.IDS / ACTION.IDS / OBJECT.IDS names.

Usage: python -I tools/bcsdump.py <script.bcs> <ids dir>
"""
import os, re, sys


def load_ids(path, hexkeys=False):
    m = {}
    for line in open(path, encoding='latin1'):
        p = line.split(None, 1)
        if len(p) == 2:
            try:
                m.setdefault(int(p[0], 0), p[1].split('(')[0].strip())
            except ValueError:
                pass
    return m


def obj_str(line, objs):
    nums = line.split('"')[0].split()
    name = re.findall(r'"([^"]*)"', line)
    ident = [int(x) for x in nums[7:12]] if len(nums) >= 12 else []
    parts = [objs.get(i, str(i)) for i in ident if i]
    s = '.'.join(parts) if parts else ''
    if name and name[0]:
        s = (s + ':' if s else '') + '"%s"' % name[0]
    return s


def main():
    text = open(sys.argv[1], 'rb').read().decode('latin1').replace('\r', '')
    ids = sys.argv[2]
    T = load_ids(os.path.join(ids, 'TRIGGER.ids'))
    A = load_ids(os.path.join(ids, 'ACTION.ids'))
    O = load_ids(os.path.join(ids, 'OBJECT.ids'))
    for n, block in enumerate(re.findall(r'CR\n(.*?)\nCR(?=\n)', text, re.S)):
        cond, _, resp = block.partition('RS\n')
        trs = []
        for m in re.finditer(r'TR\n([^\n]*)\n([^\n]*)OB\nTR', cond):
            f = m.group(1).split('"')[0].split()
            strs = [s for s in re.findall(r'"([^"]*)"', m.group(1)) if s]
            args = strs + ([f[1]] if f[1] != '0' else []) + ([obj_str(m.group(2), O)] if obj_str(m.group(2), O) else [])
            trs.append(('!' if f[2] == '1' else '') + '%s(%s)' % (T.get(int(f[0]), f[0]), ','.join(args)))
        acs = []
        for m in re.finditer(r'(\d+)OB\n([^\n]*)OB\nOB\n([^\n]*)OB\nOB\n([^\n]*)OB\n([^\n]*)AC', resp):
            f = m.group(5).split('"')[0].split()
            strs = [s for s in re.findall(r'"([^"]*)"', m.group(5)) if s]
            args = [x for x in (obj_str(m.group(2), O), obj_str(m.group(3), O)) if x] + strs + ([f[0]] if f and f[0] != '0' else [])
            acs.append('%s(%s)' % (A.get(int(m.group(1)), m.group(1)), ','.join(args)))
        print('%3d IF %s\n      THEN %s' % (n, ' & '.join(trs), '; '.join(acs)))


if __name__ == '__main__':
    main()
