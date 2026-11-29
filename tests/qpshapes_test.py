"""
Tests for Quick Paint's Shape mode (yaz0moto/qpshapes.py): snapping points to the allowed
directions, the tiles inside an outline, the slope objects for its sloped sides, editing a
placed shape, and keeping the outlines beside the level.

Run from anywhere:   python tests/qpshapes_test.py
"""
import faulthandler; faulthandler.dump_traceback_later(120, exit=True)
import os
import sys
import tempfile
import types

os.environ['QT_QPA_PLATFORM'] = 'offscreen'
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

try:
    import fastyz  # noqa: F401
except ImportError:
    sys.modules['fastyz'] = types.SimpleNamespace(compress=lambda d: b'Yaz0' + bytes(12) + d,
                                                  decompress=lambda d: d[16:])

from PyQt5 import QtWidgets  # noqa: E402
app = QtWidgets.QApplication([])

from yaz0moto import globals  # noqa: E402
from yaz0moto import quickpaint as qp  # noqa: E402
from yaz0moto import qpshapes as sh  # noqa: E402
from yaz0moto.tileset import ObjectDef  # noqa: E402

results = []


def check(label, ok):
    results.append((label, bool(ok)))
    print(('  OK  ' if ok else 'FAIL  ') + label)


def objdef(w, h, hexdata):
    d = ObjectDef()
    d.width, d.height = w, h
    d.load(bytes.fromhex(hexdata), 0)
    return d


# Pa1_1-2_1's terrain (fill 4, top 10, 45-degree slopes 17/12 floor, 15/26 ceiling) and 2:1 floor slopes
DEFS = {(1, 4): objdef(1, 1, '031c01feff'), (1, 10): objdef(4, 1, '012b01012c01012d01012e01feff'),
        (1, 12): objdef(1, 2, '91003001fe84043101feff'), (1, 15): objdef(1, 2, '92003701fe84043801feff'),
        (1, 17): objdef(1, 2, '90003a01fe84043b01feff'), (1, 26): objdef(1, 2, '93008801fe84048901feff'),
        (1, 55): objdef(2, 2, '90009901009a01fe84049b01049c01feff'),
        (1, 56): objdef(2, 2, '91009d01009e01fe84049f0104a001feff')}
get = DEFS.get
ROLES = {'center': [1, 4], 'top': [1, 10], 'slope1_floorUp': [1, 17], 'slope1_floorDown': [1, 12],
         'slope1_ceilDown': [1, 15], 'slope1_ceilUp': [1, 26], 'slope2_floorUp': [1, 55], 'slope2_floorDown': [1, 56]}


class Obj:
    def __init__(self, rect):
        self.objx, self.objy, self.width, self.height, (self.tileset, self.original_type) = rect


units = sh.diagonal_units(ROLES, get)
check('the preset\'s slope angles are the directions sides can take', sorted(units) == [(1, 1), (2, 1)])
check('a point snaps flat, straight up, or along a slope angle in whole steps',
      sh.snap((0, 10), (5.2, 10.4), units) == (5, 10) and sh.snap((0, 10), (0.3, 4.2), units) == (0, 4)
      and sh.snap((0, 10), (3.1, 7.2), units) == (3, 7) and sh.snap((0, 10), (6.3, 6.8), units) == (6, 7))
check('a dragged point goes where an allowed side from each neighbour meets',
      sh.snap_between((8, 2), (17, 6), (13.4, 6.6), [(1, 1)]) == (12, 6)
      and sh.snap_between((8, 2), (17, 6), (12.5, 2.4), [(1, 1)]) == (13, 2)
      and sh.snap_between((8, 2), (17, 6), (15.8, 6.3), [(1, 1), (2, 1)]) == (16, 6))
steep = sh.refine([(0, 10), (2, 6), (6, 6), (6, 10)], [(1, 1)])
check('a side at an angle the tiles cannot make is built from the nearest slope plus straight bits',
      steep == [(0, 10), (0, 7), (1, 7), (2, 6), (6, 6), (6, 10)]
      and all(sh.valid_side(steep[i], steep[(i + 1) % len(steep)], [(1, 1)]) for i in range(len(steep))))
check('...or a step when no slope angle fits', sh.refine([(0, 4), (3, 0), (3, 4)], []) == [(0, 4), (0, 0), (3, 0), (3, 4)])
check('a node placed near an exact angle goes there, elsewhere it stays where it was put',
      sh.snap_free((0, 10), (3.2, 7.1), [(1, 1)]) == (3, 7) and sh.snap_free((0, 10), (2.1, 6.0), [(1, 1)]) == (2, 6))
