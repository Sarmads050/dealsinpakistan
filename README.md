# Sasta: Pakistan ki sales ek jagah

- `collector/stores.json`: stores ki list. Naya Shopify store: `["Naam","domain","Category"]` ek line add karein.
- `python3 collector/collect.py`: sab stores se discounts jama karta hai (koi install nahi chahiye).
- `python3 -m http.server -d site 8000`: website local dekhein.
- `site/data/banks.json`: bank offers, haath se update hote hain.
- `.github/workflows/update.yml`: har 6 ghante khud chalta hai aur GitHub Pages par site daalta hai (Settings > Pages > Source: GitHub Actions).

Hudood: jo store apni public product list band rakhta hai us ka data nahi aata; site par uska naam aur wajah dikhti hai. Daraz se har category ke pehle 5 safhe aate hain (`daraz_pages`), poora Daraz nahi.

95% ya us se zyada "discount" ko qeemat ki ghalti samajh kar nikaal diya jata hai. Shopify ek store ke 25,000 products se aage nahi deta.
GitHub public repo mein 60 din koi tabdeeli na ho to schedule khud band kar deta hai; Actions tab se dobara on karein.
