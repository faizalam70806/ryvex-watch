'use strict';
const $ = selector => document.querySelector(selector);
const all = selector => Array.from(document.querySelectorAll(selector));
function filter() {
  const query = $('#filter').value.trim().toLowerCase();
  const rows = all('.filterable');
  for (const row of rows) row.hidden = !row.dataset.text.toLowerCase().includes(query);
  $('#no-hits').hidden = rows.some(row => !row.hidden);
}
$('#filter')?.addEventListener('input', filter);

if ($('#builder')) {
  const form = $('#builder');
  const preview = $('#preview-results');
  let controller;
  function selected() {
    controller?.abort();
    $('#preview').disabled = false;
    preview.replaceChildren();
    const count = all('[name=projects]:checked').length;
    $('#selected').textContent = count+' selected';
  }
  for (const [id,state] of [['#select-all',true],['#select-none',false]]) {
    $(id).onclick=()=>{
      for (const el of all('.pick:not([hidden]) input[type=checkbox]')) el.checked = state;
      selected();
    };
  }
  form.oninput = event => {
    if (event.target.name.startsWith('rule-') && event.target.value.trim())
      event.target.closest('.pick').querySelector('input[type=checkbox]').checked = true;
    selected();
  };
  form.onsubmit = event => {
    if (!$('[name=projects]:checked')) {
      event.preventDefault();
      preview.textContent = 'Choose at least one project.';
      $('#filter').focus();
    }
  };
  selected();
  $('#preview').onclick=async()=>{
    const data = new URLSearchParams(new FormData(form));
    if (!data.get('name').trim()) data.set('name','Preview');
    const req = controller = new AbortController();
    $('#preview').disabled = true;
    preview.textContent = 'Reading the local cache…';
    try {
      const res = await fetch('/v1/previews',{method:'POST',body:data,signal:req.signal});
      const rows = await res.json();
      if (!res.ok) throw new Error(rows.error || 'Unable to preview');
      preview.textContent = 'Cached preview · no new requests';
      for (const row of rows) {
        const p = document.createElement('p');
        const b = document.createElement('b');
        b.textContent = [row.project,row.version].filter(Boolean).join(' ');
        b.className = row.status === 'match' ? 'good' : row.status === 'waiting' ? '' : 'amber';
        p.append(b, ' · '+row.reason);
        preview.append(p);
      }
    } catch (e) {
      if (!req.signal.aborted) preview.textContent = e.message;
    } finally {
      if (controller === req) $('#preview').disabled = false;
    }
  };
}
function gaps() {
  const rows = all('#results details');
  for(const row of rows) row.hidden = $('#only-gaps').checked && row.dataset.state==='match';
  $('#all-hidden').hidden = rows.some(row => !row.hidden);
}
$('#only-gaps')?.addEventListener('change',gaps);

