#!/usr/bin/env bash
# Load the generated CSVs into one database. Usage: load.sh CSV_DIR DBNAME [psql connection args...]
set -euo pipefail
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
csv="$1"; db="$2"; shift 2
P=(psql "$@" -v ON_ERROR_STOP=1 -q)
"${P[@]}" -d postgres -c "drop database if exists $db" -c "create database $db"
"${P[@]}" -d "$db" -f "$here/schema.sql"
for t in acct loc itm oh ol shp ar cd; do
  "${P[@]}" -d "$db" -c "\\copy erp.$t from '$csv/$t.csv' with (format csv, header true)"
done
"${P[@]}" -d "$db" -c "analyze"
