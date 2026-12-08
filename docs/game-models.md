# Actors drawn with the game's 3D models

With **View > Show Game Models** (or Preferences > General > Game Models), these actors are drawn
with the game's own models, on Wii U (NSMBU/NSLU) and Deluxe alike, playing their idle animation.
Every other actor keeps its usual image. The definitions are in `yaz0data/games/NSMBU/spritemodels.xml`
(its header explains every attribute); a mod can add or replace entries with its own `spritemodels.xml`.

"Follows nybbles" lists the settings that change the model (variant, size, direction, colour...).
"Parts" are extra models drawn with it (a Chain Chomp's post and chain, Lemmy's ball...).

184 actors.

| ID | Actor | Model | Parts | Follows nybbles | Notes |
|---|---|---|---|---|---|
| 0 | Goomba | `kuribo` |  |  |  |
| 1 | Paragoomba | `kuribo` | wing |  |  |
| 2 | Pipe Piranha Plant - Up | `pakkun` |  |  | goes in and out of its pipe |
| 3 | Pipe Piranha Plant - Down | `pakkun` |  |  | goes in and out of its pipe |
| 4 | Pipe Piranha Plant - Left | `pakkun` |  |  | goes in and out of its pipe |
| 5 | Pipe Piranha Plant - Right | `pakkun` |  |  | goes in and out of its pipe |
| 6 | Pipe Fire Piranha Plant - Up | `pakkun` |  |  | goes in and out of its pipe |
| 7 | Pipe Fire Piranha Plant - Down | `pakkun` |  |  | goes in and out of its pipe |
| 8 | Pipe Fire Piranha Plant - Left [UNUSED] | `pakkun` |  |  | goes in and out of its pipe |
| 9 | Pipe Fire Piranha Plant - Right [UNUSED] | `pakkun` |  |  | goes in and out of its pipe |
| 10 | Pipe Ice Piranha Plant - Up | `pakkun` |  |  | goes in and out of its pipe |
| 11 | Pipe Ice Piranha Plant - Down | `pakkun` |  |  | goes in and out of its pipe |
| 12 | Pipe Ice Piranha Plant - Left [UNUSED] | `pakkun` |  |  | goes in and out of its pipe |
| 13 | Pipe Ice Piranha Plant - Right [UNUSED] | `pakkun` |  |  | goes in and out of its pipe |
| 14 | Grounded Piranha Plant | `pakkun` |  | 12 (Rotation) |  |
| 15 | Grounded Fire Piranha Plant | `pakkun` |  | 12 (Rotation) |  |
| 16 | Grounded Ice Piranha Plant | `pakkun` |  | 12 (Rotation) |  |
| 17 | Giant Grounded Piranha Plant | `pakkun` |  | 12 (Rotation) |  |
| 18 | Giant Grounded Fire Piranha Plant | `pakkun` |  | 12 (Rotation) |  |
| 19 | Koopa Troopa | `nokonokoA` |  | 10 (Walk Direction), 11 (Spawns being in Shell), 12 |  |
| 20 | Koopa Paratroopa | `nokonokoA` | wing | 12 |  |
| 21 | Grouped Koopa Paratroopa | `nokonokoA` | wing | 12 |  |
| 22 | Buzzy Beetle | `met` |  |  |  |
| 23 | Spiny | `togezo` |  |  |  |
| 24 | Upside-down Spiny [UNUSED] | `togezo` |  |  |  |
| 33 | Grrrol (Spawned by 188) [UNUSED] | `gorogoro` |  |  |  |
| 34 | Big Grrrol (duplicate) [UNUSED] | `gorogoro/gorogoroL` |  |  |  |
| 35 | Seaweed | `obj_sea_wakame` |  | 12 (Scale / Animation Speed) |  |
| 45 | Star Coin | `star_coin/star_coinA` |  |  |  |
| 47 | Bolt-controlled Star Coin | `star_coin/star_coinA` |  |  |  |
| 49 | Red Coin | `obj_coin/obj_coin_red` |  |  | turns |
| 51 | Monty Mole | `choropoo` |  |  | optional: Preferences > Game Models |
| 53 | Porcupuffer [UNUSED] | `fugu` |  |  |  |
| 55 | Koopa Troopa (2) | `nokonokoA` |  | 10 (Walk Direction), 11 (Spawns being in Shell), 12 |  |
| 57 | Fish Bone | `fishbone` |  |  |  |
| 58 | Grrrol (duplicate) [UNUSED] | `gorogoro` |  |  |  |
| 62 | Pivotal-rotation-controlled Pipe Piranha Plant - Up | `pakkun` |  |  | goes in and out of its pipe |
| 63 | Stalking Piranha Plant | `pakkun_walk` |  |  |  |
| 64 | River Piranha Plant | `pakkun_water` | pakkun_water_ball |  |  |
| 65 | Coin | `obj_coin` |  |  | turns |
| 66 | Coin - (Two-Way) | `obj_coin` |  |  | turns |
| 67 | Swooper (Path-controlled) (+) | `basabasa/basabasa_wait` |  |  |  |
| 74 | Huckit Crab | `kanibo` |  | 10, 12 |  |
| 75 | Ice Bro. | `bros` |  |  |  |
| 76 | Hammer Bro. | `bros` |  |  |  |
| 77 | Sledge Bro. | `bros_mega` |  |  |  |
| 78 | Boomerang Bro. | `bros` |  |  |  |
| 79 | Fire Bro. | `bros` |  |  |  |
| 82 | Pivotal-rotation-controlled Pipe Piranha Plant - Down | `pakkun` |  |  | goes in and out of its pipe |
| 83 | Pivotal-rotation-controlled Pipe Piranha Plant - Left | `pakkun` |  |  | goes in and out of its pipe |
| 84 | Pivotal-rotation-controlled Pipe Piranha Plant - Right | `pakkun` |  |  | goes in and out of its pipe |
| 85 | Flame Chomp | `keronpa` |  |  |  |
| 86 | Urchin | `unizo` |  |  |  |
| 87 | Pivotal-rotation-controlled Coin | `obj_coin` |  |  | turns |
| 99 | Mega Urchin | `unizoBig` |  |  |  |
| 101 | Cheep Cheep | `pukupuku` |  |  |  |
| 113 | Medium-sized Cheep Cheep | `pukupuku` |  |  |  |
| 114 | Cheep Cheep Formation [UNUSED] | `pukupuku` |  |  |  |
| 119 | Lakitu Cloud | `jugem` | cloud |  |  |
| 120 | Spiny Cheep Cheep | `pukupuku_toge` |  |  |  |
| 125 | Bullet Bill [UNUSED] | `killer` |  | 12 (Direction 1) | drifts/bobs |
| 127 | Bull's-Eye Bill [UNUSED] | `killer` |  | 11 (Direction) | drifts/bobs |
| 129 | Jumping Cheep Cheep | `pukupuku` |  |  |  |
| 137 | Dry Bones | `karon` |  |  |  |
| 138 | Big Dry Bones | `karon` |  |  |  |
| 143 | 'Cloud' Baby Yoshi [UNUSED] | `YoshiChibi_TexBubble/yoshichibi` |  |  |  |
| 149 | Shifting Rectangle Platform-controlled Coin | `obj_coin` |  |  | turns |
| 152 | POW Block | `block_pow` |  |  |  |
| 154 | Flying Question Block | `obj_block/pata_block` |  |  |  |
| 164 | Bob-omb | `bombhei` |  |  |  |
| 167 | Blue Coin | `obj_coin/obj_coin_blue` |  |  | turns |
| 175 | Mechakoopa (+) | `mecha_koopa` |  |  |  |
| 180 | Spike | `gabon` |  |  |  |
| 181 | Spike (Stationary) | `gabon` |  |  |  |
| 187 | Scaredy Rat | `mouse` |  | 12 (Direction) |  |
| 204 | Fuzzy | `chorobon` |  | 10 (Big) |  |
| 206 | Boom Boom (W1 - Flailing) | `bunbun` |  |  |  |
| 218 | Boo | `teresa/teresaA` |  |  |  |
| 219 | Big Boo | `teresa/teresaA` |  |  |  |
| 220 | Boo Circle Boo [UNUSED] | `teresa/teresaA` |  |  |  |
| 223 | Boom Boom (W2 - flailing, spinning and jumping) | `bunbun` |  |  |  |
| 224 | Balloon Baby Yoshi [UNUSED] | `YoshiChibi_TexBalloon/yoshichibi` |  |  |  |
| 225 | Boom Boom (W6 Tower) | `bunbun` |  |  |  |
| 229 | Foo | `huhu` |  |  |  |
| 230 | Larry Koopa | `larry` |  |  |  |
| 243 | Bubble Baby Yoshi [UNUSED] | `YoshiChibi_TexBubble/yoshichibi` |  |  |  |
| 246 | Boom Boom (W4) | `bunbun` |  |  |  |
| 247 | Prickly Goomba | `kuribo_iga` |  |  |  |
| 249 | Wiggler | `hanachan/hanachan_head` | hanachan_body |  |  |
| 251 | Water Ball (Path-controlled) | `obj_waterfloat/obj_waterfloat01` |  | 9 (Size), 10 (Starting Movement), 12 (Movement Direction) | drifts/bobs |
| 255 | Micro Goomba | `kuriboMini` |  |  |  |
| 259 | Moving Muncher (Two-Way) | `pakkun_black` |  |  |  |
| 261 | Para-Beetle | `met_pata` |  |  |  |
| 262 | Heavy Para-Beetle | `met_pataBig` |  |  |  |
| 270 | Amp | `bilikyu` | densen | 10 (Large) |  |
| 276 | Jellybeam | `kurage` |  |  |  |
| 279 | Coin - Follows Screen | `obj_coin` |  |  | turns |
| 296 | Lemmy Koopa | `lemmy` | lemmy_ball |  |  |
| 298 | Clampy | `shell_fish` | obj_coin, star_coinA | 12 (Contains) |  |
| 301 | Giant Wiggler | `hanachan_big/hanachan_big_head` | hanachan_big_body | 11 (Direction) |  |
| 302 | Boom Boom (W3) | `bunbun` |  |  |  |
| 313 | Blooper | `gesso` |  |  |  |
| 317 | Boom Boom (W5 - big, spinning and jumping) | `bunbun` |  |  |  |
| 320 | Broozer | `crasher` |  |  |  |
| 321 | Bulber | `ankou` |  | 9 (Direction) |  |
| 322 | Blooper Nanny with Babies | `gesso` |  |  |  |
| 326 | Rotation-controlled Coin | `obj_coin` |  |  | turns |
| 328 | Bolt-controlled Coin | `obj_coin` |  |  | turns |
| 334 | Cooligan | `penguin2/penguin` | penguin_glasses |  |  |
| 336 | Bramball | `ibaramushi` |  |  |  |
| 337 | Cheep Chomp [UNUSED] | `bakubaku` |  |  |  |
| 351 | Pokey | `sanbo/sanbo_body` | sanbo_body, sanbo_head | 10 (Upside-down), 12 (Height) |  |
| 352 | Spike Top | `met_toge` |  |  |  |
| 357 | Grouped Fuzzy | `chorobon` |  | 10 (Big) |  |
| 362 | Pivotal-rotation-controlled Fire Piranha Plant | `pakkun` |  |  | goes in and out of its pipe |
| 365 | Glow Baby Yoshi [UNUSED] | `YoshiChibi_TexLight/yoshichibi` |  |  |  |
| 368 | Boss - Morton | `morton` |  |  |  |
| 379 | Torpedo Ted | `torpedo` |  | 10 (Direction) |  |
| 382 | Dragoneel | `unabon/unabon_S` |  | 7 (Direction), 12 (Type) |  |
| 383 | Wendy O. Koopa | `wendy` |  |  |  |
| 385 | Ludwig von Koopa | `ludwig` |  |  |  |
| 387 | Homing Torpedo Ted | `torpedo` |  | 10 |  |
| 389 | Roy Koopa | `roy` |  |  |  |
| 392 | Bowser Jr. (W5) [UNUSED] | `koopaJr_clown` | koopaJr, koopaJr_clown_expression |  |  |
| 394 | Grouped Torpedo Ted [UNUSED] | `torpedo` |  | 10 |  |
| 399 | Bowser Jr. in Clown Car | `koopaJr_clown` | koopaJr, koopaJr_clown_expression |  |  |
| 403 | Iggy Koopa | `iggy` |  |  |  |
| 406 | Sumo Bro. Boss | `boss_KK` |  |  |  |
| 408 | Toad | `KinopioMdl/KB_model` | KH_model | 12 (Starts facing) |  |
| 409 | Chain Chomp | `wanwan` | wanwan_chainA, wanwan_chainB, wanwan_chain_ring, wanwan_kui |  |  |
| 413 | Nabbit | `shadowkun/shadowkun` | fukuro |  |  |
| 433 | Bowser Jr (Clown Car) | `koopaJr_clown` | koopaJr, koopaJr_clown_expression |  |  |
| 437 | Goomba (duplicate) [UNUSED] | `kuribo` |  |  |  |
| 438 | Goomba (duplicate 2) [UNUSED] | `kuribo` |  |  |  |
| 441 | Fliprus | `seichan` |  |  |  |
| 442 | Dragoneel (Midway) | `unabon/unabon_S` |  | 7 (Direction), 12 (Type) |  |
| 443 | Bony Beetle | `met_hone` |  |  |  |
| 447 | Grouped Spike Top | `met_toge` |  |  |  |
| 451 | Nabbit Placement | `shadowkun/shadowkun` | fukuro |  |  |
| 459 | Bowser Jr. (Clown Car) Controller | `koopaJr_clown` | koopaJr, koopaJr_clown_expression |  |  |
| 462 | Bowser | `koopa_model/koopa` |  |  |  |
| 471 | Medium Goomba | `kuribo` |  |  |  |
| 472 | Big Goomba | `kuriboBig` |  |  |  |
| 473 | Final Bowser | `koopa_model/koopa` |  |  |  |
| 476 | Big Koopa Troopa | `nokonokoBig` |  |  |  |
| 477 | Bowser Jr. - Final Battle | `koopaJr_clown` | koopaJr, koopaJr_clown_expression |  |  |
| 480 | Rotation-controlled Star Coin | `star_coin/star_coinA` |  |  |  |
| 481 | Waddlewing | `musasabi` |  | 11 (Spawn flying), 12 (Direction*) |  |
| 488 | Dragoneel (Specific Entrance) | `unabon/unabon_S` |  | 7 (Direction), 12 (Type) |  |
| 496 | Coin with Gravity | `obj_coin` |  |  | turns |
| 500 | Bowser Amps | `densen` |  |  |  |
| 502 | Single Bowser Amp [UNUSED] | `densen` |  |  |  |
| 504 | Grrrol | `gorogoro` |  |  |  |
| 505 | Big Grrrol | `gorogoro/gorogoroL` |  |  |  |
| 550 | Giant Pipe Piranha Plant | `pakkun` |  |  | goes in and out of its pipe |
| 552 | Moving Tiltable Muncher (Two-Way) | `pakkun_black` |  | 7 (Tilt) |  |
| 558 | Bowser Jr. in Flying Clown Car | `koopaJr_clown` | koopaJr, koopaJr_clown_expression |  |  |
| 565 | Magmaw | `woochan` |  |  |  |
| 568 | Eel - Midway | `unabon/unabon_S` |  | 7, 12 |  |
| 579 | Stone Spike | `gabon_rock` |  |  |  |
| 580 | Stone Spike (Stationary) | `gabon_rock` |  |  |  |
| 593 | Sumo Bro. | `KK` |  |  |  |
| 595 | Goombrat | `kakibo` |  |  |  |
| 601 | Nabbit for Enemy Course Demo (?) [UNUSED] | `shadowkun/shadowkun` | fukuro |  |  |
| 606 | Big Buzzy Beetle | `met` |  |  |  |
| 615 | Grouped Cheep Cheep | `pukupuku` |  |  |  |
| 626 | Stationary Sumo Bro. - NSLU | `KK` |  |  |  |
| 638 | Dragoneel - NSLU | `unabon/unabon_S` |  | 7 (Direction), 12 (Type) |  |
| 640 | Flame Chomp - NSLU | `keronpa` |  |  |  |
| 641 | Chain Chomp - NSLU | `wanwan` | wanwan_chainA, wanwan_chainB, wanwan_chain_ring, wanwan_kui |  |  |
| 651 | Spike - NSLU | `gabon` |  |  |  |
| 652 | Para-Beetle - NSLU | `met_pata` |  |  |  |
| 654 | Running Nabbit - NSLU [UNUSED] | `shadowkun/shadowkun` | fukuro |  |  |
| 657 | Nabbit for Peach Demo (?) - NSLU [UNUSED] | `shadowkun/shadowkun` | fukuro |  |  |
| 659 | Big Grrrol - NSLU | `gorogoro/gorogoroL` |  |  |  |
| 661 | Sumo Bro - NSLU [UNUSED] | `KK` |  |  |  |
| 663 | Coin - NSLU | `obj_coin` |  |  | turns |
| 682 | River Piranha Plant - NSLU | `pakkun_water` | pakkun_water_ball |  |  |
| 695 | Urchin - NSLU | `unizo` |  |  |  |
| 698 | Grounded Piranha Plant - NSLU | `pakkun` |  | 12 |  |
| 702 | Wiggler - NSLU | `hanachan/hanachan_head` | hanachan_body |  |  |
| 712 | Grounded Piranha Plant - NSLU [UNUSED] | `pakkun` |  | 12 |  |
| 713 | Urchin (2) - NSLU | `unizo` |  |  |  |
| 716 | Foo - NSLU | `huhu` |  |  |  |
