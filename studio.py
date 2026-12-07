#!/usr/bin/env python3
"""Small, resumable artifact runner. No model API or provider dependency."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
WORK = ROOT / 'workspaces'


def run(args, log, cwd=None, env=None):
    log.parent.mkdir(parents=True, exist_ok=True)
    with log.open('a') as out:
        out.write('$ ' + ' '.join(map(str, args)) + '\n')
        out.flush()
        result = subprocess.run(list(map(str, args)), cwd=cwd, env=env, stdout=out, stderr=subprocess.STDOUT)
    if result.returncode:
        raise RuntimeError(f'{args[0]} exited {result.returncode}; see {log}')


def signature(*values):
    return hashlib.sha256(json.dumps(values, sort_keys=True).encode()).hexdigest()


def build(specfile, quality):
    spec = json.loads(Path(specfile).read_text())
    slug = spec['id']
    if not slug.replace('-', '').replace('_', '').isalnum() or slug.startswith('.'):
        raise ValueError('Unsafe project id')
    root = WORK / slug
    root.mkdir(parents=True, exist_ok=True)
    manifest = root / 'project.json'
    state = json.loads(manifest.read_text()) if manifest.exists() else {'id': slug, 'artifacts': {}, 'stages': {}}
    log = root / 'logs' / 'build.log'
    (root / 'spec.json').write_text(json.dumps(spec, indent=2) + '\n')
    interfaces = root / 'shared' / 'interfaces.json'

    def stage(key, inputs, outputs, action, kind, discipline, dependencies=()):
        digest = signature(inputs, quality if kind == 'video' else None)
        if state['stages'].get(key) == digest and all(p.exists() and p.stat().st_size for p in outputs):
            state['artifacts'][key]['path'] = str(outputs[0].relative_to(root))
            state['artifacts'][key]['files'] = [str(x.relative_to(root)) for x in outputs]
            manifest.write_text(json.dumps(state, indent=2) + '\n')
            print('cached', key)
            return
        try:
            action()
            missing = [str(p) for p in outputs if not p.exists() or not p.stat().st_size]
            if missing:
                raise RuntimeError('Missing/empty outputs: ' + ', '.join(missing))
            state['stages'][key] = digest
            state['artifacts'][key] = {'id': key, 'type': kind, 'name': key.split(':')[-1],
                                       'path': str(outputs[0].relative_to(root)), 'files': [str(x.relative_to(root)) for x in outputs],
                                       'owner': discipline, 'dependencies': list(dependencies), 'status': 'complete'}
            print('built', key)
        except Exception as exc:
            state['stages'].pop(key, None)
            state['artifacts'][key] = {'id': key, 'type': kind, 'name': key.split(':')[-1],
                                       'owner': discipline, 'dependencies': list(dependencies), 'status': 'failed', 'error': str(exc)}
            print('FAILED', key, exc, file=sys.stderr)
        finally:
            manifest.write_text(json.dumps(state, indent=2) + '\n')

    for board in spec.get('boards', []):
        name = board['id']
        dest = root / 'electrical' / name
        sch, pcb = dest / 'schematic.kicad_sch', dest / 'board.kicad_pcb'
        def electrical(board=board, dest=dest, sch=sch, pcb=pcb):
            dest.mkdir(parents=True, exist_ok=True)
            (dest / 'design.json').write_text(json.dumps(board, indent=2))
            run(['/usr/bin/python3', ROOT / 'tools' / 'electrical.py', dest / 'design.json', dest], log)
            run(['kicad-cli', 'sch', 'export', 'netlist', '-o', dest / 'netlist.net', sch], log)
            manufacturing = dest / 'manufacturing'
            manufacturing.mkdir(exist_ok=True)
            run(['kicad-cli', 'pcb', 'export', 'gerbers', '-o', str(manufacturing) + '/', pcb], log)
            run(['kicad-cli', 'pcb', 'export', 'drill', '-o', str(manufacturing) + '/', pcb], log)
            run(['kicad-cli', 'pcb', 'export', 'step', '--subst-models', '-o', dest / 'board.step', pcb], log)
            run(['kicad-cli', 'pcb', 'export', 'glb', '--include-tracks', '--include-pads', '--include-soldermask',
                 '--subst-models', '-o', dest / 'board.glb', pcb], log)
            # DRC is informative; retain errors rather than claiming they passed.
            with log.open('a') as output:
                subprocess.run(['kicad-cli', 'pcb', 'drc', '-o', str(dest / 'drc.txt'), str(pcb)], stdout=output, stderr=subprocess.STDOUT)
            report = (dest / 'drc.txt').read_text()
            severe = ('[tracks_crossing]', '[shorting_items]', '[unconnected_items]', '[clearance]', '[hole_clearance]')
            if any(error in report for error in severe):
                raise RuntimeError(f'PCB DRC found shorts, clearance or unrouted connections: {dest / "drc.txt"}')
        stage('pcb:' + name, [board, hashlib.sha256((ROOT / 'tools/electrical.py').read_bytes()).hexdigest()],
              [sch, pcb, dest / 'bom.csv', dest / 'board.step', dest / 'board.glb', dest / 'netlist.net'], electrical, 'pcb', 'electrical')

    interfaces.parent.mkdir(parents=True, exist_ok=True)
    interface_data = json.loads(interfaces.read_text()) if interfaces.exists() else {}
    interface_data['boards'] = {b['id']: {'size_mm': b['size'], 'mounting_holes_mm': b.get('holes', []),
                                        'pins': b.get('pins', {}), 'nets': b['nets']} for b in spec.get('boards', [])}
    interfaces.write_text(json.dumps(interface_data, indent=2) + '\n')

    for fw in spec.get('firmware', []):
        name = fw['id']
        dest = root / 'firmware' / name
        target = dest / name / (name + '.ino')
        # AVR toolchains produce Intel HEX, whereas ESP32 produces a binary.
        extension = '.hex' if fw['fqbn'].startswith('arduino:avr:') else '.bin'
        def firmware(fw=fw, target=target, dest=dest):
            target.parent.mkdir(parents=True, exist_ok=True)
            source = (Path(specfile).resolve().parent / fw['source']).read_text()
            target.write_text(source)
            run(['arduino-cli', 'compile', '--fqbn', fw['fqbn'], '--output-dir', dest / 'build', target.parent], dest / 'compile.log')
        stage('firmware:' + name, [fw, (Path(specfile).resolve().parent / fw['source']).read_text(),
                                       next(board for board in spec['boards'] if board['id'] == fw['board']).get('pins', {})],
               [target, dest / 'build' / (name + '.ino' + extension)], firmware, 'firmware', 'firmware', ['pcb:' + fw['board']])

    for enclosure in spec.get('enclosures', []):
        name = enclosure['id']
        dest = root / 'mechanical' / name
        src = dest / 'source' / 'enclosure.scad'
        base, lid = dest / 'exports' / 'base.stl', dest / 'exports' / 'lid.stl'
        additional_parts = enclosure.get('additional_parts', [])
        if any(not part.replace('_', '').isalnum() for part in additional_parts):
            raise ValueError('Unsafe enclosure part name')
        mesh_parts = [('base', base), ('lid', lid)] + [(part, dest / 'exports' / (part + '.stl')) for part in additional_parts]
        board = next(b for b in spec['boards'] if b['id'] == enclosure['board'])
        def mechanical(board=board, enclosure=enclosure, src=src, base=base, lid=lid, mesh_parts=mesh_parts):
            src.parent.mkdir(parents=True, exist_ok=True)
            base.parent.mkdir(parents=True, exist_ok=True)
            run([sys.executable, ROOT / 'tools' / 'mechanical.py', json.dumps(board), json.dumps(enclosure), src], log)
            for part, output in mesh_parts:
                run(['openscad', '-o', output, '-D', f'part="{part}"', src], log)
        stage('enclosure:' + name, [board['size'], board.get('holes'), enclosure,
                                     interface_data.get('mechanical', {}),
                                     hashlib.sha256((ROOT / 'tools/mechanical.py').read_bytes()).hexdigest()], [src, *[output for _, output in mesh_parts]], mechanical,
              'mechanical', 'mechanical', ['pcb:' + enclosure['board']])

    for video in spec.get('videos', []):
        name = video['id']
        dest = root / 'visualization' / name
        script, scene, mp4 = dest / 'scene.py', dest / 'scene.blend', dest / (name + '.mp4')
        deps = ['enclosure:' + x for x in video['enclosures']]
        deps += ['pcb:' + next(e['board'] for e in spec['enclosures'] if e['id'] == x) for x in video['enclosures']]
        def visualize(video=video, dest=dest, script=script, scene=scene, mp4=mp4):
            dest.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT / 'tools' / 'visualize.py', script)
            video_data = dict(video)
            video_data['assembly'] = []
            for enclosure_id in video['enclosures']:
                enclosure_spec = next(e for e in spec['enclosures'] if e['id'] == enclosure_id)
                board_spec = next(b for b in spec['boards'] if b['id'] == enclosure_spec['board'])
                video_data['assembly'].append({'enclosure': enclosure_spec, 'board': board_spec})
            run(['blender', '-b', '-t', '2', '--python-exit-code', '1', '--python', script, '--', root, json.dumps(video_data), quality, dest], dest / 'render.log')
            run(['ffmpeg', '-y', '-framerate', str(12 if quality == 'preview' else 24), '-i', dest / 'frames' / '%04d.png',
                 '-c:v', 'libx264', '-pix_fmt', 'yuv420p', '-crf', '22', mp4], dest / 'render.log')
            run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'default=nw=1', mp4], dest / 'render.log')
        extra_assets = [root / 'mechanical' / enclosure_id / relative
                        for enclosure_id in video['enclosures']
                        for relative in ('interface.json', 'exports/diffuser.stl')]
        stage('video:' + name, [video, hashlib.sha256((ROOT / 'tools/visualize.py').read_bytes()).hexdigest(),
                                  *[hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None for p in extra_assets],
                                  *(state['stages'].get(x) for x in deps)], [mp4, scene, script], visualize,
              'video', 'visualization', deps)
    (root / 'README.md').write_text('# ' + spec.get('name', slug) + '\n\nDigital prototype only; no physical build or hardware testing performed.\n\n' +
                                    '## Limitations\n' + ''.join('- ' + x + '\n' for x in spec.get('limitations', [])) + '\n## Artifacts\n' +
                                    '\n'.join(f"- {k}: {v.get('status')} — {v.get('path', v.get('error'))}" for k, v in state['artifacts'].items()) + '\n')
    return not any(v['status'] == 'failed' for v in state['artifacts'].values())


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('doctor')
    b = sub.add_parser('build'); b.add_argument('spec'); b.add_argument('--quality', choices=['preview', 'standard'], default='preview')
    s = sub.add_parser('status'); s.add_argument('slug')
    args = parser.parse_args()
    if args.command == 'doctor':
        for tool in ('/usr/bin/python3', 'kicad-cli', 'arduino-cli', 'openscad', 'blender', 'ffmpeg', 'ffprobe'):
            print(tool, shutil.which(tool) or 'MISSING')
        result = subprocess.run(['/usr/bin/python3', '-c', 'import pcbnew'], capture_output=True)
        print('pcbnew', 'OK' if result.returncode == 0 else 'MISSING')
    elif args.command == 'status':
        project = WORK / args.slug
        state = json.loads((project / 'project.json').read_text())
        for key, item in state['artifacts'].items():
            missing = [name for name in item.get('files', []) if not (project / name).is_file() or not (project / name).stat().st_size]
            label = 'MISSING: ' + ', '.join(missing) if missing else item['status']
            print(key, label, item.get('error',''))
            if item['type'] == 'video' and not missing and item['status'] == 'complete':
                media = next((project / path for path in item['files'] if path.endswith('.mp4')), None)
                if media:
                    result = subprocess.run(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'default=nw=1', str(media)], capture_output=True, text=True)
                    print('  media:', result.stdout.strip() if result.returncode == 0 else 'INVALID')
    elif not build(args.spec, args.quality):
        sys.exit(1)


if __name__ == '__main__':
    main()
