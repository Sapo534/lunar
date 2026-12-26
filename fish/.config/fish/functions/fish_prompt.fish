function fish_prompt
    set -l last_status $status
    printf '%s\n' (prompt_pwd)
    if test $last_status -ne 0
        printf '[%s] ' $last_status
    end
    printf '> '
end
