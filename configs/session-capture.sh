
# spindrift-capture: record interactive terminal sessions for the study (added by setup, step 7).
# Timestamps in `history`, written after every command so a dropped SSH session loses nothing.
export HISTTIMEFORMAT='%F %T '
shopt -s histappend
case ";${PROMPT_COMMAND:-};" in *";history -a;"*) ;; *) PROMPT_COMMAND="history -a${PROMPT_COMMAND:+;$PROMPT_COMMAND}" ;; esac
# Record the whole terminal to ~/pilot-<date>-<time>.typescript. Only for a real interactive terminal, only
# once per session (SPINDRIFT_RECORDING stops the recorded shell from starting another recording), and
# never for scp, bootstrap or systemd. `script` prints a "Script started" line; `exit` ends the recording.
if [[ $- == *i* && -t 0 && -t 1 && -z "${SPINDRIFT_RECORDING:-}" ]] && command -v script >/dev/null 2>&1; then
  export SPINDRIFT_RECORDING=1
  exec script -f -a "$HOME/pilot-$(date +%Y%m%d-%H%M).typescript"
fi
