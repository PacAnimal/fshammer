#!/bin/bash
# The weekly showcase, tried until it passes: starts showcase.yml, and an hour after a try that failed, for
# any reason, runs its failed jobs again. .github/workflows/weekly.yml runs this in several jobs, as one job
# has six hours at most.
#
#   weekly.sh FIRST LAST [RUN]     tries FIRST to LAST; RUN is the showcase run, there from try 2 on
#
# Writes run=ID and passed=true|false to $GITHUB_OUTPUT. Exits 0 whether it passed or not.
set -uo pipefail

first=$1 last=$2 run=${3:-}
repo="repos/$GITHUB_REPOSITORY/actions"

# start the showcase, or its failed jobs again; false if GitHub did not take it
start() {
    if [[ -z $run ]]; then
        run=$(gh api --method POST "$repo/workflows/showcase.yml/dispatches" -f "ref=$GITHUB_REF_NAME" \
            -F return_run_details=true --jq .workflow_run_id) || run=""
        [[ $run =~ ^[0-9]+$ ]] || { run=""; return 1; }
        echo "https://github.com/$GITHUB_REPOSITORY/actions/runs/$run"
    else
        gh api --method POST "$repo/runs/$run/rerun-failed-jobs" >/dev/null || return 1
    fi
}

# a push has started a showcase run since: it tests newer code, and another try would cancel it
superseded() {
    local newest
    [[ -n $run ]] || return 1
    newest=$(gh api "$repo/workflows/showcase.yml/runs?branch=$GITHUB_REF_NAME&event=push&per_page=1" \
        --jq '.workflow_runs[0].id // 0') || return 1
    [[ $newest =~ ^[0-9]+$ ]] && ((newest > run))
}

# wait for the run to end; true if it passed
passed() {
    local state
    while sleep 60; do
        # no answer: ask again in a minute
        state=$(gh api "$repo/runs/$run" --jq '"\(.status) \(.conclusion)"') || continue
        [[ $state == completed\ * ]] || continue
        echo "the showcase: ${state#* }"
        [[ $state == "completed success" ]]
        return
    done
}

ok=false
for ((try = first; try <= last; try++)); do
    ((try == 1)) || sleep 3600
    if superseded; then echo "a push has started a newer run: leaving it to that one"; ok=true; break; fi
    echo "try $try"
    if start && passed; then ok=true; break; fi
done
printf 'run=%s\npassed=%s\n' "$run" "$ok" >>"$GITHUB_OUTPUT"
