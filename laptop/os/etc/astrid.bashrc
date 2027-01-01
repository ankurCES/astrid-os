# Read by /etc/bash.bashrc. The title of a terminal is the program that runs in it, or else the folder: that is what the Line and the names under Super show. Arch puts the person and the computer there, which are the same in all of them. Over SSH that is what one wants
if [ -z "$SSH_CONNECTION" ]; then
    _title() { local c; c=$(HISTTIMEFORMAT='' history 1); [[ $c =~ ^\ *[0-9]+\*?\ *(.*) ]] && c=${BASH_REMATCH[1]//[[:cntrl:]]/ }; printf '\033]0;%s\007' "${c:0:80}"; }
    PROMPT_COMMAND+=('printf "\033]0;%s\007" "${PWD/#$HOME/\~}"'); PS0='$(_title)'
fi
bind 'set enable-active-region off' 2>/dev/null    # what was pasted would stay as a white block
