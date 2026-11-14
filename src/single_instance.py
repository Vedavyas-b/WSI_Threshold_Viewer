"""One app window per user: a second launch hands its files to the running app.

Double-clicking a .wsiview while the app is open must open it there, in a new tab,
instead of starting another window. The first launch listens on a local channel
named for the user; a later launch sends it the file paths and exits.

The paths end with an empty line. The running app answers "ok" once it has read
them, and only then does the sender disconnect: disconnecting straight after
writing can lose the unread data on Windows.
"""
import getpass
import re

from PySide6 import QtCore as C, QtNetwork as N

TIMEOUT_MS = 1000
END = b'\n\n'
ACK = b'ok'


def channel_name(app_id):
    """A local channel name for this user, from characters every system accepts."""
    try:
        user = getpass.getuser()
    except Exception:
        user = 'user'
    return re.sub(r'[^A-Za-z0-9_.-]','_',f'{app_id}-{user}')


def send_to_running(name,paths):
    """Hand paths to an app already running on channel name. True when one received them."""
    socket = N.QLocalSocket()
    socket.connectToServer(name)
    if not socket.waitForConnected(TIMEOUT_MS):
        return False
    socket.write('\n'.join(paths).encode('utf-8') + END)
    socket.flush()
    socket.waitForBytesWritten(TIMEOUT_MS)
    # Wait for the running app to confirm it read the paths before disconnecting.
    socket.waitForReadyRead(3*TIMEOUT_MS)
    socket.disconnectFromServer()
    return True


class SingleInstance(C.QObject):
    """Listens on channel name; files_received gives the paths sent by later launches
    (an empty list when one was started without files, to bring the window forward)."""
    files_received = C.Signal(list)

    def __init__(self,name,parent=None):
        super().__init__(parent)
        self.name = name
        self.server = N.QLocalServer(self)
        self.server.newConnection.connect(self.accept)

    def listen(self):
        """Start listening. A channel left behind by a crashed run is cleared first."""
        if self.server.listen(self.name):
            return True
        N.QLocalServer.removeServer(self.name)
        return self.server.listen(self.name)

    def accept(self):
        while self.server.hasPendingConnections():
            socket = self.server.nextPendingConnection()
            socket.setProperty('received',b'')
            socket.readyRead.connect(lambda s=socket:self.read(s))
            socket.disconnected.connect(socket.deleteLater)

    def read(self,socket):
        received = bytes(socket.property('received')) + bytes(socket.readAll())
        socket.setProperty('received',received)
        if not received.endswith(END):
            return   # more is on its way
        socket.write(ACK)
        socket.flush()
        text = received[:-len(END)].decode('utf-8','replace')
        self.files_received.emit([line for line in text.splitlines() if line.strip()])
