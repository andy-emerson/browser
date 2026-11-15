#!/bin/sh
# Stands in for a shell that ends by itself, for the D53 checks.
# Usage: shell-end.sh PIDFILE ENDFIFO status N | signal NAME
# Writes its PID to PIDFILE, prints a marker the terminal shows, waits for a
# line on the FIFO ENDFIFO, then exits with status N or kills itself with
# signal NAME. The harness writes the line once its scenario has seen what
# it needs of the shell running (run.py, end_shell); a FIFO nobody writes
# keeps it running until its terminal ends it. No clock decides the end.
echo $$ > "$1"
printf 'SHELL%s\n' -END-RUNNING
read -r _ < "$2"
case "$3" in
  status) exit "$4" ;;
  signal) kill -s "$4" $$ ;;
esac
exit 99