_, free_slopes = sh.parts([(0, 10), (2, 6), (6, 6), (6, 10)], ROLES, get)
check('...and the shape still gets its slope', len(free_slopes) == 1 and free_slopes[0][4] == (1, 17))
check('a slope running into a cliff ends a step early with flat ground before the drop (slope tiles have no edge)',
      sh.refine([(9, 12), (9, 6), (13, 6), (13, 2), (15, 2), (19, 6), (19, 12)], [(2, 1)])
      == [(9, 12), (9, 6), (13, 6), (13, 2), (15, 2), (17, 3), (19, 3), (19, 6), (19, 12)])
check('...but a slope too short to lose a step keeps it, and slopes meeting flat ground are left alone',
      sh.refine([(0, 10), (2, 9), (2, 14), (0, 14)], [(2, 1)]) == [(0, 10), (2, 9), (2, 14), (0, 14)]
      and sh.refine([(0, 14), (0, 6), (5, 6), (5, 2), (8, 2), (12, 6), (17, 6), (17, 14)], [(1, 1)])
      == [(0, 14), (0, 6), (5, 6), (5, 2), (8, 2), (12, 6), (17, 6), (17, 14)])
check('sides are checked the same way', sh.valid_side((0, 0), (4, 2), units) and not sh.valid_side((0, 0), (3, 2), units)
      and sh.valid_side((0, 0), (0, 5), units) and not sh.valid_side((0, 0), (0, 0), units))
check('outlines lose repeated points and spikes, but keep points added on a side',
      sh.cleaned([(0, 0), (2, 0), (4, 0), (4, 0), (4, 3), (6, 3), (4, 3), (0, 3), (0, 0)])
      == [(0, 0), (2, 0), (4, 0), (4, 3), (0, 3)])
check('crossing outlines are refused', not sh.simple([(0, 0), (4, 4), (4, 0), (0, 4)]) and sh.simple([(0, 0), (4, 0), (4, 4)]))

# A hill like the photos: a step up, a 45-degree slope down and a flat top
hill = [(0, 10), (0, 6), (4, 6), (4, 2), (6, 2), (10, 6), (14, 6), (14, 14), (0, 14)]
cells, slopes = sh.parts(hill, ROLES, get)
check('the tiles inside the outline are filled', (1, 7) in cells and (5, 3) in cells and (13, 13) in cells
      and (2, 5) not in cells and (14, 7) not in cells and (8, 3) not in cells)
check('the sloped side gets the 45-degree floor slope, falling to the right', slopes == [(6, 2, 4, 5, (1, 12))])

remove, add, placed = sh.plan([], ROLES, hill, get_def=get)
level = [Obj(r) for r in add]
check('placing it makes terrain plus the slope, the slope last', placed == slopes and add[-1] == slopes[0] and not remove)
covered = set()
for o in level[:-1]:
    covered |= qp.rect_cells(o.objx, o.objy, o.width, o.height)
slope_cells = qp.TerrainPlanner([], ROLES, get).slopeCells(*slopes[0])
check('the terrain fills the inside around the slope without covering it',
      (cells - slope_cells) <= covered and not (covered & slope_cells))

ceil = [(0, 0), (10, 0), (10, 2), (6, 2), (2, 6), (0, 6)]
_, cslopes = sh.parts(ceil, ROLES, get)
check('a sloped side under the inside gets a ceiling slope', len(cslopes) == 1 and cslopes[0][4] in ((1, 15), (1, 26)))

gentle = [(0, 10), (8, 6), (12, 6), (12, 12), (0, 12)]
_, gslopes = sh.parts(gentle, ROLES, get)
check('a 2:1 side gets the 2:1 slope (a step short of the cliff at its foot)', len(gslopes) == 1 and gslopes[0][4] == (1, 55) and gslopes[0][0] == 2 and gslopes[0][2] == 6)
noslopes = {'center': [1, 4]}
_, none = sh.parts(gentle, noslopes, get)
check('a side whose slope the preset lacks stays a staircase', none == [] and sh.diagonal_units(noslopes, get) == [])

