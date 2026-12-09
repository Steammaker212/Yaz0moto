"""
Tests for game models drawn for actors (yaz0moto/spritemodels.py): the definitions in
spritemodels.xml, finding model archives (files and the resident actor packs, Wii U and
Deluxe, mods first), skinning data (yaz0moto/dvrender.py, yaz0moto/dvgl.py), where the
pictures go, and following a switch of game.

If the game dumps named below exist, every model in spritemodels.xml is loaded and drawn
with OpenGL on both platforms.

Run from anywhere:   python tests/spritemodels_test.py
"""
import faulthandler; faulthandler.dump_traceback_later(300, exit=True)
import os
import sys
import tempfile
import time
import types

os.environ.setdefault('QT_QPA_PLATFORM', 'offscreen')
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
os.chdir(ROOT)

try:
    import fastyz  # noqa: F401
except ImportError:
    sys.modules['fastyz'] = types.SimpleNamespace(compress=lambda d: b'Yaz0' + bytes(12) + d,
                                                  decompress=lambda d: d[16:])

from PyQt5 import QtGui, QtWidgets  # noqa: E402
app = QtWidgets.QApplication([])

import SarcLib  # noqa: E402
from yaz0moto import globals  # noqa: E402
from yaz0moto.misc import JsonSettings  # noqa: E402
globals.settings = JsonSettings(os.path.join(tempfile.mkdtemp(), 'settings.json'))
from yaz0moto import dvgl, dvrender, gamedefs, spritemodels  # noqa: E402
spritemodels.CACHE_FOLDER = tempfile.mkdtemp()  # models read are cached here, not in the user's folder

WIIU = r'C:\Users\Saif Khan\Downloads\NSMB-U-USA-LOADIINE-ZIPERTO\New SUPER MARIO BROS. U [ARPE01]\content'
DX = r'C:\Users\Saif Khan\Documents\Switch Modding Project\New Super Mario Bros U Deluxe (NSP)(Base Game)\Base\romfs'

results = []


def check(label, ok):
    results.append((label, bool(ok)))
    print(('PASS ' if ok else 'FAIL ') + label)


def near(a, b, eps=1e-3):
    return abs(a - b) <= eps * max(1.0, abs(a), abs(b))


# ---------- the shipped definitions

XML = os.path.join(ROOT, 'yaz0data', 'games', 'NSMBU', 'spritemodels.xml')
defs = spritemodels.parseDefinitions([XML])
check('definitions read', len(defs) > 20)
check('Goomba walks, facing left', defs[0].archive == 'kuribo' and defs[0].anim == 'walk' and defs[0].rotY < 0)
check('ID lists and ranges', all(i in defs for i in (2, 6, 10, 14, 15, 16, 19, 55)))
check('model defaults to the archive', defs[19].model == 'nokonokoA' and defs[49].model == 'obj_coin_red')
check('no animation unless named', defs[45].anim == '')
check('down piranha turned over', defs[3].rotZ == 180 and defs[2].rotZ == 0)
check('pipe Piranha Plants chomp and go in and out of their pipe',
      all(defs[i].anim == 'dokan_attack' and len(defs[i].emerge) == 4 for i in (2, 3, 4, 5, 62, 82, 83, 84)))
check('grounded Piranha Plants stay out with their own animation',
      all(not defs[i].emerge and not defs[i].anim.startswith('dokan') for i in (14, 15, 16, 17, 18)))


def spriteData(byte4=0, byte5=0):
    return bytes([0, 0, 0, 0, byte4, byte5] + [0] * 6)


koopa = defs[19]
red = koopa.forData(spriteData(0, 1))
check('a plain Koopa is the entry itself', koopa.forData(spriteData()) is koopa)
check('red Koopa uses the red textures', dict(red.texture).get('nokonoko.1') == 'nokonoko.2' and red.model == 'nokonokoA')
check('variants are worked out once', koopa.forData(spriteData(0, 1)) is red)
check('Koopa facing right', koopa.forData(spriteData(2)).rotY == 45 and koopa.rotY == -45)
shell = koopa.forData(spriteData(0, 0x11))
check('red Koopa in its shell: shell model, still red', shell.model == 'nokonoko_shell' and shell.anim == ''
      and dict(shell.texture).get('nokonoko_shell.1') == 'nokonoko_shell.2')
check('variants change the picture key', len({koopa.key(), red.key(), shell.key()}) == 3)
check('Paragoomba wears wings on its wing joint', [(p.archive, p.bone) for p in defs[1].parts] == [('wing', 'jnt_wing')]
      and defs[1].parts[0].ambient > 0 and defs[1].key() != defs[0].key())
check('coins and Star Coins are reflections', 'obj_coin' in defs[65].reflect and 'obj_coin_red' in defs[49].reflect
      and 'star_coinA_body' in defs[45].reflect)
