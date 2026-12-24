// SPDX-License-Identifier: Apache-2.0
/* ============================================================
   app.js — Vanilla JS, zero dipendenze
   1) Navbar active-link highlighting
   2) RAM calculator (#ram-slider)
   3) Reveal-on-scroll (IntersectionObserver)
   4) Copy-to-clipboard on <pre> blocks
   ============================================================ */

(() => {
  "use strict";

  /* ----------------------------------------------------------
     1. Navbar: evidenzia il link attivo in base all'URL
     ---------------------------------------------------------- */
  function initActiveNav() {
    const navLinks = document.querySelectorAll("nav a[href]");
    if (!navLinks.length) return;

    const currentPath = window.location.pathname.replace(/\/+$/, "") || "/";
    const currentHash = window.location.hash;

    function highlight() {
      navLinks.forEach((link) => {
        const href = link.getAttribute("href");
        let isActive = false;

        if (href.startsWith("#")) {
          // Link hash: attivo se corrisponde all'hash corrente
          isActive = currentHash === href && href !== "#";
        } else {
          // Link di pagina: confronto normalizzato del path
          const linkPath = new URL(href, window.location.origin)
            .pathname
            .replace(/\/+$/, "") || "/";

          if (href.endsWith("/") || href === "#") {
            isActive = currentPath === linkPath;
          } else {
            isActive = currentPath === linkPath || currentPath.startsWith(linkPath + "/");
          }
        }

        link.classList.toggle("active", isActive);
        link.setAttribute(
          "aria-current",
          isActive ? "page" : "false"
        );
      });
    }

    highlight();
    window.addEventListener("hashchange", highlight);
    window.addEventListener("popstate", highlight);
  }

  /* ----------------------------------------------------------
     2. Calcolatore RAM → suggerisce il Micro-LLM v1.06
     ---------------------------------------------------------- */
  function initRamCalculator() {
    const slider = document.getElementById("ram-slider");
    if (!slider) return;

    // Wrapper / output container
    let output = document.getElementById("ram-result");
    if (!output) {
      output = document.createElement("div");
      output.id = "ram-result";
      output.setAttribute("role", "status");
      output.setAttribute("aria-live", "polite");
      output.style.cssText =
        "margin-top:.75rem;padding:1rem;border-radius:.5rem;" +
        "font-size:1.05rem;line-height:1.6;transition:background .3s,color .3s";
      slider.parentElement.insertBefore(output, slider.nextSibling);
    }

    // Etichetta corrente del valore
    let ramLabel = document.getElementById("ram-value");
    if (!ramLabel) {
      ramLabel = document.createElement("span");
      ramLabel.id = "ram-value";
      ramLabel.setAttribute("aria-hidden", "true");
      ramLabel.style.cssText =
        "display:inline-block;min-width:3.5rem;text-align:center;" +
        "font-weight:700;font-size:1.2rem;margin-left:.5rem";
      slider.parentElement.insertBefore(ramLabel, output);
    }

    const models = [
      {
        min: 8,
        name: "Gemma 4 E2B",
        desc: "Il tuo sistema ha ≥ 8 GB di RAM — puoi eseguire Gemma 4 E2B per la massima qualità.",
        color: "#16a34a",
        bg: "#f0fdf4",
      },
      {
        min: 6,
        name: "Qwen3-1.7B",
        desc: "Con 6–8 GB di RAM il compromesso ideale è Qwen3-1.7B: buone prestazioni con consumo moderato.",
        color: "#ca8a04",
        bg: "#fefce8",
      },
      {
        min: 0,
        name: "Gemma-3-1B",
        desc: "Con < 6 GB di RAM scegli Gemma-3-1B: leggero e veloce per sistemi con risorse limitate.",
        color: "#dc2626",
        bg: "#fef2f2",
      },
    ];

    function update() {
      const gb = Number(slider.value);
      ramLabel.textContent = `${gb} GB`;

      const match = models.find((m) => gb >= m.min);

      output.innerHTML = "";

      const title = document.createElement("strong");
      title.textContent = `→ ${match.name}`;
      title.style.color = match.color;

      const desc = document.createElement("p");
      desc.textContent = match.desc;
      desc.style.margin = ".35rem 0 0";

      output.appendChild(title);
      output.appendChild(desc);
      output.style.background = match.bg;
      output.style.borderLeft = `4px solid ${match.color}`;
    }

    // Assicuriamoci che il range sia sensato
    if (!slider.min) slider.min = "2";
    if (!slider.max) slider.max = "32";
    if (!slider.step) slider.step = "1";

    slider.addEventListener("input", update);
    update(); // stato iniziale
  }

  /* ----------------------------------------------------------
     3. Reveal-on-scroll con IntersectionObserver
     ---------------------------------------------------------- */
  function initRevealOnScroll() {
    const targets = document.querySelectorAll(
      "[data-reveal], .reveal, section > article, .card"
    );
    if (!targets.length) return;

    // Inietta stili di animazione (una sola volta)
    if (!document.getElementById("reveal-styles")) {
      const style = document.createElement("style");
      style.id = "reveal-styles";
      style.textContent = `
        .js-reveal {
          opacity: 0;
          transform: translateY(2rem);
          transition: opacity .6s cubic-bezier(.22,1,.36,1),
                      transform .6s cubic-bezier(.22,1,.36,1);
        }
        .js-reveal.is-visible {
          opacity: 1;
          transform: translateY(0);
        }
        @media (prefers-reduced-motion: reduce) {
          .js-reveal {
            opacity: 1;
            transform: none;
            transition: none;
          }
        }
      `;
      document.head.appendChild(style);
    }

    // Aggiunge classe di partenza
    targets.forEach((el) => el.classList.add("js-reveal"));

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            entry.target.classList.add("is-visible");
            observer.unobserve(entry.target); // anima una sola volta
          }
        });
      },
      { threshold: 0.12 }
    );

    targets.forEach((el) => observer.observe(el));
  }

  /* ----------------------------------------------------------
     4. Copy-to-clipboard sui blocchi <pre>
     ---------------------------------------------------------- */
  function initCopyButtons() {
    const blocks = document.querySelectorAll("pre");
    if (!blocks.length) return;

    // Stili inline per il pulsante (zero CSS esterno)
    const btnStyle = `
      position:absolute;top:.4rem;right:.4rem;padding:.3rem .65rem;
      font-size:.78rem;font-family:inherit;border:1px solid rgba(255,255,255,.2);
      border-radius:.35rem;background:rgba(255,255,255,.1);color:#e2e8f0;
      cursor:pointer;opacity:0;transition:opacity .2s,background .2s;z-index:1;
    `;

    blocks.forEach((pre) => {
      // Posizionamento relativo sul wrapper
      if (getComputedStyle(pre).position === "static") {
        pre.style.position = "relative";
      }

      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "copy-btn";
      btn.textContent = "Copia";
      btn.setAttribute("aria-label", "Copia il contenuto del blocco di codice");
      btn.style.cssText = btnStyle;

      // Mostra il pulsante al passaggio sul <pre>
      pre.addEventListener("mouseenter", () => { btn.style.opacity = "1"; });
      pre.addEventListener("mouseleave", () => { btn.style.opacity = "0"; });
      pre.addEventListener("focusin",     () => { btn.style.opacity = "1"; });
      pre.addEventListener("focusout",    () => { btn.style.opacity = "0"; });

      // Su touch: sempre visibile
      if ("ontouchstart" in window) {
        btn.style.opacity = "1";
      }

      btn.addEventListener("click", async () => {
        const text = pre.textContent;
        try {
          await navigator.clipboard.writeText(text);
          btn.textContent = "✓ Copiato!";
          btn.style.background = "rgba(22,163,74,.8)";
          btn.style.borderColor = "rgba(22,163,74,.5)";
        } catch {
          // Fallback per contesti non-secure
          const ta = document.createElement("textarea");
          ta.value = text;
          ta.style.cssText = "position:fixed;left:-9999px";
          document.body.appendChild(ta);
          ta.select();
          document.execCommand("copy");
          document.body.removeChild(ta);
          btn.textContent = "✓ Copiato!";
          btn.style.background = "rgba(22,163,74,.8)";
        }

        setTimeout(() => {
          btn.textContent = "Copia";
          btn.style.background = "rgba(255,255,255,.1)";
          btn.style.borderColor = "rgba(255,255,255,.2)";
        }, 2000);
      });

      pre.appendChild(btn);
    });
  }

  /* ----------------------------------------------------------
     Bootstrap
     ---------------------------------------------------------- */
  function init() {
    initActiveNav();
    initRamCalculator();
    initRevealOnScroll();
    initCopyButtons();
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
