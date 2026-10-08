'use strict';
// Browser presentation only. The backend is authoritative for eligibility and cost.
let businessMode = 'facts';
let businessModel = null;
let businessRevision = 0;
let businessEntryMode = 'manual';
let importRevision = 0;
let importedFacts = null;
const businessActive = () => workflow === 'workforce' && businessMode === 'facts';
function businessInput(type, value, field, label){const input=document.createElement('input');input.type=type;input.value=value??'';input.dataset.field=field;input.setAttribute('aria-label',label);if(type==='number'){input.step='any';input.min='0'}return input}
function businessRow(kind, values={}){const table=document.querySelector(kind==='employee'?'#business-employees tbody':'#business-tasks tbody');const row=document.createElement('tr');row.dataset.kind=kind;const fields=kind==='employee'?[['name','text','Çalışan adı'],['capacity','number','İş kapasitesi'],['hourly_cost','number','Saatlik maliyet'],['skills','text','Yetkinlikler']]:[['name','text','İş adı'],['duration_hours','number','Tahmini süre saat'],['required_skill','text','Gerekli yetkinlik']];for(const [field,type,label] of fields){const cell=document.createElement('td');cell.append(businessInput(type,values[field],field,label));row.append(cell)}const cell=document.createElement('td');const remove=document.createElement('button');remove.type='button';remove.className='subtle';remove.textContent='Sil';remove.setAttribute('aria-label',kind==='employee'?'Çalışanı sil':'İşi sil');remove.addEventListener('click',()=>{row.remove();invalidateBusiness()});cell.append(remove);row.append(cell);table.append(row);return row}
function collectBusiness(){const employees=[...document.querySelectorAll('#business-employees tbody tr')].map(row=>({name:row.querySelector('[data-field=name]').value.trim(),capacity:businessNumber(row.querySelector('[data-field=capacity]').value),hourly_cost:businessNumber(row.querySelector('[data-field=hourly_cost]').value),skills:row.querySelector('[data-field=skills]').value.split(',').map(x=>x.trim()).filter(Boolean)}));const tasks=[...document.querySelectorAll('#business-tasks tbody tr')].map(row=>({name:row.querySelector('[data-field=name]').value.trim(),duration_hours:businessNumber(row.querySelector('[data-field=duration_hours]').value),required_skill:row.querySelector('[data-field=required_skill]').value.trim()}));return {employees,tasks,currency:$('business-currency').value==='custom'?$('business-currency-custom').value.trim():$('business-currency').value}}
function businessNumber(raw){return raw.trim()===''?'':Number(raw)}
function invalidateBusiness(){businessRevision++;businessModel=null;invalidate()}
function showWorkforcePanels(){const workforce=workflow==='workforce';$('workforce-modes').hidden=!workforce;$('business-editor').hidden=!(workforce&&businessMode==='facts');$('manual-editor').hidden=workforce&&businessMode==='facts';$('business-mode').classList.toggle('active',workforce&&businessMode==='facts');$('manual-mode').classList.toggle('active',workforce&&businessMode==='manual');$('example').textContent=workforce&&businessMode==='facts'?'İşletme Örneği Yükle':'Örnek Yükle';$('include-data').disabled=workforce&&businessMode==='facts';if($('include-data').disabled)$('include-data').checked=false;syncBusinessEntry()}
function setBusinessMode(mode){businessMode=mode;invalidateBusiness();showWorkforcePanels()}
function loadBusinessExample(){document.querySelector('#business-employees tbody').replaceChildren();document.querySelector('#business-tasks tbody').replaceChildren();$('business-currency').value='TL';$('business-currency-custom').hidden=true;for(const row of [{name:'Ahmet',capacity:2,hourly_cost:300,skills:'Montaj, Paketleme'},{name:'Mehmet',capacity:2,hourly_cost:250,skills:'Sevkiyat, Paketleme'},{name:'Ayşe',capacity:2,hourly_cost:350,skills:'Kalite Kontrol, Paketleme'}])businessRow('employee',row);for(const row of [{name:'Montaj',duration_hours:2,required_skill:'Montaj'},{name:'Paketleme',duration_hours:1,required_skill:'Paketleme'},{name:'Kalite Kontrol',duration_hours:1.5,required_skill:'Kalite Kontrol'},{name:'Sevkiyat',duration_hours:1,required_skill:'Sevkiyat'}])businessRow('task',row);invalidateBusiness()}
function businessFormula(p,currency){const fmt=value=>value.replace(".",",");return `${fmt(p.hourly_cost_decimal)} ${currency}/saat × ${fmt(p.duration_hours_decimal)} saat = ${fmt(p.derived_cost_decimal)} ${currency}`}
function renderBusinessModel(model){const node=$('model-preview');node.replaceChildren();heading(node,'QIT İşletme Verilerinizden Bu Modeli Oluşturdu');node.append(el('p',model.summary),el('p','Tüm işlerin atanması zorunlu.'));node.append(el('p','Uygunluk: Bu çalışan bu işi yapabilir mi? Maliyet: Yapabiliyorsa tahmini işçilik maliyeti nedir?'));table(node,['İş','Çalışan','Uygunluk','Hesap'],model.provenance.map(p=>[p.task,p.employee,p.eligible?'Uygun':'Uygun değil',p.eligible?businessFormula(p,model.currency):`Gerekli “${p.required_skill}” yetkinliği yok`]));node.append(el('p',model.limitation));const details=el('details');details.append(el('summary','Teknik modeli göster'),el('pre',JSON.stringify(model.canonical_problem,null,2)));node.append(details)}
function renderBusinessError(data){const error=data?.error||{};const node=$('model-preview');node.replaceChildren();const message=typeof error.message==='string'&&['MISSING_SKILL','CAPACITY_INFEASIBLE','INVALID_BUSINESS_DATA'].includes(error.code)?error.message:'İşletme verileri doğrulanamadı. Alanları gözden geçirin.';node.append(el('p',message,'message error'));for(const suggestion of error.details?.recovery||[])node.append(el('p',suggestion));status('work-status',message,true)}
async function validateBusiness(){if(businessEntryMode!=='manual')return;const revision=businessRevision;setBusy(true);status('work-status','İşletme verilerinden model oluşturuluyor…');try{const response=await fetch('/v1/business/workforce/model',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({problem:collectBusiness()})});const data=await response.json();if(revision!==businessRevision||!businessActive())return;if(!response.ok){canonical=null;businessModel=null;renderBusinessError(data);return}businessModel=data;canonical=data.canonical_problem;renderBusinessModel(data);updateQuantumOption();status('work-status','Model doğrulandı. Hesapları inceleyip Çöz düğmesine basın.')}catch{if(revision===businessRevision&&businessActive()){canonical=null;businessModel=null;status('work-status','Yerel modelleme işlemi tamamlanamadı.',true)}}finally{setBusy(false);syncBusinessEntry()}}
function appendBusinessResult(node,packet){if(!businessModel)return;const a=packet.analysis;heading(node,'İşçilik Maliyeti Açıklaması');const rows=[];for(const assigned of a.metrics.assignments){const p=businessModel.provenance.find(item=>item.task===assigned.task&&item.employee===assigned.resource&&item.eligible);if(!p||Math.abs(p.derived_cost-assigned.cost)>1e-8){node.append(el('p','Maliyet açıklaması doğrulanamadı.','message error'));return}rows.push([assigned.task,assigned.resource,businessFormula(p,businessModel.currency),`${assigned.resource} gerekli ${p.required_skill} yetkinliğine sahip.`])}table(node,['İş','Çalışan','Tahmini işçilik maliyeti','Neden uygun?'],rows);node.append(el('p',`Toplam tahmini işçilik maliyeti: ${displayNumber(a.objective_value)} ${businessModel.currency}`));node.append(el('p',businessModel.limitation))}
$('business-mode').addEventListener('click',()=>setBusinessMode('facts'));
$('manual-mode').addEventListener('click',()=>setBusinessMode('manual'));
$('business-currency').addEventListener('change',()=>{$('business-currency-custom').hidden=$('business-currency').value!=='custom';invalidateBusiness()});
for(const id of ['business-employees','business-tasks'])$(id).addEventListener('input',invalidateBusiness);
$('business-currency-custom').addEventListener('input',invalidateBusiness);
$('add-employee').addEventListener('click',()=>{businessRow('employee');invalidateBusiness()});
$('add-task').addEventListener('click',()=>{businessRow('task');invalidateBusiness()});

