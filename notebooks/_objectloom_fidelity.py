"""Small CPU-only fidelity helpers; no ML downloads or network calls."""
from pathlib import Path
from io import BytesIO
import numpy as np
from PIL import Image, ImageOps, ImageDraw, ImageFilter, ImageCms


def load_rgb(path):
    """Normalize EXIF orientation and convert embedded ICC to sRGB if present."""
    with Image.open(path) as raw:
        im = ImageOps.exif_transpose(raw)
        profile = im.info.get('icc_profile')
        rgb = im.convert('RGB')
        if profile:
            # Fail rather than silently compare unknown color spaces.
            rgb = ImageCms.profileToProfile(rgb, ImageCms.ImageCmsProfile(BytesIO(profile)),
                                            ImageCms.createProfile('sRGB'), outputMode='RGB')
        return rgb.copy(), 'embedded ICC converted to sRGB' if profile else 'no ICC; assumed sRGB'


def polygon_mask(size, outer, holes=()):
    w, h = size
    def pts(poly):
        a = np.asarray(poly, dtype=float)
        if a.ndim != 2 or a.shape[1] != 2 or len(a) < 3 or not np.isfinite(a).all() or (a<0).any() or (a>1).any():
            raise ValueError('Provide at least 3 normalized (x,y) points in [0,1].')
        return [tuple(np.rint(p * [w-1, h-1]).astype(int)) for p in a]
    mask = Image.new('L', size, 0)
    draw = ImageDraw.Draw(mask)
    draw.polygon(pts(outer), fill=255)
    for hole in holes:
        draw.polygon(pts(hole), fill=0)
    if not np.any(mask):
        raise ValueError('Empty object mask')
    return mask


def load_mask(path, size):
    with Image.open(path) as im:
        if im.size != size:
            raise ValueError(f'Mask size {im.size} != oriented source {size}; do not resize silently.')
        a = np.asarray(im.convert('L'))
    if not (a >= 128).any() or (a >= 128).all():
        raise ValueError('Mask must contain both foreground and background.')
    return Image.fromarray(np.where(a >= 128, 255, 0).astype('uint8'))


def mask_iou(a,b):
    a,b = np.asarray(a)>0,np.asarray(b)>0
    if a.shape != b.shape: raise ValueError('Mask shape mismatch')
    union=np.logical_or(a,b).sum()
    return float(np.logical_and(a,b).sum()/union) if union else None


def mask_geometry(a,b, canvas=256):
    """Frame IoU and bounding-box-normalized silhouette IoU; same viewpoint only."""
    def shape(m):
        if m.getbbox() is None: raise ValueError('Empty mask')
        x0,y0,x1,y1=m.getbbox()
        return (x1-x0)/(y1-y0)
    def normalized(m):
        return m.crop(m.getbbox()).resize((canvas,canvas),Image.Resampling.NEAREST)
    def frame(m):
        return m.resize((canvas,canvas),Image.Resampling.NEAREST)
    aa,bb=shape(a),shape(b)
    return dict(frame_iou=mask_iou(frame(a),frame(b)), bbox_normalized_iou=mask_iou(normalized(a),normalized(b)),
                reference_bbox_aspect=aa, output_bbox_aspect=bb, relative_aspect_error=abs(bb/aa-1))


def srgb_to_lab(rgb):
    x=np.asarray(rgb,dtype=float)/255.0
    lin=np.where(x<=.04045,x/12.92,((x+.055)/1.055)**2.4)
    xyz=lin @ np.array([[.4124564,.3575761,.1804375],[.2126729,.7151522,.0721750],[.0193339,.1191920,.9503041]]).T
    v=xyz/np.array([.95047,1.,1.08883])
    d=6/29
    f=np.where(v>d**3,np.cbrt(v),v/(3*d*d)+4/29)
    return np.stack([116*f[...,1]-16,500*(f[...,0]-f[...,1]),200*(f[...,1]-f[...,2])],axis=-1)


def delta_e00(lab1, lab2):
    """CIEDE2000, kL=kC=kH=1; scalar Lab triples."""
    L1,a1,b1=map(float,lab1); L2,a2,b2=map(float,lab2)
    C1,C2=np.hypot(a1,b1),np.hypot(a2,b2)
    Cbar=(C1+C2)/2; G=.5*(1-np.sqrt(Cbar**7/(Cbar**7+25**7)))
    ap1,ap2=(1+G)*a1,(1+G)*a2
    cp1,cp2=np.hypot(ap1,b1),np.hypot(ap2,b2)
    hp1,hp2=np.degrees(np.arctan2(b1,ap1))%360,np.degrees(np.arctan2(b2,ap2))%360
    dL=L2-L1; dC=cp2-cp1; dh=hp2-hp1
    if cp1*cp2==0: dh=0
    elif dh>180: dh-=360
    elif dh< -180: dh+=360
    dH=2*np.sqrt(cp1*cp2)*np.sin(np.radians(dh/2))
    lp=(L1+L2)/2; cp=(cp1+cp2)/2
    if cp1*cp2==0: hp=hp1+hp2
    elif abs(hp1-hp2)<=180: hp=(hp1+hp2)/2
    elif hp1+hp2<360: hp=(hp1+hp2+360)/2
    else: hp=(hp1+hp2-360)/2
    cos=lambda d: np.cos(np.radians(d))
    T=1-.17*cos(hp-30)+.24*cos(2*hp)+.32*cos(3*hp+6)-.20*cos(4*hp-63)
    SL=1+.015*(lp-50)**2/np.sqrt(20+(lp-50)**2)
    SC=1+.045*cp; SH=1+.015*cp*T
    RT=-2*np.sqrt(cp**7/(cp**7+25**7))*np.sin(np.radians(60*np.exp(-((hp-275)/25)**2)))
    u,v,w=dL/SL,dC/SC,dH/SH
    return float(np.sqrt(max(0,u*u+v*v+w*w+RT*v*w)))


