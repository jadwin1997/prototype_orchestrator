#!/usr/bin/env /usr/bin/python3
"""Generate editable connected KiCad circuit + board from a compact parts/nets description."""
import csv
import json
import math
import heapq
import sys
import uuid
from pathlib import Path
import pcbnew as p


def uid(): return str(uuid.uuid4())
def mm(v): return p.FromMM(v)
def vec(x, y): return p.VECTOR2I(mm(x), mm(y))
def q(s): return json.dumps(str(s))


def schematic(data, path):
    sid = uid()
    symbols, instances, wires = [], [], []
    by_pin = {pin: net for net, pins in data['nets'].items() for pin in pins}
    for i, part in enumerate(data['parts']):
        ref = part['ref']; name = 'Local:' + ref
        pins = part['pads']; count = len(pins)
        height = max(10.16, count * 2.54 + 5.08)
        body = f'(rectangle (start -5.08 {-height/2:.3f}) (end 5.08 {height/2:.3f}) (stroke (width 0.254) (type default)) (fill (type background)))'
        ps = []
        for idx, pad in enumerate(pins):
            y = (count - 1) * 1.27 - idx * 2.54
            ps.append(f'(pin passive line (at -10.16 {y:.3f} 0) (length 5.08) (name {q(pad["name"])} (effects (font (size 1 1)))) (number {q(pad["number"])} (effects (font (size 1 1)))))')
        symbols.append(f'(symbol {q(name)} (pin_names (offset 0.508)) (in_bom yes) (on_board yes)'
                       f'(property "Reference" {q(ref)} (at 0 {height/2+3:.3f} 0) (effects (font (size 1.27 1.27))))'
                       f'(property "Value" {q(part["value"])} (at 0 {-height/2-3:.3f} 0) (effects (font (size 1.27 1.27))))'
                       f'(symbol {q(ref+"_0_1")} {body}) (symbol {q(ref+"_1_1")} {" ".join(ps)}))')
        x = 55 + (i % 3) * 115; y0 = 65 + (i // 3) * 65
        iid = uid()
        labels = []
        for idx, pad in enumerate(pins):
            yy = y0 - ((count - 1) * 1.27 - idx * 2.54)
            endpoint = f'{ref}.{pad["number"]}'
            if endpoint in by_pin:
                net = by_pin[endpoint]
                # Label at the end of a short wire, avoiding ambiguous visually adjacent pins.
                labels.append(f'(wire (pts (xy {x-10.16:.3f} {yy:.3f}) (xy {x-16.51:.3f} {yy:.3f})) (stroke (width 0) (type default)) (uuid {q(uid())}))')
                labels.append(f'(label {q(net)} (at {x-16.51:.3f} {yy:.3f} 0) (effects (font (size 1 1)) (justify left bottom)) (uuid {q(uid())}))')
            else:
                labels.append(f'(no_connect (at {x-10.16:.3f} {yy:.3f}) (uuid {q(uid())}))')
        wires.extend(labels)
        instances.append(f'(symbol (lib_id {q(name)}) (at {x} {y0} 0) (unit 1) (in_bom yes) (on_board yes) (dnp no) (uuid {q(iid)})'
                         f'(property "Reference" {q(ref)} (at {x} {y0-height/2-3:.3f} 0) (effects (font (size 1.27 1.27))))'
                         f'(property "Value" {q(part["value"])} (at {x} {y0+height/2+3:.3f} 0) (effects (font (size 1.27 1.27))))'
                         f'(property "Footprint" "" (at {x} {y0} 0) (effects (font (size 1 1)) (hide yes)))'
                         f'(instances (project {q("schematic")} (path {q("/"+sid)} (reference {q(ref)}) (unit 1)))))')
    text = f'(kicad_sch (version 20250114) (generator "eeschema") (uuid {q(sid)}) (paper "A3") (lib_symbols {" ".join(symbols)}) {" ".join(instances)} {" ".join(wires)})'
    path.write_text(text)


def track(board, net, a, b, layer=p.B_Cu):
    if a == b: return
    item = p.PCB_TRACK(board)
    item.SetStart(vec(*a)); item.SetEnd(vec(*b)); item.SetWidth(mm(0.6 if net.GetNetname() in ('+5V', 'GND') else 0.35)); item.SetLayer(layer); item.SetNet(net)
    board.Add(item)


def route(board, data, nets, positions):
    """Two-layer grid A* with per-net pad and trace clearance and through vias."""
    step = .5
    w,h = data['size']; xmax,ymax = int(w/step),int(h/step)
    endpoint_nets = {endpoint: name for name, endpoints in data['nets'].items() for endpoint in endpoints}
    pad_locations = []
    for part in data['parts']:
        for pad in part['pads']:
            endpoint = part['ref'] + '.' + str(pad['number'])
            xy = (part['at'][0] + pad['xy'][0], part['at'][1] + pad['xy'][1])
            pad_locations.append((xy, endpoint_nets.get(endpoint, '__unconnected__'), max(pad.get('size',[1.7,1.7]))/2, str(pad['number']) == '1'))
    holes = [(tuple(x), '__hole__', 1.35, False) for x in data.get('holes', [])]
    occupied = [dict(), dict()]
    def blocked(x,y,layer,name,via=False):
        if x<4 or y<4 or x>xmax-4 or y>ymax-4: return True
        xx, yy = x*step,y*step
        for (px,py), owner, radius, square in pad_locations+holes:
            margin = .65 if via else .55
            if owner != name:
                if square and abs(px-xx) < radius+margin and abs(py-yy) < radius+margin: return True
                if not square and (px-xx)**2+(py-yy)**2 < (radius+margin)**2: return True
        for (ox,oy), owner in occupied[layer].items():
            if owner!=name and (ox-x)**2+(oy-y)**2 <= (4 if via else 2): return True
        if via:
            return blocked(x,y,1-layer,name)
        return False
    def node(xy,layer): return (round(xy[0]/step),round(xy[1]/step),layer)
    for name, endpoints in data['nets'].items():
        coords=[positions[x] for x in endpoints]
        for start,end in zip(coords,coords[1:]):
            goal_xy=node(end,0)[:2]
            frontier=[]; best={}; parent={}
            for layer in (0,1):
                source=node(start,layer); best[source]=0; heapq.heappush(frontier,(0,0,source))
            found=None; serial=0
            while frontier:
                _,cost,current=heapq.heappop(frontier)
                if cost!=best[current]: continue
                x,y,layer=current
                if (x,y)==goal_xy:
                    found=current; break
                neighbors=[(x+dx,y+dy,layer,1) for dx,dy in ((1,0),(-1,0),(0,1),(0,-1))]
                neighbors.append((x,y,1-layer,30))
                for nx,ny,nl,weight in neighbors:
                    via=nl!=layer
                    if blocked(nx,ny,nl,name,via): continue
                    nxt=(nx,ny,nl); nc=cost+weight
                    if nc>=best.get(nxt,10**9): continue
                    best[nxt]=nc; parent[nxt]=current; serial+=1
                    priority=nc+abs(nx-goal_xy[0])+abs(ny-goal_xy[1])
                    heapq.heappush(frontier,(priority,nc,nxt))
            if found is None: raise RuntimeError(f'Unable to route {name}: {start} -> {end}')
            nodes=[found]
            while nodes[-1] in parent: nodes.append(parent[nodes[-1]])
            nodes.reverse()
            for idx,(x,y,layer) in enumerate(nodes):
                occupied[layer][(x,y)]=name
                if idx==0: track(board,nets[name],start,(x*step,y*step),p.F_Cu if layer==0 else p.B_Cu)
                if idx and layer!=nodes[idx-1][2]:
                    via=p.PCB_VIA(board); via.SetPosition(vec(x*step,y*step)); via.SetWidth(mm(.8)); via.SetDrill(mm(.35))
                    via.SetViaType(p.VIATYPE_THROUGH); via.SetLayerPair(p.F_Cu,p.B_Cu); via.SetNet(nets[name]); board.Add(via)
                elif idx:
                    a=nodes[idx-1]; track(board,nets[name],(a[0]*step,a[1]*step),(x*step,y*step),p.F_Cu if layer==0 else p.B_Cu)
                if idx==len(nodes)-1: track(board,nets[name],(x*step,y*step),end,p.F_Cu if layer==0 else p.B_Cu)


def board(data, path):
    b = p.BOARD(); b.SetCopperLayerCount(2)
    nets = {}
    for name in data['nets']:
        n = p.NETINFO_ITEM(b, name); b.Add(n); nets[name] = n
    by_pin = {pin: net for net, pins in data['nets'].items() for pin in pins}
    positions = {}
    for part in data['parts']:
        f = p.FOOTPRINT(b); f.SetReference(part['ref']); f.SetValue(part['value']); f.SetPosition(vec(*part['at']))
        f.SetFPID(p.LIB_ID('Prototype', part['ref']))
        f.Reference().SetPosition(vec(part['at'][0], part['at'][1]-3))
        b.Add(f)
        for pad in part['pads']:
            x, y = part['at'][0] + pad['xy'][0], part['at'][1] + pad['xy'][1]
            item = p.PAD(f); item.SetNumber(str(pad['number'])); item.SetPosition(vec(x, y))
            item.SetAttribute(p.PAD_ATTRIB_PTH); item.SetShape(p.PAD_SHAPE_CIRCLE)
            if str(pad['number']) == '1': item.SetShape(p.PAD_SHAPE_RECT)
            size = pad.get('size', [1.7, 1.7]); drill = pad.get('drill', 1.0)
            item.SetSize(vec(*size)); item.SetDrillSize(vec(drill, drill)); item.SetLayerSet(p.LSET.AllCuMask())
            endpoint = part['ref'] + '.' + str(pad['number'])
            if endpoint in by_pin:
                item.SetNet(nets[by_pin[endpoint]])
                positions[endpoint] = (x, y)
            f.Add(item)
        f.Value().SetVisible(False)
        # Keep dimensioned custom land patterns with the project, not an unresolved global library.
        library = path.parent / 'Prototype.pretty'; library.mkdir(exist_ok=True)
        p.PCB_IO_MGR.PluginFind(p.PCB_IO_MGR.KICAD_SEXP).FootprintSave(str(library), f)
    (path.parent / 'fp-lib-table').write_text('(fp_lib_table (version 7) (lib (name "Prototype")(type "KiCad")(uri "${KIPRJMOD}/Prototype.pretty")(options "")(descr "Project dimensioned carrier land patterns")))\n')
    w, h = data['size']
    corners = [(0,0),(w,0),(w,h),(0,h),(0,0)]
    for a, c in zip(corners, corners[1:]):
        edge = p.PCB_SHAPE(b); edge.SetShape(p.SHAPE_T_SEGMENT); edge.SetStart(vec(*a)); edge.SetEnd(vec(*c)); edge.SetLayer(p.Edge_Cuts); edge.SetWidth(mm(0.05)); b.Add(edge)
    for x,y in data.get('holes', []):
        f = p.FOOTPRINT(b); f.SetReference('H' + str(len(b.GetFootprints())+1)); f.SetPosition(vec(x,y)); b.Add(f)
        pad = p.PAD(f); pad.SetNumber(''); pad.SetPosition(vec(x,y)); pad.SetAttribute(p.PAD_ATTRIB_NPTH)
        pad.SetShape(p.PAD_SHAPE_CIRCLE); pad.SetSize(vec(2.7,2.7)); pad.SetDrillSize(vec(2.7,2.7)); pad.SetLayerSet(p.LSET.AllCuMask()); f.Add(pad)
    route(b,data,nets,positions)
    p.SaveBoard(str(path), b)


def main():
    data = json.loads(Path(sys.argv[1]).read_text()); dest = Path(sys.argv[2])
    schematic(data, dest / 'schematic.kicad_sch')
    board(data, dest / 'board.kicad_pcb')
    with (dest / 'bom.csv').open('w') as f:
        writer = csv.writer(f); writer.writerow(['Reference','Value','Description'])
        for part in data['parts']: writer.writerow([part['ref'],part['value'],part.get('description','')])


if __name__ == '__main__': main()
