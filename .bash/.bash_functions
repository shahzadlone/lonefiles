# Shahzad's Bash Functions.

# Helper function to find if a package / program exists or not.
Exists() { which "${1}" &> /dev/null; echo ${?}; }

# My color helper functions.
MAGENTA() { echo -e "\e[1;35m${1}\e[0m"; }
YELLOW() { echo -e "\e[1;33m${1}\e[0m"; }
GREEN() { echo -e "\e[1;32m${1}\e[0m"; }
BLACK() { echo -e "\e[1;30m${1}\e[0m"; }
BLUE() { echo -e "\e[1;34m${1}\e[0m"; }
CYAN() { echo -e "\e[1;36m${1}\e[0m"; }
GRAY() { echo -e "\e[1;90m${1}\e[0m"; }
RED() { echo -e "\e[1;31m${1}\e[0m"; }

# Make a directory and cd into it.
cdm() {
    \mkdir -p -- "${1}" && \cd -P -- "${1}";
}

# Open graphically the selected directory or location.
o() {
    if [ ${#} -eq 0 ]; then
        xdg-open .;
    else
        xdg-open "${@}";
    fi
}

# Open in vim all files that match rip grep pattern.
if [ "$(Exists 'rg')" -eq 0 ]; then
    rgv() {
        eval "vim $(rg -l "${@}" | tr '\n' ' ')";
    }

    rgfv() {
        eval "vim $(rg -l -F "${@}" | tr '\n' ' ')";
    }
fi

# Determine size of a file or total size of a directory.
fs() {
    if du -b /dev/null > /dev/null 2>&1; then
        local ARGUMENT=-sbh;
    else
        local ARGUMENT=-sh;
    fi
    if [[ -n "${@}" ]]; then
        du ${ARGUMENT} -- "${@}";
    else
        du ${ARGUMENT} .[^.]* ./*;
    fi
}

TrimTrailingYAML() {
    \find . -type f -name "*.yaml" | xargs sed -i 's/[ \t]*$//';
    \find . -type f -name "*.yml" | xargs sed -i 's/[ \t]*$//';
}

TrimTrailingLeadingYAML() {
    \find . -type f -name "*.yaml" | xargs sed -i 's/^[ \t]*//;s/[ \t]*$//';
    \find . -type f -name "*.yml" | xargs sed -i 's/^[ \t]*//;s/[ \t]*$//';
}

# Copy the contents of the given file to the clipboard (xclip).
Copy() {
    xclip -selection clipboard < "${1}";
}

# Paste the contents of the clipboard (xclip) into a file.
Paste() {
    xclip -out -selection clipboard >> "${1}";
}

# I can now do `Mark IWASTHERE` and just `cd ${IWASTHERE}` to go to that marked dir.
Mark() {
    export ${1}=`pwd`;
}

# If the directory has a Makefile with `EXEC = bin`, this function returns bin. Helpful
#  when in my vim's vimux mapping I just want to run "make && ./`BINAME`" to quickly
#  make the binary using the makefile and then run the created executable(bin).
BINAME() {
    cat Makefile | \grep 'EXEC = ' | tr -s ' ' | cut -d' ' -f3;
}

CloneAll() {
    # Make the url of the input github organization's repository page (200 max).
    ORG_URL="https://api.github.com/orgs/${1}/repos?per_page=200";

    # List of all repositories of that organization (seperated by newline-eol).
    ALL_REPOS=$(curl -s ${ORG_URL} | grep html_url | awk 'NR%2 == 0' \
        | cut -d ':' -f 2-3 | tr -d '",');

    # Clone all the repositories.
    for ORG_REPO in ${ALL_REPOS}; do
        git clone ${ORG_REPO}.git;
    done
}

# Execute a command X times.
RepeatX() {
    for ((x=0; x<$1; x++))
        do eval "${*:2}"
    done
}

RepeatSafeX() {
    local success=0;
    for ((x=0; x<$1 && success==0; x++))
        do eval "${*:2}"
        success=$?
    done
}

# Execute a script by using curl to pass the script's text on to bash.
Curl() {
    sudo curl -skL "${1}" | sudo bash;
}

# Execute a script by using wget to pass the script's text on to bash.
Wget() {
    sudo wget -O - "${1}" | sudo bash;
}

Download() {
    wget -nc -k -np --random-wait -r -p -E -e robots=off -U mozilla ${1};
}

DownloadAll() {
    wget -nc -k --random-wait -r -p -E -e robots=off -U mozilla ${1};
}

DownloadSecure() {
    wget --user ${1} --password ${2} -nc -k -np --random-wait -r -p -E -e robots=off -U mozilla ${3};
}

DownloadAllSecure() {
    wget --user ${1} --password ${2} -nc -k --random-wait -r -p -E -e robots=off -U mozilla ${3};
}

DownloadYT() {
    youtube-dl --playlist-start 1 ${1};
}

DownloadYTMp3() {
    youtube-dl --extract-audio --audio-format mp3 --playlist-start 1 ${1};
}

YoutubeUpdate() {
    sudo apt autoremove youtube-dl;
    sudo wget https://yt-dl.org/downloads/latest/youtube-dl -O /usr/bin/youtube-dl;
    sudo chmod a+rx /usr/bin/youtube-dl;
    youtube-dl --version;
}

BazelUpdate() {
    sudo apt-get install --only-upgrade bazel;
}

WioUpdate() {
    # Uninstall wio globally.
    sudo npm uninstall wio -g;

    # Install wio globally.
    sudo npm install wio --unsafe-perm -g;
}

AddAptKey() {
    sudo apt-key adv --keyserver keyserver.ubuntu.com --recv-keys "${1}";
}

wmClass() {
    xprop WM_CLASS;
}

procInfo() {
    ps aux | grep $(xprop | awk -F'='  '/PID/ {print $2}');
}

# Helper function to find the name of out process.
procParent() {
    basename "/"$(ps -f -p $(cat /proc/$(echo $$)/stat \
                  | cut -d \  -f 4) | tail -1 | sed 's/^.* //');

    # For fish
    # basename "/"(ps -f -p (cat /proc/(echo %self)/stat | cut -d \  -f 4) | tail -1 | sed 's/^.* //')
}

findProc() {
    ps -ef | grep "${1}";
}

findNodeProc() {
    #ps -ef | grep node;
    ps aux | grep node;
}

findPort() {
    lsof -i :"${1}";
}

F() {
    old="${IFS}";
    IFS=' ';
    allArgs=$*;
    IFS="${old}";

    # Selected files and folders
    selected="$(fzf -m)"
    echo "${selected}" | xargs ${allArgs};
}

npmm () {
    npm run $(jq -r '.scripts | keys[]' package.json | fzf --height=10);
}

gch () {
    git branch | fzf | xargs git checkout;
}

# dbproxy () {
#     # local ENVIRONMENTS=("staging" "production")
#     # local FZF_STRING=$(join_by "\n" "${ENVIRONMENTS[@]}")
#     local FZF_STRING="staging\nproduction";
#     local SELECTED_ENV=$(echo ${FZF_STRING} | fzf)
#     if [ "$SELECTED_ENV" = "staging" ]
#     then
#         echo "> Running staging proxy"
#         ~/cloud_sql_proxy -instances=caribou-staging-303716:us-east1:caribou-staging=tcp:3306
#     elif [ "$SELECTED_ENV" = "production" ]
#     then
#         echo "> Running prod proxy"
#         ~/cloud_sql_proxy -instances=caribou-production:us-east1:caribou-production=tcp:3306
#     else
#         echo "> unrecognized env selected"
#         return 123
#     fi
# }

fixCaribouDocker () {
    sudo docker rm caribou-db;
    fixDockerMountpoint;
    docker run -p 8889:3306 --name caribou-db -e MYSQL_ROOT_PASSWORD=root -d mysql:8.0;
}

dbprisma () {
    DATABASE_URL=mysql://root:<ROOT_PASSWORD>@localhost:3306/caribou npx prisma migrate deploy
}

RestartAudio() {
    pulseaudio -k;
    pulseaudio --start;
}

RecordAudio() {
    arecord -f cd -d 10 recorded_audio.wav;
}

RecordAudioOfLength() {
    arecord -f cd -d "${1}" "recorded_audio_of_length_${1}.wav";
}

TestMic() {
    arecord -vvv -f dat /dev/null;
}

TestGPU() {
    glxgears;
}

TestColor() {
    printf "\nTest basic 256color support:\n";
    awk 'BEGIN{
        s="/\\/\\/\\/\\/\\"; s=s s s s s s s s;
        for (colnum = 0; colnum<77; colnum++) {
            r = 255-(colnum*255/76);
            g = (colnum*510/76);
            b = (colnum*255/76);
            if (g>255) g = 510-g;
            printf "\033[48;2;%d;%d;%dm", r,g,b;
            printf "\033[38;2;%d;%d;%dm", 255-r,255-g,255-b;
            printf "%s\033[0m", substr(s,colnum+1,1);
        }
        printf "\n";
    }';


    printf "\nTest true 24-bit support:\n";
    sh ~/.local/bin/24-bit-color.sh
}

fixDockerMountpoint() {
    sudo mkdir /sys/fs/cgroup/systemd;
    sudo mount -t cgroup -o none,name=systemd cgroup /sys/fs/cgroup/systemd;
}

isDockerAbleToRestart() {
    docker inspect -f "{{.HostConfig.RestartPolicy.Name}}" ${1};
}

checkKittyFont() {
    kitty + list-fonts --psnames | grep "${1}";
}

sqlDump() {
    read -p "Database Username: " DB_USERNAME;
    DB_USERNAME=${DB_USERNAME:-root};

    read -p "Database Password: " DB_PASSWORD;
    DB_PASSWORD=${DB_PASSWORD:-root};

    read -p "Database Port: " DB_PORT;
    DB_PORT=${DB_PORT:-8889};
    # DB_PORT=${DB_PORT:-3306};

    read -p "Dump Filename: " DUMP_FILE;
    DUMP_FILE="${DUMP_FILE:-mysqldump_file}_$(date '+%d-%m-%Y_%H-%M-%S').sql";

    GREEN "\nRunning mysqldump...\n";

    # See if the command will be successfull.
    mysqldump "-P${DB_PORT}" "-u${DB_USERNAME}" "-p${DB_PASSWORD}" \
        --protocol=TCP --single-transaction --quick --lock-tables=false --all-databases;

    if [ ${?} -ne 0 ]; then
        RED "\nCouldn't do a mysqldump with following information:";
        YELLOW "  Username: ${DB_USERNAME}";
        YELLOW "  Password: ${DB_PASSWORD}";
        YELLOW "  Port: ${DB_PORT}\n";
        return 123;

    else
        # Actually dump it.
        mysqldump "-P${DB_PORT}" "-u${DB_USERNAME}" "-p${DB_PASSWORD}" \
            --protocol=TCP --single-transaction --quick --lock-tables=false \
            --all-databases > "${DUMP_FILE}";
        BLUE "\nSuccessfully dumped to ${DUMP_FILE}\n";
    fi
}

sqlRestore() {
    read -p "Database Username: " DB_USERNAME;
    DB_USERNAME=${DB_USERNAME:-root};

    read -p "Database Password: " DB_PASSWORD;
    DB_PASSWORD=${DB_PASSWORD:-root};

    read -p "Database Port: " DB_PORT;
    DB_PORT=${DB_PORT:-8889};
    # DB_PORT=${DB_PORT:-3306};

    GREEN "\nRestoring database(s) from: [${1}]...\n";

    mysql "-P${DB_PORT}" "-u${DB_USERNAME}" "-p${DB_PASSWORD}" --protocol=TCP < "${1}";

    if [ ${?} -ne 0 ]; then
        RED "\nCouldn't restore from the dump (see above). Given:";
        YELLOW "  Dump File: ${1}";
        YELLOW "  Username: ${DB_USERNAME}";
        YELLOW "  Password: ${DB_PASSWORD}";
        YELLOW "  Port: ${DB_PORT}\n";
        return 123;

    else
        BLUE "Successfully restored the database.\n";
    fi
}

Stream() {
    wget "${1}" -O- | tee myfav.mp4 | mpv --force-seekable=yes -;
}

TrimFrom() {
    ffmpeg -i "${1}" -ss "${2}" -c copy "trimmed_${1}";
}

TrimTo() {
    ffmpeg -i "${1}" -to "${2}" -c copy "trimmed_${1}";
}

TrimFromTo() {
    ffmpeg -i "${1}" -ss "${2}" -to "${3}" -c copy "trimmed_${1}";
}

ReplaceRg() {
    \rg "${1}" --files-with-matches | \xargs \sed -i "s/${1}/${2}/g";
}

ReplaceRgF() {
    \rg -F "${1}" --files-with-matches | \xargs \sed -i "s/${1}/${2}/g";
}

DeleteLineRg() {
    \rg "${1}" --files-with-matches | \xargs \sed -i "/${1}/d";
}


# Usage: IncreaseSwapTo 8
IncreaseSwapTo() {
    sudo swapoff -a;
    sudo dd if=/dev/zero of=/swapfile bs=1G count="${1}";
    sudo chmod 0600 /swapfile;
    sudo mkswap /swapfile;
    sudo swapon /swapfile;
}

# Source these files if they exist .bash_profile, .profile, .bashrc, tmux.conf.
sob() {
    if [ -f ~/.bash_profile ]; then
        source ~/.bash_profile > /dev/null;
    fi

    if [ -f ~/.profile ]; then
        source ~/.profile > /dev/null;
    fi

    if [ -f ~/.bashrc ]; then
        source ~/.bashrc;
    fi

    if [ -f ~/.tmux.conf ]; then
        tmux source-file ~/.tmux.conf;
    fi
}

GitStatus() {
    git status --ignored;

    # First run it supressed to ensure unpushed information is available.
    git --no-pager log --oneline @{push}.. > /dev/null 2>&1;
    if [ ${?} -ne 0 ]; then
        RED "\nNo unpushed commits";
    else
        BLUE "\nUnpushed commits:";
        # Run it again, but now show the output.
        git --no-pager log --oneline @{push}..;
    fi
}

GitStatusVerbose() {
    git status --ignored;

    # First run it supressed to ensure unpushed information is available.
    git --no-pager log --stat --oneline @{push}.. > /dev/null 2>&1;
    if [ ${?} -ne 0 ]; then
        RED "\nNo unpushed commits";
    else
        BLUE "\nUnpushed commits:";
        # Run it again, but now show the output.
        git --no-pager log --stat --oneline @{push}..;
    fi
}

GitStashSaveApply() {
    # Check for stash message argument
    if [ ${#} -ne 1 ]; then
        RED "Error: Stash message argument required" >&2;
        exit 1;
    fi

    local STASH_MESSAGE="$1"
    # Ensure we're in a Git repository
    if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        RED "Error: Not in a Git repository" >&2;
        exit 1;
    fi

    # Stash changes and capture output
    local STASH_PUSH_OUTPUT
    STASH_PUSH_OUTPUT=$(git stash push -m "${STASH_MESSAGE}" 2>&1) || { RED "Error: Failed to save stash with message '${STASH_MESSAGE}'" >&2; exit 1; }

    # Apply stash only if changes were stashed
    if [ "$STASH_PUSH_OUTPUT" != "No local changes to save" ]; then
        git stash apply --index || { RED "Error: Failed to apply stash with message '${STASH_MESSAGE}'" >&2; exit 1; }
    fi
}

GIT_DIFF_BACKUP_DIR="${HOME}/.lone_backups/git/diffs";

GitDiffSave() {
    # Ensure we're in a Git repository
    if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        RED "Error: Not in a Git repository" >&2;
        exit 1;
    fi


    # Ensure diff backup directory exists
    mkdir -p "${GIT_DIFF_BACKUP_DIR}" || { RED "Error: Could not create ${GIT_DIFF_BACKUP_DIR}" >&2; return 1; }

    # Change to repository root
    cd "$(git rev-parse --show-toplevel)" || { RED "Error: Could not change to repository root" >&2; return 1; }

    # Create timestamped directory
    local TIMESTAMPED_DIFF_DIR=${GIT_DIFF_BACKUP_DIR}/$(date +D%F-T%H-%M-%S)
    mkdir -p "${TIMESTAMPED_DIFF_DIR}" || { RED "Error: Could not create ${TIMESTAMPED_DIFF_DIR}" >&2; return 1; }

    # Generate diff files
    git diff --patch-with-stat HEAD > "${TIMESTAMPED_DIFF_DIR}/full.diff" || { RED "Error: Failed to create full.diff" >&2; return 1; }
    git diff --patch-with-stat > "${TIMESTAMPED_DIFF_DIR}/unstaged.diff" || { RED "Error: Failed to create unstaged.diff" >&2; return 1; }
    git diff --patch-with-stat --cached > "${TIMESTAMPED_DIFF_DIR}/staged.diff" || { RED "Error: Failed to create staged.diff" >&2; return 1; }

    BLUE "Diffs saved in:";
    GREEN "${TIMESTAMPED_DIFF_DIR}";

    if [ ! -s "${TIMESTAMPED_DIFF_DIR}/full.diff" ] && [ ! -s "${TIMESTAMPED_DIFF_DIR}/unstaged.diff" ] && [ ! -s "${TIMESTAMPED_DIFF_DIR}/staged.diff" ]; then
        YELLOW "Warning: No changes detected; all saved diff files are empty" >&2;
    fi
}

GitUnabsorb() {
    # Ensure we're in a Git repository
    if ! git rev-parse --is-inside-work-tree >/dev/null 2>&1; then
        RED "Error: Not in a Git repository" >&2;
        exit 1;
    fi

    # Check for staged changes
    if git diff --cached --quiet; then
        YELLOW "Warning: No staged changes to unabsorb" >&2;
        exit 1;
    fi

    # Check for unstaged changes
    if ! git diff --quiet; then
        RED "Error: Unstaged changes detected; all changes must be staged" >&2;
        exit 1;
    fi

    # Ensure diff backup directory exists
    mkdir -p "${GIT_DIFF_BACKUP_DIR}" || { RED "Error: Could not create ${GIT_DIFF_BACKUP_DIR}" >&2; exit 1; }

    # Change to repository root
    cd "$(git rev-parse --show-toplevel)" || { RED "Error: Could not change to repository root" >&2; exit 1; }

    # For extra assurance save a stash
    GitStashSaveApply "sts:unabsorb" || { RED "Error: Failed to save/apply stash before unabsorb" >&2; exit 1; }

    # Create timestamped directory
    local TIMESTAMPED_UNABSORB_DIR=${GIT_DIFF_BACKUP_DIR}/unabsorb
    mkdir -p "${TIMESTAMPED_UNABSORB_DIR}" || { RED "Error: Could not create ${TIMESTAMPED_UNABSORB_DIR}" >&2; exit 1; }

    # Save the patch of staged changes that will be reverse applied.
    local GIT_UNABSORB_REVERSE_PATCH="${TIMESTAMPED_UNABSORB_DIR}/$(date +%s).diff"
    git diff --cached --full-index > "${GIT_UNABSORB_REVERSE_PATCH}" || { RED "Error: Failed to save reverse patch" >&2; exit 1; }

    BLUE "Unabsorb patch saved in:";
    GREEN "${GIT_UNABSORB_REVERSE_PATCH}";

    if [ ! -s "${GIT_UNABSORB_REVERSE_PATCH}" ]; then
        YELLOW "Warning: No changes detected; the patch diff for absorb is empty" >&2;
    fi

    # Commit staged changes (Commit A: Remove undesired changes)
    git commit -m "Commit A: Remove undesired changes" || { RED "Error: Failed to commit staged changes" >&2; exit 1; }

    # Apply the reverse patch
    git apply --reverse "${GIT_UNABSORB_REVERSE_PATCH}" || { RED "Error: Failed to apply reverse patch" >&2; exit 1; }

    # Commit the reapplied changes (Commit B: Reapply undesired changes)
    git commit -a -m "Commit B: Reapply undesired changes" || { RED "Error: Failed to commit reverse patch" >&2; exit 1; }

    # If want to clean up the patch file after can do this:
    # git commit -m "Commit A: Remove undesired changes" || { RED "Error: Failed to commit staged changes" >&2; rm -f "${GIT_UNABSORB_REVERSE_PATCH}"; exit 1; }
    # git apply --reverse "${GIT_UNABSORB_REVERSE_PATCH}" || { RED "Error: Failed to apply reverse patch" >&2; rm -f "${GIT_UNABSORB_REVERSE_PATCH}"; exit 1; }
    # git commit -a -m "Commit B: Reapply undesired changes" || { RED "Error: Failed to commit reverse patch" >&2; rm -f "${GIT_UNABSORB_REVERSE_PATCH}"; exit 1; }
    # rm -f "${GIT_UNABSORB_REVERSE_PATCH}"

    BLUE "Unabsorb complete: Commit A and Commit B created"
}





##GitRedate() {
##    # TODO: Check if there are conflicts, before redating.
##
##    git rebase -i "${1}" ;
##    if [ ${?} -ne 0 ]; then
##        RED "\nRebase failed, so can not redate";
##    else
##        BLUE "\nTrying to redate:";
##        RepeatSafeX $(git ccount \"${1}\") git rcad
##    fi
##}

# Helps delete (or force delete if user consents), the branches which still exist
#  locally but were merged in the remote repository.
GitSyncBranches(){
    REMOTES=$(git remote);
    echo "${REMOTES}" | while read REMOTE; do
        BLUE "Sync branches with remote=[${REMOTE}]"
        git fetch --prune "${REMOTE}";
        if [ ${?} -ne 0 ]; then
            printf "\nSomething went wrong while doing 'git fetch --prune %s'\n" "${REMOTE}";
            return 123;
        fi
    done

    BRANCHES=$(git for-each-ref --format '%(refname) %(upstream:track)' refs/heads \
             | awk '$2 == "[gone]" {sub("refs/heads/", "", $1); print $1}');

    if [ -z "${BRANCHES}" ]; then
        MAGENTA "You are already in sync!\n";
        return 0;
    fi

    MAGENTA "Branches that are out of sync (will be deleted):";
    for branch in ${BRANCHES}; do
        RED "  - ${branch}";
    done

    MAGENTA "\nBy the way, you are currently on this branch:";
    GREEN "  * $(git branch --show-current)\n";
    read -p "Are you sure you want to delete all these branches? [y/n]: " DELETE_BRANCHES;

    if [ "${DELETE_BRANCHES}" != "${DELETE_BRANCHES#[Yy]}" ]; then
        for branch in ${BRANCHES}; do
            git branch -d ${branch};

            if [ ${?} -ne 0 ]; then

                RED "  Couldn't delete this branch: ${branch}\n";
                read -p "Would you like to try force delete(-D)? [y/n]: " DELETE_A_BRANCH;

                if [ "${DELETE_A_BRANCH}" != "${DELETE_A_BRANCH#[Yy]}" ]; then
                    git branch -D ${branch};

                    if [ ${?} -ne 0 ]; then
                        RED "  Couldn't even force delete this branch: ${branch}\n";
                    else
                        BLUE "  Successfully force deleted(-D): ${branch}\n"
                    fi

                else
                    BLUE "Ok, we will skip this branch.\n"
                fi

            else
                BLUE "Successfully deleted(-d): ${branch}\n"
            fi

        done

    else
        BLUE "Ok, no branches were deleted.\n"
    fi


}

GitPullAllBranches() {
    REMOTES="$@";

    if [ -z "$REMOTES" ]; then
        REMOTES=$(git remote);
    fi

    REMOTES=$(echo "${REMOTES}" | xargs -n1 echo);
    CLB=$(git rev-parse --abbrev-ref HEAD);

    echo "${REMOTES}" | while read REMOTE; do

        git remote update ${REMOTE};
        git remote show ${REMOTE} -n | awk '/merges with remote/{print $5" "$1}' | \
        while read RB LB; do

            ARB="refs/remotes/${REMOTE}/${RB}";
            ALB="refs/heads/${LB}";
            NBEHIND=$(( $(git rev-list --count ${ALB}..${ARB} 2>/dev/null) +0));
            NAHEAD=$(( $(git rev-list --count ${ARB}..${ALB} 2>/dev/null) +0));

            if [ "${NBEHIND}" -gt 0 ]; then
                if [ "${NAHEAD}" -gt 0 ]; then
                    echo " branch ${LB} is ${NBEHIND} commit(s) behind and ${NAHEAD} commit(s) ahead of ${REMOTE}/${RB}. could not be fast-forwarded";

                elif [ "${LB}" = "$CLB" ]; then
                    echo " branch ${LB} was ${NBEHIND} commit(s) behind of ${REMOTE}/${RB}. fast-forward merge";
                    git merge -q ${ARB};

                else
                    echo " branch ${LB} was ${NBEHIND} commit(s) behind of ${REMOTE}/${RB}. resetting local branch to remote";
                    git branch -f ${LB} -t ${ARB} >/dev/null;
                fi
            fi

        done
    done
}

GitDefraConfigureAndAddAllRemotes() {
    local ORIGIN_REMOTE="https://github.com/shahzadlone/defradb.git";

    # Add all the remotes I want to add.
    GitDefraAddAllRemotes;

    # Change the url of the `origin` remote to my fork.
    git remote set-url origin "${ORIGIN_REMOTE}";

    if [ ${?} -ne 0 ]; then
        RED "\nCouldn't rename remote origin as it's likely not there, so try adding it:";
        git remadd origin "${ORIGIN_REMOTE}";
    else
        BLUE "Successfully set origin.\n";
    fi

    # Pull all branches from all remotes.
    git pla;

    # Show a list of all the remotes in the end.
    git remote -v;
}

GitDefraAddAllRemotes() {
    # Re-add the sourcenetwork organization remote as `U`.
    git remadd U "https://github.com/sourcenetwork/defradb.git";

    # Add other peoples repos as remotes.
    git remadd A "https://github.com/AndrewSisley/defradb.git";
    git remadd B "https://github.com/Lodek/defradb.git";
    git remadd C "https://github.com/ChrisBQu/defradb.git";
    git remadd F "https://github.com/fredcarle/defradb.git";
    git remadd I "https://github.com/islamaliev/defradb.git";
    git remadd K "https://github.com/nasdf/defradb.git";
    git remadd xS "https://github.com/SharanRP/defradb.git";
    # git remadd O "https://github.com/orpheuslummis/defradb.git";
    # git remadd D "https://github.com/djat/defradb.git";


}