OUT_OF_PLAY = ('dead', 'damage', 'hikkuri', 'frozen', 'freeze', 'down', 'touch', 'break', 'revival', 'split')
every = [defs[i].forData(spriteData(*data)) for i in defs for data in ((), (0, 1), (2,), (0, 0x11), (1,), (0, 0x10))]
check('no death, damage or other one-off animations',
      not [d.anim for d in every + [p for d in every for p in d.parts] if d.anim.startswith(OUT_OF_PLAY)])
check('NSLU and unused variants share their entries', all(defs[a] is defs[b] for a, b in
      ((14, 698), (14, 712), (64, 682), (86, 695), (180, 651), (261, 652), (409, 641), (0, 437))))
check('upside-down Spiny walks on the ceiling', defs[24].rotZ == 180 and defs[24].archive == 'togezo')
check('blue Huckit Crab uses the other pattern texture',
      dict(defs[74].forData(spriteData(1)).texture).get('kanibo') == 'kanibo.1')
check('props stand by their actors', [p.model for p in defs[64].parts] == ['pakkun_water_ball']
      and defs[409].parts[0].model == 'wanwan_kui' and all(p.at for p in defs[409].parts))
check('Chain Chomp: one coil round its post, links (not coils) up to it',
      [p.model for p in defs[409].parts].count('wanwan_chain_ring') == 1
      and [p.model for p in defs[409].parts][2:] == ['wanwan_chainB', 'wanwan_chainA'] * 2)
check('collapse pieces are not drawn on Dry Bones and Bony Beetles', not defs[137].parts and not defs[443].parts)
check('static actors keep their images', not any(i in defs for i in (135, 136)))
check('Moving Munchers face sideways and tilt about their tile', defs[259].rotY == -90
      and (defs[552].forData(bytes([0, 0, 0, 0x40] + [0] * 8)).rotZ, defs[552].forData(bytes([0, 0, 0, 0x40] + [0] * 8)).x)
      == (-90, 0))
pokey = defs[351].forData(spriteData(0, 3))
check('a taller Pokey has more segments, its head on top', len(defs[351].forData(spriteData()).parts) == 2
      and len(pokey.parts) == 5 and max(p.at[1] for p in pokey.parts if p.model == 'sanbo_head') == 80)
check('<when>s inside <when>s need both: a red Dragoneel facing right',
      defs[382].forData(bytes([0, 0, 0, 0x10, 0, 1] + [0] * 6)).x == -25
      and defs[382].forData(bytes([0, 0, 0, 0x10] + [0] * 8)).x == -7.5
      and defs[382].forData(spriteData(0, 1)).model == 'unabon')
check('Bowser borrows his animations; his irises are drawn',
      defs[462].animArchive == 'koopa' and 'KoopaEyeBall' in defs[462].opaque)
check('Bullet Bill is plain; the Bull-s-Eye Bill is red; both bob', not defs[125].anim
      and dict(defs[127].texture).get('killer.0') == 'killer.1' and defs[125].sway[3] and defs[127].sway[3])
bob = spritemodels.SpriteModel('x', sway=(0.0, 4.0, 0.0, 2.0)).transform(1).map(QtGui.QVector3D())
check('sway bobs up and down by its rise', abs(bob.y() - 2) < 1e-4 and abs(bob.x()) < 1e-4)
water = [defs[251].forData(bytes([0, 0, 0, 0, b4, b5] + [0] * 6)) for b4, b5 in ((0, 0), (1, 0), (0, 1), (0x21, 1))]
check('Water Balls flow without turning and drift the way their settings move them, in their shape',
      water[0].sway[3] and water[1].sway[2] != water[0].sway[2] and water[2].sway[0] and not water[2].sway[3]
      and water[3].sway[2] == 180 and water[3].model == water[3].anim == 'obj_waterfloat02'
      and defs[251].anim == 'obj_waterfloat01' and not defs[251].spin)
check('Lava Bubbles keep their image', 286 not in defs)
check('materials the actor shader cannot match are told how', dict(defs[276].opacity) == {'kurage_body_outside': 0.35}
      and 'obj_waterfloat03' in defs[251].mix and dict(defs[565].gain)['LavaSun'] == (1.6, 1.2, 1.0) and 'LavaSun' in defs[565].mix)
fakeModel = types.SimpleNamespace(period=104)
check('Clampy opens and closes: its loop is there and back', defs[298].pingpong
      and spritemodels.loopPeriod(defs[298], fakeModel, []) == 208)
pokey = defs[351].forData(spriteData(0, 3))
check('Pokey segments sway one after another', len({p.sway for p in pokey.parts}) == len(pokey.parts)
      and spritemodels.loopPeriod(pokey, types.SimpleNamespace(period=0), [(types.SimpleNamespace(period=0), p) for p in pokey.parts]) == 90)
