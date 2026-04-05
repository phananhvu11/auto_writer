/**
 * Video Creator Preview — ported from news-video-creator
 * Manages: thumbnail strip, preview canvas with overlay, zoom/pan
 */

const VC = {
  imageFiles: [],    // [{url, localPath, crop:{x,y,zoom}}]
  activeIndex: 0,
  bgImg: null,
  overlayImg: null,
  overlayOpaqueY: 0,
  panX: 0.5, panY: 0.5,
  zoomLevel: 1.0,
  isDragging: false,
  dragStartX: 0, dragStartY: 0,
  dragStartPanX: 0, dragStartPanY: 0,
  canvas: null,
  ctx: null,

  init() {
    this.canvas = document.getElementById('vc-canvas');
    this.ctx = this.canvas.getContext('2d');
    this.setupEvents();
    this.loadDefaultOverlay();
  },

  // Load images from summarize result (local paths served via /images/)
  loadFromResult(images) {
    this.imageFiles = images.map((path, i) => ({
      url: '/images/' + encodeURIComponent(path),
      localPath: path,
      crop: {x: 0.5, y: 0.5, zoom: 1.0},
    }));
    this.activeIndex = 0;
    if (this.imageFiles.length > 0) {
      this.loadImageIntoPreview(0);
    }
    this.renderThumbnails();
  },

  loadImageIntoPreview(index) {
    if (this.imageFiles.length > 0 && this.activeIndex < this.imageFiles.length && this.bgImg) {
      this.imageFiles[this.activeIndex].crop = {x: this.panX, y: this.panY, zoom: this.zoomLevel};
    }
    this.activeIndex = index;
    if (index < 0 || index >= this.imageFiles.length) return;

    const img = new Image();
    img.crossOrigin = 'anonymous';
    img.onload = () => {
      this.bgImg = img;
      const c = this.imageFiles[index].crop;
      this.panX = c.x; this.panY = c.y; this.zoomLevel = c.zoom;
      const slider = document.getElementById('vc-zoom-slider');
      if (slider) { slider.value = Math.round(this.zoomLevel * 100); }
      document.getElementById('vc-zoom-val').textContent = Math.round(this.zoomLevel * 100) + '%';
      document.getElementById('vc-placeholder').style.display = 'none';
      this.canvas.style.display = 'block';
      document.getElementById('vc-zoom-bar').style.display = 'flex';
      this.draw();
    };
    img.src = this.imageFiles[index].url;
  },

  renderThumbnails() {
    const strip = document.getElementById('vc-thumbs');
    if (!strip) return;
    if (this.imageFiles.length === 0) {
      strip.innerHTML = '';
      return;
    }
    strip.innerHTML = this.imageFiles.map((img, i) => {
      const cls = i === this.activeIndex ? 'vc-thumb active' : 'vc-thumb';
      return `<div class="${cls}" data-index="${i}" draggable="true">
        <img src="${img.url}">
        <span class="vc-thumb-idx">${i+1}</span>
        <button class="vc-thumb-rm" data-index="${i}">×</button>
      </div>`;
    }).join('');

    // Click to select
    strip.querySelectorAll('.vc-thumb').forEach(thumb => {
      const idx = parseInt(thumb.dataset.index);
      thumb.addEventListener('click', e => {
        if (e.target.classList.contains('vc-thumb-rm')) return;
        this.loadImageIntoPreview(idx);
        this.renderThumbnails();
      });
    });

    // Remove button
    strip.querySelectorAll('.vc-thumb-rm').forEach(btn => {
      btn.addEventListener('click', e => {
        e.stopPropagation();
        const idx = parseInt(btn.dataset.index);
        this.imageFiles.splice(idx, 1);
        if (this.imageFiles.length === 0) {
          this.bgImg = null;
          this.canvas.style.display = 'none';
          document.getElementById('vc-placeholder').style.display = 'flex';
          document.getElementById('vc-zoom-bar').style.display = 'none';
        } else {
          if (this.activeIndex >= this.imageFiles.length) this.activeIndex = this.imageFiles.length - 1;
          this.loadImageIntoPreview(this.activeIndex);
        }
        this.renderThumbnails();
      });
    });

    // Drag reorder
    strip.querySelectorAll('.vc-thumb').forEach(thumb => {
      thumb.addEventListener('dragstart', e => {
        e.dataTransfer.setData('text/plain', thumb.dataset.index);
        thumb.classList.add('dragging');
      });
      thumb.addEventListener('dragover', e => { e.preventDefault(); thumb.classList.add('drag-over'); });
      thumb.addEventListener('dragleave', () => thumb.classList.remove('drag-over'));
      thumb.addEventListener('drop', e => {
        e.preventDefault(); thumb.classList.remove('drag-over');
        const from = parseInt(e.dataTransfer.getData('text/plain'));
        const to = parseInt(thumb.dataset.index);
        if (from === to) return;
        const item = this.imageFiles.splice(from, 1)[0];
        this.imageFiles.splice(to, 0, item);
        if (this.activeIndex === from) this.activeIndex = to;
        else if (from < this.activeIndex && to >= this.activeIndex) this.activeIndex--;
        else if (from > this.activeIndex && to <= this.activeIndex) this.activeIndex++;
        this.renderThumbnails();
      });
      thumb.addEventListener('dragend', () => {
        thumb.classList.remove('dragging');
        strip.querySelectorAll('.vc-thumb').forEach(t => t.classList.remove('drag-over'));
      });
    });
  },

  hexToRgba(hex, alpha) {
    const r = parseInt(hex.slice(1,3), 16);
    const g = parseInt(hex.slice(3,5), 16);
    const b = parseInt(hex.slice(5,7), 16);
    return `rgba(${r},${g},${b},${alpha})`;
  },

  detectOpaqueY(img) {
    const c = document.createElement('canvas');
    c.width = img.width; c.height = img.height;
    const cx = c.getContext('2d');
    cx.drawImage(img, 0, 0);
    const data = cx.getImageData(0, 0, c.width, c.height).data;
    const scanW = Math.floor(c.width * 0.6);
    for (let y = 0; y < c.height; y++) {
      let count = 0;
      for (let x = 0; x < scanW; x++) {
        if (data[(y * c.width + x) * 4 + 3] > 30) count++;
      }
      if (count > scanW * 0.1) return y / c.height;
    }
    return 0.5;
  },

  loadDefaultOverlay() {
    const img = new Image();
    img.onload = () => {
      this.overlayImg = img;
      this.overlayOpaqueY = this.detectOpaqueY(img);
      this.draw();
    };
    img.src = '/static/overlays/default.png';
  },

  draw() {
    if (!this.bgImg) return;
    const fmt = document.getElementById('videoFormat').value;
    const W = fmt === 'youtube' ? 640 : 360;
    const H = fmt === 'youtube' ? 360 : 640;
    this.canvas.width = W;
    this.canvas.height = H;
    const ctx = this.ctx;

    // Background
    ctx.fillStyle = '#000';
    ctx.fillRect(0, 0, W, H);
    const baseScale = Math.max(W / this.bgImg.width, H / this.bgImg.height);
    const totalScale = baseScale * this.zoomLevel;
    const sw = W / totalScale, sh = H / totalScale;
    if (this.zoomLevel >= 1) {
      const maxSx = this.bgImg.width - sw, maxSy = this.bgImg.height - sh;
      const sx = Math.max(0, Math.min(maxSx, this.panX * maxSx));
      const sy = Math.max(0, Math.min(maxSy, this.panY * maxSy));
      ctx.drawImage(this.bgImg, sx, sy, sw, sh, 0, 0, W, H);
    } else {
      const fitScale = baseScale * this.zoomLevel;
      const dw = this.bgImg.width * fitScale, dh = this.bgImg.height * fitScale;
      const dx = this.panX * (W - dw), dy = this.panY * (H - dh);
      ctx.drawImage(this.bgImg, 0, 0, this.bgImg.width, this.bgImg.height, dx, dy, dw, dh);
    }

    // Overlay
    const isTemplate = document.getElementById('modeTemplate').checked;
    const title = document.getElementById('resultTitle').value || 'TITLE PREVIEW';
    const fontSize = parseInt(document.getElementById('fontSize').value);

    if (isTemplate && this.overlayImg) {
      ctx.drawImage(this.overlayImg, 0, 0, W, H);
      const scaleX = W / 1080, scaleY = H / 1920;
      const fs = Math.round(fontSize * scaleX);
      const rightSafe = Math.round(150 * scaleX);
      const leftPad = Math.round(55 * scaleX);

      // Title
      ctx.font = `800 ${fs}px Montserrat, -apple-system, sans-serif`;
      ctx.fillStyle = '#fff'; ctx.textAlign = 'left'; ctx.textBaseline = 'top';
      const maxTW = W - leftPad - rightSafe;
      const lines = this.wrapText(ctx, title.toUpperCase(), maxTW);
      const lineH = fs * 1.25;

      // Date
      const dateText = document.getElementById('dateText').value;
      const dateY = this.overlayOpaqueY * H + Math.round(350 * scaleY);
      let dateBottom = dateY;
      if (dateText) {
        const dfs = Math.round(27 * scaleX);
        ctx.font = `${dfs}px Arial, Helvetica, sans-serif`;
        const dateStr = 'Ngày đăng: ' + dateText;
        const dtm = ctx.measureText(dateStr);
        const ppx = Math.round(14 * scaleX), ppy = Math.round(8 * scaleY);
        const pillH = dfs + ppy * 2;
        ctx.fillStyle = 'rgba(0,0,0,0.5)';
        ctx.beginPath(); ctx.roundRect(leftPad, dateY, dtm.width + ppx*2, pillH, Math.round(6*scaleX)); ctx.fill();
        ctx.fillStyle = '#fff'; ctx.textBaseline = 'middle';
        ctx.fillText(dateStr, leftPad + ppx, dateY + pillH/2);
        ctx.textBaseline = 'top';
        dateBottom = dateY + pillH;
      }

      const titleY = dateBottom + Math.round(100 * scaleY);
      ctx.font = `800 ${fs}px Montserrat, -apple-system, sans-serif`;
      ctx.fillStyle = '#fff';
      lines.forEach((l, i) => ctx.fillText(l, leftPad, titleY + i * lineH));

      // Watermark
      const wmSrc = document.getElementById('watermarkSource').value.trim();
      const wmCred = document.getElementById('watermarkCredit').value.trim();
      const wmLines = [];
      if (wmSrc) wmLines.push('Theo: ' + wmSrc);
      if (wmCred) wmLines.push('Ảnh: ' + wmCred);
      if (wmLines.length) {
        const wfs = Math.round(27 * scaleX);
        ctx.font = `${wfs}px Arial, Helvetica, sans-serif`;
        ctx.textBaseline = 'top'; ctx.textAlign = 'left';
        const wpx = Math.round(10*scaleX), wpy = Math.round(6*scaleY), wg = Math.round(4*scaleY);
        let wy = Math.round(120 * scaleY);
        wmLines.forEach(txt => {
          const m = ctx.measureText(txt);
          const bh = wfs + wpy*2;
          ctx.fillStyle = 'rgba(0,0,0,0.6)';
          ctx.beginPath(); ctx.roundRect(leftPad, wy, m.width + wpx*2, bh, Math.round(4*scaleX)); ctx.fill();
          ctx.fillStyle = '#fff'; ctx.fillText(txt, leftPad + wpx, wy + wpy);
          wy += bh + wg;
        });
      }

      // Safe zone
      ctx.setLineDash([4,4]); ctx.strokeStyle = 'rgba(255,255,255,0.3)';
      ctx.beginPath(); ctx.moveTo(W - rightSafe, 0); ctx.lineTo(W - rightSafe, H); ctx.stroke();
      ctx.setLineDash([]);

    } else if (!isTemplate) {
      // Auto mode
      const fs = Math.round(fontSize * (W / 1080));
      ctx.font = `800 ${fs}px Montserrat, -apple-system, sans-serif`;
      const maxW = W - 40;
      const lines = this.wrapText(ctx, title, maxW);
      const lineH = fs * 1.3, pad = fs * 0.6;
      const barH = lines.length * lineH + pad * 2;
      const pos = document.getElementById('overlayPosition').value;
      const barY = pos === 'top' ? 0 : pos === 'middle' ? (H - barH)/2 : H - barH;

      ctx.fillStyle = this.hexToRgba(document.getElementById('barColor').value, 0.9);
      ctx.fillRect(0, barY, W, barH);
      ctx.fillStyle = document.getElementById('textColor').value;
      ctx.textAlign = 'center'; ctx.textBaseline = 'top';
      lines.forEach((l, i) => ctx.fillText(l, W/2, barY + pad + i * lineH));
    }

    // Sync crop
    if (this.imageFiles.length > 0 && this.activeIndex < this.imageFiles.length) {
      this.imageFiles[this.activeIndex].crop = {x: this.panX, y: this.panY, zoom: this.zoomLevel};
    }
  },

  wrapText(ctx, text, maxW) {
    const words = text.split(' ');
    const lines = []; let line = '';
    for (const w of words) {
      const test = line ? line + ' ' + w : w;
      if (ctx.measureText(test).width > maxW && line) { lines.push(line); line = w; }
      else { line = test; }
    }
    if (line) lines.push(line);
    return lines;
  },

  getImagePaths() {
    // Save current active image crop before returning
    if (this.imageFiles.length > 0 && this.activeIndex < this.imageFiles.length) {
      this.imageFiles[this.activeIndex].crop = {x: this.panX, y: this.panY, zoom: this.zoomLevel};
    }
    return this.imageFiles.map(f => f.localPath);
  },

  getCrops() {
    if (this.imageFiles.length > 0 && this.activeIndex < this.imageFiles.length) {
      this.imageFiles[this.activeIndex].crop = {x: this.panX, y: this.panY, zoom: this.zoomLevel};
    }
    return this.imageFiles.map(f => ({
      crop_x: f.crop.x,
      crop_y: f.crop.y,
      crop_zoom: f.crop.zoom,
    }));
  },

  setupEvents() {
    const canvas = this.canvas;

    // Mouse drag
    canvas.addEventListener('mousedown', e => {
      if (!this.bgImg) return;
      this.isDragging = true; canvas.style.cursor = 'grabbing';
      this.dragStartX = e.clientX; this.dragStartY = e.clientY;
      this.dragStartPanX = this.panX; this.dragStartPanY = this.panY;
      e.preventDefault();
    });
    window.addEventListener('mousemove', e => {
      if (!this.isDragging) return;
      const rect = canvas.getBoundingClientRect();
      const dx = (e.clientX - this.dragStartX) / rect.width;
      const dy = (e.clientY - this.dragStartY) / rect.height;
      if (this.zoomLevel >= 1) {
        this.panX = Math.max(0, Math.min(1, this.dragStartPanX - dx));
        this.panY = Math.max(0, Math.min(1, this.dragStartPanY - dy));
      } else {
        this.panX = Math.max(-3, Math.min(4, this.dragStartPanX - dx));
        this.panY = Math.max(-3, Math.min(4, this.dragStartPanY + dy));
      }
      this.draw();
    });
    window.addEventListener('mouseup', () => {
      if (this.isDragging) { this.isDragging = false; canvas.style.cursor = 'grab'; }
    });

    // Touch drag to pan
    canvas.addEventListener('touchstart', e => {
      if (!this.bgImg || e.touches.length !== 1) return;
      this.isDragging = true;
      this.dragStartX = e.touches[0].clientX;
      this.dragStartY = e.touches[0].clientY;
      this.dragStartPanX = this.panX;
      this.dragStartPanY = this.panY;
      e.preventDefault();
    }, {passive: false});
    canvas.addEventListener('touchmove', e => {
      if (!this.isDragging || e.touches.length !== 1) return;
      const rect = canvas.getBoundingClientRect();
      const dx = (e.touches[0].clientX - this.dragStartX) / rect.width;
      const dy = (e.touches[0].clientY - this.dragStartY) / rect.height;
      if (this.zoomLevel >= 1) {
        this.panX = Math.max(0, Math.min(1, this.dragStartPanX - dx));
        this.panY = Math.max(0, Math.min(1, this.dragStartPanY - dy));
      } else {
        this.panX = Math.max(-3, Math.min(4, this.dragStartPanX - dx));
        this.panY = Math.max(-3, Math.min(4, this.dragStartPanY + dy));
      }
      this.draw();
      e.preventDefault();
    }, {passive: false});
    canvas.addEventListener('touchend', () => { this.isDragging = false; });

    // Pinch to zoom
    let lastPinchDist = 0;
    canvas.addEventListener('touchstart', e => {
      if (e.touches.length === 2) {
        const dx = e.touches[0].clientX - e.touches[1].clientX;
        const dy = e.touches[0].clientY - e.touches[1].clientY;
        lastPinchDist = Math.sqrt(dx * dx + dy * dy);
      }
    }, {passive: true});
    canvas.addEventListener('touchmove', e => {
      if (!this.bgImg || e.touches.length !== 2) return;
      const dx = e.touches[0].clientX - e.touches[1].clientX;
      const dy = e.touches[0].clientY - e.touches[1].clientY;
      const dist = Math.sqrt(dx * dx + dy * dy);
      if (lastPinchDist > 0) {
        const scale = dist / lastPinchDist;
        this.zoomLevel = Math.max(0.3, Math.min(3, this.zoomLevel * scale));
        const slider = document.getElementById('vc-zoom-slider');
        slider.value = Math.round(this.zoomLevel * 100);
        document.getElementById('vc-zoom-val').textContent = Math.round(this.zoomLevel * 100) + '%';
        this.draw();
      }
      lastPinchDist = dist;
      e.preventDefault();
    }, {passive: false});

    // Scroll zoom
    canvas.addEventListener('wheel', e => {
      if (!this.bgImg) return;
      e.preventDefault();
      const delta = e.deltaY > 0 ? -0.05 : 0.05;
      this.zoomLevel = Math.max(0.3, Math.min(3, this.zoomLevel + delta));
      const slider = document.getElementById('vc-zoom-slider');
      slider.value = Math.round(this.zoomLevel * 100);
      document.getElementById('vc-zoom-val').textContent = Math.round(this.zoomLevel * 100) + '%';
      this.draw();
    }, {passive: false});

    // Zoom slider
    document.getElementById('vc-zoom-slider').addEventListener('input', e => {
      this.zoomLevel = e.target.value / 100;
      document.getElementById('vc-zoom-val').textContent = e.target.value + '%';
      this.draw();
    });
    document.getElementById('vc-zoom-reset').addEventListener('click', () => {
      this.panX = 0.5; this.panY = 0.5; this.zoomLevel = 1.0;
      document.getElementById('vc-zoom-slider').value = 100;
      document.getElementById('vc-zoom-val').textContent = '100%';
      this.draw();
    });

    // Redraw on settings change
    ['resultTitle','fontSize','dateText','watermarkSource','watermarkCredit','videoFormat'].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.addEventListener('input', () => this.draw());
    });
    ['videoFormat','overlayPosition'].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.addEventListener('change', () => this.draw());
    });
    document.querySelectorAll('input[name="overlayMode"]').forEach(r => {
      r.addEventListener('change', () => this.draw());
    });
    ['barColor','textColor'].forEach(id => {
      const el = document.getElementById(id);
      if (el) el.addEventListener('input', () => this.draw());
    });
  },
};
