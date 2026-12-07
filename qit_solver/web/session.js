'use strict';
// Çıkış (K2 #366, sahip kararı [KARAR-3], 7 Aralık 2026): bu tarayıcı oturumunun sunucudaki kaydını ve
// çerezini siler. Tarayıcının bellekte tuttuğu Basic Auth bilgisi buradan silinemez; tam çıkış için
// tarayıcı kapatılır (alt bilgi notu).
(function(){
  const button=document.getElementById('logout');
  const status=document.getElementById('logout-status');
  if(!button||!status)return;
  button.addEventListener('click',async()=>{
    button.disabled=true;
    status.className='session-status';
    status.textContent='Oturum kapatılıyor…';
    try{
      const response=await fetch('/v1/business/production/logout',{method:'POST',credentials:'same-origin',cache:'no-store'});
      if(!response.ok)throw new Error(String(response.status));
      status.textContent='Bu tarayıcı oturumunun sunucudaki kaydı silindi. Tam çıkış için tarayıcıyı kapatın.';
    }catch(_error){
      status.className='session-status error';
      status.textContent='Çıkış tamamlanamadı. Sayfayı yenileyip yeniden deneyin.';
    }finally{
      button.disabled=false;
    }
  });
})();
