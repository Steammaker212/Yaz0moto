#!/usr/bin/python
# -*- coding: latin-1 -*-

# Yaz0moto - New Super Mario Bros. U (Deluxe) Level Editor
# This file is part of Yaz0moto, a fork of Miyamoto!, under the GNU General Public
# License version 3 or later (see license.txt).

"""
Game models (View > Show Game Models): actors drawn with the game's own 3D models,
Wii U (NSMBU/NSLU) and Deluxe alike, playing their idle animation when "Animate Game
Models" is on. Optional: the editor's usual actor images are drawn for any actor that
has no model here, or while its model is loading, or with the option off.

- Which model an actor uses, where it stands and which animation it plays is data:
  spritemodels.xml in the game definition (mods can add to it).
- Models come from the game's folders (gamedefs.ActorModelFolders), as files or inside
  the resident actor packs, and are read off the GUI thread.
- Each (model, animation frame) is drawn once with OpenGL (dvgl.GLActorRenderer)
  through an orthographic camera at the level's scale, and the picture is cached, so
  panning around a level only draws pictures.
"""

import collections
import copy
import copyreg
import hashlib
import io
import itertools
import math
import os
import pickle
import queue
import sys
import time
import zlib
from xml.etree import ElementTree as etree

from PyQt5 import QtCore, QtGui
from PyQt5.QtCore import Qt

import SarcLib

from . import dvgl, dvrender, globals, yaz0
from . import spritelib as SLib
from .misc import setting

# Pictures are drawn at the editor's 100% zoom (anti-aliased by the renderer), and at
# twice that while zoomed in, so they stay sharp (the same at every Quality)
SUPERSAMPLE_ZOOMED = 2


class Quality(collections.namedtuple('Quality', 'name step loopPictures budget cacheBytes samples')):
    """
    How hard game models work the computer (Preferences > Game Models > Quality); the
    pictures are as sharp at every one:
    step: game frames (1/60 s) per animation step
    loopPictures: the most pictures an animation loop is shown in (a long, slow loop,
        like a Water Ball's flow, steps less often than every animation step)
    budget: the time (s) each animation step may spend drawing pictures (counting only
        the drawing, not the rest of the editor painting); past it, actors show their
        latest picture until a later step; time left over draws the pictures the loops
        in view show next
    cacheBytes: how much the cached pictures may take (every loop in view should fit, so
        they play from the cache once drawn)
    samples: the renderer's multisampling (anti-aliasing)
    """


QUALITIES = (
    Quality('High', 1, 240, 0.010, 512 << 20, 4),
    Quality('Balanced', 2, 120, 0.008, 256 << 20, 4),
    Quality('Performance', 3, 60, 0.006, 128 << 20, 4),
    Quality('Lowest', 5, 30, 0.005, 64 << 20, 0),
)
DEFAULT_QUALITY = 'Balanced'


def quality():
    """
    The Quality chosen in Preferences
    """
    return next((q for q in QUALITIES if q.name == globals.SpriteModelsQuality),
                next(q for q in QUALITIES if q.name == DEFAULT_QUALITY))


def _animated():
    """
    Whether models play their animations now (View > Animate Game Models)
    """
    return bool(globals.SpriteModelsAnimated)


def _fineTimers(on):
    """
    On Windows, asks for 1 ms timer resolution (on) or gives it back: at its usual
    15.6 ms, animation steps come unevenly (17 ms asked, 16 or 31 given). Does nothing
    elsewhere.
    """
    if sys.platform != 'win32':
        return
    try:
        import ctypes
        winmm = ctypes.WinDLL('winmm')
        (winmm.timeBeginPeriod if on else winmm.timeEndPeriod)(1)
    except Exception:
        pass


def _loopFrame(definition, loop, index):
    """
    The game frame of a loop's picture number index (see SpriteModels._now)
    """
    count, every = loop[3], loop[4]
    frame = (index % count) * every
    if definition.pingpong and frame > count * every / 2:
        frame = count * every - frame  # back again
    return frame

# The packs actor models can be in, besides their own files: (pack path relative to
# the model folder, the archive's name in the pack for a model file name)
_PACKS_DX = (('../Pack/jyotyuActorPack.pack', 'Model/%s'), ('../Pack/cobPack.pack', 'Model/%s'))
_PACKS_WIIU = (('jyotyuActorPack.szs', '%s'),)


