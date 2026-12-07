#!/usr/bin/env bash
# scripts/upkeep.sh: TulsiOS' weekly upkeep (ADR 0059), run on the maintainer's machine.
#
# What GitHub does on its own (tulsipkgs' workflows): tulsi-sync merges nixos-unstable
# daily, tulsi-agents opens pull requests for new agent CLIs, tulsi-build fills the
# cache. What it can't (CUDA/ROCm builds, the rebuild after moving the pin), this does:
#
#   1. tulsipkgs: a worktree at REF (origin/tulsi-unstable) on branch upkeep/DATE; each
#      engine of ci/tulsi/engines.txt updated, built and smoke-tested, one commit each.
#   2. TulsiOS: a worktree of HEAD on branch upkeep/DATE; starah's pin moved; the
#      closures people download built, and quick VM checks run, against that tulsipkgs.
#   3. Catalogues (the Software Center's JSON files): which are due for a review.
#   4. GitHub, read-only: agent pull requests and update issues waiting.
#   5. A report, ~/upkeep/DATE.md, with the exact commands to publish.
#
# It never pushes to git. --push-cache pushes the built closures to the Attic cache
# once everything built and passed.
#
# usage: scripts/upkeep.sh [--dry-run] [--no-engines] [--no-build] [--sonic]
#                          [--checks "a b …"] [--tulsipkgs-ref REF] [--push-cache]
#                          [--install-timer]
#   --dry-run        worktrees, catalogues and GitHub only: no updates, no builds
#   --no-engines     skip step 1's updates (the worktree is still made)
#   --no-build       skip step 2's builds and checks
#   --sonic          also build sonic-cache (hours on a new Sonic release)
#   --checks LIST    the VM checks to run (default below)
#   --tulsipkgs-ref  what tulsipkgs' worktree starts from (default origin/tulsi-unstable)
#   --push-cache     attic push tulsi the built closures, if all is green
#   --install-timer  run it weekly (systemd user timer), then exit
set -uo pipefail

TULSIOS=$(cd "$(dirname "$0")/.." && pwd)
TULSIPKGS=${TULSIPKGS:-$HOME/tulsipkgs}
WORK=${UPKEEP_DIR:-$HOME/upkeep}
TP_WT=${UPKEEP_TULSIPKGS_WORKTREE:-$HOME/tp-upkeep}
OS_WT=${UPKEEP_TULSIOS_WORKTREE:-$HOME/tulsi-upkeep}
DATE=$(date +%F)
BRANCH=upkeep/$DATE
REF=origin/tulsi-unstable
CHECKS="ai-agents-index tulsid software-center agent-activity safe-upgrade ocimum-desktop dwm-session"
DRY=false ENGINES=true BUILD=true SONIC=false PUSH=false
ARGS=("$@") # for the re-run with jq below; the loop consumes "$@"

while [ $# -gt 0 ]; do
  case $1 in
    --dry-run) DRY=true ;;
    --no-engines) ENGINES=false ;;
    --no-build) BUILD=false ;;
    --sonic) SONIC=true ;;
    --checks) CHECKS=$2; shift ;;
    --tulsipkgs-ref) REF=$2; shift ;;
    --push-cache) PUSH=true ;;
    --install-timer)
      unit=$HOME/.config/systemd/user
      mkdir -p "$unit"
      cat > "$unit/tulsi-upkeep.service" <<EOF
[Unit]
Description=TulsiOS weekly upkeep (report in $WORK)

[Service]
Type=oneshot
ExecStart=$TULSIOS/scripts/upkeep.sh
EOF
      cat > "$unit/tulsi-upkeep.timer" <<EOF
[Unit]
Description=TulsiOS weekly upkeep

[Timer]
OnCalendar=Sun 03:00
Persistent=true

[Install]
WantedBy=timers.target
EOF
      systemctl --user daemon-reload && systemctl --user enable --now tulsi-upkeep.timer
      systemctl --user list-timers tulsi-upkeep.timer --no-pager
      exit 0 ;;
    -h | --help) sed -n '2,/^set -uo/p' "$0" | sed 's/^# \{0,1\}//;$d'; exit 0 ;;
    *) echo "unknown argument: $1" >&2; exit 2 ;;
  esac
  shift
done

[ -e /nix/var/nix/profiles/default/etc/profile.d/nix-daemon.sh ] &&
  . /nix/var/nix/profiles/default/etc/profile.d/nix-daemon.sh
# jq for the catalogues; gh for GitHub (optional).
if ! command -v jq >/dev/null && [ -z "${UPKEEP_IN_SHELL:-}" ]; then
  UPKEEP_IN_SHELL=1 exec nix shell nixpkgs#jq -c "$0" "${ARGS[@]}"
fi
# Iron-Jarvis is unfree (Commons Clause): evaluating it needs this.
export NIXPKGS_ALLOW_UNFREE=1

mkdir -p "$WORK/$DATE"
LOGS=$WORK/$DATE
REPORT=$WORK/$DATE.md
: > "$REPORT"
say() { printf '%s\n' "$*" >> "$REPORT"; }
note() { echo "upkeep: $*" >&2; }
green=true

