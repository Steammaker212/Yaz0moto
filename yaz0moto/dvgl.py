#!/usr/bin/python
# -*- coding: latin-1 -*-

# Miyamoto! Level Editor - New Super Mario Bros. U Level Editor
# Copyright (C) 2009-2021 Treeki, Tempus, angelsl, JasonP27, Kinnay,
# MalStar1000, RoadrunnerWMC, MrRean, Grop, AboodXD, Gota7, John10v10,
# mrbengtsson

# This file is part of Miyamoto!.

# Miyamoto! is free software: you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation, either version 3 of the License, or
# (at your option) any later version.

# Miyamoto! is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.

# You should have received a copy of the GNU General Public License
# along with Miyamoto!.  If not, see <http://www.gnu.org/licenses/>.

"""
Draws background models (Wii U and Deluxe) with OpenGL into an offscreen framebuffer, fast enough
to follow the editor's view as it scrolls. Uses only Qt's OpenGL classes; the camera
is the game's (see dvrender._ZoneCamera). Unlit, like the QPainter renderer, but with
a depth buffer, perspective-correct and repeating textures, and cut-outs.
"""

import ctypes
import math
import struct
import sys
from array import array

from PyQt5 import QtCore, QtGui

from . import dvrender


_VERTEX_SHADER = """
attribute vec3 aPos;
attribute vec2 aUV;
attribute vec3 aNormal;
attribute vec4 aColor;
uniform mat4 uMVP;             // includes the mesh's bone
uniform mat4 uBone;            // the mesh's bone alone, to turn the normals
varying vec2 vUV;
varying vec3 vNormal;
varying vec4 vColor;
varying vec3 vEye;             // the point relative to the camera (for the fog)
uniform mat4 uEye;             // the camera's placement and the mesh's bone, without the projection

#ifdef SKIN_SLOTS
// Skinned (actor) models: each vertex blends up to four of the skeleton's matrices
// (dvrender.Skeleton.skinMatrices); uMVP and uBone then leave the bone out
attribute vec4 aSkinIndex;
attribute vec4 aSkinWeight;
uniform mat4 uSkin[SKIN_SLOTS];
#endif

void main()
{
    vec4 pos = vec4(aPos, 1.0);
    vec4 normal = vec4(aNormal, 0.0);
#ifdef SKIN_SLOTS
    mat4 skin = uSkin[int(aSkinIndex.x)] * aSkinWeight.x + uSkin[int(aSkinIndex.y)] * aSkinWeight.y
              + uSkin[int(aSkinIndex.z)] * aSkinWeight.z + uSkin[int(aSkinIndex.w)] * aSkinWeight.w;
    pos = skin * pos;
    normal = skin * normal;
#endif
    vUV = aUV;
    vNormal = (uBone * normal).xyz;
    vColor = aColor;
    gl_Position = uMVP * pos;
    vEye = (uEye * pos).xyz;
}
"""

# An approximation of the game's per-material shaders (which only exist compiled for
# the Switch): texture, tinted between the material's two TEV colours when it has
# them, times the vertex colour, lit by the baked light maps looked up by the normal
_FRAGMENT_SHADER = """
uniform sampler2D uTex;
uniform sampler2D uLight;
uniform sampler2D uSpec;
uniform float uUseTex;
uniform float uUseTev;
uniform float uUseLight;
uniform float uUseSpec;
uniform float uSpecPower;
uniform float uSpecByAlpha;    // 1: the specular map is masked by the colour texture's alpha (actors)
uniform float uOpaque;
uniform float uAlphaTest;      // 0 off, 1 keep alpha >= ref, 2 keep alpha <= ref
uniform float uAlphaRef;
uniform vec4 uColor;
uniform vec4 uTev0;
uniform vec4 uTev1;
uniform vec4 uMatColor;
uniform vec3 uTexRow0;         // the colour texture's (animated) UV transform
uniform vec3 uTexRow1;
uniform float uTexSphere;      // 1: the colour texture is a reflection, looked up by the normal
uniform float uAmbient;        // light added to the light map's
uniform float uTintMultiply;   // 1 (actors): tints multiply, not blend between two colours
uniform float uAdditive;       // 1: an added (light) layer: its vertex colour isn't used (the ice's glow)
uniform float uTevOpacity;     // backgrounds' light and shadow layers: see _DrawState._values

// Layered textures (clouds): a distortion texture warping the colour's UVs, and a
// second warped colour layer blended in
uniform sampler2D uInd;
uniform sampler2D uTex2;
uniform sampler2D uInd2;
uniform float uUseInd;
uniform float uUseTex2;
uniform float uDecal;         // 1: the colour is a decal over the second layer, by its alpha
uniform float uMask;          // 1: the second layer only bounds the colour's alpha (a still mask)
uniform float uUseInd2;
uniform vec3 uIndRow0;
uniform vec3 uIndRow1;
uniform vec3 uTex2Row0;
uniform vec3 uTex2Row1;
uniform vec3 uInd2Row0;
uniform vec3 uInd2Row1;
uniform vec2 uIndScale;
uniform vec2 uInd2Scale;

varying vec2 vUV;
varying vec3 vNormal;
varying vec4 vColor;
varying vec3 vEye;
uniform vec4 uFog;             // the background's fog: start, end, on (1), unused
uniform vec3 uFogColor;
uniform vec3 uFogDir;          // the fog's distances run along this direction from the camera

vec2 transform(vec3 row0, vec3 row1, vec2 uv)
{
    return vec2(dot(row0, vec3(uv, 1.0)), dot(row1, vec3(uv, 1.0)));
}

void main()
{
    // Light and reflection maps are looked up by the (view space) normal
    vec3 n = normalize(vNormal);
    vec2 sphere = vec2(n.x * 0.5 + 0.5, 0.5 - n.y * 0.5);

    // The distortion's strength is a guess: the material's value, toned down
    vec2 uv = transform(uTexRow0, uTexRow1, uTexSphere > 0.5 ? sphere : vUV);
    if (uUseInd > 0.5)
        uv += (texture2D(uInd, transform(uIndRow0, uIndRow1, vUV)).rg - 0.5) * uIndScale * 0.25;
    vec4 color = uUseTex > 0.5 ? texture2D(uTex, uv) : uColor;
    float specMask = uSpecByAlpha > 0.5 ? color.a : uSpecPower;

    // The second layer blends in, but doesn't thin out what's already solid
    if (uUseTex2 > 0.5)
    {
        // A decal's base uses the second UV set, carried in the colour (see spritemodels.loadModel)
        vec2 uv2 = transform(uTex2Row0, uTex2Row1, uDecal > 0.5 ? vColor.xy : vUV);
        if (uUseInd2 > 0.5)
            uv2 += (texture2D(uInd2, transform(uInd2Row0, uInd2Row1, vUV)).rg - 0.5) * uInd2Scale * 0.25;
        vec4 color2 = texture2D(uTex2, uv2);
        if (uMask > 0.5)
            color.a *= color2.a;
        else if (uDecal > 0.5)
            color = vec4(mix(color2.rgb, color.rgb, color.a), max(color.a, color2.a));
        else
            color = vec4(mix(color.rgb, color2.rgb, 0.5), max(color.a, color2.a));
    }
    vec3 light = uUseLight > 0.5 ? texture2D(uLight, sphere).rgb : vec3(1.0);
    light = min(light + uAmbient, 1.0);

    // Tinted materials blend between their two colours by the texture, shaded by the
    // light map (so it picks the colour instead of darkening the result); untextured
    // ones by the light map alone
    if (uTintMultiply > 0.5)
    {
        // Actors' shaders: lit materials are texture x light x tint colour 0; unlit
        // ones (glowing eyes) texture x tint colour 1. A black tint is one the
        // material's shader doesn't use (the Jellybeam's glowing body)
        if (uUseLight > 0.5)
            color.rgb *= light * (dot(uTev0.rgb, vec3(1.0)) > 0.0 ? uTev0.rgb : vec3(1.0));
        else if (uUseTev > 0.5)
            color.rgb *= dot(uTev1.rgb, vec3(1.0)) > 0.0 ? uTev1.rgb : vec3(1.0);
    }
    else
    {
        // Both colours at their default, opaque white, means no tint: mixing between them
        // would flatten the texture to white (castles, mountains, the credits)
        // Materials coloured by their light map alone (the cloud banks) are lit by it: the
        // stormy airship arena's dark light makes them dark, not their second colour
        if (uUseTev > 0.5 && uUseTex < 0.5 && uUseLight > 0.5)
            color.rgb = uTev0.rgb * light;
        else if (uUseTev > 0.5 && (uTev0 != vec4(1.0) || uTev1 != vec4(1.0)))
            color.rgb = mix(uTev1.rgb, uTev0.rgb, (uUseTex > 0.5 ? color.rgb : vec3(1.0)) * light);
        else
            color.rgb *= light;

        color.a *= uTevOpacity;
    }
    color *= uMatColor * (uDecal > 0.5 || uAdditive > 0.5 ? vec4(1.0) : vColor);
    if (uUseSpec > 0.5)
        color.rgb += texture2D(uSpec, sphere).rgb * specMask;

    if (uAlphaTest > 1.5 ? color.a > uAlphaRef : (uAlphaTest > 0.5 && color.a < uAlphaRef))
        discard;
    if (uOpaque > 0.5)
        color.a = 1.0;
    else if (color.a < 0.004)
        discard;

    // The background's distance fog (dvrender.parseFog): scenery fades into its colour
    // with depth, which gives each background its haze (a castle's brown, World 7's teal)
    if (uFog.z > 0.5)
        color.rgb = mix(color.rgb, uFogColor, clamp((dot(vEye, uFogDir) - uFog.x) / (abs(uFog.y - uFog.x) < 0.001 ? 0.001 : uFog.y - uFog.x), 0.0, 1.0));

    gl_FragColor = color;
}
"""

