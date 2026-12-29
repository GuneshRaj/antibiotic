#!/bin/sh
# Makes the small C library folder Blood needs to build Lambda programs on a Mac, or for the other
# processor on Linux. Needs Zig 0.14 or newer: `brew install zig` or `pip install ziglang`.
#
#   tools/musl-sysroot.sh arm64 ~/.abx/musl-arm64
#   export BLOOD_MUSL_SYSROOT=~/.abx/musl-arm64
#   abx build --target lambda --arch arm64
set -eu
arch=${1:?"which processor: arm64 or x64"}
out=${2:?"where to put it"}
case $arch in
  arm64) cpu=aarch64 ;;
  x64) cpu=x86_64 ;;
  *) echo "the processor must be arm64 or x64" >&2; exit 2 ;;
esac
if command -v zig >/dev/null 2>&1; then zig=zig
elif python3 -c 'import ziglang' 2>/dev/null; then zig="python3 -m ziglang"
else echo "Zig is missing: brew install zig" >&2; exit 1; fi

tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
echo 'int main(void) { return 0; }' > "$tmp/t.c"
ZIG_GLOBAL_CACHE_DIR="$tmp/cache" $zig cc -target "$cpu-linux-musl" -static "$tmp/t.c" -o "$tmp/t" >/dev/null 2>&1
lib="$out/usr/lib/$cpu-linux-musl"
mkdir -p "$lib"
for f in crt1.o rcrt1.o Scrt1.o crti.o crtn.o libc.a; do
  found=$(find "$tmp/cache" -name "$f" | head -1)
  if [ -n "$found" ]; then cp "$found" "$lib/$f"; fi
done
# Newer Zig keeps parts of the C library in two archives of its own; fold them into libc.a.
mkdir "$tmp/parts"
n=0
find "$tmp/cache" -name 'libzigc.a' -o -name 'libcompiler_rt.a' > "$tmp/extra"
while read -r a; do
  n=$((n + 1)); mkdir "$tmp/parts/$n"
  (cd "$tmp/parts/$n" && $zig ar x "$a" && for o in *; do mv "$o" "abx-$n-$(basename "$o")"; done)
  chmod u+rw "$tmp/parts/$n"/*
  $zig ar q "$lib/libc.a" "$tmp/parts/$n"/*
done < "$tmp/extra"
$zig ranlib "$lib/libc.a"

# Current Zig folds these into libc.a and leaves them out; Blood still looks for them. musl needs
# nothing from them, so an empty object and an archive holding one are enough.
echo > "$tmp/empty.c"
$zig cc -target "$cpu-linux-musl" -c "$tmp/empty.c" -o "$tmp/empty.o"
for f in crti.o crtn.o; do [ -f "$lib/$f" ] || cp "$tmp/empty.o" "$lib/$f"; done
[ -f "$lib/libm.a" ] || $zig ar rcs "$lib/libm.a" "$tmp/empty.o"
for f in crt1.o libc.a; do [ -f "$lib/$f" ] || { echo "Zig did not produce $f" >&2; exit 1; }; done
echo "made $out"
