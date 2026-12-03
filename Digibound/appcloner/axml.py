"""Binary AndroidManifest.xml (AXML) editor used to give a cloned APK a new package identity.

Only the string pool and attribute value indexes are touched, so the document structure,
resource ids and every other chunk stay byte identical.
"""
import struct

NONE = 0xFFFFFFFF
CHUNK_XML = 0x0003
CHUNK_POOL = 0x0001
CHUNK_START_ELEMENT = 0x0102
TYPE_STRING = 0x03

COMPONENTS = {"application", "activity", "activity-alias", "service", "receiver", "provider"}
CLASS_ATTRS = {"targetActivity", "parentActivityName", "backupAgent", "manageSpaceActivity",
               "appComponentFactory", "zygotePreloadName"}
PERMISSION_DECLARATIONS = {"permission", "permission-group", "permission-tree"}
PERMISSION_REFERENCES = {"permission", "readPermission", "writePermission"}


class UnsupportedManifest(Exception):
    """The manifest uses a feature that cannot be cloned safely."""


class StringPool:
    def __init__(self, data):
        (_type, header, size, count, style_count, flags, strings_start,
         styles_start) = struct.unpack_from("<HHIIIIII", data, 0)
        self.header_size = header
        self.flags = flags
        self.utf8 = bool(flags & 0x100)
        self.style_count = style_count
        offsets = struct.unpack_from(f"<{count}I", data, header)
        style_table = header + 4 * count
        self.style_offsets = data[style_table:style_table + 4 * style_count]
        self.styles = data[styles_start:size] if style_count else b""
        self.strings = [self._read(data, strings_start + off) for off in offsets]

    def _read(self, data, pos):
        if self.utf8:
            length = data[pos]
            pos += 1
            if length & 0x80:
                pos += 1
            nbytes = data[pos]
            pos += 1
            if nbytes & 0x80:
                nbytes = ((nbytes & 0x7F) << 8) | data[pos]
                pos += 1
            return bytes(data[pos:pos + nbytes]).decode("utf-8", "replace")
        length = struct.unpack_from("<H", data, pos)[0]
        pos += 2
        if length & 0x8000:
            length = ((length & 0x7FFF) << 16) | struct.unpack_from("<H", data, pos)[0]
            pos += 2
        return bytes(data[pos:pos + length * 2]).decode("utf-16-le", "replace")

    def _encode(self, text):
        if self.utf8:
            raw = text.encode("utf-8")
            chars = len(text.encode("utf-16-le")) // 2
            def ln(n):
                return bytes([n]) if n < 0x80 else bytes([(n >> 8) | 0x80, n & 0xFF])
            return ln(chars) + ln(len(raw)) + raw + b"\x00"
        n = len(text.encode("utf-16-le")) // 2
        head = struct.pack("<H", n) if n < 0x8000 else struct.pack("<HH", (n >> 16) | 0x8000, n & 0xFFFF)
        return head + text.encode("utf-16-le") + b"\x00\x00"

    def intern(self, text):
        try:
            return self.strings.index(text)
        except ValueError:
            self.strings.append(text)
            return len(self.strings) - 1

    def build(self):
        body = bytearray()
        offsets = []
        for text in self.strings:
            offsets.append(len(body))
            body += self._encode(text)
        while len(body) % 4:
            body += b"\x00"
        strings_start = self.header_size + 4 * len(self.strings) + len(self.style_offsets)
        styles_start = strings_start + len(body) if self.style_count else 0
        size = strings_start + len(body) + len(self.styles)
        flags = self.flags & ~0x1  # the pool is no longer guaranteed to be sorted
        out = struct.pack("<HHIIIIII", CHUNK_POOL, self.header_size, size, len(self.strings),
                          self.style_count, flags, strings_start, styles_start)
        out += struct.pack(f"<{len(offsets)}I", *offsets) + self.style_offsets + bytes(body) + self.styles
        return out


def _split_chunks(data):
    magic, header, total = struct.unpack_from("<HHI", data, 0)
    if magic != CHUNK_XML:
        raise ValueError("Not a binary Android XML document.")
    chunks, pos = [], header
    while pos < min(total, len(data)):
        ctype, _hdr, csize = struct.unpack_from("<HHI", data, pos)
        chunks.append([ctype, bytearray(data[pos:pos + csize])])
        pos += csize
    return chunks


def _qualify(value, old):
    if value.startswith("."):
        return old + value
    if "." not in value:
        return old + "." + value
    return value


def _rename_prefix(value, old, new):
    if value == old:
        return new
    if value.startswith(old + "."):
        return new + value[len(old):]
    return value


def rewrite_manifest(data, old_pkg, new_pkg, authority_suffix="dgb"):
    """Return a new AXML document whose package is new_pkg while its code still uses old_pkg classes."""
    chunks = _split_chunks(bytes(data))
    pool_at = next(i for i, c in enumerate(chunks) if c[0] == CHUNK_POOL)
    pool = StringPool(bytes(chunks[pool_at][1]))
    if "sharedUserId" in pool.strings:
        raise UnsupportedManifest("This application uses a shared user id, so it cannot be cloned.")
    for ctype, chunk in chunks:
        if ctype != CHUNK_START_ELEMENT:
            continue
        name_index, attr_start, attr_size, attr_count = struct.unpack_from("<IHHH", chunk, 20)
        element = pool.strings[name_index]
        for i in range(attr_count):
            base = 16 + attr_start + i * attr_size
            _ns, aname, raw, _size, _res, dtype, dval = struct.unpack_from("<IIIHBBI", chunk, base)
            attr = pool.strings[aname]
            if raw != NONE:
                value = pool.strings[raw]
            elif dtype == TYPE_STRING:
                value = pool.strings[dval]
            else:
                continue
            new = value
            if element == "manifest" and attr == "package" and value == old_pkg:
                new = new_pkg
            elif attr == "name" and element in COMPONENTS:
                new = _qualify(value, old_pkg)
            elif attr in CLASS_ATTRS:
                new = _qualify(value, old_pkg)
            elif element == "provider" and attr == "authorities":
                parts = []
                for item in value.split(";"):
                    renamed = _rename_prefix(item, old_pkg, new_pkg)
                    parts.append(renamed if renamed != item else f"{item}.{authority_suffix}")
                new = ";".join(parts)
            elif attr == "name" and element in PERMISSION_DECLARATIONS | {"uses-permission", "uses-permission-sdk-23"}:
                new = _rename_prefix(value, old_pkg, new_pkg)
            elif attr in PERMISSION_REFERENCES:
                new = _rename_prefix(value, old_pkg, new_pkg)
            if new != value:
                index = pool.intern(new)
                if raw != NONE:
                    struct.pack_into("<I", chunk, base + 8, index)
                if dtype == TYPE_STRING:
                    struct.pack_into("<I", chunk, base + 16, index)
    chunks[pool_at][1] = bytearray(pool.build())
    body = b"".join(bytes(c[1]) for c in chunks)
    return struct.pack("<HHI", CHUNK_XML, 8, 8 + len(body)) + body