# OpenGL constants
GL_TRIANGLES = 0x0004
GL_FLOAT = 0x1406
GL_DEPTH_TEST = 0x0B71
GL_BLEND = 0x0BE2
GL_SCISSOR_TEST = 0x0C11
GL_CULL_FACE = 0x0B44
GL_CW = 0x0900
GL_CCW = 0x0901
GL_BGRA = 0x80E1
GL_UNSIGNED_BYTE = 0x1401

# Turns pictures upside down: drawn this way, GL's bottom-up rows read back top-down
_FLIP_Y = QtGui.QMatrix4x4(1, 0, 0, 0, 0, -1, 0, 0, 0, 0, 1, 0, 0, 0, 0, 1)
GL_LEQUAL = 0x0203
GL_ALWAYS = 0x0207
GL_ZERO = 0
GL_ONE = 1
GL_SRC_ALPHA = 0x0302
GL_ONE_MINUS_SRC_ALPHA = 0x0303
GL_COLOR_BUFFER_BIT = 0x4000
GL_DEPTH_BUFFER_BIT = 0x0100
GL_TEXTURE0 = 0x84C0
GL_BACK = 0x0405
GL_FRONT = 0x0404
GL_SRC_COLOR = 0x0300
GL_ONE_MINUS_SRC_COLOR = 0x0301
GL_DST_ALPHA = 0x0304
GL_ONE_MINUS_DST_ALPHA = 0x0305
GL_DST_COLOR = 0x0306
GL_ONE_MINUS_DST_COLOR = 0x0307

# Blend factors as the materials' render info names them
_BLEND_FACTORS = {
    'zero': GL_ZERO, 'one': GL_ONE,
    'src_color': GL_SRC_COLOR, 'one_minus_src_color': GL_ONE_MINUS_SRC_COLOR,
    'src_alpha': GL_SRC_ALPHA, 'one_minus_src_alpha': GL_ONE_MINUS_SRC_ALPHA,
    'dst_alpha': GL_DST_ALPHA, 'one_minus_dst_alpha': GL_ONE_MINUS_DST_ALPHA,
    'dst_color': GL_DST_COLOR, 'one_minus_dst_color': GL_ONE_MINUS_DST_COLOR,
}

_FAR = 80000.0

# Floats per vertex: position (3), UV (2), normal (3), colour (4); skinned models add
# skinning matrix indices (4) and weights (4)
_VERTEX_FLOATS = 14  # position, UV, normal, colour, second UV (backgrounds' shaders read it)
_UV1_LOCATION = 15   # the second UV's attribute location (the main shader doesn't use it)
_SKINNED_FLOATS = 20


def _skinning(mesh):
    """
    Per vertex of a mesh, the (indices, weights) of the four skinning matrices it
    blends (dvrender.Skeleton.skinMatrices)
    """
    skeleton, count = mesh.skeleton, len(mesh.positions)
    if skeleton is None or not mesh.skinCount:
        bone = skeleton.boneSlot(mesh.boneIndex) if skeleton is not None else mesh.boneIndex
        whole = ((float(bone), 0.0, 0.0, 0.0), (1.0, 0.0, 0.0, 0.0))
        return [whole] * count

    indices, weights, n = mesh.skinIndices, mesh.skinWeights, min(mesh.skinCount, 4)
    out = []
    for v in range(count):
        index = indices[v] if v < len(indices) else (0,)
        if n == 1 or not weights or v >= len(weights):
            slots, blend = [skeleton.skinSlot(mesh, int(index[0]))], [1.0]
        else:
            slots = [skeleton.skinSlot(mesh, int(i)) for i in index[:n]]
            blend = list(weights[v][:n])
        slots += [0] * (4 - len(slots))
        blend += [0.0] * (4 - len(blend))
        out.append((tuple(float(s) for s in slots), tuple(blend)))
    return out


