"""Build a Windows guest unattended, onto a blank disk or a whole NVMe drive.

    ./vfioctl guest build            # the whole round, ~7-10 min, unattended
    ./vfioctl guest build --secure-boot                 # ... with keys enrolled
    ./vfioctl guest build --system-nvme 0000:02:00.0   # ... onto a real drive
    ./vfioctl guest build --adopt --system-nvme 0000:02:00.0   # ... around one
    ./vfioctl guest setup            # push and drive the guest-side scripts
    ./vfioctl guest passthrough      # give the domain the dGPU (or --off)
    ./vfioctl guest nvme             # give the domain a whole NVMe controller
    ./vfioctl guest secureboot       # enroll the keys into an existing domain
    ./vfioctl guest smbios           # give an existing domain the host's SMBIOS identity
    ./vfioctl guest eject            # take the finished install media out
    ./vfioctl guest status           # where is it now
    ./vfioctl guest screenshot       # what is on its screen
    ./vfioctl guest autologon        # re-run just the console-session step
    ./vfioctl guest clean            # undefine + delete disk, nvram, helper ISO

    THIS FILE IS NOT RUNNABLE ON ITS OWN (K15). It is reached through the one
    entry point above; a second runnable name is the one that goes stale.

WHAT THIS REPLACES. Five stages used to be done by hand: defining the domain,
answering Setup, waiting for the agent, opening a console session, and running
the three post-install scripts. All five are here now. `build` stops at a guest
that can be driven; `setup` is the half that drives it, separate because a
guest is worth building for reasons that have nothing to do with the display.

WHAT `setup` MEASURES RATHER THAN CLAIMS. Each script in the chain installs
something the next one needs, so between them the guest's own inventory is read
back: the monitor VDD created, the Looking Glass service's state, the display
topology's verdict, and at the end the adapter Looking Glass actually captures
on. An installer's exit code says the installer finished, which is a different
sentence.

THE SAME ROUND RUNS WITH AND WITHOUT THE CARD, and that is the point of
`passthrough` being a separate step. Without a hostdev the domain can be driven
from the desktop as often as debugging needs, because nothing takes the card
away; with one, `setup --start` is a handover round and belongs on a plain VT
like `vfioctl selftest` does -- so it starts the guest itself, prints which
driver the card ended up on, and tees everything to a log that outlives the
terminal. The two rounds differ by exactly one thing, which is what makes the
second one's result readable.

THE FINISH LINE IS A GUEST THAT CAN BE DRIVEN, AND THAT TAKES TWO THINGS.
An agent, because everything the host does afterwards goes over guest-exec --
a guest without qemu-ga cannot be automated at all, however well it booted.
And a logged-in console session, because guest-exec lands in session 0 where
there are no display devices, so every remaining step (VDD, Looking Glass, the
display topology) is unreachable without one. `build` proves both: it polls
guest-ping, then sets autologon, reboots, and only calls the round finished
when guest-get-users names the account. A successful `reg add` is a claim; a
user in that list is the evidence.

IT ONLY TOUCHES GUESTS IT BUILT. The destructive half of this script -- wipe
the disk, undefine, delete the nvram -- runs against a domain only when that
domain carries the mark `build` wrote into it, and against an image only when
no other domain has it attached. An unrecognised guest is protected rather than
named, so the rule holds on a machine whose working guest is not called win11.

AND SINCE MODE 2 THAT SENTENCE NEEDED A SECOND HALF, BECAUSE THE TARGET CAN BE
HARDWARE. `build --system-nvme` hands a physical controller to an unattended
installer that repartitions it, and an image-claim check has nothing to say
about a drive. What stands in its place, in order: core.doctor.gate(), taken
as a second and unrelated brake rather than because its criteria judge a drive
-- mode 1 deliberately does not ask it, and that is a decision written up in
CLAUDE.md; core.inventory's K14 refusal, which is flagless and answers
whether the HOST stands on the drive; guard_nvme_free(), which answers whether
another DOMAIN'S definition takes it -- the question guard_exclusive_devices
cannot answer, since it only looks at running guests; a typed confirmation
naming the drive's model and serial, because inventory's "✓" means "the host
is not standing on it" and never "it is empty"; and guard_one_disk(), which
reads the defined domain back so the answer file's DiskID 0 has exactly one
possible referent. `clean` never writes to hardware: it reports the drive by
identity and says the leaving-it-alone was deliberate.

WHAT PROTECTS THE SYSTEM DISK AFTERWARDS IS A RECORD, NOT AN ADDRESS. The
domain's <metadata> carries <nvme … role="system"/> with the drive's model and
serial; `nvme --detach` refuses it outright, with no flag, because the state
that refusal prevents has no way forward -- an unbootable domain plus a drive
no command can put back. The one exception is a record the identity check has
already called stale, since a refusal that guards a pointer guards nothing; the
record then follows its drive to wherever the serial now lives, which is what
keeps a renumbering repairable with the two commands that already exist.

AND `nvme --detach` DELETES ONLY WHAT libvirt BINDS. HOSTDEV_BLOCK matches
every type='pci' hostdev, card and controller alike, so for a while the address
argument on its own decided what got removed -- and the card's own line was
removable by it, quietly, since the read-back only asks whether the address is
gone. `managed` is the attribute that names the writer (K8): 'no' is the card,
bound by the handover hook and by nothing else, 'yes' is a controller libvirt
detaches itself. The refusal is written against the XML rather than against the
hardware on purpose, so that it still holds when the drive behind an address
has gone missing -- which is the state --detach exists to repair.

`managed` NAMES THE BINDER, NOT THE WRITER, so a second refusal sits behind it:
another tool attaching a NIC writes managed='yes' too, and the address match
alone would have deleted it. Ours is claimed by either of two signs, and either
one alone is enough -- an identity record under our marker, which survives the
drive being swapped for something else, or an address that still carries an
NVMe controller, which survives the record being lost. An address carrying
nothing at all stays ours to clean, because a stranger's device cannot be the
one that is missing. Only the state where both signs fail and something live
and non-storage sits there is refused, and the refusal names `virsh edit`,
which is the same repair either way round.

THE THIRD ROUND DEFINES AND STOPS: `build --adopt --system-nvme <pci>`. Once
`clean` stopped deleting drives there was a thing no command could name -- a
physical disk still carrying a working Windows, with no domain left around it.
`build` could only install by wiping, and `nvme --attach` writes no boot entry,
so the two halves the case needs were in different commands and neither had the
other's. --adopt is that missing half. It is a flag and not a verb because a
second code path that defines a domain is a second answer, and the one that
drifts is the one nobody reads until the day it defines a domain wrongly; this
way the template, the <metadata> record, K14's gate and guard() are the same
ones the installing round goes through.

WHAT MAKES THE WIPE UNREACHABLE RATHER THAN SKIPPED, which was the binding
criterion this flag was designed against. An adopting round renders no answer
file, builds no helper ISO and fills @@MEDIA@@ with nothing, so there is no
disc to boot and none for a scanning Setup to find; it then reads the
definition back and refuses on any loaded CD-ROM at all; and it never starts
the guest. A round that merely skipped the wipe would be one wrong condition
away from performing it, and the condition would be wrong on somebody's data.

BOOTABILITY IS NOT TESTED, which is the limit inventory already keeps. Asking
whether the drive boots means reading its content, and nothing in this tool
reads disk content -- inventory's "✓" has never meant "empty", and this flag's
silence has never meant "bootable". The round defines the domain and says so;
the firmware answers the rest on a first start that is the user's own command.

SECURE BOOT IS OPT-IN, AND ITS STATE LIVES WHERE NO XML CAN SAY IT. The domain
has always been secure-boot CAPABLE -- the firmware, the SMM feature and the
TPM are what let the unattended round pass Windows 11's hardware check without
a bypass -- and that is a different sentence from "the keys are in". The keys
live in the per-domain varstore and nowhere else: enrolled-keys='no' reads
identically before and after, so a store that goes back to the empty template
takes Secure Boot with it and reports nothing at all. --secure-boot enrolls
after the define and before the first start, which is the one window libvirt
leaves open; `secureboot` does the same to a domain that already exists, which
is what repairs the regression; and `status` prints the store's state next to
this tool's own record of it, because the disagreement between them is the only
readable symptom. The section above enroll_secure_boot() carries the
measurements. Default off: enrolling needs virt-firmware, and a default that
fails on a machine missing an optional package would be a worse trade than a
flag that has to be typed.

THE HOST'S SMBIOS IS OPT-IN TOO, AND IT IS A LICENCE QUESTION, NOT A HIDING
ONE. A guest carries QEMU's own type 0/1 tables by default, and a Windows
installed on those does not activate on this machine's digital licence -- it
asks for a key to be bought. --host-smbios reads the host's BIOS and system
tables from /sys/class/dmi/id and writes them into the domain as `-smbios`
arguments, so the guest reports this laptop and Windows activates on the
licence bound to it (the user measured that on the 2024 hand-made chain;
remeasured 2026-09-01). `smbios` does the same to a domain that already
exists, and `status` prints what the definition says next to what the guest
sees and whether it is licensed. The hypervisor CPUID bit, the KVM signature
and the ACPI OEM ids are left exactly as they are: this is not a stealth
feature, and the section above host_smbios_public() says why the arguments go
on the command line rather than into libvirt's <sysinfo>.

NOTHING PERSONAL REACHES THE REPOSITORY. The account name, the password, the
locale and the ISO path are asked at run time or passed as flags; the rendered
autounattend.xml and the helper ISO are written to a 0700 directory under
~/.images and stay machine-local. The host's serial and UUID, when
--host-smbios asks for them, are read through sudo at that moment and land
only in libvirt's stored definition. What is versioned is the template.

WHERE THE SCREENSHOTS COME IN. An unattended install that stops is indis-
tinguishable from one that is merely slow, so `build` saves a screenshot every
couple of minutes while it waits. When a round fails, the question "which
screen did it stop on" is already answered instead of needing a rerun.
"""

from __future__ import annotations

import argparse
import base64
import getpass
import hashlib
import json
import os
import re
import shutil
import struct
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ElementTree
import zlib
from pathlib import Path

HERE = Path(__file__).resolve().parent
TEMPLATES = HERE / "templates"
IMAGES = Path.home() / ".images"

DEFAULT_NAME = "win11-test"


def default_disk(name: str) -> Path:
    """The image `--disk` falls back to: derived from --name, never shared.

    IT USED TO BE ONE FIXED PATH (win11-test.qcow2) FOR EVERY NAME, and build
    acted on it: `--name winA build` without --disk was refused by guard() when
    win11-test was defined, and when it was not, the round unlinked and
    recreated win11-test's orphaned image under another guest's name. A path
    derived from the name can only ever be that name's own, which is what both
    build and owned_image() need it to be. For the default name it is the same
    file as before. That the name is a single path component is domain_name()'s
    job, at the parser.
    """
    return IMAGES / f"{name}.qcow2"


def domain_name(value: str) -> str:
    """argparse type for --name: a single path component, or a parse error.

    The name reaches the filesystem before libvirt ever sees it -- build
    unlinks default_disk(name) and the `<name>-unattend` work directory before
    it defines the domain, and clean rmtree()s that directory -- so libvirt's
    own refusal of '/' in a domain name comes too late to keep `--name ../x`
    inside IMAGES. Checked at the parser so that every subcommand gets it,
    including a build given an explicit --disk.
    """
    if "/" in value or value in ("", ".", ".."):
        raise argparse.ArgumentTypeError(
            f"geçersiz domain adı: {value!r} -- ad {IMAGES} altında dosya ve "
            f"dizin adına dönüşüyor, bir yol parçası olamaz")
    return value

# The size `--size` falls back to. It is a fallback and not an argparse default
# so that giving the flag stays distinguishable from not giving it -- mode 2
# creates no image and has to refuse a size rather than ignore one.
DEFAULT_SIZE = "64G"

URI = "qemu:///system"
PCI_DEVICES = Path("/sys/bus/pci/devices")

# Same reason core/selftest.py writes one: a round that hands the card over can
# take the graphics session with it, and a result that only existed in a dead
# terminal is a round that has to be run again.
#
# WHICH IS WHY THE PATH IS NOT SPELLED OUT HERE ANY MORE. It used to be
# /tmp/vfioctl-setup.log, three lines under the sentence above -- and a tmpfs
# does not merely lose the terminal, it loses the file, on exactly the failure
# whose only recovery is the reboot that clears it. hostfiles.state_log owns
# that rule for every round that writes a transcript; asking it here is what
# keeps this half from drifting off again while the other half stays fixed.
#
# IT IS A FUNCTION AND NOT A CONSTANT because core is imported late in this
# file, by path, and a module-level constant would have to pay that import on
# every `vfioctl guest` invocation -- including the ones that never write a
# transcript. Cached, so the answer cannot change inside one round.
_SETUP_LOG: Path | None = None


def setup_log() -> Path:
    """This round's transcript, in the drawer hostfiles picks."""
    global _SETUP_LOG
    if _SETUP_LOG is None:
        _SETUP_LOG = _core_hostfiles().state_log("setup.log")
    return _SETUP_LOG

# OWNERSHIP, AND WHY IT IS NOT A LIST OF NAMES. The destructive half of this
# script used to be gated by a blacklist -- PROTECTED_DOMAINS = {"win11"} and the
# matching disk path. A blacklist protects the machine it was written on and
# nothing else: on a second laptop the working guest is called something else,
# `clean` does not recognise it, and destroy -> undefine --nvram -> delete the
# disk runs to the end. A gate that never fires looks exactly like a gate that
# was passed. K13's profile gate does not catch it either -- that one asks about
# hardware, and the same model of laptop matches.
#
# So the question is not "which names are forbidden" but "did we build this
# domain", and the answer is a mark this script writes into the domain's
# <metadata> at define time. An unrecognised domain is protected: the whitelist
# falls on the closed side.
#
# MEASURED 2026-08-05 against libvirt 12.6.0:
#   * a custom namespace under <metadata> survives `define` verbatim, the same
#     way libosinfo's block does;
#   * `virsh metadata --uri` reads it back with the prefix stripped;
#   * ABSENT METADATA IS NOT AN ERROR -- rc is 0 with empty stdout, so a check
#     on the exit code alone would call every unmarked domain ours. That is why
#     marker_of() looks at the text and not at the return code;
#   * `define` REPLACES the stored XML rather than merging into it, so a domain
#     redefined from somebody else's file loses the mark and falls closed.
MARKER_NS = "https://github.com/drpars/vfioctl"

# The prefix libvirt writes into the stored XML (`<vfioctl:built-by/>`). It is
# the template's spelling, and `--set` takes it as --key; changing it here
# without changing the template would leave a domain carrying two blocks for
# one namespace.
MARKER_KEY = "vfioctl"

DEFAULT_VIRTIO_ISO = Path("/var/lib/libvirt/images/virtio-win.iso")

# Measured on the tr-TR 25H2 media, 2026-08-05: six images, no N editions, Pro
# at index 4 with an English NAME. Selecting by index would have picked the
# wrong edition -- see the template's header.
DEFAULT_IMAGE_NAME = "Windows 11 Pro"


# --------------------------------------------------------------------------- #
# shelling out
# --------------------------------------------------------------------------- #

def run(cmd, *, check=True, capture=True, **kw):
    return subprocess.run(
        cmd, check=check,
        stdout=subprocess.PIPE if capture else None,
        stderr=subprocess.PIPE if capture else None,
        text=True, **kw,
    )


def virsh(*args, check=True, capture=True):
    return run(["virsh", "-c", URI, *args], check=check, capture=capture)


class Tee:
    """stdout that also lands in a file, so a dying session cannot eat the run."""

    def __init__(self, path: Path):
        self.stream = sys.stdout
        try:
            # The drawer under XDG_STATE_HOME does not exist until somebody
            # makes it, and open("a") on a missing parent raises -- which this
            # except turns into "no log at all", silently. While the path was
            # /tmp the directory was always there and the mkdir was never
            # needed; it became load-bearing the moment the path moved.
            # core/selftest.py's Tee has had this line since it moved.
            path.parent.mkdir(parents=True, exist_ok=True)
            self.file = path.open("a", encoding="utf-8")
        except OSError:
            self.file = None

    def write(self, text: str) -> int:
        if self.file:
            self.file.write(text)
            self.file.flush()
        return self.stream.write(text)

    def flush(self) -> None:
        if self.file:
            self.file.flush()
        self.stream.flush()

    def isatty(self) -> bool:
        """False even when the terminal half is one, so nothing paints.

        Half of this stream is the setup transcript, and that file is what a round is read
        from after the fact. Escape codes written for the terminal land in it
        as well. core/term.py owns the rest of that rule.
        """
        return False


def say(msg):
    print(f"[{time.strftime('%H:%M:%S')}] {msg}", flush=True)


def die(msg, code=1):
    print(f"HATA: {msg}", file=sys.stderr)
    sys.exit(code)


def redacted_argv() -> list[str]:
    """This invocation's arguments with any password value blanked out.

    THE HINT THAT SAYS "RUN IT AGAIN, DELIBERATELY" PRINTS THE COMMAND LINE,
    and the command line is where --password lives. This file already goes out
    of its way to keep it off the process table -- that is the entire reason
    --password-file exists -- so echoing it to the terminal, and into
    the setup transcript, would hand it back through the door that was closed. The file
    path form is left alone: it names a file, not a secret.
    """
    out: list[str] = []
    skip = False
    for word in sys.argv[1:]:
        if skip:
            out.append("***")
            skip = False
            continue
        if word == "--password":
            out.append(word)
            skip = True
        elif word.startswith("--password="):
            out.append("--password=***")
        else:
            out.append(word)
    return out


def self_cmd(*words: str) -> str:
    """A copy-pasteable invocation of this tool.

    The guest side is reached as `vfioctl guest ...` and nowhere else since
    K15, so a hint that prints only the flags prints a command that does not
    run. Six of them did, left over from the rename; going through one place
    means the next one cannot.

    The spelling itself is core/provenance.py's answer, not raw argv[0]: from a
    PATH invocation argv[0] is an absolute path, which runs but reads as noise
    (K20). Imported here rather than at module scope because core/ is a sibling
    directory this file reaches through sys.path, the same way every other
    function below does.
    """
    if str(HERE.parent) not in sys.path:
        sys.path.insert(0, str(HERE.parent))
    from core.provenance import command
    return command(*words)


# --------------------------------------------------------------------------- #
# guards
# --------------------------------------------------------------------------- #

def marker_block(name: str):
    """Our whole <vfioctl> metadata block, parsed, or None when there is none.

    virsh hands the block back with the namespace prefix stripped, so the
    children are plain `built-by` / `nvme` and not `vfioctl:built-by`. Measured
    2026-08-19 against libvirt 12.6.0, same round that measured `--set`.
    """
    r = virsh("metadata", name, "--uri", MARKER_NS, check=False)
    if r.returncode != 0:
        return None
    text = r.stdout.strip()
    if not text:
        return None
    try:
        return ElementTree.fromstring(text)
    except ElementTree.ParseError:
        return None


def marker_of(name: str) -> str | None:
    """Our ownership mark on a defined domain, or None when it carries none.

    THE QUESTION IS <built-by>, NOT "IS THERE ANYTHING IN OUR NAMESPACE". It
    used to be the latter, and that was correct only while <built-by> was the
    only thing this tool ever wrote there. It stopped being correct the moment
    a second child arrived: `nvme --attach` records the drive's identity in
    this same block, and it is allowed to do that to a domain we did NOT build
    -- lending a data disk to a hand-made guest is the feature's only real
    target. Measured 2026-08-19 on a throwaway domain: writing the identity
    record alone made the old text test answer "ours", which would have handed
    `clean` a foreign domain to destroy. Asking for the element closes that.

    Exit code still decides nothing: virsh answers rc=0 with an empty body for
    a domain that has no metadata in this namespace, so `returncode == 0` would
    report every guest on the machine as ours.
    """
    root = marker_block(name)
    if root is None:
        return None
    built_by = root.find("built-by")
    if built_by is None:
        return None
    return built_by.get("role") or "built-by"


def write_marker(name: str, root) -> None:
    """Replace our metadata block with `root`, or drop it when it is empty.

    `--set` REPLACES THE WHOLE NAMESPACE BLOCK -- it does not merge, and a
    sibling left out of the payload is gone (measured 2026-08-19). So every
    writer here reads the block first and hands back all of it. An emptied
    block is removed rather than left as `<vfioctl/>`: an empty shell is not
    ownership, but it is one careless `if text:` away from being read as it.
    """
    if len(root) == 0:
        virsh("metadata", name, "--uri", MARKER_NS, "--config", "--remove",
              check=False)
        return
    # Re-indent before serialising: ElementTree keeps the whitespace text nodes
    # of whatever it parsed, so an element appended to a block libvirt pretty-
    # printed lands hard against its sibling. Nothing reads that layout, but a
    # human runs `dumpxml` on this file when something has gone wrong.
    ElementTree.indent(root, space="  ")
    virsh("metadata", name, "--uri", MARKER_NS, "--key", MARKER_KEY,
          "--config", "--set", ElementTree.tostring(root, encoding="unicode"))


# --------------------------------------------------------------------------- #
# nvme identity: what the XML points at vs. what is actually there
# --------------------------------------------------------------------------- #

# WHY THIS EXISTS. `nvme --attach` writes a bare PCI address into the domain --
# four numbers, no identity -- and K14's refusal runs only at the moment of
# writing. Between that write and the next `virsh start` the machine may
# renumber: this one did, on 2026-08-17, when a disk was swapped and eight
# addresses moved. libvirt then binds whatever now sits at that address, the
# host's boot disk included, and it does so with managed='yes', i.e. by taking
# it away from the host on its own. Nothing between the two moments asks the
# question, and the handover hook has no idea NVMe exists.
#
# The record below is the missing half: at attach time we write down WHAT the
# drive is, so that later something can ask whether the address still carries
# it. The record deliberately holds an identity and not a location -- this
# workspace has already paid for the other choice once, when 70-vfio-igpu.rules
# was keyed to a fixed address, the swap moved the iGPU, and the rule silently
# never fired for three weeks.

NVME_RECORD = "nvme"

# The one role a recorded controller can carry. Its ABSENCE is the common case
# and means "data disk", so every record written before this attribute existed
# stays valid and nothing has to be migrated.
#
# WHY IT LIVES ON <nvme> AND NOT ON <built-by>, which is where an earlier round
# decided to put it. <built-by> answers "did this tool produce this domain",
# and guard() reads it to decide whether a destructive step may run. Hanging a
# disk identity off that element welds two independent facts together -- and
# the seam is not theoretical: `nvme --attach` is allowed to write an identity
# into a domain we did NOT build, because lending a data disk to a hand-made
# guest is the feature's only real target. As an attribute of <built-by> that
# case either cannot be recorded at all, or records it by marking a foreign
# domain as ours -- the same defect marker_of() was fixed for on 2026-08-19,
# coming back through the other door. On <nvme> the two facts stay apart, and
# the identity is already structured here (ids, model, serial as three
# comparable fields) instead of one by-id string that has to be parsed.
NVME_ROLE_SYSTEM = "system"

# What a check can conclude. Only MISMATCH and ABSENT are faults; OPAQUE is the
# normal state of a controller that is inside a running guest, and UNRECORDED
# is the normal state of a domain edited before this record existed.
NVME_OK = "ok"
NVME_MISMATCH = "mismatch"
NVME_OPAQUE = "opaque"
NVME_UNRECORDED = "unrecorded"
NVME_ABSENT = "absent"

NVME_FAULTS = (NVME_MISMATCH, NVME_ABSENT)

MARKS_NVME = {
    NVME_OK: "✓",
    NVME_MISMATCH: "✗",
    NVME_ABSENT: "✗",
    NVME_OPAQUE: "·",
    NVME_UNRECORDED: "!",
}


class NvmeCheck:
    """One address, one verdict, one line of why.

    A plain class and not a @dataclass on purpose: vfioctl loads this file with
    exec_module() and never puts it in sys.modules, so `cls.__module__`
    resolves to nothing and the decorator dies while resolving the postponed
    annotations this file's `from __future__` turns on. Measured 2026-08-19 on
    Python 3.14.
    """

    def __init__(self, address: str, state: str, detail: str):
        self.address = address
        self.state = state
        self.detail = detail


def nvme_records(name: str) -> dict[str, dict[str, str]]:
    """Recorded identities for this domain, keyed by PCI address."""
    root = marker_block(name)
    if root is None:
        return {}
    out: dict[str, dict[str, str]] = {}
    for element in root.findall(NVME_RECORD):
        address = (element.get("address") or "").lower()
        if address:
            out[address] = dict(element.attrib)
    return out


def record_nvme(name: str, ident, role: str | None = None) -> None:
    """Write down what the drive at this address is, replacing any older note.

    A ROLE SURVIVES A RE-RECORD THAT WAS NOT HANDED ONE. The element is rebuilt
    from scratch and `nvme --attach` never passes a role, so without this a
    plain re-attach of the system controller silently demotes it to a data
    disk -- and the two protections that read the record, --detach's refusal
    and clean's report, switch off together while the domain still boots off
    that drive. Carrying the old value forward is the read-modify-write the
    rebuild would otherwise skip.

    AND ONLY ONE RECORD CAN CARRY THE SYSTEM ROLE. Setting it clears it
    everywhere else in the block, so system_nvme_of() never has to choose
    between two and never has to be ordered to make that choice repeatable.
    """
    root = marker_block(name)
    if root is None:
        root = ElementTree.Element(MARKER_KEY)
    for element in list(root.findall(NVME_RECORD)):
        if (element.get("address") or "").lower() == ident.address:
            role = role or element.get("role")
            root.remove(element)
    if role == NVME_ROLE_SYSTEM:
        for element in root.findall(NVME_RECORD):
            element.attrib.pop("role", None)
    element = ElementTree.SubElement(root, NVME_RECORD)
    element.set("address", ident.address)
    for key in ("ids", "model", "serial"):
        value = getattr(ident, key)
        if value:
            element.set(key, value)
    if role:
        element.set("role", role)
    write_marker(name, root)


def system_nvme_of(name: str) -> tuple[str, dict[str, str]] | None:
    """The controller this domain boots from, per its own record, or None.

    THIS IS THE ONE FACT THE DOMAIN XML CANNOT DERIVE FROM ITSELF. A <hostdev>
    says the guest gets a controller; it does not say the guest's operating
    system is on it. Two commands need the difference and neither can guess it:
    `nvme --detach` must refuse the system disk, and `clean` must say the
    system is still sitting on hardware it did not touch.

    A boot order inside the hostdev would be a tempting substitute and it is
    the wrong one -- it says which device the firmware tries first, which is a
    true statement about an empty drive as well.
    """
    for address, note in sorted(nvme_records(name).items()):
        if note.get("role") == NVME_ROLE_SYSTEM:
            return address, note
    return None


def relocate_system_record(name: str, address: str) -> str | None:
    """Re-key a stale system-disk record onto wherever that drive is now.

    THIS IS THE REPAIR PATH, AND IT NEEDED NO NEW VERB. A renumbering leaves
    the domain pointing at an address the drive left; the two commands that
    already exist -- detach the stale address, attach the real one -- put the
    hostdev right, but the role would be lost in between, because a record is
    keyed by address and detach deletes it. Moving the record first means the
    following --attach finds a record to inherit the role from, which is the
    read-modify-write record_nvme() now does.

    Returns the new address when it found one, so the caller can print it.
    Silent when the drive is simply gone -- the record then goes with it,
    which is also correct.
    """
    system = system_nvme_of(name)
    if not system or system[0] != address:
        return None
    serial = system[1].get("serial")
    if not serial:
        return None
    found = find_by_serial(serial)
    if not found or found == address:
        return None
    if str(HERE.parent) not in sys.path:
        sys.path.insert(0, str(HERE.parent))
    from core import probe
    record_nvme(name, probe.nvme_identity(found), role=NVME_ROLE_SYSTEM)
    return found


def forget_nvme(name: str, address: str) -> None:
    """Drop the note for an address the domain no longer takes."""
    root = marker_block(name)
    if root is None:
        return
    gone = False
    for element in list(root.findall(NVME_RECORD)):
        if (element.get("address") or "").lower() == address:
            root.remove(element)
            gone = True
    if gone:
        write_marker(name, root)


def find_by_serial(serial: str) -> str | None:
    """The PCI address whose controller reports this serial right now, or None.

    THE RECORD FOLLOWS THE DRIVE, NOT THE SLOT -- that is the whole reason it
    holds an identity -- so when the slot stops being right there has to be a
    way to ask where the identity went. Reads sysfs only; an address currently
    handed to a guest reports no serial and simply does not match, which is the
    honest answer rather than a wrong one.
    """
    if str(HERE.parent) not in sys.path:
        sys.path.insert(0, str(HERE.parent))
    from core import probe
    for device in probe.read_machine().devices:
        if not device.pci_class.startswith("0x0108"):
            continue
        if probe.nvme_identity(device.address).serial == serial:
            return device.address
    return None


def check_nvme_identity(name: str) -> list[NvmeCheck]:
    """Does every NVMe address this domain claims still hold the same drive?

    THE LADDER IS ORDERED BY WHAT STAYS READABLE, and that ordering is the
    whole design. Vendor:device and the PCI class come out of config space and
    the kernel exposes them under any driver, vfio-pci included; the serial
    comes from a directory the *nvme driver* creates, which is gone for as long
    as a guest holds the controller.

    A check written the obvious way -- read the serial, compare, shrug if it is
    missing -- fails on the one case that motivated the whole thing. When an
    address stops being an NVMe controller at all there is no serial to read
    either, so "cannot tell" and "this is now an Ethernet card" arrive looking
    identical. Measured on this machine: 04:00.0 held an NVMe slot, and after
    the swap it holds a Realtek 8125 whose model and serial read as None,
    exactly like a handed-over drive. So the class is asked first, before
    anything is allowed to be inconclusive.
    """
    if str(HERE.parent) not in sys.path:
        sys.path.insert(0, str(HERE.parent))
    from core import probe

    records = nvme_records(name)
    out: list[NvmeCheck] = []
    for address in sorted(c for c in pci_claims(name) if c in records or _is_nvme(c)):
        note = records.get(address)
        ident = probe.nvme_identity(address)
        if note is None:
            out.append(NvmeCheck(address, NVME_UNRECORDED,
                                 "kimlik kaydı yok -- bu satırı doğrulayacak "
                                 "bir şey yok"))
            continue
        was = note.get("model") or note.get("ids") or "(kayıtsız)"
        if not ident.present:
            out.append(NvmeCheck(address, NVME_ABSENT,
                                 f"bu adreste cihaz yok; kayıt: {was}"))
            continue
        if not ident.is_nvme:
            out.append(NvmeCheck(address, NVME_MISMATCH,
                                 f"bu adres artık NVMe değil (sınıf "
                                 f"{ident.pci_class}, {ident.ids}); "
                                 f"kayıt: {was}"))
            continue
        if note.get("ids") and ident.ids and note["ids"] != ident.ids:
            out.append(NvmeCheck(address, NVME_MISMATCH,
                                 f"model kimliği değişmiş: kayıt "
                                 f"{note['ids']}, şimdi {ident.ids}"))
            continue
        if ident.serial is None:
            out.append(NvmeCheck(address, NVME_OPAQUE,
                                 f"seri okunamıyor (cihaz devredilmiş ya da "
                                 f"nvme sürücüsü bağlı değil); model kimliği "
                                 f"uyuyor: {ident.ids}"))
            continue
        if note.get("serial") and note["serial"] != ident.serial:
            out.append(NvmeCheck(address, NVME_MISMATCH,
                                 f"seri değişmiş: kayıt {note['serial']}, "
                                 f"şimdi {ident.serial} ({ident.model})"))
            continue
        out.append(NvmeCheck(address, NVME_OK,
                             f"{ident.model} {ident.serial}"))
    return out


def guard_nvme_identity(name: str) -> None:
    """Refuse to start a domain whose NVMe record no longer describes reality.

    THIS CLOSES THE DEFECT ONLY ON THE PATHS THIS TOOL OPENS, and saying so is
    part of the fix rather than an apology for it. `virsh start` by hand, or
    virt-manager, reach libvirt without passing through here; the universal
    place is the handover hook, and the hook's half of this deliberately only
    logs for now -- a refusing hook that is wrong means no VM starts on the
    machine at all, and the weight of the fault it would be refusing has not
    been measured yet.
    """
    faults = [c for c in check_nvme_identity(name) if c.state in NVME_FAULTS]
    if not faults:
        return
    for check in faults:
        say(f"  {check.address}: {check.detail}")
    # THE PRINTED REMEDY HAS TO BE A COMMAND THAT RUNS. It briefly was not:
    # --detach refuses a system disk, and this is the one situation where the
    # system disk is exactly what has to be detached, so the guard sent the
    # reader into a command that died. --detach now allows a record the check
    # has already called stale, and carries the role across, which is what
    # makes these two lines true again.
    records = nvme_records(name)
    serial = records.get(faults[0].address, {}).get("serial")
    moved = find_by_serial(serial) if serial else None
    if moved:
        say(f"  o disk şimdi {moved} adresinde (seri {serial})")
    die(f"'{name}' başlatılmıyor -- XML'deki NVMe adresi kayıtlı diski artık "
        f"göstermiyor. Adresler yeniden numaralandıysa doğrusunu "
        f"{self_cmd('inventory')} söyler; onarmak için "
        f"{self_cmd('guest', '--name', name, 'nvme', '--detach', faults[0].address)} "
        f"ve sonra " + (
            self_cmd('guest', '--name', name, 'nvme', '--attach', moved)
            if moved else "doğru adresle --attach") + ".")


def domain_disks(name: str) -> set[Path]:
    """Every image file the domain has attached, resolved."""
    r = virsh("dumpxml", name, check=False)
    if r.returncode != 0:
        return set()
    try:
        root = ElementTree.fromstring(r.stdout)
    except ElementTree.ParseError:
        return set()
    paths = set()
    for source in root.findall("./devices/disk/source"):
        raw = source.get("file") or source.get("dev")
        if raw:
            paths.add(Path(raw).resolve())
    return paths


def guest_disks(name: str) -> tuple[list[str | None], list[str]]:
    """What the defined guest will see as disks: image files, NVMe controllers.

    CD-ROMs are excluded because the answer file's DiskID numbering excludes
    them, and that numbering is what this exists to reason about. A disk whose
    source names no path comes back as None -- it is still a disk the guest
    sees, and it is still not a file anything may delete.
    """
    images: list[str | None] = []
    r = virsh("dumpxml", name, check=False)
    if r.returncode == 0:
        try:
            root = ElementTree.fromstring(r.stdout)
        except ElementTree.ParseError:
            root = None
        if root is not None:
            for element in root.findall("./devices/disk"):
                # A MISSING device= IS device='disk' per libvirt's schema, so
                # the default has to fall on the side that counts it. The other
                # way round leaves guard_one_disk blind to exactly the element
                # it exists to see, and blind in the direction that lets a
                # round through.
                if element.get("device", "disk") != "disk":
                    continue
                source = element.find("source")
                if source is None:
                    continue
                # None, not a "?" placeholder: a network or auth-only source
                # has no path, and a sentinel handed back as data becomes a
                # file called "?" in whatever directory the tool was run from,
                # which cmd_clean would then be willing to unlink.
                images.append(source.get("file") or source.get("dev") or None)
    return images, sorted(c for c in pci_claims(name) if _is_nvme(c))


def domain_system_image(name: str) -> Path | None:
    """The image file the domain itself calls its disk, if it has one.

    "If it has one" is two questions and both are asked: a domain may have no
    disk at all (mode 2), and a domain's disk may have no path (a network
    source). Only a real path comes back; everything else is None, which every
    caller already treats as "there is no image here to act on".
    """
    images, _ = guest_disks(name)
    return Path(images[0]).resolve() if images and images[0] else None


def owned_image(a) -> Path | None:
    """The qcow2 this invocation may act on, or None when there is none.

    ASK THE DOMAIN BEFORE FALLING BACK TO THE FLAG'S DEFAULT. The domain's own
    definition is the answer while there is one: a mode-2 domain's system disk
    is a physical controller and it has no image at all, and a mode-1 domain
    may have been built with an explicit --disk somewhere else.

    The default stays as the last answer rather than being removed: a round
    that died between `qemu-img create` and `define` leaves an image with no
    domain to ask, and finishing that clean-up is what `clean` is for. It is
    default_disk(name), so it is only ever this name's own path -- the fixed
    win11-test.qcow2 it replaced had to be withheld from every other name,
    because `clean --name winA` on a never-defined domain would have deleted
    win11-test's image.
    """
    if a.disk:
        return Path(a.disk)
    if domain_exists(a.name):
        return domain_system_image(a.name)
    return default_disk(a.name)


