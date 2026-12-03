# vfioctl

🇹🇷 Bir dizüstünün harici ekran kartını (dGPU) Windows misafirine devreden
VFIO passthrough kurulumunu **kuran, ölçen ve süren** CLI aracı.
🇬🇧 CLI tool that installs, checks and drives a VFIO passthrough setup which
hands a laptop's discrete GPU to a Windows guest.

Linux'ta çalışmaya devam edersiniz; oyun ya da ağır iş gerektiğinde
**Windows'u ekran kartının tam gücüyle** açarsınız: dizüstünün ekran kartı bir
Windows sanal makinesine verilir, görüntüsü de
[Looking Glass](https://looking-glass.io) ile Linux masaüstünde bir pencerede
durur. Linux masaüstü bu sırada dahili GPU'da çalışmaya devam eder; misafiri
kapattığınızda kart geri gelir.

vfioctl bu kurulumu elle yapılan onlarca adımdan **birkaç komuta** indirir:
makinenin uygun olup olmadığını ölçer, host tarafını kurar, Windows'u boş bir
diske gözetimsiz kurar ve kartı devreder.

Komut satırı yerine menü isterseniz
**[vfioctl-tui](https://github.com/drpars/vfioctl-tui)** var: aynı komutları
bir terminal arayüzünden koşturur ve her birini çalıştırmadan önce gösterir.

## Bende çalışır mı?

Kesin cevabı tek komut verir — hiçbir şey yazmaz, her makinede koşar:

```sh
vfioctl doctor
```

Kabaca şunlar gerekir: **iki ekran kartı** (dahili + harici, MUX'lu), IOMMU
grubunda tek başına duran bir harici kart ve Arch Linux. Bugün tanınan tek
makine **ASUS ROG Strix G513RM** (`profiles/`). Başka bir makinede `doctor`, o
makine için profil yazmaya değip değmeyeceğini söyler. Tek GPU'lu makineler
kapsam dışıdır. → [Kapsam](docs/TASARIM.md#kapsam--kapı-vaat-değil)

## Kurulum

```sh
git clone https://github.com/drpars/vfioctl && cd vfioctl && ./install-local.sh
```

Betik depoyu bir pakete derler, `pacman` ile kurar ve kurulan sürümü geri
okur; commit edilmemiş bir değişiklik varsa kurmaz. Sonunda `install --check`
host tarafını (`/etc`) karşılaştırır. İlk kurulumda orada fark çıkması
beklenir; sıradaki adım `vfioctl doctor`.

Güncellemek için aynı betik koşulur: `git pull && ./install-local.sh`. Araç
AUR'da olmadığı için `pacman -Syu` onu güncellemez.

Gerekenler: `libvirt`, `qemu`, `edk2-ovmf`, `swtpm`, `virtio-win`, `xorriso`,
Python 3.11+; Looking Glass için AUR'dan `looking-glass` +
`looking-glass-module-dkms`; Secure Boot için `virt-firmware`. Betik bunlardan
yalnız paketin kendi bağımlılıklarını (`python`, `libvirt`) kurar, onları da
`pacman`'a sorarak. **vfioctl paket kurmaz:** eksik olanı söyler ve kurulum
komutunu basar. Windows ISO'sunu siz sağlarsınız.

## Kısa yol: boş diskten çalışan misafire

G513RM'de ölçülen toplam süre **~15 dk**, çoğu gözetimsiz.
**[docs/KURULUM.md](docs/KURULUM.md)** her adımı aynı numarayla anlatır: ne
göreceğinizi, nerede durmanız gerektiğini.

| # | Ne | Komut |
|---|---|---|
| 1 | makine uygun mu | `vfioctl doctor` |
| 2 | host tarafını kur | `vfioctl install` |
| 3 | hangi disk, hangi cihaz | `vfioctl inventory` |
| 4 | diski sıfırla (isteğe bağlı) | rehberde, `nvme format` |
| 5 | Windows'u kur | `vfioctl guest --name win11-nvme build --system-nvme <adres> …` |
| 6 | kurulum ortamını çıkar | `vfioctl guest --name win11-nvme eject --all` |
| 7 | otomatik oturum aç | `vfioctl guest --name win11-nvme autologon …` |
| 8 | kartı misafire ver | `vfioctl guest --name win11-nvme passthrough` |
| 9 | devri koş, sürücüleri kur | `vfioctl guest --name win11-nvme setup --start` |
| 10 | ekranı aç | `looking-glass-client` |

6\. ve 8. adımdan önce misafiri siz kapatırsınız; yanlış durumda çağrılan komut
hiçbir şey yazmadan durur ve ne beklediğini söyler.

> **⚠ Üç şeye dikkat:**
> - **5. adım verdiğiniz diski siler.** Adresi 3. adımdan, model ve seri
>   numarasına bakarak alın. Komut diski model ve seriyle adlandırıp `EVET`
>   ister (`--confirm-wipe` bu soruyu atlar).
> - 5. adımın ilk saniyesinde bir **`sudo` onay penceresi** açılır; 60 sn içinde
>   cevaplanmazsa tur hiçbir şey yazmadan durur.
> - **9. adım düz bir konsoldan** (`Ctrl`+`Alt`+`F3`) koşulur, grafik
>   oturumundan değil.

## Günlük kullanım

```sh
vfioctl guest --name win11-nvme status                    # misafir ne durumda
vfioctl guest --name win11-nvme usb --attach 8087:0032    # USB aygıtı ödünç ver
vfioctl guest --name win11-nvme usb --detach 8087:0032    # geri al
vfioctl selftest --domain win11-nvme                 # devri 5 kez sına
```

Geri almak için: `guest passthrough --off` kartı çıkarır, `guest clean`
misafiri siler (diske dokunmaz), `vfioctl uninstall` host tarafını geri alır
→ [rehber](docs/KURULUM.md#geri-alma).

## Komutlar

| Komut | Ne yapar | Yazar mı |
|---|---|---|
| `doctor` | makineyi ölçer, kapıyı açar/kapatır | hayır |
| `profiles` | tanınan makineleri listeler | hayır |
| `inventory` | devredilebilir cihazlar + host'a bedeli | hayır |
| `install [--check]` | host tarafının dokuz parçası | `/etc` |
| `uninstall` | kurulanı geri alır | `/etc` |
| `selftest` | kartı N tur gerçekten devreder, her turu değerlendirir | hayır (günlük) |
| `guest images --win-iso <iso>` | ISO'daki Windows sürümlerini, yani `--image-name`'in alabileceği değerleri listeler (`build` disk silinmeden önce aynı listeyle denetler) | hayır |
| `guest build` | boş diskten kurulu Windows'a | domain + imaj |
| `guest build --debloat` | kurulumda uygulama kataloğu + telemetri + tweak'leri kırpar | misafir (specialize) |
| `guest build --disable-defender` | imajı WinPE'de kendisi uygular, Defender'ı offline kovanda kapatır | misafir (windowsPE) |
| `guest build --adopt` | kurulu bir diski sahiplenir | yalnız domain |
| `guest debloat` | son `--debloat` turunun raporunu geri okur | hayır |
| `guest setup` | misafir betiklerini sürer (NVIDIA/VDD/LG) | misafir |
| `guest passthrough` | kartı domain'e verir/alır | domain tanımı |
| `guest nvme` | NVMe denetleyicisi verir/alır | domain tanımı |
| `guest usb` | koşan misafire aygıt ödünç verir | hayır (canlı) |
| `guest secureboot` | varstore'a Secure Boot anahtarlarını kurar | NVRAM + domain kaydı |
| `guest smbios` | host'un SMBIOS kimliğini domain'e yazar / `--off` kaldırır | domain tanımı |
| `guest eject` | kurulum ortamını sürücüden çıkarır (`--drives` sürücüyü de söker) | domain tanımı |
| `guest autologon` | konsol oturumunu açar | misafir kaydı |
| `guest status` / `screenshot` | durum / ekran görüntüsü | hayır |
| `guest clean` | domain + çalışma dizini siler | siler (sistem diski fiziksel ise önce onay sorar) |

Her komutun kendi yardımı var: `vfioctl <komut> --help`,
`vfioctl guest <komut> --help`.

---

## Bilinen sorun: USB Bluetooth misafirde Kod 10

Bluetooth radyosu misafirde görünür ama başlamaz. Sebep libusb'de
([#1925](https://github.com/libusb/libusb/issues/1925)); düzeltmesi
[PR #1926](https://github.com/libusb/libusb/pull/1926) onaylandı, henüz
birleşmedi. Birleşene kadar yamalı libusb ya da domain tanımına tek satırlık bir
geçici çözüm gerekir. Fare alıcısı gibi diğer USB aygıtları etkilenmez.
→ [docs/bluetooth-code10.md](docs/bluetooth-code10.md)

## Belgeler

| Dosya | Ne için |
|---|---|
| [docs/KURULUM.md](docs/KURULUM.md) | kısa yolun adım adım ayrıntısı, ölçülmüş süreler, geri alma |
| [docs/TASARIM.md](docs/TASARIM.md) | *neden böyle*: elenen yollar, her kararın önlediği arıza — bir şeyi değiştirmeden önce |
| [docs/YOL-HARITASI.md](docs/YOL-HARITASI.md) | neyin ne zaman bittiği, açık kalanlar |
| [docs/JSON.md](docs/JSON.md) | `--json` çıktısının sözleşmesi |
| [docs/bluetooth-code10.md](docs/bluetooth-code10.md) | Kod 10 teşhisi |

## Katkı

Aracı klondan da koşabilirsiniz (`./vfioctl`), ama `install --check` kurulu
koda bakar; bir değişikliği kurup geri okumak için `./install-local.sh`
koşulur. Sızıntı taramasını bağlamak için yeni bir klonda bir kez:

```sh
git config core.hooksPath .githooks
```

Belgelerdeki komutların, adım numaralarının ve bağlantıların araçla uyumunu
`python3 -m unittest discover -s tests` sınar.

Kişisel hiçbir değer (parola, hesap adı, ISO yolu) depoya girmez; çalışma
anında verilir, üretilen dosyalar `~/.images/` altında makine-yerel kalır.

## Lisans

[MIT](LICENSE). Kullanın, değiştirin, dağıtın; telif satırını koruyun.

**Garanti yoktur:** bu araç `/etc`'e yazar ve bir grafik oturumunu bozabilir. Önce
`doctor`'ı, sonra `install --check`'i koşun.
