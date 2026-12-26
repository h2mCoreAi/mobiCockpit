"""Decoder for CryXmlB, the binary XML the game stores many of its config files in (also plain XML is accepted).

Layout (little endian): 8 byte magic `CryXmlB\\0`; nine uint32 (length, node table offset, node count, attribute table offset,
attribute count, child table offset, child count, string table offset, string table size); then the tables, which sit on disk in
the order nodes, children, attributes, strings. A node is 28
bytes (tag string offset, content string offset, attribute count (u16), child count (u16), parent, first attribute index,
first child index, reserved) in some builds and 32 in others (an extra leading id), so the size is worked out from the table
offsets rather than assumed. Strings are NUL-terminated and addressed from the string table start.
"""
import struct
import xml.etree.ElementTree as ET

from .errors import Refused

MAGIC = b"CryXmlB\x00"


class CryXmlError(Refused):
    pass


def _string(blob, base, off):
    s = base + off
    e = blob.find(b"\x00", s)
    if e < 0:
        raise CryXmlError("unterminated string")
    return blob[s:e].decode("utf-8", "replace")


def parse(blob):
    """CryXmlB (or plain XML) bytes -> xml.etree Element."""
    if blob[:1] == b"<" or blob[:3] == b"\xef\xbb\xbf<":
        try:
            return ET.fromstring(blob)
        except ET.ParseError as e:
            raise CryXmlError("bad XML") from e
    if blob[:8] != MAGIC or len(blob) < 44:
        raise CryXmlError("not a CryXmlB file")
    _length, noff, ncount, aoff, acount, coff, ccount, soff, ssize = struct.unpack("<9I", blob[8:44])
    if not (noff < coff <= aoff <= soff <= len(blob)) or ncount == 0:       # on disk the order is nodes, children, attributes, strings
        raise CryXmlError("bad table offsets")
    nsize = (coff - noff) // ncount
    if nsize not in (28, 32) or noff + nsize * ncount > len(blob):
        raise CryXmlError("unexpected node size %d" % nsize)
    lead = nsize - 28                                           # 4 when each node starts with an id
    nodes = []
    for i in range(ncount):
        o = noff + i * nsize + lead
        tag, content, nattr, nchild, parent, first_attr, first_child, _ = struct.unpack("<IIHHIIII", blob[o:o + 28])
        nodes.append((tag, content, nattr, nchild, parent, first_attr, first_child))
    if aoff + acount * 8 > len(blob) or coff + ccount * 4 > len(blob):
        raise CryXmlError("table runs past the end")
    attrs = struct.unpack("<%dI" % (acount * 2), blob[aoff:aoff + acount * 8])
    kids = struct.unpack("<%dI" % ccount, blob[coff:coff + ccount * 4])
    elems = []
    for tag, content, nattr, nchild, parent, fa, fc in nodes:
        e = ET.Element(_string(blob, soff, tag))
        for k in range(fa, fa + nattr):
            if 2 * k + 1 >= len(attrs):
                raise CryXmlError("attribute index out of range")
            e.set(_string(blob, soff, attrs[2 * k]), _string(blob, soff, attrs[2 * k + 1]))
        text = _string(blob, soff, content) if content < ssize else ""
        if text:
            e.text = text
        elems.append(e)
    placed = {0}                                                # each node has one place, and none is above the root: no loops
    for i, (tag, content, nattr, nchild, parent, fa, fc) in enumerate(nodes):
        for k in range(fc, fc + nchild):
            if k >= len(kids) or kids[k] >= len(elems):
                raise CryXmlError("child index out of range")
            if kids[k] in placed:
                raise CryXmlError("a node is listed twice")
            placed.add(kids[k])
            elems[i].append(elems[kids[k]])
    return elems[0]
