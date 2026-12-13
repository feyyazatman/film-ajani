---
name: izleme-listesi
description: Türkiye'de henüz hiçbir platformda olmayan bir filmi takibe alma. Kullanıcı belirli bir filmi izlemek istediğinde ama film bulunamadığında, "nerede izlenir", "hiçbir yerde yok galiba", "gelince haber ver" dediğinde kullan.
---

# İzleme listesi (uzun süreli görev)

1. Filmi `film_ara` ile bul. Birden çok sonuç varsa yılı ve özeti kullanıcıya göstererek doğru olanı seç.
   Emin değilsen sor.
2. `turkiyede_nerede_izlenir` çağır.
   - **Abonelikte varsa:** Platformu söyle. Grubun platformlarında değilse bunu belirt.
   - **Yalnızca kiralık veya satın alma varsa:** Bunu söyle, sonra takibe almayı teklif et.
   - **Hiçbir yerde yoksa:** `izleme_listesine_ekle` ile takibe al. `uyeler` alanına filmi isteyen kişileri yaz.
     Kullanıcı kimseyi söylemediyse son konuşulan grubu kullan.
3. Kullanıcıya kısaca anlat: "Takibe aldım. Uygulama her açılışta ve açık kaldıkça birkaç saatte bir
   kontrol ediyor, film bir platforma gelince haber vereceğim."

Kurallar:
- Platform bilgisini asla tahmin etme, yalnızca aracın cevabını kullan.
- Film zaten abonelikle izlenebiliyorsa listeye ekleme. Araç da bunu reddeder.
