#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Yaz0moto Level Editor
# This file is part of Yaz0moto, a fork of Pyamoto.
# See LICENSE.txt for more information.
"""
The IDs tab of the palette: every event, movement and other ID the area uses, who uses
each one and how, and what looks wrong. Double-click a user to jump to it, or an ID to
select all of its users.

How the game treats them (Deluxe and Wii U alike):
- Events: 64 flags, 1-64 (0 in a field means "none"). EventMgr keeps them as one 64-bit
  mask; a sprite's Target Event ID turns its event on (or off), a Triggering Event ID
  makes the sprite react to it. Events 1-32 start as set in the Events tab when the level
  starts, 33-64 when a zone is entered.
- Movement IDs: a movement controller moves the sprites that share its Movement ID, but
  only in its own zone (the zone nearest each sprite). ID 0 is a real ID. Two-way, path,
  rotation and bolt controllers each move everything linked to them.
- Path IDs point at a path of the area, location IDs at a location of the area.
"""

from collections import defaultdict

from PyQt5 import QtCore, QtGui, QtWidgets
Qt = QtCore.Qt

from . import globals
from .misc import extract_field_value

EVENT_COUNT = 64
CHAINER = 42  # Event Controller - CHAINER

# Section order and names; other ID types follow, by name
SECTIONS = (('event', 'Event IDs'), ('movement', 'Movement IDs'), ('path', 'Path IDs'), ('location', 'Location IDs'))
SECTION_NAMES = dict(SECTIONS)

ROLE_SETS = 'sets'          # turns the event on/off
ROLE_LISTENS = 'listens'    # reacts to the event
ROLE_CONTROLS = 'controls'  # movement controller
ROLE_MOVED = 'moved'        # moved by a controller
ROLE_USES = 'uses'


def _definition(type):
    sprites = getattr(globals, 'Sprites', None)
    if isinstance(type, str):
        return globals.CustomSpriteDefinitions.get(type)
    if sprites is not None and 0 <= type < len(sprites):
        return sprites[type]
    return None


def sprite_name(sprite):
    sdef = _definition(sprite.type)
    return sdef.name if sdef is not None and getattr(sdef, 'name', None) else 'Sprite %s' % sprite.type


def id_fields(sprite):
    """(title, id_type, value, bits) of each active ID field of the sprite (as spritedata.xml tags them)."""
    sdef = _definition(sprite.type)
    for f in getattr(sdef, 'fields', ()) or ():
        if f[0] != 2 or len(f) < 6 or not f[5]:
            continue
        required = f[7] if len(f) > 7 else None
        if required and not all(lo <= extract_field_value(sprite.spritedata, bits) < hi for bits, (lo, hi) in required):
            continue
        yield f[1], f[5], extract_field_value(sprite.spritedata, f[2]), f[2]


def _event_role(title):
    lower = title.lower()
    if 'target' in lower:
        return ROLE_SETS
    if 'trigger' in lower or 'activat' in lower:
        return ROLE_LISTENS
    return ROLE_USES


def _zone_of(sprite, area):
    if hasattr(sprite, 'nearestZone'):
        try:
            zone = sprite.nearestZone()
            return getattr(zone, 'id', zone)
        except Exception:
            return None
    return None


class Usage:
    def __init__(self, sprite, title, role, zone=None):
        self.sprite, self.title, self.role, self.zone = sprite, title, role, zone


