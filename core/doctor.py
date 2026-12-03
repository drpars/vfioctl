"""`vfioctl doctor` -- say what this machine is and whether the tool may write.

THIS IS THE ONLY SUBCOMMAND THAT RUNS EVERYWHERE. It writes nothing, binds
nothing, and never needs a profile to be useful: on an unrecognised machine it
falls back to discovery and reports what the hardware could support. That is
deliberate and it is the third way between a --force flag and a flat refusal.
A flat refusal gives someone porting the tool no information at all, and
--force gives them a broken setup; a report gives them the one thing they
actually need, which is the list of what does not match.

WHY THE FAILURES ARE SPLIT BY SEVERITY. A hard failure means the design cannot
work here -- a shared IOMMU group hands over a stranger's device, a machine
with no integrated GPU has nothing to keep the host alive. A soft failure is a
difference, not a defect: a kernel upgrade must never be able to stop the tool
on the machine it was written for. Only hard failures close the gate.

WHAT THE GATE PROTECTS. Everything that writes -- installing the handover
hook, defining a domain, moving the card -- calls gate() first. The check
lives here rather than in each subcommand so there is one answer to "may we
write on this machine", and so that adding a subcommand cannot accidentally
skip it.

GATE() LOOKS AT THE MACHINE, session_checks() LOOKS AT THE MOMENT. "Is this
machine of the class the design works on" is permanent; "is the compositor
holding the card right now" is not, and changes at the next boot. The second
question is asked and reported, but never behind the gate -- a compositor
check inside gate() would lock the gate against the tool's own users, since
selftest is meant to be run from a plain VT where there is no compositor to
measure at all.
"""

from __future__ import annotations

import getpass
import json
import os
import sys
from dataclasses import dataclass

from . import hostfiles, lookingglass, probe, provenance, session, sysfile
from .profile import Profile
from .term import paint

HARD, SOFT = "sert", "yumuşak"


@dataclass
class Check:
    key: str
    severity: str
    ok: bool | None          # None = could not be measured, which is not a failure
    title: str
    detail: str = ""
    remedy: str = ""

    @property
    def blocking(self) -> bool:
        # `is False` rather than `not ok`: an unanswerable question must never
        # close the gate. Saying "failed" where the honest answer is "could not
        # measure" is how a check earns the habit of being ignored.
        return self.severity == HARD and self.ok is False


# --------------------------------------------------------------------------- #
# checks
# --------------------------------------------------------------------------- #

def _check_iommu() -> Check:
    ok = probe.iommu_active()
    return Check(
        "iommu", HARD, ok, "IOMMU etkin",
        "gruplar var" if ok else "/sys/kernel/iommu_groups boş ya da yok",
        remedy="" if ok else (
            "AMD'de varsayılan açıktır; kapalıysa firmware'de IOMMU/SVM, "
            "gerekirse cmdline'da amd_iommu=on ya da intel_iommu=on."),
    )


def _check_kvm(machine: probe.Machine) -> Check:
    return Check(
        "kvm", HARD, machine.kvm, "/dev/kvm var",
        "" if machine.kvm else "düğüm yok",
        remedy="" if machine.kvm else
        "Sanallaştırma firmware'de kapalı olabilir (AMD-V / VT-x).",
    )


def _isolation(gpu: probe.PciDevice, expected: set[str]) -> tuple[bool, str]:
    """Is the card's IOMMU group exactly the card?

    Anything else in the group travels with it on handover, which is what ACS
    override exists to work around and what makes this a hard criterion: the
    tool cannot promise a clean handover it does not control.
    """
    if not gpu.iommu_group:
        return False, "cihazın IOMMU grubu yok"
    members = set(probe.iommu_group_members(gpu.iommu_group))
    strangers = sorted(members - expected)
    if strangers:
        return False, (f"grup {gpu.iommu_group} paylaşımlı; yabancı: "
                       + ", ".join(strangers))
    return True, f"grup {gpu.iommu_group} = yalnızca {', '.join(sorted(members))}"


def _cards(machine: probe.Machine,
           p: Profile | None) -> tuple[probe.PciDevice | None, probe.PciDevice | None]:
    """(discrete, integrated) as this machine and this profile see them.

    One derivation, used by the checks, by the session section and by anything
    later that needs to name the two cards -- so a subcommand cannot end up
    measuring a different pair than the gate allowed.
    """
    if p:
        dgpus, igpus = machine.by_ids(p.dgpu_ids), machine.by_ids(p.igpu_ids)
        return (dgpus[0] if dgpus else None), (igpus[0] if igpus else None)
    gpus = machine.gpus()
    candidates = [g for g in gpus if not g.boot_vga]
    dgpu = candidates[0] if candidates else None
    others = [g for g in gpus if dgpu is None or g.address != dgpu.address]
    return dgpu, (others[0] if others else None)


