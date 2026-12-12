/**
 * Lop micro-motion GSAP theo chuan Operate-mode cho HTTPS Exam Scheduler.
 * - Chi dung thuoc tinh GPU-composited (x, y, scale, opacity).
 * - Bao ve toan bo animation trong gsap.matchMedia() cho prefers-reduced-motion: no-preference.
 * - An toan tuyet doi khi chay trong moi truong khong co window.gsap (Node vm test).
 */

(function initHttpsMotionModule() {
  function getGsapInstance() {
    if (
      typeof window !== "undefined" &&
      window.gsap &&
      typeof window.gsap.matchMedia === "function"
    ) {
      return window.gsap;
    }
    return null;
  }

  function killModalTweens(modalEl) {
    const gsap = getGsapInstance();
    if (!gsap || !modalEl) return;
    if (modalEl.firstElementChild) {
      gsap.killTweensOf(modalEl.firstElementChild);
      gsap.set(modalEl.firstElementChild, { clearProps: "transform,opacity" });
    }
    gsap.killTweensOf(modalEl);
  }

  function animateModalOpen(modalEl) {
    const gsap = getGsapInstance();
    if (!gsap || !modalEl || !modalEl.firstElementChild) return;
    const panel = modalEl.firstElementChild;
    killModalTweens(modalEl);

    const mm = gsap.matchMedia();
    mm.add("(prefers-reduced-motion: no-preference)", () => {
      gsap.fromTo(
        panel,
        { y: 8, scale: 0.985, opacity: 0 },
        {
          y: 0,
          scale: 1,
          opacity: 1,
          duration: 0.16,
          ease: "power2.out",
          overwrite: true,
          clearProps: "transform,opacity",
          onComplete: () => {
            if (typeof mm.kill === "function") mm.kill();
          },
        }
      );
    });
  }

  function animatePanelSwitch(panelEl) {
    const gsap = getGsapInstance();
    if (!gsap || !panelEl) return;

    const mm = gsap.matchMedia();
    mm.add("(prefers-reduced-motion: no-preference)", () => {
      gsap.fromTo(
        panelEl,
        { y: 6, opacity: 0 },
        {
          y: 0,
          opacity: 1,
          duration: 0.16,
          ease: "power2.out",
          overwrite: true,
          clearProps: "transform,opacity",
          onComplete: () => {
            if (typeof mm.kill === "function") mm.kill();
          },
        }
      );
    });
  }

  function runStaggeredEntrance(gsap, targets, vars) {
    const validTargets = (targets || []).filter(Boolean);
    if (validTargets.length === 0) return;
    const opts = vars || {};
    gsap.fromTo(
      validTargets,
      {
        y: typeof opts.y === "number" ? opts.y : 8,
        scale: typeof opts.scale === "number" ? opts.scale : 1,
        opacity: 0,
      },
      {
        y: 0,
        scale: 1,
        opacity: 1,
        duration: typeof opts.duration === "number" ? opts.duration : 0.24,
        stagger: typeof opts.stagger === "number" ? opts.stagger : 0,
        ease: "power2.out",
        overwrite: true,
        clearProps: "transform,opacity",
      }
    );
  }

  function initPageMotion() {
    const gsap = getGsapInstance();
    if (!gsap || typeof document === "undefined") return;

    const mm = gsap.matchMedia();
    mm.add("(prefers-reduced-motion: no-preference)", () => {
      // 1. index.html (#tab-crud): hieu ung vao trang cho panel CRUD dang hien thi
      const crudTab = document.getElementById("tab-crud");
      if (crudTab) {
        const activePanels = Array.from(
          crudTab.querySelectorAll('[id^="crud-panel-"]')
        ).filter((el) => !el.classList.contains("hidden"));
        runStaggeredEntrance(gsap, activePanels, { y: 8, duration: 0.24 });
      }

      // 2. graph.html (#tab-graph): cac khoi cong cu, khung do thi va inspector
      const graphTab = document.getElementById("tab-graph");
      if (graphTab) {
        const graphToolbar = graphTab.querySelector(":scope > div.bg-white");
        const graphShell = document.getElementById("cytoscape-container-shell");
        const inspectorCard = graphTab.querySelector(".lg\\:col-span-4 > div.bg-white");
        runStaggeredEntrance(gsap, [graphToolbar, graphShell, inspectorCard], {
          y: 8,
          duration: 0.24,
          stagger: 0.04,
        });
      }

      // 3. calendar.html (#tab-calendar): thanh cong cu & khung FullCalendar
      const calendarTab = document.getElementById("tab-calendar");
      if (calendarTab) {
        const calToolbar = calendarTab.querySelector(":scope > div.bg-white");
        const calShell = document.getElementById("admin-fullcalendar-shell");
        runStaggeredEntrance(gsap, [calToolbar, calShell], {
          y: 8,
          duration: 0.24,
          stagger: 0.05,
        });
      }

      // 4. stats.html (#tab-stats): 4 the KPI + 2 card bieu do Chart.js
      const statsTab = document.getElementById("tab-stats");
      if (statsTab) {
        const statsCards = Array.from(
          statsTab.querySelectorAll(":scope > .grid > div.bg-white")
        );
        runStaggeredEntrance(gsap, statsCards, {
          y: 8,
          duration: 0.24,
          stagger: 0.04,
        });
      }

      // 5. student.html (#student-main-content): banner, danh sach mon thi va lich tuan
      const studentMain = document.getElementById("student-main-content");
      if (studentMain) {
        const banner = studentMain.querySelector(":scope > div.bg-white");
        const examListCard = studentMain.querySelector(
          ":scope > div.grid > section:not(#student-fullcalendar-shell)"
        );
        const studentCalShell = document.getElementById("student-fullcalendar-shell");
        runStaggeredEntrance(gsap, [banner, examListCard, studentCalShell], {
          y: 8,
          duration: 0.24,
          stagger: 0.05,
        });
      }

      // 6. login.html (#login-card): the dang nhap (khong tween node-float hay pupil)
      const loginCard = document.getElementById("login-card");
      if (loginCard) {
        runStaggeredEntrance(gsap, [loginCard], {
          y: 10,
          scale: 0.99,
          duration: 0.28,
        });
      }
    });
  }

  if (typeof window !== "undefined") {
    window.httpsMotion = {
      animateModalOpen,
      animatePanelSwitch,
      killModalTweens,
    };
  }

  if (typeof document !== "undefined") {
    if (document.readyState === "loading") {
      document.addEventListener("DOMContentLoaded", initPageMotion);
    } else {
      initPageMotion();
    }
  }
})();
