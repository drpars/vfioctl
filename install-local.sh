#!/usr/bin/env bash
# install-local.sh -- build this checkout into a package, install it, and check
# what the installed code would write.
#
#     ./install-local.sh            # build + install HEAD, skip if already installed
#     ./install-local.sh --force    # rebuild and reinstall even if the version matches
#
# WHY A SCRIPT WHEN `makepkg -si` IS ONE COMMAND. The command is one line; what
# it leaves unasked is the part that went wrong here before:
#
#   * A DIRTY TREE IS REFUSED. pkgver names HEAD (r<count>.g<sha>) but package()
#     copies the working tree (PKGBUILD: "git picks the names, the working tree
#     supplies the bytes"), so an uncommitted edit installs under a version that
#     does not contain it. The PKGBUILD only warns; this refuses.
#   * THE INSTALL IS READ BACK. `pacman -Q vfioctl` has to name the version that
#     was built, or the script fails -- a pacman that installed nothing still
#     lets a pipeline go on.
#   * install --check RUNS AGAINST THE INSTALLED CODE. Its verdict is about what
#     the installed tool would write to /etc, and a clone-side check measured
#     the wrong code once (2026-08-17: the installed package would have written
#     two udev rules back to their address-based form). It only reads; writing
#     /etc stays `vfioctl install`, asked for by name.
#   * THE CHECK REPORTS, IT DOES NOT FAIL THE RUN. The script is also the
#     first-install path (README), and on a first install /etc is empty, so the
#     check differs by definition; on a machine no profile covers it has nothing
#     to compare and `install` would not run there anyway. Both used to end in
#     rc=1 under "the installed code would write /etc differently -- run
#     vfioctl install", a wrong next step for the second. The check's own lines
#     say what differs; the script's rc says whether the package went in.
#
# Missing runtime dependencies (depends= in the PKGBUILD) are installed by
# makepkg -s, as the README's earlier `makepkg -si` did, and pacman asks for
# them itself: no --noconfirm there, because those are packages this script
# did not build.
#   * OLD PACKAGES DO NOT PILE UP. makepkg leaves every build in the checkout;
#     the two newest are kept, the newer to install and the older to go back to.
#
# Only the main package is installed. The -debug split package that makepkg
# builds alongside carries nothing a user runs.
#
# NOT A HOOK, DELIBERATELY. Installing needs root, and through sudo's askpass
# that is a confirmation window per run. A post-commit hook would open one on
# every commit, including the ones that are not meant to be installed.

set -euo pipefail

here=$(cd "$(dirname "$(readlink -f "$0")")" && pwd)
cd "$here"

force=0
for arg in "$@"; do
	case $arg in
	--force) force=1 ;;
	-h | --help)
		sed -n '2,6p' "$0" | sed 's/^# \{0,1\}//'
		exit 0
		;;
	*)
		echo "HATA: bilinmeyen argüman: $arg (yalnız --force)" >&2
		exit 2
		;;
	esac
done

for tool in git makepkg pacman sudo; do
	if ! command -v "$tool" >/dev/null; then
		echo "HATA: '$tool' bulunamadı" >&2
		exit 1
	fi
done

# Tracked files only: package() ships `git ls-files`, so an untracked file
# cannot reach the package and is no reason to refuse.
dirty=$(git status --porcelain --untracked-files=no)
if [[ -n $dirty ]]; then
	echo "HATA: commit edilmemiş değişiklik var -- paket HEAD'in sürümünü taşır" >&2
	echo "ama içeriği çalışma ağacından alır, ikisi ayrışırdı:" >&2
	printf '%s\n' "$dirty" >&2
	exit 1
fi

# The package file names come from makepkg itself, so the version formula
# stays written once, in the PKGBUILD (and its mirror in core/provenance.py).
mapfile -t built < <(makepkg --packagelist)
pkgfile=""
for f in "${built[@]}"; do
	case ${f##*/} in
	vfioctl-debug-*) ;;
	vfioctl-*) pkgfile=$f ;;
	esac
done
if [[ -z $pkgfile ]]; then
	echo "HATA: makepkg --packagelist ana paketi adlandırmadı" >&2
	exit 1
fi
want=${pkgfile##*/vfioctl-}
want=${want%-any.pkg.tar.*}
have=$(pacman -Q vfioctl 2>/dev/null | awk '{print $2}') || have=""

echo "HEAD   : $(git log --oneline -1)"
echo "kurulu : ${have:-(yok)}"
echo "hedef  : $want"

if [[ $have == "$want" && $force -eq 0 ]]; then
	echo "Zaten kurulu -- derleme atlandı (yeniden kurmak için --force)."
else
	makepkg -sfc
	if [[ ! -f $pkgfile ]]; then
		echo "HATA: makepkg bitti ama $pkgfile yok" >&2
		exit 1
	fi
	# --noconfirm: this script is the confirmation, and sudo's askpass window
	# is the one the user answers. Without it pacman asks on a tty this
	# script may not have, and dies.
	sudo pacman -U --noconfirm "$pkgfile"
	have=$(pacman -Q vfioctl 2>/dev/null | awk '{print $2}') || have=""
	if [[ $have != "$want" ]]; then
		echo "HATA: kurulum sonrası pacman '${have:-(yok)}' diyor, beklenen '$want'" >&2
		exit 1
	fi
	echo "Kuruldu: vfioctl $have"
fi

# Keep the two newest of each kind (main, debug); the rest are history.
for prefix in vfioctl-r vfioctl-debug-r; do
	mapfile -t old < <(
		find "$here" -maxdepth 1 -name "${prefix}*-any.pkg.tar.*" -printf '%T@ %p\n' |
			sort -rn | tail -n +3 | cut -d' ' -f2-
	)
	if ((${#old[@]})); then
		rm -f -- "${old[@]}"
		echo "${#old[@]} eski paket silindi (${prefix%-r})"
	fi
done

echo
echo "== vfioctl install --check (kurulu kod, yalnız okur) =="
set +e
/usr/bin/vfioctl install --check
check_rc=$?
set -e
if ((check_rc != 0)); then
	echo
	echo "Paket kuruldu; yukarıdaki fark host tarafının (/etc) durumu, paketin değil."
	echo "İlk kurulumda beklenir. Sıradaki adım: vfioctl doctor"
fi
exit 0