def _checks_with_profile(machine: probe.Machine, p: Profile) -> list[Check]:
    checks = [_check_iommu(), _check_kvm(machine)]

    dgpu, igpu = _cards(machine, p)
    checks.append(Check(
        "dgpu", HARD, dgpu is not None, "dGPU bulundu",
        f"{dgpu.address} [{dgpu.ids}] sürücü={dgpu.driver or '-'}" if dgpu
        else f"profil {', '.join(p.dgpu_ids)} bekliyordu, bu makinede yok",
    ))

    if dgpu:
        audio = machine.audio_beside(dgpu)
        expected = {dgpu.address} | ({audio.address} if audio else set())
        ok, detail = _isolation(dgpu, expected)
        checks.append(Check("dgpu-izole", HARD, ok, "dGPU'nun IOMMU grubu izole",
                            detail,
                            remedy="" if ok else
                            "ACS override gerekir; v1 bunu desteklemiyor."))
        checks.append(Check(
            "dgpu-ses", HARD, audio is not None, "dGPU'nun ses fonksiyonu",
            f"{audio.address} [{audio.ids}]" if audio
            else "aynı slotta HDA fonksiyonu yok",
            remedy="" if audio else
            "Ses fonksiyonu grupla birlikte devredilir; yoksa misafirde ses yolu kurulamaz.",
        ))
        checks.append(Check(
            "dgpu-varyant", SOFT, dgpu.subsystem == p.dgpu_subsystem,
            "dGPU alt sistem kimliği profildekiyle aynı",
            f"bu makine {dgpu.subsystem or '-'}, profil {p.dgpu_subsystem or '-'}",
        ))

    checks.append(Check(
        "igpu", HARD, igpu is not None, "iGPU var (host ekranını taşıyacak)",
        f"{igpu.address} [{igpu.ids}] sürücü={igpu.driver or '-'}" if igpu
        else f"profil {', '.join(p.igpu_ids)} bekliyordu, bu makinede yok",
        remedy="" if igpu else
        "Tek GPU'lu makineler kapsam dışı: host ekranını kaybeden başka bir tasarım.",
    ))

    if p.mux:
        value = probe.read_sysfs_value(p.mux.sysfs)
        # UNREADABLE IS NOT WRONG-MODE, and folding the two together closes the
        # gate on a machine whose hardware never changed. The attribute belongs
        # to a driver (asus-nb-wmi here); it does not exist when the module is
        # not loaded, and upstream may rename it -- both are exactly the
        # "a kernel upgrade must not stop the tool" case profile.py forbids.
        # None keeps the gate open because Check.blocking tests `is False`;
        # report() gives it its own bucket so the verdict cannot read it as a
        # pass. Silence here would be fail-open, which is why it is reported.
        if value is None:
            ok = None
            detail = (f"{p.mux.sysfs} okunamadı; beklenen {p.mux.required} "
                      f"({p.mux.meaning})")
            remedy = (
                "Öznitelik sürücüsüyle gelir (bu profilde asus-nb-wmi): modül "
                "yüklü değilse ya da yukarı akış adı değiştirdiyse dosya hiç "
                "doğmaz. Kip yanlış demek DEĞİL — devretmeden önce dahili "
                "panelin hangi karta bağlı olduğu elle doğrulanır.")
        else:
            ok = value == p.mux.required
            detail = f"{p.mux.sysfs} = {value}" + (
                f" ({p.mux.meaning})" if ok else
                f"; beklenen {p.mux.required} ({p.mux.meaning})")
            remedy = "" if ok else (
                "Diğer kipte dahili panel dGPU'ya bağlıdır; devir ekranı da "
                "götürür. Değişiklik yeniden başlatma ister.")
        checks.append(Check("mux", HARD, ok, "MUX doğru kipte", detail,
                            remedy=remedy))

    if p.kernel_flavour:
        ok = p.kernel_flavour in machine.kernel
        checks.append(Check(
            "cekirdek", SOFT, ok, "çekirdek lezzeti profildekiyle aynı",
            f"{machine.kernel}" + ("" if ok else f"; profil '{p.kernel_flavour}' bekliyordu"),
        ))

    return checks


def _checks_without_profile(machine: probe.Machine) -> list[Check]:
    """Same hard questions, asked of the hardware instead of a profile.

    This is the porting path: no profile claims the machine, so nothing may be
    written, but the answers still say whether writing a profile would be
    worth anyone's time.
    """
    checks = [_check_iommu(), _check_kvm(machine)]

    gpus = machine.gpus()
    dgpu, _ = _cards(machine, None)

    checks.append(Check(
        "dgpu", HARD, dgpu is not None, "devredilebilecek bir dGPU var",
        f"{dgpu.address} [{dgpu.ids}] sürücü={dgpu.driver or '-'}" if dgpu
        else f"{len(gpus)} GPU görüldü, hiçbiri ayrık değil",
    ))
    if dgpu:
        audio = machine.audio_beside(dgpu)
        expected = {dgpu.address} | ({audio.address} if audio else set())
        ok, detail = _isolation(dgpu, expected)
        checks.append(Check("dgpu-izole", HARD, ok,
                            "dGPU'nun IOMMU grubu izole", detail))

    others = [g for g in gpus if dgpu is None or g.address != dgpu.address]
    checks.append(Check(
        "igpu", HARD, bool(others), "iGPU var (host ekranını taşıyacak)",
        ", ".join(f"{g.address} [{g.ids}]" for g in others) if others
        else "ikinci bir GPU yok",
    ))
    return checks


