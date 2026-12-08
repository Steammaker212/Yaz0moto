"""
Tests for Discord Rich Presence (yaz0moto/discordpresence.py): the activity it shows, and
the IPC framing it sends, against a fake Discord on a local socket.

Run from anywhere:   python tests/discord_test.py
"""
import faulthandler; faulthandler.dump_traceback_later(60, exit=True)
import json
import os
import socket
import struct
import sys
import tempfile
import threading

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from yaz0moto import globals  # noqa: E402
from yaz0moto.misc import JsonSettings, setSetting  # noqa: E402
globals.settings = JsonSettings(os.path.join(tempfile.mkdtemp(), 'settings.json'))
from yaz0moto import discordpresence as dp  # noqa: E402

results = []


def check(label, ok, detail=''):
    results.append((label, bool(ok)))
    print(('PASS ' if ok else 'FAIL ') + label + ('' if ok else '  %r' % (detail,)))


a = dp.activity_for('1-1', 2, 3, 'New Super Mario Bros. U Deluxe')
check('the activity names the level, area and game',
      a['details'] == 'Editing 1-1' and a['state'] == 'Area 2 of 3 - New Super Mario Bros. U Deluxe'
      and a['assets']['large_image'] == 'logo' and 'start' in a['timestamps']
      and a['buttons'] == [{'label': 'Get Yaz0moto', 'url': 'https://github.com/Steammaker212/Yaz0moto'}])
private = dp.activity_for('1-1', 2, 3, 'New Super Mario Bros. U', show_level=False)
check('...or keeps them private', private['details'] == 'Editing a level' and '1-1' not in json.dumps(private))
check("Yaz0moto's own Discord application is built in", dp.DEFAULT_CLIENT_ID.isdigit() and dp.enabled())
dp.DEFAULT_CLIENT_ID = ''
check('nothing is sent without an application ID', not dp.enabled())
import types  # noqa: E402
nsmbudx = types.SimpleNamespace(name='New Super Mario Bros. U Deluxe', source='game', base=None)
mod = types.SimpleNamespace(name='Project-SteamDX', source='mod', base=nsmbudx)
check("the game shown is the mod, or the game it's for",
      dp.game_name(mod) == 'Project-SteamDX' and dp.game_name(mod, base=True) == 'New Super Mario Bros. U Deluxe'
      and dp.game_name(nsmbudx, base=True) == 'New Super Mario Bros. U Deluxe' and dp.game_name(None) is None)

# A fake Discord: reads frames, answers each one
ours, theirs = socket.socketpair()
received = []


def discord():
    def read(n):
        data = b''
        while len(data) < n:
            chunk = theirs.recv(n - len(data))
            if not chunk:
                raise EOFError
            data += chunk
        return data
    try:
        while True:
            op, size = struct.unpack('<II', read(8))
            payload = json.loads(read(size))
            received.append((op, payload))
            reply = json.dumps({'cmd': payload.get('cmd', 'DISPATCH'), 'evt': 'READY' if op == 0 else None}).encode()
            theirs.sendall(struct.pack('<II', 1, len(reply)) + reply)
    except (EOFError, OSError):
        pass


server = threading.Thread(target=discord, daemon=True)
server.start()


RealConnection = dp._Connection


def fake_connection():
    c = RealConnection.__new__(RealConnection)
    c.pipe, c.sock = None, ours
    return c


dp._Connection = fake_connection
setSetting('DiscordClientID', '123456789')
globals.mainWindow = type('W', (), {'fileTitle': '5-4.sarc'})()
globals.Area = type('A', (), {'areanum': 1})()
globals.Level = type('L', (), {'areas': [1]})()
globals.gamedef = type('G', (), {'name': 'New Super Luigi U'})()
check('with an application ID it is on', dp.enabled())
dp.update()
for _ in range(200):
    if len(received) >= 2:
        break
    threading.Event().wait(0.01)
check('it introduces itself with the application ID', received and received[0] == (0, {'v': 1, 'client_id': '123456789'}),
      received[:1])
frame = received[1][1] if len(received) > 1 else {}
check('then sets the activity for this process',
      frame.get('cmd') == 'SET_ACTIVITY' and frame['args']['pid'] == os.getpid()
      and frame['args']['activity']['details'] == 'Editing 5-4' and frame['args']['activity']['state'] == 'New Super Luigi U',
      frame)
dp.update()  # the same activity again: nothing new is sent
dp.shutdown()
check('the same activity isn\'t sent twice, and closing clears it',
      len(received) == 3 and received[2][1]['args']['activity'] is None, [r[1].get('args') for r in received])

failed = [label for label, ok in results if not ok]
print('\n%d/%d passed' % (len(results) - len(failed), len(results)))
sys.exit(1 if failed else 0)
