# Sprite settings research

What the unknown settings in `yaz0data/games/NSMBU/spritedata.xml` do, read from the game's code.
Each entry gives the sprite, the field, and the evidence: the Deluxe (Switch, v1.0.0 main) function
address and the code line. Wii U and Deluxe share the sprite data, so findings apply to both.

## Method

- Sprite -> profile: `codedx/source/profile.cpp` `spriteToProfileList`.
- Profile -> actor: the `registerProfile_*` functions (`Profile__ctor(&info, create, id, name, ...)`),
  plus `actor_internal_names.json` for the rest. The create function gives the vtable; slot 5 is
  onCreate, slot 8 onExecute. State methods are found through the StateID objects that the static
  init functions fill in (either a vtable offset such as 364 = slot 91, or a function pointer).
- Code: the decompiled corpus (`nsmbud-reverse/decompiled/src`), and capstone disassembly where
  the corpus types a function badly.
- Level data: every sprite in the Deluxe `romfs/Course/*.sarc` and Wii U
  `content/Common/course_res_pack/*.szs` levels (101,724 sprites) to see which values Nintendo uses.
- "No read found" means no read of those bits was found in the actor's create function, constructor
  chain, vtable functions or state functions (two calls deep). It is strong evidence that a field does
  nothing, not proof.
- "Not used" in spritedata.xml comments needs two independent checks to agree: no read in the
  decompiled code, and no read in the disassembly of the same functions (every `ldr/ldrb/ldrh` from
  actor offsets 0x14-0x1B is followed through `ubfx`/`lsr`/`and`/`tst`/moves for 40 instructions; a
  value that is stored, passed to a call or used any other way counts as all of its bits read).
  Controllers, tags, spawners and generators are left out of this automatic check, because other
  actors may read their settings. 45 fields were marked this way.

## Layout facts

From `NSMBU-Headers` `map/CourseData.h` (`MapActorData`) and `actor/ActorCreateParam.h`, checked
against `Actor__ctor` (0x60002C54) and `StageActor__ctor` (0x600002A0):

| Sprite data | Game field | Actor offset |
|---|---|---|
| nybbles 1-2 | switch flag 1 (event ID) | +0x21C |
| nybbles 3-4 | switch flag 0 (event ID) | +0x21B |
| nybbles 5-12 | param_0 (settings 1) | +0x14 (`FIELD_U32(a1, 20)`) |
| nybbles 13-20 | param_1 (settings 2) | +0x18 (`FIELD_U32(a1, 24)`) |
| nybbles 21-22 | movement ID | +0x1C |
| nybbles 23-24 | link ID | +0x1D |
| layer | layer | +0x56 |

`switch_flags` is a big-endian u16 whose low byte is flag 0, so nybbles 3-4 are flag 0.
Nybble N of settings 1 is bits `(12-N)*4 .. +3`; nybble N of settings 2 is bits `(20-N)*4 .. +3`.

`FIELD_U32(dword_60C99DD4, 764)` is the game mode: 2 = Coin Battle, 4 = Challenge mode.

## Findings

### 65 Coin (profile 395 ActorCoin; onCreate 0x60576F3C, onExecute 0x60577238)

| Field | Finding | Evidence |
|---|---|---|
| n8 bit 2 ("Falls when POW is used", was mask 1) | Fall flag. Nintendo sets n8 = 2 on 206 coins, all in POW levels (2-5, 2-6, 3-1, 3-3, 7-3, 47-2; one area of 40-9 has no POW). Mask 1 is never set. When the coin starts falling (state 0x60CAED48, begin = `CoinBase::vf16C` 0x6057AF9C) it marks its spawn tile so it is not spawned again. Mask changed to 2. | `if ((v2 & 0x20000) != 0) FIELD_U8(a1, 7340) = 1;` (0x60576F3C); `if (FIELD_U8(a1, 7340)) MovementBlockCoinBase__vf150(a1);` (0x6057AF9C) -> `sub_60716778(TileMgr_instance, x, -y, layer)` (0x605D00FC) |
| n10 Z-Order | Non-zero: depth -3000 | `FIELD_U32(a1, 7392) = (v2 >> 8) & 0xF;` -> `if (FIELD_U32(a1, 7392)) v2 = -985956352;` (0xC53B8000 = -3000.0, sub_60579AE4) |
| n13 -> Follows Water Level | Stores the water level and follows it each frame | `v6 = (FIELD_U32(a1, 24) >> 28) & 1; FIELD_U32(a1, 7492) = v6;` `FIELD_U32(a1, 7488) = FIELD_U32(EnemyCounterMaybe_instance, 944);` (0x60576F3C); onExecute: `FIELD_F32(a1, 112) = FIELD_F32(a1, 6796) + (FIELD_F32(a1, 7484) + (v11 - FIELD_F32(a1, 7488)));` after `checkLiquidCollisions` |
| n17 -> Challenge Mode Coin | In Challenge mode, adds the actor to a list of up to 32 (`(dword_60C99DD4+196)+588`). Use of the list not decoded. 438 coins use it. | `if (FIELD_U32(dword_60C99DD4, 764) == 4 && (FIELD_U8(a1, 25) & 0x10) != 0) sub_60003D84(a1);` |
| n19 Movement Type | 0 -> movement type 3 (path), 1-14 -> type 4 (two-way), 15 -> no movement, skips the tile check, starts in the falling state | `v9 = 4; if (!v7) v9 = 3; *v8 = v9;` / `if (v7 == 240 ...) *v8 = 0;` / `v14 = &dword_60CAED48` for 0xF0 |
| onCreate | Returns 2 (not spawned) when the spawn tile's flag is set, unless n19 = 15 | `if ((FIELD_U32(a1, 24) & 0xF0) == 0xF0 \|\| (v3 = sub_605D00B8(a1), result = 2, !v3))` |
| n6 bit 8, n11, n12, n20 | No read found | |