def _check_lg_release() -> Check:
    """Do the two Looking Glass halves name the same release?

    SOFT, AND NEVER BEHIND THE GATE. A version mismatch does not stop the
    handover -- the card moves, the guest boots, everything install() writes is
    correct. What it stops is the picture, and it stops it in the shape of a
    broken passthrough: the client attaches and no frames arrive. That is the
    reason this line exists at all, since a failure that looks like the tool's
    own would otherwise be diagnosed by taking the working parts apart.

    IT ASKS THE QUESTION WITHOUT A GUEST. The pin is what `setup` would install,
    so the answer is available on a machine where no domain has ever been
    defined -- which is where a client upgrade lands. What the guest actually
    carries is a different reading, and it belongs where a guest is reachable
    (`vfioctl guest`); doctor writes nothing and starts nothing.
    """
    client = lookingglass.client_release()
    pin = lookingglass.read_pin()

    if pin.release and not pin.coherent:
        return Check(
            "lg-surum", SOFT, False, "Looking Glass sürümleri eşleşiyor",
            f"pin kendi içinde tutarsız — $Version = {pin.release}, "
            f"$Url = {pin.url or '(yok)'}",
            remedy=f"{lookingglass.PS1.name}: $Version, $Url ve $Sha256 aynı "
                   "sürümü göstermeli.",
        )

    ok = lookingglass.compare(client.release, pin.release)
    detail = f"istemci: {client.detail} | misafir pin'i: {pin.detail}"
    return Check(
        "lg-surum", SOFT, ok, "Looking Glass sürümleri eşleşiyor",
        detail,
        remedy="" if ok is not False else lookingglass.remedy(client.release, None),
    )


def _check_provenance() -> Check:
    """Is the code running here the code this machine has installed? (K20)

    SOFT, AND NEVER BEHIND THE GATE, for the same reason as the Looking Glass
    line above: a version difference does not make the handover wrong. What it
    makes wrong is every other line on this page, since they describe what the
    RUNNING copy would do, and the reader is looking at them to decide what the
    machine will do next.

    IT IS HERE BECAUSE `install --check` STRUCTURALLY CANNOT ASK IT. That check
    compares /etc against what the running code generates, so a stale copy
    calls the machine "identical" precisely when it is behind. The two
    questions read the same way and are opposites: one asks whether /etc
    matches this code, this one asks whether this code is the code that was
    installed.
    """
    r = provenance.describe()
    return Check(
        "surum", SOFT, r.same, "koşan kod ile kurulu paket aynı sürümde",
        r.detail, remedy=r.remedy,
    )


def _check_nvme_audit() -> Check:
    """Did the handover hook ever start a guest whose NVMe record went stale?

    THIS IS THE HALF THAT CLOSES THE LOOP. The hook audits every start -- every
    `virsh start`, virt-manager included -- and only logs, because a refusing
    check in that file that is wrong means no guest starts on the machine at
    all. Two populations reach it: addresses the tool recorded, judged against
    the drive that is there now, and addresses nobody recorded, judged only on
    whether the host has a filesystem mounted behind them. Logging is only worth something if somebody reads it, and the only
    reader until now was `selftest`, i.e. the mismatch was visible exactly to
    the people who were already running a full round. Here it costs a line.

    SOFT, AND ON PURPOSE. What it reports is history, not a property of this
    machine: the address may well have been correct since. A hard check would
    close the gate over an entry that a later `nvme --detach`/`--attach` pair
    already fixed.

    None, NOT False, WHEN THE LOG CANNOT BE READ. An uninstalled hook, a fresh
    machine and a log this user cannot open are all "no answer" -- and one of
    them is the ordinary state of a card-less setup, where `install` never ran
    and the hook does not exist. Reporting that as a failure would teach the
    reader to skip the line.
    """
    log = hostfiles.HOOK_LOG
    try:
        lines = log.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError as exc:
        return Check("nvme-denetimi", SOFT, None,
                     "hook günlüğünde NVMe kimlik uyuşmazlığı",
                     f"{log} okunamadı ({exc.strerror or exc})")

    # HOST-MOUNTED IS A DIFFERENT KIND OF FAULT AND IT BELONGS IN THE SAME
    # BUCKET. The other two are a record that stopped describing its drive; this
    # one is a hostdev nobody recorded, pointing at a controller the host has
    # filesystems on. Left out of this list the hook would write the line and
    # doctor would still count it and report "uyuşmazlık yok" -- the audit's
    # loudest sentence, invisible to its only reader.
    faults = [l for l in lines
              if "nvme audit:" in l
              and ("MISMATCH" in l or "ABSENT" in l or "HOST-MOUNTED" in l)]
    if not faults:
        audited = sum(1 for l in lines if "nvme audit:" in l)
        return Check("nvme-denetimi", SOFT, True,
                     "hook günlüğünde NVMe kimlik uyuşmazlığı",
                     f"{audited} denetim satırı, uyuşmazlık yok"
                     if audited else "hook henüz NVMe denetimi yazmamış")

    return Check(
        "nvme-denetimi", SOFT, False,
        "hook günlüğünde NVMe kimlik uyuşmazlığı",
        f"{len(faults)} satır; sonuncusu: {faults[-1].strip()}",
        remedy=f"HOST-MOUNTED satırı varsa o domain BAŞLATILMAZ: adres host'un "
               f"dosya sistemi taşıyan bir denetleyicisi. Kimlik satırları için "
               f"kaydı tazele (guest --name <ad> nvme --detach/--attach). "
               f"Tamamı: grep 'nvme audit' {log}",
    )