def buildArrays(meshes, skinned=False):
    """
    Each mesh's triangles as interleaved float32 vertex data (position, UV, normal,
    colour, and with skinned, the skinning matrices and weights), plus its mean model Z
    (to order meshes far to near). Slow-ish in Python, so it's done once, preferably
    off the GUI thread.
    """
    out = []
    for mesh in meshes:
        pos, uvs, normals, colors = mesh.positions, mesh.uvs, mesh.normals, mesh.colors
        count = len(pos)
        if normals is not None and len(normals) < count:
            normals = None
        if colors is not None and len(colors) < count:
            colors = None

        # Some meshes carry all-zero vertex colours their shader doesn't use (like a
        # sky; on Wii U they can read as -1): treat unused colour/alpha as white instead
        # of blacking the mesh out
        if colors and getattr(mesh.material, 'shader', None):
            # Drawn with the game's shader settings (tevShaderSources): as stored, as the
            # game reads them (a painted background's overlay is see-through by them)
            colors = [tuple(min(1.0, max(0.0, v)) for v in c[:4]) for c in colors]
        elif colors:
            unusedRGB = not any(v > 0 for c in colors for v in c[:3])
            unusedAlpha = not any(c[3] > 0 for c in colors if len(c) > 3)
            if unusedRGB or unusedAlpha:
                colors = [(1.0, 1.0, 1.0, c[3] if len(c) > 3 else 1.0) if unusedRGB and not unusedAlpha
                          else (c[0], c[1], c[2], 1.0) if unusedAlpha and not unusedRGB
                          else (1.0, 1.0, 1.0, 1.0) for c in colors]

        skin = _skinning(mesh) if skinned else None
        uvs1 = getattr(mesh, 'uvs1', None)
        if not uvs1 or len(uvs1) < count:
            uvs1 = uvs
        data = array('f')
        for tri in mesh.triangles:
            if max(tri) >= count:
                continue
            for i in tri:
                data.extend(pos[i])
                data.extend(uvs[i][:2] if uvs else (0.0, 0.0))
                data.extend(normals[i][:3] if normals else (0.0, 0.0, 1.0))
                data.extend(colors[i][:4] if colors else (1.0, 1.0, 1.0, 1.0))
                if skin is not None:
                    data.extend(skin[i][0])
                    data.extend(skin[i][1])
                else:
                    data.extend(uvs1[i][:2] if uvs1 else (0.0, 0.0))

        meanZ = sum(p[2] for p in pos) / count if count else 0.0
        out.append((data.tobytes(), len(data) // (_SKINNED_FLOATS if skinned else _VERTEX_FLOATS), meanZ))

    return out


class _DrawState:
    """
    How to draw a mesh, from its material
    """

    def __init__(self, mesh):
        material = mesh.material
        info = material.info if material is not None else (lambda name, default=None: default)
        params = material.params if material is not None else {}

        mode = info('gsys_render_state_mode', 'opaque')
        self.opaque = mode in ('opaque', 'mask')
        self.blend = info('gsys_render_state_blend_mode', 'none') != 'none' and not self.opaque
        self.src = _BLEND_FACTORS.get(info('gsys_color_blend_rgb_src_func'), GL_SRC_ALPHA)
        self.dst = _BLEND_FACTORS.get(info('gsys_color_blend_rgb_dst_func'), GL_ONE_MINUS_SRC_ALPHA)
        self.depthWrite = info('gsys_depth_test_write', 'true') == 'true'
        self.cullBack = info('gsys_render_state_display_face', 'front') == 'front'
        self.cullFront = info('gsys_render_state_display_face') == 'back'
        self.priority = info('priority', 0) or 0

        self.alphaTest = 0.0
        self.alphaRef = info('gsys_alpha_test_value', 0.5) or 0.5
        if info('gsys_alpha_test_enable', 'false') == 'true':
            self.alphaTest = 2.0 if info('gsys_alpha_test_func', 'gequal') in ('less', 'lequal') else 1.0
        if getattr(mesh, 'alphaIsMask', False):
            self.opaque, self.blend, self.alphaTest = True, False, 0.0

        self.light = material.texture('lm_01') if material is not None else None
        self.spec = material.texture('lm_02') if material is not None else None
        if self.spec is None and material is not None and mesh.envReflection:
            self.spec = next((t for _, t in material.textures if t.lower().endswith('_env')), None)
        self.opacity = getattr(mesh, 'opacity', 1.0)
        self.onTop = getattr(mesh, 'onTop', False)  # drawn last, over the rest (a face the game pushes out)
        gain = tuple(getattr(mesh, 'gain', (1.0,)))  # the colour scaled (shaders that double it)
        self.gain = gain * 3 if len(gain) == 1 else gain[:3]
        self.tintMix = getattr(mesh, 'tintMix', False)  # an actor's colour blends between its tints (water)
        if self.opacity < 1.0:
            self.opaque, self.blend, self.depthWrite = False, True, False

        # The textures layered for the colour: the main one, a distortion ("ind...")
        # texture warping it, and possibly a second colour layer with its own
        # distortion (like the clouds). Sampler "_aN" uses texture matrix N.
        self.texMatrix = 'texmtx0'
        self.ind = self.color2 = self.ind2 = None
        self.mask = False
        self.indMatrix = self.color2Matrix = self.ind2Matrix = 'texmtx0'
        if material is not None:
            layers = []
            for sampler, texture in material.textures:
                number = sampler[2:] if sampler[2:].isdigit() else '0'
                if not texture.lower().startswith(('lm_', 'dof')):
                    layers.append((texture, 'texmtx' + number))

            start = next((i for i, (texture, _) in enumerate(layers) if texture == mesh.texture), None)
            if start is not None:
                self.texMatrix = layers[start][1]
                before, rest = layers[:start], layers[start + 1:]
                if rest and _isDistortion(rest[0][0]):
                    self.ind, self.indMatrix = rest.pop(0)

                    # Only "colour, distortion, colour, distortion" layering (clouds)
                    # takes a second colour layer
                    if len(rest) >= 2 and _isDistortion(rest[1][0]) and not _isDistortion(rest[0][0]):
                        self.color2, self.color2Matrix = rest.pop(0)
                        self.ind2, self.ind2Matrix = rest.pop(0)
                    # "colour, distortion, its variant" (the shadow clouds' kumoA5, kumoA5_b):
                    # the variant stays still and bounds the scrolling, warped colour
                    elif len(rest) == 1 and rest[0][0].startswith(mesh.texture) and rest[0][0] != mesh.texture:
                        self.color2, self.color2Matrix = rest.pop(0)
                        self.mask = True
                elif before and _isDistortion(before[-1][0]):
                    # The distortion map can also come first
                    self.ind, self.indMatrix = before[-1]
                elif rest and rest[0][0] == mesh.texture:
                    # The same texture twice: two layers scrolling apart (the cloud rolls)
                    self.color2, self.color2Matrix = rest.pop(0)

        # A decal (a face) over another texture of the material (the Bramball's head)
        self.decal = False
        base = getattr(mesh, 'decalBase', None)
        if base and material is not None:
            sampler = next((s for s, t in material.textures if t == base), None)
            if sampler is not None:
                number = sampler[2:] if sampler[2:].isdigit() else '0'
                self.color2, self.color2Matrix, self.ind2, self.decal = base, 'texmtx' + number, None, True

        # Sky gradients ("sora" materials) blend their two colours the other way round
        # from everything else (the textures run from overhead to the horizon)
        self.reverseTev = self.opaque and material is not None and 'sora' in material.name.lower()
        self.sphereMap = mesh.sphereMap
        self.ambient = mesh.ambient

        # The fog the material uses: the background's fog fog_index + 1 (an int stored in a
        # float parameter)
        fogIndex = params.get('fog_index', (0.0,))[0] if material is not None else 0.0
        self.fog = struct.unpack('<i', struct.pack('<f', float(fogIndex)))[0] + 1
        # Only lit materials (with the game's light maps) take it, skies never: the moon and
        # other unlit layers, and the skies, stay clear (fogged, the ghost house's moon or the
        # desert's blue sky would fade into one flat colour)
        self.sky = material is not None and any(
            'sky' in t.lower() or 'sora' in t.lower() for _, t in material.textures)

        self.shadowMapped = material is not None and any(
            t.lower().startswith('shadow') for _, t in material.textures)

        # The game's own shader settings for the material (backgrounds), if known: then it
        # draws with a shader built from them (tevShaderSources)
        self.shader = getattr(material, 'shader', None) if material is not None else None
        self.tevMaps = []  # [(tex_map number, texture, (width, height))]

        self.material = material
        self.anim = material.anim if material is not None else None
        self.intro = self.anim.introLength(params) if self.anim is not None else 0  # skipped (see there)
        self._static = self._values(params)

    def paramsAt(self, frame):
        """
        The material's shader parameters at an animation frame
        """
        if self.anim is None:
            return self.material.params if self.material is not None else {}
        return self.anim.apply(self.material.params, frame + self.intro)

    def values(self, frame):
        """
        The shader's material values at an animation frame (60 per second)
        """
        if self.anim is None:
            return self._static
        return self._values(self.anim.apply(self.material.params, frame + self.intro))

    def _values(self, params):
        tev0 = tuple(params.get('tev_color0', (0.0, 0.0, 0.0, 0.0)))[:4]
        tev1 = tuple(params.get('tev_color1', (0.0, 0.0, 0.0, 0.0)))[:4]
        # A TEV "colour" of exactly one channel at 1, with alpha 0, picks a channel in the
        # material's own shader instead of tinting: the forest's light rays (hikari_01, tev 0 =
        # (0, 0, 1, 0)) are white in game, not blue
        if _isChannelSelect(tev0) and not any(tev1[:3]):
            tev0 = (0.0, 0.0, 0.0, 0.0)
        # An unset (all 0) first colour beside a set second one is white, not black: the
        # cloud floors of Mountain Clouds 2 (tev 1 = (0.43, 0.04, 0, 0)) are pale, not black
        if not any(tev0) and any(tev1[:3]):
            tev0 = (1.0, 1.0, 1.0, 0.0)
        if self.reverseTev:
            tev0, tev1 = tev1, tev0
        matColor = tuple(params.get('mat_color0', (1.0, 1.0, 1.0, 1.0)))[:4]
        # Likewise a material colour of only 0s and 1s with alpha 0 picks channels: the lava
        # skies' clouds (mt_kumo_line2, (0, 1, 1, 0)) are red in game, not teal
        if len(matColor) == 4 and matColor[3] == 0.0 and any(matColor[:3]) and set(matColor[:3]) <= {0.0, 1.0}:
            matColor = (1.0, 1.0, 1.0, 1.0)
        if self.opacity < 1.0 or self.gain != (1.0, 1.0, 1.0):
            matColor = tuple(v * g for v, g in zip(matColor[:3], self.gain)) + (matColor[3] * self.opacity,)
        # Translucent light (added) and tinted layers take the first TEV colour's alpha as
        # their opacity: window light (0.48, 0.11), shadow clouds (0.23), leaf shadows (0.24),
        # the forest's mist (0.15) are faint in the game. Bright white-ish layers stay solid
        # (the desert's clouds, 0.43)
        tevOpacity = 1.0
        if not self.opaque and 0.0 < tev0[3] < 1.0 and (self.dst == GL_ONE or max(tev0[:3]) < 0.9):
            tevOpacity = tev0[3]
        return {
            'tevOpacity': tevOpacity,
            # Tint between the two TEV colours, when the material has them
            # (not for materials shaded by a baked shadow map, which this doesn't draw: the
            # tint would turn the mountains' brown rock blue)
            'useTev': (any(tev0[:3]) or any(tev1[:3])) and not self.shadowMapped,
            'tev0': tev0,
            'tev1': tev1,
            'matColor': matColor,
            'specPower': params.get('spec_power', (0.5,))[0],
            'texMatrix': _texMatrix(params.get(self.texMatrix)),
            'indMatrix': _texMatrix(params.get(self.indMatrix)),
            'color2Matrix': _texMatrix(params.get(self.color2Matrix)),
            'ind2Matrix': _texMatrix(params.get(self.ind2Matrix)),
            # How strongly each distortion texture shifts the colour's UVs
            'indScale': tuple(params.get('ind_texmtx0', (0.0, 0.0))[:2]),
            'ind2Scale': tuple(params.get('ind_texmtx1', (0.0, 0.0))[:2]),
        }


def _isChannelSelect(color):
    """Whether a TEV colour is (1, 0, 0, 0), (0, 1, 0, 0) or (0, 0, 1, 0): a channel pick, not a tint."""
    return len(color) >= 4 and color[3] == 0.0 and sorted(color[:3]) == [0.0, 0.0, 1.0]


def _isDistortion(texture):
    """
    Whether a texture is a distortion ("indirect") map, by its name
    """
    name = texture.lower()
    return name.startswith('ind') or '_ind' in name


def _texMatrix(srt):
    """
    A texture SRT parameter (mode, scale X/Y, rotation, translation X/Y) as the two
    rows of a 2D affine UV transform
    """
    if not srt or len(srt) < 6:
        return (1.0, 0.0, 0.0), (0.0, 1.0, 0.0)

    _, sx, sy, r, tx, ty = srt[:6]
    c, s = math.cos(r), math.sin(r)
    return (sx * c, -sx * s, -tx), (sy * s, sy * c, ty)


# --- The game's background shader, per material --------------------------------------
#
# Nintendo's backgrounds are drawn by "Wii_UBER", a shader emulating the Wii's TEV
# pipeline: per material, settings (dvrender.parseShaderArchive) pick the texture
# coordinates, the vertex colour channel, indirect (distortion) stages and up to 8 TEV
# stages, each "d + (1 - c) * a + c * b" with an operation, bias, scale and output
# register. These build that shader for one material's settings, so a background looks
# as the game draws it.

def _tevNum(settings, name, default=0):
    try:
        return int(settings.get(name, default))
    except ValueError:
        return default


def _tevUsedMaps(settings):
    """The texture maps (tex_mapN numbers) a material's settings sample"""
    maps = set()
    for i in range(_tevNum(settings, 'tev_stage_num')):
        maps.add(int(settings.get('stage%d_tex_map_order' % i, 'tex_map0')[7:] or 0))
    for i in range(_tevNum(settings, 'ind_stage_num')):
        maps.add(int(settings.get('ind_stage%d_tex_map_order' % i, 'tex_map0')[7:] or 0))
    return sorted(maps)


def _tevMatrices(settings):
    """The texture matrices (texmtxN numbers) its texture coordinates use"""
    return sorted({int(settings.get('tex_coord%d_mtx' % i, 'texmtx0')[6:] or 0)
                   for i in range(_tevNum(settings, 'tex_coord_num'))})


def tevShaderSources(settings, lightCount):
    """
    (vertex shader, fragment shader) drawing a material as the game's background
    shader does with these settings. lightCount: directional lights for "light on"
    vertex colours.
    """
    texCoords = min(_tevNum(settings, 'tex_coord_num'), 8)
    matrices = _tevMatrices(settings)

    # Vertex shader: the vertex colour channel, the texture coordinates, the fog amount
    vs = ['attribute vec3 aPos;', 'attribute vec2 aUV;', 'attribute vec3 aNormal;', 'attribute vec4 aColor;',
          'attribute vec2 aUV1;',
          'uniform mat4 uMVP;', 'uniform mat4 uBone;', 'uniform mat4 uEye;',
          'uniform vec4 uChanColor;', 'uniform vec3 uFogRange;',
          'varying vec4 vChan;', 'varying float vFog;']
    if lightCount:
        vs += ['uniform vec3 uLightDir[%d];' % lightCount, 'uniform vec3 uLightColor[%d];' % lightCount]
    for m in matrices:
        vs += ['uniform vec3 uTexMtx%dR0;' % m, 'uniform vec3 uTexMtx%dR1;' % m]
    vs += ['varying vec2 vTC%d;' % i for i in range(texCoords)]
    vs += ['void main()', '{',
           '    vec4 pos = vec4(aPos, 1.0);',
           '    vec3 n = normalize((uBone * vec4(aNormal, 0.0)).xyz);',
           '    vec3 eye = (uEye * pos).xyz;']
    # The channel: the material's colour or the vertex colour, lit by the lights or not
    source = 'aColor' if settings.get('chan_ctrl0_color') == 'vtx_color0' else 'uChanColor'
    alphaSource = 'aColor' if settings.get('chan_ctrl0_alpha') == 'vtx_color0' else 'uChanColor'
    light = 'vec3(1.0)'
    if settings.get('chan_ctrl0_color_light_enable') == 'light_on':
        vs += ['    vec3 light = vec3(0.0);']
        for i in range(lightCount):
            vs += ['    light += clamp(-dot(n, uLightDir[%d]), 0.0, 1.0) * uLightColor[%d];' % (i, i)]
        light = 'clamp(light, 0.0, 1.0)'
    vs += ['    vChan = vec4(%s.rgb * %s, %s.a);' % (source, light, alphaSource)]
    for i in range(texCoords):
        src = settings.get('tex_coord%d_src_param' % i, 'src_tex0')
        mtx = int(settings.get('tex_coord%d_mtx' % i, 'texmtx0')[6:] or 0)
        if src == 'src_nrm':
            tc = 'vec3(n.x * 0.5 + 0.5, n.y * -0.5 + 0.5, 1.0)'
        elif src == 'src_pos':
            tc = 'eye'
        elif src in ('src_tex1', 'src_tex2'):
            tc = 'vec3(aUV1, 1.0)'  # (a third UV set isn't read: the second stands in)
        else:
            tc = 'vec3(aUV, 1.0)'
        vs += ['    vTC%d = vec2(dot(uTexMtx%dR0, %s), dot(uTexMtx%dR1, %s));' % (i, mtx, tc, mtx, tc)]
    # (as the game: End may be nearer than Start, a fog thinning with distance)
    vs += ['    float fogSpan = abs(uFogRange.y - uFogRange.x) < 0.001 ? 0.001 : uFogRange.y - uFogRange.x;',
           '    vFog = uFogRange.z > 0.5 ? clamp((-eye.z - uFogRange.x) / fogSpan, 0.0, 1.0) : 0.0;',
           '    gl_Position = uMVP * pos;', '}']

    # Fragment shader: the indirect stages, then the TEV stages
    maps = _tevUsedMaps(settings)
    fs = ['uniform vec4 uReg0;', 'uniform vec4 uReg1;', 'uniform vec4 uReg2;',
          'uniform vec4 uKonst0;', 'uniform vec4 uKonst1;', 'uniform vec4 uKonst2;', 'uniform vec4 uKonst3;',
          'uniform vec3 uFogColor;', 'uniform float uOpaque;', 'uniform float uAlphaTest;', 'uniform float uAlphaRef;',
          'uniform float uAddsColor;',
          'varying vec4 vChan;', 'varying float vFog;']
    fs += ['varying vec2 vTC%d;' % i for i in range(texCoords)]
    for m in maps:
        fs += ['uniform sampler2D uMap%d;' % m, 'uniform vec2 uMapSize%d;' % m]
    indStages = min(_tevNum(settings, 'ind_stage_num'), 4)
    for i in range(indStages):
        fs += ['uniform vec4 uIndMtx%dA;' % i, 'uniform vec4 uIndMtx%dB;' % i]

    def coord(name):
        i = int(name[9:] or 0)  # tex_coordN
        return 'vTC%d' % i if i < texCoords else 'vec2(0.0)'

    fs += ['void main()', '{', '    vec4 zero = vec4(0.0);', '    vec4 one = vec4(1.0);']
    for i in range(indStages):
        m = int(settings.get('ind_stage%d_tex_map_order' % i, 'tex_map0')[7:] or 0)
        fs += ['    vec4 ind%dTex = texture2D(uMap%d, %s) - vec4(0.5);' % (i, m, coord(settings.get('ind_stage%d_tex_coord_order' % i, 'tex_coord0'))),
               '    vec2 indOffset%d = (uIndMtx%dA.xy * ind%dTex.a + uIndMtx%dA.zw * ind%dTex.r + uIndMtx%dB.xy * ind%dTex.r) * 255.0;'
               % (i, i, i, i, i, i, i)]
    fs += ['    vec4 reg0 = uReg0;', '    vec4 reg1 = uReg1;', '    vec4 reg2 = uReg2;', '    vec4 prev = one;']

    def rgbInput(v):
        if v in ('zero.rgb', 'one.rgb', 'tex.rgb', 'ras.rgb', 'prev.rgb', 'reg0.rgb', 'reg1.rgb', 'reg2.rgb'):
            return v
        if v == 'half_rgb':
            return 'vec3(0.5)'
        if v == 'konst_color.rgb':
            return 'konstColor'
        if v.endswith('.aaa') or v.endswith('.a'):
            return 'vec3(%s.a)' % v.split('.')[0]
        return 'vec3(0.0)'

    def alphaInput(v):
        if v == 'konst_alpha':
            return 'konstAlpha'
        if v.endswith('.a'):
            return v
        return '0.0'

    def konst(v, alpha):
        base, _, swizzle = v.partition('.')
        if base.startswith('konst_') and base.endswith('_8'):
            value = 'vec4(%s / 8.0)' % float(base[6])
        elif base[:5] == 'konst' and base[5:].isdigit():
            value = 'uKonst%s' % base[5:]
        else:
            value = 'one'
        if alpha:
            return '%s.%s' % (value, (swizzle or 'a')[0])
        return 'vec3(%s.%s)' % (value, swizzle[0]) if len(set(swizzle)) == 1 and len(swizzle) == 3 else '%s.rgb' % value

    def scale(v, x):
        return {'scale_2': '(%s) * 2.0', 'scale_4': '(%s) * 4.0', 'divide_2': '(%s) * 0.5'}.get(v, '%s') % x

    for i in range(min(_tevNum(settings, 'tev_stage_num'), 8)):
        g = lambda key, default: settings.get(key % i, default)
        m = int(g('stage%d_tex_map_order', 'tex_map0')[7:] or 0)
        texCoord = coord(g('stage%d_tex_coord_order', 'tex_coord0'))
        offset = g('stage_ind%d_offset', 'ind_offset_null')
        if offset.startswith('ind_offset') and offset[10:].isdigit() and int(offset[10:]) < indStages:
            texCoord = '(%s + indOffset%s / uMapSize%d)' % (texCoord, offset[10:], m)
        ras = 'vChan' if g('stage%d_ras_order', 'color_null') == 'color0a0' else 'one'
        fs += ['    {',
               '        vec4 ras = %s;' % ras,
               '        vec4 tex = texture2D(uMap%d, %s);' % (m, texCoord),
               '        vec3 konstColor = %s;' % konst(g('stage_color%d_konst', 'konst0.rgb'), False),
               '        float konstAlpha = %s;' % konst(g('stage_alpha%d_konst', 'konst0.a'), True)]
        a, b, c, d = (rgbInput(g('stage_color%d_' + x, 'zero.rgb')) for x in 'abcd')
        op = '-' if g('stage_color%d_op', 'op_add') == 'op_sub' else '+'
        bias = {'bias_add_half_rgb': ' + vec3(0.5)', 'bias_sub_half_rgb': ' - vec3(0.5)'}.get(g('stage_color%d_bias', ''), '')
        rgb = scale(g('stage_color%d_scale', 'scale_1'), '%s %s ((vec3(1.0) - %s) * %s + %s * %s)%s' % (d, op, c, a, c, b, bias))
        aa, ab, ac, ad = (alphaInput(g('stage_alpha%d_' + x, 'zero.a')) for x in 'abcd')
        aop = '-' if g('stage_alpha%d_op', 'op_add') == 'op_sub' else '+'
        abias = {'bias_add_half_a': ' + 0.5', 'bias_sub_half_a': ' - 0.5'}.get(g('stage_alpha%d_bias', ''), '')
        alpha = scale(g('stage_alpha%d_scale', 'scale_1'), '%s %s ((1.0 - %s) * %s + %s * %s)%s' % (ad, aop, ac, aa, ac, ab, abias))
        out, aout = g('stage_color%d_out_reg', 'prev'), g('stage_alpha%d_out_reg', 'prev')
        out = out if out in ('prev', 'reg0', 'reg1', 'reg2') else 'prev'
        aout = aout if aout in ('prev', 'reg0', 'reg1', 'reg2') else 'prev'
        fs += ['        vec3 rgb = clamp(%s, 0.0, 1.0);' % rgb,
               '        float alpha = clamp(%s, 0.0, 1.0);' % alpha,
               '        %s.rgb = rgb;' % out,
               '        %s.a = alpha;' % aout,
               '    }']

    fs += ['    vec4 color = vec4(mix(prev.rgb, uFogColor, vFog), prev.a);',
           '    if (uAlphaTest > 1.5 ? color.a > uAlphaRef : (uAlphaTest > 0.5 && color.a < uAlphaRef))',
           '        discard;',
           '    if (uOpaque > 0.5)',
           '        color.a = 1.0;',
           '    else if (color.a < 0.004 && uAddsColor < 0.5)',  # (added light shows whatever its alpha)
           '        discard;',
           '    gl_FragColor = color;', '}']
    return '\n'.join(vs) + '\n', '\n'.join(fs) + '\n'


def _indMatrix(srt):
    """An indirect matrix parameter (scale X/Y, rotation, translation X/Y) as the shader's two vec4s"""
    if not srt or len(srt) < 5:
        return (0.0, 0.0, 0.0, 0.0), (0.0, 0.0, 0.0, 0.0)
    sx, sy, r, tx, ty = srt[:5]
    c, s = math.cos(r), math.sin(r)
    return (sx * c, sx * s, -sy * s, sy * c), (tx, ty, 0.0, 0.0)


class _GLModel:
    """
    A model uploaded to the GPU. A skinned one (an actor's) has skinning data in its
    vertex arrays (buildArrays(..., skinned=True)).
    """

    def __init__(self, meshes, textures, camera, arrays, skinned=False):
        self.camera = camera
        self.skinned = skinned
        self.meshes = []  # (buffer, vertex count, texture, light map, specular map, _DrawState)
        uploaded = {}

        modes = {'repeat': QtGui.QOpenGLTexture.Repeat, 'mirror': QtGui.QOpenGLTexture.MirroredRepeat,
                 'clamp': QtGui.QOpenGLTexture.ClampToEdge}

        def upload(name, repeat=True, material=None):
            # Repeating as the material's sampler says, if it says
            if name not in textures:
                return None
            wrap = material.wrapOf(name) if material is not None else None
            if wrap is None:
                wrap = ('repeat', 'repeat') if repeat else ('clamp', 'clamp')
            if (name, wrap) not in uploaded:
                tex = QtGui.QOpenGLTexture(textures[name].convertToFormat(QtGui.QImage.Format_RGBA8888))
                tex.setWrapMode(QtGui.QOpenGLTexture.DirectionS, modes[wrap[0]])
                tex.setWrapMode(QtGui.QOpenGLTexture.DirectionT, modes[wrap[1]])
                tex.setMinMagFilters(QtGui.QOpenGLTexture.LinearMipMapLinear, QtGui.QOpenGLTexture.Linear)
                uploaded[name, wrap] = tex
            return uploaded[name, wrap]

        entries = []
        white = None
        for i, mesh in enumerate(meshes):
            data, count, meanZ = arrays[i]
            if not count:
                continue

            buffer = QtGui.QOpenGLBuffer(QtGui.QOpenGLBuffer.VertexBuffer)
            buffer.create()
            buffer.bind()
            buffer.allocate(data, len(data))
            buffer.release()

            state = _DrawState(mesh)
            # A material whose only texture is its light map (some clouds) is coloured by the
            # light map alone: as a colour texture too, it would be counted twice
            hasUVs = bool(mesh.uvs) and not (mesh.texture or '').lower().startswith('lm_')

            # (texture unit, texture or None, the shader flag saying it's used)
            units = [
                (0, upload(mesh.texture, True, mesh.material) if hasUVs else None, 'uUseTex'),
                (1, upload(state.light, False) if state.light else None, 'uUseLight'),
                (2, upload(state.spec, False) if state.spec else None, 'uUseSpec'),
                (3, upload(state.ind, True, mesh.material) if hasUVs and state.ind else None, 'uUseInd'),
                (4, upload(state.color2, True, mesh.material) if hasUVs and state.color2 else None, 'uUseTex2'),
                (5, upload(state.ind2, True, mesh.material) if hasUVs and state.ind2 else None, 'uUseInd2'),
            ]
            if state.shader and mesh.material is not None:
                samplers = dict(mesh.material.textures)
                for number in _tevUsedMaps(state.shader):
                    name = samplers.get('_a%d' % number)
                    tex = upload(name, not name.lower().startswith('lm_'), mesh.material) if name else None
                    if tex is None:
                        # A map the material doesn't have (stages that don't read it): white
                        if white is None:
                            image = QtGui.QImage(1, 1, QtGui.QImage.Format_RGBA8888)
                            image.fill(QtGui.QColor(255, 255, 255, 255))
                            white = uploaded['', ('repeat', 'repeat')] = QtGui.QOpenGLTexture(image)
                        state.tevMaps.append((number, white, (1, 1)))
                    else:
                        state.tevMaps.append((number, tex, (textures[name].width(), textures[name].height())))
            entries.append((state.onTop, not state.opaque, state.priority if not state.opaque else 0, meanZ,
                            (buffer, count, units, state, mesh.boneIndex)))

        # Opaque meshes first, then translucent ones by the materials' priority (far
        # layers have the lowest), far to near within a priority
        entries.sort(key=lambda e: e[:4])
        self.meshes = [e[4] for e in entries]
        self.textures = list(uploaded.values())

        self.skeleton = meshes[0].skeleton if meshes else None
        boneAnim = self.skeleton is not None and self.skeleton.anim is not None and any(
            entry[1] for entry in self.skeleton.anim.bones.values())
        self.animated = boneAnim or any(mesh[3].anim is not None for mesh in self.meshes)
        self.backdrop = self._backdrop(meshes, arrays)

    def _backdrop(self, meshes, arrays):
        """
        The model-space box (left, right, bottom, top, Z) of the farthest opaque mesh
        (the sky, usually), in its bone's rest position; None if there's none
        """
        bones = self.skeleton.matrices(0) if self.skeleton is not None else []
        best = None
        for i, mesh in enumerate(meshes):
            if not arrays[i][1] or mesh.material is None \
                    or mesh.material.info('gsys_render_state_mode', 'opaque') != 'opaque':
                continue
            if best is None or arrays[i][2] < arrays[best][2]:
                best = i

        if best is None:
            return None

        mesh = meshes[best]
        bone = bones[mesh.boneIndex] if mesh.boneIndex < len(bones) else QtGui.QMatrix4x4()
        points = [bone.map(QtGui.QVector3D(*p)) for p in mesh.positions]
        xs, ys = [p.x() for p in points], [p.y() for p in points]
        return min(xs), max(xs), min(ys), max(ys), sum(p.z() for p in points) / len(points)

    def boneMatrices(self, frame):
        """
        Every bone's world matrix at a frame (identity if there's no skeleton); for a
        skinned model, its skinning matrices
        """
        if self.skeleton is None:
            return []
        return self.skeleton.skinMatrices(frame) if self.skinned else self.skeleton.matrices(frame)

    def destroy(self):
        for mesh in self.meshes:
            mesh[0].destroy()
        for tex in self.textures:
            tex.destroy()


class _GLRenderer:
    """
    An offscreen OpenGL renderer for models: its context, shader and framebuffer.
    Check .ok after creating it. Must be used from the GUI thread.
    """

    useFog = False

    # The skinned shader's number of matrices (0: models aren't skinned)
    skinSlots = 0

    # Framebuffer multisampling
    samples = 0

    # Whether the specular map is masked by the colour texture's alpha (as the actors'
    # shaders do), rather than scaled by the material's spec_power
    specularByAlpha = False

    def __init__(self):
        self.ok = False
        self.models = {}
        self.fbo = None
        self.fbos = {}  # (width, height) power-of-two buckets -> framebuffer (see _begin)
        self.resolveFbos = {}  # the same, single-sampled: multisampled pictures are resolved into them
        self.readPixels = None  # glReadPixels, if it can be called (see _pixelReader)
        self.flipY = False
        self.uniforms = {}  # uniform name -> location in the shader (see _u)
        self.tevPrograms = {}  # backgrounds' per-material shaders (see _tevProgram)
        self.attributeLocations = []

        fmt = QtGui.QSurfaceFormat()
        fmt.setVersion(2, 1)
        self.context = QtGui.QOpenGLContext()
        self.context.setFormat(fmt)
        if not self.context.create():
            return

        self.surface = QtGui.QOffscreenSurface()
        self.surface.setFormat(self.context.format())
        self.surface.create()
        if not self.surface.isValid() or not self.context.makeCurrent(self.surface):
            return

        try:
            profile = QtGui.QOpenGLVersionProfile()
            profile.setVersion(2, 0)
            try:
                self.gl = self.context.versionFunctions(profile)
            except ImportError:
                # PyQt5 imports the wrappers (PyQt5._QOpenGLFunctions_2_0) by name; a
                # frozen build without them falls back to the slower renderer
                return
            if self.gl is None:
                return
            self.gl.initializeOpenGLFunctions()
            self.readPixels = self._pixelReader()

            vertexShader = _VERTEX_SHADER
            if self.skinSlots:
                vertexShader = '#define SKIN_SLOTS %d\n' % self.skinSlots + vertexShader
            self.program = QtGui.QOpenGLShaderProgram()
            if not (self.program.addShaderFromSourceCode(QtGui.QOpenGLShader.Vertex, vertexShader)
                    and self.program.addShaderFromSourceCode(QtGui.QOpenGLShader.Fragment, _FRAGMENT_SHADER)
                    and self.program.link()):
                return
        finally:
            self.context.doneCurrent()

        self.ok = True

    def has(self, path):
        return path in self.models

    def _tevProgram(self, settings, lights, locations):
        """
        The compiled shader for a material's settings (cached), with the main program's
        attribute locations, and its uniform location cache; None if it doesn't compile
        """
        key = (repr(sorted(settings.items())), lights)
        entry = self.tevPrograms.get(key, False)
        if entry is False:
            vertex, fragment = tevShaderSources(settings, lights)
            program = QtGui.QOpenGLShaderProgram()
            for name, location in locations:
                program.bindAttributeLocation(name, location)
            if (program.addShaderFromSourceCode(QtGui.QOpenGLShader.Vertex, vertex)
                    and program.addShaderFromSourceCode(QtGui.QOpenGLShader.Fragment, fragment)
                    and program.link()):
                entry = (program, {})
            else:
                print('Background shader did not compile:', program.log())
                entry = None
            self.tevPrograms[key] = entry
        return entry

    def _u(self, name):
        """
        The shader's location of a uniform, looked up once (by name, every value set
        would look it up again)
        """
        location = self.uniforms.get(name)
        if location is None:
            location = self.uniforms[name] = self.program.uniformLocation(name)
        return location

    def setSamples(self, samples):
        """
        Changes the framebuffer multisampling (its framebuffers are made again)
        """
        if samples == self.samples:
            return
        self.samples = samples
        if self.ok and self.fbos:
            self.context.makeCurrent(self.surface)
            self.fbo = None
            self.fbos.clear()  # freed while their context is current
            self.resolveFbos.clear()
            self.context.doneCurrent()

    def _pixelReader(self):
        """
        glReadPixels as a ctypes function (PyQt's wrapper returns pixels as Python
        values), or None: pictures are then read with QOpenGLFramebufferObject.toImage
        """
        try:
            address = int(self.context.getProcAddress(b'glReadPixels') or 0)
            if not address and sys.platform == 'win32':
                address = ctypes.cast(ctypes.WinDLL('opengl32').glReadPixels, ctypes.c_void_p).value or 0
            if not address:
                return None
            kind = ctypes.WINFUNCTYPE if sys.platform == 'win32' else ctypes.CFUNCTYPE
            return kind(None, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                        ctypes.c_uint, ctypes.c_uint, ctypes.c_void_p)(address)
        except Exception:
            return None

    def upload(self, path, meshes, textures, camera, arrays):
        """
        Puts a loaded model on the GPU
        """
        self.context.makeCurrent(self.surface)
        try:
            if path in self.models:
                self.models[path].destroy()
            self.models[path] = _GLModel(meshes, textures, camera, arrays, bool(self.skinSlots))
        finally:
            self.context.doneCurrent()

    def isAnimated(self, path):
        """
        Whether an uploaded model has anything that moves
        """
        model = self.models.get(path)
        return model is not None and model.animated

    def _begin(self, width, height):
        """
        Binds a cleared width x height framebuffer and the shader, ready to draw models.
        Returns the vertex attributes' (location, byte offset, floats).
        """
        gl = self.gl
        # Framebuffers come in power-of-two sizes, kept for reuse: pictures of every
        # size draw into a corner of one instead of each making its own
        bucket = tuple(max(32, 1 << (max(1, n) - 1).bit_length()) for n in (width, height))
        self.fbo = self.fbos.get(bucket)
        if self.fbo is None:
            fboFormat = QtGui.QOpenGLFramebufferObjectFormat()
            fboFormat.setAttachment(QtGui.QOpenGLFramebufferObject.Depth)
            fboFormat.setSamples(self.samples)
            self.fbo = self.fbos[bucket] = QtGui.QOpenGLFramebufferObject(bucket[0], bucket[1], fboFormat)
        self.size = width, height

        # Read straight into a picture (see _end): drawn upside down, so the winding flips
        self.flipY = self.readPixels is not None
        gl.glFrontFace(GL_CW if self.flipY else GL_CCW)
        self.fbo.bind()
        gl.glViewport(0, 0, width, height)
        gl.glDisable(GL_SCISSOR_TEST)
        gl.glClearColor(0.0, 0.0, 0.0, 0.0)
        gl.glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT)

        gl.glDisable(GL_CULL_FACE)
        gl.glEnable(GL_DEPTH_TEST)
        gl.glDepthFunc(GL_LEQUAL)
        gl.glEnable(GL_BLEND)

        program = self.program
        program.bind()
        attributes = [('aPos', 0, 3), ('aUV', 12, 2), ('aNormal', 20, 3), ('aColor', 32, 4)]
        if self.skinSlots:
            attributes += [('aSkinIndex', 48, 4), ('aSkinWeight', 64, 4)]
        locations = [(program.attributeLocation(name), offset, size) for name, offset, size in attributes]
        self.attributeLocations = [(name, program.attributeLocation(name)) for name, _, _ in attributes[:4]]
        if not self.skinSlots:
            locations.append((_UV1_LOCATION, 48, 2))
            self.attributeLocations.append(('aUV1', _UV1_LOCATION))
        for loc, _, _ in locations:
            program.enableAttributeArray(loc)
        program.setUniformValue(self._u('uTex'), 0)
        program.setUniformValue(self._u('uLight'), 1)
        program.setUniformValue(self._u('uSpec'), 2)
        program.setUniformValue(self._u('uInd'), 3)
        program.setUniformValue(self._u('uTex2'), 4)
        program.setUniformValue(self._u('uInd2'), 5)
        program.setUniformValue(self._u('uColor'), QtGui.QVector4D(0.5, 0.5, 0.5, 1.0))
        program.setUniformValue(self._u('uSpecByAlpha'), 1.0 if self.specularByAlpha else 0.0)
        return locations

    def _drawModel(self, model, viewMatrix, frame, locations, normalMatrix=None):
        """
        Draws an uploaded model through a projection * view matrix, at an animation
        frame (60 per second). normalMatrix turns the normals into view space (for the
        light and reflection maps; default: they're already)
        """
        gl, program = self.gl, self.program
        bones = model.boneMatrices(frame)
        stride = (_SKINNED_FLOATS if model.skinned else _VERTEX_FLOATS) * 4
        if model.skinned:
            program.setUniformValueArray(self._u('uSkin'), bones[:self.skinSlots])

        if self.flipY:
            viewMatrix = _FLIP_Y * viewMatrix
        fogs = self.useFog and (model.camera or {}).get('fog')
        lights = (model.camera or {}).get('lights', [])[:4] if self.useFog else []
        for buffer, count, units, state, boneIndex in model.meshes:
            bone = bones[boneIndex] if not model.skinned and boneIndex < len(bones) else QtGui.QMatrix4x4()
            if state.shader and self.useFog and not model.skinned:
                tev = self._tevProgram(state.shader, len(lights), self.attributeLocations)
                if tev is not None:
                    self._drawTev(tev, state, buffer, count, stride, locations, viewMatrix, bone, frame, fogs, lights)
                    program.bind()
                    continue
            fog = fogs.get(state.fog) if fogs and state.light and not state.sky else None
            program.setUniformValue(self._u('uFog'), QtGui.QVector4D(fog[0], fog[1], 1.0, 0.0) if fog else QtGui.QVector4D())
            if fog:
                program.setUniformValue(self._u('uFogColor'), QtGui.QVector3D(*fog[2]))
                program.setUniformValue(self._u('uFogDir'), QtGui.QVector3D(*fog[3]))
                program.setUniformValue(self._u('uEye'), self._eye * bone)
            program.setUniformValue(self._u('uMVP'), viewMatrix * bone)
            program.setUniformValue(self._u('uBone'), normalMatrix * bone if normalMatrix is not None else bone)
            self._applyState(state, frame)

            for unit, tex, flag in units:
                if tex is not None:
                    tex.bind(unit)
                program.setUniformValue(self._u(flag), 1.0 if tex is not None else 0.0)

            buffer.bind()
            for loc, offset, size in locations:
                program.setAttributeBuffer(loc, GL_FLOAT, offset, size, stride)
            gl.glDrawArrays(GL_TRIANGLES, 0, count)
            buffer.release()

            for unit, tex, _ in units:
                if tex is not None:
                    tex.release(unit)

    def _drawTev(self, tev, state, buffer, count, stride, locations, viewMatrix, bone, frame, fogs, lights):
        """
        Draws a mesh with the shader built from its material's settings (tevShaderSources)
        """
        gl = self.gl
        program, cache = tev
        program.bind()

        def u(name):
            location = cache.get(name)
            if location is None:
                location = cache[name] = program.uniformLocation(name)
            return location

        settings, params = state.shader, state.paramsAt(frame)
        self._applyBlend(state)
        program.setUniformValue(u('uMVP'), viewMatrix * bone)
        program.setUniformValue(u('uBone'), bone)
        program.setUniformValue(u('uEye'), self._eye * bone)
        program.setUniformValue(u('uChanColor'), QtGui.QVector4D(*tuple(params.get('mat_color0', (1.0, 1.0, 1.0, 1.0)))[:4]))
        for i, (direction, color) in enumerate(lights):
            # (the environment's light Direction points at the light here: lit faces face it,
            # like the beach's sky card)
            program.setUniformValue(u('uLightDir[%d]' % i), QtGui.QVector3D(*[-v for v in direction]))
            program.setUniformValue(u('uLightColor[%d]' % i), QtGui.QVector3D(*color))
        for m in _tevMatrices(settings):
            row0, row1 = _texMatrix(params.get('texmtx%d' % m))
            program.setUniformValue(u('uTexMtx%dR0' % m), QtGui.QVector3D(*row0))
            program.setUniformValue(u('uTexMtx%dR1' % m), QtGui.QVector3D(*row1))
        for i in range(3):
            program.setUniformValue(u('uReg%d' % i), QtGui.QVector4D(*tuple(params.get('tev_color%d' % i, (1.0, 1.0, 1.0, 1.0)))[:4]))
        for i in range(4):
            program.setUniformValue(u('uKonst%d' % i), QtGui.QVector4D(*tuple(params.get('konst%d' % i, (1.0, 1.0, 1.0, 1.0)))[:4]))
        for i in range(min(_tevNum(settings, 'ind_stage_num'), 4)):
            a, b = _indMatrix(params.get('ind_texmtx%d' % i))
            program.setUniformValue(u('uIndMtx%dA' % i), QtGui.QVector4D(*a))
            program.setUniformValue(u('uIndMtx%dB' % i), QtGui.QVector4D(*b))
        fog = fogs.get(_tevNum(settings, 'fog_index', -1)) if fogs else None
        program.setUniformValue(u('uFogRange'), QtGui.QVector3D(fog[0], fog[1], 1.0) if fog else QtGui.QVector3D())
        if fog:
            program.setUniformValue(u('uFogColor'), QtGui.QVector3D(*fog[2]))
        program.setUniformValue(u('uOpaque'), 1.0 if state.opaque else 0.0)
        program.setUniformValue(u('uAddsColor'), 1.0 if state.blend and state.src == GL_ONE else 0.0)
        program.setUniformValue(u('uAlphaTest'), state.alphaTest)
        program.setUniformValue(u('uAlphaRef'), float(state.alphaRef))

        for number, tex, size in state.tevMaps:
            tex.bind(number)
            program.setUniformValue(u('uMap%d' % number), number)
            program.setUniformValue(u('uMapSize%d' % number), QtGui.QVector2D(*size))
        buffer.bind()
        for loc, offset, size in locations:
            program.setAttributeBuffer(loc, GL_FLOAT, offset, size, stride)
        gl.glDrawArrays(GL_TRIANGLES, 0, count)
        buffer.release()
        for number, tex, _ in state.tevMaps:
            tex.release(number)

    def _end(self, locations):
        """
        Finishes drawing: returns the framebuffer's picture
        """
        gl = self.gl
        gl.glDepthMask(True)
        gl.glDisable(GL_CULL_FACE)
        gl.glDisable(GL_SCISSOR_TEST)
        for loc, _, _ in locations:
            self.program.disableAttributeArray(loc)
        self.program.release()
        gl.glFrontFace(GL_CCW)
        width, height = self.size
        if self.flipY:
            # Only the picture's own pixels come back (not the whole framebuffer), into
            # the image directly: the slow part of drawing pictures was reading them
            source = self.fbo
            if self.samples:
                source = self.resolveFbos.get((self.fbo.width(), self.fbo.height()))
                if source is None:
                    source = self.resolveFbos[self.fbo.width(), self.fbo.height()] = \
                        QtGui.QOpenGLFramebufferObject(self.fbo.width(), self.fbo.height())
                area = QtCore.QRect(0, 0, width, height)
                QtGui.QOpenGLFramebufferObject.blitFramebuffer(source, area, self.fbo, area)
            image = QtGui.QImage(width, height, QtGui.QImage.Format_ARGB32_Premultiplied)
            source.bind()
            self.readPixels(0, 0, width, height, GL_BGRA, GL_UNSIGNED_BYTE, int(image.bits()))
            source.release()
            self.fbo.release()
            return image
        self.fbo.release()
        image = self.fbo.toImage()
        if (width, height) == (image.width(), image.height()):
            return image
        return image.copy(0, image.height() - height, width, height)  # GL's origin is the bottom left

    def _applyState(self, state, frame):
        """
        Sets up blending, depth, culling and the shader's material values for a mesh
        """
        gl, program = self.gl, self.program
        self._applyBlend(state)
        self._applyValues(state, frame)

    def _applyBlend(self, state):
        """
        Sets up blending, depth and culling for a mesh
        """
        gl = self.gl

        # The colour uses the material's blending; the alpha always builds up as
        # "covered", so the image composites correctly over the editor
        if state.blend:
            gl.glBlendFuncSeparate(state.src, state.dst, GL_ONE, GL_ONE_MINUS_SRC_ALPHA)
        else:
            gl.glBlendFuncSeparate(GL_ONE, GL_ZERO, GL_ONE, GL_ZERO)
        gl.glDepthMask(state.depthWrite)
        gl.glDepthFunc(GL_ALWAYS if state.onTop else GL_LEQUAL)

        if state.cullBack or state.cullFront:
            gl.glEnable(GL_CULL_FACE)
            gl.glCullFace(GL_BACK if state.cullBack else GL_FRONT)
        else:
            gl.glDisable(GL_CULL_FACE)

    def _applyValues(self, state, frame):
        """
        Sets the main shader's material values for a mesh
        """
        program = self.program
        values = state.values(frame)
        row0, row1 = values['texMatrix']
        program.setUniformValue(self._u('uOpaque'), 1.0 if state.opaque else 0.0)
        program.setUniformValue(self._u('uDecal'), 1.0 if state.decal else 0.0)
        program.setUniformValue(self._u('uMask'), 1.0 if state.mask else 0.0)
        program.setUniformValue(self._u('uTintMultiply'), 1.0 if self.specularByAlpha and not state.tintMix else 0.0)
        program.setUniformValue(self._u('uAlphaTest'), state.alphaTest)
        program.setUniformValue(self._u('uAlphaRef'), float(state.alphaRef))
        program.setUniformValue(self._u('uUseTev'), 1.0 if values['useTev'] else 0.0)
        program.setUniformValue(self._u('uTevOpacity'), float(values['tevOpacity']))
        program.setUniformValue(self._u('uAdditive'), 1.0 if state.blend and state.dst == GL_ONE else 0.0)
        program.setUniformValue(self._u('uTev0'), QtGui.QVector4D(*values['tev0']))
        program.setUniformValue(self._u('uTev1'), QtGui.QVector4D(*values['tev1']))
        program.setUniformValue(self._u('uMatColor'), QtGui.QVector4D(*values['matColor']))
        program.setUniformValue(self._u('uSpecPower'), float(values['specPower']))
        program.setUniformValue(self._u('uTexRow0'), QtGui.QVector3D(*row0))
        program.setUniformValue(self._u('uTexRow1'), QtGui.QVector3D(*row1))
        program.setUniformValue(self._u('uTexSphere'), 1.0 if state.sphereMap else 0.0)
        program.setUniformValue(self._u('uAmbient'), float(state.ambient))
        for prefix, key in (('uInd', 'indMatrix'), ('uTex2', 'color2Matrix'), ('uInd2', 'ind2Matrix')):
            row0, row1 = values[key]
            program.setUniformValue(self._u(prefix + 'Row0'), QtGui.QVector3D(*row0))
            program.setUniformValue(self._u(prefix + 'Row1'), QtGui.QVector3D(*row1))
        program.setUniformValue(self._u('uIndScale'), QtGui.QVector2D(*values['indScale']))
        program.setUniformValue(self._u('uInd2Scale'), QtGui.QVector2D(*values['ind2Scale']))


class GLBackgroundRenderer(_GLRenderer):
    """
    Offscreen OpenGL renderer for zone backgrounds. Check .ok after creating it.
    Must be used from the GUI thread.
    """

    useFog = True  # backgrounds draw their fog (actors don't)
    _eye = QtGui.QMatrix4x4()

    def render(self, jobs, viewRect, width, height, frame=0.0, options=None):
        """
        Renders the zones' backgrounds as the game shows them with the screen centred on
        the view, at an animation frame (60 per second). jobs: [(path, zone rect,
        camera mode, camera zoom)] of uploaded models; rects in level units, Y going
        down. options: dvrender.ViewOptions. Returns a width x height QImage of the
        whole view, transparent outside the zones.
        """
        self.context.makeCurrent(self.surface)
        try:
            return self._render(jobs, viewRect, width, height, frame, options)
        finally:
            self.context.doneCurrent()

    def _render(self, jobs, viewRect, width, height, frame, options):
        gl = self.gl
        locations = self._begin(width, height)
        gl.glEnable(GL_SCISSOR_TEST)

        viewX, viewY, viewW, viewH = viewRect
        for path, zoneRect, camMode, camZoom in jobs:
            model = self.models.get(path)
            if model is None:
                continue

            zoneX, zoneY, zoneW, zoneH = zoneRect

            # Only the part of the view inside the zone (scissor Y counts from the bottom of
            # the framebuffer, which is the picture's top when drawn upside down: see _begin)
            left = max(0, math.floor((zoneX - viewX) / viewW * width))
            right = min(width, math.ceil((zoneX + zoneW - viewX) / viewW * width))
            top = max(0, math.floor((zoneY - viewY) / viewH * height))
            bottom = min(height, math.ceil((zoneY + zoneH - viewY) / viewH * height))
            if right <= left or bottom <= top:
                continue

            gl.glScissor(left, top if self.flipY else height - bottom, right - left, bottom - top)
            gl.glClear(GL_DEPTH_BUFFER_BIT)
            self._eye = self._eyeMatrix(model, zoneRect, camMode, camZoom, viewRect, options)
            self._drawModel(model, self._matrix(model, zoneRect, camMode, camZoom, viewRect, options),
                            frame, locations)

        return self._end(locations)

    @staticmethod
    def _eyeMatrix(model, zoneRect, camMode, camZoom, viewRect, options=None):
        """
        The model placed relative to the game's camera (_matrix without the projection):
        where the fog measures its distances from
        """
        cam = dvrender._ZoneCamera(model.camera, zoneRect[2], zoneRect[3], camMode, camZoom)
        frame = dvrender.liveFrame(cam, zoneRect, viewRect, options)
        matrix = QtGui.QMatrix4x4()
        matrix.translate(cam.modelX - frame.camX, cam.modelY - frame.camY, cam.modelZ - cam.cameraZ)
        return matrix

    @staticmethod
    def _clampView(center, half, low, high):
        """
        A view centre moved so [center - half, center + half] stays within [low, high]
        (centred on it if the view is bigger)
        """
        if high - low <= 2 * half:
            return (low + high) / 2
        return min(max(center, low + half), high - half)

    @staticmethod
    def _matrix(model, zoneRect, camMode, camZoom, viewRect, options=None):
        """
        The game's camera for this zone placed for the editor's view (see
        dvrender.ViewOptions), as a projection * view * model matrix covering the view
        """
        zoneX, zoneY, zoneW, zoneH = zoneRect
        viewX, viewY, viewW, viewH = viewRect
        cam = dvrender._ZoneCamera(model.camera, zoneW, zoneH, camMode, camZoom)
        frame = dvrender.liveFrame(cam, zoneRect, viewRect, options)

        # The frustum showing the whole view (zone coordinates, Y going up)
        near = dvrender._NEAR
        left, right, bottom, top = cam.frustum(frame, viewX - zoneX, viewX + viewW - zoneX,
                                               zoneY - viewY - viewH, zoneY - viewY, near)

        # Filling the view, keep the farthest solid layer (the sky) covering it: in
        # zones taller or wider than the game's levels, the view would otherwise move
        # past its edges. The picture's shift is limited instead (it moves near and far
        # scenery alike), so the background stops scrolling there. At the level's scale
        # the picture stays where the game has it.
        if options is not None and options.fillView and model.backdrop is not None:
            boxLeft, boxRight, boxBottom, boxTop, z = model.backdrop
            depth = cam.cameraZ - (z + cam.modelZ)
            if depth > near:
                scale = depth / near
                clamp = GLBackgroundRenderer._clampView
                halfW, halfH = (right - left) / 2, (top - bottom) / 2
                centerX = (clamp(frame.camX + (left + halfW) * scale, halfW * scale,
                                 boxLeft + cam.modelX, boxRight + cam.modelX) - frame.camX) / scale
                centerY = (clamp(frame.camY + (bottom + halfH) * scale, halfH * scale,
                                 boxBottom + cam.modelY, boxTop + cam.modelY) - frame.camY) / scale
                left, right, bottom, top = centerX - halfW, centerX + halfW, centerY - halfH, centerY + halfH

        matrix = QtGui.QMatrix4x4()
        matrix.frustum(left, right, bottom, top, near, _FAR)
        matrix.translate(-frame.camX, -frame.camY, -cam.cameraZ)
        matrix.translate(cam.modelX, cam.modelY, cam.modelZ)
        return matrix


class GLActorRenderer(_GLRenderer):
    """
    Offscreen OpenGL renderer for actors' models (skinned and animated), one model per
    picture. Check .ok after creating it. Must be used from the GUI thread.
    """
    samples = 4
    specularByAlpha = True

    def __init__(self):
        # As many skinning matrices as the driver takes (actors use the few dozen their
        # vertices need: Bowser 68, see Skeleton.compactSlots)
        for slots in (128, 72, 48):
            self.skinSlots = slots
            super().__init__()
            if self.ok:
                return

    def render(self, path, matrix, width, height, frame=0.0, normalMatrix=None, extra=()):
        """
        A width x height picture of an uploaded model through a projection * view
        matrix, at an animation frame (60 per second); transparent around it.
        normalMatrix: the model's turn, for its shading (see _drawModel). extra: more
        models in the same picture, [(path, matrix, normalMatrix)] (parts like wings).
        """
        self.context.makeCurrent(self.surface)
        try:
            locations = self._begin(width, height)
            for path, matrix, normalMatrix in [(path, matrix, normalMatrix)] + list(extra):
                model = self.models.get(path)
                if model is not None:
                    self._drawModel(model, matrix, frame, locations, normalMatrix)
            return self._end(locations)
        finally:
            self.context.doneCurrent()


class GLModelLoadThread(QtCore.QThread):
    """
    Loads a background model and prepares its vertex data off the GUI thread
    """
    loaded = QtCore.pyqtSignal(str, object)   # path, (meshes, textures, camera, arrays)
    failed = QtCore.pyqtSignal(str, str)      # path, error message

    def __init__(self, path, parent=None):
        super().__init__(parent)
        self.path = path

    def run(self):
        try:
            meshes, textures, camera = dvrender.getDistantView(self.path)
            arrays = buildArrays(meshes)
        except Exception as e:
            self.failed.emit(self.path, str(e) or type(e).__name__)
            return

        self.loaded.emit(self.path, (meshes, textures, camera, arrays))
