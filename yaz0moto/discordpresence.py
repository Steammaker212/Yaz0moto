#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Yaz0moto Level Editor
# This file is part of Yaz0moto, a fork of Pyamoto.
# See LICENSE.txt for more information.
"""
Discord Rich Presence: shows "Editing 1-1 (area 2), New Super Mario Bros. U Deluxe" on the
user's Discord profile while Yaz0moto is open.

It talks to the Discord app running on the same computer through its local IPC socket
(a named pipe on Windows, a Unix socket elsewhere), the documented RPC framing: a little
endian op code and length, then JSON. Nothing goes over the network from here, and nothing
happens when Discord isn't running, the setting is off, or no application ID is set.

Everything runs on one background thread: the editor only hands it the newest activity.
"""

import json
import os
import socket
import struct
import sys
import tempfile
import threading
import time
import uuid

from . import globals
from .misc import setting

# The Discord application whose name and logo the presence shows ("Yaz0moto"). A fork can
# use its own: the DiscordClientID setting (settings.json) replaces it.
DEFAULT_CLIENT_ID = '1578452494143455242'

OP_HANDSHAKE, OP_FRAME, OP_CLOSE = 0, 1, 2
REPO_URL = 'https://github.com/Steammaker212/Yaz0moto'
RETRY_SECONDS = 15


def enabled():
    value = setting('DiscordPresence', True)
    if isinstance(value, str):
        value = value.strip().lower() in ('true', '1', 'yes')
    return bool(value) and bool(client_id())


def client_id():
    return str(setting('DiscordClientID', '') or DEFAULT_CLIENT_ID).strip()


def _socket_paths():
    if sys.platform.startswith('win'):
        return [r'\\?\pipe\discord-ipc-%d' % i for i in range(10)]
    bases = [os.environ.get(k) for k in ('XDG_RUNTIME_DIR', 'TMPDIR', 'TMP', 'TEMP')] + [tempfile.gettempdir(), '/tmp']
    paths = []
    for base in bases:
        if not base:
            continue
        # Flatpak and Snap builds of Discord put the socket in a folder of their own
        for sub in ('', 'app/com.discordapp.Discord', 'snap.discord'):
            for i in range(10):
                path = os.path.join(base, sub, 'discord-ipc-%d' % i)
                if path not in paths:
                    paths.append(path)
    return paths


class _Connection:
    """One open IPC connection: send a framed JSON payload, read the reply."""

    def __init__(self):
        self.pipe = self.sock = None
        for path in _socket_paths():
            try:
                if sys.platform.startswith('win'):
                    self.pipe = open(path, 'r+b', buffering=0)
                else:
                    if not os.path.exists(path):
                        continue
                    sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                    sock.settimeout(5)
                    sock.connect(path)
                    self.sock = sock
                return
            except OSError:
                continue
        raise OSError('Discord is not running')

    def _write(self, data):
        if self.pipe is not None:
            self.pipe.write(data)
            self.pipe.flush()
        else:
            self.sock.sendall(data)

    def _read(self, size):
        out = b''
        while len(out) < size:
            chunk = self.pipe.read(size - len(out)) if self.pipe is not None else self.sock.recv(size - len(out))
            if not chunk:
                raise OSError('Discord closed the connection')
            out += chunk
        return out

    def send(self, op, payload):
        data = json.dumps(payload).encode('utf-8')
        self._write(struct.pack('<II', op, len(data)) + data)
        op, size = struct.unpack('<II', self._read(8))
        reply = json.loads(self._read(size).decode('utf-8') or '{}')
        if op == OP_CLOSE or reply.get('evt') == 'ERROR':
            raise OSError(reply.get('data', {}).get('message') or reply.get('message') or 'Discord refused')
        return reply

    def close(self):
        for handle in (self.pipe, self.sock):
            try:
                if handle is not None:
                    handle.close()
            except OSError:
                pass