def machine_checks(machine: probe.Machine, p: Profile | None) -> list[Check]:
    """The gate's own questions: what this machine is."""
    return (_checks_with_profile(machine, p) if p
            else _checks_without_profile(machine))


def extra_checks() -> list[Check]:
    # Separate from machine_checks() rather than folded into it: none is a
    # question about what this machine is -- two pieces of software agreeing,
    # which copy of this tool is talking, a stored address still meaning the
    # same drive -- and gate() deliberately never sees any of them. All soft.
    return [_check_lg_release(), _check_provenance(), _check_nvme_audit()]


def run_checks(machine: probe.Machine, p: Profile | None) -> list[Check]:
    return machine_checks(machine, p) + extra_checks()


# --------------------------------------------------------------------------- #
# the session half -- reported, never installed, never behind the gate
# --------------------------------------------------------------------------- #

SESSION_TITLE = "Seans — compositor iGPU'ya sabitlenmiş mi (yumuşak: kapıyı etkilemez)"


def session_checks(dgpu: str | None, igpu: str | None) -> list[Check]:
    """What the graphics session is doing with the card at this moment.

    DELIBERATELY NOT PART OF run_checks(), SO NOT PART OF gate(). See the
    module docstring: the gate answers a permanent question and this one does
    not. Every check here is soft, and an unanswerable one returns None rather
    than False -- from a plain VT, with a guest holding the card, there is
    simply nothing to read.

    WHY THE TOOL MEASURES THIS AT ALL RATHER THAN INSTALLING IT. The session
    configuration has a different owner (see core/session.py). Before this
    existed, install could write all eight files, print "Ölçüm ✓", and the
    first handover would still fail -- with nothing anywhere saying why until
    someone ran selftest. That is the project's own "a silent failure must not
    look like the default" rule, applied to the one condition it was missing.
    """
    checks: list[Check] = []

    s = session.active_session()
    if s is None:
        checks.append(Check(
            "seans", SOFT, None, "seat0'ta etkin bir grafik oturumu",
            "yok — bu makinede ölçülecek bir seans yarısı bulunamadı",
        ))
    else:
        checks.append(Check(
            "seans", SOFT, True, "seat0'ta etkin bir grafik oturumu",
            f"oturum {s.id}: {s.desktop or 'masaüstü adı bildirilmemiş'} "
            f"({s.type or 'tür bilinmiyor'}), lider pid {s.leader or '?'}",
        ))

    # The pin itself. Everything above is discovery; this is the criterion.
    dcard = probe.card_of(dgpu) if dgpu else None
    driver = probe.driver_of(dgpu) if dgpu else "(none)"
    # Only a live server can be holding anything, and the log stays on disk
    # after its server exits (hostfiles.XORG_LOG has the measurement), so an
    # ungated read turns an earlier boot's count into a holder reported in the
    # present tense. No X server is the normal case under a greeter that
    # starts none -- greetd+tuigreet here since 2026-09-07 -- and it makes the
    # X half unaskable rather than passed, which is what the pass branch says.
    xorg_up = hostfiles.xorg_running()
    screens = hostfiles.gpu_screens() if xorg_up else None

    if dgpu is None:
        checks.append(Check(
            "seans-pin", SOFT, None, "dGPU'yu tutan bir şey görünmüyor",
            "dGPU bulunamadı — tutulacak bir kart yok",
        ))
    elif driver == "vfio-pci":
        # The guest owns the device, so of course the session is not holding
        # it. Reading that as a pass would report the criterion as met on the
        # one occasion it cannot be tested.
        checks.append(Check(
            "seans-pin", SOFT, None, "dGPU'yu tutan bir şey görünmüyor",
            f"{dgpu} şu an vfio-pci'de (misafirde olabilir) — bu durumda "
            "seans zaten tutamaz, ölçüm anlamlı değil",
        ))
    else:
        held = session.card_holders(dcard)
        where = f"/dev/dri/{dcard} ya da /dev/nvidia*" if dcard else "/dev/nvidia*"
        if held:
            checks.append(Check(
                "seans-pin", SOFT, False, "dGPU'yu tutan bir şey görünmüyor",
                "TUTULUYOR: " + "; ".join(str(h) for h in held),
            ))
        elif screens:
            # One holder an unprivileged fd scan cannot see -- not the only
            # one, which is why the pass below states its blind spot: the
            # display manager's greeter runs as root. It says so in its own log.
            checks.append(Check(
                "seans-pin", SOFT, False, "dGPU'yu tutan bir şey görünmüyor",
                f"koşan Xorg'da {screens} NVIDIA GPU screen var — greeter'ın "
                "X sunucusu kartı açık tutuyor (20-vfio-no-autoaddgpu.conf "
                "yerinde değil ya da bu sunucu ondan önce başlamış)",
            ))
        else:
            # No Xorg clause here: a passing result already covers it (a
            # non-zero screen count is one of the two ways this check fails,
            # and says so in its own words), and install prints the X server's
            # own line just above this block.
            #
            # WHY THE LIMIT IS STATED HERE AND IN NO OTHER BRANCH. A bound on
            # the search only changes what "found nothing" is worth; a branch
            # that found a holder already has its answer. And why this stays a
            # pass rather than "could not measure": the criterion is about the
            # graphics session, whose processes this scan does read, so the
            # question was answered. What was not answered is the wider claim
            # the title used to make -- hence "görünmüyor", and hence a line
            # saying how much was never looked at.
            #
            # AND THE BLIND SPOT GREW WHEN THE GREETER CHANGED. The X server's
            # log was the one patch over it: a root greeter hides from an
            # unprivileged fd scan but writes its own GPU screens down, so the
            # count above caught the holder the scan could not. A greeter that
            # starts no X server writes no such log, so that second source is
            # not merely clean here -- it was never read, and the pass rests
            # on the fd scan alone. Saying so is the whole point of this
            # branch, so it goes in the finding rather than in this comment.
            blind = session.unreadable_processes()
            no_x = ("" if xorg_up else
                    "; koşan X sunucusu yok — root greeter'ı yakalayan ikinci "
                    "kaynak (Xorg günlüğü) bu turda okunmadı")
            checks.append(Check(
                "seans-pin", SOFT, True, "dGPU'yu tutan bir şey görünmüyor",
                f"hiçbir okunabilir süreç {where} tutmuyor; ama tarama "
                f"yetkisiz — {blind.total} süreç okunamadı ({blind.own_uid} "
                f"tanesi bu kullanıcının) ve kartı tutan bir root süreci "
                f"oraya düşer (ölçüldü: nvidia-powerd; devirde hook onu "
                f"kendisi durdurur){no_x}",
            ))

    # The name the session half binds to. vfioctl writes the udev rule; the
    # compositor config that points at it does not, which is why a missing
    # link here is a warning rather than a failure -- install writes it.
    link = hostfiles.DEV_LINK
    icard = probe.card_of(igpu) if igpu else None
    if not link.is_symlink():
        checks.append(Check(
            "igpu-symlink", SOFT, False, f"{link} iGPU'yu gösteriyor",
            f"yok — `{provenance.command('install')}` yazar; seans yarısı bu "
            "ada bağlanır",
        ))
    else:
        target = os.path.basename(os.path.realpath(link))
        if icard is None:
            checks.append(Check(
                "igpu-symlink", SOFT, None, f"{link} iGPU'yu gösteriyor",
                f"→ {target}; iGPU'nun kartı okunamadı, karşılaştırılamıyor",
            ))
        else:
            checks.append(Check(
                "igpu-symlink", SOFT, target == icard,
                f"{link} iGPU'yu gösteriyor",
                f"→ {target}" + ("" if target == icard
                                 else f", oysa iGPU {igpu} = {icard}"),
            ))

    return checks