### 158 Dash Coin (profile 411; profile 414 = sprite 325 shares the code; onCreate 0x60588DE4)

| Field | Finding | Evidence |
|---|---|---|
| n4 | Low nybble of switch flag 0; the actor never reads +0x21B | no read of `FIELD_U8(a1, 539)` in its functions |
| n5 ("Appears in Coin Battle only") | Confirmed: non-zero only spawns in game mode 2 | `if (v2 < 0x10000000 \|\| FIELD_U32(dword_60C99DD4, 764) == 2)` else `return 2` |
| n6 bit 8 -> Rotation Attach Mode | Passed to the movement handler (+0x86). In `sub_606B140C`, for movement type 1 a set flag skips the "circle around the controller" placement and uses the generic attach `sub_606D465C`. Partly understood. Bits 1/2/4 go to +0x84 (flip 180, upside down), +0x87 (gyroscopic) and +0x85 (adds +-90, tilted). | `v49 = (v20 & 0x4000000) != 0; v50 = (v20 & 0x8000000) != 0; v51 = HIBYTE(v20) & 1; v53 = (v20 & 0x2000000) != 0;` -> `MovementHandler_initFromStruct` (0x606B09F0) `FIELD_U8(a1, 0x86) = *((_BYTE *)info + 33);` -> 0x606B140C `if (v5 == 1) v6 = FIELD_U8(v1, 134) == 0;` |
| n10 -> Z-Order | Bits 0-1: depth -3000 | `a1[1848] = (a1[5] >> 8) & 3;` (= +7392, read by sub_60579AE4) |
| n11 bit 2 -> Face Parent Actor | Rotation = angle to the parent actor | `a1[1871] = (a1[5] >> 5) & 1;` -> `v31 = sub_6000F7B8(...) - 0x40000000; a1[41] = v31;` |
| n11 bit 8 ("Regular Coin") | Confirmed: becomes a coin tile | `if ((FIELD_U8(a1, 20) & 0x80) != 0) TileMgr_setTile(..., 4);` (0x60589D54) |
| n13 -> Follows Water Level (added) | Same as the coin | `a1[1878] = (v11 >> 28) & 1;` |
| n16 ("Unknown Value 16") | Same bits as "Bolt Movement Speed" (bits 62-64); removed as a duplicate | `MovementHandler_init2(..., a1[6] & 0xF, HIWORD(a1[6]) & 7);` |
| n7, n8 | No read found | |

### 325 Rotation-controlled Coin [Outline] (profile 414, same code as 158)

Movement type is forced to 9 (`if (*v3) v12 = 9;`). n6 bit 8 and n10 as for 158.

### 87 Pivotal-rotation-controlled Coin (profile 405; onCreate 0x60577F48)

| Field | Finding | Evidence |
|---|---|---|
| n6 bit 8 -> Rotation Attach Mode | As for 158 | `v20 = (v8 & 0x8000000) != 0;` -> `MovementHandler_initFromStruct` |
| n3-4 Triggering Event | Hidden (state 0x60CAEC7C) until switch flag 0 is on | `v10 = FIELD_U8(a1, 539); ... if ((FIELD_U64(EventMgr__instance, 16) & v12) == 0)` |
| Challenge mode | Always registered, no flag | `if (FIELD_U32(dword_60C99DD4, 764) == 4) sub_60003D84(a1);` |
| n5, n11, n15, n17, n19 | No read found | |

### 167 Blue Coin (profile 425; onCreate 0x605BD1A0)

| Field | Finding | Evidence |
|---|---|---|
| n6 bit 8 -> Rotation Attach Mode | As for 158 | `(FIELD_U32(a1, 20) & 0x8000000) != 0,` |
| n7 -> Emits Light | Light mask around the coin, grows to 48 | `if ((FIELD_U8(a1, 22) & 0x10) != 0) LightMask__init(a1 + 7740, 0, 2);`, draw 0x605BD7EC `LightMask__draw`, execute 0x605BD600 `v9 = v8 + 12.0; if (v9 < 48.0)` |
| n10 -> Z-Order | Bits 0-1: depth -3000 | `FIELD_U32(a1, 7392) = (FIELD_U32(a1, 20) >> 8) & 3;` |

