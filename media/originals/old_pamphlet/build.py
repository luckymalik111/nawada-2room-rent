import base64,io,glob,sys,subprocess,os
from PIL import Image
# ---- yahan details badlo, phir `python build.py` chalao ----
PHONE="7683033323"          # apna number
RENT="<b>With Car Parking</b><br>₹2,000/- Extra"      # kiraya
FLAT="2 Room Set"        # flat type
FLOOR="____ मंज़िल"
AREA="तिलक नगर, नजफगढ़ रोड"
LINK=sys.argv[1] if len(sys.argv)>1 else ""   # Drive shared-folder link
# -----------------------------------------------------------
SRC=r"C:\Users\FILIX-~1\AppData\Local\Temp\claude\C--Users-Filix-Admin--claude\aa3658de-b7cd-470c-b152-8b1df08e6375\scratchpad\wa"
fs=sorted(glob.glob(SRC+"/*.jpeg"))
def b64(i,size=(700,520)):
    im=Image.open(fs[i]).convert("RGB");w,h=im.size
    t=size[0]/size[1]
    if w/h>t: nw=int(h*t);im=im.crop(((w-nw)//2,0,(w+nw)//2,h))
    else: nh=int(w/t);im=im.crop((0,(h-nh)//2,w,(h-nh)//2+nh))
    im=im.resize(size);b=io.BytesIO();im.save(b,"JPEG",quality=85)
    return "data:image/jpeg;base64,"+base64.b64encode(b.getvalue()).decode()
if LINK:
    import qrcode,qrcode.constants as c
    q=qrcode.QRCode(error_correction=c.ERROR_CORRECT_M,box_size=14,border=1);q.add_data(LINK);q.make()
    b=io.BytesIO();q.make_image().save(b,"PNG")
    qr='<img src="data:image/png;base64,%s">'%base64.b64encode(b.getvalue()).decode()
else: qr='<div class="ph">QR yahan</div>'
imgs=[b64(i) for i in (5,23,22,20)]
html=f"""<!doctype html><meta charset=utf-8><style>
@page{{size:A4;margin:0}}*{{box-sizing:border-box;margin:0}}
body{{width:210mm;height:297mm;font-family:'Nirmala UI','Segoe UI',sans-serif;color:#1b1b1b;background:#fff;position:relative;overflow:hidden}}
.top{{background:#c8102e;color:#fff;text-align:center;padding:8mm 0 5mm}}
.top h1{{font-size:52pt;line-height:1;font-weight:900;letter-spacing:1px}}
.top p{{font-size:26pt;font-weight:700;letter-spacing:6px;margin-top:2mm}}
.det{{background:#ffd60a;text-align:center;padding:3mm 8mm;font-size:21pt;font-weight:800;line-height:1.25;display:flex;align-items:center;justify-content:center;gap:8mm}}.det .f{{white-space:nowrap;font-size:34pt;color:#c8102e}}
.det span{{display:inline-block;margin:0 5mm}}
.grid{{display:grid;grid-template-columns:1fr 1fr;gap:3mm;padding:5mm 10mm 0}}
.grid img{{width:100%;height:46mm;object-fit:cover;border-radius:3mm;border:1.5mm solid #eee}}
.feat{{padding:4mm 12mm 0;font-size:17pt;font-weight:600;display:grid;grid-template-columns:1fr 1fr;gap:1.5mm 6mm}}
.feat div:before{{content:"✔ ";color:#c8102e}}
.qrbox{{position:absolute;left:10mm;right:10mm;bottom:8mm;height:68mm;border:2mm solid #c8102e;border-radius:5mm;display:flex;align-items:center;gap:7mm;padding:4mm 7mm}}
.qrbox .q{{width:54mm;height:54mm;flex:none}}.qrbox img{{width:100%;height:100%}}
.ph{{width:100%;height:100%;border:1mm dashed #888;display:flex;align-items:center;justify-content:center;font-size:18pt;color:#888}}
.qrbox h2{{font-size:21pt;line-height:1.2;color:#c8102e;font-weight:900}}
.qrbox p{{font-size:15pt;margin-top:2mm;font-weight:600}}
.call{{font-size:30pt;font-weight:900;margin-top:3mm;color:#111}}
</style>
<div class=top><h1>किराये के लिए खाली है</h1><p>FOR RENT · TO-LET</p></div>
<div class=det><span class=f>{FLAT}</span><span>{RENT}</span></div>
<div class=grid>{''.join(f'<img src="{s}">' for s in imgs)}</div>
<div class=feat><div>हवादार, साफ़-सुथरा फ्लैट</div><div>मॉडर्न किचन (अलमारियाँ सहित)</div><div>बालकनी / खुली हवा</div><div>अटैच बाथरूम</div><div>नवादा मेट्रो स्टेशन के पास</div><div>{AREA}</div></div>
<div class=qrbox><div class=q>{qr}</div><div><h2>QR स्कैन करें,<br>घर की पूरी फ़ोटो व वीडियो देखें</h2><p>Scan to see all photos &amp; videos</p><div class=call>📞 {PHONE}</div></div></div>"""
open("pamphlet.html","w",encoding="utf-8").write(html)
subprocess.run([r"C:\Program Files\Google\Chrome\Application\chrome.exe","--headless","--no-pdf-header-footer","--print-to-pdf="+os.path.abspath("pamphlet.pdf"),"file:///"+os.path.abspath("pamphlet.html").replace("\\","/")],check=True)
