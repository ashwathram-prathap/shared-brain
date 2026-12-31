# Pixel glasses from a channel header, in 3D. Usage: python glasses.py OUTDIR [frame ...]
import bpy,sys,math,os
from mathutils import Vector
out=sys.argv[1]; only=[int(a) for a in sys.argv[2:]]
bpy.ops.wm.read_factory_settings(use_empty=True)
S=bpy.context.scene
def lin(h):
    c=[int(h[i:i+2],16)/255 for i in (1,3,5)]
    return [x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in c]+[1]
def mat(n,h,rough,coat=0,emit=0):
    m=bpy.data.materials.new(n); m.use_nodes=True; b=m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value=lin(h); b.inputs['Roughness'].default_value=rough
    b.inputs['Coat Weight'].default_value=coat
    if emit: b.inputs['Emission Color'].default_value=lin(h); b.inputs['Emission Strength'].default_value=emit
    return m
WHITE=mat('white','#f6f3ee',.35); LENS=mat('lens','#0d0d13',.12,1); GL=mat('glint','#4a4cc0',.3,0,.6); RED=mat('red','#cf2020',.6)
# 46x17 pixel map, same proportions as the header artwork
LW,B=21,4; px={}
def put(x0,x1,y0,y1,m):
    for y in range(y0,y1):
        for x in range(x0,x1): px[x,y]=m
for ox in (0,LW+B):
    for y0,y1,c in ((0,13,0),(13,15,1),(15,17,3)): put(ox+c,ox+LW-c,y0,y1,'w')
put(LW-1,LW+B+1,3,6,'w')
for ox in (0,LW+B):
    for y0,y1,c in ((2,13,2),(13,14,3),(14,15,4)): put(ox+c,ox+LW-c,y0,y1,'l')
    for gx,gy,gw in ((15,3,3),(16,4,2),(17,5,1)): put(ox+gx,ox+gx+gw,gy,gy+1,'g')
u=.1; W=2*LW+B
root=bpy.data.objects.new('glasses',None); S.collection.objects.link(root)
def cube_mesh(m,d,fill=.985,bev=.09):
    bpy.ops.mesh.primitive_cube_add(size=1); o=bpy.context.object
    o.scale=(u*fill,d,u*fill); bpy.ops.object.transform_apply(scale=True)
    b=o.modifiers.new('b','BEVEL'); b.width=u*bev; b.segments=2
    bpy.ops.object.modifier_apply(modifier='b'); me=o.data; me.materials.append(m); bpy.data.objects.remove(o); return me
ME={'w':cube_mesh(WHITE,.34),'l':cube_mesh(LENS,.2,1.0,.005),'g':cube_mesh(GL,.22,1.0,.005)}
def add(me,x,y,z):
    o=bpy.data.objects.new('v',me); S.collection.objects.link(o); o.parent=root; o.location=(x,y,z); return o
import random; random.seed(4)
FPS=30; LAND=34; END=75
def key(o,f): o.keyframe_insert('location',frame=f)
def curves(o): # layered actions
    for l in o.animation_data.action.layers:
        for st in l.strips:
            for cb in st.channelbags: yield from cb.fcurves
for (x,y),m in px.items():
    p=Vector(((x-W/2+.5)*u,0,(8.5-y-.5)*u)); o=add(ME[m],*p)
    f0=1+int(x/W*14)+random.randint(0,5)
    a=random.uniform(0,6.28); r=random.uniform(2.5,5)
    o.location=p+Vector((math.cos(a)*r,random.uniform(-3.5,-1),math.sin(a)*r*1.6)); key(o,f0)
    o.rotation_euler=[random.uniform(-4,4) for _ in range(3)]; o.keyframe_insert('rotation_euler',frame=f0)
    o.location=p; key(o,f0+15); o.rotation_euler=(0,0,0); o.keyframe_insert('rotation_euler',frame=f0+15)
    for c in curves(o):
        for k in c.keyframe_points: k.interpolation='QUART'; k.easing='EASE_OUT'
# arms, going back from the outer edges
for sx in (-1,1):
    for i in range(1,22):
        for z in (2,3):
            o=add(ME['w'],sx*(W/2-.5)*u,i*u,(8.5-z-.5)*u); o.scale=(1,u/.34,1)
            o.scale=(0,0,0); o.keyframe_insert('scale',frame=22+i//2); o.scale=(1,u/.34,1); o.keyframe_insert('scale',frame=26+i//2)
# turn, then settle facing camera with a small overshoot
for f,rz,rx in ((1,-55,12),(LAND,-32,10),(56,5,-2),(66,-1.5,0),(END,0,0)):
    root.rotation_euler=(math.radians(rx),0,math.radians(rz)); root.keyframe_insert('rotation_euler',frame=f)
# red room
bpy.ops.mesh.primitive_plane_add(size=60,location=(0,5,0),rotation=(math.pi/2,0,0)); bpy.context.object.data.materials.append(RED)
def area(loc,size,e):
    d=bpy.data.lights.new('a','AREA'); d.size=size; d.energy=e; o=bpy.data.objects.new('a',d); S.collection.objects.link(o)
    o.location=loc; o.rotation_euler=(Vector((0,0,0))-Vector(loc)).to_track_quat('-Z','Y').to_euler()
area((-4,-6,6),4,900); area((5,-5,1),3,250); area((0,-1,-6),5,200)
w=bpy.data.worlds.new('w'); S.world=w; w.use_nodes=True; w.node_tree.nodes['Background'].inputs[0].default_value=lin('#cf2020'); w.node_tree.nodes['Background'].inputs[1].default_value=.7
c=bpy.data.cameras.new('c'); c.lens=50; co=bpy.data.objects.new('c',c); S.collection.objects.link(co); co.location=(0,-13.5,0); co.rotation_euler=(math.pi/2,0,0); S.camera=co
S.render.engine='CYCLES'; S.cycles.samples=12; S.render.threads_mode='FIXED'; S.render.threads=int(os.environ.get('T','4')); S.cycles.use_denoising=True; S.cycles.max_bounces=4
S.render.use_persistent_data=True; S.render.use_motion_blur=True; S.render.motion_blur_shutter=.4
S.view_settings.view_transform='Standard'; S.render.resolution_x=720; S.render.resolution_y=1280; S.render.fps=FPS
S.frame_start=1; S.frame_end=END
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(out,'glasses.blend'))
for f in only or range(1,END+1):
    S.frame_set(f); S.render.filepath=os.path.join(out,f'f{f:03d}.png'); bpy.ops.render.render(write_still=True)