check('Lemmy stands on his ball, Bowser Jr rides his clown car (with its face), Toad has his head',
      defs[296].parts[0].model == 'lemmy_ball' and defs[296].parts[0].anim and defs[296].anim == 'wait'
      and [p.archive for p in defs[399].parts] == ['koopaJr_clown', 'koopaJr']
      and defs[399].parts[0].model == 'koopaJr_clown_expression' and defs[459] is defs[399]
      and defs[477].rotY and defs[477].parts[0].model == 'koopaJr_clown_expression'
      and defs[408].parts[0].model == 'KH_model' and defs[408].animArchive == 'KinopioAnm')
check('Lava Geysers keep their image (the game draws them with effects)', 207 not in defs)
check('Wiggler shows its calm head, its segments apart; Bramball its face over its spots',
      'hanachan_head_angly' in defs[249].hide and [p.at[2] for p in defs[249].parts] == [-13, -26, -39, -52]
      and dict(defs[336].decal) == {'ibaramushi_face.0': 'ibaramushi_body'})
check('Nabbit carries his bag on his shoulder; the Amp has its sparks',
      defs[451].archive == 'shadowkun' and defs[451].parts[0].bone == 'fukuro_root'
      and defs[270].parts[0].archive == 'densen' and 'densen_koopa00' in defs[270].parts[0].hide
      and defs[270].parts[0].at[1] > 0)
check('pipe Piranha leaves stay spread', defs[2].still == ('hand_L', 'hand_R'))

# A mod's file adds to and replaces entries
tmp = tempfile.mkdtemp()
mod = os.path.join(tmp, 'mod.xml')
with open(mod, 'w') as f:
    f.write('<spritemodels><sprite id="0" archive="kuriboBig" scale="2"/><sprite id="900" archive="x"/>'
            '<sprite id="901"/></spritemodels>')
merged = spritemodels.parseDefinitions([XML, mod])
check('later files win', merged[0].archive == 'kuriboBig' and merged[0].scale == 2 and merged[19].archive == 'nokonokoA')
check('entries without an archive are skipped', 900 in merged and 901 not in merged)


# ---------- where pictures go

d = spritemodels.SpriteModel('m', x=8, y=16)
box = spritemodels.pictureBox(d, (-5.0, 5.0, 0.0, 20.0, -3.0, 3.0))
check('picture box covers the model (Y down) with a margin', box == (-6.0, -21.0, 12.0, 22.0))
turned = spritemodels.pictureBox(spritemodels.SpriteModel('m', rotZ=180), (-5.0, 5.0, 0.0, 20.0, -3.0, 3.0))
check('turned over hangs down', near(turned[1], -1.0) and near(turned[3], 22.0))
spin = spritemodels.pictureBox(spritemodels.SpriteModel('m', spin=3), (-6.0, 6.0, -7.0, 7.0, -1.5, 1.5))
check('spinning models get room to turn', spin[2] >= 2 * (6.0 ** 2 + 1.5 ** 2) ** 0.5)

m = spritemodels.pictureMatrix(d, box)
corner = m.map(QtGui.QVector3D(-6.0, 21.0, 0.0))
check('camera maps the box to the picture', near(corner.x(), -1.0) and near(corner.y(), 1.0))


# ---------- skinning data

skeleton = dvrender.Skeleton([('root', -1, (1, 1, 1), (0, 0, 0, 1), (0, 0, 0)),
                              ('arm', 0, (1, 1, 1), (0, 0, 0, 1), (10, 0, 0))], matrixToBone=(1, 1, 0), numSmooth=1)
skin = skeleton.skinMatrices()
check('skin matrices: bones then smooth ones', len(skin) == 3)
check('smooth matrix at rest is the identity', skin[2].map(QtGui.QVector3D(1, 2, 3)) == QtGui.QVector3D(1, 2, 3))
check('rigid index goes to its bone', skin[1].map(QtGui.QVector3D(0, 0, 0)) == QtGui.QVector3D(10, 0, 0))

mesh = dvrender.DistantViewMesh('m', [(0, 0, 0), (1, 0, 0), (0, 1, 0)], None, [(0, 1, 2)], None)
mesh.skeleton = skeleton
mesh.boneIndex = 1
plain = dvgl.buildArrays([mesh])[0]
skinned = dvgl.buildArrays([mesh], skinned=True)[0]
check('skinned arrays have the skinning floats', len(skinned[0]) == 3 * dvgl._SKINNED_FLOATS * 4 and len(plain[0]) == 3 * dvgl._VERTEX_FLOATS * 4
      and dvgl._SKINNED_FLOATS == 20)
