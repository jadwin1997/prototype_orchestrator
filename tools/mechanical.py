"""Emit editable fitted two-piece enclosure from real PCB dimensions and mounting points."""
import json
import sys
from pathlib import Path

board, spec = json.loads(sys.argv[1]), json.loads(sys.argv[2])
w,h = board['size']; holes = board.get('holes', [])
height = spec.get('height', 18)
design = spec.get('design', {})
if design.get('style', spec.get('design_style')) == 'shower_timer':
    # The shared contract is authoritative, not an illustration-only bounding box.
    out = Path(sys.argv[3])
    contracts = [p / 'shared' / 'interfaces.json' for p in out.resolve().parents]
    contract_path = next((p for p in contracts if p.exists()), None)
    if contract_path is None:
        raise FileNotFoundError('shower_timer requires shared/interfaces.json')
    contract = json.loads(contract_path.read_text())
    if list(board['size']) != contract['board_mm'] or board.get('holes') != contract['holes_mm']:
        raise ValueError('Board dimensions/holes disagree with shared/interfaces.json')
    mech = contract['mechanical']
    bx, by = mech['board_origin_in_case_mm']
    button = [bx + mech['button_board_xy_mm'][0], by + mech['button_board_xy_mm'][1]]
    source = r'''// SHOWER TIMER — mm. Assembled coordinates; teal PETG, white diffuser.
// Lid integral compliant actuator; prototype requires switch-travel verification.
part="base";
$fn=48;
W=@W@; H=@H@; Z=26; wall=2; floor=2;
board_origin=[@BX@,@BY@]; board_bottom=@BZ@; pcb_t=@BT@;
holes=@HOLES@; button=@BUTTON@;
lid_t=2; beam_t=0.9; beam_w=1.2; stop_travel=0.75;
// switch top 12.9; stem tip13.3: free travel0.4 + working travel <=0.35.
switch_top=board_bottom+pcb_t+4.3;
stem_tip=switch_top+0.4;
module rr(w,h,r) { hull() for(x=[r,w-r],y=[r,h-r]) translate([x,y]) circle(r); }
module plan(inset=0) {
 union() {
  translate([inset,inset]) rr(W-2*inset,H-2*inset,8-inset);
  translate([36+inset,H-3]) rr(36-2*inset,29-inset,7-inset);
 }
}
module post(x,y) { translate([x,y,floor]) cylinder(h=board_bottom-floor,r=3.1); }
module base() {
 difference() {
  union() {
   difference() {
    linear_extrude(Z) plan();
    translate([0,0,floor]) linear_extrude(Z+1) plan(wall);
   }
   for(p=holes) post(p[0]+board_origin[0],p[1]+board_origin[1]);
   // Separate humidity chamber: wire gate only, no gasket or waterproof claim.
   translate([37,H-1,floor]) cube([34,2,Z-floor]);
   // Current 2857 STEMMA QT: 12.7x18 PCB; generous shelf, removable tape retention.
   translate([43,H+2,2]) cube([22,20,2]);
   for(x=[41,65]) translate([x,H+6,2]) cube([2,12,7]);
   // Cable tie bridge alongside power opening, accessible with lid off.
   translate([2,30,12]) cube([8,4,4]);
  }
  for(p=holes) translate([p[0]+board_origin[0],p[1]+board_origin[1],2.2]) cylinder(h=6,r=1.05);
  // Split cable aperture: 5mm USB power lead, not a panel USB socket.
  translate([-1,24,14]) rotate([0,90,0]) cylinder(h=5,r=2.8);
  translate([-1,21.2,14]) cube([5,5.6,14]);
  translate([3,29,13]) cube([6,6,1.7]);
  translate([50,H-2,12]) cube([8,5,5]);
  // Side louvers in exposed sensor pod; no main-cavity side vents.
  for(y=[H+5:4:H+19]) for(x=[35,69]) translate([x,y,9]) cube([5,1.8,10]);
 }
}
module button_cut() { translate([button[0]-21,button[1]-15,23]) linear_extrude(8) rr(42,30,3); }
module actuator() {
 x=button[0]; y=button[1];
 // 14mm island and two opposed folded leaf beams, all flush at top.
 translate([x-7,y-7,26]) linear_extrude(2) rr(14,14,3);
 translate([x-22,y-13,28-beam_t]) cube([23,beam_w,beam_t]);
 translate([x-0.2,y-13,28-beam_t]) cube([beam_w,7,beam_t]);
 translate([x-1,y+11.8,28-beam_t]) cube([23,beam_w,beam_t]);
 translate([x-1,y+6,28-beam_t]) cube([beam_w,7,beam_t]);
 translate([x,y,stem_tip]) cylinder(h=26-stem_tip,r=1.6);
 // Stops are fixed to frame, underlapping island by1mm with0.75 air gap.
 // Requires removable support under two ledges when printing face-down.
 for(s=[-1,1]) {
  translate([x+(s<0?-22:20),y-2,24]) cube([2,4,4]);
  translate([x+(s<0?-22:6),y-2,24]) cube([16,4,2-stop_travel]);
 }
}
module lid() {
 difference() {
  union() {
   difference() {
    translate([0,0,Z]) linear_extrude(lid_t) plan();
    button_cut();
    // Diffuser aperture 0.25mm per-side fit; top-insert flange seats on lid top.
    translate([16.75,16.75,25]) linear_extrude(5) rr(74.5,14.5,3);
    for(x=[43:4:65]) translate([x,H+4,25]) cube([1.8,16,5]);
   }
   // Short perimeter registration skirt, with interrupted sides at wire opening.
   difference() {
    translate([0,0,24]) linear_extrude(2) plan(2.3);
    translate([0,0,23]) linear_extrude(4) plan(3.5);
    translate([-1,20,23]) cube([7,10,5]);
   }
   for(p=holes) translate([p[0]+board_origin[0],p[1]+board_origin[1],board_bottom+pcb_t+0.05]) cylinder(h=Z-board_bottom-pcb_t-0.05,r=2.65);
   // LED strip tray: 0.8mm plate, 72x13 pocket at24.0mm, clears22.6mm Nano.
   translate([16,16,23.2]) cube([76,16,0.8]);
   translate([16,16,23.2]) cube([1.2,16,2.8]);
   translate([90.8,16,23.2]) cube([1.2,16,2.8]);
   for(y=[16,30.8]) translate([16,y,23.2]) cube([76,1.2,2.8]);
   actuator();
  }
  for(p=holes) {
   translate([p[0]+board_origin[0],p[1]+board_origin[1],8]) cylinder(h=22,r=1.4);
   translate([p[0]+board_origin[0],p[1]+board_origin[1],26.7]) cylinder(h=1.31,r1=1.4,r2=2.7);
  }
  // LED leads exit the tray into the electronics cavity.
  translate([14,21,23]) cube([6,4,2]);
 }
}
module diffuser() {
 // Top-insert white translucent PETG: 0.8mm optical membrane and retaining flange.
 difference() {
  union() {
   translate([17,17,26]) linear_extrude(2.8) rr(74,14,2.8);
   translate([15.5,15.5,28]) linear_extrude(0.8) rr(77,17,3.5);
  }
  translate([18,18,24]) linear_extrude(4) rr(72,12,2);
 }
}
if(part=="base") base();
else if(part=="lid") translate([0,0,-Z]) lid();
else if(part=="diffuser") translate([0,0,-Z]) diffuser();
else if(part=="assembly") { color("teal") base(); color("teal") lid(); color("white",0.65) diffuser(); }
'''
    substitutions = {'W': w+8, 'H': h+8, 'BX': bx, 'BY': by,
                     'BZ': mech['pcb_bottom_z_mm'], 'BT': mech['pcb_thickness_mm'],
                     'HOLES': json.dumps(contract['holes_mm']), 'BUTTON': json.dumps(button)}
    for key, value in substitutions.items():
        source = source.replace('@'+key+'@', str(value))
    out.write_text(source)
    sys.exit(0)
