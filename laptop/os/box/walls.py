"""The walls of a box: what the page and everything around it may reach. Nothing in here can be opened from outside."""
import os, struct

LIMITS = ['MemoryMax=1G', 'MemorySwapMax=0', 'TasksMax=200', 'CPUQuota=100%', 'CPUQuotaPeriodSec=1s', 'CPUWeight=20', 'OOMPolicy=continue', 'KillSignal=SIGKILL', 'TimeoutStopSec=2']        # The quota counts over a whole second, or the start, which works on several cores, would take a third longer. OOMPolicy: only the page ends, and the strip below it says so. SIGKILL: a frozen one hears nothing else, and signing out would wait for it

# Calls to the kernel that a box may not make. Chromium needs none of them, and has much tighter walls of its own around the page
NO = {'ptrace': 101, 'add_key': 248, 'request_key': 249, 'keyctl': 250, 'perf_event_open': 298, 'open_by_handle_at': 304, 'process_vm_readv': 310, 'process_vm_writev': 311, 'bpf': 321, 'userfaultfd': 323, 'io_uring_setup': 425, 'io_uring_enter': 426, 'io_uring_register': 427}
def calls():
    """As a filter for bwrap --seccomp, for x86-64. Calls of another processor end the program, those of x32 are refused."""
    i = lambda code, jt, jf, k: struct.pack('<HBBI', code, jt, jf, k); n = len(NO)
    b = i(0x20, 0, 0, 4) + i(0x15, 1, 0, 0xC000003E) + i(0x06, 0, 0, 0x80000000) + i(0x20, 0, 0, 0) + i(0x35, n + 1, 0, 0x40000000)
    b += b''.join(i(0x15, n - k, 0, x) for k, x in enumerate(NO.values())) + i(0x06, 0, 0, 0x7fff0000) + i(0x06, 0, 0, 0x00050001)        # let through; EPERM
    f = os.memfd_create('calls', 0); os.write(f, b); os.lseek(f, 0, 0); return f

def chip():
    """The graphics chip that draws the desktop: its one file and its own part of /sys. The NVIDIA chip is not there at all, so no page can wake it."""
    for n in sorted(os.listdir('/dev/dri')) if os.path.isdir('/dev/dri') else []:
        d = os.path.realpath(f'/sys/class/drm/{n}/device')
        if n.startswith('renderD') and open(d + '/vendor').read().strip() != '0x10de': return ['--dev-bind', '/dev/dri/' + n, '/dev/dri/' + n, '--ro-bind', d, d, '--ro-bind', '/sys/dev/char', '/sys/dev/char', '--setenv', '__EGL_VENDOR_LIBRARY_FILENAMES', '/usr/share/glvnd/egl_vendor.d/50_mesa.json']
    return ['--setenv', 'QT_QUICK_BACKEND', 'software']
def zone(): return os.environ.get('TZ') or os.path.realpath('/etc/localtime').partition('/zoneinfo/')[2] or 'UTC'

def around(box, screen, *command):
    """The command within the walls: no network, no home, no /run, no file but the libraries, the fonts and the box's own. screen: the open connection to the engine."""
    ro = [x for d in ('/usr/lib', '/usr/bin/python3', '/etc/fonts', '/etc/ld.so.cache') for x in ('--ro-bind', d, d)] + [x for d in ['/etc/egl', '/var/cache/fontconfig'] + ['/usr/share/' + d for d in ('fonts', 'fontconfig', 'qt6', 'X11/xkb', 'xkeyboard-config-2', 'glvnd', 'libdrm', 'drirc.d', 'mime')] for x in ('--ro-bind-try', d, d)]
    # The flag: a canvas lies in the memory once, not once more in that of the chip with a copy for each look at it. With it the picture of a phone fits into the limit
    env = {'PATH': '/usr/bin', 'QTWEBENGINE_CHROMIUM_FLAGS': '--disable-accelerated-2d-canvas', 'HOME': '/tmp/home', 'XDG_RUNTIME_DIR': '/tmp/run', 'LANG': 'en_US.UTF-8', 'FONTCONFIG_FILE': '/box/fonts.conf', 'TZ': zone(), 'WAYLAND_SOCKET': str(screen), 'QT_QPA_PLATFORM': 'wayland', 'QT_WAYLAND_DISABLE_WINDOWDECORATION': '1', 'QT_WAYLAND_DISABLED_INTERFACES': 'xdg_activation_v1,wl_data_device_manager,zwp_primary_selection_device_manager_v1'}
    return ['bwrap', '--unshare-all', '--die-with-parent', '--new-session', '--clearenv', '--hostname', 'box', '--cap-drop', 'ALL', *ro, '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib', '/lib64', '--symlink', 'lib', '/usr/lib64',
            '--proc', '/proc', '--dev', '/dev', '--tmpfs', '/tmp', '--perms', '0700', '--dir', '/tmp/run', '--perms', '0700', '--dir', '/tmp/home', '--ro-bind', box, '/box', *chip(), *[x for n, v in env.items() for x in ('--setenv', n, v)], '--seccomp', str(calls()), '--', *command]