check('a whole mesh follows its bone', dvgl._skinning(mesh)[0] == ((1.0, 0.0, 0.0, 0.0), (1.0, 0.0, 0.0, 0.0)))
mesh.skinCount, mesh.skinIndices = 1, [(2,), (1,), (0,)]
check('rigid skinning picks the matrix list\'s bone', [s[0][0] for s in dvgl._skinning(mesh)] == [0.0, 1.0, 1.0])
mesh.skinCount, mesh.skinIndices, mesh.skinWeights = 2, [(0, 0)] * 3, [(0.75, 0.25)] * 3
check('smooth skinning uses the smooth matrices', dvgl._skinning(mesh)[0] == ((2.0, 2.0, 0.0, 0.0), (0.75, 0.25, 0.0, 0.0)))
bounds = spritemodels.modelBounds([mesh], 0)
check('bounds of a skinned mesh', bounds[:4] == (0.0, 1.0, 0.0, 1.0))


# ---------- finding models

def sarc(files, endianness='<'):
    arc = SarcLib.SARC_Archive(endianness=endianness)
    for name, data in files:
        folder = arc
        parts = name.split('/')
        for part in parts[:-1]:
            sub = next((c for c in folder.contents if isinstance(c, SarcLib.Folder) and c.name == part), None)
            if sub is None:
                sub = SarcLib.Folder(part)
                folder.addFolder(sub)
            folder = sub
        folder.addFile(SarcLib.File(parts[-1], data))
    return arc.save()[0]


def write(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, 'wb') as f:
        f.write(data)
    return path


base = os.path.join(tmp, 'games')
write(os.path.join(base, 'dx', 'romfs', 'Model', 'own.Nin_NX_NVN.szs'), b'own')
write(os.path.join(base, 'dx', 'romfs', 'Model', 'dv_Kougen.Nin_NX_NVN.szs'), b'')  # a base game has backgrounds
write(os.path.join(base, 'dx', 'romfs', 'Pack', 'cobPack.pack'),
      sarc([('Model/packed.Nin_NX_NVN.szs', b'packed')]))
os.makedirs(os.path.join(base, 'dx', 'romfs', 'Course'))
write(os.path.join(base, 'wiiu', 'content', 'Common', 'actor', 'own.szs'), b'own')
write(os.path.join(base, 'wiiu', 'content', 'Common', 'actor', 'jyotyuActorPack.szs'),
      sarc([('packed', b'packed')], '>'))
os.makedirs(os.path.join(base, 'wiiu', 'content', 'Common', 'course_res_pack'))
os.makedirs(os.path.join(base, 'wiiu', 'content', '0010', 'course'))
write(os.path.join(base, 'mod', 'romfs', 'Model', 'own.Nin_NX_NVN.szs'), b'mod')
os.makedirs(os.path.join(base, 'mod', 'romfs', 'Course'))


def gamedef(isDX, paths):
    g = gamedefs.MiyamotoGameDefinition()
    g.isDX = isDX
    g.GetGamePaths = lambda: list(paths)
    return g


dx = gamedef(True, [os.path.join(base, 'dx', 'romfs', 'Course')])
wiiu = gamedef(False, [os.path.join(base, 'wiiu', 'content', 'Common', 'course_res_pack')])
nslu = gamedef(False, [os.path.join(base, 'wiiu', 'content', '0010', 'course')])
dxMod = gamedef(True, [os.path.join(base, 'dx', 'romfs', 'Course'), os.path.join(base, 'mod', 'romfs', 'Course')])


def find(g, name):
    location = spritemodels.findModel(g.ActorModelFolders(), g.ActorModelFileName(name), g.isDX)
    return spritemodels.readModel(location) if location else None


check('Deluxe model file', find(dx, 'own') == b'own')
check('Deluxe model in a pack', find(dx, 'packed') == b'packed')
check('Wii U model file', find(wiiu, 'own') == b'own')
check('Wii U model in jyotyuActorPack', find(wiiu, 'packed') == b'packed')
check('NSLU uses Common/actor', find(nslu, 'own') == b'own')
check('mods win', find(dxMod, 'own') == b'mod' and find(dxMod, 'packed') == b'packed')
check('missing model', find(dx, 'nothere') is None)
check('no cross-platform matches', spritemodels.findModel(dx.ActorModelFolders(), 'own.szs', True) is None)

# The base game folder set for backgrounds is searched last, for mods
globals.settings.setValue('BgFallbackFolder_NSMBUDX', os.path.join(base, 'dx', 'romfs'))
modOnly = gamedef(True, [os.path.join(base, 'mod', 'romfs', 'Course')])
check('base game folder for mods', find(modOnly, 'packed') == b'packed' and find(modOnly, 'own') == b'mod')
globals.settings.setValue('BgFallbackFolder_NSMBUDX', '')
gamedefs._resolvedDistantViewFolders.clear()


# ---------- the real games

def spriteStub(kind, data=bytes(12)):
    return types.SimpleNamespace(type=kind, spritedata=data, ImageObj=types.SimpleNamespace(xOffset=-4, yOffset=-4))