if design.get('style') == 'remote':
    knob_d = design.get('knob_diameter', 12)
    lid_features = f'translate([W/2,H/2,-3]) cylinder(h=9,r={knob_d/2+0.7},$fn=48);'
elif design.get('style') == 'hub':
    lid_features = '\n'.join(f'translate([W/2-33+{i}*6,H/2,-3]) cylinder(h=9,r=1.5,$fn=20);' for i in range(12))
else:
    lid_features = 'translate([W/2-6,H/2-2,-3]) cube([12,4,7]);'
bosses = '\n'.join(f'translate([{x+4},{y+4},2]) cylinder(h=5,r=3,$fn=24);' for x,y in holes)
bores = '\n'.join(f'translate([{x+4},{y+4},1.5]) cylinder(h=8,r=1.4,$fn=24);' for x,y in holes)
source = f'''// Board {board['id']}: {w} x {h} mm; USB and accessory openings on sides.
part = "base";
W={w+8}; H={h+8}; Z={height};
module rounded_rect(x,y,r) {{ hull() for (a=[r,x-r],b=[r,y-r]) translate([a,b]) circle(r=r,$fn=24); }}
module shell() {{
 difference() {{
  linear_extrude(Z) rounded_rect(W,H,4);
  translate([2,2,2]) linear_extrude(Z) rounded_rect(W-4,H-4,2.5);
  translate([-1,H/2-4,5]) cube([5,8,8]); // USB-C access
  translate([W-3,H/2-5,5]) cube([5,10,7]); // output connector / control
 }}
 {bosses}
}}
module base() {{ difference() {{ shell(); {bores} }} }}
module lid() {{
 difference() {{
  union() {{ linear_extrude(2) rounded_rect(W,H,4); translate([2.2,2.2,-2]) linear_extrude(2) rounded_rect(W-4.4,H-4.4,2); }}
  {lid_features} // actuator or light-pipe apertures
 }}
}}
if (part == "base") base(); else lid();
'''
Path(sys.argv[3]).write_text(source)