# --------------------------------------------------------------------------- #
# the config half -- would a guest start, reported, never behind the gate
# --------------------------------------------------------------------------- #

CONFIG_TITLE = "Yapılandırma — misafir başlayabilir mi (kapıyı etkilemez)"


def config_checks() -> list[Check]:
    """Whether libvirt's qemu.conf lets a guest this tool built start.

    WHY THIS EXISTS: MEASURED 2026-11-24. A .pacnew merge had dropped qemu.conf's
    user/group lines and the whole cgroup_device_acl block. doctor said "KAPI
    AÇIK", and the failure surfaced at build's varstore step as an error that
    named neither cause; the next one would have been QEMU refusing
    /dev/kvmfr0. Both are hard in the plain sense -- no guest of this tool's
    starts while either holds -- so a failure here makes doctor exit non-zero.

    WHY NOT BEHIND THE GATE. The gate asks what this machine IS, and install is
    the writer of half of what is asked here: a gate that refused on a missing
    ACL entry would refuse the one command that writes it. So this is its own
    section, like session_checks(), with its own verdict.

    THE TWO HALVES HAVE DIFFERENT OWNERS, AND THE REMEDIES SAY SO. `user` is not
    this tool's to write (hostfiles' block comment) -- the remedy names the
    line. The ACL entry is install's, so its remedy is install. Before install
    has ever run the ACL entry is simply not there yet, and that is reported as
    unmeasured rather than failed: the udev rule install writes beside it is
    the witness that install did run.
    """
    text = sysfile.read_text(hostfiles.QEMU_CONF)
    if text is None:
        return [Check(
            "qemu-conf", HARD, None, f"{hostfiles.QEMU_CONF} okunabiliyor",
            "yok ya da okunamadı — libvirt kurulu mu?",
        )]

    checks: list[Check] = []
    me = getpass.getuser()
    user, group = hostfiles.qemu_user_group(text)
    if me == "root":
        checks.append(Check(
            "qemu-kullanici", HARD, None, "QEMU bu kullanıcı olarak koşuyor",
            f"user = {user or '(yok)'}; doctor root olarak koştu, kıyaslanacak "
            "kullanıcı yok — kendi hesabınızla koşun",
        ))
    else:
        checks.append(Check(
            "qemu-kullanici", HARD, user == me, "QEMU bu kullanıcı olarak koşuyor",
            f"user = {user or '(yok — libvirt varsayılanı, root değil)'}, "
            f"group = {group or '(yok)'}; bu hesap: {me}"
            + ("" if user == me else
               " — QEMU ev dizinindeki imajı/ISO'yu, /dev/kvmfr0'ı ve "
               "varstore dizinini bu kullanıcı olarak açar"),
            "" if user == me else
            f"{hostfiles.QEMU_CONF} içine (bu araç yazmaz): "
            f'user = "{me}" ve group = "{me}", sonra: '
            "sudo systemctl restart libvirtd",
        ))

    if hostfiles.acl_allows_kvmfr(text):
        checks.append(Check(
            "qemu-acl", HARD, True,
            f"cgroup_device_acl {hostfiles.ACL_DEVICE} içeriyor",
        ))
    elif not hostfiles.UDEV_KVMFR.exists():
        checks.append(Check(
            "qemu-acl", HARD, None,
            f"cgroup_device_acl {hostfiles.ACL_DEVICE} içeriyor",
            f"içermiyor, ama install hiç koşmamış görünüyor "
            f"({hostfiles.UDEV_KVMFR} yok) — onu yazan install'dur",
            f"{provenance.command('install')}",
        ))
    else:
        checks.append(Check(
            "qemu-acl", HARD, False,
            f"cgroup_device_acl {hostfiles.ACL_DEVICE} içeriyor",
            "içermiyor, oysa install koşmuş — dosya sonradan değişmiş "
            "(ölçülmüş sebep: .pacnew birleştirmesi). QEMU misafir belleğini "
            "açamaz: Operation not permitted",
            f"{provenance.command('install')}",
        ))
    return checks


