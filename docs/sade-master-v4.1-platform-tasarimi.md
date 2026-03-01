# SADE MASTER PROMPT V4.1 — Dernek Yönetim Platformu Tasarım Dokümanı

## 17.1 Ürün kapsam dokümanı (ekran ekran)

### 1) Üye Portalı
- **Giriş ve Güvenlik**: MFA, cihaz doğrulama, KVKK aydınlatma ve açık rıza yönetimi.
- **Profilim**: Kişisel bilgiler (member_pii), iletişim tercihleri, KVKK izin geçmişi.
- **Üyelik Durumu**: Aktif/Pasif durumu, aidat özeti, hareket geçmişi.
- **Evrak Merkezi**: Yeni evrak oluşturma (zorunlu metadata: konu/tür/tarih/açıklama/ek), durum takibi, sürüm geçmişi.
- **Mesaj Merkezi**: Şubeye mesaj gönderme, ek ekleme, vaka (case) ilişkilendirme.
- **Bildirim Merkezi**: Uygulama içi, e-posta, SMS, push kayıtları ve tercih yönetimi.
- **Talep/Onay Ekranı**: “Evrakı GM’ye taşıma” için açık onay verme/geri çekme.

### 2) Şube Paneli
- **Dashboard**: Şube aktif/pasif/toplam üye, SLA ihlalleri, açık vakalar.
- **Üye Yönetimi**: Keyset pagination ile liste, şube içi arama, durum güncelleme (silme yok, düzeltme kaydı var).
- **Evrak Gelen Kutusu**: Yaşam döngüsü durumları (Taslak → Arşiv), SLA sayaçları, atama.
- **Mesaj Kutusu**: Üye-şube yazışma yönetimi, vaka bağlama, DLP uyarıları.
- **GM İzin Yönetimi**: branch_grants oluşturma/iptal, kapsam/süre/gerekçe takibi.
- **Vaka İzinleri**: case_permissions ile dosya bazlı GM erişimi.
- **Karar Defteri**: Numaralı kararlar, ekli/imzalı kayıt, değişmez sürüm geçmişi.
- **Finans**: Aidat, tahsilat, mutabakat, bağış/harcama karar bağı.

### 3) Genel Merkez (GM) Paneli
- **Özet Dashboard**: Şube bazında aktif/pasif/toplam sayılar (isim yok), global toplamlar.
- **İzinli Dosya İnceleme**: Sadece case_permissions kapsamındaki dosyalar.
- **Denetim ve Risk**: Çok grant/iptal/iade/statü değişikliği/export denemesi alarm ekranı.
- **Duyuru Yönetimi**: Tüm üyelere yayın; alıcı listesi görüntülenmez, yalnız istatistik gösterilir.
- **Raporlama**: Aggregate-only raporlar, trendler, SLA ve işlem hacimleri.

### 4) Denetçi Ekranları
- Salt okunur denetim paneli.
- Log zinciri doğrulama (hash chain/WORM referansı).
- Veri erişim kayıtları: kim, ne zaman, hangi kapsamla.

---

## 17.2 Yetki matrisi (rol, ekran, işlem, veri alanı)

### Rol grupları
- **GM**: GM_ADMIN, GM_AUDITOR, GM_FINANCE, GM_SUPPORT, GM_READONLY
- **Şube**: BRANCH_ADMIN, BRANCH_SECRETARY, BRANCH_TREASURER, BRANCH_AUDITOR, BRANCH_DISCIPLINE, BRANCH_SUPPORT
- **Üye**: MEMBER

### Temel matris kuralları
1. GM rollerinin **varsayılanı**: member_pii erişimi **yok**.
2. Şube rolleri: yalnız kendi `branch_id` kapsamındaki kayıtlar.
3. Üye: yalnız kendi kayıtları ve kendi açtığı case/message.
4. İstisna erişimler yalnız `branch_grants` + `case_permissions` ile.

### Örnek yetki matrisi (özet)
| Rol | Ekran | İşlem | Veri seviyesi | Not |
|---|---|---|---|---|
| GM_ADMIN | GM Dashboard | Oku | Aggregate only | İsim/PII yok |
| GM_SUPPORT | Case İnceleme | Oku | Case scoped | case_permissions zorunlu |
| GM_FINANCE | Finans Rapor | Oku | Aggregate/şube özet | Kişi detayı yok |
| BRANCH_ADMIN | Üye Yönetimi | Oku/Yaz | member_core + izinli pii | Kendi şubesi |
| BRANCH_SECRETARY | Evrak | Oku/Yaz | case/documents | Kendi şubesi |
| BRANCH_AUDITOR | Denetim | Oku | Şube içi log/rapor | Yazma yok |
| MEMBER | Evrak/Mesaj | Oluştur/Oku | Kendi case/message | Kendi verisi |

