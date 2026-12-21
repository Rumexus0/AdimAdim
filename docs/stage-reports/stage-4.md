# Aşama 4 Raporu — Doğrulama Katmanı, Çözüm Modları, Sayısal Görsel Araçlar

## Yapılanlar
- `app/tools/units.py` (`pint` boyut/dönüşüm) ve `app/tools/numfmt.py` (anlamlı basamak, TR ondalık virgül).
- `app/verify/sympy_checks.py`: Alt süreç (subprocess) zaman aşımı korumalı denklem, sistem, değerlendirme, eşdeğerlik, türev, integral (türev geri-kontrolü), limit, olasılık kontrolleri.
- `app/tools/chem.py` & `app/verify/chem_checks.py`: Hidrat/parantez/yük destekli formül ayrıştırıcı, SymPy nullspace ile denkleştirme, atom ve yük korunumu, RDKit SMILES/formül/MW doğrulama, sınırlayıcı reaktif, kuvvetli/zayıf asit pH.
- `app/tools/circuit_mna.py` & `app/verify/circuit_checks.py`: NumPy DC Modified Nodal Analysis (R, V, I, C, L) + KCL/KVL artık doğrulama.
- `app/verify/force_checks.py` & `magnitude.py`: Kuvvet dengesi, yön tutarlılığı, büyüklük mertebesi kontrolleri.
- `app/verify/orchestrator.py`: `Verification.status` atayan **tek yetkili** modül. Anti-tautology koruması, LLM'in yazdığı `verified` beyanının yok sayılması, okunamayan/tanımsız görsel kısıtları, `failed` durumunda 1 onarım denemesi.
- Öğretici mod (ipucu + adım adım açma + kilitli nihai cevap) ve değişkenli çözüm (`variable_cases`).

## Test Sonuçları
- `test_constants_units_and_numfmt`, `test_sympy_checks_and_timeout`, `test_chemistry_rdkit_circuit_and_forces`, `test_verification_status_truth_table` (7 senaryo) dahil tüm doğrulama testleri geçti.

## Açık Kalanlar
- Ngspice entegrasyonu opsiyonel olduğundan ilk sürüme alınmadı.
