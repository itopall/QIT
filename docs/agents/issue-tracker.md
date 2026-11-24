# QIT GitHub Issues ve Wayfinder

İş ve Skill ticket kayıtları `itopall/QIT` GitHub Issues içindedir. İşlemden önce hedef depoyu doğrula (`gh repo view itopall/QIT --json nameWithOwner`) ve `gh` komutlarında `-R itopall/QIT` kullan. `PROJECT_INSTRUCTIONS.md` rol, belge önceliği, korunan ağaç ve kabul kurallarında üstündür.

## İş akışı

1. Verilmiş hedef için açık issue, PR, milestone ve `PROJECT_STATUS.md` kayıtlarında aynı işi ara. Skill veya Wayfinder yeni hedef seçme ve kapsam genişletme yetkisi vermez.
2. Yetkili kapsam içindeki somut işi issue ile izle. Başlık, açıklama, yorum ve durum raporunu Türkçe yaz. Issue türü ve yol haritası için `AGENTS.md` bölüm 2'deki kuralları, triage için `docs/agents/triage-labels.md` dosyasını kullan. Mevcut etiketleri koru.
3. Uygulamayı yalnız tek yürütücü ile izole worktree'de yap. İnceleme gerektiren sonucu Draft PR'a hazırla; kabul ve merge insan operatöre aittir. Doğrulama sonucunu issue üzerinde kanıtıyla özetle; kapatma kararında mevcut insan kabul kapısını uygula. Açık issue'yu `PROJECT_STATUS.md` içinde yineleme.

Temel CLI işlemleri: `gh issue list -R itopall/QIT --state open`, `gh issue view <n> -R itopall/QIT`, `gh issue create -R itopall/QIT --title "..." --body-file <dosya>`, `gh issue comment <n> -R itopall/QIT --body-file <dosya>` ve `gh issue edit <n> -R itopall/QIT --add-label <etiket>`. Depo düzeyindeki etiket değişikliğini yalnız yetkilendirilmiş kapsamda yap.

## Wayfinder

`/wayfinder` yalnız verilen hedefi sorulara ayırır. Etiketler: `wayfinder:map`, `wayfinder:research`, `wayfinder:prototype`, `wayfinder:grilling`, `wayfinder:task`.

- **Map:** Bir `wayfinder:map` issue'sunda hedefi, notları, verilmiş kararları, açık soruları ve kapsam dışını kaydet.
- **Alt ticket:** Her soru için uygun tek bir `wayfinder:<tür>` etiketiyle issue aç. Destekleniyorsa sub-issue ilişkisi kur; değilse alt issue gövdesine `Part of #<map>` ve map'e görev listesi bağlantısı ekle.
- **Engel:** Destekleniyorsa GitHub dependency ilişkisi kur; değilse `Blocked by: #<n>` bağlantısını kaydet.
- **Sıradaki iş:** Map sırasındaki açık ticket'ları, sahipliği ve açık engelleri incele. Yalnız atanmış görev kapsamında uygun ticket üzerinde çalış; sahiplenmeyi issue atamasıyla görünür kıl.
- **Sonuç:** Yanıtı ve kanıtı issue'da kaydet; insan kabul kapısı tamamlanınca issue'yu kapat ve map kararlarına bağlantı ekle.

Yerel `gh` 2.4.0 sürümünde sub-issue ve dependency bayrakları yoktur. Desteklenen GitHub API uç noktalarını `gh api` ile kullan; API yoksa yukarıdaki metin bağlantılarını kullan. Bu iş akışı CLI yükseltmesi gerektirmez. PR'lar yeni iş talebi için triage yüzeyi değildir.
