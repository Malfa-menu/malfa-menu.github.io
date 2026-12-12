#!/bin/bash
# Malfa HR on PythonAnywhere (free account works). Run once from a PythonAnywhere Bash console,
# AFTER creating the web app (Web tab > Add a new web app > Manual configuration > Python 3.12):
#
#   bash ~/malfa-hr/deploy/pythonanywhere.sh           # with the sample data, to try it out
#   bash ~/malfa-hr/deploy/pythonanywhere.sh --clean   # empty system; prints the first admin login
#
# Updating later:  cd ~/malfa-hr && git pull && touch /var/www/$(whoami)_pythonanywhere_com_wsgi.py
set -e
APP="$HOME/malfa-hr"
DATA="$HOME/malfa-data"
WSGI="/var/www/$(whoami)_pythonanywhere_com_wsgi.py"
PY="$(command -v python3.12 || command -v python3.13 || command -v python3)"

if [ ! -f "$WSGI" ]; then
  echo "Create the web app first: Web tab > Add a new web app > Manual configuration > Python 3.12"
  exit 1
fi

if [ "$1" = "--clean" ] && [ -d "$DATA" ]; then
  mv "$DATA" "$DATA-old-$(date +%Y%m%d%H%M%S)"
  echo "Previous data kept in $DATA-old-*"
fi
mkdir -p "$DATA"
chmod 700 "$DATA"
export MALFA_DATA_DIR="$DATA" MALFA_SQLITE_JOURNAL=DELETE

if [ "$1" != "--clean" ] && [ ! -f "$DATA/malfa_hr.sqlite3" ]; then
  "$PY" "$APP/run.py" demo
fi
"$PY" - <<PYEOF
import sys
sys.path.insert(0, "$APP")
from malfa_hr import db, server
db.init()
server.ensure_admin()
PYEOF

cat > "$WSGI" <<PYEOF
import os
import sys

os.environ["MALFA_DATA_DIR"] = "$DATA"
os.environ["MALFA_SQLITE_JOURNAL"] = "DELETE"
sys.path.insert(0, "$APP")

from malfa_hr.wsgi import application  # noqa: E402,F401
PYEOF
touch "$WSGI"

echo
echo "Done."
echo "  Employee site: https://$(whoami).pythonanywhere.com"
echo "  Dashboard:     https://$(whoami).pythonanywhere.com/admin"
echo "  ZK device (ADMS): server $(whoami).pythonanywhere.com, port 80, HTTPS off"
