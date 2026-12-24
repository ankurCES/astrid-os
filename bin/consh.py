import os,sys,select,termios,time
dev=os.environ.get('DEV','/dev/cu.usbmodemVELA00011')
fd=os.open(dev, os.O_RDWR|os.O_NOCTTY|os.O_NONBLOCK)
a=termios.tcgetattr(fd)
a[0]&=~(termios.BRKINT|termios.ICRNL|termios.INPCK|termios.ISTRIP|termios.IXON|termios.IXOFF)
a[1]&=~(termios.OPOST); a[2]|=termios.CS8; a[3]&=~(termios.ECHO|termios.ICANON|termios.IEXTEN|termios.ISIG)
a[4]=a[5]=termios.B115200; termios.tcsetattr(fd,termios.TCSANOW,a)
def drain(t):
    out=b''; end=time.time()+t
    while time.time()<end:
        r,_,_=select.select([fd],[],[],0.05)
        if r:
            try:
                d=os.read(fd,65536)
                if d: out+=d
            except (BlockingIOError,OSError): break
    return out
drain(0.2)
for c in sys.argv[1:]:
    for ch in c+'\r':
        os.write(fd,ch.encode()); time.sleep(0.015)
    time.sleep(0.6)
    print(drain(1.5).decode(errors='replace'))
os.close(fd)