class SpriteModel:
    """
    How one actor is drawn with a game model (an entry of spritemodels.xml)
    """

    def __init__(self, archive, model=None, anim=None, x=8.0, y=16.0, rotX=0.0, rotY=0.0, rotZ=0.0,
                 scale=1.0, spin=0.0, texture=(), reflect=(), bone='', ambient=0.0, emerge=(), still=(), at=(), optional='',
                 hide=(), animArchive='', opaque=(), opacity=(), onTop=(), gain=(), mix=(), pingpong=False, sway=(), decal=()):
        self.archive = archive         # model archive name, without the platform's extension
        self.model = model or archive  # the model in its BFRES
        self.anim = anim or ''         # skeletal animation played ('': none)
        self.x, self.y = x, y          # the model's origin from the actor's tile corner (level units, Y down)
        self.rotX, self.rotY, self.rotZ = rotX, rotY, rotZ  # degrees
        self.scale = scale
        self.spin = spin               # degrees per game frame about Y (coins)
        self.texture = tuple(texture)  # ((texture, texture used instead), ...): another colour
        self.reflect = tuple(reflect)  # textures that are reflections, looked up by the normal
        self.ambient = ambient         # light added to the light maps' (materials lit by the scene too)
        # Pipe actors: game frames (out, going in, hidden, coming out) of the cycle in which
        # the model sinks into its pipe and comes back; with it, the model is cut at the
        # pipe's mouth (its origin), as the pipe hides the rest
        self.emerge = tuple(emerge)
        # Bones left in their rest pose by the animation (the game poses some itself: the
        # pipe Piranha Plant's leaves stay spread at the pipe while its head chomps)
        self.still = tuple(still)
        # For a part: where it sits in the actor's model space (x, y, z, Y up), instead of
        # on a bone: props that stand by the actor (the Chain Chomp's post)
        self.at = tuple(at)
        # The actor's name in Preferences if its model is drawn only when the user turns it
        # on there (Monty Mole: in the game it hides in the ground)
        self.optional = optional
        self.hide = tuple(hide)        # textures whose meshes aren't drawn (a Wiggler's angry head)
        self.opaque = tuple(opaque)    # textures whose alpha isn't transparency (Bowser's irises)
        self.opacity = tuple(opacity)  # ((texture, opacity), ...): see-through layers (the Jellybeam's bell)
        self.onTop = tuple(onTop)      # textures drawn over the rest (eyes the game pushes out of the body)
        self.gain = tuple(gain)        # ((texture, (factor,) or (r, g, b)), ...): colours the game's shader scales
        self.mix = tuple(mix)          # textures blending between the two tint colours (Water Ball)
        self.pingpong = pingpong       # the animation plays forward, then back (Clampy opens and closes)
        self.decal = tuple(decal)      # ((texture, base texture), ...): decals over another texture (a face)
        # (distance, game frames, phase in degrees, vertical distance): slides side to side
        # and bobs up and down, as the game moves some actors or pieces itself (a Pokey's)
        self.sway = tuple(sway)
        self.animArchive = animArchive  # the archive anim is in, if not the model's (Bowser's)
        self.variants = []             # [(((byte, mask, value, at least?), ...), {attribute: value})], see forData
        self.parts = []                # SpriteModels drawn at one of this model's bones (wings)
        self.bone = bone               # for a part: the bone of the actor's model it's on
        self._forData = {}

    def source(self):
        """
        What the loaded model is keyed by (beside the archive's location)
        """
        return self.model, self.anim, self.texture, self.reflect, self.ambient, self.still, self.hide, self.animArchive, self.opaque, self.opacity, self.onTop, self.gain, self.mix, self.decal

    def key(self):
        """
        Everything that changes the model's pictures
        """
        return ((self.archive,) + self.source() + (self.rotX, self.rotY, self.rotZ, self.scale, self.spin,
                                                   self.pingpong, self.sway)
                + tuple((part.bone, part.at) + part.key() for part in self.parts))

    def forData(self, data):
        """
        The definition for an actor with these sprite data bytes: the variants whose
        data byte, masked, has their value change this definition, in order
        """
        if not self.variants:
            return self
        matched = tuple(i for i, (conditions, _) in enumerate(self.variants)
                        if all(byte < len(data) and (data[byte] & mask >= value if atLeast else data[byte] & mask == value)
                               for byte, mask, value, atLeast in conditions))
        if not matched:
            return self
        definition = self._forData.get(matched)
        if definition is None:
            definition = copy.copy(self)
            definition.variants, definition._forData = [], {}
            for i in matched:
                changes = self.variants[i][1]
                for name, value in changes.items():
                    # Parts add up: each variant can bring more (a taller Pokey)
                    setattr(definition, name, definition.parts + value if name == 'parts' else value)
                if 'archive' in changes and 'model' not in changes:
                    definition.model = changes['archive']
            self._forData[matched] = definition
        return definition

    def transform(self, frame=0.0):
        """
        The model's turn and scale (Y up), at a game frame
        """
        m = QtGui.QMatrix4x4()
        if self.sway:
            distance, frames, phase, rise = (self.sway + (0.0, 0.0))[:4]
            wave = math.sin(2 * math.pi * frame / frames + math.radians(phase))
            m.translate(distance * wave, rise * wave, 0)
        m.rotate(self.rotZ, 0, 0, 1)
        m.rotate(self.rotY + self.spin * frame, 0, 1, 0)
        m.rotate(self.rotX, 1, 0, 0)
        m.scale(self.scale)
        return m


_NUMBERS = ('x', 'y', 'rotX', 'rotY', 'rotZ', 'scale', 'spin', 'ambient')


def _attributes(node):
    """
    The SpriteModel attributes an XML element sets
    """
    out = {}
    for name, value in node.attrib.items():
        if name in _NUMBERS:
            out[name] = float(value)
        elif name in ('archive', 'model', 'anim', 'bone', 'optional', 'animArchive'):
            out[name] = value
        elif name in ('texture', 'decal'):
            out[name] = tuple(tuple(pair.strip().split(':', 1)) for pair in value.split(',') if ':' in pair)
        elif name == 'opacity':
            out[name] = tuple((pair.split(':')[0].strip(), float(pair.split(':')[1])) for pair in value.split(',') if ':' in pair)
        elif name == 'gain':  # "texture:factor" or "texture:red/green/blue"
            out[name] = tuple((pair.split(':')[0].strip(), tuple(float(v) for v in pair.split(':')[1].split('/')))
                              for pair in value.split(',') if ':' in pair)
        elif name in ('emerge', 'sway'):
            out[name] = tuple(float(v) for v in value.split(',') if v.strip())
        elif name == 'pingpong':
            out[name] = value.strip().lower() in ('1', 'true', 'yes')
        elif name == 'at':
            out[name] = tuple(float(v) for v in value.split(','))
        elif name in ('reflect', 'still', 'hide', 'opaque', 'onTop', 'mix'):
            out[name] = tuple(t.strip() for t in value.split(',') if t.strip())
    return out


def _variants(node, conditions):
    """
    The variants of an entry's <when>s inside node, in order: a <when> inside another
    applies when both match
    """
    out = []
    for when in node.findall('when'):
        atLeast = 'min' in when.attrib
        own = conditions + ((int(when.attrib['byte'], 0), int(when.attrib.get('mask', '0xFF'), 0),
                             int(when.attrib.get('min' if atLeast else 'value', '0'), 0), atLeast),)
        changes = _attributes(when)
        parts = [SpriteModel(**_attributes(part)) for part in when.findall('part') if 'archive' in part.attrib]
        if parts:
            changes['parts'] = parts
        out.append((own, changes))
        out += _variants(when, own)
    return out


def parseDefinitions(paths):
    """
    {actor ID: SpriteModel} from spritemodels.xml files; later files win
    """
    defs = {}
    for path in paths:
        for node in etree.parse(path).getroot().iter('sprite'):
            if 'archive' not in node.attrib:
                continue
            definition = SpriteModel(**_attributes(node))
            definition.parts = [SpriteModel(**_attributes(part)) for part in node.findall('part')
                                if 'archive' in part.attrib]
            definition.variants = _variants(node, ())
            for part in node.attrib['id'].split(','):
                first, _, last = part.strip().partition('-')
                for sprite in range(int(first), int(last or first) + 1):
                    defs[sprite] = definition
    return defs