def collect(area, start_events=0):
    """
    {id_type: {key: [Usage]}} for the area's sprites. Movement keys are (id, zone): the game
    links movement only within a zone. start_events: the area's initial event mask.
    """
    from .movementpreview import CONTROLLERS, LINK_BITS
    found = defaultdict(lambda: defaultdict(list))
    for sprite in getattr(area, 'sprites', ()):
        zone = None
        for title, id_type, value, bits in id_fields(sprite):
            if id_type == 'event':
                if value == 0:
                    continue
                found['event'][value].append(Usage(sprite, title, _event_role(title)))
            elif id_type == 'movement':
                if zone is None:
                    zone = _zone_of(sprite, area)
                # A controller's own ID is in nybbles 21-22; its other movement IDs (a path pivot's
                # Path Movement ID, the mushroom controller's spinning controller ID) link it to
                # another controller, which moves it
                role = ROLE_CONTROLS if sprite.type in CONTROLLERS and tuple(bits) == LINK_BITS else ROLE_MOVED
                found['movement'][(value, zone)].append(Usage(sprite, title, role, zone))
            else:
                if value == 0:  # 0 means none, as in Check Level (except movement IDs)
                    continue
                found[id_type][value].append(Usage(sprite, title, ROLE_USES))

        # The event chainer (42) turns on the events after its Triggering Event ID one by one,
        # up to its Last Event ID ("if X, do Y through Z")
        if sprite.type == CHAINER:
            fields = {title: value for title, id_type, value, bits in id_fields(sprite) if id_type == 'event'}
            first, last = fields.get('Triggering Event ID', 0), fields.get('Last Event ID', 0)
            for event in range(first + 1, min(last, EVENT_COUNT) + 1) if first else ():
                if not any(u.sprite is sprite and u.role == ROLE_SETS for u in found['event'][event]):
                    found['event'][event].append(Usage(sprite, 'chain from event %d' % first, ROLE_SETS))

    # ID 0 is linked by every sprite that has a movement field: only list it when a controller uses it
    for key in list(found['movement']):
        users = found['movement'][key]
        if key[0] == 0 and not any(u.role == ROLE_CONTROLS for u in users):
            del found['movement'][key]
    for event in range(1, EVENT_COUNT + 1):
        if start_events >> (event - 1) & 1 and event not in found['event']:
            found['event'][event] = []
    return found


def problems(id_type, key, users, area, start_events=0):
    """What looks wrong with one ID, as short sentences."""
    out = []
    if id_type == 'event':
        on_at_start = bool(start_events >> (key - 1) & 1) if 1 <= key <= EVENT_COUNT else False
        if key > EVENT_COUNT:
            out.append('Events go from 1 to %d: event %d doesn\'t exist.' % (EVENT_COUNT, key))
        sets = any(u.role == ROLE_SETS for u in users)
        listens = any(u.role == ROLE_LISTENS for u in users)
        if listens and not sets and not on_at_start:
            out.append('Nothing turns this event on: no sprite targets it and it is off at the start.')
        if sets and not listens and not any(u.role == ROLE_USES for u in users):
            out.append('Nothing reacts to this event.')
    elif id_type == 'movement':
        controllers = [u for u in users if u.role == ROLE_CONTROLS]
        moved = [u for u in users if u.role == ROLE_MOVED]
        if not controllers:
            out.append('No movement controller in this zone uses this ID, so these sprites don\'t move.')
        else:
            kinds = defaultdict(int)
            for u in controllers:
                kinds[CONTROLLER_KINDS.get(u.sprite.type, u.sprite.type)] += 1
            for kind, count in sorted(kinds.items(), key=str):
                if count > 1:
                    out.append('%d %s controllers share this ID in this zone: their sprites follow only one.'
                               % (count, kind))
        if controllers and not moved:
            out.append('Nothing else in this zone uses this ID, so the controller moves nothing.')
    elif id_type == 'path':
        if not any(p['id'] == key for p in getattr(area, 'pathdata', ())):
            out.append('Path %d doesn\'t exist in this area.' % key)
    elif id_type == 'location':
        if not any(getattr(l, 'id', None) == key for l in getattr(area, 'locations', ())):
            out.append('Location %d doesn\'t exist in this area.' % key)
    return out