---

## 17.3 RLS ve izin politikaları (veritabanı policy metinleri)

> PostgreSQL 18, zorunlu RLS. Uygulama oturumunda `app.user_id`, `app.role`, `app.branch_id` set edilir.

```sql
-- Örnek: member_core
ALTER TABLE member_core ENABLE ROW LEVEL SECURITY;

CREATE POLICY member_core_branch_isolation
ON member_core
FOR SELECT
USING (
  current_setting('app.role') LIKE 'BRANCH_%'
  AND branch_id = current_setting('app.branch_id')::bigint
)
WITH CHECK (
  current_setting('app.role') LIKE 'BRANCH_%'
  AND branch_id = current_setting('app.branch_id')::bigint
);

-- GM aggregate only: doğrudan tabloya SELECT verilmez; yalnız view izinlenir.
REVOKE SELECT ON member_core FROM gm_roles;

-- Örnek: member_pii
ALTER TABLE member_pii ENABLE ROW LEVEL SECURITY;

CREATE POLICY member_pii_branch_only
ON member_pii
FOR SELECT
USING (
  EXISTS (
    SELECT 1 FROM member_core mc
    WHERE mc.member_id = member_pii.member_id
      AND mc.branch_id = current_setting('app.branch_id')::bigint
      AND current_setting('app.role') LIKE 'BRANCH_%'
  )
);

-- GM için case_scoped erişim
CREATE VIEW gm_case_scoped_member AS
SELECT mp.member_id, mp.first_name, mp.last_name, mp.phone_masked
FROM member_pii mp
JOIN cases c ON c.member_id = mp.member_id
JOIN case_permissions cp ON cp.case_id = c.case_id
WHERE cp.grantee_role = current_setting('app.role')
  AND cp.case_id = current_setting('app.case_id')::bigint
  AND cp.is_active = true
  AND now() < cp.expires_at;
```

### Aggregate-only view örnekleri
```sql
CREATE VIEW v_branch_member_counts AS
SELECT branch_id, active_count, passive_count, total_count, updated_at
FROM branch_member_counts;

CREATE VIEW v_global_member_counts AS
SELECT active_total, passive_total, grand_total, updated_at
FROM global_member_counts;
```

---

## 17.4 İş akışları (üye evrak ve mesaj akışı dahil)

### A) Üye Evrak Akışı
1. Üye evrak oluşturur (metadata zorunlu + dosya yükleme).
2. Dosya nesne depolamaya alınır, virüs tarama + MIME doğrulama yapılır.
3. Evrak `Taslak` → `Alındı` olur, kayıt defteri numarası üretilir.
4. Şube inceleme yapar: `İncelemede` / `Eksik Bilgi` / `Şubede Çözüldü`.
5. GM’ye taşıma gerekirse `GM’ye Taşıma Talebi` başlatılır.
6. Üye onayı toplanır (`Üye Onayı Bekleniyor`).
7. Onay gelirse `case_permissions` açılır ve `GM’ye Aktarıldı`.
8. GM inceleme, cevap taslağı, imza onayı, gönderim (`Gönderildi` → `Kapandı`).

### B) Mesaj Akışı
1. Üye mesaj başlatır, gerekirse case ile ilişkilendirir.
2. Şube yanıtlar; ek dosyalar DLP + AV taramasından geçer.
3. Kritik mesajlarda otomatik audit event üretilir.
4. SLA gecikmesinde alarm üretimi.

### C) GM Erişim İzin Akışı
1. GM erişim talebi girer (gerekçe zorunlu).
2. Şube `branch_grants` ile scope/süre verir ya da reddeder.
3. Süre dolunca erişim otomatik kapanır.
4. Tüm adımlar immutability log’a yazılır.

---

## 17.5 Veri modeli (ERD, tablolar, alanlar, indeks, partition)

