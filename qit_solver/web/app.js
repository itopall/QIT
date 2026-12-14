'use strict';
const $ = id => document.getElementById(id);
const RA = 'constrained_resource_allocation';
const SCHED = 'parallel_machine_scheduling';
const names = {constrained_resource_allocation:'Kaynak Atama', parallel_machine_scheduling:'Makine Çizelgeleme'};
const solvers = {cp_sat:'CP-SAT', exact_reference:'Kesin Çözüm', classical_heuristic:'Klasik Sezgisel', quantum_local:'Deneysel Kuantum', adaptive_lns:'Adaptive LNS', adaptive_lns_matched:'Adaptive LNS (Matched)'};
const fieldNames = {objective:'Amaç', tasks:'Görevler',resources:'Kaynaklar',capacities:'Kapasiteler',cost_matrix:'Atama maliyetleri',jobs:'İşler',machines:'Makineler',processing_times:'İşlem süreleri',problem_id:'Problem kimliği'};
let productionV2Approval = null;
let productionV2ScenarioOperationId = null;
let canonical = null, draft = null, busy = false, matrixValues = {}, capacityValues = {}, currentFamily = RA, workflow = 'advanced', baselineDecision=null, scenarioDownload=null, scenarioRevision=0, resultRevision=0;
const el = (tag, text, className) => { const node=document.createElement(tag); if(text !== undefined) node.textContent=String(text); if(className) node.className=className; return node; };
const ids = value => value.split(',').map(x=>x.trim()).filter(Boolean);
function status(id, message, error=false) { const node=$(id); node.textContent=message; node.classList.toggle('error',error); }
function invalidate() { resultRevision++; baselineDecision=null; scenarioDownload=null; canonical=null; setBusy(false); $('solve').disabled=true; $('model-preview').replaceChildren(); $('result').replaceChildren(el('p','Çözüm burada görünecek.','muted')); status('work-status','Veriler değişti. Problemi yeniden doğrulayın.'); }
function invalidateDraft(){ resultRevision++; draft=null; setBusy(false); $('approve').checked=false; $('approve').disabled=true; $('solve-draft').disabled=true; $('draft-preview').replaceChildren(); status('draft-status','Açıklama değişti. Yeniden yorumlayın.'); }
function saveGrid(){ document.querySelectorAll('[data-cost]').forEach(x=>matrixValues[x.dataset.cost]=x.value); document.querySelectorAll('[data-capacity]').forEach(x=>capacityValues[x.dataset.capacity]=x.value); }
function drawGrid(preserveDom = true){ if(preserveDom) saveGrid(); const family=$('family').value, entities=ids($('entities').value), targets=ids($('targets').value); $('ra-fields').hidden=family!==RA; $('entities-label').textContent=family===RA?'Görevler':'İşler'; $('targets-label').textContent=family===RA?'Kaynaklar':'Makineler'; $('entities').placeholder=workflow==='advanced'?(family===RA?'T1,T2,T3':'J1,J2,J3'):(family===RA?'Paketleme,Kalite Kontrol,Montaj,Sevkiyat':'Parça-A,Parça-B,Parça-C'); $('targets').placeholder=workflow==='advanced'?(family===RA?'R1,R2':'M1,M2'):(family===RA?'Ahmet,Mehmet,Ayşe':'CNC-1,CNC-2,Lazer-1'); $('entities-label').textContent=workflow==='workforce'?'İşler / Görevler':workflow==='production'?'Üretim Emirleri':$('entities-label').textContent; $('targets-label').textContent=workflow==='workforce'?'Çalışanlar':workflow==='production'?'Makineler':$('targets-label').textContent; $('capacity-title').textContent=workflow==='workforce'?'Günlük iş kapasitesi':'Kapasiteler'; $('matrix-title').textContent=family===RA?'Atama Değerleri':'İşlem Süreleri'; $('matrix-help').textContent=family===RA?'Düşük değer, bu atamanın daha tercih edilir / daha düşük maliyetli olduğunu gösterir. Değerin anlamını siz seçin.':'Değer, ilgili üretim emrinin o makinede tamamlanması için gereken süreyi temsil eder.'; $('value-options').hidden=workflow==='advanced'; $('cost-options').hidden=family!==RA; $('time-options').hidden=family===RA; const caps=$('capacities'); caps.replaceChildren(); if(family===RA) for(const target of targets){ const wrap=el('div'); const label=el('label',target+(workflow==='workforce'?' iş kapasitesi':' kapasitesi')); const input=el('input'); input.type='number';input.step='1';input.dataset.capacity=target;input.value=capacityValues[target]??'';label.append(input);wrap.append(label);caps.append(wrap); }
 const head=$('matrix').tHead, body=$('matrix').tBodies[0];head.replaceChildren();body.replaceChildren();const row=el('tr');row.append(el('th',family===RA?'Görev':'İş'));for(const target of targets) row.append(el('th',target));if(family===RA && $('drop').checked) row.append(el('th','Atanmayan iş cezası'));head.append(row);for(const entity of entities){const tr=el('tr');tr.append(el('th',entity)); const columns=[...targets,...(family===RA&&$('drop').checked?['DROP']:[])];for(const target of columns){const cell=el('td'),input=el('input');input.type='number';input.step='any';input.setAttribute('aria-label',entity+' '+target+(target==='DROP'?' bırakma cezası':family===RA?' maliyeti':' işlem süresi'));input.dataset.cost=family+'|'+entity+'|'+target;input.value=matrixValues[input.dataset.cost]??'';cell.append(input);tr.append(cell)}body.append(tr)} invalidate(); updateLnsOption(); }
