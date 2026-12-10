"""Common Roblox XML v4 instance and part properties for the native place exporters."""
from xml.etree import ElementTree as ET


def item(parent, clas, ref, name):
    node = ET.SubElement(parent, 'Item', {'class': clas, 'referent': ref})
    props = ET.SubElement(node, 'Properties')
    ET.SubElement(props, 'string', name='Name').text = name
    return node, props


def vector(props, name, xyz):
    node = ET.SubElement(props, 'Vector3', name=name)
    for axis, value in zip('XYZ', xyz):
        ET.SubElement(node, axis).text = str(value)


def frame(props, xyz, rotation=(1, 0, 0, 0, 1, 0, 0, 0, 1)):
    node = ET.SubElement(props, 'CoordinateFrame', name='CFrame')
    for axis, value in zip(('X', 'Y', 'Z', 'R00', 'R01', 'R02', 'R10', 'R11', 'R12', 'R20', 'R21', 'R22'), (*xyz, *rotation)):
        ET.SubElement(node, axis).text = str(value)
