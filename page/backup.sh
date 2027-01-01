#!/bin/bash
# One backup of DIR: everything Lava keeps, encrypted.           backup.sh DIR FILE.tar.gz.enc
#   FILE gets a mark in its name, FILE.MARK.tar.gz.enc, which says whether it was changed since. Prints its size in bytes, then its path.
# To open one in an empty DIR, once its mark is checked:         backup.sh open FILE DIR [unmarked]
#   `unmarked` opens one that was made before there were marks: nothing then says whether it is as Lava wrote it.
# The password comes on the standard input. Without this script, and without the check:
#   openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -in FILE | tar -xz -C EMPTY_DIR
set -e -o pipefail; umask 077
# The mark: HMAC-SHA256 of the dated name and of the encrypted file, with a key of its own made from the password. 128 bits of it, in hexadecimal.
mark() { python3 -I - "$1" "$2" 3< <(printf %s "$P") <<'P'
import hashlib,hmac,os,sys
word=os.fdopen(3,'rb').readline().rstrip(b'\n'); f=open(sys.argv[1],'rb'); head=f.read(16)
m=hmac.new(hashlib.pbkdf2_hmac('sha256',word,b'lava backup mark'+head[8:],600000),sys.argv[2].encode()+b'\0'+head,'sha256')
while x:=f.read(1<<20): m.update(x)
print(m.hexdigest()[:32])
P
}
if [ "$1" = open ]; then
  F=$2 O=$3; if [ -t 0 ]; then read -rsp 'Password: ' P; echo >&2; else P=$(cat); fi
  mkdir -p "$O"; [ -z "$(ls -A "$O")" ] || { echo "$O is not empty" >&2; exit 1; }
  if [[ ${F##*/} =~ ^(Lava_[0-9._-]*[0-9])\.([0-9a-f]{32})([^0-9a-f].*)?$ ]]; then
    N=${BASH_REMATCH[1]} M=${BASH_REMATCH[2]}
    [ "$(mark "$F" "$N")" = "$M" ] || { echo "wrong password, or this file is not as Lava wrote it: nothing was opened" >&2; exit 1; }
  elif [ "$4" != unmarked ]; then echo "this file has no mark: it is older than them, or somebody took it away. To open it all the same, add the word: unmarked" >&2; exit 1; fi
  openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -pass fd:3 -in "$F" 3< <(printf '%s\n' "$P") | tar -xz -C "$O"; exit
fi
P=$(cat); D=$(realpath "$1"); mkdir -p "$D/backups"; F=$2
# What a backup that was killed left: one runs at a time.
rm -rf -- "$D"/backups/.now-*; rm -f -- "${F%/*}"/Lava_*.part
T=$(mktemp -d "$D/backups/.now-XXXXXX"); trap 'rm -rf -- "$T" "$F.part"' EXIT
# The history is copied as SQLite does it, so that the copy is whole while Lava goes on writing.
python3 -I - "$D/home-assistant_v2.db" "$T/home-assistant_v2.db" <<'P'
import sqlite3,sys
a=sqlite3.connect(f'file:{sys.argv[1]}?mode=ro',uri=True,timeout=60); b=sqlite3.connect(sys.argv[2]); a.backup(b); b.close()
P
# 1: a file changed while it was read. They are replaced whole, so what was read is good.
if [ -d "$D/cache" ]; then find "$D/cache" -type f -mtime +30 -delete; fi
{ tar -C "$D" --exclude=./backups --exclude=./cache --exclude='./home-assistant_v2.db*' -cf - . -C "$T" home-assistant_v2.db || [ $? = 1 ]; } | gzip | openssl enc -aes-256-cbc -pbkdf2 -iter 600000 -salt -pass fd:3 -out "$F.part" 3< <(printf '%s\n' "$P")
N=${F##*/}; N=${N%.tar.gz.enc}; M=$(mark "$F.part" "$N"); [ ${#M} = 32 ]; E=${F%.tar.gz.enc}.$M.tar.gz.enc
mv "$F.part" "$E"; echo "$(stat -c %s "$E") $E"