### Ana tablolar
- `branches(branch_id, name, status, created_at)`
- `users(user_id, role, branch_id, mfa_enabled, status, created_at)`
- `member_core(member_id, branch_id, status, membership_no, join_date, role_flags, created_at)`
- `member_pii(member_id, first_name, last_name, tc_no_enc, phone_enc, email_enc, address_enc, birth_date, masked_fields)`
- `branch_grants(grant_id, branch_id, grantee_role, scope, reason, approved_by, approved_at, expires_at, is_revoked, revoked_at)`
- `cases(case_id, branch_id, member_id, case_type, status, sla_due_at, created_at)`
- `case_permissions(case_id, grantee_role, permission_scope, approved_by_branch, approved_by_member, approved_at, expires_at, is_active)`
- `documents(document_id, case_id, branch_id, version_no, object_key, hash_sha256, scan_status, metadata_json, created_at)`
- `messages(message_id, case_id, sender_user_id, sender_member_id, body_enc, object_key, dlp_status, created_at)`
- `member_status_history(history_id, member_id, old_status, new_status, reason, changed_by, changed_at)`
- `branch_member_counts(branch_id, active_count, passive_count, total_count, updated_at)`
- `global_member_counts(active_total, passive_total, grand_total, updated_at)`
- `audit_log(event_id, actor_id, action, resource_type, resource_id, reason, ip, user_agent, event_hash, prev_hash, created_at)`

### İndeks stratejisi
- `member_core(branch_id, status, member_id DESC)` (keyset listeleme)
- `member_core(branch_id, membership_no)` unique
- `cases(branch_id, status, created_at DESC)`
- `documents(case_id, version_no DESC)`
- `messages(case_id, created_at DESC)`
- `audit_log(created_at DESC)` + `audit_log(resource_type, resource_id)`

### Partition planı
- `audit_log`: aylık range partition (`created_at`).
- `messages`: 3 aylık range partition.
- `documents`: hash partition (`branch_id`) + soğuk arşiv lifecycle.

---

## 17.6 API tasarımı (endpoint, yetki, audit event)

### Kimlik ve Oturum
- `POST /auth/login` (MFA zorunlu)
- `POST /auth/mfa/verify`
- `POST /auth/logout`

### GM Aggregate
- `GET /gm/branches/member-counts` → Aggregate only
- `GET /gm/member-counts/global`

### Şube Üye Yönetimi
- `GET /branch/members?after=<cursor>&limit=50` (keyset)
- `GET /branch/members/{memberId}`
- `PATCH /branch/members/{memberId}/status` (history kaydı üretir)

### İzin ve Vaka
- `POST /branch/grants`
- `PATCH /branch/grants/{grantId}/revoke`
- `POST /cases`
- `POST /cases/{caseId}/permissions`
- `GET /gm/cases/{caseId}` (case_permissions yoksa 403/masked)

### Evrak/Mesaj
- `POST /cases/{caseId}/documents` (AV + content validate async job)
- `GET /cases/{caseId}/documents`
- `POST /cases/{caseId}/messages`
- `GET /cases/{caseId}/messages`

### Audit event zorunluları
- Login/logout, başarısız erişim denemesi, grant/revoke, case permission, member status change, document view/download, export denemeleri.

---

## 17.7 UI bilgi mimarisi (menü ağacı)

### Üye Portalı
- Ana Sayfa
- Profilim
- Üyelik Durumu
- Evrak Merkezi
- Mesaj Merkezi
- Bildirim Tercihleri
- KVKK ve Açık Rıza

### Şube Paneli
- Dashboard
- Üye Yönetimi
- Evrak Kutusu
- Mesaj Merkezi
- GM İzinleri
- Karar Defteri
- Finans
- Duyurular
- Raporlar
- Denetim İzleri

### GM Paneli
- Dashboard (Özet)
- Şube Bazlı Sayımlar
- İzinli Vakalar
- Finans Özet
- Duyuru Merkezi
- Risk ve Alarm
- Denetim Paneli

---

## 17.8 Performans ve ölçek planı (metrik, eşik)

### Hedefler
- 1M+ üye, 500+ şube.
- P95 API yanıt süresi:
  - Listeleme (keyset): < 300ms
  - Detay görüntüleme: < 250ms
  - Aggregate rapor: < 500ms

### Altyapı
- PostgreSQL primary + read replica.
- Redis cache: aggregate sayaçlar, kısa ömürlü sorgu cache.
- Queue (RabbitMQ/Kafka/SQS): AV tarama, PDF üretim, toplu bildirim.
- Object storage: belge/ek dosya.

