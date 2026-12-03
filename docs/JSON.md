# vfioctl — makinece okunur çıktı (`--json`)

Bu belge `--json` çıktılarının **sözleşmesidir**: anahtarlar, değer kümeleri
ve neyin sözleşme olmadığı. İlk tüketicisi `vfioctl-tui`; K21'in
yeniden açılma koşulu onunla geldi (2026-11-29).

## Ortak kurallar

- **Zarf:** her belge bir nesnedir ve iki anahtarla başlar:
  `"schema": 1` ve `"command": "<alt komut>"`. Bir anahtarın anlamı
  değişirse ya da anahtar kalkarsa `schema` artar; **yeni anahtar eklemek
  artırmaz** — tüketici tanımadığı anahtarı yok sayar.
- **stdout'ta yalnız JSON.** Bayrak verildiğinde stdout'a başka hiçbir şey
  basılmaz; hata metni stderr'e gider. Belge UTF-8, `ensure_ascii` kapalı.
- **Çıkış kodu metin kipindekiyle aynıdır.** Yalnız rc okuyan bir tüketici,
  metni okuyanın öğrendiğini öğrenir.
- **Bilinmeyen `null`'dır**, boş dize ya da `0` değil. Üç değerli alanlarda
  (`ok`) `null` "ölçülemedi" demektir ve **başarısızlık değildir**.
- **Görüntü metni sözleşme değildir.** `title`, `detail`, `remedy`, `lines`
  gibi Türkçe alanlar insana gösterilmek içindir; ayrıştırılmaz. Çağrı adını
  (`vfioctl` ↔ `./vfioctl`, K20) taşıyabilirler.

## `vfioctl doctor --json`

Çıkış kodu: kapı açık **ve** yapılandırma sağlamsa `0`, değilse `1`;
bilinmeyen `--profile` için `2` (stderr, JSON yok).

| Anahtar | Tür | Anlam |
|---|---|---|
| `machine` | nesne | `vendor`, `product`, `kernel`, `ram_mib`, `cpus` |
| `profile` | nesne \| null | `name`, `title`; `null` = makineyi üstlenen profil yok |
| `cards` | nesne | `dgpu`, `igpu`: PCI adresi ya da `null` |
| `gate.open` | bool | `gate()`'in cevabının aynısı — yazan komutlar buna göre reddeder |
| `config_ok` | bool | `config` bölümünde engelleyen ölçüt yok |
| `guest_limits` | nesne \| null | aşağıda; RAM okunamazsa `null` |
| `checks` | dizi | her ölçüt bir nesne, aşağıda |

**`guest_limits`** — `guest build`'in kabul ettiği aralık (`guard_resources`):

- `memory_mib`: `min`, `max` (iki ucu da **reddedilir**), `host_reserve`
- `vcpu`: `min` (2), `max` (işlemci sayısı), `step` (2 — tek sayı reddedilir),
  `max_refused: false` — üstü **uyarır, reddetmez**

**`checks[]`** — her öğe:

| Alan | Değer |
|---|---|
| `key` | kararlı İngilizce-Türkçe anahtar (`iommu`, `dgpu-izole`, `mux`, …) |
| `section` | `gate` · `extra` · `session` · `config` |
| `severity` | `hard` · `soft` |
| `ok` | `true` · `false` · `null` (ölçülemedi) |
| `blocking` | `severity == hard` **ve** `ok == false` — yeniden türetilmez |
| `title`, `detail`, `remedy` | görüntü metni |

Bölümler: **`gate`** kapının sorduğu ölçütler (`gate.open` yalnız bunlardan
hesaplanır); **`extra`** kapının bilerek görmediği yumuşak denetimler
(`lg-surum`, `surum`, `nvme-denetimi`); **`session`** o anki grafik oturumu,
hep yumuşak; **`config`** `qemu.conf` misafirin başlamasına izin veriyor mu
(`qemu-kullanici`, `qemu-acl`; okunamazsa tek `qemu-conf`) — sert, ama kapıya
girmez, çünkü ACL satırını yazan `install`'dur.

**`dgpu` anahtarı iki soruyu taşır** (K21'in dördüncü sorusu): profil varken
"profildeki dGPU bulundu", yoksa "devredilebilecek bir dGPU var". Hangisi
olduğunu üst düzeydeki `profile` söyler.

## Aygıt satırı (`device`) — `inventory` ve `guest usb` ortak

İki komut aynı nesneyi basar (`core.inventory.item_dict`), yani aynı aygıt
iki yerde iki türlü tarif edilemez.

| Alan | Değer |
|---|---|
| `bus` | `pci` · `usb` |
| `ident` | PCI: tam adres (`0000:01:00.0`); USB: host'taki sysfs düğümü (`1-4`) — aynı `ids`'i taşıyan iki aygıtı **bu** ayırır |
| `ids` | `vendor:product` (küçük harf) — libvirt `<hostdev>`'in ve `guest usb --attach`'in anahtarı |
| `title` | görüntü metni |
| `driver` | bağlı sürücü ya da `null` |
| `verdict` | `candidate` (✓, ölçülen bedel yok) · `warn` (!, host bir işlevini kaybeder — **engellemez**) · `refuse` (✗, devredilemez) |
| `reasons` | görüntü metni satırları: bedel ya da red gerekçesi |
| `iommu_group` | PCI'da grup numarası (dize), USB'de `null` |
| `note` | görüntü metni ya da `null` |
| `claimed_by` | domain'in **kalıcı tanımında** bu aygıtı isteyen domain adları |
| `lent_to` | **şu an** koşan ve aygıtı tutan domain adları — kapanınca biter |

Engelleyen tek değer `refuse`'tur; `warn` uyarır, durdurmaz.

## `vfioctl inventory --json`

Çıkış kodu sabit `0` — envanter verdikt taşımaz, rapordur (K14).

| Anahtar | Anlam |
|---|---|
| `profile` | profil adı ya da `null` |
| `guests` | `known` (libvirt sorulabildi mi), `read`, `unread` (cevap vermeyen domain'ler), `detail` — `claimed_by`/`lent_to` **ancak `known` ise** ölçümdür; `unread` boş değilse eksik olabilir |
| `pci` | `device` dizisi — köprüler/PCIe portları hariç |
| `usb` | `device` dizisi |
| `bridges_omitted` | listelenmeyen köprü sayısı |
