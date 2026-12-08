// Commercials assistant (design/COMMERCIALS_ASSISTANT.md): upload a proposal, answer a few questions,
// review the draft resource plan per phase and other costs, then apply it to the workspace as unsaved changes.
// Opened from the Resources tab (workspace.js). Every amount shown comes from the server engine.
(function () {
  'use strict';
  const esc = s => String(s ?? '').replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
  const icon = n => (document.getElementById('ax-icon-' + n) || {}).innerHTML || '';
  const md = t => (window.axMarkdown ? window.axMarkdown(t) : `<p>${esc(t).replace(/\n/g, '<br>')}</p>`);
  const err = r => window.axUI.errorMessage(r);
  const money = n => '$' + Math.round(n || 0).toLocaleString('en-US');
  const hrs = n => Math.round(n || 0).toLocaleString('en-US') + ' h';
  const fmt = n => (Math.round((n || 0) * 100) / 100).toString();
  const usd = n => '$' + Number(n || 0).toFixed(Number(n || 0) < 1 ? 3 : 2);
  const TYPE = { one_time: 'One-time cost', license: 'License', travel: 'Travel', infra: 'Infra', third_party: 'Third-party' };
  const months = p => p.duration_months > 1 ? `Months ${fmt(p.start_month)}–${fmt(p.start_month + p.duration_months - 1)}` : `Month ${fmt(p.start_month)}`;

  function open({ pid = '', snapshot, onApply, proposalId = null, proposalName = '' }) {
    const S = { id: null, chat: null, timer: null, file: null, pick: null, mode: 'add', draftKey: '' };
    const hasLines = (snapshot.resources || []).length || (snapshot.one_time_costs || []).length;
    const scrim = document.createElement('div');
    scrim.className = 'ax-scrim';
    scrim.innerHTML = `<div class="ax-dialog ax-ca" role="dialog" aria-modal="true" aria-labelledby="ca-title">
      <div class="ax-dialog-h"><div style="flex:1;min-width:0"><h2 class="ax-h2" id="ca-title">Commercials assistant</h2>
        <div class="ax-caption" data-ca-sub>Reads the proposal, asks what it needs, and drafts the resources per phase. Nothing changes until you apply it.</div></div>
        <button type="button" class="ax-btn ax-btn--ghost ax-btn--icon" data-ca-x aria-label="Close">${icon('x')}</button></div>
      <div class="ax-ca-body">
        <section class="ax-ca-chat" aria-label="Conversation">
          <div class="ax-chat" data-ca-log aria-live="polite"></div>
          <form class="ax-pc-composer" data-ca-form hidden>
            <label class="ax-sr" for="ca-text">Message</label>
            <textarea class="ax-input" id="ca-text" rows="2"></textarea>
            <div class="ax-pc-actions"><span class="ax-caption" style="flex:1">Enter sends. Shift+Enter adds a line.</span>
              <button type="submit" class="ax-btn ax-btn--primary" data-ca-send>${icon('spark')}Send</button></div>
          </form>
        </section>
        <section class="ax-ca-draft" data-ca-draft aria-label="Draft"></section>
      </div></div>`;
    document.body.appendChild(scrim);
    const $ = s => scrim.querySelector(s);
    const log = $('[data-ca-log]'), form = $('[data-ca-form]'), text = $('#ca-text'), draftEl = $('[data-ca-draft]');
    const prevFocus = document.activeElement;
    const close = () => { clearTimeout(S.timer); scrim.remove(); document.removeEventListener('keydown', onKey, true); prevFocus?.focus?.(); };
    const onKey = e => { if (e.key === 'Escape') { e.stopPropagation(); close(); } };
    document.addEventListener('keydown', onKey, true);
    $('[data-ca-x]').addEventListener('click', close);

    // ── start: upload ───────────────────────────────────────────────────
    async function intro() {
      form.hidden = true;
      draftEl.innerHTML = `<div class="ax-empty"><b>The draft appears here</b>Phases, roles, FTE and months, priced from this project's rate card.</div>`;
      log.innerHTML = `<div class="ax-pc-intro">
        <label class="ax-ca-drop" data-ca-drop>
          <input type="file" data-ca-file accept=".pdf,.docx,.txt,.md" class="ax-sr">
          ${icon('upload')}<b data-ca-fname>Choose the proposal, SOW or BRD</b><span class="ax-caption">PDF, Word or text, up to 15 MB. Drop it here or click to browse.</span></label>
        <div class="ax-field"><label for="ca-notes">Anything the document doesn't say (optional)</label>
          <textarea class="ax-input" id="ca-notes" rows="3" placeholder="For example: offshore team, client owns UAT, 2 months hypercare"></textarea></div>
        <div><button type="button" class="ax-btn ax-btn--primary" data-ca-start>${icon('spark')}Read the proposal</button></div>
        <p class="ax-caption">The assistant uses Claude on the Claude API. It never sets rates, margins or discount.</p>
        <div data-ca-earlier></div></div>`;
      const fileIn = $('[data-ca-file]'), drop = $('[data-ca-drop]');
      const pickFile = f => {
        S.file = f || null;
        if (S.file) proposalId = null;                  // a new file replaces the one from the Proposals tab
        const name = S.file ? S.file.name : proposalId ? `${proposalName || 'Proposal'} (from the Proposals tab)` : 'Choose the proposal, SOW or BRD';
        $('[data-ca-fname]').textContent = name;
        drop.classList.toggle('has-file', !!(S.file || proposalId));
      };
      pickFile(null);
      fileIn.addEventListener('change', () => pickFile(fileIn.files[0]));
      drop.addEventListener('dragover', e => { e.preventDefault(); drop.classList.add('is-over'); });
      drop.addEventListener('dragleave', () => drop.classList.remove('is-over'));
      drop.addEventListener('drop', e => { e.preventDefault(); drop.classList.remove('is-over'); pickFile(e.dataTransfer.files[0]); });
      $('[data-ca-start]').addEventListener('click', start);
      try {
        const r = await fetch(`/api/commercials-assistant?project_id=${encodeURIComponent(pid)}`);
        const d = r.ok ? await r.json() : { available: false, setup_problems: [await err(r)] };
        const box = $('[data-ca-earlier]');
        if (!box) return;
        if (!d.available) {
          box.innerHTML = `<div class="ax-banner ax-banner--warn" role="alert">${icon('alert')}<span>${esc((d.setup_problems || []).join(' ') || 'The commercials assistant is not available.')}</span></div>`;
          $('[data-ca-start]').disabled = true;
        } else if (d.chats.length) {
          box.innerHTML = `<h3 class="ax-label" style="margin:8px 0 6px">Your earlier drafts for this project</h3>
            ${d.chats.map(c => `<button type="button" class="ax-ca-earlier" data-ca-open="${c.id}"><b>${esc(c.title)}</b>
              <span class="ax-caption">${new Date(c.updated_at).toLocaleString('en-GB', { day: 'numeric', month: 'short', hour: '2-digit', minute: '2-digit' })}${c.has_draft ? ' · has a draft' : ''}</span></button>`).join('')}`;
          box.addEventListener('click', e => { const b = e.target.closest('[data-ca-open]'); if (b) { S.id = +b.dataset.caOpen; refresh(); } });
        }
      } catch { /* offline: the start button reports it */ }
    }

    async function start() {
      const notes = ($('#ca-notes')?.value || '').trim();
      if (!S.file && !proposalId && notes.length < 20) { window.axUI.toast('Choose the proposal file, or describe the scope and phases in the box.', { error: true }); return; }
      const btn = $('[data-ca-start]'); btn.disabled = true;
      const body = new FormData();
      if (S.file) body.append('file', S.file);
      else if (proposalId) body.append('proposal_id', String(proposalId));
      body.append('text', notes);
      body.append('snapshot', JSON.stringify(snapshot));
      body.append('project_id', pid || '');
      log.innerHTML = `<div class="ax-msg ax-msg--assistant"><div class="ax-msg-body"><span class="ax-faint"><span class="ax-typing"><i></i><i></i><i></i></span> Uploading…</span></div></div>`;
      try {
        const r = await fetch('/api/commercials-chats', { method: 'POST', body });
        if (!r.ok) throw new Error(await err(r));
        S.id = (await r.json()).chat_id;
        refresh();
      } catch (e) { window.axUI.toast(e.message, { error: true }); intro(); }
    }

    // ── chat ────────────────────────────────────────────────────────────
    function questionsHtml(qs, live) {
      return `<ol class="ax-ca-qs">${qs.map((q, qi) => `<li><b>${esc(q.question)}</b>${q.why ? `<span class="ax-caption"> ${esc(q.why)}</span>` : ''}
        ${live && q.options.length ? `<div class="ax-ca-opts">${q.options.map(o => `<button type="button" class="ax-chip" data-ca-ans="${qi}" data-ca-opt="${esc(o)}">${esc(o)}</button>`).join('')}</div>` : ''}</li>`).join('')}</ol>`;
    }

    function paint() {
      const c = S.chat;
      const u = c.usage || {};
      $('#ca-title').textContent = `Commercials assistant · ${c.title}`;
      $('[data-ca-sub]').innerHTML = `${c.source_name ? esc(c.source_name) + ' · ' : ''}${c.hours_per_month || 176} hours per FTE month · rate card ${c.rate_card_version ? 'v' + c.rate_card_version : 'stored with the project'} · <span title="Claude API tokens at list price">${usd(u.cost_usd)} so far</span>`;
      const msgs = c.messages || [];
      const lastQ = c.pending ? msgs.length - 1 : -1;
      log.innerHTML = msgs.map((m, i) => m.role === 'user'
        ? `<div class="ax-msg ax-msg--user">${esc(m.text || '')}${m.file ? `<div class="ax-pc-att">${icon('upload')} ${esc(m.file.name)}</div>` : ''}</div>`
        : `<div class="ax-msg ax-msg--assistant"><div class="ax-msg-body">${md(m.text || '')}${m.questions ? questionsHtml(m.questions, i === lastQ) : ''}
            ${m.draft ? `<span class="ax-caption">${icon('check')} Draft updated on the right.</span>` : ''}</div></div>`).join('')
        + (c.status === 'running' ? `<div class="ax-msg ax-msg--assistant"><div class="ax-msg-body"><span class="ax-faint"><span class="ax-typing"><i></i><i></i><i></i></span> ${esc(c.stage || 'Working')}. Reading a long proposal can take a minute or two.</span></div></div>` : '')
        + (c.status === 'failed' ? `<div class="ax-banner ax-banner--warn" role="alert">${icon('alert')}<span>${esc(c.error || 'The reply failed.')}</span>
            <button type="button" class="ax-btn ax-btn--small" data-ca-retry>Try again</button></div>` : '');
      log.scrollTop = log.scrollHeight;
      form.hidden = false;
      const busy = c.status === 'running';
      $('[data-ca-send]').disabled = busy;
      text.placeholder = busy ? 'Wait for the reply…' : c.pending ? 'Answer the questions (pick options above or type)' : 'Ask for changes, for example "add a QA engineer to Build"';
      paintDraft();
    }

    // ── draft ───────────────────────────────────────────────────────────
    function paintDraft() {
      const d = S.chat.draft;
      if (!d) {
        draftEl.innerHTML = `<div class="ax-empty"><b>No draft yet</b>${S.chat.pending ? 'Answer the questions and the assistant drafts the plan.' : 'The draft appears here once the assistant has read the proposal.'}</div>`;
        return;
      }
      const key = JSON.stringify([d.resources.length, d.other_costs.length, d.totals]);
      if (key !== S.draftKey) {            // a new draft: select everything again
        S.draftKey = key;
        S.pick = { resources: new Set(d.resources.map((_, i) => i)), other: new Set(d.other_costs.map((_, i) => i)) };
      }
      const sel = d.resources.filter((_, i) => S.pick.resources.has(i));
      const selHours = sel.reduce((a, l) => a + l.hours, 0), selCost = sel.reduce((a, l) => a + l.cost, 0);
      const phases = d.phases.map(p => {
        const items = d.resources.map((l, i) => ({ l, i })).filter(o => o.l.phase === p.name);
        return `<tbody><tr class="ax-group-row"><td><input type="checkbox" data-ca-phase="${esc(p.name)}" aria-label="Select all in ${esc(p.name)}" ${items.every(o => S.pick.resources.has(o.i)) ? 'checked' : ''}></td>
            <td colspan="2"><b>${esc(p.name)}</b> <span class="ax-caption">· ${months(p)}${p.scope ? ' · ' + esc(p.scope) : ''}</span></td>
            <td class="r num">${hrs(p.hours)}</td><td class="r num"><b>${money(p.cost)}</b></td></tr>
          ${items.map(({ l, i }) => `<tr><td><input type="checkbox" data-ca-res="${i}" ${S.pick.resources.has(i) ? 'checked' : ''} aria-label="Include ${esc(l.role)}"></td>
            <td><div class="ax-two-line"><span>${esc(l.role)}</span><span>${esc(l.group)} · ${esc(l.level)}</span></div></td>
            <td class="num" title="${esc(l.rationale)}">${fmt(l.fte)} FTE × ${fmt(l.months)} mo${l.rationale ? `<div class="ax-caption ax-ca-why">${esc(l.rationale)}</div>` : ''}</td>
            <td class="r num">${hrs(l.hours)}</td><td class="r num">${money(l.cost)}</td></tr>`).join('')}</tbody>`;
      }).join('');
      const others = d.other_costs.map((o, i) => `<tr><td><input type="checkbox" data-ca-other="${i}" ${S.pick.other.has(i) ? 'checked' : ''} aria-label="Include ${esc(o.label)}"></td>
          <td><div class="ax-two-line"><span>${esc(o.label)}</span><span>${TYPE[o.type]}${o.license_type ? ' · ' + esc(o.license_type) : ''}${o.source ? ' · ' + esc(o.source) : ''}</span></div></td>
          <td class="r num">${o.amount == null ? '<span class="ax-health ax-health--warn">Amount to confirm</span>' : money(o.amount)}</td></tr>`).join('');
      draftEl.innerHTML = `
        <div class="ax-ca-draft-h"><div><h3 class="ax-h3" style="margin:0">Draft</h3><p class="ax-caption" style="margin:2px 0 0">${esc(d.summary)}</p></div>
          <div class="ax-ca-totals"><div><span class="ax-label">Hours</span><b class="num">${hrs(selHours)}</b></div><div><span class="ax-label">Resource cost</span><b class="num">${money(selCost)}</b></div></div></div>
        <div class="ax-ca-draft-b">
          <div class="ax-table-wrap"><table class="ax-table ax-ca-table"><thead><tr><th><span class="ax-sr">Include</span></th><th>Role</th><th>Effort</th><th class="r">Hours</th><th class="r">Cost</th></tr></thead>${phases}</table></div>
          ${d.other_costs.length ? `<h4 class="ax-label" style="margin:16px 0 6px">Other costs</h4><div class="ax-table-wrap"><table class="ax-table ax-ca-table"><tbody>${others}</tbody></table></div>` : ''}
          ${d.assumptions.length ? `<h4 class="ax-label" style="margin:16px 0 6px">Assumptions</h4><ul class="ax-ca-assume">${d.assumptions.map(a => `<li>${esc(a)}</li>`).join('')}</ul>` : ''}
          <p class="ax-caption">Hours are FTE × months × ${fmt(d.hours_per_month)}. Costs come from rate card ${d.rate_card_version ? 'v' + d.rate_card_version : 'stored with the project'} at cost; margins are added in the Price build-up.</p>
        </div>
        <div class="ax-ca-apply">
          ${hasLines ? `<div class="ax-seg" role="radiogroup" aria-label="How to apply">
            <button type="button" role="radio" data-ca-mode="add" class="${S.mode === 'add' ? 'is-on' : ''}" aria-checked="${S.mode === 'add'}">Add to current</button>
            <button type="button" role="radio" data-ca-mode="replace" class="${S.mode === 'replace' ? 'is-on' : ''}" aria-checked="${S.mode === 'replace'}">Replace current</button></div>` : ''}
          <span class="ax-caption" style="flex:1">${S.pick.resources.size} of ${d.resources.length} lines, ${S.pick.other.size} of ${d.other_costs.length} other costs. Applied as unsaved changes.</span>
          <button type="button" class="ax-btn ax-btn--primary" data-ca-apply ${S.pick.resources.size + S.pick.other.size ? '' : 'disabled'}>${icon('check')}Apply draft</button></div>`;
    }

    draftEl.addEventListener('change', e => {
      const t = e.target, d = S.chat?.draft;
      if (!d) return;
      if (t.dataset.caRes !== undefined) S.pick.resources[t.checked ? 'add' : 'delete'](+t.dataset.caRes);
      if (t.dataset.caOther !== undefined) S.pick.other[t.checked ? 'add' : 'delete'](+t.dataset.caOther);
      if (t.dataset.caPhase !== undefined) d.resources.forEach((l, i) => { if (l.phase === t.dataset.caPhase) S.pick.resources[t.checked ? 'add' : 'delete'](i); });
      paintDraft();
    });
    draftEl.addEventListener('click', async e => {
      const b = e.target.closest('button');
      if (!b) return;
      if (b.dataset.caMode) { S.mode = b.dataset.caMode; paintDraft(); return; }
      if (b.hasAttribute('data-ca-apply')) {
        if (S.mode === 'replace') {
          const ok = await window.axUI.dialog({ title: 'Replace current resources and other costs?',
            body: '<p>The current resource lines and one-time and license costs are replaced by the selected draft lines. Nothing is saved until you click Save version, and earlier versions stay as they are.</p>',
            confirmLabel: 'Replace', danger: true });
          if (!ok) return;
        }
        onApply(S.chat.draft, { resources: [...S.pick.resources].sort((a, b) => a - b), other: [...S.pick.other].sort((a, b) => a - b) }, S.mode);
        close();
      }
    });

    // ── talk ────────────────────────────────────────────────────────────
    log.addEventListener('click', async e => {
      const chip = e.target.closest('[data-ca-ans]');
      if (chip) {
        const qs = S.chat.pending?.questions || [];
        const qi = +chip.dataset.caAns, line = `${qs.length > 1 ? `${qi + 1}. ` : ''}${chip.dataset.caOpt}`;
        const lines = text.value.split('\n').filter(l => l.trim() && !(qs.length > 1 && l.startsWith(`${qi + 1}. `)));
        text.value = (qs.length > 1 ? [...lines, line].sort() : [line]).join('\n');
        chip.parentElement.querySelectorAll('.ax-chip').forEach(c => c.classList.toggle('is-set', c === chip));
        text.focus();
        return;
      }
      if (e.target.closest('[data-ca-retry]')) {
        const r = await fetch(`/api/commercials-chats/${S.id}/retry`, { method: 'POST' });
        if (!r.ok) { window.axUI.toast(await err(r), { error: true }); return; }
        refresh();
      }
    });
    text.addEventListener('keydown', e => { if (e.key === 'Enter' && !e.shiftKey) { e.preventDefault(); form.requestSubmit(); } });
    form.addEventListener('submit', async e => {
      e.preventDefault();
      const msg = text.value.trim();
      if (!msg) { text.focus(); return; }
      $('[data-ca-send]').disabled = true;
      try {
        const r = await fetch(`/api/commercials-chats/${S.id}/messages`, { method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ text: msg, project_id: pid || null }) });
        if (!r.ok) throw new Error(await err(r));
        text.value = '';
        refresh();
      } catch (ex) { window.axUI.toast(ex.message, { error: true }); $('[data-ca-send]').disabled = false; }
    });

    async function refresh() {
      clearTimeout(S.timer);
      const r = await fetch(`/api/commercials-chats/${S.id}`);
      if (!scrim.isConnected) return;
      if (!r.ok) { window.axUI.toast(await err(r), { error: true }); return; }
      S.chat = await r.json();
      paint();
      if (S.chat.status === 'running') S.timer = setTimeout(refresh, 2000);
      else if (!S.chat.pending) text.focus();
    }

    intro();
  }

  window.axCommercials = { open };
})();
