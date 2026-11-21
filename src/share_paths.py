"""File paths on network shares, independent of each computer's drive letters. No Qt.

One share can be Y: on one computer, Z: on another and /mnt/prj003 on Linux. A
shared view therefore records each file as its share (\\\\server\\share) and the
path inside it, and each computer finds the file again through its own mapping:

    share_of('Y:\\users\\me\\slide.png')      -> ('\\\\server\\share', 'users/me/slide.png')
    candidates(entry)                        -> ['Z:\\users\\me\\slide.png', '\\\\server\\share\\users\\me\\slide.png', ...]

Mappings are (local root, share) pairs: ('Y:', '\\\\server\\share') on Windows,
('/mnt/prj003', '\\\\server\\share') on Linux. Tests pass their own.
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
    if DRIVE.match(root):
        return root.rstrip('\\/') + '\\' + inside.replace('/','\\')
    return root.rstrip('/') + '/' + inside


def candidates(entry,mappings=None,windows=None):
    """Where a recorded file may be on this computer, best first: a drive mapped to its
    share, then the share's own UNC path (Windows), then the path as it was saved."""
    mappings = local_mappings() if mappings is None else mappings
    windows = sys.platform.startswith('win') if windows is None else windows
    share,inside,saved = entry.get('share'),entry.get('path'),entry.get('as_saved')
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
