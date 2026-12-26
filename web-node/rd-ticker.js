// SPDX-License-Identifier: Apache-2.0
// 00MESH — Compact Autonomous R&D Dispatch Widget (with copyable code snippets)
(() => {
  const style = document.createElement('style');
  style.textContent = `
    #rd-dispatch {
      max-width: 1200px;
      margin: 22px auto;
      padding: 0 16px;
      font-family: 'Inter Tight', system-ui, sans-serif;
    }
    .rdd-card {
      background: #0E1013;
      border: 1px solid #23262B;
      border-radius: 14px;
      padding: 16px 18px;
      box-shadow: 0 12px 32px rgba(0,0,0,0.45);
    }
    .rdd-head {
      display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
      gap: 10px; margin-bottom: 12px;
      border-bottom: 1px solid #23262B; padding-bottom: 10px;
    }
    .rdd-title-row { display: flex; align-items: center; gap: 10px; }
    .rdd-tag {
      font-family: 'JetBrains Mono', monospace; font-size: 0.68rem; font-weight: 700;
      color: #07080A; background: #C6F432; padding: 2px 8px; border-radius: 999px;
      letter-spacing: 0.05em; text-transform: uppercase;
    }
    .rdd-heading { font-family: 'Unbounded', sans-serif; font-size: 0.92rem; color: #E8EAE3; margin: 0; }
    .rdd-tabs { display: flex; gap: 6px; flex-wrap: wrap; }
    .rdd-tab {
      font-family: 'JetBrains Mono', monospace; font-size: 0.72rem;
      background: #15181D; color: #9EA39A; border: 1px solid #23262B;
      border-radius: 6px; padding: 3px 9px; cursor: pointer;
    }
    .rdd-tab.active { border-color: #C6F432; color: #C6F432; background: rgba(198,244,50,0.1); }
    .rdd-body { display: grid; grid-template-columns: 1.1fr 1fr; gap: 14px; align-items: center; }
    @media (max-width: 780px) { .rdd-body { grid-template-columns: 1fr; } }
    .rdd-badge { font-family: 'JetBrains Mono', monospace; font-size: 0.7rem; color: #A99BFF; margin-bottom: 4px; }
    .rdd-item-title { font-weight: 700; color: #E8EAE3; font-size: 1rem; margin-bottom: 4px; }
    .rdd-summary { font-size: 0.88rem; color: #9EA39A; line-height: 1.48; margin: 0; }
    .rdd-code-wrap { position: relative; }
    .rdd-code {
      margin: 0; background: #07080A; border: 1px solid #23262B; border-radius: 10px;
      padding: 12px 14px; font-family: 'JetBrains Mono', monospace; font-size: 0.78rem;
      color: #C6F432; overflow-x: auto; line-height: 1.5;
    }
    .rdd-copy {
      position: absolute; top: 8px; right: 8px;
      font-family: 'JetBrains Mono', monospace; font-size: 0.66rem;
      background: #15181D; color: #E8EAE3; border: 1px solid #23262B;
      border-radius: 6px; padding: 3px 8px; cursor: pointer;
    }
    .rdd-copy:hover { border-color: #C6F432; color: #C6F432; }
  `;
  document.head.appendChild(style);

  const box = document.createElement('section');
  box.id = 'rd-dispatch';
  box.setAttribute('aria-label', 'Ultime scoperte R&D autonoma');
  box.innerHTML = `
    <div class="rdd-card">
      <div class="rdd-head">
        <div class="rdd-title-row">
          <span class="rdd-tag">R&amp;D LIVE</span>
          <h2 class="rdd-heading">Ultime Scoperte Autonome</h2>
        </div>
        <div class="rdd-tabs" id="rdd-tabs"></div>
      </div>
      <div class="rdd-body">
        <div>
          <div class="rdd-badge" id="rdd-badge">—</div>
          <div class="rdd-item-title" id="rdd-title">Caricamento...</div>
          <p class="rdd-summary" id="rdd-summary"></p>
        </div>
        <div class="rdd-code-wrap">
          <pre class="rdd-code" id="rdd-code"></pre>
          <button class="rdd-copy" id="rdd-copy" type="button">Copy</button>
        </div>
      </div>
    </div>
  `;

  // Insert right after the top radio banner (or top of body)
  const bar = document.getElementById('mesh-radio-bar');
  const main = document.querySelector('main') || document.querySelector('header');
  if (main && main.parentNode) {
    main.parentNode.insertBefore(box, main.nextSibling);
  } else if (bar && bar.parentNode) {
    bar.parentNode.insertBefore(box, bar.nextSibling);
  } else {
    document.body.prepend(box);
  }

  let items = [];
  let cur = 0;

  function show(i) {
    if (!items.length) return;
    cur = ((i % items.length) + items.length) % items.length;
    const it = items[cur];
    box.querySelector('#rdd-badge').textContent = it.badge;
    box.querySelector('#rdd-title').textContent = it.title;
    box.querySelector('#rdd-summary').textContent = it.summary;
    box.querySelector('#rdd-code').textContent = it.code;
    box.querySelectorAll('.rdd-tab').forEach((btn, idx) => {
      btn.classList.toggle('active', idx === cur);
    });
  }

  box.querySelector('#rdd-copy').addEventListener('click', () => {
    const txt = box.querySelector('#rdd-code').textContent || '';
    navigator.clipboard?.writeText(txt).then(() => {
      const b = box.querySelector('#rdd-copy');
      b.textContent = 'Copied!';
      setTimeout(() => { b.textContent = 'Copy'; }, 1400);
    }).catch(() => {});
  });

  fetch('rd-feed.json')
    .then(r => r.json())
    .then(data => {
      items = data.items || [];
      const tabs = box.querySelector('#rdd-tabs');
      items.forEach((_, idx) => {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'rdd-tab';
        b.textContent = `0${idx + 1}`;
        b.onclick = () => show(idx);
        tabs.appendChild(b);
      });
      show(0);
    })
    .catch(() => {
      box.querySelector('#rdd-title').textContent = 'Feed R&D non disponibile';
    });
})();