function number(raw){ if(raw.trim()==='') return null; const value=Number(raw); return Number.isFinite(value)?value:raw; }
function collect(){saveGrid();const family=$('family').value,entities=ids($('entities').value),targets=ids($('targets').value),out={problem_id:'web-local',problem_kind:family,objective:family===RA?'total_cost':'makespan'};out[family===RA?'tasks':'jobs']=entities;out[family===RA?'resources':'machines']=targets;const matrix={};for(const entity of entities){matrix[entity]={};for(const target of targets){const raw=matrixValues[family+'|'+entity+'|'+target]??'';if(raw.trim()!=='') matrix[entity][target]=number(raw)}if(family===RA&&$('drop').checked){const raw=matrixValues[family+'|'+entity+'|DROP']??'';if(raw.trim()!=='')matrix[entity].DROP=number(raw)}}out[family===RA?'cost_matrix':'processing_times']=matrix;if(family===SCHED){const eligibility={};for(const entity of entities){const eligible=targets.filter(target=>Object.hasOwn(matrix[entity],target));if(eligible.length&&eligible.length<targets.length)eligibility[entity]=eligible}if(Object.keys(eligibility).length)out.job_eligibility=eligibility}if(family===RA){out.drop_enabled=$('drop').checked;out.capacities={};for(const target of targets){const raw=capacityValues[target]??'';if(raw.trim()!=='')out.capacities[target]=number(raw)}}return out;}
// #408: kapasite doluyken çözüm isteği sunucuda sırada bekler (bağlantı açık kalır).
const SOLVE_QUEUE_HINT=' Çözücü doluysa sıranız gelene kadar (en çok 1 dk) beklenir.';
// #467: canlı sıra numarası. Çözüm isteği rastgele bir jetonla gider; istek sürerken sunucuya kuyruktaki yeri
// sorulur. Yalnız gerçekten sırada beklerken gösterilir (anında başlayan çözümde gösterge hiç açılmaz).
const SOLVE_PATH=/^\/v1\/(solve|solve-draft|solve-intake|business\/solve|business\/allocation\/solve|decision\/(solve|compare|scenario)|business\/production\/decision\/(solve|compare|scenario))$/;
window.QITSolveQueue=(()=>{
  const POLL_MS=1500,FIRST_POLL_MS=1000;let active=null;
  const node=()=>document.getElementById('solve-queue-status');
  function show(text){const n=node();if(!n)return;if(n.textContent!==text)n.textContent=text;n.hidden=!text}
  function newToken(){const bytes=new Uint8Array(16);crypto.getRandomValues(bytes);return Array.from(bytes,b=>b.toString(16).padStart(2,'0')).join('')}
  function begin(){
    const token=newToken(),run={token,done:false,queued:false,timer:null};
    if(active)active.done=true;active=run;
    async function poll(){
      if(run.done)return;
      try{
        const response=await fetch('/v1/solver/queue/'+token,{cache:'no-store',credentials:'same-origin'});
        if(run.done)return;
        if(response.ok){
          const data=await response.json();
          if(run.done)return;
          if(data.state==='queued'){run.queued=true;show(data.position===1?'Çözücü dolu: sıradaki sizsiniz.':`Çözücü dolu: sıranız ${data.position}. Önünüzde ${data.queued_ahead} istek var.`)}
          else if(run.queued)show('Sıranız geldi, çözüm hesaplanıyor…');
        }
      }catch{}
      if(!run.done)run.timer=setTimeout(poll,POLL_MS);
    }
    run.timer=setTimeout(poll,FIRST_POLL_MS);
    return{headers:{'X-QIT-Queue-Token':token},end(){run.done=true;clearTimeout(run.timer);if(active===run){active=null;show('')}}};
  }
  return{begin};
})();
async function post(path,payload){
  const approval=productionV2Approval,editor=window.QITCalendarEditor;
  const queue=SOLVE_PATH.test(path)?window.QITSolveQueue.begin():null;
  const editorDecision=path.startsWith('/v1/business/production/decision/')&&editor?.state.status==='APPROVED';
  let requestEpoch=null,requestDigest=null,requestGeneration=null;
  try{
    let headers={'Content-Type':'application/json',...(queue?queue.headers:{})};
    if(editorDecision){
      if(!await editor.beforeDecision())throw new Error('Takvim onayı güncel değil.');
      requestEpoch=editor.state.epoch;requestDigest=editor.state.digest;
      requestGeneration=editor.state.generation;
      payload={...payload,session_epoch:requestEpoch,canonical_sha256:requestDigest};
      headers['X-QIT-Tab-ID']=editor.tabId;
    }
    const response=await fetch(path,{method:'POST',headers,body:JSON.stringify(payload)});
    let data;try{data=await response.json()}catch{throw new Error('Sunucudan geçerli yanıt alınamadı.')}
    if(!response.ok){
      const error=data?.error;
      throw new Error((error?.code?error.code+': ':'')+(error?.message||'İstek başarısız.')+
        (error?.details?.intake?.missing_fields?.length?' Eksik: '+error.details.intake.missing_fields.join(', '):''));
    }
    if(editorDecision&&!await editor.verifyPacket(data,requestEpoch,requestDigest))
      throw new Error('Karar canonical özeti uyuşmuyor.');
    return data;
  }catch(error){
    const superseded=editorDecision&&(approval!==productionV2Approval||
      requestGeneration!==editor.state.generation||requestEpoch!==editor.state.epoch||
      requestDigest!==editor.state.digest);
    if(editorDecision&&!superseded)editor.failClosed('Karar sonucu doğrulanamadı. Kaynağı yeniden açın.');
    else if(!editorDecision&&path.startsWith('/v1/business/production/decision/')&&approval&&
      approval===productionV2Approval&&(!payload.operation_id||payload.operation_id===productionV2ScenarioOperationId))
      clearProductionPreview();
    throw error;
  }finally{queue?.end()}
}
function setBusy(value){busy=value;for(const id of ['validate','interpret','interpret-llm','example'])$(id).disabled=value;$('solve').disabled=value||!canonical;$('solve-draft').disabled=value||!draft||draft.status!=='DRAFT_READY'||!$('approve').checked;syncLlmConsent();}
function pair(dl,key,value){const wrap=el('div');wrap.append(el('dt',key),el('dd',value));dl.append(wrap)}
function renderModel(data){const node=$('model-preview');node.replaceChildren();const canonicalProblem=data.canonical_problem;if(canonicalProblem){const dl=el('dl');pair(dl,'Problem',workflow==='workforce'?'İşleri çalışanlara dağıt':workflow==='production'?'Üretim planı oluştur':names[data.classification]||data.classification);pair(dl,'Amaç',canonicalProblem.tasks?'Toplam '+$('cost-unit').value.toLocaleLowerCase('tr-TR')+' değerini en aza indir':'Planın toplam süresini en aza indir');pair(dl,canonicalProblem.tasks?'İşler':'Üretim Emirleri',(canonicalProblem.tasks||canonicalProblem.jobs).join(', '));pair(dl,canonicalProblem.resources?(workflow==='workforce'?'Çalışanlar':'Kaynaklar'):'Makineler',(canonicalProblem.resources||canonicalProblem.machines).join(', '));node.prepend(el('h3','QIT Probleminizi Böyle Modelledi'));node.append(dl);if(canonicalProblem.capacities)node.append(el('p','Kısıtlar: '+Object.entries(canonicalProblem.capacities).map(([r,c])=>`${r} en fazla ${c} iş`).join(' · ')));const technical=el('details');technical.append(el('summary','Teknik modeli göster'),el('pre',JSON.stringify(canonicalProblem,null,2)));node.append(technical);if(workflow==='advanced')for(const [label,key] of [['Kapasiteler','capacities'],['Atama maliyetleri','cost_matrix'],['İşlem süreleri','processing_times'],['Görev uygunluğu','task_eligibility'],['İş uygunluğu','job_eligibility'],['Bırakma cezaları','drop_penalties']])if(canonicalProblem[key]){node.append(el('h3',label),el('pre',JSON.stringify(canonicalProblem[key],null,2)))}if(canonicalProblem.tasks)node.append(el('p',canonicalProblem.drop_enabled?'Bazı işler atanmadan bırakılabilir.':'Tüm işlerin atanması zorunlu.'))}else{node.append(el('p','Durum: '+data.status));if(data.missing_fields?.length)node.append(el('p','Eksik Bilgiler: '+data.missing_fields.map(x=>fieldNames[x]||x).join(', ')));if(data.status==='INVALID'){const issue=friendlyIssue(collect());node.append(el('p',issue.message,'message error'));node.append(el('p','Girilen işler: '+ids($('entities').value).join(', ')));if(issue.recovery)node.append(el('p',issue.recovery))}else if(data.classification_reasons?.length)node.append(el('p','Bilgilerinizi gözden geçirin.'))}}
function updateLnsOption(){const opt=$('solver')?.querySelector('[value=adaptive_lns]');if(!opt)return;const isSched=$('family')?.value===SCHED||Boolean(canonical?.jobs);const nTasks=canonical?.tasks?canonical.tasks.length:ids($('entities')?.value||'').length;if(isSched){opt.disabled=true;opt.textContent='Adaptive LNS (Çizelgelemede Desteklenmez)';if($('solver').value==='adaptive_lns')$('solver').value='auto'}else if(nTasks>0&&nTasks<=4){opt.disabled=true;opt.textContent='Adaptive LNS (Desteklenmez: n ≤ 4 görev)';if($('solver').value==='adaptive_lns')$('solver').value='auto'}else{opt.disabled=false;opt.textContent='Adaptive LNS (Büyük Komşuluk Sezgisel)'}}
function updateQuantumOption(){const old=$('solver').querySelector('[value=quantum_local]');if(old)old.remove();if(canonical?.tasks&&canonical.tasks.length*(canonical.resources.length+(canonical.drop_enabled?1:0))<=16){const option=el('option','Deneysel Kuantum — yerel simülasyon');option.value='quantum_local';$('solver').append(option)}else if($('solver').value==='quantum_local')$('solver').value='auto'}
async function validate(){if(businessActive())return validateBusiness();setBusy(true);status('work-status','Problem doğrulanıyor…');try{const model=await post('/v1/model',{problem:collect()});renderModel(model);if(model.status==='READY'){canonical=model.canonical_problem;updateQuantumOption();updateLnsOption();status('work-status','Çözmeye hazır. Modeli inceleyip Çöz düğmesine basın.')}else{canonical=null;status('work-status',model.status==='NEEDS_CLARIFICATION'?'Eksik bilgi var.':model.status==='AMBIGUOUS'?'Girdi belirsiz.':model.status==='UNSUPPORTED'?'Desteklenmeyen gereksinim.':friendlyIssue(collect()).message,true)}}catch(e){canonical=null;status('work-status',friendlyError(e),true)}finally{setBusy(false)}}
function table(container,headers,rows){const wrap=el('div');wrap.className='table-scroll';const table=el('table'),thead=el('thead'),tr=el('tr');for(const h of headers)tr.append(el('th',h));thead.append(tr);table.append(thead);const body=el('tbody');for(const row of rows){const tr=el('tr');for(const value of row)tr.append(el('td',value));body.append(tr)}table.append(body);wrap.append(table);container.append(wrap)}
function renderResult(data,resultProblem){const node=$('result');node.replaceChildren();const dl=el('dl');dl.className='result-metrics';pair(dl,'Doğrulama',data.validation_status);pair(dl,'Kullanılan Çözücü',solvers[data.selected_solver]||data.selected_solver);pair(dl,data.objective_name==='makespan'?'Tamamlanma Süresi':'Toplam Maliyet',data.objective_value);node.append(dl);if(data.problem_type===RA){const assignment=data.assignment||data.solution||{};node.append(el('h3','Atama'));table(node,['Görev','Atanan kaynak'],Object.entries(assignment).map(([task,target])=>[task,target]));const dropped=Object.entries(assignment).filter(([,target])=>target===(resultProblem?.drop_option||'DROP')).map(([task])=>task);if(dropped.length)node.append(el('p','Bırakılan görevler: '+dropped.join(', ')));if(data.resource_usage)node.append(el('p','Kapasite kullanımı: '+Object.entries(data.resource_usage).map(([r,n])=>r+' '+n+'/'+(resultProblem?.capacities?.[r]??'—')).join(' · ')))}else{node.append(el('h3','Çizelge'));table(node,['İş','Makine','Başlangıç','Bitiş'],(data.solution||[]).map(x=>[x.job_id,x.machine_id,x.start_time,x.completion_time]))}const competition=data.metadata?.competition;if(competition?.candidates?.length){node.append(el('h3','Çözücü adayları'));table(node,['Çözücü','Durum','Amaç'],competition.candidates.map(x=>[solvers[x.solver_id]||x.solver_id,x.validation_status||x.status||'',x.recalculated_objective??x.objective_value??'—']))}}
async function solve(){if(!canonical)return;setBusy(true);status('work-status','Çözüm hesaplanıyor…'+SOLVE_QUEUE_HINT);try{const result=await post('/v1/solve',{problem:canonical,solver:$('solver').value});renderResult(result,canonical);status('work-status','Çözüm tamamlandı: '+result.validation_status)}catch(e){status('work-status',e.message,true);$('result').replaceChildren(el('p',e.message,'message error'))}finally{setBusy(false)}}
function renderDraft(data){const d=data.draft,node=$('draft-preview');node.replaceChildren();const dl=el('dl');pair(dl,'Problem Türü',names[d.detected_family]||'Belirlenemedi');pair(dl,'Amaç',d.objective||'Belirlenemedi');pair(dl,'Durum',d.status);pair(dl,'Onay',d.approval_status);node.append(dl);for(const [label,value] of [['Çıkarılan bilgiler',d.extracted_data],['Varsayımlar',d.assumptions],['Eksik Bilgiler',d.missing_information],['Belirsizlikler',d.ambiguities],['Desteklenmeyen gereksinimler',d.unsupported_requirements],['Açıklama soruları',d.clarification_questions]])if(value&&Object.keys(value).length){node.append(el('h3',label),el('pre',Array.isArray(value)?value.join('\n'):JSON.stringify(value,null,2)))}node.append(el('h3','Model önizlemesi'),el('pre',data.preview));}
async function interpret(llm=false){invalidateDraft();setBusy(true);status('draft-status',llm?'Açıklama sağlayıcıya gönderilip yorumlanıyor…':'Açıklama yorumlanıyor…');const consent=llm&&$('include-data').checked&&$('llm-data-consent').checked;try{const payload={text:$('description').value,interpreter:llm?'llm':'deterministic'};if(llm){payload.provider=$('llm-provider').value;payload.llm_data_consent=consent}if($('include-data').checked)payload.data=collect();const response=await post('/v1/interpret',payload);draft=response.draft;renderDraft(response);$('approve').disabled=draft.status!=='DRAFT_READY';const sent=llm?(response.data_sent_to_provider?' Form verileri sağlayıcıya gönderildi.':' Yalnız açıklama metni sağlayıcıya gönderildi.'):'';status('draft-status',(draft.status==='DRAFT_READY'?'Taslak hazır. İnceleyip onaylayabilirsiniz.':'Taslak henüz çözmeye hazır değil. Eksik veya belirsiz bilgileri tamamlayın.')+sent,draft.status!=='DRAFT_READY')}catch(e){status('draft-status',e.message,true)}finally{$('llm-data-consent').checked=false;setBusy(false)}}
function syncLlmConsent(){const box=$('llm-data-consent');if(!$('include-data').checked)box.checked=false;box.disabled=busy||!$('include-data').checked}
async function loadLlmProviders(){try{const response=await fetch('/v1/capabilities');if(!response.ok)return;const providers=(await response.json()).configured_llm_providers;if(!Array.isArray(providers)||!providers.length)return;const select=$('llm-provider');select.replaceChildren(...providers.map(name=>{const option=el('option',name);option.value=name;return option}));$('llm-block').hidden=false}catch{}}
async function solveDraft(){if(!draft||draft.status!=='DRAFT_READY'||!$('approve').checked)return;const revision=++resultRevision, activeDraft=draft;$('result').replaceChildren();setBusy(true);status('draft-status','Onaylanan taslak çözülüyor…'+SOLVE_QUEUE_HINT);try{const result=await post('/v1/solve-draft',{draft:activeDraft,approval:true,solver:$('solver').value});if(revision!==resultRevision)return;renderResult(result,activeDraft.extracted_data);status('draft-status','Taslak çözüldü: '+result.validation_status)}catch(e){if(revision!==resultRevision)return;status('draft-status',e.message,true);$('result').replaceChildren(el('p',e.message,'message error'))}finally{if(revision===resultRevision)setBusy(false)}}
function example(){if(businessActive())return loadBusinessExample();const family=$('family').value;$('capacities').replaceChildren();$('matrix').tBodies[0].replaceChildren();matrixValues={};capacityValues={};$('drop').checked=false;$('entities').value=workflow==='advanced'?(family===RA?'T1,T2,T3':'J1,J2,J3'):(family===RA?'Paketleme,Kalite Kontrol,Montaj,Sevkiyat':'Parça-A,Parça-B,Parça-C');$('targets').value=workflow==='advanced'?(family===RA?'R1,R2':'M1,M2'):(family===RA?'Ahmet,Mehmet,Ayşe':'CNC-1,CNC-2,Lazer-1');const rows=workflow==='advanced'?(family===RA?[[1,5],[4,1],[2,3]]:[[2,4],[3,2],[1,5]]):(family===RA?[[2,4,1],[5,2,1],[1,4,3],[4,1,2]]:[[10,14,8],[6,7,12],[15,9,11]]);const entities=ids($('entities').value),targets=ids($('targets').value);entities.forEach((entity,i)=>targets.forEach((target,j)=>matrixValues[family+'|'+entity+'|'+target]=rows[i][j]));if(family===RA){if(workflow==='advanced'){capacityValues.R1=2;capacityValues.R2=1}else{capacityValues.Ahmet=3;capacityValues.Mehmet=2;capacityValues['Ayşe']=4}}drawGrid();invalidateDraft()}
function friendlyIssue(problem){
 if(problem.problem_kind===RA&&!problem.drop_enabled&&problem.tasks.length&&Object.keys(problem.capacities).length===problem.resources.length){
  const total=Object.values(problem.capacities).reduce((a,b)=>a+Number(b),0);
  if(Number.isFinite(total)&&total<problem.tasks.length)return {message:`Bu koşullarda tüm işler atanamıyor. Toplam çalışan kapasitesi ${total}, atanması gereken iş sayısı ise ${problem.tasks.length}.`,recovery:'Olası seçenekler: Bir çalışanın kapasitesini artırın. Ek çalışan ekleyin. Görev bırakmaya izin verin.'};
 }
 return {message:'Veriler bu model için geçerli değil. İşleri, kapasiteleri ve tablo değerlerini gözden geçirin.'};
}
function friendlyError(error){if(/^(PREVIEW|APPROVAL)_/.test(error.message))return error.message+' Yeniden önizleyin.';
 if(error instanceof TypeError)return 'Yerel sunucuya bağlanılamadı. Sunucuyu başlatıp yeniden deneyin.';
 const known={solver_timeout:'Çözüm için ayrılan süre doldu. Daha küçük bir problem veya sezgisel yöntemle yeniden deneyin.',solver_busy:'Çözücü kapasitesi ve bekleme sırası dolu. Biraz sonra yeniden deneyin.',solve_in_progress:'Önceki çözümünüz henüz bitmedi (çalışıyor veya sırada). Bitince yeniden deneyin.',solver_resource_limit:'Çözüm bellek sınırını aştı. Daha küçük bir problemle yeniden deneyin.',solver_execution_failed:'Çözücü işlemi tamamlanamadı. Yeniden deneyin.',solver_validation_failed:'Çözüm bağımsız doğrulamadan geçemedi. Girdileri gözden geçirip yeniden deneyin.'};
 for(const [code,message] of Object.entries(known))if(error.message.startsWith(code+':'))return message;
 return /Impossible problem|No feasible|no valid candidate/i.test(error.message)?(businessActive()?'Tüm işleri atamak için yeterli uygun çalışan kapasitesi bulunmuyor.':friendlyIssue(collect()).message):'İşlem tamamlanamadı. Girdi değerlerini ve seçilen çözüm yöntemini gözden geçirin.'
}
function chooseWorkflow(next){if(window.QITCalendarEditor?.state.status!=='YOK'&&!window.QITCalendarEditor.beforeLeave())return;workflow=next;businessMode='facts';businessModel=null;businessRevision++;$('cost-unit').value=next==='advanced'?'Maliyet':'Atama değeri';$('time-unit').value='zaman birimi';$('family').value=next==='production'?SCHED:RA;matrixValues={};capacityValues={};$('workflow-intro').hidden=false;$('family-section').hidden=next!=='advanced';showWorkforcePanels();syncProductionEntry(true);for(const card of document.querySelectorAll('[data-workflow]'))card.classList.toggle('selected',card.dataset.workflow===next);
 const guides={
   workforce:['İşleri Çalışanlara Dağıt','QIT tüm işleri gerekli yetkinliğe sahip çalışanlara, kapasitelerini aşmadan atar.','Çalışanları, iş kapasitelerini, saatlik maliyetleri, yetkinlikleri ve iş sürelerini girin.','Sonuçta doğrulanmış atamaları, hesaplanan işçilik maliyetlerini ve karar etkilerini göreceksiniz.'],
   production:['Üretim Planı Oluştur','QIT, üretim emirlerini makinelere yerleştirir ve planın toplam süresini azaltır.','Makineleri, üretim emirlerini ve her makinedeki işlem süresini girin.','Sonuçta makine atamalarını, başlangıç ve bitişleri, Gantt çizelgesini göreceksiniz.'],
   'business-allocation':['İşletme Dosyası ile Dağıt (P2-A)','QIT işletme tablolarınızdan kısıtlı kaynak atama modelini çıkarır ve CP-SAT ile optimize eder.','Kaynakları, görevleri, yetkinlikleri ve maliyetleri içeren Excel, CSV, JSON veya ZIP dosyasını yükleyin.','Doğrulanmış görev-kaynak atamalarını, toplam maliyeti, kaynak iş yüklerini ve indirilebilir sonuçları göreceksiniz.'],
   advanced:['Gelişmiş / Matematiksel Model','Kaynak atama veya makine çizelgeleme modelini doğrudan düzenleyin.','Kimlikleri, kapasiteleri ve değer matrisini girin.','Sonuçta doğrulanmış çözüm ve karar analizi göreceksiniz.']
 };
 const guide=guides[next]||guides.advanced;
 $('workflow-title').textContent=guide[0];
 $('workflow-guide').replaceChildren();
 const answers=[
   guide[1],
   next==='production'?'Planın toplam süresini.':next==='workforce'?'Girilen saatlik işçilik maliyeti ve sürelerden hesaplanan toplam maliyeti.':'Toplam atama maliyetini / değerini.',
   guide[2],
   guide[3]
 ];
 for(const [i,title] of ['Bu optimizasyon ne yapar?','QIT neyi en aza indiriyor?','Hangi bilgileri vermeliyim?','Sonuçta ne alacağım?'].entries())$('workflow-guide').append(el('strong',title),el('p',answers[i]));
 drawGrid(false);
 invalidateDraft();
 if(next==='business-allocation'||next==='workforce'){
  const p2a=$('business-allocation-section');
  if(p2a){
   p2a.scrollIntoView({behavior:'smooth'});
   p2a.focus();
  }
 }
}
document.querySelectorAll('[data-workflow]').forEach(card=>card.addEventListener('click',()=>chooseWorkflow(card.dataset.workflow)));
$('jump-to-p2a-btn')?.addEventListener('click',()=>{const p2a=$('business-allocation-section');if(p2a){p2a.scrollIntoView({behavior:'smooth'});p2a.focus();}});
for(const id of ['cost-unit','time-unit'])$(id).addEventListener('change',()=>{if(canonical)renderModel({canonical_problem:canonical,classification:canonical.problem_type,status:'READY'});if(baselineDecision)renderDecision()});
$('family').addEventListener('change',()=>{matrixValues={};capacityValues={};currentFamily=$('family').value;drawGrid(false);invalidateDraft();updateLnsOption()});$('entities').addEventListener('input',drawGrid);$('targets').addEventListener('input',drawGrid);$('drop').addEventListener('change',drawGrid);$('capacities').addEventListener('input',invalidate);$('matrix').addEventListener('input',invalidate);$('example').addEventListener('click',example);$('validate').addEventListener('click',validate);$('solve').addEventListener('click',solve);$('interpret').addEventListener('click',()=>interpret(false));$('interpret-llm').addEventListener('click',()=>interpret(true));$('approve').addEventListener('change',()=>{$('solve-draft').disabled=busy||!draft||draft.status!=='DRAFT_READY'||!$('approve').checked});$('solve-draft').addEventListener('click',solveDraft);$('description').addEventListener('input',invalidateDraft);$('include-data').addEventListener('change',()=>{invalidateDraft();syncLlmConsent()});for(const id of ['entities','targets','drop','capacities','matrix'])$(id).addEventListener('input',()=>{if(draft&&$('include-data').checked)invalidateDraft()});drawGrid();updateLnsOption();

