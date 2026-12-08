#!/usr/bin/env python3
# -*- coding: utf-8 -*-

# Pyamoto Level Editor
# Copyright (C) 2009-2026 Pyamoto contributors
# This file is part of Pyamoto.

# See LICENSE.txt for more information.


################################################################
################################################################

############ Imports ############

import base64
from math import copysign
import os
import random

from PyQt5 import QtCore, QtGui, QtWidgets
Qt = QtCore.Qt

if not hasattr(QtWidgets.QGraphicsItem, 'ItemSendsGeometryChanges'):
    # enables itemChange being called on QGraphicsItem
    QtWidgets.QGraphicsItem.ItemSendsGeometryChanges = QtWidgets.QGraphicsItem.GraphicsItemFlag(0x800)

from . import globals
from . import spritelib as SLib
from . import spritemodels
from .bytes import to_bytes
#from sprites import SpriteImage_LiquidOrFog
from .tileset import RenderObject
from .ui import GetIcon
from .verifications import SetDirty

#################################


class LevelEditorItem(QtWidgets.QGraphicsItem):
    """
    Class for any type of item that can show up in the level editor control
    """
    positionChanged = None  # Callback: positionChanged(LevelEditorItem obj, int oldx, int oldy, int x, int y)
    autoPosChange = False
    objx, objy = 0, 0

    def __init__(self):
        """
        Generic constructor for level editor items
        """
        super().__init__()
        self.setFlag(self.ItemSendsGeometryChanges, True)

    def __lt__(self, other):
        return (self.objx, self.objy) < (other.objx, other.objy)

    def itemChange(self, change, value):
        """
        Makes sure positions don't go out of bounds and updates them as necessary
        """

        if change == QtWidgets.QGraphicsItem.ItemPositionChange:
            if self.scene() is None:
                return value

            tileWidthMult = globals.TileWidth / 16

            # Snap to 1x1
            newpos = value
            newpos.setX(int((newpos.x() + tileWidthMult / 2) / tileWidthMult) * tileWidthMult)
            newpos.setY(int((newpos.y() + tileWidthMult / 2) / tileWidthMult) * tileWidthMult)

            # Snap even further if Alt isn't held
            if not (globals.OverrideSnapping or QtWidgets.QApplication.keyboardModifiers() == Qt.AltModifier or self.autoPosChange or hasattr(self, 'dragging') and self.dragging):
                objectsSelected = any([isinstance(thing, ObjectItem) for thing in globals.mainWindow.CurrentSelection])
                if not objectsSelected and self.isSelected() and len(globals.mainWindow.CurrentSelection) > 1:
                    # Move in sync by snapping to block halves (8x8)
                    old_x, old_y = self.objx * tileWidthMult, self.objy * tileWidthMult
                    new_x, new_y = newpos.x(), newpos.y()
                    delta_x, delta_y = new_x - old_x, new_y - old_y
                    newpos.setX(old_x + int(copysign((abs(delta_x) + globals.TileWidth / 4) / (globals.TileWidth // 2), delta_x)) * (globals.TileWidth // 2))
                    newpos.setY(old_y + int(copysign((abs(delta_y) + globals.TileWidth / 4) / (globals.TileWidth // 2), delta_y)) * (globals.TileWidth // 2))
                elif objectsSelected and self.isSelected():
                    # Objects are selected, too; move in sync by snapping to whole blocks (16x16)
                    old_x, old_y = self.objx * tileWidthMult, self.objy * tileWidthMult
                    new_x, new_y = newpos.x(), newpos.y()
                    delta_x, delta_y = new_x - old_x, new_y - old_y
                    newpos.setX(old_x + int(copysign((abs(delta_x) + (globals.TileWidth // 2)) / globals.TileWidth, delta_x)) * globals.TileWidth)
                    newpos.setY(old_y + int(copysign((abs(delta_y) + (globals.TileWidth // 2)) / globals.TileWidth, delta_y)) * globals.TileWidth)
                else:
                    # Snap to 8x8
                    newpos.setX(int(int((newpos.x() + globals.TileWidth / 4) / (globals.TileWidth // 2)) * (globals.TileWidth // 2)))
                    newpos.setY(int(int((newpos.y() + globals.TileWidth / 4) / (globals.TileWidth // 2)) * (globals.TileWidth // 2)))

            x = newpos.x()
            y = newpos.y()

            # don't let it get out of the boundaries
            if x < 0: newpos.setX(0)
            if x > 1023 * globals.TileWidth: newpos.setX(1023 * globals.TileWidth)
            if y < 0: newpos.setY(0)
            if y > 511 * globals.TileWidth: newpos.setY(511 * globals.TileWidth)

            # update the data
            x = int(newpos.x() / tileWidthMult)
            y = int(newpos.y() / tileWidthMult)
            if x != self.objx or y != self.objy:
                if self.scene() is not None:
                    self.scene().update(self.sceneBoundingRect())

                if hasattr(self, 'LevelRect'):
                    self.LevelRect.moveTo(x / 16, y / 16)

                oldx = self.objx
                oldy = self.objy
                self.objx = x
                self.objy = y
                if self.positionChanged is not None:
                    self.positionChanged(self, oldx, oldy, x, y)

                SetDirty()

            return newpos

        return QtWidgets.QGraphicsItem.itemChange(self, change, value)

    def getFullRect(self):
        """
        Basic implementation that returns self.BoundingRect
        """
        return self.BoundingRect.translated(self.pos())

    def UpdateListItem(self, updateTooltipPreview=False):
        """
        Updates the list item
        """
        if not hasattr(self, 'listitem'): return
        if self.listitem is None: return

        if updateTooltipPreview:
            # It's just like Qt to make this overly complicated. XP
            img = self.renderInLevelIcon()
            byteArray = QtCore.QByteArray()
            buf = QtCore.QBuffer(byteArray)
            img.save(buf, 'PNG')
            byteObj = bytes(byteArray)
            b64 = base64.b64encode(byteObj).decode('utf-8')

            self.listitem.setToolTip('<img src="data:image/png;base64,' + b64 + '" />')

        self.listitem.setText(self.ListString())

    def renderInLevelIcon(self):
        """
        Renders an icon of this item as it appears in the level
        """
        # Constants:
        # Maximum size of the preview (it will be shrunk if it exceeds this)
        maxSize = QtCore.QSize(256, 256)
        # Percentage of the size to use for margins
        marginPct = 0.75
        # Maximum margin (24 = 1 block)
        maxMargin = 96

        # Get the full bounding rectangle
        br = self.getFullRect()

        # Expand the rect to add extra margins around the edges
        marginX = br.width() * marginPct
        marginY = br.height() * marginPct
        marginX = min(marginX, maxMargin)
        marginY = min(marginY, maxMargin)
        br.setX(br.x() - marginX)
        br.setY(br.y() - marginY)
        br.setWidth(br.width() + marginX)
        br.setHeight(br.height() + marginY)

        # Take the screenshot
        ScreenshotImage = QtGui.QImage(max(1, int(br.width())), max(1, int(br.height())), QtGui.QImage.Format_ARGB32)
        ScreenshotImage.fill(Qt.transparent)

        RenderPainter = QtGui.QPainter(ScreenshotImage)
        globals.mainWindow.scene.render(
            RenderPainter,
            QtCore.QRectF(0, 0, br.width(), br.height()),
            br,
        )
        RenderPainter.end()

        # Shrink it if it's too big
        final = ScreenshotImage
        if ScreenshotImage.width() > maxSize.width() or ScreenshotImage.height() > maxSize.height():
            final = ScreenshotImage.scaled(
                maxSize,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )

        return final

    def boundingRect(self):
        """
        Required for Qt
        """
        return self.BoundingRect


class ObjectItem(LevelEditorItem):
    """
    Level editor item that represents an ingame object
    """

    def __init__(self, tileset, type, layer, x, y, width, height, z, data=0):
        """
        Creates an object with specific data
        """
        super().__init__()

        # Specify the data value for each Item-containing block
        items = {16: 1, 17: 2, 18: 3, 19: 4, 20: 5, 21: 6, 22: 7, 23: 8,
                 24: 9, 25: 10, 26: 11, 27: 12, 28: data, 29: 14, 30: 15,
                 31: 16, 32: 17, 33: 18, 34: 19, 35: 20, 36: 21, 37: 22, 38: 23, 39: 24}

        self.tileset = tileset
        self.type = type
        self.original_type = type
        self.objx = x
        self.objy = y
        self.layer = layer
        self.width = width
        self.height = height

        if self.tileset == 0 and self.type in items:
            # Set the data value for
            # each Item-containing block.
            self.data = items[self.type]

            # Transform Item-containing blocks into
            # ? blocks with specific data values.

            # Technically, we don't even need to do this
            # but this is how Nintendo did it, so... ¯\_(ツ)_/¯
            self.type = 28

            # Nintendo didn't use value 0 for ?
            # blocks even though it's fully functional.
            # Let's use value 13, like them.
            if self.data == 0: self.data = 13

        else:
            # In NSMBU, you can transform *any* object
            # from *any* tileset into a brick/?/stone/etc.
            # block by changing its data value.
            # (from 0 to something else)

            # This was discovered by flzmx
            # and AboodXD by an accident.

            # The tiles' properties can also effect
            # what the object will turn into
            # when its data value is not 0.

            # Let's hardcode the object's data value to 0
            # to prevent funny stuff from happening ingame.
            if data > 0: SetDirty()
            self.data = 0

        self.objdata = None

        self.setFlag(self.ItemIsMovable, not globals.ObjectsFrozen)
        self.setFlag(self.ItemIsSelectable, not globals.ObjectsFrozen)
        self.UpdateRects()

        self.TLGrabbed = self.TRGrabbed = self.BLGrabbed = self.BRGrabbed = False
        self.MTGrabbed = self.MLGrabbed = self.MBGrabbed = self.MRGrabbed = False

        self.dragging = False
        self.dragstartx = -1
        self.dragstarty = -1
        self.objsDragging = {}

        globals.DirtyOverride += 1
        self.setPos(x * globals.TileWidth, y * globals.TileWidth)
        globals.DirtyOverride -= 1

        self.setZValue(z)
        self.UpdateTooltip()

        if layer == 0:
            self.setVisible(globals.Layer0Shown)
        elif layer == 1:
            self.setVisible(globals.Layer1Shown)
        elif layer == 2:
            self.setVisible(globals.Layer2Shown)

        self.setCacheMode(QtWidgets.QGraphicsItem.DeviceCoordinateCache)

        self.updateObjCache()
        self.UpdateTooltip()


    def SetType(self, tileset, type):
        """
        Sets the type of the object
        """
        self.tileset = tileset
        self.type = type
        self.updateObjCache()
        self.update()

        self.UpdateTooltip()

    def UpdateTooltip(self):
        """
        Updates the tooltip
        """
        self.setToolTip(
            '<b>Tileset [tileset], object [obj]:</b><br>[width]x[height] on layer [layer]'.replace('[tileset]', str(self.tileset + 1)).replace('[obj]', str(self.type)).replace('[width]', str(self.width)).replace('[height]', str(self.height)).replace('[layer]', str(self.layer)))

    def updateObjCache(self):
        """
        Updates the rendered object data
        """
        self.objdata = RenderObject(self.tileset, self.type, self.width, self.height)
        self.randomise()
        self.update()
 
    def randomise(self, startx=0, starty=0, width=None, height=None):
        """
        Randomises (a part of) the self.objdata according to the loaded tileset
        info
        """
        # TODO: Make this work even on the edges of the object. This requires a
        # function that returns the tile on the block next to the current tile
        # on a specified layer. Maybe something for the Area class?

        if globals.ObjectDefinitions is None \
           or globals.ObjectDefinitions[self.tileset] is None \
           or globals.ObjectDefinitions[self.tileset][self.type] is None \
           or globals.ObjectDefinitions[self.tileset][self.type].rows is None \
           or globals.ObjectDefinitions[self.tileset][self.type].rows[0] is None \
           or globals.ObjectDefinitions[self.tileset][self.type].rows[0][0] is None \
           or len(globals.ObjectDefinitions[self.tileset][self.type].rows[0][0]) == 1:
            # no randomisation info -> exit
            return

        obj = globals.ObjectDefinitions[self.tileset][self.type]
        if (obj.width, obj.height) != (1, 1) or obj.randByte & 0xF < 2:
            # cannot randomise -> exit
            return

        if width is None:
            width = self.width

        if height is None:
            height = self.height

        direction = obj.randByte >> 4
        randLen = obj.randByte & 0xF

        tile = obj.rows[0][0][1] & 0xFF

        tiles = []
        for z in range(randLen):
            tiles.append(tile + z)

        # randomise every tile in this thing
        for y in range(starty, starty + height):
            for x in range(startx, startx + width):
                # should we randomise this tile?
                tiles_ = tiles[:]

                # Take direction into account - chosen tile must be different from
                # the tile to the left/right/top/bottom. Using try/except here
                # so the value has to be looked up only once.

                # direction is 2 bits:
                # highest := vertical direction; lowest := horizontal direction
                if direction & 0b01:
                    # only look at the left neighbour, since we will generate the
                    # right neighbour later
                    try:
                        tiles_.remove(self.objdata[y][x-1] & 0xFF)
                    except:
                        pass

                if direction & 0b10:
                    # only look at the above neighbour, since we will generate the
                    # neighbour below later
                    try:
                        tiles_.remove(self.objdata[y-1][x] & 0xFF)
                    except:
                        pass

                # if we removed all options, just use the original tiles
                if len(tiles_) == 0:
                    tiles_ = tiles

                choice = (self.tileset << 8) | random.choice(tiles_)
                self.objdata[y][x] = choice

    def updateObjCacheWH(self, width, height):
        """
        Updates the rendered object data with custom width and height
        """
        # if we don't have to randomise, simply rerender everything
        if globals.ObjectDefinitions is None \
           or globals.ObjectDefinitions[self.tileset] is None \
           or globals.ObjectDefinitions[self.tileset][self.type] is None \
           or globals.ObjectDefinitions[self.tileset][self.type].rows is None \
           or globals.ObjectDefinitions[self.tileset][self.type].rows[0] is None \
           or globals.ObjectDefinitions[self.tileset][self.type].rows[0][0] is None \
           or len(globals.ObjectDefinitions[self.tileset][self.type].rows[0][0]) == 1:
            # no randomisation info -> exit
            save = (self.width, self.height)
            self.width, self.height = width, height
            self.updateObjCache()
            self.width, self.height = save
            return

        obj = globals.ObjectDefinitions[self.tileset][self.type]
        if (obj.width, obj.height) != (1, 1) or obj.randByte & 0xF < 2:
            # cannot randomise -> exit
            save = (self.width, self.height)
            self.width, self.height = width, height
            self.updateObjCache()
            self.width, self.height = save
            return

        self.objdata = self.objdata[:self.height]
        for y in range(len(self.objdata)):
            self.objdata[y] = self.objdata[y][:self.width]

        self.height = len(self.objdata)
        self.width = 0 if self.height == 0 else len(self.objdata[0])

        if width == self.width and height == self.height:
            return

        if height < self.height:
            self.objdata = self.objdata[:height]

        elif height > self.height:
            self.objdata += RenderObject(self.tileset, self.type, self.width, height - self.height)
            self.randomise(0, self.height, self.width, height - self.height)

        if width < self.width:
            for y in range(len(self.objdata)):
                self.objdata[y] = self.objdata[y][:width]

        elif width > self.width:
            new = RenderObject(self.tileset, self.type, width - self.width, height)
            for y in range(len(self.objdata)):
                self.objdata[y] += new[y]

            self.randomise(self.width, 0, width - self.width, height)

        self.update()

    def UpdateRects(self):
        """
        Recreates the bounding and selection rects
        """
        self.prepareGeometryChange()
        self.BoundingRect = QtCore.QRectF(0, 0, globals.TileWidth * self.width, globals.TileWidth * self.height)
        self.SelectionRect = QtCore.QRectF(0, 0, (globals.TileWidth * self.width) - 1, (globals.TileWidth * self.height) - 1)

        GrabberSide = 4 * (globals.TileWidth / 15)
        self.GrabberRectTL = QtCore.QRectF(0, 0, GrabberSide, GrabberSide)
        self.GrabberRectTR = QtCore.QRectF((globals.TileWidth * self.width) - GrabberSide, 0, GrabberSide, GrabberSide)
        self.GrabberRectBL = QtCore.QRectF(0, (globals.TileWidth * self.height) - GrabberSide, GrabberSide, GrabberSide)
        self.GrabberRectBR = QtCore.QRectF((globals.TileWidth * self.width) - GrabberSide, (globals.TileWidth * self.height) - GrabberSide, GrabberSide, GrabberSide)
        self.GrabberRectMT = QtCore.QRectF(GrabberSide, 0, (globals.TileWidth * self.width) - GrabberSide * 2, GrabberSide)
        self.GrabberRectML = QtCore.QRectF(0, GrabberSide, GrabberSide, (globals.TileWidth * self.height) - GrabberSide * 2)
        self.GrabberRectMB = QtCore.QRectF(GrabberSide, (globals.TileWidth * self.height) - GrabberSide, (globals.TileWidth * self.width) - GrabberSide * 2, GrabberSide)
        self.GrabberRectMR = QtCore.QRectF((globals.TileWidth * self.width) - GrabberSide, GrabberSide, GrabberSide, (globals.TileWidth * self.height) - GrabberSide * 2)

        DrawGrabberSide = 4 * (globals.TileWidth / 20)
        self.DrawGrabberRectTL = QtCore.QRectF(0, 0, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectTR = QtCore.QRectF((globals.TileWidth * self.width) - DrawGrabberSide, 0, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectBL = QtCore.QRectF(0, (globals.TileWidth * self.height) - DrawGrabberSide, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectBR = QtCore.QRectF((globals.TileWidth * self.width) - DrawGrabberSide, (globals.TileWidth * self.height) - DrawGrabberSide, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectMT = QtCore.QRectF(((globals.TileWidth * self.width) - DrawGrabberSide) / 2, 0, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectML = QtCore.QRectF(0, ((globals.TileWidth * self.height) - DrawGrabberSide) / 2, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectMB = QtCore.QRectF(((globals.TileWidth * self.width) - DrawGrabberSide) / 2, (globals.TileWidth * self.height) - DrawGrabberSide, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectMR = QtCore.QRectF((globals.TileWidth * self.width) - DrawGrabberSide, ((globals.TileWidth * self.height) - DrawGrabberSide) / 2, DrawGrabberSide, DrawGrabberSide)

        self.LevelRect = QtCore.QRectF(self.objx, self.objy, self.width, self.height)

    def itemChange(self, change, value):
        """
        Makes sure positions don't go out of bounds and updates them as necessary
        """

        if change == QtWidgets.QGraphicsItem.ItemPositionChange:
            scene = self.scene()
            if scene is None: return value

            # Snap to whole blocks
            newpos = value
            old_x, old_y = self.objx * globals.TileWidth, self.objy * globals.TileWidth
            new_x, new_y = newpos.x(), newpos.y()
            delta_x, delta_y = new_x - old_x, new_y - old_y
            newpos.setX(old_x + int(copysign((abs(delta_x) + (globals.TileWidth // 2)) / globals.TileWidth, delta_x)) * globals.TileWidth)
            newpos.setY(old_y + int(copysign((abs(delta_y) + (globals.TileWidth // 2)) / globals.TileWidth, delta_y)) * globals.TileWidth)

            x = newpos.x()
            y = newpos.y()

            # don't let it get out of the boundaries
            if x < 0: newpos.setX(0)
            if x > globals.TileWidth * 1023: newpos.setX(globals.TileWidth * 1023)
            if y < 0: newpos.setY(0)
            if y > globals.TileWidth * 511: newpos.setY(globals.TileWidth * 511)

            # update the data
            x = int(newpos.x() / globals.TileWidth)
            y = int(newpos.y() / globals.TileWidth)
            if x != self.objx or y != self.objy:
                scene.update(self.sceneBoundingRect())
                self.LevelRect.moveTo(x, y)

                oldx = self.objx
                oldy = self.objy
                self.objx = x
                self.objy = y
                if self.positionChanged is not None:
                    self.positionChanged(self, oldx, oldy, x, y)

                SetDirty()

            return newpos

        if change == QtWidgets.QGraphicsItem.ItemSelectedChange:
            self.update()

        return QtWidgets.QGraphicsItem.itemChange(self, change, value)

    def paint(self, painter, option, widget):
        """
        Paints the object
        """
        if self.isSelected():
            painter.setPen(QtGui.QPen(globals.theme.color('object_lines_s'), 1, Qt.DotLine))
            painter.drawRect(self.SelectionRect)
            painter.fillRect(self.SelectionRect, globals.theme.color('object_fill_s'))

            painter.fillRect(self.DrawGrabberRectTL, globals.theme.color('object_lines_s'))
            painter.fillRect(self.DrawGrabberRectTR, globals.theme.color('object_lines_s'))
            painter.fillRect(self.DrawGrabberRectBL, globals.theme.color('object_lines_s'))
            painter.fillRect(self.DrawGrabberRectBR, globals.theme.color('object_lines_s'))
            painter.fillRect(self.DrawGrabberRectMT, globals.theme.color('object_lines_s'))
            painter.fillRect(self.DrawGrabberRectML, globals.theme.color('object_lines_s'))
            painter.fillRect(self.DrawGrabberRectMB, globals.theme.color('object_lines_s'))
            painter.fillRect(self.DrawGrabberRectMR, globals.theme.color('object_lines_s'))

    def mousePressEvent(self, event):
        """
        Overrides mouse pressing events if needed for resizing
        """
        if event.button() == Qt.LeftButton:
            if QtWidgets.QApplication.keyboardModifiers() == Qt.ControlModifier:
                layer = globals.Area.layers[self.layer]

                if len(layer) == 0:
                    newZ = (2 - self.layer) * 8192

                else:
                    newZ = layer[-1].zValue() + 1

                currentZ = self.zValue()
                self.setZValue(newZ)  # swap the Z values so it doesn't look like the cloned item is the old one

                newitem = ObjectItem(self.tileset, self.type, self.layer, self.objx, self.objy, self.width, self.height,
                                     currentZ, self.data)

                layer.append(newitem)
                globals.mainWindow.scene.addItem(newitem)
                globals.mainWindow.scene.clearSelection()
                self.setSelected(True)

                SetDirty()

            elif self.isSelected():
                self.TLGrabbed = self.GrabberRectTL.contains(event.pos())
                self.TRGrabbed = self.GrabberRectTR.contains(event.pos())
                self.BLGrabbed = self.GrabberRectBL.contains(event.pos())
                self.BRGrabbed = self.GrabberRectBR.contains(event.pos())
                self.MTGrabbed = self.GrabberRectMT.contains(event.pos())
                self.MLGrabbed = self.GrabberRectML.contains(event.pos())
                self.MBGrabbed = self.GrabberRectMB.contains(event.pos())
                self.MRGrabbed = self.GrabberRectMR.contains(event.pos())

                if (
                    self.TLGrabbed
                    or self.TRGrabbed
                    or self.BLGrabbed
                    or self.BRGrabbed
                    or self.MTGrabbed
                    or self.MLGrabbed
                    or self.MBGrabbed
                    or self.MRGrabbed
                ):
                    # start dragging
                    self.dragging = True
                    self.dragstartx = int((event.pos().x() - globals.TileWidth // 2) / globals.TileWidth)
                    self.dragstarty = int((event.pos().y() - globals.TileWidth // 2) / globals.TileWidth)
                    self.objsDragging = {}

                    for selitem in globals.mainWindow.scene.selectedItems():
                        if not isinstance(selitem, ObjectItem):
                            continue

                        self.objsDragging[selitem] = [selitem.width, selitem.height]

                    self.UpdateTooltip()
                    self.update()

                    event.accept()
                    return

        self.dragging = False
        self.objsDragging = {}
        LevelEditorItem.mousePressEvent(self, event)

        self.UpdateTooltip()
        self.update()

    def UpdateObj(self, oldX, oldY):
        """
        Updates the object if the width/height/position has been changed
        """
        # Save the new dimensions for later
        newWidth = self.width
        newHeight = self.height

        # Replace the dimensions with the old ones
        self.width = int(self.BoundingRect.width() / globals.TileWidth)
        self.height = int(self.BoundingRect.height() / globals.TileWidth)

        # Update the object data
        self.updateObjCacheWH(newWidth, newHeight)

        # Update the dimensions
        self.width = newWidth
        self.height = newHeight

        # Update the object's Rects and scene
        oldrect = self.BoundingRect
        oldrect.translate(oldX * globals.TileWidth, oldY * globals.TileWidth)
        newrect = QtCore.QRectF(self.x(), self.y(), self.width * globals.TileWidth, self.height * globals.TileWidth)
        updaterect = oldrect.united(newrect)

        self.UpdateRects()
        self.scene().update(updaterect)

        globals.mainWindow.levelOverview.update()

    def mouseMoveEvent(self, event):
        """
        Overrides mouse movement events if needed for resizing
        """
        if event.buttons() & QtCore.Qt.LeftButton and self.dragging:
            # resize it
            dsx = self.dragstartx
            dsy = self.dragstarty

            clickedx = int((event.pos().x() - globals.TileWidth // 2) / globals.TileWidth)
            clickedy = int((event.pos().y() - globals.TileWidth // 2) / globals.TileWidth)

            cx = self.objx
            cy = self.objy

            if self.TLGrabbed:
                if clickedx != dsx or clickedy != dsy:
                    for obj in self.objsDragging:
                        oldWidth = self.objsDragging[obj][0] + 0
                        oldHeight = self.objsDragging[obj][1] + 0

                        self.objsDragging[obj][0] -= clickedx - dsx
                        self.objsDragging[obj][1] -= clickedy - dsy

                        newX = obj.objx + clickedx - dsx
                        newY = obj.objy + clickedy - dsy

                        newWidth = self.objsDragging[obj][0]
                        newHeight = self.objsDragging[obj][1]

                        if newWidth < 1:
                            newWidth = 1

                        if newHeight < 1:
                            newHeight = 1

                        if newX >= 0 and newX + newWidth == obj.objx + obj.width:
                            obj.objx = newX
                            obj.width = newWidth

                        else:
                            self.objsDragging[obj][0] = oldWidth

                        if newY >= 0 and newY + newHeight == obj.objy + obj.height:
                            obj.objy = newY
                            obj.height = newHeight

                        else:
                            self.objsDragging[obj][1] = oldHeight

                        obj.setPos(obj.objx * globals.TileWidth, obj.objy * globals.TileWidth)
                        obj.UpdateObj(cx, cy)

                    SetDirty()

            elif self.TRGrabbed:
                if clickedx < 0:
                    clickedx = 0

                if clickedx != dsx or clickedy != dsy:
                    self.dragstartx = clickedx

                    for obj in self.objsDragging:
                        oldHeight = self.objsDragging[obj][1] + 0

                        self.objsDragging[obj][0] += clickedx - dsx
                        self.objsDragging[obj][1] -= clickedy - dsy

                        newY = obj.objy + clickedy - dsy

                        newWidth = self.objsDragging[obj][0]
                        newHeight = self.objsDragging[obj][1]

                        if newWidth < 1:
                            newWidth = 1

                        if newHeight < 1:
                            newHeight = 1

                        if newY >= 0 and newY + newHeight == obj.objy + obj.height:
                            obj.objy = newY
                            obj.height = newHeight

                        else:
                            self.objsDragging[obj][1] = oldHeight

                        obj.width = newWidth

                        obj.setPos(obj.objx * globals.TileWidth, obj.objy * globals.TileWidth)
                        obj.UpdateObj(cx, cy)

                    SetDirty()

            elif self.BLGrabbed:
                if clickedy < 0:
                    clickedy = 0

                if clickedx != dsx or clickedy != dsy:
                    self.dragstarty = clickedy

                    for obj in self.objsDragging:
                        oldWidth = self.objsDragging[obj][0] + 0

                        self.objsDragging[obj][0] -= clickedx - dsx
                        self.objsDragging[obj][1] += clickedy - dsy

                        newX = obj.objx + clickedx - dsx

                        newWidth = self.objsDragging[obj][0]
                        newHeight = self.objsDragging[obj][1]

                        if newWidth < 1:
                            newWidth = 1

                        if newHeight < 1:
                            newHeight = 1

                        if newX >= 0 and newX + newWidth == obj.objx + obj.width:
                            obj.objx = newX
                            obj.width = newWidth

                        else:
                            self.objsDragging[obj][0] = oldWidth

                        obj.height = newHeight

                        obj.setPos(obj.objx * globals.TileWidth, obj.objy * globals.TileWidth)
                        obj.UpdateObj(cx, cy)

                    SetDirty()

            elif self.BRGrabbed:
                if clickedx < 0: clickedx = 0
                if clickedy < 0: clickedy = 0

                if clickedx != dsx or clickedy != dsy:
                    self.dragstartx = clickedx
                    self.dragstarty = clickedy

                    for obj in self.objsDragging:
                        self.objsDragging[obj][0] += clickedx - dsx
                        self.objsDragging[obj][1] += clickedy - dsy

                        newWidth = self.objsDragging[obj][0]
                        newHeight = self.objsDragging[obj][1]

                        if newWidth < 1:
                            newWidth = 1

                        if newHeight < 1:
                            newHeight = 1

                        obj.width = newWidth
                        obj.height = newHeight

                        obj.UpdateObj(cx, cy)

                    SetDirty()

            elif self.MTGrabbed:
                if clickedy != dsy:
                    for obj in self.objsDragging:
                        oldHeight = self.objsDragging[obj][1] + 0

                        self.objsDragging[obj][1] -= clickedy - dsy

                        newY = obj.objy + clickedy - dsy

                        newHeight = self.objsDragging[obj][1]
                        if newHeight < 1:
                            newHeight = 1

                        if newY >= 0 and newY + newHeight == obj.objy + obj.height:
                            obj.objy = newY
                            obj.height = newHeight

                        else:
                            self.objsDragging[obj][1] = oldHeight

                        obj.setPos(obj.objx * globals.TileWidth, obj.objy * globals.TileWidth)
                        obj.UpdateObj(cx, cy)

                    SetDirty()

            elif self.MLGrabbed:
                if clickedx != dsx:
                    for obj in self.objsDragging:
                        oldWidth = self.objsDragging[obj][0] + 0

                        self.objsDragging[obj][0] -= clickedx - dsx

                        newX = obj.objx + clickedx - dsx

                        newWidth = self.objsDragging[obj][0]
                        if newWidth < 1:
                            newWidth = 1

                        if newX >= 0 and newX + newWidth == obj.objx + obj.width:
                            obj.objx = newX
                            obj.width = newWidth

                        else:
                            self.objsDragging[obj][0] = oldWidth

                        obj.setPos(obj.objx * globals.TileWidth, obj.objy * globals.TileWidth)
                        obj.UpdateObj(cx, cy)

                    SetDirty()

            elif self.MBGrabbed:
                if clickedy < 0:
                    clickedy = 0

                if clickedy != dsy:
                    self.dragstarty = clickedy

                    for obj in self.objsDragging:
                        self.objsDragging[obj][1] += clickedy - dsy

                        newHeight = self.objsDragging[obj][1]
                        if newHeight < 1:
                            newHeight = 1

                        obj.height = newHeight
                        obj.UpdateObj(cx, cy)

                    SetDirty()

            elif self.MRGrabbed:
                if clickedx < 0:
                    clickedx = 0

                if clickedx != dsx:
                    self.dragstartx = clickedx

                    for obj in self.objsDragging:
                        self.objsDragging[obj][0] += clickedx - dsx

                        newWidth = self.objsDragging[obj][0]
                        if newWidth < 1:
                            newWidth = 1

                        obj.width = newWidth
                        obj.UpdateObj(cx, cy)

                    SetDirty()

            event.accept()

        else:
            LevelEditorItem.mouseMoveEvent(self, event)

        self.UpdateTooltip()

    def mouseReleaseEvent(self, event):
        """
        Disables "dragging" when the mouse is released
        """
        LevelEditorItem.mouseReleaseEvent(self, event)
        if event.button() == QtCore.Qt.LeftButton:
            self.TLGrabbed = self.TRGrabbed = self.BLGrabbed = self.BRGrabbed = False
            self.MTGrabbed = self.MLGrabbed = self.MBGrabbed = self.MRGrabbed = False
            self.dragging = False

            self.update()

    def delete(self):
        """
        Delete the object from the level
        """
        globals.Area.RemoveFromLayer(self)
        if self.scene() is not None:
            self.scene().update(self.x(), self.y(), self.BoundingRect.width(), self.BoundingRect.height())


class ZoneItem(LevelEditorItem):
    """
    Level editor item that represents a zone
    """

    def __init__(self, a, b, c, d, e, f, g, h, i, j, k, l, m, n, o, p, q, r, s, t, bounding=None, bg=None, id=None):
        """
        Creates a zone with specific data
        """
        super().__init__()

        self.font = globals.NumberFont
        self.TitlePos = QtCore.QPointF(10, 10 + QtGui.QFontMetrics(self.font).height())

        self.objx = a
        self.objy = b
        self.width = c
        self.height = d
        self.modeldark = e
        self.terraindark = f
        self.id = g
        #self.block3id = h
        self.cammode = i
        self.camzoom = j
        self.unk1 = k
        self.visibility = l
        #self.block5id = m
        self.unk2 = n
        self.camtrack = o
        self.unk3 = p
        self.music = q
        self.sfxmod = r
        # Extension: custom track name used when music == 0
        # (course{N}.{Y}.music.txt, Y = this zone's index)
        self.customMusicName = ''
        # Rendered preview of the background model (QPixmap), drawn behind the zone
        self.bgPreview = None
        #self.block6id = s
        self.type = t
        self.UpdateRects()

        self.aux = set()

        if id is not None:
            self.id = id

        self.UpdateTitle()

        if bounding is not None:
            self.yupperbound = bounding[0]
            self.ylowerbound = bounding[1]
            self.yupperbound2 = bounding[2]
            self.ylowerbound2 = bounding[3]
            self.entryid = bounding[4]
            self.mpcamzoomadjust = bounding[5]
            self.yupperbound3 = bounding[6]
            self.ylowerbound3 = bounding[7]
        else:
            self.yupperbound = 0
            self.ylowerbound = 0
            self.yupperbound2 = 0
            self.ylowerbound2 = 0
            self.entryid = 0
            self.mpcamzoomadjust = 0xF
            self.yupperbound3 = 0
            self.ylowerbound3 = 0

        if bg is not None:
            self.background = bg

        else:
            self.background = (0, 0, 0, 0, to_bytes('Black', 16), 0)

        self.dragging = False
        self.dragstartx = -1
        self.dragstarty = -1

        globals.DirtyOverride += 1
        self.setPos(int(a * globals.TileWidth / 16), int(b * globals.TileWidth / 16))
        globals.DirtyOverride -= 1
        self.setZValue(50000)

    def UpdateTitle(self):
        """
        Updates the zone's title
        """
        self.title = 'Zone [num]'.replace('[num]', str(self.id + 1))

    def __lt__(self, other):
        return self.id < other.id

    def UpdateRects(self):
        """
        Updates the zone's bounding rectangle
        """
        self.prepareGeometryChange()
        mult = globals.TileWidth / 16
        self.BoundingRect = QtCore.QRectF(0, 0, self.width * mult, self.height * mult)
        self.ZoneRect = QtCore.QRectF(self.objx, self.objy, self.width, self.height)
        self.DrawRect = QtCore.QRectF(3, 3, int(self.width * mult) - 6, int(self.height * mult) - 6)

        GrabberSide = 4 * (globals.TileWidth / 15)
        self.GrabberRectTL = QtCore.QRectF(0, 0, GrabberSide, GrabberSide)
        self.GrabberRectTR = QtCore.QRectF(int(self.width * mult) - GrabberSide, 0, GrabberSide, GrabberSide)
        self.GrabberRectBL = QtCore.QRectF(0, int(self.height * mult) - GrabberSide, GrabberSide, GrabberSide)
        self.GrabberRectBR = QtCore.QRectF(int(self.width * mult) - GrabberSide, int(self.height * mult) - GrabberSide, GrabberSide, GrabberSide)
        self.GrabberRectMT = QtCore.QRectF(GrabberSide, 0, int(self.width * mult) - GrabberSide * 2, GrabberSide)
        self.GrabberRectML = QtCore.QRectF(0, GrabberSide, GrabberSide, int(self.height * mult) - GrabberSide * 2)
        self.GrabberRectMB = QtCore.QRectF(GrabberSide, int(self.height * mult) - GrabberSide, int(self.width * mult) - GrabberSide * 2, GrabberSide)
        self.GrabberRectMR = QtCore.QRectF(int(self.width * mult) - GrabberSide, GrabberSide, GrabberSide, int(self.height * mult) - GrabberSide * 2)

        DrawGrabberSide = 4 * (globals.TileWidth / 20)
        self.DrawGrabberRectTL = QtCore.QRectF(0, 0, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectTR = QtCore.QRectF(int(self.width * mult) - DrawGrabberSide, 0, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectBL = QtCore.QRectF(0, int(self.height * mult) - DrawGrabberSide, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectBR = QtCore.QRectF(int(self.width * mult) - DrawGrabberSide, int(self.height * mult) - DrawGrabberSide, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectMT = QtCore.QRectF((int(self.width * mult) - DrawGrabberSide) / 2, 0, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectML = QtCore.QRectF(0, (int(self.height * mult) - DrawGrabberSide) / 2, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectMB = QtCore.QRectF((int(self.width * mult) - DrawGrabberSide) / 2, int(self.height * mult) - DrawGrabberSide, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectMR = QtCore.QRectF(int(self.width * mult) - DrawGrabberSide, (int(self.height * mult) - DrawGrabberSide) / 2, DrawGrabberSide, DrawGrabberSide)

    def paint(self, painter, option, widget):
        """
        Paints the zone on screen
        """
        # painter.setClipRect(option.exposedRect)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        # Paint liquids/fog
        if globals.SpritesShown and globals.RealViewEnabled:
            zoneRect = self.sceneBoundingRect()
            from .sprites import SpriteImage_LiquidOrFog as liquidOrFogType

            for sprite in globals.Area.sprites:
                if isinstance(sprite.ImageObj, liquidOrFogType) and sprite.ImageObj.paintZone() and self.id == sprite.ImageObj.zoneId:
                    sprite.ImageObj.realViewZone(painter, zoneRect)

        # Now paint the borders
        painter.setPen(QtGui.QPen(globals.theme.color('zone_lines'), 3 * globals.TileWidth / 24))
        if (self.visibility & 0x20) and globals.RealViewEnabled:
            painter.setBrush(QtGui.QBrush(globals.theme.color('zone_dark_fill')))
        painter.drawRect(self.DrawRect)

        # And text
        painter.setPen(QtGui.QPen(globals.theme.color('zone_text'), 3 * globals.TileWidth / 24))
        painter.setFont(self.font)
        painter.drawText(self.TitlePos, self.title)

        # And corners ("grabbers")
        GrabberColor = globals.theme.color('zone_corner')
        painter.fillRect(self.DrawGrabberRectTL, GrabberColor)
        painter.fillRect(self.DrawGrabberRectTR, GrabberColor)
        painter.fillRect(self.DrawGrabberRectBL, GrabberColor)
        painter.fillRect(self.DrawGrabberRectBR, GrabberColor)
        painter.fillRect(self.DrawGrabberRectMT, GrabberColor)
        painter.fillRect(self.DrawGrabberRectML, GrabberColor)
        painter.fillRect(self.DrawGrabberRectMB, GrabberColor)
        painter.fillRect(self.DrawGrabberRectMR, GrabberColor)

    def mousePressEvent(self, event):
        """
        Overrides mouse pressing events if needed for resizing
        """

        if event.button() != Qt.LeftButton:
            return LevelEditorItem.mousePressEvent(self, event)

        if self.GrabberRectTL.contains(event.pos()):
            # start dragging
            self.dragging = True
            self.dragcorner = 1

        elif self.GrabberRectTR.contains(event.pos()):
            self.dragging = True
            self.dragcorner = 2

        elif self.GrabberRectBL.contains(event.pos()):
            self.dragging = True
            self.dragcorner = 3

        elif self.GrabberRectBR.contains(event.pos()):
            self.dragging = True
            self.dragcorner = 4

        elif self.GrabberRectMT.contains(event.pos()):
            self.dragging = True
            self.dragcorner = 5

        elif self.GrabberRectML.contains(event.pos()):
            self.dragging = True
            self.dragcorner = 6

        elif self.GrabberRectMB.contains(event.pos()):
            self.dragging = True
            self.dragcorner = 7

        elif self.GrabberRectMR.contains(event.pos()):
            self.dragging = True
            self.dragcorner = 8

        else:
            self.dragging = False

        if self.dragging:
            self.dragstartx = int(event.scenePos().x() / globals.TileWidth * 16)
            self.dragstarty = int(event.scenePos().y() / globals.TileWidth * 16)
            self.draginitialx1 = self.objx
            self.draginitialy1 = self.objy
            self.draginitialx2 = self.objx + self.width
            self.draginitialy2 = self.objy + self.height
            event.accept()
            
        else:
            LevelEditorItem.mousePressEvent(self, event)

    def mouseMoveEvent(self, event):
        """
        Overrides mouse movement events if needed for resizing
        """
        if event.buttons() & QtCore.Qt.LeftButton and self.dragging:
            # resize it
            clickedx = int(event.scenePos().x() / globals.TileWidth * 16)
            clickedy = int(event.scenePos().y() / globals.TileWidth * 16)

            x1 = self.draginitialx1
            y1 = self.draginitialy1
            x2 = self.draginitialx2
            y2 = self.draginitialy2

            oldx = self.x()
            oldy = self.y()
            oldw = self.width * globals.TileWidth / 16
            oldh = self.height * globals.TileWidth / 16

            deltax = clickedx - self.dragstartx
            deltay = clickedy - self.dragstarty

            MIN_X = 16
            MIN_Y = 16
            MIN_W = 80
            MIN_H = 16

            if self.dragcorner == 1: # TL
                x1 += deltax
                y1 += deltay
                if x1 < MIN_X: x1 = MIN_X
                if y1 < MIN_Y: y1 = MIN_Y
                if x2 - x1 < MIN_W: x1 = x2 - MIN_W
                if y2 - y1 < MIN_H: y1 = y2 - MIN_H

            elif self.dragcorner == 2: # TR
                x2 += deltax
                y1 += deltay
                if y1 < MIN_Y: y1 = MIN_Y
                if x2 - x1 < MIN_W: x2 = x1 + MIN_W
                if y2 - y1 < MIN_H: y1 = y2 - MIN_H

            elif self.dragcorner == 3: # BL
                x1 += deltax
                y2 += deltay
                if x1 < MIN_X: x1 = MIN_X
                if x2 - x1 < MIN_W: x1 = x2 - MIN_W
                if y2 - y1 < MIN_H: y2 = y1 + MIN_H

            elif self.dragcorner == 4: # BR
                x2 += deltax
                y2 += deltay
                if x2 - x1 < MIN_W: x2 = x1 + MIN_W
                if y2 - y1 < MIN_H: y2 = y1 + MIN_H

            elif self.dragcorner == 5: # MT
                y1 += deltay
                if y1 < MIN_Y: y1 = MIN_Y
                if y2 - y1 < MIN_H: y2 = y1 + MIN_H

            elif self.dragcorner == 6: # ML
                x1 += deltax
                if x1 < MIN_X: x1 = MIN_X
                if x2 - x1 < MIN_W: x2 = x1 + MIN_W

            elif self.dragcorner == 7: # MB
                y2 += deltay
                if y2 - y1 < MIN_H: y2 = y1 + MIN_H

            elif self.dragcorner == 8: # MR
                x2 += deltax
                if x2 - x1 < MIN_W: x2 = x1 + MIN_W

            if QtWidgets.QApplication.keyboardModifiers() != Qt.AltModifier:
                # Snap to 8x8 grid

                if self.dragcorner in [1, 3, 6]:
                    if x1 % 8 < 4:
                        x1 -= (x1 % 8)
                    else:
                        x1 += 8 - (x1 % 8)
                elif self.dragcorner not in [5, 7]:
                    if x2 % 8 < 4:
                        x2 -= (x2 % 8)
                    else:
                        x2 += 8 - (x2 % 8)

                if self.dragcorner in [1, 2, 5]:
                    if y1 % 8 < 4:
                        y1 -= (y1 % 8)
                    else:
                        y1 += 8 - (y1 % 8)
                elif self.dragcorner not in [6, 8]:
                    if y2 % 8 < 4:
                        y2 -= (y2 % 8)
                    else:
                        y2 += 8 - (y2 % 8)

            self.objx = x1
            self.objy = y1
            self.width = x2 - x1
            self.height = y2 - y1

            oldrect = QtCore.QRectF(oldx, oldy, oldw, oldh)
            newrect = QtCore.QRectF(self.x(), self.y(), self.width * globals.TileWidth / 16, self.height * globals.TileWidth / 16)
            updaterect = oldrect.united(newrect)
            updaterect.setTop(updaterect.top() - 3)
            updaterect.setLeft(updaterect.left() - 3)
            updaterect.setRight(updaterect.right() + 3)
            updaterect.setBottom(updaterect.bottom() + 3)

            self.UpdateRects()
            self.setPos(int(self.objx * globals.TileWidth / 16), int(self.objy * globals.TileWidth / 16))
            self.scene().update(updaterect)

            globals.mainWindow.levelOverview.update()

            # Call the zoneRepositioned function of all
            # the sprite auxs for this zone
            for a in self.aux:
                a.zoneRepositioned()

            for spr in globals.Area.sprites:
                spr.ImageObj.positionChanged()

            SetDirty()

            event.accept()
        else:
            LevelEditorItem.mouseMoveEvent(self, event)

    def mouseReleaseEvent(self, event):
        """
        Disables "dragging" when the mouse is released
        """
        LevelEditorItem.mouseReleaseEvent(self, event)
        if event.button() == QtCore.Qt.LeftButton:
            self.dragging = False

    def itemChange(self, change, value):
        """
        Avoids snapping for zones
        """
        return QtWidgets.QGraphicsItem.itemChange(self, change, value)


class LocationItem(LevelEditorItem):
    """
    Level editor item that represents a sprite location
    """
    sizeChanged = None  # Callback: sizeChanged(SpriteItem obj, int width, int height)

    def __init__(self, x, y, width, height, id):
        """
        Creates a location with specific data
        """
        super().__init__()

        self.font = globals.NumberFont
        self.TitlePos = QtCore.QPointF(globals.TileWidth / 4, globals.TileWidth / 4)
        self.objx = x
        self.objy = y
        self.width = width
        self.height = height
        self.id = id
        self.listitem = None
        self.UpdateTitle()
        self.UpdateRects()

        self.setFlag(self.ItemIsMovable, not globals.LocationsFrozen)
        self.setFlag(self.ItemIsSelectable, not globals.LocationsFrozen)

        globals.DirtyOverride += 1
        self.setPos(int(x * globals.TileWidth / 16), int(y * globals.TileWidth / 16))
        globals.DirtyOverride -= 1

        self.dragging = False
        self.setZValue(24000)

        self.setVisible(globals.LocationsShown)

    def ListString(self):
        """
        Returns a string that can be used to describe the location in a list
        """
        return '[id]: [width]x[height] at [x], [y]'.replace('[id]', str(self.id)).replace('[width]', str(int(self.width))).replace('[height]', str(int(self.height))).replace('[x]', str(int(self.objx))).replace('[y]', str(int(self.objy)))

    def UpdateTitle(self):
        """
        Updates the location's title
        """
        self.title = '[id]'.replace('[id]', str(self.id))
        self.UpdateListItem()

    def __lt__(self, other):
        return self.id < other.id

    def UpdateRects(self):
        """
        Updates the location's bounding rectangle
        """
        if self.width < 8: self.width = 8
        if self.height < 8: self.height = 8
        self.prepareGeometryChange()
        mult = globals.TileWidth / 16

        self.BoundingRect = QtCore.QRectF(0, 0, self.width * mult, self.height * mult)
        self.SelectionRect = QtCore.QRectF(self.objx * mult, self.objy * mult, self.width * mult, self.height * mult)
        self.ZoneRect = QtCore.QRectF(self.objx, self.objy, self.width, self.height)
        self.DrawRect = QtCore.QRectF(1, 1, (self.width * mult) - 2, (self.height * mult) - 2)

        GrabberSide = 4 * (globals.TileWidth / 15)
        self.GrabberRectTL = QtCore.QRectF(0, 0, GrabberSide, GrabberSide)
        self.GrabberRectTR = QtCore.QRectF(int(self.width * mult) - GrabberSide, 0, GrabberSide, GrabberSide)
        self.GrabberRectBL = QtCore.QRectF(0, int(self.height * mult) - GrabberSide, GrabberSide, GrabberSide)
        self.GrabberRectBR = QtCore.QRectF(int(self.width * mult) - GrabberSide, int(self.height * mult) - GrabberSide, GrabberSide, GrabberSide)
        self.GrabberRectMT = QtCore.QRectF(GrabberSide, 0, int(self.width * mult) - GrabberSide * 2, GrabberSide)
        self.GrabberRectML = QtCore.QRectF(0, GrabberSide, GrabberSide, int(self.height * mult) - GrabberSide * 2)
        self.GrabberRectMB = QtCore.QRectF(GrabberSide, int(self.height * mult) - GrabberSide, int(self.width * mult) - GrabberSide * 2, GrabberSide)
        self.GrabberRectMR = QtCore.QRectF(int(self.width * mult) - GrabberSide, GrabberSide, GrabberSide, int(self.height * mult) - GrabberSide * 2)

        DrawGrabberSide = 4 * (globals.TileWidth / 20)
        self.DrawGrabberRectTL = QtCore.QRectF(0, 0, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectTR = QtCore.QRectF(int(self.width * mult) - DrawGrabberSide, 0, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectBL = QtCore.QRectF(0, int(self.height * mult) - DrawGrabberSide, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectBR = QtCore.QRectF(int(self.width * mult) - DrawGrabberSide, int(self.height * mult) - DrawGrabberSide, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectMT = QtCore.QRectF((int(self.width * mult) - DrawGrabberSide) / 2, 0, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectML = QtCore.QRectF(0, (int(self.height * mult) - DrawGrabberSide) / 2, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectMB = QtCore.QRectF((int(self.width * mult) - DrawGrabberSide) / 2, int(self.height * mult) - DrawGrabberSide, DrawGrabberSide, DrawGrabberSide)
        self.DrawGrabberRectMR = QtCore.QRectF(int(self.width * mult) - DrawGrabberSide, (int(self.height * mult) - DrawGrabberSide) / 2, DrawGrabberSide, DrawGrabberSide)

        self.UpdateListItem()

    def paint(self, painter, option, widget):
        """
        Paints the location on screen
        """
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        # Paint liquids/fog
        if globals.SpritesShown and globals.RealViewEnabled:
            zoneRect = self.sceneBoundingRect()
            from .sprites import SpriteImage_LiquidOrFog as liquidOrFogType

            for sprite in globals.Area.sprites:
                if isinstance(sprite.ImageObj, liquidOrFogType) and self.id == sprite.ImageObj.locId:
                    sprite.ImageObj.realViewLocation(painter, zoneRect)

        # Draw the purple rectangle
        if not self.isSelected():
            painter.setBrush(QtGui.QBrush(globals.theme.color('location_fill')))
            painter.setPen(QtGui.QPen(globals.theme.color('location_lines'), globals.TileWidth / 24))
        else:
            painter.setBrush(QtGui.QBrush(globals.theme.color('location_fill_s')))
            painter.setPen(QtGui.QPen(globals.theme.color('location_lines_s'), globals.TileWidth / 24, Qt.DotLine))
        painter.drawRect(self.DrawRect)

        # Draw the ID
        painter.setPen(QtGui.QPen(globals.theme.color('location_text')))
        painter.setFont(self.font)
        painter.drawText(QtCore.QRectF(0, 0, globals.TileWidth / 2, globals.TileWidth / 2), Qt.AlignCenter, self.title)

        # Draw the resizer rectangles, if selected
        if self.isSelected():
            GrabberColor = globals.theme.color('location_lines_s')
            painter.fillRect(self.DrawGrabberRectTL, GrabberColor)
            painter.fillRect(self.DrawGrabberRectTR, GrabberColor)
            painter.fillRect(self.DrawGrabberRectBL, GrabberColor)
            painter.fillRect(self.DrawGrabberRectBR, GrabberColor)
            painter.fillRect(self.DrawGrabberRectMT, GrabberColor)
            painter.fillRect(self.DrawGrabberRectML, GrabberColor)
            painter.fillRect(self.DrawGrabberRectMB, GrabberColor)
            painter.fillRect(self.DrawGrabberRectMR, GrabberColor)

    def mousePressEvent(self, event):
        """
        Overrides mouse pressing events if needed for resizing
        """

        if event.button() != Qt.LeftButton:
            return LevelEditorItem.mousePressEvent(self, event)

        if self.isSelected() and self.GrabberRectTL.contains(event.pos()):
            # start dragging
            self.dragging = True
            self.dragcorner = 1

        elif self.isSelected() and self.GrabberRectTR.contains(event.pos()):
            self.dragging = True
            self.dragcorner = 2

        elif self.isSelected() and self.GrabberRectBL.contains(event.pos()):
            self.dragging = True
            self.dragcorner = 3

        elif self.isSelected() and self.GrabberRectBR.contains(event.pos()):
            self.dragging = True
            self.dragcorner = 4

        elif self.isSelected() and self.GrabberRectMT.contains(event.pos()):
            self.dragging = True
            self.dragcorner = 5

        elif self.isSelected() and self.GrabberRectML.contains(event.pos()):
            self.dragging = True
            self.dragcorner = 6

        elif self.isSelected() and self.GrabberRectMB.contains(event.pos()):
            self.dragging = True
            self.dragcorner = 7

        elif self.isSelected() and self.GrabberRectMR.contains(event.pos()):
            self.dragging = True
            self.dragcorner = 8

        else:
            self.dragging = False

        if self.dragging:
            self.dragstartx = int(event.scenePos().x() / globals.TileWidth * 16)
            self.dragstarty = int(event.scenePos().y() / globals.TileWidth * 16)
            self.draginitialx1 = self.objx
            self.draginitialy1 = self.objy
            self.draginitialx2 = self.objx + self.width
            self.draginitialy2 = self.objy + self.height
            event.accept()
            
        else:
            LevelEditorItem.mousePressEvent(self, event)

    def mouseMoveEvent(self, event):
        """
        Overrides mouse movement events if needed for resizing
        """
        if event.buttons() & QtCore.Qt.LeftButton and self.dragging:
            # resize it
            clickedx = int(event.scenePos().x() / globals.TileWidth * 16)
            clickedy = int(event.scenePos().y() / globals.TileWidth * 16)

            x1 = self.draginitialx1
            y1 = self.draginitialy1
            x2 = self.draginitialx2
            y2 = self.draginitialy2

            oldx = self.x()
            oldy = self.y()
            oldw = self.width * globals.TileWidth / 16
            oldh = self.height * globals.TileWidth / 16

            deltax = clickedx - self.dragstartx
            deltay = clickedy - self.dragstarty

            MIN_X = 0
            MIN_Y = 0
            MIN_W = 8
            MIN_H = 8

            if self.dragcorner == 1: # TL
                x1 += deltax
                y1 += deltay
                if x1 < MIN_X: x1 = MIN_X
                if y1 < MIN_Y: y1 = MIN_Y
                if x2 - x1 < MIN_W: x1 = x2 - MIN_W
                if y2 - y1 < MIN_H: y1 = y2 - MIN_H

            elif self.dragcorner == 2: # TR
                x2 += deltax
                y1 += deltay
                if y1 < MIN_Y: y1 = MIN_Y
                if x2 - x1 < MIN_W: x2 = x1 + MIN_W
                if y2 - y1 < MIN_H: y1 = y2 - MIN_H

            elif self.dragcorner == 3: # BL
                x1 += deltax
                y2 += deltay
                if x1 < MIN_X: x1 = MIN_X
                if x2 - x1 < MIN_W: x1 = x2 - MIN_W
                if y2 - y1 < MIN_H: y2 = y1 + MIN_H

            elif self.dragcorner == 4: # BR
                x2 += deltax
                y2 += deltay
                if x2 - x1 < MIN_W: x2 = x1 + MIN_W
                if y2 - y1 < MIN_H: y2 = y1 + MIN_H

            elif self.dragcorner == 5: # MT
                y1 += deltay
                if y1 < MIN_Y: y1 = MIN_Y
                if y2 - y1 < MIN_H: y2 = y1 + MIN_H

            elif self.dragcorner == 6: # ML
                x1 += deltax
                if x1 < MIN_X: x1 = MIN_X
                if x2 - x1 < MIN_W: x2 = x1 + MIN_W

            elif self.dragcorner == 7: # MB
                y2 += deltay
                if y2 - y1 < MIN_H: y2 = y1 + MIN_H

            elif self.dragcorner == 8: # MR
                x2 += deltax
                if x2 - x1 < MIN_W: x2 = x1 + MIN_W

            if QtWidgets.QApplication.keyboardModifiers() != Qt.AltModifier:
                # Snap to 8x8 grid

                if self.dragcorner in [1, 3, 6]:
                    if x1 % 8 < 4:
                        x1 -= (x1 % 8)
                    else:
                        x1 += 8 - (x1 % 8)
                elif self.dragcorner not in [5, 7]:
                    if x2 % 8 < 4:
                        x2 -= (x2 % 8)
                    else:
                        x2 += 8 - (x2 % 8)

                if self.dragcorner in [1, 2, 5]:
                    if y1 % 8 < 4:
                        y1 -= (y1 % 8)
                    else:
                        y1 += 8 - (y1 % 8)
                elif self.dragcorner not in [6, 8]:
                    if y2 % 8 < 4:
                        y2 -= (y2 % 8)
                    else:
                        y2 += 8 - (y2 % 8)

            self.objx = x1
            self.objy = y1
            self.width = x2 - x1
            self.height = y2 - y1

            oldrect = QtCore.QRectF(oldx, oldy, oldw, oldh)
            newrect = QtCore.QRectF(self.x(), self.y(), self.width * globals.TileWidth / 16, self.height * globals.TileWidth / 16)
            updaterect = oldrect.united(newrect)
            updaterect.setTop(updaterect.top() - 3)
            updaterect.setLeft(updaterect.left() - 3)
            updaterect.setRight(updaterect.right() + 3)
            updaterect.setBottom(updaterect.bottom() + 3)

            self.UpdateRects()
            self.setPos(int(self.objx * globals.TileWidth / 16), int(self.objy * globals.TileWidth / 16))
            self.scene().update(updaterect)

            globals.mainWindow.levelOverview.update()
            SetDirty()

            if self.sizeChanged is not None:
                self.sizeChanged(self, self.width, self.height)

            event.accept()
        else:
            LevelEditorItem.mouseMoveEvent(self, event)

    def mouseReleaseEvent(self, event):
        """
        Disables "dragging" when the mouse is released
        """
        LevelEditorItem.mouseReleaseEvent(self, event)
        if event.button() == QtCore.Qt.LeftButton:
            self.dragging = False

    def delete(self):
        """
        Delete the location from the level
        """
        loclist = globals.mainWindow.locationList
        globals.mainWindow.UpdateFlag = True
        loclist.takeItem(loclist.row(self.listitem))
        globals.mainWindow.UpdateFlag = False
        loclist.selectionModel().clearSelection()
        if self in globals.Area.locations:
            globals.Area.locations.remove(self)
        if self.scene() is not None:
            self.scene().update(self.x(), self.y(), self.BoundingRect.width(), self.BoundingRect.height())


class SpriteItem(LevelEditorItem):
    """
    Level editor item that represents a sprite
    """
    BoundingRect = QtCore.QRectF(0, 0, globals.TileWidth, globals.TileWidth)
    SelectionRect = QtCore.QRectF(0, 0, globals.TileWidth - 1, globals.TileWidth - 1)

    customIcon = None
    iconSpan = (1, 1)  # tiles (columns, rows) a patch icon replacing the ID box covers
    iconAnchor = None  # a Y0MI_ icon's placement, (up, right, centreV, centreH), see spriteicons
    iconReplacesImage = False  # the icon is for this exact data, drawn instead of the sprite image

    def __init__(self, type, x, y, data, layer=0, initialState=0):
        """
        Creates a sprite with specific data
        """
        super().__init__()
        self.setZValue(26000)

        self.font = globals.NumberFont
        self.type = type
        self.objx = x
        self.objy = y
        self.spritedata = data
        self.layer = layer
        self.initialState = initialState
        self.zoneID = -1
        self.listitem = None
        self.LevelRect = QtCore.QRectF(self.objx / 16, self.objy / 16, globals.TileWidth / 16, globals.TileWidth / 16)
        self.ChangingPos = False

        SLib.SpriteImage.loadImages()
        self.ImageObj = SLib.SpriteImage(self)

        self.InitializeSprite()

        self.setFlag(self.ItemIsMovable, not globals.SpritesFrozen)
        self.setFlag(self.ItemIsSelectable, not globals.SpritesFrozen)

        globals.DirtyOverride += 1
        if globals.SpriteImagesShown:
            self.setPos(
                (self.objx + self.ImageObj.xOffset) * (globals.TileWidth / 16),
                (self.objy + self.ImageObj.yOffset) * (globals.TileWidth / 16),
            )
        else:
            self.setPos(
                self.objx * (globals.TileWidth / 16),
                self.objy * (globals.TileWidth / 16),
            )
        globals.DirtyOverride -= 1

        self.setVisible(globals.SpritesShown)

    def SetType(self, type):
        """
        Sets the type of the sprite
        """
        self.type = type
        self.InitializeSprite()

    def ListString(self):
        """
        Returns a string that can be used to describe the sprite in a list
        """
        from .misc import extract_field_value

        baseString = '[name] (at [x], [y]'.replace('[name]', f'{self.type}: {self.name}').replace('[x]', str(self.objx)).replace('[y]', str(self.objy))

        # ID fields — use the per-sprite field definitions from spritedata.xml
        # so bit positions are exact and coverage is complete.
        SHOW_ID_TYPES = frozenset(('event', 'movement', 'location', 'coin'))
        sdef = (globals.Sprites[self.type]
                if (isinstance(self.type, int) and globals.Sprites is not None
                    and 0 <= self.type < len(globals.Sprites))
                else globals.CustomSpriteDefinitions.get(self.type)
                if isinstance(self.type, str) else None)
        if sdef is not None:
            for f in sdef.fields:
                if f[0] != 2:            # value fields only
                    continue
                id_type = f[5] if len(f) > 5 else None
                if id_type not in SHOW_ID_TYPES:
                    continue
                val = extract_field_value(self.spritedata, f[2])
                if val != 0:
                    baseString += ', %s: %d' % (f[1], val)

        # Star Coin number and Clam are structural indicators, not ID fields.
        StarCoinNumbers = set(globals.SpriteListData[4])
        Clam            = set(globals.SpriteListData[17])
        if self.type in StarCoinNumbers:
            number = (self.spritedata[4] & 15) + 1
            baseString += ', Star Coin [num]'.replace('[num]', str(number))
        elif self.type in Clam and (self.spritedata[5] & 15) == 1:
            baseString += ', Star Coin 1'

        baseString += ')'  # ')'
        return baseString

    def __lt__(self, other):
        # Sort by objx, then objy, then sprite type
        def score(sprite):
            type_key = (1, sprite.type) if isinstance(sprite.type, str) else (0, int(sprite.type))
            return sprite.objx, sprite.objy, type_key

        return score(self) < score(other)

    def InitializeSprite(self):
        """
        Initializes sprite and creates any auxiliary objects needed
        """
        type = self.type

        # Resolve name from Sprites[] (int) or CustomSpriteDefinitions (str)
        try:
            self.name = globals.Sprites[type].name
        except (TypeError, IndexError, AttributeError):
            try:
                self.name = globals.CustomSpriteDefinitions[type].name
            except (KeyError, TypeError, AttributeError):
                self.name = 'UNKNOWN'

        self.setToolTip('<b>Actor [type]:</b><br>[name]'.replace('[type]', str(type)).replace('[name]', str(self.name)))
        self.UpdateListItem()

        self.customIcon = None
        imgs = globals.gamedef.getImageClasses()
        if type in imgs:
            self.setImageObj(imgs[type])
        elif self.updateCustomIcon():
            self.UpdateRects()

    def updateCustomIcon(self):
        """
        The patch icon drawn for this actor (see spriteicons): for an actor with a sprite
        image, only an icon for its exact data (icons/<id>-<raw data>.png), drawn instead
        of the image; for one without, that or icons/<id>.png, drawn instead of the ID box.
        Either way it covers the actor's tile, or N tiles across (or up) when the PNG is
        exactly N times wider (or taller) than it is tall (or wide), see spriteicons.tileSpan
        and iconRect. Loaded at twice the drawn size so it stays sharp when zoomed in.
        Returns True if it changed.
        """
        from . import spriteicons
        hasImage = self.type in globals.gamedef.getImageClasses()
        icon = spriteicons.levelIcon(self.type, int(globals.TileWidth * 2), self.spritedata,
                                     exactOnly=hasImage, tiled=True)
        cols, rows, anchor = spriteicons.levelIconLayout(self.type, self.spritedata, exactOnly=hasImage)
        span = (cols, rows)
        changed = (icon is not self.customIcon or span != self.iconSpan or anchor != self.iconAnchor
                   or self.iconReplacesImage != (hasImage and icon is not None))
        self.customIcon = icon
        self.iconSpan = span
        self.iconAnchor = anchor
        self.iconReplacesImage = hasImage and icon is not None
        return changed

    def drawIcon(self, painter, rect):
        """Draws the custom icon fitted (keeping its shape, unless it's a Y0MI_ one) and centred in rect."""
        icon = self.customIcon
        mode = Qt.IgnoreAspectRatio if self.iconAnchor is not None else Qt.KeepAspectRatio
        fit = QtCore.QSizeF(icon.size()).scaled(rect.size(), mode)
        target = QtCore.QRectF(QtCore.QPointF(0, 0), fit)
        target.moveCenter(rect.center())
        painter.setRenderHint(QtGui.QPainter.SmoothPixmapTransform)
        painter.drawPixmap(target, icon, QtCore.QRectF(icon.rect()))

    def setImageObj(self, obj):
        """
        Sets a new sprite image object for this SpriteItem
        """
        for auxObj in self.ImageObj.aux:
            if auxObj.scene() is None: continue
            auxObj.scene().removeItem(auxObj)

        self.setZValue(26000)
        self.resetTransform()

        imgs = globals.gamedef.getImageClasses()
        if (self.type in imgs) and (self.type not in SLib.SpriteImagesLoaded):
            imgs[self.type].loadImages()
            SLib.SpriteImagesLoaded.add(self.type)

        self.ImageObj = obj(self) if obj else SLib.SpriteImage(self)

        # show auxiliary objects properly
        for aux in self.ImageObj.aux:
            aux.setVisible(globals.SpriteImagesShown)

        self.UpdateDynamicSizing()

    def UpdateDynamicSizing(self):
        """
        Updates the sizes for dynamically sized sprites
        """
        CurrentRect = self.sceneBoundingRect()
        CurrentAuxRects = [auxObj.sceneBoundingRect() for auxObj in self.ImageObj.aux]

        self.ImageObj.dataChanged()

        # An icon can be for one setting of the actor (icons/<id>-<raw data>.png); worked
        # out after the image, whose size it's drawn at
        if self.updateCustomIcon() and not globals.SpriteImagesShown:
            self.UpdateRects()

        if globals.SpriteImagesShown:
            self.UpdateRects()
            self.ChangingPos = True
            self.setPos(
                (self.objx + self.ImageObj.xOffset) * (globals.TileWidth / 16),
                (self.objy + self.ImageObj.yOffset) * (globals.TileWidth / 16),
            )
            self.ChangingPos = False

        if self.scene() is not None:
            # Update the scene at the previous location
            self.scene().update(CurrentRect)
            for auxUpdateRect in CurrentAuxRects:
                self.scene().update(auxUpdateRect)

            # Update the scene at the current location
            self.scene().update(self.sceneBoundingRect())

    def UpdateRects(self):
        """
        Creates all the rectangles for the sprite
        """
        self.prepareGeometryChange()
        boundingRect = self.ImageObj.spritebox.BoundingRect

        if globals.SpriteImagesShown:
            selectionWidth = self.ImageObj.width * (globals.TileWidth / 16)
            selectionHeight = self.ImageObj.height * (globals.TileWidth / 16)

            boundingRect |= QtCore.QRectF(0, 0, selectionWidth, selectionHeight)

            # A game model (View > Show Game Models) can reach past the image
            modelRect = spritemodels.spriteRect(self)
            if modelRect is not None:
                boundingRect = boundingRect | modelRect

        else:
            selectionWidth = selectionHeight = globals.TileWidth

        # SelectionRect: Used to determine the size of the
        # "this sprite is selected" translucent white box that
        # appears when a sprite with an image is selected.
        self.SelectionRect = QtCore.QRectF(0, 0, selectionWidth, selectionHeight)

        # BoundingRect: The sprite can only paint within this area.
        self.BoundingRect = boundingRect

        # An icon for this setting of the actor takes the sprite image's place (and its aux)
        replaced = self.iconReplacesImage and globals.SpriteImagesShown
        if replaced:
            self.SelectionRect = self.BoundingRect = self.iconRect()

        LevelRect = self.sceneBoundingRect()
        if globals.SpriteImagesShown and not replaced:
            for auxObj in self.ImageObj.aux:
                LevelRect |= auxObj.sceneBoundingRect()

        # LevelRect: Used by the Level Overview to determine
        # the size and position of the sprite in the level.
        # Measured in blocks.
        self.LevelRect = QtCore.QRectF(
            LevelRect.x() / globals.TileWidth,
            LevelRect.y() / globals.TileWidth,
            LevelRect.width() / globals.TileWidth,
            LevelRect.height() / globals.TileWidth,
        )

        # A wide or tall icon covers more tiles than the box (all of them take clicks, see shape)
        if self.showsCustomIcon() and not replaced:
            self.BoundingRect = boundingRect | self.iconRect()

    def getFullRect(self):
        """
        Returns a rectangle that contains the sprite and all
        auxiliary objects.
        """
        self.UpdateRects()

        br = self.sceneBoundingRect()
        for aux in self.ImageObj.aux:
            br |= aux.sceneBoundingRect()

        return br

    def itemChange(self, change, value):
        """
        Makes sure positions don't go out of bounds and updates them as necessary
        """

        if change == QtWidgets.QGraphicsItem.ItemPositionChange:
            if self.scene() is None: return value
            if self.ChangingPos: return value

            tileWidthMult = globals.TileWidth / 16

            if globals.SpriteImagesShown:
                xOffset, xOffsetAdjusted = self.ImageObj.xOffset, self.ImageObj.xOffset * tileWidthMult
                yOffset, yOffsetAdjusted = self.ImageObj.yOffset, self.ImageObj.yOffset * tileWidthMult
            else:
                xOffset, xOffsetAdjusted = 0, 0
                yOffset, yOffsetAdjusted = 0, 0

            # Snap to 1x1
            newpos = value
            newpos.setX(int((newpos.x() + tileWidthMult / 2 - xOffsetAdjusted) / tileWidthMult) * tileWidthMult + xOffsetAdjusted)
            newpos.setY(int((newpos.y() + tileWidthMult / 2 - yOffsetAdjusted) / tileWidthMult) * tileWidthMult + yOffsetAdjusted)

            # Snap even further if Alt isn't held
            if not (globals.OverrideSnapping or QtWidgets.QApplication.keyboardModifiers() == Qt.AltModifier):
                objectsSelected = any([isinstance(thing, ObjectItem) for thing in globals.mainWindow.CurrentSelection])
                if not objectsSelected and self.isSelected() and len(globals.mainWindow.CurrentSelection) > 1:
                    # Move in sync by snapping to block halves (8x8)
                    old_x, old_y = self.objx * tileWidthMult, self.objy * tileWidthMult
                    new_x, new_y = newpos.x() - xOffsetAdjusted, newpos.y() - yOffsetAdjusted
                    delta_x, delta_y = new_x - old_x, new_y - old_y
                    newpos.setX(old_x + int(copysign((abs(delta_x) + globals.TileWidth / 4) / (globals.TileWidth // 2), delta_x)) * (globals.TileWidth // 2) + xOffsetAdjusted)
                    newpos.setY(old_y + int(copysign((abs(delta_y) + globals.TileWidth / 4) / (globals.TileWidth // 2), delta_y)) * (globals.TileWidth // 2) + yOffsetAdjusted)
                elif objectsSelected and self.isSelected():
                    # Objects are selected, too; move in sync by snapping to whole blocks (16x16)
                    old_x, old_y = self.objx * tileWidthMult, self.objy * tileWidthMult
                    new_x, new_y = newpos.x() - xOffsetAdjusted, newpos.y() - yOffsetAdjusted
                    delta_x, delta_y = new_x - old_x, new_y - old_y
                    newpos.setX(old_x + int(copysign((abs(delta_x) + (globals.TileWidth // 2)) / globals.TileWidth, delta_x)) * globals.TileWidth + xOffsetAdjusted)
                    newpos.setY(old_y + int(copysign((abs(delta_y) + (globals.TileWidth // 2)) / globals.TileWidth, delta_y)) * globals.TileWidth + yOffsetAdjusted)
                else:
                    # Snap to 8x8
                    newpos.setX(int(int((newpos.x() + (globals.TileWidth / 4) - xOffsetAdjusted) / (globals.TileWidth // 2)) * (
                    globals.TileWidth // 2)) + xOffsetAdjusted)
                    newpos.setY(int(int((newpos.y() + (globals.TileWidth / 4) - yOffsetAdjusted) / (globals.TileWidth // 2)) * (
                    globals.TileWidth // 2)) + yOffsetAdjusted)

            x = newpos.x()
            y = newpos.y()

            # don't let it get out of the boundaries
            if x < xOffset * tileWidthMult: newpos.setX(xOffset * tileWidthMult)
            if x > 1023 * globals.TileWidth + xOffset * tileWidthMult: newpos.setX(1023 * globals.TileWidth + xOffset * tileWidthMult)
            if y < yOffset * tileWidthMult: newpos.setY(yOffset * tileWidthMult)
            if y > 511 * globals.TileWidth + yOffset * tileWidthMult: newpos.setY(511 * globals.TileWidth + yOffset * tileWidthMult)

            # update the data
            x = int(newpos.x() / tileWidthMult - xOffset)
            y = int(newpos.y() / tileWidthMult - yOffset)

            if x != self.objx or y != self.objy:
                # oldrect = self.BoundingRect
                # oldrect.translate(self.objx*(globals.TileWidth/16), self.objy*(globals.TileWidth/16))
                # updRect = QtCore.QRectF(self.x(), self.y(), self.BoundingRect.width(), self.BoundingRect.height())
                # self.scene().update(updRect.united(oldrect))
                self.scene().update(self.sceneBoundingRect())

                self.LevelRect.moveTo((x + xOffset) / 16, (y + yOffset) / 16)

                for auxObj in self.ImageObj.aux:
                    auxUpdRect = QtCore.QRectF(
                        self.x() + auxObj.x(),
                        self.y() + auxObj.y(),
                        auxObj.BoundingRect.width(),
                        auxObj.BoundingRect.height(),
                    )
                    self.scene().update(auxUpdRect)

                self.scene().update(
                    self.x() + self.ImageObj.spritebox.BoundingRect.topLeft().x(),
                    self.y() + self.ImageObj.spritebox.BoundingRect.topLeft().y(),
                    self.ImageObj.spritebox.BoundingRect.width(),
                    self.ImageObj.spritebox.BoundingRect.height(),
                )

                oldx = self.objx
                oldy = self.objy
                self.objx = x
                self.objy = y
                if self.positionChanged is not None:
                    self.positionChanged(self, oldx, oldy, x, y)

                self.ImageObj.positionChanged()

                SetDirty()

            return newpos

        return QtWidgets.QGraphicsItem.itemChange(self, change, value)

    def setNewObjPos(self, newobjx, newobjy):
        """
        Sets a new position, through objx and objy
        """
        self.objx, self.objy = newobjx, newobjy
        if globals.SpriteImagesShown:
            self.setPos((newobjx + self.ImageObj.xOffset) * (globals.TileWidth / 16), (newobjy + self.ImageObj.yOffset) * (globals.TileWidth / 16))
        else:
            self.setPos(newobjx * (globals.TileWidth / 16), newobjy * (globals.TileWidth / 16))

    def mousePressEvent(self, event):
        """
        Overrides mouse pressing events if needed for cloning
        """
        if event.button() != Qt.LeftButton or QtWidgets.QApplication.keyboardModifiers() != Qt.ControlModifier:
            if not globals.SpriteImagesShown:
                oldpos = (self.objx, self.objy)

            LevelEditorItem.mousePressEvent(self, event)

            if not globals.SpriteImagesShown:
                self.setNewObjPos(*oldpos)

            return

        newitem = SpriteItem(self.type, self.objx, self.objy, self.spritedata, self.layer, self.initialState)

        from . import widgets
        newitem.listitem = widgets.ListWidgetItem_SortsByOther(newitem, newitem.ListString())
        del widgets

        globals.mainWindow.spriteList.addItem(newitem.listitem)
        globals.Area.sprites.append(newitem)

        globals.mainWindow.scene.addItem(newitem)
        globals.mainWindow.scene.clearSelection()

        self.setSelected(True)

        newitem.UpdateListItem()
        SetDirty()

    def nearestZone(self, obj=False, zonelist=None):
        """
        Calls a modified MapPositionToZoneID (if obj = True, it returns the actual ZoneItem object)
        """
        if zonelist is None:
            if not hasattr(globals.Area, 'zones'):
                return None if obj else -1

            zonelist = globals.Area.zones

        id = SLib.MapPositionToZoneID(zonelist, self.objx, self.objy)
        if id == -1:
            return None if obj else -1

        zone = zonelist[id]
        return zone if obj else zone.id

    def updateScene(self):
        """
        Calls self.scene().update()
        """
        # Some of the more advanced painters need to update the whole scene
        # and this is a convenient way to do it:
        # self.parent.updateScene()
        if self.scene() is not None: self.scene().update()

    def showsCustomIcon(self, overrideGlobals=False):
        """True if a patch icon is drawn instead of the ID box (sprite images shown)."""
        return (self.customIcon is not None and (globals.SpriteImagesShown or overrideGlobals)
                and self.ImageObj.spritebox.shown)

    def drawsIcon(self):
        """True if a patch icon is drawn, instead of the ID box or the sprite image."""
        return self.iconReplacesImage and globals.SpriteImagesShown or self.showsCustomIcon()

    def iconRect(self):
        """
        Where the icon is drawn: iconSpan tiles with the actor's own tile at the bottom
        middle, so a wide or big icon grows to each side and up, and a tall one up. A Y0MI_
        icon is placed as its name says (iconAnchor): up or down, right or left of the
        actor's tile, or centred on it (by half tiles if need be).
        """
        if self.iconReplacesImage:
            # The item's origin is the sprite image's corner, offset from the actor's tile
            scale = globals.TileWidth / 16
            tile = QtCore.QRectF(-self.ImageObj.xOffset * scale, -self.ImageObj.yOffset * scale,
                                 globals.TileWidth, globals.TileWidth)
        else:
            tile = self.ImageObj.spritebox.BoundingRect
        cols, rows = self.iconSpan
        width, height = tile.width() * cols, tile.height() * rows
        if self.iconAnchor is None:
            return QtCore.QRectF(tile.center().x() - width / 2, tile.bottom() - height, width, height)

        up, right, centreV, centreH = self.iconAnchor
        if centreH:
            x = tile.center().x() - width / 2
        elif right:
            x = tile.left()
        else:
            x = tile.right() - width
        if centreV:
            y = tile.center().y() - height / 2
        elif up:
            y = tile.bottom() - height
        else:
            y = tile.top()
        return QtCore.QRectF(x, y, width, height)

    def shape(self):
        """With an icon, the whole icon is clicked and rubber-band selected, like a sprite image."""
        if self.drawsIcon():
            path = QtGui.QPainterPath()
            path.addRect(self.iconRect())
            return path
        return super().shape()

    def paint(self, painter, option=None, widget=None, overrideGlobals=False):
        """
        Paints the sprite
        """

        # Setup stuff
        if option is not None:
            painter.setClipRect(option.exposedRect)
            painter.setRenderHint(QtGui.QPainter.Antialiasing)

        # Turn aux things on or off (an icon for this setting of the actor replaces them too)
        for aux in self.ImageObj.aux:
            aux.setVisible(globals.SpriteImagesShown and not self.iconReplacesImage)

        # Default spritebox
        drawSpritebox = True
        spriteboxRect = QtCore.QRectF(1, 1, globals.TileWidth - 2, globals.TileWidth - 2)

        if globals.SpriteImagesShown or overrideGlobals:
            if self.iconReplacesImage:
                self.drawIcon(painter, self.iconRect())
            elif not spritemodels.paintSprite(self, painter):
                self.ImageObj.paint(painter)

            drawSpritebox = self.ImageObj.spritebox.shown

            # Draw the selected-sprite-image overlay box
            if self.isSelected() and (not drawSpritebox or self.ImageObj.size != (16, 16)):
                painter.setPen(QtGui.QPen(globals.theme.color('sprite_lines_s'), 1, Qt.DotLine))
                painter.drawRect(self.SelectionRect)
                painter.fillRect(self.SelectionRect, globals.theme.color('sprite_fill_s'))

            # Determine the spritebox position
            if drawSpritebox:
                spriteboxRect = self.ImageObj.spritebox.RoundedRect

        # A patch icon replaces the box; when selected, the box is outlined over it
        if drawSpritebox and self.showsCustomIcon(overrideGlobals):
            self.drawIcon(painter, self.iconRect())
            if self.isSelected():
                # See-through fill, so the icon stays visible (themes' box fill can be opaque)
                fill = QtGui.QColor(globals.theme.color('spritebox_fill_s'))
                fill.setAlpha(min(fill.alpha(), 90))
                painter.setBrush(QtGui.QBrush(fill))
                painter.setPen(QtGui.QPen(globals.theme.color('spritebox_lines_s'), 1 / 24 * globals.TileWidth))
                painter.drawRoundedRect(spriteboxRect, 4, 4)
            drawSpritebox = False

        # Draw the spritebox if applicable
        if drawSpritebox:
            if self.isSelected():
                painter.setBrush(QtGui.QBrush(globals.theme.color('spritebox_fill_s')))
                painter.setPen(QtGui.QPen(globals.theme.color('spritebox_lines_s'), 1 / 24 * globals.TileWidth))
            else:
                painter.setBrush(QtGui.QBrush(globals.theme.color('spritebox_fill')))
                painter.setPen(QtGui.QPen(globals.theme.color('spritebox_lines'), 1 / 24 * globals.TileWidth))
            painter.drawRoundedRect(spriteboxRect, 4, 4)

            painter.setFont(self.font)
            painter.drawText(spriteboxRect, Qt.AlignCenter, str(self.type))

    def scene(self):
        """
        Solves a small bug
        """
        return globals.mainWindow.scene

    def delete(self):
        """
        Delete the sprite from the level
        """
        self.ImageObj.delete()
        sprlist = globals.mainWindow.spriteList
        globals.mainWindow.UpdateFlag = True
        sprlist.takeItem(sprlist.row(self.listitem))
        globals.mainWindow.UpdateFlag = False
        sprlist.selectionModel().clearSelection()
        if self in globals.Area.sprites:
            globals.Area.sprites.remove(self)
        # self.scene().update(self.x(), self.y(), self.BoundingRect.width(), self.BoundingRect.height())
        if self.scene() is not None:
            self.scene().update()  # The zone painters need for the whole thing to update


class EntranceItem(LevelEditorItem):
    """
    Level editor item that represents an entrance
    """
    BoundingRect = QtCore.QRectF(0, 0, globals.TileWidth, globals.TileWidth)
    RoundedRect = QtCore.QRectF(1, 1, globals.TileWidth - 2, globals.TileWidth - 2)
    EntranceImages = None

    class AuxEntranceItem(QtWidgets.QGraphicsItem):
        """
        Auxiliary item for drawing entrance things
        """
        BoundingRect = QtCore.QRectF(0, 0, globals.TileWidth, globals.TileWidth)

        def __init__(self, parent):
            """
            Initializes the auxiliary entrance thing
            """
            super().__init__(parent)
            self.parent = parent
            self.setFlag(QtWidgets.QGraphicsItem.ItemIsMovable, False)
            self.setFlag(QtWidgets.QGraphicsItem.ItemIsSelectable, False)
            self.setFlag(QtWidgets.QGraphicsItem.ItemStacksBehindParent, True)
            self.setParentItem(parent)
            self.hover = False

        def TypeChange(self):
            """
            Handles type changes to the entrance
            """
            if self.parent.enttype == 20:
                # Jumping facing right
                self.setPos(0, -11.5 * globals.TileWidth)
                self.BoundingRect = QtCore.QRectF(0, 0, 4.0833333 * globals.TileWidth, 12.5 * globals.TileWidth)
            elif self.parent.enttype == 21:
                # Vine
                self.setPos(-0.5 * globals.TileWidth, -10 * globals.TileWidth)
                self.BoundingRect = QtCore.QRectF(0, 0, 2 * globals.TileWidth, 29 * globals.TileWidth)
            else:
                self.setPos(0, 0)
                self.BoundingRect = QtCore.QRectF(0, 0, globals.TileWidth, globals.TileWidth)

        def paint(self, painter, option, widget):
            """
            Paints the entrance aux
            """

            painter.setClipRect(option.exposedRect)
            painter.setRenderHint(QtGui.QPainter.Antialiasing)

            if self.parent.enttype == 20:
                # Jumping facing right

                path = QtGui.QPainterPath(QtCore.QPointF(globals.TileWidth / 2, 11.5 * globals.TileWidth))
                path.cubicTo(QtCore.QPointF(globals.TileWidth * 5 / 3, -globals.TileWidth),
                             QtCore.QPointF(2.0833333 * globals.TileWidth, -globals.TileWidth),
                             QtCore.QPointF(2.5 * globals.TileWidth, globals.TileWidth * 3 / 2))
                path.lineTo(QtCore.QPointF(4 * globals.TileWidth, 12.5 * globals.TileWidth))

                painter.setPen(SLib.OutlinePen)
                painter.drawPath(path)

            elif self.parent.enttype == 21:
                # Vine

                # Draw the top half
                painter.setOpacity(1)
                painter.drawPixmap(0, 0, SLib.ImageCache['VineTop'])
                painter.drawTiledPixmap(globals.TileWidth // 2, globals.TileWidth * 2, globals.TileWidth, 7 * globals.TileWidth,
                                        SLib.ImageCache['VineMid'])
                # Draw the bottom half
                # This is semi-transparent because you can't interact with it.
                painter.setOpacity(0.5)
                painter.drawTiledPixmap(globals.TileWidth // 2, globals.TileWidth * 9, globals.TileWidth, 19 * globals.TileWidth,
                                        SLib.ImageCache['VineMid'])
                painter.drawPixmap(globals.TileWidth // 2, 28 * globals.TileWidth, SLib.ImageCache['VineBtm'])

            elif self.parent.enttype == 24:
                # Jumping facing left

                path = QtGui.QPainterPath(QtCore.QPointF(3.5833333 * globals.TileWidth, 11.5 * globals.TileWidth))
                path.cubicTo(QtCore.QPointF(2.41666666 * globals.TileWidth, -globals.TileWidth),
                             QtCore.QPointF(globals.TileWidth / 2, -globals.TileWidth),
                             QtCore.QPointF(1.58333333 * globals.TileWidth, globals.TileWidth * 3 / 2))
                path.lineTo(QtCore.QPointF(globals.TileWidth / 12, globals.TileWidth * 12.5))

                painter.setPen(SLib.OutlinePen)
                painter.drawPath(path)

        def boundingRect(self):
            """
            Required by Qt
            """
            return self.BoundingRect

    def __init__(self, x, y, cameraX, cameraY, id, destarea, destentrance, type, players, zone, playerDistance, settings, otherID, coinOrder,
                 pathID, pathnodeindex, transition):
        """
        Creates an entrance with specific data
        """
        if EntranceItem.EntranceImages is None:
            ei = []
            src = QtGui.QPixmap(globals.gamedef.file('entrances'))
            for i in range(17):
                ei.append(src.copy(i * globals.TileWidth, 0, globals.TileWidth, globals.TileWidth))
            EntranceItem.EntranceImages = ei

        super().__init__()

        self.font = globals.NumberFont
        self.objx = x
        self.objy = y
        self.camerax = cameraX
        self.cameray = cameraY
        self.entid = id
        self.destarea = destarea
        self.destentrance = destentrance
        self.enttype = type
        self.players = players
        self.entzone = zone
        self.playerDistance = playerDistance
        self.entsettings = settings
        self.otherID = otherID
        self.coinOrder = coinOrder
        self.pathID = pathID
        self.pathnodeindex = pathnodeindex
        self.transition = transition
        self.listitem = None
        self.LevelRect = QtCore.QRectF(self.objx / 16, self.objy / 16, 1, 1)

        self.setFlag(self.ItemIsMovable, not globals.EntrancesFrozen)
        self.setFlag(self.ItemIsSelectable, not globals.EntrancesFrozen)

        globals.DirtyOverride += 1
        self.setPos(int(x * globals.TileWidth / 16), int(y * globals.TileWidth / 16))
        globals.DirtyOverride -= 1

        self.aux = self.AuxEntranceItem(self)

        self.setZValue(27000)
        self.UpdateTooltip()
        self.TypeChange()

    def UpdateTooltip(self):
        """
        Updates the entrance object's tooltip
        """
        if self.enttype >= len(globals.EntranceTypeNames):
            name = 'Unknown'
        else:
            name = globals.EntranceTypeNames[self.enttype]

        if (self.entsettings & 0x80) != 0:
            destination = '(cannot be entered)'
        else:
            if self.destarea == 0:
                destination = '(arrives at entrance [id] in this area)'.replace('[id]', str(self.destentrance))
            else:
                destination = '(arrives at entrance [id] in area <area])'.replace('[id]', str(self.destentrance)).replace('[area]', str(self.destarea))

        self.name = name
        self.destination = destination
        self.setToolTip('<b>Entrance [ent]:</b><br>Type: [type]<br><i>[dest]</i>'.replace('[ent]', str(self.entid)).replace('[type]', str(name)).replace('[dest]', str(destination)))

    def ListString(self):
        """
        Returns a string that can be used to describe the entrance in a list
        """
        if self.enttype >= len(globals.EntranceTypeNames):
            name = 'Unknown'
        else:
            name = globals.EntranceTypeNames[self.enttype]

        if (self.entsettings & 0x80) != 0:
            return '[id]: [name] (cannot be entered) at [x], [y]'.replace('[id]', str(self.entid)).replace('[name]', str(name)).replace('[x]', str(self.objx)).replace('[y]', str(self.objy))
        else:
            return '[id]: [name] (enterable) at [x], [y]'.replace('[id]', str(self.entid)).replace('[name]', str(name)).replace('[x]', str(self.objx)).replace('[y]', str(self.objy))

    def __lt__(self, other):
        return self.entid < other.entid

    def TypeChange(self):
        """
        Handles the entrance's type changing
        """

        # Determine the size and position of the entrance
        x, y, w, h = 0, 0, 1, 1
        if self.enttype in (3, 4):
            # Vertical pipe
            w = 2
        elif self.enttype in (5, 6):
            # Horizontal pipe
            h = 2

        # Now make the rects
        self.RoundedRect = QtCore.QRectF(x * globals.TileWidth + 1, y * globals.TileWidth + 1, w * globals.TileWidth - 2, h * globals.TileWidth - 2)
        self.BoundingRect = QtCore.QRectF(x * globals.TileWidth, y * globals.TileWidth, w * globals.TileWidth, h * globals.TileWidth)

        # Update the aux thing
        self.aux.TypeChange()

    def paint(self, painter, option, widget):
        """
        Paints the entrance
        """
        painter.setClipRect(option.exposedRect)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        if self.isSelected():
            painter.setBrush(QtGui.QBrush(globals.theme.color('entrance_fill_s')))
            painter.setPen(QtGui.QPen(globals.theme.color('entrance_lines_s'), 1 / 24 * globals.TileWidth))
        else:
            painter.setBrush(QtGui.QBrush(globals.theme.color('entrance_fill')))
            painter.setPen(QtGui.QPen(globals.theme.color('entrance_lines'), 1 / 24 * globals.TileWidth))

        self.TypeChange()
        painter.drawRoundedRect(self.RoundedRect, 4, 4)

        icontype = 0
        enttype = self.enttype
        if enttype == 0 or enttype == 1: icontype = 1  # normal
        if enttype == 2: icontype = 2  # door exit
        if enttype == 3: icontype = 3  # pipe up
        if enttype == 4: icontype = 4  # pipe down
        if enttype == 5: icontype = 5  # pipe left
        if enttype == 6: icontype = 6  # pipe right
        if enttype == 8: icontype = 11  # ground pound
        if enttype == 9: icontype = 12  # sliding
        # 0F/15 is unknown?
        if enttype == 16: icontype = 7  # mini pipe up
        if enttype == 17: icontype = 8  # mini pipe down
        if enttype == 18: icontype = 9  # mini pipe left
        if enttype == 19: icontype = 10  # mini pipe right
        if enttype == 20: icontype = 14  # jump out facing right
        if enttype == 21: icontype = 16  # vine entrance
        if enttype == 23: icontype = 13  # boss battle entrance
        if enttype == 24: icontype = 15  # jump out facing left

        painter.drawPixmap(0, 0, EntranceItem.EntranceImages[icontype])

        painter.setFont(self.font)
        margin = globals.TileWidth / 10
        painter.drawText(QtCore.QRectF(margin, margin, globals.TileWidth / 2 - margin, globals.TileWidth / 2 - margin), Qt.AlignCenter,
                         str(self.entid))

    def delete(self):
        """
        Delete the entrance from the level
        """
        elist = globals.mainWindow.entranceList
        globals.mainWindow.UpdateFlag = True
        elist.takeItem(elist.row(self.listitem))
        globals.mainWindow.UpdateFlag = False
        elist.selectionModel().clearSelection()
        if self in globals.Area.entrances:
            globals.Area.entrances.remove(self)
        if self.scene() is not None:
            self.scene().update(self.x(), self.y(), self.BoundingRect.width(), self.BoundingRect.height())

    def itemChange(self, change, value):
        """
        Handle movement
        """
        if change == QtWidgets.QGraphicsItem.ItemPositionChange:
            if self.scene() is None: return value
            self.scene().update(self.aux.sceneBoundingRect())

        return super().itemChange(change, value)

    def getFullRect(self):
        """
        Returns a rectangle that contains the entrance and any
        auxiliary objects.
        """

        br = self.BoundingRect.translated(
            self.x(),
            self.y(),
        )
        br = br.united(
            self.aux.BoundingRect.translated(
                self.aux.x() + self.x(),
                self.aux.y() + self.y(),
            )
        )

        return br


class PathItem(LevelEditorItem):
    """
    Level editor item that represents a path node
    """
    BoundingRect = QtCore.QRectF(0, 0, globals.TileWidth, globals.TileWidth)
    SelectionRect = QtCore.QRectF(0, 0, globals.TileWidth, globals.TileWidth)
    RoundedRect = QtCore.QRectF(1, 1, globals.TileWidth - 2, globals.TileWidth - 2)

    def __init__(self, objx, objy, pathinfo, nodeinfo, unk1, unk2, unk3,
                 unk4):  # no idea what the unknowns are, so...placeholders!
        """
        Creates a path node with specific data
        """

        super().__init__()

        self.font = globals.NumberFont
        self.objx = objx
        self.objy = objy
        self.unk1 = unk1
        self.unk2 = unk2
        self.unk3 = unk3
        self.unk4 = unk4
        self.pathid = pathinfo['id']
        self.nodeid = pathinfo['nodes'].index(nodeinfo)
        self.pathinfo = pathinfo
        self.nodeinfo = nodeinfo
        self.listitem = None
        self.LevelRect = (QtCore.QRectF(self.objx / 16, self.objy / 16, globals.TileWidth / 16, globals.TileWidth / 16))
        self.setFlag(self.ItemIsMovable, not globals.PathsFrozen)
        self.setFlag(self.ItemIsSelectable, not globals.PathsFrozen)

        globals.DirtyOverride += 1
        self.setPos(int(objx * globals.TileWidth / 16), int(objy * globals.TileWidth / 16))
        globals.DirtyOverride -= 1

        self.setZValue(25003)
        self.UpdateTooltip()

        self.setVisible(globals.PathsShown)

        # now that we're inited, set
        self.nodeinfo['graphicsitem'] = self

    def UpdateTooltip(self):
        """
        Updates the path object's tooltip
        """
        self.setToolTip('<b>Path [path]</b><br>Node [node]'.replace('[path]', str(self.pathid)).replace('[node]', str(self.nodeid)))

    def ListString(self):
        """
        Returns a string that can be used to describe the path in a list
        """
        return 'Path [path], Node [node]'.replace('[path]', str(self.pathid)).replace('[node]', str(self.nodeid))

    def __lt__(self, other):
        return (self.pathid, self.nodeid) < (other.pathid, other.nodeid)

    def updatePos(self):
        """
        Our x/y was changed, update pathinfo
        """
        self.pathinfo['nodes'][self.nodeid]['x'] = self.objx
        self.pathinfo['nodes'][self.nodeid]['y'] = self.objy

    def updateId(self):
        """
        Path was changed, find our new nodeid
        """
        # called when 1. add node 2. delete node 3. change node order
        # hacky code but it works. considering how pathnodes are stored.
        self.nodeid = self.pathinfo['nodes'].index(self.nodeinfo)
        self.UpdateTooltip()
        self.UpdateListItem()

        # if node doesn't exist, let Miyamoto implode!

    def paint(self, painter, option, widget):
        """
        Paints the path
        """
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setClipRect(option.exposedRect)

        if self.isSelected():
            painter.setBrush(QtGui.QBrush(globals.theme.color('path_fill_s')))
            painter.setPen(QtGui.QPen(globals.theme.color('path_lines_s'), 1 / 24 * globals.TileWidth))
        else:
            painter.setBrush(QtGui.QBrush(globals.theme.color('path_fill')))
            painter.setPen(QtGui.QPen(globals.theme.color('path_lines'), 1 / 24 * globals.TileWidth))
        painter.drawRoundedRect(self.RoundedRect, 4, 4)

        painter.setFont(self.font)
        margin = globals.TileWidth / 10
        painter.drawText(QtCore.QRectF(margin, margin, globals.TileWidth / 2 - margin, globals.TileWidth / 2 - margin), Qt.AlignCenter,
                         str(self.pathid))
        painter.drawText(QtCore.QRectF(margin, globals.TileWidth / 2, globals.TileWidth / 2 - margin, globals.TileWidth / 2 - margin),
                         Qt.AlignCenter, str(self.nodeid))

    def delete(self):
        """
        Delete the path from the level
        """
        plist = globals.mainWindow.pathList
        globals.mainWindow.UpdateFlag = True
        plist.takeItem(plist.row(self.listitem))
        globals.mainWindow.UpdateFlag = False
        plist.selectionModel().clearSelection()
        globals.Area.paths.remove(self)
        self.pathinfo['nodes'].remove(self.nodeinfo)

        if (len(self.pathinfo['nodes']) < 1):
            globals.Area.pathdata.remove(self.pathinfo)
            self.scene().removeItem(self.pathinfo['peline'])

        # update other nodes' IDs
        for pathnode in self.pathinfo['nodes']:
            pathnode['graphicsitem'].updateId()

        if self.scene() is not None:
            self.scene().update(self.x(), self.y(), self.BoundingRect.width(), self.BoundingRect.height())



class NabbitPathItem(LevelEditorItem):
    """
    Level editor item that represents a nabbit path node
    """
    BoundingRect = QtCore.QRectF(0, 0, globals.TileWidth, globals.TileWidth)
    SelectionRect = QtCore.QRectF(0, 0, globals.TileWidth, globals.TileWidth)
    RoundedRect = QtCore.QRectF(1, 1, globals.TileWidth - 2, globals.TileWidth - 2)

    def __init__(self, objx, objy, pathinfo, nodeinfo, unk1, unk2, unk3,
                 unk4):  # no idea what the unknowns are, so...placeholders!
        """
        Creates a nabbit path node with specific data
        """

        super().__init__()

        self.font = globals.NumberFont
        self.objx = objx - 8
        self.objy = objy - 8
        self.unk1 = unk1
        self.unk2 = unk2
        self.unk3 = unk3
        self.unk4 = unk4
        self.nodeid = pathinfo['nodes'].index(nodeinfo)
        self.pathinfo = pathinfo
        self.nodeinfo = nodeinfo
        self.listitem = None
        self.LevelRect = (QtCore.QRectF(self.objx / 16, self.objy / 16, globals.TileWidth / 16, globals.TileWidth / 16))
        self.setFlag(self.ItemIsMovable, not globals.PathsFrozen)
        self.setFlag(self.ItemIsSelectable, not globals.PathsFrozen)

        globals.DirtyOverride += 1
        self.setPos(int(self.objx * globals.TileWidth / 16), int(self.objy * globals.TileWidth / 16))
        globals.DirtyOverride -= 1

        self.setZValue(25003)
        self.UpdateTooltip()

        self.setVisible(globals.PathsShown)

        # now that we're inited, set
        self.nodeinfo['graphicsitem'] = self

    def UpdateTooltip(self):
        """
        Updates the path object's tooltip
        """
        self.setToolTip('<b>Nabbit Path</b><br>Node [node]'.replace('[node]', str(self.nodeid)))

    def ListString(self):
        """
        Returns a string that can be used to describe the path in a list
        """
        return 'Nabbit Path, Node [node]'.replace('[node]', str(self.nodeid))

    def __lt__(self, other):
        return self.nodeid < other.nodeid

    def updatePos(self):
        """
        Our x/y was changed, update pathinfo
        """
        self.pathinfo['nodes'][self.nodeid]['x'] = self.objx + 8
        self.pathinfo['nodes'][self.nodeid]['y'] = self.objy + 8

    def updateId(self):
        """
        Path was changed, find our new nodeid
        """
        # called when 1. add node 2. delete node 3. change node order
        # hacky code but it works. considering how pathnodes are stored.
        self.nodeid = self.pathinfo['nodes'].index(self.nodeinfo)
        self.UpdateTooltip()
        self.UpdateListItem()

        # if node doesn't exist, let Miyamoto implode!

    def paint(self, painter, option, widget):
        """
        Paints the path
        """
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setClipRect(option.exposedRect)

        if self.isSelected():
            painter.setBrush(QtGui.QBrush(globals.theme.color('nabbit_path_fill_s')))
            painter.setPen(QtGui.QPen(globals.theme.color('nabbit_path_lines_s'), 1 / 24 * globals.TileWidth))
        else:
            painter.setBrush(QtGui.QBrush(globals.theme.color('nabbit_path_fill')))
            painter.setPen(QtGui.QPen(globals.theme.color('nabbit_path_lines'), 1 / 24 * globals.TileWidth))
        painter.drawRoundedRect(self.RoundedRect, 4, 4)

        painter.setFont(self.font)
        painter.drawText(self.RoundedRect, Qt.AlignCenter, str(self.nodeid))

    def delete(self):
        """
        Delete the path from the level
        """
        plist = globals.mainWindow.nabbitPathList
        globals.mainWindow.UpdateFlag = True
        plist.takeItem(plist.row(self.listitem))
        globals.mainWindow.UpdateFlag = False
        plist.selectionModel().clearSelection()
        globals.Area.nPaths.remove(self)
        self.pathinfo['nodes'].remove(self.nodeinfo)

        if (len(self.pathinfo['nodes']) < 1):
            globals.Area.nPathdata = []
            self.scene().removeItem(self.pathinfo['peline'])

        # update other nodes' IDs
        for pathnode in self.pathinfo['nodes']:
            pathnode['graphicsitem'].updateId()

        if self.scene() is not None:
            self.scene().update(self.x(), self.y(), self.BoundingRect.width(), self.BoundingRect.height())



class PathEditorLineItem(LevelEditorItem):
    """
    Level editor item to draw a line between two path nodes
    """
    BoundingRect = QtCore.QRectF(0, 0, 1, 1)  # compute later

    def __init__(self, nodelist):
        """
        Creates a path line with specific data
        """

        super().__init__()

        self.objx = 0
        self.objy = 0
        self.nodelist = nodelist
        self.loops = False
        self.setFlag(self.ItemIsMovable, False)
        self.setFlag(self.ItemIsSelectable, False)
        self.computeBoundRectAndPos()
        self.setZValue(25002)
        self.UpdateTooltip()

        self.setVisible(globals.PathsShown)

    def UpdateTooltip(self):
        """
        For compatibility, just in case
        """
        self.setToolTip('')

    def ListString(self):
        """
        Returns an empty string
        """
        return ''

    def nodePosChanged(self):
        self.computeBoundRectAndPos()
        scene = self.scene()
        if scene:
            scene.update()

    def computeBoundRectAndPos(self):
        xcoords = []
        ycoords = []
        for node in self.nodelist:
            xcoords.append(int(node['x']) + 8)
            ycoords.append(int(node['y']) + 8)
        
        if not xcoords:
            self.prepareGeometryChange()
            self.BoundingRect = QtCore.QRectF(0, 0, 0, 0)
            return

        self.objx = (min(xcoords) - 4)
        self.objy = (min(ycoords) - 4)

        mywidth = (8 + (max(xcoords) - self.objx)) * (globals.TileWidth / 16)
        myheight = (8 + (max(ycoords) - self.objy)) * (globals.TileWidth / 16)
        globals.DirtyOverride += 1
        self.setPos(self.objx * (globals.TileWidth / 16), self.objy * (globals.TileWidth / 16))
        globals.DirtyOverride -= 1
        self.prepareGeometryChange()
        self.BoundingRect = QtCore.QRectF(-4, -4, mywidth, myheight)

    def paint(self, painter, option, widget):
        """
        Paints the path lines
        """
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setClipRect(option.exposedRect)

        color = globals.theme.color('path_connector')
        painter.setBrush(QtGui.QBrush(color))
        painter.setPen(QtGui.QPen(color, 3 * globals.TileWidth / 24, join=Qt.RoundJoin, cap=Qt.RoundCap))

        mult = globals.TileWidth / 16
        lines = []

        snl = self.nodelist
        for j in range(len(self.nodelist)):
            if (j+1) < len(self.nodelist):
                lines.append(QtCore.QLineF(
                    float((snl[j  ]['x'] + 8) * mult) - self.x(),
                    float((snl[j  ]['y'] + 8) * mult) - self.y(),
                    float((snl[j+1]['x'] + 8) * mult) - self.x(),
                    float((snl[j+1]['y'] + 8) * mult) - self.y()))

        painter.drawLines(lines)

        painter.setPen(QtGui.QPen(color, 3 * globals.TileWidth / 24, join=Qt.RoundJoin, cap=Qt.RoundCap, style=Qt.DotLine))
        if self.loops:
            painter.drawLine(QtCore.QLineF(
                float((snl[-1]['x'] + 8) * mult) - self.x(),
                float((snl[-1]['y'] + 8) * mult) - self.y(),
                float((snl[ 0]['x'] + 8) * mult) - self.x(),
                float((snl[ 0]['y'] + 8) * mult) - self.y()))

    def delete(self):
        """
        Delete the line from the level
        """
        if self.scene() is not None:
            self.scene().update()



class NabbitPathEditorLineItem(PathEditorLineItem):
    """
    Level editor item to draw a line between two nabbit path nodes
    """
    def computeBoundRectAndPos(self):
        xcoords = []
        ycoords = []
        for node in self.nodelist:
            xcoords.append(int(node['x']))
            ycoords.append(int(node['y']))
        self.objx = (min(xcoords) - 4)
        self.objy = (min(ycoords) - 4)

        mywidth = (8 + (max(xcoords) - self.objx)) * (globals.TileWidth / 16)
        myheight = (8 + (max(ycoords) - self.objy)) * (globals.TileWidth / 16)
        globals.DirtyOverride += 1
        self.setPos(self.objx * (globals.TileWidth / 16), self.objy * (globals.TileWidth / 16))
        globals.DirtyOverride -= 1
        self.prepareGeometryChange()
        self.BoundingRect = QtCore.QRectF(-4, -4, mywidth, myheight)

    def paint(self, painter, option, widget):
        """
        Paints the path lines
        """
        painter.setRenderHint(QtGui.QPainter.Antialiasing)
        painter.setClipRect(option.exposedRect)

        color = globals.theme.color('nabbit_path_connector')
        painter.setBrush(QtGui.QBrush(color))
        painter.setPen(QtGui.QPen(color, 3 * globals.TileWidth / 24, join=Qt.RoundJoin, cap=Qt.RoundCap))

        mult = globals.TileWidth / 16
        lines = []

        snl = self.nodelist
        for j in range(len(self.nodelist)):
            if (j+1) < len(self.nodelist):
                lines.append(QtCore.QLineF(
                    float(snl[j  ]['x'] * mult) - self.x(),
                    float(snl[j  ]['y'] * mult) - self.y(),
                    float(snl[j+1]['x'] * mult) - self.x(),
                    float(snl[j+1]['y'] * mult) - self.y()))

        painter.drawLines(lines)


class CommentItem(LevelEditorItem):
    """
    Level editor item that represents a in-level comment
    """
    BoundingRect = QtCore.QRectF(-8 * globals.TileWidth / 24, -8 * globals.TileWidth / 24, 48 * globals.TileWidth / 24, 48 * globals.TileWidth / 24)
    SelectionRect = QtCore.QRectF(-4 * globals.TileWidth / 24, -4 * globals.TileWidth / 24, 4 * globals.TileWidth / 24, 4 * globals.TileWidth / 24)
    Circle = QtCore.QRectF(0, 0, 32 * globals.TileWidth / 24, 32 * globals.TileWidth / 24)

    def __init__(self, x, y, text=''):
        """
        Creates a in-level comment
        """
        super().__init__()
        zval = 50000
        self.zval = zval

        self.text = text
        self._text_on_select = text

        self.objx = x
        self.objy = y
        self.listitem = None
        self.LevelRect = QtCore.QRectF(self.objx / 16, self.objy / 16, 2.25, 2.25)

        self.setFlag(self.ItemIsMovable, not globals.CommentsFrozen)
        self.setFlag(self.ItemIsSelectable, not globals.CommentsFrozen)

        globals.DirtyOverride += 1
        self.setPos(int(x * globals.TileWidth / 16), int(y * globals.TileWidth / 16))
        globals.DirtyOverride -= 1

        self.setZValue(zval + 1)
        self.UpdateTooltip()

        self.setVisible(globals.CommentsShown)

        self.CreateTextEdit()

    def CreateTextEdit(self):
        """
        Make the text edit
        """
        self.TextEdit = QtWidgets.QPlainTextEdit()
        self.TextEditProxy = globals.mainWindow.scene.addWidget(self.TextEdit)
        self.TextEditProxy.setZValue(self.zval)
        self.TextEditProxy.setCursor(Qt.IBeamCursor)
        self.TextEditProxy.boundingRect = lambda self: QtCore.QRectF(0, 0, 4000, 4000)
        self.TextEdit.setVisible(False)
        self.TextEdit.setMinimumWidth(8 * globals.TileWidth)
        self.TextEdit.setMinimumHeight(round(16 * globals.TileWidth / 3))
        self.TextEdit.setMaximumWidth(8 * globals.TileWidth)
        self.TextEdit.setMaximumHeight(round(16 * globals.TileWidth / 3))
        self.TextEdit.setPlainText(self.text)
        self.TextEdit.textChanged.connect(self.handleTextChanged)
        self.TextEdit.zoomIn(13)
        self.reposTextEdit()

    def UpdateTooltip(self):
        """
        For compatibility, just in case
        """
        self.setToolTip('<b>Comment</b><br>at [x], [y]'.replace('[x]', str(self.objx)).replace('[y]', str(self.objy)))

    def ListString(self):
        """
        Returns a string that can be used to describe the comment in a list
        """
        t = self.OneLineText()
        return '[x], [y]: [text]'.replace('[x]', str(self.objx)).replace('[y]', str(self.objy)).replace('[text]', str(t))

    def OneLineText(self):
        """
        Returns the text of this comment in a format that can be written on one line
        """
        t = str(self.text)
        if t.replace(' ', '').replace('\n', '') == '': t = '(empty)'
        while '\n\n' in t: t = t.replace('\n\n', '\n')
        t = t.replace('\n', ' - ')

        f = None
        if self.listitem is not None: f = self.listitem.font()

        from . import misc
        t2 = misc.clipStr(t, 128, f)
        del misc

        if t2 is not None: t = t2 + '...'

        return t

    def paint(self, painter, option, widget):
        """
        Paints the comment
        """
        painter.setClipRect(option.exposedRect)
        painter.setRenderHint(QtGui.QPainter.Antialiasing)

        if self.isSelected():
            painter.setBrush(QtGui.QBrush(globals.theme.color('comment_fill_s')))
            p = QtGui.QPen(globals.theme.color('comment_lines_s'))
            p.setWidth(int(3 * globals.TileWidth / 24))
            painter.setPen(p)

        else:
            painter.setBrush(QtGui.QBrush(globals.theme.color('comment_fill')))
            p = QtGui.QPen(globals.theme.color('comment_lines'))
            p.setWidth(int(3 * globals.TileWidth / 24))
            painter.setPen(p)

        painter.drawEllipse(self.Circle)

        if not self.isSelected():
            painter.setOpacity(.5)

        painter.drawPixmap(int(4 * globals.TileWidth / 24), int(4 * globals.TileWidth / 24), GetIcon('comments', 24).pixmap(globals.TileWidth, globals.TileWidth))
        painter.setOpacity(1)

        # Set the text edit visibility
        try:
            shouldBeVisible = (len(globals.mainWindow.scene.selectedItems()) == 1) and self.isSelected() and globals.CommentsShown

        except RuntimeError:
            shouldBeVisible = False

        try:
            self.TextEdit.setVisible(shouldBeVisible)

        except RuntimeError:
            # Sometimes Qt deletes my text edit.
            # Therefore, I need to make a new one.
            self.CreateTextEdit()
            self.TextEdit.setVisible(shouldBeVisible)

    def handleTextChanged(self):
        """
        Handles the text being changed
        """
        self.text = str(self.TextEdit.toPlainText())
        if hasattr(self, 'textChanged'): self.textChanged(self)

    def itemChange(self, change, value):
        if change == QtWidgets.QGraphicsItem.ItemSelectedChange:
            if value:
                self._text_on_select = self.text
        elif change == QtWidgets.QGraphicsItem.ItemSelectedHasChanged:
            if not value and self.text != self._text_on_select:
                from . import undomanager
                if hasattr(globals, 'UndoManager') and globals.UndoManager:
                    globals.UndoManager.push(undomanager.CommentTextChangedCommand(
                        self, self._text_on_select, self.text))
                self._text_on_select = self.text
        return super().itemChange(change, value)

    def reposTextEdit(self):
        """
        Repositions the text edit
        """
        self.TextEditProxy.setPos((self.objx * globals.TileWidth / 16) + globals.TileWidth, (self.objy * globals.TileWidth / 16) + globals.TileWidth)

    def handlePosChange(self, oldx, oldy):
        """
        Handles the position changing
        """
        self.reposTextEdit()

        # Manual scene update :(
        w = 192 * globals.TileWidth / 24 + globals.TileWidth
        h = 128 * globals.TileWidth / 24 + globals.TileWidth
        oldx *= globals.TileWidth / 16
        oldy *= globals.TileWidth / 16
        oldRect = QtCore.QRectF(oldx, oldy, w, h)
        self.scene().update(oldRect)

    def delete(self):
        """
        Delete the comment from the level
        """
        clist = globals.mainWindow.commentList
        globals.mainWindow.UpdateFlag = True
        clist.takeItem(clist.row(self.listitem))
        globals.mainWindow.UpdateFlag = False
        clist.selectionModel().clearSelection()
        p = self.TextEditProxy
        p.setSelected(False)
        globals.mainWindow.scene.removeItem(p)
        if self in globals.Area.comments:
            globals.Area.comments.remove(self)
        if self.scene() is not None:
            self.scene().update(self.x(), self.y(), self.BoundingRect.width(), self.BoundingRect.height())

        globals.mainWindow.SaveComments()
