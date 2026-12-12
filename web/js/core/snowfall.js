/**
 * Hiệu ứng rơi theo mùa lễ hội (Tháng 12: bông tuyết 6 cánh tinh thể; Tháng 1 & 2: cánh hoa đào Tết).
 * File: web/js/core/snowfall.js
 * - Tự động nhận diện tháng:
 *   + Tháng 12 (month === 11): "snow" (tinh thể tuyết 6 cánh xoay nhẹ + hạt tuyết mịn)
 *   + Tháng 1, 2 (month === 0 || month === 1): "blossom" (cánh hoa đào hồng phấn lật 3D nhẹ)
 *   + Tháng 3..11: null (không kích hoạt)
 * - Tối ưu hiệu năng GPU/CPU:
 *   + Pre-render sprite ra offscreen canvas một lần lúc khởi tạo -> mỗi frame chỉ gọi drawImage(),
 *     loại bỏ hoàn toàn shadowBlur và createRadialGradient trong vòng lặp vẽ.
 *   + Giới hạn FPS (~25fps), tôn trọng prefers-reduced-motion: reduce, pointer-events: none,
 *     ẩn khi in (no-print), tự hủy rAF khi tab bị ẩn qua visibilitychange.
 */
(function () {
  "use strict";

  function getSeasonalEffectMode(now) {
    const d = now instanceof Date ? now : new Date();
    const m = d.getMonth(); // 0 = Jan, 1 = Feb, 11 = Dec
    if (m === 11) return "snow";
    if (m === 0 || m === 1) return "blossom";
    return null;
  }

  function isDecemberSnowfallActive(now) {
    return getSeasonalEffectMode(now) !== null;
  }

  function prefersReducedMotion() {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return false;
    }
    return Boolean(window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  }

  function createOffscreenCanvas(size) {
    if (typeof document === "undefined" || typeof document.createElement !== "function") {
      return null;
    }
    const c = document.createElement("canvas");
    c.width = size;
    c.height = size;
    const ctx = typeof c.getContext === "function" ? c.getContext("2d") : null;
    if (!ctx) return null;
    return { canvas: c, ctx };
  }

  function buildSnowSprites() {
    const crystalSize = 32;
    const crystalOff = createOffscreenCanvas(crystalSize);
    if (crystalOff) {
      const { ctx } = crystalOff;
      const half = crystalSize / 2;
      const r = 12;
      const bPos = r * 0.56;
      const bLen = r * 0.3;
      ctx.translate(half, half);
      ctx.strokeStyle = "#93C5FD";
      ctx.lineWidth = 1.4;
      ctx.lineCap = "round";
      ctx.beginPath();
      for (let k = 0; k < 6; k += 1) {
        const a = (k * Math.PI) / 3;
        const cos = Math.cos(a);
        const sin = Math.sin(a);
        const rx = sin * r;
        const ry = -cos * r;
        ctx.moveTo(0, 0);
        ctx.lineTo(rx, ry);

        const bx = sin * bPos;
        const by = -cos * bPos;
        const lx = -bLen * 0.65;
        const ly = -bPos - bLen;
        const rx2 = bLen * 0.65;
        ctx.moveTo(bx, by);
        ctx.lineTo(lx * cos - ly * sin, lx * sin + ly * cos);
        ctx.moveTo(bx, by);
        ctx.lineTo(rx2 * cos - ly * sin, rx2 * sin + ly * cos);
      }
      ctx.stroke();

      ctx.fillStyle = "#FFFFFF";
      ctx.beginPath();
      ctx.arc(0, 0, 1.9, 0, Math.PI * 2);
      ctx.fill();
    }

    const dotSize = 16;
    const dotOff = createOffscreenCanvas(dotSize);
    if (dotOff) {
      const { ctx } = dotOff;
      const half = dotSize / 2;
      const grad = ctx.createRadialGradient(half, half, 0, half, half, half);
      grad.addColorStop(0, "rgba(255, 255, 255, 0.95)");
      grad.addColorStop(0.55, "rgba(191, 219, 254, 0.72)");
      grad.addColorStop(1, "rgba(191, 219, 254, 0)");
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(half, half, half, 0, Math.PI * 2);
      ctx.fill();
    }

    return {
      crystal: crystalOff ? crystalOff.canvas : null,
      dot: dotOff ? dotOff.canvas : null,
    };
  }

  function buildBlossomSprites() {
    const palettes = [
      { light: "#FCE7F3", mid: "#F9A8D4", deep: "#F472B6" },
      { light: "#FFF1F2", mid: "#FDA4AF", deep: "#FB7185" },
      { light: "#FDF2F8", mid: "#FBCFE8", deep: "#EC4899" },
    ];
    const size = 28;
    const half = size / 2;
    const s = 11;

    return palettes.map((pal) => {
      const off = createOffscreenCanvas(size);
      if (!off) return null;
      const { ctx } = off;
      ctx.translate(half, half);
      const grad = ctx.createLinearGradient(0, -s, 0, s);
      grad.addColorStop(0, pal.light);
      grad.addColorStop(0.65, pal.mid);
      grad.addColorStop(1, pal.deep);
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.moveTo(0, s * 0.85);
      ctx.bezierCurveTo(-s * 0.95, s * 0.25, -s * 0.9, -s * 0.75, -s * 0.16, -s * 0.92);
      ctx.quadraticCurveTo(0, -s * 0.68, s * 0.16, -s * 0.92);
      ctx.bezierCurveTo(s * 0.9, -s * 0.75, s * 0.95, s * 0.25, 0, s * 0.85);
      ctx.closePath();
      ctx.fill();

      ctx.strokeStyle = "rgba(255, 255, 255, 0.45)";
      ctx.lineWidth = 0.7;
      ctx.beginPath();
      ctx.moveTo(0, s * 0.6);
      ctx.quadraticCurveTo(s * 0.08, 0, 0, -s * 0.48);
      ctx.stroke();
      return off.canvas;
    });
  }

  function createParticles(mode, width, height) {
    const count =
      mode === "snow"
        ? Math.min(28, Math.max(14, Math.floor(width / 52)))
        : Math.min(22, Math.max(12, Math.floor(width / 64)));

    const list = [];
    for (let i = 0; i < count; i += 1) {
      if (mode === "snow") {
        const isCrystal = i % 3 === 0;
        list.push({
          x: Math.random() * width,
          y: Math.random() * height,
          size: isCrystal ? 6 + Math.random() * 4.5 : 2.6 + Math.random() * 2.4,
          vy: isCrystal ? 0.65 + Math.random() * 0.75 : 0.45 + Math.random() * 0.8,
          vx: (Math.random() - 0.5) * 0.35,
          angle: Math.random() * Math.PI * 2,
          spin: (Math.random() - 0.5) * 0.015,
          driftPhase: Math.random() * Math.PI * 2,
          opacity: isCrystal ? 0.55 + Math.random() * 0.32 : 0.45 + Math.random() * 0.35,
          crystal: isCrystal,
        });
      } else {
        list.push({
          x: Math.random() * width,
          y: Math.random() * height,
          size: 6 + Math.random() * 4.2,
          vy: 0.7 + Math.random() * 0.85,
          vx: 0.25 + Math.random() * 0.55,
          angle: Math.random() * Math.PI * 2,
          spin: (Math.random() - 0.5) * 0.025,
          tilt: Math.random() * Math.PI * 2,
          tiltSpeed: 0.02 + Math.random() * 0.03,
          driftPhase: Math.random() * Math.PI * 2,
          opacity: 0.62 + Math.random() * 0.3,
          paletteIndex: i % 3,
        });
      }
    }
    return list;
  }

  function initDecemberSnowfall(now) {
    if (typeof document === "undefined" || typeof window === "undefined") return false;
    const mode = getSeasonalEffectMode(now);
    if (!mode) return false;
    if (prefersReducedMotion()) return false;
    if (document.getElementById("https-snowfall-canvas")) return true;

    const canvas = document.createElement("canvas");
    canvas.id = "https-snowfall-canvas";
    canvas.className = "no-print";
    canvas.setAttribute("data-seasonal-mode", mode);
    canvas.setAttribute("aria-hidden", "true");
    canvas.style.position = "fixed";
    canvas.style.top = "0";
    canvas.style.left = "0";
    canvas.style.width = "100vw";
    canvas.style.height = "100vh";
    canvas.style.pointerEvents = "none";
    canvas.style.zIndex = "40";
    canvas.style.contain = "strict";
    document.body.appendChild(canvas);

    const ctx =
      typeof canvas.getContext === "function"
        ? canvas.getContext("2d", { alpha: true })
        : null;
    if (!ctx) return true;

    let width = (canvas.width = window.innerWidth || 1280);
    let height = (canvas.height = window.innerHeight || 800);
    const particles = createParticles(mode, width, height);
    const snowSprites = mode === "snow" ? buildSnowSprites() : null;
    const blossomSprites = mode === "blossom" ? buildBlossomSprites() : null;

    let resizeTimer = null;
    function handleResize() {
      if (resizeTimer) clearTimeout(resizeTimer);
      resizeTimer = setTimeout(() => {
        width = canvas.width = window.innerWidth || 1280;
        height = canvas.height = window.innerHeight || 800;
      }, 150);
    }
    window.addEventListener("resize", handleResize, { passive: true });

    let rafId = null;
    let lastFrameTs = 0;
    const FRAME_INTERVAL_MS = 40; // ~25fps + pre-rendered sprites -> gần như 0% tải CPU/GPU

    function drawFrame(ts) {
      if (document.hidden) {
        rafId = null;
        return;
      }
      if (ts && lastFrameTs && ts - lastFrameTs < FRAME_INTERVAL_MS) {
        rafId = window.requestAnimationFrame(drawFrame);
        return;
      }
      lastFrameTs = ts || 0;
      ctx.clearRect(0, 0, width, height);

      for (let i = 0; i < particles.length; i += 1) {
        const p = particles[i];
        p.driftPhase += mode === "snow" ? 0.012 : 0.02;
        p.angle += p.spin;
        p.y += p.vy;
        p.x += p.vx + Math.sin(p.driftPhase) * (mode === "snow" ? 0.35 : 0.7);
        if (mode === "blossom") p.tilt += p.tiltSpeed;

        if (p.y > height + 14) {
          p.y = -14;
          p.x = Math.random() * width;
        }
        if (p.x > width + 14) p.x = -14;
        if (p.x < -14) p.x = width + 14;

        ctx.globalAlpha = p.opacity;
        if (mode === "snow") {
          const sprite = p.crystal ? snowSprites.crystal : snowSprites.dot;
          const drawSize = p.size * 2;
          if (sprite && typeof ctx.drawImage === "function") {
            if (p.crystal) {
              ctx.save();
              ctx.translate(p.x, p.y);
              ctx.rotate(p.angle);
              ctx.drawImage(sprite, -p.size, -p.size, drawSize, drawSize);
              ctx.restore();
            } else {
              ctx.drawImage(sprite, p.x - p.size, p.y - p.size, drawSize, drawSize);
            }
          }
        } else {
          const sprite = blossomSprites[p.paletteIndex];
          if (sprite && typeof ctx.drawImage === "function") {
            const flipScale = 0.45 + 0.55 * Math.abs(Math.cos(p.tilt));
            ctx.save();
            ctx.translate(p.x, p.y);
            ctx.rotate(p.angle);
            ctx.scale(1, flipScale);
            ctx.drawImage(sprite, -p.size, -p.size, p.size * 2, p.size * 2);
            ctx.restore();
          }
        }
      }
      ctx.globalAlpha = 1;
      rafId = window.requestAnimationFrame(drawFrame);
    }

    function handleVisibilityChange() {
      if (document.hidden) {
        if (rafId !== null && typeof window.cancelAnimationFrame === "function") {
          window.cancelAnimationFrame(rafId);
          rafId = null;
        }
      } else if (rafId === null && typeof window.requestAnimationFrame === "function") {
        lastFrameTs = 0;
        rafId = window.requestAnimationFrame(drawFrame);
      }
    }
    document.addEventListener("visibilitychange", handleVisibilityChange);

    if (typeof window.requestAnimationFrame === "function") {
      rafId = window.requestAnimationFrame(drawFrame);
    }
    return true;
  }

  if (typeof window !== "undefined") {
    window.getSeasonalEffectMode = getSeasonalEffectMode;
    window.isDecemberSnowfallActive = isDecemberSnowfallActive;
    window.initDecemberSnowfall = initDecemberSnowfall;
  }

  if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", function () {
        initDecemberSnowfall();
      });
    } else {
      initDecemberSnowfall();
    }
  }
})();
