#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Yaz0moto Level Editor
# This file is part of Yaz0moto, a fork of Pyamoto.

# See LICENSE.txt for more information.

"""
Icons for actors (sprites), for the Add Actors palette and the parts bar. For each actor:
  1. its own image from the sprite images (the one drawn in the level), if it has one;
  2. otherwise a PNG named after the actor's ID in an "icons" folder of the active patch:
     patches/<patch name>/icons/<actor id>.png (e.g. icons/45.png);
  3. otherwise yaz0data/sprites/no-image-sprite.png (Bowser) with the actor's name under it.

In the level, an actor can also have an icon for one setting of it: <actor id>-<raw
data>.png (or <actor id>_<raw data>.png), the raw data as Info... shows it, e.g.
icons/59_0000-0000-0000-1000-0005-0000.png. When both the ID and the raw data match, it's
drawn instead of the actor's sprite image (or instead of <actor id>.png, for an actor with
no sprite image). <actor id>.png alone only replaces the ID box of actors with no image.

Icons can also be named Y0MI_XXXXXX.png or Y0MI_XXXXXX_<raw data>.png (YOMI_ works too), with
XXXXXX six hex digits holding these bits (big endian): WWWWHHHH ABCDEEEE EEEEEEEE
  WWWW, HHHH   the size in tiles the image is stretched to, minus 1 (0 = 1 tile ... F = 16)
  A            drawn upwards from the actor's tile (otherwise downwards)
  B            drawn to the right of the actor's tile (otherwise to its left)
  C            centred vertically on the actor's tile (A is ignored)
  D            centred horizontally on the actor's tile (B is ignored)
  EEEEEEEEEEEE the actor ID
They work like the names above (with raw data: only for that setting of the actor, and
before an icon for just the ID); a name not starting with Y0MI_ is read as above. A 0 digit
in their raw data matches any digit: the icon with the most other digits matching wins.

Rendering loads images, so call these outside paint events (the grids queue them).
"""

import os
import re

from PyQt5 import QtCore, QtGui
Qt = QtCore.Qt

from . import globals
from . import spritelib as SLib
from .yaz0 import writeFile

_cache = {}  # (type, size) -> QPixmap

# The picture for actors with no icon (shown with the actor's name under it)
NO_IMAGE = ('yaz0data', 'sprites', 'no-image-sprite.png')
_noImage = None


def spriteName(type_id):
    if isinstance(type_id, str):
        sdef = globals.CustomSpriteDefinitions.get(type_id)
        return sdef.name if sdef is not None else type_id
    sprites = getattr(globals, 'Sprites', None)
    if sprites is not None and 0 <= type_id < len(sprites) and sprites[type_id] is not None:
        return sprites[type_id].name
    return 'Actor %s' % type_id


def iconFolders():
    """Where to look for "<id>.png" icons: patches/<patch>/icons, most specific patch first."""
    gamedef = getattr(globals, 'gamedef', None)
    patches = gamedef.patchFolders() if hasattr(gamedef, 'patchFolders') else []
    return [os.path.join(folder, 'icons') for folder in patches]


