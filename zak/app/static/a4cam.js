/* فهو يشفين — photographing a result sheet in the shape of an A4 page.
   The camera opens full screen with an A4 frame (1 : 1.414, portrait); what is inside the frame is kept, straightened to
   1654 × 2339 px (A4 at 200 dpi) as a JPEG. Where the browser cannot open the camera itself (a page over the network,
   or a phone app that hands the camera to Android), the phone's camera takes the picture and the same A4 frame is laid
   over it: the picture can be moved and zoomed until the sheet fills the frame.
   A4Cam.open(file => …)  — gives a File (image/jpeg), or nothing when cancelled.                                     */
(function () {
  const RATIO = Math.SQRT2, OUT_W = 1654, OUT_H = Math.round(OUT_W * RATIO);
  const css = `
  .a4c{position:fixed;inset:0;z-index:9999;background:#000;display:flex;flex-direction:column;direction:rtl;font-family:inherit;color:#fff;touch-action:none}
  .a4c .a4stage{position:relative;flex:1 1 auto;min-height:0;overflow:hidden;direction:ltr}
  .a4c video,.a4c .still{position:absolute;inset:0;width:100%;height:100%;object-fit:cover}
  .a4c .still{inset:auto;left:0;top:0;right:auto;bottom:auto;object-fit:fill;transform-origin:0 0;width:auto;height:auto;max-width:none;max-height:none}
  .a4c .frame{position:absolute;border:3px solid #fde047;border-radius:6px;box-shadow:0 0 0 9999px rgba(0,0,0,.55);pointer-events:none}
  .a4c .frame i{position:absolute;width:26px;height:26px;border-color:#fff;border-style:solid}
  .a4c .frame i:nth-child(1){top:-3px;left:-3px;border-width:5px 0 0 5px}.a4c .frame i:nth-child(2){top:-3px;right:-3px;border-width:5px 5px 0 0}
  .a4c .frame i:nth-child(3){bottom:-3px;left:-3px;border-width:0 0 5px 5px}.a4c .frame i:nth-child(4){bottom:-3px;right:-3px;border-width:0 5px 5px 0}
  .a4c .hint{position:absolute;z-index:3;top:10px;left:0;right:0;text-align:center;font-size:16px;text-shadow:0 1px 3px #000}
  .a4c .a4bar{display:flex;flex-direction:row;flex:0 0 auto;gap:10px;align-items:center;justify-content:center;padding:12px;background:#111}
  .a4c .a4bar button{font:inherit;font-size:17px;border:0;border-radius:12px;padding:12px 18px;background:#374151;color:#fff;cursor:pointer}
  .a4c .a4bar .shot{width:70px;height:70px;border-radius:50%;background:#fff;border:6px solid #9ca3af;padding:0}
  .a4c .a4bar .ok{background:#16a34a}
  .a4c .zoom{width:160px}
  .a4c .prev{position:absolute;inset:0;display:flex;align-items:center;justify-content:center;background:#111}
  .a4c .prev img{max-width:92%;max-height:92%;box-shadow:0 0 0 2px #fde047}`;
  let styled = false;
  const el = (h) => { const d = document.createElement('div'); d.innerHTML = h.trim(); return d.firstChild; };

  function frameRect(stage) {       // the biggest A4 rectangle that fits the screen, with a margin
    const W = stage.clientWidth, H = stage.clientHeight, m = 0.92;
    let h = H * m, w = h / RATIO;
    if (w > W * m) { w = W * m; h = w * RATIO; }
    return { x: (W - w) / 2, y: (H - h) / 2, w, h };
  }
  function placeFrame(fr, r) { Object.assign(fr.style, { left: r.x + 'px', top: r.y + 'px', width: r.w + 'px', height: r.h + 'px' }); }
  function toFile(canvas) {
    return new Promise(res => canvas.toBlob(b => res(b ? new File([b], 'A4_' + new Date().toISOString().slice(0, 19).replace(/[:T]/g, '-') + '.jpg', { type: 'image/jpeg' }) : null), 'image/jpeg', 0.9));
  }

  function open(done) {
    if (!styled) { const s = document.createElement('style'); s.textContent = css; document.head.appendChild(s); styled = true; }
    const ui = el(`<div class="a4c"><div class="a4stage"><div class="hint">ضع ورقة الفحص داخل الإطار ثم اضغط التقاط</div><div class="frame"><i></i><i></i><i></i><i></i></div></div>
      <div class="a4bar"><button class="x">إلغاء</button><button class="shot" title="التقاط"></button><button class="flip">تبديل الكاميرا</button></div></div>`);
    document.body.appendChild(ui);
    const stage = ui.querySelector('.a4stage'), fr = ui.querySelector('.frame');
    let stream = null, facing = 'environment', finished = false;
    const stop = () => { if (stream) stream.getTracks().forEach(t => t.stop()); stream = null; };
    const end = f => { if (finished) return; finished = true; stop(); ui.remove(); window.removeEventListener('resize', fit); done && done(f || null); };
    const fit = () => placeFrame(fr, frameRect(stage));
    window.addEventListener('resize', fit); fit();
    ui.querySelector('.x').onclick = () => end(null);

    // preview, then use or take again
    const preview = (canvas, again) => {
      const pv = el(`<div class="prev"><img></div>`); pv.querySelector('img').src = canvas.toDataURL('image/jpeg', 0.85); stage.appendChild(pv);
      const bar = ui.querySelector('.a4bar'), old = bar.innerHTML;
      bar.innerHTML = '<button class="again">إعادة</button><button class="ok">استخدام الصورة</button>';
      bar.querySelector('.again').onclick = () => { pv.remove(); bar.innerHTML = old; wire(); again && again(); };
      bar.querySelector('.ok').onclick = async () => end(await toFile(canvas));
    };

    // ---- 1) the camera inside the page
    const live = async () => {
      if (!navigator.mediaDevices || !navigator.mediaDevices.getUserMedia || !window.isSecureContext) throw new Error('no camera here');
      stop();
      stream = await navigator.mediaDevices.getUserMedia({ audio: false, video: { facingMode: { ideal: facing }, width: { ideal: 3840 }, height: { ideal: 2160 } } });
      let v = stage.querySelector('video');
      if (!v) { v = document.createElement('video'); v.setAttribute('playsinline', ''); v.muted = true; stage.prepend(v); }
      if (finished) { stop(); return v; }                    // cancelled while the camera was opening: it is let go
      v.srcObject = stream; await v.play();
      return v;
    };
    const shootLive = v => {      // the frame on the screen → the same rectangle of the camera picture (object-fit: cover)
      const W = stage.clientWidth, H = stage.clientHeight, vw = v.videoWidth, vh = v.videoHeight;
      const s = Math.max(W / vw, H / vh), ox = (W - vw * s) / 2, oy = (H - vh * s) / 2, r = frameRect(stage);
      const c = document.createElement('canvas'); c.width = OUT_W; c.height = OUT_H;
      const g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, OUT_W, OUT_H);
      g.drawImage(v, (r.x - ox) / s, (r.y - oy) / s, r.w / s, r.h / s, 0, 0, OUT_W, OUT_H);
      return c;
    };

    // ---- 2) the phone's own camera, then the picture is fitted into the A4 frame by hand
    const still = () => new Promise(res => {
      const inp = document.createElement('input'); inp.type = 'file'; inp.accept = 'image/*'; inp.setAttribute('capture', 'environment');
      inp.onchange = () => res(inp.files[0] || null); inp.addEventListener('cancel', () => res(null)); inp.click();
    });
    const fitStill = async file => {
      if (!file) return end(null);
      const url = URL.createObjectURL(file), img = new Image(); img.className = 'still';
      const good = await new Promise(ok => { img.onload = () => ok(true); img.onerror = () => ok(false); img.src = url; });
      if (!good) { URL.revokeObjectURL(url); alert('تعذّر فتح هذه الصورة — جرّب صورة أخرى'); return end(null); }
      stage.querySelectorAll('video,.still').forEach(x => x.remove()); stage.prepend(img);
      ui.querySelector('.hint').textContent = 'حرّك الصورة وكبّرها حتى تملأ الورقة الإطار';
      const r = frameRect(stage);
      let sc = Math.max(r.w / img.naturalWidth, r.h / img.naturalHeight), tx = r.x + (r.w - img.naturalWidth * sc) / 2, ty = r.y + (r.h - img.naturalHeight * sc) / 2;
      const base = sc, draw = () => { img.style.transform = `translate(${tx}px,${ty}px) scale(${sc})`; };
      draw();
      const bar = ui.querySelector('.a4bar');
      bar.innerHTML = '<button class="x">إلغاء</button><input type="range" class="zoom" min="0.5" max="4" step="0.01" value="1" title="تكبير"><button class="ok">قص بحجم A4</button>';
      bar.querySelector('.x').onclick = () => end(null);
      const zoom = bar.querySelector('.zoom');
      const setZoom = z => { const cx = r.x + r.w / 2, cy = r.y + r.h / 2, ns = base * z; tx = cx - (cx - tx) * ns / sc; ty = cy - (cy - ty) * ns / sc; sc = ns; draw(); };
      zoom.oninput = () => setZoom(+zoom.value);
      const pts = new Map(); let pinch0 = null;
      stage.onpointerdown = e => { stage.setPointerCapture(e.pointerId); pts.set(e.pointerId, [e.clientX, e.clientY]); };
      stage.onpointermove = e => {
        if (!pts.has(e.pointerId)) return; const [px, py] = pts.get(e.pointerId); pts.set(e.pointerId, [e.clientX, e.clientY]);
        if (pts.size === 1) { tx += e.clientX - px; ty += e.clientY - py; draw(); }
        else if (pts.size === 2) { const [a, b] = [...pts.values()], d = Math.hypot(a[0] - b[0], a[1] - b[1]);
          if (pinch0) { const z = Math.min(4, Math.max(0.5, +zoom.value * d / pinch0)); zoom.value = z; setZoom(z); } pinch0 = d; }
      };
      stage.onpointerup = stage.onpointercancel = e => { pts.delete(e.pointerId); pinch0 = null; };
      stage.onwheel = e => { e.preventDefault(); const z = Math.min(4, Math.max(0.5, +zoom.value * (e.deltaY < 0 ? 1.08 : 0.93))); zoom.value = z; setZoom(z); };
      bar.querySelector('.ok').onclick = () => {
        const c = document.createElement('canvas'); c.width = OUT_W; c.height = OUT_H;
        const g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, OUT_W, OUT_H);
        g.drawImage(img, (r.x - tx) / sc, (r.y - ty) / sc, r.w / sc, r.h / sc, 0, 0, OUT_W, OUT_H);
        URL.revokeObjectURL(url); toFile(c).then(end);
      };
    };

    const wire = () => {
      const shot = ui.querySelector('.shot'), flip = ui.querySelector('.flip'), x = ui.querySelector('.x');
      if (x) x.onclick = () => end(null);
      if (flip) flip.onclick = async () => { facing = facing === 'environment' ? 'user' : 'environment'; try { await live(); } catch (e) { } };
      if (shot) shot.onclick = () => { const v = stage.querySelector('video'); if (v && v.videoWidth) preview(shootLive(v)); };
    };
    wire();
    live().catch(async () => {           if (finished) return;           // no camera in the page: the phone's camera, then the A4 frame over the picture
      ui.querySelector('.a4bar').innerHTML = '<button class="x">إلغاء</button>'; ui.querySelector('.x').onclick = () => end(null);
      ui.querySelector('.hint').textContent = 'جارٍ فتح الكاميرا…';
      fitStill(await still());
    });
  }
  window.A4Cam = { open };
})();