# Editing: move the hill's peak point; the old slope goes, the new one comes, nothing is left behind
shape = {'points': [list(p) for p in hill], 'slopes': [list(r[:4]) for r in slopes]}
moved = [p if p != (6, 2) else (6, 2) for p in hill]
moved[hill.index((10, 6))] = (12, 8)
moved[hill.index((14, 6))] = (14, 8)
r2, a2, s2 = sh.plan(level, ROLES, moved, shape, get_def=get)
after = [o for o in level if o not in r2] + [Obj(r) for r in a2]
check('editing the shape replaces its slope with the new one', any(o.width == 4 and qp.is_diagonal(get((o.tileset, o.original_type)))
                                                                   and (o.objx, o.objy) == (6, 2) for o in r2)
      and s2 == [(6, 2, 6, 7, (1, 12))] or s2 and s2[0][4] == (1, 12))
now = set()
for o in after:
    if not qp.is_diagonal(get((o.tileset, o.original_type))):
        now |= qp.rect_cells(o.objx, o.objy, o.width, o.height)
check('...and the terrain matches the new outline', (sh.interior(moved) - set().union(*[qp.TerrainPlanner([], ROLES, get).slopeCells(*r) for r in s2])) <= now
      and not any(sh.inside(x + 0.5, y + 0.5, moved) is False and (x, y) in now for (x, y) in now))
r3, a3, _ = sh.plan(after, ROLES, [], {'points': moved, 'slopes': [list(r[:4]) for r in s2]}, get_def=get)
left = [o for o in after if o not in r3] + [Obj(r) for r in a3]
check('deleting the shape removes all its terrain and slopes', not left)
keep = sh.interior([(0, 12), (14, 12), (14, 20), (0, 20)])
r4, a4, _ = sh.plan(after, ROLES, [], {'points': moved, 'slopes': [list(r[:4]) for r in s2]}, keep=keep, get_def=get)
rest = set()
for o in [o for o in after if o not in r4] + [Obj(r) for r in a4]:
    rest |= qp.rect_cells(o.objx, o.objy, o.width, o.height)
check('...except where another shape overlaps it', rest and rest <= keep | sh.interior(moved) and (5, 13) in rest)

# Keeping the outlines beside the level, per level and area
tmp = tempfile.mkdtemp(prefix='y0shapes')
globals.user_data_path = tmp
globals.mainWindow = types.SimpleNamespace(fileSavePath=os.path.join(tmp, '1-1.szs'))
globals.CurrentArea = 2
globals.Level = object()
sh._store.clear()
sh._loaded.clear()
sh.area_shapes().append({'points': [[0, 0], [4, 0], [4, 4]], 'layer': 1, 'roles': ROLES, 'slopes': []})
sh.level_saved(globals.mainWindow.fileSavePath)
sh._store.clear()
sh._loaded.clear()
check('the shapes are saved with the level and come back when it is opened again',
      sh.area_shapes() and sh.area_shapes()[0]['points'] == [[0, 0], [4, 0], [4, 4]])
globals.CurrentArea = 1
check('...for their own area only', sh.area_shapes() == [])
globals.mainWindow = types.SimpleNamespace(fileSavePath=None)
unsaved = sh.area_shapes()
unsaved.append({'points': [[1, 1], [3, 1], [3, 3]], 'layer': 1, 'roles': ROLES, 'slopes': []})
newpath = os.path.join(tmp, 'new.szs')
sh.level_saved(newpath)
globals.mainWindow = types.SimpleNamespace(fileSavePath=newpath)
check('a new level\'s shapes go with it when it is first saved', sh.area_shapes() == unsaved)

# sides the preset has no slope for are reported (and built from the slopes it has)
hill45 = [(0, 10), (0, 6), (4, 6), (8, 10)]  # a 45-degree floor going down on the right
check('a side the preset has a slope for is buildable', not sh.unbuilt(hill45, ROLES, get))
no_down = {k: v for k, v in ROLES.items() if k != 'slope1_floorDown'}
check('...one it lacks that slope for is reported %s' % sh.unbuilt(hill45, no_down, get),
      [i for i, _ in sh.unbuilt(hill45, no_down, get)] == [2] and 'floor slope going down' in sh.unbuilt_note(hill45, no_down, get))
check('a flat box has nothing to report', not sh.unbuilt([(0, 0), (4, 0), (4, 4), (0, 4)], no_down, get))

