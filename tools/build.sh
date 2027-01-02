#!/bin/sh
# Tests, then builds build/x86_64 and build/aarch64 (a Raspberry Pi 5, whose libraries it borrows).
set -eu
cd "$(dirname "$0")/.."; export PATH=$HOME/.blood/bin:$PATH BLOOD_CPU=generic; C=$HOME/.cache/lava; mkdir -p build "$C/arm"
if [ -f tools/house.env ]; then . tools/house.env; fi   # HOST, to borrow its libraries: see tools/house.env.example
[ -e "$C/arm/lib" ] || { ssh "$HOST" 'cd / && ls -d usr/lib/ld-linux-aarch64.so.1 usr/lib/aarch64-linux-gnu/*crt[1in].o usr/lib/aarch64-linux-gnu/lib[cm].so* usr/lib/aarch64-linux-gnu/lib[cm]*nonshared.a usr/lib/aarch64-linux-gnu/libmvec.so.1 usr/lib/aarch64-linux-gnu/libgcc_s.so.1 usr/lib/aarch64-linux-gnu/libpthread.a usr/lib/aarch64-linux-gnu/libdl.a usr/lib/aarch64-linux-gnu/ld-linux-aarch64.so.1 usr/lib/gcc/aarch64-linux-gnu/*/crt*.o usr/lib/gcc/aarch64-linux-gnu/*/libgcc* 2>/dev/null | tar -T - -ch' | tar -C "$C/arm" -x; ln -s usr/lib "$C/arm/lib"; }
printf '#!/bin/sh\nexec clang -fuse-ld=lld --target=aarch64-linux-gnu --sysroot=%s "$@"\n' "$C/arm" > "$C/cc-arm"; chmod +x "$C/cc-arm"
blood check; blood test
blood build --opt s -o build/x86_64 & x=$!
BLOOD_CC=$C/cc-arm blood --db "$C/db-arm" build --opt s --target linux-arm64 -o build/aarch64; wait $x