const log = $('#events');
if(log) log.scrollTop = log.scrollHeight;
if(log?.dataset.key) {
  let timer,stream,refreshing=false,dirty=false;
  const status = $('#connection');
  let cursor = Number(log.lastElementChild?.dataset.id || 0);
  function refreshSoon(){
    dirty = true;
    if(!refreshing && !timer) timer = setTimeout(refresh,320);
  }
  async function refresh(){
    timer=null;
    if (refreshing || document.hidden) return;
    refreshing=true;
    dirty=false;
    try {
      const res=await fetch(location.href,{cache:'no-store'});
      if (res.redirected && new URL(res.url).pathname==='/login') {location.replace('/login');return}
      if (res.status===404) {location.replace('/missions');return}
      if(!res.ok) throw new Error();
      const doc=new DOMParser().parseFromString(await res.text(),'text/html');
      if(doc.querySelector('#events')?.dataset.revision!==log.dataset.revision) {location.reload();return}
      for(const selector of ['.summary','.heading','#results','#history','.head','#ask']){
        const before=$(selector),after=doc.querySelector(selector);
        if(!before || !after || before.isEqualNode(after)) continue;
        const opened=new Set(Array.from(before.querySelectorAll('details[open]'),d=>d.dataset.name));
        for(const d of after.querySelectorAll('details')) d.open=opened.has(d.dataset.name);
        const y=before.scrollTop;
        const focused=before.contains(document.activeElement) ? document.activeElement.closest('details')?.dataset.name : null;
        before.replaceWith(after);
        after.scrollTop=y;
        if(focused) Array.from(after.querySelectorAll('details')).find(d=>d.dataset.name===focused)?.querySelector('summary').focus({preventScroll:true});
      }
      $('.warning')?.remove();
      const warn=doc.querySelector('.warning');
      if(warn) $('main').prepend(warn);
      gaps();
      if(stream && stream.readyState===EventSource.OPEN)status.textContent='Live · UTC';
      else if(!stream || stream.readyState===EventSource.CLOSED){
        // The profile response includes the latest 30 committed events.
        const pinned=log.scrollHeight-log.scrollTop-log.clientHeight<32;
        for(const row of doc.querySelectorAll('#events [data-id]')){
          const id=Number(row.dataset.id);
          if(!Number.isSafeInteger(id)||id<=cursor) continue;
          cursor=id;
          log.append(row);
          if(log.children.length>100) log.firstElementChild.remove();
        }
        if(pinned) log.scrollTop=log.scrollHeight;
        status.textContent='Polling · UTC';
      }
    } catch {
      status.textContent='Refresh failed';
    } finally {
      refreshing=false;
      if(dirty) refreshSoon();
    }
  }
  function listen(){
    if(document.hidden || stream) return;
    if(!window.EventSource){status.textContent='Polling · UTC';refreshSoon();return}
    const current=stream=new EventSource('/v1/missions/'+log.dataset.key+'/events?after='+cursor+'&revision='+log.dataset.revision);
    current.onopen=()=>{
      if(current!==stream) return;
      status.textContent='Live · UTC';
      refreshSoon();
    };
    current.onerror=()=>{
      if(current!==stream) return;
      if(current.readyState===EventSource.CLOSED){
        status.textContent='Polling · UTC';
        refreshSoon();
      }else status.textContent='Reconnecting';
    };
    current.addEventListener('reset',()=>{
      if(current!==stream) return;
      stop();
      location.reload();
    });
    current.onmessage=event=>{
      if(current!==stream) return;
      const row=JSON.parse(event.data);
      if(row.id<=cursor) return;
      cursor=row.id;
      const pinned=log.scrollHeight-log.scrollTop-log.clientHeight<32;
      const line=document.createElement('div');
      line.dataset.id=cursor;
      for(const [tag,value] of [['time',new Date(row.at*1000).toISOString().slice(11,19)],['span',row.kind.toUpperCase()],['p',row.message]]){
        const child=document.createElement(tag);
        child.textContent=value;
        line.append(child);
      }
      log.append(line);
      if(log.children.length>100) log.firstElementChild.remove();
      if(pinned) log.scrollTop=log.scrollHeight;
      refreshSoon();
    };
  }
  function stop(){stream?.close();stream=null}
  document.addEventListener('visibilitychange',()=>document.hidden?stop():listen());
  addEventListener('pagehide',stop);
  addEventListener('pageshow',listen);
  setInterval(()=>{if(!document.hidden) refreshSoon()},60000);
  listen();
}