say "# TulsiOS upkeep, $DATE"
say ""
$DRY && say "_Dry run: no updates, no builds._" && say ""

# ------------------------------------------------------------------ 1. tulsipkgs
say "## Engines (tulsipkgs, ci/tulsi/engines.txt)"
say ""
git -C "$TULSIPKGS" fetch -q origin || note "git fetch failed; using what is here"
if [ -e "$TP_WT" ]; then
  git -C "$TULSIPKGS" worktree remove --force "$TP_WT" 2>/dev/null ||
    { note "$TP_WT exists and is not a tulsipkgs worktree; move it away"; exit 1; }
fi
git -C "$TULSIPKGS" worktree add -q -B "$BRANCH" "$TP_WT" "$REF"
base_rev=$(git -C "$TP_WT" rev-parse --short HEAD)
say "Worktree \`$TP_WT\`, branch \`$BRANCH\`, from \`$REF\` ($base_rev)."
say ""
engines_file=$TP_WT/ci/tulsi/engines.txt
if [ ! -e "$engines_file" ]; then
  say "- $REF has no ci/tulsi/engines.txt yet (commit and push the engines first)."
elif $DRY || ! $ENGINES; then
  say "- Not updated ($($DRY && echo "dry run" || echo "--no-engines")): $(grep -vE '^\s*(#|$)' "$engines_file" | tr '\n' ' ')"
else
  while read -r attr; do
    log=$LOGS/engine-$attr.log
    note "engine $attr"
    if (cd "$TP_WT" && ci/tulsi/agent-update.sh --test-attr "$attr") > "$log" 2>&1; then
      read -r status old new < <(tail -1 "$log")
      if [ "$status" = updated ]; then
        git -C "$TP_WT" add -A
        git -C "$TP_WT" commit -qm "$attr: $old -> $new (upkeep $DATE)"
        say "- **$attr**: $old → $new, built and smoke-tested, committed."
      else
        say "- $attr: up to date (${old})."
      fi
    else
      green=false
      git -C "$TP_WT" checkout -q -- . && git -C "$TP_WT" clean -fdq -- pkgs
      say "- **$attr: failed** (update, build or smoke test); left as it was. Log: \`$log\`"
      say '  ```'
      tail -12 "$log" | sed 's/^/  /' >> "$REPORT"
      say '  ```'
    fi
  done < <(grep -vE '^\s*(#|$)' "$engines_file")
fi
new_rev=$(git -C "$TP_WT" rev-parse --short HEAD)
say ""

# ------------------------------------------------------------------ 2. TulsiOS
say "## TulsiOS against it"
say ""
if [ -e "$OS_WT" ]; then
  git -C "$TULSIOS" worktree remove --force "$OS_WT" 2>/dev/null ||
    { note "$OS_WT exists and is not a TulsiOS worktree; move it away"; exit 1; }
fi
git -C "$TULSIOS" worktree add -q -B "$BRANCH" "$OS_WT" HEAD
old_pin=$(jq -r '.nodes.nixpkgs.locked.rev[0:7]' "$OS_WT/flake.lock")
say "Worktree \`$OS_WT\` (TulsiOS $(git -C "$OS_WT" rev-parse --short HEAD)). tulsipkgs pin: \`$old_pin\` now, \`$new_rev\` tested."
say ""
results=()
if $DRY || ! $BUILD; then
  say "- No builds ($($DRY && echo "dry run" || echo "--no-build"))."
