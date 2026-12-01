// Proposal chat (presales-proposal skill on the Claude API) and the skill library for admins.
// design/PROPOSALS.md section 11. Opened from the Proposals tab (proposals-tab.js).
(function () {
  'use strict';
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const icon = n => (document.getElementById('ax-icon-' + n) || {}).innerHTML || '';
  const md = t => (window.axMarkdown ? window.axMarkdown(t) : `<p>${esc(t).replace(/\n/g, '<br>')}</p>`);
  const err = r => window.axUI.errorMessage(r);
  const STAGE = { routing: 'Choosing the module', interview: 'Interview', playback: 'Confirm the summary', generating: 'Building the document',
    delivered: 'Proposal ready', revising: 'Revising' };
  const MODULE = { dataeng: 'Data Engineering', ai: 'AI', hybrid: 'Data and AI', unknown: '' };
  const PRICE_CHECKS = ['prices', 'contract_value'];
  const num = n => Number(n || 0).toLocaleString('en-US');
  const usd = n => '$' + Number(n || 0).toFixed(Number(n || 0) < 1 ? 3 : 2);
  const tokens = u => (u.input || 0) + (u.output || 0) + (u.cache_read || 0) + (u.cache_write || 0);
  const usageLine = u => u ? `${num(tokens(u))} tokens (${num(u.input)} in, ${num(u.output)} out, ${num(u.cache_read)} cache read, ${num(u.cache_write)} cache write) · ${usd(u.cost_usd)}` : '';

  // ── chat window ───────────────────────────────────────────────────────
  function openChat({ pid, chatId = null, versions = [], isAdmin = false, onChange = () => {} }) {
    const S = { id: chatId, chat: null, timer: null, file: null };
    const scrim = document.createElement('div');
    scrim.className = 'ax-scrim';
    scrim.innerHTML = `<div class="ax-dialog ax-pc" role="dialog" aria-modal="true" aria-labelledby="pc-title">
      <div class="ax-dialog-h"><div style="flex:1;min-width:0"><h2 class="ax-h2" id="pc-title">New proposal</h2><div class="ax-caption" data-pc-sub></div></div>
        <button type="button" class="ax-btn ax-btn--ghost ax-btn--icon" data-pc-x aria-label="Close">${icon('x')}</button></div>
      <div class="ax-pc-progress" data-pc-progress hidden></div>
      <div class="ax-chat" data-pc-log aria-live="polite"></div>
      <form class="ax-pc-composer" data-pc-form>
        <div class="ax-pc-file" data-pc-file hidden></div>
        <label class="ax-sr" for="pc-text">Message</label>
        <textarea class="ax-input" id="pc-text" rows="2" placeholder="Describe the opportunity, or type /dataeng-proposal, /ai-proposal or /proposal"></textarea>
        <div class="ax-pc-actions">
          <label class="ax-btn ax-btn--small" title="Attach a BRD, SOW, RFP or a sample proposal">${icon('upload')}Attach
            <input type="file" data-pc-input hidden accept=".pdf,.docx,.doc,.txt,.md,.xlsx,.csv,.pptx,.png,.jpg,.jpeg"></label>
          <span class="ax-caption" style="flex:1">Enter sends. Shift+Enter adds a line.</span>
          <button type="submit" class="ax-btn ax-btn--primary" data-pc-send>${icon('spark')}Send</button>
        </div>
      </form></div>`;
    document.body.appendChild(scrim);
    const $ = s => scrim.querySelector(s);
    const log = $('[data-pc-log]'), text = $('#pc-text'), form = $('[data-pc-form]');
    const prevFocus = document.activeElement;

    const close = () => { clearTimeout(S.timer); scrim.remove(); document.removeEventListener('keydown', onKey, true); prevFocus?.focus?.(); onChange(); };
    const onKey = e => { if (e.key === 'Escape') { e.stopPropagation(); close(); } };
    document.addEventListener('keydown', onKey, true);
    $('[data-pc-x]').addEventListener('click', close);

    function proposalCard(p) {
      const bad = (p.checks || []).filter(c => !c.ok);
      const priceBad = bad.some(c => PRICE_CHECKS.includes(c.id));
      return `<div class="ax-file"><span class="ax-file-ico">DOC</span>
        <div style="flex:1;min-width:0"><b>${esc(p.filename)}</b>
          <span class="ax-caption">${bad.length ? `<span class="ax-pr-bad">${bad.length} check${bad.length > 1 ? 's' : ''} failed</span>` : `${(p.checks || []).length} checks passed`}</span>
          ${bad.length ? `<ul class="ax-pc-checks">${bad.map(c => `<li>${esc(c.label)}${c.detail ? `: <span class="ax-faint">${esc(c.detail)}</span>` : ''}</li>`).join('')}</ul>` : ''}</div>
        <a class="ax-btn ax-btn--small" href="/api/proposals/${p.id}/download" ${priceBad ? `data-pc-warn` : 'download'}>${icon('download')}Word</a></div>`;
    }

    function paint() {
      const c = S.chat;
      if (!c) {                                      // a new chat: pick the PnL version first
        $('[data-pc-sub]').textContent = 'Powered by your presales-proposal skill. Prices come from the PnL version.';
        log.innerHTML = `<div class="ax-pc-intro">
          <p><b>The skill will interview you</b>, play back a summary, then build a branded Word proposal for Data Engineering, AI or both.
          It already knows the client, the team and the commercials from the PnL version you choose.</p>
          <div class="ax-field" style="max-width:320px"><label for="pc-version">PnL version</label>
            <select class="ax-input" id="pc-version">${versions.map(v => `<option value="${v.version_no}">v${v.version_no}${v.label ? ' · ' + esc(v.label) : ''}</option>`).join('')}</select></div>
          <p class="ax-caption">Attach a BRD, SOW or RFP to skip questions, or a past proposal as a style sample.</p></div>`;
        return;
      }
      $('#pc-title').textContent = c.title || 'Proposal';
      const u = c.usage || {};
      $('[data-pc-sub]').innerHTML = `PnL version ${c.version_no} · ${esc(c.created_by)} · <b title="${esc(usageLine(u))}">${usd(u.cost_usd)}</b> and ${num(tokens(u))} tokens so far`;
      const st = c.state;
      const prog = $('[data-pc-progress]');
      if (st) {
        const missing = (st.missing_blocking || []).length;
        prog.hidden = false;
        prog.innerHTML = `<span class="ax-pill ax-pill--submitted">${esc(STAGE[st.stage] || st.stage || '')}</span>
          ${MODULE[st.module] ? `<span>${esc(MODULE[st.module])}${st.engagement_type ? ' · ' + esc(st.engagement_type) : ''}</span>` : ''}
          ${st.brand ? `<span>${st.brand === 'cloud4c' ? 'Cloud4C' : 'AutomatonsX'}</span>` : ''}
          <span class="ax-faint">${missing ? `${missing} essential${missing > 1 ? 's' : ''} still needed` : (st.stage === 'playback' ? 'Reply "go" to build it' : '')}</span>`;
      }
      log.innerHTML = (c.messages || []).map(m => m.role === 'user'
        ? `<div class="ax-msg ax-msg--user">${esc(m.text)}${m.file ? `<div class="ax-pc-att">${icon('upload')} ${esc(m.file.name)} · ${m.file.kind === 'sample' ? 'sample proposal' : 'client material'}${m.file.saved_to_library ? ' · added to the sample library' : ''}${m.file.library_error ? ' · not added: ' + esc(m.file.library_error) : ''}</div>` : ''}</div>`
        : `<div class="ax-msg ax-msg--assistant"><div class="ax-msg-body">${md(m.text || '')}${(m.proposals || []).map(proposalCard).join('')}</div>
            ${m.usage ? `<div class="ax-caption ax-pc-usage">This reply: ${esc(usageLine(m.usage))}</div>` : ''}</div>`).join('')
        + (c.status === 'running' ? `<div class="ax-msg ax-msg--assistant"><div class="ax-msg-body"><span class="ax-faint"><span class="ax-typing"><i></i><i></i><i></i></span> ${esc(c.stage || 'Working')}. Building a document can take a few minutes.</span></div></div>` : '')
        + (c.status === 'failed' ? `<div class="ax-banner ax-banner--warn" role="alert">${icon('alert')}<span>${esc(c.error || 'The reply failed.')}</span></div>` : '');
      log.scrollTop = log.scrollHeight;
      const busy = c.status === 'running';
      $('[data-pc-send]').disabled = busy;
      text.placeholder = busy ? 'Wait for the reply…' : 'Reply, or ask for changes';
    }

    async function refresh() {
      clearTimeout(S.timer);
      const r = await fetch(`/api/proposal-chats/${S.id}`);
      if (!r.ok) { window.axUI.toast(await err(r), { error: true }); return; }
      const before = (S.chat?.messages || []).length;
      S.chat = await r.json();
      if (!scrim.isConnected) return;
      paint();
      if (S.chat.status === 'running') S.timer = setTimeout(refresh, 2500);
      else if ((S.chat.messages || []).length !== before) onChange();
    }

    function showFile() {
      const box = $('[data-pc-file]');
      if (!S.file) { box.hidden = true; box.innerHTML = ''; return; }
      box.hidden = false;
      box.innerHTML = `<span>${icon('upload')} <b>${esc(S.file.name)}</b></span>
        <div class="ax-seg" role="radiogroup" aria-label="What is this file?">
          <button type="button" role="radio" data-kind="client" class="is-on" aria-checked="true">Client material</button>
          <button type="button" role="radio" data-kind="sample" aria-checked="false">Sample proposal</button></div>
        ${isAdmin ? `<label class="ax-check" data-pc-save hidden><input type="checkbox" checked> Add to the sample library</label>` : ''}
        <button type="button" class="ax-btn ax-btn--ghost ax-btn--icon" data-pc-unfile aria-label="Remove attachment">${icon('x')}</button>`;
      S.kind = 'client';
    }
    $('[data-pc-input]').addEventListener('change', e => { S.file = e.target.files[0] || null; showFile(); e.target.value = ''; });
    $('[data-pc-file]').addEventListener('click', e => {
      const b = e.target.closest('button');
      if (!b) return;
      if (b.hasAttribute('data-pc-unfile')) { S.file = null; showFile(); return; }
      if (b.dataset.kind) {
        S.kind = b.dataset.kind;
        scrim.querySelectorAll('[data-kind]').forEach(x => { const on = x === b; x.classList.toggle('is-on', on); x.setAttribute('aria-checked', on); });
        const save = $('[data-pc-save]'); if (save) save.hidden = S.kind !== 'sample';
      }
    });
    log.addEventListener('click', async e => {
      const a = e.target.closest('[data-pc-warn]');
      if (!a) return;
      e.preventDefault();
      const ok = await window.axUI.dialog({ title: 'Prices need checking', confirmLabel: 'Download anyway',
        body: '<p>This document has prices that do not match the PnL version. Fix them in the chat (for example "use only the PnL figures") before sending it to the client.</p>' });
      if (ok) window.location.href = a.href;
    });
    text.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); } });

    form.addEventListener('submit', async e => {
      e.preventDefault();
      const msg = text.value.trim();
      if (!msg && !S.file) { text.focus(); return; }
      const btn = $('[data-pc-send]'); btn.disabled = true;
      try {
        if (!S.id) {
          const v = $('#pc-version').value;
          const r = await fetch(`/api/projects/${encodeURIComponent(pid)}/versions/${v}/proposal-chats`, { method: 'POST' });
          if (!r.ok) throw new Error(await err(r));
          S.id = (await r.json()).chat_id;
        }
        const body = new FormData();
        body.append('text', msg);
        if (S.file) {
          body.append('file', S.file);
          body.append('file_kind', S.kind || 'client');
          const save = $('[data-pc-save] input');
          if (save && S.kind === 'sample' && save.checked) body.append('save_sample', '1');
        }
        const r = await fetch(`/api/proposal-chats/${S.id}/messages`, { method: 'POST', body });
        if (!r.ok) throw new Error(await err(r));
        text.value = ''; S.file = null; showFile();
        await refresh();
      } catch (ex) {
        window.axUI.toast(ex.message, { error: true });
        btn.disabled = false;
      }
    });

    paint();
    if (S.id) refresh();
    text.focus();
  }

  // ── skill library (admins) ────────────────────────────────────────────
  async function openSkill() {
    const scrim = document.createElement('div');
    scrim.className = 'ax-scrim';
    scrim.innerHTML = `<div class="ax-dialog ax-dialog--wide" role="dialog" aria-modal="true" aria-labelledby="ps-title">
      <div class="ax-dialog-h"><h2 class="ax-h2" id="ps-title">Proposal skill</h2>
        <button type="button" class="ax-btn ax-btn--ghost ax-btn--icon" data-ps-x aria-label="Close">${icon('x')}</button></div>
      <div class="ax-dialog-b" data-ps-body><p class="ax-faint">Loading…</p></div></div>`;
    document.body.appendChild(scrim);
    const body = scrim.querySelector('[data-ps-body]');
    const close = () => { scrim.remove(); document.removeEventListener('keydown', onKey, true); };
    const onKey = e => { if (e.key === 'Escape') { e.stopPropagation(); close(); } };
    document.addEventListener('keydown', onKey, true);
    scrim.querySelector('[data-ps-x]').addEventListener('click', close);
    const when = s => { const d = new Date(s); return isNaN(d) ? '' : d.toLocaleString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit' }); };
    const MOD = { dataeng: 'Data Engineering', ai: 'AI', hybrid: 'Data and AI', any: 'Any' };

    async function load() {
      const r = await fetch('/api/proposal-skill');
      if (!r.ok) { body.innerHTML = `<div class="ax-empty">${esc(await err(r))}</div>`; return; }
      const d = await r.json();
      const pending = d.samples.filter(s => s.active).length;
      body.innerHTML = `
        ${d.api_key ? '' : `<div class="ax-banner ax-banner--warn">${icon('alert')}<span>ANTHROPIC_API_KEY is not set on this server, so the skill can't be published.</span></div>`}
        <section><h3 class="ax-h3">Published skill</h3>
          <p>${d.current ? `Chats use <b>${esc(d.current.skill_id)}</b>, version <b>${esc(d.current.version)}</b>.` : 'Not published yet. Publish it once to switch on proposal chat.'}</p>
          <form class="ax-ps-row" data-ps-publish>
            <input class="ax-input" name="note" placeholder="What changed (optional)" aria-label="What changed">
            <button type="submit" class="ax-btn ax-btn--primary">${icon('upload')}Publish${pending ? ` with ${pending} sample${pending > 1 ? 's' : ''}` : ''}</button></form>
          <p class="ax-caption">Publishing uploads the skill plus the active samples below as a new version. Earlier versions are kept.</p></section>
        <section><h3 class="ax-h3">Sample proposals</h3>
          <p class="ax-caption">Approved past proposals the skill learns tone, structure and depth from. Only the text is kept. Switch a sample off to leave it out of the next publish.</p>
          ${d.samples.length ? `<div class="ax-table-wrap"><table class="ax-table"><thead><tr><th>Title</th><th>Module</th><th>Added</th><th>In next publish</th></tr></thead><tbody>
            ${d.samples.map(s => `<tr><td><div class="ax-two-line"><span>${esc(s.title)}</span><span>${esc(s.filename)} · ${Math.round(s.chars / 1000)}k characters</span></div></td>
              <td>${MOD[s.module] || esc(s.module)}</td><td><div class="ax-two-line"><span>${when(s.created_at)}</span><span>${esc(s.created_by)}</span></div></td>
              <td><button type="button" class="ax-switch ${s.active ? 'is-on' : ''}" role="switch" aria-checked="${s.active}" aria-label="Include ${esc(s.title)}" data-ps-sample="${s.id}"></button></td></tr>`).join('')}
            </tbody></table></div>` : '<p class="ax-faint">No samples yet.</p>'}
          <form class="ax-ps-row" data-ps-add>
            <input class="ax-input" name="title" placeholder="Title, for example Contoso Fabric migration" aria-label="Sample title">
            <select class="ax-input" name="module" aria-label="Module">${Object.entries(MOD).map(([k, l]) => `<option value="${k}">${l}</option>`).join('')}</select>
            <input class="ax-input" type="file" name="file" accept=".pdf,.docx,.txt,.md" aria-label="Sample proposal file" required>
            <button type="submit" class="ax-btn">${icon('plus')}Add sample</button></form></section>
        <section><h3 class="ax-h3">Replace the skill</h3>
          <p class="ax-caption">Download the current skill files, edit them (or export the skill from Claude), and upload the folder as a .zip. SKILL.md must keep <code>name: presales-proposal</code>. Samples are added on top when it publishes.</p>
          <form class="ax-ps-row" data-ps-zip>
            <a class="ax-btn" href="/api/proposal-skill/download">${icon('download')}Download skill files</a>
            <input class="ax-input" type="file" name="zip" accept=".zip" aria-label="Skill .zip" required>
            <button type="submit" class="ax-btn">${icon('upload')}Upload and publish</button></form></section>
        ${d.releases.length ? `<section><h3 class="ax-h3">History</h3><div class="ax-table-wrap"><table class="ax-table"><thead><tr><th>Version</th><th>Source</th><th>Samples</th><th>Note</th><th>Published</th></tr></thead><tbody>
          ${d.releases.map(x => `<tr><td><code>${esc(x.version_id)}</code></td><td>${x.base === 'upload' ? 'Uploaded .zip' : 'App copy'}</td><td class="r">${x.samples}</td>
            <td>${esc(x.note)}</td><td><div class="ax-two-line"><span>${when(x.created_at)}</span><span>${esc(x.created_by)}</span></div></td></tr>`).join('')}</tbody></table></div></section>` : ''}`;
    }

    const post = async (url, fd, okMsg) => {
      const r = await fetch(url, { method: 'POST', body: fd });
      if (!r.ok) { window.axUI.toast(await err(r), { error: true }); return false; }
      window.axUI.toast(okMsg);
      await load();
      return true;
    };
    body.addEventListener('submit', async e => {
      e.preventDefault();
      const f = e.target, btn = f.querySelector('[type="submit"]');
      btn.disabled = true;
      try {
        if (f.matches('[data-ps-publish]')) await post('/api/proposal-skill/publish', new FormData(f), 'Skill published. New chats use it.');
        if (f.matches('[data-ps-add]')) await post('/api/proposal-skill/samples', new FormData(f), 'Sample added. Publish to use it.');
        if (f.matches('[data-ps-zip]')) await post('/api/proposal-skill/publish', new FormData(f), 'Skill replaced and published.');
      } finally { if (btn.isConnected) btn.disabled = false; }
    });
    body.addEventListener('click', async e => {
      const sw = e.target.closest('[data-ps-sample]');
      if (!sw) return;
      const on = sw.getAttribute('aria-checked') !== 'true';
      const r = await fetch(`/api/proposal-skill/samples/${sw.dataset.psSample}`, { method: 'PATCH', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify({ active: on }) });
      if (!r.ok) { window.axUI.toast(await err(r), { error: true }); return; }
      sw.classList.toggle('is-on', on); sw.setAttribute('aria-checked', on);
    });
    load();
  }

  window.axProposalChat = { open: openChat, openSkill };
})();
