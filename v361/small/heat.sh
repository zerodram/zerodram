#!/bin/bash
# heat.sh SECONDS: hottest, mean and battery temperature every second
S=/private/tmp/claude-501/s/054643510231/scratchpad
for i in $(seq 1 $1); do echo "$i $($S/temp)"; sleep 0.8; done