# The game links a sprite to the controller of the kind it looks for (ParentMovementMgr's
# type mask) with its ID, so controllers of different kinds can share an ID (Nintendo's 5-4
# has a path controller and a swaying controller on ID 9).
CONTROLLER_KINDS = {70: 'two-way', 642: 'two-way', 100: 'path', 68: 'rotation', 69: 'rotation', 116: 'rotation',
                    118: 'rotation', 214: 'rotation', 484: 'rotation', 238: 'bolt', 297: 'mushroom platform',
                    299: 'tilting girder', 672: 'brick block'}

ROLE_TEXT = {ROLE_SETS: 'turns it on', ROLE_LISTENS: 'reacts to it', ROLE_CONTROLS: 'controller',
             ROLE_MOVED: 'moved', ROLE_USES: 'uses it'}
GUIDE = (
    '<b>Events</b> 1-%d: a <i>Target Event ID</i> turns an event on, a <i>Triggering Event ID</i> reacts '
    'to it. Events 1-32 start as set in the Events tab when the level starts, 33-64 when a zone is entered.<br>'
    '<b>Movement IDs</b> link sprites to the movement controller with the same ID <i>in the same zone</i>. '
    'ID 0 is a real ID.<br>Double-click an entry to jump to it, an ID to select everything using it. '
    'Warnings are in orange.' % EVENT_COUNT)


