# vfioctl — tasarım gerekçeleri

Bu belge, [README](../README.md) ve [kurulum rehberinin](KURULUM.md) *"neden
böyle"* yarısıdır: hangi kararın neyi önlediği, hangi yolun ölçülüp elendiği,
hangi bayrağın neden var olmadığı.

README'den ayrıldı çünkü iki farklı okuyucusu var. **Rehberi kurulum yapmak
için okursunuz** — sıra, komut, tuzak. **Burayı bir şeyi değiştirmeden önce
okursunuz** — çünkü buradaki her paragraf, kaldırıldığında geri gelen bir
arızanın kaydı.

Ölçümlerin ham dökümü bu depoda değil, araştırma klasöründedir (`pars/vfioctl/`:
`NOTLAR.md` + aylık arşiv). Buraya giren şey **karar** ve **gerekçesi**.

---

## Neden ayrı bir proje

Passthrough kurulumu iki yarıya bölünmüştü: host yapılandırması bir Arch
kurulum aracının içinde, misafir tarafı bir not klasöründe. Bölünme, kurulumun
ikinci bir makinede koşmasını yapısal olarak imkânsız kılıyordu — dört
yapılandırma dosyası için baştan sona bir kurulum aracı koşmak gerekiyordu.

Ayıran test şu: *bu dosya neden var?* Tek gerekçesi passthrough olan her şey
buraya gelir; passthrough olmasa da doğru olanlar (libvirt paketleri, `default`
ağı, grup üyelikleri) archsetup'ta kalır.

---

## Kapsam — kapı, vaat değil

Hedef sınıfı: dGPU + iGPU taşıyan, MUX'lu, dGPU'sunun IOMMU grubu izole olan
ASUS dizüstüler. Bunun bir **vaat** değil bir **kapı** olması tasarımın parçası:

- `doctor` her makinede koşar, hiçbir şey yazmaz, neyin uymadığını tek tek
  söyler — başka bir makineye taşımak isteyenin ihtiyacı budur.
- Kartı devretmeyi mümkün kılan hiçbir alt komut profil eşleşmesi olmadan
  koşmaz: `install`, `selftest`, `guest passthrough`, artı fiziksel bir diske
  kuran `build --system-nvme`.
- **`--force` yoktur.** Yarı çalışan bir passthrough kurulumu, hiç kurulmamış
  olmaktan kötüdür.

Kapsam dışı: tek GPU'lu makineler (host ekranını kaybeden **başka** bir
tasarım), AMD dGPU'ların reset bug'ı.

### Kapının bilerek reddetmediği yollar

Kapı yazan **her** komutta reddetmez; kurulanı **geri alan** yollar bilerek
geçer:

- `uninstall` sorar, kapalıysa söyler ve **yine de koşar**; `guest clean` ile
  `guest eject` hiç sormaz. Yoksa sınıftan düşmüş bir makinede dosyalar, ve bir
  domain'e bırakılmış kurulum ortamı, mahsur kalırdı.
- Host'un hiçbir şeyini hareket ettirmeyen `build --disk` de sormaz: sınıf dışı
  makinede koşar, yalnızca Looking Glass'ı olmaz.
- Sorusunun daha sert sahibi olan yollar (`guest nvme --attach`, `guest usb`)
  `inventory`'nin hükmüne cevap verir.
- **`build --adopt` de bu son kümede:** diske yazmaz, yalnız var olan bir
  sistemin etrafına domain tanımlar — `nvme --attach`'in yazdığı satırı artı bir
  boot girdisi. Ek fren, geri alınamayan yol için alındı; sahiplenme turunu
  `clean` bütünüyle geri alır.

### Seans yarısı: yazılmaz, ölçülür

Kurulumun taşıyıcı koşullarından biri, **grafik oturumunun dGPU'ya hiç
dokunmaması.** Ölçüt tam olarak şu: devir anında oturumun hiçbir süreci dGPU'nun
DRM düğümünü (`/dev/dri/card*`) ya da `/dev/nvidia*`'ı açık tutmamalı — ve
sabitleme compositor **başlamadan önce** kurulmuş olmalı, çünkü cihaz seçimi
süreç başlarken bir kez okunur.

Bu yarıyı vfioctl **yazmaz**: sahibi kullanıcının kendi masaüstü
yapılandırmasıdır (bu makinede ayrı bir dotfiles deposu). Ama **ölçer** —
`doctor` her makinede bakar, ve geçmiyorsa ölçütü ve nereye kurulacağını,
**neyin ölçülmediğini yazarak** basar.

