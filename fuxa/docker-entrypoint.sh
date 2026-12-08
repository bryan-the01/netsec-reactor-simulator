#!/bin/sh
set -eu

node /fuxa_seed/seed-project.js
cd /usr/src/app/FUXA/server
exec node main.js