def _archive(data):
    if data[:4] == b'Yaz0':
        data = yaz0.decompressFASTYZ(data)
    arc = SarcLib.SARC_Archive()
    arc.load(data)
    return arc


def _files(folder, prefix=''):
    for item in folder.contents:
        if isinstance(item, SarcLib.File):
            yield prefix + item.name, item
        else:
            yield from _files(item, prefix + item.name + '/')


# Packs' archive names, by pack path: read once (they're big)
_packNames = {}


def _packNamesIn(pack):
    if pack not in _packNames:
        with open(pack, 'rb') as f:
            _packNames[pack] = {name for name, _ in _files(_archive(f.read()))}
    return _packNames[pack]


# The open level's own model archives (Deluxe levels' Model/level.pack) found so far:
# location path (LEVEL_COPY + the archive's SHA-1) -> (bytes, a game path to light it as)
LEVEL_COPY = 'level:'
_levelCopies = {}


def findModel(folders, fileName, isDX, levelFiles=None):
    """
    Where model archive fileName is: (file path, None) or (pack path, name in the pack),
    in the first folder that has it either way; None if none has. The level's own copy
    (levelFiles, the files of its Model/level.pack) comes first: (LEVEL_COPY + its SHA-1,
    its name in the pack).
    """
    member = 'Model/' + fileName
    if levelFiles and member in levelFiles:
        data = levelFiles[member]
        path = LEVEL_COPY + hashlib.sha1(data).hexdigest()
        _levelCopies[path] = (data, os.path.join(folders[0], fileName) if folders else '')
        return path, member
    packs = _PACKS_DX if isDX else _PACKS_WIIU
    for folder in folders:
        path = os.path.join(folder, fileName)
        if os.path.isfile(path):
            return path, None
        for pack, member in packs:
            pack = os.path.normpath(os.path.join(folder, pack))
            name = member % (fileName if isDX else fileName[:-4])
            if os.path.isfile(pack) and name in _packNamesIn(pack):
                return pack, name
    return None


def readModel(location):
    """
    The bytes of a model archive found by findModel
    """
    path, member = location
    if path.startswith(LEVEL_COPY):
        return _levelCopies[path][0]
    with open(path, 'rb') as f:
        data = f.read()
    if member is None:
        return data
    for name, item in _files(_archive(data)):
        if name == member:
            return bytes(item.data)
    raise ValueError('%s is not in %s' % (member, path))


class LoadedModel:
    """
    A model read for drawing: meshes, textures, vertex arrays, and how far it reaches
    """

    def __init__(self, meshes, textures, arrays):
        self.meshes, self.textures, self.arrays = meshes, textures, arrays
        skeleton = self.skeleton = meshes[0].skeleton if meshes else None
        self.skinSlots = 0
        if skeleton is not None:
            self.skinSlots = len(skeleton.slotOrder) if skeleton.slotOrder is not None                 else len(skeleton.bones) + skeleton.numSmooth

        # One loop of everything that moves, in game frames (0: nothing moves)
        lengths = []
        if skeleton is not None and skeleton.anim is not None:
            lengths.append(skeleton.anim.frameCount)
        lengths += [m.material.anim.frameCount for m in meshes if m.material is not None and m.material.anim]
        self.period = max(lengths, default=0)
        self.bounds = modelBounds(meshes, self.period)


def partMatrix(model, definition, frame, matrices=None):
    """
    Where a part (SpriteModel) of a model sits at a frame, in the model's space: on its
    bone, or at its point. matrices: the model's bone matrices at that frame, if known.
    """
    if definition.at:
        m = QtGui.QMatrix4x4()
        m.translate(*definition.at)
        return m
    names = [bone[0] for bone in model.skeleton.bones] if model.skeleton is not None else []
    if definition.bone not in names:
        return QtGui.QMatrix4x4()
    if matrices is None:
        matrices = model.skeleton.matrices(frame)
    return matrices[names.index(definition.bone)]


def loopPeriod(definition, model, parts):
    """
    The game frames after which an actor's pictures repeat (0: still): its model's and
    parts' animations, its spin, its pieces' sway, played there and back if pingpong
    """
    period = max([model.period] + [part.period for part, _ in parts])
    if definition.spin:
        period = 360 / abs(definition.spin)
    period = max([period] + [d.sway[1] for d in [definition] + [d for _, d in parts] if len(d.sway) > 1])
    return period * 2 if definition.pingpong else period


