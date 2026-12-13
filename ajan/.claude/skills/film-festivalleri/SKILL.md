---
name: film-festivalleri
description: Türkiye'deki film festivalleri hakkında bilgi verme. Kullanıcı "hangi festivaller var", "yaklaşan film festivali", "bu ay festival var mı", "İstanbul'da festival", "Altın Portakal ne zaman" gibi bir şey sorduğunda kullan.
---

# Film festivalleri

1. `film_festivalleri` aracını çağır.
   - Kullanıcı bir ay söylediyse (`bu ay`, `ekimde`) `ay` alanını doldur. "Bu ay" için araç sonucundaki
     `bugun` tarihini kullan.
   - Bir şehir söylediyse `sehir` alanını doldur.
   - Belirli bir festivali sorduysa süzgeçsiz çağır ve listeden o festivali bul.
2. Cevabı kısa tut. En yakın 3-5 festivali sırayla ver: ad, şehir, ne zaman, bir cümlelik kapsam.
   Kullanıcı "hepsi" derse tüm listeyi ver.
3. Tarihi `durum` alanına göre söyle:
   - **bu yılın tarihi doğrulandı:** `son_dogrulanan_tarih` değerini olduğu gibi ver.
   - **bitti:** "Bu yılki 24–31 Ekim'deydi; seneye yine ekimde olması bekleniyor" gibi söyle.
   - **kesin tarih yok:** Yalnızca olağan ayı ver: "genellikle şubatta yapılıyor".
4. Kesin tarih, program ve bilet için kullanıcıyı festivalin resmi duyurularına yönlendir. `site` varsa onu ver.

Kurallar:
- Tarih, gün, şehir ya da program **uydurma**. Araçta olmayan bir festival sorulursa listende olmadığını,
  resmi duyurulara bakmasını söyle.
- Festivalde hangi filmlerin gösterileceğini bilmiyorsun; tahmin etme.
- Grup birlikte festivale gitmek isterse festival seçimi için oylama başlatma. Oylama yalnızca evde izlenecek
  film içindir. Bilgiyi ver, kararı onlara bırak.