def patch(image, box):
    x0,y0,x1,y1=map(float,box); w,h=image.size
    if not (0<=x0<x1<=1 and 0<=y0<y1<=1): raise ValueError('Invalid normalized patch box')
    coords=(int(x0*w),int(y0*h),int(np.ceil(x1*w)),int(np.ceil(y1*h)))
    return image.crop(coords)


def patch_metrics(a,b,box_a,box_b,mask_a=None,mask_b=None):
    pa,pb=patch(a,box_a),patch(b,box_b)
    for m,box in [(mask_a,box_a),(mask_b,box_b)]:
        if m is not None and np.mean(np.asarray(patch(m,box))>=128)<.98:
            raise ValueError('Patch includes background; choose a smaller interior region.')
    def stat(p):
        arr=np.asarray(p); lab=srgb_to_lab(arr)
        med=np.median(lab.reshape(-1,3),axis=0)
        l=srgb_to_lab(np.asarray(p.resize((48,48),Image.Resampling.BILINEAR)))[...,0]
        # Contrast-sensitive, resolution-normalized local gradient proxy, not a texture identity score.
        grad=np.sqrt((np.diff(l,axis=0)**2).mean()+(np.diff(l,axis=1)**2).mean())
        return med,float(grad)
    ma,ga=stat(pa); mb,gb=stat(pb)
    return dict(delta_e00=delta_e00(ma,mb),reference_L=float(ma[0]),output_L=float(mb[0]),
                reference_chroma=float(np.hypot(*ma[1:])),output_chroma=float(np.hypot(*mb[1:])),
                chroma_change=float(np.hypot(*mb[1:])-np.hypot(*ma[1:])),
                reference_gradient_rms=ga,output_gradient_rms=gb)


def studio_background(size,seed=42):
    w,h=size; y,x=np.mgrid[0:h,0:w]; X=x/max(w-1,1); Y=y/max(h-1,1)
    rng=np.random.default_rng(seed)
    wall=np.array([65,72,56]); floor=np.array([44,45,46])
    blend=np.clip((Y-.64)*100+.5,0,1)[...,None]
    a=wall*(1-blend)+floor*blend
    lighting=12*(1-X)-9*(Y-.45)**2+rng.normal(0,1.3,(h,w))
    return Image.fromarray(np.clip(a+lighting[...,None],0,255).astype('uint8'),'RGB')


def composite(source, mask, background, feather=1.5, shadow=True):
    """Fixed placement. Exact pixels in fully opaque foreground only."""
    if source.size!=mask.size or source.size!=background.size: raise ValueError('Canvas sizes must match')
    if feather<0: raise ValueError('Negative feather')
    hard=np.asarray(mask)>=128
    if not hard.any() or hard.all(): raise ValueError('Need foreground and background')
    alpha=mask.filter(ImageFilter.GaussianBlur(feather)) if feather else mask.copy()
    bg=background.copy()
    if shadow:
        x0,y0,x1,y1=mask.getbbox(); w,h=mask.size
        sh=Image.new('L',mask.size,0)
        # A separate synthetic contact shadow; does not relight object.
        ImageDraw.Draw(sh).ellipse((x0+(x1-x0)*.20, y1-h*.015, x1-(x1-x0)*.12, y1+h*.025),fill=105)
        sh=sh.filter(ImageFilter.GaussianBlur(max(2,w*.012)))
        bg=Image.composite(Image.new('RGB',source.size,(0,0,0)),bg,sh)
    out=Image.composite(source,bg,alpha)
    core=hard & (np.asarray(alpha)==255)
    if not core.any(): raise ValueError('No fully opaque object pixels; reduce feather')
    src=np.asarray(source); dst=np.asarray(out)
    err=np.abs(src.astype(np.int16)-dst.astype(np.int16))
    unchanged=np.all(src==dst,axis=-1)
    metrics=dict(mask_pixels=int(hard.sum()),opaque_core_pixels=int(core.sum()),
                 opaque_core_fraction=float(core.sum()/hard.sum()),
                 core_exact_pixel_fraction=float(unchanged[core].mean()),
                 core_max_channel_error=int(err[core].max()),
                 whole_mask_exact_pixel_fraction=float(unchanged[hard].mean()),
                 whole_mask_max_channel_error=int(err[hard].max()),
                 feather_radius_pixels=float(feather),shadow=bool(shadow))
    assert metrics['core_max_channel_error']==0
    return out,alpha,metrics


# Draft annotations for the user's previously shown teapot, based on the 3-up preview.
# Coordinates are normalized and approximate; always inspect/edit before using as evidence.
TEAPOT_REFERENCE=dict(outer=[(.01,.43),(.02,.40),(.06,.388),(.13,.384),(.22,.40),(.30,.415),(.40,.39),(.47,.385),(.47,.34),(.49,.326),(.54,.326),(.55,.34),(.55,.382),(.64,.39),(.70,.416),(.73,.455),(.83,.44),(.92,.43),(.98,.445),(.99,.455),(.94,.47),(.87,.51),(.80,.56),(.77,.65),(.73,.70),(.65,.72),(.49,.73),(.32,.72),(.23,.70),(.19,.67),(.19,.59),(.14,.58),(.08,.55),(.035,.51),(.01,.47)],holes=[[(.075,.412),(.13,.405),(.20,.42),(.25,.44),(.22,.49),(.19,.55),(.13,.54),(.08,.51),(.05,.46),(.05,.43)]])
