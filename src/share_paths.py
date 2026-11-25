"""File paths on network shares, independent of each computer's drive letters. No Qt.

One share can be Y: on one computer, Z: on another and /mnt/prj003 on Linux. A
shared view therefore records each file as its share (\\\\server\\share) and the
path inside it, and each computer finds the file again through its own mapping:

    share_of('Y:\\users\\me\\slide.png')      -> ('\\\\server\\share', 'users/me/slide.png')
    candidates(entry)                        -> ['Z:\\users\\me\\slide.png', '\\\\server\\share\\users\\me\\slide.png', ...]

Mappings are (local root, share) pairs: ('Y:', '\\\\server\\share') on Windows,
('/mnt/prj003', '\\\\server\\share') on Linux. Tests pass their own.

Some shares are read as another (SHARE_ALIASES): a slide path on cl002 is read
from cl006, where those slides are kept now.
"""
import os
import re
import string
import sys

def shown_path(path):
    """path as this computer writes it, for tooltips, messages and the clipboard:
    one kind of separator, so a Windows path never mixes / and \\
    (//server/share/folder\\file.csv becomes \\\\server\\share\\folder\\file.csv).
    Elsewhere paths are shown as they are. Empty stays empty."""
    if not path:
        return ''
    text = str(path)
    return os.path.normpath(text) if os.sep == '\\' else text


def shown_paths(text):
    """shown_path for each line of text (several folders or files, one per line)."""
    return '\n'.join(shown_path(line) if line else '' for line in (text or '').split('\n'))


UNC = re.compile(r'^[\\/]{2}([^\\/]+)[\\/]+([^\\/]+)(?:[\\/]+(.*))?$')
DRIVE = re.compile(r'^([A-Za-z]):(?:[\\/]+(.*))?$')
NETWORK_FILESYSTEMS = {'cifs','smb3','smbfs'}
# Shares read as another share, by name in lower case: paths written for cl002
# (/mnt/cl002/..., \\\\server\\cl002\\..., or a drive mapped to it) are read from cl006.
SHARE_ALIASES = {'cl002':'cl006'}


def aliased_name(name):
    """The share a share name is read as: its alias target, else itself."""
    return SHARE_ALIASES.get(str(name).lower(),name)


def aliased_share(share):
    """\\\\server\\cl006 for \\\\server\\cl002; any other share (or None) as it is."""
    match = UNC.match(share or '')
    if not match or match.group(3) or aliased_name(match.group(2)) == match.group(2):
        return share
    return unc_share(match.group(1),aliased_name(match.group(2)))


def aliased(path,mappings=None):
    """path, with a share read as another (SHARE_ALIASES) replaced by that one:
    /mnt/cl002/a.svs as /mnt/cl006/a.svs, \\\\server\\cl002\\a.svs as \\\\server\\cl006\\a.svs,
    and a file on a drive mapped to cl002 as the same file on the drive mapped to
    cl006 (else on \\\\server\\cl006). Other paths are returned unchanged."""
    text = str(path)
    if not SHARE_ALIASES:
        return text
    match = UNC.match(text)
    if match:
        server,share,rest = match.groups()
        if aliased_name(share) == share:
            return text
        root = unc_share(server,aliased_name(share))
        return join(root,clean(rest)) if clean(rest) else root
    if DRIVE.match(text):
        mappings = local_mappings() if mappings is None else mappings
        located = share_of(text,mappings)
        target = aliased_share(located[0]) if located else None
        if not located or target == located[0]:
            return text
        for root,mapped in mappings:
            if DRIVE.match(root) and share_key(mapped) == share_key(target):
                return join(root,located[1])
        return join(target,located[1])
    if text.startswith('/') and not text.startswith('//'):
        parts = text.split('/')
        # Among the first folders only, as linux_share_root looks for a share.
        for index in range(1,min(len(parts)-1,4)):
            if aliased_name(parts[index]) != parts[index]:
                parts[index] = aliased_name(parts[index])
                return '/'.join(parts)
    return text


def share_key(share):
    """A share written one way for comparing: \\\\server\\share in lower case."""
    return share.replace('/','\\').rstrip('\\').lower()


def unc_share(server,share):
    return f'\\\\{server}\\{share}'


def local_mappings():
    """This computer's network shares: mapped drive letters on Windows, mounts elsewhere."""
    return windows_mappings() if sys.platform.startswith('win') else mount_mappings()


def windows_mappings():
    """[('Y:', '\\\\server\\share'), ...] for every mapped network drive."""
    import ctypes
    from ctypes import wintypes
    try:
        connection = ctypes.WinDLL('mpr').WNetGetConnectionW
    except OSError:
        return []
    connection.argtypes = [wintypes.LPCWSTR,wintypes.LPWSTR,ctypes.POINTER(wintypes.DWORD)]
    connection.restype = wintypes.DWORD
    mappings = []
    for letter in string.ascii_uppercase:
        size = wintypes.DWORD(1024)
        buffer = ctypes.create_unicode_buffer(size.value)
        if connection(f'{letter}:',buffer,ctypes.byref(size)) == 0 and UNC.match(buffer.value):
            server,share,_ = UNC.match(buffer.value).groups()
            mappings.append((f'{letter}:',unc_share(server,share)))
    return mappings


