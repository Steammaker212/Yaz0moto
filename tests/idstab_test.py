"""
Tests for the IDs tab (yaz0moto/idstab.py): which sprites use each event / movement / other
ID, how, and the problems it points out.

Run from anywhere:   python tests/idstab_test.py
"""
import faulthandler; faulthandler.dump_traceback_later(120, exit=True)
import os
import sys
import types

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

from PyQt5 import QtWidgets  # noqa: E402
app = QtWidgets.QApplication([])

from yaz0moto import idstab  # noqa: E402
from yaz0moto.movementpreview import LINK_BITS  # noqa: E402

results = []


def check(label, ok, detail=''):
    results.append((label, bool(ok)))
    print(('PASS ' if ok else 'FAIL ') + label + ('' if ok else '  %r' % (detail,)))


# Sprites carry their ID fields directly: (title, id_type, value, bits)
idstab.id_fields = lambda sprite: iter(sprite.ids)


def spr(type, *ids, zone=0, x=0):
    return types.SimpleNamespace(type=type, ids=list(ids), objx=x, objy=0, nearestZone=lambda: zone)


mov = lambda v: ('Movement ID', 'movement', v, LINK_BITS)
switch = spr(40, ('Target Event ID', 'event', 5, (1, 9)))
door = spr(41, ('Triggering Event ID', 'event', 5, (1, 9)))
lonely = spr(41, ('Triggering Event ID', 'event', 7, (1, 9)))
chainer = spr(42, ('Triggering Event ID', 'event', 10, (1, 9)), ('Last Event ID', 'event', 12, (9, 17)))
chained = spr(41, ('Triggering Event ID', 'event', 12, (1, 9)))
twoway = spr(70, mov(3))
platform = spr(56, mov(3))
far_platform = spr(56, mov(3), zone=1)
path = spr(100, mov(9))
sway = spr(68, mov(9))
pipe = spr(57, mov(9))
other_zero = spr(56, mov(0))
area = types.SimpleNamespace(sprites=[switch, door, lonely, chainer, chained, twoway, platform, far_platform, path,
                                      sway, pipe, other_zero], pathdata=[], locations=[])
found = idstab.collect(area, start_events=1 << (20 - 1))
problems = lambda t, k: idstab.problems(t, k[0] if isinstance(k, tuple) else k, found[t][k], area, 1 << 19)

check('events: who turns them on and who reacts', {u.role for u in found['event'][5]} == {'sets', 'listens'}
      and not problems('event', 5))
check('an event nothing turns on is pointed out', problems('event', 7))
check('the chainer turns on the events after its trigger up to its last one',
      any(u.sprite is chainer and u.role == 'sets' for u in found['event'][11])
      and any(u.sprite is chainer and u.role == 'sets' for u in found['event'][12]) and not problems('event', 12))
check('an event on at the start is listed even if no sprite uses it', 20 in found['event'] and not problems('event', 20))
check('movement IDs are per zone', len(found['movement'][(3, 0)]) == 2 and len(found['movement'][(3, 1)]) == 1)
check('...a movement ID with no controller in its zone is pointed out',
      problems('movement', (3, 1)) and not problems('movement', (3, 0)))
check('controllers of different kinds may share an ID (as in Nintendo\'s 5-4)', not problems('movement', (9, 0)))
area.sprites.append(spr(70, mov(3)))
found = idstab.collect(area)
check('...two of the same kind may not', problems('movement', (3, 0)))
check('movement ID 0 is only listed when a controller uses it', (0, 0) not in found['movement'])

failed = [label for label, ok in results if not ok]
print('\n%d/%d passed' % (len(results) - len(failed), len(results)))
sys.exit(1 if failed else 0)