# An actor drawn with its model leaves out its usual image's auxiliary images (the Boo's)
# by telling them not to paint: the actor turns them visible again each time it paints
from yaz0moto import spritelib as SLib
holder = QtWidgets.QGraphicsRectItem(0, 0, 16, 16)
aux = SLib.AuxiliaryImage(holder, 16, 16)
aux.image = QtGui.QPixmap(16, 16)
aux.image.fill(QtGui.QColor('#ff00ff'))
booStub = types.SimpleNamespace(ImageObj=types.SimpleNamespace(aux=[aux]))
spritemodels._hideImageParts(booStub, True)
canvas = QtGui.QImage(16, 16, QtGui.QImage.Format_ARGB32)
canvas.fill(0)
painter = QtGui.QPainter(canvas)
aux.setVisible(True)  # as SpriteItem.paint does
aux.paint(painter, None)
painter.end()
check('auxiliary images of the usual image do not paint under a model', aux.hiddenByModel and canvas.pixel(8, 8) == 0)
spritemodels._hideImageParts(booStub, False)
check('and paint again without it', not aux.hiddenByModel)

# Monty Mole's model is drawn only if turned on in Preferences
optionalManager = spritemodels.SpriteModels()
optionalManager.gamedef, optionalManager.definitions = globals.gamedef, defs
globals.SpriteModelsOptional = set()
hidden = optionalManager.definitionFor(spriteStub(51))
globals.SpriteModelsOptional = {'Monty Mole'}
check('Monty Mole keeps its image unless turned on in Preferences',
      defs[51].optional == 'Monty Mole' and hidden is None
      and optionalManager.definitionFor(spriteStub(51)) is defs[51]
      and optionalManager.definitionFor(spriteStub(0)) is defs[0])
globals.SpriteModelsOptional = set()

# Quality presets in Preferences, smoothest first, all of them animated; an unknown name
# means Balanced
globals.SpriteModelsQuality = 'nonsense'
fallback = spritemodels.quality().name
globals.SpriteModelsQuality = 'Lowest'
lowest = spritemodels.quality()
qualities = spritemodels.QUALITIES
check('quality presets go from smoothest to lightest, all moving',
      [q.name for q in qualities] == ['High', 'Balanced', 'Performance', 'Lowest']
      and fallback == 'Balanced' and lowest.step and spritemodels._animated()
      and all(a.step < b.step and a.loopPictures > b.loopPictures and a.budget > b.budget
              and a.cacheBytes > b.cacheBytes for a, b in zip(qualities, qualities[1:])))
globals.SpriteModelsQuality = 'Balanced'
# A long loop (a Water Ball's 1500 frames) is shown in at most loopPictures pictures
waterLoop = (None, None, 1, 120, 12.5)
check('long loops are capped, back-and-forth loops come back',
      spritemodels._loopFrame(defs[251], waterLoop, 121) == 12.5
      and spritemodels._loopFrame(defs[298], (None, None, 1, 4, 52.0), 3) == 52.0)


def drawn(image):
    return sum(1 for y in range(0, image.height(), 2) for x in range(0, image.width(), 2)
               if image.pixelColor(x, y).alpha() > 0)


# OpenGL isn't there with QT_QPA_PLATFORM=offscreen: models are then read and checked
# but not drawn (run with QT_QPA_PLATFORM=windows, xcb or cocoa to draw them)
renderer = dvgl.GLActorRenderer()
print('(OpenGL %s)' % ('available: models are drawn' if renderer.ok else 'not available: models are not drawn'))