def mount_mappings(mounts_file='/proc/mounts'):
    """[('/mnt/prj003', '\\\\server\\share'), ...] for mounted network shares."""
    mappings = []
    try:
        with open(mounts_file,encoding='utf-8') as handle:
            lines = handle.readlines()
    except OSError:
        return mappings
    for line in lines:
        parts = line.split()
        if len(parts) < 3 or parts[2] not in NETWORK_FILESYSTEMS:
            continue
        # /proc/mounts writes a space in a name as \040.
        source,mount_point = (part.replace('\\040',' ') for part in parts[:2])
        match = UNC.match(source)
        if match:
            server,share,_ = match.groups()
            mappings.append((mount_point.rstrip('/') or '/',unc_share(server,share)))
    return mappings


def share_of(path,mappings=None):
    """(share, path inside it with / separators) for a file on a network share, or None."""
    path = str(path)
    match = UNC.match(path)
    if match:
        server,share,rest = match.groups()
        return unc_share(server,share),clean(rest)
    mappings = local_mappings() if mappings is None else mappings
    match = DRIVE.match(path)
    if match:
        letter,rest = match.groups()
        for root,share in mappings:
            if root.rstrip(':\\/').upper() == letter.upper():
                return share,clean(rest)
        return None
    for root,share in sorted(mappings,key=lambda item:len(item[0]),reverse=True):
        if not DRIVE.match(root) and (path == root or path.startswith(root.rstrip('/')+'/')):
            return share,clean(path[len(root):])
    return None


def clean(rest):
    return '/'.join(part for part in re.split(r'[\\/]+',rest or '') if part)


def join(root,inside):
    """A local path from a mapping root and a path inside the share."""
    if DRIVE.match(root) or UNC.match(root):
        return root.rstrip('\\/') + '\\' + inside.replace('/','\\')
    return root.rstrip('/') + '/' + inside


def candidates(entry,mappings=None,windows=None):
    """Where a recorded file may be on this computer, best first: a drive mapped to its
    share, then the share's own UNC path (Windows), then the path as it was saved."""
    mappings = local_mappings() if mappings is None else mappings
    windows = sys.platform.startswith('win') if windows is None else windows
    share,inside,saved = entry.get('share'),entry.get('path'),entry.get('as_saved')
    share = aliased_share(share)
    if saved:
        saved = aliased(saved,mappings)
    found = []
    if share and inside:
        for root,mapped in mappings:
            if share_key(mapped) == share_key(share):
                found.append(join(root,inside))
        if windows:
            found.append(share.rstrip('\\/') + '\\' + inside.replace('/','\\'))
    if saved:
        found.append(saved)
    unique = []
    for path in found:
        if path not in unique:
            unique.append(path)
    return unique


def resolve(entry,mappings=None,exists=os.path.isfile,windows=None):
    """The first candidate that exists on this computer, or None."""
    for path in candidates(entry,mappings,windows):
        try:
            if exists(path):
                return path
        except OSError:
            continue
    return None


def share_name(share):
    """'cl006' for \\\\server\\cl006."""
    match = UNC.match(share)
    return match.group(2) if match else ''


def linux_share_root(parts,mappings=None,exists=os.path.isdir):
    """(local root, how many leading folders it stands for) for a Linux path's
    folders, or None.

    Linux mounts each share under a folder named after it (\\\\server\\cl006 as
    /mnt/cl006), so the share is found by that name among the first folders:
    ['mnt','cl006',...] gives ('Z:', 2) where Z: is mapped to \\\\server\\cl006.
    Without such a drive, the share's own UNC path is used when a mapped drive's
    server offers it (checked on the share, never on a file)."""
    mappings = local_mappings() if mappings is None else mappings
    folders = parts[:-1][:3]   # the file's own name is never a share
    named = {}
    for root,share in mappings:
        named.setdefault(share_name(share).lower(),root)
    for index,part in enumerate(folders):
        root = named.get(part.lower())
        if root:
            return root,index+1
    servers = []
    for _,share in mappings:
        match = UNC.match(share)
        if match and match.group(1).lower() not in [server.lower() for server in servers]:
            servers.append(match.group(1))
    for index,part in enumerate(folders):
        for server in servers:
            share = unc_share(server,part)
            try:
                if exists(share):
                    return share,index+1
            except OSError:
                continue
    return None


def linux_path_on_windows(path,mappings=None,exists=os.path.isdir,roots=None):
    """A Linux path on a network share (/mnt/cl006/Kidney/a.svs) as this Windows
    computer reaches it (Z:\\Kidney\\a.svs), or None. roots: a dict kept across
    calls, so each share is looked up once for a whole list."""
    parts = [part for part in aliased(path).split('/') if part]
    key = tuple(part.lower() for part in parts[:-1][:3])
    if roots is not None and key in roots:
        found = roots[key]
    else:
        found = linux_share_root(parts,mappings,exists)
        if roots is not None:
            roots[key] = found
    if found is None:
        return None
    root,used = found
    return join(root,'/'.join(parts[used:]))