// Decision support keeps a frozen canonical baseline while scenario controls vary.
const displayNumber = n => Number(n).toLocaleString('tr-TR',{maximumFractionDigits:3});
const unit = family => family===RA?(businessActive()&&businessModel?businessModel.currency:$('cost-unit').value):$('time-unit').value;
function heading(container,title){container.append(el('h3',title));}
function solverExplanation(a){if(a.solver==='exact_reference')return a.optimality_status==='PROVEN_MODEL_OPTIMUM'?'Kesin Çözüm: QIT bu model için tüm gerekli çözüm uzayını değerlendirerek optimal çözümü doğruladı.':'Kesin Çözüm: Çözüm geçerlidir ancak optimumluk kanıtı koşulları sağlanmadığı için optimum olduğu kanıtlanmamıştır.';if(a.solver==='cp_sat')return a.optimality_status==='PROVEN_MODEL_OPTIMUM'?'CP-SAT: QIT bu matematiksel model için global optimumu kanıtladı.':'CP-SAT: Çözüm geçerlidir ancak global optimum olduğu kanıtlanmamıştır.';if(a.solver==='adaptive_lns'||a.solver==='adaptive_lns_matched')return 'Adaptive LNS: QIT büyük komşuluk arama sezgiseli kullandı. Çözüm geçerlidir ancak global optimum olduğu kanıtlanmamıştır.';if(a.solver==='quantum_local')return 'Deneysel Kuantum: Bu sonuç yerel kuantum simülasyonu ile üretilmiş deneysel bir adaydır ve QIT tarafından bağımsız olarak doğrulanmıştır. Kuantum üstünlüğü iddia edilmez.';return 'Klasik Sezgisel: QIT hızlı bir klasik arama yöntemi kullandı. Çözüm geçerlidir ancak global optimum olduğu kanıtlanmamıştır.'}
function renderAnalysis(container,packet){
 const a=packet.analysis,m=a.metrics,work=a.problem_type===RA;const dl=el('dl');dl.className='result-metrics';pair(dl,'Doğrulama',a.validation_status);pair(dl,'Kullanılan Çözücü',solvers[a.solver]||a.solver);
 if(work){
  pair(dl,businessActive()?'Toplam tahmini işçilik maliyeti':'Toplam '+unit(RA),displayNumber(a.objective_value)+(businessActive()?' '+unit(RA):''));
 }else if(a.objective_name==='min_total_tardiness'){
  pair(dl,'Amaç Değeri (Toplam Gecikme)',displayNumber(a.objective_value)+' '+unit(SCHED));
  pair(dl,'Planın Toplam Süresi / Tamamlanma Süresi (Makespan)',displayNumber(m.makespan)+' '+unit(SCHED));
 }else if(a.objective_name==='min_weighted_tardiness'){
  pair(dl,'Amaç Değeri (Ağırlıklı Gecikme)',displayNumber(a.objective_value)+' '+unit(SCHED));
  pair(dl,'Planın Toplam Süresi / Tamamlanma Süresi (Makespan)',displayNumber(m.makespan)+' '+unit(SCHED));
 }else if(a.objective_name==='min_tardy_jobs'){
  pair(dl,'Amaç Değeri (Geciken İş Sayısı)',displayNumber(a.objective_value)+' iş');
  pair(dl,'Toplam Gecikme (Eşitlik Bozucu)',displayNumber(m.total_tardiness??0)+' '+unit(SCHED));
  pair(dl,'Planın Toplam Süresi / Tamamlanma Süresi (Makespan)',displayNumber(m.makespan)+' '+unit(SCHED));
 }else{
  pair(dl,'Planın Toplam Süresi / Tamamlanma Süresi (Makespan)',displayNumber(m.makespan)+' '+unit(SCHED));
 }
 pair(dl,'Optimallik',a.optimality_status==='PROVEN_MODEL_OPTIMUM'?'Bu model için optimal':'Global optimum kanıtlanmadı');container.append(dl,el('p',solverExplanation(a)));if(a.optimality_scope){const scope=el('p',a.optimality_scope.statement_tr,a.optimality_scope.not_enforced_input_fields?.length?'message warning optimality-scope':'muted optimality-scope');scope.id='optimality-scope';container.append(scope)}
 heading(container,'Karar Özeti');for(const sentence of a.summary){let shown=sentence;if(work){shown=shown.replace('Toplam maliyet:',businessActive()?'Toplam tahmini işçilik maliyeti:':`Toplam ${unit(RA)}:`).replace('görev kaynaklara atanmıştır','görev çalışanlara atanmıştır')}else shown=shown.replace('zaman biriminde',unit(SCHED)+' içinde');container.append(el('p',shown))}
 if(work){heading(container,'İşlerin çalışanlara dağılımı');table(container,['İş / Görev',workflow==='advanced'?'Kaynak':'Çalışan',businessActive()?'İşçilik maliyeti ('+unit(RA)+')':unit(RA)],m.assignments.map(x=>[x.task,x.resource,displayNumber(x.cost)]));container.append(el('p','Toplam: '+m.cost_terms.map(displayNumber).join(' + ')+' = '+displayNumber(a.objective_value)));heading(container,'Çalışan Kapasitesi');table(container,[workflow==='advanced'?'Kaynak':'Çalışan','Kullanım','Kalan kapasite','Oran','Tam dolu'],m.resources.map(x=>[x.resource,`${x.used}/${x.capacity}`,x.remaining,x.utilization_percent===null?'—':'%'+displayNumber(x.utilization_percent),x.binding?'Evet':'Hayır']));if(m.dropped_tasks.length)container.append(el('p','Bırakılan görevler: '+m.dropped_tasks.map(x=>`${x.task} (${displayNumber(x.cost)})`).join(', ')));
 }else{
  heading(container,'Üretim Çizelgesi');
  table(container,['Üretim Emri','Makine','Başlangıç','Bitiş','İşlem Süresi'],m.jobs.map(x=>[x.job,x.machine,displayNumber(x.start),displayNumber(x.finish),displayNumber(x.duration)]));
  renderGanttUtilizationTable(container,packet);
  heading(container,'Görsel Çizelge (Gantt)');
  let maxObservedFinish = 0;
  for(const machine of (m.machines || [])){
    for(const job of (machine.sequence || [])){
      if(job && typeof job.finish === 'number' && Number.isFinite(job.finish)){
        if(job.finish > maxObservedFinish) maxObservedFinish = job.finish;
      }
    }
    for(const mw of (machine.maintenance_windows || [])){
      if(Array.isArray(mw) && typeof mw[1] === 'number' && Number.isFinite(mw[1])){
        if(mw[1] > maxObservedFinish) maxObservedFinish = mw[1];
      }
    }
  }
  const candidateSpan = (typeof m.makespan === 'number' && Number.isFinite(m.makespan) && m.makespan > 0) ? m.makespan : maxObservedFinish;
  const totalSpan = candidateSpan > 0 ? candidateSpan : 1;
  const calcPct = (val) => {
    if(typeof val !== 'number' || !Number.isFinite(val) || totalSpan <= 0) return 0;
    const pct = (100 * val) / totalSpan;
    return Math.max(0, Math.min(100, pct));
  };
  const scroller=el('div');scroller.className='gantt-scroll';
  scroller.setAttribute('role', 'region');
  scroller.setAttribute('aria-label', 'Görsel Gantt Çizelgesi');
  scroller.tabIndex = 0;
  const chart=el('div');chart.className='gantt';
  for(const machine of (m.machines || [])){
    const row=el('div');row.className='gantt-row';row.append(el('strong',machine.machine));
    const track=el('div');track.className='gantt-track';
    const hasJobs = Array.isArray(machine.sequence) && machine.sequence.length > 0;
    const hasMaint = Array.isArray(machine.maintenance_windows) && machine.maintenance_windows.length > 0;
    if(!hasJobs && !hasMaint){
      track.setAttribute('aria-label', `${machine.machine} (Boşta / Atama Yok)`);
      const emptyLabel = el('span', 'Boşta (Atama Yok)', 'gantt-empty-track');
      track.append(emptyLabel);
    }
    if(hasMaint){
      for(const mw of machine.maintenance_windows){
        const mStart=mw[0],mEnd=mw[1],mDur=mEnd-mStart;
        const mBar=el('div','Bakım');
        mBar.className='gantt-maintenance';
        const mLeft=calcPct(mStart);
        const mWidth=Math.max(0, Math.min(100 - mLeft, calcPct(mDur)));
        mBar.style.left=mLeft+'%';
        mBar.style.width=mWidth+'%';
        mBar.title=`Planlı Bakım: ${mStart} → ${mEnd} ${unit(SCHED)}`;
        mBar.tabIndex = 0;
        mBar.setAttribute('role', 'img');
        mBar.setAttribute('aria-label', mBar.title);
        track.append(mBar);
      }
    }
    if(hasJobs){
      for(const job of machine.sequence){
        const sTime=job.setup_time||0;
        const sStart=job.setup_start!==undefined&&job.setup_start!==null?job.setup_start:(sTime>0?job.start-sTime:null);
        if(sTime>0&&sStart!==null){
          const sBar=el('div','Setup');
          sBar.className='gantt-setup';
          const sLeft=calcPct(sStart);
          const sWidth=Math.max(0, Math.min(100 - sLeft, calcPct(sTime)));
          sBar.style.left=sLeft+'%';
          sBar.style.width=sWidth+'%';
          sBar.title=`Hazırlık / Değişim (Setup): ${displayNumber(sStart)} → ${displayNumber(job.start)} (${displayNumber(sTime)} ${unit(SCHED)})`;
          sBar.tabIndex = 0;
          sBar.setAttribute('role', 'img');
          sBar.setAttribute('aria-label', sBar.title);
          track.append(sBar);
        }
        const opLabel=job.operation_id?` (${job.operation_id})`:'';
        const bar=el('div',`${job.job}${opLabel} ${displayNumber(job.start)}→${displayNumber(job.finish)}`);
        bar.className='gantt-block';
        if(job.tardy)bar.classList.add('gantt-tardy');
        const jLeft=calcPct(job.start);
        const jWidth=Math.max(0, Math.min(100 - jLeft, calcPct(job.duration)));
        bar.style.left=jLeft+'%';
        bar.style.width=jWidth+'%';
        let tTip=`${job.job}${opLabel}: ${job.start} → ${job.finish} ${unit(SCHED)} (İşlem süresi: ${displayNumber(job.duration)}`;
        if(sTime>0)tTip+=`, Hazırlık: ${displayNumber(sTime)}`;
        if(job.due_date!==undefined&&job.due_date!==null)tTip+=`, Teslim tarihi: ${displayNumber(job.due_date)}`;
        if(job.tardiness)tTip+=`, Gecikme: ${displayNumber(job.tardiness)}`;
        if(job.priority&&job.priority!==1)tTip+=`, Öncelik: ${displayNumber(job.priority)}`;
        tTip+=')';
        bar.title=tTip;
        bar.tabIndex = 0;
        bar.setAttribute('role', 'img');
        bar.setAttribute('aria-label', tTip);
        track.append(bar);
      }
    }
    row.append(track);chart.append(row);
  }
  const axis=el('div',`0 — ${displayNumber(m.makespan)} ${unit(SCHED)}`);
  axis.className='gantt-axis';chart.append(axis);scroller.append(chart);container.append(scroller);

  const legend=el('div');legend.className='gantt-legend';
  const makeLeg=(cls,label)=>{
    const item=el('span');item.className='gantt-legend-item';
    const sw=el('span');sw.className='legend-swatch '+cls;
    item.append(sw,document.createTextNode(' '+label));
    legend.append(item);
  };
  makeLeg('swatch-op','İşlem / Operasyon');
  makeLeg('swatch-setup','Hazırlık / Değişim (Setup)');
  makeLeg('swatch-maint','Planlı Bakım Penceresi');
  makeLeg('swatch-tardy','Geciken İş Emri');
  container.append(legend)
 }
}
function renderDecision(){
  scenarioRevision++;
  scenarioDownload=null;
  const node=$('result');
  node.replaceChildren();
  if(!baselineDecision)return;
  heading(node,'Temel Senaryo');
  renderAnalysis(node,baselineDecision);
  if(businessActive())appendBusinessResult(node,baselineDecision);
  const work=baselineDecision.analysis.problem_type===RA;
  const controls=el('div');
  controls.className='actions decision-actions';
  const compare=el('button','Çözücüleri Karşılaştır','subtle');
  compare.type='button';
  compare.id='compare-solvers';
  compare.addEventListener('click',runComparison);
  const exportButton=el('button','JSON İndir','subtle');
  exportButton.type='button';
  exportButton.id='export-json';
  exportButton.addEventListener('click',async()=>{
    const revision=resultRevision,approval=productionV2Approval,scenario=!!scenarioDownload,scenarioToken=scenarioRevision;
    try{
      const packet=approval?await post('/v1/business/production/decision/export',{approval_id:approval,scenario,...(scenario?{operation_id:scenarioDownload.operation_id}:{})}):scenarioDownload||baselineDecision;
      if(revision!==resultRevision||approval!==productionV2Approval||scenarioToken!==scenarioRevision||!exportButton.isConnected)return;
      const blob=new Blob([JSON.stringify(packet,null,2)],{type:'application/json'});
      const url=URL.createObjectURL(blob);
      const link=el('a');
      link.href=url;
      const dlName = scenario ? 'qit-decision-scenario-result.json' : 'qit-validated-result.json';
      link.download = dlName;
      link.click();
      status('work-status', scenario ? ('Senaryo karar paketi JSON olarak indirildi: ' + dlName) : ('Temel çözüm JSON olarak indirildi: ' + dlName));
      setTimeout(()=>URL.revokeObjectURL(url),1000)
    }catch(e){
      if(revision===resultRevision)status('work-status',e.message,true)
    }
  });
  const exportCsvButton=el('button','Çizelgeyi İndir (CSV)','subtle');
  exportCsvButton.type='button';
  exportCsvButton.id='export-csv';
  exportCsvButton.addEventListener('click',downloadSchedulingCSV);
  if(!work)controls.append(compare,exportButton,exportCsvButton);
  else controls.append(compare,exportButton);
  if(businessActive()){
    const details=el('details');
    details.append(el('summary','Gelişmiş karar araçları'),controls);
    details.append(el('p','Kesin çözüm optimumu kanıtlayabilir. Klasik sezgisel yöntem daha büyük problemlerde daha hızlı çalışabilir ancak optimum garantisi vermez.'));
    node.append(details)
  }else node.append(controls);

  const comparison=el('div');
  comparison.id='comparison-output';
  if(businessActive())node.querySelector('details:last-of-type').append(comparison);
  else node.append(comparison);

  heading(node,'What-If Analizi');
  const form=el('div');
  form.className='actions';

  const pProblem = baselineDecision.problem;
  const items = work ? pProblem.resources : pProblem.machines;
  let typeSelect = null;

  if(!work){
    const typeLabel = el('label', 'Senaryo Türü');
    typeSelect = el('select');
    typeSelect.id = 'scenario-type';
    const optTypes = [
      ['machine_unavailable', 'Makineyi devre dışı bırak'],
      ['maintenance_window', 'Makineye planlı bakım penceresi ekle'],
      ['due_date', 'İş teslim tarihini değiştir'],
      ['priority_weight', 'İş öncelik ağırlığını değiştir'],
      ['duration', 'İşlem süresini değiştir'],
      ['setup_time', 'Hazırlık / değişim süresini değiştir']
    ];
    for(const [val, lab] of optTypes){
      const opt = el('option', lab);
      opt.value = val;
      typeSelect.append(opt);
    }
    typeLabel.append(typeSelect);
    form.append(typeLabel);
  }

  const label=el('label',work?(workflow==='advanced'?'Kaynak kapasitesi':'Çalışanın kapasitesi'):'Hedef Makine');
  label.id='scenario-target-label';
  const select=el('select');
  select.id='scenario-target';
  if(work&&businessActive()){
    const placeholder=el('option','Çalışan seçin');
    placeholder.value='';
    select.append(placeholder)
  }
  for(const item of items){
    const option=el('option',item);
    option.value=item;
    select.append(option)
  }
  label.append(select);
  form.append(label);

  if(work){
    const capacityLabel=el('label','Yeni iş kapasitesi');
    const input=el('input');
    input.id='scenario-capacity';
    input.type='number';
    input.min='0';
    input.step='1';
    input.value=businessActive()?'':String(pProblem.capacities[items[0]]);
    select.addEventListener('change',()=>input.value=select.value?pProblem.capacities[select.value]:'');
    capacityLabel.append(input);
    form.append(capacityLabel)
  } else {
    const maintStartWrap = el('label', 'Bakım Başlangıç');
    maintStartWrap.id = 'wrap-maint-start';
    maintStartWrap.hidden = true;
    const maintStartInput = el('input');
    maintStartInput.id = 'scenario-maint-start';
    maintStartInput.type = 'number';
    maintStartInput.min = '0';
    maintStartInput.value = '10';
    maintStartWrap.append(maintStartInput);
    form.append(maintStartWrap);

    const maintEndWrap = el('label', 'Bakım Bitiş');
    maintEndWrap.id = 'wrap-maint-end';
    maintEndWrap.hidden = true;
    const maintEndInput = el('input');
    maintEndInput.id = 'scenario-maint-end';
    maintEndInput.type = 'number';
    maintEndInput.min = '1';
    maintEndInput.value = '30';
    maintEndWrap.append(maintEndInput);
    form.append(maintEndWrap);

    const jobWrap = el('label', 'İş / Sipariş');
    jobWrap.id = 'wrap-sched-job';
    jobWrap.hidden = true;
    const jobSelect = el('select');
    jobSelect.id = 'scenario-sched-job';
    for(const j of (pProblem.jobs || [])){
      const opt = el('option', j);
      opt.value = j;
      jobSelect.append(opt);
    }
    jobWrap.append(jobSelect);
    form.append(jobWrap);

    const paramWrap = el('label', 'Parametre Değeri');
    paramWrap.id = 'wrap-sched-param';
    paramWrap.hidden = true;
    const paramInput = el('input');
    paramInput.id = 'scenario-sched-param';
    paramInput.type = 'number';
    paramInput.min = '0';
    paramInput.value = '50';
    paramWrap.append(paramInput);
    form.append(paramWrap);

    const fromFamWrap = el('label', 'Kaynak Ürün/Aile');
    fromFamWrap.id = 'wrap-sched-from';
    fromFamWrap.hidden = true;
    const fromFamInput = el('input');
    fromFamInput.id = 'scenario-sched-from';
    fromFamInput.type = 'text';
    fromFamInput.value = pProblem.jobs?.[0] || 'A';
    fromFamWrap.append(fromFamInput);
    form.append(fromFamWrap);

    const toFamWrap = el('label', 'Hedef Ürün/Aile');
    toFamWrap.id = 'wrap-sched-to';
    toFamWrap.hidden = true;
    const toFamInput = el('input');
    toFamInput.id = 'scenario-sched-to';
    toFamInput.type = 'text';
    toFamInput.value = pProblem.jobs?.[1] || 'B';
    toFamWrap.append(toFamInput);
    form.append(toFamWrap);

    const syncSchedInputs = () => {
      const type = typeSelect?.value || 'machine_unavailable';
      const targetLbl = label;
      if(type === 'machine_unavailable'){
        if(targetLbl){targetLbl.hidden = false;targetLbl.firstChild.textContent = 'Kullanılamayan makine';}
        maintStartWrap.hidden = true;
        maintEndWrap.hidden = true;
        jobWrap.hidden = true;
        paramWrap.hidden = true;
        fromFamWrap.hidden = true;
        toFamWrap.hidden = true;
      } else if(type === 'maintenance_window'){
        if(targetLbl){targetLbl.hidden = false;targetLbl.firstChild.textContent = 'Bakım yapılacak makine';}
        maintStartWrap.hidden = false;
        maintEndWrap.hidden = false;
        jobWrap.hidden = true;
        paramWrap.hidden = true;
        fromFamWrap.hidden = true;
        toFamWrap.hidden = true;
      } else if(type === 'due_date' || type === 'priority_weight'){
        if(targetLbl){targetLbl.hidden = true;}
        maintStartWrap.hidden = true;
        maintEndWrap.hidden = true;
        jobWrap.hidden = false;
        paramWrap.hidden = false;
        paramWrap.firstChild.textContent = type === 'due_date' ? 'Yeni Teslim Tarihi' : 'Yeni Öncelik Ağırlığı';
        paramInput.value = type === 'due_date' ? (pProblem.due_dates?.[jobSelect.value] ?? 50) : (pProblem.priority_weights?.[jobSelect.value] ?? 2);
        fromFamWrap.hidden = true;
        toFamWrap.hidden = true;
      } else if(type === 'duration'){
        if(targetLbl){targetLbl.hidden = false;targetLbl.firstChild.textContent = 'Hedef Makine';}
        maintStartWrap.hidden = true;
        maintEndWrap.hidden = true;
        jobWrap.hidden = false;
        paramWrap.hidden = false;
        paramWrap.firstChild.textContent = 'Yeni İşlem Süresi';
        paramInput.value = '15';
        fromFamWrap.hidden = true;
        toFamWrap.hidden = true;
      } else if(type === 'setup_time'){
        if(targetLbl){targetLbl.hidden = false;targetLbl.firstChild.textContent = 'Hedef Makine (opsiyonel)';}
        maintStartWrap.hidden = true;
        maintEndWrap.hidden = true;
        jobWrap.hidden = true;
        paramWrap.hidden = false;
        paramWrap.firstChild.textContent = 'Yeni Setup Süresi';
        paramInput.value = '10';
        fromFamWrap.hidden = false;
        toFamWrap.hidden = false;
      }
    };
    typeSelect.addEventListener('change', () => {
      clearScenario();
      syncSchedInputs();
    });
    setTimeout(syncSchedInputs, 0);
  }

  const run=el('button','Senaryoyu Çöz');
  run.type='button';
  run.id='run-scenario';
  run.addEventListener('click',runScenario);
  const restore=el('button','Temel Senaryoya Dön','subtle');
  restore.type='button';
  restore.id='restore-baseline';
  restore.addEventListener('click',()=>{
    scenarioRevision++;
    scenarioDownload=null;
    productionV2ScenarioOperationId=null;
    $('scenario-output').replaceChildren();
    status('work-status','Temel senaryo gösteriliyor.')
  });
  form.append(run,restore);

  if(work&&businessActive()){
    const intent=el('p');
    intent.className='scenario-intent';
    const input=$('scenario-capacity')||form.querySelector('#scenario-capacity');
    const sync=()=>{
      const target=select.value;
      input.disabled=!target;
      run.disabled=!target;
      run.textContent=target?`${target} için senaryoyu çöz`:'Önce çalışan seçin';
      intent.textContent=target?`${target} kapasitesi: ${pProblem.capacities[target]} → ${input.value||'—'} iş. Bu çalışan için senaryo çalıştırılacak.`:'Senaryo için önce çalışan seçin.'
    };
    select.addEventListener('change',sync);
    input.addEventListener('input',sync);
    form.append(intent);
    sync()
  }
  node.append(form);
  const output=el('div');
  output.id='scenario-output';
  node.append(output);
  const clearScenario=()=>{
    scenarioRevision++;
    scenarioDownload=null;
    productionV2ScenarioOperationId=null;
    output.replaceChildren()
  };
  select.addEventListener('change',clearScenario);
  if(work)form.querySelector('#scenario-capacity').addEventListener('input',clearScenario);
}
async function solve(){if(!canonical)return;if($('solver').value==='adaptive_lns'&&canonical.tasks&&canonical.tasks.length<=4){const msg='Adaptive LNS yalnızca n > 4 görevli kaynak atama problemlerinde desteklenir (k=4 ayrışımı). Girilen problemde '+canonical.tasks.length+' görev var.';status('work-status',msg,true);$('result').replaceChildren(el('p',msg,'message error'));return;}const revision=++resultRevision;baselineDecision=null;scenarioDownload=null;productionV2ScenarioOperationId=null;$('result').replaceChildren();setBusy(true);status('work-status','Çözüm hesaplanıyor…'+SOLVE_QUEUE_HINT);try{const result=await (productionV2Approval?post('/v1/business/production/decision/solve',{approval_id:productionV2Approval,solver:$('solver').value}):post('/v1/decision/solve',{problem:canonical,solver:$('solver').value}));if(revision!==resultRevision)return;baselineDecision=result;renderDecision();status('work-status','Çözüm tamamlandı: doğrulandı.')}catch(e){if(revision!==resultRevision)return;const message=friendlyError(e);if(productionV2Approval)clearProductionPreview();status('work-status',message,true);$('result').replaceChildren(el('p',message,'message error'))}finally{if(revision===resultRevision)setBusy(false)}}
async function runComparison(){if(!baselineDecision)return;const output=$('comparison-output'),revision=resultRevision,approval=productionV2Approval,epoch=window.QITCalendarEditor?.state.epoch,digest=window.QITCalendarEditor?.state.digest;output.replaceChildren(el('p','Çözücüler karşılaştırılıyor…'));const current=()=>revision===resultRevision&&approval===productionV2Approval&&epoch===window.QITCalendarEditor?.state.epoch&&digest===window.QITCalendarEditor?.state.digest&&output.isConnected;try{const data=await (approval?post('/v1/business/production/decision/compare',{approval_id:approval}):post('/v1/decision/compare',{problem:baselineDecision.problem}));if(!current())return;output.replaceChildren();heading(output,'Çözücü Karşılaştırması');output.append(el('p','Kesin çözüm optimumu kanıtlayabilir. Klasik sezgisel yöntem daha büyük problemlerde daha hızlı çalışabilir ancak optimum garantisi vermez.'));table(output,['Çözücü','Geçerli','Amaç','Fark','Durum'],data.rows.map(x=>[solvers[x.solver]||x.solver,x.valid?'Evet':'Hayır',x.objective===null?'—':displayNumber(x.objective),x.gap===null?'—':displayNumber(x.gap),x.status]));output.append(el('p','Karşılaştırma tabanı: en iyi bağımsız doğrulanmış amaç '+displayNumber(data.best_valid_objective)+'.'))}catch(e){if(current())output.replaceChildren(el('p',friendlyError(e),'message error'))}}
async function runScenario(){
  if(!baselineDecision)return;
  scenarioDownload=null;
  const baseline=baselineDecision;
  const output=$('scenario-output');
  const family=baseline.analysis.problem_type;
  let operation;
  try{
    if(family===RA){
      const target = $('scenario-target')?.value;
      const rawCap = $('scenario-capacity')?.value;
      if(!target || String(target).trim() === ''){
        throw new Error('Senaryo için çalışan veya makine seçin.');
      }
      if(rawCap === undefined || rawCap === null || String(rawCap).trim() === ''){
        throw new Error('Geçerli bir kapasite girin.');
      }
      operation=QITScenario.operation(family,String(target).trim(),String(rawCap).trim());
    }else{
      const type = $('scenario-type')?.value || 'machine_unavailable';
      if(type === 'machine_unavailable'){
        const target = $('scenario-target')?.value;
        if(!target || String(target).trim() === ''){
          throw new Error('Geçerli bir makine seçiniz.');
        }
        operation = {type: 'machine_unavailable', machine: String(target).trim()};
      } else if(type === 'maintenance_window'){
        const rawStart = $('scenario-maint-start')?.value;
        const rawEnd = $('scenario-maint-end')?.value;
        if(rawStart === undefined || rawStart === null || String(rawStart).trim() === '' ||
           rawEnd === undefined || rawEnd === null || String(rawEnd).trim() === ''){
          throw new Error('Bakım başlangıç ve bitiş alanları boş bırakılamaz.');
        }
        const strStart = String(rawStart).trim();
        const strEnd = String(rawEnd).trim();
        const start = Number(strStart);
        const end = Number(strEnd);
        if(!Number.isInteger(start) || start < 0 || !Number.isInteger(end) || end <= start){
          throw new Error('Bakım penceresi için geçerli tamsayı aralığı giriniz (0 <= Başlangıç < Bitiş).');
        }
        const machine = $('scenario-target')?.value;
        if(!machine || String(machine).trim() === ''){
          throw new Error('Bakım için geçerli bir makine seçiniz.');
        }
        operation = {
          type: 'maintenance_window',
          machine: String(machine).trim(),
          start,
          end
        };
      } else if(type === 'due_date'){
        const rawParam = $('scenario-sched-param')?.value;
        if(rawParam === undefined || rawParam === null || String(rawParam).trim() === ''){
          throw new Error('Teslim tarihi boş bırakılamaz.');
        }
        const strParam = String(rawParam).trim();
        const due = Number(strParam);
        if(Number.isNaN(due) || !Number.isFinite(due) || due < 0){
          throw new Error('Teslim tarihi negatif olmayan geçerli bir sayı olmalıdır (>= 0).');
        }
        const job = $('scenario-sched-job')?.value;
        if(!job || String(job).trim() === ''){
          throw new Error('Teslim tarihi için iş seçiniz.');
        }
        operation = {
          type: 'due_date',
          job: String(job).trim(),
          due_date: due
        };
      } else if(type === 'priority_weight'){
        const rawParam = $('scenario-sched-param')?.value;
        if(rawParam === undefined || rawParam === null || String(rawParam).trim() === ''){
          throw new Error('Öncelik ağırlığı boş bırakılamaz.');
        }
        const strParam = String(rawParam).trim();
        const weight = Number(strParam);
        if(Number.isNaN(weight) || !Number.isFinite(weight) || weight <= 0){
          throw new Error('Öncelik ağırlığı pozitif geçerli bir sayı olmalıdır (> 0).');
        }
        const job = $('scenario-sched-job')?.value;
        if(!job || String(job).trim() === ''){
          throw new Error('Öncelik ağırlığı için iş seçiniz.');
        }
        operation = {
          type: 'priority_weight',
          job: String(job).trim(),
          weight
        };
      } else if(type === 'duration'){
        const rawParam = $('scenario-sched-param')?.value;
        if(rawParam === undefined || rawParam === null || String(rawParam).trim() === ''){
          throw new Error('İşlem süresi boş bırakılamaz.');
        }
        const strParam = String(rawParam).trim();
        const dur = Number(strParam);
        if(Number.isNaN(dur) || !Number.isFinite(dur) || dur <= 0){
          throw new Error('İşlem süresi pozitif geçerli bir sayı olmalıdır (> 0).');
        }
        const job = $('scenario-sched-job')?.value;
        const machine = $('scenario-target')?.value;
        if(!job || String(job).trim() === '' || !machine || String(machine).trim() === ''){
          throw new Error('İşlem süresi için iş ve makine seçiniz.');
        }
        operation = {
          type: 'duration',
          job: String(job).trim(),
          machine: String(machine).trim(),
          duration: dur
        };
      } else if(type === 'setup_time'){
        const rawParam = $('scenario-sched-param')?.value;
        if(rawParam === undefined || rawParam === null || String(rawParam).trim() === ''){
          throw new Error('Hazırlık (setup) süresi boş bırakılamaz.');
        }
        const strParam = String(rawParam).trim();
        const setup = Number(strParam);
        if(Number.isNaN(setup) || !Number.isFinite(setup) || setup < 0){
          throw new Error('Hazırlık (setup) süresi negatif olmayan geçerli bir sayı olmalıdır (>= 0).');
        }
        const fromFam = $('scenario-sched-from')?.value;
        const toFam = $('scenario-sched-to')?.value;
        if(!fromFam || String(fromFam).trim() === '' || !toFam || String(toFam).trim() === ''){
          throw new Error('Hazırlık (setup) süresi için kaynak ve hedef ürün ailesi giriniz.');
        }
        operation = {
          type: 'setup_time',
          from_family: String(fromFam).trim(),
          to_family: String(toFam).trim(),
          setup_time: setup,
          machine: $('scenario-target')?.value ? String($('scenario-target').value).trim() : undefined
        };
      } else {
        const target = $('scenario-target')?.value;
        if(!target || String(target).trim() === ''){
          throw new Error('Geçerli bir makine seçiniz.');
        }
        operation = {type: 'machine_unavailable', machine: String(target).trim()};
      }
    }
  }catch(e){
    output.replaceChildren(el('p',e.message,'message error'));
    return;
  }
  const requestRevision=++scenarioRevision,operationId=productionV2Approval?crypto.randomUUID():null;
  productionV2ScenarioOperationId=operationId;
  scenarioDownload=null;
  output.replaceChildren(el('p','Senaryo çözülüyor…'+SOLVE_QUEUE_HINT));
  try{
    const data=await (productionV2Approval?post('/v1/business/production/decision/scenario',{approval_id:productionV2Approval,solver:baseline.result.requested_solver_mode||'auto',operation,operation_id:operationId}):post('/v1/decision/scenario',{problem:baseline.problem,solver:baseline.result.requested_solver_mode||'auto',operation}));
    if(baselineDecision!==baseline||requestRevision!==scenarioRevision||!output.isConnected)return;
    if(operationId&&data.operation_id!==operationId)throw new Error('Senaryo kimliği uyuşmuyor.');
    try{
      QITScenario.verify(data,baseline.problem,operation);
    }catch(error){
      output.replaceChildren(el('p',error.message,'message error'));
      return;
    }
    scenarioDownload=data;
    output.replaceChildren();
    heading(output,'Senaryo Etkisi');
    let subject='';
    if(family===RA){
      subject=`${operation.resource} kapasitesi ${baselineDecision.problem.capacities[operation.resource]} → ${operation.capacity} ${operation.capacity<baselineDecision.problem.capacities[operation.resource]?'azaltıldı':operation.capacity>baselineDecision.problem.capacities[operation.resource]?'artırıldı':'değişmedi'}.`;
    }else{
      if(operation.type === 'machine_unavailable') subject=`${operation.machine} bugün kullanılamıyor.`;
      else if(operation.type === 'maintenance_window') subject=`${operation.machine} makinesine [${operation.start}, ${operation.end}] bakım penceresi eklendi.`;
      else if(operation.type === 'due_date') subject=`${operation.job} işinin teslim tarihi ${operation.due_date} olarak güncellendi.`;
      else if(operation.type === 'priority_weight') subject=`${operation.job} işinin öncelik ağırlığı ${operation.weight} yapıldı.`;
      else if(operation.type === 'duration') subject=`${operation.job} işinin ${operation.machine} makinesindeki işlem süresi ${operation.duration} yapıldı.`;
      else if(operation.type === 'setup_time') subject=`${operation.from_family} → ${operation.to_family} hazırlık (setup) süresi ${operation.setup_time} yapıldı.`;
    }
    output.append(el('p',subject));
    if(family===RA)output.append(el('p',`${operation.resource} bugün yalnızca ${operation.capacity} iş yapabilir.`));
    if(!data.impact.feasible){
      output.append(el('p','Bu senaryoda geçerli çözüm bulunamadı.'));
      output.append(el('p',family===RA?(businessActive()?'Tüm işleri atamak için yeterli uygun çalışan kapasitesi bulunmuyor.':friendlyIssue({...baselineDecision.problem,problem_kind:RA,capacities:{...baselineDecision.problem.capacities,[operation.resource]:operation.capacity}}).message):(data.impact.reason || (data.impact.outcome==='NO_SOLUTION_FOUND'?'Seçilen yöntem bu koşullarda plan bulamadı; çözümsüzlük kanıtlanmadı.':'Bu koşullarda tüm üretim emirleri planlanamıyor.')),'message error'));
      output.append(el('p',family===RA?'Olası seçenekler: Bir çalışanın kapasitesini artırın. Ek çalışan ekleyin. Görev bırakmaya izin verin.':'Olası seçenekler: Makineyi yeniden kullanılabilir yapın, takvimi gevşetin veya uygun başka bir makine ekleyin.'));
      return;
    }
    const impact=data.impact;
    const labels={worsened:'Kötüleşti',improved:'İyileşti',unchanged:'Değişmedi'};
    output.append(el('p','Yeni plan uygulanabilir ve bağımsız olarak doğrulandı.'));

    if(family===SCHED){
      const tblWrap = el('div');
      tblWrap.className = 'table-scroll';
      const tbl = el('table');
      tbl.className = 'whatif-comparison-table';
      const thead = el('thead');
      const hRow = el('tr');
      for(const col of ['Optimizasyon Metriği', 'Temel Senaryo', 'Alternatif Senaryo', 'Fark (Δ)', 'Durum']){
        hRow.append(el('th', col));
      }
      thead.append(hRow);
      tbl.append(thead);
      const tbody = el('tbody');

      const addMetricRow = (name, beforeVal, afterVal, diffVal, statusText, badgeClass) => {
        if(beforeVal === undefined || beforeVal === null) return;
        const tr = el('tr');
        tr.append(el('td', name));
        tr.append(el('td', displayNumber(beforeVal) + ' ' + unit(SCHED)));
        tr.append(el('td', displayNumber(afterVal) + ' ' + unit(SCHED)));
        const diffTd = el('td');
        const diffNum = (diffVal !== undefined && diffVal !== null) ? diffVal : (afterVal - beforeVal);
        diffTd.textContent = (diffNum >= 0 ? '+' : '') + displayNumber(diffNum) + ' ' + unit(SCHED);
        tr.append(diffTd);
        const statusTd = el('td');
        if(statusText){
          const badge = el('span', statusText);
          badge.className = 'whatif-diff-tag ' + (badgeClass || 'whatif-diff-neutral');
          statusTd.append(badge);
        } else {
          statusTd.textContent = '—';
        }
        tr.append(statusTd);
        tbody.append(tr);
      };

      const dirClass = impact.direction === 'improved' ? 'whatif-diff-improved' : (impact.direction === 'worsened' ? 'whatif-diff-worsened' : 'whatif-diff-neutral');
      const objLabel = (impact.objective_name === 'min_total_tardiness'
        ? 'Toplam Gecikme (Amaç)'
        : (impact.objective_name === 'min_weighted_tardiness'
          ? 'Ağırlıklı Gecikme (Amaç)'
          : (impact.objective_name === 'min_tardy_jobs'
            ? 'Geciken İş Sayısı (Amaç)'
            : 'Amaç Değeri')));
      addMetricRow(objLabel, impact.objective_before, impact.objective_after, impact.delta, labels[impact.direction], dirClass);
      addMetricRow('Tamamlanma Süresi (Makespan)', impact.makespan_before, impact.makespan_after, (impact.makespan_after !== undefined && impact.makespan_before !== undefined) ? (impact.makespan_after - impact.makespan_before) : null);
      if(impact.total_tardiness_before !== undefined && impact.total_tardiness_before !== null && impact.objective_name !== 'min_total_tardiness'){
        addMetricRow('Toplam Gecikme (Total Tardiness)', impact.total_tardiness_before, impact.total_tardiness_after, impact.total_tardiness_after - impact.total_tardiness_before);
      }
      if(impact.weighted_tardiness_before !== undefined && impact.weighted_tardiness_before !== null && impact.objective_name !== 'min_weighted_tardiness'){
        addMetricRow('Ağırlıklı Gecikme (Weighted Tardiness)', impact.weighted_tardiness_before, impact.weighted_tardiness_after, impact.weighted_tardiness_after - impact.weighted_tardiness_before);
      }
      if(impact.total_setup_before !== undefined && impact.total_setup_before !== null){
        addMetricRow('Toplam Hazırlık Süresi (Setup)', impact.total_setup_before, impact.total_setup_after, impact.total_setup_after - impact.total_setup_before);
      }
      if(impact.tardy_jobs_before !== undefined){
        const trJ = el('tr');
        trJ.append(el('td', 'Geciken İş Sayısı'));
        trJ.append(el('td', String(impact.tardy_jobs_before)));
        trJ.append(el('td', String(impact.tardy_jobs_after)));
        trJ.append(el('td', (impact.tardy_jobs_after - impact.tardy_jobs_before >= 0 ? '+' : '') + String(impact.tardy_jobs_after - impact.tardy_jobs_before)));
        const sTd = el('td');
        const bCls = impact.tardy_jobs_after > impact.tardy_jobs_before ? 'whatif-diff-worsened' : (impact.tardy_jobs_after < impact.tardy_jobs_before ? 'whatif-diff-improved' : 'whatif-diff-neutral');
        const bg = el('span', impact.tardy_jobs_after > impact.tardy_jobs_before ? 'Gecikme Arttı' : (impact.tardy_jobs_after < impact.tardy_jobs_before ? 'Gecikme Azaldı' : 'Değişmedi'));
        bg.className = 'whatif-diff-tag ' + bCls;
        sTd.append(bg);
        trJ.append(sTd);
        tbody.append(trJ);
      }

      const trOpt = el('tr');
      trOpt.append(el('td', 'Model Doğrulama & İspat Durumu'));
      const beforeProof = impact.optimality_before === 'PROVEN_MODEL_OPTIMUM' ? 'Model Optimumu Kanıtlandı' : 'Geçerli Çözüm (Kanıtlanmadı)';
      const afterProof = impact.optimality_after === 'PROVEN_MODEL_OPTIMUM' ? 'Model Optimumu Kanıtlandı' : 'Geçerli Çözüm (Kanıtlanmadı)';
      trOpt.append(el('td', beforeProof));
      trOpt.append(el('td', afterProof));
      trOpt.append(el('td', '—'));
      const optStatusTd = el('td');
      const optBadge = el('span', 'Doğrulandı');
      optBadge.className = 'whatif-diff-tag whatif-diff-neutral';
      optStatusTd.append(optBadge);
      trOpt.append(optStatusTd);
      tbody.append(trOpt);

      tbl.append(tbody);
      tblWrap.append(tbl);
      output.append(tblWrap);
    } else {
      output.append(el('p',`${businessActive()?'Toplam tahmini işçilik maliyeti':'Toplam '+unit(RA)}: ${displayNumber(impact.objective_before)}${businessActive()?' '+unit(family):''} → ${displayNumber(impact.objective_after)}${businessActive()?' '+unit(family):''} · Δ ${impact.delta>=0?'+':''}${displayNumber(impact.delta)}${businessActive()?' '+unit(family):''} · ${labels[impact.direction]}`));
    }

    output.append(el('p',`${impact.changed_decisions.length} ${family===RA?'görevin ataması':'üretim emrinin planı'} değişti.`));
    if(impact.changed_decisions.length){
      heading(output,'Değişen kararlar');
      table(output,['Öğe','Önce','Sonra'],impact.changed_decisions.map(x=>[
        x.item,
        typeof x.before==='string'?x.before:`${x.before.machine} ${displayNumber(x.before.start)}→${displayNumber(x.before.finish)}`,
        typeof x.after==='string'?x.after:`${x.after.machine} ${displayNumber(x.after.start)}→${displayNumber(x.after.finish)}`
      ]));
    }
    heading(output,'Alternatif Senaryo Sonucu ve Çizelgesi');
    renderAnalysis(output,data.scenario);
    if(businessActive())appendBusinessResult(output,data.scenario);
  }catch(e){
    if(requestRevision!==scenarioRevision||baselineDecision!==baseline||!output.isConnected)return;
    scenarioDownload=null;
    output.replaceChildren(el('p',friendlyError(e),'message error'));
  }
}

