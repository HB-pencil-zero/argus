#!/bin/bash
# share_cache.sh BASE_ROUND NEW_ROUND  (Claude C24 11-29)
# Why: every gate / merge / polish of a simulation case (campfire: Mantaflow fire+smoke) started WITHOUT the base's bake,
# because the bake lives in the base's private TMPDIR (/dev/shm/argus_tmp/<round>) and gate.sh drops caches. C22: r0 baked
# 300 frames in 28 min, then both gates re-baked from scratch on one GPU and delivered 123 and 26 of 240 frames.
# This copies the base's TMPDIR into the new round's TMPDIR (same tmpfs; a COPY, not hard links, so a re-bake in the new
# round can never corrupt the base that later merges still need) and rewrites text references to the base paths.
# Prints one line "SHARED_CACHE <dir> <size>" (or "SHARED_CACHE none ...") for the caller.
W=${ARGUS_WORKSPACE:?set ARGUS_WORKSPACE}
B=$1; G=$2
tmpd() { local shm; shm=$(df -BG /dev/shm 2>/dev/null | awk 'NR==2{gsub("G","",$4); print $4}')
  if [ -n "$shm" ] && [ "$shm" -ge 25 ] 2>/dev/null; then echo /dev/shm/argus_tmp/$1; else echo $W/tmp/$1; fi; }
SB=$(tmpd "$B"); SG=$(tmpd "$G")
# Always: hard-coded TMPDIR paths of the base in the new round's text files -> the new round's own TMPDIR (C22 seeds had
# RAM = Path('/dev/shm/argus_tmp/<base>') in make_scene.py, so a gate wrote into / read from the base's private dir).
grep -rlI --exclude-dir=frames --exclude-dir=out --exclude-dir=_log -e "argus_tmp/$B\b" -e "tmp/$B\b" "$W/rounds/$G" 2>/dev/null \
  | xargs -r sed -i -e "s#argus_tmp/$B\b#argus_tmp/$G#g" -e "s#/tmp/$B\b#/tmp/$G#g"
if [ ! -d "$SB" ] || [ -z "$(ls -A "$SB" 2>/dev/null)" ]; then echo "SHARED_CACHE none (base TMPDIR $SB empty)"; exit 0; fi
SZ=$(du -sk "$SB" 2>/dev/null | awk '{print $1}')
FREE=$(df -k "$(dirname "$SB")" 2>/dev/null | awk 'NR==2{print $4}')
# never fill the RAM disk / shared storage: copy only when it leaves >= 3x the cache size free
if [ -n "$FREE" ] && [ -n "$SZ" ] && [ "$FREE" -lt $(( SZ * 3 )) ]; then
  echo "SHARED_CACHE none (base cache $((SZ/1024)) MB, only $((FREE/1024)) MB free)"; exit 0; fi
rm -rf "$SG"; mkdir -p "$(dirname "$SG")"
# codex / pip scratch is not simulation data
cp -a "$SB" "$SG" 2>/dev/null; rm -rf "$SG"/codex* "$SG"/pip-* 2>/dev/null
grep -rlI -e "argus_tmp/$B\b" -e "tmp/$B\b" "$SG" 2>/dev/null \
  | xargs -r sed -i -e "s#argus_tmp/$B\b#argus_tmp/$G#g" -e "s#/tmp/$B\b#/tmp/$G#g"
echo "SHARED_CACHE $SG $((SZ/1024)) MB (copy of the base's $SB)"
