#!/bin/sh
# Manual helper for regenerating local Moto proxy test CA and leaf keys.
# By default, CertificateCreator generates a unique local CA on first use.
# NEVER add the generated test CA certificate to system-wide or browser trust stores.
set -eu

openssl genrsa -out ca.key 2048
chmod 600 ca.key
openssl req -new -x509 -days 365 -key ca.key -out ca.crt \
  -subj "/CN=Moto Proxy Local Test CA" \
  -addext "basicConstraints=critical,CA:TRUE,pathlen:0" \
  -addext "keyUsage=critical,keyCertSign,cRLSign"
openssl genrsa -out cert.key 2048
chmod 600 cert.key
