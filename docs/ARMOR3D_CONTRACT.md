# 3D armor figure (On foot tab): contract

The worn armor and the carried weapons, drawn from the player's own `Data.p4k`, in the app's flat cyan style. No CIG data is ever in the repo, the build or the download: meshes are
made on the player's PC and cached in the settings folder. Read-only on the game folder.

## Endpoint: `GET /api/mesh?c=<item class>`

Same access rules as the page and `/api/shipnames`. `c` must match `^[A-Za-z0-9_]{1,96}$`.

| Status | Body | Meaning |
|---|---|---|
| 200 | binary (below) | the mesh |
| 202 | `{"state":"building"}` | being made in the background; ask again in 2 s or later |
| 404 | `{"state":"none"}` | no mesh for this class (not found, unreadable, unknown format, no game) |

Binary, little-endian: `b"MCM1"`, u32 point count `nv`, u32 index count `ni` (a multiple of 3), `nv * 3` float32 positions, `ni` uint16 indices.
A worn or carried thing starts `b"MCM2"` instead (a ship stays `MCM1`): after the indices come `nv` bytes, the body part of each point (0 head, 1 torso, 2 left
arm, 3 right arm, 4 left leg, 5 right leg), then a JSON text to the end: `{"at": {port: [own bone, matrix]}, "own": {own bone: matrix}}` (see "Arms and weapons").
A matrix is 12 numbers, three rows of four: a turn and a place in metres.

Positions of what is worn on the body are in body space (a backpack and a weapon: their own space), metres: z up (feet at 0, head about 1.9), +y the way the character faces, -x the character's left.

`--mock`: classes starting `demo_` answer 200 with simple made-up solids in the right places (helmet, core, arms, undersuit, backpack), so the page can be
checked without the game.

`c=_head` is not an item: it is the game's standard male head (not the player's own face), which the page adds when no `Armor_Helmet` is worn.
`--mock` answers it too.

`c=_body` is the same kind of thing (2026-12-24): the game's standard male body in shorts (`m_body_lod1`), which the page adds when a spawn was seen (`fps.kit.known`) and no
`Armor_Undersuit` is worn. Not the player's own body; ordinary clothes are not drawn.

## Page

There is no drawn figure any more (owner, 2026-12-24: "never again"). The canvas shows as soon as the undersuit or the bare body has a mesh (or the core, if the body has none for good); `_body` and
`_head` stand in for an undersuit or helmet that is not worn or not ready, and each piece appears when its mesh arrives. Until then a short note stands there ("Building your 3D figure…", or why there is
none) and the big INJURED word tells the injuries. The app asks for `_head` and `_body` at start (`armormesh.warm`). A game update changes `Data.p4k`, so everything is made again once (armor first, then weapons; about 20 s for a full kit).
Worn = `game.loadout` ports `Armor_Helmet/Torso/Arms/Legs/Undersuit` and `backpack`; carried weapons, see below.
Colors: armor cyan, undersuit darker, weapons paler, injured part red (tier 1) or amber; the sides of an arm or leg piece split by the sign of x, the suit and body by body part. Starts seen from behind (left is left);
a drag turns it; a tap opens the Armor alert settings. It draws only when something changed (the game is running).

## Arms and weapons (owner, 2026-12-27)

`cockpit/wornmesh.py`. **Arms:** the models hold the arms out. The `.skin` beside a `.skinm` lists its bones (68 bytes each: the parent at byte 8), the `.skinm` gives
each point up to 8 bones (stream `0x6ECA3708`: 8 u16, 8 u8 weights) or 4 (`0x677C7B23`). Upper arm and forearm are turned to hang down (`UPPER`, `FORE`: our choice of
pose, not a game animation) and the points follow their bones. The strongest bone of a point also gives its body part, for the injury colors.

**What is carried:** the ports `wep_stocked_2`, `wep_stocked_3`, `wep_sidearm`, `utility_attach_1`, `utility_attach_2` of `game.loadout`, and the backpack. The database says for each
port of an armor piece the bone it uses (`Helper.Name`, a bone of the `.skin` or a node of the backpack's `.cga`) and the bone of the item that goes there
(`ItemOffsetHelperName`, for example `attach_offset_left_01`). Place = the port's matrix x the inverse of the item's own bone. The first of backpack, core, legs, undersuit
that has the port carries it. A weapon with no place is not drawn. Grenades, pens and magazines on the armor are not drawn.

**A weapon** (index kind `gun`, `AttachDef.Type` WeaponPersonal): a `.cdf` naming a skeleton (`.chr`) or a body (`.cga`), its skins and the parts on its bones, plus the
magazine and sights it is sold with (not what the player fitted), thinned to 9000 points. A weapon in the hand is drawn where it is stowed. Of 89 weapon models 85 can be made (2026-12-27); the
other four name files the archive does not have.

## Ships (Flight tab, 2026-12-23)

The same endpoint with the ship's class (`/api/mesh?c=AEGS_Gladius`; telemetry 3.2.x without the trailing id). Body space: metres, +y the nose, z up. The hull
(`cockpit/shipmesh.py`) plus the outside items of the ship's default loadout; interior parts dropped, merged to at most 30000 points; a hull mesh file over
160 MB (its node file over 128 MB) gets 404. `--mock` answers a simple solid for ship classes. Page: the hull is drawn with WebGL in the middle of the Flight view, between speed and altitude; drag turns it, a tap opens the Shields settings,
the shield arcs lie around it and turn with it, maker and model are centred below. With no ship or no mesh the small drawn ship stands there.

### Outside items (engines, thrusters, guns, turrets, mining arm, pods)

These are separate models. The database (`SEntityComponentDefaultLoadoutParams` of the ship, else of each item) names the item in each port; the kinds drawn
are `shipmesh.EXTERNAL` (by `AttachDef.Type`) and cargo or mining pods (not the collapsed, stowed ones). Seats, components and doors are not drawn. The
model is `SGeometryResourceParams` (the `left` or `right` variant when the port's name says which): `.cga`/`.cgam`, `.cgf`/`.cgfm`, or a `.cdf` naming a
skeleton (`.chr`) and a skinned mesh (`.skin`/`.skinm`, the Prospector's mining arm).

Placement: the node or bone named by the port's helper (the item's port definition), else by the port itself; on the hull for the ship's own ports, else on
the parent item (the hull's when the parent has no model). No such node, a mount more than 4 m outside the ship so far, or an unreadable model: that item and
everything on it is left out. Limits: 200 items, 5 levels, 160 MB of item meshes; each item is thinned before it is placed.

Not used: the vehicle XML (`Scripts/Entities/Vehicles/Implementations/Xml`), whose `Data.p4k` entry is not plain compressed data, so a port whose helper is
named only there and differs from the port's name is left out. Paint variants, loadouts given as XML files and the player's own changes to the ship are not
read: the ship is drawn with the default fit.
