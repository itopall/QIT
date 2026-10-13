'use strict';
const QITCalendarEditor = (() => {
  const tabId = crypto.randomUUID();
  const channel = 'BroadcastChannel' in window ? new BroadcastChannel('qit-calendar-editor') : null;
  const state = {status:'YOK', epoch:0, editId:null, previewId:null, approvalId:null,
    digest:null, sourceDigest:null, source:null, canonical:null, rows:null, horizon:'10', revision:0,
    dirty:false, pending:false, generation:0, machine:null, kind:'available',
    pages:{available:0,maintenance:0}};
  const root=$('calendar-editor'), rowsNode=$('calendar-rows');
  const safe = s => typeof s==='string' && /^(0|[1-9][0-9]*)$/.test(s) &&
    s.length<=16 && Number.isSafeInteger(Number(s));
  const message=(text,error=false)=>{status('calendar-status',text,error)};
  const closeDecisions=()=>{
    resultRevision++; scenarioRevision++; baselineDecision=null;scenarioDownload=null;
    productionV2Approval=null;productionV2ScenarioOperationId=null;canonical=null;
    $('solve').disabled=true;$('result').replaceChildren(el('p','Yeni onay bekleniyor.','muted'));
    $('model-preview').replaceChildren();
  };
  const broadcast=()=>{if(channel)channel.postMessage({epoch:state.epoch})};
  const headers=()=>({'Content-Type':'application/json','X-QIT-Tab-ID':tabId});
  async function request(path,body){
    const controller=new AbortController(), timer=setTimeout(()=>controller.abort(),path==='editor/state'?2000:30000);
    try{
      const response=await fetch('/v1/business/production/'+path,
        {method:'POST',headers:headers(),body:JSON.stringify(body),signal:controller.signal});
      const data=await response.json();
      if(!response.ok){
        const error=new Error(data.error?.code||'İstek başarısız.');
        error.code=data.error?.code;error.issues=data.error?.details?.issues||[];
        throw error;
      }
      return data;
    }finally{clearTimeout(timer)}
  }
  async function poll(){
    const data=await request('editor/state',{});
    if(state.status!=='YOK' && (data.session_epoch!==state.epoch ||
        !data.tab_id_matches || data.status!==state.status)){
      failClosed('Takvim kaydı başka sekmede değişti veya süresi doldu. Kaynağı yeniden açın.');
    }
    return data;
  }
  async function beforeDecision(){
    if(state.status!=='APPROVED'||!state.approvalId)return false;
    try{await poll();return state.status==='APPROVED'}catch{failClosed('Sunucu durumu doğrulanamadı. Kaynağı yeniden açın.');return false}
  }
  async function verifyPacket(packet, expectedEpoch, expectedDigest){
    if(state.status!=='APPROVED'||state.epoch!==expectedEpoch||state.digest!==expectedDigest)return false;
    const problem=packet?.baseline?.problem||packet?.problem;
    if(!problem||!crypto.subtle)return false;
    const unicodeOrder=(left,right)=>{
      const a=Array.from(left,c=>c.codePointAt(0)),b=Array.from(right,c=>c.codePointAt(0));
      for(let i=0;i<Math.min(a.length,b.length);i++)if(a[i]!==b[i])return a[i]-b[i];
      return a.length-b.length;
    };
    const stable=value=>Array.isArray(value)?'['+value.map(stable).join(',')+']':
      value&&typeof value==='object'?
        '{'+Object.keys(value).sort(unicodeOrder).map(key=>JSON.stringify(key)+':'+stable(value[key])).join(',')+'}':
        JSON.stringify(value);
    const bytes=new TextEncoder().encode(stable(problem));
    const digest=Array.from(new Uint8Array(await crypto.subtle.digest('SHA-256',bytes)))
      .map(x=>x.toString(16).padStart(2,'0')).join('');
    return state.status==='APPROVED'&&state.epoch===expectedEpoch&&digest===expectedDigest;
  }
  function failClosed(text){
    state.generation++;state.status='YOK';state.editId=null;state.previewId=null;
    state.approvalId=null;state.pending=false;state.dirty=false;closeDecisions();
    root.hidden=true;$('calendar-edit-import').disabled=true;message(text,true);
    syncProductionEntry();
  }
  async function invalidateOwned(){
    for(let attempt=0;attempt<3;attempt++){
      const live=await request('editor/state',{});
      if(live.status==='YOK')return;
      if(!live.tab_id_matches)throw new Error('Editör artık bu sekmeye ait değil.');
      try{await request('invalidate',{session_epoch:live.session_epoch});return}
      catch(error){if(error.code!=='EDITOR_EPOCH_STALE')throw error}
    }
    throw new Error('Editör iptali doğrulanamadı.');
  }
  function beforeLeave(){
    if(state.status==='YOK')return true;
    if(state.dirty&&!window.confirm('Kaydedilmemiş takvim değişiklikleri atılsın mı?'))return false;
    failClosed('Takvim düzenlemesi kapatıldı.');
    productionV2PendingInvalidation=productionV2PendingInvalidation.catch(()=>{})
      .then(invalidateOwned);
    return true;
  }
  function sourceFromManual(){
    saveGrid();
    const jobs=ids($('entities').value),machines=ids($('targets').value),processing_times={};
    const job_eligibility={};
    for(const job of jobs){
      const row={};
      for(const machine of machines){
        const raw=matrixValues[SCHED+'|'+job+'|'+machine]??'';
        if(raw!=='')row[machine]=raw;
      }
      processing_times[job]=row;
      const eligible=machines.filter(m=>Object.hasOwn(row,m));
      if(eligible.length&&eligible.length<machines.length)job_eligibility[job]=eligible;
    }
    const result={problem_id:'web-local',jobs,machines,processing_times};
    if(Object.keys(job_eligibility).length)result.job_eligibility=job_eligibility;
    return result;
  }
  async function start(source){
    if(state.pending)return;
    closeDecisions();state.pending=true;const generation=++state.generation;
    root.hidden=false;message('Takvim editörü açılıyor…');
    try{
      await productionV2PendingInvalidation;
      if(generation!==state.generation)return;
      const current=await request('editor/state',{});
      if(generation!==state.generation)return;
      const data=await request('editor/start',{source,session_epoch:current.session_epoch});
      if(generation!==state.generation)return;
      state.epoch=data.session_epoch;state.status='EDITING';state.editId=data.edit_id;
      state.previewId=null;state.approvalId=null;state.digest=null;
      state.source=data.source_canonical;state.sourceDigest=data.source_sha256;state.canonical=null;
      state.horizon=String(data.source_canonical.horizon??10);
      performance.mark('qit-editor-initial-start');
      state.rows={};
      for(const machine of data.source_canonical.machines){
        const calendar=data.source_canonical.machine_calendars?.[machine]||{available:[],maintenance:[]};
        state.rows[machine]={};
        for(const kind of ['available','maintenance'])
          state.rows[machine][kind]=(calendar[kind]||[]).map(([start,end])=>({
            row_id:crypto.randomUUID(),start:String(start),end:String(end)}));
      }
      state.machine=data.source_canonical.machines[0];state.kind='available';
      state.pages={available:0,maintenance:0};
      state.revision=0;state.dirty=false;state.pending=false;
      productionPreview=null;$('production-approve').disabled=true;
      $('calendar-summary').replaceChildren();$('calendar-errors').replaceChildren();
      render();broadcast();message('Takvimi düzenleyip doğrulayın.');
      performance.mark('qit-editor-initial-end');
      performance.measure('qit-editor-initial','qit-editor-initial-start','qit-editor-initial-end');
    }catch(error){if(generation===state.generation)failClosed('Editör açılamadı: '+error.message+' Kaynağı yeniden açın.')}
  }
  function clearIssues(){
    $('calendar-errors').replaceChildren();$('calendar-horizon').removeAttribute('aria-invalid');
    $('calendar-horizon-error').textContent='';
    rowsNode.querySelectorAll('[aria-invalid]').forEach(n=>n.removeAttribute('aria-invalid'));
    rowsNode.querySelectorAll('.calendar-field-error').forEach(n=>n.textContent='');
  }
  function touched(){
    state.revision++;state.dirty=true;state.canonical=null;state.previewId=null;
    closeDecisions();clearIssues();$('calendar-approve').disabled=true;
  }
  function render(){
    performance.mark('qit-editor-render-start');
    root.hidden=false;
    $('manual-editor').hidden=true;
    $('calendar-edit-manual').disabled=state.status==='EDITING';
    const select=$('calendar-machine');select.replaceChildren();
    for(const machine of state.source.machines){
      const option=el('option',machine);option.value=machine;select.append(option);
    }
    select.value=state.machine;
    $('calendar-horizon').value=state.horizon;$('calendar-unit').value='minute';
    $('calendar-horizon').disabled=state.status!=='EDITING'||state.pending;
    rowsNode.replaceChildren();
    const kinds=el('div');kinds.className='actions';
    for(const kind of ['available','maintenance']){
      const button=el('button',kind==='available'?'Çalışma (available)':'Bakım (maintenance)',
        state.kind===kind?'active':'subtle');
      button.type='button';button.setAttribute('aria-pressed',String(state.kind===kind));
      button.addEventListener('click',()=>{state.kind=kind;render()});
      kinds.append(button);
    }
    rowsNode.append(kinds);renderKind(state.kind);
    $('calendar-validate').disabled=state.status!=='EDITING'||state.pending;
    $('calendar-approve').disabled=state.status!=='PREVIEWED'||state.pending;
    $('calendar-cancel').disabled=state.status==='YOK'||state.pending;
    performance.mark('qit-editor-render-end');
    performance.measure('qit-editor-render','qit-editor-render-start','qit-editor-render-end');
  }
  function renderKind(kind){
    const data=state.rows[state.machine][kind],page=state.pages[kind];
    const section=el('section');section.className='calendar-kind';
    section.append(el('h4',kind==='available'?'Çalışma aralıkları (available)':'Bakım aralıkları (maintenance)'));
    section.append(el('p',data.length+' aralık · Sayfa '+(page+1)+'/'+Math.max(1,Math.ceil(data.length/50))));
    const table=el('table'),head=el('thead'),heading=el('tr');
    for(const title of ['#','Başlangıç','Bitiş',''])heading.append(el('th',title));
    head.append(heading);table.append(head);const body=el('tbody');
    for(let index=page*50;index<Math.min(data.length,(page+1)*50);index++){
      const row=data[index],tr=el('tr');tr.append(el('th',index+1));
      for(const field of ['start','end']){
        const cell=el('td'),input=el('input');input.type='text';input.inputMode='numeric';
        input.value=row[field];input.disabled=state.status!=='EDITING'||state.pending;
        input.setAttribute('aria-label',state.machine+' '+kind+' '+(index+1)+' '+field);
        input.dataset.rowId=row.row_id;input.dataset.field=field;
        const err=el('small');err.className='calendar-field-error';err.id='calendar-error-'+row.row_id+'-'+field;
        input.setAttribute('aria-describedby',err.id);
        input.addEventListener('input',()=>{row[field]=input.value;touched()});
        cell.append(input,err);tr.append(cell);
      }
      const cell=el('td'),remove=el('button','Sil','subtle');remove.type='button';
      remove.disabled=state.status!=='EDITING'||state.pending;
      remove.setAttribute('aria-label',state.machine+' '+kind+' '+(index+1)+' sil');
      remove.addEventListener('click',()=>{
        data.splice(index,1);touched();state.pages[kind]=Math.min(page,Math.max(0,Math.ceil(data.length/50)-1));
        render();const visible=rowsNode.querySelector('.calendar-kind');
        const buttons=visible.querySelectorAll('tbody button');
        (buttons[Math.min(index-page*50,buttons.length-1)]||visible.querySelector('.calendar-add'))?.focus();
      });
      cell.append(remove);tr.append(cell);body.append(tr);
    }
    table.append(body);section.append(table);
    const controls=el('div');controls.className='actions';
    const previous=el('button','Önceki sayfa','subtle'),next=el('button','Sonraki sayfa','subtle');
    previous.type=next.type='button';previous.disabled=page===0;
    next.disabled=(page+1)*50>=data.length;
    previous.addEventListener('click',()=>{state.pages[kind]--;render();});
    next.addEventListener('click',()=>{state.pages[kind]++;render();});
    const add=el('button','Aralık ekle','subtle');add.type='button';add.className+=' calendar-add';
    add.disabled=state.status!=='EDITING'||state.pending;
    add.addEventListener('click',()=>{
      data.push({row_id:crypto.randomUUID(),start:'0',end:'1'});
      state.pages[kind]=Math.floor((data.length-1)/50);touched();render();
      rowsNode.querySelector('[data-row-id="'+data[data.length-1].row_id+'"][data-field="start"]')?.focus();
    });
    controls.append(previous,next,add);section.append(controls);rowsNode.append(section);
  }
  function showIssue(issue){
    const summary=$('calendar-errors');summary.replaceChildren();
    const button=el('button',issue.message||issue.code,'subtle');button.type='button';
    summary.append(button);
    if(issue.machine_id&&state.rows[issue.machine_id]){
      state.machine=issue.machine_id;
      if(issue.kind)state.kind=issue.kind;
      if(issue.kind&&Number.isInteger(issue.index))state.pages[issue.kind]=Math.floor(issue.index/50);
      render();
    }
    const target=issue.field==='horizon' ? $('calendar-horizon'):
      rowsNode.querySelector('[data-row-id="'+issue.row_id+'"][data-field="'+
        (issue.field==='calendar'?'start':issue.field)+'"]');
    if(target){
      target.setAttribute('aria-invalid','true');
      const err=$(target.getAttribute('aria-describedby'));if(err)err.textContent=issue.message;
      button.addEventListener('click',()=>target.focus());target.focus();
    }else{button.addEventListener('click',()=>summary.focus());summary.focus()}
  }
  function showDiff(problem){
    const summary=$('calendar-summary');summary.replaceChildren(el('h4','Önizlenen değişiklikler'));
    summary.append(el('p','Kaynak SHA-256: '+state.sourceDigest+
      ' · Yeni SHA-256: '+state.digest));
    if(state.source.horizon!==problem.horizon)
      summary.append(el('p','Ufuk: '+(state.source.horizon??'yok')+' → '+problem.horizon));
    const diffLines=[];
    for(const machine of problem.machines)for(const kind of ['available','maintenance']){
      const old=state.source.machine_calendars?.[machine]?.[kind]||[];
      const current=problem.machine_calendars[machine][kind];
      for(let i=0;i<Math.max(old.length,current.length);i++)
        if(JSON.stringify(old[i])!==JSON.stringify(current[i])){
          diffLines.push(machine+' '+kind+' #'+(i+1)+': '+
            (old[i]?JSON.stringify(old[i]):'—')+' → '+
            (current[i]?JSON.stringify(current[i]):'—'));
        }
    }
    if(diffLines.length)summary.append(el('pre',diffLines.join('\n')));
    if(!diffLines.length&&state.source.horizon===problem.horizon)
      summary.append(el('p','Özgün takvim ve ufuk değişmedi.'));
    const technical=el('details');technical.append(el('summary','Tam canonical JSON'),
      el('pre',JSON.stringify(problem,null,2)));summary.append(technical);
  }
  async function preview(){
    if(state.status!=='EDITING'||state.pending)return;
    if(!safe(state.horizon)||state.horizon==='0'){
      showIssue({field:'horizon',message:'Pozitif güvenli tamsayı gerekli.'});return;
    }
    state.pending=true;render();const generation=state.generation;
    const payload={edit_id:state.editId,session_epoch:state.epoch,editor_revision:state.revision,
      horizon:state.horizon,time_unit:'minute',machine_calendars:state.rows};
    try{
      const data=await request('editor/preview',payload);
      if(generation!==state.generation)return;
      state.status='PREVIEWED';state.previewId=data.preview_id;state.editId=null;
      state.epoch=data.session_epoch;state.digest=data.canonical_sha256;
      state.canonical=data.canonical_problem;state.pending=false;state.dirty=false;
      render();showDiff(data.canonical_problem);
      message('Düzenlenen canonical önizlendi. Açıkça onaylayın.');broadcast();
    }catch(error){
      if(generation!==state.generation)return;
      state.pending=false;render();
      if(error.code==='EDITOR_INVALID_FIELD'||error.code==='EDITOR_INTERVAL_LIMIT'){
        if(error.issues[0])showIssue(error.issues[0]);message('Alanları düzeltip aynı taslağı yeniden doğrulayın.',true);
      }else failClosed('Önizleme belirsiz veya eskimiş: '+error.message+' Kaynağı yeniden açın.');
    }
  }
  async function approve(){
    if(state.status!=='PREVIEWED'||state.pending)return;
    state.pending=true;render();const generation=state.generation;
    try{
      const data=await request('approve',{preview_id:state.previewId,canonical_sha256:state.digest,
        session_epoch:state.epoch});
      if(generation!==state.generation)return;
      state.status='APPROVED';state.approvalId=data.approval_id;state.epoch=data.session_epoch;
      state.pending=false;productionV2Approval=data.approval_id;canonical=state.canonical;
      $('time-unit').value='dakika';renderModel({canonical_problem:canonical,classification:SCHED,status:'READY'});
      updateQuantumOption();setBusy(false);render();broadcast();
      message('Bu takvim sürümü onaylandı. Çözüm açıldı.');
    }catch(error){if(generation===state.generation)failClosed('Onay belirsiz: '+error.message+' Kaynağı yeniden açın.')}
  }
  async function cancel(){
    if(state.status==='YOK')return;
    failClosed('Takvim taslağı atıldı.');
    try{await invalidateOwned()}catch{message('İptal yanıtı alınamadı; yeni kaynak açın.',true)}
  }
  $('calendar-start-manual').addEventListener('click',()=>start({kind:'manual',manual_problem:sourceFromManual()}));
  $('calendar-edit-manual').addEventListener('click',()=>{
    if(state.status==='PREVIEWED'||state.status==='APPROVED')
      start({kind:state.status==='PREVIEWED'?'import_preview':'import_approval',
        id:state.status==='PREVIEWED'?state.previewId:state.approvalId,canonical_sha256:state.digest});
  });
  $('calendar-edit-import').addEventListener('click',()=>{
    if(!productionPreview||productionPreview.schema_version!==2)return;
    start({kind:productionV2Approval?'import_approval':'import_preview',
      id:productionV2Approval||productionPreview.preview_id,
      canonical_sha256:productionPreview.canonical_sha256});
  });
  $('calendar-machine').addEventListener('change',()=>{state.machine=$('calendar-machine').value;state.pages={available:0,maintenance:0};render()});
  $('calendar-horizon').addEventListener('input',()=>{state.horizon=$('calendar-horizon').value;touched()});
  $('calendar-validate').addEventListener('click',preview);
  $('calendar-approve').addEventListener('click',approve);
  $('calendar-cancel').addEventListener('click',cancel);
  if(channel)channel.addEventListener('message',event=>{
    if(state.status!=='YOK'&&event.data?.epoch!==state.epoch)
      failClosed('Takvim başka sekmede değişti. Kaynağı yeniden açın.');
  });
  setInterval(()=>{if(state.status!=='YOK')poll().catch(()=>failClosed('Sunucu durumu doğrulanamadı.'))},2000);
  window.addEventListener('focus',()=>{if(state.status!=='YOK')poll().catch(()=>failClosed('Sunucu durumu doğrulanamadı.'))});
  document.addEventListener('visibilitychange',()=>{if(!document.hidden&&state.status!=='YOK')poll().catch(()=>failClosed('Sunucu durumu doğrulanamadı.'))});
  window.addEventListener('beforeunload',event=>{if(state.dirty){event.preventDefault();event.returnValue=''}});
  return {state,tabId,beforeDecision,beforeLeave,failClosed,verifyPacket,invalidateOwned};
})();
window.QITCalendarEditor=QITCalendarEditor;
