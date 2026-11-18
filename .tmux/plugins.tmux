# Shahzad's Tmux Plugins.

# My tmux plugins dir (yes, I know this is the deafult one).
set-environment -g TMUX_PLUGIN_MANAGER_PATH '~/.tmux/plugins/'

# List of plugins and their configs.
#=============================================================================== Sensible
set -g @plugin 'tmux-plugins/tmux-sensible'

#============================================================================== Resurrect
set -g @plugin 'tmux-plugins/tmux-resurrect'
# For resurrecting vim sessions.
set -g @resurrect-strategy-vim 'session'
# For resurrecting neovim sessions.
set -g @resurrect-strategy-nvim 'session'
# For resurrecting / restoring pane contents.
set -g @resurrect-capture-pane-contents 'on'
# Restore claude with --continue flag (resumes last conversation)
set -g @resurrect-processes 'claude->claude --continue'
# Post-restore hook: launch claude in panes that resurrect missed
# set -g @resurrect-hook-post-restore-all 'run-shell "~/.local/bin/tmux-resurrect-post-restore.sh &"'

#============================================================================== Continuum
set -g @plugin 'tmux-plugins/tmux-continuum'
# Enable automatic start with systemd.
set -g @continuum-boot 'on'
# Save state every 1 minute (default is 15 minutes).
set -g @continuum-save-interval '1'
# Restore last saved environment automatically when tmux is started.
set -g @continuum-restore 'on'

#======================================================================== PrefixHighlight
set -g @plugin 'tmux-plugins/tmux-prefix-highlight'
# Set the colors used for the prefix highlight.
set -g @prefix_highlight_bg 'blue'

#========================================================================== BatteryStatus
set -g @plugin 'tmux-plugins/tmux-battery'
# Add the highlighting of the prefix and the battery info together,
set -g status-right ' #{battery_status_bg} Battery: #{battery_percentage} #{prefix_highlight} | %a %Y-%m-%d %H:%M'

#=================================================================================== Yank
set -g @plugin 'tmux-plugins/tmux-yank'
# Allow yanking with mouse (this is also the default behaviour).
set -g @yank_with_mouse on
# Set yank selection from: 'primary' or 'secondary' or 'clipboard'.
set -g @yank_selection 'clipboard'
# Set yank selection of mouse from: 'primary' or 'secondary' or 'clipboard'.
set -g @yank_selection_mouse 'clipboard'

#================================================================================ CopyCat
set -g @plugin 'tmux-plugins/tmux-copycat'
# Remapping meta bindings to ctrl.
set -g @copycat_hash_search 'C-t'
set -g @copycat_ip_search 'C-i'

#=================================================================================== Open
set -g @plugin 'tmux-plugins/tmux-open'
# set -g @open-S 'https://www.google.com/search?q='

#============================================================================= Nord Theme
# set -g @plugin 'arcticicestudio/nord-tmux'

#========================================================================== OneDark Theme
set -g @plugin 'odedlaz/tmux-onedark-theme'

#==================================================================================== TPM
set -g @plugin 'tmux-plugins/tpm'
# Install plugin manger (tpm) if it isn't there.
if "test ! -d ~/.tmux/plugins/tpm" \
   "run 'git clone https://github.com/tmux-plugins/tpm ~/.tmux/plugins/tpm && ~/.tmux/plugins/tpm/bin/install_plugins'"
# Initialize tmux plugin manager (this line should be at the very bottom).
run -b '~/.tmux/plugins/tpm/tpm'
