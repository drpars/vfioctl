# vfioctl

🇹🇷 Bir dizüstünün harici ekran kartını (dGPU) Windows misafirine devreden
VFIO passthrough kurulumunu **kuran, ölçen ve süren** CLI aracı.
🇬🇧 CLI tool that installs, checks and drives a VFIO passthrough setup which
hands a laptop's discrete GPU to a Windows guest.

> **Durum: yol uçtan uca çalışıyor, bu makinede ölçülmüş hâliyle.** Boş bir
> diskten, kartı devredilmiş ve Looking Glass'ın o kart üzerinde yakaladığı bir
> Windows misafirine kadar her adım burada — donanım kapısı (`doctor`), host
> kurulumu (`install`/`selftest`), misafir inşası ve sürülmesi (`guest`), ek
> cihaz devri (`inventory`, `guest usb`, `guest nvme`). Dört fazın dördü de
> kapandı.

**İki belge var:** bu dosya *ne yapılır* sorusunu cevaplar. *Neden böyle*
sorusunun cevabı — elenen yollar, olmayan bayrakların gerekçesi, her kararın
önlediği arıza — [docs/TASARIM.md](docs/TASARIM.md)'dedir. Bir şeyi
değiştirmeden önce orası okunur.

---

## Gereksinimler

`libvirt`, `qemu`, `edk2-ovmf`, `swtpm`, `virtio-win`, `xorriso`, Python 3.11+
(`tomllib` için). Looking Glass için AUR'dan `looking-glass` +
`looking-glass-module-dkms` (DKMS çekirdek başlıklarını ister). Secure Boot
anahtarlarını kuracaksanız `virt-firmware` (`extra`) — yalnız o yol için.

**Bu araç paket kurmaz** — eksik olanı ölçer ve komutu basar. Python tarafında
depo dışı bağımlılık yok. Windows kurulum ISO'su kullanıcının kendisi tarafından
sağlanır; bu depo misafire ait hiçbir dosyayı indirmez.