### 49 Red Coin (profile 118)

| Field | Finding | Evidence |
|---|---|---|
| n7 bit 1 -> Emits Light | Same light mask as the blue coin | `RedCoin_vf12` 0x606C7DF0 `if ((FIELD_U8(a1, 22) & 0x10) != 0) LightMask__draw(a1 + 7136);`, 0x606C79A0 |

### 214 / 484 Rotation controllers (profile 47 build 0x606C9A5C; profile 48 ctor 0x606C9B04)

Both pass `s1 & 0xFFFFF000` and a second word to `sub_606B3690` -> `sub_606B2A18` (0x606B2A18),
which decodes them. 214 passes `n10 | (s2 & 0xFF0000)`, 484 passes all of settings 2.

| Field | Finding | Evidence (0x606B2A18 unless noted) |
|---|---|---|
| n5 bit 1 ("From top of screen") -> Spin Radius +16 | High bit of a 5-bit radius in blocks | `v13 = HIBYTE(a2) & 0x1F; v15 = (float)v13 * 16.0;` |
| n5 bit 2 Clockwise, bit 4 Closer Arc | Confirmed | `(a2 & 0x20000000) != 0`, `(a2 & 0x40000000) != 0` |
| n7 Spin Arc | Start angle table | `dword_60CBA370[((a2 >> 20) & 0xF) + 10]` |
| n8 Delay | Frames, from table 0x60B08698: 0,1,2,3,4,5,6,8,10,15,20,30,45,60,90,120. Now a list. | `FIELD_U32(a1, 88) = word_60B08698[HIWORD(FIELD_U32(a1, 12)) & 0xF];` |
| n9 Speed | Values above 10 become 0 | `v10 = (unsigned __int16)a2 >> 12; if (v10 > 0xA) v10 = 0;` |
| n15 | Bit 1 stored at +56; no reader found | `FIELD_U32(a1, 56) = (a3 >> 20) & 1;` |
| n16 Sound | Bit 1 | `FIELD_U8(a1, 65) = BYTE2(a3) & 1;` |
| 214 n13, n14, n19-20 ("Useless") | Confirmed: not passed | only `s2 & 0xFF0000` is passed |
| 484 n13 Arc | Rotation amount | `dword_60CBA370[v18 >> 28]` when the type flag is 1 |
| 484 n10 | Not used: masked off | `bfc r1, #0, #0xc` (0x606C9B4C) |
| 484 n14 | Not used | only `a3 >> 28`, bits 16/20 and the low byte are read, and the location trigger reads `s2 & 0xFF00` |
| 484 location trigger | Only when Ordering ID is 0 or 1. `r1 = (s2 & 0xFF00) \| (s1 << 24) \| 0xFF0000`, `r2` = flag 0, `r3` = flag 1 -> `sub_606B395C`: byte 26 = n11-12 location, byte 28 = n17 powerup, byte 29 = n18 status | 0x606C9B5C-0x606C9B98 disassembly; 0x606B395C |

### 68 Pivotal Rotation (Swaying) controller (profile 39; onCreate 0x605CE45C)

`sub_605CE780(sw, rot, n15 arc, n16 speed, n13 delay, n9 bit 1, n9 bit 2, n9 bits 4-8, n10, n6)`.
The n9 bit 2 argument is ignored by `sub_605CE780`. A second setup (vtable slot 83, 0x605CEC10)
passes n9 bit 8 instead of bit 1 and n8 (`HIWORD(v1) & 0xF`) instead of n10.
n5, n7, n18 and n20 are never read.

### 69 Pivotal Rotation (Spinning) controller (profile 40; onCreate 0x605CCEC8)

`sub_605CD938` gets n16 bits 1-4, n6, n5, n8 bits 1-2, n9 bit 1, movement ID, n9 bit 2,
n10 bit 2, n10 bit 1, n9 bit 4, n10 bits 4-8 and n8 bits 4-8. n18 and n20 are never read.

### 59 Question Block (profile 289; onCreate 0x605688B8, disassembled)

| Field | Finding | Evidence |
|---|---|---|
| n10 bit 1 | Puts it behind (depth -3000) through +0x57 bit 2 | `ldr r0, [r4, #0x14]; ubfx r1, r0, #8, #1` -> `ldrb r0, [table, r1]; strb r0, [r4, #0x57]`; `sub_605635AC`: `if (FIELD_U8(a1, 86) \|\| (FIELD_U8(a1, 87) & 2) != 0) v4 = -985956352;` |
| n9 bit 1 | Stored at +0x1CCC, read by BlockBase 0x60563E44. Not decoded. | `ubfx r0, r0, #0xc, #1; str r0, [r4, #0x1ccc]` |
| n17 bit 2 | Stored at +0x1AFC, read by item spawning 0x605B5A3C. Not decoded. | `ldr r0, [r4, #0x18]; ubfx r0, r0, #0xd, #1` |
| n17 bit 1 | Challenge mode registration | `ldrb r0, [r4, #0x19]; tst r0, #0x10` -> `bl 0x60003d84` |
| n19 Movement Type | Only the lowest bit: table {3, 4} (path, two-way) | `and r0, r1, r0, lsr #2` -> `ldr r0, [0x60AF2188 + r0]` |

