"""fiftyfiveXtwo themed outfit sets. A set is one seed: it picks a theme, then every piece shares the
theme's colours, pattern, trim metal, finish and motif, and carries the set's name. Pieces are built by
item_gen's families with the theme's part choices forced on.
"""
import random, json, sys
import item_gen as IG

SLOTS = ['head', 'back', 'neck', 'body', 'waist', 'hands', 'feet', 'tool']
PIECE_NOUN = {'head': None, 'back': None, 'neck': None, 'body': None, 'waist': None, 'hands': None, 'feet': None, 'tool': None}

# colours: main, second, trim, glow (+ optional band, gem, fur, horn)
# pieces: slot -> (family, x overrides, material, noun)
THEMES = {
    # ---- the first 12
    'Deep Miner': dict(words=(['Deepdelver', 'Lampbearer', 'Seamcutter'], ['Miner', 'Prospector', 'Delver']), rar=(0, 2),
        colours=dict(main='#6e4a2c', second='#c8a030', trim='#85898c', glow='#ffd36b', band='#3a2a1c'), patterns=['solid', 'bands', 'trimmed'], motif='picks', finish=(0.1, 0.5),
        pieces=dict(head=('brimmed', dict(style='round', two_brim=False, extras=['lamp', 'ridge']), 'cloth', 'Hardhat'), back=('cape', dict(length=0.55, hem='straight', edge_trim=True, emblem='picks', mantle=False, fur_collar=False), 'cloth', 'Cape'),
                    neck=('pendant', dict(shape='tooth'), 'metal', 'Charm'), body=('vest', dict(scales=False, open=True, extras=['buttons', 'straps']), 'leather', 'Jerkin'),
                    waist=('belt', dict(buckle='square', extras=['pouch', 'lantern', 'hammer']), 'leather', 'Tool Belt'), hands=('bracers', dict(glow_line=False, spikes=False, plate=True), 'leather', 'Bracers'),
                    feet=('cuffs', dict(kind='fold'), 'leather', 'Boot Cuffs'), tool=('pick', dict(shape='classic', wood=True, bands=2, gem=False), 'metal', 'Pick'))),
    'Forge Knight': dict(words=(['Anvilsworn', 'Hammerfall', 'Ironoath'], ['Knight', 'Sentinel', 'Guard']), rar=(1, 3),
        colours=dict(main='#85898c', second='#8a2c2c', trim='#c8a030', glow='#ff8a2a'), patterns=['solid', 'trimmed'], motif='diamond', finish=(0.0, 0.4),
        pieces=dict(head=('helm', dict(extras=['visor', 'crest', 'rivets']), 'metal', 'Greathelm'), back=('cape', dict(length=0.8, hem='straight', edge_trim=True, emblem='diamond', mantle=False, fur_collar=False), 'cloth', 'Cape'),
                    neck=('pendant', dict(shape='disc'), 'metal', 'Seal'), body=('vest', dict(scales=True, open=False, extras=['pauldrons']), 'metal', 'Hauberk'),
                    waist=('belt', dict(buckle='square', extras=[]), 'leather', 'Swordbelt'), hands=('bracers', dict(glow_line=False, spikes=False, plate=True), 'metal', 'Vambraces'),
                    feet=('cuffs', dict(kind='greave'), 'metal', 'Greaves'), tool=('pick', dict(shape='single', wood=False, bands=2, gem=False), 'metal', 'Warpick'))),
    'Starcaller': dict(words=(['Starcaller', 'Moonsong', 'Astral'], ['Magus', 'Seer', 'Arcanist']), rar=(1, 4),
        colours=dict(main='#3e2c7a', second='#202a4a', trim='#c8a030', glow='#9ff3ff'), patterns=['solid', 'fade'], motif='star', finish=(0.0, 0.2),
        pieces=dict(head=('pointed', dict(extras=['emblem', 'stars', 'tip']), 'fine cloth', 'Peak'), back=('cape', dict(length=0.88, hem='pointed', edge_trim=True, emblem='star', mantle=True, fur_collar=False), 'fine cloth', 'Mantle'),
                    neck=('pendant', dict(shape='crescent'), 'metal', 'Pendant'), body=('tabard', dict(split_sides=False, hem_trim=True, emblem=True, belt=True, sash=False), 'fine cloth', 'Robe'),
                    waist=('belt', dict(buckle='star', extras=['charm', 'tassels']), 'leather', 'Sash'), hands=('bracers', dict(glow_line=True, spikes=False, plate=False), 'fine cloth', 'Cuffs'),
                    feet=('cuffs', dict(kind='fold'), 'fine cloth', 'Wraps'), tool=('pick', dict(shape='crystal', wood=False, bands=1, gem=True), 'crystal', 'Starpick'))),
    'Ranger': dict(words=(['Thornwood', 'Greenpath', 'Hawkeye'], ['Ranger', 'Tracker', 'Scout']), rar=(0, 2),
        colours=dict(main='#2e5a2a', second='#6e4a2c', trim='#9a7a3a', glow='#a8f070'), patterns=['solid', 'speckle', 'two-tone'], motif='leaf', finish=(0.15, 0.6),
        pieces=dict(head=('hood', dict(trimmed=False, extras=[]), 'cloth', 'Hood'), back=('cape', dict(length=0.66, hem='ragged', edge_trim=False, emblem=None, mantle=False, fur_collar=False), 'cloth', 'Cloak'),
                    neck=('pendant', dict(shape='tooth'), 'metal', 'Token'), body=('vest', dict(scales=False, open=False, extras=['straps', 'buttons']), 'leather', 'Jerkin'),
                    waist=('belt', dict(buckle='round', extras=['pouch', 'pouch', 'charm']), 'leather', 'Belt'), hands=('bracers', dict(glow_line=False, spikes=False, plate=False), 'leather', 'Bracers'),
                    feet=('cuffs', dict(kind='fold'), 'leather', 'Boot Cuffs'), tool=('pick', dict(shape='classic', wood=True, bands=1, gem=False), 'metal', 'Pick'))),
    'Northern Raider': dict(words=(['Frostfang', 'Wolfsblood', 'Stormhold'], ['Raider', 'Jarl', 'Reaver']), rar=(1, 3),
        colours=dict(main='#5a5f66', second='#7a2a26', trim='#d8ccb0', glow='#9ff3ff', fur='#c8b898'), patterns=['solid', 'bands'], motif='circle', finish=(0.2, 0.7),
        pieces=dict(head=('helm', dict(extras=['horns:curl', 'nose', 'rivets']), 'metal', 'Hornhelm'), back=('cape', dict(length=0.66, hem='ragged', edge_trim=False, emblem='circle', mantle=True, fur_collar=True), 'cloth', 'Furcloak'),
                    neck=('pendant', dict(shape='fangs'), 'metal', 'Fangstring'), body=('vest', dict(scales=True, open=False, extras=['straps']), 'metal', 'Mail'),
                    waist=('belt', dict(buckle='round', extras=['hammer', 'pouch']), 'leather', 'Belt'), hands=('bracers', dict(glow_line=False, spikes=True, plate=False), 'leather', 'Bracers'),
                    feet=('cuffs', dict(kind='fur'), 'leather', 'Fur Boots'), tool=('pick', dict(shape='single', wood=True, bands=2, gem=False), 'metal', 'Axe-pick'))),
    'Royal Court': dict(words=(['Crowned', 'Regal', 'Highborn'], ['Courtier', 'Regent', 'Noble']), rar=(2, 4),
        colours=dict(main='#4a2e7a', second='#e8e0d0', trim='#c8a030', glow='#ffd36b', gem='#c0304a'), patterns=['solid', 'trimmed', 'diamond'], motif='sunburst', finish=(0.0, 0.08),
        pieces=dict(head=('crown', dict(points='points', extras=['gem', 'cap']), 'metal', 'Crown'), back=('cape', dict(length=0.88, hem='straight', edge_trim=True, emblem='circle', mantle=True, fur_collar=True), 'fine cloth', 'Robe'),
                    neck=('pendant', dict(shape='sunburst'), 'metal', 'Medallion'), body=('tabard', dict(split_sides=False, hem_trim=True, emblem=True, belt=True, sash=True), 'fine cloth', 'Doublet'),
                    waist=('belt', dict(buckle='star', extras=['tassels', 'charm']), 'leather', 'Girdle'), hands=('bracers', dict(glow_line=False, spikes=False, plate=True), 'fine cloth', 'Cuffs'),
                    feet=('cuffs', dict(kind='fur'), 'fine cloth', 'Ermine Boots'), tool=('pick', dict(shape='classic', wood=False, bands=3, gem=True), 'metal', 'Sceptre Pick'))),
    'Dune Nomad': dict(words=(['Sandswept', 'Sunscorched', 'Mirage'], ['Nomad', 'Wayfarer', 'Strider']), rar=(0, 2),
        colours=dict(main='#c8a870', second='#8a3a26', trim='#b0683a', glow='#ffd36b'), patterns=['bands', 'stripes', 'solid'], motif='sunburst', finish=(0.2, 0.6),
        pieces=dict(head=('hood', dict(trimmed=True, extras=['mask']), 'cloth', 'Wrap'), back=('cape', dict(length=0.8, hem='ragged', edge_trim=False, emblem=None, mantle=False, fur_collar=False), 'cloth', 'Shroud'),
                    neck=('pendant', dict(shape='sunburst'), 'metal', 'Amulet'), body=('tabard', dict(split_sides=True, hem_trim=True, emblem=False, belt=True, sash=True), 'cloth', 'Robe'),
                    waist=('belt', dict(buckle='round', extras=['pouch', 'tassels', 'charm']), 'leather', 'Sash'), hands=('bracers', dict(glow_line=False, spikes=False, plate=False), 'cloth', 'Hand Wraps'),
                    feet=('cuffs', dict(kind='fold'), 'cloth', 'Leg Wraps'), tool=('pick', dict(shape='crescent', wood=True, bands=2, gem=False), 'metal', 'Sandpick'))),
    'Mushroom Forager': dict(words=(['Glowcap', 'Sporewood', 'Mossbell'], ['Forager', 'Gatherer', 'Wanderer']), rar=(0, 3),
        colours=dict(main='#a83a2c', second='#e8dcc0', trim='#6a7a3a', glow='#9ff3e6'), patterns=['speckle', 'solid'], motif='circle', finish=(0.1, 0.5),
        pieces=dict(head=('mushroom', dict(spots=12, glowing_spots=True), 'cloth', 'Cap'), back=('cape', dict(length=0.55, hem='scalloped', edge_trim=False, emblem=None, mantle=False, fur_collar=False, leaf_mantle=True), 'cloth', 'Leafcape'),
                    neck=('pendant', dict(shape='cluster'), 'metal', 'Sporecharm'), body=('vest', dict(scales=False, open=True, extras=['buttons']), 'cloth', 'Vest'),
                    waist=('belt', dict(buckle='round', extras=['pouch', 'pouch', 'pouch']), 'leather', 'Satchel Belt'), hands=('bracers', dict(glow_line=True, spikes=False, plate=False), 'leather', 'Gloves'),
                    feet=('cuffs', dict(kind='fold'), 'leather', 'Boot Cuffs'), tool=('pick', dict(shape='classic', wood=True, bands=1, gem=True), 'metal', 'Trowel Pick'))),
    'Tide Sailor': dict(words=(['Saltwind', 'Brinecrest', 'Tidebound'], ['Sailor', 'Mariner', 'Bosun']), rar=(0, 2),
        colours=dict(main='#1e4a6a', second='#e8eef4', trim='#c8a030', glow='#7fe3d3'), patterns=['stripes', 'solid'], motif='circle', finish=(0.1, 0.5),
        pieces=dict(head=('softcap', dict(extras=['pompom']), 'cloth', 'Cap'), back=('cape', dict(length=0.42, hem='straight', edge_trim=True, emblem=None, mantle=False, fur_collar=False), 'cloth', 'Collar Cape'),
                    neck=('pendant', dict(shape='teardrop'), 'metal', 'Pearl'), body=('vest', dict(scales=False, open=False, extras=['buttons']), 'cloth', 'Shirt'),
                    waist=('belt', dict(buckle='square', extras=['charm']), 'leather', 'Sash'), hands=('bracers', dict(glow_line=False, spikes=False, plate=False), 'cloth', 'Cuffs'),
                    feet=('cuffs', dict(kind='fold'), 'cloth', 'Boot Cuffs'), tool=('pick', dict(shape='crescent', wood=True, bands=1, gem=False), 'metal', 'Hook Pick'))),
    'Crystal Sovereign': dict(words=(['Shardborn', 'Prismatic', 'Glassheart'], ['Sovereign', 'Monarch', 'Empress']), rar=(3, 4),
        colours=dict(main='#1f5a52', second='#7fe3d3', trim='#d8dce0', glow='#9ff3ff', gem='#7fe3d3'), patterns=['solid', 'fade'], motif='star', finish=(0.0, 0.05),
        pieces=dict(head=('crown', dict(points='crystal', extras=['gem']), 'crystal', 'Shardcrown'), back=('cape', dict(length=0.88, hem='pointed', edge_trim=True, emblem='star', mantle=True, fur_collar=False), 'fine cloth', 'Mantle'),
                    neck=('pendant', dict(shape='cluster'), 'metal', 'Shard'), body=('vest', dict(scales=True, open=False, extras=['pauldrons', 'gemstud']), 'metal', 'Cuirass'),
                    waist=('belt', dict(buckle='star', extras=['charm', 'charm']), 'leather', 'Girdle'), hands=('bracers', dict(glow_line=True, spikes=True, plate=True), 'crystal', 'Vambraces'),
                    feet=('cuffs', dict(kind='greave'), 'metal', 'Greaves'), tool=('pick', dict(shape='crystal', wood=False, bands=2, gem=True), 'crystal', 'Shardpick'))),
    'Ash Wanderer': dict(words=(['Ashen', 'Cinderwake', 'Greyveil'], ['Wanderer', 'Pilgrim', 'Exile']), rar=(0, 2),
        colours=dict(main='#5a5a5a', second='#2a2a2a', trim='#8a5536', glow='#ff8a2a'), patterns=['fade', 'speckle'], motif='circle', finish=(0.5, 0.95),
        pieces=dict(head=('hood', dict(trimmed=False, extras=['mask']), 'cloth', 'Cowl'), back=('cape', dict(length=0.88, hem='ragged', edge_trim=False, emblem=None, mantle=False, fur_collar=False), 'cloth', 'Shroud'),
                    neck=('pendant', dict(shape='tooth'), 'metal', 'Charm'), body=('tabard', dict(split_sides=True, hem_trim=False, emblem=False, belt=True, sash=True), 'cloth', 'Coat'),
                    waist=('belt', dict(buckle='round', extras=['lantern', 'pouch']), 'leather', 'Belt'), hands=('bracers', dict(glow_line=False, spikes=False, plate=False), 'cloth', 'Wraps'),
                    feet=('cuffs', dict(kind='fold'), 'cloth', 'Wraps'), tool=('pick', dict(shape='classic', wood=True, bands=0, gem=False), 'metal', 'Pick'))),
    'Festival Dancer': dict(words=(['Lanternfest', 'Bright Ribbon', 'Midsummer'], ['Dancer', 'Reveller', 'Minstrel']), rar=(0, 3),
        colours=dict(main='#c06a8a', second='#f0c040', trim='#c8a030', glow='#ffc0e0'), patterns=['stripes', 'checks', 'diamond'], motif='star', finish=(0.0, 0.2),
        pieces=dict(head=('softcap', dict(extras=['feather', 'pin']), 'fine cloth', 'Cap'), back=('cape', dict(length=0.55, hem='scalloped', edge_trim=True, emblem='star', mantle=False, fur_collar=False), 'fine cloth', 'Ribbon Cape'),
                    neck=('pendant', dict(shape='sunburst'), 'metal', 'Charm'), body=('vest', dict(scales=False, open=True, extras=['buttons']), 'fine cloth', 'Vest'),
                    waist=('belt', dict(buckle='star', extras=['tassels', 'tassels', 'charm']), 'leather', 'Sash'), hands=('bracers', dict(glow_line=False, spikes=False, plate=False), 'fine cloth', 'Cuffs'),
                    feet=('cuffs', dict(kind='fold'), 'fine cloth', 'Cuffs'), tool=('pick', dict(shape='classic', wood=False, bands=3, gem=True), 'metal', 'Ribbon Pick'))),
    # ---- the 12 researched "most wanted" themes
    'Sunforged Paladin': dict(words=(['Sunforged', 'Dawnlit', 'Radiant'], ['Paladin', 'Vanguard', 'Lightbearer']), rar=(3, 4),
        colours=dict(main='#e8e4d8', second='#c8a030', trim='#e0b040', glow='#fff0a0', gem='#e0a030'), patterns=['solid', 'trimmed'], motif='sunburst', finish=(0.0, 0.05),
        pieces=dict(head=('crown', dict(points='halo', extras=['gem', 'cap']), 'metal', 'Halo Circlet'), back=('cape', dict(length=0.88, hem='pointed', edge_trim=True, emblem='circle', mantle=True, fur_collar=False), 'fine cloth', 'Mantle'),
                    neck=('pendant', dict(shape='sunburst'), 'metal', 'Sunmedal'), body=('vest', dict(scales=False, open=False, extras=['rays']), 'metal', 'Cuirass'),
                    waist=('belt', dict(buckle='star', extras=['tassels']), 'leather', 'Girdle'), hands=('bracers', dict(glow_line=True, spikes=False, plate=True), 'metal', 'Vambraces'),
                    feet=('cuffs', dict(kind='greave'), 'metal', 'Greaves'), tool=('pick', dict(shape='crescent', wood=False, bands=3, gem=True), 'metal', 'Dawnpick'))),
    'Obsidian Warlord': dict(words=(['Obsidian', 'Blackchain', 'Dreadforge'], ['Warlord', 'Tyrant', 'Conqueror']), rar=(3, 4),
        colours=dict(main='#1a1818', second='#8a1e1a', trim='#c8a030', glow='#ff5a2a'), patterns=['solid', 'trimmed'], motif='diamond', finish=(0.0, 0.3),
        pieces=dict(head=('helm', dict(extras=['visor', 'horns:up', 'spike']), 'metal', 'Warhelm'), back=('cape', dict(length=0.88, hem='ragged', edge_trim=True, emblem='diamond', mantle=True, fur_collar=False), 'fine cloth', 'Warcloak'),
                    neck=('pendant', dict(shape='fangs'), 'metal', 'Trophy'), body=('vest', dict(scales=True, open=False, extras=['pauldrons', 'chains']), 'metal', 'Plate'),
                    waist=('belt', dict(buckle='square', extras=['hammer']), 'leather', 'Warbelt'), hands=('bracers', dict(glow_line=True, spikes=True, plate=True), 'metal', 'Gauntlets'),
                    feet=('cuffs', dict(kind='greave'), 'metal', 'Greaves'), tool=('pick', dict(shape='single', wood=False, bands=2, gem=True), 'metal', 'Warpick'))),
    'Wyrmhide Stalker': dict(words=(['Wyrmhide', 'Scalefang', 'Beastbane'], ['Stalker', 'Hunter', 'Slayer']), rar=(2, 4),
        colours=dict(main='#3a5a3a', second='#8a6438', trim='#d8ccb0', glow='#c0ff60'), patterns=['solid', 'speckle'], motif='circle', finish=(0.2, 0.6),
        pieces=dict(head=('hood', dict(trimmed=False, extras=['beastskull']), 'leather', 'Skullhood'), back=('cape', dict(length=0.66, hem='ragged', edge_trim=False, emblem=None, mantle=True, fur_collar=True), 'leather', 'Pelt'),
                    neck=('pendant', dict(shape='fangs'), 'metal', 'Fang Necklace'), body=('vest', dict(scales=True, open=False, extras=['straps']), 'leather', 'Scalemail'),
                    waist=('belt', dict(buckle='round', extras=['pouch', 'charm']), 'leather', 'Belt'), hands=('bracers', dict(glow_line=False, spikes=True, plate=False), 'leather', 'Claw Bracers'),
                    feet=('cuffs', dict(kind='fur'), 'leather', 'Pelt Boots'), tool=('pick', dict(shape='crescent', wood=True, bands=1, gem=False), 'metal', 'Fang Pick'))),
    'Antlered Grovewarden': dict(words=(['Grovewarden', 'Oakheart', 'Mossbound'], ['Warden', 'Druid', 'Keeper']), rar=(2, 4),
        colours=dict(main='#3a5a2a', second='#6a7a3a', trim='#c8a030', glow='#c8ff70'), patterns=['solid', 'fade'], motif='leaf', finish=(0.05, 0.3),
        pieces=dict(head=('hood', dict(trimmed=True, extras=['antlers']), 'cloth', 'Antler Hood'), back=('cape', dict(length=0.8, hem='scalloped', edge_trim=False, emblem=None, mantle=False, fur_collar=False, leaf_mantle=True), 'cloth', 'Leafmantle'),
                    neck=('pendant', dict(shape='teardrop'), 'metal', 'Seed'), body=('tabard', dict(split_sides=True, hem_trim=True, emblem=True, belt=True, sash=False), 'cloth', 'Vestment'),
                    waist=('belt', dict(buckle='round', extras=['charm', 'pouch']), 'leather', 'Vine Belt'), hands=('bracers', dict(glow_line=True, spikes=False, plate=False), 'leather', 'Bark Bracers'),
                    feet=('cuffs', dict(kind='fur'), 'leather', 'Boots'), tool=('pick', dict(shape='crescent', wood=True, bands=2, gem=True), 'metal', 'Rootpick'))),
    'Elder Relic': dict(words=(['Elder', 'Forgotten', 'Ancient'], ['Relic', 'Heirloom', 'Regalia']), rar=(3, 4),
        colours=dict(main='#1e2a5a', second='#e8e0d0', trim='#d0a830', glow='#ffe08a', gem='#4a78e0'), patterns=['trimmed', 'diamond', 'bands'], motif='diamond', finish=(0.0, 0.15),
        pieces=dict(head=('helm', dict(extras=['wings', 'gem', 'cheeks']), 'metal', 'Helm'), back=('cape', dict(length=0.88, hem='straight', edge_trim=True, emblem='diamond', mantle=True, fur_collar=False), 'fine cloth', 'Cape'),
                    neck=('pendant', dict(shape='disc'), 'metal', 'Amulet'), body=('tabard', dict(split_sides=False, hem_trim=True, emblem=True, belt=True, sash=False), 'fine cloth', 'Platebody'),
                    waist=('belt', dict(buckle='star', extras=['tassels', 'charm']), 'leather', 'Girdle'), hands=('bracers', dict(glow_line=False, spikes=False, plate=True), 'metal', 'Vambraces'),
                    feet=('cuffs', dict(kind='greave'), 'metal', 'Greaves'), tool=('pick', dict(shape='classic', wood=False, bands=3, gem=True), 'metal', 'Pick'))),
    'Bonecaller': dict(words=(['Bonecaller', 'Gravebound', 'Hollowmarrow'], ['Necromancer', 'Revenant', 'Ossuarist']), rar=(2, 4),
        colours=dict(main='#2a1e3a', second='#d8ccb0', trim='#d8ccb0', glow='#b48cf0', horn='#e0d8c0'), patterns=['solid', 'fade'], motif='circle', finish=(0.3, 0.7),
        pieces=dict(head=('helm', dict(extras=['skull', 'horns:ram']), 'metal', 'Skullhelm'), back=('cape', dict(length=0.88, hem='ragged', edge_trim=False, emblem='circle', mantle=True, fur_collar=False), 'cloth', 'Shroud'),
                    neck=('pendant', dict(shape='fangs'), 'metal', 'Bonestring'), body=('vest', dict(scales=False, open=False, extras=['ribs']), 'cloth', 'Ribcage'),
                    waist=('belt', dict(buckle='round', extras=['charm', 'lantern']), 'leather', 'Belt'), hands=('bracers', dict(glow_line=True, spikes=True, plate=False), 'cloth', 'Bone Cuffs'),
                    feet=('cuffs', dict(kind='greave'), 'metal', 'Bone Greaves'), tool=('pick', dict(shape='crescent', wood=False, bands=1, gem=True), 'metal', 'Scythe Pick'))),
    'Nightblade': dict(words=(['Nightblade', 'Shadowstep', 'Silentmoon'], ['Shade', 'Assassin', 'Ghost']), rar=(1, 3),
        colours=dict(main='#1a1c24', second='#2e3440', trim='#4c4f52', glow='#8a6ab8'), patterns=['solid'], motif='diamond', finish=(0.0, 0.1),
        pieces=dict(head=('hood', dict(trimmed=False, extras=['mask']), 'cloth', 'Hood'), back=('cape', dict(length=0.66, hem='split', edge_trim=False, emblem=None, mantle=False, fur_collar=False), 'cloth', 'Cloak'),
                    neck=('pendant', dict(shape='crescent'), 'metal', 'Charm'), body=('vest', dict(scales=False, open=False, extras=['straps']), 'leather', 'Vest'),
                    waist=('belt', dict(buckle='round', extras=['pouch']), 'leather', 'Belt'), hands=('bracers', dict(glow_line=False, spikes=False, plate=False), 'leather', 'Gloves'),
                    feet=('cuffs', dict(kind='fold'), 'leather', 'Wraps'), tool=('pick', dict(shape='single', wood=False, bands=0, gem=False), 'metal', 'Pick'))),
    'Twinlight': dict(words=(['Twinlight', 'Mirrorbound', 'Even-Hand'], ['Duelist', 'Arbiter', 'Herald']), rar=(1, 3),
        colours=dict(main='#f0eee8', second='#141414', trim='#141414', glow='#ffffff'), patterns=['two-tone'], motif='diamond', finish=(0.0, 0.05),
        pieces=dict(head=('softcap', dict(extras=['pin']), 'fine cloth', 'Cap'), back=('cape', dict(length=0.66, hem='pointed', edge_trim=True, emblem='diamond', mantle=False, fur_collar=False), 'fine cloth', 'Cape'),
                    neck=('pendant', dict(shape='disc'), 'metal', 'Disc'), body=('tabard', dict(split_sides=False, hem_trim=True, emblem=True, belt=True, sash=False), 'fine cloth', 'Coat'),
                    waist=('belt', dict(buckle='square', extras=[]), 'leather', 'Belt'), hands=('bracers', dict(glow_line=False, spikes=False, plate=False), 'fine cloth', 'Cuffs'),
                    feet=('cuffs', dict(kind='fold'), 'fine cloth', 'Cuffs'), tool=('pick', dict(shape='classic', wood=False, bands=2, gem=False), 'metal', 'Pick'))),
    'Stormcaller': dict(words=(['Stormcaller', 'Thunderveil', 'Skyfire'], ['Battlemage', 'Tempest', 'Stormlord']), rar=(2, 4),
        colours=dict(main='#c4ccd6', second='#2e4470', trim='#e0c040', glow='#a0e0ff'), patterns=['zigzag', 'solid'], motif='star', finish=(0.0, 0.15),
        pieces=dict(head=('helm', dict(extras=['wings', 'crest']), 'metal', 'Stormhelm'), back=('cape', dict(length=0.8, hem='pointed', edge_trim=True, emblem='star', mantle=True, fur_collar=False), 'fine cloth', 'Mantle'),
                    neck=('pendant', dict(shape='sunburst'), 'metal', 'Sigil'), body=('tabard', dict(split_sides=True, hem_trim=True, emblem=True, belt=True, sash=False), 'fine cloth', 'Robe'),
                    waist=('belt', dict(buckle='star', extras=['charm']), 'leather', 'Girdle'), hands=('bracers', dict(glow_line=True, spikes=False, plate=True), 'metal', 'Vambraces'),
                    feet=('cuffs', dict(kind='greave'), 'metal', 'Greaves'), tool=('pick', dict(shape='crystal', wood=False, bands=2, gem=True), 'crystal', 'Boltpick'))),
    'Magmaheart': dict(words=(['Magmaheart', 'Moltencore', 'Emberdeep'], ['Colossus', 'Forgeborn', 'Golem']), rar=(3, 4),
        colours=dict(main='#2a2420', second='#4a3a30', trim='#3a3028', glow='#ff7a20'), patterns=['cracks'], motif='circle', finish=(0.0, 0.3),
        pieces=dict(head=('helm', dict(extras=['visor', 'horns:up']), 'metal', 'Magmahelm'), back=('cape', dict(length=0.66, hem='ragged', edge_trim=False, emblem='circle', mantle=True, fur_collar=False), 'cloth', 'Ashcloak'),
                    neck=('pendant', dict(shape='cluster'), 'metal', 'Core'), body=('vest', dict(scales=True, open=False, extras=['pauldrons']), 'metal', 'Rockplate'),
                    waist=('belt', dict(buckle='round', extras=['lantern']), 'leather', 'Belt'), hands=('bracers', dict(glow_line=True, spikes=True, plate=False), 'metal', 'Gauntlets'),
                    feet=('cuffs', dict(kind='greave'), 'metal', 'Greaves'), tool=('pick', dict(shape='crystal', wood=False, bands=2, gem=True), 'crystal', 'Magma Pick'))),
    "Gemcutter's Regalia": dict(words=(['Gemcutter\'s', 'Facetbright', 'Jewelvein'], ['Regalia', 'Lapidary', 'Treasure']), rar=(2, 4),
        colours=dict(main='#2e2a3a', second='#30b060', trim='#d8dce0', glow='#ff60a0', gem='#4a78e0'), patterns=['diamond', 'solid'], motif='diamond', finish=(0.0, 0.1),
        pieces=dict(head=('crown', dict(points='points', extras=['gems', 'gem']), 'metal', 'Diadem'), back=('cape', dict(length=0.8, hem='straight', edge_trim=True, emblem='diamond', mantle=False, fur_collar=False), 'fine cloth', 'Cape'),
                    neck=('pendant', dict(shape='cluster'), 'metal', 'Gemstring'), body=('vest', dict(scales=False, open=False, extras=['gemstud', 'buttons']), 'fine cloth', 'Vest'),
                    waist=('belt', dict(buckle='star', extras=['charm', 'charm', 'pouch']), 'leather', 'Gem Belt'), hands=('bracers', dict(glow_line=False, spikes=False, plate=True), 'metal', 'Bracers'),
                    feet=('cuffs', dict(kind='fold'), 'fine cloth', 'Cuffs'), tool=('pick', dict(shape='classic', wood=False, bands=3, gem=True), 'metal', 'Gemcutter Pick'))),
    'Sky Corsair': dict(words=(['Skycorsair', 'Galewing', 'Cloudcutter'], ['Corsair', 'Captain', 'Buccaneer']), rar=(1, 3),
        colours=dict(main='#7a2a26', second='#1e1e24', trim='#c8a030', glow='#ffd36b'), patterns=['solid', 'trimmed'], motif='star', finish=(0.1, 0.4),
        pieces=dict(head=('brimmed', dict(style='wide', two_brim=False, extras=['feather', 'pin']), 'fine cloth', 'Plumed Hat'), back=('cape', dict(length=0.66, hem='split', edge_trim=True, emblem=None, mantle=False, fur_collar=False), 'fine cloth', 'Longcoat Tails'),
                    neck=('pendant', dict(shape='disc'), 'metal', 'Doubloon'), body=('tabard', dict(split_sides=True, hem_trim=True, emblem=False, belt=True, sash=True), 'fine cloth', 'Longcoat'),
                    waist=('belt', dict(buckle='square', extras=['pouch', 'charm']), 'leather', 'Baldric'), hands=('bracers', dict(glow_line=False, spikes=False, plate=False), 'leather', 'Gloves'),
                    feet=('cuffs', dict(kind='fold'), 'leather', 'Boot Cuffs'), tool=('pick', dict(shape='crescent', wood=True, bands=2, gem=False), 'metal', 'Hookpick'))),
}
RARE_NAMES = [r[0] for r in IG.RARITIES]