class IDsTab(QtWidgets.QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        layout = QtWidgets.QVBoxLayout(self)
        label = QtWidgets.QLabel('IDs used in this area <a href="#">(how they work)</a>')
        label.setTextFormat(Qt.RichText)
        label.linkActivated.connect(lambda *a: QtWidgets.QMessageBox.information(self, 'IDs', GUIDE))
        label.setToolTip(GUIDE)

        top = QtWidgets.QHBoxLayout()
        top.addWidget(label, 1)
        self.problemsOnly = QtWidgets.QCheckBox('Only problems')
        self.problemsOnly.toggled.connect(self.refresh)
        top.addWidget(self.problemsOnly)
        refresh = QtWidgets.QToolButton()
        refresh.setText('Refresh')
        refresh.clicked.connect(self.refresh)
        top.addWidget(refresh)
        layout.addLayout(top)

        self.search = QtWidgets.QLineEdit()
        self.search.setPlaceholderText('Find an ID or sprite...')
        self.search.textChanged.connect(self.refresh)
        layout.addWidget(self.search)

        self.tree = QtWidgets.QTreeWidget()
        self.tree.setColumnCount(2)
        self.tree.setHeaderLabels(('ID / user', 'How'))
        self.tree.setUniformRowHeights(True)
        self.tree.itemActivated.connect(self.activated)
        layout.addWidget(self.tree, 1)

    def _area(self):
        return getattr(globals, 'Area', None)

    def _start_events(self, area):
        return (getattr(area, 'eventBits64', 0) << 32) | getattr(area, 'eventBits32', 0)

    def refresh(self, *args):
        area = self._area()
        expanded = {item.data(0, Qt.UserRole + 1) for item in self._all_items() if item.isExpanded()}
        self.tree.clear()
        if area is None or not hasattr(area, 'sprites'):
            return
        start = self._start_events(area)
        found = collect(area, start)
        needle = self.search.text().strip().lower()
        warn = QtGui.QBrush(QtGui.QColor(230, 130, 20))

        order = [t for t, _ in SECTIONS] + sorted(t for t in found if t not in SECTION_NAMES)
        for id_type in order:
            ids = found.get(id_type)
            if not ids:
                continue
            section = QtWidgets.QTreeWidgetItem([_type_name(id_type) + ' IDs', ''])
            font = section.font(0)
            font.setBold(True)
            section.setFont(0, font)
            section.setData(0, Qt.UserRole + 1, ('section', id_type))
            count = 0
            for key in sorted(ids, key=lambda k: (k[0], -1 if k[1] is None else k[1]) if isinstance(k, tuple) else (k, 0)):
                users = ids[key]
                issues = problems(id_type, key[0] if isinstance(key, tuple) else key, users, area, start)
                if self.problemsOnly.isChecked() and not issues:
                    continue
                if isinstance(key, tuple):
                    title = 'Movement ID %d' % key[0] + ('' if key[1] is None else ' (zone %s)' % key[1])
                else:
                    title = '%s %d' % (_type_name(id_type), key)
                if id_type == 'event' and start >> (key - 1) & 1:
                    title += ' (on at start)'
                texts = [title] + ['%s %s' % (sprite_name(u.sprite), u.title) for u in users]
                if needle and not any(needle in t.lower() for t in texts):
                    continue
                summary = _summary(users)
                row = QtWidgets.QTreeWidgetItem([title, summary])
                row.setData(0, Qt.UserRole, [u.sprite for u in users])
                row.setData(0, Qt.UserRole + 1, (id_type, key))
                if issues:
                    row.setForeground(0, warn)
                    row.setToolTip(0, '\n'.join(issues))
                    row.setToolTip(1, '\n'.join(issues))
                    for issue in issues:
                        note = QtWidgets.QTreeWidgetItem(['⚠ ' + issue, ''])
                        note.setForeground(0, warn)
                        note.setFirstColumnSpanned(True)
                        row.addChild(note)
                for u in sorted(users, key=lambda u: (u.role != ROLE_CONTROLS, u.role != ROLE_SETS, u.sprite.objx)):
                    child = QtWidgets.QTreeWidgetItem([
                        '%s (%d, %d)' % (sprite_name(u.sprite), u.sprite.objx // 16, u.sprite.objy // 16),
                        '%s: %s' % (ROLE_TEXT[u.role], u.title)])
                    child.setData(0, Qt.UserRole, [u.sprite])
                    child.setToolTip(0, '%s, sprite %s\n%s' % (sprite_name(u.sprite), u.sprite.type, u.title))
                    row.addChild(child)
                section.addChild(row)
                row.setExpanded((id_type, key) in expanded)
                count += 1
            if count:
                section.setText(1, '%d' % count)
                self.tree.addTopLevelItem(section)
                section.setExpanded(('section', id_type) in expanded or not expanded)
        self.tree.resizeColumnToContents(0)

    def _all_items(self):
        stack = [self.tree.topLevelItem(i) for i in range(self.tree.topLevelItemCount())]
        while stack:
            item = stack.pop()
            yield item
            stack.extend(item.child(i) for i in range(item.childCount()))

    def activated(self, item, column=0):
        sprites = (item.data(0, Qt.UserRole) if item is not None else None) or []
        sprites = [s for s in sprites if s.scene() is not None]
        if not sprites:
            return
        scene = sprites[0].scene()
        scene.clearSelection()
        for s in sprites:
            s.setSelected(True)
        rect = QtCore.QRectF()
        for s in sprites:
            rect = rect.united(s.sceneBoundingRect())
        view = getattr(globals.mainWindow, 'view', None)
        if view is not None:
            view.centerOn(rect.center())
        else:
            sprites[0].ensureVisible(QtCore.QRectF(), 192, 192)


def _type_name(id_type):
    """'Event', 'Movement ID'... for an id_type of spritedata.xml"""
    return SECTION_NAMES.get(id_type, id_type.replace('_', ' ').title() + ' IDs')[:-4].replace(' ID', '')         if id_type in SECTION_NAMES else id_type.replace('_', ' ').title()


def _summary(users):
    counts = defaultdict(int)
    for u in users:
        counts[u.role] += 1
    if not users:
        return 'on at start, unused'
    parts = []
    for role in (ROLE_CONTROLS, ROLE_MOVED, ROLE_SETS, ROLE_LISTENS, ROLE_USES):
        if counts[role]:
            parts.append('%d %s' % (counts[role], {ROLE_CONTROLS: 'controller', ROLE_MOVED: 'moved',
                                                   ROLE_SETS: 'set', ROLE_LISTENS: 'react',
                                                   ROLE_USES: 'use'}[role] + ('s' if counts[role] > 1 and role in (ROLE_CONTROLS, ROLE_SETS, ROLE_USES) else '')))
    return ', '.join(parts)