if os.path.isdir(WIIU) and os.path.isdir(DX):
    games = {False: [os.path.join(WIIU, 'Common', 'actor')], True: [os.path.join(DX, 'Model')]}
    for isDX, folders in games.items():
        platform = 'Deluxe' if isDX else 'Wii U'
        problems = []
        every = [defs[i].forData(spriteData(*data)) for i in defs for data in ((), (0, 1), (2,), (0, 0x11))]
        every += [part for d in every for part in d.parts]
        for definition in {d.key(): d for d in every}.values():
            name = ('%s.Nin_NX_NVN.szs' if isDX else '%s.szs') % definition.archive
            location = spritemodels.findModel(folders, name, isDX)
            if location is None:
                problems.append(name + ' not found')
                continue
            try:
                anim = None
                if definition.animArchive:
                    anim = spritemodels.readModel(spritemodels.findModel(
                        folders, ('%s.Nin_NX_NVN.szs' if isDX else '%s.szs') % definition.animArchive, isDX))
                model = spritemodels.loadModel(spritemodels.readModel(location), name, definition, None, anim)
            except Exception as e:
                problems.append('%s: %s' % (name, e))
                continue
            if definition.anim and model.period <= 0:
                problems.append('%s: no animation %s' % (name, definition.anim))
            if not model.textures or max(model.bounds[i + 1] - model.bounds[i] for i in (0, 2, 4)) < 4:
                problems.append('%s: no textures or no size' % name)
            if model.skinSlots > 72:  # what modest drivers give the renderer (Bowser needs 68)
                problems.append('%s: needs %d skinning matrices' % (name, model.skinSlots))
            if renderer.ok:
                renderer.upload(name, model.meshes, model.textures, {}, model.arrays)
                box = spritemodels.pictureBox(definition, model.bounds)
                image = renderer.render(name, spritemodels.pictureMatrix(definition, box),
                                        int(box[2] * 4), int(box[3] * 4))
                if drawn(image) < 20:
                    problems.append(name + ' drew nothing')
        check('%s: every model is found, loads%s %s' % (platform, ' and draws' if renderer.ok else '',
                                                          problems or ''), not problems)

        # Read once, a model comes back from the disk cache the same, keyed by what was read
        bowser = defs[462]
        found = spritemodels.findModel(folders, ('%s.Nin_NX_NVN.szs' if isDX else '%s.szs') % bowser.archive, isDX)
        animFound = spritemodels.findModel(folders, ('%s.Nin_NX_NVN.szs' if isDX else '%s.szs') % bowser.animArchive, isDX)
        read = spritemodels.loadModel(spritemodels.readModel(found), 'koopa', bowser, None, spritemodels.readModel(animFound))
        cachePath = spritemodels._cachePath(found, animFound, bowser)
        spritemodels._writeCache(cachePath, read)
        again = spritemodels._readCache(cachePath)
        check('%s Bowser comes back from the disk cache the same' % platform,
              again is not None and again.period == read.period and again.bounds == read.bounds
              and sorted(again.textures) == sorted(read.textures)
              and all(again.textures[n].size() == read.textures[n].size() for n in read.textures)
              and len(again.meshes) == len(read.meshes) and again.skinSlots == read.skinSlots
              and cachePath == spritemodels._cachePath(found, animFound, defs[473])  # same model, other scale
              and cachePath != spritemodels._cachePath(found, None, bowser)
              and spritemodels._readCache(cachePath + 'x') is None)

        # Backgrounds read back the fast way (drawn upside down) look as before, each zone
        # clipped to its own part of the view
        dvFolder = os.path.join(DX, 'Model')
        if isDX and renderer.ok and os.path.isfile(os.path.join(dvFolder, 'dv_Mori.Nin_NX_NVN.szs')):
            bg = dvgl.GLBackgroundRenderer()
            dvPaths = [os.path.join(dvFolder, n + '.Nin_NX_NVN.szs') for n in ('dv_Mori', 'dv_Kaigan')]
            for dvPath in dvPaths:
                dvMeshes, dvTextures, dvCamera = dvrender.getDistantView(dvPath)
                bg.upload(dvPath, dvMeshes, dvTextures, dvCamera, dvgl.buildArrays(dvMeshes))
            bgJobs = [(dvPaths[0], (0, 0, 800, 600), 0, 0), (dvPaths[1], (800, 200, 800, 400), 0, 0)]
            bgPictures = []
            for reader in (bg.readPixels, None):
                bg.readPixels = reader
                picture = bg.render(bgJobs, (100, -50, 1400, 700), 350, 175, 30).convertToFormat(
                    QtGui.QImage.Format_ARGB32_Premultiplied)
                bgPictures.append(bytes(picture.constBits().asstring(picture.sizeInBytes())))
            far = sum(1 for a, b in zip(*bgPictures) if abs(a - b) > 16)
            check('backgrounds read the fast way match, zones clipped in place',
                  bgPictures[0] != bytes(len(bgPictures[0])) and far < len(bgPictures[0]) * 0.001)

    # Deluxe's Bowser keeps his bones' turns as Euler angles, like the Wii U's
    skeletons = []
    for isDX, folders in games.items():
        name = ('%s.Nin_NX_NVN.szs' if isDX else '%s.szs') % 'koopa_model'
        data = spritemodels.readModel(spritemodels.findModel(folders, name, isDX))
        skeletons.append(spritemodels.loadModel(data, name, defs[462]).skeleton)
    check('Bowser has the same skeleton on both platforms', all(
        max(abs(p - q) for u, v in zip(a[2:], b[2:]) for p, q in zip(u, v)) < 1e-3
        for a, b in zip(skeletons[0].bones, skeletons[1].bones)))

    # Textures repeat as their samplers say: the Goomba's and Koopa's colour textures are
    # mirrored past their edges (white shoes and dark patches otherwise)
    for isDX, folders in games.items():
        platform = 'Deluxe' if isDX else 'Wii U'
        for archive, texture in (('kuribo', 'kuribo.0'), ('nokonokoA', 'nokonoko.1'), ('obj_coin', 'obj_coin')):
            name = ('%s.Nin_NX_NVN.szs' if isDX else '%s.szs') % archive
            data = spritemodels.readModel(spritemodels.findModel(folders, name, isDX))
            meshes = dvrender.loadModelArchive(data, name, '', archive)[0]
            wrap = next(m.material.wrapOf(texture) for m in meshes if m.texture == texture)
            light = next(m.material.wrapOf('lm_01e') or m.material.wrapOf('lm_01mo') for m in meshes)
            check('%s %s is mirrored, its light map clamped' % (platform, texture),
                  wrap == ('mirror', 'mirror') and light == ('clamp', 'clamp'))

    # The coin's colour comes from its reflection
    for isDX, folders in games.items():
        name = ('%s.Nin_NX_NVN.szs' if isDX else '%s.szs') % 'obj_coin'
        coin = spritemodels.loadModel(spritemodels.readModel(spritemodels.findModel(folders, name, isDX)), name, defs[65])
        check('%s coin is a reflection' % ('Deluxe' if isDX else 'Wii U'), all(m.sphereMap for m in coin.meshes))

    for isDX, folders in games.items():
        platform = 'Deluxe' if isDX else 'Wii U'
        name = ('%s.Nin_NX_NVN.szs' if isDX else '%s.szs') % 'pakkun'
        location = spritemodels.findModel(folders, name, isDX)
        data = spritemodels.readModel(location)
        idle = dvrender.loadModelArchive(data, name, 'dokan_attack', 'pakkun')[0]
        check('%s Piranha Plant doesn\'t flash its damage colours' % platform,
              not [m for m in idle if m.material is not None and m.material.anim])
        background = dvrender.loadModelArchive(data, name)[0]
        check('%s backgrounds keep every colour animation' % platform,
              [m for m in background if m.material is not None and m.material.anim])
        skeleton = idle[0].skeleton
        head = skeleton.matrices(0)[[b[0] for b in skeleton.bones].index('head')]
        height = (head.map(QtGui.QVector3D(0, 1, 0)) - head.map(QtGui.QVector3D(0, 0, 0))).length()
        check('%s animations say which bones skip their parents scale' % platform,
              skeleton.anim.bones['head'][2] and not skeleton.anim.bones['skl_root'][2])
        check('%s bones don\'t take their parents\' scale (Maya): the head stays round' % platform,
              skeleton.scaleMode == 2 and near(height, 0.8, 0.02))
        lightmaps = spritemodels.actorLightmaps(location)
        check('%s actors are lit by the game\'s enemy and map object environments' % platform,
              {'lm_01e', 'lm_02e', 'lm_01mo'} <= set(lightmaps)
              and lightmaps['lm_01e'].pixelColor(16, 16).lightness() > 150)

    # Smooth skinning (the Piranha Plant) is at rest where its bind pose is
    location = spritemodels.findModel(games[True], 'pakkun.Nin_NX_NVN.szs', True)
    still = spritemodels.SpriteModel('pakkun')
    meshes = dvrender.loadModelArchive(spritemodels.readModel(location), 'pakkun', still.anim, still.model)[0]
    skeleton = meshes[0].skeleton
    smooth = skeleton.skinMatrices()[len(skeleton.bones):]
    check('Deluxe smooth skin matrices are the identity at rest',
          smooth and all(near(m.map(QtGui.QVector3D(3, 5, 7)).y(), 5.0) for m in smooth))

    # The Goomba stands on its tile, and its walk moves it
    for isDX, folders in games.items():
        platform = 'Deluxe' if isDX else 'Wii U'
        name = ('%s.Nin_NX_NVN.szs' if isDX else '%s.szs') % 'kuribo'
        model = spritemodels.loadModel(spritemodels.readModel(spritemodels.findModel(folders, name, isDX)), name, defs[0])
        check('%s Goomba stands on its tile' % platform, -2.5 < model.bounds[2] <= 0.5)
        if renderer.ok:
            renderer.upload(name, model.meshes, model.textures, {}, model.arrays)
            box = spritemodels.pictureBox(defs[0], model.bounds)
            pictures = [renderer.render(name, spritemodels.pictureMatrix(defs[0], box, f), 80, 80, f) for f in (0, 30)]
            check('%s Goomba walks' % platform, pictures[0] != pictures[1])

    # The editor's models follow the game: Deluxe, then Wii U, in one session
    if renderer.ok:
        globals.SpriteModelsShown = globals.SpriteImagesShown = True
        globals.SpriteModelsAnimated = False
        manager = spritemodels.get()
        seen = []
        for g in (gamedef(True, [os.path.join(DX, 'Course')]),
                  gamedef(False, [os.path.join(WIIU, 'Common', 'course_res_pack')])):
            globals.gamedef = g
            g.recursiveFiles = lambda name: [XML]
            goomba = spriteStub(0)
            spritemodels.spriteRect(goomba)  # starts loading
            for _ in range(500):
                app.processEvents()
                if manager.model(goomba) is not None or manager.failed:
                    break
                manager.thread.wait(10)
            rect = spritemodels.spriteRect(goomba)
            found = manager.model(goomba)
            seen.append(found[0][0][0] if found else None)
            platform = 'Deluxe' if g.isDX else 'Wii U'
            check('%s Goomba drawn by the editor' % platform, rect is not None and rect.width() > 0)
            if rect is not None:
                # Origin at the tile's bottom middle; the item starts at the image offset (-4, -4)
                scale = globals.TileWidth / 16
                bottom = 20 + 1 - found[1].bounds[2]
                check('%s Goomba picture is around its tile' % platform,
                      rect.left() < 12 * scale < rect.right() and abs(rect.bottom() / scale - bottom) < 0.5)
            if rect is not None:
                # Variants and parts in the editor: a red Koopa, a Paragoomba with its wings
                for sprite, label in ((spriteStub(19, spriteData(0, 1)), 'red Koopa'), (spriteStub(1), 'Paragoomba'),
                                      (spriteStub(19), 'green Koopa'), (spriteStub(180), 'Spike')):
                    for _ in range(500):
                        app.processEvents()
                        if manager.model(sprite) is not None or manager.failed:
                            break
                        manager.thread.wait(10)
                paragoomba = spritemodels.spriteRect(spriteStub(1))
                check('%s Paragoomba is drawn with its wings' % platform,
                      paragoomba is not None and paragoomba.width() > rect.width() + 4)
                redPicture = manager.picture(spriteStub(19, spriteData(0, 1)))
                greenPicture = manager.picture(spriteStub(19))
                check('%s red Koopa is red' % platform, redPicture is not None and greenPicture is not None
                      and redPicture[0].toImage() != greenPicture[0].toImage())
            # Actors' vertex colours aren't drawn: the Spike's are a black mask
            spike = manager.picture(spriteStub(180))
            image = spike[0].toImage() if spike is not None else QtGui.QImage()
            shades = [image.pixelColor(x, y).lightness() for y in range(image.height()) for x in range(image.width())
                      if image.pixelColor(x, y).alpha() > 200]
            check('%s Spike is not black' % platform, shades and sum(shades) / len(shades) > 50)

            # Only actors that are drawn load their models; laying one out draws nothing
            loadingBefore = set(manager.loading)
            check('%s an actor not drawn does not load its model' % platform,
                  spritemodels.spriteRect(spriteStub(462)) is None and set(manager.loading) == loadingBefore)
            goomba = spriteStub(0)
            check('%s an actor is laid out where its picture is drawn' % platform,
                  manager.placement(goomba) == manager.picture(goomba)[1])
            # Out of time in an animation step, actors show their latest picture
            renders = []
            realRender = manager.renderer.render
            manager.renderer.render = lambda *a, **k: renders.append(1) or realRender(*a, **k)
            manager.budgetLeft, manager.ticks = 0.0, manager.ticks + 15
            late = manager.picture(goomba)
            manager.renderer.render, manager.budgetLeft = realRender, float('inf')
            check('%s past the frame budget, no new picture is drawn' % platform, late is not None and not renders)
            # Left over time draws the loop's next pictures; once all are cached, nothing is drawn
            globals.SpriteModelsAnimated = True
            manager.budgetLeft = 5.0
            manager.picture(goomba)
            loop = manager._now(goomba)[4]
            manager._prefetch()
            cachedLoop = sum(1 for k in manager.pictures if k[:-1] == loop)
            renders.clear()
            manager.renderer.render = lambda *a, **k: renders.append(1) or realRender(*a, **k)
            for _ in range(loop[3]):
                manager.ticks += round(loop[4] / spritemodels.quality().step)
                manager.picture(goomba)
            manager.renderer.render, manager.budgetLeft = realRender, float('inf')
            check('%s time left over draws the whole loop ahead, then it plays from the cache' % platform,
                  loop[3] > 1 and cachedLoop == loop[3] and not renders and manager.stats['ahead'])
            # Lowest quality: as sharp (nothing upscaled), no multisampling, still moving
            balanced = manager.picture(goomba)[0]
            globals.SpriteModelsQuality = 'Lowest'
            spritemodels.applyQuality()
            low = manager.picture(goomba)[0]
            check('%s Lowest quality is as sharp, without multisampling, and still moves' % platform,
                  manager.renderer.samples == 0 and low.width() == balanced.width() and manager.frame() > 0)
            globals.SpriteModelsQuality = 'Balanced'
            spritemodels.applyQuality()
            check('%s back at Balanced, multisampled pictures again' % platform, manager.renderer.samples == 4
                  and manager.picture(goomba)[0].width() == balanced.width())
            globals.SpriteModelsAnimated = False
        # Deluxe's Goomba is in its cobPack, Wii U's is its own file
        check('switching games switches model files', None not in seen and seen[0].startswith(DX)
              and seen[1] == os.path.join(WIIU, 'Common', 'actor', 'kuribo.szs'))
        check('nothing failed', not manager.failed)
else:
    print('(game dumps not available: real models skipped)')

passed = sum(ok for _, ok in results)
print('\n%d/%d passed' % (passed, len(results)))
sys.exit(0 if passed == len(results) else 1)