def roll_set(seed, theme=None, parts=True):
    rnd = random.Random(seed)
    tname = theme or rnd.choice(list(THEMES))
    T = THEMES[tname]
    rk = rnd.randint(*T['rar'])
    rarity = RARE_NAMES[rk]
    adj = rnd.choice(T['words'][0]); title = rnd.choice(T['words'][1])
    set_name = '%s %s' % (adj, title)
    colours = {k: '#%02x%02x%02x' % tuple(int(255 * c) for c in IG.jitter(IG.hexc(v), rnd, 0.03)) for k, v in T['colours'].items()}
    inverted = tname == 'Twinlight' and rnd.random() < 0.25
    if inverted:
        colours['main'], colours['second'] = colours['second'], colours['main']
        colours['trim'] = '#f0eee8'
        set_name = 'Inverted ' + set_name
    pattern = rnd.choice(T['patterns'])
    finish = round(rnd.uniform(*T['finish']), 3)
    serial = rnd.randint(1, 400)
    pieces = []
    for slot in SLOTS:
        fam, X, mat, noun = T['pieces'][slot]
        rec = IG.roll(rnd.randint(1, 10 ** 9), family=fam, rarity=rarity)
        x = dict(rec['x']); x.update(X)
        x.setdefault('extras', [])
        rec.update({'x': x, 'material': mat, 'pattern': pattern, 'finish': finish, 'colours': colours, 'serial': serial,
                    'name': '%s %s' % (set_name, noun), 'set': set_name, 'theme': tname, 'slot': IG.FAMILIES[fam][0],
                    'attrs': [], 'hides_hair': fam in IG.HIDES_HAIR})
        if parts:
            rec['parts'] = {'m': IG.build(rec, 'm'), 'f': IG.build(rec, 'f')}
        pieces.append(rec)
    return {'seed': seed, 'theme': tname, 'name': 'The %s Set' % set_name, 'rarity': rarity, 'colours': colours, 'pattern': pattern, 'finish': finish,
            'serial': serial, 'glow': colours['glow'], 'title': set_name, 'pieces': pieces}


if __name__ == '__main__':
    out = sys.argv[1]
    rnd = random.Random(int(sys.argv[2]))
    sets = [roll_set(rnd.randint(1, 10 ** 9), theme=t) for t in THEMES]
    json.dump(sets, open(out, 'w'))
    for s in sets:
        print(s['rarity'], '|', s['name'], '|', s['pattern'], s['finish'])