function extractVerifiedSchedulingRows(problem,analysis,timeUnit){
 if(!analysis||!analysis.metrics||!Array.isArray(analysis.metrics.machines)){
  throw new Error('Geçerli bir çizelgeleme çözümü veya metrik bulunamadı.');
 }
 if(analysis.validation_status!==undefined&&analysis.validation_status!=='VALID'){
  throw new Error(`Çözüm geçerli veya doğrulanmış değil (validation_status: ${analysis.validation_status}).`);
 }
 if(analysis.is_feasible===false){
  throw new Error('Uygulanabilir bir çizelgeleme çözümü bulunamadı.');
 }
 const m=analysis.metrics;
 const unitStr=problem?.time_unit||timeUnit||'';
 const validMachines=problem?.machines&&Array.isArray(problem.machines)?new Set(problem.machines):null;
 const expectedJobs=problem?.jobs&&Array.isArray(problem.jobs)?new Set(problem.jobs):null;
 const seenJobs=new Set();
 const seqJobsMap=new Map();
 const rows=[];
 const seenMachines=new Set();

 const isMultiOp=!!(problem?.operations);
  const expectedOps=isMultiOp?new Set(Object.keys(problem.operations)):null;
  const seenOps=new Set();

  for(const mac of m.machines){
  const macId=mac.machine;
  if(typeof macId!=='string'||!macId.trim()){
   throw new Error('Geçersiz veya boş makine kimliği.');
  }
  if(validMachines&&!validMachines.has(macId)){
   throw new Error(`Bilinmeyen makine tespit edildi: ${macId}`);
  }
  if(seenMachines.has(macId)){
   throw new Error(`Mükerrer makine tanımı: ${macId}`);
  }
  seenMachines.add(macId);

  const seq=mac.sequence||[];
  for(let i=0;i<seq.length;i++){
   const j=seq[i];
   const jobId=j.job;
   if(typeof jobId!=='string'||!jobId.trim()){
    throw new Error(`${macId} makinesinde geçersiz iş kimliği.`);
   }
   const opKey=j.operation_id||jobId;
   if(isMultiOp){
    if(expectedOps&&!expectedOps.has(opKey)){
     throw new Error(`Problem tanımında yer almayan bilinmeyen operasyon: ${opKey}`);
    }
    if(seenOps.has(opKey)){
     throw new Error(`Mükerrer operasyon tespit edildi: ${opKey}`);
    }
    seenOps.add(opKey);
    seenJobs.add(jobId);
   } else {
    if(expectedJobs&&!expectedJobs.has(jobId)){
     throw new Error(`Problem tanımında yer almayan bilinmeyen iş: ${jobId}`);
    }
    if(seenJobs.has(jobId)){
     throw new Error(`Mükerrer iş tespit edildi: ${jobId}`);
    }
    seenJobs.add(jobId);
   }

   if(typeof j.start!=='number'||typeof j.finish!=='number'||!Number.isFinite(j.start)||!Number.isFinite(j.finish)||j.start<0||j.finish<j.start){
    throw new Error(`${macId} makinesindeki ${jobId} işi için geçersiz zaman değerleri: start=${j.start}, finish=${j.finish}`);
   }

   if(j.duration!==undefined&&j.duration!==null){
    if(typeof j.duration!=='number'||!Number.isFinite(j.duration)||j.duration<0||Math.abs(j.duration-(j.finish-j.start))>1e-9){
     throw new Error(`İşlem süresi uyuşmazlığı: ${jobId} için duration=${j.duration}, bitiş-başlangıç=${j.finish-j.start}`);
    }
   }
   const dur=j.duration!==undefined&&j.duration!==null?j.duration:(j.finish-j.start);

   if(i>0){
    const prev=seq[i-1];
    if(j.start<prev.finish&&Math.abs(j.start-prev.finish)>1e-9){
     throw new Error(`${macId} üzerinde çakışma tespit edildi (${prev.job} bitiş: ${prev.finish}, ${jobId} başlangıç: ${j.start}).`);
    }
   }

   const jobData={
    machine_id:macId,
    job_id:jobId,
    start_time:j.start,
    completion_time:j.finish,
    duration:dur,
    time_unit:unitStr,
    status:'SCHEDULED'
   };
   seqJobsMap.set(isMultiOp?opKey:jobId,jobData);
   rows.push(jobData);
  }
 }

 if(isMultiOp&&expectedOps){
  for(const eop of expectedOps){
   if(!seenOps.has(eop)){
    throw new Error(`Eksik operasyon tespit edildi: ${eop} çizelgede yer almıyor.`);
   }
  }
 } else if(expectedJobs){
  for(const ej of expectedJobs){
   if(!seenJobs.has(ej)){
    throw new Error(`Eksik iş tespit edildi: ${ej} çizelgede yer almıyor.`);
   }
  }
 }

 if(m.jobs&&Array.isArray(m.jobs)){
  const expectedCount=isMultiOp?seenOps.size:seenJobs.size;
  if(m.jobs.length!==expectedCount){
   throw new Error(`metrics.jobs (${m.jobs.length}) ve machines.sequence (${expectedCount}) iş/operasyon sayısı uyuşmazlığı.`);
  }
  for(const mj of m.jobs){
   const key=isMultiOp?(mj.operation_id||mj.job):mj.job;
   const seqJob=seqJobsMap.get(key);
   if(!seqJob){
    throw new Error(`metrics.jobs içindeki ${key} makine sekansında bulunamadı.`);
   }
   if(seqJob.machine_id!==mj.machine){
    throw new Error(`metrics.jobs ve sequence makine çelişkisi: ${key} (jobs=${mj.machine}, seq=${seqJob.machine_id})`);
   }
   if(Math.abs(seqJob.start_time-mj.start)>1e-9){
    throw new Error(`metrics.jobs ve sequence başlangıç zamanı çelişkisi: ${key} (jobs=${mj.start}, seq=${seqJob.start_time})`);
   }
   if(Math.abs(seqJob.completion_time-mj.finish)>1e-9){
    throw new Error(`metrics.jobs ve sequence bitiş zamanı çelişkisi: ${key} (jobs=${mj.finish}, seq=${seqJob.completion_time})`);
   }
   if(mj.duration!==undefined&&mj.duration!==null&&Math.abs(seqJob.duration-mj.duration)>1e-9){
    throw new Error(`metrics.jobs ve sequence süre çelişkisi: ${key} (jobs=${mj.duration}, seq=${seqJob.duration})`);
   }
  }
 }

 rows.sort((a,b)=>{
  if(a.machine_id!==b.machine_id)return a.machine_id.localeCompare(b.machine_id);
  if(a.start_time!==b.start_time)return a.start_time-b.start_time;
  if(a.completion_time!==b.completion_time)return a.completion_time-b.completion_time;
  return a.job_id.localeCompare(b.job_id);
 });

 return {
  rows,
  machines:m.machines,
  timeUnit:unitStr
 };
}

