"""Build the standalone editable Lighthouse Island place with the native Roblox XML exporter."""
from itertools import count
from pathlib import Path
import sys
from xml.etree import ElementTree as ET

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
sys.path.insert(0, str(REPO / 'earth2025/terrain/scripts'))
from roblox_xml import frame, item, vector

OUTPUT = REPO / 'public/experiments/lighthouse/lighthouse-island.rbxlx'
VERTICAL_CYLINDER = (0, -1, 0, 1, 0, 0, 0, 0, 1)


def build():
    place = ET.Element('roblox', version='4')
    ids = count()

    def instance(parent, cls, name):
        return item(parent, cls, 'RBX' + str(next(ids)), name)

    def prop(props, tag, name, value):
        ET.SubElement(props, tag, name=name).text = str(value)

    def part(parent, name, location, size, tint, material=272, *, cylinder=False,
             collide=True, cls='Part'):
        p, props = instance(parent, cls, name)
        prop(props, 'bool', 'Anchored', 'true')
        prop(props, 'bool', 'CanCollide', str(collide).lower())
        prop(props, 'bool', 'CanTouch', str(collide).lower())
        prop(props, 'Color3uint8', 'Color3uint8', (255 << 24) | int(tint, 16))
        prop(props, 'token', 'Material', material)
        if cylinder:
            prop(props, 'token', 'shape', 2)
            vector(props, 'size', (size[1], size[0], size[2]))
            frame(props, location, VERTICAL_CYLINDER)
        else:
            vector(props, 'size', size)
            frame(props, location)
        return p, props

    def sign(p, text):
        gui, props = instance(p, 'BillboardGui', 'Trail sign')
        prop(props, 'float', 'MaxDistance', 65)
        prop(props, 'bool', 'AlwaysOnTop', 'true')
        vector(props, 'StudsOffset', (0, 3, 0))
        size = ET.SubElement(props, 'UDim2', name='Size')
        for k, v in zip(('XS', 'XO', 'YS', 'YO'), (0, 95, 0, 25)):
            ET.SubElement(size, k).text = str(v)
        _, label = instance(gui, 'TextLabel', 'Caption')
        size = ET.SubElement(label, 'UDim2', name='Size')
        for k, v in zip(('XS', 'XO', 'YS', 'YO'), (1, 0, 1, 0)):
            ET.SubElement(size, k).text = str(v)
        prop(label, 'string', 'Text', text)
        prop(label, 'float', 'TextSize', 17)
        prop(label, 'float', 'BackgroundTransparency', 0.18)
        for name, rgb in [('BackgroundColor3', (.06, .17, .2)), ('TextColor3', (1, .95, .76))]:
            node = ET.SubElement(label, 'Color3', name=name)
            for k, v in zip('RGB', rgb):
                ET.SubElement(node, k).text = str(v)

    ws, _ = instance(place, 'Workspace', 'Workspace')
    island, _ = instance(ws, 'Model', 'Island')
    part(island, 'Sea', (0, -9, 0), (600, 1, 600), '508e9e', collide=False)
    for name, y, size, color, material in [
        ('Rock shelf', -4, (115, 9, 102), '8b8072', 896),
        ('Sand shore', -1.6, (110, 4, 98), 'e3c88a', 1296),
        ('Meadow', 0.45, (98, 1.1, 88), '8aa66e', 1280),
    ]:
        part(island, name, (0, y, 0), size, color, material, cylinder=True)
    part(island, 'Blueprint lookout table', (0, 2.05, 0), (20, 2.1, 20), 'bc9c72', 528)
    tower, _ = instance(island, 'Model', 'Lighthouse')
    for name, y, width, height, color, material in [
        ('Plinth', 2.5, 13, 3, 'b1a491', 816), ('Tower', 9, 9, 12, 'f5ecd4', 816),
        ('Red band', 18, 8, 6, 'ad483d', 816), ('Tower crown', 23.5, 7, 5, 'f5ecd4', 816),
        ('Gallery', 26.4, 10, .8, '35464c', 272), ('Lantern', 28.5, 5.4, 3.5, 'ffdb7c', 288),
        ('Roof', 31, 8, 1.8, 'ad483d', 272), ('Vent', 32.5, 2, 1.6, '3b4a4b', 272),
    ]:
        part(tower, name, (15, y, 10), (width, height, width), color, material, cylinder=True)
    for x, z in [(-18,10), (-11,17), (-8,-17), (17,-10), (32,14), (-34,-7)]:
        part(island, 'Pine trunk', (x, 3, z), (1.2, 4, 1.2), '75563b', 512)
        for y, w in [(5, 5), (7.4, 3.8), (9.1, 2.2)]:
            part(island, 'Pine', (x,y,z), (w, 2.5, w), '416f58', 1280, cylinder=True)

    course, _ = instance(ws, 'Model', 'Lighthouse Course')
    positions = [(-27, 24), (-36, 5), (-26, -23), (-5, -32), (22, -24), (35, -1), (19, 20)]
    for i, (x, z) in enumerate(positions):
        name = 'Start' if i == 0 else 'Finish' if i == 6 else 'Checkpoint' + str(i)
        p, props = part(course, name, (x, 1.35, z), (7, .7, 7), 'e9bc57' if 0 < i < 6 else 'f0e2b9',
                        272, cls='SpawnLocation' if i == 0 else 'Part')
        if i == 0:
            prop(props, 'bool', 'Neutral', 'true')
            prop(props, 'int', 'Duration', 0)
        sign(p, name if i in (0,6) else f'{i} / 5')
        if i:
            px, pz = positions[i - 1]
            for j in (1, 2, 3):
                part(course, 'Trail marker', (px + (x-px)*j/4, 1.03, pz + (z-pz)*j/4),
                     (1.2, .06, 1.2), 'e8ce93', 1296, cylinder=True, collide=False)
    reset, _ = part(course, 'Restart', (32, 1.35, 18), (6, .7, 6), '68acb2')
    sign(reset, 'Restart')

    rs, _ = instance(place, 'ReplicatedStorage', 'ReplicatedStorage')
    instance(rs, 'RemoteEvent', 'RestartCourse')
    _, data = instance(rs, 'StringValue', 'WorldBlueprint')
    prop(data, 'string', 'Value', 'null')
    ss, _ = instance(place, 'ServerScriptService', 'ServerScriptService')
    starter, _ = instance(place, 'StarterPlayer', 'StarterPlayer')
    clients, _ = instance(starter, 'StarterPlayerScripts', 'StarterPlayerScripts')
    for source, parent, cls, name in [
        ('RaceRules.lua', ss, 'ModuleScript', 'RaceRules'),
        ('Course.server.lua', ss, 'Script', 'Course'),
        ('BlueprintScenery.server.lua', ss, 'Script', 'BlueprintScenery'),
        ('RaceHud.client.lua', clients, 'LocalScript', 'RaceHud')
    ]:
        _, props = instance(parent, cls, name)
        prop(props, 'ProtectedString', 'Source', (HERE / source).read_text(encoding='utf-8'))
    return ET.tostring(place, encoding='utf-8')


if __name__ == '__main__':
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    OUTPUT.write_bytes(build())