function syncBusinessEntry(){
  $('business-entry-manual').hidden=businessEntryMode!=='manual';
  $('import-editor').hidden=businessEntryMode!=='import';
  $('entry-manual').classList.toggle('active',businessEntryMode==='manual');
  $('entry-import').classList.toggle('active',businessEntryMode==='import');
  $('validate').disabled=businessEntryMode==='import'&&businessActive();
}
function clearImportPreview(){
  importRevision++;
  importedFacts=null;
  $('import-approve').disabled=true;
  $('import-preview').replaceChildren();
  status('import-status','Dosya seçin ve önizleyin.');
  invalidateBusiness();
}
function setBusinessEntry(mode){
  businessEntryMode=mode;
  clearImportPreview();
  syncBusinessEntry();
}
function renderImportPreview(data){
  const node=$('import-preview');node.replaceChildren();
  node.append(el('p',`Çalışan sayısı: ${data.counts.employees} · İş sayısı: ${data.counts.tasks}`));
  if(data.employees.length)table(node,['Çalışan','İş kapasitesi','Saatlik maliyet','Yetkinlikler'],data.employees.map(x=>[x.name,x.capacity,x.hourly_cost,x.skills.join(', ')]));
  if(data.tasks.length)table(node,['İş','Süre (saat)','Gerekli yetkinlik'],data.tasks.map(x=>[x.name,x.duration_hours,x.required_skill]));
  for(const problem of data.issues||[])node.append(el('p',problem.message,'message error'));
}
async function previewImport(){
  const revision=++importRevision;
  importedFacts=null;$('import-approve').disabled=true;
  const workbook=$('import-workbook').files[0],employees=$('import-employees').files[0],tasks=$('import-tasks').files[0];
  if((workbook&&(employees||tasks))||(!workbook&&(!employees||!tasks))){status('import-status','İki CSV dosyası veya tek Excel dosyası seçin.',true);return}
  const files=workbook?[['workbook',workbook]]:[['employees',employees],['tasks',tasks]];
  if(files.some(([,file])=>file.size>1000000)){status('import-status','Dosya boyutu 1 MB sınırını aşıyor.',true);return}
  const form=new FormData();for(const [key,file] of files)form.append(key,file);
  $('import-preview-button').disabled=true;status('import-status','Dosyalar doğrulanıyor…');
  try{
    const response=await fetch('/v1/business/workforce/import',{method:'POST',body:form});
    const data=await response.json();
    if(revision!==importRevision||businessEntryMode!=='import'||!businessActive())return;
    renderImportPreview(data);
    if(data.valid&&response.ok){importedFacts=data.facts;$('import-approve').disabled=false;status('import-status','Verileri inceleyin ve açıkça onaylayın. Optimizasyon başlamadı.')}else status('import-status','Dosyalarda hata var. Hiçbir veri aktarılmadı.',true);
  }catch{if(revision===importRevision)status('import-status','Dosya doğrulama tamamlanamadı.',true)}
  finally{$('import-preview-button').disabled=false}
}
function approveImport(){
  if(!importedFacts||businessEntryMode!=='import')return;
  const facts=importedFacts;
  document.querySelector('#business-employees tbody').replaceChildren();
  document.querySelector('#business-tasks tbody').replaceChildren();
  for(const employee of facts.employees)businessRow('employee',{...employee,skills:employee.skills.join(', ')});
  for(const task of facts.tasks)businessRow('task',task);
  $('business-currency').value='TL';$('business-currency-custom').hidden=true;
  businessEntryMode='manual';clearImportPreview();syncBusinessEntry();
  status('work-status','Dosya verileri forma aktarıldı. Gerekirse düzenleyin, ardından Problemi Doğrula düğmesine basın.');
}
$('entry-manual').addEventListener('click',()=>setBusinessEntry('manual'));
$('entry-import').addEventListener('click',()=>setBusinessEntry('import'));
for(const id of ['import-employees','import-tasks'])$(id).addEventListener('change',()=>{if($(id).files.length)$('import-workbook').value='';clearImportPreview()});
$('import-workbook').addEventListener('change',()=>{if($('import-workbook').files.length){$('import-employees').value='';$('import-tasks').value=''}clearImportPreview()});
$('import-preview-button').addEventListener('click',previewImport);
$('import-approve').addEventListener('click',approveImport);