# THE GUARDS READ WITH NO TIMEOUT, AND THAT IS THE WHOLE POINT OF PASSING ONE.
# core.domains bounds its reads for the report, where a hang helps nobody. Here
# a bound would be the opposite of a safety feature: every guard below refuses
# on a NON-EMPTY answer, so "libvirtd did not answer in five seconds" would
# arrive as "nothing claims this" and the guard would pass. Hanging until the
# operator interrupts is loud; passing is silent, and this machine is on record
# wedging libvirtd inside the tool's own hook.
def defined_domains() -> list[str]:
    return _core_domains().defined_domains(timeout=None)


def disk_claimants(disk: Path, exclude: str) -> list[str]:
    """Domains other than `exclude` that have this image attached."""
    target = disk.resolve()
    return [d for d in defined_domains()
            if d != exclude and target in domain_disks(d)]


def guard(name: str, disk: Path | None):
    """Refuse a destructive run unless we can show the target is ours.

    Two closed sides, and each catches what the other cannot. The mark answers
    for the domain: a defined guest without it is somebody else's, whatever it
    is called. The claim check answers for the image: a --disk pointing at a
    file some other domain has attached is refused whatever --name says, which
    is the case a name-based rule could never see.

    What is deliberately allowed: an unclaimed image at a path nobody else
    references, with no domain defined for it. That is a half-finished round --
    build creates the disk before it defines the domain -- and refusing it would
    leave `clean` unable to finish the job it exists for.

    `disk` is None for a mode-2 domain, whose system disk is a controller and
    not a file. Only the image half goes quiet: the mark still answers, and it
    is the half that decides whether a destructive step may run at all.
    """
    if domain_exists(name) and marker_of(name) is None:
        die(f"'{name}' bu betiğin ürettiği bir domain değil (işaret yok) -- "
            f"yıkıcı hiçbir adım ona uygulanmaz.")
    if disk is None:
        return
    claimants = disk_claimants(disk, exclude=name)
    if claimants:
        die(f"'{disk}' başka bir domain'in diski ({', '.join(claimants)}) -- "
            f"bu betik ona dokunmaz.")


def pci_co_claimants(addresses: list[str], name: str) -> dict[str, list[str]]:
    """address -> the OTHER defined domains whose stored XML claims it.

    guard()'s PCI HALF, AND THE ONE PLACE THE QUESTION IS ASKED. The image side
    has disk_claimants; this is its counterpart. It is one function and not two
    because both callers want the same fact and differ only in what they do
    with it -- guard_nvme_free refuses on it, report_co_claimants prints it. A
    second walk of the domain list would be a second answer to one question,
    and the copy nobody reads is the one that drifts.

    One dumpxml per other domain however many addresses are asked about: what
    varies with the argument is the set intersection, not the reads.
    """
    wanted = set(addresses)
    found: dict[str, list[str]] = {}
    for other in defined_domains():
        if other == name:
            continue
        for addr in sorted(wanted & pci_claims(other)):
            found.setdefault(addr, []).append(other)
    return found


def report_co_claimants(name: str, claims: set[str]) -> None:
    """Say that another definition wants the same device -- and do not refuse.

    WHY REPORTED RATHER THAN REFUSED, AND THE CARD IS THE REASON. Two
    definitions holding the dGPU is a working configuration -- the daily guest
    and a test guest, started one at a time -- so a gate here would refuse a
    setup this machine is built for. Measured 2026-09-03, both arms on one
    machine: win11 and win11-test each held 0000:01:00.0 and 0000:01:00.1 in
    their stored XML at the same time, and the state was reached and undone
    with this subcommand alone. Whether either of them holds the card TODAY is
    not a fact this comment can carry -- `vfioctl inventory` reads it -- and
    the policy does not depend on the answer. The clash that costs anything is
    two of them RUNNING, and guard_exclusive_devices already refuses that at
    start, naming the other domain.

    What was missing was not a gate but a sentence. Measured 2026-09-03 on this
    machine: `passthrough` wrote the card into a second definition while the
    first still claimed it and said NOTHING, so the operator meets the conflict
    at the next start -- or never. The controller case cannot arrive here at
    all: guard_nvme_free refuses a controller before it is written twice.

    The who-wants-what table stays where it already lives -- inventory's
    "misafir tanımında" line, off core.domains.Claimants -- so this points at
    it rather than printing it a second time.
    """
    co = pci_co_claimants(sorted(claims), name)
    if not co:
        return
    others = sorted({d for ds in co.values() for d in ds})
    say(f"  DİKKAT: aynı cihazı isteyen başka tanım var: {', '.join(others)}")
    say(f"    iki tanımda birden duran işlevler: {' '.join(sorted(co))}")
    say(f"    ikisi aynı anda KOŞAMAZ -- ikincisi başlatmada reddedilir. "
        f"Kim neyi istiyor: {self_cmd('inventory')}")


def guard_nvme_free(address: str, name: str) -> None:
    """Refuse a controller some other domain's definition already takes.

    THE CONTROLLER POLICY ON TOP OF pci_co_claimants -- one controller, one
    domain -- AND MODE 2 IS WHAT MADE ITS ABSENCE EXPENSIVE. For an image the
    check has always been there: disk_claimants refuses a --disk that another
    domain has attached, running or not. For a controller the only check was
    guard_exclusive_devices, which asks about *running* domains -- so a
    shut-off guest whose Windows install lives on that drive said nothing at
    all, and `build --system-nvme` would repartition it. core.inventory cannot
    answer this either: it knows whether the HOST stands on the drive, and
    another guest is not the host.

    The refusal is the same in both modes even though the stakes are not,
    because two definitions claiming one controller is a conflict either way,
    and libvirt only reports it as "VM failed to start" long after the write
    that caused it. The card gets the other policy -- see report_co_claimants.
    """
    others = pci_co_claimants([address], name).get(address, [])
    if not others:
        return
    owners = []
    for other in others:
        system = system_nvme_of(other)
        owners.append(other + (" -- ve orada SİSTEM DİSKİ olarak kayıtlı"
                               if system and system[0] == address else ""))
    die(f"{address} zaten başka bir domain'in tanımında: {', '.join(owners)}. "
        f"Bir denetleyici tek bir domain'e verilir; önce oradan çıkarılır "
        f"({self_cmd('guest', '--name', others[0], 'nvme', '--detach', address)}).")


def guard_exclusive_devices(name: str):
    """Refuse to start a guest while another running one claims the same device.

    Two things here cannot be shared and both are single: the dGPU, and the
    kvmfr window at /dev/kvmfr0. Leaving the clash to libvirt means the operator
    reads "VM failed to start" and has to work out for themselves whether the
    cause was the card, the shared memory, the hook or the domain. This is the
    round where a second domain claiming either exists on this machine for the
    first time.
    """
    ours = domain_claims(name)
    if not ours:
        return
    for other in defined_domains():
        if other == name or domain_state(other) != "running":
            continue
        clash = ours & domain_claims(other)
        if clash:
            die(f"'{other}' çalışıyor ve aynı cihazı istiyor "
                f"({', '.join(sorted(clash))}) -- paylaşılamaz, önce onu kapat.")


def domain_claims(name: str) -> set[str]:
    """Host devices the domain takes exclusively: PCI functions and mem-paths."""
    return _core_domains().claims_of(name, timeout=None)


def pci_claims(name: str) -> set[str]:
    """Only the PCI half of domain_claims -- i.e. does this domain take the card."""
    return _core_domains().pci_claims_of(name, timeout=None)


def host_driver_of(address: str) -> str:
    """Which host driver holds a PCI function right now, or "(none)".

    Read straight from sysfs, and read rather than assumed: after a start it is
    the one line that says whether the handover hook did its job. Nothing here
    writes to these paths -- the hook is the only writer, deliberately.
    """
    link = PCI_DEVICES / address / "driver"
    if link.is_symlink():
        return os.path.basename(os.path.realpath(link))
    return "(none)"


def domain_exists(name: str) -> bool:
    return virsh("domstate", name, check=False).returncode == 0


def domain_state(name: str) -> str:
    r = virsh("domstate", name, check=False)
    return r.stdout.strip() if r.returncode == 0 else "(tanımsız)"


# --------------------------------------------------------------------------- #
# secure boot: the answer is in the varstore, and the XML cannot say it
# --------------------------------------------------------------------------- #

# WHY THIS IS A STEP HERE AND NOT AN ATTRIBUTE IN THE TEMPLATE. libvirt has the
# knob -- <feature enabled='yes' name='enrolled-keys'/> -- and on this machine
# it is not an option: both firmware descriptors under /usr/share/qemu/firmware
# that offer secure-boot name the EMPTY OVMF_VARS.4m.fd as their nvram template
# and neither declares `enrolled-keys`, so asking for it sends libvirt looking
# for a firmware that is not installed here (measured 2026-09-01, Arch's
# edk2-ovmf). The template therefore keeps enrolled-keys='no' and the keys go
# in the way the first enrolling round put them in by hand: virt-fw-vars.
#
# WHERE THE HOOK GOES, MEASURED RATHER THAN ASSUMED (2026-09-01, libvirt
# 12.7.0, throwaway domain). `define` resolves the firmware and writes both
# paths into the stored XML -- <loader> and the <nvram template='…'> element
# naming …_VARS.fd -- but it does NOT create the file. libvirt creates it from
# the template on start, and only when it is missing, so a varstore written
# between define and the first start is the one the guest boots with. End to
# end on that domain: enrolled after define, sha256 unchanged across `start`,
# and after a real firmware boot PK/KEK/db/SecureBootEnable were all still
# there with the firmware's own variables (BootOrder, certdb, VendorKeysNv)
# written on top.
#
# THE FAILURE MODE IS SILENCE, WHICH IS WHY THERE IS ALSO A RECORD. Nothing in
# the domain XML changes when the keys go in: enrolled-keys='no' reads the same
# on an enrolled guest as on a bare one, because it describes how libvirt would
# CREATE a store it never created. Delete the nvram -- `clean` does, and
# `build --force` calls `clean` -- and the next start comes up off the empty
# template with Secure Boot gone: no error, rc 0, a guest that boots. The mark
# written below is the second and independent signal, and `status` reads both.
# A record with no keys behind it is the one combination that means something
# went backwards, and it is unreadable from either half alone.
#
# WHAT THE VARSTORE CANNOT ANSWER. `SecureBoot` and `SetupMode` -- the two
# variables a reader reaches for first -- are VOLATILE in edk2 and never reach
# the file. What the file answers is "are the keys enrolled and is OVMF's own
# switch on"; "is it enforcing right now" is a sentence about a running guest
# and needs the guest to say it (Confirm-SecureBootUEFI, measured 2026-09-01).

SECURE_BOOT_RECORD = "secure-boot"

SB_TOOL = "virt-fw-vars"
SB_PACKAGE = "virt-firmware"

# The three names that say the keys are in, plus the switch OVMF itself reads.
SB_KEY_VARS = ("PK", "KEK", "db")
SB_ENABLE_VAR = "SecureBootEnable"

# --microsoft-db all IS DELIBERATE, AND THE CARD IS WHY. A handed-over GPU's
# option ROM is verified under Secure Boot, and the CA that signs this one
# (ms-uefi-rom-2023) is absent from the narrower profiles. Measured 2026-09-01:
# with `all`, the guest came up with the RTX 3060 at CM_PROB_NONE -- no Code
# 43, no Code 10. A narrower db is the kind of choice whose cost shows up only
# on the machine this tool exists for, and only after a handover.
SB_ENROLL_ARGS = ("--enroll-microsoft", "--microsoft-db", "all",
                  "--microsoft-kek", "all", "--sb")

# What a look at the varstore can conclude. Only ENROLLED means the keys are
# in; PENDING is the normal state of a domain that has never started, and
# UNREADABLE is a missing tool rather than a missing key -- a different
# sentence, which must not be printed as if it were the same one.
SB_ENROLLED = "enrolled"
SB_DISABLED = "disabled"
SB_SETUP = "setup"
SB_PENDING = "pending"
SB_UNREADABLE = "unreadable"
SB_NO_FIRMWARE = "no-firmware"


def firmware_store(name: str) -> tuple[Path, Path] | None:
    """(nvram template, this domain's varstore) as the DEFINED domain has them.

    READ BACK FROM libvirt RATHER THAN COMPOSED HERE, and the reason is that
    every part of the obvious guess belongs to the host. The directory comes
    from qemu.conf's nvram path, the file name from libvirt's own convention,
    and which OVMF build got picked from whichever firmware descriptor matched
    the requested features. `define` has already answered all three and written
    the answers into the stored XML, so this asks rather than reconstructs.

    None when there is no nvram element to read, which is the honest answer for
    a BIOS domain and for a name that is not defined at all.
    """
    r = virsh("dumpxml", name, check=False)
    if r.returncode != 0:
        return None
    try:
        root = ElementTree.fromstring(r.stdout)
    except ElementTree.ParseError:
        return None
    element = root.find("./os/nvram")
    if element is None:
        return None
    template = element.get("template")
    store = (element.text or "").strip()
    if not template or not store:
        return None
    return Path(template), Path(store)