else
  (cd "$OS_WT" && nix flake update starah) > "$LOGS/starah.log" 2>&1 &&
    say "- starah pin: moved to $(jq -r '.nodes.starah.locked.rev[0:7]' "$OS_WT/flake.lock")." ||
    say "- starah pin: could not be updated (\`$LOGS/starah.log\`)."
  # The worktree's files as a plain path: ~/tulsipkgs is a partial clone (blob:none),
  # and Nix's git reader can't fetch the blobs it lacks, so git+file: fails there.
  ov=(--override-input nixpkgs "path:$TP_WT")
  # installer-cache: the ISO's patched Calamares (ADR 0069), which only the TulsiOS
  # cache has; quick once built, so it is always pushed with the rest.
  targets="vm-toplevel installer-cache $CHECKS"
  $SONIC && targets="$targets sonic-cache"
  for c in $targets; do
    attr=.#checks.x86_64-linux.$c
    case "$c" in sonic-cache | installer-cache) attr=.#$c ;; esac
    note "build $c"
    start=$(date +%s)
    if (cd "$OS_WT" && nix build -L "${ov[@]}" -o "$LOGS/result-$c" "$attr") > "$LOGS/$c.log" 2>&1; then
      say "- $c: ok ($(( ($(date +%s) - start) / 60 )) min)"
      results+=("$LOGS/result-$c")
    else
      green=false
      say "- **$c: failed** (\`$LOGS/$c.log\`)"
    fi
  done
  if $PUSH; then
    if $green && [ ${#results[@]} -gt 0 ]; then
      attic push tulsi "${results[@]}" > "$LOGS/attic.log" 2>&1 &&
        say "- Pushed to the Attic cache." || { green=false; say "- **Attic push failed** (\`$LOGS/attic.log\`)."; }
    else
      say "- Not pushed to the cache: not everything built and passed."
    fi
  fi
fi
say ""

# ------------------------------------------------------------------ 3. catalogues
say "## Catalogues due for a review"
say ""
today=$(date +%s)
due=0
catalogues=$TULSIOS/apps/tulsi-software-core/tulsi_software
for f in ai-agents ai-models categories featured windows-equivalents; do
  file=$catalogues/$f.json
  reviewed=$(jq -r '.reviewed // .as_of // empty' "$file")
  every=$(jq -r '.review_every_days // 180' "$file")
  if [ -z "$reviewed" ]; then
    say "- $f.json: no \`reviewed\` date."; due=$((due + 1)); continue
  fi
  when=$(date -d "$reviewed" +%s 2>/dev/null || echo 0)
  if [ $(( (today - when) / 86400 )) -ge "$every" ]; then
    due=$((due + 1))
    case $f in
      ai-models) hint="newer open models per size class since $reviewed? (tulsi-ai-check's examples)" ;;
      ai-agents) hint="new or renamed agent CLIs, local runners, agent apps since $reviewed?" ;;
      categories) hint="apps renamed, abandoned or newly worth finding?" ;;
      featured) hint="still the best place to start?" ;;
      windows-equivalents) hint="better free equivalents, or Windows programs people now ask about?" ;;
    esac
    say "- **$f.json** (reviewed $reviewed, every $every days): $hint"
  fi
done
[ $due -eq 0 ] && say "- None."
say ""
say "After reviewing one, set its \`reviewed\` to today; \`checks.ai-agents-index\` checks every attr."
say ""

# ------------------------------------------------------------------ 4. GitHub
say "## Waiting on GitHub"
say ""
if command -v gh >/dev/null && (cd "$TULSIPKGS" && gh auth status) >/dev/null 2>&1; then
  repo=$(cd "$TULSIPKGS" && gh repo view --json nameWithOwner --jq .nameWithOwner 2>/dev/null)
  prs=$(gh pr list -R "$repo" --state open --search "tulsi-agents in:title" \
    --json number,title --jq '.[] | "- #\(.number) \(.title)"' 2>/dev/null)
  issues=$(gh issue list -R "$repo" --state open --search "tulsi in:title" \
    --json number,title --jq '.[] | "- #\(.number) \(.title)"' 2>/dev/null)
  say "Agent CLI pull requests (merge after a look at the changelog):"
  say "${prs:-- none}"
  say ""
  say "Open update issues (tulsi-agents builds, tulsi-sync conflicts):"
  say "${issues:-- none}"
  say ""
  # Windows Box's image (ADR 0060): dockur follows Microsoft's download pages, so
  # stay near its releases. The pin is tulsi.windowsBox.image in windows-box.nix.
  pinned=$(sed -n 's/.*finalImageTag = "\(.*\)";/\1/p' "$TULSIOS/nix/modules/windows-box.nix")
  latest=$(gh release view -R dockur/windows --json tagName --jq .tagName 2>/dev/null | sed 's/^v//')
  if [ -n "$latest" ] && [ "$latest" != "$pinned" ]; then
    say "Windows Box: dockur/windows $latest is out (TulsiOS pins $pinned). Update the"
    say "digest and hash in nix/modules/windows-box.nix (nix-prefetch-docker), then run"
    say "checks.windows-box and set up a real Windows once."
  else
    say "Windows Box: dockur/windows ${pinned:-?} is the newest."
  fi
else
  say "- gh isn't set up here: see the pull requests and issues of tulsipkgs on GitHub."
fi
say ""

# ------------------------------------------------------------------ 5. publishing
say "## To publish (not done by this script)"
say ""
if [ "$new_rev" != "$base_rev" ]; then
  say "- The engine updates: review, then push them to tulsi-unstable"
  say '   ```'
  say "   git -C $TP_WT log --oneline $base_rev..$BRANCH"
  say "   git -C $TULSIPKGS push origin $BRANCH:tulsi-unstable   # or open a pull request"
  say '   ```'
fi
say "- Move TulsiOS to the tulsipkgs that was tested (once it is on GitHub):"
say '   ```'
say "   cd $OS_WT && nix flake update nixpkgs starah"
say "   git -C $OS_WT commit -am 'flake.lock: tulsipkgs $old_pin -> $new_rev (upkeep $DATE)'"
say "   git -C $TULSIOS merge --ff-only $BRANCH && git -C $TULSIOS push origin main"
say '   ```'
$PUSH || say "- The cache: \`attic push tulsi $LOGS/result-*\` (or run again with --push-cache)."
say ""
$green && say "**All green.**" || say "**Something needs a look (above).**"

note "report: $REPORT"
cat "$REPORT"
$green
