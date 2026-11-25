# Sado — bozorga chiqish rejasi

## 1. Mahsulot nima
Ovozini yo'qotgan odam (laringektomiya, traxeostomiya, ovoz paylari falaji, insult) kameraga qarab
ovozsiz gapiradi — Sado labni o'qib, iborani **uning o'z ovozida**, kerakli tilda aytadi.
Internetsiz ishlaydi, ma'lumot qurilmadan chiqmaydi.

**Raqobatdagi ustunlik:** o'zbek/rus/ingliz tillari, shaxsiy ovoz banki, oflayn, arzon qurilma.
Yagona tijoriy o'xshash mahsulot SRAVI (Buyuk Britaniya) faqat ingliz tilida va faqat kasalxona orqali beriladi.

## 2. Bosqichlar
| Bosqich | Muddat | Natija | Kerak |
|---|---|---|---|
| A. Texnik isbot | 1–2 oy | 30 ibora, 10+ odamda o'lchangan aniqlik (maqsad ≥ 90% top-1) | 10–20 ko'ngilli, sinov hisoboti |
| B. Klinik pilot | 2–3 oy | 1 ta onkologiya/reanimatsiya bo'limida 5–10 bemor | Shifoxona bilan memorandum, etika qo'mitasi ruxsati, nutq terapevti |
| C. v1 neyron model | 3–6 oy | Bazadagi og'iz tasvirlarida Auto-AVSR moslashtirish, 300+ ibora | GPU (Colab/ijara), 30–50 odam ma'lumoti |
| D. Qurilma | parallel | Kamera + dinamik + sensorli ekran, 3D korpus | Jetson Orin Nano yoki Raspberry Pi 5 |
| E. Ro'yxatdan o'tkazish | 6–12 oy | Tibbiy buyum sifatida ro'yxat (yoki "aloqa yordamchisi") | Sog'liqni saqlash vazirligi, sertifikatlash markazi |

## 3. Huquqiy tayyorgarlik (siz — huquqshunos — kuchli tomoningiz)
- Ishtirokchi va bemor uchun **yozma rozilik varaqasi** (yuz/lab — biometrik ma'lumot).
- "Shaxsga doir ma'lumotlar to'g'risida"gi qonun: ma'lumot qurilmada, shifrlangan, ruxsatsiz chiqmaydi — bu arxitektura talabga mos.
- **Ovoz klonlash** — faqat egasining yozma roziligi bilan.
- **Litsenziyalar**: MediaPipe — Apache 2.0 (tijoratga ruxsat). Qwen3.5 — Apache 2.0. Auto-AVSR og'irliklari va ba'zi TTS modellari notijorat bo'lishi mumkin — sotishdan oldin almashtirish yoki ruxsat olish.
- Dasturiy ta'minotni **IMA (Intellektual mulk agentligi)** da ro'yxatdan o'tkazish; brend "Sado"ni tovar belgisi sifatida.

## 4. Biznes model
1. **Shifoxonalar (B2B)** — asosiy mijoz: bo'lim/karavot soniga qarab yillik litsenziya + qurilma.
2. **Bemorlar (B2C)** — bepul asosiy versiya (30 ibora), pullik: ovoz banki tayyorlash xizmati, 300+ ibora, qurilma ijarasi.
3. **Davlat va grantlar** — IT Park, Innovatsion rivojlanish agentligi, nogironligi bor shaxslarni qo'llab-quvvatlash dasturlari, xalqaro fondlar (WHO, USAID muqobillari, Yevropa inklyuziya grantlari).
4. **Kengayish** — qozoq, qirg'iz, tojik, turk tillari (Markaziy Osiyo bozori).

## 5. Raqamlarni yig'ish (pitch uchun)
- O'zbekistonda yiliga nechta laringektomiya / traxeostomiya — Respublika onkologiya markazidan so'rash.
- Reanimatsiyada gapira olmaydigan bemorlar soni (karavot × aylanma).
- Pilotdan: aniqlik %, javob vaqti (ms), bemor va shifokor qoniqishi (1–10).

## 6. Tanlov / investor demo (3 daqiqa)
1. Til tanlash → ishtirokchi ovozsiz "Menga suv bering" → ilova uning ovozida aytadi.
2. "Gapirish tili" o'zbekcha, "ovoz tili" ruscha → shifokor ruscha eshitadi.
3. Gap rejimi: 2–3 bo'lak → LLM to'g'ri gap tuzadi.
4. Ekranda aniqlik % va kechikish ms.
Pitch: **"Ovozini yo'qotgan odam kameraga qarab, o'z ovozida va o'z tilida yana gapiradi."**

## 7. Keyingi aniq qadamlar
- [ ] O'zingizda 1-bosqich (30 × 10) → aniqlikni o'lchash
- [ ] 10 ta ko'ngillida 1-bosqich → hisobot
- [ ] Rozilik varaqasi va maxfiylik siyosatini yozish
- [ ] Onkologiya markazi bilan uchrashuv
- [ ] IT Park / grant arizasi