class _Presence(threading.Thread):
    def __init__(self):
        super().__init__(name='Discord presence', daemon=True)
        self.lock = threading.Condition()
        self.wanted = None      # the activity to show (None: clear it)
        self.dirty = False
        self.stopping = False

    def set(self, activity):
        with self.lock:
            if activity != self.wanted:
                self.wanted, self.dirty = activity, True
                self.lock.notify()

    def stop(self):
        with self.lock:
            self.stopping, self.dirty = True, True
            self.lock.notify()

    def run(self):
        connection, connected_id = None, None
        while True:
            with self.lock:
                while not self.dirty:
                    self.lock.wait(RETRY_SECONDS if connection is None and self.wanted else None)
                    if connection is None and self.wanted:
                        break
                self.dirty = False
                activity, stopping = self.wanted, self.stopping
            try:
                cid = client_id()
                if connection is not None and connected_id != cid:
                    connection.close()
                    connection = None
                if stopping or not activity or not cid:
                    if connection is not None:
                        connection.send(OP_FRAME, _command(None))
                    if stopping:
                        break
                    continue
                if connection is None:
                    connection = _Connection()
                    connection.send(OP_HANDSHAKE, {'v': 1, 'client_id': cid})
                    connected_id = cid
                connection.send(OP_FRAME, _command(activity))
            except Exception:  # Discord gone or misbehaving: never let the presence break anything
                if connection is not None:
                    connection.close()
                connection = None
                with self.lock:  # try again later (Discord may start after Yaz0moto)
                    if not self.stopping:
                        self.lock.wait(RETRY_SECONDS)
                        self.dirty = True
        if connection is not None:
            connection.close()


def _command(activity):
    return {'cmd': 'SET_ACTIVITY', 'args': {'pid': os.getpid(), 'activity': activity}, 'nonce': str(uuid.uuid4())}


_thread = None
_started = int(time.time())


def activity_for(level, area, areas, game, show_level=True):
    """The activity Discord shows, as a dict (pure: tests call it)."""
    details = 'Editing a level'
    if show_level and level:
        details = 'Editing %s' % level
    state = game or 'New Super Mario Bros. U'
    if show_level and areas and areas > 1:
        state = 'Area %d of %d - %s' % (area, areas, state)
    return {
        'details': details[:128],
        'state': state[:128],
        'timestamps': {'start': _started},
        'assets': {'large_image': 'logo', 'large_text': 'Yaz0moto level editor'},
        # A link button for people looking at the profile (Discord doesn't show it to yourself)
        'buttons': [{'label': 'Get Yaz0moto', 'url': REPO_URL}],
    }


def game_name(gamedef, base=False):
    """The game definition's name, or with base the name of the game it's a mod of."""
    if base:
        seen = set()
        while gamedef is not None and getattr(gamedef, 'source', None) == 'mod' and id(gamedef) not in seen:
            seen.add(id(gamedef))
            gamedef = getattr(gamedef, 'base', None)
    return getattr(gamedef, 'name', None)


def update():
    """Shows what the editor has open now (call it when the level, area or game changes)."""
    global _thread
    if not enabled():
        if _thread is not None:
            _thread.set(None)
        return
    if _thread is None:
        _thread = _Presence()
        _thread.start()
    mw = getattr(globals, 'mainWindow', None)
    level = getattr(mw, 'fileTitle', None)
    if level:
        level = os.path.splitext(level)[0]
    area = getattr(getattr(globals, 'Area', None), 'areanum', 1) or 1
    level_obj = getattr(globals, 'Level', None)
    areas = len(getattr(level_obj, 'areas', ()) or ()) or 1
    game = game_name(getattr(globals, 'gamedef', None), str(setting('DiscordGameName', 'mod')) == 'game')
    show = setting('DiscordShowLevel', True)
    if isinstance(show, str):
        show = show.strip().lower() in ('true', '1', 'yes')
    _thread.set(activity_for(level, area, areas, game, bool(show)))


def shutdown():
    if _thread is not None:
        _thread.stop()
        _thread.join(2)
