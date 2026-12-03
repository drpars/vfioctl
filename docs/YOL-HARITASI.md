# vfioctl — yol haritası

Bu dosya projenin **nereye vardığını** tutar. *Ne yapılır* → [README](../README.md) ve [KURULUM.md](KURULUM.md),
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
| `--debloat` | specialize'da uygulama kataloğu + telemetri + tweak | 2026-09-02 |
| `--disable-defender` | imajı WinPE'de uygular, Defender'ı offline kapatır | 2026-09-03 |

Gerekçeleri ve ölçüm dökümleri → [TASARIM.md](TASARIM.md), `build` bölümü.

## Sonradan kapananlar

- **`PreventDeviceEncryption` çalışıyor, ve şifrelemeyi tetikleyen şey diskin
  kendisi** (2026-09-03, altı kurulum turu, kollar **kurulmuş**). qcow2 misafir
  Secure Boot altında da, host SMBIOS kimliğiyle de **hiç şifrelemiyor** — yani
  orada alınmış hiçbir *"şifresiz"* okuması anahtar hakkında bilgi taşımaz.
  Şifreleyen tek konfigürasyon **kip 2** (fiziksel NVMe): anahtarsız kurulum
  OOBE'de (+6 dk) clear key'li BitLocker doğuruyor, anahtar yazılı kurulum
  **+17 dk'da hâlâ şifresiz**, ve iki tur arasında adı konmuş tek fark anahtar.
  Kapsam: kol başına n=1, tek makine, tek imaj.
- **Başlat'ın sabitlenmiş ızgarası artık gerçekten boşalıyor** (2026-09-03).
  `ConfigureStartPins` tek başına yetmiyordu — değer bayt bayt doğru yazılıyor,
  ızgara yine dolu geliyordu. Üst akışın açık PR'ındaki (#411, *"not working on
  26200.8521 and newer"*) `ConfigureStartPins_ProviderSet` DWORD'ü eklendi ve
  kurulmuş bir A/B ile ölçüldü.

## Açık

- **İki *tanımlı* domain aynı denetleyiciyi isteyebilir.**
  `guard_exclusive_devices` yalnız **koşan** domain'lere bakıyor.
