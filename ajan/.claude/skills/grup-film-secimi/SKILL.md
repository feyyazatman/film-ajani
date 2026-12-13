---
name: grup-film-secimi
description: Bir grubun birlikte izleyeceği filmi seçme iş akışı. Kullanıcı birkaç kişinin film izleyeceğini söylediğinde, "ne izlesek", "film öner", "başka öner" dediğinde ya da oylamada uzlaşma çıkmadığında kullan.
---

# Grup için film seçimi

Hedef: grubun **oylayarak** uzlaştığı ve tüm kurallara uyan bir film. Adım sayısı önceden belli değil.
Sonuca göre geri dön ve stratejiyi değiştir.

## 1. Grubu tanı
- İstekte geçen herkes için `grup_profili_getir` çağır.
- `bilinmeyen_uyeler` doluysa:
  - Kullanıcı o kişi hakkında bilgi verdiyse (platform, zevk) **hafiza-ve-profil** skill'ine göre kaydet.
  - Hiç bilgi yoksa kısaca sor: "X'in hangi platformları var, neyi sever, neyi sevmez?" ve dur.
- Beğeni geçmişi işe yarayacaksa `izlenenleri_getir` çağır.

## 2. Kuralları koy
`oturum_kisitlarini_ayarla`:
- **Süre:** "2 saat" = 120, "1 saat 45 dakika" = 105, "2.5 saat" = 150, "bir buçuk saat" = 90.
  Süre söylenmediyse boş bırak.
- **Platform:** "sadece MUBI", "bu akşam yalnızca Netflix" gibi bir ifade varsa `platformlar` ver.
  Bu, profillerdeki platformları ezer. Söylenmediyse boş bırak, profillerden birleşim alınır.
- **Tür:** "bu akşam korku olmasın" `haric_turler`'e girer. Kişilerin sevmediği türler zaten otomatik yasaktır.
- **Yıl:** "2000 sonrası" = `yil_min: 2000`, "90'lar" = `yil_min: 1990, yil_max: 1999`.
- **Zorunlu tür:** "komedi olsun" `zorunlu_turler`'e girer. "Komedi de olabilir" şart değildir.
- **Tekrar izleme:** Kullanıcı açıkça "izlediğimiz olabilir" demedikçe `tekrar_izleme_olur` false kalsın.
- Dönen `uyari` alanını oku. Platform hiç bilinmiyorsa kullanıcıya sor.

## 3. Aday topla
**film-arastirmaci** alt ajanına şunları ver: üyeler, ortak sevilen türler, oturum kuralları ve varsa
dışlanacak filmler. O sana doğrulanmış 3-5 aday döner.

Kendin arıyorsan:
- Önce grubun **ortak** sevdiği türler (`dahil_turler` VEYA mantığıyla çalışır).
- Sonra beğenilen bir filmden `benzer_filmler`.
- Sonuç az gelirse sırayla gevşet: `min_puan`'ı kaldır, yıl aralığını kaldır, `dahil_turler`'i genişlet, `sayfa: 2`.
  Neyi gevşettiğini not al. **Oturum kurallarını asla gevşetme.**
- Bulduğun adayları `adaylari_kontrol_et` ile doğrula ve `uygun: false` olanları ele.

## 4. Oylat
- 2-5 uygun aday seç, 3-4 idealdir. Hepsi aynı türde olmasın, çeşitlilik uzlaşmayı kolaylaştırır.
- Her aday için **bu gruba özel** tek cümlelik bir neden yaz, ör. "Ayşe'nin gizem, Mehmet'in bilim kurgu sevgisini birleştiriyor".
- `grup_oylamasi` çağır.

## 5. Sonuca göre davran
- **Uzlaşma var** (`uzlasma: true`): Kazananı, nerede izleneceğini ve süresini söyle. Bitti.
- **"Hiçbiri" notları** (`istekler`): sonraki turun arama ölçütüdür. Açık bir şartsa ("2010 sonrası olsun")
  `oturum_kisitlarini_ayarla`'yı güncelle.
- **Kimse ikna olmadı** (`kimse_ikna_olmadi: true`): Adaylar elendi. Yorumlardaki istekleri çıkar,
  **farklı türlerden** tamamen yeni bir liste kur ve 3. adıma dön.
- **Uzlaşma yok ama oy alan var:** Oyları ve yorumları **uzlasma-analisti**'ne ver. Önerdiği stratejiyle
  (en çok oy alanın benzerleri, yorumlarda istenen tür vb.) yeni adaylar topla ve tekrar oylat.
- **Oylama turu bitti** (`kalan_tur: 0`): Tek mesajla en çok oy alan filmi öner, kararı kullanıcıya bırak.
- **Hiç uygun aday yok:** Hangi kuralın engellediğini söyle (ör. "HBO Max'te 95 dakikanın altında film yok")
  kurala takılan en yakın filmleri
  `alternatifleri_goster` ile göster ve hangi kuralı esnetmek istediğini sor.

## 6. Sonra
Kullanıcı filmi izlediklerini söylerse **hafiza-ve-profil** skill'ine göre `tercih_kaydet` ile kaydet.
