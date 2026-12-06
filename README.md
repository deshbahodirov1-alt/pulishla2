# Telegram bot + Mini App (omad g’ildiragi)

Python (aiogram 3 + FastAPI) · PostgreSQL · HTML/CSS/JS mini app. Bot va mini app **bitta servis** sifatida ishlaydi.

## Oqim
1. `/start` → salomlashuv → telefon raqamini so’raydi (faqat o’z raqami qabul qilinadi)
2. Admin qo’shgan **majburiy kanallar**ga obunani tekshiradi
3. Obuna bo’lsa → bot mini ilovaga tugma yuboradi
4. Mini app: tepada navbar (ism, balans), o’rtada g’ildirak (kuniga 1 marta), pastda footer (G’ildirak / Vazifalar / Do’stlar)
5. Kunlik vazifalar: reklama ko’rish, do’st taklif qilish, kanalga obuna bo’lish
6. **Hamyon** bo’limi: balans so’mda, minimal yechish **25 000 so’m** (`MIN_WITHDRAW`), kartaga yechish so’rovi

## Admin buyruqlari
`/admin` — panel:
- majburiy kanal / vazifa kanali (so’m mukofot bilan) qo’shish, kanallar ro’yxati va o’chirish
- **📺 Reklama qo’shish**: sarlavha, matn, **rasm yoki video** (mp4, 20 MB gacha), havola, mukofot (so’m) va ko’rsatish vaqti. **📺 Reklamalar** — ro’yxat va o’chirish
- **💸 Yechish so’rovlari**: yangi so’rov adminlarga avtomatik keladi, **✅ To’landi** yoki **❌ Rad etish** tugmalari bilan. Rad etilsa pul foydalanuvchi balansiga qaytadi
- statistika, hammaga xabar yuborish
Bot kanalda **admin** bo’lishi shart, aks holda obunani tekshira olmaydi.

## Railway’ga joylash
1. Kodni GitHub’ga yuklang (yoki Railway CLI bilan `railway up`).
2. Railway’da **New Project → Deploy from GitHub repo**.
3. Loyihaga **+ New → Database → PostgreSQL** qo’shing. Bot servisida Variables bo’limida `DATABASE_URL` ni
   `${{Postgres.DATABASE_URL}}` deb ulang.
4. Variables: `BOT_TOKEN`, `ADMIN_IDS` (va `.env.example` dagi boshqalar).
5. Servis → **Settings → Networking → Generate Domain**. Domen paydo bo’lgach `RAILWAY_PUBLIC_DOMAIN` avtomatik ishlaydi
   (yoki `WEBAPP_URL=https://sizning-domen.up.railway.app` deb yozing). Keyin servisni Redeploy qiling.
6. Botga `/start` yuboring.

## Lokal ishga tushirish
```bash
pip install -r requirements.txt
cp .env.example .env     # to’ldiring
python main.py
```
Mini app faqat **https** manzilda ochiladi (Telegram talabi). Lokal test uchun ngrok/cloudflared ishlating va `WEBAPP_URL` ga yozing.

## Reklama
Avval admin qo’shgan reklamalar ko’rsatiladi (har foydalanuvchi har reklamani kuniga 1 marta ko’radi). Admin reklamasi qolmasa va
`ADSGRAM_BLOCK_ID` berilgan bo’lsa, Adsgram reklamasi ishlaydi ([adsgram.ai](https://adsgram.ai)). Ikkalasi ham bo’lmasa, "Reklama yo’q" ko’rsatiladi.
Server minimal vaqtni va kunlik limitni (`AD_DAILY_LIMIT`) tekshiradi.

## Pul yechish
Foydalanuvchi Hamyon bo’limida summa va karta raqamini (16 raqam) kiritadi. Summa balansdan darhol ushlab qolinadi, adminlarga so’rov keladi.
Bir vaqtda faqat bitta kutilayotgan so’rov bo’lishi mumkin. To’lovni **admin kartaga o’zi o’tkazadi**, so’ng botda **✅ To’landi** ni bosadi.

## Sozlamalar
G’ildirak sovrinlari/ehtimollari (`WHEEL_PRIZES`, `WHEEL_WEIGHTS`, so’mda), taklif bonusi, reklama mukofoti va limiti, minimal yechish — hammasi env orqali.
Kun yangilanishi `TIMEZONE` (standart: Asia/Tashkent) bo’yicha yarim tunda.

## Tuzilma
```
main.py            bot + web server ishga tushiruvchi
config.py          env sozlamalari
database.py        PostgreSQL jadvallari va so’rovlar
services.py        kanal obunasini tekshirish
bot/               aiogram handlerlari (user, admin)
web/               FastAPI: initData tekshiruvi va API
webapp/            mini app (index.html, style.css, app.js)
```