Ölçülmüş olan: Hyprland (`AQ_DRM_DEVICES`), bu makinede. Ölçülmemiş olan: KWin,
mutter ve diğerleri — KWin'in kendi DRM cihaz seçici değişkeni var
(`KWIN_DRM_DEVICES`), bu araç onu denemedi. Buna karşılık kurulumun iki parçası
compositor'den **bağımsız**: dGPU'nun DRM düğümünü seat envanterinden çıkaran
udev kuralı **logind** üzerinden çalışır (mekanizma compositor'ün değil), ve
seans değişkenlerinin dördünün üçü glvnd + Vulkan loader'ına aittir, her
masaüstünde aynıdır.

Duruş bu yüzden "yalnızca Hyprland çalışır" değil: **ölçüt söylenir, ölçüm
kullanıcının makinesinde `doctor` ile yapılır.** Başka bir compositor'de
çalışacağı vaat edilmiyor; çalışıp çalışmadığını o makinede okumanın yolu var.

---

## `doctor` — sert ölçütün üç hâli var, iki değil

Ölçülemeyen bir sert ölçüt kapıyı **kapatmaz**: MUX özniteliği sürücüsüyle gelir
ve modül yüklü değilken dosya hiç doğmaz; onu "geçmedi" saymak, donanımı hiç
değişmemiş makinede aracı durdurmak olurdu. Ama "geçti" de sayılmaz — rapor bu
ölçütleri kendi başlığı altında sayar, ve kapı açıkken bile *"ölçülemeyen var"*
der.

**Seans denetimleri kapıyı etkilemez** ve ölçülemediklerinde "geçmedi" değil
**"ölçülemedi"** derler: kapı makineye bakar (kalıcı soru), seans denetimi ana
bakar (her boot değişir). Compositor denetimi kapıya konsaydı kapı kendi kendini
kilitlerdi — `selftest` düz VT'den koşulur, orada ölçülecek compositor yoktur.

**`doctor`'ın fd taraması yetkisizdir ve bunu artık söyler.** *"dGPU'yu tutan
bir şey görünmüyor"* satırı, göremediği süreçlerin **sayısını** da basar: root'un
süreçleri (ör. `/dev/nvidia0` üstünde on bir fd tutan `nvidia-powerd`), ve
setuid/setgid ikilileri — uid'in tutması süreci okunabilir yapmaz. Ölçümü
genişletmek mümkün değil: yetkisiz okunabilen ikinci kaynak yok
(`/sys/kernel/debug/dri/` root'a kapalı, `/proc/driver/nvidia/gpus/*/` istemci
listelemiyor). O yüzden doğru hamle **iddiayı ölçüsüne indirmek** oldu; ölçümü
büyütmek değil. Güvenlik açığı değil: devir hook'u `nvidia-powerd`'i adıyla
tanır ve `unload_nvidia` onu kendisi durdurur.

---

## `inventory` — devir birimi, ret/uyarı, işaret kuralı

**Yalnızca rapordur, hiçbir şey uygulamaz** — uygulayan iki komut `guest usb`
ile `guest nvme`, ve ikisi de hükmü buradan sorar. Cevapladığı soru "yapılabilir
mi" değil (neredeyse her cihaz teknik olarak ayrılabilir), **"host ne
kaybeder"**.

`doctor`'dan ayrı bir komut olması bilerek: `doctor`'ın tek bir hükmü var ve
otuz satırlık bir döküm onu gömer, üstelik envanter tam da kapı **kapalıyken**
okunmaya değer — çünkü listelediği şey sebebidir.

**Devir birimi veri yoluna göre değişir, ve ikisini karıştırmak pahalıdır.** Bir
PCI cihazı bütün IOMMU grubuyla taşınır; grubunda yabancı varsa hiç taşınamaz.
Bir USB cihazı tek başına, `vendor:product` ile taşınır ve ayırmayı libvirt
yapar. Dolayısıyla üstündeki her şeyi götüren şey **denetleyicidir**, cihaz
değil: bu makinede Bluetooth radyosu ile dizüstünün kendi klavyesi aynı xHCI'da
duruyor — radyoyu devretmek ucuz, denetleyicisini devretmek klavye demek.

**Ret ile uyarı ayrımı sabit: ret veriye, ekrana ve geri alabilmeye dairdir.**
Host'un bağlı olduğu, `fstab`'ında duran ya da takas aldığı bir disk; host'un
ekranını taşıyan kart; ve host'un **son** girdi aygıtı. Kaybolan bir klavye ya
da radyo misafiri kapatınca geri gelir — ama misafiri kapatmak da bir girdi
aygıtı ister, o yüzden sonuncusu reddedilir, geri kalanı yüksek sesle söylenip
geçilir.

**"Bu cihazı hangi misafir istiyor" da söylenir.** İki domain aynı kartı kalıcı
tanımında tutabilir ve bunu bugüne kadar hiçbir yer söylemiyordu. Satır iki
biçimde çıkar: `misafir tanımında` kalıcı tanımdan okunur ve domain kapalıyken
de durur; `şu an misafirde` yalnız koşan bir misafirin canlı olarak aldığı
aygıtlardır. **Hüküm bundan etkilenmez** — iddia, hükümler verildikten *sonra*
eklenir; bir misafirin cihazı istemesi devri ne engeller ne serbest bırakır.
libvirt sorulamıyorsa envanter yine tam çalışır ve **başlığında sorulamadığını
yazar**: boş bir satır "kimse istemiyor" demek değildir.

**İşaretin kuralı tektir ve iki veri yolunda da aynıdır: bedel varsa `!`, yoksa
`✓`.** Bir zamanlar iki kez yazılmıştı ve iki kopya birbirini tutmuyordu —
makinedeki tek Bluetooth radyosu, denetleyicisinin satırında bedel sayılıp kendi
satırında bedelsiz `✓` alıyordu.

> **`✓` "ölçülen bedel yok" demektir, "bedelsiz" değil.** Ölçülen şey dört
> sorudur; disk **içeriği hiç okunmaz** (`blkid`/`wipefs`/`FSTYPE` yok). Veri
> dolu ama bağlı olmayan bir disk de `✓` alır. Kip 2'nin insan onayı tam da bu
> yüzden var.

**Ve yalnız `✗` engeldir** — `!` uyarır, devri durdurmaz; hükmü okuyan iki komut
da yalnızca `✗`'e bakar.

---

## `install` — dört şey bilerek yapılmıyor

- **Paket kurulmaz.** Looking Glass'ın iki yarısı AUR'da; `install` onları ölçer
  ve yoksa komutu basıp durur. Olmayan bir modül için yapılandırma yazmak,
  sessiz başarısızlığın ders kitabı hâlidir. Ölçüm **paket adına değil ürüne**
  bakar (`modinfo kvmfr`, `looking-glass-client` var mı) — dağıtımdan bağımsız.
- **Karta dokunulmaz.** Ne `install` ne `selftest` bir PCI cihazını bağlar,
  çözer ya da probe eder. Devri libvirt hook'u yapar — **tek yazar**, bilerek.
- **`qemu.conf`'un `user`/`group` satırları yazılmaz**, yalnızca raporlanır:
  onların gerekçesi passthrough değil. vfioctl o dosyada **yalnızca**
  `cgroup_device_acl` satırına dokunur. İki düzenleme de satır kapsamlı, dosyayı
  yeniden yazan yok — bu yüzden birbirini ezmiyorlar.
- **Seans yarısı yazılmaz**, ölçülür ve **uyarı** olarak basılır. Reddedilmez:
  compositor kartı tutuyorsa `install` tam da bunun çaresidir — seat kuralı daha
  bir dakika önce diskte yoktu.

**Sudo modeli: `sudo tee`.** Araç root koşmaz, yetki yazma anında alınır.
Gerekçe: root şart koşulursa `doctor` da root altında koşma alışkanlığı doğar —
oysa yazmaması gereken tek komut odur.

**Kalıcı yapılandırma PCI adresi yazmaz.** Her iki udev kuralı da
`ATTRS{vendor}`/`ATTRS{device}` ile eşleşir. Sebep ölçüldü: bir disk takası
iGPU'yu taşıyınca sabit adrese bağlı kural ateşlemedi, symlink oluşmadı ve
compositor dGPU'yu tuttu — ve **üç hafta hiçbir şey hata vermedi**, çünkü hiç VM
başlatılmadı.

**`install --check` kalıcı bir araçtır**, tek seferlik bir doğrulama değil:
`/etc` kayar, paket güncellemesi dosya geri koyar, biri gecenin üçünde VT'den
kural düzenler. Sorusu şu — *bu makine hâlâ kurduğumuz şey mi?*

> **⚠ Hükmü KURULU koda göredir.** Klondan koşan bir doğrulama, makinede
> yürürlükte olanı ölçmez: bir kez `/etc` doğruydu ve fark görünmedi, oysa
> kurulu paket düzeltmeyi hiç taşımıyordu ve PATH'teki `vfioctl install` iki
> kuralı eski hâline **geri yazardı**. Aracın sürümü denetimin parçasıdır.

**Yedek silinmez, listelenir.** Bir `.bak`, o yola vfioctl ilk kez yazmadan önce
orada ne varsa onun kopyasıdır — başka bir aracın kurduğu makinede geriye kalan
tek kopya odur, ve ait olduğu dosya az önce silinmiştir.

**`uninstall` modüle dokunmaz:** dosyaları siler, ACL satırını geri alır,
`driver_override`'ı temizler — ama kartı nvidia'ya **canlı döndürmez**. O yol
makineyi üç kez kilitledi; reboot bedavaya yapıyor. Kart `vfio-pci`'deyken
**reddeder** (misafir sahibi olabilir).

---

## `selftest` — yoklayıcı testin parçasıdır

Kartı saniyede bir açan kısa ömürlü bir süreç (bu makinede waybar'ın `gputemp`
modülü) devri deterministik olmaktan çıkarıp **zar atışına** çeviriyordu;
düzeltmenin işe yarayıp yaramadığı ancak öyle bir süreç canlıyken ölçülebilir.

Bu yüzden `selftest` yoklayıcı yoksa ya da durdurulmuşsa **koşmayı reddeder** ve
her turda onun cpu deltasını basar — sıfır delta turu "sonuç geçersiz" yapar.
`--no-poller` bilerek sessiz taban çizgisi içindir, **kabul turu değildir**.

**Günlük `$XDG_STATE_HOME/vfioctl/selftest.log`'a yazılır, `/tmp`'ye değil:**
kurtarması reboot olan arıza, günlüğü de siliyordu — ve bir kez gerçekten sildi.

**`--domain`'in öntanımlı değeri yoktur, ve asimetri kasıtlıdır.** `--rounds`,
`--compositor`, `--poller` **nasıl** test edileceğini söyler; öntanımlıdırlar.
`--domain` **neyi** söyler — hedefi araç kendi seçerse, okuyucunun ölçüldüğünü
sandığından başka bir şeyi ölçmüş olabilir. Öntanımlı `win11` idi; makinenin
misafiri `win11-nvme` olunca eski ad **çözünmeye devam etti**, yani argümansız
çağrı hata vermeden beş turu başka bir misafirde koşar ve sonucu kabul ölçütü
diye raporlardı — çıktının hiçbir yerinde hangisi olduğu yazmadan. Kaynağa
yazılmış ad, yalnızca yazıldığı makineyi korur. O yüzden eksik `--domain` bir
**rettir** (rc 2): tanımlı domain'ler listelenir ve eksik bayrağı eklenmiş çağrı
basılır. Kural, eksik tty'ninkiyle aynı: **cevaplanmamış soru "evet" değildir.**

**Ad `selftest`, `handover` değil** — komut kartı hiç ellemiyor, fiilî devri
hook yapıyor. "handover" adı bir gün gerçekten devreden bir kip ima eder, ve
ikinci bir yazar tam olarak makineyi üç kez kilitleyen şeydi.

**`selftest` seans yarısının ölçüldüğü yer değildir.** Preflight'ı "compositor
kartı şu an tutuyor mu" diye bakar ve tutuyorsa turu hiç başlatmaz; ama neyin
gerektiğini ve nereye kurulacağını söyleyen komut `doctor`. `selftest`'in sorusu
daha dar ve daha pahalı: gerçek bir devir, gerçek bir misafirle, art arda beş
kez.

---

## `guest usb` — neden `passthrough`'un bir bayrağı değil

`passthrough` **kapalı** bir domain'in saklı tanımını düzenler ve kartı
başlangıçta hook taşır; `usb` **koşan** bir misafire takar ve hiçbir iz
bırakmaz. Tek komutta toplamak, bir bayrağın *"domain kapalı olmalı"* ile
*"domain koşuyor olmalı"* arasında karar vermesi demek olurdu.

**Kalıcı hiçbir şey yazılmaz.** Yalnızca `--live`, asla `--config`: domain'in
saklı tanımı hiç değişmez, ödünç verilen aygıt misafir kapanınca libvirt
tarafından host'a geri verilir. Yani **misafiri kapatmak her zaman tam bir geri
almadır**; girdi aygıtı kuralının tek başına yetmesini sağlayan da bu.

**Devir hook'u bu yola hiç karışmaz.** Hook `type='pci'` süzer, USB hostdev'i
hiç görmez (ölçüldü: yalnız USB taşıyan bir XML'e `no handover` diyor); zaten
hook'lar domain başlarken koşar, canlı takmada koşmazlar. Kartı taşıyan tek
yazarın hook olduğu ilkesi bozulmuyor — burada ayırmayı libvirt'in kendisi
yapıyor, ve belgesi bunu USB için zaten üstleniyor (`managed` özniteliği
**yalnızca PCI** için okunur).

**Kanıt iddia değil ölçümdür:** komut takmadan önce ve sonra host tarafındaki
sürücüleri okur (`btusb` gitti mi), domain'in canlı XML'ini okur, ve ajan varsa
**misafirin kendi aygıt envanterini** sorar (`Get-PnpDevice`). Aynı
`vendor:product`'tan iki tane takılıysa devir yapılmaz — libvirt hangisini
alacağını ayırt edemez.

---

## `guest eject` — neden bir fiil gerekti

`build` cevap dosyası ISO'sunu takıyor ve kendisi çıkarmıyordu. Ölçüldü: bir
domain, kurulumu bittikten çok sonra hâlâ taşıyordu ve aynı domain'de Windows
ISO'su **boot order 1**'deydi. İkisi birlikte, sonraki açılışta gözetimsiz
Setup'ı yeniden koşturabilecek bir tanım demek — ve cevap dosyası `DiskID 0`'ı
siliyor.

**Ortamı çıkarır, sürücüyü değil.** `<disk device='cdrom'>` yerinde kalır, yalnız
`<source>` gider — libvirt'te "eject" budur; sürücüyü silmek altındaki SATA
birimlerini yeniden numaralar ve kurulmuş bir misafir sürücü harflerini
hatırlar. Boşaltılan sürücü `boot order` taşıyorsa bu **söylenir**: firmware
sıradaki girdiye geçer.

**`--drives` yine de söker, ve yukarıdaki cümle onun korumasının gerekçesidir.**
Yeniden numaralama bir **komşuluk** sorunudur: sürücülerin veriyolunda başka
disk yoksa kayacak birim de yoktur. Kurulan misafirlerde durum tam olarak bu —
kip 2'de sistem diski devredilmiş bir NVMe **denetleyicisi**, kip 1'de şablon
qcow2'yi **virtio**'ya koyuyor (`vda`), yani iki kipte de SATA'daki tek şey
sökülecek sürücülerin kendisi. O yüzden soru *"hangi kip"* değil **"bu
veriyolunda başka disk var mı"**: cevabı tanımın kendisi veriyor ve henüz
kurulmamış bir yerleşim için de doğru kalıyor.

**Uyarmaz, reddeder** — zarar misafirin içine düşer (sürücü harfleri), yani
aracın ne görebildiği ne geri alabildiği bir yere. Ölçüldü (2026-09-03,
sentetik iki tanım): SATA'da disk varken komşu bulunuyor, sistem diski
virtio'dayken liste boş.

**`--all` ister**, çünkü sürücü giderken ortamı da götürür ve *"kurulum ISO'su
da gidebilir"* tam olarak `--all`'ın cevapladığı sorudur; bir bayrağın başka
bir bayrağın sorusunu cevaplaması bu dosyanın her yerde kaçındığı biçim. Geri
alma yine tek `<disk>` bloğu (`virsh edit`), ve sonraki bir `build` kendi
sürücülerini zaten yazıyor — yani tek yönlü bir şey yok.

**Hiçbir dosya silinmez** — ISO'lar yerinde durur; silme `clean`'in işidir. Bu
yüzden komutun kendi onayı yok: geri takmak `virsh edit` ile tek satır.
Varsayılan yalnız cevap dosyasını çıkarır, çünkü oraya onu bu araç koydu ve tek
başına bir açılışı yıkıcı yapan disk odur; kurulum ISO'su ile virtio-win
kullanıcının seçimi (onarım açılışında işe yarar) ve ancak `--all` ile giderler.

---

## `guest nvme` — tek yazar, hep ya hiç, K14

**Hep ya hiç, ve bunu donanım söylüyor.** PCI devri bütün IOMMU grubunu taşır;
denetleyicinin yarısı diye bir şey yok. Diskin bir kısmı host'ta kalacaksa cevap
bu komut değil: denetleyici yerinde bırakılır ve misafire ham bölüm verilir
(virtio-blk).

**Red K14'ün sert korumasıdır ve bayrağı yoktur.** Bağlı, `fstab`'da duran ya da
takas alan bir disk devredilmez; hükmü bu komut türetmez, `inventory`'den sorar
— **tek sahip**, çünkü ikinci bir tablo sessizce kayan tablo olur.

**`--detach` yalnız bu aracın bıraktığı satırı siler.** `managed='no'` kart
bloğunu reddeder — onu devir hook'u bağlar. `managed='yes'` bir bloğu ise ancak
iki işaretten biri varsa siler: kimlik kaydı o adresi adlandırıyorsa, ya da
adres hâlâ bir NVMe denetleyicisi taşıyorsa. Adreste hiç cihaz yoksa da siler
(bayat satır tam olarak budur). Geriye kalan tek hâl — kaydı yok **ve** adreste
başka bir canlı cihaz var, ör. başka bir aracın taktığı ağ kartı — reddedilir ve
`virsh edit`'e yollar.

**Neden `passthrough`'un bir bayrağı değil:** ikisi de kapalı domain'i düzenler,
ama `passthrough` kartı verir ve kartı **hook** taşır; bu komut depolama verir
ve onu **libvirt** taşır. Tek bayrağa indirmek, iki farklı taşıyıcıyı tek adın
altına saklamak olurdu.

### `managed='yes'` — kartın tersi, ve aynı ilkeden

Kartın zaten bir yazarı var: devir hook'u, nvidia yığınını belirli bir sırayla
boşaltmak zorunda. Oraya libvirt'i de sokmak aynı sysfs yollarına ikinci bir
yazar koymak olurdu — ve bu makineyi üç kez kilitleyen şey tam olarak buydu. O
yüzden kart `managed='no'`.

Diskin böyle bir yazarı yok ve gerekmiyor: `nvme` unbind'da bırakıyor, probe'da
geri alıyor. Yani disk için **tek yazar libvirt'tir**, ve `managed='yes'` onu
tek yazar yapan şeydir. Aynı tek-yazar ilkesi, ters yönde.

> **⚠ libvirt yolu çekirdek günlüğünde sessiz değildir.** Gidişte libvirt ayrıca
> **PCI reset** atar (`vfio-pci 0000:02:00.0: resetting` / `reset done`),
> dönüşte tam bir `nvme` probe'u basılır (7 satır) ve o satırlar **açılıştakiyle
> birebir aynıdır**. Hata değil, normal probe — karşılaştırılmazsa arıza sanılır.

### Boot'ta kalıcı bağlama BİLEREK yapılmadı

`modprobe.d ids=` ya da udev `driver_override` diski her açılışta `vfio-pci`'ye
çivilerdi, ama anahtarı `vendor:device` olurdu — o bir **model** adıdır,
sürücünün kendisi değil. Boot diski aynı modelden olan bir makinede kural boot
diskini kapar, üstelik bu aracın korumaları koşamadan; belirtisi **açılmayan
makinedir**.

K14'ün koruması ancak host'un bağlarını ve `fstab`'ını okuyabildiği yerde dürüst
olabilir — o yer de burasıdır, erken boot değil.

### Elenen yol: NVMe'yi `vfio.conf`'a alıp hook'a bağlatmak

Kapı "herhangi biri", eylem **"hepsi"** — `$DEVICES` bir menü değil **bir IOMMU
grubu**. Kartı isteyen misafir diski de alırdı, diski isteyen kartı da. Deneyle
de kapandı (hook'un `VFIO_HOOK_CHECK` kipi). Aynı ölçüm bir sınıfı kapatıyor:
*"şu cihazı da `vfio.conf`'a ekleyelim"* önerisi, cihaz kartın grubunda değilse
aynı yerde düşer.

---

## `build` — iki kurulum kipi, ve ikisi birbirini dışlar

Kip 1 `--disk ~/.images/x.qcow2` der, kip 2 `--system-nvme 0000:02:00.0`.
**Değişen tek şey `build`'in satırıdır** — `passthrough`, `setup`, `status`,
`clean` iki kipte de birebir aynı komutlar. Yeni bir fiil yok, çünkü domain
tanımlayan ikinci bir kod yolu ikinci bir cevap demek olurdu.

**Bayrak `--disk`'in yerine geçer, yanına değil.** İkisi birden verilirse
reddedilir: bir domain'in bir sistem diski olur, ve `clean`'in iki hedefi olmaz.
`--size` de kip 2'de reddedilir — o kip imaj üretmiyor.

**Bu komut ile `guest nvme` farklı sorulara cevap verir.** `nvme --attach`
misafire **ikinci bir disk** verir; sistem diskini fiziksel bir denetleyici
yapmak `build`'in bayrağıdır. Denetleyici bir kez sistem diski olarak
yazıldıysa `nvme --detach` onu **mutlak** reddeder ve bunun bayrağı yoktur: izin
verilseydi geriye açılmayan bir domain ve hiçbir komutun geri koyamayacağı bir
disk kalırdı, çünkü boot sırasını yalnız `build --system-nvme` yazar ve o da
diski baştan bölümlüyor. Çıkış yolu `clean`'dir — diski **içeriğine dokunmadan**
serbest bırakır.

### Kurulum diski siler, ve son kapı insandır

Cevap dosyası `DiskID 0`'ı baştan bölümlüyor, ve envanterin `✓`'i *"host onun
üstünde durmuyor"* demek — **"boş" demek değil**. O yüzden kip 2 diski **model +
seri** ile yazar ve `EVET` yazılmasını bekler; `--confirm-wipe` ile geçilir, ve
**tty yoksa soru sorulamadığı için tur reddedilir** (sorulacak kimse olmaması
onay değildir).

Bayrak bilerek `--yes` değil: `setup`'ın `--yes`'i *"kartı masaüstünün içinden
devret"* demek ve `build --setup` aynı yolu sürüyor — `confirm_plain_vt` onu
**aynı namespace'ten** okur, yani tek bayrak iki onayı taşırdı, ve **yazılmadığı
hâlde verilen** onay, kimsenin fark etmediği onaydır.

**Kapının fiilen ateşlemediğini bilmek bu kararı değiştirmiyor, ve sebebi
yazılsın:** düz VT sorusu yalnız domain **NVMe olmayan** bir PCI işlevi
istediğinde sorulur (`risky = {c for c in claims if not _is_nvme(c)}`), oysa
`build`'in ürettiği domain kartsızdır — kartı sonradan `passthrough` ekler. Yani
`build --setup` bugün o kapıya varmıyor. Bayrağın ayrı adlandırılması buna
rağmen doğru: iddia kümesi domain'in tanımından geliyor, ve tanımı değiştiren
bir sonraki bayrak kapıyı sessizce ateşler hâle getirebilir.

### Ölçülen ve ölçülmeyen (kip 2)

Ölçülen: libvirt `<boot order>`'ı `<hostdev managed='yes'>` içinde kabul ediyor
ve geri okumada aynı yerde duruyor; domain'in `<metadata>`'sı devredilen
denetleyicinin kimliğini (`model`, `serial`, `ids`) `role="system"` ile birlikte
aynen koruyor.

2026-08-19'da gerçek bir boot ile ölçülenler: OVMF namespace'i **önyükleme adayı
olarak listeliyor** (`UEFI <model> <seri> 1`, üstünde ESP olmadığı hâlde), ve
Windows Setup'ın gördüğü **tek** disk `Disk 0` — yani cevap dosyasının hedefi
devredilen denetleyicidir. Kurulumun kendisi de ölçüldü: gözetimsiz tur
devredilen denetleyiciye **8 dk 8 sn**'de tamamlandı, misafir o diski `Disk 0`
olarak `IsBoot`+`IsSystem` ile dört bölümlü GPT üstünde gösteriyor, ve kurulum
ortamı çıkarıldıktan sonra **hiç CD yokken 10 sn**'de oradan açılıyor.

Aynı turda ölçülen ikinci şey: kip 2'de **üç virtio sürücüsünden ikisi**
gerekiyor — `NetKVM` (ağ) ve `vioserial` (ajanın kanalı) bir cihaza bağlanıyor,
`viostor` sürücü deposunda kalıyor ve hiçbir cihaz talep etmiyor, çünkü diski
Windows'un kutu içi `stornvme`'i sürüyor.

> **⚠ İki taraf FARKLI seri alanı gösterir, ve bu disk karışıklığı değildir.**
> Misafirin `SerialNumber`'ı namespace **EUI-64**'üdür; host'un `by-id`/`wwid`'i
> **denetleyici serisini** kullanır, çünkü Linux EUI-64'ü *"Ignoring bogus
> Namespace Identifiers"* deyip atar ve sysfs'te `eui`/`nguid` dosyaları hiç
> doğmaz. İkisini karşılaştıran bir tur "yanlış disk devredilmiş" sanır;
> kimliğin ölçütü **model + boyut + `vendor:device`**.

### `--adopt` — fiil değil bayrak

`clean` diski silmediği için ortaya bir nesne çıkıyor: **üstünde çalışan bir
Windows olan, domain'i olmayan fiziksel disk.** Onu geri alacak yarı iki komuta
bölünmüştü ve ikisinde de eksikti — `build` yalnız silerek kuruyor, `nvme
--attach` boot sırasını yazmıyor. `--adopt` o eksik yarı: domain'i diskin
etrafında tanımlar, **kurmaz**.

**Gerekçesi ölçülü değil yapısal:** domain tanımlayan ikinci bir kod yolu ikinci
bir cevap olurdu, ve ayrışan taraf, bir domain'i yanlış tanımlayana kadar
kimsenin okumadığı taraf olur. Böylece şablon, `<metadata>` kaydı
(`role="system"`), K14 kapısı ve `guard()` olduğu gibi kullanılır. `--adopt`
yalnız `--system-nvme` ile geçerlidir: kip 1'de `clean` qcow2'yi zaten siliyor,
geriye sahiplenilecek bir şey kalmıyor.

**Silme yolu atlanmıyor, erişilemez oluyor** — bayrağın bağlayıcı tasarım ölçütü
buydu. Sahiplenme turu cevap dosyasını **üretmiyor**, yardımcı ISO'yu
**kurmuyor**, domain'e **hiçbir ortam takmıyor**, sonra **tanımı geri okuyup**
yüklü tek bir CD-ROM'da bile turu reddediyor, ve misafiri **hiç başlatmıyor**.
Koşula bağlı olarak atlanan bir silme, koşulun yanlış hesaplandığı gün
gerçekleşen bir silmedir.

**Önyüklenebilirlik sınanmaz.** Ölçmek diskin içeriğini okumayı gerektirir, oysa
bu araç hiçbir yerde okumaz — `inventory`'nin `✓`'i "boş" demediği gibi bu
bayrağın sessizliği de "açılır" demez. Tur domain'i tanımlar ve bunu söyler;
cevabı ilk başlatma verir ve o komut kullanıcınındır.

**O komut bir kez koşuldu, ve cevap evet** (2026-08-19): kip 2 ile kurulmuş bir
disk `clean` ile serbest bırakıldı, `--adopt` ile yeniden tanımlandı ve **12
saniyede açıldı**. Bu, aracın hükmünü değiştirmez — turun sessizliği hâlâ bir
vaat değil — ama bir tuzağı kapatıyor: `clean` domain'i `undefine --nvram` ile
kaldırdığı için sahiplenen domain **taze NVRAM**'le doğar, yani Windows'un
firmware'e yazdığı önyükleme girdisi orada yoktur. Ölçülen: bu engel değil, yol
kendini onarıyor.

**Bu tur `EVET` sormaz, çünkü silecek bir şeyi yok** — ama `--confirm-wipe` ile
birlikte verilirse **reddeder**: silme onayı, silmeyen bir turda sessizce kabul
edilmez. `--setup` de reddedilir; bu tur misafiri başlatmıyor.

### `--host-smbios` — lisans sorusu, gizlenme sorusu değil

**Ne:** host'un SMBIOS type 0 ve type 1 tabloları (`/sys/class/dmi/id`)
misafire `-smbios` argümanı olarak yazılır; öntanımlı kapalı, `guest smbios`
aynı çifti var olan domain'e yazar/kaldırır. **Neden:** QEMU'nun kendi
tablolarıyla kurulan Windows bu makinenin dijital lisansıyla etkinleşmiyor
(kullanıcının 2024 zincirindeki ölçümü); 2024 hâli sabit dizelerle elle yazılmış
`qemu:commandline`'daydı ve `build --force` onu düşürüyordu. Araç eliyle
yazılınca şablondan gelir ve turla birlikte yaşar.

**Neden `qemu:commandline`, libvirt'in `<sysinfo>`'su değil — ölçüldü
(2026-09-01, libvirt 12.7.0, QEMU 11.1.1).** `<sysinfo>` bir `uuid` girdisi
taşıyorsa domain `<uuid>`'siyle eşit olmak zorunda — aksi hâlde `define`
*"UUID mismatch between &lt;uuid&gt; and &lt;sysinfo&gt;"* ile düşer; domain UUID'sini host'unkine
çevirmek libvirt için yeni bir domain, ve swtpm durumu eski UUID'yle dizinli.
Komut satırında libvirt `-uuid`'yi **önce**, `qemu:commandline`'ı **sona** yazar;
QEMU'da sonraki `-smbios type=1,uuid=` öncekini ezer (`info uuid` ile çıplak
`-S` makinede ölçüldü). libvirt kendi UUID'sini tutar, misafir host'unkini
görür. Looking Glass'ı taşıyan blok aynı bloktur — ikinci bir blok da geçiyor
(ölçüldü), tek blok tercih; okunacak ve düzenlenecek tek yer.

**Yalnız type 0 ve 1**, çünkü etkinleşen yapılandırma o ikisiydi; 2/3/11
lisans denetiminin ne okuduğu hakkında tahmin olurdu.

**Seri ve UUID root ister, ve yalnız tanıma gider.** 19 alan herkese açık, dört
alan (`product_serial`, `product_uuid`, `board_serial`, `chassis_serial`) root —
ölçüldü. Tur **başında** tek `sudo cat`; okunamazsa tur reddedilir, çünkü
onlarsız yazılan tablo lisansı taşımaz ve bu, özelliğin kapatmak için var olduğu
sessiz arızanın kendisidir. Depoya yalnız okuyan kod girer; ekrana maskeli
basılır.

**Lisans host'un doğru tablolarına değil, etkinleşen misafirin sunduğu
dizelere bağlı — ölçüldü, ve biçimi o belirledi.** 2026-09-01, `win11-test`,
aynı boot dizisi, tek değişken iki `-smbios` dizesi: "sadık" biçimde (virgül
QEMU'nun `,,` kaçışıyla korunmuş, type 1'de `version=1.0`) misafir host
tablolarını birebir gördü, `slmgr /ato` `0x803F7001` dedi; 2024 satırının
biçiminde (virgül **atılmış**, type 1 yalnız manufacturer/product/serial/uuid/
family, o sırayla) aynı misafir anında etkinleşti. Dijital lisans Microsoft
tarafında 2024 misafirinin gösterdiği dizelerin hash'iyle duruyor; araç bu
yüzden virgülü atar, alanları o sırayla yazar, `product_version`/`product_sku`
yazmaz, ve dizeyi turdan tura bayt bayt sabit tutar — `smbios` tam da bu
yüzden "değişiklik yok" diyebiliyor. **Ayrılmayan:** iki farktan hangisi hash'i
taşıdı — etkinleşen biçimin kaydı sunucuya girdikten sonra yakın varyant
toleransı ölçer, değişkeni değil. `status` üç okumayı ayrı basar (tanım,
misafirin gördüğü, Windows'un lisans durumu) çünkü üçüncüsü ilk ikisinden
türetilemez: B1 kolunda ilk ikisi eşleşti, üçüncüsü hayırdı.

**Yapmadıkları:** hypervisor biti, KVM imzası, `vendor_id`, ACPI OEM kimliği.
Bunlar ayrı bir soru (misafirin sanal olduğunu gizlemek) ve bu bayrak onu
sormuyor.

### `--secure-boot` — yetenekli firmware ile kurulu anahtar ayrı cümleler

Şablon baştan beri Secure Boot **yetenekli** bir firmware tanımlıyor; Windows
11'in donanım denetimini bypass'sız geçmesinin sebebi o. Ama yetenekli olmak
anahtarların kurulu olduğunu söylemez, ve bayrak tam o ikinci cümleyi yazıyor.
Öntanımlı kapalı. `virt-firmware` (`extra`) eksikse tur **başında** reddedilir,
sessizce atlanmaz.

**Kanca yeri ölçüldü ve tek.** `define` firmware'i çözüp `<loader>` + `<nvram>`
yollarını XML'e yazar ama **dosyayı oluşturmaz**; libvirt onu **başlatmada ve
yalnız yoksa** üretir. Enrollment bu yüzden define'dan sonra, ilk `start`'tan
önce yapılır — araya konan varstore olduğu gibi kullanılıyor (sha256 `start`
boyunca değişmedi; firmware kendi değişkenlerini üstüne yazdı).

**XML durumu söylemez, o yüzden ikinci sinyal tutuluyor.** `enrolled-keys='no'`
satırı anahtarlı misafirde de anahtarsızda da aynıdır — libvirt'in dosyayı
*nasıl üreteceğini* anlatır, içinde ne olduğunu değil. Araç metadata'ya
`<secure-boot enrolled="yes" at="…"/>` yazar ve `status` **varstore ile kaydı
yan yana** basar; çelişirse **ÇELİŞKİ** der. Sessiz gerileme (nvram silinir →
SB kapanır, hata yok, rc=0) başka hiçbir yerde görünmüyor: `clean`,
`build --force` ve `virsh undefine --nvram` üçü de o yolu açar.

**Sondanın kapsamı:** varstore *değişken adlarını* ve `SecureBootEnable`'ı
söyler; `SecureBoot`/`SetupMode` edk2'de **volatile**, dosyaya hiç düşmezler —
*"şu anda zorluyor mu"* misafirin cümlesidir (`Confirm-SecureBootUEFI`).

**Tanımı yeniden yazan komutlar varstore'a dokunmuyor** — ölçüldü `eject` ve
`passthrough` için (2026-09-02 n=2, 2026-09-03 n=2 daha; sha256 sabit, SB satırı
çelişkisiz). Dosyayı değiştiren şey misafirin kendi açılış/kapanışıdır.

### `--memory` ve `--vcpu` — bellekte red, işlemcide uyarı

Ayrımın sebebi mekanizma:

- **Bellek paylaşılmaz.** Misafire verdiğiniz host'ta yoktur — bu makinede
  ölçüldü: 8192 MiB'lik misafir koşarken QEMU'nun RSS'i 8.581.876 kB, ve host'un
  kendi kullanımı 3458 MiB'den 12.244 MiB'ye çıkıyor (host misafir altında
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
kararın verildiği yere koymak: `doctor` aralığı basar, `guest build` kullandığı
değeri aynı tavanın yanında basar.

**`doctor`'ın bastığı aralık `guest build`'in kabul ettiği aralığın tam
kendisidir** — arada "kabul ama uyarı" bandı yoktur (sınandı: 23711 kabul, 23712
ret). İkisi de aynı ölçümü **canlı** okur; saklanan ikinci bir kopya yoktur.
Host'a ayrılan payın kendisi (4096 MiB) yukarıdaki ölçüme çapalıdır, ama **tek
bir çalışma noktasından** alınmıştır: bu masaüstü, tek misafir, tek an. Daha
ağır bir host oturumu daha fazlasını ister.

### `--debloat` ve `--disable-defender` — neden iki ayrı bayrak

İkisi ayrı bayrak, çünkü ayrı **anlara** yazıyorlar; ve ayrı olmalarının sebebi
bir ölçüm.

**`--debloat` specialize'da koşar** — çalışan Windows'un içinden. Önyüklü
uygulamaları bir katalogdan kaldırır, telemetriyi kısar, SmartScreen/SAC'ı
kapatır, cihaz şifrelemesini engeller (`PreventDeviceEncryption`) ve özellik
güncellemelerini erteler. Seçiciler ve tweak komutları
`cschneegans/unattend-generator`'dan okundu, telemetri anahtarları Microsoft
Learn'den doğrulandı.

**Kataloğun boyu düz metne yazılmaz, okunur.** 2026-09-03'te **63 seçici**
(46 paket + 15 capability + 2 feature); üst akış aynı gün 75 taşıyordu.
Bağlayıcı olan sayı değil kaynağıdır — `guest/templates/debloat.ps1`'in üç
tablosu, ve turun kendi raporu aynı üçlüyü basar. Elle yazılmış bir sayı
burada bir kez dondu: yazıldığı **gün** seçici eklendi ve altı ayrı yerde
`47` kaldı, oysa araç `46` diyordu.

**İş iddia değil ölçümdür:** betik her adımı
`C:\Users\Public\vfioctl-debloat.jsonl`'e JSON satırı olarak yazar (her registry
yazması **geri okunur**), tur sonunda `report_debloat` bunu ajanla okuyup
özetler, ve `guest debloat` sonradan yeniden okur.

**Ama geri okuma da yetmeyebilir, ve bunun bir emsali var: Başlat'ın
sabitlenmiş ızgarası.** `ConfigureStartPins` doğru yola (`PolicyManager\current\
device\Start`) doğru değerle (`{"pinnedList":[]}`) yazılıyordu, geri okuma
`ok=True` diyordu, ve ızgara **yine dolu geliyordu** — üstelik döşemelerin bir
kısmı aynı betiğin az önce kaldırdığı uygulamalara ait güdüklerdi. Yani rapor
doğru, hüküm yanlıştı: *yazıldı* ile *işe yaradı* aynı cümle değil. Eksik olan
`ConfigureStartPins_ProviderSet = 1` — PolicyManager'ın *"bu değeri bir sağlayıcı
koydu"* işareti; onsuz değer, motorun sahiplenmediği bir alanda tek başına
duruyor. Kaynağı üst akışın açık PR'ı (#411, *"not working on 26200.8521 and
newer"*), ve **başkasının iddiası olduğu için ölçülene kadar damgalı durdu**:
aynı misafir, aynı bayraklar, aynı imaj, tek fark o DWORD → 12 döşeme ↔ hiç
sabitleme bölümü yok.

**Şifreleme engelinin kapsamı ölçüldü, ve kapsam dar:** `PreventDeviceEncryption`
yalnız **kip 2**'de bir şey yapar, çünkü şifrelemeyi tetikleyen şey diskin
kendisidir. Altı kurulum turu, kollar kurulmuş: qcow2 misafir Secure Boot
altında da, host SMBIOS kimliğiyle de hiç şifrelemiyor — dolayısıyla o
misafirde alınmış hiçbir *"şifresiz"* okuması bu anahtar hakkında bilgi
taşımaz, ve bir tur tam bu yüzden yanlış bir kanıt sanılmıştı. Fiziksel NVMe'de
ise anahtarsız kurulum OOBE'de (+6 dk) clear key'li BitLocker doğuruyor,
anahtar yazılı kurulum +17 dk'da hâlâ şifresiz; iki tur arasında adı konmuş tek
fark anahtar. Kapsam: kol başına n=1, tek makine, tek imaj (25H2 26200.8875).

**Defender'ı `--debloat` tek başına kapatamaz — ölçüldü, iki kol da işlemez.**
windowsPE `RunSynchronous` imaj uygulanmadan **önce** koşuyor (`setupact.log`:
exit 0, kovan yok); specialize'da canlı kovan **Tamper Protection**'a takılıyor
(rc=1, `WinDefend Start` 2'de kaldı). SmartScreen ve SAC — Defender servisi
değiller — yine kapanır. Tepsiyi gizleyip bildirimleri susturan anahtarlar
yalnız Defender **gerçekten kapalıysa** yazılır: açık ama sessiz bir Defender en
kötü durumdur.

**`--disable-defender` bir aşamayı değil kurucuyu değiştirir.** Defender'ın
kapatılabildiği tek an, uygulanmış imaj henüz **offline** iken — ne çalışan bir
OS, ne Tamper Protection — ve Windows Setup o anı hiç vermez. Bayrak verilince
cevap dosyasının `<DiskConfiguration>` + `<ImageInstall>` bloğu **çıkar**,
yerine `pe-install.cmd` geçer: bölümlemeyi (GPT: 260 MB ESP + 16 MB MSR + OS),
`dism /Apply-Image`'i, `bcdboot`'u ve cevap dosyasını `Panther`'a kopyalamayı
vfioctl kendisi yapar, sonra **offline kovanda** altı Defender servisini
`Start=4`'e çeker ve `wpeutil reboot` ile setup.exe'yi durdurur.
`cschneegans/unattend-generator` da tam olarak böyle yapıyor — Defender seçeneği
yalnız o modda açılıyor (`Main.cs:443`).

**Kanıt iki bağımsız kanaldan alınır:** `report_pe_install` WinPE günlüğünü
hedefe kopyalar (`C:\Windows\Setup\Scripts\vfioctl-pe.log`) **ve** açılmış
sistemdeki `WinDefend` servisini ayrıca okur — "kapalı" ancak ikisi birden
söylüyorsa yazılır.

**Etki alanı `--debloat`'tan büyüktür:** imajı Setup değil bu araç uygular, ve
bir hata kurulumu yarıda bırakır. `pe-install.cmd`'nin her adımı denetlenir ve
hata **durdurur** — ekran açık kalır, günlük hedefe kopyalanır, reboot edilmez.
Yani turun yeniden başlaması tek başına *"adımlar geçti"* demektir.

**Üç kolun üçü de ölçüldü.** Kip 1, SB'siz: 6 dk 45 sn rc=0 (2026-09-03).
Kip 1, SB'li: 5 dk 46 sn rc=0 — SB kurulumu geciktirmiyor. **Kip 2, SB + host
SMBIOS + `--debloat` + `--disable-defender` birlikte: 6 dk 49 sn rc=0**
(2026-09-03, `win11-nvme`), `diskpart` fiziksel NVMe'yi hedefledi, PE günlüğü
altı servisi de offline kovanda `0x4` okudu, açılmış sistemde
`WinDefend Start=0x4` + `IsTamperProtected=False` + `MsMpEng` süreç sayısı 0.

**Bölüm düzeni mekanizmanın bağımsız kanıtıdır:** pe-install'ın kurduğu disk
**üç** bölümlüdür (ESP + MSR + OS) ve Setup'ın kurtarma bölümü **yoktur** —
aynı diskin Setup'la kurulmuş hâli dört bölümlüydü. Host'tan `lsblk -f` ile
görülür.

**Ölçülen ve şaşırtan:** `--debloat` kurulumu uzatır (specialize **55 sn**), ama
iki bayrak birlikte verildiğinde tur **kısalıyor** — aynı makine, aynı disk,
aynı ISO, tek fark iki bayrak: 8 dk 34 sn (bayraksız, 2026-09-02) → 6 dk 49 sn.
Sebep `--disable-defender`'ın kendisi: `dism /Apply-Image` yolu Setup'ın kendi
imaj uygulamasından hızlı. İki tur da n=1.

---

## `setup` — sıra bir bağımlılıktır

`setup`, `guest/windows/` altındaki betikleri misafire iter ve sırayla koşar.
Sıra keyfi değil: ekran topolojisinin yalıtacak bir şeyi olması için önce
VDD'nin ekranı doğmalı, VDD'nin render edeceği kartın da adını taşıyabilmesi
için önce sürücüsü kurulmalı. **Sürücü adımı yalnızca domain kartı alıyorken
koşar** — kartsız provada kurulacak bir şey yok.

Bu yüzden her adım **kurucunun çıkış kodunu değil misafirin envanterini** okur:
VDD'nin oluşturduğu monitör, LG servisinin durumu, topolojinin kendi hükmü.
VDD'nin render edeceği bağdaştırıcı da misafirde keşfedilir (`--gpu-name` ile
geçilebilir): adı yalnızca Windows bilir, ve yanlış ad *"LG bağlanıyor ama hiç
kare gelmiyor"* olarak görünür. Turun sonunda bu iddia da ölçülür — Looking
Glass host'un kendi günlüğünden **hangi bağdaştırıcıda yakaladığı** okunur, ve
VDD'ye verilenle uyuşmuyorsa tur düşer.

> **⚠ Bir hükmü bağımsız doğrulamak, başka bir aletle ölçmek değildir.** Aletin
> o kanaldan doğru cevap verdiği de bilinmelidir:
> `[System.Windows.Forms.Screen]::AllScreens` misafirde `WinDisc 1024x768`
> dedi — ne ad ne çözünürlük tutuyordu. Sebep: **`guest-exec` oturum 0'da
> koşar, orada ekran aygıtı yoktur.** Doğru alet
> `Get-CimInstance Win32_VideoController`.

### Looking Glass'ın iki yarısı aynı release olmak zorunda

Ayrıysa istemci paylaşımlı belleği reddeder ve arıza *"görüntü hiç gelmiyor"*
diye görünür — yani çalışmayan bir devirden **ayırt edilemez**.

Bu yüzden sürüm üç yerden okunur, hiçbiri elle yazılmaz: ana makinede **kurulu
istemcinin** sürümü (PATH'teki ikili çözülür, sahibi pakete sorulur), depoda
`guest/windows/looking-glass.ps1`'in pin'i (`$Version`/`$Url`/`$Sha256` — üçü
birlikte), ve misafirde **koşan** host uygulamasının kendi günlüğü.

`doctor` ilk ikisini karşılaştırır (misafir gerekmez; yumuşak uyarı — devri
değil görüntüyü engelleyen bir fark), `setup` uyuşmazlıkta LG adımını **hiç
koşmaz** ve indirme adresini istemcinin sürümünden türetip basar, `status`
misafirdekiyle istemcidekini yan yana yazar. Sürümü okunamayan bir makinede
cevap "bilinmiyor"dur ve uyuşmazlık sayılmaz.

---

## `passthrough` — kartı yalnızca hook taşır

Komut yalnızca **kapalı** bir domain'i düzenler ve `managed='no'` yazar: çalışan
bir misafire hostdev takmak da, libvirt'e cihazı kendi çözdürmek de karta ikinci
bir yazar demek olurdu.

**Kart domain'e ayrı bir adımda girer, çünkü ayrımı korumaya değer.** Kartsız
domain, masaüstü canlıyken istenildiği kadar sürülebilir — hata ayıklama turu
kimseden bir şey götürmez. Kart girdiği anda tur bir **devir** turu olur ve düz
VT'den koşulur. İki tur **tek bir şeyle** ayrılır; sonucu okunabilir kılan da
budur.

**Kart `managed='no'` olduğu için "başladı + `vfio-pci`" tek başına makbuzdur:**
host sürücüsü kartı tutuyor olsaydı domain hiç başlamazdı.

---

## `clean` — yıkıcı yol yalnız kendi misafirlerine

`build` tanımladığı her domain'i kendi ad alanında işaretler; `clean` işaretsiz
bir domain'e ve başka bir domain'in diskine dokunmaz. **Ad listesi tutulmuyor** —
o, yalnızca yazıldığı makineyi korur.

**`clean` fiziksel diske dokunmaz.** Domain'i ve çalışma dizinini kaldırır, sonra
sistem diskinin **kimliğiyle** orada durduğunu ve silinmemesinin bilerek
olduğunu söyler. Silme komutu **basılmaz**: `wipefs` yalnız imzayı, `blkdiscard`
bütün namespace'i, `nvme format` LBA boyutunu da değiştirebilir — üçü aynı şey
değil ve hiçbiri bu makinede ölçülmedi. **Ölçülmemiş reçete yazılmaz.**

---

## Misafir tarafı neden ayrı bir çalıştırılabilir değil

`guest` bir ad alanıdır, ikinci bir program değil. İki yarının ön koşulları
ayrı: üst düzey komutlar `sudo` ile `/etc`'ye yazar ve hiçbir misafire dokunmaz,
`guest` altı libvirt'e ve çalışan bir Windows'a konuşur, root istemez.

Tek düz listeye dökmek bu ayrımı yardım sayfasında görünmez kılardı; ayrı
çalıştırılabilir bırakmak ise ikinci bir ad demekti — **bayatlayan hep o olur**,
çünkü onu kimse sınamaz.

---

## Kaynak kodun kendisi

**Her dosyanın başlığında gerekçeli bir açıklama var.** Neyin neden öyle
yazıldığı — hangi API'nin sessizce başarısız olduğu, hangi sıranın zorunlu
olduğu — koddan değerli; oralar okunmadan değiştirilmemeli.
