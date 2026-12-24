#!/usr/bin/env python3
import struct, sys, hashlib
def pad(b,n): return b + b'\0'*((n-len(b)%n)%n)
kernel, ramdisk, dtb, out = sys.argv[1:5]
cmdline = sys.argv[5] if len(sys.argv)>5 else "console=tty0 loglevel=4"
k=open(kernel,'rb').read()+open(dtb,'rb').read(); r=open(ramdisk,'rb').read(); PS=4096
hdr=struct.pack('<8s10I16s512s32s1024s', b'ANDROID!', len(k),0x8000,len(r),0x1000000,0,0,0x100,PS,0,0, b'vela', cmdline.encode(), hashlib.sha1(k+r).digest()+b'\0'*12, b'')
open(out,'wb').write(pad(hdr,PS)+pad(k,PS)+pad(r,PS)); print(out, len(k), len(r))