def varstore_vars(path: Path) -> dict[str, str] | None:
    """Every variable in a varstore as name -> hex data, or None if unreadable.

    --output-json AND NOT --print. The pretty printer is written for people and
    its columns are free to move; the json form carries a version field and
    each variable's raw data, which is what a verdict should rest on (measured
    2026-09-01, virt-firmware 26.8.1: version 2, a `variables` list of
    name/guid/attr/data). The empty OVMF template reads back as an empty list
    rather than an error, which is exactly the answer a store that has never
    been enrolled into should give.

    None means "could not read" and never "nothing there". A missing tool and
    an empty store are different sentences, and only one of them is a fault --
    collapsing them is how a machine without virt-firmware would get told its
    Secure Boot had been switched off.
    """
    if not shutil.which(SB_TOOL) or not path.is_file():
        return None
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "vars.json"
        r = run([SB_TOOL, "-i", str(path), "--output-json", str(out)],
                check=False)
        if r.returncode != 0 or not out.is_file():
            return None
        try:
            data = json.loads(out.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return None
    if not isinstance(data, dict):
        return None
    return {v["name"]: str(v.get("data", ""))
            for v in data.get("variables", [])
            if isinstance(v, dict) and v.get("name")}


def secure_boot_state(name: str) -> tuple[str, str]:
    """What this domain's varstore says, as a verdict and one line of why."""
    store = firmware_store(name)
    if store is None:
        return SB_NO_FIRMWARE, "tanım <os firmware='efi'> taşımıyor"
    _, path = store
    if not path.exists():
        return SB_PENDING, (f"libvirt ilk başlatmada boş şablondan üretecek "
                            f"({path})")
    variables = varstore_vars(path)
    if variables is None:
        if not shutil.which(SB_TOOL):
            return SB_UNREADABLE, (f"{SB_TOOL} kurulu değil -- sudo pacman -S "
                                   f"{SB_PACKAGE}")
        return SB_UNREADABLE, f"{path}"
    missing = [v for v in SB_KEY_VARS if v not in variables]
    if missing:
        return SB_SETUP, "eksik değişken: " + ", ".join(missing)
    # A one-byte boolean; "01" is on and "00" is off (virt-firmware writes it
    # that way and edk2 reads any non-zero as true). Keys with the switch off
    # is its own state and not a variant of "enrolled": the firmware comes up
    # not enforcing, and everything the enrollment was for is absent.
    if variables.get(SB_ENABLE_VAR, "").lstrip("0") == "":
        return SB_DISABLED, f"{SB_ENABLE_VAR}=off -- firmware zorlamıyor"
    return SB_ENROLLED, f"PK+KEK+db kurulu, {SB_ENABLE_VAR} açık"


def record_secure_boot(name: str) -> None:
    """Write down that this domain's varstore was enrolled, and when.

    Read-modify-write like record_nvme(), because `--set` replaces the whole
    namespace block and a sibling left out of the payload is gone.
    """
    root = marker_block(name)
    if root is None:
        root = ElementTree.Element(MARKER_KEY)
    for element in list(root.findall(SECURE_BOOT_RECORD)):
        root.remove(element)
    element = ElementTree.SubElement(root, SECURE_BOOT_RECORD)
    element.set("enrolled", "yes")
    element.set("at", time.strftime("%Y-%m-%d"))
    element.set("keys", "microsoft-db-all")
    write_marker(name, root)


def secure_boot_record(name: str) -> dict[str, str] | None:
    """The enrollment note this tool left on the domain, or None."""
    root = marker_block(name)
    if root is None:
        return None
    element = root.find(SECURE_BOOT_RECORD)
    return dict(element.attrib) if element is not None else None


SB_LABELS = {
    SB_ENROLLED: "anahtarlı",
    SB_DISABLED: "ANAHTARLI AMA KAPALI",
    SB_SETUP: "anahtarsız (Setup Mode)",
    SB_PENDING: "varstore henüz yok",
    SB_UNREADABLE: "okunamadı",
    SB_NO_FIRMWARE: "UEFI varstore yok",
}


def report_secure_boot(name: str) -> None:
    """Print the store's state and this tool's record of it, side by side.

    TWO READINGS, BECAUSE NEITHER ONE ALONE CARRIES THE FAULT. "No keys" is the
    correct and permanent state of a guest nobody enrolled, so it cannot be
    printed as a problem; a record saying they were put in is what turns the
    same reading into one. The pair is the shape this workspace keeps coming
    back to -- a state plus a second, independent signal about the same thing.

    Silent only when there is nothing to say at all: no firmware store and no
    record, which is a BIOS domain or somebody else's guest.
    """
    verdict, detail = secure_boot_state(name)
    record = secure_boot_record(name)
    if verdict == SB_NO_FIRMWARE and record is None:
        return
    stamp = f" | kayıt {record.get('at') or 'tarihsiz'}" if record else ""
    print(f"SB     : {SB_LABELS.get(verdict, verdict)}{stamp} -- {detail}")
    if record and verdict in (SB_SETUP, SB_PENDING, SB_DISABLED):
        # THE LOUD CASE. Everything else on this line is information; this one
        # is the regression the feature exists to make visible, and it has no
        # other symptom -- the guest boots, the XML is unchanged, rc is 0.
        print("         ÇELİŞKİ: kayıt 'kuruldu' diyor, varstore demiyor. "
              "nvram silinmiş olabilir (guest clean, build --force, ya da "
              "virsh undefine --nvram); misafir Secure Boot'suz açılır.")
        print(f"         geri koymak: "
              f"{self_cmd('guest', '--name', name, 'secureboot')}")
    elif verdict == SB_SETUP and not record:
        print(f"         kurmak: "
              f"{self_cmd('guest', '--name', name, 'secureboot')}")


def warn_bitlocker() -> None:
    """The one risk this tool cannot measure for the user, and how to measure it.

    PAID FOR ON 2026-09-01. Turning Secure Boot on changes PCR7, and a
    BitLocker-protected Windows then asks for its recovery key at boot; without
    the key that guest does not come up. This tool does not read disk content,
    so it cannot answer whether that applies -- but it can name the command
    that answers it and the one that lies about it. Plain `blkid` reads
    /run/blkid/blkid.tab and said TYPE="ntfs" with rc 0 on the same partition
    that root's probe called TYPE="BitLocker", in the same minute on the same
    machine. The cached answer is not marked as cached anywhere in the output.
    """
    say("UYARI -- diskte BitLocker varsa: Secure Boot'u açmak PCR7'yi "
        "değiştirir ve Windows açılışta KURTARMA ANAHTARI isteyebilir. "
        "Anahtar elde değilse misafir açılmaz.")
    say("  bu tur diskin içeriğini OKUMADI; doğru sonda root ister ve "
        "yetkisiz koşarsa açıkça reddeder:")
    say("    sudo blkid -p <bölüm>   # yetkisizken 'Erişim engellendi', rc=2 "
        "-- yani sessizce yanlış cevap vermez")
    say("    lsblk -f                # ikinci, bağımsız sinyal (udev)")
    say("  yetkisiz düz `blkid` bunların yerine önbelleği okur ve rc=0 ile "
        "eski bir cevabı verebilir -- bir kez verdi.")


def enroll_secure_boot(name: str) -> None:
    """Enroll Microsoft's keys into this domain's varstore. Dies on any doubt.

    THE WRITE IS A CLAIM AND THE READ-BACK IS THE EVIDENCE, which is why this
    does not end at virt-fw-vars' exit code. It re-reads the store it just
    wrote and refuses the round unless the verdict is ENROLLED -- a store that
    comes back in Setup Mode with rc 0 is precisely the silent failure the
    whole feature exists to close.

    AN EXISTING STORE IS ENROLLED INTO, NOT REPLACED. Right after `build`
    defines a domain there is none, so the template is the input; but the same
    function is what a store carrying real boot entries would go through, and
    the enrolling round on 2026-09-01 measured that this preserves them (4
    Boot#### entries in, 4 out, Windows Boot Manager still first). A backup is
    taken first, for the same reason that round took one.

    WRITTEN BESIDE AND MOVED INTO PLACE. virt-fw-vars reads its input whole
    before writing, so -i and -o naming one file would very likely work; "very
    likely" is not the standard for the file a guest boots from, and a rename
    inside the directory costs nothing.
    """
    store = firmware_store(name)
    if store is None:
        die(f"'{name}' UEFI varstore taşımıyor -- Secure Boot kurulamaz. "
            f"Şablon <os firmware='efi'> ile tanımlar.")
    template, varstore = store
    if not os.access(varstore.parent, os.W_OK):
        die(f"varstore dizinine yazılamıyor: {varstore.parent}. Bu makinede "
            f"qemu.conf misafirleri bu kullanıcı adına koşturuyor ve dizin ona "
            f"ait; başka bir kurulumda dizin root'undur ve enrollment'ı o "
            f"kullanıcı yapar.")

    source = varstore if varstore.is_file() else template
    if not source.is_file():
        die(f"nvram şablonu okunamıyor: {source}")
    if varstore.is_file():
        backup = varstore.with_name(
            f"{varstore.name}.bak-{time.strftime('%Y-%m-%d-%H%M%S')}")
        shutil.copy2(varstore, backup)
        say(f"varstore yedeği alındı: {backup}")

    fresh = varstore.with_name(f"{varstore.name}.new")
    r = run([SB_TOOL, "-i", str(source), "-o", str(fresh), *SB_ENROLL_ARGS],
            check=False)
    if r.returncode != 0 or not fresh.is_file():
        fresh.unlink(missing_ok=True)
        tail = (r.stderr or "").strip().splitlines()
        die(f"{SB_TOOL} başarısız (rc={r.returncode})"
            + (f": {tail[-1]}" if tail else ""))
    # 0600 before the rename and not after: libvirt's own stores are 0600 while
    # virt-fw-vars writes 0644 (measured), so the window in which a
    # world-readable varstore sits at the final path is closed by ordering.
    fresh.chmod(0o600)
    os.replace(fresh, varstore)

    verdict, detail = secure_boot_state(name)
    if verdict != SB_ENROLLED:
        die(f"enrollment doğrulanamadı -- varstore geri okundu ve "
            f"'{verdict}' dedi: {detail}. Dosya: {varstore}")
    record_secure_boot(name)
    say(f"Secure Boot kuruldu: {detail}")
    say(f"  varstore: {varstore}")
    say(f"  kayıt:    metadata'ya <{SECURE_BOOT_RECORD} enrolled=\"yes\"/> "
        f"yazıldı -- XML'in enrolled-keys='no' satırı bunu SÖYLEMEZ, ikinci "
        f"sinyal o yüzden tutuluyor.")
    say(f"  durum:    {self_cmd('guest', '--name', name, 'status')}")


# --------------------------------------------------------------------------- #
# autounattend rendering
# --------------------------------------------------------------------------- #

def xml_escape(s: str) -> str:
    """Passwords go into the answer file verbatim, so they must survive XML."""
    return (s.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")
             .replace('"', "&quot;").replace("'", "&apos;"))


def render(template: Path, values: dict) -> str:
    """Fill a template, and refuse to hand back anything that is not valid XML.

    Both checks exist because both mistakes are silent downstream. A leftover
    placeholder reaches Windows as a literal string. And a template comment
    containing a double hyphen -- illegal inside an XML comment, which is easy
    to write in English prose -- makes Setup ignore the answer file entirely,
    which looks exactly like an answer file that was never found.
    """
    text = template.read_text(encoding="utf-8")
    for key, value in values.items():
        text = text.replace(f"@@{key}@@", str(value))
    leftover = sorted(set(re.findall(r"@@([A-Z_0-9]+)@@", text)))
    if leftover:
        die(f"{template.name}: doldurulmamış yer tutucu: {', '.join(leftover)}")
    try:
        ElementTree.fromstring(text)
    except ElementTree.ParseError as exc:
        die(f"{template.name}: üretilen XML geçersiz: {exc}")
    return text


KVMFR_NODE = Path("/dev/kvmfr0")
KVMFR_MODPROBE = Path("/etc/modprobe.d/kvmfr.conf")

QEMU_NS = " xmlns:qemu='http://libvirt.org/schemas/domain/qemu/1.0'"
QEMU_XMLNS = "http://libvirt.org/schemas/domain/qemu/1.0"

# One argument per line, the value double-quoted and XML-escaped: the ivshmem
# arguments are JSON with single quotes inside, and an SMBIOS string is
# whatever the vendor put in the table.
QEMU_ARG_XML = '    <qemu:arg value="{value}"/>\n'

IVSHMEM_ARGS = (
    "-device",
    "{{'driver':'ivshmem-plain','id':'shmem0','memdev':'looking-glass'}}",
    "-object",
    "{{'qom-type':'memory-backend-file','id':'looking-glass',"
    "'mem-path':'{node}','size':{size},'share':true}}",
)


def kvmfr_size_bytes() -> int | None:
    """The host's kvmfr window, in bytes, read from the host rather than guessed.

    The size in the domain and static_size_mb on the host MUST agree; a guest
    that maps a different size gives a client which attaches and shows nothing.
    The parameter cannot be read back from sysfs -- kvmfr declares it with
    perm=0, so /sys/module/kvmfr/parameters never appears -- so the file that
    set it is the only source there is.
    """
    try:
        text = KVMFR_MODPROBE.read_text(encoding="utf-8")
    except OSError:
        return None
    m = re.search(r"static_size_mb\s*=\s*(\d+)", text)
    return int(m.group(1)) * 1024 * 1024 if m else None


def ivshmem_args() -> list[str]:
    """The Looking Glass half of the qemu command line, or nothing.

    Absent kvmfr on the host, the domain is written without it, which is a
    guest that boots and installs fine and simply has no LG.
    """
    if not KVMFR_NODE.exists():
        say(f"{KVMFR_NODE} yok -- domain ivshmem'siz yazılıyor (LG adımı çalışmaz)")
        return []
    size = kvmfr_size_bytes()
    if size is None:
        say(f"{KVMFR_MODPROBE} okunamadı -- domain ivshmem'siz yazılıyor")
        return []
    say(f"ivshmem: {KVMFR_NODE}, {size // (1024 * 1024)} MB (host'un static_size_mb'si)")
    return [arg.format(node=KVMFR_NODE, size=size) for arg in IVSHMEM_ARGS]


def qemu_arg_lines(args: list[str]) -> str:
    return "".join(QEMU_ARG_XML.format(value=xml_escape(v)) for v in args)


def qemu_cmdline_parts(args: list[str]) -> tuple[str, str]:
    """(namespace attribute, qemu:commandline block) for the template.

    ONE BLOCK FOR EVERYTHING THAT GOES ON THE COMMAND LINE -- Looking Glass and
    the host's SMBIOS today. libvirt 12.7.0 does pass a second block through
    (measured 2026-09-01 with domxml-to-native), so this is not a workaround;
    it is so that the stored definition has one place to read and one to edit.

    Both halves or neither: a qemu:commandline block without xmlns:qemu is
    dropped by libvirt SILENTLY -- no error, and the arguments simply never
    reach QEMU.
    """
    if not args:
        return "", ""
    return QEMU_NS, (f"  <qemu:commandline>\n{qemu_arg_lines(args)}"
                     f"  </qemu:commandline>\n")


def qemu_args_of(xml_text: str) -> list[str]:
    """Every qemu:arg value a definition carries, in order; [] when none."""
    try:
        root = ElementTree.fromstring(xml_text)
    except ElementTree.ParseError:
        return []
    return [e.get("value", "") for e in root.iter(f"{{{QEMU_XMLNS}}}arg")]


# --------------------------------------------------------------------------- #
# host SMBIOS: the guest carries this machine's identity, read at run time
# --------------------------------------------------------------------------- #

# WHY THE GUEST WANTS THE HOST'S TABLES, AND IT IS NOT ABOUT HIDING. A Windows
# installed with this machine's type 0 (BIOS) and type 1 (system) tables in
# front of it activates on the digital licence bound to this hardware; the
# same install on QEMU's default tables asks for a key to be bought. The user
# measured that on the 2024 hand-made chain, whose XML carried the two lines
# by hand; this section is that pair generated from the host instead of copied
# from a backup. Nothing here touches the hypervisor CPUID bit, the KVM
# signature, the Hyper-V vendor id or the ACPI OEM ids -- to anything that
# asks the CPU the guest still says it is a VM, on purpose.
#
# qemu:commandline AND NOT libvirt's <sysinfo>, MEASURED (2026-09-01, libvirt
# 12.7.0, qemu 11.1.1). A <sysinfo> that carries a uuid entry is refused
# unless it equals the domain's own <uuid> ("UUID mismatch between <uuid> and
# <sysinfo>"), and giving a defined domain the host's uuid is a new domain to
# libvirt, with the swtpm state still filed under the old one. On the command
# line the story is different: libvirt emits its own `-uuid` first and the
# qemu:commandline arguments last, and in QEMU a later `-smbios type=1,uuid=`
# overrides the earlier `-uuid` (`info uuid` on a bare -S machine reports the
# smbios value). So the domain keeps its uuid for libvirt and hands the host's
# to the guest, and the block that already carries Looking Glass carries this.
#
# THE LICENCE IS BOUND TO THE STRINGS THE ACTIVATING GUEST PRESENTED, NOT TO
# THE HOST'S TRUE TABLES -- MEASURED, AND IT DECIDES THE EXACT FORM BELOW.
# 2026-09-01, win11-test, same boot sequence, one variable: with the "correct"
# pair (vendor comma escaped as `,,`, a version=1.0 in type 1) the guest saw
# the host's tables and `slmgr /ato` still said 0x803F7001, no product key
# found; with the 2024 line's exact form it activated on the spot. The digital
# licence lives on Microsoft's side under a hardware hash computed from what
# the 2024 guest showed, and that guest had no comma (QEMU's separator, dropped
# by hand) and no type 1 version. So this writes the form that activates and
# not the form that is faithful: commas are REMOVED from every value, type 1
# carries manufacturer, product, serial, uuid and family in that order and
# nothing else, and the pair stays byte-for-byte stable across rounds -- a
# string that drifts is a licence that is gone. Which of the two differences
# carried the hash was not separated: once the activating form's record is on
# the server, a near variant activating proves tolerance, not the variable.
#
# TYPES 0 AND 1 ONLY, for the same reason: that is the pair the activating
# configuration had. Types 2, 3 and 11 would be a guess about what the check
# reads, and a guess is what this project does not write.
#
# THE SERIAL AND THE UUID ARE THE LICENCE-BEARING FIELDS AND ONLY ROOT READS
# THEM. /sys/class/dmi/id exposes 19 files to everyone and keeps four at 0400
# (measured 2026-09-01): product_serial, product_uuid, board_serial,
# chassis_serial. The two this needs are read through one `sudo cat` at the
# moment of writing, land only in libvirt's stored definition, and never in a
# log, a transcript or this repository. A round that cannot read them is
# refused at the start rather than written without them: a table without the
# serial looks right and activates nothing, which is precisely the silent
# failure the flag exists to close.

DMI_DIR = Path("/sys/class/dmi/id")

# sysfs file -> (SMBIOS type, -smbios field), in the order the fields are
# written. Everyone can read these. product_version and product_sku are left
# out on purpose: the activating form did not carry them (see above).
DMI_PUBLIC = {
    "bios_vendor": (0, "vendor"),
    "bios_version": (0, "version"),
    "bios_date": (0, "date"),
    "bios_release": (0, "release"),
    "sys_vendor": (1, "manufacturer"),
    "product_name": (1, "product"),
    "product_family": (1, "family"),
}
# The two root-only files this needs, in the order `sudo cat` prints them.
DMI_ROOT = ("product_serial", "product_uuid")
# The field order of the activating line, per type. Fields not named here go
# after these, in DMI_PUBLIC order.
SMBIOS_ORDER = {
    0: ("vendor", "version", "date", "release"),
    1: ("manufacturer", "product", "serial", "uuid", "family"),
}

UUID_RE = re.compile(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")

# SoftwareLicensingProduct.LicenseStatus, as Windows numbers it.
LICENSE_STATES = {
    0: "lisanssız", 1: "etkin", 2: "OOB grace", 3: "OOT grace",
    4: "non-genuine grace", 5: "notification", 6: "extended grace",
}
# The Windows OS entry among SoftwareLicensingProduct's rows, by ApplicationID
# -- the constant slmgr.vbs itself filters on.
WINDOWS_APP_ID = "55c92734-d682-4d71-983e-d6ec3f16059f"


def host_smbios_public() -> dict[int, list[tuple[str, str]]]:
    """type -> [(field, value)] from the host's DMI, world-readable files only.

    Enough to say whether a definition names THIS machine, which is all
    `status` asks; the writing paths add the two root-only fields on top.
    Empty files are left out rather than written as empty strings.
    """
    fields: dict[int, list[tuple[str, str]]] = {0: [], 1: []}
    for file, (typ, field) in DMI_PUBLIC.items():
        try:
            value = (DMI_DIR / file).read_text(encoding="utf-8").strip()
        except OSError:
            value = ""
        if value:
            fields[typ].append((field, value))
    return fields


def host_smbios_secrets() -> list[tuple[str, str]]:
    """The host's (serial, uuid), read through sudo. Dies rather than guesses."""
    paths = [str(DMI_DIR / f) for f in DMI_ROOT]
    say(f"$ sudo cat {' '.join(paths)}   (seri + UUID: yalnız root okur, "
        f"yalnız domain tanımına yazılır)")
    r = run(["sudo", "cat", *paths], check=False)
    if r.returncode != 0:
        tail = (r.stderr or "").strip().splitlines()
        die(f"host'un seri/UUID'si okunamadı (sudo cat rc={r.returncode}"
            + (f": {tail[-1]}" if tail else "")
            + "). Onlarsız yazılan tablo lisansı taşımaz; tur burada duruyor.")
    lines = [ln.strip() for ln in r.stdout.splitlines() if ln.strip()]
    uuids = [ln for ln in lines if UUID_RE.fullmatch(ln)]
    serials = [ln for ln in lines if ln not in uuids]
    if len(uuids) != 1 or len(serials) != 1:
        die(f"host'un seri/UUID'si beklenen biçimde değil: {len(lines)} satır "
            f"okundu, 1 seri + 1 UUID bekleniyordu. Boş bir seri lisans taşımaz.")
    return [("serial", serials[0]), ("uuid", uuids[0])]


def host_smbios_for_writing() -> list[str]:
    """The -smbios pair to write, serial and uuid included -- or a refusal.

    The one entry for both writing paths (`build --host-smbios` and `smbios`),
    so that neither can drift into writing the table without the two fields
    the licence is bound to.
    """
    fields = host_smbios_public()
    if not fields[0] or not fields[1]:
        die(f"{DMI_DIR} okunamadı ya da boş -- host SMBIOS tablosu taşımıyor mu?")
    fields[1].extend(host_smbios_secrets())
    return smbios_args(fields)


def smbios_args(fields: dict[int, list[tuple[str, str]]]) -> list[str]:
    """['-smbios', 'type=0,…', '-smbios', 'type=1,…'] in the activating form.

    Commas are removed, not escaped, and the fields go in SMBIOS_ORDER: both
    are what the licence's hash was computed from (the section above). A
    comma-free, fixed-order string is also the one that compares equal to
    itself across rounds, which is what lets `smbios` say "nothing changed".
    """
    args: list[str] = []
    for typ in (0, 1):
        pairs = dict(fields.get(typ) or [])
        if not pairs:
            continue
        order = [k for k in SMBIOS_ORDER.get(typ, ()) if k in pairs]
        order += [k for k in pairs if k not in order]
        body = ",".join(f"{k}={pairs[k].replace(',', '')}" for k in order)
        args += ["-smbios", f"type={typ},{body}"]
    return args


def smbios_values_of(xml_text: str) -> list[str]:
    """The 'type=…' halves of every -smbios pair a definition carries."""
    args = qemu_args_of(xml_text)
    return [args[i + 1] for i in range(len(args) - 1) if args[i] == "-smbios"]


def smbios_fields(value: str) -> dict[str, str]:
    """'type=1,a=b,d=e' -> {'type': '1', 'a': 'b', 'd': 'e'}.

    A doubled comma (QemuOpts' escape, which a hand-written line may carry) is
    read back as a literal comma so that the summary prints what QEMU shows.
    """
    out: dict[str, str] = {}
    for part in value.replace(",,", "\x00").split(","):
        key, _, val = part.partition("=")
        out[key] = val.replace("\x00", ",")
    return out


def smbios_tables(values: list[str]) -> dict[str, dict[str, str]]:
    """{'0': {...}, '1': {...}} keyed by SMBIOS type; a later pair wins."""
    return {f.get("type", "?"): f for f in map(smbios_fields, values)}


def _masked(value: str, keep: int = 4) -> str:
    """Enough of a serial or uuid to recognise it, not enough to copy it."""
    return f"…{value[-keep:]}" if len(value) > keep else "…"


def smbios_summary(values: list[str]) -> str:
    tables = smbios_tables(values)
    system, bios = tables.get("1", {}), tables.get("0", {})
    parts = [f"{system.get('manufacturer', '?')} {system.get('product', '?')}",
             f"BIOS {bios.get('version', '?')}"]
    if system.get("serial") and system.get("uuid"):
        parts.append(f"seri {_masked(system['serial'])} "
                     f"UUID {_masked(system['uuid'])}")
    else:
        parts.append("seri/UUID YOK")
    return " | ".join(parts)


def smbios_names_host(values: list[str]) -> bool | None:
    """Does the definition's type 1 name THIS machine? None: nothing to compare.

    Compared in the written form (commas removed), so that a definition this
    tool wrote reads as matching the host it was written from.
    """
    system = smbios_tables(values).get("1")
    host = {k: v.replace(",", "") for k, v in host_smbios_public()[1]}
    if not system or not host:
        return None
    return (system.get("manufacturer") == host.get("manufacturer")
            and system.get("product") == host.get("product"))


def guest_identity(name: str) -> dict | None:
    """What the guest sees in its own tables, plus Windows' licence state.

    One PowerShell round trip for all of it; single quotes only, because the
    expression travels as a guest-exec argument. The licence row is the one
    slmgr filters on -- Windows' own ApplicationID with a partial key present.
    """
    rows = ps_json(name, (
        "$cs = Get-CimInstance Win32_ComputerSystem; "
        "$b = Get-CimInstance Win32_BIOS; "
        "$p = Get-CimInstance Win32_ComputerSystemProduct; "
        "$l = Get-CimInstance SoftwareLicensingProduct | Where-Object { "
        f"$_.ApplicationID -eq '{WINDOWS_APP_ID}' -and $_.PartialProductKey "
        "} | Select-Object -First 1; "
        "[pscustomobject]@{ Manufacturer = $cs.Manufacturer; Model = $cs.Model; "
        "BiosVendor = $b.Manufacturer; BiosVersion = $b.SMBIOSBIOSVersion; "
        "Serial = $b.SerialNumber; Uuid = $p.UUID; "
        "License = $l.LicenseStatus; LicenseName = $l.Name } | "
        "ConvertTo-Json -Compress"))
    return rows[0] if rows and isinstance(rows[0], dict) else None


def report_smbios(name: str, alive: bool) -> None:
    """The definition's tables next to the host's, and the guest's next to both.

    THREE READINGS, EACH FROM A DIFFERENT PLACE. What the stored XML says is
    what QEMU will be handed; whether it names this host is what the licence
    depends on; and what the guest reports -- plus whether Windows calls
    itself licensed -- is the only reading that says the feature did its job.
    A definition that is right and a guest that is unlicensed is a real state
    (not rebooted since, no network, a table the check does not accept), and
    it is only visible with all three side by side.
    """
    values = smbios_values_of(virsh("dumpxml", name).stdout)
    if not values:
        print("SMBIOS : QEMU'nun kendi tabloları -- host kimliği yazılı değil; "
              f"yazmak: {self_cmd('guest', '--name', name, 'smbios')}")
    else:
        match = smbios_names_host(values)
        verdict = ("host'la eşleşiyor" if match
                   else "host'la EŞLEŞMİYOR -- bu makine değil?" if match is False
                   else "host'un DMI'ı okunamadı")
        print(f"SMBIOS : {smbios_summary(values)} -- {verdict}")
        system = smbios_tables(values).get("1", {})
        if not (system.get("serial") and system.get("uuid")):
            print("         seri/UUID yok: lisans bu tabloya bağlanmaz. Yeniden: "
                  f"{self_cmd('guest', '--name', name, 'smbios')}")
    if not alive:
        return
    seen = guest_identity(name)
    if not seen:
        print("         misafir: sorulamadı (ajan var, sorgu cevap vermedi)")
        return
    system = smbios_tables(values).get("1", {}) if values else {}
    agrees = (bool(system)
              and seen.get("Manufacturer") == system.get("manufacturer")
              and seen.get("Model") == system.get("product"))
    print(f"         misafir: {seen.get('Manufacturer') or '?'} "
          f"{seen.get('Model') or '?'}, BIOS {seen.get('BiosVersion') or '?'}"
          + (" -- tanımla eşleşiyor" if agrees
             else " -- tanımla EŞLEŞMİYOR (tanımdan beri yeniden başlatılmadı?)"
             if values else ""))
    status = seen.get("License")
    try:
        code = int(status)
    except (TypeError, ValueError):
        print("         lisans : sorulamadı")
        return
    print(f"         lisans : {'etkin' if code == 1 else 'ETKİN DEĞİL'} "
          f"(LicenseStatus={code}: {LICENSE_STATES.get(code, '?')}; "
          f"{seen.get('LicenseName') or '?'})")


SMBIOS_PAIR = re.compile(
    r"[ \t]*<qemu:arg value=(['\"])-smbios\1\s*/>\n"
    r"[ \t]*<qemu:arg value=(?:\"[^\"]*\"|'[^']*')\s*/>\n")
CMDLINE_END = re.compile(r"[ \t]*</qemu:commandline>")
DOMAIN_OPEN = re.compile(r"<domain\b[^>]*>")


def with_smbios(xml: str, args: list[str]) -> str:
    """The definition with its -smbios pairs replaced by `args`, or removed.

    A TEXT EDIT, NOT AN XML ROUND TRIP, for the reason `passthrough` gives: the
    stored XML carries blocks this script did not write, and re-serialising
    all of them to change two lines is how one comes back different. What
    changed is read back from libvirt afterwards. Every -smbios pair in the
    block is this command's to replace -- the table is one answer, and two
    writers of it would be two.
    """
    xml = SMBIOS_PAIR.sub("", xml)
    if not args:
        return xml
    lines = qemu_arg_lines(args)
    end = CMDLINE_END.search(xml)
    if end:
        return xml[:end.start()] + lines + xml[end.start():]
    # No block yet: the namespace must come with it -- both halves or neither.
    head = DOMAIN_OPEN.search(xml)
    if head is None:
        die("tanımda <domain …> başlığı bulunamadı")
    if "xmlns:qemu=" not in head.group(0):
        xml = xml[:head.end() - 1] + QEMU_NS + xml[head.end() - 1:]
    block = f"  <qemu:commandline>\n{lines}  </qemu:commandline>\n"
    return xml.replace("</domain>", block + "</domain>", 1)


# --------------------------------------------------------------------------- #
# handing the card to the domain
# --------------------------------------------------------------------------- #

# managed='no' IS THE WHOLE POINT AND IT IS NOT A DETAIL. With managed='yes'
# libvirt detaches the device from its host driver itself, which would make it a
# second writer to the same sysfs paths as the handover hook -- and a second
# writer is what wedged this machine three times. The hook binds, libvirt only
# opens what it is given. This mirrors the working guest's XML byte for byte.
#
# The guest-side <address> is deliberately absent: libvirt assigns a PCIe root
# port and a slot, the same way it did for the guest this was copied from.
HOSTDEV_XML = """    <hostdev mode='subsystem' type='pci' managed='no'>
      <source>
        <address domain='0x{domain:04x}' bus='0x{bus:02x}' \
slot='0x{slot:02x}' function='0x{function:x}'/>
      </source>
    </hostdev>
"""

HOSTDEV_BLOCK = re.compile(
    r"[ \t]*<hostdev mode='subsystem' type='pci'.*?</hostdev>\n",
    re.DOTALL,
)

# WHAT HOSTDEV_BLOCK CANNOT TELL APART, AND WHO HAS TO ASK. The pattern above
# matches every type='pci' hostdev, card and disk alike, because both of its
# callers want the same "which block points at this function" answer. Only
# `managed` says who binds the device: 'no' for the card, whose one writer is
# the handover hook (HOSTDEV_XML), 'yes' for a controller libvirt binds itself
# (NVME_HOSTDEV_XML). Either quote style and any attribute order -- libvirt's
# dumpxml is normalised, a hand-edited definition is not, and the hook reads
# type='pci' the same way (data/50-vfio-handover:253).
HOSTDEV_MANAGED = re.compile(r"<hostdev\b[^>]*\bmanaged=['\"](yes|no)['\"]")


def _managed(block: str) -> bool:
    """Does libvirt bind this hostdev itself? A missing attribute means no."""
    m = HOSTDEV_MANAGED.search(block)
    return m is not None and m.group(1) == "yes"


def address_parts(address: str) -> dict[str, int]:
    """0000:01:00.0 -> the four numbers libvirt wants, or a refusal."""
    m = re.fullmatch(r"([0-9a-f]{4}):([0-9a-f]{2}):([0-9a-f]{2})\.([0-7])",
                     address.lower())
    if not m:
        die(f"PCI adresi anlaşılmadı: {address}")
    d, b, s, f = m.groups()
    return {"domain": int(d, 16), "bus": int(b, 16),
            "slot": int(s, 16), "function": int(f, 16)}


def redefine(xml_text: str):
    """Hand libvirt an edited domain XML. Callers verify the result afterwards."""
    with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False) as fh:
        fh.write(xml_text)
        tmp = fh.name
    try:
        virsh("define", tmp, capture=False)
    finally:
        os.unlink(tmp)


def dgpu_addresses(profile_name: str | None) -> list[str]:
    """The PCI functions this machine's discrete GPU occupies, gate first.

    THE GATE IS core.doctor.gate() AND NOT A CHECK OF OUR OWN. A domain that
    names a PCI address is as machine-specific as anything `install` writes, and
    on a machine the tool does not recognise the address would be a guess with a
    VM built on top of it. CLAUDE.md: one owner for that question, so that a new
    subcommand cannot accidentally skip it.

    The audio function comes along because it shares the IOMMU group: handing
    over one without the other leaves the guest with a card whose sound device
    is still on the host, and the group is the unit a handover moves.
    """
    if str(HERE.parent) not in sys.path:
        sys.path.insert(0, str(HERE.parent))
    from core import doctor, hostfiles, install as install_mod, probe

    open_gate, p, _ = doctor.gate(profile_name)
    if not open_gate or p is None:
        die("Kapı kapalı -- bu makinede karta dokunan bir domain tanımlanmaz. "
            f"Teşhis: {self_cmd('doctor')}")
    layout = install_mod.resolve(probe.read_machine(), p)
    if layout is None:
        die(f"Kartın adresleri çözülemedi. Teşhis: {self_cmd('doctor')}")
    if not hostfiles.HOOK.exists():
        say(f"UYARI: {hostfiles.HOOK} yok -- kartı devredecek hook kurulu değil, "
            f"domain başlatılamaz. Önce: {self_cmd('install')}")
    return [layout.dgpu] + ([layout.dgpu_audio] if layout.dgpu_audio else [])


def cmd_passthrough(a):
    """Put the card into a domain we built, or take it back out.

    WHY THIS IS A COMMAND AND NOT `virsh edit`. It is the one difference between
    the cardless rehearsal and the round that proves the setup, so it has to be
    a single reversible step rather than a hand edit made at the wrong moment --
    and the moment is usually a plain VT with the desktop's card at stake.

    IT ONLY EDITS A SHUT-OFF DOMAIN. Attaching a hostdev to a running guest asks
    libvirt to bind the device there and then, outside the hook and with the
    host still driving the card. The hook runs at domain start; that is the only
    time the card moves.

    The edit is a text insertion rather than an XML round trip on purpose: the
    stored XML carries blocks this script did not write -- libosinfo's metadata,
    our own ownership mark, the qemu:commandline that carries Looking Glass --
    and re-serialising all of them to change two is how one of them quietly
    comes back different. What changed is read back from libvirt afterwards.
    """
    guard(a.name, owned_image(a))
    if not domain_exists(a.name):
        die(f"'{a.name}' tanımlı değil")
    state = domain_state(a.name)
    if state != "shut off":
        die(f"'{a.name}' şu an '{state}' -- kart yalnızca kapalı bir domain'e "
            f"eklenir. Kartı domain açılırken hook taşır, çalışırken kimse.")

    addresses = dgpu_addresses(a.profile)
    xml = virsh("dumpxml", a.name).stdout
    kept, dropped = [], []
    for block in HOSTDEV_BLOCK.findall(xml):
        (dropped if any(_matches(block, addr) for addr in addresses)
         else kept).append(block)

    if a.off:
        if not dropped:
            say(f"'{a.name}' zaten kartsız -- değişiklik yok")
            return 0
        for block in dropped:
            xml = xml.replace(block, "", 1)
    else:
        if len(dropped) == len(addresses):
            say(f"'{a.name}' kartı zaten alıyor -- değişiklik yok")
            return 0
        # A partial set is worse than none -- the guest would get the GPU
        # without its audio function -- so the pair is rewritten as a whole.
        for block in dropped:
            xml = xml.replace(block, "", 1)
        added = "".join(HOSTDEV_XML.format(**address_parts(addr))
                        for addr in addresses)
        xml = xml.replace("  </devices>", added + "  </devices>", 1)

    redefine(xml)

    # Read back rather than trust the define: this is the step where a lost
    # ownership mark or a dropped ivshmem block would only surface as "Looking
    # Glass shows nothing" a quarter of an hour later.
    after = virsh("dumpxml", a.name).stdout
    claims = pci_claims(a.name)
    say(f"'{a.name}' aldığı PCI işlevleri: {' '.join(sorted(claims)) or '(yok)'}")
    # Off the read-back claims and not off `addresses`, so --off goes quiet by
    # arithmetic rather than by a branch: whatever the domain no longer takes
    # cannot be co-claimed by anybody as far as this domain is concerned.
    report_co_claimants(a.name, claims)
    say(f"  işaret: {'duruyor' if marker_of(a.name) else 'YOK -- kaybolmuş'}")
    say(f"  ivshmem: {'duruyor' if 'mem-path' in after else 'yok'}")
    if a.off:
        remaining = set(addresses) & claims
        if remaining:
            die(f"kart çıkarılamadı -- domain hâlâ istiyor: "
                f"{' '.join(sorted(remaining))}")
    else:
        missing = set(addresses) - claims
        if missing:
            die(f"kart eklenemedi -- eksik: {' '.join(sorted(missing))}")
        for addr in addresses:
            say(f"  {addr} şu an host'ta: {host_driver_of(addr)}")
        say("Bundan sonrası düz VT'den koşulur: "
            + self_cmd("guest", "--name", a.name, "setup", "--start"))
    return 0


SOURCE_BLOCK = re.compile(r"<source>(.*?)</source>", re.DOTALL)


def _matches(block: str, address: str) -> bool:
    """Does this <hostdev> block point at that PCI function?

    Matched on the four attributes rather than on a rendered line, because the
    text being searched is libvirt's output and this script's rendering only
    has to agree with it semantically.

    ONLY THE <source> ADDRESS COUNTS, AND THE BLOCK CARRIES TWO. libvirt adds a
    guest-side <address type='pci'> of its own -- the slot the device gets
    *inside* the VM -- which has nothing to do with the host address being
    asked about. Searching the whole block let the four attributes be satisfied
    from different elements, and that is not hypothetical: measured 2026-08-19
    on this machine, the dGPU audio function's block (source 01:00.1, guest
    06:00.0) answered True for 0000:01:00.0, taking bus and slot from the
    source and function from the guest address. In that particular pairing it
    was harmless, because the block was going to be dropped anyway. The
    numbering it depends on is not: guest addresses here came out 0x04, 0x05,
    0x06 for three hostdevs, and they move with the device set.
    """
    source = SOURCE_BLOCK.search(block)
    if source is None:
        return False
    parts = address_parts(address)
    return all(f"{key}='0x{parts[key]:0{width}x}'" in source.group(1)
               for key, width in (("domain", 4), ("bus", 2),
                                  ("slot", 2), ("function", 1)))


# --------------------------------------------------------------------------- #
# handing a whole NVMe controller to the domain
# --------------------------------------------------------------------------- #

# managed='yes' HERE, AND managed='no' FOR THE CARD -- THE DIFFERENCE IS WHO
# BINDS, AND IT IS THE SAME ONE-WRITER RULE IN BOTH CASES.
#
# The card has a writer already: the handover hook, which has to unload the
# nvidia stack in a particular order before anything touches unbind. Letting
# libvirt detach it too would put a second writer on the same sysfs paths, and
# a second writer is what wedged this machine three times. So the card is
# managed='no' -- the hook binds, libvirt only opens what it is given.
#
# A disk has no such writer and needs none. There is no module to unload, no
# poller reading driver_override, no desktop holding a device node: the nvme
# driver releases the controller on unbind and takes it back on probe.
# Measured 2026-08-18 on this machine, on the empty Crucial (0000:02:00.0):
# driver_override -> nvme/unbind -> drivers_probe put it on vfio-pci, created
# /dev/vfio/15, and removed it from lsblk; the symmetric undo brought nvme0 and
# the by-id links back.
#
# So for a disk libvirt is the ONLY writer, and managed='yes' is what makes it
# the only one -- it binds at domain start and gives the controller back at
# domain stop.
#
# IT DOES NOT DO IT IN THOSE THREE WRITES, AND THE KERNEL LOG IS NOT SILENT.
# An earlier revision of this comment said both, and a real round measured on
# 2026-08-18 says otherwise: on the way out libvirt also resets the function
# ("vfio-pci 0000:02:00.0: resetting" / "reset done"), and the way back is a
# full nvme probe -- seven lines, byte for byte the ones this drive already
# prints at boot ("missing or invalid SUBNQN field", "Ignoring bogus Namespace
# Identifiers", ...). None of it is an error. It is written down because the
# opposite claim invites the mistake it caused: a round that greps the kernel
# log without comparing against boot reads the return leg as a fault.
#
# The alternative that was NOT taken: a boot-time rule (modprobe.d ids= or a
# udev driver_override) that keeps the disk on vfio-pci permanently. It would
# have to key on vendor:device, which names a *model* and not a drive -- on a
# machine whose boot disk is the same model it would claim the boot disk,
# before any of this tool's protections can run, and the symptom is a machine
# that does not boot. K14's hard protection can only be honest if it runs where
# it can read the host's mounts and fstab, and that is here, not in early boot.
NVME_HOSTDEV_XML = """    <hostdev mode='subsystem' type='pci' managed='yes'>
      <source>
        <address domain='0x{domain:04x}' bus='0x{bus:02x}' \
slot='0x{slot:02x}' function='0x{function:x}'/>
      </source>
{boot}    </hostdev>
"""

# Mode 2's one extra line. MEASURED, not assumed: libvirt 12.6.0 accepts a
# <boot order> inside <hostdev managed='yes'> and hands it back in the same
# place on dumpxml (2026-08-19, on a throwaway domain). The round that measures
# what the entry is FOR has since been run (2026-08-19, no install): with the
# CD's boot entry removed the firmware lists the namespace itself as a boot
# candidate, by model and controller serial, on a drive carrying no ESP. What
# is still unmeasured is an install completing onto it and booting afterwards.
#
# THE NUMBER IS AN ARGUMENT BECAUSE THE ROUNDS DISAGREE ABOUT WHAT IS FIRST.
# An installing round boots the CD and leaves the drive second. An adopting one
# attaches no CD, so the drive is the only bootable thing in the domain, and a
# gap at order 1 would be a reference to a disc that is not there.
NVME_BOOT_XML = "      <boot order='{order}'/>\n"

# The qcow2 half of the same slot. It is the block that used to sit in the
# template verbatim; it moved here when the template gained @@SYSTEM@@, so that
# the two kinds of system disk are written side by side instead of one being a
# file and the other a string.
SYSTEM_DISK_XML = """    <disk type='file' device='disk'>
      <driver name='qemu' type='qcow2' cache='none' io='threads' discard='unmap'/>
      <source file='{disk}'/>
      <target dev='vda' bus='virtio'/>
      <boot order='2'/>
    </disk>
"""

# The install discs, and the third thing that differs between rounds. They sat
# in the template verbatim until --adopt arrived: a template carrying three
# <source> paths cannot express a round that attaches none of them, and the
# helper ISO is precisely the medium an adopting round must never have. Same
# move SYSTEM_DISK_XML made when the template gained @@SYSTEM@@ -- what differs
# between the rounds lives here, side by side; what is identical stays there.
INSTALL_MEDIA_XML = """    <!-- Boot order 1. The firmware's "Press any key to boot from CD" window is
         what guest/build.py spends its first seconds answering; after that
         window closes on later reboots, the prompt times out and the disk wins. -->
    <disk type='file' device='cdrom'>
      <driver name='qemu' type='raw'/>
      <source file='{winiso}'/>
      <target dev='sda' bus='sata'/>
      <readonly/>
      <boot order='1'/>
    </disk>

    <disk type='file' device='cdrom'>
      <driver name='qemu' type='raw'/>
      <source file='{virtioiso}'/>
      <target dev='sdb' bus='sata'/>
      <readonly/>
    </disk>

    <!-- The helper ISO. Setup finds autounattend.xml by scanning drive roots,
         so this needs no boot entry and no known drive letter. -->
    <disk type='file' device='cdrom'>
      <driver name='qemu' type='raw'/>
      <source file='{unattendiso}'/>
      <target dev='sdc' bus='sata'/>
      <readonly/>
    </disk>
"""

# --debloat fills these two placeholders; an off round fills them with "" so
# the answer file carries no empty RunSynchronous element and stages no scripts.
# Orders 3-4 run debloat.ps1 in specialize; the cmd wrapper forces exit 0 so a
# PowerShell parse error cannot halt Setup (the script logs its own failures).
DEBLOAT_STAGE_XML = r"""<RunSynchronousCommand wcm:action="add">
          <Order>3</Order>
          <Description>stage debloat.ps1 from the helper ISO</Description>
          <Path>cmd /c for %i in (D E F G H I) do @if exist %i:\vfioctl\debloat.ps1 copy /y %i:\vfioctl\debloat.ps1 C:\Windows\Setup\Scripts\debloat.ps1</Path>
        </RunSynchronousCommand>
        <RunSynchronousCommand wcm:action="add">
          <Order>4</Order>
          <Description>run debloat.ps1</Description>
          <Path>cmd /c powershell.exe -NoProfile -NonInteractive -ExecutionPolicy Bypass -File C:\Windows\Setup\Scripts\debloat.ps1 &amp; exit /b 0</Path>
        </RunSynchronousCommand>"""


# @@WINPE_INSTALL@@ becomes one of these. The normal one is what Setup has
# always used; {imagename} is filled in by the renderer before it goes in, so
# the slot carries no nested placeholder for render() to trip over.
SETUP_INSTALL_XML = """<DiskConfiguration>
        <WillShowUI>OnError</WillShowUI>
        <Disk wcm:action="add">
          <DiskID>0</DiskID>
          <WillWipeDisk>true</WillWipeDisk>
          <CreatePartitions>
            <CreatePartition wcm:action="add">
              <Order>1</Order><Type>EFI</Type><Size>260</Size>
            </CreatePartition>
            <CreatePartition wcm:action="add">
              <Order>2</Order><Type>MSR</Type><Size>16</Size>
            </CreatePartition>
            <CreatePartition wcm:action="add">
              <Order>3</Order><Type>Primary</Type><Extend>true</Extend>
            </CreatePartition>
          </CreatePartitions>
          <ModifyPartitions>
            <ModifyPartition wcm:action="add">
              <Order>1</Order><PartitionID>1</PartitionID>
              <Format>FAT32</Format><Label>System</Label>
            </ModifyPartition>
            <ModifyPartition wcm:action="add">
              <Order>2</Order><PartitionID>2</PartitionID>
            </ModifyPartition>
            <ModifyPartition wcm:action="add">
              <Order>3</Order><PartitionID>3</PartitionID>
              <Format>NTFS</Format><Label>Windows</Label><Letter>C</Letter>
            </ModifyPartition>
          </ModifyPartitions>
        </Disk>
      </DiskConfiguration>

      <ImageInstall>
        <OSImage>
          <InstallFrom>
            <MetaData wcm:action="add">
              <Key>/IMAGE/NAME</Key>
              <Value>{imagename}</Value>
            </MetaData>
          </InstallFrom>
          <InstallTo>
            <DiskID>0</DiskID>
            <PartitionID>3</PartitionID>
          </InstallTo>
          <WillShowUI>OnError</WillShowUI>
        </OSImage>
      </ImageInstall>"""

# --disable-defender swaps the block above for this: setup.exe's whole windowsPE
# stage is handed to pe-install.cmd, which applies the image itself and turns
# Defender off in the offline hive before the first boot. See pe-install.cmd.
PE_INSTALL_RUNSYNC_XML = r"""<RunSynchronous>
        <RunSynchronousCommand wcm:action="add">
          <Order>1</Order>
          <Description>vfioctl applies the image and disables Defender offline</Description>
          <Path>cmd /c for %i in (C D E F G H I) do @if exist %i:\vfioctl\pe-install.cmd call %i:\vfioctl\pe-install.cmd</Path>
        </RunSynchronousCommand>
      </RunSynchronous>"""


def nvme_hostdev_xml(address: str, *, boot_order: int | None = None) -> str:
    """The <hostdev> for one controller; a boot entry only when it is the system disk."""
    return NVME_HOSTDEV_XML.format(
        boot=NVME_BOOT_XML.format(order=boot_order) if boot_order else "",
        **address_parts(address))


def nvme_item(address: str):
    """core.inventory's verdict for one PCI address, or a refusal.

    THE VERDICT IS NOT RE-DERIVED HERE. core.inventory owns "may this device
    move and what does the host lose" for every bus, and it is the half of K14
    that was written before anything existed that could hand a disk over. A
    second table in this file would be a second answer, and the one that
    drifted would be the one nobody reads until it lets a mounted disk through.
    """
    if str(HERE.parent) not in sys.path:
        sys.path.insert(0, str(HERE.parent))
    from core import inventory, probe
    from core import profile as profile_mod

    machine = probe.read_machine()
    p = profile_mod.select(machine.dmi_vendor, machine.dmi_product)
    items, _ = inventory.pci_items(machine, p, inventory.host_storage_claims(),
                                   probe.usb_devices())
    for item in items:
        if item.ident == address:
            return item, inventory
    die(f"{address} bu makinede bir PCI cihazı değil. "
        f"Ne var: {self_cmd('inventory')}")


def nvme_candidate(address: str):
    """K14's gate for one controller: print the verdict, refuse a REFUSE.

    IT MOVED OUT OF cmd_nvme BECAUSE A SECOND CALLER ARRIVED, and the second
    one raises the stakes rather than repeating them. `nvme --attach`
    authorises an XML line; `build --system-nvme` authorises an unattended
    install that partitions the drive. The question underneath is the same --
    is the host standing on this disk -- and core.inventory owns the answer. A
    copy of the gate in the build path would be the copy that drifted, and the
    direction it drifts in is "let a mounted disk through".

    WHAT THIS GATE DOES NOT ANSWER, and the build path says so in its own
    words: `✓` means the host is not standing on the drive, NOT that the drive
    is empty. inventory never reads disk content -- no blkid, no wipefs -- so a
    full-but-unmounted disk passes here exactly like a blank one.
    """
    item, inv = nvme_item(address)
    # The subcommand's name is a promise about what moves. Without this the
    # verdict alone would let a Wi-Fi card through, because inventory rightly
    # judges it "uyarı" and not "red" -- a true answer to a question neither
    # caller is asking.
    if not _is_nvme(address):
        die(f"{address} bir NVMe denetleyicisi değil ({item.title}). "
            f"Bu komut yalnızca depolama denetleyicisi devreder.")
    say(f"{item.ids} — {item.title} (grup {item.group or '?'}, "
        f"host sürücüsü {item.driver})")
    for reason in item.reasons:
        say(f"  {reason}")
    if item.verdict == inv.REFUSE:
        die(f"{address} devredilemez -- yukarıdaki gerekçe. "
            f"Bu K14'ün sert koruması ve bayrağı yoktur.")
    return item


def guard_nvme_detach(name: str, address: str, blocks: list[str]) -> None:
    """Refuse to delete a <hostdev> block this subcommand did not write.

    ONLY ONE OF THE TWO BRANCHES WAS EVER FILTERED. --attach goes through
    nvme_candidate(), which refuses an address that is not an NVMe controller;
    --detach asked nothing and handed the whole match set to str.replace(). So
    `nvme --detach <the card's address>` deleted the card's own hostdev line,
    and deleted it quietly -- the read-back afterwards only asks whether the
    address is gone, which by then it was.

    WHAT IT LEFT BEHIND WAS WORSE THAN EITHER END STATE. The audio function
    stays in the definition, and the hook's gate is "any of $DEVICES appears in
    this XML" while its action is "for dev in $DEVICES"
    (data/50-vfio-handover:271-284, 427-429, 681-684). The next start therefore
    still unloads the nvidia stack and binds both functions to vfio-pci: the
    host loses the card and the guest gets a sound device with no GPU behind
    it.

    THE TEST IS THE XML, NOT THE HARDWARE, AND THAT IS THE WHOLE DESIGN. The
    obvious guard -- ask _is_nvme(address) the way --attach does -- would
    refuse exactly the two states this command exists to repair: an address
    whose drive is gone and one that now carries something else both read
    False there, and guard_nvme_identity() prints this very command as their
    remedy. `managed` is a fact about the block being deleted, and it survives
    the drive going missing. It needs no profile either -- dgpu_addresses() is
    the other way to name the card and it dies behind doctor.gate(), which
    would turn a closed gate into a wrong refusal.

    A refusal rather than a filter, because filtering the card's block out of
    `blocks` drops the flow into the "not taking it anyway" branch, and that
    prints a success message about a device the domain visibly does take.
    """
    if not blocks:
        # Nothing to delete. Said out loud rather than left to `all([])`,
        # because the checks added below must not reach an address the domain
        # does not take: the caller answers that with "değişiklik yok" and
        # returns 0, and turning that no-op into a death would make
        # `--detach <an address that moved>` unsafe to type -- which is one of
        # the two shapes this command exists to repair.
        return

    if not all(_managed(b) for b in blocks):
        die(f"{address} bu domain'de managed='no' yazılmış bir hostdev -- onu "
        f"libvirt değil devir hook'u bağlıyor. Kart böyle yazılır (K8) ve bu "
        f"komut ona dokunmaz.\n"
        f"  Kartı domain'den çıkarmak: "
        f"{self_cmd('guest', '--name', name, 'passthrough', '--off')} -- o, "
        f"kartın iki işlevini birlikte alır. Yalnız birini silmek misafire "
        f"GPU'suz bir ses işlevi bırakır, hook devri yine de yapar.")

    # THE SECOND STRANGER, AND WHY managed ALONE DOES NOT NAME IT. `managed`
    # separates the card from a controller libvirt binds; it says nothing about
    # WHO wrote the block. virt-manager attaching a NIC writes managed='yes'
    # too, and this command would have deleted it on the strength of the
    # address matching.
    #
    # TWO SIGNS OF OURS, AND EITHER ONE IS ENOUGH -- that is what keeps the
    # repair paths open, and they are the reason the check was not written the
    # obvious way (as _is_nvme, the way --attach asks):
    #   * a record under our marker names the address, which survives the drive
    #     being replaced by something else, and
    #   * the address still carries an NVMe controller, which survives the
    #     record being lost with the marker.
    # An address carrying NOTHING is ours to clean too: a stranger's device
    # cannot be the thing that is missing, and a stale line pointing at a
    # pulled drive is precisely what --detach is for.
    #
    # WHAT IS LEFT IS THE ONE STATE THIS CANNOT TELL APART -- no record AND a
    # live device that is not a disk -- and it refuses there rather than
    # guessing, because the two costs are not equal in kind but they are in
    # remedy: `virsh edit` puts back a wrongly deleted NIC and removes a
    # wrongly kept line, and it is named in the refusal for exactly that.
    if address in nvme_records(name):
        return
    device = pci_function(address)
    if device is None or _is_nvme(address):
        return
    die(f"{address} bu domain'de managed='yes' bir hostdev, ama bu aracın "
        f"yazdığına dair iz yok: kimlik kaydı yok, ve adres şu an NVMe "
        f"denetleyicisi değil ({device.ids}, sınıf {device.pci_class}, host "
        f"sürücüsü {device.driver or '(yok)'}).\n"
        f"  Başka bir aracın taktığı cihaz -- virt-manager'ın ağ kartı gibi -- "
        f"tam böyle görünür, ve bu komut onu silmez: adı NVMe devridir.\n"
        f"  Gerçekten bu aracın bıraktığı bayat bir satırsa elle silinir: "
        f"virsh -c {URI} edit {name}.\n"
        f"  Kaydı duran ya da adresinde hâlâ bir NVMe olan satırlar bu redde "
        f"takılmaz; adreste hiçbir cihaz yoksa da takılmaz.")


CDROM_BLOCK = re.compile(r"<disk\b[^>]*device='cdrom'.*?</disk>", re.DOTALL)


# The medium inside a CD-ROM drive. Self-closing is what libvirt renders here,
# but a domain that has run can carry a <seclabel> child, so both shapes are
# matched -- the line is being deleted, and a half-matched line would leave
# libvirt an unclosed element.
CDROM_SOURCE = re.compile(
    r"[ \t]*<source file='([^']*)'\s*(?:/>|>.*?</source>)\n", re.DOTALL)
CDROM_TARGET = re.compile(r"<target dev='([^']*)'")
CDROM_BOOT = re.compile(r"<boot order='([^']*)'")


def cdrom_media(xml: str) -> list[tuple[str, str, str, str]]:
    """(target dev, medium path, boot order or '', block) per loaded CD-ROM.

    A drive with no medium is not listed: it is already ejected, and reporting
    it as work to do is how a second run of a finished command looks like a
    failure.
    """
    out = []
    for block in CDROM_BLOCK.findall(xml):
        source = CDROM_SOURCE.search(block)
        if not source:
            continue
        dev = CDROM_TARGET.search(block)
        boot = CDROM_BOOT.search(block)
        out.append((dev.group(1) if dev else "?", source.group(1),
                    boot.group(1) if boot else "", block))
    return out


def is_answer_file(path: str) -> bool:
    """Does this medium carry the answer file this tool renders?"""
    return os.path.basename(path).lower() == "unattend.iso"


DISK_BLOCK = re.compile(r"<disk\b.*?</disk>", re.DOTALL)
DISK_BUS = re.compile(r"<target\b[^>]*\bbus='([^']*)'")


def cdrom_drives(xml: str) -> list[tuple[str, str, str, str]]:
    """(target dev, bus, medium path or '', block) per CD-ROM drive.

    The counterpart to cdrom_media, which lists only LOADED drives because an
    empty one is work already done. Removing a drive is the other question --
    an empty drive is exactly the one worth removing -- so this one lists them
    all and lets the caller say which half it means.
    """
    out = []
    for block in CDROM_BLOCK.findall(xml):
        dev = CDROM_TARGET.search(block)
        bus = DISK_BUS.search(block)
        source = CDROM_SOURCE.search(block)
        out.append((dev.group(1) if dev else "?", bus.group(1) if bus else "?",
                    source.group(1) if source else "", block))
    return out


def bus_neighbours(xml: str, buses: set[str]) -> list[tuple[str, str]]:
    """(target dev, bus) for non-CD-ROM disks sharing a bus with those given.

    THIS IS THE WHOLE GUARD BEHIND --drives, and it is the reason eject has
    always stopped at the medium: pulling a drive renumbers the units under it
    on the same bus, and an installed guest remembers drive letters. The
    concern is real but it is about NEIGHBOURS -- with nothing else on the bus
    there is nothing left to renumber, which is the ordinary shape of mode 2,
    where the system disk is a passed-through NVMe controller and the only SATA
    devices in the domain are the drives being removed.

    So the question asked is not "which mode is this" but "is anything else
    sitting on this bus", which answers itself from the definition and stays
    right for a layout nobody has built yet.
    """
    out = []
    for block in DISK_BLOCK.findall(xml):
        if "device='cdrom'" in block:
            continue
        bus = DISK_BUS.search(block)
        if bus and bus.group(1) in buses:
            dev = CDROM_TARGET.search(block)
            out.append((dev.group(1) if dev else "?", bus.group(1)))
    return out


def answer_file_isos(xml: str) -> list[str]:
    """CD-ROM sources in this domain that carry an answer file, by name.

    MATCHED ON THE NAME THIS TOOL GIVES ITS OWN ISO, and that limit is stated
    in the warning rather than hidden: a hand-rolled answer disc called
    something else reads as an ordinary CD-ROM here. What the check is for is
    the ISO `build` attaches and only `guest eject` takes back out -- measured
    on this machine, win11-test still carried it long after its install had
    finished, which is why the ejecting verb was written at all.
    """
    return [path for _, path, _, _ in cdrom_media(xml) if is_answer_file(path)]


def guard_unattended_answer_file(name: str, xml: str, address: str,
                                 confirmed: bool) -> None:
    """Attaching a real drive to a domain still armed to answer Setup.

    THE ASYMMETRY THIS CLOSES. `build --system-nvme` will not partition a drive
    without EVET typed at a terminal, because an unattended install is the one
    thing in this tool that destroys data nobody asked it to touch. --attach
    reaches the same hardware by another road: it adds a physical controller
    and signs off with "the guest sees a blank disk, the guest partitions it".
    That sentence is true of a guest a human drives. It is also true of a
    Setup that drives itself.

    WHAT IS KNOWN AND WHAT IS NOT, because the difference decides that this
    asks rather than refuses. Known: the ISO stays attached until somebody
    takes it out -- `build` never does, and `guest eject` is the verb that
    can -- and the answer file wipes DiskID 0, its own template comment
    justifying that number with "DiskID 0 is the only disk in the domain",
    which is the premise --attach removes. Not known: which disk a
    passed-through controller becomes once Setup enumerates them; that is
    exactly what the M1 measurement is for. An absolute refusal would be
    written on the unknown half, and would still block a freshly built domain,
    since it is `build` that leaves the ISO there.

    So the state is reported, the unknown is named as unknown, the remedy is
    now a command rather than a hand edit, and the same typed confirmation
    that mode 2 uses decides the rest.
    """
    isos = answer_file_isos(xml)
    if not isos:
        return
    say(f"UYARI: '{name}' hâlâ cevap dosyası ISO'sunu taşıyor: "
        f"{', '.join(isos)}")
    say(f"  Setup bir daha koşarsa autounattend DiskID 0'ı WillWipeDisk ile "
        f"siler. {address} eklendikten sonra DiskID sırasının ne olduğu "
        f"ÖLÇÜLMEDİ -- yani bu diskin silinmeyeceği söylenemiyor.")
    say(f"  Kurulum bittiyse ISO'nun işi de bitmiştir; çıkarmak: "
        f"{self_cmd('guest', '--name', name, 'eject')}")
    say(f"  Denetim adla eşleşir (unattend.iso); başka adla hazırlanmış bir "
        f"cevap diski buradan görünmez.")
    if confirmed:
        return
    deliberate = self_cmd(*redacted_argv(), "--confirm-unattended")
    if not sys.stdin.isatty():
        die(f"onay sorulacak bir terminal yok. Bilerek isteniyorsa: "
            f"{deliberate}")
    if input(f"  {address} yine de eklensin mi? Onaylamak için EVET yazın > "
             ).strip() != "EVET":
        die("onaylanmadı -- hiçbir şey yapılmadı.")


def cmd_nvme(a):
    """Give a whole NVMe controller to a shut-off domain, take it back, or ask.

    WHY A CONTROLLER AND NOT A DISK IMAGE. `--disk` elsewhere in this file is a
    qcow2 file the host owns and qemu reads; this is the physical controller,
    handed over whole. The two are opposite in every way that matters, which is
    why this subcommand is `nvme` and not `disk`: the guest gets the drive with
    its own queues and its own NVMe namespace, and the host stops seeing it at
    all for as long as the domain runs.

    IT IS ALL OR NOTHING, AND THAT IS THE HARDWARE TALKING. A PCI handover moves
    the whole IOMMU group; there is no half of a controller. If the host wants
    to keep using part of that drive the answer is not this command -- it is a
    raw partition on a virtio-blk disk, with the controller left where it is.

    IT ONLY EDITS A SHUT-OFF DOMAIN, for the same reason `passthrough` does: the
    bind happens when libvirt starts the domain. Attaching to a running guest
    asks it to bind the controller there and then, while the host may still have
    the drive mounted.

    THE EDIT IS A TEXT INSERTION, not an XML round trip -- the stored XML
    carries blocks this script did not write (libosinfo metadata, the ownership
    mark, the qemu:commandline that carries Looking Glass) and re-serialising
    all of them to change one is how one of them quietly comes back different.
    """
    if not domain_exists(a.name):
        die(f"'{a.name}' tanımlı değil")

    held = sorted(c for c in pci_claims(a.name) if _is_nvme(c))
    if not a.attach and not a.detach:
        say(f"'{a.name}' aldığı NVMe denetleyicileri: "
            f"{' '.join(held) or '(yok)'}")
        for addr in held:
            say(f"  {addr} şu an host'ta: {host_driver_of(addr)}")
        for check in check_nvme_identity(a.name):
            say(f"  {MARKS_NVME[check.state]} {check.address}: {check.detail}")
        say(f"Aday olanlar: {self_cmd('inventory')}")
        return 0

    state = domain_state(a.name)
    if state != "shut off":
        die(f"'{a.name}' şu an '{state}' -- denetleyici yalnızca kapalı bir "
            f"domain'e eklenir. Bağlamayı libvirt domain açılırken yapar.")

    address = (a.attach or a.detach).lower()
    address_parts(address)          # refuses a malformed address before anything

    xml = virsh("dumpxml", a.name).stdout
    blocks = [b for b in HOSTDEV_BLOCK.findall(xml) if _matches(b, address)]

    if a.detach:
        guard_nvme_detach(a.name, address, blocks)
        system = system_nvme_of(a.name)
        stale = False
        if system and system[0] == address:
            # A REFUSAL THAT PROTECTS A POINTER IS NOT PROTECTING A DISK. When
            # the identity check says the address no longer carries the
            # recorded drive, there is no system disk here to keep -- only a
            # stale address -- and refusing would leave the domain unable to
            # start (guard_nvme_identity dies) and unable to be corrected. That
            # dead end was real: the guard's own printed remedy was this very
            # command. The absolute refusal stands for every case where the
            # record still describes reality, which is the case it was written
            # for.
            state = {c.address: c for c in check_nvme_identity(a.name)}.get(address)
            stale = state is not None and state.state in NVME_FAULTS
            if stale:
                say(f"{address} sistem diski olarak kayıtlı, ama kayıt gerçeği "
                    f"göstermiyor: {state.detail}")
                say("  red uygulanmıyor -- korunacak bir sistem diski yok, "
                    "yalnız bayat bir adres var.")
        if system and system[0] == address and not stale:
            note = system[1]
            ident = " ".join(x for x in (note.get("model"),
                                         note.get("serial")) if x)
            ident = ident or "kimlik kaydı eksik"
            die(f"{address} '{a.name}'in SİSTEM DİSKİ ({ident}) -- "
                f"çıkarılmıyor, ve bunun bayrağı yok.\n"
                f"  Çıkarılsaydı geriye ileri yolu olmayan bir durum kalırdı: "
                f"açılmayan bir domain, artı hiçbir komutun geri koyamayacağı "
                f"bir disk. Boot sırasını yalnız 'build --system-nvme' yazar "
                f"ve o da diski baştan bölümlüyor; --attach denetleyiciyi geri "
                f"koyar ama boot sırasını yazmaz.\n"
                f"  Sistem diski domain'den ancak domain'le birlikte ayrılır: "
                f"{self_cmd('guest', '--name', a.name, 'clean')} domain'i "
                f"kaldırır ve diski içeriğine dokunmadan serbest bırakır.")
        if not blocks:
            # The XML says no, so the record must not keep saying yes: a note
            # with no hostdev behind it is what check_nvme_identity walks over
            # on every start, and what makes `clean` report a system disk the
            # domain does not take.
            if address in nvme_records(a.name):
                forget_nvme(a.name, address)
                say(f"'{a.name}' zaten {address}'i almıyordu -- artakalan "
                    f"kimlik kaydı silindi")
                return 0
            say(f"'{a.name}' zaten {address}'i almıyor -- değişiklik yok")
            return 0
        for block in blocks:
            xml = xml.replace(block, "", 1)
    else:
        nvme_candidate(address)
        guard_nvme_free(address, a.name)
        if blocks:
            say(f"'{a.name}' {address}'i zaten alıyor -- değişiklik yok")
            return 0
        # After the no-change return on purpose: a domain that already takes
        # the controller gains no risk from being asked about it again.
        guard_unattended_answer_file(a.name, xml, address,
                                     getattr(a, "confirm_unattended", False))
        xml = xml.replace("  </devices>",
                          nvme_hostdev_xml(address) + "  </devices>", 1)

    redefine(xml)

    # The identity note goes in AFTER the redefine, never before: `define`
    # replaces the stored XML with the text handed to it, so a metadata write
    # made first would be dumped, edited around and then written back out of an
    # older copy -- i.e. silently undone. Measured order, not a guess.
    if a.detach:
        moved = relocate_system_record(a.name, address)
        forget_nvme(a.name, address)
        if moved:
            say(f"sistem diski kaydı {moved}'e taşındı (seri aynı) -- "
                f"domain'i onarmak için: "
                f"{self_cmd('guest', '--name', a.name, 'nvme', '--attach', moved)}")
    else:
        if str(HERE.parent) not in sys.path:
            sys.path.insert(0, str(HERE.parent))
        from core import probe
        ident = probe.nvme_identity(address)
        record_nvme(a.name, ident)

    # Read back rather than trust the define: a lost ownership mark or a dropped
    # ivshmem block only surfaces as "Looking Glass shows nothing" much later.
    after = virsh("dumpxml", a.name).stdout
    claims = pci_claims(a.name)
    say(f"'{a.name}' aldığı PCI işlevleri: {' '.join(sorted(claims)) or '(yok)'}")
    say(f"  işaret: {'duruyor' if marker_of(a.name) else 'YOK -- kaybolmuş'}")
    say(f"  ivshmem: {'duruyor' if 'mem-path' in after else 'yok'}")
    if a.detach:
        if address in claims:
            die(f"çıkarılamadı -- domain hâlâ istiyor: {address}")
    else:
        if address not in claims:
            die(f"eklenemedi -- eksik: {address}")
        say(f"  {address} şu an host'ta: {host_driver_of(address)} "
            f"(domain kapalıyken host'undur, bağlamayı libvirt açılışta yapar)")
        note = nvme_records(a.name).get(address, {})
        say(f"  kimlik kaydı: {note.get('model') or '?'} "
            f"{note.get('serial') or '?'} ({note.get('ids') or '?'}) -- "
            f"başlatmadan önce adresin hâlâ bunu taşıdığı doğrulanır")
        say("Misafir onu boş bir disk olarak görür; bölümlemeyi misafir yapar.")
    return 0


def pci_function(address: str):
    """The PCI function sitting at this address right now, or None.

    SPLIT OUT OF _is_nvme BECAUSE "no" HAS TWO MEANINGS AND ONE CALLER NEEDS
    THEM APART. A False from _is_nvme covers both "that address carries
    something else" and "there is nothing at that address at all", and those
    two are exactly the difference between a stranger's live device and a line
    of ours whose drive has been pulled -- see guard_nvme_detach.
    """
    if str(HERE.parent) not in sys.path:
        sys.path.insert(0, str(HERE.parent))
    from core import probe
    return next((d for d in probe.read_machine().devices
                 if d.address == address), None)


def _is_nvme(address: str) -> bool:
    """Is that PCI function an NVMe controller on this machine right now?"""
    device = pci_function(address)
    return device is not None and device.pci_class.startswith("0x0108")


# --------------------------------------------------------------------------- #
# lending a USB device to a running guest
# --------------------------------------------------------------------------- #

# No `managed` attribute: libvirt's own documentation says it is read for
# type='pci' and ignored everywhere else. USB devices "are detached from the
# host on guest startup and reattached after the guest exits", and that is the
# whole mechanism -- there is no vfio-pci to bind, no IOMMU group to move, and
# nothing for the handover hook to do. Measured: a domain XML carrying only a
# USB hostdev makes the hook report "no handover", because it filters on
# type='pci'.
USB_HOSTDEV_XML = """<hostdev mode='subsystem' type='usb'>
  <source>
    <vendor id='0x{vendor}'/>
    <product id='0x{product}'/>
  </source>
</hostdev>
"""

USB_IDS = re.compile(r"^([0-9a-fA-F]{4}):([0-9a-fA-F]{4})$")


def _core_doctor():
    """core.doctor, imported late and by path like the rest of core."""
    if str(HERE.parent) not in sys.path:
        sys.path.insert(0, str(HERE.parent))
    from core import doctor
    return doctor


def _core_inventory():
    """core.inventory, imported late and by path like the rest of core.

    It owns the verdict -- may this device be lent, and what does the host lose.
    A second table here would be a second answer, and the one that drifted
    would be the one nobody reads until it lets something through.
    """
    if str(HERE.parent) not in sys.path:
        sys.path.insert(0, str(HERE.parent))
    from core import inventory
    return inventory


def _core_probe():
    if str(HERE.parent) not in sys.path:
        sys.path.insert(0, str(HERE.parent))
    from core import probe
    return probe


def _core_domains():
    """core.domains, imported late and by path like the rest of core.

    It owns "which domain claims which host device" for both readers -- these
    guards and core.inventory's report. A second copy here would be the table
    that drifts, and the guards are the half where drift is expensive.
    """
    if str(HERE.parent) not in sys.path:
        sys.path.insert(0, str(HERE.parent))
    from core import domains
    return domains


def domain_usb(name: str) -> list[tuple[str, str]]:
    """(vendor, product) of every USB device the domain holds right now.

    Read from the live XML rather than remembered, because that is the only
    record there is: an attach made this way is never written to the persistent
    definition, so libvirt's running copy is the single source of truth.

    Split back into a pair here rather than in core.domains, which speaks the
    "vendor:product" that core.inventory prints as `ids`; this file compares
    against probe's two separate fields.
    """
    return [tuple(ids.split(":", 1))                     # type: ignore[misc]
            for ids in sorted(_core_domains().usb_claims_of(name, timeout=None))]


def host_drivers_of(usb_name: str) -> list[str]:
    """Which host drivers hold that USB device's interfaces at this moment.

    THIS IS THE PROOF, AND IT IS READ ON THE HOST SIDE. A successful
    attach-device is a claim; the device leaving btusb behind is what shows it
    happened. The device itself stays in sysfs while a guest holds it -- only
    its interfaces lose their drivers -- so a check for the node's existence
    would report success either way.
    """
    probe = _core_probe()
    for device in probe.usb_devices():
        if device.name == usb_name:
            return device.drivers
    return []


def guest_pnp(name: str, vendor: str, product: str) -> list[dict]:
    """What the guest itself says it has for that vendor:product.

    The guest's own inventory is the other half of the proof: the host losing a
    device says it left, not that it arrived. Windows names USB devices by
    VID/PID in the instance id, which is the one identifier both sides share.
    """
    pattern = f"USB\\VID_{vendor.upper()}&PID_{product.upper()}*"
    return ps_json(name, "Get-PnpDevice | Where-Object { $_.InstanceId -like "
                   f"{_ps_quote(pattern)} " "} | "
                   "Select-Object Status,Problem,Class,FriendlyName,InstanceId | "
                   "ConvertTo-Json -Compress")


def cmd_usb(a):
    """Lend a USB device to a running guest, take it back, or say who has what.

    WHY THIS IS SEPARATE FROM `passthrough`, WHICH ALSO ADDS A hostdev. They
    differ in every part except the word: passthrough edits a shut-off domain's
    stored definition so the card is there at the next start, and the card is
    then moved by the hook at start time. This one attaches to a guest that is
    already running, writes nothing that survives it, and the handover is
    libvirt's own -- the hook never sees it. Folding them into one command
    would mean one flag deciding whether a domain must be running or must not
    be.

    NOTHING IS PERSISTED, DELIBERATELY. --live only, never --config: a lent
    device is meant to come back, and a Bluetooth radio silently claimed by a
    guest at every boot is a fault report six months later that nobody connects
    to this command. Shutting the guest down is therefore always a complete
    undo, which is also what makes the input-device rule in core.inventory
    enough on its own.

    THE OWNERSHIP MARK IS NOT CHECKED HERE, AND THAT IS THE POINT. guard()
    refuses destructive steps on domains this tool did not build; this step is
    not destructive, and the guest it exists for is the working one, which
    predates the mark and does not carry it (measured: `win11` has none). A
    guard that made the feature refuse its only real target would be protecting
    nothing.
    """
    inventory, probe = _core_inventory(), _core_probe()
    if not domain_exists(a.name):
        die(f"'{a.name}' tanımlı değil")

    devices = probe.usb_devices()
    held = domain_usb(a.name)

    if a.json and (a.attach or a.detach):
        die("--json yalnız durum tablosu içindir; --attach/--detach ile "
            "birlikte verilmez")
    if not (a.attach or a.detach):
        if a.json:
            return _usb_status_json(a.name, devices, held, inventory)
        return _usb_status(a.name, devices, held, inventory, probe)

    ids = a.attach or a.detach
    m = USB_IDS.match(ids)
    if not m:
        die(f"vendor:product bekleniyordu (ör. 8087:0032), gelen: {ids}")
    vendor, product = m.group(1).lower(), m.group(2).lower()

    state = domain_state(a.name)
    if state != "running":
        die(f"'{a.name}' şu an '{state}' -- bu komut koşan bir misafire ödünç "
            f"verir. Kapalı bir domain'e kalıcı cihaz eklemek bu aracın işi değil.")

    matching = [d for d in devices if (d.vendor, d.product) == (vendor, product)]
    attached = (vendor, product) in held

    if a.detach:
        if not attached:
            die(f"'{a.name}' {vendor}:{product} aygıtını almıyor -- geri "
                f"alınacak bir şey yok")
        return _usb_move(a.name, vendor, product, matching, attach=False)

    if attached:
        say(f"'{a.name}' {vendor}:{product} aygıtını zaten alıyor -- değişiklik yok")
        return 0
    if not matching:
        die(f"host'ta {vendor}:{product} diye bir USB aygıtı yok. "
            f"Takılı olanlar: {self_cmd('guest', '--name', a.name, 'usb')}")
    if len(matching) > 1:
        # vendor:product is what libvirt matches on, so two identical devices
        # are ambiguous to it as well; it would take one of them and never say
        # which. Refused rather than guessed, because the wrong one leaving the
        # host is exactly the surprise this command is supposed to avoid.
        die(f"host'ta aynı kimliği taşıyan {len(matching)} aygıt var "
            f"({', '.join(d.name for d in matching)}) -- libvirt hangisini "
            f"alacağını vendor:product ile ayırt edemez, devir yapılmadı")

    device = matching[0]
    # host_storage_claims() reads mountinfo, /proc/swaps and fstab -- so the
    # refusal below sees a disk the host mounted after this guest was defined,
    # which is exactly when somebody reaches for --attach without thinking.
    verdict, reasons = inventory.usb_verdict(
        device, devices, probe.input_devices(),
        inventory.host_storage_claims())
    say(f"{device.ids} — {inventory._usb_title(device)} ({device.name})")
    for reason in reasons:
        say(f"  {reason}")
    if verdict == inventory.REFUSE:
        die("devredilemez -- yukarıdaki gerekçe. (Envanterin tümü: "
            f"{self_cmd('inventory')})")
    return _usb_move(a.name, vendor, product, matching, attach=True)


# Windows PnP problem codes, only the ones this path actually produces. The
# number is what the guest reports; the words are what makes it a diagnosis
# instead of something to search for.
PNP_PROBLEM = {
    0: "çalışıyor",
    10: "başlatılamıyor (Kod 10)",
    22: "devre dışı bırakılmış (Kod 22)",
    28: "sürücü kurulu değil (Kod 28)",
    43: "aygıt sorun bildirdi (Kod 43)",
    45: "şu an bağlı değil, eski kayıt (Kod 45)",
}

# CM_PROB_PHANTOM. A row carrying it describes a device the guest REMEMBERS,
# not one it has -- the entry outlives the session that created it, so an
# earlier round's leftover is indistinguishable from this round's device as
# long as only the vendor:product is matched. Measured 2026-08-31: an attach
# that had not arrived yet still returned Code 45 rows, and the probe read
# them as this round's answer.
PNP_PHANTOM = 45

# How long the guest gets to stop changing its mind, and how often it is asked.
# Named rather than inlined because the message printed when the deadline wins
# quotes the number, and a message that quotes a literal goes stale the day the
# default moves.
USB_SETTLE_TIMEOUT = 60
USB_SETTLE_INTERVAL = 2


def settled_pnp(name: str, vendor: str, product: str,
                timeout: float = USB_SETTLE_TIMEOUT,
                interval: float = USB_SETTLE_INTERVAL
                ) -> tuple[list[dict], list[dict], bool]:
    """Poll the guest until its answer stops changing.

    Returns (live rows, phantom rows, settled). `settled` is False when the
    deadline arrived first -- the rows are still real, they are just a
    transition, and the caller has to say so rather than print them as a
    result. Split out of _usb_move so the rule can be exercised against a
    recorded sequence without a guest.
    """
    deadline = time.time() + timeout
    rows: list[dict] = []
    phantom: list[dict] = []
    previous = None
    while True:
        found = guest_pnp(name, vendor, product)
        rows = [r for r in found if r.get("Problem") != PNP_PHANTOM]
        phantom = [r for r in found if r.get("Problem") == PNP_PHANTOM]
        signature = _pnp_signature(rows)
        if rows and signature == previous:
            return rows, phantom, True
        previous = signature
        if time.time() >= deadline:
            return rows, phantom, False
        time.sleep(interval)


def _pnp_signature(rows: list[dict]) -> tuple:
    """What has to stop changing before a verdict is worth printing.

    Problem is stringified rather than compared as a number: it comes back as
    None for rows that carry no code, and a tuple sort that reaches None next
    to an int raises instead of ordering.
    """
    return tuple(sorted(
        (row.get("InstanceId") or "", row.get("Status") or "",
         str(row.get("Problem")))
        for row in rows))


def usb_node_owner(device) -> str | None:
    """Who owns /dev/bus/usb/BBB/DDD right now.

    THIS IS LIBVIRT'S HALF OF THE PROOF, AND IT IS THE RELIABLE HALF. libvirt
    chowns the usbfs node to the QEMU user when it lends a device and gives it
    back to root when it takes it away, so the ownership says whether libvirt
    did its job even in the cases where nothing else moves. Measured 2026-08-05
    on the Bluetooth radio: the node changed hands both ways while the host
    driver never let go once.
    """
    if device is None or device.busnum is None or device.devnum is None:
        return None
    node = Path(f"/dev/bus/usb/{device.busnum:03d}/{device.devnum:03d}")
    try:
        import pwd
        return pwd.getpwuid(node.stat().st_uid).pw_name
    except (OSError, KeyError):
        return None


def _usb_move(name: str, vendor: str, product: str,
              matching: list, attach: bool) -> int:
    """attach-device / detach-device, then read back both sides.

    WHAT IS AND IS NOT A CRITERION HERE. The first version of this waited for
    the host driver to disappear and called that success. It is not: measured
    on this machine's Bluetooth radio, libvirt handed the device over, the
    guest enumerated it by name, and btusb stayed bound the whole time -- two
    owners, and the guest stuck at Code 10. So the host driver is now reported
    as a diagnosis rather than tested as a verdict, and the criteria are the
    two that answer the question: libvirt's own record (the live XML and the
    node it chowns) and the guest's own opinion of the device.

    AND THE GUEST'S OPINION IS ONLY WORTH READING ONCE IT HAS STOPPED
    CHANGING. The device is reported when the same rows come back twice
    running, not when it first appears -- the first sighting is a transition,
    and reading it as a result printed a working device that was seconds away
    from Code 10. A state that never settles inside the deadline is labelled
    as such instead of being printed as a verdict, and rows carrying
    CM_PROB_PHANTOM are kept out of both the verdict and the settle test:
    they are earlier rounds' leftovers and they hold still forever.
    """
    device = matching[0] if matching else None
    usb_name = device.name if device else None
    before = host_drivers_of(usb_name) if usb_name else []

    xml = USB_HOSTDEV_XML.format(vendor=vendor, product=product)
    with tempfile.NamedTemporaryFile("w", suffix=".xml", delete=False) as fh:
        fh.write(xml)
        tmp = fh.name
    try:
        verb = "attach-device" if attach else "detach-device"
        r = virsh(verb, name, tmp, "--live", check=False)
        if r.returncode != 0:
            die(f"libvirt {verb} reddetti: {r.stderr.strip() or r.stdout.strip()}")
    finally:
        os.unlink(tmp)

    say(f"libvirt: {'takıldı' if attach else 'geri alındı'} ({vendor}:{product})")

    held = (vendor, product) in domain_usb(name)
    say(f"  domain'in canlı XML'i: {'alıyor' if held else 'almıyor'}")
    say(f"  aygıt düğümünün sahibi: {usb_node_owner(device) or '(okunamadı)'}")

    if attach and not held:
        die("cihaz eklenemedi -- domain XML'inde görünmüyor")
    if not attach and held:
        die("cihaz geri alınamadı -- domain hâlâ istiyor")

    if not attach:
        # Coming back takes a moment: the host has to re-probe the device
        # before its driver is bound again. Polled rather than slept, and a
        # driver that never returns is said out loud instead of assumed.
        deadline = time.time() + 15
        while time.time() < deadline and not host_drivers_of(usb_name):
            time.sleep(0.5)
        after = host_drivers_of(usb_name)
        say(f"  host tarafı sürücüler: {', '.join(after) or '(yok -- geri gelmedi)'}")
        return 0

    # WAITING FOR THE DEVICE TO APPEAR IS NOT WAITING FOR IT TO WORK, AND THE
    # DIFFERENCE PRINTED A FALSE OK. Measured 2026-08-31 on an NVMe enclosure:
    # about a second after the attach the guest already listed the device as
    # "OK -- çalışıyor", and seconds later that same device was Status=Error
    # with Code 10 and no disk in the guest. Windows goes on working through
    # StartDevice after the device enumerates, so the FIRST SIGHTING IS A
    # SNAPSHOT OF A TRANSITION, not a verdict -- and the round that read it
    # that way wrote the opposite of what had happened into the notes.
    #
    # The wait is therefore for the answer to STOP CHANGING: the same rows
    # twice running. That puts one poll interval plus one agent round trip
    # between first sighting and verdict, which covers the flip that was
    # measured; it does NOT prove no later flip, so a state that never settles
    # is said out loud rather than reported as a result.
    rows, phantom, settled = settled_pnp(name, vendor, product)

    after = host_drivers_of(usb_name)
    say(f"  host tarafı sürücüler: {', '.join(after) or '(yok -- misafirde)'}"
        f"{'' if after == before else f' (önce: {", ".join(before) or "(yok)"})'}")

    if not rows:
        say("  misafirde: aygıt görünmedi ya da ajan cevap vermedi "
            "-- kanıt alınamadı, iddia edilmiyor")
        if phantom:
            say(f"  ({len(phantom)} eski kayıt aynı kimlikte duruyor, hiçbiri "
                "şu an bağlı değil -- önceki turlardan kalma)")
        return 0

    started = False
    for row in rows:
        problem = row.get("Problem")
        started = started or (row.get("Status") == "OK" and problem in (0, None))
        say(f"  misafirde: {row.get('FriendlyName') or '(adsız)'} "
            f"[{row.get('Class') or '?'}] {row.get('Status')} — "
            f"{PNP_PROBLEM.get(problem, f'sorun kodu {problem}')}")
    if phantom:
        say(f"  (artı {len(phantom)} eski kayıt, şu an bağlı değil -- önceki "
            "turlardan kalma, bu turun kanıtı değil)")

    if not settled:
        # SAYING NOTHING WOULD BE THE OLD BUG WITH A LONGER TIMEOUT. The line
        # above is real, it is just not final, and the difference has to reach
        # whoever reads it.
        say(f"  UYARI: {USB_SETTLE_TIMEOUT:g} sn içinde durum oturmadı -- "
            "yukarıdaki satır bir GEÇİŞ ANIDIR, hüküm değil. Windows aygıtı "
            "başlatmayı sürdürüyor olabilir; birkaç saniye sonra "
            f"{self_cmd('guest', '--name', name, 'usb')} ile tekrar bakın.")
        return 0

    if not started and after:
        # Both sides holding the same device is the failure this command can
        # actually diagnose, and it looks like nothing at all from the host.
        say("  UYARI: aygıt misafirde ama başlamadı ve host sürücüsü de hâlâ "
            f"bağlı ({', '.join(after)}) -- iki sahip. Host sürücüsü aygıtı "
            "bırakmadıkça misafir onu başlatamaz.")
    return 0


def _usb_status_json(name: str, devices: list, held: list, inventory) -> int:
    """`usb --json`: the status table as data, for one toggle list (D7).

    THE ROWS ARE core.inventory's, NOT A SECOND DESCRIPTION. usb_items() runs
    the same usb_verdict() _usb_status() calls, and item_dict() is the shape
    `inventory --json` prints, so vfioctl-tui gets one row format for a device
    wherever it reads one.

    `ambiguous` IS THE REFUSAL --attach WOULD GIVE, SAID UP FRONT. libvirt
    matches on vendor:product, so two devices carrying the same pair cannot be
    told apart by it; cmd_usb refuses that attach, and a list that offered the
    row would offer a toggle that always fails. For the same reason `in_guest`
    is true for every device sharing a held pair: the domain's record names the
    pair, not the node.
    """
    from collections import Counter

    held_ids = {f"{v}:{p}" for v, p in held}
    count = Counter(d.ids for d in devices)
    rows = []
    for item in inventory.usb_items(devices, inventory.host_storage_claims()):
        row = inventory.item_dict(item)
        row["in_guest"] = item.ids in held_ids
        row["ambiguous"] = count[item.ids] > 1
        rows.append(row)
    return emit_json({
        "schema": 1,
        "command": "guest usb",
        "name": name,
        "state": domain_state(name),
        "devices": rows,
        # Held by the guest, gone from the host: unplugged while lent. The
        # domain keeps asking for it and the next attach of the pair collides.
        "missing_from_host": sorted(held_ids - set(count)),
    })


def _usb_status(name: str, devices: list, held: list, inventory, probe) -> int:
    """Who has what, and what may still be lent."""
    state = domain_state(name)
    print(f"Domain   : {name} ({state})")
    print(f"Ödünç    : {len(held)} aygıt misafirde")
    print()
    inputs = probe.input_devices()
    claims = inventory.host_storage_claims()
    for device in devices:
        verdict, reasons = inventory.usb_verdict(device, devices, inputs, claims)
        mark, colour = inventory.MARKS[verdict]
        where = "MİSAFİRDE" if (device.vendor, device.product) in held else "host"
        print(f"  {inventory.paint(mark, colour)} {device.ids}  {device.name:<6} "
              f"{where:<10} {inventory._usb_title(device)}")
        for reason in reasons:
            print(f"      {reason}")
    for vendor, product in held:
        if not any((d.vendor, d.product) == (vendor, product) for d in devices):
            # A guest can hold a device the host no longer sees -- it was
            # unplugged while lent. Said out loud, because the domain will keep
            # asking for it and the next attach of the same ids would collide.
            print(f"  ? {vendor}:{product}  (host'ta artık yok, misafir hâlâ istiyor)")
    print()
    print(f"Ödünç ver : {self_cmd('guest', '--name', name, 'usb')} "
          f"--attach <vendor:product>")
    print(f"Geri al   : {self_cmd('guest', '--name', name, 'usb')} "
          f"--detach <vendor:product>")
    print("Misafir kapanınca libvirt hepsini kendiliğinden host'a geri verir.")
    return 0


def _stage_crlf(src_path: Path, dst_path: Path) -> None:
    """Copy a text file onto the ISO with CRLF line endings.

    cmd.exe mis-parses LF-only batch files in ways that look like the script
    simply did nothing -- the one failure mode this whole file is built to
    avoid. The repo copies keep LF for readable diffs.
    """
    src = src_path.read_text(encoding="utf-8")
    dst_path.write_bytes(src.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))