// Status stays readable without JS. Never replace operator data with a different session.
if ($('#status-data')) {
  const auto = $('#auto-status');
  const warning = $('#status-warning');
  let enabled = true, pending = null, timer = null, selectedHour = null;
  auto.hidden = false;

  function selectHour(hour) {
    if (!hour) return;
    selectedHour = hour.dataset.hour;
    for (const button of all('.hour')) button.setAttribute('aria-pressed', String(button === hour));
    $('.hour-detail').textContent = hour.getAttribute('aria-label');
    for (const step of all('.hour-controls button')) {
      step.disabled = !all('.hour')[Number(selectedHour) + Number(step.dataset.step)];
    }
  }

  document.addEventListener('click', event => {
    const hour = event.target.closest('#status-data .hour');
    if (hour) selectHour(hour);
    const step = event.target.closest('.hour-controls button');
    if (step) {
      const direction = Number(step.dataset.step);
      const hours = all('.hour');
      const index = selectedHour === null ? (direction < 0 ? hours.length - 1 : 0) : Number(selectedHour) + direction;
      selectHour(hours[index]);
    }
  });

  document.addEventListener('keydown', event => {
    if (!event.target.matches('#status-data .hour')) return;
    const index = Number(event.target.dataset.hour);
    const hours = all('.hour');
    const next = {ArrowLeft:index-1, ArrowRight:index+1, Home:0, End:hours.length-1}[event.key];
    if (!hours[next]) return;
    event.preventDefault();
    selectHour(hours[next]);
    hours[next].focus();
  });

  function stopRefresh() {
    clearTimeout(timer);
    pending?.abort();
    pending = null;
  }

  function scheduleRefresh() {
    clearTimeout(timer);
    if (enabled && !document.hidden) timer = setTimeout(refreshStatus, 15000);
  }

  async function refreshStatus() {
    if (pending || document.hidden || !enabled) return;
    const controller = pending = new AbortController();
    const deadline = setTimeout(() => controller.abort(), 10000);
    try {
      const response = await fetch('/status', {cache:'no-store', signal:controller.signal, redirect:'error'});
      if (!response.ok) throw new Error();
      const doc = new DOMParser().parseFromString(await response.text(), 'text/html');
      if (pending !== controller) return;
      const before = $('#status-data'), after = doc.querySelector('#status-data');
      if (!after || before.dataset.scope !== after.dataset.scope) {
        location.reload();
        return;
      }
      const activeHour = document.activeElement?.dataset.hour;
      const activeStep = document.activeElement?.dataset.step;
      before.replaceWith(after);
      const nextSignal = doc.querySelector('.signal');
      if (nextSignal) $('.signal')?.replaceWith(nextSignal);
      if (selectedHour !== null) selectHour(after.querySelector('[data-hour="'+selectedHour+'"]'));
      if (activeStep) after.querySelector('[data-step="'+activeStep+'"]')?.focus({preventScroll:true});
      if (activeHour) after.querySelector('[data-hour="'+activeHour+'"]')?.focus({preventScroll:true});
      warning.hidden = true;
    } catch {
      if (pending !== controller) return;
      $('#status-data').dataset.stale = 'true';
      warning.textContent = 'Connection lost. Showing the last successful update. Current worker status is unknown.';
      warning.hidden = false;
      const signal = $('.signal');
      if (signal) {
        signal.className = 'signal offline';
        signal.textContent = 'Worker unknown';
      }
      $('.service-health h2').textContent = 'Unknown';
      $('.service-health dl dd').textContent = 'Unknown';
      $('.service-health dl dd').classList.remove('good');
      $('.service-health h2 + p').textContent = 'Reconnect to check the worker and database.';
    } finally {
      clearTimeout(deadline);
      if (pending === controller) {
        pending = null;
        scheduleRefresh();
      }
    }
  }

  auto.onclick = () => {
    enabled = !enabled;
    auto.setAttribute('aria-pressed',String(enabled));
    auto.textContent = enabled ? 'Auto · 15 s' : 'Auto paused';
    if (enabled) refreshStatus();
    else stopRefresh();
  };
  document.addEventListener('visibilitychange', () => document.hidden ? stopRefresh() : refreshStatus());
  window.addEventListener('pagehide', stopRefresh);
  window.addEventListener('pageshow', event => { if (event.persisted) refreshStatus(); });
  scheduleRefresh();
}
