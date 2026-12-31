# Sasta: Pakistan ki sales ek jagah

- `collector/stores.json`: stores ki list. Naya Shopify store: `["Naam","domain","Category"]` ek line add karein.
- `python3 collector/collect.py`: sab stores se discounts jama karta hai (koi install nahi chahiye).
- `python3 -m http.server -d site 8000`: website local dekhein.
- `site/data/banks.json`: bank offers, haath se update hote hain. `cards` mein brand ki card offers hain; `end` tareekh guzarne par website offer khud chhupa deti hai.
- `./update.sh`: data jama karta hai, `data` branch par rakhta hai aur website update karta hai. Jo store mana kare (HTTP 403 ya bot check) use chhor deta hai; us ke purane deals 3 din tak rehte hain.
- `.github/workflows/update.yml`: har aadhe ghante `due.py` se poochta hai. Prices 5.5 ghante purani hon to `update.sh` chalata hai; stores mana karein to 2 ghante baad dobara koshish hoti hai.
- `pack.py`: publish se pehle `deals.json` se halki `list.json` banata hai. Link aur tasveer 250 deals ke tukron mein hain, jo sirf zaroorat par load hote hain.

Hudood: jo store apni public product list band rakhta hai us ka data nahi aata; site par uska naam aur wajah dikhti hai. Daraz se har category ke pehle 5 safhe aate hain (`daraz_pages`), poora Daraz nahi.

`believable()`: Rs 6 ka bag jaisi namumkin qeematein aur 85% ya us se zyada "discount" ko qeemat ki ghalti samajh kar nikaal diya jata hai. Shopify ek store ke 25,000 products se aage nahi deta.
- `collector/classify.py` ka `CODES`: product code se male ya female pehchanta hai.
- Live search: `site/index.html` seedha Shopify Catalog se poochta hai, sirf jab koi search kare. Nateeje save nahi hote (Shopify ke rules). `site/agent-profile.json` is ki pehchan hai aur jsDelivr se di jati hai.