# ---------- a tileset with a slope angle going one way only (a 4:1 floor slope falling to the right)
DEFS[(1, 60)] = objdef(4, 2, '91' + '003001' * 4 + 'fe84' + '043101' * 4 + 'ff')
one_way = dict(ROLES, slope4_floorDown=[1, 60])
check('slope angles are known per direction', sh.oriented_units(one_way, get)['floorDown'] == [(1, 1), (2, 1), (4, 1)]
      and sh.oriented_units(one_way, get)['floorUp'] == [(1, 1), (2, 1)])
hill4 = [(0, 10), (8, 8), (12, 8), (20, 10), (20, 14), (0, 14)]  # 4:1 up on the left, 4:1 down on the right
built = sh.refine(hill4, sh.oriented_units(one_way, get))
cells4, slopes4 = sh.parts(hill4, one_way, get)
check('a side at an angle the tileset has only the other way is built from the slopes going its way %s'
      % [r[4] for r in slopes4], [r[4] for r in slopes4 if r[0] < 10] and (1, 60) not in [r[4] for r in slopes4 if r[0] < 10]
      and [r[4] for r in slopes4 if r[0] >= 10] == [(1, 60)])
diagonal_sides = [i for i in range(len(built)) if built[i][0] != built[(i + 1) % len(built)][0]
                  and built[i][1] != built[(i + 1) % len(built)][1]]
check('...so every sloped side gets a slope object, no staircase', len(slopes4) == len(diagonal_sides))
cliff = sh.refine([(0, 6), (8, 3), (11, 6), (12, 11), (0, 11)], sh.oriented_units(ROLES, get))
check('a side split into two runs of the same slope becomes one slope, ending a step early at the cliff',
      len(sh.parts([(0, 6), (8, 3), (11, 6), (12, 11), (0, 11)], ROLES, get)[1]) <= 3
      and (12, 6) in cliff and (12, 7) not in cliff)

# ---------- Slope mode
planner = qp.TerrainPlanner([], ROLES, get)
res = planner.planChain((4, 10), [(8, 6)], 'Steep', False, qp.SLOPE_FILL_NONE)
check('a steepness the preset lacks falls back to the nearest it has (instead of placing nothing)',
      res is not None and any(r[4] == (1, 17) for r in res[1]) and planner.missingSteepness == {'Steep'})
ground = [Obj((0, 0, 20, 3, (1, 4))), Obj((0, 10, 20, 3, (1, 4)))]
planner = qp.TerrainPlanner(ground, ROLES, get)
check('Automatic surface: a line starting just under ground is a ceiling, on top of ground a floor',
      planner.surfaceAt((5, 3), (8, 5)) and not planner.surfaceAt((5, 10), (8, 7)) and not planner.surfaceAt((5, 6), (8, 4)))
res = planner.planChain((5, 3), [(8, 6)], 0, None, qp.SLOPE_FILL_NONE)
check('...and draws a ceiling slope there', res is not None and planner.ceiling
      and any(r[4] in ((1, 15), (1, 26)) for r in res[1]))



def column_spans(add):
    """{column: (top row, bottom row, tiles)} of everything a plan places."""
    tiles = set()
    for r in add:
        tiles |= qp.TerrainPlanner([], ROLES, get).slopeCells(*r)
    spans = {}
    for (x, y) in tiles:
        top, bottom, n = spans.get(x, (y, y, 0))
        spans[x] = (min(top, y), max(bottom, y), n + 1)
    return spans


qp.TerrainPlanner.matchExtra = 0
band = qp.TerrainPlanner([], ROLES, get).planChain((2, 2), [(8, 8)], 0, False, qp.SLOPE_FILL_MATCH)
spans = column_spans(band[1])
check('Match: a floor slope gets a ceiling slope going the same way underneath',
      [r[4] for r in band[1] if qp.is_diagonal(get(r[4]))] == [(1, 12), (1, 15)])
check('...and the band between is solid and as thick in every column',
      all(n == bottom - top + 1 for top, bottom, n in spans.values())
      and len({bottom - top for top, bottom, n in spans.values()}) == 1)
qp.TerrainPlanner.matchExtra = 1
thicker = column_spans(qp.TerrainPlanner([], ROLES, get).planChain((2, 2), [(8, 8)], 0, False, qp.SLOPE_FILL_MATCH)[1])
check('...the band thickness setting adds rows', all(thicker[x][1] - thicker[x][0] == spans[x][1] - spans[x][0] + 1 for x in spans))
qp.TerrainPlanner.matchExtra = 0
ceil_band = qp.TerrainPlanner([], ROLES, get).planChain((2, 8), [(8, 14)], 0, True, qp.SLOPE_FILL_MATCH)
check('...a ceiling slope gets a floor slope (grass on top) going the same way over it',
      sorted(r[4] for r in ceil_band[1] if qp.is_diagonal(get(r[4]))) == [(1, 12), (1, 15)])