### 70 Two-Way controller (profile 11; onCreate 0x606ADDB4)

`sub_606BB874(n15, n8 & 3, n13, n14, n16 & 3, n8 bit 8, n6 bit 1)`. n9 and n12 are not passed.

| Field | Finding | Evidence |
|---|---|---|
| n16 bit 8 "Do nothing" | Confirmed: state 0x60CBA1C4, whose begin/execute/end (0x606ADD68/6C/70) are empty functions. Distance 0 uses another empty state (0x60CBA1A4). | `if ((v5 & 0x80000) != 0) v6 = &unk_60CBA1C4;` |
| Direction (bits 30-32) | Only 2 bits read | `HIWORD(FIELD_U32(a1, 20)) & 3` |
| n9, n12 | Never read | |

### 422 Big Brick Block (profile 317; onCreate 0x60565CA8)

n14 bit 1: `if ((FIELD_U8(a1, 27) & 1) != 0) FIELD_U32(a1, 6344) = 5;` (collider field +0xE0). Effect not decoded.

### 73 Coin Spawner (profile 393; state 0x60CAF4C4 -> 0x6058D928)

n5 bit 1: `v11 = 1; if ((FIELD_U32(a1, 20) & 0x10000000) != 0) v11 = 2;`, passed to `sub_60583000`. Effect not decoded.

### 165 / 166 Coin circles (profiles 45/46; onCreate 0x605F1938, spawn 0x605F1AA8)

| Field | Finding | Evidence |
|---|---|---|
| n6 bit 8 -> Rotation Attach Mode (coins) | Copied into every spawned coin | `v16 = v15 & 0xF000F00; buildInfo.settings1 = v16 \| (v15 << 6) & 0x4000000 \| 0x10;` / `if ((v15 & 0x100000) != 0) v16 = v15 & 0xB000F00 \| 0x14000000;` |
| n7 bit 8, n8 | Not used: outside both masks | same lines |
| n15, n16 | Not used: only bytes 0-1 and nybbles 13-14 of settings 2 are read | `FIELD_U32(a1, 6352) = (unsigned __int8)__ROR4__(v5, 8) + 1; FIELD_F32(a1, 6360) = ((unsigned __int8)v5 + 1.0) * 8.0;` |

### 116 Pivotal Rotation (Swaying, Path-controlled) controller (profile 41; onCreate 0x606C1094)

Its onCreate calls vtable+192 = slot 48 = 0x605CEC10, the second setup of the pendulum, which passes
`(v1 >> 15) & 1` (n9 bit 8) as "reversed", `(v1 & 0x4000) != 0` (n9 bit 4) as the event mode and
`HIWORD(v1) & 0xF` (n8) as the arc middle rotation. So for 116: n8 -> **Arc Middle Rotation** (list),
n10 -> Unused Value 10, "Reversed Movement" mask 1 -> 8. n5, n7, n18, n20 are never read.

### Others in batch 3

| Sprite | Field | Finding | Evidence |
|---|---|---|---|
| 158 Dash Coin | n7, n8 | Not used: only `v2 < 0x10000000` (nybble 5) | 0x60588DE4 |
| 326 Rotation-controlled Coin (p413) | n10 -> Z-Order | non-zero: depth -3000 | `FIELD_U32(a1, 7392) = (FIELD_U32(a1, 20) >> 8) & 0xF;` (0x6058A920) |
| 326 | n20 bit 1 | Starts in state 0x60CAF370; checked each frame. Not decoded. | `if ((FIELD_U8(a1, 24) & 1) != 0 && !FIELD_U32(a1, 7164))` |
| 398 (p306) | n15 bit 1 | Deletes itself when global flag `dword_60CC6D8C+17` is set | `v12 = (FIELD_U8(a1, 26) & 0x10) == 0; if (!v12 && FIELD_U32(a1, 7172)) StageActor__delete(a1, 1);` (0x6057399C) |
| 191 (p302) | n6 bit 8 -> Rotation Attach Mode | movement struct | `v26 = (v5 & 0x8000000) != 0;` (0x60562ABC) |
| 191 | n12 bit 1, n15 bit 1 | flags +7377 set / +7384 cleared; not decoded | `if ((FIELD_U8(a1, 20) & 1) != 0) FIELD_U8(a1, 7377) = 1;`, `if ((v3 & 0x100000) != 0) FIELD_U8(a1, 7384) = 0;` |
| 168 / 169 Clapping Controllers (p14/15) | n19-20 -> Duration (x30 frames) | passed x30 to the coin manager | `sub_605854EC(dword_60CAF15C, v4, 30 * FIELD_U8(a1, 24));` (0x60698FF4) |
| 499 (p75) | n11 -> Depth Index | depth table index with Z-Order | `FIELD_U32(a1, 116) = *(int *)((char *)&dword_60CB9EB8[16 * (v3 & 3)] + ((v3 >> 2) & 0x3C));` (0x606AB924) |
| 499 | n6 bit 1 | collider +0x1910 = 5; not decoded | `if ((FIELD_U8(a1, 0x17) & 1) != 0) FIELD_U32(a1, 0x1910) = 5;` |

