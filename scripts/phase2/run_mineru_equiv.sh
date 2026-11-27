#!/bin/bash
# SPDX-License-Identifier: GPL-3.0-or-later
# SPDX-FileCopyrightText: 2026 Karthik Lokendhar Reddy Abba
# MinerU equivalence runs on DEV (splits/p2_mineru_dev30.txt). Sequential; nothing else heavy may run meanwhile.
cd "${REPO_ROOT:-$(cd "$(dirname "$0")/../.." && pwd)}" || exit 1; P=envs/mineru/bin/python; H=scripts/phase2/mineru_harness.py; L=p2_mineru_dev30
O=preds/phase2/mineru; C=cache/mineru; mkdir -p logs/phase2
step(){ echo "[$(date +%T)] start $1"; shift; "$@" > logs/phase2/$LOGNAME_.log 2>&1; rc=$?; echo "[$(date +%T)] rc=$rc"; }
LOGNAME_=cli;              step cli       $P scripts/infer/run_mineru.py $L $O/cli --chunk 20
LOGNAME_=fresh_baseline;   step P         $P $H run $L $O/fresh/baseline --arm baseline --cache $C/P
LOGNAME_=fresh_S-LRO;      step G         $P $H run $L $O/fresh/S-LRO --arm S-LRO --cache $C/G
for A in S-T S-F S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab; do LOGNAME_=fresh_$A; step fresh_$A $P $H run $L $O/fresh/$A --arm $A; done
for A in baseline S-LRO S-T S-F S-Tab all LOO-LRO LOO-T LOO-F LOO-Tab; do LOGNAME_=asm_$A; step asm_$A $P $H assemble $L $O/cached/$A --arm $A --cache-p $C/P --cache-g $C/G; done
echo ALLDONE
