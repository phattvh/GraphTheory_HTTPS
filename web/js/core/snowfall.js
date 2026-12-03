/**
 * Hiệu ứng tuyết rơi mùa Giáng sinh (chỉ kích hoạt trong Tháng 12).
 * File: web/js/core/snowfall.js
 * - Tự động kiểm tra tháng hiện tại (getMonth() === 11 -> Tháng 12).
 * - Tôn trọng prefers-reduced-motion: reduce, không chặn thao tác (pointer-events: none),
 *   ẩn khi in PDF (class no-print), tự tạm dừng khi ẩn tab trình duyệt.
 */
(function () {
  "use strict";

  function isDecemberSnowfallActive(now) {
    const d = now instanceof Date ? now : new Date();
    return d.getMonth() === 11;
  }

  function prefersReducedMotion() {
    if (typeof window === "undefined" || typeof window.matchMedia !== "function") {
      return false;
    }
    return Boolean(window.matchMedia("(prefers-reduced-motion: reduce)").matches);
  }

  function initDecemberSnowfall(now) {
    if (typeof document === "undefined" || typeof window === "undefined") return false;
    if (!isDecemberSnowfallActive(now)) return false;
    if (prefersReducedMotion()) return false;
    if (document.getElementById("https-snowfall-canvas")) return true;

    const canvas = document.createElement("canvas");
    canvas.id = "https-snowfall-canvas";
    canvas.className = "no-print";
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
    const flakeCount = Math.min(60, Math.max(28, Math.floor(width / 26)));

    const flakes = [];
    for (let i = 0; i < flakeCount; i += 1) {
      flakes.push({
        x: Math.random() * width,
        y: Math.random() * height,
        r: 1.8 + Math.random() * 2.8,
        vy: 0.55 + Math.random() * 1.15,
        vx: (Math.random() - 0.5) * 0.45,
        driftPhase: Math.random() * Math.PI * 2,
        opacity: 0.45 + Math.random() * 0.4,
      });
    }

    function handleResize() {
      width = canvas.width = window.innerWidth || 1280;
      height = canvas.height = window.innerHeight || 800;
    }
    window.addEventListener("resize", handleResize, { passive: true });

    let rafId = null;
    function drawFrame() {
      if (document.hidden) {
        rafId = window.requestAnimationFrame(drawFrame);
        return;
      }
      ctx.clearRect(0, 0, width, height);
      for (let i = 0; i < flakes.length; i += 1) {
        const f = flakes[i];
        f.driftPhase += 0.012;
        f.y += f.vy;
        f.x += f.vx + Math.sin(f.driftPhase) * 0.35;

        if (f.y > height + 6) {
          f.y = -6;
          f.x = Math.random() * width;
        }
        if (f.x > width + 6) f.x = -6;
        if (f.x < -6) f.x = width + 6;

        ctx.beginPath();
        ctx.arc(f.x, f.y, f.r, 0, Math.PI * 2);
        // Màu xanh băng nhạt có viền trắng để thấy rõ trên cả nền sáng và nền tối
        ctx.fillStyle = `rgba(147, 197, 253, ${f.opacity.toFixed(2)})`;
        ctx.fill();
        ctx.lineWidth = 0.6;
        ctx.strokeStyle = `rgba(255, 255, 255, ${Math.min(1, f.opacity + 0.15).toFixed(2)})`;
        ctx.stroke();
      }
      rafId = window.requestAnimationFrame(drawFrame);
    }

    if (typeof window.requestAnimationFrame === "function") {
      rafId = window.requestAnimationFrame(drawFrame);
    }

    window.__httpsSnowfallStop = function () {
      if (rafId !== null && typeof window.cancelAnimationFrame === "function") {
        window.cancelAnimationFrame(rafId);
      }
      window.removeEventListener("resize", handleResize);
      if (canvas.parentNode) canvas.parentNode.removeChild(canvas);
    };

    return true;
  }

  if (typeof window !== "undefined") {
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
