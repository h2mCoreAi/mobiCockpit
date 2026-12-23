# 3D armor figure (On foot tab): contract

The worn armor, drawn from the player's own `Data.p4k`, in the app's flat cyan style. No CIG data is ever in the repo, the build or the download: meshes are
made on the player's PC and cached in the settings folder. Read-only on the game folder.

## Endpoint: `GET /api/mesh?c=<item class>`

Same access rules as the page and `/api/shipnames`. `c` must match `^[A-Za-z0-9_]{1,96}$`.

| Status | Body | Meaning |
|---|---|---|
| 200 | binary (below) | the mesh |
| 202 | `{"state":"building"}` | being made in the background; ask again in 2 s or later |
| 404 | `{"state":"none"}` | no mesh for this class (not found, unreadable, unknown format, no game) |

Binary, little-endian: `b"MCM1"`, u32 point count `nv`, u32 index count `ni` (a multiple of 3), `nv * 3` float32 positions, `ni` uint16 indices.
Positions are in body space, metres: z up (feet at 0, head about 1.9), +y the way the character faces, -x the character's left.

`--mock`: classes starting `demo_` answer 200 with simple made-up solids in the right places (helmet, core, arms, undersuit, backpack), so the page can be
checked without the game.

`c=_head` is not an item: it is the game's standard male head (not the player's own face), which the page adds when no `Armor_Helmet` is worn.
`--mock` answers it too.

## Page

The canvas takes the drawn figure's place when WebGL2 is there and every worn piece that should show has a mesh or a final 404, and at least the core or the
undersuit has one. Otherwise the drawn figure stays (once in 3D, the last picture is held for up to 20 s while a new piece is being made or no core/undersuit is listed, as during an armor change). Worn = `game.loadout` ports `Armor_Helmet/Torso/Arms/Legs/Undersuit` and `backpack`.
Colors: armor cyan, undersuit darker, injured part red (tier 1) or amber; arms and legs split by the sign of x. Starts seen from behind (left is left);
a drag turns it; a tap opens the Armor alert settings. It draws only when something changed (the game is running).
