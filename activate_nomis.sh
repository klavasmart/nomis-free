#!/usr/bin/env bash
# quick helper: cd to project + activate venv
cd "$HOME/nomis_project" || exit 1
# shellcheck disable=SC1090
source "$HOME/nomis_project/venv/bin/activate"
PS1="\[\e[1;36m\](nomis) \[\e[1;33m\]\u@\h\[\e[0;32m\]:\w\[\e[0m\]\$ "
export PS1
echo "Activated Nomis venv and changed to $(pwd)"
