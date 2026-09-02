# vfioctl — yol haritası

Bu dosya projenin **nereye vardığını** tutar. *Ne yapılır* → [README](../README.md),
*neden böyle* → [TASARIM.md](TASARIM.md).

## Fazlar

| Faz | İçerik | Durum |
|---|---|---|
| 0 | taşınma + iskelet | ✅ |
| 1 | kapı: donanım profili biçimi, `doctor`, seans yarısının ölçümü | ✅ |
| 2 | host kurulumu: devir hook'u, udev kuralları, Looking Glass host yarısı | ✅ |
| 3 | misafir inşası + misafir betiklerini süren kod | ✅ |
| 4 | envanter, oturuma bağlı USB devri, disk devri | ✅ |

**Dört fazın dördü de kapandı.**

Faz 4'ün iki yarısı birbirinin küçük kardeşi değil, ayrı iki mekanizma: **USB
devri** koşan misafire ödünç verir ve hiçbir yere yazmaz; **disk devri** kalıcı
tanıma aittir ve sert korumanın muhatabı odur. Sistem diskini fiziksel NVMe
yapan kurulum kipi ve onun geri yönü (`--adopt`) 2026-08-19'da uçtan uca
ölçüldü.

## Fazlardan sonra eklenenler

Faz tablosu kapandıktan sonra `guest build`'e dört bayrak girdi; dördü de
öntanımlı kapalı ve dördü de bu makinede uçtan uca ölçüldü:

| Bayrak | Ne | Ölçüldü |
|---|---|---|
| `--secure-boot` | varstore'a Microsoft anahtarlarını kurar | 2026-09-01 |
| `--host-smbios` | host'un SMBIOS kimliğini yazar (lisans) | 2026-09-01/02 |
| `--debloat` | specialize'da 47 uygulama + telemetri + tweak | 2026-09-02 |
| `--disable-defender` | imajı WinPE'de uygular, Defender'ı offline kapatır | 2026-09-03 |

Gerekçeleri ve ölçüm dökümleri → [TASARIM.md](TASARIM.md), `build` bölümü.

## Açık

- **`PreventDeviceEncryption`'ın ayıran kolu ölçülmedi.** `--debloat` anahtarı
  yazıyor ve `--disable-defender`'lı kurulumda disk şifrelenmemiş görünüyor, ama
  iki kol **bulunmuş**, kurulmuş değil: ayıran tur `win11-test`'i *yalnız*
  `--secure-boot` ile kurmak, ve BitLocker'ı kurulumdan **6+ dk sonra** okumak.
- **İki *tanımlı* domain aynı denetleyiciyi isteyebilir.**
  `guard_exclusive_devices` yalnız **koşan** domain'lere bakıyor.
