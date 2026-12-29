(( $+functions[compdef] )) || { autoload -Uz compinit && compinit -i }

_lucy() {
    local -a candidates
    candidates=(${(f)"$(lucy __complete ${words[2,CURRENT-1]} 2>/dev/null)"})
    compadd -a candidates || _files
}
compdef _lucy lucy
