#!/usr/bin/env python3
"""Deterministic end-to-end artifact integrity checks, not physical validation."""
import json
import re
import subprocess
import sys
from pathlib import Path

root = Path(sys.argv[1])
state = json.loads((root/'project.json').read_text())
spec = json.loads((root/'spec.json').read_text())
errors = []
for key, artifact in state['artifacts'].items():
    if artifact['status'] != 'complete': errors.append(f'{key}: {artifact["status"]}')
    for name in artifact.get('files', []):
        file = root / name
        if not file.is_file() or file.stat().st_size == 0: errors.append(f'{key}: missing {name}')
for board in spec['boards']:
    dest = root/'electrical'/board['id']
    report = (dest/'drc.txt').read_text()
    for code in ('tracks_crossing','shorting_items','unconnected_items','clearance','hole_clearance'):
        if '['+code+']' in report: errors.append(f'{board["id"]}: DRC {code}')
    netlist = (dest/'netlist.net').read_text()
    for net, pads in board['nets'].items():
        if not all(f'(ref "{pad.split(".")[0]}") (pin "{pad.split(".")[1]}")' in netlist for pad in pads):
            errors.append(f'{board["id"]}: schematic net {net} has missing endpoints')
    manufacturing = dest/'manufacturing'
    if not all((manufacturing/('board-'+layer)).is_file() for layer in ('F_Cu.gtl','B_Cu.gbl','Edge_Cuts.gm1')) or not list(manufacturing.glob('*.drl')):
        errors.append(f'{board["id"]}: missing copper, outline Gerber or drill')
for fw in spec['firmware']:
    extension = '.hex' if fw['fqbn'].startswith('arduino:avr:') else '.bin'
    binary=root/'firmware'/fw['id']/'build'/(fw['id']+'.ino'+extension)
    if not binary.is_file() or binary.stat().st_size < 10000:
        errors.append(f'{fw["id"]}: firmware binary missing or implausibly small')
for enclosure in spec['enclosures']:
    for part in ('base','lid'):
        stl=root/'mechanical'/enclosure['id']/'exports'/(part+'.stl')
        if not stl.is_file() or stl.stat().st_size < 1000:
            errors.append(f'{enclosure["id"]}: {part} STL missing or empty')
for video in spec['videos']:
    file = root/'visualization'/video['id']/(video['id']+'.mp4')
    if file.exists():
        result = subprocess.run(['ffprobe','-v','error','-show_entries','format=duration','-of','default=nw=1',str(file)],capture_output=True,text=True)
        if result.returncode or not re.search(r'duration=\d',result.stdout): errors.append(f'{video["id"]}: invalid video')
print('PASS' if not errors else '\n'.join(errors))
sys.exit(bool(errors))
