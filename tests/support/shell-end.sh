#!/bin/sh
# Stands in for a shell that ends by itself, for the D53 checks.
# Usage: shell-end.sh PIDFILE DELAY status N | signal NAME
# Writes its PID to PIDFILE, prints a marker the terminal shows, waits DELAY
# seconds, then exits with status N or kills itself with signal NAME.
echo $$ > "$1"
printf 'SHELL%s\n' -END-RUNNING
sleep "$2"
case "$3" in
  status) exit "$4" ;;
  signal) kill -s "$4" $$ ;;
esac
exit 99
