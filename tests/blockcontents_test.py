"""
Tests for block contents (one 5-bit setting split over two nybbles, with Deluxe's extra
values), Exclude Embedded Resources, Select Same Kind and the palette's note tooltips.

Run from anywhere:   python tests/blockcontents_test.py
"""
import faulthandler; faulthandler.dump_traceback_later(120, exit=True)
import os
import sys
import types
from unittest import mock
from xml.etree import ElementTree as etree

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

try:
    import fastyz  # noqa: F401
except ImportError:
    sys.modules['fastyz'] = types.SimpleNamespace(compress=lambda d: b'Yaz0' + bytes(12) + d,
                                                  decompress=lambda d: d[16:])

import SarcLib  # noqa: E402
from PyQt5 import QtCore, QtGui, QtWidgets  # noqa: E402
app = QtWidgets.QApplication([])

from yaz0moto import globals  # noqa: E402
globals.mainWindow = mock.MagicMock()
globals.NumberFont = QtGui.QFont()

from yaz0moto import level as L, sprites  # noqa: E402
from yaz0moto.gamedefs import MiyamotoGameDefinition  # noqa: E402
from yaz0moto.misc import SpriteDefinition, extract_field_value  # noqa: E402
from yaz0moto.widgets import SpriteEditorWidget, SpritePickerWidget  # noqa: E402

results = []


def check(label, ok, detail=''):
    results.append((label, bool(ok)))
    print(('PASS ' if ok else 'FAIL ') + label + ('' if ok else '  %r' % (detail,)))


# ---------------------------------------------------------------- bits of a field
parse = SpriteDefinition.parseBits
check('nybble, nybble range, bit and bit range parse as before',
      [parse('20', 2), parse('21-22', 2), parse('52', 0), parse('49-51', 0)]
      == [((77, 81), 4), ((81, 89), 8), (52, 1), ((49, 52), 3)])
CONTENTS, width = parse('52,77-80', 0)
check('several runs are joined', (CONTENTS, width) == ([(52, 53), (77, 81)], 5))


def data(contents, rest=0):
    d = bytearray([rest]) * 12
    d[6] = (d[6] & ~0x10) | (contents & 0x10)
    d[9] = (d[9] & 0xF0) | (contents & 0xF)
    return bytes(d)


decoder = SpriteEditorWidget.PropertyDecoder()
decoder.bit = CONTENTS
check('reading: the lowest bit of nybble 13 is worth 16',
      all(extract_field_value(data(n, r), CONTENTS) == n for n in range(32) for r in (0, 0xFF)))
check('writing changes only those five bits',
      all(decoder.insertvalue(data(a, r), b) == data(b, r) for a in (0, 16, 31) for b in range(32) for r in (0, 0xFF)))
has_diff = SpriteEditorWidget._fieldHasDiff
check('editing several actors: a difference in either run counts, one between them doesn\'t',
      has_diff(None, decoder, data(16)) and has_diff(None, decoder, data(1))
      and not has_diff(None, decoder, bytes([0xFF] * 6 + [0xEF, 0xFF, 0xFF, 0xF0, 0xFF, 0xFF])))

# ---------------------------------------------------------------- the blocks' definitions
BLOCKS = (59, 60, 61, 147, 148, 154, 190, 191, 205, 233, 234, 295, 338, 397, 398, 422, 475, 525, 526, 678, 683, 692,
          701, 704, 706, 707)
elements = {int(e.get('id')): e for e in etree.parse('yaz0data/games/NSMBU/spritedata.xml').getroot() if e.tag == 'sprite'}


def contents_field(i):
    sdef = SpriteDefinition()
    sdef.loadFrom(elements[i])
    return [f for f in sdef.fields if f[2] == CONTENTS], sdef


for deluxe in (False, True):
    globals.IsNSMBUDX = deluxe
    wrong = []
    for i in BLOCKS:
        found, sdef = contents_field(i)
        values = [v for v, _ in found[0][3].entries] if len(found) == 1 else None
        if values != list(range(21 if deluxe and i != 338 else 17)) or any(f[0] == 0 and f[2] == (49, 53) for f in sdef.fields):
            wrong.append((i, values))
    check('%s: every block has one Contains list, without the acorn checkbox' % ('Deluxe' if deluxe else 'Wii U'), not wrong, wrong)
box = dict(contents_field(338)[0][0][3].entries)
check('the Wooden Box has its own table', box[2] == 'Super Mushroom' and box[10] == '5 coins' and box[12] == 'Nothing')

# ---------------------------------------------------------------- pictures
read = lambda n: sprites.blockContents(data(n, 0xFF))
globals.IsNSMBUDX = True
check('Deluxe: 17 is the crown, 18-20 draw like 14, 16 and 9, past the table nothing',
      [read(n) for n in range(17)] == list(range(17))
      and [read(n) for n in range(17, 23)] == [sprites.CROWN, 14, 16, 9, 0, 0])
globals.IsNSMBUDX = False
check('Wii U: no crown', [read(n) for n in range(16, 20)] == [16, 2, 0, 0])
check('a crown is drawn', not sprites.crownPicture(QtGui.QPixmap('yaz0data/sprites/qbl0.png')).isNull())

# ---------------------------------------------------------------- Exclude Embedded Resources
globals.gamedef = MiyamotoGameDefinition('NSMBU', source='game')
globals.Overrides = []
globals.UseOuterSarcFormat = False
resources = {int(s.get('id')): [f.get('name') for f in s] for s in etree.parse('yaz0data/games/NSMBU/spriteresources.xml').getroot().iter('sprite')}
actor = next(i for i, names in sorted(resources.items()) if len(set(names)) >= 2)
names = sorted(set(resources[actor]))


