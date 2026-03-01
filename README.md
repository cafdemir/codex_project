# Dernek Yönetim Platformu (SADE V4.1 Kod İskeleti)

Bu repo, SADE Master Prompt V4.1 için **kural odaklı** bir backend çekirdeği içerir.

## İçerik

- `docs/sade-master-v4.1-platform-tasarimi.md` → kapsamlı ürün/mimari dokümanı
- `src/dernek_platform/models.py` → roller, veri modelleri
- `src/dernek_platform/service.py` → yetki kuralları, PII duvarı, keyset pagination, immutable audit log
- `tests/test_platform_service.py` → temel kural testleri

## Öne çıkan kurallar (kodlanmış)

- GM varsayılan olarak üye PII detayını göremez; yalnız maskeli görür.
- GM detay görmesi için `case_permissions` + şube ve üye onayı gerekir.
- Şube listeleri keyset pagination mantığı ile alınır (`after_member_id`).
- Üye sayımları şube ve global aggregate olarak üretilir.
- Evrak yüklemede metadata zorunludur, tehlikeli dosya türleri reddedilir.
- Kritik işlemler hash-zincirli audit log ile immutable iz bırakır.

## Test çalıştırma

```bash
PYTHONPATH=src python -m pytest -q
```

> Not: Bu sürüm in-memory servis iskeletidir; kalıcı veritabanı/API katmanı için dokümandaki PostgreSQL RLS ve endpoint tasarımı uygulanmalıdır.