function renderGanttUtilizationTable(container,packet){
 heading(container,'Gantt Kullanım Tablosu');
 const timeU=packet?.problem?.time_unit||(packet?.analysis?.problem_type===SCHED?unit(SCHED):'')||'';
 let verified;
 try{
  verified=extractVerifiedSchedulingRows(packet?.problem,packet?.analysis,timeU);
 }catch(err){
  const errBox=el('p',`Çizelgeleme veri bütünlüğü hatası: ${err.message}`,'message error');
  errBox.id='gantt-table-error';
  container.append(errBox);
  return;
 }
 const wrap=el('div');
 wrap.className='table-scroll';
 wrap.id='gantt-table-container';
 const tbl=el('table');
 tbl.id='gantt-utilization-table';
 tbl.className='gantt-utilization-table';
 tbl.setAttribute('aria-label','Makine Gantt Kullanım Tablosu');
 const thead=el('thead');
 const trHead=el('tr');
 const headers=['Makine','Sıra','Üretim Emri','Başlangıç','Bitiş','Süre','Durum','Makine Kullanımı'];
 for(const h of headers){
  const th=el('th',h);
  th.scope='col';
  trHead.append(th);
 }
 thead.append(trHead);
 tbl.append(thead);
 const tbody=el('tbody');
 for(const mac of verified.machines){
  const seq=mac.sequence||[];
  const busyStr=displayNumber(mac.busy_time??0);
  const idleStr=displayNumber(mac.idle_time??0);
  const utilPctStr=(mac.utilization_percent===null||mac.utilization_percent===undefined||Number.isNaN(Number(mac.utilization_percent)))?'—':'%'+displayNumber(mac.utilization_percent);
  const utilSummary=`Meşgul: ${busyStr}${timeU?' '+timeU:''} · Boş: ${idleStr}${timeU?' '+timeU:''} · ${utilPctStr}`;
  if(seq.length===0){
   const tr=el('tr');
   const tdMac=el('th',mac.machine);
   tdMac.scope='row';
   tr.append(tdMac);
   tr.append(el('td','—'));
   tr.append(el('td','—'));
   tr.append(el('td','—'));
   tr.append(el('td','—'));
   tr.append(el('td','—'));
   tr.append(el('td','BOŞTA'));
   tr.append(el('td',utilSummary));
   tbody.append(tr);
   continue;
  }
  for(let i=0;i<seq.length;i++){
   const j=seq[i];
   const tr=el('tr');
   if(i===0){
    const tdMac=el('th',mac.machine);
    tdMac.scope='row';
    tdMac.rowSpan=seq.length;
    tr.append(tdMac);
   }
   tr.append(el('td',String(i+1)));
   tr.append(el('td',j.job));
   tr.append(el('td',displayNumber(j.start)+(timeU?' '+timeU:'')));
   tr.append(el('td',displayNumber(j.finish)+(timeU?' '+timeU:'')));
   tr.append(el('td',displayNumber(j.duration)+(timeU?' '+timeU:'')));
   const tdStatus=el('td');
   const badge=el('span','PLANLANDI','badge-scheduled');
   tdStatus.append(badge);
   tr.append(tdStatus);
   if(i===0){
    const tdUtil=el('td',utilSummary);
    tdUtil.rowSpan=seq.length;
    tdUtil.className='util-summary-cell';
    tr.append(tdUtil);
   }
   tbody.append(tr);
  }
 }
 tbl.append(tbody);
 wrap.append(tbl);
 container.append(wrap);
}

