/* Umbrella PDF Engine — couche UI moderne (v3.1)
 * Sidebar rétractable, thème clair/sombre, animations, raccourcis, jobs avec progression, outils avancés. */
(function () {
  'use strict';
  var root = document.documentElement;
  var store = {
    get: function (k) { try { return localStorage.getItem(k); } catch (e) { return null; } },
    set: function (k, v) { try { localStorage.setItem(k, v); } catch (e) { /* stockage indisponible */ } }
  };
  var $ = function (s, c) { return (c || document).querySelector(s); };
  var $$ = function (s, c) { return Array.prototype.slice.call((c || document).querySelectorAll(s)); };
  var isMobile = function () { return window.innerWidth <= 720; };
  var api = function () { return (typeof BASE_URL !== 'undefined' && BASE_URL) ? BASE_URL : location.origin; };
  var esc = function (t) { var d = document.createElement('div'); d.textContent = t == null ? '' : String(t); return d.innerHTML; };

  /* ---------- Thème ---------- */
  function applyTheme(t) {
    root.setAttribute('data-theme', t);
    var m = $('meta[name="theme-color"]'); if (m) m.setAttribute('content', t === 'dark' ? '#0f0813' : '#311038');
    var ico = $('.umb-theme-ico'); if (ico) ico.className = 'fa ' + (t === 'dark' ? 'fa-sun' : 'fa-moon') + ' umb-theme-ico';
  }
  function toggleTheme() { var t = root.getAttribute('data-theme') === 'dark' ? 'light' : 'dark'; store.set('umb-theme', t); applyTheme(t); }

  /* ---------- Sidebar rétractable ---------- */
  var sidebar, toggleBtn, tip;
  function setCollapsed(c) {
    root.classList.toggle('sb-collapsed', c);
    store.set('umb-sb', c ? '1' : '0');
    if (toggleBtn) { toggleBtn.setAttribute('aria-expanded', String(!c)); toggleBtn.title = c ? 'Agrandir le menu (Ctrl+B)' : 'Réduire le menu (Ctrl+B)'; }
    hideTip();
  }
  function toggleSidebar() { if (!isMobile()) setCollapsed(!root.classList.contains('sb-collapsed')); }
  function showTip(el) {
    if (!root.classList.contains('sb-collapsed') || isMobile()) return;
    var r = el.getBoundingClientRect();
    tip.textContent = el.getAttribute('data-tip') || '';
    tip.style.left = (r.right + 12) + 'px';
    tip.style.top = (r.top + r.height / 2 - 16) + 'px';
    tip.classList.add('show');
  }
  function hideTip() { if (tip) tip.classList.remove('show'); }

  function initSidebar() {
    sidebar = $('.sidebar'); if (!sidebar) return;
    toggleBtn = document.createElement('button');
    toggleBtn.className = 'sb-toggle'; toggleBtn.type = 'button';
    toggleBtn.setAttribute('aria-label', 'Réduire ou agrandir le menu');
    toggleBtn.innerHTML = '<i class="fa fa-chevron-left"></i>';
    toggleBtn.addEventListener('click', toggleSidebar);
    sidebar.appendChild(toggleBtn);

    var mini = document.createElement('button');
    mini.className = 'sb-search-mini'; mini.type = 'button'; mini.title = 'Rechercher (Ctrl+K)';
    mini.innerHTML = '<i class="fa fa-search"></i>';
    mini.addEventListener('click', focusSearch);
    var sw = $('.search-wrapper', sidebar); if (sw) sw.insertAdjacentElement('afterend', mini);

    tip = document.createElement('div'); tip.className = 'umb-tip'; document.body.appendChild(tip);
    $$('.action-btn', sidebar).forEach(function (b) {
      var label = b.textContent.replace(/\s+/g, ' ').trim();
      b.setAttribute('data-tip', label); b.setAttribute('aria-label', label);
      b.addEventListener('mouseenter', function () { showTip(b); });
      b.addEventListener('mouseleave', hideTip);
      b.addEventListener('focus', function () { showTip(b); });
      b.addEventListener('blur', hideTip);
    });
    $$('.accordion-item').forEach(function (el, i) { el.style.setProperty('--i', i); });
    var nav = $('.nav-container'); if (nav) nav.addEventListener('scroll', hideTip, { passive: true });

    // Les options (compression, OCR) ont besoin de place : on déplie le menu quand elles apparaissent.
    ['compressOptions', 'ocrOptions'].forEach(function (id) {
      var el = document.getElementById(id); if (!el) return;
      new MutationObserver(function () {
        if (el.style.display !== 'none' && root.classList.contains('sb-collapsed') && !isMobile()) setCollapsed(false);
      }).observe(el, { attributes: true, attributeFilter: ['style'] });
    });
    setCollapsed(root.classList.contains('sb-collapsed'));
  }
  function focusSearch() {
    if (root.classList.contains('sb-collapsed') && !isMobile()) setCollapsed(false);
    if (isMobile() && sidebar && !sidebar.classList.contains('open')) { var mt = document.getElementById('menuToggle'); if (mt) mt.click(); }
    setTimeout(function () { var s = document.getElementById('toolSearch'); if (s) { s.focus(); s.select(); } }, 260);
  }

  /* ---------- Barre du haut ---------- */
  function initTopbar() {
    var bar = document.createElement('div'); bar.className = 'umb-topbar';
    bar.innerHTML =
      '<button class="umb-chip" type="button" id="umbSearchChip" title="Rechercher un outil"><i class="fa fa-search"></i><kbd>Ctrl K</kbd></button>' +
      '<button class="umb-chip" type="button" id="umbThemeBtn" title="Changer de thème" aria-label="Changer de thème"><i class="fa fa-moon umb-theme-ico"></i></button>';
    document.body.appendChild(bar);
    $('#umbThemeBtn').addEventListener('click', toggleTheme);
    $('#umbSearchChip').addEventListener('click', focusSearch);
    applyTheme(root.getAttribute('data-theme') || 'light');
  }

  /* ---------- Ripple + raccourcis + drag & drop global ---------- */
  function initEffects() {
    document.addEventListener('click', function (e) {
      var t = e.target.closest && e.target.closest('.action-btn,.action-btn-full,.download-btn,.umb-chip');
      if (!t || t.classList.contains('sb-toggle')) return;
      var r = t.getBoundingClientRect(), s = Math.max(r.width, r.height), span = document.createElement('span');
      span.className = 'umb-ripple';
      span.style.cssText = 'width:' + s + 'px;height:' + s + 'px;left:' + (e.clientX - r.left - s / 2) + 'px;top:' + (e.clientY - r.top - s / 2) + 'px';
      if (getComputedStyle(t).position === 'static') t.style.position = 'relative';
      t.appendChild(span); setTimeout(function () { span.remove(); }, 650);
    });
    document.addEventListener('keydown', function (e) {
      var k = (e.key || '').toLowerCase();
      if ((e.ctrlKey || e.metaKey) && k === 'b') { e.preventDefault(); toggleSidebar(); }
      else if ((e.ctrlKey || e.metaKey) && k === 'k') { e.preventDefault(); focusSearch(); }
      else if (k === 'escape') { var d = $('#umbDialog'); if (d && d.style.display === 'flex') closeDialog(); }
    });

    var overlay = document.createElement('div'); overlay.id = 'umbDropOverlay';
    overlay.innerHTML = '<div><i class="fa fa-cloud-upload-alt"></i><br>Déposez vos fichiers pour les importer</div>';
    document.body.appendChild(overlay);
    var depth = 0, dz = document.getElementById('dropzone'), input = document.getElementById('fileInput');
    var hasFiles = function (e) { return e.dataTransfer && Array.prototype.indexOf.call(e.dataTransfer.types || [], 'Files') >= 0; };
    window.addEventListener('dragenter', function (e) { if (!hasFiles(e)) return; depth++; overlay.classList.add('on'); if (dz) dz.classList.add('is-dragover'); });
    window.addEventListener('dragleave', function (e) { if (!hasFiles(e)) return; depth = Math.max(0, depth - 1); if (!depth) { overlay.classList.remove('on'); if (dz) dz.classList.remove('is-dragover'); } });
    window.addEventListener('dragover', function (e) { if (hasFiles(e)) e.preventDefault(); });
    window.addEventListener('drop', function (e) {
      if (!hasFiles(e)) return;
      depth = 0; overlay.classList.remove('on'); if (dz) dz.classList.remove('is-dragover');
      if (dz && dz.contains(e.target)) return;            // déjà géré par la page
      if (e.target.closest && e.target.closest('#umbDialog,#universalModal')) return;
      e.preventDefault();                                  // évite que le navigateur ouvre le fichier
      if (input && e.dataTransfer.files.length) { input.files = e.dataTransfer.files; if (input.onchange) input.onchange({ target: input }); }
    });
  }

  /* ---------- Progression globale + routage vers /jobs ---------- */
  var progress = (function () {
    var bar, fill, label;
    function ensure() {
      if (bar) return;
      bar = document.createElement('div'); bar.id = 'umbProgress'; bar.innerHTML = '<i></i>';
      label = document.createElement('div'); label.id = 'umbProgressLabel';
      document.body.appendChild(bar); document.body.appendChild(label); fill = bar.firstChild;
    }
    return {
      set: function (p, text) { ensure(); bar.classList.add('on'); fill.style.width = Math.max(3, p) + '%'; label.textContent = text + ' · ' + Math.round(p) + ' %'; },
      end: function () { if (!bar) return; fill.style.width = '100%'; setTimeout(function () { bar.classList.remove('on'); fill.style.width = '0'; }, 500); }
    };
  })();

  var JOB_ROUTES = { '/convert/ocr': ['ocr', 'OCR'], '/convert/office-to-pdf': ['office-to-pdf', 'Conversion'],
                     '/edit/compress': ['compress', 'Compression'], '/edit/translate': ['translate', 'Traduction'] };
  function jsonError(detail, status) {
    return new Response(JSON.stringify({ detail: detail }), { status: status || 500, headers: { 'Content-Type': 'application/json' } });
  }
  function initJobs() {
    var native = window.fetch.bind(window);
    window.fetch = async function (input, init) {
      try {
        var url = new URL(typeof input === 'string' ? input : input.url, location.href);
        var route = JOB_ROUTES[url.pathname.replace(/\/$/, '')];
        if (route && init && init.method === 'POST' && init.body instanceof FormData && init.body.get('file')) {
          var res = await runJob(native, url, route, init);
          if (res) return res;
        }
      } catch (e) { console.warn('[umbrella] jobs indisponibles, mode direct', e); }
      return native(input, init);
    };
  }
  async function runJob(native, url, route, init) {
    var tool = route[0], name = route[1], base = url.origin;
    progress.set(2, name);
    var sub = await native(base + '/jobs/' + tool, { method: 'POST', body: init.body, signal: init.signal });
    if (sub.status === 404 || sub.status === 405) { progress.end(); return null; }  // ancien serveur : route directe
    if (!sub.ok) { progress.end(); return sub; }
    var job = await sub.json(), started = Date.now();
    while (Date.now() - started < 10 * 60 * 1000) {
      await new Promise(function (r) { setTimeout(r, 900); });
      var st = await native(base + job.status_url);
      if (!st.ok) { progress.end(); return st; }
      var s = await st.json();
      progress.set(s.progress, name);
      if (s.status === 'completed') { progress.set(100, name); var out = await native(base + job.result_url); progress.end(); return out; }
      if (s.status === 'failed') { progress.end(); return jsonError(s.error || 'Échec du traitement'); }
    }
    progress.end(); return jsonError('Délai dépassé', 504);
  }

  /* ---------- Outils avancés ---------- */
  var SEL = function (arr) { return arr; };
  var TOOLS = {
    rotate:  { title: 'Rotation de pages', icon: 'fa-redo-alt', endpoint: '/tools/rotate', desc: 'Pivotez toutes les pages ou une sélection.',
               fields: [{ n: 'angle', l: 'Angle', t: 'select', o: SEL([['90', '90° (horaire)'], ['180', '180°'], ['270', '90° (anti-horaire)']]) },
                        { n: 'pages', l: 'Pages (ex : 1,3-5 ou all)', t: 'text', v: 'all' }] },
    numbers: { title: 'Numérotation des pages', icon: 'fa-list-ol', endpoint: '/tools/page-numbers', desc: 'Ajoutez un numéro sur chaque page.',
               fields: [{ n: 'template', l: 'Modèle ({n} = page, {total} = total)', t: 'text', v: 'Page {n} / {total}' },
                        { n: 'position', l: 'Position', t: 'select', o: SEL([['center', 'Centre'], ['right', 'Droite'], ['left', 'Gauche']]) },
                        { n: 'start', l: 'Premier numéro', t: 'number', v: '1' }] },
    hf:      { title: 'En-tête & pied de page', icon: 'fa-heading', endpoint: '/tools/header-footer', desc: 'Ajoutez un texte en haut et/ou en bas de chaque page.',
               fields: [{ n: 'header', l: 'En-tête', t: 'text' }, { n: 'footer', l: 'Pied de page', t: 'text' }] },
    totext:  { title: 'PDF vers texte / Markdown', icon: 'fa-file-alt', endpoint: '/tools/pdf-to-text', desc: 'Extrayez le texte du document.',
               fields: [{ n: 'format', l: 'Format', t: 'select', o: SEL([['txt', 'Texte (.txt)'], ['md', 'Markdown (.md)']]) }] },
    redact:  { title: 'Caviarder des informations', icon: 'fa-user-secret', endpoint: '/tools/redact', desc: 'Masquez définitivement des mots ou motifs.',
               fields: [{ n: 'terms', l: 'Termes (un par ligne ou séparés par des virgules)', t: 'textarea' },
                        { n: 'regex', l: 'Expression régulière (optionnel)', t: 'text', p: '\\b\\d{16}\\b' }] },
    meta:    { title: 'Métadonnées', icon: 'fa-tags', desc: 'Lisez ou modifiez titre, auteur, sujet…', special: 'meta',
               fields: [{ n: 'mode', l: 'Action', t: 'select', o: SEL([['read', 'Lire'], ['update', 'Modifier']]) },
                        { n: 'metadata', l: 'Nouvelles valeurs (JSON)', t: 'textarea', v: '{"Title": "Mon document", "Author": "Moi"}' }] },
    compare: { title: 'Comparer deux PDF', icon: 'fa-columns', endpoint: '/tools/compare', files: 2, result: 'json', desc: 'Repérez les différences de texte et de structure.', fields: [] },
    chat:    { title: 'Discuter avec le PDF', icon: 'fa-comments', endpoint: '/edit/chat', desc: 'Posez des questions sur le contenu du document.', special: 'chat', fields: [] }
  };

  var dlg, state;
  function closeDialog() { if (dlg) dlg.style.display = 'none'; }
  function buildDialog() {
    if (dlg) return;
    dlg = document.createElement('div'); dlg.id = 'umbDialog'; dlg.className = 'modal';
    dlg.innerHTML = '<div class="modal-wrapper umb-card"><button type="button" class="modal-close-btn" aria-label="Fermer">&times;</button>' +
      '<div class="umb-head"><div class="umb-ico"><i></i></div><h3></h3><p></p></div>' +
      '<div class="umb-body"></div><div class="umb-foot"><button type="button" class="action-btn-full"></button></div></div>';
    document.body.appendChild(dlg);
    dlg.addEventListener('click', function (e) { if (e.target === dlg) closeDialog(); });
    $('.modal-close-btn', dlg).addEventListener('click', closeDialog);
  }
  function fileBox(idx, label) {
    var id = 'umbFile' + idx;
    return '<div><label>' + esc(label) + '</label><label class="umb-file" for="' + id + '"><i class="fa fa-file-pdf"></i><span data-name="' + idx + '">Choisir un fichier…</span></label>' +
           '<input type="file" id="' + id + '" data-idx="' + idx + '" hidden></div>';
  }
  function setFile(idx, f) {
    state.files[idx] = f; var s = $('[data-name="' + idx + '"]', dlg);
    if (s) { s.textContent = f ? f.name : 'Choisir un fichier…'; s.parentNode.classList.toggle('has', !!f); }
  }
  function openTool(key) {
    var t = TOOLS[key]; if (!t) return;
    buildDialog(); state = { key: key, tool: t, files: [] };
    $('.umb-ico i', dlg).className = 'fa ' + t.icon;
    $('.umb-head h3', dlg).textContent = t.title; $('.umb-head p', dlg).textContent = t.desc;
    var html = '', n = t.files || 1;
    for (var i = 0; i < n; i++) html += fileBox(i, n > 1 ? 'Fichier ' + (i + 1) : 'Document PDF');
    t.fields.forEach(function (f) {
      var inner;
      if (f.t === 'select') inner = '<select class="umb-field" name="' + f.n + '">' + f.o.map(function (o) { return '<option value="' + o[0] + '">' + esc(o[1]) + '</option>'; }).join('') + '</select>';
      else if (f.t === 'textarea') inner = '<textarea class="umb-field" name="' + f.n + '" placeholder="' + esc(f.p || '') + '">' + esc(f.v || '') + '</textarea>';
      else inner = '<input class="umb-field" type="' + f.t + '" name="' + f.n + '" value="' + esc(f.v || '') + '" placeholder="' + esc(f.p || '') + '">';
      html += '<div><label>' + esc(f.l) + '</label>' + inner + '</div>';
    });
    if (t.special === 'chat') html += '<div class="umb-chat" id="umbChat"></div><div><label>Votre question</label><input class="umb-field" name="question" placeholder="De quoi parle ce document ?"></div>';
    html += '<div id="umbResult"></div>';
    $('.umb-body', dlg).innerHTML = html;
    $$('input[type=file]', dlg).forEach(function (inp) { inp.addEventListener('change', function () { setFile(+inp.dataset.idx, inp.files[0] || null); }); });
    if (typeof selectedFiles !== 'undefined' && selectedFiles && selectedFiles[0]) setFile(0, selectedFiles[0]);
    var btn = $('.action-btn-full', dlg);
    btn.innerHTML = '<i class="fa ' + (t.special === 'chat' ? 'fa-paper-plane' : 'fa-bolt') + '"></i>&nbsp; ' + (t.special === 'chat' ? 'Envoyer' : 'Lancer');
    btn.onclick = function () { submit(btn); };
    var q = $('[name=question]', dlg);
    if (q) q.addEventListener('keydown', function (e) { if (e.key === 'Enter') { e.preventDefault(); submit(btn); } });
    dlg.style.display = 'flex';
  }
  function val(n) { var e = $('[name="' + n + '"]', dlg); return e ? e.value : ''; }
  async function submit(btn) {
    var t = state.tool, out = $('#umbResult', dlg), n = t.files || 1;
    for (var i = 0; i < n; i++) if (!state.files[i]) { out.innerHTML = '<div class="umb-error">Sélectionnez ' + (n > 1 ? 'les deux fichiers.' : 'un fichier.') + '</div>'; return; }
    var fd = new FormData(), endpoint = t.endpoint;
    if (n > 1) { fd.append('file1', state.files[0]); fd.append('file2', state.files[1]); } else fd.append('file', state.files[0]);
    if (t.special === 'meta') {
      var mode = val('mode'); endpoint = mode === 'read' ? '/tools/metadata/read' : '/tools/metadata/update';
      if (mode === 'update') fd.append('metadata', val('metadata'));
    } else if (t.special === 'chat') {
      var q = val('question').trim(); if (!q) return; fd.append('question', q);
      var chat = $('#umbChat', dlg); chat.insertAdjacentHTML('beforeend', '<div class="umb-msg me">' + esc(q) + '</div>');
      chat.insertAdjacentHTML('beforeend', '<div class="umb-msg ai" id="umbPending">…</div>'); chat.scrollTop = chat.scrollHeight;
      $('[name=question]', dlg).value = '';
    } else t.fields.forEach(function (f) { fd.append(f.n, val(f.n)); });

    var label = btn.innerHTML; btn.disabled = true; btn.innerHTML = '<i class="fa fa-circle-notch fa-spin"></i>&nbsp; Traitement…'; out.innerHTML = '';
    try {
      var r = await fetch(api() + endpoint, { method: 'POST', body: fd });
      if (!r.ok) { var err = {}; try { err = await r.json(); } catch (e) { /* corps non JSON */ } throw new Error(err.detail || ('Erreur ' + r.status)); }
      var ct = r.headers.get('content-type') || '';
      if (t.special === 'chat') {
        var d = await r.json(), p = $('#umbPending', dlg); p.removeAttribute('id');
        p.innerHTML = esc(d.answer) + '<small>' + (d.provider === 'deepseek' ? 'IA DeepSeek' : 'Mode hors ligne') + '</small>';
        $('#umbChat', dlg).scrollTop = 1e6;
      } else if (ct.indexOf('application/json') >= 0) {
        out.innerHTML = '<pre class="umb-out">' + esc(JSON.stringify(await r.json(), null, 2)) + '</pre>';
      } else {
        var blob = await r.blob(), cd = r.headers.get('content-disposition') || '', m = /filename\*?=(?:UTF-8'')?"?([^";]+)/i.exec(cd);
        var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = m ? decodeURIComponent(m[1]) : 'umbrella_result';
        document.body.appendChild(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 4000);
        out.innerHTML = '<div style="color:var(--text);font-weight:700"><i class="fa fa-check-circle" style="color:#27ae60"></i> Terminé — téléchargement lancé.</div>';
        if (typeof showToast === 'function') showToast('Fichier prêt ✔');
      }
    } catch (e) {
      var pend = $('#umbPending', dlg); if (pend) pend.remove();
      out.innerHTML = '<div class="umb-error"><i class="fa fa-exclamation-triangle"></i> ' + esc(e.message) + '</div>';
    } finally { btn.disabled = false; btn.innerHTML = label; }
  }

  window.UmbrellaTools = { open: openTool, close: closeDialog };
  window.UmbrellaUI = { toggleSidebar: toggleSidebar, toggleTheme: toggleTheme };

  function init() { initSidebar(); initTopbar(); initEffects(); initJobs(); }
  if (document.readyState === 'loading') document.addEventListener('DOMContentLoaded', init); else init();
})();