### Batch 4

| Sprite | Field | Finding | Evidence |
|---|---|---|---|
| 180 Spike (p638) | n12 -> Z-Order | depth = 1500 + 100 x value | `FIELD_F32(a1, 116) = (FIELD_U32(a1, 20) & 0xF) * 100.0 + 1500.0;` (0x602BA73C) |
| 190 Rotation-controlled ? Block (p300, code of 191) | n6 bit 8 -> Rotation Attach Mode; n17 -> Challenge Mode Block | movement struct; challenge list | 0x60562ABC: `v26 = (v5 & 0x8000000) != 0;`, `if (FIELD_U32(dword_60C99DD4, 764) == 4 && (FIELD_U8(a1, 25) & 0x10) != 0)` |
| 397 (p305, code of 398) | n15 bit 1 | as 398 | 0x6057399C |
| 546 Grass/Flowers (p746) | n6 bit 1 | off: 1-in-8 random extra variation per piece | `if ((FIELD_U8(a1, 23) & 1) == 0 && (sead__Random__getU32(...) & 7) == 0)` (0x60695454) |
| 599 Goal Ring (p755) | n12 -> Challenge ID | only in challenge modes 1-3 and only when the active challenge ID matches (0 = any); otherwise not created | `v2 = sub_604092B0(dword_60C9A1F0, FIELD_U32(a1, 20) & 0xF); result = 2; if (v2)` (0x6061613C); `sub_604092B0`: `if ((u8)(FIELD_U8(a1, 6559) - 1) <= 2) { if (!a2) return 1; return FIELD_U8(a1, 6562) == a2; }` (renamed `isChallengeIdActive` in IDA) |
| 599 | n10 | ring mode +6156, 1 and 2 differ; not decoded | `v11 = (FIELD_U32(a1, 20) >> 8) & 0xF; FIELD_U32(a1, 6156) = v11;` |
| 598 (p182) | n12 -> Challenge ID | same check | `FIELD_U8(a1, 8173) = v2 & 0xF; v5 = sub_604092B0(dword_60C9A1F0, v2 & 0xF);` (0x605BAD1C) |

### Batch 5

| Sprite | Field | Finding | Evidence |
|---|---|---|---|
| 580 Stone Spike (p643) | n12 -> Z-Order | depth = 1500 + 100 x value | shared spike onCreate 0x602BA73C |
| 506 Challenge-mode-only Solid Block (p181) | n12 -> Challenge ID | as the Goal Ring | `v2 = sub_604092B0(dword_60C9A1F0, FIELD_U32(a1, 20) & 0xF);` (0x605B7070) |
| 397 / 398, 103 n17, 327 n20 | challenge flag | The global they check is set from challenge data: `FIELD_U8(dword_60CC6D8C, 17) = (v35 & 0x10) != 0;` with `v35 = FIELD_U16(v4, 134)` in sub_60452470, called from the challenge replay code. 397/398 delete themselves; the effect for 103/327 is not decoded. | 0x60452470, 0x6030B94C, 0x6066A6B0 |
| 238 Bolt controller (p51) | n16 -> Speed | bits 1-2 index a 4-entry table (dword_60CB9D18, .bss) | `FIELD_U32(a1, 1840) = dword_60CB9D18[HIWORD(v5) & 3];` (0x606A7574) |
| 266 Ghost House Box (p158) | n6 -> Z-Order | depth = -10 x value | `v4 = FIELD_U8(a1, 23) & 0xF; if (v4) FIELD_F32(a1, 116) = 0.0 - (float)(10 * v4);` (0x606CCBA8) |
| 508 Cloud Platform (p257) | n15 | non-zero: moves in Direction in its moving state | `if ((FIELD_U8(a1, 26) & 0xF0) != 0) switch ((settings1 >> 16) & 7)` (0x60652A84) |
| 508 | n16 | row (0-2) of the movement table unk_60B07648 | `v2 = FIELD_U16(a1, 26) & 3; if (v2 >= 2) v2 = 2;` (0x60652A30) |

### Batches 6-10 (summary)

