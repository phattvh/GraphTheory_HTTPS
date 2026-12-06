/**
 * Hiệu ứng rơi theo mùa lễ hội (Tháng 12: bông tuyết 6 cánh tinh thể; Tháng 1 & 2: cánh hoa đào Tết).
 * File: web/js/core/snowfall.js
 * - Tự động nhận diện tháng:
 *   + Tháng 12 (month === 11): "snow" (tinh thể tuyết 6 cánh xoay nhẹ + hạt tuyết mịn)
 *   + Tháng 1, 2 (month === 0 || month === 1): "blossom" (cánh hoa đào hồng phấn lật 3D nhẹ)
 *   + Tháng 3..11: null (không kích hoạt)
 * - Tôn trọng prefers-reduced-motion: reduce, pointer-events: none, ẩn khi in (no-print),
 *   tự tạm dừng khi tab bị ẩn.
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

  function drawCrystalSnowflake(ctx, p) {
    ctx.save();
    ctx.translate(p.x, p.y);
    ctx.rotate(p.angle);
    ctx.globalAlpha = p.opacity;

    if (p.crystal) {
      const r = p.size;
      const bPos = r * 0.56;
      const bLen = r * 0.3;
      ctx.strokeStyle = "#93C5FD";
      ctx.lineWidth = Math.max(0.9, r * 0.14);
      ctx.lineCap = "round";
      ctx.shadowColor = "rgba(147, 197, 253, 0.45)";
      ctx.shadowBlur = 3;

      for (let k = 0; k < 6; k += 1) {
        ctx.save();
        ctx.rotate((k * Math.PI) / 3);
        ctx.beginPath();
        ctx.moveTo(0, 0);
        ctx.lineTo(0, -r);
        // Nhánh chữ V đối xứng tạo hình bông tuyết tinh tế
        ctx.moveTo(0, -bPos);
        ctx.lineTo(-bLen * 0.65, -bPos - bLen);
        ctx.moveTo(0, -bPos);
        ctx.lineTo(bLen * 0.65, -bPos - bLen);
        ctx.stroke();
        ctx.restore();
      }
      // Lõi trắng sáng ở tâm
      ctx.fillStyle = "#FFFFFF";
      ctx.beginPath();
      ctx.arc(0, 0, Math.max(1, r * 0.16), 0, Math.PI * 2);
      ctx.fill();
    } else {
      // Hạt tuyết mịn ở lớp nền tạo chiều sâu
      const grad = ctx.createRadialGradient(0, 0, 0, 0, 0, p.size);
      grad.addColorStop(0, "rgba(255, 255, 255, 0.95)");
      grad.addColorStop(0.55, "rgba(191, 219, 254, 0.72)");
      grad.addColorStop(1, "rgba(191, 219, 254, 0)");
      ctx.fillStyle = grad;
      ctx.beginPath();
      ctx.arc(0, 0, p.size, 0, Math.PI * 2);
      ctx.fill();
    }

    ctx.restore();
  }

  function drawPeachBlossomPetal(ctx, p) {
    ctx.save();
    ctx.translate(p.x, p.y);
    ctx.rotate(p.angle);
    // Hiệu ứng lật cánh hoa 3D mềm mại theo gió
    const flipScale = 0.45 + 0.55 * Math.abs(Math.cos(p.tilt));
    ctx.scale(1, flipScale);
    ctx.globalAlpha = p.opacity;

    const s = p.size;
    const grad = ctx.createLinearGradient(0, -s, 0, s);
    grad.addColorStop(0, p.colorLight);
    grad.addColorStop(0.65, p.colorMid);
    grad.addColorStop(1, p.colorDeep);

    ctx.fillStyle = grad;
    ctx.beginPath();
    // Hình cánh hoa đào mềm mại có khía nhẹ ở đầu cánh
    ctx.moveTo(0, s * 0.85);
    ctx.bezierCurveTo(-s * 0.95, s * 0.25, -s * 0.9, -s * 0.75, -s * 0.16, -s * 0.92);
    ctx.quadraticCurveTo(0, -s * 0.68, s * 0.16, -s * 0.92);
    ctx.bezierCurveTo(s * 0.9, -s * 0.75, s * 0.95, s * 0.25, 0, s * 0.85);
    ctx.closePath();
    ctx.fill();

    // Đường gân sáng mảnh trên cánh đào
    ctx.strokeStyle = "rgba(255, 255, 255, 0.45)";
    ctx.lineWidth = 0.6;
    ctx.beginPath();
    ctx.moveTo(0, s * 0.6);
    ctx.quadraticCurveTo(s * 0.08, 0, 0, -s * 0.48);
    ctx.stroke();

    ctx.restore();
  }

  function createParticles(mode, width, height) {
    const count =
      mode === "snow"
        ? Math.min(48, Math.max(22, Math.floor(width / 32)))
        : Math.min(34, Math.max(16, Math.floor(width / 44)));

    const blossomPalettes = [
      { light: "#FCE7F3", mid: "#F9A8D4", deep: "#F472B6" },
      { light: "#FFF1F2", mid: "#FDA4AF", deep: "#FB7185" },
      { light: "#FDF2F8", mid: "#FBCFE8", deep: "#EC4899" },
    ];

    const list = [];
    for (let i = 0; i < count; i += 1) {
      if (mode === "snow") {
        const isCrystal = i % 3 === 0;
        list.push({
          x: Math.random() * width,
          y: Math.random() * height,
          size: isCrystal ? 5.2 + Math.random() * 4.5 : 2.2 + Math.random() * 2.6,
          vy: isCrystal ? 0.55 + Math.random() * 0.75 : 0.4 + Math.random() * 0.8,
          vx: (Math.random() - 0.5) * 0.35,
          angle: Math.random() * Math.PI * 2,
          spin: (Math.random() - 0.5) * 0.015,
          driftPhase: Math.random() * Math.PI * 2,
          opacity: isCrystal ? 0.55 + Math.random() * 0.32 : 0.45 + Math.random() * 0.35,
          crystal: isCrystal,
        });
      } else {
        const pal = blossomPalettes[i % blossomPalettes.length];
        list.push({
          x: Math.random() * width,
          y: Math.random() * height,
          size: 5.5 + Math.random() * 4.2,
          vy: 0.65 + Math.random() * 0.85,
          vx: 0.25 + Math.random() * 0.55,
          angle: Math.random() * Math.PI * 2,
          spin: (Math.random() - 0.5) * 0.025,
          tilt: Math.random() * Math.PI * 2,
          tiltSpeed: 0.02 + Math.random() * 0.03,
          driftPhase: Math.random() * Math.PI * 2,
          opacity: 0.62 + Math.random() * 0.3,
          colorLight: pal.light,
          colorMid: pal.mid,
          colorDeep: pal.deep,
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
    document.body.appendChild(canvas);

    const ctx = typeof canvas.getContext === "function" ? canvas.getContext("2d") : null;
    if (!ctx) return true;

    let width = (canvas.width = window.innerWidth || 1280);
    let height = (canvas.height = window.innerHeight || 800);
    const particles = createParticles(mode, width, height);

    function handleResize() {
      width = canvas.width = window.innerWidth || 1280;
      height = canvas.height = window.innerHeight || 800;
    }
    window.addEventListener("resize", handleResize, { passive: true });

    let rafId = null;
    let lastFrameTs = 0;
    const FRAME_INTERVAL_MS = 33; // ~30fps đủ mượt cho tuyết rơi nền, giảm 50% tải CPU/GPU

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
        p.driftPhase += mode === "snow" ? 0.01 : 0.018;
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

        if (mode === "snow") {
          drawCrystalSnowflake(ctx, p);
        } else {
          drawPeachBlossomPetal(ctx, p);
        }
      }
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
    if (typeof document.addEventListener === "function") {
      document.addEventListener("visibilitychange", handleVisibilityChange);
    }

    if (typeof window.requestAnimationFrame === "function" && !document.hidden) {
      rafId = window.requestAnimationFrame(drawFrame);
    }

    window.__httpsSnowfallStop = function () {
      if (rafId !== null && typeof window.cancelAnimationFrame === "function") {
        window.cancelAnimationFrame(rafId);
      }
      window.removeEventListener("resize", handleResize);
      if (typeof document.removeEventListener === "function") {
        document.removeEventListener("visibilitychange", handleVisibilityChange);
      }
      if (canvas.parentNode) canvas.parentNode.removeChild(canvas);
    };

    return true;
  }

  if (typeof window !== "undefined") {
    window.getSeasonalEffectMode = getSeasonalEffectMode;
    window.isDecemberSnowfallActive = isDecemberSnowfallActive;
    window.initDecemberSnowfall = initDecemberSnowfall;
  }

  if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", () => initDecemberSnowfall());
    } else {
      initDecemberSnowfall();
    }
  }
})();
