'use strict';
let productionEntryMode='manual', productionImportRevision=0, productionPreview=null;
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
  productionImportRevision++;
  productionPreview=null;
  $('production-approve').disabled=true;
  $('production-import-preview').replaceChildren();
  status('production-import-status','Dosya seçin ve önizleyin.');
  invalidate();
}
function productionEntry(mode){productionEntryMode=mode;clearProductionPreview();syncProductionEntry()}
function renderProductionPreview(data){
  const node=$('production-import-preview');node.replaceChildren();
  node.append(el('p',`Makine sayısı: ${data.counts.machines} · İş sayısı: ${data.counts.jobs}`));
  if(data.machines.length)table(node,['Makine'],data.machines.map(x=>[x.name]));
  if(data.jobs.length)table(node,['Üretim işi','İşlem süreleri','Uygun makineler'],data.jobs.map(x=>[x.name,Object.entries(x.processing_times||{}).map(([m,t])=>`${m}: ${t}`).join(' · '),(x.eligible_machines||[]).join(', ')]));
  for(const problem of data.issues||[])node.append(el('p',problem.message,'message error'));
}
async function previewProduction(){
  const revision=++productionImportRevision;
  productionPreview=null;$('production-approve').disabled=true;
  const workbook=$('production-workbook').files[0],machines=$('production-machines').files[0],jobs=$('production-jobs').files[0];
  if((workbook&&(machines||jobs))||(!workbook&&(!machines||!jobs))){status('production-import-status','İki CSV dosyası veya tek Excel dosyası seçin.',true);return}
  const files=workbook?[['workbook',workbook]]:[['machines',machines],['jobs',jobs]];
  if(files.some(([,file])=>file.size>1000000)){status('production-import-status','Dosya boyutu 1 MB sınırını aşıyor.',true);return}
  const form=new FormData();for(const [key,file] of files)form.append(key,file);
  $('production-preview-button').disabled=true;status('production-import-status','Dosyalar doğrulanıyor…');
  try{
    const response=await fetch('/v1/business/production/import',{method:'POST',body:form});
    const data=await response.json();
    if(revision!==productionImportRevision||workflow!=='production'||productionEntryMode!=='import')return;
    renderProductionPreview(data);
    if(response.ok&&data.valid){productionPreview=data;$('production-approve').disabled=false;status('production-import-status','Verileri inceleyip açıkça onaylayın. Çözüm başlamadı.')}else status('production-import-status','Dosyalarda hata var. Hiçbir veri aktarılmadı.',true);
  }catch{if(revision===productionImportRevision)status('production-import-status','Dosya doğrulama tamamlanamadı.',true)}
  finally{$('production-preview-button').disabled=false}
}
function approveProduction(){
  if(!productionPreview||workflow!=='production'||productionEntryMode!=='import')return;
  const data=productionPreview;
  matrixValues={};
  $('targets').value=data.machines.map(x=>x.name).join(',');
  $('entities').value=data.jobs.map(x=>x.name).join(',');
  for(const job of data.jobs)for(const [machine,duration] of Object.entries(job.processing_times))matrixValues[SCHED+'|'+job.name+'|'+machine]=String(duration);
  productionEntryMode='manual';clearProductionPreview();drawGrid();syncProductionEntry();
  status('work-status','Dosya verileri düzenlenebilir forma aktarıldı. Problemi Doğrula düğmesine basın.');
}
$('production-entry-manual').addEventListener('click',()=>productionEntry('manual'));
$('production-entry-import').addEventListener('click',()=>productionEntry('import'));
for(const id of ['production-machines','production-jobs'])$(id).addEventListener('change',()=>{if($(id).files.length)$('production-workbook').value='';clearProductionPreview()});
$('production-workbook').addEventListener('change',()=>{if($('production-workbook').files.length){$('production-machines').value='';$('production-jobs').value=''}clearProductionPreview()});
$('production-preview-button').addEventListener('click',previewProduction);
$('production-approve').addEventListener('click',approveProduction);