Decoded by hand, with the code line in each XML comment: 49 (Rotation Attach Mode), 87, 214, 398, 59, 281
(Bobs Up and Down, Mode), 45 Star Coin (eight fields), 14/15/17/18 Piranha flag, 137 Active Range,
115, 455, 25, 146, 259, 19, 108, 150, 105, 250, 598 Mode, 118, 278, 544, 334, 531, 286, 129 (Stays loaded
off-screen), 257/258, 154, 212 (copied into the autoscroll manager), 431/430, 407, 27-30, 546, 395, 329/343,
48 (Bolt Direction / Rectangle Info, Bolt Movement Speed, Z-order), 231, 390, 298, 530, 182/186, 448, 353,
153, 423, 441, 130 (copied into the Lakitu it spawns), 378, 494, 495, 260, 364, 461, 479.
Shared findings: `BlockBase::getContents` (0x60563294) builds a block's contents as
`((s2 >> 24) & 0x10) | (s2 & 0xF)`, looked up in the 21-entry table at 0x60B04164 (17 -> code 23, Super Crown if
`PlayerMgr::isInGameKinopico`, else a coin; 18 -> 24, as 14; 19 -> 25, Super Acorn; 20 -> 16, Yoshi Egg). The
Wooden Box (338) reads the same bits (0x60708EE0) but has its own table at 0x60B09BB0. Nintendo's Deluxe levels use
17 (37 blocks), 18 (16) and 19 (3); no Wii U NSMBU level goes above 16. Several sprites test a challenge-only flag set from challenge data
(`sub_60452470`, flag 0x10 at +134).

### Batch 11 (following stored fields)

| Sprite | Field | Finding | Evidence |
|---|---|---|---|
| 191 | n15 -> Stays loaded off-screen | bit 1 clears +7384; with +7384 set onExecute runs `StageActor__cullCheck(a1, 16)` | 0x60563544 (ctor sets 1), 0x60562ABC, 0x605638C8 |
| 250 | n5 -> Stays upright | +6852: rotation restored after the controller update | 0x606585F8 `if (FIELD_U8(a1, 6852)) FIELD_U32(a1, 164) = v2;` |
| 14/15/17/18 | n11 -> Physics | flag +0x2124 = (n11 != 2) && (n5 bit 1 == 0); flag 0 -> `handleGravity`, `handleSpeed`, `CollisionMgr_process` | 0x602FEE70, 0x60301CAC, 0x60302038 |
| 260 | n11 -> Size | 1: scale 1.0; else scale 0.5 and halved parts | 0x6026C424 |
| 45 | bits 29-30 -> Bounce Drift | on landing: y speed 4.0, x speed `dword_60B05E04[v-1]` = (-0.5, 0.5, 0.0) | 0x605F53A8 |
| 45 | n8 bit 2 | `GeneralPerposeFlagMgr::findFlagDataConst(area, 1, x, y)` | 0x605F3C9C -> 0x603FD768 |
| 441 | n11 | +6308 = !bit1; with +6308 the Fliprus waits until `y + 28 > camera top` | 0x6038E580 |
| 476 / 55 | n7, n19 | same class as Koopa Troopa (Wii U `Nokonoko`) | Wii U profile 514 -> TActorFactory<Nokonoko> |
| 32 | n16, n20 | the earlier hit 0x608337E0 is a helper on a sub-object; still undecided | |

### Batch 12 (controllers and tags: do the controlled actors read them?)

Checks for the 30 controller/tag fields with no read in their own code:
1. Every function that fetches an actor by ID (`ActorMgrRelated_getById`, 550 functions, 241 of them
   read fields of the fetched actor): none reads its settings (+0x14..+0x1D); they read +0x13 and others.
2. Every place that tests `getProfileId(actor) == N` for one of these profiles and then reads that
   actor's settings: only 0x606A9370 (Tower Block, below) and the Lift's own onCreate.
3. A scan of the whole binary for settings loads through a pointer that is not `this` (4,483 loads),
   matched against each field's bits and the controller's profile number: nothing new.
4. Movement controller lookup (`MovementHandler_findMovementController`), Nabbit (profile 443) and the
   Nabbit Refuge tag: no settings reads of the controller.

The scan found a gap in the own-code check instead: constructors that keep the new object in another
register after `operator_new` were not followed. With that fixed, 4 fields turned out to be read by
their own code.

| Sprite | Field | Finding | Evidence |
|---|---|---|---|
| 173 Banzai Bill Blaster | n11 -> Body Segments | stored at +0x1DF0; onDraw draws the head, this many body models (max 16), then the base when type +0x1DE8 is 1 | 0x60324390, 0x60326148 |
| 344 Airship Rocking Effect | Vertical Distance (n10) | only bits 1-2 read, passed to the rocking manager (global 0x60C61A4C +0xF8, field +72) with Angle and n12 bit 1 | 0x6082FDB0 -> 0x607FE85C |
| 545 Cheep Chomp Generator | n19 -> n18-19 Spawn Delay | `timer = 30 * (s2 >> 4 & 0xFF) + 30`, counts down, then spawns profile 674 at the camera top left | 0x603CD7C8, 0x603CD7E8, 0x603CD8AC |
| 669 Tower Block (NSLU) | n11 bit 1 -> No Touch Signal | read by the collision callback: if the touched actor is profile 72 with bit 1 set, the touched flag +6113 is not set, so the parent slot is not signalled (0x606A8D78); only while global 0x60CC6D8C +17 is set | 0x606A9370 |
| 642 | n7 | the dossier hit at 0x606C3D28 tests n8 bit 8, not n7; no read | |
| 105/686/710 P Switch | n21-22 | movement ID byte; the +0x1C loads in the switch states are on model data | 0x606E0FB0 |
| 559 Nabbit Refuge | n5, n8, n9, n10 | the tag reads only n11/n12 (zone size x16, 0 = 16) and registers a collider | 0x6082F900 |

