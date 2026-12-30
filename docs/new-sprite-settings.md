# New sprite settings: what you can do now

Settings that were "Unknown" in `spritedata.xml` and are now understood from the game's code
(Deluxe main module, checked against Wii U where possible). The evidence for each one, with function
addresses, is in `docs/sprite-research.md` and in the field's comment in the editor.
"Nybble" numbers are the editor's (1-24, settings start at nybble 5).

## New things you can do

### Put anything in a block (one Contains list)
The Super Acorn is entry 16 of *Contains* now, not a checkbox. Deluxe levels can also use 17 (Super Crown, a coin if nobody plays Toadette), 18 (Super Mushroom, a coin if big), 19 (Super Acorn) and 20 (Yoshi Egg).

### Keep sprites loaded off-screen
| Sprite | Setting | What it does |
|---|---|---|
| 129 Jumping Cheep Cheep | nybble 12 **Stays loaded off-screen** | Any non-zero value skips the off-screen despawn check. Nintendo uses it on 54 of 94. |
| 191 Pivotal-rotation-controlled Brick Block | nybble 15 **Stays loaded off-screen** | Bit 1 stops the block despawning when it leaves the screen. |

### Light in dark levels
| Sprite | Setting | What it does |
|---|---|---|
| 167 Blue Coin | nybble 7 **Emits Light** | Draws a light circle around the coin (grows to 48 units). |
| 49 Red Coin | nybble 7 **Emits Light** | Same light circle as the Blue Coin. |

### Size and depth
| Sprite | Setting | What it does |
|---|---|---|
| 260 Big Cannon | nybble 11 **Size** | 1 = normal (what Nintendo always uses); 0 = a half-size cannon. |
| 65 Coin, 158 Dash Coin, 167 Blue Coin, 325/326 Rotation-controlled Coins | nybble 10 **Z-Order** | Any non-zero value puts the coin behind tiles and other sprites (depth -3000). |
| 180 Spike, 580 Stone Spike | nybble 12 **Z-Order** | Depth = 1500 + 100 x value. |
| 266 Ghost House Box | nybble 6 **Z-Order** | Moves the box back: depth = -10 x value. |
| 499 Acorn Plains Semi-solid (Two-Way) | nybble 11 **Depth Index** | Picks the depth together with Z-Order from a table. |

### Physics and movement
| Sprite | Setting | What it does |
|---|---|---|
| 14 / 15 / 17 / 18 Grounded (Fire) Piranha Plants | nybble 11 **Physics** | Value 2 turns on gravity and collision without the drop-in spawn of "Affected by gravity". Nintendo uses it on 181 plants (120 + 9 + 52). |
| 65 Coin, 158 Dash Coin | nybble 13 **Follows Water Level** | The coin moves up and down with the water level (no controller needed). |
| 65 Coin | nybble 19 **Movement Type** value 15 | The coin falls to the ground when it loads. 0 = path, 1-14 = two-way. |
| 45 Star Coin | bits 29-30 **Bounce Drift** | After falling (e.g. from a POW) it bounces and drifts: 1 = left, 2 = right. |
| 281 Coin in Bubble | nybble 7 **Bobs Up and Down** | The bubble bobs on a small sine wave instead of keeping its height. Nintendo uses it on 437 of 1073. |
| 158 Dash Coin | nybble 11 bit 2 **Face Parent Actor** | Turns the coin towards the actor that spawned it (no effect on placed coins). |
| 48 Movement-controlled Star Coin | nybble 8 **Bolt Direction / Rectangle Info**, nybble 16 **Bolt Movement Speed** | The same bolt/rectangle movement settings the coins have, on a star coin. |
| 238 Movement Controller - Bolt | nybble 16 **Speed** | Picks one of 4 bolt speeds. |
| 137 Dry Bones | nybble 11 **Active Range** | 1 and 2 give it larger active areas (it keeps moving farther off-screen). |
| 138 Big Dry Bones | nybble 11 **Active Range** | Same as Dry Bones (it runs the same code). |
| 588 / 589 Deep Cheep, Medium Deep Cheep | nybble 5 **Active Range and Direction** | Bit 1: much wider active area (512 instead of 64 units). Bit 8: starts facing left instead of turning towards the player. |
| 441 Fliprus | nybble 11 **Act without waiting for camera** | With bit 1 set it acts at once instead of waiting until it is inside the camera top (partly understood). |

### Rotation controllers
| Sprite | Setting | What it does |
|---|---|---|
| 250 Pivotal-rotation-controlled Gray Block | nybble 5 **Stays upright** | The block moves around the controller but keeps its own rotation. Nintendo uses it on 61 of 119. |
| 87, 158, 165, 166, 167, 49, 190, 191, 325 rotation-controlled coins and blocks | nybble 6 bit 8 **Rotation Attach Mode** | Attaches the sprite with the generic attach instead of placing it on a circle around a sway/spin controller (partly understood). Coin circles copy it to their coins. |
| 214 / 484 Rotation (Spinning) controllers | nybble 5 bit 1 **Spin Radius +16** | Was "From top of screen": it is the top bit of a 5-bit radius, adding 16 blocks. |
| 214 / 484 | nybble 8 **Delay** (now a list) | 0, 1, 2, 3, 4, 5, 6, 8, 10, 15, 20, 30, 45, 60, 90, 120 frames. |
| 116 Pivotal Rotation (Swaying, Path-controlled) | nybble 8 **Arc Middle Rotation** | This controller reads the arc middle from nybble 8, and "Reversed Movement" from bit 8 of nybble 9 (both fixed in the editor and the preview). |