def _spriteImage(type_id, size):
    """The actor's own sprite image, fitted into size x size, or None if it only has a box."""
    from .widgets import _SpriteTypeProxy

    try:
        img_class = globals.gamedef.getImageClasses().get(type_id)
    except Exception:
        return None
    if img_class is None:
        return None

    proxy = _SpriteTypeProxy(type_id)
    try:
        img_class.loadImages()
        image_obj = img_class(proxy)
        image_obj.dataChanged()

        # Liquids and fog fill their zone: a square of it, its crest on top
        fill = getattr(image_obj, 'mid', None)
        if isinstance(fill, QtGui.QPixmap) and not fill.isNull():
            return _zoneFill(getattr(image_obj, 'crest', None), fill, size)

        # Images paint from (0, 0) of the sprite item (its offset is part of the item's position).
        # Some actors are drawn by auxiliary images beside the item instead (Bulber, Boo),
        # some beside their box (King Bill)
        scale = globals.TileWidth / 16
        pictures = [aux for aux in image_obj.aux
                    if isinstance(aux, SLib.AuxiliaryImage) and isinstance(aux.image, QtGui.QPixmap)]
        if image_obj.spritebox.shown:
            if not pictures:
                return None
            rect = QtCore.QRectF()
        else:
            rect = QtCore.QRectF(0, 0, image_obj.width * scale, image_obj.height * scale)
        for aux in pictures:
            rect = rect.united(QtCore.QRectF(aux.pos(), QtCore.QSizeF(aux.image.size())))
        if rect.width() <= 0 or rect.height() <= 0:
            return None

        # Paint at full size, then scale down smoothly
        full = max(rect.width(), rect.height())
        canvas = QtGui.QImage(int(full) + 2, int(full) + 2, QtGui.QImage.Format_ARGB32_Premultiplied)
        canvas.fill(Qt.transparent)
        painter = QtGui.QPainter(canvas)
        painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
        painter.translate((full - rect.width()) / 2 - rect.x() + 1, (full - rect.height()) / 2 - rect.y() + 1)
        if not image_obj.spritebox.shown:
            image_obj.paint(painter)
        for aux in pictures:
            painter.setOpacity(aux.alpha)
            painter.drawPixmap(aux.pos(), aux.image)
        painter.end()

        if _isBlank(canvas):
            return None
        return QtGui.QPixmap.fromImage(canvas.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    except Exception:
        return None
    finally:
        for aux in proxy.aux[:]:
            try:
                aux.setParentItem(None)
            except Exception:
                pass
        proxy.aux.clear()


def _zoneFill(crest, fill, size):
    """A size x size icon of a liquid or fog: its crest image over its tiled fill."""
    canvas = QtGui.QImage(size, size, QtGui.QImage.Format_ARGB32_Premultiplied)
    canvas.fill(Qt.transparent)
    painter = QtGui.QPainter(canvas)
    top = 0
    if isinstance(crest, QtGui.QPixmap) and not crest.isNull():
        top = min(crest.height(), size // 2)
        painter.drawTiledPixmap(QtCore.QRectF(0, 0, size, top), crest)
    painter.drawTiledPixmap(QtCore.QRectF(0, top, size, size - top), fill)
    painter.end()
    return QtGui.QPixmap.fromImage(canvas)


def _isBlank(image):
    """True if nothing visible was painted (a few sample points are checked)."""
    w, h = image.width(), image.height()
    for i in range(1, 16):
        for j in range(1, 16):
            if QtGui.qAlpha(image.pixel(w * i // 16, h * j // 16)) > 16:
                return False
    return True


# "<id>-<raw data>": the raw data as groups of 4 hex digits, joined by - or _ (or not at all)
_RAW_NAME = re.compile(r'(?P<id>.+?)[-_](?P<raw>[0-9A-Fa-f]{4}(?:[-_]?[0-9A-Fa-f]{4})+)')
# "Y0MI_<layout and ID>[_<raw data>]", see the module notes
_Y0MI_NAME = re.compile(r'Y[0O]MI_(?P<code>[0-9A-F]{6})(?:[-_](?P<raw>[0-9A-F]{4}(?:[-_]?[0-9A-F]{4})+))?',
                        re.IGNORECASE)
# (folders, [(folder's {id: path}, folder's {(id, raw data): path})]), most specific patch first.
# The ids are strings; Y0MI_ icons are under the actor's int ID, with their layout:
# path is then (path, (columns, rows, (up, right, centreV, centreH))).
_index = None
# The Y0MI_ icons with raw data, as they can't be looked up by it (see _y0miMatch):
# (actor ID, raw data size) -> [(mask of the non-zero digits, raw data, (path, layout))], best first
_wild = {}
_matches = {}  # (actor ID, raw data) -> what _y0miMatch found


def _y0miLayout(code):
    """(actor ID, (columns, rows, (up, right, centreV, centreH))) from a Y0MI_ name's 6 hex digits."""
    value = int(code, 16)
    cols = (value >> 20 & 0xF) + 1
    rows = (value >> 16 & 0xF) + 1
    flags = value >> 12 & 0xF
    anchor = (bool(flags & 8), bool(flags & 4), bool(flags & 2), bool(flags & 1))
    return value & 0xFFF, (cols, rows, anchor)


def fitsY0MI(type_id):
    """True if a Y0MI_ name can hold this actor's ID: 12 bits, so no custom actors."""
    return isinstance(type_id, int) and 0 <= type_id <= 0xFFF


def rawDataName(data):
    """Sprite data as it's written in an icon's file name: 0000-0000-0000-0000-0000-0000."""
    data = bytes(data)
    return '-'.join(data[i:i + 2].hex().upper() for i in range(0, len(data), 2))


def y0miName(type_id, cols, rows, anchor, data=None):
    """The Y0MI_ file name of an icon (see _y0miLayout), for this raw data if it's given."""
    up, right, centreV, centreH = anchor
    flags = up << 3 | right << 2 | centreV << 1 | centreH
    name = 'Y0MI_%X%X%X%03X' % (cols - 1, rows - 1, flags, type_id)
    return name + ('_' + rawDataName(data) if data is not None else '') + '.png'


def saveY0MI(patch, source, type_id, cols, rows, anchor, data=None):
    """
    Copies the PNG source to the patch's icons folder as a Y0MI_ icon and returns its path.
    The size and placement are part of the name, so overwriting an icon can change its
    name: the folder's other Y0MI_ icons for this actor and raw data are removed.
    """
    with open(source, 'rb') as file:
        png = file.read()

    folder = os.path.join(patch, 'icons')
    os.makedirs(folder, exist_ok=True)
    path = os.path.join(folder, y0miName(type_id, cols, rows, anchor, data))
    writeFile(path, png)
    clearCache()

    data = bytes(data) if data is not None else None
    for name in os.listdir(folder):
        stem, ext = os.path.splitext(name)
        match = _Y0MI_NAME.fullmatch(stem)
        if match is None or ext.lower() != '.png' or _y0miLayout(match.group('code'))[0] != type_id:
            continue
        raw = match.group('raw')
        other = os.path.join(folder, name)
        # samefile: the same name in another case is this very file on Windows
        if (bytes.fromhex(re.sub(r'[-_]', '', raw)) if raw else None) == data and not os.path.samefile(other, path):
            os.remove(other)
    return path


def _iconIndex():
    """The PNGs in the icon folders (read again when the active patch changes)."""
    global _index, _wild
    folders = iconFolders()
    if _index is None or _index[0] != folders:
        _index = (folders, [])
        _matches.clear()
        found = {}
        for rank, folder in enumerate(folders):
            try:
                names = os.listdir(folder)
            except OSError:
                continue
            plain, exact = {}, {}
            for name in names:
                stem, ext = os.path.splitext(name)
                if ext.lower() != '.png':
                    continue
                path = os.path.join(folder, name)
                match = _Y0MI_NAME.fullmatch(stem)
                if match:
                    type_id, layout = _y0miLayout(match.group('code'))
                    if match.group('raw'):
                        raw = re.sub(r'[-_]', '', match.group('raw')).upper()
                        found.setdefault((type_id, len(raw) // 2), []).append(
                            (raw.count('0') - len(raw), rank, raw, name, (path, layout)))
                    else:
                        plain[type_id] = (path, layout)
                    continue
                plain[stem] = path
                match = _RAW_NAME.fullmatch(stem)
                if match:
                    raw = re.sub(r'[-_]', '', match.group('raw'))
                    exact[(match.group('id'), bytes.fromhex(raw))] = path
            _index[1].append((plain, exact))

        # Most non-zero digits first, then the most specific patch
        _wild = {key: [(int(re.sub('[^0]', 'F', raw), 16), int(raw, 16), entry)
                       for _, _, raw, _, entry in sorted(icons, key=lambda icon: icon[:4])]
                 for key, icons in found.items()}
    return _index[1]


def _y0miMatch(type_id, data):
    """
    (entry, exact) for the Y0MI_ icon with raw data that suits this data best, or (None, False).
    The 0 digits in an icon's raw data match anything; the other digits must be the same. The
    actor's icons are sorted, so the first that matches has the most digits matching. It's kept
    until the icons change, as the level asks for it every time an actor changes.
    """
    key = (type_id, data)
    if key not in _matches:
        value = int.from_bytes(data, 'big')
        _matches[key] = (None, False)
        for mask, raw, entry in _wild.get((type_id, len(data)), ()):
            if value & mask == raw:
                _matches[key] = (entry, raw == value)
                break
    return _matches[key]


def _iconEntry(type_id, data=None, exactOnly=False):
    """
    (path, Y0MI_ layout or None) of the patch icon for an actor: one for this raw data if
    there's one (in any patch; the same data first, Y0MI_ names first, then the Y0MI_ name
    matching it best), otherwise (unless exactOnly) the one named after its ID, Y0MI_ names
    first. (None, None) if there isn't one.
    """
    keys = [str(type_id)]
    if isinstance(type_id, int):
        keys.insert(0, type_id)  # the Y0MI_ icons

    def found(entry):
        return entry if isinstance(entry, tuple) else (entry, None)

    index = _iconIndex()
    if data is not None:
        data = bytes(data)
        best, same = _y0miMatch(type_id, data)
        if same:
            return best
        for plain, exact in index:
            if (str(type_id), data) in exact:
                return found(exact[(str(type_id), data)])
        if best is not None:
            return best
    if not exactOnly:
        for plain, exact in index:
            for key in keys:
                if key in plain:
                    return found(plain[key])
    return None, None


def iconPath(type_id, data=None, exactOnly=False):
    """The patch icon file for an actor (see _iconEntry), or None if there isn't one."""
    return _iconEntry(type_id, data, exactOnly)[0]


def _pngIcon(type_id, size, data=None):
    path = iconPath(type_id, data)
    if path is not None:
        pix = QtGui.QPixmap(path)
        if not pix.isNull():
            return pix.scaled(size, size, Qt.KeepAspectRatio, Qt.SmoothTransformation)
    return None


def noImagePicture():
    """yaz0data/sprites/no-image-sprite.png, loaded once (None if it's missing)."""
    global _noImage
    if _noImage is None:
        image = QtGui.QImage(os.path.join(globals.miyamoto_path, *NO_IMAGE))
        _noImage = image if not image.isNull() else False
    return _noImage or None


def bowserIcon(size, name=None):
    """The no-image picture (Bowser), with a name under it if one is given."""
    canvas = QtGui.QImage(size, size, QtGui.QImage.Format_ARGB32_Premultiplied)
    canvas.fill(Qt.transparent)
    painter = QtGui.QPainter(canvas)
    painter.setRenderHint(QtGui.QPainter.Antialiasing)
    painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
    painter.setRenderHint(QtGui.QPainter.TextAntialiasing)

    face = size * (0.66 if name else 0.94)
    target = QtCore.QRectF((size - face) / 2, size * 0.02, face, face)
    picture = noImagePicture()
    if picture is not None:
        scaled = picture.scaled(int(face), int(face), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        painter.drawImage(QtCore.QPointF(target.x() + (face - scaled.width()) / 2,
                                         target.y() + (face - scaled.height()) / 2), scaled)
    else:
        painter.setBrush(QtGui.QColor('#8E8E96'))
        painter.setPen(Qt.NoPen)
        painter.drawEllipse(target)

    if name:
        font = QtGui.QFont()
        font.setPixelSize(max(8, int(size * 0.15)))
        painter.setFont(font)
        painter.setPen(QtGui.QGuiApplication.palette().color(QtGui.QPalette.Text))
        text_rect = QtCore.QRectF(1, target.bottom() + 1, size - 2, size - target.bottom() - 1)
        elided = QtGui.QFontMetrics(font).elidedText(name, Qt.ElideRight, int(text_rect.width()))
        painter.drawText(text_rect, Qt.AlignHCenter | Qt.AlignTop, elided)

    painter.end()
    return QtGui.QPixmap.fromImage(canvas)


def spriteIcon(type_id, size=48):
    """The icon for an actor (see the module notes for where it comes from)."""
    key = (type_id, size)
    if key not in _cache:
        pix = None
        if isinstance(type_id, int):
            pix = _spriteImage(type_id, size)
        pix = pix or _pngIcon(type_id, size)
        _cache[key] = pix or bowserIcon(size, spriteName(type_id))
    return _cache[key]


_levelCache = {}  # (icon path, size, tiled) -> QPixmap or None
_spanCache = {}  # icon path -> (columns, rows)
BIG_ICON = 900  # level icons with a side over this many pixels cover twice the tiles each way


def tileSpan(width, height):
    """
    How many tiles an icon width x height pixels covers: N x 1 (or 1 x N) when one side is
    exactly N times the other, otherwise (a square, or not an exact multiple) 1 x 1. A big
    image (either side over BIG_ICON pixels) covers twice that each way: 2 x 2, 2N x 2, ...
    """
    if width <= 0 or height <= 0:
        return (1, 1)
    if width > height and width % height == 0:
        span = (width // height, 1)
    elif height > width and height % width == 0:
        span = (1, height // width)
    else:
        span = (1, 1)
    if max(width, height) > BIG_ICON:
        span = (span[0] * 2, span[1] * 2)
    return span


def levelIconLayout(type_id, data=None, exactOnly=False):
    """
    (columns, rows, anchor): the tiles the level icon covers, and for a Y0MI_ icon how it's
    placed around the actor's tile, (up, right, centreV, centreH); anchor is None for other
    icons, which cover tiles from the PNG's own size (see tileSpan), up from the actor's tile.
    """
    path, layout = _iconEntry(type_id, data, exactOnly)
    if layout is not None:
        return layout
    if path is None:
        return (1, 1, None)
    if path not in _spanCache:
        size = QtGui.QImageReader(path).size()
        _spanCache[path] = tileSpan(size.width(), size.height())
    return _spanCache[path] + (None,)


def levelIconSpan(type_id, data=None, exactOnly=False):
    """The tiles (columns, rows) the level icon covers (see levelIconLayout)."""
    return levelIconLayout(type_id, data, exactOnly)[:2]


def levelIcon(type_id, size, data=None, exactOnly=False, tiled=False):
    """
    The patch's icon for an actor drawn in the level ("<id>-<raw data>.png" for this data,
    or, unless exactOnly, "<id>.png"), or None if there isn't one (the box or sprite image
    stays then, rather than the Bowser picture). size is per tile when tiled (the icon then
    fits the tiles levelIconLayout gives; a Y0MI_ icon is stretched to fill them), otherwise
    the whole icon fits size x size.
    """
    path, layout = _iconEntry(type_id, data, exactOnly)
    if path is None:
        return None
    key = (path, size, tiled)
    if key not in _levelCache:
        pix = QtGui.QPixmap(path)
        if pix.isNull():
            _levelCache[key] = None
        else:
            cols, rows, _ = levelIconLayout(type_id, data, exactOnly) if tiled else (1, 1, None)
            mode = Qt.IgnoreAspectRatio if tiled and layout is not None else Qt.KeepAspectRatio
            _levelCache[key] = pix.scaled(size * cols, size * rows, mode, Qt.SmoothTransformation)
    return _levelCache[key]


def isCached(type_id, size=48):
    return (type_id, size) in _cache


def clearCache():
    global _index
    _cache.clear()
    _levelCache.clear()
    _spanCache.clear()
    _index = None