The other 25 are now "Not used" (14, Nintendo never sets them) or "No read found anywhere" (12,
Nintendo sets them), with the checks above in the comment.

### Batch 13 (sprites whose actor had not been found)

All 22 fields belong to actors that the profile map had missed: Koopa Troopa (2) p513 = KoopaTroopa_ctor
(Wii U NokonokoLateral); Sand Spout p121 = Actor_geyser_sand_build (Wii U Intermittent); Big Dry Bones
p650 = DryBones_ctor (Wii U Woochan); Snake Block p194/195 = Actor_sunekuburoku_R76for_build; Dragoneel
p660/661/662 = Actor_pipe_unabon_build; Deep Cheep p534/535 = Actor_gurupupukupuku_mid_build; 3-Up Moon
Block p331 = Actor_fibafor_suta_build; NSLU Goal Pole p277 = Actor_sutejifor_goruporu_RDash_build (Wii U
GoalPoleRDash); Tilt-controlled Platform p361 = Actor_rimokonLift_RDash_build (Wii U LiftRemocon); NSLU
Castle Platform p99 = Actor_lava_pendulum_Lift_RDash_build.

| Sprite | Field | Finding | Evidence |
|---|---|---|---|
| 138 Big Dry Bones | n11 -> Active Range | same as Dry Bones | 0x60313C5C |
| 588/589 Deep Cheep | n5 -> Active Range and Direction | bit 1: +0x1F4 = 512 instead of 64; bit 8: start facing left (modes 0/1/8), or the direction itself when n7 bit 1 is set | 0x6037131C |
| 588 | n12 -> Start Mode | kept if 0/3/9/10 for some profiles (+0x2DA8); 0/9/10, 1/8 and 3 start in three different states | 0x603711E0, 0x6037131C |
| 633 Tilt-controlled Platform | n6 bit 1, n9 bits 1-2 | n6 bit 1 picks an entry at 0x60CB60D8 (+0x2120, returned by vt63); n9 -> +0x1C5B | 0x6064C77C |
| 55 | n7, n19 | Koopa Troopa code: not used | |
| 123, 600 n22, 630 n24, 676 n5 | | not read by their actor | sandpillar_ref 0x606262F4 uses only n11 |
| 382/442/488 Dragoneel | n5, n9 | no read in the code followed (onCreate 0x603C2F64 reads n6 and n11-12); not decided | |
| 222/717 Snake Block | Repeat-related Path Node | actor found, code not followed; not decided | |

## Method fixes during batches 6-10

- The vtable finder had taken a member's vtable (e.g. `ActorScaler_vtable`) or the shared enemy base
  (0x60BE2A80) for 67 actors. It now only accepts the vtable stored at the new object's offset 0. All
  coverage, the automatic "Not used" list (3 entries dropped as wrong) and the Wii U name matching were
  redone with the fix; the IDA names were reconciled again.
- The disassembly check now: follows only loads whose base register is the actor (`this` and its
  copies), handles `lsl`, masks held in registers (`and rd, rK, rS, lsl #n`) and `ldrd`, treats
  conditional branches as no use, and reads the settings the constructors take straight from the build
  info (+0/+4). The decompiled-code check follows whole-word copies such as `settings1 = ...`.
- Batch 12: the disassembly check also follows the register that holds the new object after
  `operator_new` (0x608DE044) in constructors. No field became wrongly "Not used" because of the gap;
  4 controller fields moved to "read".

## Final status

Unknown fields (title "Unknown...", ending in "?", or "no idea"/"not sure" comments): 579.

| Status | Fields |
|---|---|
| Decoded | 44 |
| Decoded, partly understood (code line given, effect not fully known) | 104 |
| Not used, decided by hand (controllers: own code and other actors checked) | 67 |
| No read found anywhere, but Nintendo sets it in some levels | 12 |
| Not used (automatic: decompiled code and disassembly agree) | 111 |
| Read by the game at a given address, effect not decoded (automatic, code line in the comment) | 110 |
| Not decided: no read found in the code that could be followed | 43 |
| Not decided: the settings word is only read whole or passed on | 88 |

(Earlier versions of this table counted the hand-decided "Not used" fields as "Decoded".)

Every one of these fields now has a comment in spritedata.xml saying which of these it is.

Sprites with no fields: 140. Nintendo never sets any setting on any of them in any Wii U or Deluxe level.
90 also have no settings read in their code (most likely no settings), 42 read some bits (listed in the
sprite notes with the address) or pass their settings on whole, 8 have no actor found. Each has a note.

Why the rest is left:
- **Read, effect not decoded:** the code reads the bits (the comment gives the line), but what the
  stored value changes needs the code that uses the stored field, often several calls away.
