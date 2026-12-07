"""Execute inside Blender, import real STL, save editable scene and render frames."""
import bpy
import json
import math
import sys
from pathlib import Path
from mathutils import Vector

def import_engineering_glb(path):
    """Read actual uncompressed GLB triangle geometry without NumPy/add-ons.

    KiCad emits embedded buffers, indexed triangles and PBR material factors.
    Unsupported compression/sparse accessors fail explicitly, never use proxies.
    Node hierarchy and glTF column-major matrix/TRS transforms are retained.
    """
    import struct
    from mathutils import Matrix, Quaternion
    raw=Path(path).read_bytes()
    magic,version,length=struct.unpack_from('<4sII',raw)
    if magic!=b'glTF' or version!=2 or length!=len(raw):
        raise ValueError('Expected complete GLB version 2')
    doc=None; binary=None; offset=12
    while offset<len(raw):
        size,kind=struct.unpack_from('<II',raw,offset); offset+=8
        chunk=raw[offset:offset+size]; offset+=size
        if kind==0x4e4f534a: doc=json.loads(chunk)
        elif kind==0x004e4942: binary=chunk
    if doc is None or binary is None: raise ValueError('GLB JSON/BIN missing')
    if any(b.get('uri') for b in doc.get('buffers',[])):
        raise ValueError('Only embedded GLB buffers supported')
    def accessor(index):
        a=doc['accessors'][index]
        if 'sparse' in a: raise ValueError('Sparse GLB accessor unsupported')
        v=doc['bufferViews'][a['bufferView']]
        if v.get('buffer',0)!=0: raise ValueError('Multiple GLB buffers unsupported')
        fmt={5120:'b',5121:'B',5122:'h',5123:'H',5125:'I',5126:'f'}[a['componentType']]
        n={'SCALAR':1,'VEC2':2,'VEC3':3,'VEC4':4,'MAT4':16}[a['type']]
        decoder=struct.Struct('<'+fmt*n); stride=v.get('byteStride',decoder.size)
        start=v.get('byteOffset',0)+a.get('byteOffset',0)
        return [decoder.unpack_from(binary,start+i*stride) for i in range(a['count'])]
    materials=[]
    for i,source in enumerate(doc.get('materials',[])):
        pbr=source.get('pbrMetallicRoughness',{})
        m=bpy.data.materials.new('KiCad GLB | '+source.get('name',str(i))); m.use_nodes=True
        color=pbr.get('baseColorFactor',[1,1,1,1]); m.diffuse_color=color
        shader=m.node_tree.nodes['Principled BSDF']
        shader.inputs['Base Color'].default_value=color
        shader.inputs['Metallic'].default_value=pbr.get('metallicFactor',1)
        shader.inputs['Roughness'].default_value=pbr.get('roughnessFactor',1)
        m.use_backface_culling=not source.get('doubleSided',False)
        materials.append(m)
    meshes=[]
    for source in doc.get('meshes',[]):
        verts=[]; faces=[]; slots=[]; normals=[]
        for primitive in source['primitives']:
            if primitive.get('mode',4)!=4 or primitive.get('extensions'):
                raise ValueError('GLB requires uncompressed triangle primitives')
            pos=accessor(primitive['attributes']['POSITION']); base=len(verts); verts.extend(pos)
            normal_index=primitive['attributes'].get('NORMAL')
            normals.extend(accessor(normal_index) if normal_index is not None else [(0,0,1)]*len(pos))
            ids=[v[0] for v in accessor(primitive['indices'])] if 'indices' in primitive else list(range(len(pos)))
            if len(ids)%3: raise ValueError('Invalid GLB triangle indices')
            faces.extend(tuple(base+ids[k+j] for j in range(3)) for k in range(0,len(ids),3))
            slots.extend([primitive.get('material',0)]*(len(ids)//3))
        me=bpy.data.meshes.new('KiCad GLB | '+source.get('name','mesh'))
        me.from_pydata(verts,[],faces); me.update()
        for m in materials: me.materials.append(m)
        for polygon,slot in zip(me.polygons,slots): polygon.material_index=slot; polygon.use_smooth=True
        if normals and hasattr(me,'normals_split_custom_set_from_vertices'):
            me.normals_split_custom_set_from_vertices(normals)
        meshes.append(me)
    objects=[]
    for index,node in enumerate(doc.get('nodes',[])):
        ob=bpy.data.objects.new(node.get('name','GLB node %d'%index),meshes[node['mesh']] if 'mesh' in node else None)
        bpy.context.collection.objects.link(ob); objects.append(ob)
        if 'matrix' in node:
            values=node['matrix']; ob.matrix_local=Matrix(tuple(tuple(values[c*4+r] for c in range(4)) for r in range(4)))
        else:
            q=node.get('rotation',[0,0,0,1])
            ob.matrix_local=Matrix.LocRotScale(Vector(node.get('translation',[0,0,0])),Quaternion((q[3],q[0],q[1],q[2])),Vector(node.get('scale',[1,1,1])))
    for index,node in enumerate(doc.get('nodes',[])):
        for child in node.get('children',[]): objects[child].parent=objects[index]
    bpy.context.view_layer.update()
    print('Dependency-free actual GLB import:',len(meshes),'meshes,',sum(len(m.vertices) for m in meshes),'vertices,',sum(len(m.polygons) for m in meshes),'triangles')
    return objects

argv = sys.argv[sys.argv.index('--')+1:]
root, video, quality, dest = Path(argv[0]), json.loads(argv[1]), argv[2], Path(argv[3])

def shower_timer_scene():
    """Engineering-mesh product film, with a deliberately accelerated light study."""
    bpy.ops.object.select_all(action='SELECT')
    bpy.ops.object.delete(use_global=False)
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_EEVEE'
    sc.render.resolution_x, sc.render.resolution_y = 1920, 1080
    sc.render.resolution_percentage = 100
    sc.render.image_settings.file_format = 'PNG'
    sc.render.fps = 12 if quality == 'preview' else 24
    count = sc.render.fps * 6
    sc.frame_end = count
    sc.world.color = (.16, .19, .22)
    sc.view_settings.view_transform = 'AgX'
    sc.view_settings.exposure = -1.6
    if hasattr(sc, 'eevee') and hasattr(sc.eevee, 'taa_render_samples'):
        sc.eevee.taa_render_samples = 12
    def mat(name, rgb, rough=.4, metal=0, emission=0):
        m = bpy.data.materials.new(name); m.diffuse_color = (*rgb, 1); m.use_nodes = True
        p = m.node_tree.nodes.get('Principled BSDF')
        p.inputs['Base Color'].default_value = (*rgb, 1)
        p.inputs['Roughness'].default_value = rough
        p.inputs['Metallic'].default_value = metal
        p.inputs['Emission Color'].default_value = (*rgb, 1)
        p.inputs['Emission Strength'].default_value = emission
        return m
    petg = mat('Teal PETG | satin printed enclosure', (.018,.32,.30), .33)
    white = mat('Opal diffuser | translucent white PETG', (.72,.88,.86), .38)
    white.node_tree.nodes['Principled BSDF'].inputs['Subsurface Weight'].default_value = .12
    black = mat('Black electronics polymer', (.014,.024,.027))
    silver = mat('Tin plated contacts', (.52,.59,.63), .24, .8)
    pcbmat = mat('Cosmetic Nano blue soldermask', (.018,.12,.3))
    def box(name, xyz, size, material):
        bpy.ops.mesh.primitive_cube_add(size=1, location=xyz)
        ob=bpy.context.object; ob.name=name; ob.dimensions=size
        bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
        ob.data.materials.append(material)
        bevel=ob.modifiers.new('Soft product edges','BEVEL'); bevel.width=min(size)*.16; bevel.segments=2
        ob.modifiers.new('Weighted normals','WEIGHTED_NORMAL')
        return ob
    def imported_stl(path, name, material, z=0):
        bpy.ops.wm.stl_import(filepath=str(path))
        ob=bpy.context.object; ob.name=name; ob.scale=(.001,)*3; ob.location.z=z
        ob.data.materials.clear(); ob.data.materials.append(material)
        return ob
    item=video['assembly'][0]; enc=item['enclosure']; board=item['board']
    folder=root/'mechanical'/enc['id']; exports=folder/'exports'
    interface_file=folder/'interface.json'
    interface=json.loads(interface_file.read_text()) if interface_file.exists() else {}
    height=enc.get('height',26)*.001
    lid_z=float(interface.get('lid_assembly_z_mm',interface.get('lid_z_mm',height*1000)))*.001
    diffuser_top=float(interface.get('diffuser_top_z_mm',
                        lid_z*1000+float(interface.get('diffuser_local_top_z_mm',2.4))))*.001
    base=imported_stl(exports/'base.stl','Actual manufactured mesh | base',petg)
    lid=imported_stl(exports/'lid.stl','Actual manufactured mesh | flexure lid',petg,lid_z)
    # Local STL lid coordinates are shared with the OpenSCAD lid and diffuser.
    bpy.ops.object.empty_add(); cap=bpy.context.object; cap.name='Lid assembly | explosion control'
    lid.parent=cap
    diffuser_file=exports/'diffuser.stl'
    if diffuser_file.exists():
        diffuser=imported_stl(diffuser_file,'Actual manufactured mesh | diffuser',white,lid_z)
        diffuser.parent=cap
        if 'diffuser_top_z_mm' not in interface and 'diffuser_local_top_z_mm' not in interface:
            bpy.context.view_layer.update()
            diffuser_top=max((diffuser.matrix_world @ Vector(c)).z for c in diffuser.bound_box)
    # Import the actual KiCad export. Do not replace a failed import with a proxy.
    glb=root/'electrical'/board['id']/'board.glb'
    if not glb.exists():
        glb=root/'electronics'/board['id']/'board.glb'
    if not glb.exists():
        matches=list(root.glob('**/board.glb'))
        if len(matches)!=1: raise FileNotFoundError('Actual KiCad board.glb required')
        glb=matches[0]
    before=set(bpy.data.objects)
    try:
        import numpy  # Blender's bundled glTF importer requires this optional package.
    except ModuleNotFoundError:
        import_engineering_glb(glb)
    else:
        bpy.ops.import_scene.gltf(filepath=str(glb))
    imported=list(set(bpy.data.objects)-before)
    bpy.context.view_layer.update()
    mesh=[o for o in imported if o.type=='MESH']
    if not mesh: raise RuntimeError('KiCad GLB contained no mesh')
    # KiCad GLB may be Y-up. Rotate its complete hierarchy together to Z-up.
    points=[o.matrix_world @ Vector(c) for o in mesh for c in o.bound_box]
    lo=Vector(tuple(min(v[i] for v in points) for i in range(3)))
    hi=Vector(tuple(max(v[i] for v in points) for i in range(3)))
    bpy.ops.object.empty_add(); carrier=bpy.context.object; carrier.name='Actual KiCad GLB | carrier assembly'
    for ob in imported:
        if ob.parent not in imported:
            matrix=ob.matrix_world.copy(); ob.parent=carrier; ob.matrix_world=matrix
    # KiCad's raw GLB uses +Z for PCB +Y and -Y for component-side normal.
    if (hi-lo).y < (hi-lo).z: carrier.rotation_euler.x=-math.pi/2
    bpy.context.view_layer.update()
    points=[o.matrix_world @ Vector(c) for o in mesh for c in o.bound_box]
    lo=Vector(tuple(min(v[i] for v in points) for i in range(3)))
    hi=Vector(tuple(max(v[i] for v in points) for i in range(3)))
    scale=board['size'][0]*.001/(hi.x-lo.x)
    carrier.scale=(scale,)*3
    carrier.location=Vector((.004,.004,.007))-lo*scale
    # Small module models below are presentation aids, explicitly named cosmetic.
    # Circuit geometry, pads and traces remain from the imported engineering GLB.
    module=next((p for p in board['parts'] if p['ref']=='U1'),None)
    if module:
        px,py=module['at']; pads=module['pads']
        xs=[p['xy'][0] for p in pads]; ys=[p['xy'][1] for p in pads]
        nx=(px+4+(min(xs)+max(xs))/2)*.001; ny=(py+4+(min(ys)+max(ys))/2)*.001
        along_y=max(ys)-min(ys)>max(xs)-min(xs)
    else:
        nx,ny,along_y=.029,.027,False
    nano=box('Cosmetic Nano module (not fabrication geometry)',(nx,ny,.0165),(.018,.045,.0016) if along_y else (.045,.018,.0016),pcbmat)
    box('Cosmetic Nano ATmega328 package',(nx,ny,.0183),(.007,.007,.002),black)
    box('Cosmetic Nano USB shell',(nx if along_y else nx-.019,ny-.019 if along_y else ny,.0193),(.008,.008,.004),silver)
    if module:
        for pad in pads:
            box('Cosmetic Nano header contact',((px+4+pad['xy'][0])*.001,(py+4+pad['xy'][1])*.001,.011),(.00065,.00065,.006),silver)
    for ob in list(bpy.data.objects):
        if ob.name.startswith('Cosmetic Nano') or ob==nano:
            matrix=ob.matrix_world.copy(); ob.parent=carrier; ob.matrix_world=matrix
    # Lid-mounted strip: ten pixels at exactly 144 pixels/metre.
    strip_bottom=float(interface.get('led_strip_bottom_z_mm',lid_z*1000-3))*.001
    strip=box('144 LED/m flexible strip backing',(.054,.024,strip_bottom+.0003),(.0695,.012,.0006),white)
    strip.parent=cap
    for i in range(10):
        lightmat=mat('Pixel %02d | countdown concept'%(i+1),(.10,.92,.65),.28,emission=2)
        pixel=box('WS2812B pixel %02d'%(i+1),(.054+(i-4.5)/144,.024,strip_bottom+.0011),(.005,.005,.001),lightmat)
        pixel.parent=cap
        shader=lightmat.node_tree.nodes['Principled BSDF']
        # Discrete one-pixel-per-minute states, highest index first, then red alarm.
        # Final red pulses are compressed too; actual firmware flashes at 500 ms.
        events=[(1,'green'),(int(count*.60),'green'),(int(count*(.62+(9-i)*.025)),'off'),
                (int(count*.89),'red'),(int(count*.93),'off'),(int(count*.97),'red')]
        for frame,state in events:
            color={'green':(.008,.42,.055,1),'red':(1,.025,.002,1),'off':(.009,.018,.012,1)}[state]
            for key in ('Base Color','Emission Color'):
                shader.inputs[key].default_value=color
                shader.inputs[key].keyframe_insert(data_path='default_value',frame=frame)
            shader.inputs['Emission Strength'].default_value=0 if state=='off' else 2
            shader.inputs['Emission Strength'].keyframe_insert(data_path='default_value',frame=frame)
        # Constant interpolation is essential: LEDs switch rather than generically fade.
        action=lightmat.node_tree.animation_data.action
        for layer in action.layers:
            for action_strip in layer.strips:
                for bag in action_strip.channelbags:
                    for curve in bag.fcurves:
                        for keyframe in curve.keyframe_points: keyframe.interpolation='CONSTANT'
    if not diffuser_file.exists():
        raise FileNotFoundError('Actual diffuser.stl is required for shower_timer')
    # A luminous, opal face makes the individual light sections legible in the studio.
    # These are emissive appearance inserts, not substitutes for the imported diffuser.
    for i in range(10):
        lm=bpy.data.materials['Pixel %02d | countdown concept'%(i+1)]
        face=box('Cosmetic optical glow %02d'%(i+1),(.054+(i-4.5)/144,.024,diffuser_top+.0001),(.0056,.009,.00015),lm)
        face.parent=cap
    if video.get('exploded'):
        for frame,z in ((1,0),(int(count*.17),0),(int(count*.36),.040),(int(count*.45),.040),(int(count*.60),0),(count,0)):
            cap.location.z=z; cap.keyframe_insert(data_path='location',frame=frame)
        # Board stays registered over the real case mounting points while lifted.
        original=carrier.location.copy()
        for frame,z in ((1,0),(int(count*.17),0),(int(count*.36),.012),(int(count*.45),.012),(int(count*.60),0),(count,0)):
            carrier.location=original+Vector((0,0,z)); carrier.keyframe_insert(data_path='location',frame=frame)
    stone=mat('Warm porcelain studio',(.29,.32,.32),.7)
    box('Seamless studio floor',(.05,.04,-.003),(2,2,.005),stone)
    for location,power,size,color in [((.02,-.10,.23),9,.20,(.72,.88,1)),((.22,.12,.20),12,.18,(1,.86,.66)),((-.13,.15,.12),8,.14,(.40,1,.88))]:
        bpy.ops.object.light_add(type='AREA',location=location); lamp=bpy.context.object
        lamp.data.energy=power*.55; lamp.data.shape='DISK'; lamp.data.size=size; lamp.data.color=color
        lamp.rotation_euler=(Vector((.054,.039,.02))-lamp.location).to_track_quat('-Z','Y').to_euler()
    bpy.ops.object.camera_add(); camera=bpy.context.object; sc.camera=camera
    camera.data.type='ORTHO'; camera.data.lens=48; camera.data.shift_x=-.15
    camera.data.clip_start=.001
    ink=mat('Studio typography | deep teal ink',(.012,.035,.032),emission=1)
    # Unlit type avoids studio hotspots and stays dark against the porcelain set.
    ink.node_tree.nodes.clear()
    output=ink.node_tree.nodes.new('ShaderNodeOutputMaterial')
    ink_shader=ink.node_tree.nodes.new('ShaderNodeEmission')
    ink_shader.inputs['Color'].default_value=(.012,.035,.032,1)
    ink.node_tree.links.new(ink_shader.outputs[0],output.inputs['Surface'])
    def label(name,text,x,y,size):
        curve=bpy.data.curves.new(name,'FONT'); curve.body=text; curve.size=size
        curve.space_line=1.15; curve.extrude=0
        ob=bpy.data.objects.new(name,curve); sc.collection.objects.link(ob)
        ob.parent=camera; ob.location=(x,y,-.02); ob.data.materials.append(ink)
        return ob
    label('Product title','SHOWER\n10 MINUTES',-.152,.048,.007)
    label('Pixel subtitle','TEN PIXELS / ONE MINUTE EACH',-.152,.025,.0023)
    phase=label('Film phase','',-.152,-.034,.003)
    # Readable phase captions without covering the mesh; no sensor-test claim.
    phase.data.body='ENGINEERING PROTOTYPE'
    phase_variants=[(1,'ENGINEERING\nPROTOTYPE'),(int(count*.20),'EXPLODED\nASSEMBLY'),(int(count*.60),'ACCELERATED\nCOUNTDOWN CONCEPT'),(int(count*.89),'TIME COMPLETE\nRED FLASH CONCEPT')]
    # Text strings cannot be keyframed: use discrete object visibility instead.
    bpy.data.objects.remove(phase,do_unlink=True)
    for index,(start,text) in enumerate(phase_variants):
        ob=label('Phase %d'%index,text,-.152,-.034,.0035)
        stop=phase_variants[index+1][0] if index+1<len(phase_variants) else count+1
        for frame,hidden in ((1,start!=1),(start,False),(stop,True)):
            ob.hide_render=hidden; ob.keyframe_insert(data_path='hide_render',frame=frame)
    for frame,pos,target,scale in [(1,(.18,-.14,.20),(.054,.039,.015),.26),(int(count*.40),(.18,-.14,.15),(.054,.039,.041),.28),(int(count*.60),(.12,-.12,.23),(.054,.039,.016),.26),(count,(.08,-.10,.26),(.054,.039,.014),.25)]:
        camera.location=pos; camera.rotation_euler=(Vector(target)-camera.location).to_track_quat('-Z','Y').to_euler()
        camera.data.ortho_scale=scale
        camera.keyframe_insert(data_path='location',frame=frame); camera.keyframe_insert(data_path='rotation_euler',frame=frame)
        camera.data.keyframe_insert(data_path='ortho_scale',frame=frame)
    dest.mkdir(parents=True,exist_ok=True)
    sc.frame_set(1)
    bpy.ops.wm.save_as_mainfile(filepath=str(dest/'scene.blend'))
    sc.render.filepath=str(dest/'hero.png'); bpy.ops.render.render(write_still=True)
    frames_dir=dest/'frames'; frames_dir.mkdir(exist_ok=True)
    # Remove stale frames when changing quality so FFmpeg cannot append old footage.
    for old in frames_dir.glob('*.png'): old.unlink()
    for frame in range(1,count+1):
        sc.frame_set(frame); sc.render.filepath=str(frames_dir/f'{frame-1:04d}.png')
        bpy.ops.render.render(write_still=True)

if any(item['enclosure'].get('design',{}).get('style',item['enclosure'].get('design_style')) == 'shower_timer' for item in video.get('assembly',[])):
    shower_timer_scene()
    sys.exit(0)

frames=24 if quality=='preview' else 360
exploded_frame=frames//2
bpy.ops.object.select_all(action='SELECT'); bpy.ops.object.delete(use_global=False)
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE' if quality == 'preview' else 'CYCLES'
scene.cycles.samples = 40
if quality == 'preview':
    scene.eevee.taa_render_samples = 8
scene.render.resolution_x = 480 if quality == 'preview' else 1920
scene.render.resolution_y = 270 if quality == 'preview' else 1080
scene.render.resolution_percentage = 100
scene.render.image_settings.file_format = 'PNG'
scene.world.color = (.015,.018,.025)
scene.view_settings.view_transform = 'AgX'
scene.view_settings.exposure = -.7

def material(name, color, metallic=0, roughness=.3):
    m=bpy.data.materials.new(name); m.diffuse_color=(*color,1); m.use_nodes=True
    bs=m.node_tree.nodes.get('Principled BSDF'); bs.inputs['Base Color'].default_value=(*color,1)
    bs.inputs['Metallic'].default_value=metallic; bs.inputs['Roughness'].default_value=roughness
    return m

dark=material('Midnight anodized aluminium',(.025,.045,.07),.6)
teal=material('Ceramic blue control surface',(.04,.32,.38),.4)
gold=material('Copper traces',(.65,.32,.07),.8)
boardmat=material('Matte PCB soldermask',(.014,.12,.09),.1)
floor=material('Dark studio floor',(.025,.03,.045),.25)

def cube(name, loc, scale, mat):
    bpy.ops.mesh.primitive_cube_add(size=1, location=loc); ob=bpy.context.object; ob.name=name; ob.dimensions=scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    ob.data.materials.append(mat)
    bevel=ob.modifiers.new('Precision edge highlights','BEVEL'); bevel.width=min(scale)*.09; bevel.segments=3
    ob.modifiers.new('Weighted normals','WEIGHTED_NORMAL')
    return ob

products=[]
assembly = video.get('assembly', [])
for idx, item in enumerate(assembly):
    enclosure_spec=item['enclosure']; board=item['board']; name=enclosure_spec['id']
    offset=(idx-(len(video['enclosures'])-1)/2)*.12
    for part in ('base','lid'):
        file=root/'mechanical'/name/'exports'/f'{part}.stl'
        bpy.ops.wm.stl_import(filepath=str(file))
        obj=bpy.context.object; obj.name=name+' '+part
        # STL coordinates are mm. Blender scene uses metres.
        obj.scale=(.001,)*3; obj.location.x=offset
        obj.location.z=0 if part=='base' else (.002+enclosure_spec['height']*.001)
        obj.data.materials.append(dark if part=='base' else teal)
        if part=='lid' and video.get('exploded'):
            obj.keyframe_insert(data_path='location',frame=1)
            obj.location.z=.065; obj.keyframe_insert(data_path='location',frame=exploded_frame)
        products.append(obj)
    w,h=board['size']
    cube(name+' actual board outline',(offset+(w+8)*.0005,(h+8)*.0005,.009),(.001*w,.001*h,.0016),boardmat)
    for part in board['parts']:
        px,py=part['at']; cube(name+' '+part['ref'],(offset+(px+4)*.001,(py+4)*.001,.011),(.006,.007,.003),gold)
    # Reconstruct net connectivity from the same board design description.
    # Blender's bundled glTF importer requires optional NumPy on some distro
    # builds, so direct GLB import is best-effort; this deterministic fallback
    # keeps actual board dimensions, pads and net endpoints in the scene.
    board_net = {pad: net for net, pins in board['nets'].items() for pad in pins}
    endpoint_xy = {}
    for part in board['parts']:
        px,py=part['at']
        for pad in part['pads']:
            endpoint_xy[f"{part['ref']}.{pad['number']}"]=(offset+(px+4+pad['xy'][0])*.001,(py+4+pad['xy'][1])*.001)
    for net, endpoints in board['nets'].items():
        for a,b in zip(endpoints,endpoints[1:]):
            if a not in endpoint_xy or b not in endpoint_xy: continue
            ax,ay=endpoint_xy[a]; bx,by=endpoint_xy[b]
            dx,dy=bx-ax,by-ay
            length=math.hypot(dx,dy)
            if length < .001: continue
            bpy.ops.mesh.primitive_cylinder_add(vertices=8, radius=.00035, depth=length,
                location=((ax+bx)/2,(ay+by)/2,.010))
            trace=bpy.context.object; trace.name=f'{name} trace {net}'
            trace.rotation_euler[1]=math.atan2(dx,dy)
            trace.data.materials.append(gold)
    # Add small presentation-only actuator details using the dimensions declared
    # in the enclosure spec; these do not alter the editable mechanical source.
    style=enclosure_spec.get('design', {}).get('style')
    lid_top=.004+enclosure_spec['height']*.001
    center_x=offset+(w+8)*.0005
    if style == 'remote':
        diameter=enclosure_spec.get('design', {}).get('knob_diameter',12)*.001
        bpy.ops.mesh.primitive_cylinder_add(vertices=48, radius=diameter/2, depth=.005,
                                             location=(center_x,(h+8)*.0005,lid_top+.0025))
        knob=bpy.context.object; knob.name=name+' rotary control'; knob.data.materials.append(teal)
        bevel=knob.modifiers.new('Machined knob edge','BEVEL'); bevel.width=.0007; bevel.segments=3
        knob.modifiers.new('Knob normals','WEIGHTED_NORMAL')
        for frame,angle in ((1,0),(frames,math.tau*2)):
            knob.rotation_euler.z=angle; knob.keyframe_insert(data_path='rotation_euler',frame=frame)
        bpy.ops.mesh.primitive_torus_add(major_radius=diameter*.40, minor_radius=.00035,
                                         location=(center_x,(h+8)*.0005,lid_top+.0052))
        bpy.context.object.name=name+' illuminated dial ring'; bpy.context.object.data.materials.append(gold)
    elif style == 'hub':
        for led in range(12):
            x=center_x-.033+led*.006
            bpy.ops.mesh.primitive_uv_sphere_add(segments=12, ring_count=6, radius=.0017,
                                                  location=(x,(h+8)*.0005,lid_top+.001))
            pixel=bpy.context.object; pixel.name=name+f' status pixel {led+1}'
            pixel.data.materials.append(teal if led%3 else gold)

if not video.get('exploded'):
    signal=material('Wireless command light',(.02,.8,.8))
    bs=signal.node_tree.nodes.get('Principled BSDF')
    bs.inputs['Emission Color'].default_value=(.04,.9,.8,1)
    bs.inputs['Emission Strength'].default_value=2
    bpy.ops.mesh.primitive_torus_add(major_radius=.024,minor_radius=.0007,location=(0,.031,.046))
    link=bpy.context.object; link.name='Animated wireless remote command'; link.data.materials.append(signal)
    for frame,scale in ((1,.01),(12,1.0),(24,.01),(180,1),(360,.01)):
        link.scale=(scale,)*3; link.keyframe_insert(data_path='scale',frame=frame)

cube('Infinite plinth',(0,.035,-.006),(.45,.30,.009),floor)
for pos,power,size,color in [((-.13,-.05,.18),13,.20,(.3,.75,1)),((.13,.11,.20),18,.17,(1,.72,.4)),((0,.19,.12),9,.12,(.35,1,.85))]:
    bpy.ops.object.light_add(type='AREA', location=pos); lamp=bpy.context.object
    lamp.data.energy=power; lamp.data.shape='DISK'; lamp.data.size=size; lamp.data.color=color
    lamp.rotation_euler=(Vector((0,.04,.02))-lamp.location).to_track_quat('-Z','Y').to_euler()
bpy.ops.object.camera_add(location=(.16,-.18,.115)); cam=bpy.context.object
scene.camera=cam; cam.data.type='ORTHO'; cam.data.ortho_scale=.24
shots=(1,frames//2,frames)
for frame in shots:
    cam.location=(.12 if frame==1 else 0 if frame==frames//2 else -.12,-.16,.085)
    target=Vector((.025,.03,.015))
    if video.get('exploded') and frame==frames//2:
        cam.location=(.02,-.085,.075)
        target=Vector((-.025,.03,.010))
        cam.data.ortho_scale=.095
    else:
        cam.data.ortho_scale=.24
    cam.rotation_euler=(target-cam.location).to_track_quat('-Z','Y').to_euler()
    cam.keyframe_insert(data_path='location',frame=frame)
    cam.keyframe_insert(data_path='rotation_euler',frame=frame)
    cam.data.keyframe_insert(data_path='ortho_scale',frame=frame)
scene.frame_end=frames
dest.mkdir(parents=True,exist_ok=True)
bpy.ops.wm.save_as_mainfile(filepath=str(dest/'scene.blend'))
frames_dir=dest/'frames'; frames_dir.mkdir(exist_ok=True)
for frame in range(1,frames+1):
    scene.frame_set(frame); scene.render.filepath=str(frames_dir/f'{frame-1:04d}.png')
    bpy.ops.render.render(write_still=True)