# --------------------------------------------------------------------------- #
# the gate
# --------------------------------------------------------------------------- #

def gate(profile_name: str | None = None) -> tuple[bool, Profile | None, list[Check]]:
    """Is this machine the class the tool claims, and can it hand its card
    over? One answer, one place.

    NOBODY RE-DERIVES IT AND NO FLAG TURNS False INTO True. That is what makes
    the gate single; it is not the same as every writing subcommand asking it.

    WHO REFUSES ON IT IS A NARROWER LIST THAN "THE ONES THAT WRITE", by
    decision rather than by omission (2026-08-19). Four refuse: install,
    selftest and guest passthrough, whose correctness depends on the answer,
    plus build --system-nvme as a deliberate extra brake -- these criteria say
    nothing about partitioning a drive, but it is the one path whose damage has
    no undo. install --check asks and only warns, because it writes nothing.

    THREE CLASSES DELIBERATELY DO NOT REFUSE, and they are named in CLAUDE.md
    because a rule with unnamed exceptions goes false at the first one:
      * the undo -- uninstall asks and says so but goes on, guest clean and
        guest eject do not ask; a refusal there strands the files, and the
        install media left in a domain, on the machine whose owner wants them
        gone.
      * what moves nothing of the host's -- build --disk, which outside the
        class runs and simply has no Looking Glass.
      * what already answers to a narrower, stricter owner -- both to
        core.inventory: guest nvme --attach to its flagless K14 refusal, guest
        usb to usb_verdict()'s REFUSE.
    """
    from . import profile as profile_mod

    machine = probe.read_machine()
    p = (profile_mod.by_name(profile_name) if profile_name
         else profile_mod.select(machine.dmi_vendor, machine.dmi_product))
    if p is None:
        return False, None, _checks_without_profile(machine)
    checks = _checks_with_profile(machine, p)
    return not any(c.blocking for c in checks), p, checks


# --------------------------------------------------------------------------- #
# output
# --------------------------------------------------------------------------- #