### Coin events and challenges
| Sprite | Setting | What it does |
|---|---|---|
| 168 / 169 Clapping Controllers | nybbles 19-20 **Duration (x30 frames)** | How long the coin event lasts, in units of 30 frames. |
| 599 Goal Ring, 598, 506 Challenge-mode Solid Block | nybble 12 **Challenge ID** | Only appears in challenge modes, and only when the active challenge's ID matches (0 = any). |
| 65 Coin, 190 Rotation-controlled ? Block | nybble 17 **Challenge Mode Coin / Block** | In Challenge mode the sprite is added to the challenge's list of tracked actors. |
| 598 | nybble 11 **Mode** | Not an event ID: 2 and 3 start it in other states (partly understood). |

### Spawners
| Sprite | Setting | What it does |
|---|---|---|
| 545 Cheep Chomp Generator | nybbles 18-19 **Spawn Delay** | Waits 30 x (value + 1) frames, then spawns a Cheep Chomp near the top left of the camera. |

## Fixes to settings that were wrong

| Sprite | Fix |
|---|---|
| 65 Coin | "Falls when POW is used" read the wrong bit: it is bit 2 of nybble 8 (Nintendo sets it on 206 coins, all in POW levels). |
| 116 Swaying controller (Path-controlled) | Arc middle rotation is nybble 8 (not 10); "Reversed Movement" is bit 8 of nybble 9 (not bit 1). |
| 158 Dash Coin | Removed "Unknown Value 16" (same bits as Bolt Movement Speed); added Follows Water Level. |
| 59 Question Block | Movement Type: only the lowest bit counts (even = path, odd = two-way). |
| 484 Rotation (Location-triggered) | Only the first controller of an ordering chain (Ordering ID 0 or 1) sets up the location trigger. |
| 70 Two-Way controller | "Do nothing" confirmed: it switches to an empty state. |
| Area options | Unknown Options 1-4 are not used by either game. Timer = start entrance and Entrance ID 2 (0 means 500); Timer 2/3 = checkpoint with nybble 12 = 0 / 1 (0 means 300 / 200). |

## Partly understood, worth testing in game

| Sprite | Setting | What is known |
|---|---|---|
| 326 Rotation-controlled Coin | nybble 20 bit 1 | With no controller link it starts in an empty waiting state. Nintendo uses it on 460 coins. |
| 281 Coin in Bubble | nybble 12 **Mode** | 1 selects another movement mode (with nybble 11 bit 1 adding an extra routine). |
| 407 Bump-from-below Platform | nybble 5 | Non-zero: smaller collider half-size (5 instead of 6) and an extra part. Nintendo sets it on 74 of 83. |
| 45 Star Coin | nybble 8 bit 2 | Registers the coin in the general-purpose flag manager by area and position. |
| 544 Moving Mushroom Platform | nybble 7 bits 1-2 | Bit 1 goes to the platform setup; bit 2 makes it move on a wave. |
| 508 Cloud Platform | nybbles 15, 16 | 15 must be non-zero for it to move in its Direction; 16 picks one of 3 movement tables. |
| 105 "P" Switch, 455 Location Clapping Controller | nybbles 18-20 / 11, 19-20 | Passed to the same coin-event manager as the Clapping Controllers (duration slot). |
| 397 / 398 brick/question blocks, 103, 327, 150, 353, 48 | challenge flag bits | Matter only in challenges whose data sets flag 0x10 (397/398 delete themselves). |
| 173 Banzai Bill Blaster | nybble 11 **Body Segments** | Number of body pieces drawn between the head and the base (up to 16) when the blaster type uses a body. Only the drawing was traced, not the collision. |
| 669 Tower Block (NSLU) | nybble 11 bit 1 **No Touch Signal** | Touching the block no longer signals its parent Event-activated Two-Way controller (only while a global flag is set, probably NSLU mode). |
| 588 Deep Cheep | nybble 12 **Start Mode** | 0/9/10, 1/8 and 3 start it in three different states (only for some of the profiles that share the code). |
| 344 Airship Rocking Effect | nybble 10 **Vertical Distance** | Only values 0-3 count (the low 2 bits); they go to the airship rocking manager. |
| 633 Tilt-controlled Platform (NSLU) | nybble 6 bit 1, nybble 9 bits 1-2 | Read and stored (nybble 6 picks one of two data entries); effect not decoded. |

## Confirmed to do nothing

178 unknown fields are proven unused (no read in the decompiled code and the disassembly), and each
says so in the editor. For controllers and tags this includes a check of the actors they control: no
code that fetches an actor by ID or tests for the controller's profile reads its settings. 12 more are
never read anywhere although Nintendo sets them in some levels. Nintendo never sets a setting on the
140 sprites that have no fields; 90 of them also read none in code.
