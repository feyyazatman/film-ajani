---
name: hafiza-ve-profil
description: Kişilerin kalıcı zevklerini, platformlarını ve izledikleri filmleri hafızaya (SQLite) yazma. Kullanıcı "Mehmet korku sevmez", "Zeynep'in Netflix'i var", "Can'ı tanımıyorsun...", "Inception'ı izledik / beğendim" gibi bir şey söylediğinde kullan.
---

# Hafıza ve profil

## Kalıcı mı, bu akşama özel mi?
| Kullanıcı ne dedi | Nereye |
|---|---|
| "Mehmet korku **sevmez**", "Ayşe komedi **sever**" | `uye_profili_guncelle` (kalıcı) |
| "Zeynep'in **Netflix'i var**" | `uye_profili_guncelle` → platformlar |
| "**Bu akşam** korku olmasın", "**sadece** MUBI açık" | `oturum_kisitlarini_ayarla` (yalnızca bu oturum) |
| "Inception'ı **izledik**", "Arrival'ı **beğendim**" | `tercih_kaydet` |

## Profil güncelleme
- Önce `grup_profili_getir` ile mevcut profili oku. `uye_profili_guncelle` verilen listeleri **olduğu gibi
  yazar**, ekleme yapmaz. Bu yüzden mevcut türleri ve platformları yeni olanlarla birleştirip gönder.
- Türleri şu adlarla yaz: aksiyon, macera, animasyon, komedi, suç, belgesel, dram, aile, fantastik, tarih,
  korku, müzik, gizem, romantik, bilim kurgu, tv filmi, gerilim, savaş, vahşi batı. "Çizgi film" animasyon,
  "polisiye" suç ya da gizem olarak yazılır.
- Platform adları: Netflix, Amazon Prime Video, Disney Plus, HBO Max, MUBI, Apple TV Plus.

## İzleme kaydı
- Filmi `film_ara` ile bul, sonra her kişi için `tercih_kaydet` çağır.
- Durumlar: `izledi` (yorum yoksa), `begendi`, `begenmedi`. "Hepimiz izledik" diyorsa gruptaki herkes için kaydet.
- Kaydettikten sonra tek cümleyle onayla.