### Alarm eşikleri
- DB CPU > %75 (5 dk)
- Replica lag > 10 sn
- Queue depth > 10.000
- SLA aşımı oranı > %5 (günlük)
- 403 erişim ihlali denemelerinde ani artış

---

## 17.9 Güvenlik ve test planı

### Güvenlik kontrolleri
- MFA zorunlu (GM + Şube kritik roller).
- Rate limiting (IP, kullanıcı, endpoint bazlı).
- IP kısıt opsiyonu (GM erişimi).
- OWASP ASVS 5.0.0 check-list doğrulaması.
- PII alanlarında encryption-at-rest + uygulama katmanında field-level şifreleme.
- WORM/imzalı log zinciri.

### Test katmanları
- **Birim test**: Yetki karar fonksiyonları, maskeleme fonksiyonları, sayaç güncelleme mantığı.
- **Entegrasyon test**: RLS policy doğrulama, grant/case_permission işleyişi.
- **E2E test**: Üye evrak süreci, GM’ye taşıma + onay akışı, SLA alarmı.
- **Yük test**: 1M üye datası ile keyset sorgu benchmark.
- **Uyum test**: KVKK erişim kaydı, saklama-imha akışı, denetçi salt-okunur garanti.

---

## 17.10 Yayın ve işletim planı

### Yayın stratejisi
- Blue/Green veya Canary rollout.
- Şube bazlı kademeli aktivasyon (pilot 10 şube → 100 şube → tüm şubeler).
- Özellik bayrakları: GM case-scoped erişim, KEP entegrasyonu, e-imza.

### Yedekleme ve felaket kurtarma
- PostgreSQL PITR + günlük tam yedek.
- Object storage versioning + cross-region replika.
- Hedefler: RPO ≤ 15 dk, RTO ≤ 60 dk.

### İzleme ve olay müdahale
- Merkezi log + SIEM entegrasyonu.
- Metrik: API latency, error rate, auth failure, permission deny trend.
- Olay sınıflandırma (Sev1-4), runbook, 7/24 çağrı planı.

### Operasyonel kontroller
- Silme yok: yalnız düzeltme kaydı.
- Veri saklama/imha işleri zamanlanmış ve denetlenebilir.
- Düzenli iç denetim raporu: grant kullanımı, PII erişimi, finans belge bağlılığı.

---

## Mimari seçenek kararı (Modüler Monolith vs Mikroservis)

### Seçenek A: Modüler Monolith (önerilen başlangıç)
- Artı: Düşük operasyon yükü, tutarlı transaction sınırları, daha hızlı ilk teslim.
- Eksi: Aşırı büyümede bağımsız ölçekleme sınırlı.

### Seçenek B: Mikroservis
- Artı: Servis bazlı bağımsız ölçekleme (mesaj, doküman, bildirim).
- Eksi: Dağıtık transaction karmaşıklığı, gözlemlenebilirlik maliyeti, ekip olgunluğu gereksinimi.

### Karar
- **Faz 1-2:** Modüler monolith + güçlü domain sınırları.
- **Faz 3+:** En yoğun modülleri (bildirim, doküman işleme, raporlama) servisleştirme.

## Karar gerektiren belirsizlikler ve riskler

1. **Kimlik sağlayıcı seçimi (SSO/e-Devlet/MFA sağlayıcısı)**
   - Seçenekler: Kurum içi IdP, bulut IdP, hibrit.
   - Risk: Yanlış seçim yüksek kilitlenme (vendor lock-in) ve MFA kesintisi doğurur.

2. **Kuyruk altyapısı (Kafka/RabbitMQ/SQS)**
   - Seçenekler: Yüksek throughput (Kafka) vs düşük operasyon karmaşıklığı (SQS).
   - Risk: Yanlış eşleşme, mesaj gecikmesi ve SLA ihlallerini artırır.

3. **Arama altyapısı (Postgres trigram vs OpenSearch)**
   - Seçenekler: Şube içi sınırlı arama için Postgres; ileri arama için ayrı indeks.
   - Risk: Ayrı indeks kullanımında yetki filtrelerinin eksik uygulanması veri sızıntısına yol açar.

4. **E-imza ve KEP entegrasyon sağlayıcıları**
   - Seçenekler: Yerel sağlayıcı A/B, çoklu sağlayıcı fallback.
   - Risk: Yasal geçerlilik ve süreklilik kriterleri sözleşmesel olarak garanti edilmezse operasyon kesilir.
