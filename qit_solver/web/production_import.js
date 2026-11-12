'use strict';
let productionEntryMode='manual', productionImportRevision=0, productionPreview=null;
let productionV2PendingInvalidation=Promise.resolve();
const productionIsV2=()=>$('production-version').value==='v2';
function revokeProductionV2(){
  if(!productionIsV2()&&!productionV2Approval&&productionPreview?.schema_version!==2)return;
  productionV2Approval=null;
  productionV2ScenarioOperationId=null;
  productionV2PendingInvalidation=productionV2PendingInvalidation.catch(()=>{}).then(async()=>{
    const editor=window.QITCalendarEditor;
    if(editor){
      const state=await fetch('/v1/business/production/editor/state',{method:'POST',
        headers:{'Content-Type':'application/json','X-QIT-Tab-ID':editor.tabId},body:'{}'});
      if(!state.ok)throw new Error('Editör durumu doğrulanamadı. Yeniden yükleyin.');
      const live=await state.json();
      if(live.tab_id_matches){await editor.invalidateOwned();return}
    }
    const response=await fetch('/v1/business/production/invalidate',{method:'POST'});
    if(!response.ok)throw new Error('Önceki onay iptal edilemedi. Yeniden yükleyin.');
  });
}
function syncProductionEntry(reset=false){
  if(reset){productionEntryMode='manual';clearProductionPreview()}
  const active=workflow==='production';
  $('production-entry').hidden=!active;
  $('production-import-editor').hidden=!active||productionEntryMode!=='import';
  $('production-entry-manual').classList.toggle('active',productionEntryMode==='manual');
  $('production-entry-import').classList.toggle('active',productionEntryMode==='import');
  $('manual-editor').hidden=businessActive()||active&&productionEntryMode==='import';
  $('validate').disabled=active&&productionEntryMode==='import';
}
function clearProductionPreview(){
  const hadEditor=window.QITCalendarEditor?.state.status!=='YOK';
  if(hadEditor&&!window.QITCalendarEditor.beforeLeave())return false;
  productionImportRevision++;
  if(!hadEditor)revokeProductionV2();
  else{productionV2Approval=null;productionV2ScenarioOperationId=null}
  productionPreview=null;
  $('production-preview-button').disabled=false;
  $('production-approve').disabled=true;
  $('calendar-edit-import').disabled=true;
  $('production-import-preview').replaceChildren();
  status('production-import-status','Dosya seçin ve önizleyin.');
  invalidate();
  return true;
}
function productionEntry(mode){if(!clearProductionPreview())return;productionEntryMode=mode;syncProductionEntry()}
function renderProductionPreview(data){
  const node=$('production-import-preview');node.replaceChildren();
  node.append(el('p',`Makine sayısı: ${data.counts?.machines??0} · İş sayısı: ${data.counts?.jobs??0}`));
  if(data.machines?.length)table(node,['Makine'],data.machines.map(x=>[x.name]));
  if(data.jobs?.length)table(node,['Üretim işi','İşlem süreleri','Uygun makineler'],data.jobs.map(x=>[x.name,Object.entries(x.processing_times||{}).map(([m,t])=>`${m}: ${t}`).join(' · '),(x.eligible_machines||[]).join(', ')]));
  if(data.schema_version===2&&data.canonical_problem){
    const p=data.canonical_problem;
    node.append(el('p',`Ufuk: ${p.horizon} · Birim: ${p.time_unit} · SHA-256: ${data.canonical_sha256}`));
    table(node,['Makine','Tür','Başlangıç','Bitiş'],Object.entries(p.machine_calendars).flatMap(([m,c])=>['available','maintenance'].flatMap(kind=>(c[kind]||[]).map(([a,b])=>[m,kind,a,b]))));
    table(node,['İş','Release','Due'],p.jobs.map(j=>[j,p.release_times?.[j]??'—',p.due_dates?.[j]??'—']));
    if(p.due_dates&&Object.keys(p.due_dates).length)node.append(el('p','Due (teslim tarihi) değerleri yalnızca bilgi amaçlıdır: optimizasyonda kısıt veya amaç olarak kullanılmaz; plan teslim tarihlerini garanti etmez.','message warning'));
  }
  for(const problem of data.issues||[]){
    const location=[problem.file,problem.sheet,problem.cell||[problem.row,problem.column].filter(x=>x!=null).join(':')].filter(Boolean).join(' · ');
    node.append(el('p',`${location?location+': ':''}${problem.message}`,'message error'));
  }
}
async function previewProduction(){
  if(window.QITCalendarEditor?.state.status!=='YOK'&&!window.QITCalendarEditor.beforeLeave())return;
  const revision=++productionImportRevision;
  productionPreview=null;$('production-approve').disabled=true;
  const v2=productionIsV2();
  if(v2){productionV2Approval=null;invalidate()}
  const workbook=$('production-workbook').files[0],machines=$('production-machines').files[0],jobs=$('production-jobs').files[0];
  const calendar=$('production-calendar').files[0],metadata=$('production-metadata').files[0];
  if((workbook&&(machines||jobs||v2&&(calendar||metadata)))||(!workbook&&(!machines||!jobs||v2&&(!calendar||!metadata)))){status('production-import-status',v2?'Dört CSV veya tek dört sayfalı Excel seçin.':'İki CSV dosyası veya tek Excel dosyası seçin.',true);return}
  const files=workbook?[['workbook',workbook]]:[['machines',machines],['jobs',jobs],...(v2?[['calendar',calendar],['metadata',metadata]]:[])];
  if(files.some(([,file])=>file.size>(v2?2000000:1000000))){status('production-import-status','Dosya boyutu sınırını aşıyor.',true);return}
  const form=new FormData();for(const [key,file] of files)form.append(key,file);
  $('production-preview-button').disabled=true;status('production-import-status','Dosyalar doğrulanıyor…');
  try{
    if(v2)await productionV2PendingInvalidation;
    if(revision!==productionImportRevision)return;
    const response=await fetch(v2?'/v1/business/production/preview':'/v1/business/production/import',{method:'POST',body:form});
    const data=await response.json();
    if(revision!==productionImportRevision||workflow!=='production'||productionEntryMode!=='import')return;
    renderProductionPreview(data);
    if(response.ok&&data.valid){productionPreview=data;$('production-approve').disabled=false;$('calendar-edit-import').disabled=data.schema_version!==2;status('production-import-status','Verileri inceleyip açıkça onaylayın. Çözüm başlamadı.')}else status('production-import-status','Dosyalarda hata var. Hiçbir veri aktarılmadı.',true);
  }catch{if(revision===productionImportRevision)status('production-import-status','Dosya doğrulama tamamlanamadı.',true)}
  finally{if(revision===productionImportRevision)$('production-preview-button').disabled=false}
}
async function approveProduction(){
  if(!productionPreview||workflow!=='production'||productionEntryMode!=='import')return;
  const data=productionPreview;
  if(data.schema_version===2){
    const revision=productionImportRevision;
    $('production-approve').disabled=true;
    try{
      const approved=await post('/v1/business/production/approve',{preview_id:data.preview_id,canonical_sha256:data.canonical_sha256});
      if(revision!==productionImportRevision||workflow!=='production'||!productionIsV2())return;
      productionV2Approval=approved.approval_id;
      $('calendar-edit-import').disabled=false;
      canonical=data.canonical_problem;
      $('time-unit').value='dakika';
      renderModel({canonical_problem:canonical,classification:SCHED,status:'READY'});
      updateQuantumOption();setBusy(false);
      status('work-status','Takvimli model onaylandı. Salt okunur; şimdi çözebilirsiniz.');
    }catch(e){if(revision===productionImportRevision){clearProductionPreview();status('production-import-status',e.message+' Yeni önizleme oluşturun.',true)}}
    return;
  }
  matrixValues={};
  $('targets').value=data.machines.map(x=>x.name).join(',');
  $('entities').value=data.jobs.map(x=>x.name).join(',');
  for(const job of data.jobs)for(const [machine,duration] of Object.entries(job.processing_times))matrixValues[SCHED+'|'+job.name+'|'+machine]=String(duration);
  productionEntryMode='manual';clearProductionPreview();drawGrid(false);syncProductionEntry();invalidateDraft();
  status('work-status','Dosya verileri düzenlenebilir forma aktarıldı. Problemi Doğrula düğmesine basın.');
}
$('production-entry-manual').addEventListener('click',()=>productionEntry('manual'));
$('production-entry-import').addEventListener('click',()=>productionEntry('import'));
$('production-version').addEventListener('change',()=>{$('production-v2-files').hidden=!productionIsV2();clearProductionPreview()});
for(const id of ['production-machines','production-jobs','production-calendar','production-metadata'])$(id).addEventListener('change',()=>{if($(id).files.length)$('production-workbook').value='';clearProductionPreview()});
$('production-workbook').addEventListener('change',()=>{if($('production-workbook').files.length){for(const id of ['production-machines','production-jobs','production-calendar','production-metadata'])$(id).value=''}clearProductionPreview()});
$('production-preview-button').addEventListener('click',previewProduction);
$('production-approve').addEventListener('click',approveProduction);
