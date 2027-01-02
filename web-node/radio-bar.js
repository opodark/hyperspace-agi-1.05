// SPDX-License-Identifier: Apache-2.0
// 00MESH AI Poetry Radio — Slim 24/7 Live-Sync Top Banner
// Style: exact www.zerozerocomputer.it identity (#07080A, #C6F432, JetBrains Mono)
(() => {
  const MANIFEST_URL = '/radio/manifest.json';
  const AUDIO_PREFIX = 'https://www.zerozerocomputer.it/radio/';

  let allTracks = [];
  let tracks = [];
  let totalDur = 0;
  let audio = new Audio();
  audio.preload = 'none';
  let curIdx = 0;
  let isLive = true;

  // Build slim top banner DOM
  const bar = document.createElement('div');
  bar.id = 'mesh-radio-bar';
  bar.setAttribute('role', 'region');
  bar.setAttribute('aria-label', '00MESH AI Poetry Radio Live 24/7');
  bar.innerHTML = `
    <div class="mr-inner">
      <div class="mr-left">
        <span class="mr-live"><span class="mr-dot"></span>ON AIR</span>
        <span class="mr-label">00MESH RADIO</span>
        <span class="mr-sep">·</span>
        <span class="mr-track" id="mr-track">Caricamento palinsesto 24/7...</span>
      </div>
      <div class="mr-controls">
        <select id="mr-genre" class="mr-select" title="Filtra per genere" aria-label="Seleziona genere musicale">
          <option value="all">Tutti i generi</option>
        </select>
        <span class="mr-nodes" id="mr-nodes" title="Nodi attivi su mesh.zerozerocomputer.it">● … nodi</span>
        <a href="https://www.zerozerocomputer.it/v106/download.html" target="_blank" rel="noopener" class="mr-full" title="Download installer nativi v1.06">v1.06 .dmg/.exe</a>
        <button id="mr-play" class="mr-btn mr-btn-play" title="Play / Pausa Live" aria-label="Play o pausa radio">▶</button>
        <button id="mr-next" class="mr-btn" title="Brano successivo (shuffle)" aria-label="Prossimo brano">⏭</button>
        <button id="mr-mute" class="mr-btn" title="Muto" aria-label="Attiva o disattiva audio">🔊</button>
        <a href="/radio/index.html" target="_blank" rel="noopener" class="mr-full" title="Apri Synesthesia WebRadio Player completo">🌀 Synesthesia ↗</a>
      </div>
    </div>
    <div class="mr-progress"><div class="mr-progress-fill" id="mr-progress-fill"></div></div>
  `;
  document.body.prepend(bar);

  const trackEl = bar.querySelector('#mr-track');
  const genreSel = bar.querySelector('#mr-genre');
  const playBtn = bar.querySelector('#mr-play');
  const nextBtn = bar.querySelector('#mr-next');
  const muteBtn = bar.querySelector('#mr-mute');
  const fillEl = bar.querySelector('#mr-progress-fill');

  function liveSlot() {
    if (!tracks.length || totalDur <= 0) return { idx: 0, offset: 0 };
    let pos = (Date.now() / 1000) % totalDur;
    for (let i = 0; i < tracks.length; i++) {
      const d = Number(tracks[i].duration_s) || 1;
      if (pos < d) return { idx: i, offset: pos };
      pos -= d;
    }
    return { idx: 0, offset: 0 };
  }

  function renderTrack(t) {
    if (!t) return;
    const lang = (t.language || '').toUpperCase();
    const genre = (t.genre || '').toUpperCase();
    trackEl.textContent = `${t.title}  [${genre}${lang ? ' · ' + lang : ''}]`;
  }

  function loadAndPlay(idx, offsetSec, autoplay) {
    if (!tracks.length) return;
    curIdx = ((idx % tracks.length) + tracks.length) % tracks.length;
    const t = tracks[curIdx];
    renderTrack(t);
    const nextUrl = AUDIO_PREFIX + t.audio_url;
    if (audio.src !== new URL(nextUrl, window.location.href).href) {
      audio.src = nextUrl;
    }
    const seekOnce = () => {
      if (offsetSec > 0 && isFinite(audio.duration) && offsetSec < audio.duration) {
        try { audio.currentTime = offsetSec; } catch (_) {}
      }
      audio.removeEventListener('loadedmetadata', seekOnce);
    };
    audio.addEventListener('loadedmetadata', seekOnce);
    if (autoplay) {
      // Call play() synchronously inside the user-gesture click handler (Safari/Chrome autoplay rule!)
      const p = audio.play();
      if (p && typeof p.catch === 'function') {
        p.catch((err) => {
          trackEl.textContent = `Audio bloccato o non trovato: ${err.message || err}`;
        });
      }
    }
  }

  playBtn.addEventListener('click', () => {
    if (!tracks.length) return;
    if (audio.paused) {
      if (isLive) {
        const slot = liveSlot();
        loadAndPlay(slot.idx, slot.offset, true);
      } else {
        audio.play().catch(() => {});
      }
      localStorage.setItem('mr_playing', '1');
    } else {
      audio.pause();
      localStorage.setItem('mr_playing', '0');
    }
  });

  nextBtn.addEventListener('click', () => {
    if (!tracks.length) return;
    isLive = false;
    const rnd = Math.floor(Math.random() * tracks.length);
    loadAndPlay(rnd, 0, true);
  });

  muteBtn.addEventListener('click', () => {
    audio.muted = !audio.muted;
    muteBtn.textContent = audio.muted ? '🔇' : '🔊';
  });

  audio.addEventListener('play', () => {
    playBtn.textContent = '⏸';
    bar.classList.add('is-playing');
  });

  audio.addEventListener('pause', () => {
    playBtn.textContent = '▶';
    bar.classList.remove('is-playing');
  });

  audio.addEventListener('ended', () => {
    if (isLive) {
      const slot = liveSlot();
      loadAndPlay(slot.idx, slot.offset, true);
    } else {
      loadAndPlay(curIdx + 1, 0, true);
    }
  });

  audio.addEventListener('timeupdate', () => {
    const dur = audio.duration || 1;
    fillEl.style.width = `${Math.min(100, (audio.currentTime / dur) * 100)}%`;
  });

  // Load manifest and display current live track immediately
  fetch(MANIFEST_URL)
    .then(r => r.json())
    .then(data => {
      allTracks = data.tracks || [];
      tracks = [...allTracks];
      totalDur = tracks.reduce((sum, t) => sum + (Number(t.duration_s) || 0), 0);
      if (genreSel) {
        const rawGenres = [...new Set(allTracks.map(t => (t.genre || 'other').toLowerCase()))];
        const priority = ['acid', 'reggae', 'hiphop', 'trap', 'electronic'];
        const genres = [
          ...priority.filter(g => rawGenres.includes(g)),
          ...rawGenres.filter(g => !priority.includes(g)).sort(),
        ];
        genres.forEach(g => {
          const opt = document.createElement('option');
          opt.value = g;
          opt.textContent = g === 'acid' ? '★ ACID' : g.toUpperCase();
          genreSel.appendChild(opt);
        });
        genreSel.addEventListener('change', () => {
          const val = genreSel.value;
          tracks = val === 'all' ? [...allTracks] : allTracks.filter(t => (t.genre || '').toLowerCase() === val);
          if (!tracks.length) tracks = [...allTracks];
          totalDur = tracks.reduce((sum, t) => sum + (Number(t.duration_s) || 0), 0);
          const s = liveSlot();
          loadAndPlay(s.idx, s.offset, !audio.paused);
        });
      }
      if (!tracks.length) {
        trackEl.textContent = 'Nessuna traccia in palinsesto';
        return;
      }
      const slot = liveSlot();
      renderTrack(tracks[slot.idx]);
      // Show live bar progress even before hitting play
      setInterval(() => {
        if (audio.paused && isLive) {
          const s = liveSlot();
          renderTrack(tracks[s.idx]);
          const d = Number(tracks[s.idx].duration_s) || 1;
          fillEl.style.width = `${Math.min(100, (s.offset / d) * 100)}%`;
        }
      }, 2000);
    })
    .catch(() => {
      trackEl.textContent = 'Radio offline (avvia da server locale o carica /radio/)';
    });

  // Zero-cost Live Node Status pill from public topology endpoint
  const nodesEl = bar.querySelector('#mr-nodes');
  if (nodesEl) {
    fetch('https://mesh.zerozerocomputer.it/web/topology')
      .then(r => r.json())
      .then(d => {
        const list = d.nodes || d.active_nodes || [];
        const n = Array.isArray(list) ? list.length : (d.count || 0);
        nodesEl.textContent = `● ${n} nodi`;
        nodesEl.style.color = n > 0 ? '#C6F432' : '#f59e0b';
      })
      .catch(() => {
        nodesEl.textContent = '● mesh';
      });
  }
})();