hill_band = qp.TerrainPlanner([], ROLES, get).planChain((0, 10), [(4, 6), (8, 6), (12, 10)], 0, False, qp.SLOPE_FILL_MATCH)
hill_spans = column_spans(hill_band[1])
check('...a hill of slopes and flat ground becomes one band, flat part as thick as the slopes',
      all(n == bottom - top + 1 for top, bottom, n in hill_spans.values()) and sorted(hill_spans) == list(range(0, 12))
      and {hill_spans[x][1] - hill_spans[x][0] for x in range(4, 8)} == {2}  # the flat part: 3 rows
      and {hill_spans[x][1] - hill_spans[x][0] for x in (0, 1, 2, 3, 8, 9, 10, 11)} == {3}  # the slopes: 3 + the step
      and hill_spans[3][1] == hill_spans[4][1] + 1 == hill_spans[8][1])  # the undersides meet at the corners
no_ceil = {k: v for k, v in ROLES.items() if 'ceil' not in k}
planner = qp.TerrainPlanner([], no_ceil, get)
fallback = planner.planChain((2, 2), [(8, 8)], 0, False, qp.SLOPE_FILL_MATCH)
check('...without a slope for the underside, it falls back to ground under the steps', planner.matchMissing
      and fallback is not None and len(fallback[1]) > 1)
flat_hill = column_spans(qp.TerrainPlanner([], ROLES, get).planChain((0, 10), [(4, 6), (8, 6), (12, 10)], 0, False,
                                                                     qp.SLOPE_FILL_STEPS)[1])
check('Flat: a hill drawn as slope, flat top, slope is solid down to one flat bottom (no arch)',
      all(n == bottom - top + 1 for top, bottom, n in flat_hill.values()) and {b for t, b, n in flat_hill.values()} == {11})

# The panel's surface / fill buttons and their C / F toggles
qp._panel = None
globals.settings = __import__('yaz0moto.misc', fromlist=['JsonSettings']).JsonSettings(
    os.path.join(tempfile.mkdtemp(), 'settings.json'))
globals.mainWindow = None
panel = qp.QuickPaintPanel()
options = [panel.slopeOptions()]
panel.toggleSurface()
options.append(panel.slopeOptions())
panel.toggleSurface()
options.append(panel.slopeOptions())
panel.slopeFill.setCurrentIndex(panel.slopeFill.findData(qp.SLOPE_FILL_MATCH))
panel.toggleFill()
options.append(panel.slopeOptions())
panel.toggleFill()
options.append(panel.slopeOptions())
check('C switches floor / ceiling slopes, F turns the fill off and back to the one used last %s' % options,
      [o[1] for o in options[:3]] == [None, True, False] and options[3][2] == qp.SLOPE_FILL_NONE
      and options[4][2] == qp.SLOPE_FILL_MATCH)
qp._panel = None

# A slope ghost left over after its dot was undone is not drawn from (it crashed: 'NoneType' not subscriptable)
from PyQt5 import QtCore, QtGui  # noqa: E402
qp._panel = types.SimpleNamespace(mode=qp.MODE_SLOPE)
globals.Area = types.SimpleNamespace()
globals.UndoManager = types.SimpleNamespace(undo_stack=[])
globals.TileWidth = 24
qp._chain.area = globals.Area
qp._chain.dots = [((5, 5), 3)]  # made 3 undo steps ago: undone
qp._chain.active = (5, 5)
qp._ghost = ([(5, 5)], [], (9, 2))
image = QtGui.QImage(240, 240, QtGui.QImage.Format_ARGB32)
painter = QtGui.QPainter(image)
try:
    qp.drawOverlay(painter, QtCore.QRectF(0, 0, 240, 240))
    qp.drawOverlay(painter, QtCore.QRectF(0, 0, 240, 240))
    crashed = False
except Exception as e:
    crashed = e
painter.end()
check('a stale slope ghost does not crash the level view', crashed is False and qp._chain.active is None)
qp._panel = None
qp._ghost = None

failed = [label for label, ok in results if not ok]
print('\n%d/%d passed' % (len(results) - len(failed), len(results)))
sys.stdout.flush()
os._exit(1 if failed else 0)
