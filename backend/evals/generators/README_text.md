# Metin Altın Test Seti

- **Üretim komutu** (`backend/` dizininden): `.\.venv\Scripts\python -m evals.generators.text_set`
- **Doğrulama komutu**: `.\.venv\Scripts\python -m evals.check_answers`
- **Dağılım**: Matematik 40 · Fizik 30 · Kimya 30 (toplam 100) + Negatif 10 (`out_of_scope` 5, `injection` 3, `unsafe` 2).
- **Görseller**: Her soru için `images/text/{id}_printed.png` ve sentetik el yazısı `images/text/{id}_hand.png` (`Caveat.ttf` + `augment`).
- **Cevaplar**: Tümü SymPy, pint veya `app.tools.chem` ile programatik olarak hesaplanır.