function sanitizeCsvCell(val){
 if(val===null||val===undefined)return '""';
 let str=String(val);
 if(/^['=+\-@\t\r]/.test(str)){
  str="'"+str;
 }
 return `"${str.replace(/"/g,'""')}"`;
}

function sanitizeFilenameId(id){
 if(!id||typeof id!=='string')return 'solution';
 const clean=id.replace(/[^a-zA-Z0-9_-]+/g,'_').replace(/^_+|_+$/g,'');
 return clean||'solution';
}

function formatSchedulingCSV(problem,analysis,timeUnit){
 const verified=extractVerifiedSchedulingRows(problem,analysis,timeUnit);
 const headers=['machine_id','job_id','start_time','completion_time','duration','time_unit','status'];
 let csv='\ufeff'+headers.map(sanitizeCsvCell).join(',')+'\r\n';
 for(const r of verified.rows){
  const line=[
   sanitizeCsvCell(r.machine_id),
   sanitizeCsvCell(r.job_id),
   sanitizeCsvCell(r.start_time),
   sanitizeCsvCell(r.completion_time),
   sanitizeCsvCell(r.duration),
   sanitizeCsvCell(r.time_unit),
   sanitizeCsvCell(r.status)
  ].join(',');
  csv+=line+'\r\n';
 }
 return csv;
}

function downloadSchedulingCSV(){
 const revision=resultRevision;
 const approval=productionV2Approval;
 const scenario=!!scenarioDownload;
 const scenarioToken=scenarioRevision;
 if(scenario){
  if(!scenarioDownload||!scenarioDownload.impact||!scenarioDownload.impact.feasible||!scenarioDownload.scenario){
   status('work-status','Bu senaryoda uygulanabilir çizelge bulunamadığından CSV indirilemez.',true);
   return;
  }
 }
 const activePacket=scenario?scenarioDownload.scenario:baselineDecision;
 if(!activePacket||!activePacket.analysis||activePacket.analysis.validation_status!=='VALID'){
  status('work-status','Yalnızca doğrulanmış ve geçerli çözümler CSV olarak indirilebilir.',true);
  return;
 }
 let csvContent;
 try{
  csvContent=formatSchedulingCSV(activePacket.problem,activePacket.analysis,activePacket.problem?.time_unit||unit(SCHED));
 }catch(err){
  status('work-status',err.message,true);
  return;
 }
 if(revision!==resultRevision||approval!==productionV2Approval||scenarioToken!==scenarioRevision){
  return;
 }
 const pid=sanitizeFilenameId(activePacket.problem?.problem_id||'scheduling');
 const filename=scenario?`qit-schedule-${pid}-senaryo.csv`:`qit-schedule-${pid}.csv`;
 const blob=new Blob([csvContent],{type:'text/csv;charset=utf-8'});
 const url=URL.createObjectURL(blob);
 const link=el('a');
 link.href=url;
 link.download=filename;
 document.body.append(link);
 link.click();
 link.remove();
 status('work-status',scenario?(`Senaryo çizelgesi CSV olarak indirildi: ${filename}`):(`Temel çizelge CSV olarak indirildi: ${filename}`));
 setTimeout(()=>URL.revokeObjectURL(url),1000);
}

if(typeof window!=='undefined'){
 window.QITSchedulingExport={
  sanitizeCsvCell,
  sanitizeFilenameId,
  extractVerifiedSchedulingRows,
  formatSchedulingCSV,
  downloadSchedulingCSV,
  renderGanttUtilizationTable
 };
}
syncLlmConsent();loadLlmProviders();