# --------------------------------------------------------------------------- #
# which images the Windows ISO carries -- the values --image-name may take
# --------------------------------------------------------------------------- #

SEVENZIP, SEVENZIP_PACKAGE = "7z", "7zip"
WIM_MAGIC = b"MSWIM\0\0\0"
WIM_HEADER_SIZE = 208
WIM_XML_RESHDR = 72            # offset of rhXmlData in the header
WIM_RESHDR_COMPRESSED = 0x04


class IsoImagesError(Exception):
    """The ISO's image list could not be read; the message says why."""


def _read_exact(stream, n: int) -> bytes:
    data = stream.read(n)
    if len(data) != n:
        raise IsoImagesError(f"imaj dosyası beklenenden kısa ({len(data)}/{n} bayt)")
    return data


def iso_images(iso: Path) -> tuple[str, list[dict]]:
    """(path of the install image inside the ISO, its images in index order).

    WHY THE NAME AND NOT THE INDEX. Both places that pick the edition -- the
    answer file's /IMAGE/NAME and pe-install.cmd's `dism /Name:` -- select by
    NAME, and the index differs between media (DEFAULT_IMAGE_NAME's comment).
    DISPLAYNAME is localised and EDITIONID is what Windows calls itself; both
    ride along for a reader, neither is what --image-name takes.

    HOW IT IS READ WITHOUT EXTRACTING 7.6 GB. A Windows ISO keeps its content in
    UDF, which xorriso does not read, so 7z streams the member. The WIM header
    (the first 208 bytes) says where the XML metadata sits -- at the very end,
    16 KiB, stored uncompressed -- and the stream is read up to it and then
    dropped. Measured 2026-12-03 on the tr-TR 25H2 media: header in 0.03 s, the
    whole walk 8.5 s, six images, Pro at index 4 -- the same six the 2026-08-05
    reading found. An .esd is accepted on the same header; ITS XML WAS NOT
    MEASURED, and a compressed one is refused rather than guessed at.
    """
    if not shutil.which(SEVENZIP):
        raise IsoImagesError(f"'{SEVENZIP}' kurulu değil -- sudo pacman -S "
                             f"{SEVENZIP_PACKAGE}")
    listing = run([SEVENZIP, "l", "-slt", str(iso), "sources/install.*"],
                  check=False)
    members = [line.split("=", 1)[1].strip()
               for line in listing.stdout.splitlines()
               if line.startswith("Path = sources/install.")]
    members = [m for m in members if m.lower().endswith((".wim", ".esd"))]
    if not members:
        raise IsoImagesError(f"{iso} içinde sources/install.wim ya da "
                             f"install.esd yok (7z rc={listing.returncode})")
    member = members[0]

    proc = subprocess.Popen([SEVENZIP, "x", "-so", str(iso), member],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    try:
        head = _read_exact(proc.stdout, WIM_HEADER_SIZE)
        if head[:8] != WIM_MAGIC:
            raise IsoImagesError(f"{member} bir WIM/ESD başlığı taşımıyor")
        raw, offset, _ = struct.unpack_from("<QQQ", head, WIM_XML_RESHDR)
        size, flags = raw & ((1 << 56) - 1), raw >> 56
        if flags & WIM_RESHDR_COMPRESSED:
            raise IsoImagesError(f"{member}: XML meta verisi sıkıştırılmış -- "
                                 "bu okuyucu onu çözmüyor")
        remaining = offset - WIM_HEADER_SIZE
        while remaining > 0:
            chunk = proc.stdout.read(min(remaining, 1 << 20))
            if not chunk:
                raise IsoImagesError(f"{member}: XML'e varmadan akış bitti")
            remaining -= len(chunk)
        data = _read_exact(proc.stdout, size)
    finally:
        proc.kill()
        proc.wait()

    try:
        root = ElementTree.fromstring(data.decode("utf-16"))
    except (UnicodeDecodeError, ElementTree.ParseError) as e:
        raise IsoImagesError(f"{member}: XML meta verisi okunamadı ({e})")
    images = [{
        "index": int(element.get("INDEX") or 0),
        "name": element.findtext("NAME"),
        "display_name": element.findtext("DISPLAYNAME"),
        "edition_id": element.findtext("WINDOWS/EDITIONID"),
    } for element in root.findall("IMAGE")]
    return member, sorted(images, key=lambda i: i["index"])


def cmd_images(a):
    """List the images in --win-iso: the values `build --image-name` takes (D5).

    The ISO is vfioctl's input, so its reading stays here: a front end that ran
    7z or wiminfo itself would be a second answer, and the .wim/.esd split is
    one it would have to learn twice.
    """
    iso = Path(a.win_iso)
    if not iso.is_file():
        die(f"ISO yok: {iso}")
    try:
        member, images = iso_images(iso)
    except IsoImagesError as e:
        die(str(e))
    if a.json:
        return emit_json({"schema": 1, "command": "guest images",
                          "iso": str(iso), "member": member, "images": images})
    print(f"ISO   : {iso}")
    print(f"imaj  : {member} ({len(images)} imaj)")
    for image in images:
        extra = image["edition_id"] or ""
        if image["display_name"] and image["display_name"] != image["name"]:
            extra = f"{image['display_name']}; {extra}" if extra else image["display_name"]
        print(f"  {image['index']:>2}  {image['name']}"
              + (f"  ({extra})" if extra else ""))
    print()
    print(f"seçim : --image-name \"<ad>\" (varsayılan: \"{DEFAULT_IMAGE_NAME}\")")
    return 0


def check_image_name(iso: Path, name: str) -> None:
    """Refuse an --image-name the ISO does not carry, before anything is wiped.

    Without this the typo surfaces inside Windows Setup -- or in WinPE's dism,
    with --disable-defender -- after the disk has been recreated and the guest
    started. An ISO this cannot read is a warning, not a refusal: the reader is
    a convenience in front of Setup, and Setup is still the judge.

    CASE IS NOT PART OF THE REFUSAL. Whether Setup's NAME match ignores case
    was not measured, so a name that differs only in case passes with a line
    saying so rather than being refused on an unmeasured rule.
    """
    say("ISO'daki imaj adları okunuyor (--image-name denetimi, ~10 sn)")
    try:
        _, images = iso_images(iso)
    except IsoImagesError as e:
        say(f"UYARI: imaj listesi okunamadı, --image-name denetlenmedi: {e}")
        return
    names = [i["name"] for i in images if i["name"]]
    if name in names:
        return
    folded = [n for n in names if n.casefold() == name.casefold()]
    if folded:
        say(f"UYARI: --image-name \"{name}\" ISO'da yalnız büyük/küçük harf "
            f"farkıyla var (\"{folded[0]}\") -- Setup'ın bunu kabul edip "
            f"etmediği ölçülmedi.")
        return
    die(f"--image-name \"{name}\" bu ISO'da yok. Var olanlar: "
        + ", ".join(f'"{n}"' for n in names)
        + f". Liste: {self_cmd('guest', 'images', '--win-iso', str(iso))}")


def build_unattend_iso(workdir: Path, unattend_xml: str, out_iso: Path,
                       *, debloat: bool = False, disable_defender: bool = False,
                       image_name: str = ""):
    """Small ISO with autounattend.xml at the root.

    The 8.5 GB Windows ISO is never repacked: Setup scans the root of every
    attached drive, so a second CD-ROM answers it. That is what makes a failed
    round cheap -- rebuilding this takes under a second.

    With debloat, the PowerShell stripper rides along (LF; PowerShell reads
    either). With disable_defender, pe-install.cmd rides along as CRLF (cmd.exe
    mis-parses LF batch files) and its one @@IMAGENAME@@ is filled in here --
    the answer file is not the only place that has to name the edition.
    """
    staging = workdir / "iso"
    if staging.exists():
        shutil.rmtree(staging)
    (staging / "vfioctl").mkdir(parents=True)

    (staging / "autounattend.xml").write_text(unattend_xml, encoding="utf-8")

    _stage_crlf(TEMPLATES / "setupcomplete.cmd",
                staging / "vfioctl" / "setupcomplete.cmd")

    if debloat:
        (staging / "vfioctl" / "debloat.ps1").write_bytes(
            (TEMPLATES / "debloat.ps1").read_text(encoding="utf-8").encode("utf-8"))

    if disable_defender:
        pe = (TEMPLATES / "pe-install.cmd").read_text(encoding="utf-8")
        if "@@IMAGENAME@@" not in pe:
            die("pe-install.cmd @@IMAGENAME@@ yer tutucusunu taşımıyor")
        pe = pe.replace("@@IMAGENAME@@", image_name)
        (staging / "vfioctl" / "pe-install.cmd").write_bytes(
            pe.replace("\r\n", "\n").replace("\n", "\r\n").encode("utf-8"))

    out_iso.unlink(missing_ok=True)
    run([
        "xorriso", "-as", "mkisofs",
        "-J", "-joliet-long", "-rational-rock",
        "-V", "UNATTEND",
        "-o", str(out_iso), str(staging),
    ])
    say(f"yardımcı ISO: {out_iso} ({out_iso.stat().st_size // 1024} KB)")


# --------------------------------------------------------------------------- #
# the round
# --------------------------------------------------------------------------- #

def press_enter_past_the_cd_prompt(name: str, seconds: int):
    """Answer the firmware's "Press any key to boot from CD" window.

    Miss it and the firmware falls through to `No bootable option or device was
    found`, which from outside is indistinguishable from a VM that is running
    fine. It is bounded on purpose, and there are TWO reasons rather than the
    one that used to be written here. The old one: Setup reboots several times
    later on, and an ENTER arriving at one of those would start the
    installation over from the CD. The one that was paid for on 2026-09-03: an
    ENTER reaching Setup's progress screen lands on Cancel, because that is the
    only focusable control it has, and the confirmation box that opens holds
    the install -- measured at 22% for eight minutes, with the round otherwise
    healthy. So every second past the prompt is exposure, not insurance.

    THE BOUND IS MEASURED NOW INSTEAD OF ROUNDED. On this machine, sampling the
    console once a second from `virsh start` (tr-TR 25H2 media, 8 vCPU): the
    firmware splash runs to ~8.7s, the prompt is live from ~6.6s to ~9.7s (its
    countdown dots accumulate frame by frame), it has expired by ~9.8s, and a
    guest that boots instead goes graphical at ~10.8s. Everything ENTER can
    help with is therefore over by ~10s, so the default covers it with half
    again as much margin and stops well short of the screen that has a Cancel
    on it. The value that overshot was 45 -- never the default, but the number
    a recipe in the notes carried, and four seconds of insurance is not worth
    thirty-five of exposure.

    Scope: one machine, one ISO, three sampled boots. Reading it on different
    hardware means sampling it again; the failure it protects against is the
    loud one (the fall-through screen, which this file warns about), while the
    failure it moves away from is the quiet one.

    The clean alternative is repacking the ISO's boot image with the
    efisys_noprompt.bin that ships inside it -- kept in reserve, because it
    means touching the 8.5 GB ISO for a problem fifteen seconds of ENTER solves.
    """
    say(f"CD istemi için {seconds} sn ENTER gönderiliyor")
    deadline = time.time() + seconds
    while time.time() < deadline:
        virsh("send-key", name, "KEY_ENTER", check=False)
        time.sleep(1)


def agent_ping(name: str) -> bool:
    r = virsh("qemu-agent-command", name,
              '{"execute":"guest-ping"}', check=False)
    return r.returncode == 0 and '"return"' in r.stdout


def agent_cmd(name: str, payload: dict) -> dict | None:
    r = virsh("qemu-agent-command", name, json.dumps(payload), check=False)
    if r.returncode != 0:
        return None
    try:
        return json.loads(r.stdout)["return"]
    except (ValueError, KeyError):
        return None


def guest_exec(name: str, path: str, args: list[str], timeout: int = 120):
    """Run a program in the guest and wait for it.

    This is the channel everything after installation uses, so it is worth
    saying what it is: commands land as NT AUTHORITY\\SYSTEM in session 0.
    That means no bootstrap problem and no password -- and also no display
    devices, which is why anything touching the screen needs a console session
    and cannot simply be run from here -- it needs a logged-in console user.

    Returns (exitcode, stdout, stderr). Exit code None means the guest never
    reported back inside the timeout.
    """
    started = agent_cmd(name, {"execute": "guest-exec", "arguments": {
        "path": path, "arg": args, "capture-output": True}})
    if not started or "pid" not in started:
        return None, "", "guest-exec kabul edilmedi"
    pid = started["pid"]

    deadline = time.time() + timeout
    while time.time() < deadline:
        st = agent_cmd(name, {"execute": "guest-exec-status",
                              "arguments": {"pid": pid}})
        if st and st.get("exited"):
            def dec(key):
                return base64.b64decode(st.get(key, "")).decode("utf-8", "replace")
            return st.get("exitcode"), dec("out-data"), dec("err-data")
        time.sleep(1)
    return None, "", f"guest-exec {timeout} sn içinde bitmedi"


WINLOGON = r"HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Winlogon"


def set_autologon(name: str, user: str, password: str) -> bool:
    """Turn on autologon from the host, after OOBE is out of the way.

    It has to be here rather than in the answer file: 25H2's OOBE explicitly
    clears whatever autologon the unattend asked for ("fEnableAutologon = 0",
    measured 2026-08-05), and SetupComplete.cmd runs before that happens. The
    host is the first actor that gets to speak afterwards.

    AutoLogonCount is deleted rather than set, because a count is a promise that
    expires: the console session would keep coming up for a few boots and then
    quietly stop, long after anyone connects that to this step.
    """
    steps = [
        ["/v", "AutoAdminLogon", "/t", "REG_SZ", "/d", "1", "/f"],
        ["/v", "DefaultUserName", "/t", "REG_SZ", "/d", user, "/f"],
        ["/v", "DefaultPassword", "/t", "REG_SZ", "/d", password, "/f"],
    ]
    for extra in steps:
        code, _, err = guest_exec(name, "reg.exe", ["add", WINLOGON, *extra])
        if code != 0:
            say(f"autologon: reg add başarısız ({extra[1]}): {err.strip()}")
            return False
    # Absent is the desired state, so "not found" is success here.
    guest_exec(name, "reg.exe", ["delete", WINLOGON, "/v", "AutoLogonCount", "/f"])
    return True


def autologon_armed(name: str) -> bool:
    code, out, _ = guest_exec(name, "reg.exe",
                              ["query", WINLOGON, "/v", "AutoAdminLogon"])
    return code == 0 and out.strip().split()[-1:] == ["1"]


def rearm_autologon(name: str, user: str, password: str, attempts: int = 3) -> bool:
    """Write autologon again after the first logon, and check it survived.

    MEASURED 2026-08-05, and the reason this function exists at all. Setting
    autologon and rebooting does produce a console session -- exactly once. The
    first-ever logon is also when OOBE finishes its own work, and that cleanup
    deletes AutoAdminLogon and DefaultUserName on its way out (the same
    "Clearing Auto-logon values per request" seen in UnattendGC's log). What is
    left behind is the worst of both: a plaintext DefaultPassword in the
    registry and no working autologon, and the guest drops back to the lock
    screen with nothing to say why.

    Writing the same values a second time, after that cleanup has run, sticks --
    verified across a reboot. So the state is asserted and then read back rather
    than assumed, because "reg add succeeded" was true the first time too.
    """
    for _ in range(attempts):
        if not set_autologon(name, user, password):
            return False
        time.sleep(15)
        if autologon_armed(name):
            return True
    return False


def registry_value(name: str, key: str, value: str) -> str | None:
    code, out, _ = guest_exec(name, "reg.exe", ["query", key, "/v", value])
    if code != 0:
        return None
    m = re.search(rf"^\s*{re.escape(value)}\s+REG_\w+\s+(.*)$",
                  out, re.MULTILINE)
    return m.group(1).strip() if m else None


def repair_autologon(name: str) -> bool:
    """Put back the autologon OOBE's cleanup removed, without a password.

    MEASURED 2026-08-05, and it is the same cleanup rearm_autologon was written
    for -- it simply runs again, later, at the next logoff. The signature is
    unmistakable and is exactly what was found here: AutoAdminLogon and
    DefaultUserName gone, DefaultPassword still sitting in the registry in clear
    text, guest on the lock screen.

    That residue is what makes this repair possible without the caller holding
    credentials: the password is already there, and the account name survives in
    LastUsedUsername. So `setup` can put a console session back on its own
    rather than demanding the password file a second time -- which matters,
    because the session can disappear between two steps of the same run.
    """
    user = (registry_value(name, WINLOGON, "DefaultUserName")
            or registry_value(name, WINLOGON, "LastUsedUsername"))
    if not user:
        say("  autologon onarılamadı: kullanıcı adı kayıtta yok")
        return False
    if registry_value(name, WINLOGON, "DefaultPassword") is None:
        say("  autologon onarılamadı: kayıtta parola yok, --password-file gerekir")
        return False
    for extra in (["/v", "AutoAdminLogon", "/t", "REG_SZ", "/d", "1", "/f"],
                  ["/v", "DefaultUserName", "/t", "REG_SZ", "/d", user, "/f"]):
        code, _, err = guest_exec(name, "reg.exe", ["add", WINLOGON, *extra])
        if code != 0:
            say(f"  autologon onarılamadı ({extra[1]}): {err.strip()}")
            return False
    guest_exec(name, "reg.exe", ["delete", WINLOGON, "/v", "AutoLogonCount", "/f"])
    say(f"  autologon geri yazıldı ({user})")
    return True


def ensure_console_session(name: str, workdir: Path) -> bool:
    """Make sure somebody is logged in at the console, repairing it if not.

    THE SESSION IS NOT A PRECONDITION THAT HOLDS ONCE. It held at the start of
    this round and was gone ninety seconds later: installing the display driver
    logged the user off (Winlogon 7002, no reboot -- the boot time never moved),
    and OOBE's cleanup took the autologon values with it. So the check belongs
    immediately before the step that needs a session, not once at the top, and
    it has to be able to put one back.
    """
    users = console_users(name)
    if users:
        return True
    say("konsol oturumu yok -- autologon onarılıp yeniden başlatılacak")
    if not repair_autologon(name):
        return False
    if not reboot_and_wait(name, workdir, 10):
        return False
    deadline = time.time() + 300
    while time.time() < deadline:
        users = console_users(name)
        if users:
            say(f"konsol oturumu geri geldi ({', '.join(users)})")
            return True
        time.sleep(5)
    say("konsol oturumu yeniden başlatmadan sonra da açılmadı")
    return False


def console_users(name: str) -> list[str]:
    users = agent_cmd(name, {"execute": "guest-get-users"})
    return [u.get("user", "?") for u in users] if users else []


def guest_boot_time(name: str) -> str | None:
    """The guest's own idea of when it last booted, as an ISO string.

    CIM rather than `wmic`, which Microsoft has been removing.
    """
    code, out, _ = guest_exec(name, "powershell.exe", [
        "-NoProfile", "-NonInteractive", "-Command",
        "(Get-CimInstance Win32_OperatingSystem).LastBootUpTime.ToString('o')",
    ], timeout=90)
    return out.strip() if code == 0 and out.strip() else None


def reboot_and_wait(name: str, workdir: Path, timeout_min: int) -> bool:
    """Reboot, and do not believe it happened until the guest says so.

    Polling for the agent after a fixed sleep is not a reboot test: the agent
    that answers may be the one that was already running, and a shutdown that
    never started looks identical to one that finished quickly. So the boot
    time is read before and after, and only a CHANGED value counts. The first
    round of this script passed on the sleep-then-poll version and happened to
    be right, which is exactly the kind of luck that hides a broken check.
    """
    before = guest_boot_time(name)
    if before is None:
        say("yeniden başlatma: misafirin açılış zamanı okunamadı")
        return False
    say(f"yeniden başlatma öncesi açılış zamanı: {before}")

    virsh("reboot", name, capture=False)

    deadline = time.time() + timeout_min * 60
    while time.time() < deadline:
        time.sleep(10)
        if not agent_ping(name):
            continue
        after = guest_boot_time(name)
        if after and after != before:
            say(f"yeniden başladı; yeni açılış zamanı: {after}")
            return True

    say(f"yeniden başlatma {timeout_min} dk içinde doğrulanamadı")
    screenshot(name, workdir / "shots" / "reboot-dogrulanamadi.png")
    return False


# HOW MANY PIXELS MAY CHANGE WHILE THE SCREEN STILL COUNTS AS FROZEN.
# Measured 2026-08-25 on this machine, four populations, one crude metric:
# pixels differing in ANY channel.
#
#   frozen, blinking firmware cursor (SeaBIOS)   18 px   <- the floor
#   frozen, still (OVMF fall-through)             0 px
#   live and healthy (Windows lock screen)     >= 936 px <- the ceiling
#   progressing (Windows Setup)          >= 1,023,773 px
#
# Nothing measured lands between 18 and 936, so any T in that interval separates
# every pair. 256 sits near the middle in log terms and leaves room for a cursor
# cell in a graphical firmware console (~8x19 = 152 px), which was NOT measured.
#
# THE THRESHOLD DOES NOT DECIDE ANYTHING. It only stops a change this small from
# resetting the counter; the six-minute accumulation still delivers the verdict.
# That is why erring low is cheap: the warning is a printed line, never an
# intervention, while a missed hang costs the whole timeout. The number the
# earlier note carried, 11.86, was ImageMagick's AE -- which weights each
# differing pixel by the size of the difference (18 x 168/255 = 11.8588), so a
# threshold in that unit would depend on contrast rather than on area.
FROZEN_TOLERANCE_PX = 256


def _png_rgb(path: Path) -> tuple[int, int, int, bytes]:
    """PNG -> raw pixel bytes, stdlib only, for the subset `virsh screenshot`
    actually produces here (measured: bit depth 8, colour type 2, interlace 0).

    Written by hand rather than pulling in a decoder because the tool's hard
    dependencies are python and libvirt, and a freeze detector is not worth a
    third. Raises for anything outside that subset; the caller falls back to
    comparing bytes, which is what this function replaced."""
    data = path.read_bytes()
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise ValueError("not a PNG")
    idat, width, height, bpp = bytearray(), 0, 0, 0
    i = 8
    while i < len(data):
        length, kind = struct.unpack(">I4s", data[i:i + 8])
        body = data[i + 8:i + 8 + length]
        if kind == b"IHDR":
            width, height, depth, colour, _, _, interlace = struct.unpack(
                ">IIBBBBB", body)
            if depth != 8 or colour not in (2, 6) or interlace:
                raise ValueError(
                    f"unsupported PNG: depth={depth} colour={colour} "
                    f"interlace={interlace}")
            bpp = 3 if colour == 2 else 4
        elif kind == b"IDAT":
            idat += body
        elif kind == b"IEND":
            break
        i += 12 + length
    raw = zlib.decompress(bytes(idat))
    stride = width * bpp
    out = bytearray(height * stride)
    prev = bytearray(stride)
    pos = 0
    for y in range(height):
        kind = raw[pos]
        pos += 1
        line = bytearray(raw[pos:pos + stride])
        pos += stride
        if kind == 1:                                   # Sub
            for x in range(bpp, stride):
                line[x] = (line[x] + line[x - bpp]) & 0xFF
        elif kind == 2:                                 # Up
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 0xFF
        elif kind == 3:                                 # Average
            for x in range(stride):
                left = line[x - bpp] if x >= bpp else 0
                line[x] = (line[x] + ((left + prev[x]) >> 1)) & 0xFF
        elif kind == 4:                                 # Paeth
            for x in range(stride):
                left = line[x - bpp] if x >= bpp else 0
                up = prev[x]
                upleft = prev[x - bpp] if x >= bpp else 0
                guess = left + up - upleft
                dl, du, dul = (abs(guess - left), abs(guess - up),
                               abs(guess - upleft))
                near = left if (dl <= du and dl <= dul) else (
                    up if du <= dul else upleft)
                line[x] = (line[x] + near) & 0xFF
        elif kind != 0:
            raise ValueError(f"bad PNG filter {kind}")
        out[y * stride:(y + 1) * stride] = line
        prev = line
    return width, height, bpp, bytes(out)


def frame_change(before: Path, after: Path) -> int | None:
    """Pixels that differ between two screenshots, or None if they cannot be
    decoded. A change in frame SIZE counts as the whole frame: the guest
    switching resolution -- 640x480 firmware to 1280x800 Windows, measured on
    every boot of this guest -- is progress by itself."""
    try:
        w1, h1, b1, a = _png_rgb(before)
        w2, h2, b2, b = _png_rgb(after)
    except (ValueError, zlib.error, struct.error, OSError):
        return None
    if (w1, h1, b1) != (w2, h2, b2):
        return w2 * h2
    return sum(1 for i in range(0, len(a), b1) if a[i:i + b1] != b[i:i + b1])


def screenshot(name: str, path: Path) -> bool:
    """Measured 2026-08-05: libvirt hands back PNG for this QXL guest, not the
    PPM the man page's example implies. The extension follows what arrives, so
    the files open by double-click instead of needing `file` to identify them."""
    r = virsh("screenshot", name, str(path), check=False)
    return r.returncode == 0


def wait_for_agent(name: str, workdir: Path, timeout_min: int) -> bool:
    shots = workdir / "shots"
    shots.mkdir(exist_ok=True)
    say(f"ajan bekleniyor (en fazla {timeout_min} dk) -- her 2 dk'da ekran görüntüsü")

    start = time.time()
    deadline = start + timeout_min * 60
    next_shot = 0.0
    anchor: Path | None = None      # the frame the screen has not moved from
    anchor_at = 0.0
    warned_frozen = False
    fell_back = False

    while time.time() < deadline:
        if agent_ping(name):
            say(f"ajan yanıt verdi -- {int(time.time() - start) // 60} dk {int(time.time() - start) % 60} sn")
            return True

        state = domain_state(name)
        if state == "shut off":
            # Setup reboots via reset, not poweroff. A powered-off guest this
            # early means it stopped, and waiting out the timeout learns nothing.
            say("misafir kapandı -- kurulum bitmeden durdu")
            screenshot(name, shots / "kapandi.png")
            return False

        now = time.time()
        if now >= next_shot:
            stamp = time.strftime("%H%M%S")
            shot = shots / f"{stamp}.png"
            if screenshot(name, shot):
                # THE SCREENSHOTS WERE ALREADY BEING TAKEN AND NEVER LOOKED AT.
                # A stopped install and a slow one both print `running`, because
                # that is a state reading and the question is about progress.
                # Measured 2026-08-25: a round sat on the firmware's "Press any
                # key" fall-through for 18 of its 45 allotted minutes, six
                # identical frames deep, and nothing said so.
                #
                # THE COMPARISON IS AGAINST THE ANCHOR, NOT THE PREVIOUS FRAME.
                # With exact hashing the two were the same question, because
                # identity is transitive. With a tolerance it is not: a screen
                # creeping 200 px per sample would look still forever against
                # its neighbour while having moved across the frame. "Still for
                # N minutes" has to mean "not moved from where it was N minutes
                # ago", so that is the frame kept.
                moved, detail = True, ""
                if anchor is not None:
                    changed = frame_change(anchor, shot)
                    if changed is None:
                        if not fell_back:
                            fell_back = True
                            say("  (kare çözülemedi -- karşılaştırma bayt "
                                "hash'ine düştü; imleç yanıp sönen firmware'de "
                                "donma görünmeyebilir)")
                        moved = (hashlib.sha256(anchor.read_bytes()).digest()
                                 != hashlib.sha256(shot.read_bytes()).digest())
                    else:
                        moved = changed > FROZEN_TOLERANCE_PX
                        if not moved and changed:
                            detail = f", {changed} px oynadı"
                if moved:
                    anchor, anchor_at = shot, now
                still = 0.0 if moved else now - anchor_at
                frozen = (f" | ekran {int(still // 60)} dk'dır aynı{detail}"
                          if still >= 60 else "")
                say(f"  {int(now - start) // 60:>3} dk | {state} | "
                    f"ekran: {stamp}.png{frozen}")
                if not moved and not warned_frozen and still >= 360:
                    # TWO CAUSES, AND THEY WANT OPPOSITE REMEDIES -- which is
                    # why this text names both and tells the reader to look
                    # first. Naming only one cost eight minutes on 2026-09-03:
                    # the warning fired, blamed the missed CD prompt, and the
                    # reset it proposed would have restarted a half-written
                    # disk. The screen actually held Setup at 22% behind a
                    # modal, opened by one of our own ENTERs landing on the
                    # only focusable control that screen has: Cancel.
                    warned_frozen = True
                    say(f"UYARI: ekran {int(still // 60)} dakikadır değişmedi. "
                        f"ÖNCE EKRANA BAKIN ({shot}) -- iki bilinen sebep var "
                        f"ve çareleri birbirinin tersi:")
                    say(f"  (a) Setup koşuyor ama önünde bir onay kutusu var "
                        f"(\"Çıkmak istediğinizden emin misiniz?\"). Bizim "
                        f"ENTER'larımızdan biri ilerleme ekranındaki tek "
                        f"odaklanabilir denetime -- İptal'e -- basmıştır. "
                        f"Çare: send-key {name} KEY_LEFTALT KEY_H (Hayır'ın "
                        f"kısayolu; odaktan bağımsız). ESC İŞE YARAMAZ: "
                        f"Evet/Hayır kutusunda Cancel düğmesi yoktur. ENTER "
                        f"göndermeyin -- odak Evet'teyse kurulumu iptal eder.")
                    say(f"  (b) Ekranda \"No bootable option or device was "
                        f"found\" yazıyor: \"Press any key to boot from CD\" "
                        f"penceresi kaçmıştır. Çare: virsh -c qemu:///system "
                        f"reset {name} ve ~10 sn boyunca send-key {name} "
                        f"KEY_ENTER. (a) ise reset YARIM DİSKİ BAŞTAN "
                        f"BAŞLATIR -- o yüzden önce bakın.")
            else:
                say(f"  {int(now - start) // 60:>3} dk | {state}")
            next_shot = now + 120

        time.sleep(5)

    say(f"zaman aşımı ({timeout_min} dk) -- ajan gelmedi")
    screenshot(name, shots / "zamanasimi.png")
    return False


# --------------------------------------------------------------------------- #
# the guest-side setup: a chain of scripts, pushed and driven
# --------------------------------------------------------------------------- #

WINDOWS = HERE / "windows"

# WHY THE SCRIPTS LIVE ON DISK IN THE GUEST rather than being folded into the
# command. display-layout.ps1 re-launches itself into the console session
# through a scheduled task -- it needs a path to point that task at -- and its
# -Reattach escape hatch is only reachable by somebody sitting at the guest
# with no working display. -EncodedCommand breaks both.
#
# C:\Users\Public, because the console user has to be able to read it.
# C:\Windows\Temp swallowed this once: the task ran, read nothing, and reported
# success, which looks exactly like a task that did its job.
GUEST_DIR = r"C:\Users\Public\vfioctl"

# qemu-ga takes base64 in a JSON command line; 48 KB of payload is about 64 KB
# of argument, which keeps every write comfortably inside the agent's limits.
PUSH_CHUNK = 48 * 1024

# Red Hat QXL, the emulated adapter every one of these guests has. Anything the
# indirect display should render on is by definition NOT this.
QXL_HWID = "PCI\\VEN_1B36"


def guest_push(name: str, local: Path, remote: str) -> bool:
    """Copy a file into the guest over the agent, in chunks."""
    data = local.read_bytes()
    handle = agent_cmd(name, {"execute": "guest-file-open",
                              "arguments": {"path": remote, "mode": "wb"}})
    if not isinstance(handle, int):
        say(f"  {local.name}: guest-file-open reddedildi")
        return False
    ok = True
    try:
        for start in range(0, len(data), PUSH_CHUNK):
            buf = base64.b64encode(data[start:start + PUSH_CHUNK]).decode()
            if agent_cmd(name, {"execute": "guest-file-write", "arguments": {
                    "handle": handle, "buf-b64": buf}}) is None:
                say(f"  {local.name}: guest-file-write düştü ({start} baytta)")
                ok = False
                break
    finally:
        agent_cmd(name, {"execute": "guest-file-close",
                         "arguments": {"handle": handle}})
    return ok


def powershell(name: str, args: list[str], timeout: int = 120):
    return guest_exec(name, "powershell.exe", [
        "-NoProfile", "-NonInteractive", "-ExecutionPolicy", "Bypass", *args,
    ], timeout=timeout)


def ps_json(name: str, expression: str, timeout: int = 120):
    """Evaluate a PowerShell expression in the guest and parse its JSON.

    ConvertTo-Json hands back a bare object for a single result and an array for
    several, so the shape is normalised here -- code that has to remember which
    it is gets that wrong on the day a machine has one display adapter.
    """
    code, out, _ = powershell(name, ["-Command", expression], timeout)
    if code != 0 or not out.strip():
        return []
    try:
        parsed = json.loads(out)
    except ValueError:
        return []
    return parsed if isinstance(parsed, list) else [parsed]


def display_adapters(name: str) -> list[dict]:
    return ps_json(name, "Get-CimInstance Win32_VideoController | "
                         "Select-Object Name,PNPDeviceID | ConvertTo-Json -Compress")


def display_devices(name: str) -> list[dict]:
    """Every display-class PnP device the guest has, working or not.

    Win32_VideoController only lists adapters that have a display driver bound,
    so a passed-through card whose driver the guest does not have is INVISIBLE
    there -- it sits in this list instead, with a problem code. Printed before
    the round starts choosing anything, because "the card is not in the guest"
    and "the card is in the guest with no driver" need different answers and
    look identical from the adapter list.
    """
    return ps_json(name, "Get-PnpDevice -Class Display | Select-Object "
                         "Status,Problem,FriendlyName,InstanceId | "
                         "ConvertTo-Json -Compress")


def monitors(name: str) -> list[dict]:
    return ps_json(name, "Get-PnpDevice -Class Monitor -PresentOnly | "
                         "Select-Object Status,FriendlyName,InstanceId | "
                         "ConvertTo-Json -Compress")


def lg_service(name: str) -> list[dict]:
    return ps_json(name, "Get-Service | Where-Object { $_.DisplayName -like "
                         "'*Looking Glass*' } | Select-Object Name,Status | "
                         "ConvertTo-Json -Compress")


def display_modes(name: str) -> list[dict]:
    """Every adapter with the mode it is driving, or nulls when it drives none.

    The resolution is the acceptance number for the card-side round (the shared
    memory window is sized for it on the host), and an adapter that is present
    but attached to nothing answers with nulls rather than with an error --
    which is itself the reading that says the topology step did not take.
    """
    return ps_json(name, "Get-CimInstance Win32_VideoController | Select-Object "
                         "Name,CurrentHorizontalResolution,"
                         "CurrentVerticalResolution,CurrentRefreshRate | "
                         "ConvertTo-Json -Compress")


# NOT NEXT TO THE BINARY, whatever the installer's own instructions suggest:
# measured 2026-08-05, the host writes under ProgramData and rotates -- .1, .2,
# .3 -- one file per process. Under the service that is one file per capture
# attempt, so the unsuffixed name is the newest attempt and the only one worth
# reading. looking-glass.ps1 pointed at Program Files and printed "no log yet"
# for a file that existed all along, which is why this constant is here.
LG_HOST_LOG = r"C:\ProgramData\Looking Glass (host)\looking-glass-host.txt"

# What the host says on its way to capturing, or failing to: which backend it
# tried, which adapters it rejected, and whether it gave up.
LG_LOG_SIGNALS = re.compile(
    r"enumerateDevices|dxgi_init|captureStart|Trying |adapter|IVSHMEM|exited",
    re.IGNORECASE,
)
LG_CAPTURE_FAILED = re.compile(
    r"Failed to (initialize the capture device|find a supported capture "
    r"interface|locate a valid output device)",
    re.IGNORECASE,
)


def _ps_quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def _core_lg():
    """core.lookingglass, imported the way core.doctor is: late and by path.

    Both halves of the version question have one owner and it lives in core/,
    because doctor asks it too and a second copy here would be a second answer.
    """
    if str(HERE.parent) not in sys.path:
        sys.path.insert(0, str(HERE.parent))
    from core import lookingglass
    return lookingglass


def _core_hostfiles():
    """core.hostfiles, imported the same way, and for the same reason.

    It already owns how a display is measured and how big a frame of that size
    needs its shared window to be -- install sizes kvmfr with exactly these two
    functions. Asking them here rather than restating them is what keeps the
    guest's resolution and the host's window from drifting apart.
    """
    if str(HERE.parent) not in sys.path:
        sys.path.insert(0, str(HERE.parent))
    from core import hostfiles
    return hostfiles


def lg_host_log(name: str) -> list[str] | None:
    """The guest's own Looking Glass host log, or None when there is none.

    Read in one round trip and handed to the callers that want different
    sentences out of it -- which release is running (its first lines) and
    whether capture started (its last). Asking the guest twice for the same
    file would let the two answers come from two different processes, since
    the host rotates the file per capture attempt.
    """
    code, out, _ = powershell(name, ["-Command",
        f"$p={_ps_quote(LG_HOST_LOG)}; if (Test-Path -LiteralPath $p) "
        f"{{ Get-Content -LiteralPath $p }} else {{ 'NOLOG' }}"], timeout=120)
    if code != 0 or out.strip() in ("", "NOLOG"):
        return None
    return out.splitlines()


def lg_capture_device(name: str, gpu: str,
                      log: list[str] | None = None) -> tuple[list[str], bool | None]:
    """Is Looking Glass really capturing, and on the adapter VDD renders on?

    THIS IS THE EVIDENCE HALF OF THE CARD-SIDE ROUND, and the measurement that
    showed the earlier ones were not enough: a service reading `Running` is a
    service that keeps RESTARTING a host process which exits immediately, and
    from outside the two are identical. Measured on the cardless rehearsal --
    "Not using unsupported adapter: Microsoft Basic Render Driver" three times,
    then "Failed to find a supported capture interface", then "Host application
    exited", with the service still Running and every other check green.

    The other half of the question is which adapter it settled on: everything
    can be true while the captured desktop lives on the emulated adapter, and
    that reaches the operator as "the client connects and no frames arrive".

    Returns (lines worth printing, verdict): False when the log says capture
    failed, True when it names the adapter we chose and does not, None when the
    log cannot be read or says neither -- unknown is reported as unknown rather
    than counted as a pass.
    """
    if log is None:
        log = lg_host_log(name)
    if log is None:
        return [], None

    lines = [line.strip() for line in log if LG_LOG_SIGNALS.search(line)]
    if any(LG_CAPTURE_FAILED.search(line) for line in log):
        return lines, False
    if any(gpu.lower() in line.lower() for line in log):
        return lines, True
    return lines, None


def choose_gpu(name: str, expect_card: bool = False) -> str | None:
    """Which adapter the indirect display should render on -- asked, not assumed.

    THE DEFAULT USED TO BE THIS MACHINE'S CARD, spelled out in vdd.ps1's
    parameters, which is the machine-specific value K9 forbids and one that
    cannot be derived from sysfs: it is Windows' friendly name for the card, and
    only Windows knows it. So the guest is asked.

    The failure this prevents is measured and quiet: vdd.ps1 that cannot match
    the name it was given falls back to `default`, `default` lets Windows pick,
    Windows picks QXL, and the symptom is "Looking Glass connects and no frames
    ever arrive" -- three layers away from the cause.

    It discovers rather than verifies (core/probe.py's rule, guest side): it
    does not look for the card it expects, it looks at what is there. With no
    passthrough adapter present -- the cardless rehearsal -- it says so and uses
    the one adapter that exists. With more than one candidate it refuses to
    guess, because guessing wrong is the silent failure above.

    expect_card TURNS THE REHEARSAL BRANCH INTO A REFUSAL, and it is set when
    the domain claims a PCI function. "The card was handed over and the guest
    shows no card" is a contradiction, not a rehearsal: the usual cause is that
    the guest has no driver for it, which leaves the device out of the adapter
    list entirely (see display_devices). Falling back to the one remaining
    adapter there would render the indirect display on the emulated one and
    pass every later check -- the exact silent failure this function exists for.
    """
    adapters = display_adapters(name)
    if not adapters:
        say("  ekran bağdaştırıcıları okunamadı")
        return None
    for a in adapters:
        say(f"  bağdaştırıcı: {a.get('Name')}  [{a.get('PNPDeviceID')}]")

    # VDD's own adapter is discounted first, and that is what makes a second run
    # behave like the first: after step 1 the guest has one more display adapter
    # than it started with, and counting it would leave the round unable to
    # answer a question it answered ten minutes earlier.
    real = [a for a in adapters
            if not (a.get("PNPDeviceID") or "").upper().startswith("ROOT\\")]
    candidates = [a for a in real
                  if QXL_HWID not in (a.get("PNPDeviceID") or "").upper()]
    if len(candidates) == 1:
        chosen = candidates[0].get("Name")
        # A UNIQUE DEVICE IS NOT A UNIQUE NAME, and the name is all VDD gets.
        # Measured: before its driver is installed the card calls itself
        # "Microsoft Basic Display Adapter" -- the same string the emulated
        # adapter carries -- so the settings file would match both and the
        # indirect display could render on either. Refusing here is the whole
        # point of the function; passing the name on would be the silent
        # failure it exists to prevent.
        twins = [a for a in adapters
                 if a is not candidates[0] and a.get("Name") == chosen]
        if twins:
            say(f"  seçilen bağdaştırıcının adı ('{chosen}') benzersiz değil -- "
                f"{len(twins)} bağdaştırıcı daha aynı adı taşıyor")
            say("  VDD adla eşleştirir; bu ad yanlış olana da uyar. Kartın "
                "sürücüsü kurulu mu?")
            return None
        return chosen
    if not candidates:
        if expect_card:
            say("  domain kartı alıyor ama misafirde kart görünmüyor -- bu bir "
                "prova değil, çelişki")
            say("  muhtemel sebep: misafirde kartın sürücüsü yok, cihaz "
                "bağdaştırıcı listesine hiç girmiyor (yukarıdaki PnP dökümü)")
            return None
        if len(real) == 1:
            say("  devredilmiş kart yok -- kartsız prova, tek bağdaştırıcı seçiliyor")
            return real[0].get("Name")
        say("  devredilmiş kart yok ve birden çok bağdaştırıcı var")
        return None
    say(f"  {len(candidates)} aday var -- tahmin edilmez, --gpu-name ile ver")
    return None


def vdd_mode() -> tuple[int, int] | None:
    """The resolution the guest's virtual display gets -- measured, not written down.

    IT USED TO BE A CONSTANT in vdd.ps1's parameters while the two other places
    that depend on the same number were already measured: install sizes the
    kvmfr window from the largest connected display, and the domain's ivshmem
    size is read back off the host's modprobe.d. A machine-specific value spelled
    out in the repo is what K9 keeps out, and this was the only one of the three
    that could go stale on its own -- silently, because a guest at the wrong
    resolution still boots.

    THE INSTALLED WINDOW BINDS, NOT THE PANEL. The client draws the guest into a
    window on this machine, so a guest bigger than the largest local display buys
    nothing; but a guest whose frame does not fit the kvmfr window that is
    installed *today* is worse than nothing -- the client attaches and no picture
    ever arrives, which is indistinguishable from a handover that did not work.
    That window can be smaller than what install would size now: kvmfr takes its
    size at boot, so a display plugged in afterwards moves largest_mode() and
    not the window. So the mode is the biggest connected one that still fits.

    None means "say nothing, let the script's own defaults stand": on a host with
    nothing connected there is no display to measure, and failing there would
    break a setup run that has no reason to fail.
    """
    hostfiles = _core_hostfiles()
    modes = hostfiles.connected_modes()
    if not modes:
        say("  bağlı ekran yok -- VDD çözünürlüğü betiğin varsayılanında kalıyor")
        return None

    window = kvmfr_size_bytes()
    if window is None:
        largest = max(modes, key=lambda mode: mode[0] * mode[1])
        say(f"  {KVMFR_MODPROBE} okunamadı -- {largest[0]}x{largest[1]} veriliyor, "
            "pencereye sığdığı doğrulanmadan")
        return largest

    window_mb = window // (1024 * 1024)
    fits = [mode for mode in modes
            if hostfiles.required_mb(*mode) <= window_mb]
    if not fits:
        smallest = min(modes, key=lambda mode: mode[0] * mode[1])
        say(f"  bağlı ekranların en küçüğü bile ({smallest[0]}x{smallest[1]}) "
            f"{hostfiles.required_mb(*smallest)} MB pencere istiyor, kurulu "
            f"pencere {window_mb} MB")
        say("  VDD çözünürlüğü betiğin varsayılanında kalıyor -- pencereyi "
            f"büyütmek: {self_cmd('install')}, sonra reboot (kvmfr boot'ta "
            "yükleniyor)")
        return None

    chosen = max(fits, key=lambda mode: mode[0] * mode[1])
    say(f"  VDD çözünürlüğü: {chosen[0]}x{chosen[1]} "
        f"({hostfiles.required_mb(*chosen)} MB, kurulu pencere {window_mb} MB)")
    return chosen


def vdd_monitor(name: str) -> dict | None:
    """The monitor the Virtual Display Driver creates, if it has appeared.

    This is the evidence half of the step. `msiexec exit=0` and a driver that
    installed without error are both claims; a monitor device in the guest's own
    inventory is what the next script actually depends on. Matched loosely on
    purpose -- the friendly name is upstream's to change -- and the whole
    inventory is printed when nothing matches, so a renamed device shows up as a
    name to read rather than as "no display".
    """
    found = monitors(name)
    for m in found:
        friendly = (m.get("FriendlyName") or "")
        if "VDD" in friendly.upper() or "VIRTUAL DISPLAY" in friendly.upper():
            return m
    for m in found:
        say(f"  monitör: {m.get('Status')} {m.get('FriendlyName')}")
    return None


def run_guest_script(name: str, script: Path, args: list[str],
                     timeout: int) -> bool:
    """Push one script and run it, reporting what it said either way."""
    remote = f"{GUEST_DIR}\\{script.name}"
    say(f"{script.name} -> {remote}")
    if not guest_push(name, script, remote):
        return False

    code, out, err = powershell(name, ["-File", remote, *args], timeout)
    for line in (out or "").splitlines():
        print(f"    | {line}")
    if err.strip():
        for line in err.strip().splitlines():
            print(f"    ! {line}")
    if code is None:
        say(f"{script.name}: {timeout} sn içinde bitmedi")
        return False
    if code != 0:
        say(f"{script.name}: çıkış kodu {code}")
        return False
    return True


def confirm_plain_vt(a, name: str, claims: set[str]) -> bool:
    """Refuse to take the desktop's card away from inside the desktop, unasked.

    Same guard as `vfioctl selftest`, and the same reason: if the handover goes
    wrong the graphics session is what dies, and a terminal inside it dies with
    it -- taking the output of the round that would have explained why. It only
    asks when the domain actually claims a PCI function, because the cardless
    rehearsal is meant to be run from the desktop as often as debugging needs.

    A MISSING TTY IS A REFUSAL, NOT A YES. Both the "no terminal" and the
    "cannot read the terminal's name" paths used to return True, so a caller
    with no pty -- a script, a job runner, an agent -- got the card handed over
    with nobody asked, and the line that looked like a guard was the line that
    waved it through. --yes is how consent is given; the absence of somebody to
    ask is not consent.
    """
    if getattr(a, "yes", False):
        return True

    # This invocation plus --yes, not a rebuilt one: a hint that named the
    # subcommand from constants would drop --gpu-name, --timeout and every
    # other flag the caller actually typed, and re-running it would do a
    # different thing than the one just refused.
    deliberate = self_cmd(*redacted_argv(), "--yes")
    if not sys.stdin.isatty():
        say(f"'{name}' kartı istiyor ({' '.join(sorted(claims))}) ama bu "
            "çağrının tty'si yok, yani düz VT sorusu sorulamıyor.")
        say(f"Bilerek isteniyorsa: {deliberate}")
        return False
    try:
        tty = os.ttyname(sys.stdin.fileno())
    except OSError as exc:
        say(f"Bu kabuğun tty adı okunamadı ({exc.strerror}), düz VT olup "
            "olmadığı ölçülemiyor.")
        say(f"Bilerek isteniyorsa: {deliberate}")
        return False
    if not tty.startswith("/dev/pts/") or os.environ.get("SSH_CONNECTION"):
        return True
    print(f"'{name}' kartı istiyor ({' '.join(sorted(claims))}) ve bu kabuk "
          "grafik oturumunun içindeki bir terminale benziyor.")
    print("Devir sırasında oturum ölürse bu kabuk da onunla ölür; düz bir VT "
          "(Ctrl+Alt+F3) doğru yerdir.")
    return input("Yine de devam? [e/H] ").strip().lower() in ("e", "y")


def start_for_setup(a, name: str, workdir: Path) -> bool:
    """Bring the guest up for a round, and report what the card did.

    The driver each claimed function ends up on is read from sysfs before and
    after: with managed='no' a domain whose card is still held by the host
    driver does not start at all, so `running` plus `vfio-pci` is the handover's
    receipt. Nothing here moves the card -- the hook does, at domain start.
    """
    state = domain_state(name)
    if state == "running":
        say(f"'{name}' zaten çalışıyor")
        return True
    if state != "shut off":
        say(f"'{name}' '{state}' -- başlatılamaz")
        return False

    claims = pci_claims(name)
    # WHICH CLAIMS ACTUALLY PUT THE SESSION AT RISK, and until mode 2 the
    # question did not need asking: every PCI function a domain took was the
    # card or its audio half, so "any claim" and "the card" were the same set.
    # A handed-over NVMe controller cannot kill a compositor -- nothing unloads,
    # nothing rebinds a DRM node -- so asking the plain-VT question about one
    # would be a warning that is simply untrue, and in a session with no tty it
    # would refuse a round for a reason that does not exist.
    risky = {c for c in claims if not _is_nvme(c)}
    if risky and not confirm_plain_vt(a, name, risky):
        return False
    guard_exclusive_devices(name)
    guard_nvme_identity(name)
    for addr in sorted(claims):
        say(f"başlamadan önce {addr} -> {host_driver_of(addr)}")

    virsh("start", name, capture=False)
    for addr in sorted(claims):
        driver = host_driver_of(addr)
        say(f"başladıktan sonra {addr} -> {driver}"
            + ("" if driver == "vfio-pci" else "   <-- beklenen vfio-pci"))
    return wait_for_agent(name, workdir, a.timeout)


def guest_setup(a, name: str) -> int:
    """Drive the guest-side scripts in order, stopping at the first failure.

    THE ORDER IS A DEPENDENCY, NOT A PREFERENCE. display-layout has nothing to
    isolate until VDD's screen exists, and Looking Glass captures whatever the
    desktop is at the time. So the round does not walk the list -- it checks
    that each step produced the thing the next one needs, and the check is the
    guest's own inventory rather than the installer's exit code.

    The one retry is deliberate and bounded: an indirect display driver that has
    installed cleanly sometimes needs the boot to enumerate, so a missing
    monitor is worth exactly one reboot before it counts as a failure.

    AND THE CONSOLE SESSION IS CHECKED TWICE, not once. Installing the display
    driver logs the console user off -- measured, and it takes the autologon
    values with it -- so a session that was there when the round started can be
    gone by the time the step that needs it runs.
    """
    log_path = setup_log()
    sys.stdout = Tee(log_path)  # type: ignore[assignment]
    workdir = IMAGES / f"{name}-unattend"
    workdir.mkdir(parents=True, exist_ok=True)

    print()
    say(f"===== setup {name}   günlük: {log_path}")
    if getattr(a, "start", False) and not start_for_setup(a, name, workdir):
        say("TUR DÜŞTÜ -- misafir sürülebilir hâle gelmedi.")
        return 1

    if not agent_ping(name):
        die(f"'{name}' ajanı yanıt vermiyor -- önce build (ya da setup --start)")

    if not ensure_console_session(name, workdir):
        die("misafirde konsol oturumu açılamadı -- display-layout ekrana "
            f"ulaşamaz. Elle: {self_cmd('guest', '--name', name, 'autologon')}")

    # mkdir exits 1 on a directory that already exists, which is the state we
    # want; only silence from the agent is a failure worth stopping for.
    code, _, _ = guest_exec(name, "cmd.exe", ["/c", "mkdir", GUEST_DIR])
    if code is None:
        die(f"{GUEST_DIR} oluşturulamadı -- ajan cevap vermedi")

    # With a card in the domain the guest's own view of it is worth printing
    # before anything is chosen: a device sitting there with a problem code is a
    # different story from one that never arrived, and neither shows up in the
    # adapter list the choice is made from.
    claims = pci_claims(name)
    if claims:
        say(f"domain'in aldığı PCI işlevleri: {' '.join(sorted(claims))}")
        for device in display_devices(name):
            say(f"  PnP: {device.get('Status')} problem={device.get('Problem')} "
                f"{device.get('FriendlyName')} [{device.get('InstanceId')}]")

        # 0. the card's own driver, and only when there is a card. A handed-over
        # GPU running on Windows' inbox display driver is not a usable adapter
        # (problem=10, measured), and it does not even carry a distinguishable
        # name yet -- so this has to come before the adapter is chosen, not
        # after. There is nothing to install on the cardless rehearsal.
        if not run_guest_script(name, WINDOWS / "nvidia.ps1", [], timeout=2400):
            say("ADIM DÜŞTÜ -- kartın sürücüsü kurulamadı.")
            return 1
        # CM_PROB_PHANTOM describes a device the guest REMEMBERS, not one it
        # has, so it belongs outside the verdict -- the rule settled_pnp()
        # already follows for USB. These rows became reachable the day this
        # guest also started booting on bare metal: the host's iGPU and the
        # card's bare-metal PCI location each leave a node behind, and neither
        # is this round's device. Measured 2026-09-16 on win11-nvme -- two
        # Code 45 rows failed the step while the live card read problem=0 and
        # nvidia.ps1 reported it running.
        seen = [d for d in display_devices(name)
                if (d.get("InstanceId") or "").upper().startswith("PCI\\")
                and QXL_HWID not in (d.get("InstanceId") or "").upper()
                and d.get("Problem") not in (0, None)]
        stuck = [d for d in seen if d.get("Problem") != PNP_PHANTOM]
        for device in seen:
            say(f"  PnP: {device.get('Status')} problem={device.get('Problem')} "
                f"{device.get('FriendlyName')} [{device.get('InstanceId')}]")
        if seen and not stuck:
            say(f"  ({len(seen)} satırın hepsi Kod {PNP_PHANTOM} -- eski kayıt, "
                "hüküm dışı)")
        if stuck:
            say("ADIM DÜŞTÜ -- devredilen ekran cihazı sürücüden sonra da "
                "çalışmıyor.")
            return 1

    gpu = a.gpu_name or choose_gpu(name, expect_card=bool(claims))
    if not gpu:
        die("VDD'nin render edeceği bağdaştırıcı belirlenemedi -- --gpu-name ver")
    say(f"VDD bağdaştırıcısı: {gpu}")

    # 1. VDD
    vdd_args = ["-GpuName", gpu]
    wanted = vdd_mode()
    if wanted:
        vdd_args += ["-Width", str(wanted[0]), "-Height", str(wanted[1])]
    if not run_guest_script(name, WINDOWS / "vdd.ps1", vdd_args, timeout=900):
        return 1
    monitor = vdd_monitor(name)
    if monitor is None:
        say("VDD ekranı görünmüyor -- bir kez yeniden başlatılıp tekrar bakılacak")
        if not reboot_and_wait(name, workdir, 10):
            say("ADIM DÜŞTÜ -- yeniden başlatma doğrulanamadı.")
            return 1
        monitor = vdd_monitor(name)
    if monitor is None:
        say("ADIM DÜŞTÜ -- VDD ekranı yeniden başlatmadan sonra da yok.")
        return 1
    say(f"VDD ekranı: {monitor.get('Status')} {monitor.get('FriendlyName')}")

    # 2. Looking Glass host -- THE RELEASE IS SETTLED BEFORE THE INSTALLER RUNS.
    # The two halves must be the same release or the client refuses the shared
    # memory segment, and that refusal reaches the operator as "no picture",
    # which is exactly what a handover that did not work looks like. Installing
    # a host the client will refuse costs a download and buys a green line that
    # is wrong. An unreadable version is reported, not treated as a mismatch:
    # on a machine whose client did not come from a package there is nothing to
    # compare, and refusing there would make the tool unusable off Arch.
    lg = _core_lg()
    client, pin = lg.client_release(), lg.read_pin()
    if pin.release and not pin.coherent:
        say(f"ADIM DÜŞTÜ -- {lg.PS1.name} pin'i kendi içinde tutarsız: "
            f"$Version = {pin.release}, $Url = {pin.url or '(yok)'}. "
            "Kurulacak sürüm ile söylenen sürüm ayrı.")
        return 1
    if lg.compare(client.release, pin.release) is False:
        say(f"ADIM DÜŞTÜ -- Looking Glass sürümleri ayrı: bu makinedeki istemci "
            f"{client.release}, kurulacak misafir tarafı {pin.release}.")
        say("  İki yarı aynı release olmak zorunda; ayrıysa istemci paylaşımlı "
            "belleği reddeder ve arıza 'görüntü hiç gelmiyor' diye görünür.")
        for line in lg.remedy(client.release, None).splitlines():
            say(f"  {line}")
        return 1
    if client.release and pin.release:
        say(f"LG sürümü: istemci {client.release} = kurulacak misafir tarafı "
            f"{pin.release}")
    else:
        say(f"LG sürümü: eşleşme doğrulanmadı -- istemci: {client.detail}; "
            f"pin: {pin.detail}")

    if not run_guest_script(name, WINDOWS / "looking-glass.ps1", [], timeout=600):
        return 1
    services = lg_service(name)
    running = [s for s in services if str(s.get("Status")) in ("4", "Running")]
    if not running:
        say(f"ADIM DÜŞTÜ -- LG host servisi çalışmıyor ({services or 'servis yok'}).")
        return 1
    say(f"LG host servisi: {running[0].get('Name')} çalışıyor")

    # 3. one display -- and the session is re-checked here rather than trusted
    # from the top of the round, because installing the driver above is what
    # took the last one away.
    if not ensure_console_session(name, workdir):
        say("ADIM DÜŞTÜ -- ekran topolojisi için konsol oturumu yok.")
        return 1
    if not run_guest_script(name, WINDOWS / "display-layout.ps1", [], timeout=600):
        say("ADIM DÜŞTÜ -- ekran topolojisi kurulamadı.")
        say(f"  geri alma: misafirde {GUEST_DIR}\\display-layout.ps1 -Reattach")
        return 1

    # 4. what the round produced, read back once more. The three steps above each
    # proved their own half; these two lines are the sentence the whole round was
    # for -- at what resolution, and on which card.
    print()
    say("Sonuç ölçümü")
    driving = display_modes(name)
    for mode in driving:
        width = mode.get("CurrentHorizontalResolution")
        pixels = (f"{width}x{mode.get('CurrentVerticalResolution')} @ "
                  f"{mode.get('CurrentRefreshRate')} Hz" if width
                  else "mod yok (hiçbir ekranı sürmüyor)")
        say(f"  {mode.get('Name')}: {pixels}")

    # THE CARD'S PROBLEM CODE, and the passing side of it. Until now only the
    # failing side reached the log: the pre-driver reading prints problem=10,
    # and the post-driver check prints a line ONLY for devices still stuck --
    # so a round that worked left a log whose last word about the card was
    # CM_PROB_FAILED_START. The number was enforced (nvidia.ps1 throws when it
    # is not 0 after the install), just never shown, and a reader cannot tell
    # an enforced silence from an unasked question. This is the receipt the
    # whole round is for, so it gets printed on the side that passes too.
    if claims:
        for device in display_devices(name):
            instance = (device.get("InstanceId") or "").upper()
            if not instance.startswith("PCI\\") or QXL_HWID in instance:
                continue
            say(f"  {device.get('FriendlyName')}: sorun kodu "
                f"{device.get('Problem')} ({device.get('Status')})")

    # THE NUMBER WAS ALREADY READ HERE AND CALLED THE ACCEPTANCE NUMBER (see
    # display_modes) -- it simply was not compared to the one that was asked for.
    # Printing it makes a reader responsible for noticing; comparing it makes the
    # tool responsible, and this is the number the host sized its shared window
    # for. A guest driving MORE pixels than the window holds is the failure this
    # whole path exists to prevent, and it reaches the operator as "no picture".
    #
    # WHY A MISMATCH IS POSSIBLE AT ALL, and what is not known about it: vdd.ps1
    # writes vdd_settings.xml and then installs the driver, so a first run cannot
    # disagree with itself. A LATER run with a different mode -- a second machine,
    # a panel swap -- rewrites the file against a driver that is already there,
    # and whether VDD picks that up without a restart HAS NOT BEEN MEASURED. It
    # has never had to: on this machine the measured mode equals the one the
    # guest already runs (verified against the live guest, 2560x1440). So the
    # check exists to make that day loud rather than to predict it.
    if wanted and not any(
            (mode.get("CurrentHorizontalResolution"),
             mode.get("CurrentVerticalResolution")) == wanted
            for mode in driving):
        say(f"ADIM DÜŞTÜ -- istenen {wanted[0]}x{wanted[1]} hiçbir "
            "bağdaştırıcıda yürürlükte değil (yukarıdaki ölçüm).")
        say("  Bu sayı kvmfr penceresinin boyutlandırıldığı sayı; misafir daha "
            "büyük bir modu sürüyorsa kare pencereye sığmaz ve istemci bağlanıp "
            "hiç kare almaz.")
        say("  Muhtemel sebep ÖLÇÜLMEDİ: VDD ayar dosyasını sürücü kurulumunda "
            "okuyor olabilir, yani değişen bir mod yeniden başlatma isteyebilir. "
            f"Denenecek: virsh -c {URI} reboot {name}, sonra setup tekrar.")
        return 1

    log = lg_host_log(name)
    lines, captures = lg_capture_device(name, gpu, log=log)
    for line in lines[-10:]:
        print(f"    | {line}")

    # What the guest ended up RUNNING, which is not what the pin said it would
    # install until the installer has actually run: an install that silently
    # fell back to an older host would otherwise pass every line above.
    installed = lg.release_from_log(log or [])
    if installed and lg.compare(installed, client.release) is False:
        say(f"  LG sürümü: misafirde {installed}, istemci {client.release} -- "
            "EŞLEŞMİYOR, istemci paylaşımlı belleği reddedecek")
    elif installed:
        say(f"  LG sürümü: misafirde {installed}"
            + (f" = istemci {client.release}" if client.release else
               " (istemci tarafı okunamadı)"))
    if captures is None:
        say("  LG yakalama: BİLİNMİYOR -- günlük okunamadı ya da hangi "
            "bağdaştırıcıyı seçtiğini yazmıyor")
    elif captures:
        say(f"  LG yakalama: '{gpu}' -- VDD'ye verilen bağdaştırıcı")
    elif not claims:
        # Measured, and it is the hardware's answer rather than a defect: with
        # no real GPU in the guest neither D12 nor DXGI finds a supported
        # adapter, so the host exits and the service restarts it forever. The
        # rehearsal is about the scripts running in order; making its
        # normal outcome a red line would teach the reader to skip the line.
        say("  LG yakalama: YOK -- kartsız provada beklenen. Gerçek bir "
            "bağdaştırıcı olmadan D12 de DXGI de yakalayamıyor; servis "
            "'Running' görünse de host süreci her seferinde çıkıyor.")
    else:
        say("ADIM DÜŞTÜ -- LG host yakalamayı başlatamadı (günlük yukarıda). "
            "Servisin 'Running' olması yalnızca onu yeniden başlattığını "
            "söyler; istemci bağlanır ve hiç kare gelmez.")
        return 1

    say("KURULUM GEÇTİ -- VDD ekranı var, LG host çalışıyor, misafir tek ekranda.")
    claims = pci_claims(name)
    if claims:
        returned = ("kart" if any(not _is_nvme(c) for c in claims)
                    else "denetleyici")
        say(f"  kapatmak: virsh -c {URI} shutdown {name}  "
            f"({returned} o zaman geri döner)")
    return 0


# --------------------------------------------------------------------------- #
# subcommands
# --------------------------------------------------------------------------- #

def guard_one_disk(name: str, address: str, *, wipes: bool = True) -> None:
    """Read the defined domain back: a mode-2 guest must see exactly one disk.

    THE ANSWER FILE WIPES DiskID 0 AND INSTALLS TO IT. In mode 1 that single
    disk is a qcow2 this command created seconds earlier, so being wrong costs
    a file the round owns. In mode 2 it is somebody's hardware, so the claim is
    read back from libvirt rather than inferred from the arguments: a stray
    <disk> or a second NVMe controller turns DiskID 0 into a coin toss with a
    real drive on each side.

    WHICH DISK DiskID 0 ACTUALLY IS was measured on 2026-08-19, on a probe
    domain shaped like this one but with no answer file in it: Setup's `list
    disk` showed one line, Disk 0, and `detail disk` named the handed-over
    controller. So the check's guarantee -- that the question has exactly one
    possible answer -- was confirmed against a running Setup rather than
    inferred; what it still does not cover is an install completing on it.

    AN ADOPTING ROUND READS IT BACK FOR A DIFFERENT CONSEQUENCE. There is no
    answer file in that round, so there is no DiskID to get wrong; what a
    second disk breaks there is the record. The <metadata> note names one
    controller role="system", `nvme --detach` refuses on the strength of it,
    and every start checks that address still carries that serial -- a domain
    holding a disk nobody recorded makes all three sentences narrower than they
    read, and the narrowing is invisible from the record's side.
    """
    images, controllers = guest_disks(name)
    if images or controllers != [address]:
        cost = ("Cevap dosyası DiskID 0'ı baştan bölümlüyor, o yüzden tur "
                "başlatılmıyor." if wipes else
                "Kimlik kaydı tek denetleyiciyi sistem diski diye "
                "adlandırıyor; kayıtsız ikinci bir disk o kaydı eksik "
                "bırakır.")
        die(f"'{name}' kip 2 için beklendiği gibi tanımlanmadı -- misafirin "
            f"göreceği diskler: imaj {images or '(yok)'}, denetleyici "
            f"{controllers or '(yok)'}; beklenen yalnız {address}. {cost} "
            f"Domain tanımlı kaldı: "
            f"{self_cmd('guest', '--name', name, 'clean')}")


def guard_no_install_media(name: str) -> None:
    """Read the defined domain back: an adopting round arms no Setup.

    THIS IS THE BARRIER THAT READS RATHER THAN DECIDES. Everything else keeping
    --adopt away from the drive is a decision taken earlier in the same
    function -- no answer file rendered, no helper ISO built, the media
    placeholder filled with nothing -- and a decision is exactly what a later
    edit inverts without noticing. The criterion this flag was designed against
    is that the wipe be unreachable and not merely skipped, so the definition
    is asked what it actually carries, the way guard_one_disk asks about disks.

    ANY MEDIUM IS REFUSED, not only the answer file. A Windows disc on its own
    boots a Setup for a person to drive, which is not destructive by itself --
    but it is also not something this round attached, so its presence means the
    define did not produce what was asked for. The answer file is what that
    state costs on the day the guess about which medium it is turns out wrong.
    """
    xml = virsh("dumpxml", name).stdout
    media = cdrom_media(xml)
    if not media:
        return
    answers = answer_file_isos(xml)
    armed = (f" Bunlardan {', '.join(answers)} CEVAP DOSYASI taşıyor: Setup "
             f"koşarsa DiskID 0'ı WillWipeDisk ile siler." if answers else "")
    die(f"'{name}' sahiplenme turundan CD-ROM ortamıyla çıktı: "
        f"{', '.join(path for _, path, _, _ in media)}.{armed} Bu tur hiçbir "
        f"ortam takmaz, yani tanım istenen tanım değil ve misafir "
        f"başlatılmıyor. Domain tanımlı kaldı, diske yazılmadı; kaldırmak: "
        f"{self_cmd('guest', '--name', name, 'clean')}")


def system_nvme_target(a, address: str, *, wipes: bool):
    """K14's gate, the identity that gets recorded, and the one human check.

    `wipes` IS WHAT SEPARATES THE TWO ROUNDS THAT REACH THIS DRIVE, and only
    the parts that guard the wipe hang off it. What both rounds ask is the same
    and asked unconditionally: K14's flagless refusal, because handing the host
    its own mounted disk is wrong either way round, and a readable serial,
    because the identity record is what protects the drive afterwards in both.

    THE CONFIRMATION IS NOT CEREMONY, AND THE GATE ABOVE IT IS EXACTLY WHY IT
    IS STILL NEEDED. core.inventory refuses a controller the host is standing
    on -- mounted, in fstab, swap -- and that is the whole of what it can
    honestly answer, because it never reads disk content: no blkid, no wipefs,
    no filesystem type anywhere in that module. A drive that is full of
    somebody's data and merely not mounted collects the same `✓`, with the same
    empty list of reasons. So the last thing standing between an unattended
    install and that data is a person reading back the model and serial of the
    drive about to be partitioned.

    A MISSING TTY IS A REFUSAL, NOT A YES -- the same rule confirm_plain_vt was
    fixed to follow. --yes is how consent is given; nobody being there to ask
    is not consent.

    THE SERIAL IS REQUIRED, not merely nice to have. Mode 2's whole protection
    is a recorded identity that a later start compares against reality, and an
    identity with no serial cannot do that job. It reads as None while the
    controller is on vfio-pci, which is the honest answer to "some other guest
    has it right now".
    """
    # THE GATE, AND WHY ONLY THE WIPING ROUND ASKS IT. This was read as an
    # omission in mode 1 for a while; it is a decision, made 2026-08-19 and
    # written up in CLAUDE.md. What the gate owns is "is this machine the class
    # this tool claims, and can it hand its card over", and mode 1's answer
    # does not depend on that: it builds an image and a CARDLESS domain, and
    # outside the class it runs and simply has no Looking Glass -- measured in
    # ivshmem_args(), which says so rather than failing over. Gating it would
    # refuse a round that works, on a machine where MUX-in-the-other-mode is
    # reason enough to close the gate and no reason at all not to build a guest.
    #
    # Mode 2 asks anyway, and the reason is NOT that these criteria judge it.
    # They say nothing about partitioning a drive -- inventory's K14 refusal is
    # what answers that. This is a second, unrelated brake, taken deliberately
    # because this is the one path whose damage has no undo.
    #
    # AND AN ADOPTING ROUND IS NOT THAT PATH, so it does not ask either. The
    # brake was taken because a wipe has no undo; adopting writes one XML file
    # and nothing else, which `clean` takes back whole while reporting the
    # drive untouched. What it writes is the line `nvme --attach` already
    # writes without asking the gate, plus a boot entry -- and that command's
    # exemption is the one named in CLAUDE.md: its question has a narrower and
    # harder owner in core.inventory. Two commands writing the same line and
    # answering to different gates is how the pair drifts.
    if wipes:
        open_gate, _, _ = _core_doctor().gate(getattr(a, "profile", None))
        if not open_gate:
            die(f"Kapı kapalı -- bu makinede fiziksel bir diske kurulum "
                f"yapılmaz. Teşhis: {self_cmd('doctor')}. (qcow2'ye kuran "
                f"kip 1 ile diske yazmayan --adopt etkilenmez.)")

    item = nvme_candidate(address)

    if str(HERE.parent) not in sys.path:
        sys.path.insert(0, str(HERE.parent))
    from core import probe
    ident = probe.nvme_identity(address)
    if not ident.serial:
        die(f"{address}'in serisi okunamıyor (host sürücüsü: {item.driver}) "
            f"-- kip 2'nin koruması kimlik kaydına dayanıyor, kimliksiz "
            f"yazılmaz. Denetleyici vfio-pci'de ya da koşan bir misafirde "
            f"olabilir; domain kapanınca host'a döner.")

    say(f"sistem diski olacak: {ident.model} {ident.serial} ({ident.ids}) "
        f"@ {address}")
    if not wipes:
        say("  BU TUR O DİSKE YAZMAZ: kurulum ortamı takılmaz, cevap dosyası "
            "üretilmez, misafir başlatılmaz -- diskin içeriği olduğu gibi "
            "kalır.")
        say(f"  üstünde açılabilir bir sistem olup olmadığı SINANMAZ: onu "
            f"ölçmek diskin içeriğini okumak demek ve {self_cmd('inventory')} "
            f"gibi bu tur da hiç okumaz. Cevabı ilk başlatma verir.")
        return ident
    say("  BU TUR O DİSKE KURAR: cevap dosyası DiskID 0'ı baştan bölümlüyor, "
        "üstünde ne varsa gider.")
    say(f"  envanterin `✓`'i \"host onun üstünde durmuyor\" demektir, "
        f"\"boş\" demek değil -- {self_cmd('inventory')} diskin içeriğini "
        f"hiç okumaz.")
    say(f"  üstünde zaten kurulu bir sistem varsa aranan bayrak bu değil: "
        f"--adopt domain'i onun etrafında tanımlar ve diske yazmaz.")

    if getattr(a, "confirm_wipe", False):
        return ident
    deliberate = self_cmd(*redacted_argv(), "--confirm-wipe")
    if not sys.stdin.isatty():
        die(f"onay sorulacak bir terminal yok. Bilerek isteniyorsa: "
            f"{deliberate}")
    if input(f"  Silinecek disk: {ident.model} {ident.serial}. "
             f"Onaylamak için EVET yazın > ").strip() != "EVET":
        die("onaylanmadı -- hiçbir şey yapılmadı.")
    return ident


def guard_resources(memory_mib: int, vcpu: int) -> None:
    """Refuse a domain size that cannot be right, and warn about one that might.

    WHAT THIS CLOSES, MEASURED 2026-08-24 THROUGH THE RENDERER AND libvirt's
    OWN SCHEMA. --memory and --vcpu were plain ints with no bounds at all, and
    the value went straight into the template. libvirt catches the loud half:
    a negative size, a zero vcpu count and --vcpu 1 (which renders cores=0) are
    all rejected by the schema. Four inputs passed everything:

        --memory 0            a domain with no memory
        --memory 1            1 MiB, which no operating system boots
        --memory 999999999    976 TiB, 36000x this machine's RAM
        --vcpu 7              <vcpu>7</vcpu> against a topology of 6

    THE ODD VCPU IS THE ONE WORTH THE MOST. The template pairs threads='2' with
    cores=vcpu//2, so the topology multiplies out to vcpu only while vcpu is
    even; an odd count renders a definition whose two halves disagree and which
    the schema still validates. What libvirt then does at START time was not
    measured -- the refusal here is what makes that question moot.

    REFUSALS ARE THINGS THAT CANNOT BE RIGHT; EVERYTHING ELSE WARNS. The
    distinction is this repo's own ("only x blocks"): a guest below the guest
    OS's floor or larger than the whole machine is never what somebody meant,
    while 20 GiB out of 27 may well be, and an operator who is told the numbers
    can decide. Sizing matters more here than on an ordinary VM because a
    passed-through device makes QEMU pin guest memory, so it is neither swapped
    nor overcommitted -- MECHANISM, NOT MEASURED IN THIS ROUND; the cheap way
    to measure it is VmLck in the running QEMU's /proc status.
    """
    from core import probe

    if vcpu < 2:
        die(f"--vcpu {vcpu} kabul edilmiyor: en az 2 olmalı. Şablonun "
            f"topolojisi cores=vcpu/2 ile threads=2 eşleşiyor, yani altındaki "
            f"bir değer cores=0 üretir. (Bunu libvirt'in şeması da reddeder; "
            f"burada durmasının sebebi hatanın nereden geldiğini söylemek.)")

    if vcpu % 2:
        die(f"--vcpu {vcpu} kabul edilmiyor: çift olmalı. Şablonun topolojisi "
            f"cores=vcpu/2 ile threads=2 eşleşiyor, yani tek sayıda <vcpu> ile "
            f"topoloji birbirini tutmuyor ({vcpu} ↔ {(vcpu // 2) * 2}). "
            f"libvirt'in şeması bu uyuşmazlığı GEÇİRİYOR (ölçüldü), o yüzden "
            f"denetim burada. En yakın geçerli değerler: "
            f"{(vcpu // 2) * 2} veya {(vcpu // 2) * 2 + 2}.")

    if memory_mib < probe.GUEST_MIN_MEMORY_MIB:
        die(f"--memory {memory_mib} MiB kabul edilmiyor: bu şablon Windows 11 "
            f"kuruyor (TPM 2.0 + secure boot) ve o sürümün yayınlanmış tabanı "
            f"{probe.GUEST_MIN_MEMORY_MIB} MiB. Altındaki bir değer domain'i "
            f"tanımlar ama misafiri kurmaz.")

    # Once, not twice: read_machine() walks the whole PCI tree.
    machine = probe.read_machine()
    total_mib = machine.total_ram_kib // 1024
    cpus = machine.cpu_count
    if not total_mib:
        say("UYARI: makinenin RAM toplamı okunamadı (/proc/meminfo), üst sınır "
            "denetlenmedi -- verilen değer olduğu gibi kullanılıyor.")
        return

    ceiling = probe.guest_memory_ceiling_mib(machine)
    if memory_mib > ceiling:
        die(f"--memory {memory_mib} MiB kabul edilmiyor: bu makinede en fazla "
            f"{ceiling} MiB verilebilir ({total_mib} MiB toplam eksi host'a "
            f"ayrılan {probe.GUEST_HOST_RESERVE_MIB} MiB). Bellek paylaşılmaz: "
            f"misafire verilen host'ta yoktur -- ölçüldü, {total_mib} MiB'lik bu "
            f"makinede 8192 MiB'lik misafir koşarken host'un kendi kullanımı "
            f"4052 MiB idi. Devredilen bir cihaz varken misafirin payı ayrıca "
            f"sabitlenir (pin), yani takas bu tabloya hiç girmez.")

    if cpus and vcpu > cpus:
        say(f"UYARI: --vcpu {vcpu}, makinedeki {cpus} işlemciden fazla. Engel "
            f"değil, ve bellekten farkı burada: işlemci PAYLAŞILIR, misafire "
            f"verilen host'tan alınmaz -- fazlası zamanlayıcıyı aşırı bindirir, "
            f"yavaşlatır ama aç bırakmaz.")

    # THE NUMBERS ARE SAID WHEN THEY ARE ACCEPTED, not only when one is refused,
    # and only after the refusals so that a rejected size never gets announced
    # as though it were in use. Until this line the round was silent about
    # sizing unless something was wrong, so the one moment the operator is
    # actually choosing was the one moment the capacity was not in front of
    # them. It is read live from the same probe `doctor` reads, so this is not a
    # second copy of a fact that could go stale -- it is the same measurement.
    say(f"boyut: {memory_mib} MiB RAM (üst sınır {ceiling}; host'a "
        f"{total_mib - memory_mib} MiB kalıyor) · {vcpu} / {cpus} işlemci")


def guest_read_text(name: str, path: str) -> str | None:
    """Read a text file out of the guest as UTF-8, or None if it is not there."""
    code, out, _ = powershell(name, [
        "-Command",
        "[Console]::OutputEncoding=[Text.Encoding]::UTF8; "
        f"if (Test-Path -LiteralPath '{path}') {{ Get-Content -LiteralPath '{path}' -Raw }}"])
    if code != 0 or not out.strip():
        return None
    return out


# The two Windows Security app policies the generator gates on Defender being
# off. Written by the host AFTER Defender's real state is read, never in the
# specialize script -- a running Defender with a hidden tray and silenced
# notifications is the worst of the three states. See report_debloat.
DEFENDER_SYSTRAY = r"HKLM\SOFTWARE\Policies\Microsoft\Windows Defender Security Center\Systray"
DEFENDER_NOTIFY = r"HKLM\SOFTWARE\Policies\Microsoft\Windows Defender Security Center\Notifications"


def report_pe_install(name: str) -> int:
    """Read back what pe-install.cmd did, next to the booted Defender service.

    The WinPE script edited the offline hive and copied its log onto the target
    (W:\\Windows\\Setup\\Scripts\\vfioctl-pe.log). "Disabled" is only true if the
    booted WinDefend service actually came up Start=4, so both are printed and
    the last line is the verdict.
    """
    print()
    say(f"===== pe-install (offline Defender) raporu: {name}")
    log = guest_read_text(name, r"C:\Windows\Setup\Scripts\vfioctl-pe.log")
    if log:
        # The whole log is short; print the lines that carry the verdict.
        for line in log.splitlines():
            s = line.strip()
            if s and any(k in s for k in ("load_rc", "unload_rc", "Start", "FAIL",
                                          "apply", "diskpart", "bcdboot", "done")):
                say(f"    PE | {s}")
    else:
        say("    PE | vfioctl-pe.log yok -- pe-install ya koşmadı ya da hedefe "
            "kopyalayamadı (ekran görüntüsüne bak)")
    live = registry_value(name, r"HKLM\SYSTEM\CurrentControlSet\Services\WinDefend", "Start")
    svc = ps_json(name, "Get-Service WinDefend | Select-Object Status,StartType | ConvertTo-Json -Compress")
    svc0 = svc[0] if svc else {}
    tp = ps_json(name, "@{tp=(Get-MpComputerStatus).IsTamperProtected} | ConvertTo-Json -Compress")
    tp0 = (tp[0].get("tp") if tp else "?")
    disabled = (live == "0x4") or (str(svc0.get("StartType")) in ("4", "Disabled"))
    say(f"    NOW | açılışta WinDefend Start={live} "
        f"servis={svc0.get('Status')}/{svc0.get('StartType')} tamper={tp0} "
        f"-> Defender {'KAPALI' if disabled else 'AÇIK'}")
    return 0 if log else 1


def report_debloat(name: str) -> int:
    """Read back what debloat.ps1 did, and settle the two Defender-gated keys.

    The script logged one JSON object per line to a file in the guest; this
    reads it, because "written in specialize" is a claim and the log is the
    evidence. It does NOT re-run anything. The one thing it writes is the
    HideSystray/DisableNotifications pair, and only once it has read whether
    Defender actually ended up disabled -- which is the whole reason those two
    are not in the specialize script.
    """
    text = (guest_read_text(name, r"C:\Users\Public\vfioctl-debloat.jsonl")
            or guest_read_text(name, r"C:\Windows\Setup\Scripts\vfioctl-debloat.jsonl"))
    if not text:
        say("debloat raporu okunamadı -- misafirde vfioctl-debloat.jsonl yok. "
            "Specialize koşmadı mı, yoksa --debloat verilmedi mi?")
        return 1

    records = []
    for line in text.splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            records.append(json.loads(line))
        except ValueError:
            say(f"  (ayrıştırılamayan satır atlandı: {line[:80]})")

    print()
    say(f"===== debloat raporu: {name}")
    begin = next((r for r in records if r.get("step") == "begin"), None)
    if begin:
        say(f"  sürüm {begin.get('version')} {begin.get('edition')} -- "
            f"{begin.get('packages')} paket / {begin.get('capabilities')} "
            f"capability / {begin.get('features')} feature seçici")
    fatal = [r for r in records if r.get("step") == "fatal"]
    for r in fatal:
        say(f"  ÖLÜMCÜL [{r.get('where')}]: {r.get('error')}")

    # Removals: 57 steps, three verdicts. "not installed" with an AppliesTo that
    # does not name 25H2 is expected, not a miss -- the split says which.
    removals = [r for r in records if r.get("step") in ("package", "capability", "feature")]
    by = {"removed": [], "not removed": [], "not installed": []}
    for r in removals:
        by.setdefault(r.get("result"), []).append(r)
    say(f"  kaldırma: {len(removals)} adım -- "
        f"{len(by['removed'])} removed, {len(by['not removed'])} not removed, "
        f"{len(by['not installed'])} not installed")
    for r in by["not removed"]:
        say(f"    ! NOT REMOVED {r.get('selector')}: {r.get('error')}")
    # "not installed" is not a failure -- it means the image never provisioned
    # the app, which is common on 25H2. Whether that is surprising for a given
    # selector cannot be judged without a per-build baseline, so this lists them
    # plainly rather than crying wolf. Measured 2026-09-02: all 22 matched an
    # independent pre-install inventory exactly, i.e. every one was genuinely
    # absent from the media.
    if by["not installed"]:
        say(f"    not installed ({len(by['not installed'])}) -- bu imajda "
            "sağlanmamış (25H2'de olağan); seçiciler:")
        say("      " + ", ".join(r.get("selector") for r in by["not installed"]))

    # Registry writes: every one carried its own read-back, so ok is the truth.
    regs = [r for r in records if r.get("step") == "reg"]
    reg_bad = [r for r in regs if not r.get("ok")]
    say(f"  registry: {len(regs)} yazma, {len(regs) - len(reg_bad)} doğrulandı, "
        f"{len(reg_bad)} tutmadı")
    for r in reg_bad:
        say(f"    ! {r.get('group')} {r.get('key')}\\{r.get('name')} "
            f"want={r.get('want')} got={r.get('got')} rc={r.get('rc')}")

    # Telemetry read-backs that are not plain reg writes: the service and tasks.
    for r in records:
        if r.get("step") == "service":
            mark = "✓" if r.get("ok") else "✗"
            say(f"  servis {mark} {r.get('name')} -> {r.get('got')}")
        if r.get("step") == "task-disable" and not r.get("ok"):
            say(f"    ! görev kapatılamadı: {r.get('path')}{r.get('name')} "
                f"({r.get('got')})")

    # The Default user hive: a load that is never unloaded leaves every later
    # profile a locked copy, so the unload is a first-class result.
    for r in records:
        if r.get("step") == "hive":
            mark = "✓" if r.get("ok") else "✗"
            extra = f" ({r.get('attempts')} deneme)" if r.get("action") == "unload" else ""
            say(f"  hive {mark} {r.get('action')}{extra}"
                + (f" -- {r.get('err')}" if r.get("err") else ""))

    # Defender: what the stripper recorded, next to the booted service. On a
    # default 25H2 the record is "skip -- tamper protection active", and the
    # booted service confirms Defender is still on. See debloat.ps1's header for
    # why neither in-band arm can disable it on this architecture.
    print()
    say("  Defender")
    d = next((r for r in records if r.get("step") == "defender"), None)
    if d and d.get("action") == "skip":
        say(f"    SPEC| denenmedi -- {d.get('reason')} (WinDefend "
            f"Start={d.get('start_value')} {d.get('WinDefend')})")
    elif d and d.get("action") == "attempt":
        say(f"    SPEC| denendi (tamper kapalıymış) -- çıkışta WinDefend "
            f"Start={d.get('start_value')} {d.get('WinDefend')}")
    else:
        say("    SPEC| defender kaydı yok")
    live = registry_value(name, r"HKLM\SYSTEM\CurrentControlSet\Services\WinDefend", "Start")
    svc = ps_json(name, "Get-Service WinDefend | Select-Object Status,StartType | ConvertTo-Json -Compress")
    svc0 = svc[0] if svc else {}
    disabled = (live == "0x4") or (str(svc0.get("StartType")) in ("4", "Disabled"))
    say(f"    NOW | açılışta WinDefend Start={live} "
        f"servis={svc0.get('Status')}/{svc0.get('StartType')} "
        f"-> {'KAPALI' if disabled else 'AÇIK (kurulumda kapatılamıyor -- ölçüldü)'}")

    # The two gated keys, settled here and nowhere earlier. Coherent with what
    # Defender actually is: both on only when it is truly off.
    print()
    if disabled:
        ok = True
        for key in (DEFENDER_SYSTRAY, DEFENDER_NOTIFY):
            vname = "HideSystray" if key == DEFENDER_SYSTRAY else "DisableNotifications"
            code, _, err = guest_exec(name, "reg.exe",
                                      ["add", key, "/v", vname, "/t", "REG_DWORD", "/d", "1", "/f"])
            got = registry_value(name, key, vname)
            good = code == 0 and got == "0x1"
            ok = ok and good
            say(f"  Güvenlik tepsisi: {vname}={got} "
                + ("✓" if good else f"✗ ({err.strip()})"))
        say("  -> Defender kapalı olduğu için tepsi gizlendi ve bildirimler "
            "susturuldu (tutarlı).")
    else:
        say("  Güvenlik tepsisi: HideSystray/DisableNotifications YAZILMADI -- "
            "Defender açık kaldı, ve açık bir Defender'ı gizleyip susturmak üç "
            "durumun en kötüsü olurdu.")

    end = next((r for r in records if r.get("step") == "end"), None)
    if end:
        say(f"  specialize süresi: {end.get('seconds')} sn (kurulum toplamının "
            "içinde)")
    return 0


def cmd_build(a):
    # THE CHEAPEST REFUSALS FIRST. This one reads two integers and one line of
    # /proc/meminfo, so a mistyped --memory costs no image, no ISO and no probe.
    guard_resources(a.memory, a.vcpu)

    # AND THE SECOND CHEAPEST, FOR THE SAME REASON. --secure-boot needs a tool
    # this project does not otherwise depend on, and finding that out after an
    # unattended install has run is finding it out at the worst moment. The
    # package is named and not installed: that rule is CLAUDE.md's and it holds
    # here for the ordinary reason -- an AUR helper's discipline is not
    # something to reproduce inside a build round.
    if a.secure_boot and not shutil.which(SB_TOOL):
        die(f"--secure-boot için '{SB_TOOL}' gerekli, kurulu değil. "
            f"Kurulumu: sudo pacman -S {SB_PACKAGE} "
            f"(depo: extra -- AUR değil). Bayraksız tur Secure Boot'suz, yani "
            f"bugünkü davranışla aynı şekilde koşar.")

    # AND THE THIRD, BECAUSE IT COSTS A PASSWORD PROMPT. --host-smbios needs
    # the host's serial and uuid, which only root reads; finding out after the
    # unattended install that they cannot be read would be a round that ran
    # for eight minutes and then wrote a table that activates nothing. Read
    # here, written at the define below.
    host_smbios = host_smbios_for_writing() if a.host_smbios else []

    # WHICH KIND OF SYSTEM DISK, AND WHY THE TWO CANNOT BE COMBINED. A domain
    # has one system disk; offering both flags at once would leave `clean` with
    # two candidates and no way to tell which one the guest boots from -- and
    # the answer file, which wipes DiskID 0, with two drives to choose between.
    system_nvme = (a.system_nvme or "").lower()
    # ADOPTING IS A MODE OF THIS ROUND AND NOT A SECOND ONE, and it is read
    # into one name here. The alternative is each of the half-dozen places
    # below deciding for itself whether an install is happening, which is the
    # shape that ends with two of them disagreeing over a physical drive.
    adopt = bool(a.adopt)
    if system_nvme:
        if a.disk:
            die("--system-nvme ile --disk birlikte verilmez: ikisi de sistem "
                "diskini seçiyor ve bir domain'in bir sistem diski olur.")
        if a.size:
            die("--system-nvme kipinde --size'ın karşılığı yok -- bu tur imaj "
                "üretmiyor, var olan bir denetleyiciyi devrediyor. Boyutu "
                "diskin kendisi söyler, bölümlemeyi misafirin kurulumu yapar.")
        address_parts(system_nvme)   # refuses a malformed address before anything
    elif adopt:
        # THE SCOPE IS MODE 2's, AND THE REASON IS WHAT `clean` DOES. In mode 1
        # it deletes the qcow2, so that mode leaves nothing behind to adopt.
        # The object this flag exists for -- a drive still carrying a system
        # after its domain was removed -- is created by mode 2 alone, because
        # that is the mode whose `clean` reports the drive and refuses to touch
        # it.
        die("--adopt yalnız --system-nvme ile kullanılır: üstünde sistem olan "
            "fiziksel bir diski sahiplenir. qcow2 tarafında karşılığı yok -- "
            f"{self_cmd('guest', '--name', a.name, 'clean')} imajı zaten "
            f"siliyor, geriye sahiplenilecek bir disk kalmıyor.")

    if adopt:
        # REFUSED RATHER THAN IGNORED, and each refusal names a consent or a
        # step that would otherwise mean nothing here without saying so.
        # --confirm-wipe is typed by somebody who believes this round wipes,
        # and the lesson that it must not be quietly re-read by a round it was
        # not typed for is the one that split it off from --yes in the first
        # place. --setup drives a guest this round never starts.
        if a.confirm_wipe:
            die("--adopt ile --confirm-wipe birlikte verilmez: bu tur diske "
                "yazmıyor, yani onaylanacak bir silme de yok. Silerek kuran "
                "tur --adopt'suz olandır.")
        if a.setup:
            die("--adopt ile --setup birlikte verilmez: bu tur domain'i "
                "tanımlayıp duruyor, misafiri başlatmıyor. Kurulu sistem "
                "açıldıktan sonra: "
                f"{self_cmd('guest', '--name', a.name, 'setup', '--start')}")
        if a.debloat:
            die("--adopt ile --debloat birlikte verilmez: sahiplenen tur cevap "
                "dosyası üretmiyor, yani specialize'da koşacak bir arındırma da "
                "yok. Arındırma kuran turun işidir (--adopt'suz).")
        if a.disable_defender:
            die("--adopt ile --disable-defender birlikte verilmez: bu tur imaj "
                "uygulamıyor, yani offline kovanı düzenleyecek bir an da yok. "
                "Defender ancak kuran tur imajı kendisi uygularken kapatılır.")
        say("--adopt: kurulum YAPILMAYACAK -- cevap dosyası üretilmez, "
            "kurulum ortamı takılmaz, hesap açılmaz, misafir başlatılmaz. "
            "Kuruluma ait bayraklar (--user, --locale, --win-iso …) bu turda "
            "karşılıksızdır.")

    disk = (None if system_nvme
            else Path(a.disk) if a.disk else default_disk(a.name))
    guard(a.name, disk)

    # qemu-img is mode 1's tool: mode 2 creates no image. xorriso builds the
    # answer-file ISO, which an adopting round does not have one of.
    for tool in (("virsh",) if adopt else
                 ("xorriso", "virsh") if system_nvme
                 else ("xorriso", "qemu-img", "virsh")):
        if not shutil.which(tool):
            die(f"'{tool}' bulunamadı")

    win_iso = Path(a.win_iso)
    virtio_iso = Path(a.virtio_iso)
    if not adopt:
        for iso in (win_iso, virtio_iso):
            if not iso.is_file():
                die(f"ISO yok: {iso}")
        check_image_name(win_iso, a.image_name)

    # Before the password prompt, not after: the round's irreversible half is
    # the drive, and a question asked after somebody has typed a password is a
    # question asked of somebody already committed.
    if system_nvme:
        guard_nvme_free(system_nvme, a.name)
    ident = (system_nvme_target(a, system_nvme, wipes=not adopt)
             if system_nvme else None)

    # Credentials are collected before anything is destroyed, and not only to
    # fail fast: --force wipes the work directory, which is a perfectly sensible
    # place for --password-file to live. An adopting round asks for none of it:
    # the system on the drive brought its own accounts, and inventing one here
    # would be a claim about a guest this tool has never booted.
    # WHY THESE TWO ASK isatty() FIRST. input() and getpass() on a channel with
    # no terminal do not prompt -- they raise EOFError, and the round dies on a
    # traceback before it has done anything. Measured 2026-09-03: an unattended
    # invocation without --user died exactly that way, twice, and the command
    # lines this project had written down for its own rounds turned out not to
    # be runnable as written. The refusal below is the shape this file already
    # uses everywhere else a question cannot be asked (selftest's --yes gate,
    # the unattended-address gate above): say what is missing, print the line
    # that supplies it, and exit non-zero.
    user = password = ""
    if not adopt:
        if not a.user and not sys.stdin.isatty():
            die(f"kullanıcı adı sorulacak bir terminal yok. Bayrakla verin: "
                f"{self_cmd(*redacted_argv(), '--user', '<ad>')}")
        user = a.user or input("misafir kullanıcı adı: ").strip()
        if not user:
            die("kullanıcı adı boş olamaz")
        # --password-file exists because --password would put the password in
        # the process table for anyone running ps, and an unattended round is
        # exactly when nobody is at the prompt to type it.
        if a.password_file:
            password = Path(a.password_file).read_text(encoding="utf-8").strip()
        else:
            if not a.password and not sys.stdin.isatty():
                die(f"parola sorulacak bir terminal yok. Dosyadan okutun: "
                    f"{self_cmd(*redacted_argv(), '--password-file', '<yol>')}")
            password = a.password or getpass.getpass("misafir parolası: ")
        if not password:
            die("parola boş olamaz")

    if domain_exists(a.name):
        if not a.force:
            # --name, and not the bare subcommand: the flag defaults to
            # win11-test, so a hint without it told the reader to clean a
            # different guest -- the one destructive command in this file
            # aimed at the wrong domain and its image.
            die(f"'{a.name}' zaten tanımlı. Önce: "
                f"{self_cmd('guest', '--name', a.name, 'clean')}")
        # ALREADY ASKED, AND ONLY WHEN IT IS THE SAME DRIVE. system_nvme_target
        # printed this controller's model and serial a few lines up and, for a
        # wiping round, took an EVET for it; asking a second time about the
        # definition that points at it is noise. A round aimed anywhere else --
        # another controller, or mode 1 replacing a mode-2 guest -- confronted
        # the user with nothing, and that is exactly the case the gate is for.
        existing = system_nvme_of(a.name)
        cmd_clean(a, confirmed=bool(existing and system_nvme
                                    and existing[0].lower() == system_nvme))

    workdir = IMAGES / f"{a.name}-unattend"
    if adopt:
        # 1-2. THE ANSWER FILE IS NOT SKIPPED HERE, IT IS NEVER RENDERED, and
        #      neither is the ISO that would carry it. What a scanning Setup
        #      could find is settled once, by there being nothing to find and
        #      no drive to find it in.
        rendered = None
        media_block = ""
    else:
        workdir.mkdir(parents=True, exist_ok=True)
        workdir.chmod(0o700)
        unattend_iso = workdir / "unattend.iso"

        # 1. autounattend.xml. Which installer fills the windowsPE slot is the
        #    one real fork: normally Setup (<DiskConfiguration> + <ImageInstall>),
        #    with --disable-defender the pe-install.cmd RunSynchronous. The
        #    edition name is formatted into the Setup block here so the rendered
        #    slot carries no nested placeholder.
        winpe_install = (PE_INSTALL_RUNSYNC_XML if a.disable_defender
                         else SETUP_INSTALL_XML.format(imagename=xml_escape(a.image_name)))
        xml = render(TEMPLATES / "autounattend.xml", {
            "UILANG": a.locale,
            "INPUTLOCALE": a.locale,
            "SYSLOCALE": a.locale,
            "USERLOCALE": a.locale,
            "HOSTNAME": a.hostname or a.name.upper()[:15],
            "TIMEZONE": a.timezone,
            "USER": user,
            "PASSWORD": xml_escape(password),
            "WINPE_INSTALL": winpe_install,
            # Empty unless --debloat; an off round stages no stripper.
            "DEBLOAT_STAGE": DEBLOAT_STAGE_XML if a.debloat else "",
        })
        rendered = workdir / "autounattend.xml"
        rendered.write_text(xml, encoding="utf-8")
        rendered.chmod(0o600)
        say(f"autounattend.xml üretildi: {rendered} (parola taşır, makine-yerel)")
        if a.debloat:
            say("  --debloat: uygulama kataloğu + telemetri + tweak'ler "
                "specialize'da koşacak (kurulum uzar; sayılar tur sonundaki "
                "raporda)")
        if a.disable_defender:
            say("  --disable-defender: imajı vfioctl WinPE'de kendisi uygular "
                "(diskpart + dism) ve Defender'ı offline kovanda kapatır -- "
                "Setup'ın kurulum bloğu bu turda yok")

        # 2. helper ISO
        build_unattend_iso(workdir, xml, unattend_iso, debloat=a.debloat,
                           disable_defender=a.disable_defender,
                           image_name=a.image_name)

        # Escaped, because these land inside XML attributes and a Linux path
        # may legally hold & or an apostrophe. Unescaped, the failure is
        # render() dying with "üretilen XML geçersiz" and naming the template
        # rather than the flag that carried the character -- after the qcow2
        # has already been created. xml_escape() was written for the password
        # and answers exactly the same question here.
        media_block = INSTALL_MEDIA_XML.format(
            winiso=xml_escape(str(win_iso)),
            virtioiso=xml_escape(str(virtio_iso)),
            unattendiso=xml_escape(str(unattend_iso)))

    # 3. the system disk. Mode 2 has nothing to create -- the drive exists,
    #    which is the point of the mode.
    if disk is None:
        # Boot order 1 belongs to the CD in an installing round; an adopting
        # one has no CD, so the drive takes it.
        system_block = nvme_hostdev_xml(system_nvme,
                                        boot_order=1 if adopt else 2)
        say(f"sistem diski devrediliyor: {system_nvme} (imaj üretilmiyor)")
    else:
        disk.parent.mkdir(parents=True, exist_ok=True)
        disk.unlink(missing_ok=True)
        run(["qemu-img", "create", "-f", "qcow2", str(disk),
             a.size or DEFAULT_SIZE])
        say(f"disk imajı: {disk} ({a.size or DEFAULT_SIZE}, seyrek)")
        system_block = SYSTEM_DISK_XML.format(disk=xml_escape(str(disk)))

    # 4. define
    qemu_ns, cmdline = qemu_cmdline_parts(ivshmem_args() + host_smbios)
    dom_xml = render(TEMPLATES / "domain.xml", {
        "QEMU_NS": qemu_ns,
        "QEMU_CMDLINE": cmdline,
        "NAME": a.name,
        "MEMORY_KIB": a.memory * 1024,
        "VCPU": a.vcpu,
        "CORES": a.vcpu // 2,
        "SYSTEM": system_block.rstrip("\n"),
        "MEDIA": media_block.rstrip("\n"),
    })
    redefine(dom_xml)
    say(f"domain tanımlandı: {a.name}")
    if host_smbios:
        # Read back rather than trusted: the pair is two attribute strings in
        # a namespaced block, and a block libvirt dropped would surface as a
        # guest asking for a licence key twenty minutes from now.
        got = smbios_values_of(virsh("dumpxml", a.name).stdout)
        if got != host_smbios[1::2]:
            die("host SMBIOS tanıma geçmedi -- geri okunan tanım beklenen "
                f"-smbios çiftini taşımıyor. Tanım: virsh -c {URI} dumpxml {a.name}")
        say(f"  host SMBIOS: {smbios_summary(got)} -- misafir bu makine olarak "
            f"açılır, lisans durumu: {self_cmd('guest', '--name', a.name, 'status')}")

    if system_nvme:
        # AFTER the define and never before: `define` replaces the stored XML
        # with the text it is handed, so a metadata write made first is read,
        # edited around and written back out of an older copy -- i.e. silently
        # undone. The same measured order `nvme --attach` follows.
        record_nvme(a.name, ident, role=NVME_ROLE_SYSTEM)
        guard_one_disk(a.name, system_nvme, wipes=not adopt)
        say(f"  kimlik kaydı: {ident.model} {ident.serial} ({ident.ids}) "
            f"role={NVME_ROLE_SYSTEM} -- her başlatmadan önce adresin hâlâ "
            f"bunu taşıdığı doğrulanır")

    # 4b. THE KEYS, AND THIS IS THE ONLY WINDOW THEY FIT IN. The domain now has
    #     a resolved <nvram> path and no file at it; libvirt creates that file
    #     on start and only when it is missing, so everything after `start` is
    #     too late and everything before `define` has no path to write to.
    #     Both modes come through here, because a Windows on an adopted drive
    #     wants Secure Boot at least as much as a freshly installed one.
    if a.secure_boot:
        enroll_secure_boot(a.name)
        if adopt:
            # The adopted drive is the only one of the three modes that can
            # already carry an encrypted system: mode 1 creates an empty image
            # and mode 2 is about to repartition the drive it was handed.
            warn_bitlocker()
            # THE UNDO IS NAMED BECAUSE THE WARNING ARRIVES AFTER THE WRITE.
            # Nothing has booted yet, so backing out is still free -- and the
            # way out is the same mechanism the enrollment used: libvirt makes
            # the store from the empty template whenever it is missing.
            store = firmware_store(a.name)
            if store:
                say(f"  geri almak (misafir henüz açılmadı): rm {store[1]} "
                    f"-- libvirt ilk başlatmada boş şablondan yeniden üretir "
                    f"ve Secure Boot kapalı gelir.")
        else:
            # THE SENTENCE IS MEASURED AND SAYS SO. "An installed Windows
            # boots under enforcing Secure Boot" and "an unattended Setup
            # completes under it" are two different claims; the second one was
            # run on this machine on 2026-09-01 rather than reasoned from the
            # first. Printing the number is what keeps the next reader from
            # having to re-derive whether this path is known to work.
            say("NOT: kurulum bundan sonra zorlayıcı Secure Boot altında "
                "koşacak -- bu makinede ölçüldü (2026-09-01, tr-TR 25H2 "
                "medyası, gözetimsiz tur 8 dk 51 sn'de bitti).")

    if adopt:
        # The round ends at a definition, and the last thing it does is read
        # that definition rather than trust the branch above.
        guard_no_install_media(a.name)
        say(f"SAHİPLENİLDİ -- '{a.name}' {system_nvme} etrafında tanımlandı, "
            f"kurulum yapılmadı.")
        say("  diske yazılmadı: kurulum ortamı takılı değil, cevap dosyası "
            "üretilmedi, misafir başlatılmadı.")
        say("  açılıp açılmayacağı SINANMADI -- ilk başlatmayı yapan komut "
            "kullanıcınındır ve cevabı firmware verir.")
        say(f"  başlatmak:   virsh -c {URI} start {a.name}")
        say(f"  durum:       {self_cmd('guest', '--name', a.name, 'status')}")
        say(f"  kartı vermek: "
            f"{self_cmd('guest', '--name', a.name, 'passthrough')}")
        say(f"  geri almak:  {self_cmd('guest', '--name', a.name, 'clean')} "
            f"-- domain'i kaldırır, diske dokunmaz")
        return 0

    # 5. run it
    guard_exclusive_devices(a.name)
    guard_nvme_identity(a.name)
    virsh("start", a.name, capture=False)
    press_enter_past_the_cd_prompt(a.name, a.enter_seconds)

    if not wait_for_agent(a.name, workdir, a.timeout):
        print()
        say("TUR DÜŞTÜ -- ajan gelmedi.")
        say(f"  ekran görüntüleri: {workdir / 'shots'}")
        say(f"  üretilen XML:      {rendered}")
        return 1

    say("ajan ulaşılabilir; kurulum sonrası adımlar başlıyor")

    # 6. autologon, which only the host can do and only from here on
    if not set_autologon(a.name, user, password):
        say("TUR YARIM -- ajan geldi ama autologon kurulamadı.")
        return 1
    say("autologon kaydı yazıldı; doğrulaması yeniden başlatmayı gerektiriyor")

    # A registry value is a claim; a logged-in console session is the evidence.
    # Nothing about the display works without one, so the round does not get to
    # call itself finished on the strength of a successful `reg add`.
    if not reboot_and_wait(a.name, workdir, min(a.timeout, 10)):
        say("TUR YARIM -- yeniden başlatma doğrulanamadı.")
        return 1

    # First logon builds the user profile, which takes longer than the agent
    # takes to come back; guest-get-users is empty until it finishes.
    users = []
    deadline = time.time() + 300
    while time.time() < deadline and not users:
        users = console_users(a.name)
        if not users:
            time.sleep(5)

    print()
    if user.lower() not in [u.lower() for u in users]:
        say(f"TUR YARIM -- ajan var, konsol oturumu yok (guest-get-users: {users or 'boş'}).")
        say(f"  ekran görüntüleri: {workdir / 'shots'}")
        return 1

    # That was the first logon, which is also when OOBE wipes the settings that
    # produced it. Re-arm, or the guest silently stops logging in from the next
    # boot onward -- a failure that would surface days later, far from its cause.
    say(f"konsol oturumu açıldı ({', '.join(users)}); autologon yeniden yazılıyor")
    if not rearm_autologon(a.name, user, password):
        say("TUR YARIM -- konsol oturumu açıldı ama autologon yeniden "
            "yazılamadı.")
        say(f"  elle: {self_cmd('guest', '--name', a.name, 'autologon')}")
        return 1

    say("TUR GEÇTİ -- ajan ulaşılabilir, konsol oturumu şu an açık, autologon "
        "yeniden yazıldı.")
    say("  NOT: oturum bu turdan sonra kapanabilir (OOBE temizliği; ölçüldü "
        "2026-08-25: 49 sn). Ekrana dokunan adımlar oturumu kendi başlarında "
        "ölçer; elle açmak için: "
        f"{self_cmd('guest', '--name', a.name, 'autologon')}")

    # The stripper ran back in specialize, long before the agent; now that the
    # agent answers, read its log and settle the two Defender-gated keys. A
    # failure here does not fail the build -- the guest is installed and driveable.
    if a.debloat:
        report_debloat(a.name)

    # pe-install.cmd ran even earlier, in WinPE, and disabled Defender offline.
    # Its log was copied onto the target; read it, and read the booted service,
    # so "disabled" is evidence rather than a claim.
    if a.disable_defender:
        report_pe_install(a.name)

    # THE GUEST-SIDE SETUP IS OPT-IN, and the reason is the domain this round
    # builds: it carries no ivshmem device, so looking-glass.ps1 refuses at its
    # own precondition and the round would end in a failure that means nothing.
    # A tool whose normal outcome is a red line teaches people to skip reading
    # the line. `setup` runs it whenever the guest is ready for it.
    if not a.setup:
        say(f"  sıradaki: {self_cmd('guest', '--name', a.name, 'setup')}")
        return 0
    print()
    return guest_setup(a, a.name)


def emit_json(doc: dict) -> int:
    """Write one contract document to stdout (docs/JSON.md) and return 0."""
    json.dump(doc, sys.stdout, ensure_ascii=False, indent=2)
    sys.stdout.write("\n")
    return 0


def _status_json(name: str) -> int:
    """`status --json`: the four facts vfioctl-tui's dashboard needs (D4).

    State, agent, where the card is, and which controllers and USB devices the
    domain holds -- each read by the same helper the rest of this file uses, so
    the document cannot disagree with `passthrough`, `nvme` or `usb`. The
    Secure Boot / SMBIOS / Looking Glass lines of the text are not here yet:
    no consumer has asked, and adding a key later does not bump the schema.

    WHO HOLDS THE CARD IS READ, NOT INFERRED FROM THE STATE. A running domain
    whose functions are still on the host driver is exactly the failure the
    hook exists to prevent, so `holder` comes from each function's driver and
    the state only says whose vfio-pci it is.
    """
    exists = domain_exists(name)
    doc: dict = {"schema": 1, "command": "guest status", "name": name,
                 "exists": exists, "state": None, "agent": None,
                 "card": None, "nvme": [], "usb": []}
    if not exists:
        return emit_json(doc)

    state = domain_state(name)
    running = state == "running"
    doc["state"] = state
    doc["agent"] = agent_ping(name) if running else False

    claimed = sorted(pci_claims(name))
    nvme = [addr for addr in claimed if _is_nvme(addr)]
    card = [addr for addr in claimed if addr not in nvme]
    if card:
        drivers = {addr: host_driver_of(addr) for addr in card}
        if any(d != "vfio-pci" for d in drivers.values()):
            holder = "host"
        else:
            holder = "guest" if running else "vfio-pci"
        doc["card"] = {
            "functions": [{"address": a, "driver": d} for a, d in drivers.items()],
            "holder": holder,
        }

    system = system_nvme_of(name)
    records = nvme_records(name)
    doc["nvme"] = [{
        "address": addr,
        "driver": host_driver_of(addr),
        "system": bool(system and system[0].lower() == addr.lower()),
        "record": records.get(addr.lower()),
    } for addr in nvme]
    doc["usb"] = [f"{v}:{p}" for v, p in domain_usb(name)]
    return emit_json(doc)


def cmd_status(a):
    """Where the guest is now -- and, when it can be asked, which Looking Glass.

    THE VERSION PAIR IS HERE BECAUSE THIS IS WHERE "no picture" IS DIAGNOSED.
    A client upgraded past the host in the guest produces a black window and no
    error anywhere else in the stack; without this line the next step is taking
    the working parts apart. It is only asked of a running guest, since the
    reading comes from the host application's own log.

    AND THE SECURE BOOT LINE IS HERE BECAUSE ITS FAULT IS INVISIBLE EVERYWHERE
    ELSE. A varstore that went back to the empty template takes Secure Boot
    with it and reports nothing: the domain still boots, the XML still says
    enrolled-keys='no' exactly as it did while the keys were in, and rc stays
    0. Two readings are printed side by side for that reason -- what is in the
    store, and what this tool recorded putting there. Either alone is a state;
    the disagreement is the fault.

    THE SMBIOS LINE IS HERE FOR THE SAME SHAPE OF REASON, WITH A THIRD READING.
    The definition says which tables QEMU is handed and whether they name this
    host; only the guest can say whether it sees them and whether Windows
    calls itself licensed -- which is the one sentence the feature is for.
    """
    if a.json:
        return _status_json(a.name)
    print(f"domain : {a.name} -> {domain_state(a.name)}")
    if domain_exists(a.name):
        alive = agent_ping(a.name)
        report_secure_boot(a.name)
        report_smbios(a.name, alive)
        print(f"ajan   : {'yanıt veriyor' if alive else 'yok'}")
        r = virsh("domifaddr", a.name, "--source", "agent", check=False)
        if r.returncode == 0 and r.stdout.strip():
            print(r.stdout.strip())

        lg = _core_lg()
        client = lg.client_release()
        installed = lg.release_from_log(lg_host_log(a.name) or []) if alive else None
        agrees = lg.compare(installed, client.release)
        print(f"LG     : istemci {client.release or '?'} | misafir "
              f"{installed or '?'}"
              + ("  -- EŞLEŞMİYOR" if agrees is False else
                 "  (eşleşiyor)" if agrees else "  (karşılaştırılamadı)"))
        if agrees is False:
            for line in lg.remedy(client.release, installed).splitlines():
                print(f"         {line}")
        elif agrees is None and client.release is None:
            print(f"         {client.detail}")
    workdir = IMAGES / f"{a.name}-unattend"
    if workdir.exists():
        print(f"çalışma: {workdir}")
    return 0


def cmd_secureboot(a):
    """Put the keys into an existing domain's varstore -- the repair path.

    WHY THIS EXISTS AND `build --secure-boot` IS NOT ENOUGH. The regression the
    status line detects -- record says enrolled, store says Setup Mode -- has
    exactly one cause, a varstore that went back to the empty template, and
    rebuilding the guest is not a repair for it. It is the same enrollment
    either way; what differs is that this one runs against a domain that
    already exists and may already carry a system, which is why the question
    below gets asked here and not there.

    IT DOES NOT ASK guard(). The mark answers "did this tool build the domain",
    and the destructive paths read it because they delete things. This writes
    one file, keeps a copy of what was there, and refuses a running guest;
    refusing an unmarked domain would mean the hand-made guest on this very
    machine -- the one with the most to gain -- could never be enrolled, and
    the precedent for writing into a domain we did not build is already here
    (`nvme --attach` records an identity in one).
    """
    if not domain_exists(a.name):
        die(f"'{a.name}' tanımlı değil")
    # THE STORE IS OPEN AS pflash WHILE THE GUEST RUNS, so writing it under a
    # live qemu is writing under a process that has its own copy of the same
    # bytes. Refused rather than raced.
    state = domain_state(a.name)
    if state != "shut off":
        die(f"'{a.name}' şu an '{state}' -- varstore koşan qemu'nun elinde. "
            f"Önce kapatın: virsh -c {URI} shutdown {a.name}")
    if not shutil.which(SB_TOOL):
        die(f"'{SB_TOOL}' kurulu değil. Kurulumu: sudo pacman -S {SB_PACKAGE} "
            f"(depo: extra -- AUR değil).")

    verdict, detail = secure_boot_state(a.name)
    say(f"şu anki durum: {SB_LABELS.get(verdict, verdict)} -- {detail}")
    if verdict == SB_NO_FIRMWARE:
        die(f"'{a.name}' UEFI varstore taşımıyor -- Secure Boot'un yeri yok.")
    if verdict == SB_ENROLLED:
        # NOTHING TO ENROLL, BUT POSSIBLY SOMETHING TO RECORD. A store that
        # was enrolled by hand -- the way the first one was -- has the keys and
        # no note, so `status` cannot tell it apart from one that never had
        # any if the keys later go. Writing the missing half is the whole
        # repair here, and it touches no file the guest boots from.
        if secure_boot_record(a.name) is None:
            record_secure_boot(a.name)
            say("anahtarlar zaten kurulu; eksik olan kayıt yazıldı.")
        else:
            say("anahtarlar kurulu ve kayıt yerinde -- yapılacak bir şey yok.")
        return 0

    warn_bitlocker()
    if not a.yes:
        if not sys.stdin.isatty():
            die("onay sorulacak bir terminal yok. Bilerek isteniyorsa: "
                + self_cmd(*redacted_argv(), "--yes"))
        if input(f"  '{a.name}' için Secure Boot kurulsun mu? "
                 f"Onaylamak için EVET yazın > ").strip() != "EVET":
            die("onaylanmadı -- hiçbir şey yapılmadı.")
    enroll_secure_boot(a.name)
    return 0


def cmd_smbios(a):
    """Give an existing domain the host's SMBIOS identity, or take it away.

    WHY THIS EXISTS AND `build --host-smbios` IS NOT ENOUGH. The guest that
    needs the licence most is the one that already exists with a Windows on
    it, and rebuilding is not a way to activate it. The same pair is written
    either way; what differs is that this one edits a stored definition, so it
    reads the definition back and refuses on any difference.

    IT DOES NOT ASK guard(), for the reason `secureboot` gives: the hand-made
    guest on this very machine is unmarked and is the one this is for, and the
    precedent for writing into a domain we did not build is already here. It
    deletes nothing and starts nothing.
    """
    if not domain_exists(a.name):
        die(f"'{a.name}' tanımlı değil")
    state = domain_state(a.name)
    if state != "shut off":
        # libvirt would accept the define under a running guest and apply it
        # at the next boot -- which is exactly when `status` would start
        # disagreeing with itself. Refused rather than deferred.
        die(f"'{a.name}' şu an '{state}' -- SMBIOS tabloları misafire açılışta "
            f"verilir. Önce kapatın: virsh -c {URI} shutdown {a.name}")

    xml = virsh("dumpxml", a.name).stdout
    before = smbios_values_of(xml)
    marked_before = marker_of(a.name) is not None
    if a.off:
        if not before:
            say(f"'{a.name}' zaten QEMU'nun kendi tablolarıyla -- değişiklik yok")
            return 0
        args: list[str] = []
        say("UYARI: misafir bu makinenin kimliğini kaybediyor; kurulu Windows'un "
            "lisans durumu değişebilir (bu yön ölçülmedi).")
    else:
        args = host_smbios_for_writing()
        if before == args[1::2]:
            say(f"'{a.name}' host kimliğini zaten taşıyor -- değişiklik yok")
            return 0
        if before:
            say(f"eski -smbios çifti değiştiriliyor: {smbios_summary(before)}")

    redefine(with_smbios(xml, args))

    after = virsh("dumpxml", a.name).stdout
    got, want = smbios_values_of(after), args[1::2]
    if got != want:
        die(f"tanım geri okundu ve beklenen -smbios çiftini taşımıyor (beklenen "
            f"{len(want)}, okunan {len(got)}). Tanım: virsh -c {URI} dumpxml {a.name}")
    if marked_before and marker_of(a.name) is None:
        die("işaret kayboldu -- tanım yeniden yazılırken <metadata> düştü")
    say(f"'{a.name}' tanımı yazıldı ve geri okundu")
    say(f"  işaret : {'duruyor' if marker_of(a.name) else 'yok (elle kurulmuş domain)'}")
    say(f"  ivshmem: {'duruyor' if 'mem-path' in after else 'yok'}")
    if args:
        say(f"  SMBIOS : {smbios_summary(got)}")
        say("  misafir bir sonraki açılışta bu tabloları görür; lisans durumu: "
            + self_cmd("guest", "--name", a.name, "status"))
    else:
        say("  SMBIOS : QEMU'nun kendi tabloları")
    return 0


def cmd_screenshot(a):
    if not domain_exists(a.name):
        die(f"'{a.name}' tanımlı değil")
    out = Path(a.out or (IMAGES / f"{a.name}-unattend" / "shots" /
                         f"{time.strftime('%H%M%S')}.png"))
    out.parent.mkdir(parents=True, exist_ok=True)
    if screenshot(a.name, out):
        print(out)
        return 0
    die("ekran görüntüsü alınamadı")


def cmd_autologon(a):
    """Set autologon on a guest that is already up.

    Separate from `build` because a round can get this far and no further, and
    re-running the whole install to retry a registry write is absurd.
    """
    if not agent_ping(a.name):
        die(f"'{a.name}' ajanı yanıt vermiyor")
    # Same gate as cmd_build's, and for the same measured reason: this
    # subcommand is reached most often from an unattended channel, where
    # input() raises instead of prompting.
    if not sys.stdin.isatty():
        if not a.user:
            die(f"kullanıcı adı sorulacak bir terminal yok. Bayrakla verin: "
                f"{self_cmd(*redacted_argv(), '--user', '<ad>')}")
        if not (a.password or a.password_file):
            die(f"parola sorulacak bir terminal yok. Dosyadan okutun: "
                f"{self_cmd(*redacted_argv(), '--password-file', '<yol>')}")
    user = a.user or input("misafir kullanıcı adı: ").strip()
    password = (Path(a.password_file).read_text(encoding="utf-8").strip()
                if a.password_file else
                a.password or getpass.getpass("misafir parolası: "))
    if not (user and password):
        die("kullanıcı adı ve parola gerekli")
    if not set_autologon(a.name, user, password):
        return 1
    say("autologon yazıldı -- etkisi bir sonraki açılışta görünür")
    say(f"  doğrulama: {self_cmd('guest', '--name', a.name, 'status')}")
    return 0


def report_system_nvme(address: str, note: dict[str, str]) -> None:
    """Say what is still on the drive, and that not wiping it was a decision.

    NO WIPE COMMAND IS PRINTED, AND THAT OVERTURNS AN EARLIER DECISION RATHER
    THAN FORGETTING IT. The precedent elsewhere in this tool -- measure the
    missing half, print the command, do not run it -- was written for
    installing a package, which is reversible. None of the three primitives a
    reader would reach for here has been measured on this machine, and they do
    not mean the same thing: `wipefs` clears signatures, `blkdiscard` goes at
    the whole namespace, `nvme format` can change the LBA size on the way. An
    unmeasured recipe is the one thing this workspace does not write down, and
    the cost of the wrong one on the wrong device cannot be taken back.

    IT REPORTS AN IDENTITY AND NOT AN ADDRESS, for the same reason the record
    holds one: by the time somebody reads this line and goes looking for the
    drive, the numbering may have moved. Model and serial survive that.
    """
    ident = " ".join(x for x in (note.get("model"), note.get("serial")) if x)
    say(f"sistem diski {address} üzerinde DURUYOR: "
        f"{ident or '(kimlik kaydı eksik)'}")
    say("  bu komut donanıma yazmadı -- disk domain'le birlikte serbest kaldı, "
        "içeriği olduğu gibi duruyor. Silinmemesi bilerekti.")
    say("  silmek istenirse bu kullanıcının kendi adımıdır: yalnız imzayı mı, "
        "bütün namespace'i mi, yoksa biçimlendirmeyi mi kastettiği farklı "
        "komutlar demek ve vfioctl bunların hiçbirini bu makinede ölçmedi.")


def cmd_eject(a):
    """Take the finished install media back out of a domain's drives.

    WHY THIS EXISTS AS A VERB. `build` attaches the answer-file ISO and, until
    now, nothing here ever took it out again -- measured: a domain still
    carried it long after its install had finished, and on this machine the
    Windows ISO in the same domain still held boot order 1. Those two together
    are a definition that re-runs an unattended Setup on the next start, and
    the answer file wipes DiskID 0. `nvme --attach` had to grow a typed
    confirmation because of exactly that state; this is the command that ends
    the state instead of warning about it.

    IT EJECTS THE MEDIUM, NOT THE DRIVE. The <disk device='cdrom'> element
    stays and loses its <source>, which is what "eject" means to libvirt and
    what keeps the change one line to undo. Removing the drive would renumber
    the SATA units under it, and a guest that has already been installed
    remembers drive letters.

    --drives REMOVES THEM ANYWAY, AND THE SENTENCE ABOVE IS WHY IT HAS A GUARD.
    The renumbering is about neighbours: with nothing else on the drives' bus
    there is no unit left to shift, which is the ordinary shape of mode 2 --
    the system disk is a passed-through NVMe controller, so the only SATA
    devices in the domain are these drives. bus_neighbours() asks exactly that
    and REFUSES rather than warns, because the damage would land inside the
    guest, where this tool can neither see it nor undo it.

    It requires --all, because a drive takes its medium with it and "the
    install ISO may go too" is the question --all exists to answer; one flag
    answering another's question is the shape this file avoids everywhere else.
    Reversal is still one <disk> block in `virsh edit`, and a later `build`
    writes its own drives regardless, so nothing here is one-way.

    MEASURED (2026-09-03). Mode 1 (win11-test, all three drives loaded): removed,
    rc=0, read-back found no drive left and the virtio system disk untouched.
    Mode 2 (win11-nvme): with all three gone the only <boot order> left was the
    NVMe hostdev's -- libvirt took that non-contiguous order without complaint,
    Secure Boot survived the redefine (status still "anahtarlı"), the guest
    booted (agent up 12s after start, card back on vfio-pci), and inside it
    Win32_CDROMDrive counted 0 with C: the only logical disk. The guard's own
    refusal arm was measured on synthetic definitions rather than a built one,
    because no mode this tool writes puts another disk on the drives' bus.

    IT DELETES NOTHING FROM DISK. The ISO files stay where they are -- the
    Windows one is the user's, and the rendered one belongs to `clean`, which
    owns removal. So a run of this command is reversible with `virsh edit`, and
    that is why it needs no confirmation of its own.

    THE DEFAULT IS THE ANSWER FILE ALONE, because that is the disc this tool
    put there and the only one that makes a start destructive by itself. The
    install ISO and virtio-win are the user's choice -- useful for a repair
    boot -- so they go only when --all asks for them.
    """
    if not domain_exists(a.name):
        die(f"'{a.name}' tanımlı değil")
    # The mark answers "is this domain ours"; editing someone else's definition
    # is not this tool's business even when the edit is harmless.
    guard(a.name, None)

    state = domain_state(a.name)
    if state != "shut off":
        die(f"'{a.name}' şu an '{state}' -- ortam yalnızca kapalı bir "
            f"domain'in kalıcı tanımından çıkarılır. Koşan misafirden çıkarmak "
            f"virsh'in işi: virsh -c {URI} change-media {a.name} <hedef> "
            f"--eject --live")

    xml = virsh("dumpxml", a.name).stdout
    media = cdrom_media(xml)
    drives = cdrom_drives(xml)

    # --drives takes the medium with it, and that is a different question from
    # the one --all answers, so it is not allowed to answer it silently.
    if a.drives and not a.all:
        die("--drives sürücüyü söker ve içindeki ortamı da birlikte götürür -- "
            "bu, --all'ın cevapladığı sorudur. İkisi birlikte: "
            + self_cmd("guest", "--name", a.name, "eject", "--all", "--drives"))

    if not media and not (a.drives and drives):
        say(f"'{a.name}': ortam taşıyan CD-ROM yok -- yapacak bir şey yok")
        if drives:
            say(f"  boş sürücüler duruyor ({', '.join(d for d, _, _, _ in drives)})"
                f"; onları da sökmek: "
                + self_cmd("guest", "--name", a.name, "eject", "--all",
                           "--drives"))
        return 0

    say(f"'{a.name}' CD-ROM'ları:")
    for dev, _, path, block in drives:
        mark = " [cevap dosyası]" if path and is_answer_file(path) else ""
        boot = CDROM_BOOT.search(block)
        order = f" (boot order {boot.group(1)})" if boot else ""
        say(f"  {dev}: {path or '(boş)'}{mark}{order}")

    targets = [m for m in media if a.all or is_answer_file(m[1])]
    if not targets and not a.drives:
        say("Cevap dosyası ISO'su takılı değil -- çıkarılacak bir şey yok.")
        say(f"  Kurulum ortamını da çıkarmak: "
            f"{self_cmd('guest', '--name', a.name, 'eject', '--all')}")
        return 0

    if a.drives:
        # THE GUARD, and it reads the definition rather than the mode: with no
        # other disk on the bus there is nothing left to renumber. Refusing is
        # right rather than warning, because the damage lands inside the guest
        # (drive letters) where this tool cannot see or undo it.
        buses = {bus for _, bus, _, _ in drives}
        neighbours = bus_neighbours(xml, buses)
        if neighbours:
            say(f"'{a.name}' sürücüleri sökülemez -- aynı veriyolunda başka "
                f"disk var:")
            for dev, bus in neighbours:
                say(f"  {dev} ({bus})")
            die("sürücüyü sökmek altındaki birimleri yeniden numaralar ve "
                "kurulmuş bir misafir sürücü harflerini hatırlar. Yalnız "
                "ortamı çıkarmak için --drives'sız koşun.")
        for dev, _, path, block in drives:
            xml = xml.replace(block, "", 1)
            boot = CDROM_BOOT.search(block)
            if boot:
                say(f"  {dev} boot order {boot.group(1)} taşıyordu -- sürücü "
                    f"gidiyor; firmware sıradaki girdiye geçer")
    else:
        for dev, path, boot, block in targets:
            xml = xml.replace(block, CDROM_SOURCE.sub("", block, count=1), 1)
            if boot:
                say(f"  {dev} boot order {boot} taşıyordu -- sürücü kalıyor ama "
                    f"boş; firmware sıradaki girdiye geçer")

    redefine(xml)

    # Read back rather than trust the define, the same way the other editors
    # here do: a define that silently kept the old source would leave the
    # domain armed while the output said it was disarmed.
    after = virsh("dumpxml", a.name).stdout
    if a.drives:
        still = cdrom_drives(after)
        if still:
            die("sökülemedi -- hâlâ CD-ROM sürücüsü var: "
                + ", ".join(d for d, _, _, _ in still))
        for dev, _, path, _ in drives:
            say(f"söküldü: {dev}" + (f" ← {path}" if path else " (boştu)"))
    else:
        left = {path for _, path, _, _ in cdrom_media(after)}
        for dev, path, _, _ in targets:
            if path in left:
                die(f"çıkarılamadı -- {dev} hâlâ {path} taşıyor")
            say(f"çıkarıldı: {dev} ← {path}")
    say(f"  işaret: {'duruyor' if marker_of(a.name) else 'YOK -- kaybolmuş'}")
    say(f"  ivshmem: {'duruyor' if 'mem-path' in after else 'yok'}")
    say("Dosyalar silinmedi; yalnız tanım değişti. Geri almak: "
        f"virsh -c {URI} edit {a.name}")
    if a.drives:
        say("  sürücü geri isteniyorsa bir <disk device='cdrom'> bloğu "
            "eklenir; yeni bir kurulum (build) zaten kendi sürücülerini yazar.")
    return 0


def confirm_undefine(a, address: str, note: dict[str, str], deliberate: str) -> None:
    """Ask before dropping the only definition that names a system on hardware.

    WHY THIS GATE EXISTS, AND WHY IT IS A QUESTION RATHER THAN A REFUSAL. The
    mark says this tool defined the domain; it does not say the domain is still
    disposable, and the premise that the two are the same broke the moment a
    guest this tool built was promoted to daily use. The whitelist could not
    see that -- `role="test-guest"` is a constant in the template, carried by
    every domain in every mode, so reading it re-derives the fact it already
    had (<built-by> is there) and separates nothing.

    What DOES separate them is already recorded: the system-disk record. In
    mode 1 the domain and the image are one object -- `clean` deletes both and
    that is the command's purpose. In mode 2 the domain is a handle to a system
    this tool did not put there and cannot put back; dropping it strands a
    bootable drive that nothing on the machine names any more, which is the
    state the comment in cmd_clean has always warned about.

    A refusal would be too strong for what was measured: the drive is untouched
    and the definition is reproducible (--adopt, then passthrough for the card),
    so the cost of the accident is a rebuild and not an install. It must simply
    not happen silently. The shape is deliberately the one system_nvme_target()
    already uses for the other path that faces a physical drive -- identity
    printed, EVET typed, a flag for the unattended run, a refusal with no tty.
    """
    ident = " ".join(x for x in (note.get("model"), note.get("serial")) if x)
    say(f"'{a.name}'in sistemi FİZİKSEL BİR DİSKTE: "
        f"{ident or '(kimlik kaydı eksik)'} @ {address}")
    say("  bu komut o diske YAZMAZ -- giden şey domain tanımı ve NVRAM'i, "
        "diskin içeriği olduğu gibi kalır.")
    say(f"  geri almak: {self_cmd('guest', '--name', a.name, 'build', '--adopt', '--system-nvme', address)}"
        f" -- kart da devrediliyorsa arkasından "
        f"{self_cmd('guest', '--name', a.name, 'passthrough')}")
    if not sys.stdin.isatty():
        die(f"onay sorulacak bir terminal yok. Bilerek isteniyorsa: {deliberate}")
    if input(f"  '{a.name}' tanımı kaldırılsın mı? Onaylamak için EVET yazın > "
             ).strip() != "EVET":
        die("onaylanmadı -- hiçbir şey yapılmadı.")


def cmd_clean(a, *, confirmed: bool = False):
    """Remove what this tool made for a domain, after asking when it must.

    `confirmed` is for the caller that has ALREADY put this drive's identity in
    front of the user in this same round -- build --force does, when the drive
    it is about to install onto is the one the existing domain boots from. It
    is a statement about a fact, not a re-reading of somebody else's flag: the
    lesson that split --confirm-wipe off from --yes is that a consent typed for
    one question must not answer a different one, and that lesson holds here.
    """
    disk = owned_image(a)
    guard(a.name, disk)

    # Read before removing. The record is the only place that says this guest's
    # operating system is on a controller, and `undefine` takes it away with
    # the domain -- after that the drive is a disk nobody can name.
    system = system_nvme_of(a.name) if domain_exists(a.name) else None

    # THE MARK DECIDED WHETHER WE MAY; THE RECORD DECIDES WHETHER WE ASK. Both
    # subcommands that reach here carry the flag, so the printed hint resolves
    # whichever one is running (K20) -- and it is the same question in both,
    # which is what keeps one flag honest across two parsers.
    if system and not confirmed and not getattr(a, "confirm_undefine", False):
        confirm_undefine(a, *system,
                         deliberate=self_cmd(*redacted_argv(),
                                             "--confirm-undefine"))

    if domain_exists(a.name):
        if domain_state(a.name) != "shut off":
            virsh("destroy", a.name, check=False, capture=False)
        # --nvram or the per-domain VARS file outlives the domain and the next
        # define inherits a boot order pointing at a disk that no longer exists.
        virsh("undefine", a.name, "--nvram", check=False, capture=False)
        say(f"domain kaldırıldı: {a.name}")

    if disk is not None and disk.exists():
        disk.unlink()
        say(f"disk silindi: {disk}")

    workdir = IMAGES / f"{a.name}-unattend"
    if workdir.exists():
        shutil.rmtree(workdir)
        say(f"çalışma dizini silindi: {workdir}")

    if system:
        report_system_nvme(*system)
    return 0


# --------------------------------------------------------------------------- #

def main(argv: list[str] | None = None) -> int:
    """The guest side's subcommands, parsed. NOT AN ENTRY POINT ANY MORE.

    It is reached as `vfioctl guest ...` and nowhere else: one job, one runnable
    name (K15). This file kept its own `__main__` while the guest side was being
    built, which is why prog= has to be spelled out -- argparse would otherwise
    name the program after this file and print help nobody can copy.
    """
    p = build_parser()
    a = p.parse_args(argv)

    # THE SEARCH IS THE INSTALLING ROUND'S, AND SO IS ITS REFUSAL. An adopting
    # round attaches no media at all, so "no Windows ISO on this machine" says
    # nothing about whether it can run -- dying here would refuse a round whose
    # whole point is that the install already happened somewhere else.
    if getattr(a, "win_iso", None) == "" and not getattr(a, "adopt", False):
        found = sorted(Path.home().glob("İndirilenler/*windows*11*.iso"))
        if not found:
            die("Windows ISO'su bulunamadı, --win-iso ile ver")
        a.win_iso = str(found[-1])

    return a.func(a)


def build_parser() -> argparse.ArgumentParser:
    """The guest side's parser, built and not run.

    Separate from main() so that `vfioctl schema` can walk the same object the
    command line is parsed with (D1) -- a second description of the flags would
    be a second answer, and the copy nobody runs is the one that drifts.
    """
    if str(HERE.parent) not in sys.path:
        sys.path.insert(0, str(HERE.parent))
    from core import provenance

    p = argparse.ArgumentParser(
        prog="vfioctl guest",
        description="Windows misafirini gözetimsiz kur (autounattend.xml turu)",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        # The header above is written for a reader in a clone, where ./vfioctl
        # is the invocation. It is also this subcommand's help text, and a
        # printed command that does not resolve closes the diagnosis path it
        # was there to open (K20) -- so the name is resolved on the way out,
        # here, where the docstring becomes output and nowhere else.
        epilog=provenance.rewrite(__doc__ or ""),
    )
    p.add_argument("--name", default=DEFAULT_NAME, type=domain_name,
                   help=f"domain adı (varsayılan: {DEFAULT_NAME})")
    # No argparse default: an explicitly given --disk has to stay
    # distinguishable from an absent one, because mode 2 refuses the
    # combination and `clean` asks the domain before falling back. The
    # fallback itself is default_disk(--name), resolved in owned_image() and
    # cmd_build.
    p.add_argument("--disk", default="",
                   help=f"sistem diski imajı (varsayılan: {IMAGES}/<ad>.qcow2; "
                        f"domain tanımlıysa önce onunki sorulur)")

    sub = p.add_subparsers(dest="cmd", required=True)

    b = sub.add_parser("build", help="baştan sona bir tur koş")
    b.add_argument("--win-iso", default="", help="Windows kurulum ISO'su")
    b.add_argument("--virtio-iso", default=str(DEFAULT_VIRTIO_ISO))
    b.add_argument("--size", default="",
                   help=f"qcow2 boyutu (varsayılan: {DEFAULT_SIZE}; "
                        f"--system-nvme ile birlikte verilemez)")
    b.add_argument("--system-nvme", metavar="PCI", default="",
                   help="sistem diski qcow2 değil bu NVMe denetleyicisi olsun "
                        "(kip 2; --disk ve --size ile birlikte verilmez)")
    # NOT a subcommand of its own, and the reason is the same one that keeps
    # `nvme --attach` from re-deriving K14: a second code path that defines a
    # domain is a second answer, and the one that drifts is the one nobody
    # reads until it defines a domain wrongly.
    b.add_argument("--adopt", action="store_true",
                   help="--system-nvme'deki diskte zaten kurulu bir sistem "
                        "var: domain'i onun etrafında tanımla, kurma "
                        "(ortam takılmaz, misafir başlatılmaz, diske yazılmaz)")
    # The bounds live in guard_resources, not here: argparse would only be able
    # to say "out of range", and the ceiling is not knowable until the machine
    # is read. What the help owes the reader is which way each bound points.
    b.add_argument("--memory", type=int, default=8192,
                   help="MiB (en az 4096 -- Windows 11'in tabanı; üst sınır "
                        "makinenin RAM'i eksi host'a ayrılan pay, aşarsa "
                        "reddedilir -- aralığı `vfioctl doctor` yazar)")
    b.add_argument("--vcpu", type=int, default=8,
                   help="çift ve en az 2 (şablonun topolojisi threads=2 ile "
                        "cores=vcpu/2 eşleştiriyor)")
    b.add_argument("--locale", default="tr-TR")
    b.add_argument("--timezone", default="Turkey Standard Time")
    b.add_argument("--image-name", default=DEFAULT_IMAGE_NAME,
                   help="kurulacak sürümün ISO'daki adı (NAME); geçerli "
                        "değerler: guest images --win-iso <iso>. Disk "
                        "silinmeden önce ISO'ya karşı denetlenir")
    b.add_argument("--hostname", default="")
    b.add_argument("--user", default="")
    b.add_argument("--password", default="",
                   help="verilmezse sorulur (kabuk geçmişine düşmesin)")
    b.add_argument("--password-file", default="",
                   help="parolayı dosyadan oku -- ps çıktısına düşmez")
    b.add_argument("--enter-seconds", type=int, default=15,
                   help="CD istemi için kaç sn ENTER gönderilsin (ölçüldü: "
                        "istem ~9,8 sn'de kapanıyor; fazlası Setup'ın İptal "
                        "düğmesine basma riski)")
    b.add_argument("--timeout", type=int, default=45, help="dakika")
    b.add_argument("--force", action="store_true",
                   help="tanımlıysa önce temizle")
    b.add_argument("--setup", action="store_true",
                   help="tur bitince misafir betiklerini de sür")
    # NOT --yes, and the collision is the reason. `setup` has a --yes that means
    # "hand the card over from inside the desktop anyway", and confirm_plain_vt
    # reads it off the same namespace when `build --setup` drives the guest
    # side. One flag would have carried two unrelated consents, and the one it
    # was not typed for is the one nobody would notice granting.
    b.add_argument("--confirm-wipe", action="store_true",
                   help="--system-nvme'nin disk onayını sorma "
                        "(yalnız diski kapsar; düz VT onayı ayrıdır)")
    # Same question as `clean`'s, and that is why one name serves both: the
    # trap this workspace paid for was a flag whose meaning CHANGED when a
    # second subcommand read it. Here --force runs cmd_clean outright, so the
    # flag answers the identical question in both parsers.
    b.add_argument("--confirm-undefine", action="store_true",
                   help="sistemi fiziksel diskte olan bir domain'in tanımı "
                        "kaldırılırken onay sorma (yalnız tanımı kapsar; "
                        "diske hiçbir kipte yazmaz)")
    b.add_argument("--gpu-name", default="",
                   help="VDD'nin render edeceği bağdaştırıcı (boşsa misafirde keşfedilir)")
    # DEFAULT off, AND THAT IS A DECISION RATHER THAN CAUTION FOR ITS OWN SAKE.
    # Enrolling needs virt-firmware, which this project does not otherwise
    # depend on; a default-on flag would turn `build` into a command that fails
    # on a machine where everything else is present. The other way out --
    # default on, skip quietly when the tool is missing -- is the silent
    # failure this whole feature was written to close, arriving through the
    # front door. So the flag is opt-in and its absence changes nothing.
    #
    # BooleanOptionalAction gives --no-secure-boot for free, which is worth
    # having even though it is today's default: a round that means "no keys" on
    # purpose can say so, and the help text prints the default either way.
    b.add_argument("--secure-boot", action=argparse.BooleanOptionalAction,
                   default=False,
                   help="tanımdan sonra varstore'a Microsoft anahtarlarını kur "
                        f"({SB_TOOL} gerekir; misafir zorlayıcı Secure Boot "
                        f"ile açılır)")
    # Opt-in for the same shape of reason: the round asks root for the serial
    # and the uuid, and a default that prompts for a password on every build
    # -- or, worse, leaves the two fields out quietly when it cannot -- is the
    # wrong default. Absent, the guest carries QEMU's tables as it always has.
    b.add_argument("--host-smbios", action=argparse.BooleanOptionalAction,
                   default=False,
                   help="host'un SMBIOS type 0/1 tablolarını (BIOS; üretici, "
                        "ürün, seri, UUID) misafire yaz -- Windows bu makinenin "
                        "lisansıyla etkinleşir. Seri/UUID sudo ile okunur ve "
                        "yalnız domain tanımına gider")
    # Opt-in, same shape of reason as the two above: a stripping round runs a
    # DISM-heavy specialize pass that adds minutes to the install, edits the
    # Default user hive, and turns off three reputation-based protections. None
    # of that should be the default; absent, the guest installs exactly as it
    # did before this flag existed. What it does is measured, not claimed --
    # every step logs a JSON line the round reads back (report_debloat).
    b.add_argument("--debloat", action=argparse.BooleanOptionalAction,
                   default=False,
                   help="kurulum anında önyüklü uygulama kataloğunu kaldır, "
                        "telemetriyi kıs, "
                        "SmartScreen/SAC'ı kapat ve cihaz şifrelemesini engelle "
                        "(specialize pass'inde; kurulum uzar). Defender'ın "
                        "kendisi için --disable-defender gerekir")
    # A SEPARATE FLAG, AND IT CHANGES THE INSTALLER, NOT JUST A PASS. Defender
    # cannot be turned off from a running Windows (Tamper Protection, measured),
    # so the only way is to apply the image ourselves in WinPE and edit the
    # offline hive first -- which replaces Setup's <ImageInstall> with
    # pe-install.cmd. That is a bigger blast radius than --debloat, so it is its
    # own opt-in rather than folded in. Composes with --debloat (apps/telemetry
    # in specialize) and with --secure-boot / --host-smbios.
    b.add_argument("--disable-defender", action=argparse.BooleanOptionalAction,
                   default=False,
                   help="Windows Defender'ı kapat -- imajı Setup yerine vfioctl "
                        "WinPE'de uygular ve offline kovanda kapatır (mecburen; "
                        "çalışan Windows'ta Tamper Protection engelliyor)")
    b.set_defaults(func=cmd_build)

    s = sub.add_parser("status", help="domain ve ajan durumu")
    s.add_argument("--json", action="store_true",
                   help="makinece okunur çıktı (sözleşme: docs/JSON.md)")
    s.set_defaults(func=cmd_status)

    sb = sub.add_parser("secureboot",
                        help="var olan bir domain'in varstore'una anahtarları "
                             "kur (onarım yolu)")
    sb.add_argument("--yes", action="store_true",
                    help="BitLocker uyarısının onayını sorma")
    sb.set_defaults(func=cmd_secureboot)

    sm = sub.add_parser("smbios",
                        help="var olan bir domain'e host'un SMBIOS kimliğini "
                             "yaz (misafir kapalı olmalı; --off kaldırır)")
    sm.add_argument("--off", action="store_true",
                    help="-smbios çiftini kaldır; misafir QEMU'nun tablolarına "
                         "döner")
    sm.set_defaults(func=cmd_smbios)

    sc = sub.add_parser("screenshot", help="ekran görüntüsü al")
    sc.add_argument("--out", default="")
    sc.set_defaults(func=cmd_screenshot)

    db = sub.add_parser("debloat",
                        help="son --debloat turunun raporunu misafirden yeniden "
                             "oku (ajan gerekir)")
    db.set_defaults(func=lambda a: report_debloat(a.name)
                    if agent_ping(a.name)
                    else die(f"'{a.name}' ajanı yanıt vermiyor"))

    al = sub.add_parser("autologon", help="konsol oturumunu aç (ajan gerekir)")
    al.add_argument("--user", default="")
    al.add_argument("--password", default="")
    al.add_argument("--password-file", default="")
    al.set_defaults(func=cmd_autologon)

    st = sub.add_parser("setup", help="misafir betiklerini sür (VDD, LG, ekran)")
    st.add_argument("--gpu-name", default="",
                    help="VDD'nin render edeceği bağdaştırıcı (boşsa misafirde keşfedilir)")
    st.add_argument("--start", action="store_true",
                    help="domain kapalıysa başlat ve ajanı bekle (kartlı tur: düz VT)")
    st.add_argument("--timeout", type=int, default=15,
                    help="ajan için dakika (varsayılan 15)")
    st.add_argument("--yes", action="store_true",
                    help="düz VT uyarısını sorma")
    st.set_defaults(func=lambda a: guest_setup(a, a.name))

    im = sub.add_parser("images",
                        help="Windows ISO'sundaki imajları listele "
                             "(build --image-name'in değerleri)")
    im.add_argument("--win-iso", required=True, help="Windows kurulum ISO'su")
    im.add_argument("--json", action="store_true",
                    help="makinece okunur çıktı (sözleşme: docs/JSON.md)")
    im.set_defaults(func=cmd_images)

    u = sub.add_parser("usb", help="koşan misafire USB aygıtı ödünç ver / geri al")
    u.add_argument("--attach", metavar="VENDOR:PRODUCT", default="",
                   help="aygıtı koşan misafire ver (ör. 8087:0032)")
    u.add_argument("--detach", metavar="VENDOR:PRODUCT", default="",
                   help="aygıtı host'a geri al")
    u.add_argument("--json", action="store_true",
                   help="durum tablosunu makinece okunur ver "
                        "(sözleşme: docs/JSON.md)")
    u.set_defaults(func=cmd_usb)

    nv = sub.add_parser("nvme",
                        help="NVMe denetleyicisini domain'e ver ya da geri al")
    nv.add_argument("--attach", metavar="PCI", default="",
                    help="devredilecek denetleyicinin PCI adresi (0000:02:00.0)")
    nv.add_argument("--detach", metavar="PCI", default="",
                    help="domain'den çıkarılacak denetleyicinin PCI adresi")
    nv.add_argument("--confirm-unattended", action="store_true",
                    help="cevap dosyası ISO'su takılıyken de ekle "
                         "(terminalsiz koşu için; EVET sorusunun yerine geçer)")
    nv.set_defaults(func=cmd_nvme)

    ej = sub.add_parser("eject",
                        help="biten kurulum ortamını sürücülerden çıkar")
    ej.add_argument("--all", action="store_true",
                    help="cevap dosyasıyla birlikte kurulum ISO'sunu ve "
                         "virtio-win'i de çıkar")
    ej.add_argument("--drives", action="store_true",
                    help="boşaltmakla kalma, CD-ROM sürücülerini de sök "
                         "(--all ile birlikte verilir; aynı veriyolunda başka "
                         "disk varsa reddedilir)")
    ej.set_defaults(func=cmd_eject)

    pt = sub.add_parser("passthrough", help="kartı domain'e ver ya da geri al")
    pt.add_argument("--off", action="store_true", help="kartı domain'den çıkar")
    pt.add_argument("--profile", default=None,
                    help="DMI ile seçmek yerine adı verilen profili kullan")
    pt.set_defaults(func=cmd_passthrough)

    c = sub.add_parser("clean", help="domain + disk + çalışma dizini sil")
    c.add_argument("--confirm-undefine", action="store_true",
                   help="sistemi fiziksel diskte olan bir domain'in tanımı "
                        "kaldırılırken onay sorma (yalnız tanımı kapsar; "
                        "diske hiçbir kipte yazmaz)")
    c.set_defaults(func=cmd_clean)

    return p
