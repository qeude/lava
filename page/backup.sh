#!/bin/bash
# One backup of DIR into FILE: everything Lava keeps, encrypted. The password comes on the standard input. Prints its size in bytes.
# To open one:  openssl enc -d -aes-256-cbc -pbkdf2 -iter 600000 -in FILE | tar -xz -C EMPTY_DIR
set -e -o pipefail; umask 077; D=$(realpath "$1"); mkdir -p "$D/backups"; F=$2; T=$(mktemp -d "$D/backups/.now-XXXXXX"); trap 'rm -rf -- "$T" "$F.part"' EXIT; exec 3<&0
# The history is copied as SQLite does it, so that the copy is whole while Lava goes on writing.
python3 -I - "$D/home-assistant_v2.db" "$T/home-assistant_v2.db" 3<&- <<'P'
import sqlite3,sys
a=sqlite3.connect(f'file:{sys.argv[1]}?mode=ro',uri=True,timeout=60); b=sqlite3.connect(sys.argv[2]); a.backup(b); b.close()
P
# 1: a file changed while it was read. They are replaced whole, so what was read is good.
if [ -d "$D/cache" ]; then find "$D/cache" -type f -mtime +30 -delete; fi
{ tar -C "$D" --exclude=./backups --exclude=./cache --exclude='./home-assistant_v2.db*' -cf - . -C "$T" home-assistant_v2.db 3<&- || [ $? = 1 ]; } | gzip 3<&- | openssl enc -aes-256-cbc -pbkdf2 -iter 600000 -salt -pass fd:3 -out "$F.part"
mv "$F.part" "$F"; stat -c %s "$F"
