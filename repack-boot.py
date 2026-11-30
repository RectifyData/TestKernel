#!/usr/bin/env python3
"""Repack unsigned standard Android boot v0-v4 images, preserving other sections."""
import argparse
import hashlib
import struct
import zlib
from pathlib import Path

MAGIC = b'ANDROID!'
MARKER = b'SEANDROIDENFORCE'

def u32(b, o): return struct.unpack_from('<I', b, o)[0]
def u64(b, o): return struct.unpack_from('<Q', b, o)[0]
def align(n, page): return (n + page - 1) // page * page
def pad(b, page): return b + bytes(align(len(b), page) - len(b))

def parse(data):
    if len(data) < 48 or data[:8] != MAGIC:
        raise ValueError('not a standard Android boot.img (unpack wrappers first)')
    if len(data) >= 64 and data[-64:-60] == b'AVBf':
        raise ValueError('AVB footer present; signed images require device-specific signing')
    v = u32(data, 40)
    if v not in range(5):
        raise ValueError('unsupported boot header version/legacy vendor format')
    if v <= 2:
        page = u32(data, 36)
        hs = [1632, 1648, 1660][v]
        if page < hs or page > 65536 or page & (page - 1):
            raise ValueError('invalid page size')
        if len(data) < page:
            raise ValueError('truncated header')
        if v and u32(data, 1644) != hs:
            raise ValueError('unsupported header size')
        sizes = [u32(data, 8), u32(data, 16), u32(data, 24)]
        if v >= 1: sizes.append(u32(data, 1632))
        if v >= 2: sizes.append(u32(data, 1648))
    else:
        page = 4096
        if len(data) < page or u32(data, 20) != (1580 if v == 3 else 1584):
            raise ValueError('unsupported modern header size')
        if v == 4 and u32(data, 1580):
            raise ValueError('boot signature present; refusing to discard it')
        sizes = [u32(data, 8), u32(data, 12)]
    if not sizes[0]:
        raise ValueError('boot image has no kernel')
    pos = page
    parts = []
    for i, size in enumerate(sizes):
        if v in (1, 2) and i == 3 and size and u64(data, 1636) != pos:
            raise ValueError('noncanonical recovery DTBO offset')
        end = pos + size
        next_pos = align(end, page)
        if next_pos > len(data):
            raise ValueError('truncated boot section')
        if any(data[end:next_pos]):
            raise ValueError('nonzero boot section padding; unsupported vendor layout')
        parts.append(data[pos:end])
        pos = next_pos
    tail = data[pos:]
    if tail and tail != MARKER and any(tail):
        raise ValueError('unknown trailer/signature; refusing to strip it')
    return v, page, bytearray(data[:page]), parts, tail

def repack(data, kernel, partition_size, enable=False):
    v, page, header, parts, tail = parse(data)
    if not kernel or len(kernel) > 0xffffffff:
        raise ValueError('invalid replacement kernel size')
    # Require the builder to supply the same compression/layout family.
    def family(b):
        if b[:2] == b'\x1f\x8b': return 'gzip'
        if b[:4] in (b'\x02\x21\x4c\x18', b'\x04\x22\x4d\x18'): return 'lz4'
        if b[:6] == b'\xfd7zXZ\x00': return 'xz'
        if len(b) >= 60 and b[56:60] == b'ARM\x64': return 'raw-arm64'
        return 'unknown'
    if family(parts[0]) == 'unknown' or family(parts[0]) != family(kernel):
        raise ValueError('replacement kernel compression/layout family differs or unknown')
    # A gzip member may be followed by device-specific appended DTBs.
    # Require exact trailing metadata rather than silently replacing it.
    if family(kernel) == 'gzip':
        def trailing(b):
            d = zlib.decompressobj(16 + zlib.MAX_WBITS)
            raw = d.decompress(b, 256 * 1024 * 1024 + 1)
            if len(raw) > 256 * 1024 * 1024 or not d.eof:
                raise ValueError('invalid or oversized compressed kernel')
            if len(raw) < 60 or raw[56:60] != b'ARM\x64':
                raise ValueError('gzip payload is not an ARM64 Image')
            return d.unused_data
        if trailing(parts[0]) != trailing(kernel):
            raise ValueError('appended gzip kernel metadata/DTB differs')
    else:
        raise ValueError('non-gzip kernel layout requires a device-specific repacker')
    if v <= 2:
        original_cmd = bytes(header[64:576]).split(b'\0',1)[0] + bytes(header[608:1632]).split(b'\0',1)[0]
    else:
        original_cmd = bytes(header[44:1580]).split(b'\0',1)[0]
    if any(x.startswith((b'a20s.mops=',b'a20s.sve=')) for x in original_cmd.split()):
        raise ValueError('Original boot already contains translator flags; manual review required')
    parts[0] = kernel
    struct.pack_into('<I', header, 8, len(kernel))
    if v in (1, 2) and (parts[3] or u64(header, 1636)):
        struct.pack_into('<Q', header, 1636, page + sum(align(len(x), page) for x in parts[:3]))
    if v <= 2:
        # AOSP legacy boot ID covers component content and lengths.
        h = hashlib.sha1()
        for x in parts:
            h.update(x); h.update(struct.pack('<I', len(x)))
        header[576:608] = h.digest() + bytes(12)
    if enable:
        flags = b'a20s.mops=1 a20s.sve=1'
        if v <= 2:
            cmd = bytes(header[64:576]).split(b'\0',1)[0] + bytes(header[608:1632]).split(b'\0',1)[0]
            # AOSP treats cmdline and extra_cmdline as a single 1536-byte buffer.
            if any(x.startswith((b'a20s.mops=',b'a20s.sve=')) for x in cmd.split()): raise ValueError('existing emulator flags; resolve manually')
            cmd = cmd.rstrip() + b' ' + flags
            if len(cmd) >= 1536: raise ValueError('boot command line too long')
            cmd = cmd.ljust(1536,b'\0')
            header[64:576],header[608:1632] = cmd[:512],cmd[512:]
        else:
            cmd = bytes(header[44:1580]).split(b'\0',1)[0].rstrip()
            if any(x.startswith((b'a20s.mops=',b'a20s.sve=')) for x in cmd.split()): raise ValueError('existing emulator flags; resolve manually')
            cmd += b' ' + flags
            if len(cmd) >= 1536: raise ValueError('boot command line too long')
            header[44:1580] = cmd.ljust(1536,b'\0')
    # All-zero tail can be partition padding, resize to original padded length.
    out = bytes(header) + b''.join(pad(x,page) for x in parts)
    if tail == MARKER: out += tail
    elif tail and not any(tail) and len(out) < len(data): out += bytes(len(data)-len(out))
    if len(out) > partition_size: raise ValueError('repacked image exceeds declared partition size')
    nv,np,nh,nparts,ntail = parse(out)
    if (nv,np,nparts) != (v,page,parts):
        raise ValueError('round-trip verification failed')
    return out

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('boot',type=Path);p.add_argument('kernel',type=Path)
    p.add_argument('output',type=Path);p.add_argument('--partition-size',type=int,required=True)
    p.add_argument('--enable',action='store_true')
    a=p.parse_args()
    if a.output.resolve() in (a.boot.resolve(),a.kernel.resolve()):
        p.error('output must be a new file')
    try:
        result=repack(a.boot.read_bytes(),a.kernel.read_bytes(),a.partition_size,a.enable)
        with a.output.open('xb') as f: f.write(result)
    except (ValueError,OSError,struct.error,zlib.error) as e: p.error(str(e))
    print('repacked sha256:',hashlib.sha256(result).hexdigest())
if __name__=='__main__': main()
