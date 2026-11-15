#!/bin/sh
# Prepares a Debian or Ubuntu machine for the integration checks:
# build dependencies, a virtual display and test tools, and a test
# certificate authority trusted by the system so WebKit accepts the test
# server's HTTPS certificate (for public.test and other.test, the test
# hostnames that stand in for public sites). The hostnames need no setup:
# each run of run.py has its own network and mount namespaces, with its own
# /etc/hosts holding them, so runs are isolated and need no lock.
#
# For a disposable test machine only: it edits the system's trusted
# certificates. Run as root. Certificates go to $1 (default ./testenv).
set -eu
DIR="${1:-./testenv}"
apt-get install -y libwebkit2gtk-4.1-dev libgtk-3-dev libxdo-dev libsoup-3.0-dev \
  xvfb xdotool imagemagick x11-utils dbus-x11 openssl python3-gi
LONG=accounts.google.com.signin.v3.challenge.0123456789abcdef0123456789abcdef.public.test
mkdir -p "$DIR" && cd "$DIR"
openssl req -x509 -newkey rsa:2048 -nodes -days 365 -subj "/CN=Untitled Test CA" \
  -keyout ca.key -out ca.crt -addext "basicConstraints=critical,CA:TRUE" -addext "keyUsage=keyCertSign"
openssl req -newkey rsa:2048 -nodes -subj "/CN=public.test" -keyout srv.key -out srv.csr
printf "subjectAltName=DNS:public.test,DNS:other.test,DNS:localhost,IP:127.0.0.1,DNS:$LONG\nbasicConstraints=CA:FALSE\nextendedKeyUsage=serverAuth\n" > ext.cnf
openssl x509 -req -in srv.csr -CA ca.crt -CAkey ca.key -CAcreateserial -days 365 -extfile ext.cnf -out srv.crt
cp ca.crt /usr/local/share/ca-certificates/untitled-test-ca.crt
update-ca-certificates
echo "Run the checks with: UB_TEST_CERTS=$(pwd) tests/integration/run.py"
