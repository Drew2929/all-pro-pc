"""APF 2K8 Roster.ROS name tool (v1).
Player table: 2251 records x 332 bytes from offset 882. Each record has 15 self-relative
UTF-16BE string pointers at +66..+122 (target = field_addr + value - 1); +118 = last, +122 = first.
New strings are written into the zero slack after the string pool (0x230300..0x258000).

usage:
  python ros_names_v1.py export <in.ros> <out.csv>
  python ros_names_v1.py apply  <in.ros> <names.csv> <out.ros>     (csv: idx,first,last)
  python ros_names_v1.py testall <in.ros> <out.ros> <FirstName>    (every first name -> FirstName)
"""
import csv, struct, sys

BASE, SIZE, COUNT = 882, 332, 2251
F_LAST, F_FIRST = 118, 122
SLACK_START, SLACK_END = 0x230300, 0x258000


def rd_str(d, o):
    j = o
    while not (d[j] == 0 and d[j + 1] == 0):
        j += 2
    return d[o:j].decode('utf-16-be')


def target(d, field):
    return field + struct.unpack('>I', d[field:field + 4])[0] - 1


def names(d):
    for r in range(COUNT):
        b = BASE + r * SIZE
        yield r, rd_str(d, target(d, b + F_FIRST)), rd_str(d, target(d, b + F_LAST))


class Writer:
    def __init__(self, d):
        self.d = d
        self.pos = SLACK_START
        self.cache = {}
        assert not any(d[SLACK_START:SLACK_END]), 'slack area not empty'

    def put(self, s):
        if s in self.cache:
            return self.cache[s]
        raw = s.encode('utf-16-be') + b'\0\0'
        if self.pos + len(raw) > SLACK_END:
            raise RuntimeError('out of string space')
        o = self.pos
        self.d[o:o + len(raw)] = raw
        self.pos += len(raw)
        self.cache[s] = o
        return o

    def point(self, field, s):
        o = self.put(s)
        self.d[field:field + 4] = struct.pack('>I', o - field + 1)


def main():
    cmd = sys.argv[1]
    d = bytearray(open(sys.argv[2], 'rb').read())
    if cmd == 'export':
        with open(sys.argv[3], 'w', newline='', encoding='utf-8') as f:
            w = csv.writer(f)
            w.writerow(['idx', 'first', 'last'])
            w.writerows(names(d))
        return
    wr = Writer(d)
    if cmd == 'apply':
        for row in csv.DictReader(open(sys.argv[3], encoding='utf-8')):
            b = BASE + int(row['idx']) * SIZE
            wr.point(b + F_FIRST, row['first'])
            wr.point(b + F_LAST, row['last'])
        out = sys.argv[4]
    elif cmd == 'testall':
        for r in range(COUNT):
            wr.point(BASE + r * SIZE + F_FIRST, sys.argv[4])
        out = sys.argv[3]
    open(out, 'wb').write(d)
    # verify by reading back
    chk = bytes(d)
    print('wrote', out, 'string bytes used', wr.pos - SLACK_START)
    print('sample', list(names(chk))[:3])


if __name__ == '__main__':
    main()