class FakeArea:
    tileset0, tileset1, tileset2, tileset3 = 'Pa0_jyotyu', '', '', ''
    sprites = [types.SimpleNamespace(type=actor), types.SimpleNamespace(type=actor)]

    def save(self, *args, **kwargs):
        return b'course', None, None, None

    def getCustomMusicData(self):
        return {}


def embedded(raw):
    arc = SarcLib.SARC_Archive()
    arc.load(raw)
    return {f.name: bytes(f.data) for f in arc.contents if isinstance(f, SarcLib.File)}, arc


lvl = L.Level_NSMBU()
globals.Level = lvl
lvl.areas = [FakeArea()]
lvl._buildSpritemapSaveProjection = lambda *a: ({}, {})
lvl.id_manager.get_save_data_binary = lambda *a: b''
check('the actor files the level uses', lvl.actorResources() == names, (lvl.actorResources(), names))

files = dict({n: n.encode() for n in names}, Pa0_jyotyu=b'tiles')
for label, folder in (('with an actor folder', ROOT), ('without one', os.path.join(ROOT, 'no such folder'))):
    globals.actor_data_path = folder
    for method in (lambda: lvl.save(saveTilesets=False), lambda: lvl.saveNewArea(None, None, None, None)):
        globals.szsData = dict(files)
        lvl.excludedResources = []
        everything, arc = embedded(method())
        lvl.excludedResources = [names[0]]
        some, arc2 = embedded(method())
        check('%s: only the excluded file is left out' % label, everything == files
              and some == {n: d for n, d in files.items() if n != names[0]}, (sorted(everything), sorted(some)))
        check('...the choice is saved in the level, and only when there is one',
              bytes(arc2[L.EXCLUDES].data) == names[0].encode() and L.EXCLUDES.split('/')[1] not in [f.name for f in arc['course'].contents])
        lvl.excludedResources = []
        check('...and unticking it again before closing puts the level\'s copy back', embedded(method())[0] == files)

globals.IsNSMBUDX = True
lvl.excludedResources = [names[0]]
check('a Deluxe level gets no exclusion list', L.EXCLUDES.split('/')[1] not in [f.name for f in embedded(lvl.save(saveTilesets=False))[1]['course'].contents])
globals.IsNSMBUDX = False

from yaz0moto.dialogs import ExcludeResourcesDialog  # noqa: E402
dlg = ExcludeResourcesDialog(names, [names[1], 'gone.szs'])
check('the dialog lists the level\'s files and keeps excluded ones it no longer uses',
      dlg.list.count() == len(names) + 1 and dlg.excluded() == sorted([names[1], 'gone.szs']))
dlg.list.item([dlg.list.item(i).data(QtCore.Qt.UserRole) for i in range(dlg.list.count())].index(names[0])).setCheckState(QtCore.Qt.Checked)
check('...ticking one excludes it', dlg.excluded() == sorted([names[0], names[1], 'gone.szs']))

# ---------------------------------------------------------------- Select Same Kind
from yaz0moto import app as A  # noqa: E402
from yaz0moto.items import EntranceItem, ObjectItem, PathItem, SpriteItem, ZoneItem  # noqa: E402


def item(cls, visible=True, **attrs):
    new = cls.__new__(cls)
    new.__dict__.update(attrs, chosen=False)
    new.isVisible = lambda: visible
    new.setSelected = lambda on: new.__dict__.update(chosen=on)
    return new


goomba, goomba2, koopa = item(SpriteItem, type=0), item(SpriteItem, type=0), item(SpriteItem, type=19)
hidden = item(SpriteItem, False, type=0)
ground, ground2, other = item(ObjectItem, tileset=1, type=0), item(ObjectItem, tileset=1, type=0), item(ObjectItem, tileset=2, type=0)
path, path2 = item(PathItem, pathid=1), item(PathItem, pathid=2)
everything = [goomba, goomba2, koopa, hidden, ground, ground2, other, path, path2, item(EntranceItem, enttype=0), item(ZoneItem)]


def same(*selected):
    for i in everything:
        i.chosen = i in selected
    window = types.SimpleNamespace(itemKind=A.MiyamotoWindow.itemKind, ChangeSelectionHandler=lambda: None, scene=types.SimpleNamespace(
        selectedItems=lambda: list(selected), items=lambda: everything))
    A.MiyamotoWindow.SelectSame(window)
    return [i for i in everything if i.chosen]


check('one actor selects the visible actors of its type', same(goomba) == [goomba, goomba2])
check('a tileset object selects the same object of the same tileset', same(ground) == [ground, ground2])
check('a path node selects its path only', same(path) == [path])
check('several kinds at once', same(koopa, ground) == [koopa, ground, ground2])
check('nothing selected: nothing happens', same() == [])

# ---------------------------------------------------------------- palette tooltips
tip = SpritePickerWidget.noteToolTip
check('actors with notes show them in the palette', 'hello' in tip(types.SimpleNamespace(notes='hello'))
      and tip(types.SimpleNamespace(notes=None)) == '')

failed = [label for label, ok in results if not ok]
print('\n%d/%d passed' % (len(results) - len(failed), len(results)))
sys.stdout.flush()
sys.exit(1 if failed else 0)