def assemblyBounds(model, parts, period, samples=8):
    """
    The box (see modelBounds) a model and its parts [(LoadedModel, SpriteModel)] fill
    over the animation, the parts following their bones
    """
    low, high = list(model.bounds[0::2]), list(model.bounds[1::2])
    frames = [period * i / samples for i in range(samples)] if period else [0.0]
    for part, definition in parts:
        x0, x1, y0, y1, z0, z1 = part.bounds
        corners = [QtGui.QVector3D(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
        for frame in frames:
            m = partMatrix(model, definition, frame) * definition.transform(frame)
            for corner in corners:
                v = m.map(corner)
                for i, c in enumerate((v.x(), v.y(), v.z())):
                    low[i] = min(low[i], c)
                    high[i] = max(high[i], c)
    return low[0], high[0], low[1], high[1], low[2], high[2]


# The lighting environment actors are lit by: the game builds actors' light maps from
# the course's environment (its background's envset); the grassland's is a neutral one
LIGHT_ENVIRONMENT = 'Kougen'

# Baked light maps by game folder (romfs, or Wii U content/Common)
_lightmaps = {}


def actorLightmaps(location):
    """
    The light maps (lm_01e, lm_02e, lm_01mo...) the game would light actors with, for a
    model found at location (findModel); {} if the game's environment files aren't there
    """
    path = location[0]
    if path.startswith(LEVEL_COPY):  # lit like the game's own copy
        path = _levelCopies[path][1]
    romfs = os.path.dirname(os.path.dirname(os.path.abspath(path)))
    if romfs not in _lightmaps:
        try:
            _lightmaps[romfs] = dvrender.loadEnvironmentLightmaps(romfs, LIGHT_ENVIRONMENT)
        except Exception as e:
            print('Game models: could not light actors (%s)' % e)
            _lightmaps[romfs] = {}
    return _lightmaps[romfs]


def loadModel(data, label, definition, lightmaps=None, animData=None):
    """
    A LoadedModel of a model archive's bytes as a SpriteModel says. lightmaps
    (actorLightmaps) replace the placeholder light maps stored in the model; animData
    is the bytes of definition.animArchive, if it has one.
    """
    meshes, textures, _ = dvrender.loadModelArchive(data, label, definition.anim, definition.model,
                                                     dict(definition.texture))
    meshes = [m for m in meshes if m.texture not in definition.hide]
    if animData is not None:
        for skeleton in {id(m.skeleton): m.skeleton for m in meshes if m.skeleton is not None}.values():
            skeleton.anim = dvrender.loadSkeletalAnim(animData, definition.animArchive, skeleton, definition.anim)
    for name in textures:
        if lightmaps and name in lightmaps:
            textures[name] = lightmaps[name]
    for skeleton in {id(m.skeleton): m.skeleton for m in meshes if m.skeleton is not None}.values():
        if skeleton.anim is not None:
            for bone in definition.still:
                skeleton.anim.bones.pop(bone, None)
    for mesh in meshes:
        # Actors' shaders take their colour from the material, not the vertices (the
        # Spike's vertex colours are a black mask that would black it out)
        mesh.colors = None
        mesh.envReflection = True
        mesh.sphereMap = mesh.texture in definition.reflect
        mesh.alphaIsMask = mesh.texture in definition.opaque
        mesh.opacity = dict(definition.opacity).get(mesh.texture, 1.0)
        mesh.onTop = mesh.texture in definition.onTop
        mesh.gain = dict(definition.gain).get(mesh.texture, (1.0,))
        mesh.tintMix = mesh.texture in definition.mix
        mesh.decalBase = dict(definition.decal).get(mesh.texture)
        if mesh.decalBase and mesh.uvs1:
            # The decal's base is laid out by the second UV set: carried in the (unused)
            # vertex colour, so the vertex format stays the same
            mesh.colors = [(uv[0], uv[1], 0.0, 1.0) for uv in mesh.uvs1]
        mesh.ambient = definition.ambient
    for skeleton in {id(m.skeleton): m.skeleton for m in meshes if m.skeleton is not None}.values():
        skeleton.compactSlots(meshes)
    return LoadedModel(meshes, textures, dvgl.buildArrays(meshes, skinned=True))


def modelBounds(meshes, period, samples=8):
    """
    The box (min x, max x, min y, max y, min z, max z) a skinned model's meshes fill
    over its animation (sampled), in model units
    """
    if not meshes:
        return (0.0,) * 6

    # Each skinning matrix's vertices' box (by the matrix weighing most), then those
    # boxes moved by the matrices at a few frames
    boxes = {}
    for mesh in meshes:
        for (slots, weights), p in zip(dvgl._skinning(mesh), mesh.positions):
            slot = int(slots[max(range(4), key=lambda i: weights[i])])
            box = boxes.get(slot)
            if box is None:
                boxes[slot] = [list(p), list(p)]
            else:
                for i in range(3):
                    box[0][i] = min(box[0][i], p[i])
                    box[1][i] = max(box[1][i], p[i])

    skeleton = meshes[0].skeleton
    frames = [period * i / samples for i in range(samples)] if period else [0.0]
    low, high = [math.inf] * 3, [-math.inf] * 3
    for frame in frames:
        matrices = skeleton.skinMatrices(frame) if skeleton is not None else []
        for slot, (a, b) in boxes.items():
            m = matrices[slot] if slot < len(matrices) else QtGui.QMatrix4x4()
            for corner in ((x, y, z) for x in (a[0], b[0]) for y in (a[1], b[1]) for z in (a[2], b[2])):
                v = m.map(QtGui.QVector3D(*corner))
                for i, c in enumerate((v.x(), v.y(), v.z())):
                    low[i] = min(low[i], c)
                    high[i] = max(high[i], c)
    return low[0], high[0], low[1], high[1], low[2], high[2]


def pictureBox(definition, bounds):
    """
    Where a model's picture goes, (left, top, width, height) in level units from the
    model's origin (Y down), for any frame (spinning models get room to turn)
    """
    x0, x1, y0, y1, z0, z1 = bounds
    corners = [QtGui.QVector3D(x, y, z) for x in (x0, x1) for y in (y0, y1) for z in (z0, z1)]
    if definition.spin:
        reach = max(math.hypot(c.x(), c.z()) for c in corners)
        corners += [QtGui.QVector3D(s * reach, c.y(), 0) for c in corners for s in (-1, 1)]
    m = definition.transform()
    points = [m.map(c) for c in corners]
    if definition.sway:  # room to slide and bob both ways
        reach = QtGui.QVector3D(definition.sway[0], (definition.sway + (0.0,) * 4)[3], 0)
        points += [p + s * reach for p in points for s in (-1, 1)]
    left, right = min(p.x() for p in points), max(p.x() for p in points)
    bottom, top = min(p.y() for p in points), max(p.y() for p in points)
    margin = 1.0
    return left - margin, -top - margin, right - left + 2 * margin, top - bottom + 2 * margin


def pictureMatrix(definition, box, frame=0.0):
    """
    The orthographic camera drawing a model's picture box (see pictureBox)
    """
    left, top, width, height = box
    m = QtGui.QMatrix4x4()
    m.ortho(left, left + width, -top - height, -top, -100000.0, 100000.0)
    return m * definition.transform(frame)


# Models read once are kept on disk, ready to use (about ten times faster than reading
# the game's files again): in the user data folder, compressed, at most this much
CACHE_FOLDER = None  # default: <user data>/model cache
CACHE_VERSION = 1    # raise when what loadModel makes changes shape
CACHE_DISK_BYTES = 256 * 1024 * 1024


def _cacheFolder():
    return CACHE_FOLDER or os.path.join(globals.user_data_path, 'model cache')


def _imageFromBytes(width, height, imageFormat, data):
    return QtGui.QImage(data, width, height, imageFormat).copy()


def _imageToBytes(image):
    return _imageFromBytes, (image.width(), image.height(), int(image.format()),
                             bytes(image.constBits().asstring(image.sizeInBytes())))


def _codeStamp():
    """
    When the code that reads models last changed (a source checkout); '' if frozen
    """
    stamp = []
    for module in (dvrender, dvgl, sys.modules[__name__]):
        try:
            stamp.append(os.stat(module.__file__).st_mtime_ns)
        except (OSError, AttributeError, TypeError):
            pass
    return stamp


def _cachePath(location, animLocation, definition):
    """
    The cache file of a model read as definition says from location (findModel), or None
    if its files can't be told apart from changed ones
    """
    facts = [CACHE_VERSION, _codeStamp(), LIGHT_ENVIRONMENT, definition.source()]
    for found in (location, animLocation):
        if found is not None and found[0].startswith(LEVEL_COPY):  # named after its contents
            facts += [found[0], found[1], _levelCopies[found[0]][1]]
        elif found is not None:
            try:
                stat = os.stat(found[0])
            except OSError:
                return None
            facts += [os.path.abspath(found[0]), found[1], stat.st_size, stat.st_mtime_ns]
    name = hashlib.sha1(repr(facts).encode('utf-8')).hexdigest()
    return os.path.join(_cacheFolder(), name + '.model')


def _readCache(path):
    """
    The LoadedModel cached at path, or None
    """
    try:
        with open(path, 'rb') as f:
            model = pickle.loads(zlib.decompress(f.read()))
        os.utime(path)  # recently used: kept longest
    except Exception:
        return None
    return model if isinstance(model, LoadedModel) else None


def _writeCache(path, model):
    """
    Keeps a LoadedModel at path (best effort), then trims the cache to CACHE_DISK_BYTES,
    least recently used first
    """
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        data = io.BytesIO()
        pickler = pickle.Pickler(data, 4)
        pickler.dispatch_table = copyreg.dispatch_table.copy()
        pickler.dispatch_table[QtGui.QImage] = _imageToBytes
        pickler.dump(model)
        temp = path + '.part'
        with open(temp, 'wb') as f:
            f.write(zlib.compress(data.getvalue(), 1))
        os.replace(temp, path)

        folder = os.path.dirname(path)
        files = []
        for name in os.listdir(folder):
            if name.endswith('.model'):
                stat = os.stat(os.path.join(folder, name))
                files.append((stat.st_mtime, stat.st_size, os.path.join(folder, name)))
        total = sum(size for _, size, _ in files)
        for _, size, oldest in sorted(files):
            if total <= CACHE_DISK_BYTES:
                break
            os.remove(oldest)
            total -= size
    except Exception as e:
        print('Game models: could not cache a model (%s)' % e)


class _LoadThread(QtCore.QThread):
    """
    Reads models off the GUI thread, one after another: the ones of actors in view
    first, then the rest of the level's (priority 0, then 1); from the disk cache if
    they're in it
    """
    loaded = QtCore.pyqtSignal(object, object)  # key, LoadedModel
    failed = QtCore.pyqtSignal(object, str)     # key, error message

    def __init__(self, parent=None):
        super().__init__(parent)
        self.jobs = queue.PriorityQueue()  # (priority, order, job or None to stop)
        self.order = itertools.count()
        self.done = set()

    def add(self, priority, job):
        self.jobs.put((priority, next(self.order), job))

    def run(self):
        while True:
            job = self.jobs.get()[2]
            if job is None:
                return
            key, location, animLocation, definition = job
            if key in self.done:  # asked again, sooner
                continue
            self.done.add(key)
            try:
                path = _cachePath(location, animLocation, definition)
                model = _readCache(path) if path else None
                if model is None:
                    model = loadModel(readModel(location), os.path.basename(location[1] or location[0]), definition,
                                      actorLightmaps(location), readModel(animLocation) if animLocation else None)
                    if path:
                        _writeCache(path, model)
            except Exception as e:
                self.failed.emit(key, str(e) or type(e).__name__)
            else:
                self.loaded.emit(key, model)


class SpriteModels(QtCore.QObject):
    """
    The game models drawn for actors: finds, loads, draws and caches them, and runs
    their animations. One per editor (see get()).
    """

    def __init__(self):
        super().__init__()
        self.renderer = None      # dvgl.GLActorRenderer once needed; False if OpenGL isn't there
        self.thread = None
        self.models = {}          # key -> LoadedModel (uploaded to the renderer under str(key))
        self.failed = {}          # key -> error message
        self.loading = {}         # key -> the priority it's queued at (see _LoadThread)
        self.preloaded = None     # the area whose actors' models were all queued
        self.pictures = collections.OrderedDict()  # (key, definition key, sampling, frame) -> (QPixmap, bytes)
        self.latest = {}          # (key, definition key, sampling) -> its latest picture's key
        self.pictureBytes = 0
        self.boxes = {}           # (key, definition key) -> (pictureBox, top of the model)
        self.budgetLeft = float('inf')  # drawing time left this step, see Quality.budget (no limit outside animation)
        self.playing = {}         # loop -> what _prefetch needs of it: the animated loops drawn this step
        self.livePictures = {}    # live loop -> (picture key, (QPixmap, bytes)): its latest picture
        self.liveSeen = set()     # live loops drawn since the last step
        self.stats = collections.Counter()  # pictures 'cached', 'drawn', 'late' (latest shown), 'ahead', 'live'
        self.ticks = 0            # animation steps so far (see frame)
        self.beats = 0            # timer beats so far (see _animate)
        self.timer = QtCore.QTimer(self)
        self.timer.setTimerType(Qt.PreciseTimer)  # steady beats (Windows' coarse timers jump 16 ms)
        self.timer.timeout.connect(self._animate)
        self.reset()

    def reset(self):
        """
        Forgets which models the game uses (a game or level was loaded, or the base
        game folders changed). Models already read stay loaded: they're keyed by file.
        """
        self.gamedef = None       # the game the definitions and locations below are for
        self.definitions = None
        self.locations = {}
        self.failed.clear()
        _packNames.clear()
        self.updateTimer()

    def _sync(self):
        """
        Starts over with the game's own definitions and folders when the game changed
        """
        if self.gamedef is not globals.gamedef:
            self.gamedef = globals.gamedef
            self.definitions = None
            self.locations = {}

    def allDefinitions(self):
        """
        {actor ID: SpriteModel} of the game's spritemodels.xml files
        """
        self._sync()
        if self.definitions is None:
            try:
                self.definitions = parseDefinitions(globals.gamedef.recursiveFiles('spritemodels'))
            except Exception as e:
                print('Game models: could not read spritemodels.xml: %s' % e)
                self.definitions = {}
        return self.definitions

    def definitionFor(self, sprite):
        definition = self.allDefinitions().get(sprite.type)
        if definition is None or (definition.optional and definition.optional not in globals.SpriteModelsOptional):
            return None
        return definition.forData(sprite.spritedata)

    def _key(self, definition):
        """
        The loaded model a definition uses, by its archive's location; None if the game
        doesn't have it
        """
        location = self._locate(definition.archive)
        animLocation = self._locate(definition.animArchive) if definition.animArchive else None
        if location is None or (definition.animArchive and animLocation is None):
            return None
        return (location, animLocation) + definition.source()

    def _locate(self, archive):
        """
        Where the game has a model archive (findModel), or None
        """
        gamedef = globals.gamedef
        name = gamedef.ActorModelFileName(archive)
        if name not in self.locations:
            try:
                levelFiles = None
                if gamedef.isDX and getattr(globals, 'Level', None) is not None:
                    try:
                        levelFiles = globals.Level.levelModels()
                    except (AttributeError, ValueError):
                        pass
                self.locations[name] = findModel(gamedef.ActorModelFolders(), name, gamedef.isDX, levelFiles)
            except Exception as e:
                print('Game models: could not look for %s: %s' % (name, e))
                self.locations[name] = None
        return self.locations[name]

    def model(self, sprite, load=True):
        """
        (key, LoadedModel, SpriteModel, [(key, LoadedModel, SpriteModel) of its parts])
        for an actor's game model if it and its parts are loaded and drawable, else None
        (with load, loading them if they can be: done when the actor is drawn, so only
        the models of actors in view are read)
        """
        if load and globals.Area is not self.preloaded:
            self._preload()
        definition = self.definitionFor(sprite)
        if definition is None:
            return None

        pieces = []
        for piece in [definition] + definition.parts:
            key = self._key(piece)
            if key is None or key in self.failed:
                return None
            model = self.models.get(key)
            if model is None and load:
                self._load(key, piece)
            pieces.append((key, model, piece))
        if any(model is None for _, model, _ in pieces):
            return None
        return pieces[0] + (pieces[1:],)

    def _load(self, key, definition, priority=0):
        if self.loading.get(key, priority + 1) <= priority or self._renderer() is None:
            return
        if self.thread is None:
            self.thread = _LoadThread(self)
            self.thread.loaded.connect(self._loaded)
            self.thread.failed.connect(self._failed)
            self.thread.start()
        self.loading[key] = priority
        self.thread.add(priority, (key, key[0], key[1], definition))

    def _preload(self):
        """
        Queues the models of all the area's actors after the ones in view, so they move
        as soon as they're scrolled to
        """
        self.preloaded = globals.Area
        for sprite in getattr(globals.Area, 'sprites', ()):
            definition = self.definitionFor(sprite)
            for piece in [definition] + definition.parts if definition is not None else ():
                key = self._key(piece)
                if key is not None and key not in self.models and key not in self.failed:
                    self._load(key, piece, priority=1)

    def _renderer(self):
        if self.renderer is None:
            self.renderer = dvgl.GLActorRenderer()
            self.renderer.setSamples(quality().samples)
            if not self.renderer.ok:
                print('Game models: OpenGL is not available; actors are drawn with their images')
                self.renderer = False
        return self.renderer or None

    def _loaded(self, key, model):
        self.loading.pop(key, None)
        if model.skinSlots > self.renderer.skinSlots:
            self._failed(key, 'too many bones (%d)' % model.skinSlots)
            return
        self.renderer.upload(str(key), model.meshes, model.textures, {}, model.arrays)
        model.meshes = model.textures = model.arrays = None  # on the GPU now
        self.models[key] = model
        self._refreshSprites(key)

    def _failed(self, key, message):
        self.loading.pop(key, None)
        self.failed[key] = message
        print('Game models: %s: %s' % (os.path.basename(key[0][1] or key[0][0]), message))

    def _refreshSprites(self, key):
        """
        Lays out and redraws the actors using a model that got loaded (its picture can
        reach past their usual image)
        """
        area = getattr(globals, 'Area', None)
        for sprite in getattr(area, 'sprites', ()):
            definition = self.definitionFor(sprite)
            if definition is not None and any(self._key(d) == key for d in [definition] + definition.parts):
                sprite.UpdateRects()
                sprite.update()
        self.updateTimer()

    def frame(self):
        """
        The animation frame shown now (game frames, 60 per second)
        """
        if not _animated():
            return 0.0
        # Counted in steps, not read off the clock: every step shows the next picture even
        # when the timer runs a little early or late (the clock would skip or repeat one)
        return float(self.ticks * quality().step)

    def placement(self, sprite):
        """
        Where an actor's game model is drawn, (left, top, width, height) in level units
        from its tile corner, if its model is loaded (drawing nothing, loading nothing);
        else None
        """
        found = self.model(sprite, load=False)
        if found is None:
            return None
        key, model, definition, parts = found
        left, top, width, height = self._box(key, model, definition, parts)[0]
        return definition.x + left, definition.y + top, width, height

    def _box(self, key, model, definition, parts):
        """
        (pictureBox, top of its model) of a model with its parts over its loop
        """
        cacheKey = (key, definition.key())
        box = self.boxes.get(cacheKey)
        if box is None:
            pieces = [(part, partDef) for _, part, partDef in parts]
            bounds = assemblyBounds(model, pieces, loopPeriod(definition, model, pieces))
            if definition.emerge:
                # Only what's out of the pipe shows
                bounds = bounds[:2] + (max(bounds[2], 0.0),) + bounds[3:]
            box = self.boxes[cacheKey] = pictureBox(definition, bounds), bounds[3]
        return box

    def _now(self, sprite, load=True):
        """
        What an actor's game model shows now, (key, LoadedModel, SpriteModel, parts, loop,
        picture number, frame, sink), or None if it has none to draw (yet). The loop is
        (key, definition key, sampling, its number of pictures, game frames between them,
        live): pictures repeat every loop (or turn, for spinning ones; there and back again
        for ones played forward and back), one per animation step, at most
        Quality.loopPictures. A loop too big for the cache (a giant Bowser's) has fewer
        pictures if half of it fits in half the cache, else it's live: drawn as it plays,
        keeping only its latest picture, so it never pushes the other loops out
        """
        found = self.model(sprite, load)
        if found is None:
            return None
        key, model, definition, parts = found
        settings = quality()
        period = loopPeriod(definition, model, [(part, partDef) for _, part, partDef in parts])
        sample = SUPERSAMPLE_ZOOMED if _zoom() > 1.05 else 1
        count, every, index, live = 1, 0.0, 0, False
        if period and _animated():
            count = max(1, min(settings.loopPictures, round(period / settings.step)))
            width, height = self._pixels(key, model, definition, parts, sample)
            fit = settings.cacheBytes // 2 // (width * height * 4)
            if fit < count:
                if fit * 2 >= count:
                    count = fit
                else:
                    live = True
            every = period / count
            index = int(self.frame() // every) % count
        loop = (key, definition.key(), sample, count, every, live)
        modelTop = self._box(key, model, definition, parts)[1]
        sink = self.sink(definition, modelTop * definition.scale if definition.emerge else 0.0)
        return key, model, definition, parts, loop, index, _loopFrame(definition, loop, index), sink

    def picture(self, sprite):
        """
        (QPixmap, (left, top, width, height) in level units from the actor's tile
        corner, how far it's sunk in its pipe) of an actor's game model now, or None
        to draw its usual image
        """
        now = self._now(sprite)
        if now is None:
            return None
        key, model, definition, parts, loop, index, frame, sink = now
        shown = loop + (frame,)
        if loop[5]:
            # Live: drawn every step, even past the budget (it's how it moves at all)
            self.liveSeen.add(loop)
            held = self.livePictures.get(loop)
            if held is not None and held[0] == shown:
                cached = held[1]
                self.stats['cached'] += 1
            else:
                cached = self._render(key, model, definition, parts, loop, frame, keep=False)
                self.livePictures[loop] = shown, cached
                self.stats['live'] += 1
            sprite.modelShown = shown, sink
            left, top, width, height = self._box(key, model, definition, parts)[0]
            return cached[0], (definition.x + left, definition.y + top, width, height), sink
        cached = self.pictures.get(shown)
        if cached is not None:
            self.pictures.move_to_end(shown)
            self.stats['cached'] += 1
        elif self.budgetLeft <= 0 and self.latest.get(loop) in self.pictures:
            # Out of time this step: this loop's latest picture for now
            shown = self.latest[loop]
            cached = self.pictures[shown]
            self.stats['late'] += 1
        else:
            cached = self._render(key, model, definition, parts, loop, frame)
            self.latest[loop] = shown
            self.stats['drawn'] += 1
        if loop[3] > 1:
            self.playing[loop] = (key, model, definition, parts, index)
        sprite.modelShown = shown, sink  # see _animate

        left, top, width, height = self._box(key, model, definition, parts)[0]
        return cached[0], (definition.x + left, definition.y + top, width, height), sink

    def _pixels(self, key, model, definition, parts, sample):
        """
        The size in pixels of a model's pictures at a sampling
        """
        box = self._box(key, model, definition, parts)[0]
        ppu = globals.TileWidth / 16 * sample
        return max(1, math.ceil(box[2] * ppu)), max(1, math.ceil(box[3] * ppu))

    def _render(self, key, model, definition, parts, loop, frame, keep=True):
        """
        Draws a loop's picture at a frame, into the cache if keep: (QPixmap, bytes)
        """
        box = self._box(key, model, definition, parts)[0]
        width, height = self._pixels(key, model, definition, parts, loop[2])
        matrix, turn = pictureMatrix(definition, box, frame), definition.transform(frame)
        bones = model.skeleton.matrices(frame) if parts and model.skeleton is not None else None
        extra = []
        for partKey, _, partDef in parts:
            place = partMatrix(model, partDef, frame, bones)
            extra.append((str(partKey), matrix * place * partDef.transform(frame), turn * place * partDef.transform(frame)))
        start = time.perf_counter()
        image = self.renderer.render(str(key), matrix, width, height, frame, turn, extra)
        cached = QtGui.QPixmap.fromImage(image), width * height * 4
        self.budgetLeft -= time.perf_counter() - start
        if not keep:
            return cached
        self.pictures[loop + (frame,)] = cached
        self.pictureBytes += cached[1]
        while self.pictureBytes > quality().cacheBytes and len(self.pictures) > 1:
            self.pictureBytes -= self.pictures.popitem(last=False)[1][1]
        return cached

    def _prefetch(self):
        """
        In the time left of an animation step, draws the pictures the loops in view show
        next (taking turns, pushing nothing out of the cache): the loops fill up sooner,
        then play from the cache without drawing anything
        """
        playing, self.playing = self.playing, {}
        if not self.renderer:
            return
        limit = quality().cacheBytes
        ahead = dict.fromkeys(playing, 1)
        while playing and self.budgetLeft > 0:
            for loop in list(playing):
                key, model, definition, parts, index = playing[loop]
                frame = _loopFrame(definition, loop, index + ahead[loop])
                ahead[loop] += 1
                if ahead[loop] > loop[3]:
                    del playing[loop]  # all of it is cached now
                if loop + (frame,) in self.pictures:
                    continue
                width, height = self._pixels(key, model, definition, parts, loop[2])
                if self.pictureBytes + width * height * 4 > limit:
                    playing.pop(loop, None)
                    continue
                self._render(key, model, definition, parts, loop, frame)
                self.stats['ahead'] += 1
                if self.budgetLeft <= 0:
                    break

    def sink(self, definition, height):
        """
        How far (level units) a pipe actor is in its pipe now: its emerge cycle, the
        model going all the way in (height) while hidden
        """
        if len(definition.emerge) != 4 or not _animated():
            return 0.0
        out, goIn, hidden, comeOut = definition.emerge
        t = self.frame() % (out + goIn + hidden + comeOut)
        if t < out:
            return 0.0
        if t < out + goIn:
            return height * (t - out) / goIn
        if t < out + goIn + hidden:
            return height
        return height * (1 - (t - out - goIn - hidden) / comeOut)

    def isAnimated(self, sprite):
        found = self.model(sprite, load=False)
        return found is not None and bool(found[2].emerge or loopPeriod(found[2], found[1], [p[1:] for p in found[3]]))

    def updateTimer(self):
        """
        Runs the animations while models are shown and animated
        """
        if globals.SpriteModelsShown and globals.SpritesShown and _animated():
            # Every game frame: Windows keeps only short intervals steady (see _animate)
            self.timer.setInterval(round(1000 / 60))
            if not self.timer.isActive():
                _fineTimers(True)
                self.timer.start()
        elif self.timer.isActive():
            self.timer.stop()
            _fineTimers(False)
            self.budgetLeft = float('inf')

    def _animate(self):
        """
        Redraws the actors in view whose picture changes this step (found through the
        scene's index, not by going through the level), then draws ahead (_prefetch)
        """
        window = getattr(globals, 'mainWindow', None)
        if window is None or getattr(globals, 'Area', None) is None or not globals.SpriteImagesShown:
            return
        # A step every Quality.step beats of the timer
        self.beats += 1
        if self.beats % quality().step:
            return
        self.ticks += 1
        # Live loops no longer drawn let go of their picture
        self.livePictures = {loop: held for loop, held in self.livePictures.items() if loop in self.liveSeen}
        self.liveSeen = set()
        view = window.view
        visible = view.mapToScene(view.viewport().rect()).boundingRect()
        for item in view.scene().items(visible):
            if hasattr(item, 'spritedata') and hasattr(item, 'ImageObj') and item.isVisible():
                now = self._now(item, load=False)
                if now is not None and getattr(item, 'modelShown', None) != (now[4] + (now[6],), now[7]):
                    item.update()
        # What's left after the actors are painted draws ahead
        self.budgetLeft = quality().budget
        QtCore.QTimer.singleShot(0, self._prefetch)


_instance = None


def get():
    """
    The editor's SpriteModels
    """
    global _instance
    if _instance is None:
        _instance = SpriteModels()
    return _instance


def optionalNames():
    """
    The names of the actors whose models are drawn only if turned on in Preferences
    """
    return sorted({d.optional for d in get().allDefinitions().values() if d.optional})


def reset():
    """
    See SpriteModels.reset (does nothing until models were used)
    """
    if _instance is not None:
        _instance.reset()


def updateTimer():
    """
    See SpriteModels.updateTimer (does nothing until models were used)
    """
    if _instance is not None:
        _instance.updateTimer()


def applyQuality():
    """
    Draws with the quality chosen in Preferences from now on: pictures drawn before are
    dropped (does nothing until models were used)
    """
    if _instance is None:
        return
    if _instance.renderer:
        _instance.renderer.setSamples(quality().samples)
    _instance.pictures.clear()
    _instance.latest.clear()
    _instance.playing.clear()
    _instance.livePictures.clear()
    _instance.pictureBytes = 0
    _instance.updateTimer()


def _zoom():
    """
    The editor view's zoom (1 at 100%)
    """
    view = getattr(getattr(globals, 'mainWindow', None), 'view', None)
    return view.transform().m11() if view is not None else 1.0


def spriteRect(sprite):
    """
    Where an actor's game model is drawn, in the actor item's coordinates, or None if
    it's drawn with its usual image (or its model isn't loaded yet: it loads when drawn)
    """
    if not (globals.SpriteModelsShown and globals.SpriteImagesShown):
        return None
    found = get().placement(sprite)
    if found is None:
        return None
    left, top, width, height = found
    scale = globals.TileWidth / 16
    return QtCore.QRectF((left - sprite.ImageObj.xOffset) * scale, (top - sprite.ImageObj.yOffset) * scale,
                         width * scale, height * scale)


def _hideImageParts(sprite, hide):
    """
    Leaves out the images of an actor's usual image drawn as auxiliary images (the Boo,
    the Bulber) while its game model is drawn. They're told not to paint rather than
    hidden: the actor turns its auxiliary items visible again each time it paints.
    """
    for aux in getattr(sprite.ImageObj, 'aux', ()):
        if isinstance(aux, SLib.AuxiliaryImage) and aux.hiddenByModel != hide:
            aux.hiddenByModel = hide
            aux.update()


def paintSprite(sprite, painter):
    """
    Draws an actor's game model; False (drawing nothing) if it has none to draw
    """
    found = get().picture(sprite) if globals.SpriteModelsShown and globals.SpriteImagesShown else None
    if found is None:
        _hideImageParts(sprite, False)
        return False
    pixmap, (left, top, width, height), sink = found
    _hideImageParts(sprite, True)
    scale = globals.TileWidth / 16
    target = QtCore.QRectF((left - sprite.ImageObj.xOffset) * scale, (top - sprite.ImageObj.yOffset) * scale,
                           width * scale, height * scale)
    painter.save()
    definition = get().definitionFor(sprite)
    if definition is not None and definition.emerge:
        # Cut at the pipe's mouth, on the side the model comes out of, and moved into
        # the pipe as far as it's in (pipe actors are upright, upside down or sideways)
        turn = math.radians(definition.rotZ)
        upX, upY = round(-math.sin(turn)), round(-math.cos(turn))
        mouthX = (definition.x - sprite.ImageObj.xOffset) * scale
        mouthY = (definition.y - sprite.ImageObj.yOffset) * scale
        out = QtCore.QRectF(target)
        if upY < 0:
            out.setBottom(mouthY)
        elif upY > 0:
            out.setTop(mouthY)
        elif upX < 0:
            out.setRight(mouthX)
        else:
            out.setLeft(mouthX)
        painter.setClipRect(out, Qt.IntersectClip)
        target.translate(-upX * sink * scale, -upY * sink * scale)
    painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
    painter.drawPixmap(target, pixmap, QtCore.QRectF(pixmap.rect()))
    painter.restore()
    return True
