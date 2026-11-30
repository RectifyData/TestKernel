#!/usr/bin/env python3
import gzip
import importlib.util
from pathlib import Path
import struct
import unittest

spec = importlib.util.spec_from_file_location('repack', Path(__file__).with_name('repack-boot.py'))
m = importlib.util.module_from_spec(spec)
spec.loader.exec_module(m)

def kernel(n):
    return gzip.compress(bytes(56)+b'ARM\x64'+bytes(n),mtime=0)

def boot(v, k, tail=b''):
    page=4096
    h=bytearray(page)
    h[:8]=b'ANDROID!'
    struct.pack_into('<I',h,40,v)
    struct.pack_into('<I',h,8,len(k))
    if v<3:
        struct.pack_into('<I',h,36,page)
        struct.pack_into('<I',h,16,3)
        struct.pack_into('<I',h,24,4)
        p=[k,b'ram',b'seco']
        if v:
            struct.pack_into('<I',h,1644,[0,1648,1660][v])
            struct.pack_into('<I',h,1632,4)
            struct.pack_into('<Q',h,1636,page+sum(m.align(len(x),page) for x in p))
            p.append(b'dtbo')
        if v==2:
            struct.pack_into('<I',h,1648,3)
            p.append(b'dtb')
    else:
        struct.pack_into('<I',h,12,3)
        struct.pack_into('<I',h,20,1580 if v==3 else 1584)
        p=[k,b'ram']
    return bytes(h)+b''.join(m.pad(x,page) for x in p)+tail

class Test(unittest.TestCase):
    def test_headers(self):
        for v in range(5):
            old=boot(v,kernel(4))
            new=m.repack(old,kernel(5000),65536,True)
            self.assertEqual(m.parse(old)[3][1:],m.parse(new)[3][1:])
            self.assertEqual(m.parse(new)[3][0],kernel(5000))
            self.assertIn(b'a20s.mops=1 a20s.sve=1',new[:4096])
    def test_reject(self):
        old=boot(0,kernel(4))
        for image in (old+b'unknown',old[:-10],old+b'AVBf'+bytes(60)):
            with self.assertRaises(ValueError): m.repack(image,kernel(10),65536)
        with self.assertRaises(ValueError): m.repack(old,kernel(10),4096)
        with self.assertRaises(ValueError): m.repack(old,kernel(10)+b'different dtb',65536)
    def test_existing_flags(self):
        old=bytearray(boot(0,kernel(4)))
        old[64:64+len(b'a20s.sve=1')]=b'a20s.sve=1'
        with self.assertRaises(ValueError): m.repack(bytes(old),kernel(10),65536)
        with self.assertRaises(ValueError): m.repack(bytes(old),kernel(10),65536,True)
    def test_marker(self):
        old=boot(0,kernel(4)+b'dtb',m.MARKER)
        new=m.repack(old,kernel(10)+b'dtb',65536)
        self.assertTrue(new.endswith(m.MARKER))
if __name__=='__main__': unittest.main()