- **Controllers/tags:** done in batch 12. No controlled actor was found reading a controller setting,
  except the Tower Block bit read by a collision callback.
- **Whole word / passed on:** the settings word is copied into another actor's build info or passed to
  shared code, so the bits are decided by that other code (for example the spawned actor's profile).
- **Not followed:** the actor is known (all actors are found now), but the read is in code the tools did
  not reach, for example the Snake Block and the Dragoneel.

## Area options (Unknown Option 1-4)

Header `Options`: `loop` u16 at 0x08, `time_0` at 0x0A, `_unused0[4]` at 0x0C, `start_next_goto` at 0x10,
`start_next_goto_coin_boost` at 0x13, `time_1`/`time_2` at 0x14/0x16. Yaz0moto's Unknown Option 1 is
bit 3 of `loop`; Options 2-4 are bytes 0x0D-0x0F.

- Wii U: every `CourseData::getFile` caller that reads the Options block (block pointer at file+8)
  reads only 0x08 (`AreaTask::setLoopType` 0x024B5B20: `lhz r0, 8(r12); clrlwi. r0, r0, 31`, bit 0),
  0x0A/0x14/0x16 (`CourseTask::prepare`) and 0x10 (`LevelInfo::init`).
- Deluxe: callers of `CourseData::getFile` (0x60727C60) read 0x08 at 0x603F1AF8
  (`ldrh r0, [r0, #8]; and r0, r0, #1`), 0x10 and 0x13 (`WorldMgr::onAreaChange`).

So none of the four options is read by either game. The tooltips in `widgets.py` now say so.

Values in Nintendo's levels (437 Deluxe / 291 Wii U areas):

| Option | Values |
|---|---|
| 1 (`loop` = 8) | set in 24 / 21 areas, mostly the Toad House levels (1-25..1-31, 2-25..2-28, 3-25, 4-25), also 1-1 area 3, 1-3 areas 1-2, 1-41, 1-47..1-49, 1-58 |
| 2, 3, 4 (bytes 0x0D-0x0F) | always equal to each other: 100 in 385 / 271 areas, 0 in 52 / 20 (e.g. 1-2, 3-2, 6-5, 7-1, 8-1) |
| byte 0x0C | always 0 |

They look like leftovers from Nintendo's own editor.

### Timers and Entrance ID 2

Wii U `CourseTask::prepare` (0x024BD86C, 0x024BE0E4-0x024BE1F8): `time_0` (Timer), `time_1` (Timer 2),
`time_2` (Timer 3) default to 500, 300 and 200 when 0, and a mode flag (byte table at `0x101E0000 + 0x21DFA`)
forces all three to 100. If the player starts at the start entrance (0x10) or Entrance ID 2 (0x13), Timer is
used. Otherwise the game looks for a Checkpoint Flag (sprite 25) whose nybbles 7-8 match the entrance:
nybble 12 = 0 picks Timer 2, 1 picks Timer 3, 2 or more picks Timer (`CourseTimer::setTimer`). The old
tooltip ("midway timer = Timer - 100") was wrong; the timer tooltips are updated.
The entrance "unknown flag" is already labelled "Connected Pipe". The path `unk1` (RailInfo byte 1)
was not resolved: the scan of `CourseDataFile::getPath` callers also misses the known flag read, so it
cannot show that byte 1 is unused.

## IDA names from the Wii U build

The Wii U Ghidra archive `red-pro2_v1.3.0.gzf` (needs the Gekko/Broadway language from
Cuyler36's GameCube Loader, installed in the user Ghidra extensions) has 17,674 named functions,
named `Class::`vtbl'` labels and `ProfileId_*` constants.

1. Wii U profile id -> build function: the `Profile::Profile` calls in its static init (`r4` = build,
   `r5` loaded from `ProfileId_*`); 783 profiles.
2. Class vtable: from the build function name (`Class::build`, `TActorFactory<Class>`) and its labelled vtable.
3. Deluxe slot k = Wii U vtable word 2k+1 (pairs of adjust + function); checked: every Wii U
   `onCreate` is Deluxe slot 5 and every `onExecute` slot 8. Deluxe added virtual methods to some base
   classes, so later slots can shift: each pair is aligned piecewise, using slots already named on both
   sides as anchors, and a slot is only used where the anchors around it agree on the same offset.
4. A pair is kept when the Wii U vtable belongs to the build's class; a slot name is used when the
   method belongs to that class, or the same function gets it from two vtables on both sides.
5. Names then spread over the call graph: matched functions whose direct-call lists have the same
   length pair their callees by position, if the pairing is consistent everywhere and sizes are within 3x.

Only functions still named `sub_*` are renamed, each with a comment giving the Wii U name and address.
Result (after the vtable fix): 1,200 matched functions; 494 renamed in the Deluxe IDA database (`sub_*` count 25,288 -> 24,782). 112 names from the first matching, which had used wrong vtables, were reverted.
The log and a replay script (`apply_wiiu_names.py`) are in the session notes folder `ida-names/`.

## Remaining

Fields not listed above are still undecoded.