**Donanım sınıfı:** dGPU + iGPU taşıyan, MUX'lu, dGPU'sunun IOMMU grubu izole
olan ASUS dizüstüler. Makinenizin uyup uymadığını `vfioctl doctor` söyler —
tahmin gerekmez. Kapsam dışı: tek GPU'lu makineler, AMD dGPU'ların reset bug'ı.
→ [Kapsam](docs/TASARIM.md#kapsam--kapı-vaat-değil)

## Kurulum

```sh
git clone https://github.com/drpars/vfioctl && cd vfioctl && makepkg -si
```

`makepkg` `base-devel` ister; `depends` yalnızca `python` ve `libvirt`, geri
kalan her şey `optdepends`.

Kurulduktan sonra komut `vfioctl` (ağaç `/usr/lib/vfioctl`'e kurulur,
`/usr/bin/vfioctl` ona symlink'tir). Klondan da koşabilirsiniz: `./vfioctl` —
ikisi aynı şeydir, **ama bir istisnayla**: `install --check`'in hükmü kurulu
koda göredir, o yüzden doğrulama kurulu komutla yapılır.

**Otomatik güncelleme kanalı yoktur.** Araç AUR'da değil, yani `pacman -Syu` onu
tazelemez; güncelleme `git pull && makepkg -si`.

Yeni bir klonda bir kez, sızıntı taramasını bağlamak için:

```sh
git config core.hooksPath .githooks
```

---

## Kullanım — sıfırdan çalışan bir misafire

Aşağıdaki sıra bu makinede **uçtan uca koşuldu ve geçti** (2026-08-19; kip 2 +
`--secure-boot` + `--host-smbios` ile yeniden, 2026-09-02). Örnek domain adı
`win11-nvme`; kendi adınızı `--name` ile verirsiniz.

Toplam süre: kurulum ~8 dk (gözetimsiz), misafir tarafı ~7–10 dk.

### 1. Bu makine uygun mu

```sh
vfioctl doctor
```

Hiçbir şey yazmaz, **her makinede koşar**. Çıkış kodu: `0` kapı açık, `1`
kapalı, `2` bu makine için profil yok. Profil eşleşmezse donanımı keşfeder ve
profil yazmaya değip değmeyeceğini söyler.

Rapor üç bölümdür: **sert ölçütler** (kapıyı belirler), **yumuşak ölçütler**, ve
**seans yarısı** — grafik oturumunuzun dGPU'ya dokunup dokunmadığı. Sonuncusu
kapıyı etkilemez ama devri belirler; geçmiyorsa `doctor` ne gerektiğini ve
nereye kurulacağını basar. Bu yarıyı vfioctl **yazmaz**, sahibi sizin masaüstü
yapılandırmanızdır. → [Seans yarısı](docs/TASARIM.md#seans-yarısı-yazılmaz-ölçülür)

**Yeni bir makine eklemek:** `profiles/` altındaki `.toml`'u kopyalayın, DMI
dizgelerini ve PCI kimliklerini değiştirin, `doctor` koşun. Zorunlu iki şey:
kartın IOMMU grubunda kartından başka bir şey olmaması, ve host'un ekranını
taşıyacak ikinci bir GPU bulunması.

### 2. Host tarafını kur

```sh
vfioctl install --check    # önce: /etc ile aranda ne fark var
vfioctl install            # dokuz parçayı yaz, sonra makineyi okuyup doğrula
```

Yazılan sekiz dosya: iGPU'ya kararlı ad veren udev kuralı, dGPU'yu seat
envanterinden çıkaran kural, devir hook'u + `vfio.conf`, SDDM greeter'ını
karttan uzak tutan Xorg anahtarı, ve Looking Glass'ın host yarısı (kvmfr'nin
`modules-load`/`modprobe`/udev üçlüsü). Dokuzuncu parça `qemu.conf`'un
`cgroup_device_acl` satırı — üretilen değil **düzenlenen** tek yer.

Araç root koşmaz; yetki yazma anında, komut başına alınır. Looking Glass eksikse
**kurmaz** — ölçer ve kurulum komutunu basıp durur.

`install --check` tek seferlik bir doğrulama değil, kalıcı bir araçtır: `/etc`
kayar, paket güncellemesi dosya geri koyar. Sorusu şu — *bu makine hâlâ
kurduğumuz şey mi?* → [install](docs/TASARIM.md#install--dört-şey-bilerek-yapılmıyor)

`install` bittiğinde makineyi **kendisi okuyup doğrular**: udev kurallarını
tazeler ve tetikler, kvmfr'nin yüklü olup olmadığına ve boyutuna bakar, koşan
Xorg'da NVIDIA GPU screen'i kaldı mı diye sorar. **Yeniden başlatma gerekiyorsa
bunu size o söyler** — körlemesine reboot etmeniz gerekmez.

### 3. Neyi devredeceğine karar ver

```sh
vfioctl inventory
```

PCI ve USB cihazlarını, her birinin **host'a bedeliyle** listeler. Yalnızca
rapordur, hiçbir şey uygulamaz. İşaretler: `✓` ölçülen bedel yok · `!` bedeli
var, yine de devredilir · `✗` reddedilir.

Sistem diskini fiziksel bir NVMe yapacaksanız (aşağıda kip 2) denetleyicinin
PCI adresini buradan alırsınız — ör. `0000:02:00.0`.

> **⚠ `✓` "boş" demek değildir.** Araç disk **içeriğini hiç okumaz**; veri dolu
> ama bağlı olmayan bir disk de `✓` alır. Kip 2'nin `EVET` onayı tam da bu
> yüzden var. → [inventory](docs/TASARIM.md#inventory--devir-birimi-retuyarı-işaret-kuralı)

### 4. Misafiri kur

Önce parola dosyası — komut satırına yazılmaz, `ps` çıktısına düşmesin:

```sh
mkdir -p ~/.images
(umask 077; cat > ~/.images/win11-nvme.pass)   # parolayı yaz, Ctrl+D ile bitir
```

`umask 077` dosyayı doğuşundan 0600 yapar, ve parola `cat`'in girdisinden
geçtiği için **kabuk geçmişine düşmez**. Dosyayı hiç istemiyorsanız
`--password-file`'ı atlayın: araç parolayı sorar.

Sonra tek komut. **İki kip var ve birbirini dışlarlar** — değişen tek şey bu
satır, gerisi (`passthrough`, `setup`, `status`, `clean`) ikisinde de aynı:

```sh
# Kip 1 — sistem diski bir qcow2 imajı
vfioctl guest --name win11-nvme --disk ~/.images/win11-nvme.qcow2 build \
  --size 64G --memory 8192 --vcpu 8 \
  --win-iso ~/İndirilenler/win11.iso \
  --user pars --password-file ~/.images/win11-nvme.pass

# Kip 2 — sistem diski fiziksel bir NVMe denetleyicisi (adres: adım 3)
vfioctl guest --name win11-nvme build \
  --system-nvme 0000:02:00.0 \
  --memory 8192 --vcpu 8 \
  --win-iso ~/İndirilenler/win11.iso \
  --user pars --password-file ~/.images/win11-nvme.pass \
  --confirm-wipe
```

Gözetimsiz koşar: cevap dosyasını üretir, domain'i tanımlar, Windows'u kurar,
virtio sürücülerini ve qemu-guest-agent'ı yerleştirir. Bu makinede ölçüldü —
kip 1 **7 dk 33 sn**, kip 2 **8 dk 8 sn**, kip 2 + Secure Boot + host SMBIOS
**8 dk 34 sn** (2026-09-02), elle adım yok.

**Misafirin RAM'i ve işlemcisi burada verilir: `--memory` (MiB) ve `--vcpu`.**
İkisi de öntanımlı (8192 / 8), yani yazmasanız da tur koşar — ama örnekte
bilerek duruyorlar, çünkü seçilecek değer makineye göre değişir ve **kabul
edilen aralığı araç söyler**: `vfioctl doctor` alt ve üst sınırı basar,
`guest build` kullandığı değeri aynı tavanın yanında basar. Aralığın nasıl
hesaplandığı, neden bellekte **red** ve işlemcide **uyarı** olduğu ve neden
araç sizin yerinize bir sayı önermediği → aşağıdaki **"Boyut bayraklarının
sınırı var"** başlığı. *(Bağ değil başlık adı verildi bilerek: bu belgedeki
Türkçe başlıkların çapa adını hangi forge'un nasıl ürettiği ölçülmedi, ve
çözünmeyen bir bağ tam da açtığı teşhis yolunu kapatır.)*

> **⚠ Kip 2 diski baştan bölümlüyor.** Komut diski **model + seri** ile yazar ve
> `EVET` yazmanızı bekler; `--confirm-wipe` o soruyu geçer. Terminal yoksa tur
> **reddedilir** — sorulacak kimse olmaması onay değildir.

Sık kullanılan diğer bayraklar: `--size` (qcow2 boyu, öntanımlı 64G),
`--locale` (`tr-TR`), `--timezone`, `--virtio-iso`, `--force` (tanımlıysa önce
temizle), `--setup` (tur bitince misafir betiklerini de sürer — adım 8'i aynı
komuta katar). Tamamı için `vfioctl guest build --help`.

**Gözetimsiz koşarken sorulan her soru için ayrı bir bayrak var, ve bu bilerek
böyle** — bir soru için yazılan onay başka bir soruyu cevaplamasın diye. Terminal
yoksa ilgili bayrak verilmedikçe komut **reddeder**; sorulacak kimse olmaması
onay sayılmaz.

| Soru | Soran komut | Geçen bayrak |
|---|---|---|
| bu fiziksel disk baştan bölümlensin mi | `build --system-nvme` | `--confirm-wipe` |
| sistemi fiziksel diskte olan domain'in tanımı kaldırılsın mı | `clean`, `build --force` | `--confirm-undefine` |
| domain hâlâ cevap dosyası ISO'su taşıyor, ikinci disk takılsın mı | `nvme --attach` | `--confirm-unattended` |
| kart devri düz VT yerine masaüstünden koşsun mu | `setup`, `selftest` | `--yes` |
| BitLocker/PCR7 uyarısı okundu mu | `secureboot` | `--yes` |

**`build`'in `--yes`'i yok, ve bu bilerek** — düz VT sorusu yalnız domain
gerçekten bir PCI işlevi **istediğinde** sorulur, `build`'in ürettiği domain ise
kartsızdır (kartı sonradan `passthrough` ekler). Yani `build --setup` o kapıya
hiç varmaz. Bayrak eklenmemesinin ikinci sebebi çakışma: `build`'in kendi
onayları `--confirm-wipe` ve `--confirm-undefine` diye ayrı ayrı adlandırıldı,
çünkü tek bir `--yes` bir soru için yazılıp **başka bir soruyu** cevaplardı.

**Secure Boot: `--secure-boot` (öntanımlı kapalı).** Şablon baştan beri Secure
Boot **yetenekli** bir firmware tanımlıyor — Windows 11'in donanım denetimini
bypass'sız geçmesinin sebebi o —, ama "yetenekli" ile "anahtarlar kurulu" ayrı
cümleler. Bayrak, domain tanımlandıktan **sonra** ve misafir ilk kez
başlatılmadan **önce** Microsoft anahtarlarını varstore'a yazar; libvirt'in o
dosyayı ancak ilk başlatmada üretmesi tam olarak bu pencereyi bırakıyor.
`virt-firmware` paketini ister (`extra`, AUR değil); yoksa tur **başında
reddedilir**, sessizce atlanmaz.

```sh
vfioctl guest --name win11-nvme --disk ~/.images/win11-nvme.qcow2 build \
  --secure-boot --size 64G --win-iso ~/İndirilenler/win11.iso \
  --user pars --password-file ~/.images/win11-nvme.pass
```

Var olan bir domain için ayrı komut: `vfioctl guest --name <ad> secureboot`
(misafir kapalı olmalı; varstore'un yedeğini alır, boot girdilerini korur).
Durum `guest status`'ün **SB** satırında, **iki okuma yan yana** — varstore'da
ne var, ve araç ne kurduğunu kaydetmiş:

```
SB     : anahtarlı | kayıt 2026-09-01 -- PK+KEK+db kurulu, SecureBootEnable açık
```

> **⚠ Neden iki okuma.** Domain XML'i Secure Boot durumunu **söylemez**:
> `enrolled-keys='no'` satırı anahtarlı misafirde de anahtarsızda da aynıdır,
> çünkü o satır libvirt'in dosyayı *nasıl üreteceğini* anlatır, içinde ne
> olduğunu değil. NVRAM silinirse (`guest clean`, `build --force`,
> `virsh undefine --nvram`) misafir bir sonraki açılışta boş şablondan doğar ve
> Secure Boot **sessizce** kapanır: hata yok, çıkış kodu 0, misafir açılıyor.
> `status` bunu ancak kaydı varstore ile karşılaştırarak görebiliyor, ve
> gördüğünde **ÇELİŞKİ** diye basıyor. Tanımı yeniden yazan `eject` ve
> `passthrough` varstore'a **dokunmuyor** (ölçüldü 2026-09-02: dosyanın
> sha256'sı ikisinden önce ve sonra aynı, SB satırı çelişkisiz); dosyayı
> değiştiren şey misafirin kendi açılış/kapanışıdır.

> **⚠ BitLocker.** Secure Boot durumu değişince PCR7 değişir; disk BitLocker'lı
> ise Windows açılışta kurtarma anahtarı isteyebilir ve anahtar elde değilse
> misafir açılmaz. `--adopt` turu ve `secureboot` komutu bunu uyarır. Diske
> **root sondasıyla** bakın: `sudo blkid -p <bölüm>`. Yetkisiz düz `blkid`
> diski sondalamaz, `/run/blkid/blkid.tab` önbelleğini okur ve `rc=0` ile eski
> bir cevap verebilir — bir kez verdi (aynı bölüm, aynı dakika: `ntfs` ↔
> `BitLocker`). `blkid -p` yetkisiz koşarsa açıkça reddeder (rc=2), yani
> sessizce yanlış cevap vermez.

**Host kimliği (SMBIOS): `--host-smbios` (öntanımlı kapalı).** Misafir
öntanımlı olarak QEMU'nun kendi tablolarını görür — üretici `QEMU`, ürün
`Standard PC (Q35 + ICH9, 2009)`, BIOS `unknown` — ve öyle kurulan bir Windows
bu makinenin dijital lisansıyla **etkinleşmez**, anahtar satın alınmasını ister
(ölçüldü: `LicenseStatus=5`). Bayrak, host'un type 0 (BIOS) ve type 1 (sistem:
üretici, ürün, aile, **seri, UUID**) tablolarını `/sys/class/dmi/id`'den okuyup
domain'in `<qemu:commandline>` bloğuna `-smbios` argümanı olarak yazar; misafir
kendini bu dizüstü olarak görür ve Windows lisansı bulur. Seri ve UUID'yi yalnız
root okuyabildiği için tur **başında** tek bir `sudo cat` sorar; okunamazsa tur
reddedilir — onlarsız yazılan tablo doğru görünür ve hiçbir şeyi
etkinleştirmez. Değerler yalnız libvirt'in tanımına gider; hiçbir günlüğe,
ekran çıktısına (maskeli basılır) ya da bu depoya girmez.

**Yapmadıkları, bilerek:** hypervisor CPUID biti, KVM imzası, Hyper-V
`vendor_id` ve ACPI OEM kimlikleri olduğu gibi kalır — CPU'ya soran her şeye
misafir hâlâ "sanal" der. Bu bayrak lisans sorusunu cevaplar, gizlenme sorusunu
değil.

Var olan bir domain için: `vfioctl guest --name <ad> smbios` (misafir kapalı
olmalı; `--off` kaldırır, misafir QEMU'nun tablolarına döner). Durum `guest
status`'ün **SMBIOS** satırında, **üç okuma alt alta** — tanım ne yazıyor ve
host'la eşleşiyor mu, misafir ne görüyor, Windows kendini lisanslı sayıyor mu:

```
SMBIOS : ASUSTeK COMPUTER INC. ROG Strix G513RM_G513RM | BIOS G513RM.327 | seri …XXXX UUID …XXXX -- host'la eşleşiyor
         misafir: ASUSTeK COMPUTER INC. ROG Strix G513RM_G513RM, BIOS G513RM.327 -- tanımla eşleşiyor
         lisans : etkin (LicenseStatus=1: etkin; Windows(R), Professional edition)
```

> **⚠ Lisans host'un *doğru* tablolarına değil, etkinleşen misafirin
> *sunduğu* dizelere bağlıdır — ve araç bu yüzden "sadık" değil "etkinleşen"
> biçimi yazar.** Ölçüldü (2026-09-01, `win11-test`, aynı boot dizisi, tek
> değişken iki dize): virgülü QEMU'nun kaçışıyla (`,,`) koruyan ve type 1'e
> `version=1.0` ekleyen biçimde misafir host tablolarını **birebir gördü**,
> `slmgr /ato` yine de `0x803F7001` (*ürün anahtarı bulunamadı*) dedi; 2024'ün
> elle yazılmış satırının biçiminde (virgül **atılmış**, type 1 yalnız
> manufacturer/product/serial/uuid/family) aynı misafir **anında etkinleşti**.
> Dijital lisans Microsoft tarafında, 2024 misafirinin gösterdiği dizelerden
> hesaplanan donanım hash'iyle duruyor. O yüzden araç virgülü kaçırmaz, **atar**;
> alanları o sırayla yazar; ve dize turdan tura bayt bayt aynı kalır — kayan
> dize, giden lisanstır. İki farktan hangisinin hash'i taşıdığı **ayrılmadı**:
> etkinleşen biçimin kaydı sunucuya girdikten sonra yakın bir varyantın
> etkinleşmesi toleransı ölçer, değişkeni değil. Misafir tabloları ancak
> **yeniden başlatınca** görür — `smbios` tanıma yazar, koşan misafire değil.

> **⚠ Neden libvirt'in `<sysinfo>`'su değil.** `<sysinfo>` bir `uuid` girdisi
> taşıyorsa domain'in kendi `<uuid>`'siyle eşit olmak zorunda (*UUID mismatch
> between <uuid> and <sysinfo>*, libvirt 12.7.0); domain UUID'sini host'unkine
> çevirmek libvirt için yeni bir domain demek, ve TPM durumu eski UUID'yle
> dizinli. `-smbios type=1,uuid=` komut satırında libvirt'in `-uuid`'sinden
> **sonra** gelir ve QEMU'da sonraki kazanır (ölçüldü, QEMU 11.1.1) — domain
> kendi UUID'sini tutar, misafir host'unkini görür.

**İki bayrak birlikte, kip 2'de — bu makinede koşulan tam tur (2026-09-02):**

```sh
vfioctl guest --name win11-nvme build \
  --system-nvme 0000:02:00.0 --secure-boot --host-smbios \
  --win-iso ~/İndirilenler/win11.iso \
  --user pars --password-file ~/.images/win11-nvme.pass \
  --confirm-wipe
```

Turun içindeki sıra sabit: `sudo cat` (seri + UUID) → diskin geri okuması →
tanım → SMBIOS geri okuması → anahtar kurulumu → ilk başlatma. `sudo` sorusu
turun ilk saniyelerinde gelir ve cevaplanmadan hiçbir şey yazılmaz. Ölçüldü:
**8 dk 34 sn**, ajan 6 dk 56 sn'de; kurulu misafir zorlayıcı Secure Boot
altında açıldı (`Confirm-SecureBootUEFI` **True**) ve **soğuk açılışta** da
lisanslı kaldı (`LicenseStatus=1`).

#### Boyut bayraklarının sınırı var, ve bellek ile işlemcininki aynı sınır değil
Ayrımın sebebi mekanizma:

- **Bellek paylaşılmaz.** Misafire verdiğiniz host'ta yoktur — bu makinede
  ölçüldü: 8192 MiB'lik misafir koşarken QEMU'nun RSS'i 8.581.876 kB, ve host'un
  kendi kullanımı 3458 MiB'den 12.244 MiB'ye çıkıyor (yani host misafir altında
  kendisi için ~4052 MiB istiyor). Devredilen bir cihaz varken misafirin payı
  ayrıca **sabitlenir** (pin) — takas bu tabloya hiç girmez. O yüzden
  `--memory`'nin **gerçek bir tavanı** var: makinenin RAM'i eksi host'a ayrılan
  pay, ve üstü **reddedilir**.
- **İşlemci paylaşılır.** Misafire 16 vCPU vermek host'tan 16 çekirdek almaz,
  zamanlayıcıyı aşırı bindirir: yavaşlatır, aç bırakmaz. O yüzden `--vcpu`'nun
  üst sınırı **red değil uyarı**.

`--memory`'nin tabanı **4096 MiB** (şablon Windows 11 kuruyor, o sürümün
yayınlanmış tabanı bu) ve her makinede aynı; tavanı **ölçülerek** bulunur, çünkü
aynı modelin ikinci makinesinde başka olur. `--vcpu` **çift ve en az 2** olmalı:
şablonun topolojisi `threads=2` ile `cores=vcpu/2` eşleştiriyor, yani tek sayıda
`<vcpu>` ile topoloji birbirini tutmaz — ve libvirt'in şeması bu uyuşmazlığı
**geçirdiği için** denetim burada.

**Hangi değeri seçeceğinizi araç önermez, ve bu bilerek böyle.** Ölçebildiği şey
makinenin **kapasitesi**; ölçemediği şey, kabul edilen aralığın **neresinde**
duracağınız — misafirin de host'un da iş yükü kurulum anında yok. Buraya
yazılacak bir "ideal" sayı ölçüm değil tahmin olurdu, ve araca yazılan tahmin
bir daha sorgulanmaz. Aracın yaptığı, **koşamayacak olanı reddedip** kalanı
kararın verildiği yere koymak:

```
$ vfioctl doctor
Kapasite : 27807 MiB RAM · 16 işlemci
           misafire: --memory 4096–23711 MiB — host'a 4096 MiB kalır, bellek paylaşılmaz
                     --vcpu 2–16 (çift) — işlemci paylaşılır, üstü kabul edilir ama uyarır
```

**Burada yazan aralık, `guest build`'in kabul ettiği aralığın tam kendisidir** —
arada "kabul ama uyarı" bandı yoktur (sınandı: 23711 kabul, 23712 ret). `guest
build` de kullandığı değeri aynı tavanın yanında basar:

```
boyut: 8192 MiB RAM (üst sınır 23711; host'a 19615 MiB kalıyor) · 8 / 16 işlemci
```

İkisi de aynı ölçümü **canlı** okur; saklanan ikinci bir kopya yoktur. Host'a
ayrılan payın kendisi (4096 MiB) yukarıdaki ölçüme çapalıdır, ama **tek bir
çalışma noktasından** alınmıştır: bu masaüstü, tek misafir, tek an. Daha ağır
bir host oturumu daha fazlasını ister.

#### Misafiri kurulum anında arındırmak: `--debloat` (öntanımlı kapalı)

Verilince kurulumun **specialize** aşamasında bir betik koşar: 47 önyüklü
uygulamayı kaldırır, telemetriyi kısar, SmartScreen/SAC'ı kapatır, cihaz
şifrelemesini engeller (`PreventDeviceEncryption`) ve Windows Update'in özellik
güncellemelerini erteler. Seçiciler ve tweak komutları
`cschneegans/unattend-generator`'dan **okundu**, telemetri anahtarları Microsoft
Learn'den doğrulandı. DISM işlemleri yüzünden kurulum birkaç dakika uzar.

```sh
vfioctl guest --name win11-test build --debloat \
  --win-iso ~/İndirilenler/win11.iso \
  --user pars --password-file ~/.images/win11-test.pass
```

**İş iddia değil ölçümdür:** betik her adımı `C:\Users\Public\vfioctl-debloat.jsonl`'e
JSON satırı olarak yazar (her registry yazması **geri okunur**), ve tur sonunda
`report_debloat` bunu ajanla okuyup özetler; sonradan `vfioctl guest --name <ad>
debloat` yeniden okur. `win11-test`'te ölçüldü (2026-09-02): 29 uygulama
kaldırıldı, 22'si zaten bu 25H2 imajında yoktu, 63 registry yazmasının 63'ü
doğrulandı.

> **⚠ Defender'ı tek başına `--debloat` kapatamaz — kapatan bayrak
> `--disable-defender` (aşağıda).** `--debloat` çalışan Windows'un içinden
> yazar; Defender açıkken **Tamper Protection** o yazmayı reddeder (ölçüldü
> 2026-09-02: rc=1, `WinDefend Start` 2'de kaldı). SmartScreen ve SAC (Defender
> servisi değiller) yine kapanır. Tepsiyi gizleyip bildirimleri susturan
> anahtarlar yalnız Defender **gerçekten kapalıysa** yazılır — açık ama sessiz
> bir Defender en kötü durumdur.

#### Defender'ı gerçekten kapatmak: `--disable-defender` (öntanımlı kapalı)

Bu bayrak bir aşamayı değil **kurucuyu** değiştirir, ve tek sebebi şu: Defender
çalışan bir Windows'un içinden kapatılamaz. Kapatılabildiği tek an, uygulanmış
imaj henüz **offline** iken — ne çalışan bir OS, ne Tamper Protection. Windows
Setup o anı hiç vermez: kendi windowsPE `RunSynchronous`'u imaj uygulanmadan
**önce** koşar (ölçüldü: `setupact.log`, exit 0, hiçbir birimde kovan yok). O
yüzden bayrak verilince cevap dosyasının `<DiskConfiguration>` + `<ImageInstall>`
bloğu **çıkar** ve yerine `pe-install.cmd` geçer: bölümlemeyi (GPT: 260 MB ESP +
16 MB MSR + OS), `dism /Apply-Image`'i, `bcdboot`'u ve cevap dosyasını
`Panther`'a kopyalamayı vfioctl kendisi yapar, sonra **offline kovanda** altı
Defender servisini `Start=4`'e çeker ve `wpeutil reboot` ile setup.exe'yi
durdurur. `cschneegans/unattend-generator` da tam olarak böyle yapıyor —
Defender seçeneği yalnız o modda açılıyor (`Main.cs:443`).

```sh
vfioctl guest --name win11-test build --debloat --disable-defender \
  --win-iso ~/İndirilenler/win11.iso \
  --user pars --password-file ~/.images/win11-test.pass
```

**Tur sonunda `report_pe_install` iddiayı değil kanıtı basar:** WinPE günlüğü
hedefe kopyalanır (`C:\Windows\Setup\Scripts\vfioctl-pe.log`) ve **açılmış**
sistemdeki `WinDefend` servisi ayrıca okunur — "kapalı" ancak ikisi birden
söylüyorsa yazılır. `win11-test`'te uçtan uca ölçüldü (2026-09-03, 6 dk 45 sn,
rc=0): offline kovanda altı servisin altısı `0x4`, açılışta `WinDefend Start=0x4`
servis Stopped/Disabled, `IsTamperProtected=False`, `MsMpEng` süreç sayısı **0**.
Aynı turda `--debloat`'ın specialize kolu da geçti (Defender zaten kapalı olduğu
için Tamper Protection ayakta değildi) ve tepsi/bildirim anahtarları yazıldı.

> **⚠ Bu bayrağın etki alanı `--debloat`'tan büyüktür.** İmajı Setup değil bu
> araç uygular; bir hata kurulumu yarıda bırakır. `pe-install.cmd`'nin her adımı
> denetlenir ve hata **durdurur** — ekran açık kalır, günlük hedefe kopyalanır,
> reboot edilmez. Yani turun yeniden başlaması tek başına "adımlar geçti"
> demektir. **Ölçülmemiş iki kol:** Secure Boot ile birlikte, ve kip 2
> (`--system-nvme`) — orada `diskpart` fiziksel NVMe'yi hedefler.

`--debloat`, `--disable-defender`, `--secure-boot` ve `--host-smbios` birlikte
verilebilir; günlük misafiri kurarken dördü aynı turda koşar.

### 5. Kurulum ortamını çıkar

Misafiri kapatın, sonra:

```sh
virsh -c qemu:///system shutdown win11-nvme
until [ "$(virsh -c qemu:///system domstate win11-nvme)" = "shut off" ]; do sleep 2; done
vfioctl guest --name win11-nvme eject --all
```

> **⚠ `virsh shutdown` işi zamanlar, yapmaz** — çıkış 0 ile hemen döner, misafir
> hâlâ koşuyordur. Beklemeden çağrılan `eject` "domain kapalı değil" der. Ölçüt
> `domstate`, komutun çıkış kodu değil.

**Bu adım atlanmaz.** `build` cevap dosyası ISO'sunu takıyor ve kendisi
çıkarmıyor; kalırsa sonraki açılış gözetimsiz Setup'ı **yeniden koşturabilir** —
ve cevap dosyası `DiskID 0`'ı siliyor. Varsayılan yalnız cevap dosyasını çıkarır;
`--all` kurulum ISO'sunu ve virtio-win'i de çıkarır. Hiçbir dosya silinmez,
ISO'lar yerinde durur.

Domain **kapalı** olmalı ve **bu aracın işaretini** taşımalı — `build`'in
tanımlamadığı bir domain'e dokunmaz.

### 6. Konsol oturumunu aç

```sh
virsh -c qemu:///system start win11-nvme
# ajan cevap verene kadar bekleyin: vfioctl guest --name win11-nvme status
vfioctl guest --name win11-nvme autologon \
  --user pars --password-file ~/.images/win11-nvme.pass
```

**Bu adım da atlanmaz, ve sebebi Windows'tur:** 11 25H2'nin OOBE temizliği bir
sonraki oturum kapanışında yeniden koşuyor ve `AutoAdminLogon`'u siliyor —
misafir kilit ekranında oturur. `build`'in *"autologon kalıcı"* çıktısı kendi
yaptığı yeniden başlatmayı ölçer, **tam bir kapat/aç turunu ölçmez**.

Looking Glass bir **oturumu** yakalar; açık konsol oturumu yoksa yakalanacak bir
şey de yoktur. Etkisi bir sonraki açılışta görünür.

### 7. Kartı domain'e ver

```sh
vfioctl guest --name win11-nvme passthrough        # geri almak: --off
```

Yalnızca **kapalı** bir domain'i düzenler ve `managed='no'` yazar — kartı
libvirt değil, devir hook'u taşır (tek yazar).

Başlatmadan önce ucuz ve yan etkisiz bir sonda:

```sh
virsh -c qemu:///system dumpxml win11-nvme \
  | VFIO_HOOK_CHECK=1 /etc/libvirt/hooks/qemu.d/50-vfio-handover
```

`result: handover` (rc 0) = hook devri üstlenecek. `HOST-MOUNTED` satırı
görünüyorsa **başlatmayın**. `result: unconfigured` (rc 2) hook'un
yapılandırılmadığını söyler.

### 8. Devri koş ve misafir tarafını kur

> **⚠ Devir turu düz bir VT'den koşulur** (`Ctrl`+`Alt`+`F3`), ya da başka bir
> makineden `ssh` ile. Sebep: aradığınız arıza grafik oturumunu öldüren
> arızadır, o oturumun içindeki bir kabuk onunla birlikte ölür.

```sh
vfioctl guest --name win11-nvme setup --start
```

`--start` domain'i başlatır (kartı hook devreder), ajanı bekler, sonra misafir
betiklerini sırayla sürer: **NVIDIA sürücüsü → sanal ekran (VDD) → Looking Glass
→ tek ekran topolojisi**. Sıra bir bağımlılıktır, keyfi değil.

Domain zaten kartla koşuyorsa riskli an geçmiştir; `--start` olmadan
masaüstünden de koşabilirsiniz. Günlük:
`$XDG_STATE_HOME/vfioctl/setup.log` (öntanımlı `~/.local/state/vfioctl/`).

Bu makinede ölçüldü: **7 dk 20 sn**, kart kod 10 → **kod 0**, VDD 2560x1440
kartın üstünde render ediyor, LG host servisi çalışıyor. Yeniden 2026-09-02,
zorlayıcı Secure Boot altındaki kip 2 misafirinde: **9 dk 37 sn** (NVIDIA
sürücüsü bu turda indirildi), kart `CM_PROB_NONE`, konsol oturumu 6. adımın
`autologon`'uyla açık geldi.
→ [setup](docs/TASARIM.md#setup--sıra-bir-bağımlılıktır)

### 9. Ekranı aç

Misafir koşarken, ana makinenin grafik oturumundan:

```sh
looking-glass-client app:shmFile=/dev/kvmfr0 win:fullScreen=yes
```

Bu makinede ölçülen çağrı biçimi budur. **Seçenekler pozisyonel yazılır**
(`modül:ad=değer`), kısa bayrak olarak değil: LG'nin kısa bool bayrakları değer
**atamaz**, mevcut değeri tersine çevirir — yani `-F yes` diye bir şey yoktur ve
sessizce yanlış sonucu verir.

Kalıcı ayar için `~/.config/looking-glass/client.ini`. **Kaçış tuşuna bakın:**
LG'nin varsayılanı Scroll Lock, ve birçok dizüstü klavyesinde o tuş fiziksel
olarak yoktur — o hâlde yakalama modundan çıkamazsınız. `[input]` bölümüne
klavyenizde var olan bir tuş yazın (ör. `escapeKey=KEY_INSERT`).

**Ses için ana makinede yapılacak bir şey yok, ve paylaşılan bir sisteme de
gerek yok.** Looking Glass görüntüyü paylaşımlı bellekten (kvmfr) taşır; ses
ondan bağımsız olarak SPICE'tan gider — misafirdeki emüle ich9 HD Audio →
`hda-duplex` → SPICE → LG'nin dahili istemcisi → ana makinenin PipeWire'ı.
Windows o cihaza kendi inbox sürücüsünü bağlar, yani misafirin içine kurulacak
bir sürücü de yok. **Devredilen kartın ses fonksiyonu ayrı bir yoldur** ve
kartın konektörlerine ekran takılı olmadığı sürece uçlarının hepsi NOTPRESENT
kalır; ses oradan gelmez.

> **r78'den önce tanımlanmış domain'lerde emüle ses cihazı yoktur** ve belirti
> sessizliktir: tanım `<audio>` taşır (libvirt onu SPICE grafiğinden kendi
> üretir) ama bağlanacak bir cihaz yoktur. Bakmanın yolu tanımı okumak değil,
> ne kurulacağını okumaktır:
>
> ```sh
> virsh -c qemu:///system domxml-to-native --format qemu-argv \
>   --domain win11-nvme | tr ' ' '\n' | grep -E 'hda|audiodev'
> ```
>
> `ich9-intel-hda` **ve** `hda-duplex` görünmüyorsa domain'e
> `<sound model='ich9'/>` eklenir (`virsh edit`); adres, `<codec>` ve `<audio>`
> yazılmaz — üçünü de libvirt türetir. Yeni kurulan misafirler bunu şablondan
> alır.

---

### Kurulumu sınamak

```sh
vfioctl selftest --preflight --domain win11-nvme   # yalnızca okuma
vfioctl selftest --domain win11-nvme               # 5 tur art arda
vfioctl selftest --rounds 1 --domain win11-nvme    # hızlı bakış
```

Gerçek bir devri, gerçek bir misafirle, art arda beş kez koşar ve yargılar.
**Düz VT'den koşulur.** Bu makinede ölçüldü (2026-08-18): **5/5 temiz**,
yoklayıcı boyunca canlı, journal'da tek bir `non-zero usage count` yok.

**Yoklayıcı testin parçasıdır:** kartı saniyede bir açan kısa ömürlü bir süreç
(bu makinede waybar'ın `gputemp` modülü) devri zar atışına çeviriyordu, ve
düzeltmenin işe yaradığı ancak öyle bir süreç canlıyken ölçülebilir. `selftest`
yoklayıcı durmuşsa **koşmayı reddeder**. `--no-poller` sessiz taban çizgisi
içindir, kabul turu değildir.

> **`--domain` zorunludur, öntanımlı değeri yoktur.** Verilmezse komut hiçbir
> şey yapmadan çıkar (rc 2), tanımlı domain'leri listeler ve eksik bayrağı
> eklenmiş çağrıyı basar. Eskiden `win11`'e öntanımlıydı; bu makinenin misafiri
> `win11-nvme` olunca eski ad çözünmeye devam etti, yani argümansız çağrı hata
> vermeden **başka bir misafirde** koşup sonucu kabul ölçütü diye raporlardı.

### Günlük kullanım

```sh
vfioctl guest --name win11-nvme status                       # domain + ajan
vfioctl guest --name win11-nvme usb --attach 8087:0032       # aygıt ödünç ver
vfioctl guest --name win11-nvme usb --detach 8087:0032       # geri al
vfioctl guest --name win11-nvme screenshot                   # ekran görüntüsü
```

`usb` koşan bir misafire aygıt (Bluetooth radyosu, oyun kolu, bellek, fare
alıcısı) ödünç verir. **Kalıcı hiçbir şey yazılmaz** — yalnızca `--live`:
misafiri kapatmak her zaman tam bir geri almadır.

Misafire **ikinci bir disk** vermek için (sistem diski değil):

```sh
vfioctl guest --name win11-nvme nvme --attach 0000:02:00.0   # domain kapalıyken
vfioctl guest --name win11-nvme nvme --detach 0000:02:00.0
```

Denetleyiciyi **bütün olarak** verir; misafir diski kendi kuyrukları ve kendi
NVMe ad alanıyla görür, bölümlemeyi misafir yapar. Bağlı, `fstab`'da duran ya da
takas alan bir diski **reddeder** ve bunun bayrağı yoktur.

`--detach` yalnız bu aracın bıraktığı satırı siler. **Sistem diskini mutlak
reddeder** — kip 2 ile kurulmuş bir denetleyici domain'den ancak domain'le
birlikte ayrılır (`clean`).

### Geri alma

```sh
vfioctl guest --name win11-test passthrough --off   # kartı domain'den çıkar
vfioctl guest --name win11-test clean               # domain + çalışma dizini sil
vfioctl uninstall                                   # host tarafını geri al
```

**Örnekteki ad `win11-test`, ve bu bilerek:** `clean` yıkıcı komuttur, örneği
okuyup adı değiştirmeden yapıştıran biri deneme misafirini kaybetmelidir,
günlük olanı değil.

`clean` **fiziksel diske dokunmaz** — kip 2 ile kurulmuş bir diski kimliğiyle
raporlar ve bırakır. Ama **tanımı kaldırır**, ve kip 2'de tanım o diskteki
sistemi adıyla anan tek şeydir; o yüzden sistem diski fiziksel olan bir
domain'de `clean` önce **onay sorar** — diskin modeli ve serisi basılır, `EVET`
beklenir, terminal yoksa reddedilir. Gözetimsiz koşu için `--confirm-undefine`
(yalnız tanımı kapsar; `clean` hiçbir kipte diske yazmaz). Kip 1'de soru
sorulmaz: orada domain ile imaj aynı nesnedir ve ikisini birlikte silmek
komutun amacıdır.

Üstünde çalışan bir Windows kalan diski daha sonra geri almak için:

```sh
vfioctl guest --name win11-nvme build --adopt --system-nvme 0000:02:00.0
```

Domain'i diskin etrafında **tanımlar, kurmaz**: diske hiç yazmaz, ortam takmaz,
misafiri başlatmaz. Ölçüldü (2026-08-19): sahiplenilen domain **12 saniyede**
açıldı, taze NVRAM'e rağmen. → [--adopt](docs/TASARIM.md#--adopt--fiil-değil-bayrak)

`uninstall` dosyaları siler, ACL satırını geri alır, `driver_override`'ı
temizler — ama kartı nvidia'ya **canlı döndürmez** (o yol makineyi kilitliyor;
reboot bedavaya yapıyor). Kart `vfio-pci`'deyken reddeder. Yedekler (`.bak`)
silinmez, listelenir.

---

## Komutlar

| Komut | Ne yapar | Yazar mı |
|---|---|---|
| `doctor` | makineyi ölçer, kapıyı açar/kapatır | hayır |
| `profiles` | tanınan makineleri listeler | hayır |
| `inventory` | devredilebilir cihazlar + host'a bedeli | hayır |
| `install [--check]` | host tarafının dokuz parçası | `/etc` |
| `uninstall` | kurulanı geri alır | `/etc` |
| `selftest` | N tur gerçek devir, yargılanmış | hayır (günlük) |
| `guest build` | boş diskten kurulu Windows'a | domain + imaj |
| `guest build --debloat` | kurulumda 47 uygulama + telemetri + tweak'leri kırpar | misafir (specialize) |
| `guest build --disable-defender` | imajı WinPE'de kendisi uygular, Defender'ı offline kovanda kapatır | misafir (windowsPE) |
| `guest build --adopt` | kurulu bir diski sahiplenir | yalnız domain |
| `guest debloat` | son `--debloat` turunun raporunu geri okur | hayır |
| `guest setup` | misafir betiklerini sürer (NVIDIA/VDD/LG) | misafir |
| `guest passthrough` | kartı domain'e verir/alır | domain tanımı |
| `guest nvme` | NVMe denetleyicisi verir/alır | domain tanımı |
| `guest usb` | koşan misafire aygıt ödünç verir | hayır (canlı) |
| `guest secureboot` | varstore'a Secure Boot anahtarlarını kurar | NVRAM + domain kaydı |
| `guest smbios` | host'un SMBIOS kimliğini domain'e yazar / `--off` kaldırır | domain tanımı |
| `guest eject` | kurulum ortamını sürücüden çıkarır | domain tanımı |
| `guest autologon` | konsol oturumunu açar | misafir kaydı |
| `guest status` / `screenshot` | durum / ekran görüntüsü | hayır |
| `guest clean` | domain + çalışma dizini siler | siler (sistem diski fiziksel ise önce onay sorar) |

Her komutun kendi yardımı var: `vfioctl <komut> --help`,
`vfioctl guest <komut> --help`.

---

## Bilinen sorunlar

**USB Bluetooth radyosu misafirde Kod 10 veriyor — kök sebebi bulundu, ve
kapatılabilir.** Radyo misafire devredilince doğru adıyla görünüyor ama
başlamıyor (`CM_PROB_FAILED_START` / `0xC0000001`); host tarafında `btusb` hiç
düşmüyor. Kusur libusb'nin `libusb_wrap_sys_device()` yolunda —
[issue #1925](https://github.com/libusb/libusb/issues/1925) —, düzeltme
[PR #1926](https://github.com/libusb/libusb/pull/1926) olarak **onaylandı**
(henüz birleşmedi). **Yamalı libusb ile libvirt'in varsayılan `hostdevice=`
kipi çalışıyor**; ölçüldü (2026-08-31, üç kol, tek değişken libusb).

Yamasız libusb'de çıkış yolu domain tanımına tek satır —
`<qemu:del capability='usb-host.hostdevice'/>` — ve **vfioctl ikisini de
yazmaz**: satır elle yazılır, yama dağıtımın paketidir. Her USB devri bunu
istemiyor: aynı makinede bir fare alıcısı varsayılan kipte sorunsuz devredildi.

Kod 10 geri gelirse ilk soru **koşan libusb'nin yamalı olup olmadığıdır** —
yama bir paket güncellemesiyle sessizce gidebilir, yetenek satırı da sessizce
etkisizleşebilir; iki arıza kipinin semptomu aynı. Ölçüt, üç kollu ölçüm,
mekanizma, elenen beş açıklama ve teşhis sırası →
[docs/bluetooth-code10.md](docs/bluetooth-code10.md).

## Yol haritası

| Faz | İçerik |
|---|---|
| 0 | taşınma + iskelet ✅ |
| 1 | kapı: donanım profili biçimi, `doctor`, seans yarısının ölçümü ✅ |
| 2 | host kurulumu: devir hook'u, udev kuralları, Looking Glass host yarısı ✅ |
| 3 | misafir inşası + misafir betiklerini süren kod ✅ |
| 4 | envanter ✅, oturuma bağlı USB devri ✅, disk devri ✅ |

Dört fazın dördü de kapandı. Faz 4'ün iki yarısı birbirinin küçük kardeşi değil,
ayrı iki mekanizma: **USB devri** koşan misafire ödünç verir ve hiçbir yere
yazmaz; **disk devri** kalıcı tanıma aittir ve sert korumanın muhatabı odur.
Sistem diskini fiziksel NVMe yapan kurulum kipi ve onun geri yönü (`--adopt`)
2026-08-19'da uçtan uca ölçüldü.

## Sırlar

Kişisel hiçbir değer bu depoya girmez: hesap adı, parola, yerel ayar ve ISO yolu
çalışma anında verilir. Üretilen `autounattend.xml` ve yardımcı ISO
`~/.images/<domain>-unattend/` altında 0700 dizinde, makine-yerel kalır. Depoya
giren **şablon**dur.

## Lisans

[MIT](LICENSE). Kullanın, değiştirin, dağıtın; telif satırını koruyun.

**Garanti yoktur:** bu araç `/etc`'e yazar ve bir grafik oturumunu bozabilir —
önce `doctor`, sonra `install --check`.