def _line(c: Check) -> str:
    if c.ok is None:
        mark, colour = "?", "36"
    elif c.ok:
        mark, colour = "✓", "32"
    elif c.severity == SOFT:
        mark, colour = "!", "33"
    else:
        mark, colour = "✗", "31"
    head = f"  {paint(mark, colour)} {c.title}"
    return f"{head}\n      {c.detail}" if c.detail else head


def _check_dict(c: Check, section: str) -> dict:
    """One check as the JSON contract carries it (docs/JSON.md).

    THE FOUR K21 QUESTIONS, ANSWERED FOR ITS FIRST CONSUMER (vfioctl-tui):
    `blocking` is a property, so it is written out rather than left for the
    reader to re-derive -- a second derivation is a second answer. `severity`
    goes out as hard/soft, not as the Turkish words the text uses. title,
    detail and remedy are display text: they may name the invocation (K20) and
    are not to be parsed. `key` is stable, but "dgpu" asks a narrower question
    with a profile than without one; the top-level `profile` says which.
    """
    return {
        "key": c.key,
        "section": section,
        "severity": "hard" if c.severity == HARD else "soft",
        "ok": c.ok,
        "blocking": c.blocking,
        "title": c.title,
        "detail": c.detail,
        "remedy": c.remedy,
    }


def _report_json(machine: probe.Machine, p: Profile | None) -> int:
    """`doctor --json`: everything report() judges, as one JSON document.

    Same checks, same verdicts, same exit code as the text: a consumer that
    reads only the exit code learns what a reader of the text learns.
    """
    checks = machine_checks(machine, p)
    extras = extra_checks()
    dgpu, igpu = _cards(machine, p)
    session_results = session_checks(
        dgpu.address if dgpu else None, igpu.address if igpu else None)
    config = config_checks()

    # Over machine_checks() alone -- exactly what gate() asks. The extras are
    # all soft, so including them would not change the answer today; leaving
    # them out keeps it from changing the day one of them is not.
    gate_open = p is not None and not any(c.blocking for c in checks)
    config_ok = not any(c.blocking for c in config)

    ceiling = probe.guest_memory_ceiling_mib(machine)
    limits = None
    if ceiling:
        limits = {
            # memory: both ends refused by build (guard_resources).
            "memory_mib": {"min": probe.GUEST_MIN_MEMORY_MIB, "max": ceiling,
                           "host_reserve": probe.GUEST_HOST_RESERVE_MIB},
            # vcpu: min and evenness refused; above max only warns.
            "vcpu": {"min": 2, "max": max(2, machine.cpu_count), "step": 2,
                     "max_refused": False},
        }

    doc = {
        "schema": 1,
        "command": "doctor",
        "machine": {
            "vendor": machine.dmi_vendor or None,
            "product": machine.dmi_product or None,
            "kernel": machine.kernel,
            "ram_mib": machine.total_ram_kib // 1024 or None,
            "cpus": machine.cpu_count or None,
        },
        "profile": ({"name": p.name, "title": p.title} if p else None),
        "cards": {
            "dgpu": dgpu.address if dgpu else None,
            "igpu": igpu.address if igpu else None,
        },
        "gate": {"open": gate_open},
        "config_ok": config_ok,
        "guest_limits": limits,
        "checks": ([_check_dict(c, "gate") for c in checks]
                   + [_check_dict(c, "extra") for c in extras]
                   + [_check_dict(c, "session") for c in session_results]
                   + [_check_dict(c, "config") for c in config]),
    }
    json.dump(doc, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0 if gate_open and config_ok else 1


def report(profile_name: str | None = None, as_json: bool = False) -> int:
    machine = probe.read_machine()
    from . import profile as profile_mod

    if profile_name:
        p = profile_mod.by_name(profile_name)
        if p is None:
            print(f"HATA: '{profile_name}' diye bir profil yok.", file=sys.stderr)
            names = [x.name for x in profile_mod.all_profiles()]
            print(f"Var olanlar: {', '.join(names) or '(hiç)'}", file=sys.stderr)
            return 2
    else:
        p = profile_mod.select(machine.dmi_vendor, machine.dmi_product)

    if as_json:
        return _report_json(machine, p)

    print(f"Makine   : {machine.dmi_vendor or '?'} {machine.dmi_product or '?'}")
    print(f"Çekirdek : {machine.kernel}")
    if p:
        print(f"Profil   : {p.name} — {p.title}")
    else:
        print(f"Profil   : {paint('bu makineyi üstlenen profil yok', '33')}")

    # WHY CAPACITY IS REPORTED AND THE SPLIT IS NOT. What a guest may be given
    # is measurable here and nowhere else the operator looks; how much of it a
    # guest SHOULD be given is a workload question, and at the moment somebody
    # runs `guest build` neither workload exists yet -- not the host's while a
    # guest runs, and not the guest's, which this side cannot see at all. A
    # number printed as advice would be an unmeasured recipe, and one written
    # into the tool is one nobody questions again. So this line says what the
    # machine has and what the builder will accept, and stops there.
    ceiling = probe.guest_memory_ceiling_mib(machine)
    if ceiling:
        total = machine.total_ram_kib // 1024
        print(f"Kapasite : {total} MiB RAM · {machine.cpu_count} işlemci")
        # The range named here is the range the builder ACCEPTS, and saying
        # where the rest of the RAM goes is the difference between a number and
        # an instruction. An earlier version printed total-1 as the guest's
        # range: true arithmetic, and it read as "you may give the guest all of
        # it", which is the one thing it does not mean.
        print(f"           misafire: --memory {probe.GUEST_MIN_MEMORY_MIB}–"
              f"{ceiling} MiB — host'a {probe.GUEST_HOST_RESERVE_MIB} MiB "
              f"kalır, bellek paylaşılmaz")
        print(f"                     --vcpu 2–{max(2, machine.cpu_count)} "
              f"(çift) — işlemci paylaşılır, üstü kabul edilir ama uyarır")
    print()

    checks = run_checks(machine, p)
    for c in checks:
        print(_line(c))

    # The session half gets its own section rather than a line in the list
    # above, because it answers a different kind of question -- what is true
    # right now, not what this machine is -- and because what it prints when it
    # does not pass is the point of it.
    dgpu, igpu = _cards(machine, p)
    print()
    print(paint(SESSION_TITLE, "1"))
    session_results = session_checks(
        dgpu.address if dgpu else None, igpu.address if igpu else None)
    for c in session_results:
        print(_line(c))
    if any(c.ok is not True for c in session_results):
        print()
        print(session.CRITERION)
        print()
        print(session.ADDRESS)

    print()
    print(paint(CONFIG_TITLE, "1"))
    config = config_checks()
    for c in config:
        print(_line(c))
    config_blocking = [c for c in config if c.blocking]

    blocking = [c for c in checks if c.blocking]
    warnings = [c for c in checks if c.severity == SOFT and c.ok is False]
    # THE THIRD BUCKET, and it is the one the verdict lines below cannot say.
    # A hard criterion that could not be measured is neither pass nor failure:
    # it does not close the gate (Check.blocking is `is False` on purpose), so
    # with only two buckets it falls silently into "sert ölçütlerin hepsi
    # geçti" -- the reader is told a question passed that was never asked. The
    # "?" is already on its own line above; what is added here is that the
    # summary stops contradicting it.
    unmeasured = [c for c in checks if c.severity == HARD and c.ok is None]
    print()

    if unmeasured:
        print(paint(f"{len(unmeasured)} sert ölçüt ÖLÇÜLEMEDİ — kapıyı "
                    "kapatmaz, ama geçtiği de söylenmez:", "1;36"))
        for c in unmeasured:
            print(f"  - {c.title}: {c.detail}")
            if c.remedy:
                for line in c.remedy.splitlines():
                    print(f"    {line}")
        print()

    if p is None:
        print(paint("Yazan alt komutlar koşmaz: profil eşleşmesi yok.", "33"))
        print("Yukarıdaki sert ölçütler geçiyorsa bu makine için profil "
              "yazmak anlamlı — profiles/ altına bir .toml.")
        if blocking:
            print()
            print("Önce şunlar çözülmeli:")
            for c in blocking:
                print(f"  - {c.title}: {c.detail}")
                if c.remedy:
                    print(f"    {c.remedy}")
        return 1

    if blocking:
        print(paint(f"KAPI KAPALI — {len(blocking)} sert ölçüt geçmedi.", "1;31"))
        for c in blocking:
            print(f"  - {c.title}: {c.detail}")
            if c.remedy:
                print(f"    {c.remedy}")
        print()
        print("Yazan alt komutlar koşmaz. Bunu geçen bir bayrak yok: yarı "
              "çalışan bir passthrough kurulumu, hiç kurulmamış olmaktan kötü.")
        return 1

    print(paint("KAPI AÇIK — sert ölçütlerin hepsi geçti." if not unmeasured
                else "KAPI AÇIK — geçmeyen sert ölçüt yok; ölçülemeyen var.",
                "1;32"))
    if warnings:
        print(f"{len(warnings)} yumuşak uyarı var; engel değil:")
        for c in warnings:
            print(f"  - {c.title}: {c.detail}")
            # The remedy is printed here as well as on the blocking path: a
            # soft failure the reader cannot act on is a soft failure the
            # reader learns to scroll past.
            if c.remedy:
                for line in c.remedy.splitlines():
                    print(f"    {line}")
    if p.notes:
        print()
        print(p.notes)
    if config_blocking:
        # After the gate's verdict, not instead of it: the machine is still the
        # class the tool claims, and install still runs -- it is the writer of
        # one of these. What is false is that a guest would start today.
        print()
        print(paint(f"MİSAFİR BAŞLAMAZ — {len(config_blocking)} yapılandırma "
                    "ölçütü geçmedi (kapıyı etkilemez):", "1;31"))
        for c in config_blocking:
            print(f"  - {c.title}: {c.detail}")
            if c.remedy:
                print(f"    {c.remedy}")
        return 1
    return 0
